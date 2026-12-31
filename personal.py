"""Per-browser saves. No user data is kept in process globals or shared caches."""

from pathlib import Path
from uuid import uuid4

import streamlit as st

from engine import CATALOG
from recipes import FILTERS
from youtube import VIDEO_ID

PREFERENCES = ("Cuisine", "Recipe language", "Video preference")
DEFAULTS = {key: FILTERS[key][0] for key in PREFERENCES}
DISHES = {r["name"]: r for r in CATALOG}
_bridge = st.components.v2.component(
    "recipe_storage", js=Path(__file__).with_name("storage.js").read_text(encoding="utf-8")
)


def clean_profile(value=None):
    """Treat every field received from the browser as untrusted."""
    value = value if isinstance(value, dict) else {}
    recipes = value.get("recipes")
    videos = value.get("videos")
    preferences = value.get("preferences")
    return {
        "recipes": list(dict.fromkeys(
            name for name in (recipes if isinstance(recipes, list) else [])
            if isinstance(name, str) and name in DISHES
        )),
        "videos": {
            vid: name for vid, name in (videos.items() if isinstance(videos, dict) else ())
            if isinstance(vid, str) and VIDEO_ID.fullmatch(vid)
            and isinstance(name, str) and name in DISHES
        },
        "preferences": {
            k: preferences[k] if isinstance(preferences, dict) and preferences.get(k) in FILTERS[k]
            else DEFAULTS[k] for k in PREFERENCES
        },
    }


def commit(profile):
    state = st.session_state
    state.profile = clean_profile(profile)
    state.write_profile = uuid4().hex


def sync_storage(dialog=False):
    state = st.session_state
    state.setdefault("profile", clean_profile())
    token = state.pop("write_profile", None)
    if dialog and not token:
        return
    data = {"load": not dialog and not state.get("storage_loaded")}
    if token:
        data.update(write=token, profile=state.profile)
    result = _bridge(key="dialog_store" if dialog else "local_store", data=data,
                     on_snapshot_change=lambda: None)
    snapshot = result.snapshot
    if not isinstance(snapshot, dict) or snapshot.get("id") == state.get("snapshot_id"):
        return
    state.snapshot_id = snapshot.get("id")
    state.storage_loaded = True
    if snapshot.get("failed"):
        state.storage_failed = True
    elif not token:
        previous = state.profile["preferences"]
        state.profile = clean_profile(snapshot.get("profile"))
        if not state.get("initialized") or previous != state.profile["preferences"]:
            state.update(state.profile["preferences"])
        state.initialized = True


def set_saved(name, save, video_id=None):
    profile = clean_profile(st.session_state.profile)
    if video_id:
        if save:
            profile["videos"].setdefault(video_id, name)
        else:
            profile["videos"].pop(video_id, None)
    elif save and name not in profile["recipes"]:
        profile["recipes"].append(name)
    elif not save and name in profile["recipes"]:
        profile["recipes"].remove(name)
    commit(profile)


def heart(name, location, video_id=None):
    profile = st.session_state.profile
    saved = video_id in profile["videos"] if video_id else name in profile["recipes"]
    subject = f"video for {name}" if video_id else name
    label = f"Remove {subject} from favourites" if saved else f"Save {subject} to favourites"
    with st.container(key=f"heart_{location}_{video_id or name}"):
        st.button(label, key=f"save_{location}_{video_id or name}", help=label,
                  type="primary" if saved else "secondary", on_click=set_saved,
                  args=(name, not saved, video_id))


def change_preferences(reset=False):
    state = st.session_state
    prefs = DEFAULTS.copy() if reset else {k: state["pref_" + k] for k in PREFERENCES}
    if not prefs["Video preference"]:
        prefs["Video preference"] = DEFAULTS["Video preference"]
    state.update(prefs)
    state.update({"pref_" + k: v for k, v in prefs.items()})
    state.other = ""
    state.pick = None
    state.limit = 6
    commit({**state.profile, "preferences": prefs})
    state.notice = "Preferences reset." if reset else "Preferences saved."


def confirm_clear():
    commit({"preferences": st.session_state.profile["preferences"]})
    st.session_state.confirming = False
    st.session_state.notice = "Favourites cleared."


def settings():
    state = st.session_state
    st.html("<h2>Settings</h2>")
    st.write("Your favourites and preferences belong to this browser profile on this device. "
             "Anyone using this profile can see them. Clearing site data removes them.")
    with st.container(key="preferences"):
        st.html("<h3>Recipe preferences</h3>")
        st.caption("These defaults apply to your current filters and each new visit.")
        for key, value in state.profile["preferences"].items():
            state.setdefault("pref_" + key, value)
        st.selectbox("Preferred cuisine", FILTERS["Cuisine"], key="pref_Cuisine")
        st.selectbox("Recipe video language", FILTERS["Recipe language"], key="pref_Recipe language")
        st.segmented_control("Video preference", FILTERS["Video preference"],
                             key="pref_Video preference")
        st.button("Save preferences", key="save_prefs", type="primary", width="stretch",
                  on_click=change_preferences)
        st.button("Reset preferences", key="reset_prefs", on_click=change_preferences, args=(True,))
    if state.get("notice"):
        st.success(state.pop("notice"))
    with st.container(key="manage"):
        st.html("<h3>Manage favourites</h3>")
        count = len(state.profile["recipes"]) + len(state.profile["videos"])
        if state.get("confirming"):
            st.warning("Remove all saved recipes and videos from this browser? This cannot be undone.")
            with st.container(horizontal=True):
                st.button("Yes, clear all", key="confirm_clear", on_click=confirm_clear)
                st.button("Cancel", key="cancel_clear", on_click=state.update, args=({"confirming": False},))
        else:
            st.button("Clear saved favourites", key="clear_saved", disabled=not count,
                      on_click=state.update, args=({"confirming": True},))
