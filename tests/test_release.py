import json
from pathlib import Path
import tomllib

from engine import CATALOG, recommend


ROOT = Path(__file__).resolve().parents[1]


def test_release_configuration():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))
    requirements = (ROOT / "requirements.txt").read_text("utf8").splitlines()
    assert set(requirements) == set(pyproject["project"]["dependencies"])
    assert pyproject["project"]["requires-python"] == ">=3.12,<3.13"
    config = tomllib.loads((ROOT / ".streamlit/config.toml").read_text("utf8"))
    assert config["client"]["showErrorDetails"] == "none"
    assert config["server"]["enableStaticServing"]
    assert ".streamlit/secrets.toml" in (ROOT / ".gitignore").read_text().splitlines()
    assert not any(p.name.startswith(".") or p.suffix not in {".webp", ".txt", ".woff2", ".png"}
                   for p in (ROOT / "static").rglob("*") if p.is_file())


def test_release_assets_and_catalog():
    assert len(CATALOG) == 148
    assert len(json.loads((ROOT / "data/recipes.json").read_text("utf8"))) == 148
    for font in ("inter", "poppins", "noto-sans-bengali"):
        license_file = ROOT / "static/fonts" / (font + "-LICENSE.txt")
        assert "OPEN FONT LICENSE" in license_file.read_text("utf8").upper()
    assert (ROOT / "static/youtube-icon.png").read_bytes().startswith(b"\x89PNG")


def test_safety_instructions():
    for dish in CATALOG:
        ingredients = set(dish["required"])
        method = " ".join(dish["instructions"]).lower()
        if ingredients & {"chicken", "ground chicken"}:
            assert "74°c" in method
        if ingredients & {"ground lamb", "ground beef"}:
            assert "71°c" in method
        if "fish" in ingredients:
            assert "63°c" in method
        if "shrimp" in ingredients:
            assert "opaque" in method
        if "mussel" in ingredients:
            assert "discard unopened" in method


def test_meal_category_coverage():
    for category in ("Main Meal", "Dessert", "Breakfast", "Snacks"):
        results = recommend([], meal=category)
        assert results and all(category in hit.recipe["meals"] for hit in results)
