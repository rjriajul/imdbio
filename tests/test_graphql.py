import json
import os
from types import SimpleNamespace

import pytest

import imdbio
from imdbio import services
from imdbio.exceptions import GraphQLError
from imdbio.parsers import CAST_GROUP_ID, OldCategoryIdToNewCategoryIdObject as GROUP_IDS

pytestmark = pytest.mark.usefixtures("default_locale")

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "sample_json_source")


def edges(*nodes):
    return {"edges": [{"node": node} for node in nodes]}


def text(value):
    return {"text": value}


def person(imdb_id, name, **extra):
    return {"id": imdb_id, "nameText": text(name), **extra}


def credit(name, characters=(), attributes=None):
    return {
        "name": name,
        "creditedRoles": edges(
            {
                "attributes": attributes,
                "characters": edges(*({"name": c} for c in characters)),
            }
        ),
    }


def group(group_id, label, *credits):
    return {
        "grouping": {"groupingId": group_id, "text": label},
        "credits": edges(*credits),
    }


@pytest.fixture
def api(monkeypatch):
    calls = []

    def install(*responses):
        queue = list(responses)

        def stub_post(url, headers=None, json=None, proxies=None):
            calls.append(SimpleNamespace(headers=headers, **json))
            body = queue.pop(0)
            if isinstance(body, Exception):
                raise body
            if isinstance(body, int):
                return SimpleNamespace(status_code=body, text="down")
            return SimpleNamespace(status_code=200, json=lambda: {"data": body})

        monkeypatch.setattr(services.niquests, "post", stub_post)
        return calls

    return install


def movie_payload(**overrides):
    return {
        "title": {
            "id": "tt0000042",
            "titleText": text("Locale"),
            "originalTitleText": text("Original"),
            "titleType": {"id": "movie"},
            "releaseYear": {"year": 2001, "endYear": None},
            "runtime": {"seconds": 1041},
            "ratingsSummary": {
                "aggregateRating": 8.1,
                "voteCount": 10,
                "topRanking": {"rank": 16},
            },
            "keywords": edges({"keyword": {"text": text("dystopia")}}),
            "companyCredits": edges(
                {
                    "company": {"id": "co1", "companyText": text("Studio")},
                    "category": {"id": "production"},
                    "countries": None,
                    "attributes": None,
                    "displayableProperty": {"value": {"plainText": "Studio"}},
                }
            ),
            "creditGroupings": edges(
                group(GROUP_IDS["director"], "Directors", {"name": person("nm1", "Dana")}),
                group(CAST_GROUP_ID, "Cast", {"name": person("nm2", "Carl")}),
                group(GROUP_IDS["voice_actor"], "Voice Actors", credit(person("nm3", "V"))),
                group("amzn1.new", "Health and Safety", credit(person("nm4", "H"))),
            ),
            "detailedCreditGroupings": edges(
                group(
                    CAST_GROUP_ID,
                    "Cast",
                    credit(
                        person("nm2", "Carl", primaryImage={"url": "http://pic"}),
                        ["Neo", "Neo", "Smith"],
                        [text("uncredited")],
                    ),
                ),
                group("amzn1.new", "Health and Safety", credit(person("nm4", "H"))),
            ),
            **overrides,
        }
    }


def test_movie_from_api(api):
    calls = api(movie_payload())
    movie = services.get_movie("tt0000042")

    assert (movie.title, movie.title_localized) == ("Original", "Locale")
    assert movie.duration == 17
    assert movie.top_rank == 16
    assert movie.storyline_keywords == ["dystopia"]
    assert movie.production == ["Studio"]
    assert movie.company_credits["production"][0].imdbId == "co1"
    assert [d.name for d in movie.directors] == ["Dana"]
    actor = movie.categories["cast"][0]
    assert actor.characters == ["Neo", "Smith"]
    assert actor.picture_url == "http://pic"
    assert actor.attributes == "(uncredited)"
    assert movie.categories["voice_actor"][0].name == "V"
    assert movie.categories["health_and_safety"][0].name == "H"
    assert calls[0].variables == {"id": "tt0000042"}


def test_series_from_api_lists_newest_season_first(api):
    api(
        movie_payload(
            titleType={"id": "tvSeries"},
            episodes={
                "displayableSeasons": edges({"season": "1"}, {"season": "2"}),
                "displayableYears": edges({"year": 2001}, {"year": 2002}),
            },
        )
    )
    info = services.get_movie("tt0000042").info_series
    assert info.display_seasons == ["2", "1"]
    assert info.display_years == ["2002", "2001"]


def test_unknown_ids_return_none(api):
    api(
        {"title": {"id": "tt99999999", "titleText": None}},
        {"name": {"id": "nm99999999", "nameText": None}},
    )
    assert services.get_movie("tt99999999") is None
    assert services.get_name("nm99999999") is None


def test_person_from_api_separates_unreleased_credits(api):
    def film(imdb_id, stage):
        status = {"currentProductionStage": {"id": stage}} if stage else None
        return {
            "title": {
                "id": imdb_id,
                "titleText": text(imdb_id),
                "productionStatus": status,
            }
        }

    api(
        {
            "name": {
                **person("nm0000007", "Pat"),
                "deathReason": text("old age"),
                "creditGroupings": edges(
                    group(
                        GROUP_IDS["actor"],
                        "Actor",
                        film("tt1", "released"),
                        film("tt2", "filming"),
                        film("tt3", None),
                    )
                ),
            }
        }
    )
    result = services.get_name("nm0000007")
    assert result.name == "Pat"
    assert result.death_reason == "old age"
    assert [t.imdbId for t in result.credits["actor"]] == ["tt1", "tt3"]
    assert [t.imdbId for t in result.unreleased_credits["actor"]] == ["tt2"]


def episode(number, season=1):
    return {
        "id": f"tt{number}",
        "titleText": text(f"Episode {number}"),
        "runtime": {"seconds": 1800},
        "series": {"episodeNumber": {"seasonNumber": season, "episodeNumber": number}},
    }


def page(connection, *nodes, after=None, total=None):
    return {
        **edges(*nodes),
        "total": total,
        "pageInfo": {"hasNextPage": after is not None, "endCursor": after},
        **connection,
    }


def test_season_reads_every_page(api):
    calls = api(
        {"title": {"id": "tt5", "episodes": {"episodes": page({}, episode(1), after="c1")}}},
        {
            "title": {
                "id": "tt5",
                "episodes": {
                    "seasons": [{"number": 1}, {"number": 2}],
                    "totalEpisodes": {"total": 9},
                    "topTenEpisodes": edges(
                        {"id": "tt1", "ratingsSummary": {"aggregateRating": 9.1, "voteCount": 3}}
                    ),
                    "episodes": page({}, episode(2)),
                },
            }
        },
    )
    season = services.get_season_episodes("tt5", 1)
    assert [e.episode for e in season.episodes] == [1, 2]
    assert (season.total_series_episodes, season.total_series_seasons) == (9, 2)
    assert season.top_rating_episode == 9.1
    assert [c.variables["after"] for c in calls] == [None, "c1"]
    assert calls[0].variables["season"] == "1"


def test_unknown_season_holds_episodes_without_a_number(api):
    node = {**episode(1), "series": None}
    calls = api({"title": {"id": "tt5", "episodes": {"episodes": page({}, node)}}})
    season = services.get_season_episodes("tt5", "unknown")
    assert season.season_number == "unknown"
    assert calls[0].variables["season"] == "unknown"
    result = season.episodes[0]
    assert result.episode is None
    assert "S??E??" in str(result)


def test_equal_season_values_share_one_request(api):
    calls = api({"title": {"id": "tt5", "episodes": {"episodes": page({}, episode(1))}}})
    for season in (1.0, "1", 1):
        assert services.get_season_episodes("tt5", season).season_number == 1
    assert [c.variables["season"] for c in calls] == ["1"]


def test_all_episodes_reads_every_page(api):
    api(
        {"title": {"episodes": {"episodes": page({}, episode(1), after="c1")}}},
        {"title": {"episodes": {"episodes": page({}, episode(2))}}},
    )
    result = services.get_all_episodes("tt5")
    assert [e.episode_number for e in result] == [1, 2]
    assert result[0].duration == 1800


def test_title_without_episodes(api):
    api({"title": {"id": "tt5", "episodes": None}}, {"title": {"episodes": None}})
    assert services.get_season_episodes("tt5", 1).episodes == []
    assert services.get_all_episodes("tt5") == []


def test_limit_stops_paging_and_shrinks_the_last_request(api):
    review = {"spoiler": False, "authorRating": 7}
    calls = api(
        {"title": {"reviews": page({}, *[review] * 50, after="c1", total=900)}},
        {"title": {"reviews": page({}, *[review] * 10, after="c2", total=900)}},
    )
    assert len(services.get_reviews("tt5", limit=60)) == 60
    assert [c.variables["first"] for c in calls] == [50, 10]


@pytest.mark.parametrize("limit", [0, -1])
def test_limit_must_be_positive(limit):
    with pytest.raises(ValueError):
        services.get_trivia("tt5", limit=limit)


def test_gallery_reports_total_beyond_the_fetched_items(api):
    image = {"id": "rm1", "url": "http://i", "names": [person("nm1", "A")]}
    api({"title": {"images": page({}, image, after="c1", total=472)}})
    gallery = services.get_media_gallery("tt5", limit=1)
    assert (gallery.total, len(gallery.items)) == (472, 1)
    assert gallery.items[0].names[0].name == "A"


def test_title_and_person_awards(api):
    def award(entities):
        return {
            "isWinner": True,
            "award": {
                "text": "Oscar",
                "event": text("Academy Awards"),
                "eventEdition": {"year": 2000},
            },
            "category": text("Best Editing"),
            "awardedEntities": entities,
        }

    film = {"id": "tt5", "titleText": text("Film")}
    by_title = {
        "titles": [film],
        "secondaryAwardNames": [
            {"name": person("nm1", "Ed"), "note": {"plainText": "(editor)"}}
        ],
    }
    by_name = {"names": [person("nm1", "Ed")], "secondaryAwardTitles": [{"title": film}]}
    calls = api(
        {"title": {"awardNominations": page({}, award(by_title))}},
        {"name": {"awardNominations": page({}, award(by_name))}},
    )
    for imdb_id in ("tt0000005", "https://www.imdb.com/name/nm0000005/?ref_=tt_1"):
        (result,) = services.get_awards(imdb_id)
        assert result.is_winner and result.year == 2000
        assert result.event == "Academy Awards"
        assert [n.name for n in result.nominees] == ["Ed"]
        assert [t.title for t in result.titles] == ["Film"]
    assert services.get_awards("tt0000005")[0].nominees[0].job == "editor"
    assert [c.variables["id"] for c in calls] == ["tt0000005", "nm0000005"]


def test_quotes(api):
    quote = {
        "id": "qt1",
        "isSpoiler": None,
        "interestScore": {"usersVoted": 5, "usersInterested": 4},
        "lines": [
            {
                "text": "Whoa.",
                "stageDirection": "stunned",
                "characters": [{"character": "Neo", "name": person("nm1", "K")}],
            },
            {"text": None, "stageDirection": "silence", "characters": None},
        ],
    }
    api({"title": {"quotes": page({}, quote)}})
    (result,) = services.get_quotes("tt5")
    assert str(result) == "Neo: [stunned] Whoa.\n[silence]"
    assert result.users_voted == 5
    assert result.lines[0].actors[0].imdbId == "nm1"


def test_filmography_roles(api):
    node = {
        "category": {"id": "self"},
        "characters": [{"name": "Self - Host"}],
        "title": {"id": "tt1", "titleText": text("Show")},
    }
    calls = api({"name": {"credits": page({}, node)}}, {"name": {"credits": page({})}})
    films = services.get_filmography("nm1", roles=[imdbio.CreditRole.SELF])
    assert films["self"][0].characters == ["Self - Host"]
    services.get_filmography("nm1")
    assert calls[0].variables["roles"] == ("self",)
    assert "director" in calls[1].variables["roles"]
    assert "self" not in calls[1].variables["roles"]
    assert services.get_filmography("nm1", roles=[]) == {}
    with pytest.raises(ValueError):
        services.get_filmography("nm1", roles=["directr"])


def test_locale_sets_language_and_is_part_of_the_cache_key(api):
    calls = api(movie_payload(), movie_payload())
    services.get_movie("tt0000042", locale="it")
    services.get_movie("tt0000042", locale="fr-ca")
    services.get_movie("tt0000042", locale="it")
    assert [c.headers["x-imdb-user-language"] for c in calls] == ["it-IT", "fr-CA"]
    assert [c.headers["x-imdb-user-country"] for c in calls] == ["IT", "CA"]


def test_clear_all_caches_asks_again(api):
    calls = api(movie_payload(), movie_payload())
    services.get_movie("tt0000042")
    services.get_movie("tt0000042")
    assert len(calls) == 1
    imdbio.clear_all_caches()
    services.get_movie("tt0000042")
    assert len(calls) == 2


def web_page(filename):
    with open(os.path.join(SAMPLE_DIR, filename), encoding="utf-8") as f:
        content = f'<script id="__NEXT_DATA__">{f.read()}</script>'.encode()
    return lambda *args, **kwargs: SimpleNamespace(status_code=200, content=content)


@pytest.mark.parametrize(
    "failure", [503, services.niquests.exceptions.ConnectionError("refused")]
)
def test_web_page_is_used_when_the_api_fails(api, monkeypatch, failure):
    api(failure, failure, failure)
    monkeypatch.setattr(services, "_http_get", web_page("sample_resource.json"))
    assert services.get_movie("tt0133093").title == "The Matrix"
    monkeypatch.setattr(services, "_http_get", web_page("sample_person.json"))
    assert services.get_name("nm0000126").name == "Kevin Costner"
    monkeypatch.setattr(services, "_http_get", web_page("sample_episodes.json"))
    assert len(services.get_season_episodes("tt1520211", 1)) == 6


def serve_page(monkeypatch, props):
    content = json.dumps({"props": {"pageProps": props}})
    body = f'<script id="__NEXT_DATA__">{content}</script>'.encode()
    monkeypatch.setattr(
        services,
        "_http_get",
        lambda *a, **k: SimpleNamespace(status_code=200, content=body),
    )


@pytest.mark.parametrize(
    "call",
    [
        lambda: services.get_movie("tt5"),
        lambda: services.get_name("nm5"),
        lambda: services.get_season_episodes("tt5", 1),
        lambda: services.get_all_episodes("tt5"),
    ],
)
def test_page_without_data_does_not_hide_the_api_error(api, monkeypatch, call):
    api(500)
    serve_page(monkeypatch, {})
    with pytest.raises(GraphQLError) as exc_info:
        call()
    assert isinstance(exc_info.value.__cause__, imdbio.ParseError)


def test_a_cut_episode_page_is_not_taken_as_complete(api, monkeypatch):
    items = [{"titleId": f"tt{n}", "titleText": "E"} for n in range(250)]
    api(500)
    serve_page(monkeypatch, {"searchResults": {"titleResults": {"titleListItems": items}}})
    with pytest.raises(GraphQLError):
        services.get_all_episodes("tt5")


def test_network_failure_is_an_imdbio_error(api):
    api(services.niquests.exceptions.ConnectionError("refused"))
    with pytest.raises(GraphQLError, match="refused"):
        services.get_akas("tt5")


def test_failure_on_a_later_page_uses_the_web_page(api, monkeypatch):
    api({"title": {"episodes": {"episodes": page({}, episode(1), after="c1")}}}, 500)
    items = [{"titleId": "tt9", "titleText": "From page"}]
    serve_page(monkeypatch, {"searchResults": {"titleResults": {"titleListItems": items}}})
    assert [e.title for e in services.get_all_episodes("tt5")] == ["From page"]


def test_title_extras(api):
    calls = api(
        {
            "title": {
                "id": "tt5",
                "interests": edges({"primaryText": text("Cyberpunk")}),
                "akas": edges({"title": "Alias", "country": None, "language": None}),
                "parentsGuide": {
                    "categories": [
                        {
                            "category": {"id": "VIOLENCE", "text": "Violence"},
                            "guideItems": edges({"isSpoiler": True, "text": {"plaidHtml": "x"}}),
                            "severityBreakdown": [{"votedFor": 3, "voteType": "MILD"}],
                        }
                    ]
                },
            }
        }
    )
    assert services.get_all_interests("tt5") == ["Cyberpunk"]
    assert services.get_akas("tt5").akas[0].title == "Alias"
    assert services.get_parental_guide("tt5").summary == {"VIOLENCE": "MILD"}
    assert len(calls) == 1


def test_api_error_is_raised_when_the_web_page_fails_too(api, monkeypatch):
    calls = api(503, movie_payload())
    monkeypatch.setattr(
        services,
        "_http_get",
        lambda *a, **k: SimpleNamespace(status_code=405, text="human check"),
    )
    with pytest.raises(GraphQLError) as exc_info:
        services.get_movie("tt0000042")
    assert exc_info.value.status_code == 503
    assert exc_info.value.__cause__.status_code == 405
    assert services.get_movie("tt0000042").title == "Original"
    assert len(calls) == 2
