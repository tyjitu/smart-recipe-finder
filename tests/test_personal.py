from pathlib import Path
from streamlit.testing.v1 import AppTest

from personal import clean_profile, DEFAULTS


def test_validate_storage():
    assert clean_profile(None) == clean_profile([])
    assert clean_profile({"recipes": {}, "videos": 42, "preferences": "x"}) == clean_profile()
    data = clean_profile({
        "recipes": ["Bhuna Khichuri", "x", {}, "Bhuna Khichuri"],
        "videos": {"mock0000001": "Bhuna Khichuri", "bad link": "Bhuna Khichuri",
                   "mock0000002": "invalid"},
        "preferences": {"Cuisine": "Thai", "Recipe language": "invalid", "Video preference": []},
        "key": "never persisted",
    })
    assert data == {"recipes": ["Bhuna Khichuri"], "videos": {"mock0000001": "Bhuna Khichuri"},
                    "preferences": {**DEFAULTS, "Cuisine": "Thai"}}


def launch():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    assert not app.exception
    return app


def press(app, key):
    app.button(key=key).click().run()
    assert not app.exception


def test_favourite_reload_and_remove(browser_store):
    app = launch()
    press(app, "save_card_Bhuna Khichuri")
    assert browser_store["recipes"] == ["Bhuna Khichuri"]
    app = launch()
    press(app, "nav_Favourites")
    assert app.button(key="open_Bhuna Khichuri")
    press(app, "save_card_Bhuna Khichuri")
    assert not browser_store["recipes"]
    assert len(app.info) == 2


def test_settings_persistence_and_clear(browser_store):
    app = launch()
    press(app, "save_card_Bhuna Khichuri")
    press(app, "nav_Settings")
    app.selectbox(key="pref_Cuisine").select("Indian")
    app.selectbox(key="pref_Recipe language").select("Bengali")
    app.button_group(key="pref_Video preference").select("Short videos")
    press(app, "save_prefs")
    app = launch()
    assert app.selectbox(key="Cuisine").value == "Indian"
    assert app.selectbox(key="Recipe language").value == "Bengali"
    assert app.button_group(key="Video preference").value == "Short videos"
    press(app, "nav_Settings")
    press(app, "clear_saved")
    press(app, "cancel_clear")
    assert browser_store["recipes"]
    press(app, "clear_saved")
    press(app, "confirm_clear")
    assert not browser_store["recipes"] and browser_store["preferences"]["Cuisine"] == "Indian"
    press(app, "reset_prefs")
    assert browser_store["preferences"] == DEFAULTS


def test_video_bookmark_idempotent(browser_store):
    def save_twice():
        import streamlit as st
        from personal import set_saved, sync_storage
        sync_storage()
        for _ in range(2):
            set_saved("Bhuna Khichuri", True, "mock0000001")
        sync_storage(dialog=True)
    panel = AppTest.from_function(save_twice).run()
    assert not panel.exception
    assert browser_store["videos"] == {"mock0000001": "Bhuna Khichuri"}
    app = launch()
    press(app, "nav_Favourites")
    assert app.get("link_button")[0].proto.url == "https://www.youtube.com/watch?v=mock0000001"
    press(app, "save_bookmark_mock0000001")
    assert not browser_store["videos"]
