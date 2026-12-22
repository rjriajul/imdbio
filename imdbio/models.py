# Based on imdbinfo (https://github.com/tveronesi/imdbinfo)
# Copyright (c) 2025 Tiago Veronesi
# Modifications Copyright (c) 2025 Riajul

from enum import Enum
from typing import Optional, List, Dict, Tuple, Union
from pydantic import BaseModel, Field, field_validator
import logging

from .transformers import _minutes, _release_date

EPISODE_IDENTIFIERS = ("tvEpisode", "podcastEpisode")

SERIES_IDENTIFIERS = ("tvSeries", "tvMiniSeries", "podcastSeries")

logger = logging.getLogger(__name__)


class CreditRole(str, Enum):
    """Credit categories accepted by the ``roles`` filter of ``get_filmography``."""

    ACTOR = "actor"
    ACTRESS = "actress"
    ANIMATION_DEPARTMENT = "animation_department"
    ARCHIVE_FOOTAGE = "archive_footage"
    ARCHIVE_SOUND = "archive_sound"
    ART_DEPARTMENT = "art_department"
    ART_DIRECTOR = "art_director"
    ASSISTANT_DIRECTOR = "assistant_director"
    CAMERA_DEPARTMENT = "camera_department"
    CASTING_DEPARTMENT = "casting_department"
    CASTING_DIRECTOR = "casting_director"
    CINEMATOGRAPHER = "cinematographer"
    COMPOSER = "composer"
    COSTUME_DEPARTMENT = "costume_department"
    COSTUME_DESIGNER = "costume_designer"
    DIRECTOR = "director"
    EDITOR = "editor"
    EDITORIAL_DEPARTMENT = "editorial_department"
    EXECUTIVE = "executive"
    LOCATION_MANAGEMENT = "location_management"
    MAKE_UP_DEPARTMENT = "make_up_department"
    MISCELLANEOUS = "miscellaneous"
    MUSIC_DEPARTMENT = "music_department"
    PRODUCER = "producer"
    PRODUCTION_DEPARTMENT = "production_department"
    PRODUCTION_DESIGNER = "production_designer"
    PRODUCTION_MANAGER = "production_manager"
    PUBLICIST = "publicist"
    SCRIPT_DEPARTMENT = "script_department"
    SELF = "self"
    SET_DECORATOR = "set_decorator"
    SOUND_DEPARTMENT = "sound_department"
    SOUNDTRACK = "soundtrack"
    SPECIAL_EFFECTS = "special_effects"
    STUNT_COORDINATOR = "stunt_coordinator"
    STUNTS = "stunts"
    TALENT_AGENT = "talent_agent"
    THANKS = "thanks"
    TRANSPORTATION_DEPARTMENT = "transportation_department"
    VISUAL_EFFECTS = "visual_effects"
    WRITER = "writer"


DEFAULT_ROLES = tuple(
    role
    for role in CreditRole
    if role
    not in (
        CreditRole.ARCHIVE_FOOTAGE,
        CreditRole.MISCELLANEOUS,
        CreditRole.PRODUCTION_DEPARTMENT,
        CreditRole.SELF,
        CreditRole.THANKS,
    )
)


class Person(BaseModel):
    """person model for directors, cast and search results.
    This model is used to represent a person in the IMDb database.
    It can be used for directors, cast members and search results.
    It contains the basic information about a person such as name, id, imdb_id, imdbId, url and job.
    """

    id: str  # id withouyt 'tt' prefix, e.g. '0133093', same as imdb_id
    imdb_id: str  # id without 'nm' prefix, e.g. '0000126'
    imdbId: str  # id with 'nm' prefix, e.g. 'nm0000126'
    name: str
    url: str
    job: Optional[str] = None

    @classmethod
    def _build(cls, imdbId: str, name: str, job: str, **extra):
        short_id = imdbId.replace("nm", "")
        return cls(
            id=short_id,
            imdb_id=short_id,
            imdbId=imdbId,
            name=name,
            url=f"https://www.imdb.com/name/{imdbId}",
            job=job,
            **extra,
        )

    @classmethod
    def from_name(cls, name: dict, job: str = ""):
        return cls._build(name["id"], (name.get("nameText") or {}).get("text") or "", job)

    @classmethod
    def _from_credit(cls, data: dict, job: str):
        return cls.from_name(data["name"], job)

    @classmethod
    def from_directors(cls, data: dict):
        return cls._from_credit(data.get("node", data), "Director")

    @classmethod
    def from_creators(cls, data: dict):
        return cls._from_credit(data, "Creator")

    @classmethod
    def from_cast(cls, data: dict):
        return cls._from_credit(data, "Cast")

    @classmethod
    def from_search(cls, data: dict):
        professions = [
            (p.get("profession") or {}).get("text")
            for p in data.get("professions") or []
        ]
        return cls._build(
            data["id"], data["nameText"]["text"], ",".join(filter(None, professions))
        )

    @classmethod
    def from_category(cls, data: dict, job: str = ""):
        return cls._build(data["id"], data["rowTitle"], job)

    def __str__(self):
        return f"{self.name} ({self.job})"

    def __repr__(self):
        return f"{self.__class__.__name__}({self.name} - {self.job})"


class SeriesMixin:
    def is_series(self) -> bool:
        """
        Check if this movie title is a series, the main title of a series.
        If True, it means that this is a series, not a movie, not an episode, but the main reference for the series itself, and series details can be found in the self.info_series property.
        """
        return getattr(self, "kind", None) in SERIES_IDENTIFIERS

    def is_episode(self) -> bool:
        """
        Check if this movie title is an episode of a series.
        If True, means that this is the episode of a series and episode details can be found in the self.info_episode property
        """
        return getattr(self, "kind", None) in EPISODE_IDENTIFIERS


class InfoSeries(BaseModel):
    display_years: List[str] = Field(
        default_factory=list
    )  # e.g. ['2013', '2014', '2015']
    display_seasons: List[str] = Field(default_factory=list)  # e.g. ['1', '2', '3']
    creators: List[Person] = Field(
        default_factory=list
    )  # eg. [Person(...), Person(...)]

    @field_validator("display_years", mode="before")
    def filter_years(cls, value):
        if value is None:
            return []
        return [
            str(y) for y in value if y is not None and (
                (isinstance(y, str) and len(y) == 4 and y.isdigit()) or isinstance(y, int)
            )
        ]

    def get_creators(self) -> List[Person]:
        return self.creators or []

    def __str__(self):
        return f"Years: {self.display_years[-1] if self.display_years else ''}-{self.display_years[0] if self.display_years else ''}, Seasons: {len(self.display_seasons)}"


class InfoEpisode(BaseModel):
    season_n: Optional[int] = None
    episode_n: Optional[int] = None
    series_imdbId: Optional[str] = None
    series_title: Optional[str] = None
    series_title_localized: Optional[str] = None

    def __str__(self):
        # print in S01E01 format
        season_str = f"S{self.season_n:02d}" if self.season_n is not None else "S??"
        episode_str = f"E{self.episode_n:02d}" if self.episode_n is not None else "E??"
        return f"{self.series_title} - {season_str}{episode_str} ({self.series_imdbId})"


class CastMember(Person):
    """Cast member model for cast members in a movie.
    This model extends the Person model to include additional information specific to cast members.
    It includes the characters they played in the movie and their picture URL.
    """

    characters: List[str] = Field(default_factory=list)
    picture_url: Optional[str] = None
    attributes: Optional[str] = None  # e.g. '(as John Doe)'

    @classmethod
    def from_cast(cls, data: dict):
        image = (data.get("imageProps") or {}).get("imageModel") or {}
        return cls._build(
            data["id"],
            data["rowTitle"],
            "Cast",
            characters=data.get("characters") or [],
            picture_url=image.get("url"),
            attributes=data.get("attributes", ""),
        )

    def __str__(self):
        return f"{self.name} ({', '.join(self.characters)})"


class CompanyInfo(BaseModel):
    """
    CompanyInfo model for production companies and other companies involved in a movie.
    This model contains basic information about a company such as name, id, imdb_id, imdbId, url, attributes and countries.
    """

    id: str  # id without 'co' prefix, e.g. '0133093', same as imdb_id
    imdb_id: str  # id without 'co' prefix, e.g. '0133093'
    imdbId: str  # id with 'co' prefix, e.g. 'co0133093'
    name: str
    url: str
    attributes: Optional[List[str]] = None
    countries: Optional[List[str]] = None

    def __str__(self):
        return f"{self.name} ({self.imdbId})"


class AwardInfo(BaseModel):
    """Model to group award-related counts for a title.

    Fields:
        wins (Optional[int]): Number of wins.
        nominations (Optional[int]): Number of nominations.
        prestigious_award (Optional[dict]): Details of a prestigious award, if any.
    """

    wins: Optional[int] = None
    nominations: Optional[int] = None
    prestigious_award: Optional[dict] = None

    def __str__(self):
        parts = []
        if self.wins is not None:
            parts.append(f"Wins: {self.wins}")
        if self.nominations is not None:
            parts.append(f"Nominations: {self.nominations}")
        if self.prestigious_award is not None:
            parts.append(
                f"{self.prestigious_award.get('name', 'ND')}: Wins: {self.prestigious_award.get('wins', 0)}, Nominations: {self.prestigious_award.get('nominations', 0)}"
            )
        return ", ".join(parts) if parts else "No awards information"


class MovieDetail(SeriesMixin, BaseModel):
    """MovieDetail model for detailed information about a movie.
    This model contains all the information about a movie such as title, id, imdb_id, imdbId, url, cover_url, plot, release_date, languages, certificates, directors, stars,
    year, duration, country_codes, rating, metacritic_rating, votes, trailers, genres, interests, worldwide_gross, production_budget, storyline_keywords,
    filming_locations, sound_mixes, processes, printed_formats, negative_formats, laboratories, colorations, cameras, aspect_ratios, summaries, synopses,
    production and categories.
    It also includes a field_validator to ensure that certain fields are lists and not None.
    """

    id: str  # id without 'tt' prefix, e.g. '0133093', same as imdb_id
    imdb_id: str  # id without 'tt' prefix, e.g. '0133093'
    imdbId: str  # id with 'tt' prefix, e.g. 'tt0133093'
    title: str
    title_localized: Optional[str] = None
    title_akas: List[str] = Field(default_factory=list)
    kind: Optional[str] = None
    url: str = ""
    cover_url: Optional[str] = None
    plot: Optional[str] = None
    release_date: Optional[str] = None
    languages: List[str] = Field(default_factory=list)
    languages_text: List[str] = Field(default_factory=list)
    certificates: Dict[str, Tuple[str, str]] = Field(default_factory=dict)
    certificate: Optional[str] = None
    mpaa: Optional[str] = None
    directors: List[Person] = Field(default_factory=list)
    stars: List[Person] = Field(default_factory=list)
    year: Optional[int] = None
    year_end: Optional[int] = None
    duration: Optional[int] = None
    country_codes: List[str] = Field(default_factory=list)
    countries: List[str] = Field(default_factory=list)
    rating: Optional[float] = None
    top_rank: Optional[int] = None
    metacritic_rating: Optional[int] = None
    votes: Optional[int] = None
    awards: Optional[AwardInfo] = None
    trailers: List[str] = Field(default_factory=list)
    genres: List[str] = Field(default_factory=list)
    interests: List[str] = Field(default_factory=list)
    worldwide_gross: Optional[str] = None
    production_budget: Optional[str] = None
    storyline_keywords: List[str] = Field(default_factory=list)
    filming_locations: List[str] = Field(default_factory=list)
    sound_mixes: List[str] = Field(default_factory=list)
    processes: List[str] = Field(default_factory=list)
    printed_formats: List[str] = Field(default_factory=list)
    negative_formats: List[str] = Field(default_factory=list)
    laboratories: List[str] = Field(default_factory=list)
    colorations: List[str] = Field(default_factory=list)
    cameras: List[str] = Field(default_factory=list)
    aspect_ratios: List[Tuple[Optional[str], Optional[str]]] = Field(
        default_factory=list
    )
    summaries: List[str] = Field(default_factory=list)
    synopses: List[str] = Field(default_factory=list)
    production: List[str] = Field(default_factory=list)
    categories: Dict[str, List[Union[Person, CastMember]]] = Field(default_factory=dict)
    company_credits: Dict[str, List[CompanyInfo]] = Field(default_factory=dict)
    release_country: Optional[str] = None
    release_country_code: Optional[str] = None
    box_office: Optional[Dict[str, Optional[str]]] = None

    @field_validator(
        "languages",
        "country_codes",
        "genres",
        "languages_text",
        "countries",
        mode="before",
    )
    def none_is_list(cls, value):
        if value is None:
            return []
        return value

    def __str__(self):
        return f"{self.title} ({self.year}) - {self.imdbId} ({self.kind})"


class TvSeriesDetail(MovieDetail):
    info_series: Optional[InfoSeries] = (
        None  # e.g. SeriesInfo(display_years=['2013', '2014', '2015'], display_seasons=['1', '2', '3'])
    )


class TvEpisodeDetail(MovieDetail):
    info_episode: Optional[InfoEpisode] = None  # e.g. SeriesInfo(display_year


class MovieBriefInfo(SeriesMixin, BaseModel):
    """
    MovieBriefInfo model for search results and cast members.
    This model is used to represent a movie in search results and cast members.
    It contains basic information about a movie such as title, id, imdb_id, imdbId, url, cover_url, year, rating and kind.
    It can be used to represent a movie in search results or as part of a cast member's credits.
    It includes class methods to create an instance from search results and cast data.
    """

    id: str  # id withouyt 'tt' prefix, e.g. '0133093', same as imdb_id
    imdb_id: str
    imdbId: str
    title: str
    title_localized: Optional[str] = None
    cover_url: Optional[str] = None
    url: Optional[str] = None
    year: Optional[int] = None
    kind: Optional[str] = None  # e.g. 'movie', 'tvSeries', 'tvSeriesEpisode' ...
    rating: Optional[float] = None  # e.g. 8.7
    duration: Optional[int] = None
    characters: List[str] = Field(default_factory=list)

    @classmethod
    def from_title(cls, data: dict, characters=()):
        imdbId = data["id"]
        short_id = imdbId.replace("tt", "")
        localized = (data.get("titleText") or {}).get("text")
        original = (data.get("originalTitleText") or {}).get("text")

        return cls(
            id=short_id,
            imdb_id=short_id,
            imdbId=imdbId,
            title=original or localized or "",
            title_localized=localized,
            cover_url=(data.get("primaryImage") or {}).get("url"),
            url=f"https://www.imdb.com/title/{imdbId}/",
            year=(data.get("releaseYear") or {}).get("year"),
            kind=(data.get("titleType") or {}).get("id"),
            rating=(data.get("ratingsSummary") or {}).get("aggregateRating"),
            duration=_minutes((data.get("runtime") or {}).get("seconds")),
            characters=list(characters),
        )

    def __str__(self):
        return f"{self.title} ({self.year}) - {self.imdbId} ({self.kind})"

    def __repr__(self):
        return f"{self.__class__.__name__}({self.title} - {self.year} - {self.imdbId} - {self.kind})"


class TitleMediaItem(BaseModel):
    id: str
    url: str
    caption: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    type: Optional[str] = None
    copyright: Optional[str] = None
    names: List[Person] = Field(default_factory=list)
    titles: List[MovieBriefInfo] = Field(default_factory=list)


class TitleMediaGallery(BaseModel):
    total: int = 0
    items: List[TitleMediaItem] = Field(default_factory=list)


class Award(BaseModel):
    """One award win or nomination of a title or a person."""

    event: str = ""
    year: Optional[int] = None
    award: str = ""
    category: Optional[str] = None
    is_winner: bool = False
    nominees: List[Person] = Field(default_factory=list)
    titles: List[MovieBriefInfo] = Field(default_factory=list)
    notes: Optional[str] = None

    @classmethod
    def from_node(cls, node: dict) -> "Award":
        award = node.get("award") or {}
        entities = node.get("awardedEntities") or {}
        result = "Winner" if node.get("isWinner") else "Nominee"
        nominees = [
            Person.from_name(name, result) for name in entities.get("names") or []
        ] or [
            Person.from_name(
                item["name"],
                ((item.get("note") or {}).get("plainText") or result).strip("()"),
            )
            for item in entities.get("secondaryAwardNames") or []
        ]
        titles = entities.get("titles") or [
            item["title"] for item in entities.get("secondaryAwardTitles") or []
        ]
        return cls(
            event=(award.get("event") or {}).get("text") or "",
            year=(award.get("eventEdition") or {}).get("year"),
            award=award.get("text") or "",
            category=(node.get("category") or {}).get("text"),
            is_winner=bool(node.get("isWinner")),
            nominees=nominees,
            titles=[MovieBriefInfo.from_title(title) for title in titles],
            notes=(node.get("notes") or {}).get("plainText"),
        )

    def __str__(self):
        result = "Winner" if self.is_winner else "Nominee"
        category = f" ({self.category})" if self.category else ""
        return f"{self.event} {self.year or ''} - {self.award}{category}: {result}"


class QuoteLine(BaseModel):
    text: Optional[str] = None
    stage_direction: Optional[str] = None
    characters: List[str] = Field(default_factory=list)
    actors: List[Person] = Field(default_factory=list)

    @classmethod
    def from_node(cls, node: dict) -> "QuoteLine":
        speakers = node.get("characters") or []
        return cls(
            text=node.get("text"),
            stage_direction=node.get("stageDirection"),
            characters=[s["character"] for s in speakers if s.get("character")],
            actors=[Person.from_name(s["name"], "Cast") for s in speakers if s.get("name")],
        )

    def __str__(self):
        speakers = ", ".join(self.characters)
        direction = f"[{self.stage_direction}] " if self.stage_direction else ""
        line = f"{direction}{self.text or ''}".strip()
        return f"{speakers}: {line}" if speakers else line


class Quote(BaseModel):
    """A quote from a title, as one or more lines of dialogue."""

    id: str
    lines: List[QuoteLine] = Field(default_factory=list)
    is_spoiler: bool = False
    users_voted: int = 0
    users_interested: int = 0

    @classmethod
    def from_node(cls, node: dict) -> "Quote":
        score = node.get("interestScore") or {}
        return cls(
            id=node["id"],
            lines=[QuoteLine.from_node(line) for line in node.get("lines") or []],
            is_spoiler=bool(node.get("isSpoiler")),
            users_voted=score.get("usersVoted") or 0,
            users_interested=score.get("usersInterested") or 0,
        )

    def __str__(self):
        return "\n".join(map(str, self.lines))


class SearchResult(BaseModel):
    """
    SearchResult model for search results.
    This model contains the results of a search query, including a list of titles and names.
    It is used to represent the results of a search query for movies and people.
    It includes a list of MovieBriefInfo objects for titles and a list of Person objects for names.
    """

    titles: List[MovieBriefInfo] = Field(default_factory=list)
    names: List[Person] = Field(default_factory=list)


class PersonDetail(BaseModel):
    """
    PersonDetail model for detailed information about a person.
    This model contains all the information about a person such as id, imdb_id, imdbId, name, url, knownfor, image_url, bio, height, primary_profession,
    birth_date, birth_place, death_date, death_place, jobs, credits and unreleased_credits.

    """

    id: str  # id without 'nm' prefix, e.g. '0000126', same as imdb_id
    imdb_id: str  # id without 'nm' prefix, e.g. '0000126' same as id
    imdbId: str  # id with 'nm' prefix
    name: str
    url: str
    knownfor: List[str] = Field(default_factory=list)
    image_url: Optional[str] = None
    bio: Optional[str] = None
    height: Optional[str] = None
    primary_profession: List[str] = Field(default_factory=list)
    birth_date: Optional[str] = None
    birth_place: Optional[str] = None
    death_date: Optional[str] = None
    death_place: Optional[str] = None
    death_reason: Optional[str] = None
    jobs: List[str] = Field(default_factory=list)
    credits: Dict[str, List[MovieBriefInfo]] = Field(default_factory=dict)
    unreleased_credits: Dict[str, List[MovieBriefInfo]] = Field(default_factory=dict)

    def __str__(self):
        return f"{self.name} ({', '.join(self.knownfor)})"


def _episode_fields(node: dict) -> dict:
    short_id = node["id"].replace("tt", "")
    ratings = node.get("ratingsSummary") or {}
    return {
        "id": short_id,
        "imdb_id": short_id,
        "imdbId": node["id"],
        "title": (node.get("titleText") or {}).get("text") or "",
        "plot": ((node.get("plot") or {}).get("plotText") or {}).get("plainText") or "",
        "image_url": (node.get("primaryImage") or {}).get("url"),
        "rating": ratings.get("aggregateRating"),
        "votes": ratings.get("voteCount"),
        "year": (node.get("releaseYear") or {}).get("year"),
        "release_date": _release_date(node.get("releaseDate")),
        "kind": (node.get("titleType") or {}).get("id"),
    }


def _episode_number(node: dict) -> dict:
    return (node.get("series") or {}).get("episodeNumber") or {}


class SeasonEpisode(BaseModel):
    id: str  # id without 'tt' prefix, e.g. '1234567'
    imdbId: str
    imdb_id: str
    title: str
    season: Optional[int] = None
    episode: Optional[int] = None
    plot: str
    image_url: Optional[str] = None
    rating: Optional[float] = None
    votes: Optional[int] = None
    year: Optional[int] = None
    release_date: Optional[str] = None
    kind: Optional[str] = None

    @classmethod
    def from_episode_data(cls, data: dict) -> "SeasonEpisode":
        """
        Create a SeasonEpisode instance from episode data dictionary.
        """
        return cls(
            id=data["id"].replace("tt", ""),
            imdbId=data["id"],
            imdb_id=data["id"].replace("tt", ""),
            title=data["titleText"],
            season=data.get("season"),
            episode=data.get("episode"),
            plot=data.get("plot") or "",
            image_url=(data.get("image") or {}).get("url"),
            rating=data.get("aggregateRating"),
            votes=data.get("voteCount"),
            year=data.get("releaseYear"),
            release_date=_release_date(data.get("releaseDate")),
            kind=data.get("type"),
        )

    @classmethod
    def from_node(cls, node: dict) -> "SeasonEpisode":
        number = _episode_number(node)
        return cls(
            **_episode_fields(node),
            season=number.get("seasonNumber"),
            episode=number.get("episodeNumber"),
        )

    def __str__(self):
        season = "??" if self.season is None else f"{self.season:02d}"
        episode = "??" if self.episode is None else f"{self.episode:02d}"
        return f"{self.title} (S{season}E{episode}) - {self.imdbId} ({self.year or 'N/A'}) - {self.kind or 'N/A'}"


class BulkedEpisode(BaseModel):
    id: str  # id without 'tt' prefix, e.g. '1234567'
    imdbId: str
    imdb_id: str
    season_number: Optional[int] = None
    episode_number: Optional[int] = None
    title: str
    plot: str
    image_url: Optional[str] = None
    rating: Optional[float] = None
    votes: Optional[int] = None
    year: Optional[int] = None
    release_date: Optional[str] = None
    kind: Optional[str] = None
    genres: Optional[List[str]] = None
    duration: Optional[int] = None  # Duration in seconds

    @classmethod
    def from_bulked_episode_data(cls, data: dict) -> "BulkedEpisode":
        """
        Create an EpisodeData instance from bulked episode data dictionary.
        This is used when fetching episodes in bulk from a series.
        """
        series = data.get("series") or {}
        ratings = data.get("ratingSummary") or {}
        return cls(
            id=data["titleId"].replace("tt", ""),
            imdbId=data["titleId"],
            imdb_id=data["titleId"].replace("tt", ""),
            season_number=series.get("seasonNumber"),
            episode_number=series.get("episodeNumber"),
            title=data["titleText"],
            genres=data.get("genres") or [],
            plot=data.get("plot") or "",
            image_url=(data.get("primaryImage") or {}).get("url"),
            rating=ratings.get("aggregateRating"),
            votes=ratings.get("voteCount"),
            year=data.get("releaseYear"),
            release_date=_release_date(data.get("releaseDate")),
            kind=(data.get("titleType") or {}).get("id"),
            duration=data.get("runtime"),
        )

    @classmethod
    def from_node(cls, node: dict) -> "BulkedEpisode":
        number = _episode_number(node)
        return cls(
            **_episode_fields(node),
            season_number=number.get("seasonNumber"),
            episode_number=number.get("episodeNumber"),
            genres=[g["text"] for g in (node.get("genres") or {}).get("genres") or []],
            duration=(node.get("runtime") or {}).get("seconds"),
        )

    def __str__(self):
        return f"{self.title} S{str(self.season_number).zfill(2)}-E{str(self.episode_number).zfill(2)}({self.release_date or 'N/A'}) - {self.imdbId} ({self.kind or 'N/A'})"


class SeasonEpisodesList(BaseModel):
    """
    EpisodesList model for a list of episodes.
    This model contains a list of EpisodeInfo objects representing the episodes of a series.
    It can be used to represent the episodes of a series in a specific season.
    """

    series_imdbId: str  # The IMDb ID of the series, e.g. 'tt1234567'
    season_number: Union[int, str] = Field(union_mode="left_to_right")
    top_rating_episode: Optional[float] = None
    total_series_episodes: Optional[int] = (
        None  # Total number of episodes in the series
    )
    total_series_seasons: Optional[int] = None  # Total number of seasons in the series
    top_ten_episodes: Optional[List[dict]] = (
        None  # List of top ten episodes based on rating
    )
    episodes: List[SeasonEpisode] = Field(default_factory=list)

    @property
    def count(self) -> int:
        """
        Count the number of episodes in the list.
        Returns:
            int: The number of episodes in the list.
        """
        return len(self.episodes)

    def __len__(self):
        return len(self.episodes)

    def __getitem__(self, idx):
        return self.episodes[idx]

    def __str__(self):
        return f"Season {self.season_number} of series {self.series_imdbId} has {len(self.episodes)} episodes"


class AkaInfo(BaseModel):
    title: str
    country_code: str
    country_name: str
    language_code: Optional[str] = None
    language_name: Optional[str] = None

    @classmethod
    def from_data(
        self, title, country_code, country_name, language_code=None, language_name=None
    ):
        # if country_code is None, set it to US
        # if country_name is None, set it to United States
        if country_code is None:
            country_code = "US"
        if country_name is None:
            country_name = "United States"
        return AkaInfo(
            title=title,
            country_code=country_code,
            country_name=country_name,
            language_code=language_code,
            language_name=language_name,
        )

    def __str__(self):
        return f"{self.title} ({self.country_name or 'N/A'} - {self.language_name or 'N/A'})"

    def __repr__(self):
        return self.__str__()


class AkasData(BaseModel):
    imdbId: str
    akas: List[AkaInfo]

    def __len__(self):
        return len(self.akas)

    # create a method that when called self['akas'] returns the list of akas, and self[imdbId] returns the imdbId
    def __getitem__(self, item):
        if item == "akas":
            return self.akas
        elif item == "imdbId":
            return self.imdbId
        else:
            raise KeyError(f"Key {item} not found in AkasDataModel")


class ParentalGuideContentDescription(BaseModel):
    is_spoiler: bool = False
    text: str = ""

    @classmethod
    def from_node(cls, node: dict) -> "ParentalGuideContentDescription":
        return cls(
            is_spoiler=node.get("isSpoiler") or False,
            text=(node.get("text") or {}).get("plaidHtml") or "",
        )


class ParentalGuideCategory(BaseModel):
    id: str = ""
    text: str = ""
    content_descriptions: List[ParentalGuideContentDescription] = Field(
        default_factory=list
    )
    severity: str = "NONE"

    @classmethod
    def from_edge(cls, edge: dict) -> "ParentalGuideCategory":
        cat = edge.get("category") or {}
        cat_contents = [
            ParentalGuideContentDescription.from_node(item.get("node") or {})
            for item in (edge.get("guideItems") or {}).get("edges") or []
        ]
        votesfor = 0
        severity = "NONE"
        for tm in edge.get("severityBreakdown") or []:
            votes = tm.get("votedFor") or 0
            if votes > votesfor:
                votesfor = votes
                severity = tm.get("voteType") or "NONE"

        return cls(
            id=cat.get("id") or "",
            text=cat.get("text") or "",
            content_descriptions=cat_contents,
            severity=severity,
        )

    def has_category_texts(self) -> bool:
        """Return True if there are any guide items in this category."""
        return len(self.content_descriptions) > 0

    def category_texts_list(self, spoiler=False) -> List[str]:
        """Return a list of texts from the guide items."""
        return [
            item.text
            for item in self.content_descriptions
            if item.is_spoiler == spoiler
        ]

    def __repr__(self):
        return f"{self.id} - {self.severity} ({len(self.content_descriptions)} descriptions)"

    def __str__(self):
        return self.__repr__()


class ParentalGuideList(BaseModel):
    categories: List[ParentalGuideCategory] = Field(default_factory=list)

    @classmethod
    def from_raw(cls, parental_guide: dict) -> Optional["ParentalGuideList"]:
        if not parental_guide:
            return None
        categories = [
            ParentalGuideCategory.from_edge(edge)
            for edge in parental_guide.get("categories", []) or []
        ]
        return cls(categories=categories)

    @property
    def summary(self) -> dict[str, str]:
        """Return the list of parental guide categories."""
        return {category.id: category.severity for category in self.categories}

    def __str__(self):
        return f"{self.summary}"

    def __repr__(self):
        return self.__str__()
