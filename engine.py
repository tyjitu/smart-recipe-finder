"""Local recipe catalog and ingredient matching, independent of Streamlit."""

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from recipes import FILTERS

DATA = Path(__file__).parent / "data"
CATALOG = json.loads((DATA / "recipes.json").read_text(encoding="utf-8"))
ALIASES = json.loads((DATA / "aliases.json").read_text(encoding="utf-8"))
SUBSTITUTES = {
    "lemon": ("lime",), "lime": ("lemon",),
    "paneer": ("tofu",), "tofu": ("paneer",),
    "peanut": ("cashew",), "cashew": ("peanut",),
    "feta": ("goat cheese",), "jaggery": ("brown sugar",),
    "spinach": ("swiss chard",), "pita": ("tortilla",),
    "raisin": ("dried cranberry",),
}

# Never substitute one animal for another. A minced cut is also distinct
# from a whole cut when the method needs slices, chunks or bone-in pieces.
MEAT_AND_SEAFOOD = {
    "chicken", "ground chicken", "beef", "ground beef", "lamb", "ground lamb",
    "mutton", "goat", "fish", "dried fish", "shrimp", "crab", "squid",
    "lobster", "turkey", "duck", "pork", "mussel",
}
PRIMARY_PROTEINS = MEAT_AND_SEAFOOD | {
    "egg", "chickpea", "white pea", "kidney bean", "black bean", "lentil",
    "tofu", "paneer", "feta", "mozzarella", "cheese",
}

# Specific varieties can satisfy a broad requirement, but not a conflicting one.
VARIETIES = {
    "lentil": {"red lentil", "brown lentil", "mung dal"},
    "noodle": {"rice noodle", "wheat noodle"},
    "rice": {"basmati rice", "arborio rice"},
}


def clean(text):
    folded = unicodedata.normalize("NFKC", text.casefold())
    return " ".join(re.sub(r"[-_\u200b-\u200d]", " ", folded).split())


LOOKUP = {clean(word): name for name, words in ALIASES.items()
          for word in [name, *words]}


def normalize(text):
    key = clean(text)
    return LOOKUP.get(key, key)


def unique_names(names):
    result = {}
    for item in names:
        result.setdefault(normalize(item), item)
    return list(result.values())


@dataclass
class Match:
    recipe: dict
    available: list[str]
    missing: list[str]
    swaps: dict[str, str]

    @property
    def percent(self):
        return round(100 * len(self.available) / len(self.recipe["required"]))

    @property
    def primary_matches(self):
        return set(self.recipe["primary"]).intersection(self.available)

    def relevant(self, selected_meats):
        primary = self.primary_matches
        if not primary or (selected_meats and not primary.intersection(selected_meats)):
            return False
        # A stated swap can help with a plant or dairy protein, but only
        # alongside a real primary match and never for meat or seafood.
        absent = PRIMARY_PROTEINS.intersection(self.recipe["primary"], self.missing)
        return not absent.intersection(MEAT_AND_SEAFOOD) and absent.issubset(self.swaps)

    def rank(self):
        return (
            bool(self.missing), -len(self.primary_matches), -len(self.available),
            -self.percent, len(self.missing), -len(self.swaps), self.recipe["name"],
        )


def compatible(recipe, name, pantry):
    if name in pantry:
        return True
    rice_state = recipe.get("rice_state")
    if name == "rice" and rice_state and f"{rice_state} rice" in pantry:
        return True
    specific = recipe.get("varieties", {}).get(name)
    if specific:
        return specific in pantry
    if name == "rice" and rice_state == "cooked":
        return False
    return bool(VARIETIES.get(name, set()) & pantry)


def match(recipe, pantry):
    return _match(recipe, {normalize(item) for item in pantry})


def _match(recipe, pantry):
    available, missing, swaps = [], [], {}
    for name in recipe["required"]:
        if compatible(recipe, name, pantry):
            available.append(name)
        else:
            missing.append(name)
            for alt in SUBSTITUTES.get(name, ()):
                if alt in pantry and alt not in recipe["required"] and alt not in swaps.values():
                    swaps[name] = alt
                    break
    return Match(recipe, available, missing, swaps)


def recommend(items, *, cuisine="Any", meal="Any", difficulty="Any",
              only_ready=False, show_missing=True, other="", catalog=CATALOG):
    pantry = {normalize(item) for item in items}
    selected_meats = MEAT_AND_SEAFOOD.intersection(pantry)
    results = []
    for recipe in catalog:
        if cuisine == "Others":
            if recipe["cuisine"] in FILTERS["Cuisine"]:
                continue
            if other.strip() and clean(other) != clean(recipe["cuisine"]):
                continue
        elif cuisine != "Any" and recipe["cuisine"] != cuisine:
            continue
        if meal != "Any" and meal not in recipe["meals"]:
            continue
        if difficulty != "Any" and recipe["difficulty"] != difficulty:
            continue
        hit = _match(recipe, pantry)
        if pantry and not hit.relevant(selected_meats):
            continue
        if hit.missing and (only_ready or not show_missing):
            continue
        results.append(hit)
    return sorted(results, key=Match.rank)


def surprise_pool(hits):
    """Keep complete matches when possible, then maximize pantry overlap."""
    complete = [hit for hit in hits if not hit.missing]
    choices = complete or hits
    best = max((len(hit.available) for hit in choices), default=0)
    return [hit for hit in choices if len(hit.available) == best]
