from pathlib import Path
import re
from urllib.parse import urljoin
from streamlit.testing.v1 import AppTest


def test_home_assets_follow_cloud_mount():
    root = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(str(root / "app.py"), default_timeout=20).run()
    html = "\n".join(block.proto.body for block in app.get("html"))
    assets = re.findall(r"""(?:url\(['"]?|src=")(/?app/static/[^'")]+)""", html)
    assert "app/static/feast.webp" in assets
    assert len([a for a in assets if a.endswith(".webp")]) == 1 + 4 + 9 + 6
    assert len([a for a in assets if a.endswith(".woff2")]) == 4
    for path in assets:
        assert urljoin("/~/+/", path).startswith("/~/+/app/static/")
        assert (root / path.removeprefix("app/")).is_file()


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def test_discovery_navigation():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    assert app.session_state["page"] == "Home"
    assert {b.label for b in app.button if (b.key or "").startswith("nav_")} == {
        "Home", "Recipes", "Favourites", "Settings"
    }
    assert app.selectbox(key="Meal type").value == "Any"
    assert app.button(key="open_Bhuna Khichuri")
    app.button(key="meals_1").click().run()
    assert app.session_state["page"] == "Recipes"
    assert app.selectbox(key="Meal type").value == "Main Meal"
    click(app, "Home")
    app.button(key="cuisines_0").click().run()
    assert app.selectbox(key="Cuisine").value == "Bangladeshi"
    app.text_input(key="entry").set_value("rice, goat")
    click(app, "Find recipes")
    assert app.button(key="open_Khashir Tehari")
    click(app, "Surprise Me")
    pick = app.session_state["pick"]
    click(app, "Home")
    click(app, "Recipes")
    assert app.session_state["items"] == ["rice", "goat"]
    assert app.session_state["pick"] == pick
    assert app.selectbox(key="Meal type").value == "Main Meal"
    assert app.selectbox(key="Cuisine").value == "Bangladeshi"
    app.button(key="clear_Meal type").click().run()
    assert app.selectbox(key="Meal type").value == "Any"
    assert app.selectbox(key="Cuisine").value == "Bangladeshi"


def test_flow():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
    click(app, "Find recipes")
    assert app.warning
    app.text_input(key="entry").set_value("Rice, ডাল, rice")
    click(app, "Add")
    assert app.session_state["items"] == ["Rice", "ডাল"]
    app.selectbox(key="Cuisine").select("Indian").run()
    app.text_input(key="entry").set_value("eggs")
    click(app, "Find recipes")
    assert app.session_state["show_links"]
    assert app.session_state["items"][-1] == "eggs"
    click(app, "Rice")
    assert not app.session_state["show_links"]
    click(app, "Reset")
    assert app.selectbox(key="Cuisine").value == "Any"
    assert app.session_state["items"] == ["ডাল", "eggs"]
    click(app, "Clear all")
    assert app.session_state["items"] == []


def test_autocomplete_ready_and_reset():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
    app.selectbox(key="autocomplete").select("ডাল").run()
    assert app.button(key="remove_0").label == "ডাল"
    app.radio(key="Matching").set_value("Only recipes I can make now").run()
    assert app.radio(key="Matching").value == "Only recipes I can make now"
    assert [b.key for b in app.button if b.label == "View Recipe"] == ["open_Masoor Dal"]
    click(app, "Reset")
    assert app.radio(key="Matching").value == "Include recipes with missing ingredients"
    assert not app.checkbox
    assert not app.exception


def test_surprise_and_empty_results():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
    app.selectbox(key="Cuisine").select("Italian").run()
    app.selectbox(key="Meal type").select("Breakfast").run()
    click(app, "Surprise Me")
    assert [b.key for b in app.button if b.label == "View Recipe"] == ["open_Spinach Frittata"]
    app.text_input(key="entry").set_value("mango")
    click(app, "Find recipes")
    assert app.info and not any(b.label == "View Recipe" for b in app.button)


def test_apply_panel_with_and_without_ingredients():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20).run()
    app.selectbox(key="Cuisine").select("Indian").run()
    app.button(key="apply").click().run()
    assert app.session_state["page"] == "Recipes" and not app.warning
    app.text_input(key="entry").set_value("rice, fish")
    app.button(key="apply").click().run()
    assert app.button(key="open_Fish Biryani")
    app.radio(key="Matching").set_value("Only recipes I can make now").run()
    assert [b.key for b in app.button if b.label == "View Recipe"] == ["open_Fish Pulao"]
    app.button(key="reset").click().run()
    assert app.button(key="open_Fish Biryani") and not app.exception
