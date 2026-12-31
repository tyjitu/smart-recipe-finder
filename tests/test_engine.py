from itertools import combinations
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image

from engine import ALIASES, CATALOG, match, normalize, recommend, unique_names
from recipes import FILTERS, dish_video


def test_catalog():
    assert 100 <= len(CATALOG) <= 200
    assert len({r["name"] for r in CATALOG}) == len(CATALOG)
    assert len({tuple(r["instructions"]) for r in CATALOG}) == len(CATALOG)
    for r in CATALOG:
        assert r["meals"] and set(r["meals"]) <= set(FILTERS["Meal type"][1:])
        assert r["cuisine"] and r["servings"] > 0 and r["minutes"] > 0
        assert r["difficulty"] in {"Easy", "Medium", "Hard"}
        assert len(r["instructions"]) >= 3 and all(r["instructions"])
        assert r["required"] and set(r["required"]) <= ALIASES.keys()
        assert not set(r["required"]).intersection(r["optional"] + r["spices"])
        assert len(set(r["required"])) == len(r["required"])
        assert all(normalize(x) == x for x in r["required"])
        assert list(r["amounts"]) == r["required"] and all(r["amounts"].values())
        assert len(r["seasoning"]) == len(r["spices"])
        assert set(r.get("varieties", {})) <= set(r["required"])
        assert any(any("ঀ" <= c <= "৿" for c in alias) for alias in r["aliases"])


def test_main_meal_coverage():
    assert FILTERS["Meal type"] == ("Any", "Breakfast", "Main Meal", "Snacks", "Dessert")
    for cuisine, protein, expected in [
        ("Bangladeshi", "goat", ["Khashir Tehari", "Mutton Bhuna Khichuri", "Kacchi Biryani"]),
        ("Indian", "fish", ["Fish Pulao", "Fish Biryani"]),
    ]:
        hits = recommend(["rice", protein], cuisine=cuisine, meal="Main Meal")
        assert [h.recipe["name"] for h in hits[:len(expected)]] == expected
    assert normalize("goat mutton") == "goat" != normalize("mutton")
    for meal in ("Breakfast", "Main Meal"):
        assert any(h.recipe["name"] == "Dim Paratha" for h in recommend([], meal=meal))


def test_images():
    images = Path(__file__).resolve().parents[1] / "static" / "recipes"
    assert len({r["image"] for r in CATALOG}) == len(CATALOG)
    for recipe in CATALOG:
        path = images / recipe["image"]
        assert path.stat().st_size < 50_000
        with Image.open(path) as image:
            assert image.format == "WEBP" and image.size == (440, 264)
            image.load()


@pytest.mark.parametrize("recipe", CATALOG, ids=lambda r: r["name"])
def test_every_pantry_subset(recipe):
    required = recipe["required"]
    for count in range(len(required) + 1):
        for subset in combinations(required, count):
            pantry = [*subset, *recipe["optional"], *recipe["spices"]]
            result = match(recipe, pantry)
            assert result.percent == round(count * 100 / len(required))
            assert result.available == list(subset)
            assert result.missing == [item for item in required if item not in subset]
            assert bool(recommend(pantry, catalog=[recipe], only_ready=True)) == (count == len(required))


def test_specific_ingredients():
    by_name = {r["name"]: r for r in CATALOG}
    assert match(by_name["Jeera Rice"], ["ভাত"]).missing == ["rice"]
    assert match(by_name["Egg Fried Rice"], ["ভাত", "ডিম"]).percent == 100
    assert match(by_name["Egg Fried Rice"], ["চাল", "egg"]).percent == 50
    assert match(by_name["Bhuna Khichuri"], ["rice", "মসুর ডাল"]).missing == ["lentil"]
    assert match(by_name["Mujadara"], ["red lentils"]).percent == 0
    assert match(by_name["Thai Green Curry"], ["eggplant", "chicken", "coconut milk"]).percent == 75


def test_recipe_swaps():
    by_name = {r["name"]: r for r in CATALOG}
    salad = by_name["Greek Village Salad"]
    assert match(salad, ["paneer"]).swaps == {}
    hit = match(salad, ["tomatoes", "cucumber", "chèvre"])
    assert hit.swaps == {"feta": "goat cheese"}
    assert hit.percent == 67 and hit.missing == ["feta"]
    assert not match(by_name["Corn Quesadillas"], ["pita"]).swaps


@pytest.mark.parametrize("raw, expected", [
    ("  EGGS ", "egg"), ("আলু", "potato"), ("ডিম", "egg"), ("tomatos", "tomato"),
    ("prawns", "shrimp"), ("aubergines", "eggplant"), ("দই", "yogurt"),
    ("yoghurt", "yogurt"), ("মুরগির মাংস", "chicken"), ("bell-peppers", "bell pepper"),
    ("rice flour", "rice flour"), ("unknown", "unknown"),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_aliases():
    for name, words in ALIASES.items():
        assert all(normalize(x) == name for x in words)
    assert unique_names(["Eggs", "egg", "ডিম", "rice"]) == ["Eggs", "rice"]


def test_optional_spices_and_missing():
    khichuri = next(r for r in CATALOG if r["name"] == "Bhuna Khichuri")
    hit = match(khichuri, {"rice", "peas", "turmeric", "cumin"})
    assert hit.percent == 50 and hit.available == ["rice"] and hit.missing == ["lentil"]
    assert match(khichuri, {"rice", "lentil"}).percent == 100
    assert recommend(["peas", "cumin"], catalog=[khichuri]) == []


def test_swaps_are_not_matches():
    items = ["spinach", "tofu"]
    palak = next(h for h in recommend(items) if h.recipe["name"] == "Palak Paneer")
    assert palak.swaps == {"paneer": "tofu"}
    assert palak.percent == 50 and palak.missing == ["paneer"]
    assert palak not in recommend(items, only_ready=True)
    assert palak not in recommend(items, show_missing=False)


def test_ranking():
    hits = recommend(["চাল", "ডাল", "rice"])
    assert hits[0].recipe["name"] == "Bhuna Khichuri"
    assert [h.percent for h in hits] == sorted((h.percent for h in hits), reverse=True)
    assert hits == recommend(["lentils", "rice"])
    assert recommend(["not in the catalog"]) == []


def test_filters():
    hits = recommend(["egg", "rice"], cuisine="Chinese", meal="Main Meal", difficulty="Easy",
                     only_ready=True)
    assert [h.recipe["name"] for h in hits] == ["Egg Fried Rice"]
    assert recommend(["egg", "rice"], cuisine="Chinese", difficulty="Hard", only_ready=True) == []
    assert recommend([], only_ready=True) == []
    assert {h.recipe["cuisine"] for h in recommend([], cuisine="Others", other="mexican")} == {"Mexican"}
    assert len(recommend([], difficulty="Hard")) >= 1


def test_video():
    link = urlsplit(dish_video(CATALOG[0], "Bengali", "Short videos"))
    assert link.hostname == "www.youtube.com"
    assert parse_qs(link.query)["search_query"] == [
        "Bangladeshi Bhuna Khichuri recipe in Bengali short video up to 3 minutes"
    ]
