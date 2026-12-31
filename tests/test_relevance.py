from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from streamlit.testing.v1 import AppTest

from engine import CATALOG, MEAT_AND_SEAFOOD, match, recommend, surprise_pool


def test_ingredient_roles():
    for recipe in CATALOG:
        primary, secondary = set(recipe["primary"]), set(recipe["secondary"])
        assert primary and primary.isdisjoint(secondary)
        assert primary | secondary == set(recipe["required"])
        assert secondary.isdisjoint(MEAT_AND_SEAFOOD)
        if secondary:
            assert not recommend(secondary, catalog=[recipe])


@pytest.mark.parametrize("items, protein, top", [
    (["rice", "lamb"], "lamb", "Lamb Mandi"),
    (["chicken", "potatoes"], "chicken", "Murgir Jhol"),
    (["মাছ", "টমেটো"], "fish", "Macher Bhuna"),
    (["noodles", "prawns"], "shrimp", "Shrimp Pad Thai"),
    (["noodles", "beef"], "beef", "Black Pepper Beef Noodles"),
    (["খাসির মাংস", "potatoes"], "goat", "Khashir Mangsho"),
    (["mutton", "yoghurt"], "mutton", "Mutton Rogan Josh"),
])
def test_protein_relevance(items, protein, top):
    hits = recommend(items)
    assert hits[0].recipe["name"] == top
    assert all(protein in h.primary_matches for h in hits)
    assert all(len(h.available) == 2 for h in surprise_pool(hits))


def test_secondary_ingredients_and_pakistani_ranking():
    items = ["rice", "lamb"]
    hits = recommend(items, cuisine="Pakistani")
    assert [(h.recipe["name"], h.percent, h.missing) for h in hits] == [
        ("Lamb Yakhni Pulao", 67, ["onion"]),
        ("Lamb Biryani", 40, ["onion", "yogurt", "tomato"]),
    ]
    assert not recommend(items, cuisine="Pakistani", only_ready=True)
    assert not recommend(items, cuisine="Chinese")
    assert not recommend(["onion"])
    assert not recommend(["lamb", "potato"], cuisine="Bangladeshi")


def test_multiple_proteins_and_full_matches_first():
    hits = recommend(["lamb", "rice", "chicken", "onion"], cuisine="Pakistani")
    assert {h.recipe["name"] for h in hits[:2]} == {"Lamb Yakhni Pulao", "Chicken Yakhni Pulao"}
    assert all(h.percent == 100 for h in hits[:2])
    assert all(h.missing for h in hits[2:])
    assert all(h.primary_matches & {"lamb", "chicken"} for h in hits)
    assert surprise_pool(hits) == hits[:2]
    assert surprise_pool([]) == []


def test_other_proteins_and_swaps():
    assert [h.recipe["name"] for h in recommend(["ground lamb", "potato", "onion"])] == ["Patlican Kebabi"]
    assert not recommend(["crab", "rice"])
    assert not recommend(["rice"], cuisine="Chinese")
    assert not recommend(["onion", "tomato"], catalog=[
        r for r in CATALOG if r["name"] in ("Dim Bhuna", "Chicken Karahi")
    ])
    keema = next(r for r in CATALOG if r["name"] == "Aloo Keema")
    assert not match(keema, ["ground lamb"]).swaps
    assert all(not h.missing for h in surprise_pool(recommend(["spinach", "tofu"])))


def test_no_match_search_and_simplified_filters():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
    assert {s.label.split(": ")[-1] for s in app.selectbox} == {
        "Cuisine", "Meal type", "Difficulty", "Recipe language",
        "Ingredient autocomplete",
    }
    app.selectbox(key="Cuisine").select("Chinese").run()
    app.text_input(key="entry").set_value("চাল, lamb & herbs, lamb")
    app.button(key="add").click().run()
    assert not app.exception and "No suitable recipes" in app.info[0].value
    assert not [b for b in app.button if b.label == "View Recipe"]
    link = urlsplit(app.get("link_button")[0].proto.url)
    assert link.hostname == "www.youtube.com"
    assert parse_qs(link.query)["search_query"] == ["Chinese চাল lamb & herbs lamb recipe"]


def test_surprise_button_respects_ingredients():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15).run()
    app.selectbox(key="Cuisine").select("Pakistani").run()
    app.text_input(key="entry").set_value("rice, lamb")
    next(b for b in app.button if b.label == "Surprise Me").click().run()
    assert not app.exception
    buttons = [b.key for b in app.button if b.label == "View Recipe"]
    assert len(buttons) == 1 and buttons[0] in {"open_Lamb Yakhni Pulao", "open_Lamb Biryani"}
