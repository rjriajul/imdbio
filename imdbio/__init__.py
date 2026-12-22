# Based on imdbinfo (https://github.com/tveronesi/imdbinfo)
# Copyright (c) 2025 Tiago Veronesi
# Modifications Copyright (c) 2025 Riajul

import logging
from importlib.metadata import PackageNotFoundError, version

from .services import (
    get_movie,
    search_title,
    get_name,
    get_episodes,
    get_all_episodes,
    get_season_episodes,
    get_akas,
    get_reviews,
    get_trivia,
    get_parental_guide,
    get_filmography,
    get_all_interests,
    get_media_gallery,
    get_awards,
    get_quotes,
    clear_all_caches,
    TitleType,
)
from .proxy import (
    set_proxy,
    get_proxy,
)
from .models import (
    Award,
    CreditRole,
    Quote,
    TitleMediaGallery,
    TitleMediaItem,
)
from .exceptions import (
    ImdbioError,
    HTTPError,
    WAFError,
    GraphQLError,
    ParseError,
)

try:
    __version__ = version("imdbio")
except PackageNotFoundError:
    __version__ = "unknown"

__all__ = [
    "__version__",
    "get_movie",
    "search_title",
    "get_name",
    "get_episodes",
    "get_all_episodes",
    "get_season_episodes",
    "get_akas",
    "get_reviews",
    "get_trivia",
    "get_parental_guide",
    "get_filmography",
    "get_all_interests",
    "get_media_gallery",
    "get_awards",
    "get_quotes",
    "clear_all_caches",
    "Award",
    "CreditRole",
    "Quote",
    "TitleMediaGallery",
    "TitleMediaItem",
    "TitleType",
    # exceptions
    "ImdbioError",
    "HTTPError",
    "WAFError",
    "GraphQLError",
    "ParseError",
    # proxy
    "set_proxy",
    "get_proxy",
]

# setup library logging
logging.getLogger(__name__).addHandler(logging.NullHandler())
