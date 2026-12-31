from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from streamlit.testing.v1 import AppTest

import video_ui
import youtube as yt
from engine import CATALOG
from recipes import dish_video

LAMB = next(r for r in CATALOG if r["name"] == "Lamb Yakhni Pulao")
GOAT = next(r for r in CATALOG if r["name"] == "Khashir Mangsho")


def test_aliases_and_protein_checks(api):
    rejected = ["Super Juicy Steak with Mashed Potatoes", "Potato curry", "Mutton curry",
                "খাসির মাংসের বিরিয়ানি", "Beef Khashir Mangsho", "Chicken goat curry",
                "ঝাল ঝাল খাসির মাথার এই রান্না খাওয়ার পর খাসির মাংস কেনা ভুলে যাবেন / Goat Head Recipe"]
    accepted = ["Bangladeshi goat curry", "Bangladeshi mutton curry", "খাসির মাংস রান্না",
                "খাসির মাংস ভুনা। khasir mangsho vuna recipe Bengali"]
    api.side_effect = batch([video(i, title) for i, title in enumerate(rejected + accepted)])
    assert [v.title for v in yt.find_videos(GOAT, "Bengali", "Any length", "test-only")] == accepted
    assert "খাসির মাংস রান্না" in api.call_args_list[0].kwargs["params"]["q"]
    assert api.call_count == 2


def test_bounded_alternate_and_versioned_cache(api, monkeypatch):
    api.side_effect = batch([video(1, "Steak with potato")]) * 2 + batch([video(2, "Khasir Mangsho")])
    for _ in range(2):
        assert not yt.find_videos(GOAT, "Any", "Any length", "test-only")
    assert api.call_count == 4
    assert "Bangladeshi mutton curry" in api.call_args_list[2].kwargs["params"]["q"]
    monkeypatch.setattr(yt, "RELEVANCE_VERSION", 999)
    assert len(yt.find_videos(GOAT, "Any", "Any length", "test-only")) == 1


def response(items, status=200, reason=None):
    result = Mock(status_code=status)
    result.json.return_value = ({"error": {"errors": [{"reason": reason}]}}
                                if reason else {"items": items})
    return result


def video(index, title="Lamb Yakhni Pulao", duration="PT4M15S", description=""):
    vid = f"mock{index:07}"
    return {
        "id": vid,
        "snippet": {"title": title, "channelTitle": "Test kitchen", "description": description,
                    "thumbnails": {"medium": {"url": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"}}},
        "contentDetails": {"duration": duration},
        "status": {"embeddable": True, "privacyStatus": "public", "uploadStatus": "processed"},
    }


def batch(items):
    return [response([{"id": {"videoId": v["id"]}} for v in items]), response(items[::-1])]


@pytest.fixture(autouse=True)
def api(monkeypatch):
    yt._candidates.clear()
    yt._budget.clear()
    yt.st.session_state.pop("search_times", None)
    request = Mock(side_effect=AssertionError("Unexpected call"))
    monkeypatch.setattr(yt.requests, "get", request)
    yield request
    yt._candidates.clear()


def test_quota_limits_and_expiry():
    budget = yt.SearchBudget()
    session = {}
    for _ in range(6):
        budget.reserve(session, 0)
    with pytest.raises(yt.VideoError, match="Too many"):
        budget.reserve(session, 1)
    for _ in range(9):
        budget.reserve({}, 1)
    with pytest.raises(yt.VideoError, match="Too many"):
        budget.reserve({}, 2)
    budget.reserve(session, 61)
    for i in range(74):
        budget.reserve({}, 120 + 61 * i)
    with pytest.raises(yt.VideoError, match="daily"):
        budget.reserve({}, 7000)
    budget.reserve({}, 86401)


def test_cached_search_does_not_consume_budget(api):
    api.side_effect = batch([video(1)])
    assert find() == find()
    assert len(yt._budget().requests) == 1
    assert api.call_count == 2


def find(language="English", preference="Any length"):
    return yt.find_videos(LAMB, language, preference, "test-only")


def test_search_request_and_cache(api):
    items = [video(i) for i in range(9)]
    api.side_effect = batch(items)
    hits = find()
    assert len(hits) == 5
    assert [v.id for v in hits] == [v["id"] for v in items[:5]]
    assert hits[0].channel == "Test kitchen" and hits[0].duration == "4:15"
    assert hits[0].thumbnail == items[0]["snippet"]["thumbnails"]["medium"]["url"]
    assert hits[0].watch_url.endswith("watch?v=" + items[0]["id"])
    assert find() == hits
    assert api.call_count == 2
    search, details = api.call_args_list
    assert search.args[0].endswith("/search") and details.args[0].endswith("/videos")
    for call in (search, details):
        assert call.kwargs["headers"]["X-Goog-Api-Key"] == "test-only"
        assert "test-only" not in str(call.kwargs["params"]) and not call.kwargs["allow_redirects"]
        assert call.kwargs["timeout"]
    params = search.kwargs["params"]
    assert "videoDuration" not in params
    assert params["relevanceLanguage"] == "en"
    assert params["videoEmbeddable"] == "true" and params["type"] == "video"
    for word in ("Pakistani", "Lamb Yakhni Pulao", "English", "rice", "-chicken", "-beef"):
        assert word in params["q"]
    assert details.kwargs["params"]["id"] == ",".join(v["id"] for v in items)


def test_language_and_short_cache_keys(api):
    api.side_effect = batch([video(1, duration="PT3M")]) * 3
    assert find("Bengali") and find("Urdu") and find("Urdu", "Short videos")
    assert find("Urdu", "Short videos")
    assert api.call_count == 6
    assert api.call_args_list[0].kwargs["params"]["relevanceLanguage"] == "bn"
    params = api.call_args_list[-2].kwargs["params"]
    assert params["relevanceLanguage"] == "ur" and params["videoDuration"] == "short"
    assert "#shorts" not in params["q"]


@pytest.mark.parametrize("value, seconds", [
    ("PT59S", 59), ("PT1H2M3S", 3723), ("P1DT1H", 90000), ("P1D", 86400),
    ("PT0S", 0), ("live", 0), ("PT", 0), (None, 0),
])
def test_duration(value, seconds):
    assert yt.duration_seconds(value) == seconds


@pytest.mark.parametrize("duration, expected", [
    ("PT2M59S", [179]), ("PT3M", [180]), ("PT3M1S", []),
])
def test_boundaries(api, duration, expected):
    api.side_effect = batch([video(1, duration=duration)])
    assert [v.seconds for v in find(preference="Short videos")] == expected


def test_any_length_has_no_upper_limit(api):
    api.side_effect = batch([video(1, duration="PT3M1S"), video(2, duration="PT2H")])
    assert [v.seconds for v in find()] == [181, 7200]


def test_preference_options_and_reset():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    preference = app.button_group(key="Video preference")
    assert preference.options == ["Any length", "Short videos"]
    assert preference.value == "Any length"
    preference.select("Short videos").run()
    assert app.button_group(key="Video preference").value == "Short videos"
    app.button_group(key="Video preference").select("Any length").run()
    assert app.button_group(key="Video preference").value == "Any length"
    app.button_group(key="Video preference").select("Short videos").run()
    app.button(key="reset").click().run()
    assert app.button_group(key="Video preference").value == "Any length"


def test_incompatible_and_unavailable(api):
    items = [video(1, "CHICKEN pulao"), video(2, description="Beef pulao"),
             video(3, "চিকেন পোলাও"), video(4, "چکن پلاؤ"), video(5), video(6), video(7),
             video(8), video(9), video(10), video(11, duration="PT1H1S")]
    items[4]["status"]["embeddable"] = False
    items[5]["status"]["privacyStatus"] = "private"
    items[6]["snippet"]["liveBroadcastContent"] = "upcoming"
    items[7]["snippet"]["thumbnails"]["medium"]["url"] = "https://example.org/mock.png"
    items[8]["contentDetails"]["contentRating"] = {"ytRating": "ytAgeRestricted"}
    del items[9]["snippet"]
    api.side_effect = batch(items)
    hits = find()
    assert len(hits) == 1 and hits[0].duration == "1:00:01"


def test_missing_ids_and_empty_results(api):
    api.side_effect = [response([{"id": {}}, {"id": {"videoId": "../bad"}}])]
    assert find() == find() == []
    assert api.call_count == 1


@pytest.mark.parametrize("problem, message", [
    (requests.Timeout("test-only"), "reach"),
    (requests.ConnectionError("test-only"), "reach"),
    (response([], 403, "quotaExceeded"), "limit"),
    (response([], 429), "limit"),
    (response([], 403, "keyInvalid"), "unavailable"),
    (response([], 503), "unavailable"),
    (Mock(status_code=200, json=Mock(return_value={})), "unexpected"),
])
def test_api_errors_are_safe_and_not_cached(api, problem, message):
    api.side_effect = [problem, response([])]
    with pytest.raises(yt.VideoError, match=message) as caught:
        find()
    assert "test-only" not in str(caught.value)
    assert find() == []


def test_batch_error(api):
    api.side_effect = [response([{"id": {"videoId": "mock0000001"}}]), response([], 403, "dailyLimitExceeded")]
    with pytest.raises(yt.VideoError, match="limit"):
        find()


def test_keyless_dialog_and_fallback(api, monkeypatch):
    monkeypatch.setattr(video_ui, "read_api_key", lambda: "")
    assert yt.find_videos(LAMB, "English", "Any length", "") == []
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    app.text_input(key="entry").set_value("lamb, rice")
    app.button(key="add").click().run()
    app.selectbox(key="Cuisine").select("Pakistani").run()
    app.button_group(key="Video preference").select("Short videos").run()
    app.button(key="browse_Lamb Yakhni Pulao").click().run()
    assert not app.exception and any("configured" in x.value for x in app.info)
    link = next(x.proto for x in app.get("link_button") if x.proto.label == "Search on YouTube")
    assert link.url == dish_video(LAMB, "Any", "Short videos")
    assert "up to 3 minutes" in parse_qs(urlsplit(link.url).query)["search_query"][0]
    assert app.session_state["items"] == ["lamb", "rice"]
    assert app.session_state["Cuisine"] == "Pakistani"
    api.assert_not_called()


def test_no_calls_before_consent(api, monkeypatch):
    monkeypatch.setattr(video_ui, "read_api_key", lambda: "test-only")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    app.button(key="browse_Bhuna Khichuri").click().run()
    assert not app.exception
    assert any("I agree" in b.label for b in app.button)
    assert not app.get("iframe")
    api.assert_not_called()


def test_browse_select_and_return_without_more_api_calls(api, monkeypatch):
    monkeypatch.setattr(video_ui, "read_api_key", lambda: "test-only")
    api.side_effect = batch([video(i) for i in range(5)])
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
    app.session_state["youtube_consent"] = True
    app.run()
    api.assert_not_called()
    app.text_input(key="entry").set_value("rice, lamb")
    app.button(key="add").click().run()
    app.button(key="browse_Lamb Yakhni Pulao").click().run()
    assert not app.exception and not app.get("iframe")
    assert len([b for b in app.button if b.label == "Select video"]) == 5
    assert api.call_count == 2
    # AppTest reruns the whole page instead of simulating a dialog fragment.
    # Test the same result component independently to exercise its callbacks.
    def display():
        import streamlit as st
        from video_ui import results
        results(st.session_state["videos"])

    panel = AppTest.from_function(display)
    panel.session_state["videos"] = find("Any")
    panel.run()
    panel.button(key="select_mock0000002").click().run()
    src = urlsplit(panel.get("iframe")[0].proto.src)
    assert src.hostname == "www.youtube-nocookie.com" and src.path == "/embed/mock0000002"
    assert parse_qs(src.query)["autoplay"] == ["0"]
    assert panel.get("link_button")[0].proto.url == "https://www.youtube.com/watch?v=mock0000002"
    next(b for b in panel.button if b.label == "Back to videos").click().run()
    assert not panel.get("iframe") and api.call_count == 2


@pytest.mark.parametrize("failure", [response([], 403, "quotaExceeded"), response([])])
def test_fallback_on_failure_or_empty(api, monkeypatch, failure):
    monkeypatch.setattr(video_ui, "read_api_key", lambda: "test-only")
    api.side_effect = [failure]
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20)
    app.session_state["youtube_consent"] = True
    app.run()
    app.button(key="browse_Bhuna Khichuri").click().run()
    assert not app.exception and (app.warning or app.info)
    assert not app.get("iframe")
    assert any(x.proto.label == "Search on YouTube" for x in app.get("link_button"))
