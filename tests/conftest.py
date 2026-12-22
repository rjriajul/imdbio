import pytest

from imdbio import locale, services


def _no_network(*args, **kwargs):
    raise AssertionError("a test tried to reach the network")


@pytest.fixture(autouse=True)
def isolated_services(monkeypatch, tmp_path):
    services.clear_all_caches()
    monkeypatch.setattr(services, "_http_get", _no_network)
    monkeypatch.setattr(services.niquests, "post", _no_network)
    monkeypatch.setattr(services, "_WAF_COOKIE_FILE", tmp_path / "waf_cookies.json")
    monkeypatch.setattr(services, "_waf_cookies", services._UNSET)
    yield
    services.clear_all_caches()


@pytest.fixture
def default_locale(monkeypatch):
    monkeypatch.setattr(locale, "_configured_locale", None)
