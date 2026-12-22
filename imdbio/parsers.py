# Based on imdbinfo (https://github.com/tveronesi/imdbinfo)
# Copyright (c) 2025 Tiago Veronesi
# Modifications Copyright (c) 2025 Riajul

from typing import Optional, List, Dict, Any
import logging
import re

import jmespath

from .models import (
    MovieDetail,
    Person,
    MovieBriefInfo,
    SearchResult,
    CastMember,
    PersonDetail,
    InfoSeries,
    InfoEpisode,
    SeasonEpisode,
    SeasonEpisodesList,
    BulkedEpisode,
    TvSeriesDetail,
    TvEpisodeDetail,
    SERIES_IDENTIFIERS,
    EPISODE_IDENTIFIERS,
    AkaInfo,
    CompanyInfo,
    AkasData,
    Award,
    AwardInfo,
    ParentalGuideList,
    Quote,
    TitleMediaItem,
    TitleMediaGallery,
)
from .transformers import (
    _minutes,
    _release_date,
    _dict_votes_,
    _none_to_string_in_list,
    _join,
    _certificates_to_dict,
)

VIDEO_URL = "https://www.imdb.com/video/"
TITLE_URL = "https://www.imdb.com/title/"
COMPANY_URL = "https://www.imdb.com/company/"

logger = logging.getLogger(__name__)


newCreditCategoryIdToOldCategoryIdObject = {
    "amzn1.imdb.concept.name_credit_category.a9ab2a8b-9153-4edb-a27a-7c2346830d77": "actor",
    "amzn1.imdb.concept.name_credit_category.7f6d81aa-23aa-4503-844d-38201eb08761": "actress",
    "amzn1.imdb.concept.name_credit_category.44d5f7aa-fe79-46e8-a72a-0f861c37bfff": "animation_department",
    "amzn1.imdb.concept.name_credit_category.d782ea94-18fe-4513-a71c-7cdd652ef2d8": "art_department",
    "amzn1.imdb.concept.name_credit_category.60a44752-af76-44f7-9de0-ec51aea2180d": "art_director",
    "amzn1.imdb.concept.name_credit_category.306aa45f-30d6-4786-a7f9-b3103ebca806": "assistant_director",
    "amzn1.imdb.concept.name_credit_category.daf5bc70-1a41-413b-af5a-af1e285bf049": "camera_department",
    "amzn1.imdb.concept.name_credit_category.5c60f6fa-29f1-40a4-8fe5-b4c26a6a7db4": "casting_department",
    "amzn1.imdb.concept.name_credit_category.67b6990c-f7de-4882-916b-dad87ec4406a": "casting_director",
    "amzn1.imdb.concept.name_credit_category.73ffe317-963e-4c19-b4fd-54a9a596c959": "choreographer",
    "amzn1.imdb.concept.name_credit_category.e2bf7217-c947-461b-aa58-47e27da1c78e": "cinematographer",
    "amzn1.imdb.concept.name_credit_category.00f5faa0-5f76-4eb5-87a1-ec8d484d1779": "composer",
    "amzn1.imdb.concept.name_credit_category.19e9f38d-89a0-4963-91c1-e3958f1d4534": "costume_department",
    "amzn1.imdb.concept.name_credit_category.a2d21716-45de-40e2-9f7d-9de01fc34a71": "costume_designer",
    "amzn1.imdb.concept.name_credit_category.92fde7c9-50a1-4ec5-9897-4514ea9851b2": "costume_supervisor",
    "amzn1.imdb.concept.name_credit_category.ace5cb4c-8708-4238-9542-04641e7c8171": "director",
    "amzn1.imdb.concept.name_credit_category.63b1f9c6-9d3b-4be6-88fc-6321c9fa5ae2": "editor",
    "amzn1.imdb.concept.name_credit_category.2677b7dc-373c-41d1-8b13-7bdc171ca372": "editorial_department",
    "amzn1.imdb.concept.name_credit_category.7f9c1f9d-8d79-461b-8b1e-31aecbc810fb": "electrical_department",
    "amzn1.imdb.concept.name_credit_category.672aa0f4-3d77-4a51-ac8f-2318eb03c2a2": "hair_stylist",
    "amzn1.imdb.concept.name_credit_category.14374461-bf01-43c1-b3b7-da298b97880d": "intimacy_coordinator",
    "amzn1.imdb.concept.name_credit_category.95338d09-b2a1-4188-ac9f-55f5255bb437": "location_management",
    "amzn1.imdb.concept.name_credit_category.6d7dae61-5a76-4127-82db-acbbb5ecd768": "make_up_artist",
    "amzn1.imdb.concept.name_credit_category.c3f25a53-cdb2-4260-ab78-1ef0a6052ee1": "make_up_department",
    "amzn1.imdb.concept.name_credit_category.a7c2d410-e513-4bd7-85d5-73060ec46a84": "miscellaneous",
    "amzn1.imdb.concept.name_credit_category.aad1533c-6974-45a4-ba98-5f2f43286cfc": "music_department",
    "amzn1.imdb.concept.name_credit_category.7a3df188-0e65-41f9-a15e-1c363c7093eb": "music_supervisor",
    "amzn1.imdb.concept.name_credit_category.0af123ce-1605-4a51-93cf-7ad477b11832": "producer",
    "amzn1.imdb.concept.name_credit_category.990a90e2-4761-41d9-bfd6-3bd90e122762": "production_department",
    "amzn1.imdb.concept.name_credit_category.ce558628-5755-438c-92d7-757518864a00": "production_designer",
    "amzn1.imdb.concept.name_credit_category.b3eac1a6-a62b-4f46-8b93-5331b94f6af3": "production_manager",
    "amzn1.imdb.concept.name_credit_category.1305c1a1-04bc-4cde-a6ac-dad9c9a6e11d": "property_master",
    "amzn1.imdb.concept.name_credit_category.bf32c344-897c-4e0a-b401-36bfa2c3669e": "script_department",
    "amzn1.imdb.concept.name_credit_category.15403c03-b2d7-46b6-9c57-058f1659fd14": "script_supervisor",
    "amzn1.imdb.concept.name_credit_category.d6017bdb-c3e7-4ca5-944b-68d74b9de6b6": "self",
    "amzn1.imdb.concept.name_credit_category.359a8a76-1c15-4fd1-bd31-26c7e2a046f8": "set_decorator",
    "amzn1.imdb.concept.name_credit_category.4cdb8a99-4f08-4cfe-9db5-ee31f23f7db3": "showrunner",
    "amzn1.imdb.concept.name_credit_category.ce258419-131b-41f0-b2c5-227f5d9b719f": "sound_department",
    "amzn1.imdb.concept.name_credit_category.4df03a1e-b90d-4c4a-8638-29eea26a156b": "soundtrack",
    "amzn1.imdb.concept.name_credit_category.856eb49a-7610-47d5-9a07-c7df3f715075": "special_effects",
    "amzn1.imdb.concept.name_credit_category.15c98c24-1815-4935-a958-ed747aeffee4": "stunt_coordinator",
    "amzn1.imdb.concept.name_credit_category.79cc5241-902a-4d4b-971d-27a3590fa1f4": "stunts",
    "amzn1.imdb.concept.name_credit_category.90de891d-6d5e-4711-9179-3eda18bd18e1": "thanks",
    "amzn1.imdb.concept.name_credit_category.8c952a79-f27c-4e5a-be85-b114b0ecd04e": "transportation_department",
    "amzn1.imdb.concept.name_credit_category.fcb0b804-e618-4044-8a74-79e94d17e3cd": "visual_effects",
    "amzn1.imdb.concept.name_credit_category.c84ecaff-add5-4f2e-81db-102a41881fe3": "writer",
    "amzn1.imdb.concept.name_credit_category.f22430cb-bc05-4e8f-b734-ae3cc1bf2c66": "voice_actor",
    "amzn1.imdb.concept.name_credit_category.2f6f759f-166d-4cf8-af96-b6ec20b99e95": "voice_actor_dubbing",
    "amzn1.imdb.concept.name_credit_group.6e871823-beae-458a-b972-2cdd635ec0d7": "archive_footage",
    # group categories
    "amzn1.imdb.concept.name_credit_group.7510356e-fde9-438e-b3ad-0099ba6bc8ce": "stars",
}


OldCategoryIdToNewCategoryIdObject = {
    v: k for k, v in newCreditCategoryIdToOldCategoryIdObject.items()
}

DIRECTOR_GROUP_ID = OldCategoryIdToNewCategoryIdObject["director"]
STARS_GROUP_ID = OldCategoryIdToNewCategoryIdObject["stars"]
CREATOR_GROUP_ID = (
    "amzn1.imdb.concept.name_credit_group.85198717-6c2d-481e-93a5-47858774bcce"
)
CAST_GROUP_ID = (
    "amzn1.imdb.concept.name_credit_group.7caf7d16-5db9-4f4f-8864-d4c6e711c686"
)

COMPANY_CATEGORIES = (
    "production",
    "sales",
    "distribution",
    "specialEffects",
    "miscellaneous",
)

_MOVIE_FIELDS = {
    "metacritic_rating": "metacritic.metascore.score",
    "plot": "plot.plotText.plainText",
    "release_country": "releaseDate.country.text",
    "release_country_code": "releaseDate.country.id",
    "rating": "ratingsSummary.aggregateRating",
    "top_rank": "ratingsSummary.topRanking.rank",
    "votes": "ratingsSummary.voteCount",
}

_MOVIE_LIST_FIELDS = {
    "title_akas": "akas.edges[].node.text",
    "genres": "genres.genres[].text",
    "interests": "interests.edges[].node.primaryText.text",
    "filming_locations": "filmingLocations.edges[].node.text",
    "country_codes": "countriesDetails.countries[].id",
    "countries": "countriesDetails.countries[].text",
    "storyline_keywords": "storylineKeywords.edges[].node.text",
    "production": "production.edges[].node.company.companyText.text",
    "summaries": "summaries.edges[].node.plotText.plaidHtml",
    "synopses": "synopses.edges[].node.plotText.plaidHtml",
    "sound_mixes": "technicalSpecifications.soundMixes.items[].text",
    "processes": "technicalSpecifications.processes.items[].process",
    "printed_formats": "technicalSpecifications.printedFormats.items[].printedFormat",
    "negative_formats": "technicalSpecifications.negativeFormats.items[].negativeFormat",
    "laboratories": "technicalSpecifications.laboratories.items[].laboratory",
    "colorations": "technicalSpecifications.colorations.items[].text",
    "cameras": "technicalSpecifications.cameras.items[].camera",
    "languages": "spokenLanguages.spokenLanguages[].id",
    "languages_text": "spokenLanguages.spokenLanguages[].text",
}


def _search_list(query: str, data) -> list:
    return jmespath.search(query, data) or []


def _nodes(connection) -> List[dict]:
    return [
        edge["node"]
        for edge in (connection or {}).get("edges") or []
        if edge and edge.get("node")
    ]


def _credit_group_key(group_id: str, text: str) -> str:
    if not group_id.startswith("amzn1."):
        return group_id
    known = newCreditCategoryIdToOldCategoryIdObject.get(group_id)
    return known or re.sub(r"\W+", "_", text.lower()).strip("_")


def _people_in_group(groups, group_id: str, factory) -> List[Person]:
    return [
        factory(credit)
        for group in groups or []
        if (group.get("grouping") or {}).get("groupingId") == group_id
        for credit in group.get("credits") or []
    ]


def _parse_directors(result) -> List[Person]:
    return [
        Person.from_directors(edge)
        for group in result or []
        if (group.get("grouping") or {}).get("groupingId") == DIRECTOR_GROUP_ID
        for edge in (group.get("credits") or {}).get("edges") or []
    ]


def _parse_principal_credits_v2_stars(principal_credits_groups) -> List[Person]:
    return _people_in_group(principal_credits_groups, STARS_GROUP_ID, Person.from_cast)[:3]


def _group_credits(nodes) -> Dict[str, List[MovieBriefInfo]]:
    res: Dict[str, List[MovieBriefInfo]] = {}
    for node in nodes or []:
        characters = [c["name"] for c in node.get("characters") or [] if c.get("name")]
        res.setdefault(node["category"]["id"], []).append(
            MovieBriefInfo.from_title(node["title"], characters)
        )
    return res


def _parse_credits_v2(result) -> Dict[str, List[MovieBriefInfo]]:
    """feed credits from the page 'name' to the PersonDetail model"""
    res: Dict[str, List[MovieBriefInfo]] = {}
    for group in result or []:
        grouping = group["grouping"]
        category_id = _credit_group_key(grouping["groupingId"], grouping["text"])
        res.setdefault(category_id, []).extend(
            MovieBriefInfo.from_title(edge["node"]["title"])
            for edge in (group.get("credits") or {}).get("edges") or []
        )
    return res


def _parse_awards(awards_node) -> AwardInfo:
    if not awards_node:
        return AwardInfo(wins=0, nominations=0)
    prestigious = awards_node[2] if len(awards_node) > 2 else None
    return AwardInfo(
        wins=awards_node[0],
        nominations=awards_node[1] if len(awards_node) > 1 else 0,
        prestigious_award={
            "wins": prestigious.get("wins", 0),
            "nominations": prestigious.get("nominations", 0),
            "name": (prestigious.get("award") or {}).get("text", ""),
        }
        if prestigious
        else None,
    )


def _parse_categories(categories) -> Dict[str, List[Person]]:
    res: Dict[str, List[Person]] = {"cast": []}
    for name in newCreditCategoryIdToOldCategoryIdObject.values():
        res[name] = []

    for category in categories or []:
        category_id = _credit_group_key(category["id"], category["name"])
        for item in category["section"]["items"]:
            if item.get("isCast"):
                res["cast"].append(CastMember.from_cast(item))
            else:
                res.setdefault(category_id, []).append(
                    Person.from_category(item, category["name"])
                )
    return res


def _parse_company_credits(categories) -> Dict[str, List[CompanyInfo]]:
    res: Dict[str, List[CompanyInfo]] = {}
    for category in categories or []:
        cat_id = (category.get("category") or {}).get("id")
        if not cat_id:
            continue
        companies = res.setdefault(cat_id, [])
        for imdb_id, name, attributes, countries in _search_list(
            "companyCredits.edges[].node.[company.id,displayableProperty.value.plainText,attributes[].text,countries[].text]",
            category,
        ):
            imdb_id = imdb_id or ""
            short_id = imdb_id.replace("co", "")
            companies.append(
                CompanyInfo(
                    id=short_id,
                    imdb_id=short_id,
                    imdbId=imdb_id,
                    name=name or "",
                    url=f"{COMPANY_URL}{imdb_id}/",
                    attributes=attributes,
                    countries=countries,
                )
            )
    return res


def _credit_item(credit: dict, is_cast: bool) -> dict:
    name = credit["name"]
    roles = _nodes(credit.get("creditedRoles"))
    characters = [c["name"] for role in roles for c in _nodes(role.get("characters"))]
    attributes = [a["text"] for role in roles for a in role.get("attributes") or []]
    return {
        "id": name["id"],
        "rowTitle": (name.get("nameText") or {}).get("text") or "",
        "isCast": is_cast,
        "characters": list(dict.fromkeys(characters)),
        "attributes": " ".join(f"({text})" for text in dict.fromkeys(attributes)),
        "imageProps": {"imageModel": name.get("primaryImage")},
    }


def _credit_category(group: dict) -> dict:
    grouping = group["grouping"]
    is_cast = grouping["groupingId"] == CAST_GROUP_ID
    return {
        "id": grouping["groupingId"],
        "name": grouping["text"],
        "section": {
            "items": [
                _credit_item(credit, is_cast) for credit in _nodes(group.get("credits"))
            ]
        },
    }


def parse_graphql_movie(title: dict) -> Optional[MovieDetail]:
    if not title.get("titleText"):
        return None

    companies: Dict[str, dict] = {
        name: {"category": {"id": name}, "companyCredits": {"edges": []}}
        for name in COMPANY_CATEGORIES
    }
    for company in _nodes(title.get("companyCredits")):
        category = company["category"]
        companies.setdefault(
            category["id"], {"category": category, "companyCredits": {"edges": []}}
        )["companyCredits"]["edges"].append({"node": company})

    detailed = {
        group["grouping"]["groupingId"]: group
        for group in _nodes(title.get("detailedCreditGroupings"))
    }
    episodes = title.get("episodes") or {}
    main = {
        **title,
        "storylineKeywords": {
            "edges": [
                {"node": node["keyword"]["text"]}
                for node in _nodes(title.get("keywords"))
            ]
        },
        "production": companies["production"]["companyCredits"],
        "companyCreditCategories": list(companies.values()),
        "categories": [
            _credit_category(detailed.get(group["grouping"]["groupingId"], group))
            for group in _nodes(title.get("creditGroupings"))
        ],
        "episodes": {
            name: {"edges": ((episodes.get(name) or {}).get("edges") or [])[::-1]}
            for name in ("displayableSeasons", "displayableYears")
        },
    }
    return _build_movie(main, title)


def parse_json_movie(raw_json) -> Optional[MovieDetail]:
    logger.debug("Parsing movie JSON")
    page = jmespath.search("props.pageProps", raw_json) or {}
    main = page.get("mainColumnData")
    if not main:
        logger.warning("'mainColumnData' not found in movie JSON")
        return None
    return _build_movie(main, page.get("aboveTheFoldData") or {})


def _build_movie(main: dict, above: dict) -> MovieDetail:
    imdbId = main["id"]
    imdb_id = imdbId.replace("tt", "")
    kind = jmespath.search("titleType.id", main)

    data: Dict[str, Any] = {
        "imdbId": imdbId,
        "imdb_id": imdb_id,
        "id": imdb_id,
        "url": f"{TITLE_URL}{imdbId}/",
        "kind": kind,
        "title": jmespath.search("originalTitleText.text", above),
        "title_localized": jmespath.search("titleText.text", above),
        "cover_url": jmespath.search("primaryImage.url", above),
        "year": jmespath.search("releaseYear.year", above),
        "year_end": jmespath.search("releaseYear.endYear", above),
    }
    for field, query in _MOVIE_FIELDS.items():
        data[field] = jmespath.search(query, main)
    for field, query in _MOVIE_LIST_FIELDS.items():
        data[field] = _search_list(query, main)
    data["title_akas"] = list(dict.fromkeys(data["title_akas"]))

    data["duration"] = _minutes(jmespath.search("runtime.seconds", above))

    # TODO release_date format with datetime...
    data["release_date"] = _release_date(main.get("releaseDate"))
    data["awards"] = _parse_awards(
        jmespath.search(
            "[wins.total,nominationsExcludeWins.total,prestigiousAwardSummary]", main
        )
    )

    data["worldwide_gross"] = _join(
        jmespath.search("worldwideGross.total.[amount,currency]", main)
    )
    data["production_budget"] = _join(
        jmespath.search("productionBudget.budget.[amount,currency]", main)
    )
    box_office = {
        "opening_weekend": _join(
            jmespath.search("openingWeekendGross.gross.total.[amount,currency]", main)
        ),
        "domestic": _join(jmespath.search("lifetimeGross.total.[amount,currency]", main)),
    }
    data["box_office"] = {k: v for k, v in box_office.items() if v} or None

    data["trailers"] = [
        f"{VIDEO_URL}{video_id}"
        for video_id in _search_list("primaryVideos.edges[].node.id", main)
    ]
    data["aspect_ratios"] = _none_to_string_in_list(
        jmespath.search(
            "technicalSpecifications.aspectRatios.items[].[aspectRatio,attributes[0].text]",
            main,
        )
    )

    data["certificates"] = _certificates_to_dict(
        jmespath.search(
            "certificates.edges[].node.[country.id,country.text,rating,attributes[].text]",
            main,
        )
    )
    mpaa = (
        jmespath.search(
            "certificates.edges[?node.ratingsBody.id=='MPAA'] | [0].node", main
        )
        or {}
    )
    data["mpaa"] = mpaa.get("ratingReason", "")
    data["certificate"] = mpaa.get("rating")

    principal_credits = main.get("principalCreditsV2")
    data["stars"] = _parse_principal_credits_v2_stars(principal_credits)
    data["directors"] = _people_in_group(
        main.get("crewV2"), DIRECTOR_GROUP_ID, Person.from_directors
    ) or _parse_directors(
        jmespath.search("creditGroupings.edges[].node", main)
    )
    data["categories"] = _parse_categories(main.get("categories"))
    data["company_credits"] = _parse_company_credits(
        main.get("companyCreditCategories")
    )

    if kind in SERIES_IDENTIFIERS:
        data["info_series"] = InfoSeries(
            display_years=_search_list(
                "episodes.displayableYears.edges[].node.year", main
            ),
            display_seasons=_search_list(
                "episodes.displayableSeasons.edges[].node.season", main
            ),
            creators=_people_in_group(
                principal_credits, CREATOR_GROUP_ID, Person.from_creators
            ),
        )
        model = TvSeriesDetail
    elif kind in EPISODE_IDENTIFIERS:
        data["info_episode"] = InfoEpisode(
            season_n=jmespath.search("series.episodeNumber.seasonNumber", main),
            episode_n=jmespath.search("series.episodeNumber.episodeNumber", main),
            series_imdbId=jmespath.search("series.series.id", main),
            series_title=jmespath.search("series.series.originalTitleText.text", main),
            series_title_localized=jmespath.search("series.series.titleText.text", main),
        )
        model = TvEpisodeDetail
    else:
        model = MovieDetail

    movie = model.model_validate(data)
    logger.info("Parsed %s %s", kind, imdbId)
    return movie


def parse_json_search(raw_json) -> SearchResult:
    titles = []
    people = []
    for entity in _search_list("data.mainSearch.edges[].node.entity", raw_json):
        typename = entity.get("__typename")
        if typename == "Title":
            titles.append(MovieBriefInfo.from_title(entity))
        elif typename == "Name":
            people.append(Person.from_search(entity))

    logger.info("Parsed search results: %s titles, %s names", len(titles), len(people))
    return SearchResult(titles=titles, names=people)


def parse_json_person_detail(raw_json) -> PersonDetail:
    logger.debug("Parsing person detail JSON")
    page = jmespath.search("props.pageProps", raw_json) or {}
    return _build_person(page.get("mainColumnData") or {}, page.get("aboveTheFold") or {})


def _is_released(credit: dict) -> bool:
    status = credit["title"].get("productionStatus") or {}
    stage = (status.get("currentProductionStage") or {}).get("id")
    return stage in (None, "released")


def parse_graphql_person(name: dict) -> Optional[PersonDetail]:
    if not name.get("nameText"):
        return None

    sections: Dict[str, dict] = {"released": {"edges": []}, "unreleased": {"edges": []}}
    for group in _nodes(name.get("creditGroupings")):
        credits = _nodes(group.get("credits"))
        for section, released in (("released", True), ("unreleased", False)):
            edges = [{"node": c} for c in credits if _is_released(c) is released]
            if edges:
                sections[section]["edges"].append(
                    {"node": {"grouping": group["grouping"], "credits": {"edges": edges}}}
                )
    return _build_person({**name, **sections}, name)


def _build_person(main: dict, above: dict) -> PersonDetail:
    imdbId = above.get("id")
    imdb_id = (main.get("id") or "").replace("nm", "")

    jobs = [
        newCreditCategoryIdToOldCategoryIdObject.get(job, job)
        for job in _search_list(
            "professions[*].professionCategory.linkedCreditCategory.categoryId", main
        )
    ] or _search_list("jobs[].category.id", main)

    person = PersonDetail(
        id=imdb_id,
        imdb_id=imdb_id,
        imdbId=imdbId,
        name=jmespath.search("nameText.text", above),
        url=f"https://www.imdb.com/name/{imdbId}/",
        knownfor=_search_list("knownForFeatureV2.credits[*].title.titleText.text", main)
        or _search_list("knownForFeature.edges[].node.title.titleText.text", main),
        image_url=jmespath.search("primaryImage.url", above),
        bio=jmespath.search("bio.text.plainText", above),
        height=jmespath.search("height.displayableProperty.value.plainText", main),
        primary_profession=_search_list("primaryProfessions[].category.id", above),
        birth_date=jmespath.search("birthDate.date", above),
        birth_place=jmespath.search("birthLocation.text", main),
        death_date=jmespath.search("deathDate.date", above),
        death_place=jmespath.search("deathLocation.text", main),
        death_reason=jmespath.search("deathReason.text", main),
        jobs=jobs,
        credits=_parse_credits_v2(jmespath.search("released.edges[].node", main))
        or _group_credits(
            jmespath.search(
                "releasedPrimaryCredits[].credits[].edges[].node[]", main
            )
        ),
        unreleased_credits=_parse_credits_v2(
            jmespath.search("unreleased.edges[].node", main)
        )
        or _group_credits(
            jmespath.search(
                "unreleasedPrimaryCredits[].credits[].edges[].node[]", main
            )
        ),
    )
    logger.info("Parsed person %s", person.name)
    return person


def parse_json_season_episodes(raw_json) -> SeasonEpisodesList:
    logger.debug("Parsing episodes JSON")
    content = jmespath.search("props.pageProps.contentData", raw_json) or {}
    title = jmespath.search("data.title", content) or {}
    episodes = [
        SeasonEpisode.from_episode_data(episode)
        for episode in _search_list("section.episodes.items", content)
    ]
    logger.info("Parsed %d episodes for season", len(episodes))
    return SeasonEpisodesList(
        series_imdbId=title.get("id"),
        season_number=jmespath.search("section.currentSeason", content),
        top_rating_episode=jmespath.search(
            "episodes.topRated.edges[0].node.ratingsSummary.aggregateRating", title
        ),
        total_series_episodes=jmespath.search("episodes.totalEpisodes.total", title),
        total_series_seasons=len(_search_list("episodes.seasons", title)),
        top_ten_episodes=_dict_votes_(
            jmespath.search(
                "episodes.topTenEpisodes.edges[].[node.id,node.ratingsSummary.aggregateRating,node.ratingsSummary.voteCount]",
                title,
            )
        ),
        episodes=episodes,
    )


def parse_json_bulked_episodes(raw_json) -> List[BulkedEpisode]:
    all_episodes = [
        BulkedEpisode.from_bulked_episode_data(episode)
        for episode in _search_list(
            "props.pageProps.searchResults.titleResults.titleListItems", raw_json
        )
    ]
    logger.info("Parsed %d bulked episodes", len(all_episodes))
    return all_episodes


def parse_graphql_season(title: dict, season, nodes: List[dict]) -> SeasonEpisodesList:
    top_ten = _dict_votes_(
        [
            (
                node["id"],
                (node.get("ratingsSummary") or {}).get("aggregateRating"),
                (node.get("ratingsSummary") or {}).get("voteCount"),
            )
            for node in _nodes(jmespath.search("episodes.topTenEpisodes", title))
        ]
    )
    return SeasonEpisodesList(
        series_imdbId=title["id"],
        season_number=season,
        top_rating_episode=top_ten[0]["rating"] if top_ten else None,
        total_series_episodes=jmespath.search("episodes.totalEpisodes.total", title),
        total_series_seasons=len(_search_list("episodes.seasons", title)),
        top_ten_episodes=top_ten,
        episodes=[SeasonEpisode.from_node(node) for node in nodes],
    )


def parse_graphql_episodes(nodes: List[dict]) -> List[BulkedEpisode]:
    return [BulkedEpisode.from_node(node) for node in nodes]


def parse_awards(nodes: List[dict]) -> List[Award]:
    return [Award.from_node(node) for node in nodes]


def parse_quotes(nodes: List[dict]) -> List[Quote]:
    return [Quote.from_node(node) for node in nodes]


def parse_json_akas(raw_json) -> AkasData:
    logger.debug("Parsing akas JSON")
    akas = [
        AkaInfo.from_data(*aka)
        for aka in _search_list(
            "akas.edges[].node.[title,country.code,country.name,language.code,language.name]",
            raw_json,
        )
    ]
    return AkasData(imdbId=raw_json["id"], akas=akas)


def parse_json_interests(raw_json: dict) -> List[str]:
    return [
        text
        for text in _search_list("interests.edges[].node.primaryText.text", raw_json)
        if text
    ]


def parse_trivia(nodes: List[dict]) -> List[Dict[str, Any]]:
    return [
        {
            "body": jmespath.search("displayableArticle.body.plaidHtml", node),
            "interestScore": node.get("interestScore") or {},
        }
        for node in nodes
    ]


def parse_reviews(nodes: List[dict]) -> List[Dict[str, Any]]:
    return _search_list(
        "[].{spoiler: spoiler, summary: summary.originalText, "
        "text: text.originalText.plaidHtml, authorRating: authorRating, "
        "downVotes: helpfulness.downVotes, upVotes: helpfulness.upVotes}",
        nodes,
    )


def parse_filmography(nodes: List[dict]) -> Dict[str, List[MovieBriefInfo]]:
    return _group_credits(nodes)


def parse_json_parental_guide(raw_json) -> Optional[ParentalGuideList]:
    return ParentalGuideList.from_raw(raw_json.get("parentsGuide"))


def parse_title_media(total: int, nodes: List[dict]) -> TitleMediaGallery:
    items = [
        TitleMediaItem(
            id=node.get("id") or "",
            url=node.get("url") or "",
            caption=(node.get("caption") or {}).get("plainText"),
            width=node.get("width"),
            height=node.get("height"),
            type=node.get("type"),
            copyright=node.get("copyright"),
            names=[Person.from_name(name) for name in node.get("names") or []],
            titles=[MovieBriefInfo.from_title(t) for t in node.get("titles") or []],
        )
        for node in nodes
    ]
    return TitleMediaGallery(total=total, items=items)
