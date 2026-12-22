# Based on imdbinfo (https://github.com/tveronesi/imdbinfo)
# Copyright (c) 2025 Tiago Veronesi
# Modifications Copyright (c) 2025 Riajul

import re
from pathlib import Path
from typing import Callable, Iterable, Optional, Dict, Union, List, Tuple, Any
from urllib.parse import quote
from functools import lru_cache
import logging
import niquests
import json
from lxml import etree, html
from enum import Enum
from . import queries
from .locale import (
    _get_country_code_from_lang_locale,
    _get_language_tag,
    _retrieve_url_lang,
)
from .exceptions import ImdbioError, HTTPError, WAFError, GraphQLError, ParseError
from .proxy import get_proxies

from .models import (
    Award,
    CreditRole,
    DEFAULT_ROLES,
    MovieBriefInfo,
    Quote,
    SearchResult,
    MovieDetail,
    SeasonEpisodesList,
    PersonDetail,
    BulkedEpisode,
    ParentalGuideList,
    AkasData,
    TitleMediaGallery,
)
from .parsers import (
    parse_awards,
    parse_filmography,
    parse_graphql_episodes,
    parse_graphql_movie,
    parse_graphql_person,
    parse_graphql_season,
    parse_json_movie,
    parse_json_search,
    parse_json_person_detail,
    parse_json_season_episodes,
    parse_json_bulked_episodes,
    parse_json_akas,
    parse_json_interests,
    parse_json_parental_guide,
    parse_quotes,
    parse_reviews,
    parse_title_media,
    parse_trivia,
)
from .aws import AwsSolver, IMPERSONATE
from curl_cffi import requests as curl_requests

logger = logging.getLogger(__name__)

BASE_URL = "https://www.imdb.com"
GRAPHQL_URL = "https://api.graphql.imdb.com/"

_WAF_COOKIE_FILE = Path.cwd() / ".cache" / "imdbio" / "waf_cookies.json"

# In-memory mirror of the on-disk cookie cache.
# _UNSET  → not yet loaded this process (triggers a one-time file read).
# None    → known to be absent (no file / invalidated).
# dict    → valid cookies ready to use.
_UNSET = object()
_waf_cookies: Any = _UNSET


def _load_waf_cookies() -> Optional[Dict]:
    """Return WAF cookies from the in-memory cache.
    On first call per process the cache is populated from disk (one file read only)."""
    global _waf_cookies
    if _waf_cookies is not _UNSET:
        return _waf_cookies  # fast path — already in memory
    try:
        if _WAF_COOKIE_FILE.exists():
            data = json.loads(_WAF_COOKIE_FILE.read_text(encoding="utf-8"))
            if isinstance(data["aws-waf-token"], str):
                logger.debug("Loaded WAF cookies from %s", _WAF_COOKIE_FILE)
                _waf_cookies = data
                return _waf_cookies
    except Exception as exc:
        logger.debug("Could not load WAF cookies from cache file: %s", exc)
    _waf_cookies = None
    return None


def _save_waf_cookies(cookies: Dict) -> None:
    """Update the in-memory cache and persist to disk."""
    global _waf_cookies
    _waf_cookies = cookies
    try:
        _WAF_COOKIE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _WAF_COOKIE_FILE.write_text(json.dumps(cookies), encoding="utf-8")
        logger.debug("Saved WAF cookies to %s", _WAF_COOKIE_FILE)
    except Exception as exc:
        logger.debug("Could not save WAF cookies to cache file: %s", exc)


def _delete_waf_cookie_file() -> None:
    """Clear the in-memory cache and remove the on-disk file."""
    global _waf_cookies
    _waf_cookies = None
    try:
        _WAF_COOKIE_FILE.unlink(missing_ok=True)
        logger.debug("Deleted WAF cookie cache file %s", _WAF_COOKIE_FILE)
    except Exception as exc:
        logger.debug("Could not delete WAF cookie cache file: %s", exc)


class TitleType(Enum):
    """
    Defines the valid 'ttype' filters for title searches on IMDb.
    The values correspond to the URL parameter used in search queries.
    """

    Movies = "ft"  # MOVIE
    Series = "tv"  # TV
    Episodes = "ep"  # TV_EPISODE
    Shorts = "sh"  # MOVIE
    TvMovie = "tvm"  # TV
    Video = "v"  # ALL


title_type_search_type = {
    TitleType.Movies: "MOVIE",
    TitleType.Series: "TV",
    TitleType.Episodes: "TV_EPISODE",
    TitleType.Shorts: "MOVIE",
    TitleType.TvMovie: "TV",
    TitleType.Video: "",
}


TitleFilter = Union[TitleType, Tuple[TitleType, ...]]


def normalize_imdb_id(
    imdb_id: Union[str, int], locale: Optional[str] = None
) -> Tuple[str, str]:
    text = str(imdb_id)
    match = re.search(r"(?:tt|nm)(\d{7,})", text, re.IGNORECASE)
    num = int(match.group(1) if match else re.sub(r"\D", "", text))
    return f"{num:07d}", _retrieve_url_lang(locale)


def _page_url(path: str, lang: str) -> str:
    return f"{BASE_URL}/{lang}{path}" if lang else f"{BASE_URL}{path}"


def get_cookies(text, user_agent):
    logger.debug("Starting WAF challenge solver...")
    try:
        solver = AwsSolver(
            user_agent=user_agent,
            domain="www.imdb.com",
            proxies=get_proxies(),
        )
        token = solver.solve(text)
        logger.debug("WAF token successfully obtained")
        return {
            "aws-waf-token": token,
        }
    except Exception as e:
        logger.error("WAF challenge resolution failed: %s", e, exc_info=True)
        raise


def request_json_url(url: str) -> Any:
    resp = request_handler(url)
    if resp.status_code != 200:
        logger.error("Error fetching %s: %s", url, resp.status_code)
        response_text = (resp.text or "")[:500]
        if resp.status_code == 202:
            raise WAFError(
                f"AWS WAF enforcement blocked the request to {url} (HTTP 202). "
                "Try again later, or use a different IP / proxy.",
                status_code=202,
                url=url,
                response_text=response_text,
            )
        raise HTTPError(
            f"Error fetching {url}: HTTP {resp.status_code}",
            status_code=resp.status_code,
            url=url,
            response_text=response_text,
        )

    try:
        tree = html.fromstring(resp.content or b"")
        script = tree.xpath('//script[@id="__NEXT_DATA__"]/text()')
    except etree.ParserError:
        script = None
    if not script:
        logger.error("No script found with id '__NEXT_DATA__'")
        raise ParseError(
            f"No '__NEXT_DATA__' script tag found in the response from {url}",
            url=url,
        )
    try:
        return json.loads(script[0])
    except json.JSONDecodeError as exc:
        logger.error("Invalid JSON in '__NEXT_DATA__' from %s: %s", url, exc)
        raise ParseError(
            f"Invalid '__NEXT_DATA__' JSON in the response from {url}: {exc}",
            url=url,
        ) from exc


USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"
HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "en-US,en;q=0.9",
    "cache-control": "max-age=0",
    "priority": "u=0, i",
    "sec-ch-ua": '"Chromium";v="152", "Not?A_Brand";v="24", "Google Chrome";v="152"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": USER_AGENT,
}


def _http_get(
    url: str,
    cookies: Optional[Dict] = None,
    proxies: Optional[Dict] = None,
) -> Any:
    # The WAF token is bound to the TLS fingerprint it was issued for, so every
    # request must use the same impersonated Chrome client (curl_cffi).
    # Plain niquests requests are rejected by IMDb with HTTP 405.
    return curl_requests.get(
        url,
        headers=HEADERS,
        cookies=cookies,
        impersonate=IMPERSONATE,
        proxies=proxies,
    )


def request_handler(url: str) -> Any:
    proxies = get_proxies()
    waf_cookies = _load_waf_cookies()
    resp = _http_get(url, waf_cookies, proxies)
    if resp.status_code != 202:
        return resp
    # 202 = WAF challenge — solve and retry
    logger.debug(
        "WAF challenge (202) for %s — solving and retrying", url,
    )
    _delete_waf_cookie_file()
    try:
        waf_cookies = get_cookies(resp.text, USER_AGENT)
        _save_waf_cookies(waf_cookies)
        logger.debug("WAF cookies refreshed — retrying %s", url)
        resp = _http_get(url, waf_cookies, proxies)
        if resp.status_code != 200:
            logger.warning(
                "Request still non-200 (%s) after WAF cookie refresh for %s — "
                "discarding cookies, will retry fresh on next call",
                resp.status_code,
                url,
            )
            _delete_waf_cookie_file()
    except Exception as waf_exc:
        logger.debug(
            "WAF solver failed, response will be evaluated upstream: %s", waf_exc
        )
        _delete_waf_cookie_file()

    return resp


def request_graphql_url(headers, search_term, payload, url) -> Any:
    headers = {
        "Referer": "https://www.imdb.com/",
        "x-imdb-client-name": "imdb-web-next",
        **headers,
    }
    try:
        resp = niquests.post(url, headers=headers, json=payload, proxies=get_proxies())
        data = resp.json() if resp.status_code == 200 else {}
    except niquests.exceptions.RequestException as exc:
        logger.error("GraphQL request failed: %s", type(exc).__name__)
        raise GraphQLError(
            f"GraphQL request failed for {search_term!r}: {exc}",
            url=url,
            query_term=search_term,
        ) from exc
    if resp.status_code != 200:
        logger.error("GraphQL request failed: %s", resp.status_code)
        raise GraphQLError(
            f"GraphQL request failed for {search_term!r}: HTTP {resp.status_code}",
            url=url,
            query_term=search_term,
            status_code=resp.status_code,
            response_text=(resp.text or "")[:500],
        )
    if data.get("errors"):
        logger.error("GraphQL error: %s", data["errors"])
        raise GraphQLError(
            f"GraphQL error for {search_term!r}: {data['errors']}",
            url=url,
            query_term=search_term,
            errors=data["errors"],
        )
    return data


PAGE_SIZE = 250
REVIEWS_PAGE_SIZE = 50


def _graphql_headers(lang: str) -> Dict[str, str]:
    return {
        "Content-Type": "application/json",
        "x-imdb-user-country": _get_country_code_from_lang_locale(lang),
        "x-imdb-user-language": _get_language_tag(lang),
    }


def _query_entity(query: str, imdb_id: str, lang: str, **variables) -> dict:
    payload = {"query": query, "variables": {"id": imdb_id, **variables}}
    data = request_graphql_url(_graphql_headers(lang), imdb_id, payload, GRAPHQL_URL)
    root = "name" if imdb_id.startswith("nm") else "title"
    return (data.get("data") or {}).get(root) or {}


def _query_pages(
    query: str,
    imdb_id: str,
    lang: str,
    path: Tuple[str, ...],
    limit: Optional[int] = None,
    page_size: int = PAGE_SIZE,
    **variables,
) -> Tuple[dict, dict, List[dict]]:
    if limit is not None and limit < 1:
        raise ValueError(f"limit must be at least 1, got {limit}")
    nodes: List[dict] = []
    after = None
    while True:
        first = page_size if limit is None else min(page_size, limit - len(nodes))
        entity = _query_entity(
            query, imdb_id, lang, first=first, after=after, **variables
        )
        connection = entity
        for key in path:
            connection = connection.get(key) or {}
        nodes += [edge["node"] for edge in connection.get("edges") or []]
        page_info = connection.get("pageInfo") or {}
        if not page_info.get("hasNextPage") or len(nodes) == limit:
            return entity, connection, nodes
        after = page_info["endCursor"]


def _api_or_page(imdb_id: str, from_api: Callable, from_page: Callable) -> Any:
    try:
        return from_api()
    except GraphQLError as api_error:
        logger.warning("IMDb API failed for %s, trying the web page", imdb_id)
        try:
            return from_page()
        except (ImdbioError, curl_requests.exceptions.RequestException) as page_error:
            raise api_error from page_error


def _page_json(path: str, lang: str, required: str) -> Any:
    url = _page_url(path, lang)
    raw_json = request_json_url(url)
    page = (raw_json.get("props") or {}).get("pageProps") or {}
    if not page.get(required):
        raise ParseError(f"No '{required}' in the response from {url}", url=url)
    return raw_json


def get_movie(imdb_id: str, locale: Optional[str] = None) -> Optional[MovieDetail]:
    """Fetch movie details from IMDb using the provided IMDb ID as string,
    preserve the 'tt' prefix or not, it will be stripped in the function.
    Returns None when IMDb has no title with this ID. Each department in
    ``categories`` holds up to 250 people.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    return _get_movie_inner(imdb_id, lang)


@lru_cache(maxsize=128)
def _get_movie_inner(imdb_id: str, lang: str) -> Optional[MovieDetail]:
    logger.info("Fetching movie %s", imdb_id)
    movie = _api_or_page(
        f"tt{imdb_id}",
        lambda: parse_graphql_movie(
            _query_entity(queries.MOVIE_QUERY, f"tt{imdb_id}", lang)
        ),
        lambda: _movie_from_page(imdb_id, lang),
    )
    if movie is None:
        logger.warning("No title found for %s", imdb_id)
    return movie


def _movie_from_page(imdb_id: str, lang: str) -> Optional[MovieDetail]:
    return parse_json_movie(
        _page_json(f"/title/tt{imdb_id}/reference", lang, "mainColumnData")
    )


def search_title(
    search_term: str,
    year: int | None = None,
    exact_match: bool = False,
    locale: Optional[str] = None,
    title_type: Optional[TitleFilter] = None,
) -> Optional[SearchResult]:
    lang = _retrieve_url_lang(locale)
    if title_type is not None and not isinstance(title_type, TitleType):
        title_type = tuple(map(TitleType, title_type))
    return _search_title_inner(search_term, year, exact_match, lang, title_type)


@lru_cache(maxsize=128)
def _search_title_inner(
    search_term: str,
    year: int | None,
    exact_match: bool,
    lang: str,
    title_type: Optional[TitleFilter],
) -> Optional[SearchResult]:

    search_options_types = ""
    if title_type:
        tt_iter = title_type if isinstance(title_type, tuple) else (title_type,)
        types = [
            title_type_search_type.get(tt)
            for tt in tt_iter
            if tt is not TitleType.Video
        ]
        search_options_types = ",".join(filter(None, types))

    year_filter = (
        f"""
        releaseDateRange: {{
          start: "{year}-01-01"
          end: "{year}-12-31"
        }}
        """
        if year is not None
        else ""
    )

    query_template = """
query {
  mainSearch(
    first: 50
    options: {
      searchTerm: __SEARCH_TERM__
      isExactMatch: __EXACT_MATCH__
      type: [TITLE, NAME]
      titleSearchOptions: {
        type: [__TYPES__]
        __YEAR_FILTER__
      }
    }
  ) {
    edges {
      node {
        entity {
          ... on Title {
            __typename
            id
            titleText { text }
            canonicalUrl
            originalTitleText { text }
            releaseYear { year }
            releaseDate { year month day }
            primaryImage { url }
            titleType {
              id
              text
              categories {
                id
                text
                value
              }
            }
            ratingsSummary {
              aggregateRating
            }
            runtime {
              seconds
            }
          }

          ... on Name {
            __typename
            id
            nameText { text }
            professions {
              profession { text }
              professionCategory {
                traits
                text {
                  text
                  id
                }
              }
            }
            knownForV2 {
              credits {
                title {
                  id
                  titleText { text }
                  releaseYear { year }
                }
              }
            }
            canonicalUrl
          }
        }
      }
    }
  }
}
"""

    query = (
        query_template
        .replace("__EXACT_MATCH__", str(exact_match).lower())
        .replace("__TYPES__", search_options_types)
        .replace("__YEAR_FILTER__", year_filter)
        .replace("__SEARCH_TERM__", json.dumps(search_term, ensure_ascii=False))
    )

    logger.info("Searching for '%s' using GraphQL API", search_term)

    data = request_graphql_url(
        headers=_graphql_headers(lang),
        search_term=search_term,
        payload={"query": query},
        url=GRAPHQL_URL,
    )

    return parse_json_search(data)


def get_name(person_id: str, locale: Optional[str] = None) -> Optional[PersonDetail]:
    """Fetch person details from IMDb using the provided IMDb ID.
    Preserve the 'nm' prefix or not, it will be stripped in the function.
    Returns None when IMDb has no person with this ID. Each role holds up to 250
    credits; use get_filmography for the complete list.
    """
    person_id, lang = normalize_imdb_id(person_id, locale)
    return _get_name_inner(person_id, lang)


@lru_cache(maxsize=128)
def _get_name_inner(person_id: str, lang: str) -> Optional[PersonDetail]:
    logger.info("Fetching person %s", person_id)
    person = _api_or_page(
        f"nm{person_id}",
        lambda: parse_graphql_person(
            _query_entity(queries.NAME_QUERY, f"nm{person_id}", lang)
        ),
        lambda: _person_from_page(person_id, lang),
    )
    if person is None:
        logger.warning("No person found for %s", person_id)
    return person


def _person_from_page(person_id: str, lang: str) -> PersonDetail:
    return parse_json_person_detail(
        _page_json(f"/name/nm{person_id}/", lang, "aboveTheFold")
    )


def get_season_episodes(
    imdb_id: str, season=1, locale: Optional[str] = None
) -> SeasonEpisodesList:
    """Fetch the episodes of one season. ``season`` is a number, or any value from
    ``info_series.display_seasons``, such as "unknown" for unnumbered episodes.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    if not isinstance(season, str) or season.isdigit():
        season = int(season)
    return _get_season_episodes_inner(imdb_id, season, lang)


@lru_cache(maxsize=128)
def _get_season_episodes_inner(
    imdb_id: str, season: Union[int, str], lang: str
) -> SeasonEpisodesList:
    logger.info("Fetching season %s of series %s", season, imdb_id)
    episodes = _api_or_page(
        f"tt{imdb_id}",
        lambda: _season_from_api(imdb_id, season, lang),
        lambda: _season_from_page(imdb_id, season, lang),
    )
    logger.debug("Fetched %d episodes for series %s", len(episodes.episodes), imdb_id)
    return episodes


def _season_from_api(
    imdb_id: str, season: Union[int, str], lang: str
) -> SeasonEpisodesList:
    title, _, nodes = _query_pages(
        queries.SEASON_QUERY,
        f"tt{imdb_id}",
        lang,
        ("episodes", "episodes"),
        season=str(season),
    )
    return parse_graphql_season(title, season, nodes)


def _season_from_page(
    imdb_id: str, season: Union[int, str], lang: str
) -> SeasonEpisodesList:
    path = f"/title/tt{imdb_id}/episodes/?season={quote(str(season))}"
    return parse_json_season_episodes(_page_json(path, lang, "contentData"))


def get_all_episodes(
    imdb_id: str, locale: Optional[str] = None
) -> List[BulkedEpisode]:
    """Fetch every episode of a series, oldest first."""
    series_id, lang = normalize_imdb_id(imdb_id, locale)
    return _get_all_episodes_inner(series_id, lang)


@lru_cache(maxsize=128)
def _get_all_episodes_inner(series_id: str, lang: str) -> List[BulkedEpisode]:
    logger.info("Fetching bulk episodes for series %s", series_id)
    episodes = _api_or_page(
        f"tt{series_id}",
        lambda: parse_graphql_episodes(
            _query_pages(
                queries.ALL_EPISODES_QUERY,
                f"tt{series_id}",
                lang,
                ("episodes", "episodes"),
            )[2]
        ),
        lambda: _all_episodes_from_page(series_id, lang),
    )
    logger.debug("Fetched %d episodes for series %s", len(episodes), series_id)
    return episodes


def _all_episodes_from_page(series_id: str, lang: str) -> List[BulkedEpisode]:
    path = (
        f"/search/title/?count={PAGE_SIZE}&series=tt{series_id}&sort=release_date,asc"
    )
    episodes = parse_json_bulked_episodes(_page_json(path, lang, "searchResults"))
    if len(episodes) >= PAGE_SIZE:
        raise ParseError(
            f"The web page holds only the first {PAGE_SIZE} episodes",
            url=_page_url(path, lang),
        )
    return episodes


def get_episodes(
    imdb_id: str, season=1, locale: Optional[str] = None
) -> SeasonEpisodesList:
    """wrap until deprecation : use get_season_episodes instead for seasons
    or get_all_episodes for all episodes
    """
    logger.warning(
        "get_episodes is deprecating, use get_season_episodes or get_all_episodes instead."
    )
    return get_season_episodes(imdb_id, season, locale)


def get_akas(imdb_id: str, locale: Optional[str] = None) -> Union[AkasData, list]:
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    raw_json = _get_extended_title_info(imdb_id, lang)
    if not raw_json:
        logger.warning("No AKAs found for title %s", imdb_id)
        return []
    akas = parse_json_akas(raw_json)
    logger.debug("Fetched %d AKAs for title %s", len(akas), imdb_id)
    return akas


def get_all_interests(imdb_id: str, locale: Optional[str] = None) -> List[str]:
    """
        Fetch all 'interests' for a title using the provided IMDb ID.

    In the context of IMDb data, 'interests' are thematic tags, topics, or metadata associated with a title,
    such as genres, themes, or other descriptors that go beyond the standard genre classification.
    These interests are extracted from the extended title information returned by IMDb's GraphQL API.

    Note: This function makes an additional request to IMDb's GraphQL endpoint, which may be slower and
    more resource-intensive than standard API calls. Use this function only if you require interests
    beyond what is available in movie.genres, as it can impact performance.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    raw_json = _get_extended_title_info(imdb_id, lang)
    if not raw_json:
        logger.warning("No interests found for title %s", imdb_id)
        return []
    interests = parse_json_interests(raw_json)
    logger.debug("Fetched %d interests for title %s", len(interests), imdb_id)
    return interests


@lru_cache(maxsize=128)
def _get_connection(
    query: str,
    connection: str,
    imdb_id: str,
    lang: str,
    limit: Optional[int],
    page_size: int = PAGE_SIZE,
) -> Tuple[int, List[dict]]:
    logger.info("Fetching %s for %s", connection, imdb_id)
    _, page, nodes = _query_pages(
        query, imdb_id, lang, (connection,), limit, page_size
    )
    logger.debug("Fetched %d %s for %s", len(nodes), connection, imdb_id)
    return page.get("total") or 0, nodes


def get_trivia(
    imdb_id: str, locale: Optional[str] = None, limit: Optional[int] = 50
) -> List[Dict]:
    """Fetch trivia for a title. Pass ``limit=None`` for all of it."""
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    _, nodes = _get_connection(
        queries.TRIVIA_QUERY, "trivia", f"tt{imdb_id}", lang, limit
    )
    return parse_trivia(nodes)


def get_reviews(
    imdb_id: str, locale: Optional[str] = None, limit: Optional[int] = 50
) -> List[Dict]:
    """Fetch user reviews for a title. Pass ``limit=None`` for all of them;
    IMDb returns 50 per request, so popular titles need many requests.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    _, nodes = _get_connection(
        queries.REVIEWS_QUERY,
        "reviews",
        f"tt{imdb_id}",
        lang,
        limit,
        REVIEWS_PAGE_SIZE,
    )
    return parse_reviews(nodes)


def get_quotes(
    imdb_id: str, locale: Optional[str] = None, limit: Optional[int] = None
) -> List[Quote]:
    """Fetch the quotes of a title, all of them unless ``limit`` is set."""
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    _, nodes = _get_connection(
        queries.QUOTES_QUERY, "quotes", f"tt{imdb_id}", lang, limit
    )
    return parse_quotes(nodes)


def get_awards(imdb_id: str, locale: Optional[str] = None) -> List[Award]:
    """Fetch every award win and nomination of a title, or of a person when given
    an 'nm' ID or a link to a person's page.
    """
    prefix = re.search(r"(tt|nm)\d", str(imdb_id), re.IGNORECASE)
    is_person = prefix is not None and prefix.group(1).lower() == "nm"
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    _, nodes = _get_connection(
        queries.NAME_AWARDS_QUERY if is_person else queries.TITLE_AWARDS_QUERY,
        "awardNominations",
        f"{'nm' if is_person else 'tt'}{imdb_id}",
        lang,
        None,
    )
    return parse_awards(nodes)


def get_parental_guide(
    imdb_id: str, locale: Optional[str] = None
) -> Union[ParentalGuideList, Dict, None]:
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    raw_json = _get_extended_title_info(imdb_id, lang)
    if not raw_json:
        logger.warning("No parental guide found for title %s", imdb_id)
        return {}
    parental_guide = parse_json_parental_guide(raw_json)
    logger.debug("Fetched parental guide for title %s", imdb_id)
    return parental_guide


def get_media_gallery(
    imdb_id: str, locale: Optional[str] = None, limit: Optional[int] = 50
) -> TitleMediaGallery:
    """Fetch images of a title. ``total`` is the number IMDb has; pass
    ``limit=None`` to fetch all of them.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    total, nodes = _get_connection(
        queries.IMAGES_QUERY, "images", f"tt{imdb_id}", lang, limit
    )
    return parse_title_media(total, nodes)


def get_filmography(
    imdb_id,
    locale: Optional[str] = None,
    roles: Optional[Iterable[Union[CreditRole, str]]] = None,
) -> Dict[str, List[MovieBriefInfo]]:
    """
    Fetch the full filmography for a person using the provided IMDb ID, grouped
    by role. Appearances as themselves, archive footage, thanks, production
    department and miscellaneous crew are included only when asked for, e.g.
    ``roles=["self"]`` or ``roles=CreditRole`` for everything.
    """
    imdb_id, lang = normalize_imdb_id(imdb_id, locale)
    if isinstance(roles, str):
        roles = (roles,)
    selected = DEFAULT_ROLES if roles is None else map(CreditRole, roles)
    names = tuple(role.value for role in selected)
    if not names:
        return {}
    return parse_filmography(_get_credits(imdb_id, lang, names))


@lru_cache(maxsize=128)
def _get_credits(imdb_id: str, lang: str, roles: Tuple[str, ...]) -> List[dict]:
    logger.info("Fetching filmography for person %s", imdb_id)
    nodes = _query_pages(
        queries.FILMOGRAPHY_QUERY, f"nm{imdb_id}", lang, ("credits",), roles=roles
    )[2]
    logger.debug("Fetched %d credits for person %s", len(nodes), imdb_id)
    return nodes


@lru_cache(maxsize=128)
def _get_extended_title_info(imdb_id: str, lang: str) -> dict:
    logger.info("Fetching title %s from GraphQL API", imdb_id)
    return _query_entity(queries.TITLE_EXTRAS_QUERY, f"tt{imdb_id}", lang)


def clear_all_caches() -> None:
    """Forget every cached result, so the next calls ask IMDb again."""
    for cached in (
        _get_movie_inner,
        _search_title_inner,
        _get_name_inner,
        _get_season_episodes_inner,
        _get_all_episodes_inner,
        _get_connection,
        _get_credits,
        _get_extended_title_info,
    ):
        cached.cache_clear()
