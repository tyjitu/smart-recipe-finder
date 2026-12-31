"""On-demand YouTube browser. No third-party requests on the recipe screen."""

from html import escape

import streamlit as st
import streamlit.components.v1 as components

from recipes import dish_video
from personal import heart, sync_storage
from youtube import VideoError, find_videos


def read_api_key():
    try:
        value = st.secrets.get("YOUTUBE_API_KEY", "")
    except (FileNotFoundError, KeyError, ValueError, st.errors.StreamlitSecretNotFoundError):
        return ""
    return value.strip() if isinstance(value, str) else ""


def privacy():
    st.markdown(
        "**Privacy** · No account or search history is stored. Saved recipes, video bookmarks "
        "and preferences stay in this browser profile and are read into the active session. "
        "Remove them in Settings. Anyone using the same browser profile can see them. "
        "The app uses browser storage for these saves. Clear site data to remove them completely. "
        "The optional video browser uses YouTube API Services. It sends the selected dish, "
        "cuisine, recipe ingredients and video preferences to Google. Public video metadata "
        "is cached in server memory for up to six hours. External ingredient searches send "
        "the terms shown to YouTube when you open the link.\n\n"
        "Loading thumbnails or a player lets Google receive device and network information "
        "such as your IP address. YouTube may use cookies or similar storage and show ads. "
        "See [Google’s Privacy Policy](https://policies.google.com/privacy).\n\n"
        "**Terms** · By using the YouTube features you agree to be bound by the "
        "[YouTube Terms of Service](https://www.youtube.com/t/terms)."
    )


def attribution():
    st.html('<a class="youtube-credit" href="https://www.youtube.com/" target="_blank" '
            'rel="noopener noreferrer"><img src="/app/static/youtube-icon.png" '
            'height="20" alt="">YouTube</a>')


def select_video(video_id):
    st.session_state.video_id = video_id


def agree():
    st.session_state.youtube_consent = True


def results(videos, dish=None):
    selected = next((v for v in videos if v.id == st.session_state.get("video_id")), None)
    if selected:
        if dish:
            heart(dish, "playing", selected.id)
        st.button("Back to videos", icon=":material/arrow_back:", on_click=select_video,
                  args=(None,))
        st.html(f'<div class="video-row"><div><bdi>{escape(selected.title)}</bdi>'
                f'<small>YouTube · {escape(selected.channel)} · {selected.duration}</small></div></div>')
        components.iframe(
            f"https://www.youtube-nocookie.com/embed/{selected.id}?autoplay=0&playsinline=1",
            height=360,
        )
        st.caption("If playback is unavailable here, try opening the video on YouTube.")
        st.link_button("Watch on YouTube", selected.watch_url, width="stretch")
        return
    if not videos:
        st.info("No relevant playable videos found for this dish. Try another preference or search on YouTube.")
        return
    if len(videos) < 3:
        st.caption("Only a few videos matched these preferences.")
    for video in videos:
        with st.container(border=True):
            if dish:
                heart(dish, "video", video.id)
            st.html(
                f'<div class="video-row"><img src="{escape(video.thumbnail)}" alt="" '
                f'loading="lazy"><div><bdi>{escape(video.title)}</bdi>'
                f'<small>YouTube · {escape(video.channel)} · {video.duration}</small></div></div>'
            )
            st.button("Select video", key=f"select_{video.id}", on_click=select_video,
                      args=(video.id,), icon=":material/play_circle:", width="stretch")


@st.dialog("Recipe videos", width="medium", on_dismiss="rerun")
def browse_videos(recipe, language, preference):
    sync_storage(dialog=True)
    attribution()
    st.subheader(recipe["name"])
    st.caption(f"YouTube · {language if language != 'Any' else 'Any language'} · {preference}")
    key = read_api_key()
    if not key:
        st.info("In-app video browsing isn’t configured. You can still search for this dish on YouTube.")
    else:
        consent = st.session_state.get("youtube_consent", False)
        if not consent:
            privacy()
            st.button("I agree · Load YouTube videos", type="primary", on_click=agree,
                      width="stretch")
        else:
            st.caption("Suggestions use metadata. Ingredients and spoken language are unverified.")
            # A fragment rerun (including Back) must not retry a failed request.
            if not st.session_state.get("video_error"):
                try:
                    with st.spinner("Finding videos…"):
                        videos = find_videos(recipe, language, preference, key)
                except VideoError as error:
                    st.session_state.video_error = str(error)
            if st.session_state.get("video_error"):
                st.warning(st.session_state.video_error)
            else:
                results(videos, recipe["name"])
            with st.expander("YouTube privacy & terms"):
                privacy()

    st.link_button("Search on YouTube", dish_video(recipe, language, preference), width="stretch")
    if st.button("Back to recipes", width="stretch", icon=":material/arrow_back:"):
        st.rerun()


@st.dialog("Saved video", width="medium")
def saved_player(name, vid):
    attribution()
    st.subheader(name)
    if st.session_state.get("youtube_consent"):
        components.iframe(f"https://www.youtube-nocookie.com/embed/{vid}?autoplay=0&playsinline=1",
                          height=360)
        st.caption("If playback is unavailable, try opening it on YouTube or remove the bookmark.")
    else:
        privacy()
        st.button("I agree · Load player", on_click=agree, type="primary")
    st.link_button("Watch on YouTube", f"https://www.youtube.com/watch?v={vid}", width="stretch")
