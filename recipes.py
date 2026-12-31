"""Pure input validation and YouTube search construction."""

import re
import unicodedata
from urllib.parse import urlencode

FILTERS = {
    "Cuisine": ("Any", "Bangladeshi", "Indian", "Pakistani", "Middle Eastern",
                "Chinese", "Thai", "Italian", "Western", "Others"),
    "Recipe language": ("Any", "Bengali", "English", "Hindi", "Urdu", "Arabic"),
    "Meal type": ("Any", "Breakfast", "Main Meal", "Snacks", "Dessert"),
    "Video preference": ("Any length", "Short videos"),
}


def ingredients(raw: str) -> list[str]:
    unique = {}
    for part in re.split("[,،，、]", unicodedata.normalize("NFC", raw)):
        item = " ".join(part.split())
        if not item:
            continue
        if not any(c.isalpha() for c in item):
            raise ValueError("Use an ingredient name such as rice or eggs.")
        if len(item) > 50:
            raise ValueError("Keep each ingredient to 50 characters or fewer.")
        unique.setdefault(item.casefold(), item)
    if not unique:
        raise ValueError("Enter at least one main ingredient.")
    if len(unique) > 12:
        raise ValueError("Use up to 12 main ingredients at a time.")
    return list(unique.values())


def video_url(query):
    return "https://www.youtube.com/results?" + urlencode({"search_query": query})


def dish_video(recipe, language="Any", video="Any length"):
    return next(suggestions([recipe["name"]], recipe["cuisine"], language, video=video))[1]


def suggestions(items, cuisine="Any", language="Any", meal="Any",
                video="Any length", other=""):
    names = ingredients(", ".join(items))
    if cuisine == "Others":
        cuisine = " ".join(other.split()) or "international"
    terms = [
        cuisine if cuisine != "Any" else "",
        *names,
        meal.lower() if meal != "Any" else "",
        "recipe",
        f"in {language}" if language != "Any" else "",
        "short video up to 3 minutes" if video == "Short videos" else "",
    ]
    base = " ".join(filter(None, terms))
    for prefix in ("", "easy", "step by step"):
        query = f"{prefix} {base}".strip()
        yield query, video_url(query)
