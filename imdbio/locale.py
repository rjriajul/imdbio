# Based on imdbinfo (https://github.com/tveronesi/imdbinfo)
# Copyright (c) 2025 Tiago Veronesi
# Modifications Copyright (c) 2025 Riajul

import logging

logger = logging.getLogger(__name__)

SUPPORTED_LOCALES = ("en", "fr-ca", "fr", "hi", "de", "it", "es", "pt", "es-es")
LOCALE_TO_COUNTRY_CODE = {
    "en": "EN",
    "fr-ca": "CA",
    "fr": "FR",
    "hi": "IN",
    "de": "DE",
    "it": "IT",
    "es": "ES",
    "pt": "PT",
    "es-es": "ES",
}
LOCALE_TO_LANGUAGE_TAG = {
    "en": "en-US",
    "fr-ca": "fr-CA",
    "fr": "fr-FR",
    "hi": "hi-IN",
    "de": "de-DE",
    "it": "it-IT",
    "es": "es-ES",
    "pt": "pt-BR",
    "es-es": "es-ES",
}
DEFAULT_LOCALE = "en"
_configured_locale = None


def set_locale(locale: str):
    global _configured_locale
    # accept only a single supported locale string
    if not isinstance(locale, str):
        logger.warning(
            "Invalid locale type: %r. Locale must be a string. Falling back to default '%s'.",
            locale,
            DEFAULT_LOCALE,
        )
        _configured_locale = DEFAULT_LOCALE
        return

    lcl = locale.strip()
    if lcl not in SUPPORTED_LOCALES:
        logger.warning(
            "Locale '%s' is not supported. Falling back to default '%s'.",
            lcl,
            DEFAULT_LOCALE,
        )
        _configured_locale = DEFAULT_LOCALE
        return

    _configured_locale = lcl


def _normalize_locale(lcl: str):
    if lcl == "" or lcl in SUPPORTED_LOCALES:
        return lcl if lcl else DEFAULT_LOCALE
    logger.warning("Locale '%s' is not supported. Using '%s'", lcl, DEFAULT_LOCALE)
    return DEFAULT_LOCALE


def get_locale():
    return _retrieve_url_lang()


def _retrieve_url_lang(locale=None):
    lcl = locale if locale is not None else (_configured_locale or DEFAULT_LOCALE)
    lcl = _normalize_locale(lcl)
    return "" if lcl == DEFAULT_LOCALE else lcl


def _get_country_code_from_lang_locale(locale=None):
    lcl = locale if locale is not None else (_configured_locale or DEFAULT_LOCALE)
    lcl = _normalize_locale(lcl)
    return LOCALE_TO_COUNTRY_CODE.get(lcl, LOCALE_TO_COUNTRY_CODE[DEFAULT_LOCALE])


def _get_language_tag(locale=None):
    lcl = locale if locale is not None else (_configured_locale or DEFAULT_LOCALE)
    return LOCALE_TO_LANGUAGE_TAG[_normalize_locale(lcl)]
