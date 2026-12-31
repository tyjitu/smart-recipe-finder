import random
import re
from base64 import b64encode
from html import escape
from pathlib import Path

import streamlit as st

from engine import ALIASES, CATALOG, match, recommend, surprise_pool, unique_names
from personal import DISHES, heart, settings, sync_storage
from recipes import FILTERS, ingredients, suggestions
from video_ui import attribution, browse_videos, privacy, saved_player

st.set_page_config(page_title="Smart Recipe Finder", page_icon="🥗", layout="wide")
root = Path(__file__).parent
st.html(root / "style.css")

state = st.session_state
sync_storage()
state.setdefault("page", "Home")
state.setdefault("items", [])
state.setdefault("show_links", False)
state.setdefault("limit", 6)
state.setdefault("pick", None)
state.setdefault("Video preference", FILTERS["Video preference"][0])
MATCH_MODES = ("Include recipes with missing ingredients", "Only recipes I can make now")
filters = {**FILTERS, "Difficulty": ("Any", "Easy", "Medium", "Hard"),
           "Matching": MATCH_MODES}
FIELD_ICONS = {"Cuisine": "language", "Meal type": "restaurant", "Difficulty": "skillet",
               "Recipe language": "translate"}
MEAL_IMAGES = ("dim-paratha", "kacchi-biryani", "vegetable-pakora", "chaler-payesh")
CUISINE_IMAGES = ("bhuna-khichuri", "palak-paneer", "chicken-karahi", "lamb-kabsa",
                  "chicken-chow-mein", "shrimp-pad-thai", "spaghetti-al-pomodoro",
                  "grilled-cheese", "beef-bibimbap")
PAGES = {"Home": "home", "Recipes": "menu_book", "Favourites": "favorite", "Settings": "settings"}


def navigate(page):
    state.confirming = False
    state.page = page
    state.to_top = True


def choose(key, value):
    state[key] = value
    if key == "Cuisine":
        state.other = ""
    invalidate()
    navigate("Recipes")


def tiles(group, key, images):
    rules = []
    with st.container(key=group):
        for i, (label, image) in enumerate(zip(filters[key][1:], images, strict=True)):
            tile = f"{group}_{i}"
            rules.append(f".st-key-{tile} button {{--photo:url('/app/static/recipes/{image}.webp')}}")
            st.button(label, key=tile, width="stretch", on_click=choose, args=(key, label))
    st.html("<style>" + "".join(rules) + "</style>")


def invalidate():
    state.show_links = False
    state.pick = None
    state.limit = 6
    state["error"] = ""


def add(search=False, surprise=False):
    invalidate()
    try:
        selected = state.get("autocomplete")
        if selected or state.entry.strip():
            raw = ", ".join([*state["items"], state.entry, selected or ""])
            state["items"] = unique_names(ingredients(raw))
            state.entry = ""
        elif not surprise and (not search or not state["items"]):
            raise ValueError("Enter at least one main ingredient.")
        state.show_links = search or surprise
        navigate("Recipes")
        if surprise:
            state.pick = random.random()
    except ValueError as error:
        state["error"] = str(error)
    state.autocomplete = None


def remove(item):
    state["items"].remove(item)
    invalidate()


def clear():
    state["items"] = []
    state.entry = ""
    invalidate()


def reset():
    for key, options in filters.items():
        state[key] = options[0]
    state.other = ""
    invalidate()


def video_changed():
    if not state["Video preference"]:
        state["Video preference"] = filters["Video preference"][0]
    invalidate()


def apply_filters():
    state.panel = False
    if state.entry.strip() or state["items"]:
        add(search=True)
    else:
        invalidate()
        navigate("Recipes")


def more():
    state.limit += 6


def names(values):
    return ", ".join(values) or "None"


def ingredient_names(recipe, values):
    labels = recipe.get("varieties", {}).copy()
    if "rice_state" in recipe:
        labels.setdefault("rice", recipe["rice_state"] + " rice")
    return names([labels.get(item, item) for item in values])


def dish_image(recipe):
    filename = recipe.get("image")
    if filename and (root / "static" / "recipes" / filename).is_file():
        st.html(f'<img class="dish" src="/app/static/recipes/{escape(filename)}" '
                f'alt="{escape(recipe["name"])} (AI-generated)" '
                'width="440" height="264" loading="lazy" decoding="async">')


@st.dialog("Recipe details", on_dismiss="rerun")
def details(hit):
    sync_storage(dialog=True)
    recipe = hit.recipe
    heart(recipe["name"], "detail")
    st.subheader(recipe["name"])
    st.write(recipe["difficulty"])
    for label, role in [("Primary ingredients", "primary"), ("Other required ingredients", "secondary")]:
        if recipe[role]:
            st.markdown(f"**{label}**")
            st.markdown("\n".join(f'- {recipe["amounts"][name]}' for name in recipe[role]))
    for missing, alt in hit.swaps.items():
        st.caption(f"Suggested substitution · {alt} for {missing}")
    for label, key in [("Seasoning", "seasoning"), ("Pantry", "pantry"),
                       ("Optional additions", "optional")]:
        if recipe[key]:
            st.write(f'**{label}**  {names(recipe[key])}')
    st.markdown("#### Method")
    for number, step in enumerate(recipe["instructions"], 1):
        st.write(f"{number}. {step}")
    if set(recipe["required"]) & {"beef", "goat", "lamb", "mutton"}:
        st.caption("Check whole cuts with a food thermometer. Reach at least 63°C and rest "
                   "for 3 minutes. Follow higher temperatures in the method.")
    if "rice" in recipe["required"]:
        st.caption("Cool leftover rice quickly in shallow portions and refrigerate within "
                   "1 hour. Use within 24 hours. Reheat only once, to 74°C throughout.")


def card(hit, browsing):
    recipe = hit.recipe
    name = recipe["name"]
    with st.container(key=f"card_{CATALOG.index(recipe)}"):
        dish_image(recipe)
        heart(name, "card")
        badge = "" if browsing else f'<strong>{hit.percent}% match</strong>'
        st.html(f'<div class="byline">{recipe["cuisine"]} · {" · ".join(recipe["meals"])}{badge}</div>'
                f'<h3>{name}</h3><div class="meta">{recipe["difficulty"]}</div>')
        if browsing:
            st.html(f'<p class="list"><b>Main ingredients</b> {ingredient_names(recipe, recipe["required"])}</p>')
        else:
            st.html(f'<p class="list"><b>Available</b> {names(hit.available)}</p>'
                    f'<p class="list need"><b>Missing</b> {ingredient_names(recipe, hit.missing)}</p>')
            for missing, alt in hit.swaps.items():
                st.caption(f"Suggested substitution · {alt} for {missing}")
        if st.button("View Recipe", key=f"open_{name}", width="stretch", type="primary"):
            details(hit)
        if st.button("Browse Recipe Videos", key=f"browse_{name}", width="stretch",
                     icon=":material/play_circle:"):
            state.video_id = None
            state.video_error = None
            browse_videos(recipe, state["Recipe language"], state["Video preference"])


def favourites():
    profile = state.profile
    st.html("<h2>Favourites</h2>")
    st.caption("Saved in this browser profile on this device.")
    st.html(f'<h3>Saved recipes · {len(profile["recipes"])}</h3>')
    if profile["recipes"]:
        with st.container(key="grid"):
            for name in reversed(profile["recipes"]):
                card(match(DISHES[name], state["items"]), not state["items"])
    else:
        st.info("Tap the heart on a recipe to save it here.")
        st.button("Explore recipes", on_click=navigate, args=("Recipes",))
    st.html(f'<h3>Saved videos · {len(profile["videos"])}</h3>')
    if not profile["videos"]:
        st.info("Open Browse Recipe Videos and tap the heart on an individual video.")
    else:
        attribution()
        st.caption("Bookmarks show the local dish image. Open a video to load its current YouTube player.")
        with st.container(key="bookmarks"):
            for vid, name in reversed(profile["videos"].items()):
                with st.container(key=f"bookmark_{vid}"):
                    dish_image(DISHES[name])
                    heart(name, "bookmark", vid)
                    st.html(f"<h3>{escape(name)}</h3>")
                    st.caption(f"YouTube · {vid}")
                    if st.button("Play video", key=f"play_{vid}", width="stretch", type="primary"):
                        saved_player(name, vid)
                    st.link_button("Watch on YouTube", f"https://www.youtube.com/watch?v={vid}",
                                   width="stretch")


home = state.page == "Home"
with st.container(key="mast", horizontal=True):
    logo = b64encode((root / "logo.svg").read_bytes()).decode("ascii")
    st.html(f'<div class="brand"><img alt="" src="data:image/svg+xml;base64,{logo}">'
            '<div><h1>Smart Recipe Finder</h1>'
            '<p>Your Food, Your Choice.</p></div></div>')
    with st.container(key="navigation", horizontal=True):
        for page, icon in PAGES.items():
            if icon:
                st.button(page, icon=f":material/{icon}:", type="primary" if state.page == page else "secondary",
                          key=f"nav_{page}", on_click=navigate, args=(page,))

if state.get("storage_failed"):
    st.warning("Browser storage is unavailable. Changes may only last for this session.")

if state.page in ("Settings", "Favourites"):
    # Preserve widget values while their search widgets are off screen.
    for key in (*filters, "entry", "other"):
        if key in state:
            state[key] = state[key]
    if state.page == "Settings":
        settings()
    else:
        favourites()
    if state.pop("to_top", False):
        st.html("""<style></style><script>
            document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
        </script>""", unsafe_allow_javascript=True)
    st.stop()

with st.container(key="finder"):
    if home:
        st.html('<section class="hero"><div><h2>What’s in your kitchen?</h2>'
                '<p>Find meals with what you have.</p></div></section>')
    with st.container(horizontal=True, key="entryrow"):
        with st.popover("Ingredient autocomplete", icon=":material/search:"):
            st.selectbox("Ingredient autocomplete", sorted({word for name, words in ALIASES.items()
                          for word in (name, *words)}), index=None, key="autocomplete",
                         placeholder="Search · English / বাংলা", on_change=add)
            st.caption("Or enter ingredients separated by commas. Skip spices and pantry staples.")
        st.text_input("Main ingredients", key="entry", label_visibility="collapsed",
                      placeholder="Chicken, rice, potatoes…", on_change=invalidate,
                      max_chars=620, autocomplete="off")
        st.button("Add", icon=":material/add:", on_click=add, key="add")
    if state.get("error"):
        st.warning(state["error"])
    if state["items"]:
        with st.container(horizontal=True, key="chips", gap="small"):
            for i, item in enumerate(state["items"]):
                # Only escape ASCII Markdown punctuation, preserving Bengali vowel signs.
                label = re.sub(r"([^\w\s])", lambda m: "\\" + m[0] if m[0].isascii() else m[0], item)
                st.button(label, icon=":material/close:", key=f"remove_{i}",
                          on_click=remove, args=(item,))
            st.button("Clear all", type="tertiary", on_click=clear)

    st.button("Find recipes", key="find", icon=":material/search:", width="stretch",
              type="primary", on_click=add, args=(True,))
    if home:
        st.html("<h2>Explore by meal type</h2>")
        tiles("meals", "Meal type", MEAL_IMAGES)
        st.html("<h2>Explore cuisines</h2>")
        tiles("cuisines", "Cuisine", CUISINE_IMAGES)

    with st.container(horizontal=True, key="actions"):
        advanced = st.expander("Search filters", icon=":material/tune:", key="panel", on_change="rerun")
        st.button("Reset", key="reset", type="tertiary", on_click=reset)
        st.button("Surprise Me", icon=":material/shuffle:", key="surprise",
                  on_click=add, kwargs={"surprise": True})
    with advanced:
        with st.container(key="fields"):
            for key, icon in FIELD_ICONS.items():
                st.selectbox(f":material/{icon}: {key}", filters[key], key=key, on_change=invalidate)
        other = ""
        if state["Cuisine"] == "Others":
            other = st.text_input("Other cuisine (optional)", placeholder="e.g. Mexican",
                                  key="other", max_chars=40, on_change=invalidate)
        st.segmented_control(":material/videocam: Video preference", filters["Video preference"],
                             key="Video preference", on_change=video_changed)
        if state["Video preference"] == "Short videos":
            st.caption("Short videos run up to 3 minutes. Length may vary in external searches.")
        st.radio("Ingredient matching", MATCH_MODES[::-1], index=1, key="Matching",
                 on_change=invalidate)
        st.button("Find Recipes", key="apply", type="primary", width="stretch",
                  icon=":material/search:", on_click=apply_filters)
    applied = [key for key, options in filters.items() if state[key] != options[0]]
    if applied:
        with st.container(horizontal=True, key="active"):
            for key in applied:
                st.button(state[key], key=f"clear_{key}", icon=":material/close:",
                          on_click=choose, args=(key, filters[key][0]))

items = state["items"]
browsing = not items
ready = state.Matching == MATCH_MODES[1]
hits = recommend(items, cuisine=state["Cuisine"], meal=state["Meal type"],
                 difficulty=state.Difficulty,
                 only_ready=ready, show_missing=not ready, other=other)
if state.pick is not None and hits:
    hits = surprise_pool(hits)
    hits = [hits[int(state.pick * len(hits))]]
    title = "Your surprise pick"
elif browsing and not ready:
    hits.sort(key=lambda hit: CATALOG.index(hit.recipe))
    title = "Explore recipes"
else:
    title = "Recipe matches"

if not hits:
    if browsing and ready:
        st.info("Add your main ingredients to see what you can make now.")
    else:
        st.info("No suitable recipes found. Try another main ingredient or reset your filters.")
else:
    st.html(f'<div class="heading"><h2>{title}</h2><span>{len(hits)} '
            f'{"recipe" if len(hits) == 1 else "recipes"}</span></div>')
    if items:
        st.caption("Matches count main ingredients only. Check varieties and quantities in the recipe.")
    with st.container(key="grid"):
        for hit in hits[:state.limit]:
            card(hit, browsing)
    if len(hits) > state.limit:
        st.button("Show more recipes", on_click=more, width="stretch")
    st.caption("Food images are AI-generated serving suggestions.")

if items and not hits:
    _, url = next(suggestions(items, *(state[k] for k in FILTERS), other=other))
    st.link_button("Search YouTube with my ingredients", url, width="stretch")
elif state.show_links and items:
    with st.expander("More video searches by ingredient"):
        for query, url in suggestions(items, *(state[k] for k in FILTERS), other=other):
            st.html(f'<a class="search" href="{escape(url)}" target="_blank" '
                    f'rel="noopener noreferrer"><bdi>{escape(query)}</bdi><span>↗</span></a>')

with st.expander("About, privacy & terms"):
    st.write("**About** · Explore original recipes for free. Tap an ingredient to remove it. "
             "Substitutions are suggestions and never count as exact matches. "
             "Food images are AI-generated serving suggestions.")
    privacy()

if state.pop("to_top", False):
    # The main panel keeps its old scroll offset on a Streamlit rerun.
    # Only this fixed script runs, with no ingredient or API data interpolated.
    st.html("""<style></style><script>
        document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
    </script>""", unsafe_allow_javascript=True)
