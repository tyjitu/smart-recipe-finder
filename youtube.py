"""Read-only YouTube Data API v3 client for public cooking videos."""

from dataclasses import dataclass
import re
import unicodedata
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit

import requests
import streamlit as st

from engine import MEAT_AND_SEAFOOD

API = "https://youtube.googleapis.com/youtube/v3"
LANGUAGES = {"Bengali": "bn", "English": "en", "Hindi": "hi", "Urdu": "ur", "Arabic": "ar"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
PROTEINS = {
    "beef": ("beef", "ribeye", "gorur", "গরুর", "বিফ", "बीफ", "बीफ़", "بیف", "لحم بقري", "لحم بقر"),
    "chicken": ("chicken", "murgh", "murgi", "মুরগি", "মুরগী", "চিকেন", "चिकन", "چکن", "مرغی", "دجاج"),
    "lamb": ("lamb", "ল্যাম্ব", "लैम्ब", "لیمب", "لحم الضأن"),
    "mutton": ("mutton", "মাটন", "मटन", "مٹن"),
    "goat": ("goat", "khashir", "khasir", "খাসি", "छाग", "بکری", "ماعز"),
    "fish": ("fish", "salmon", "tuna", "hilsa", "মাছ", "মছলি", "ইলিশ", "मछली", "مچھلی", "سمك"),
    "mussel": ("mussel", "mussels"),
    "crab": ("crab", "কাঁকড়া"),
    "squid": ("squid", "calamari"),
    "lobster": ("lobster",),
    "shrimp": ("shrimp", "prawn", "prawns", "চিংড়ি", "झींगा", "جھینگا", "روبيان"),
    "pork": ("pork", "bacon"),
    "turkey": ("turkey",),
    "duck": ("duck",),
}
QUOTA = {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}


class VideoError(Exception):
    """Only messages safe to show to visitors. Never include a request or response."""


class SearchBudget:
    """Reserve quota before each uncached search, including any alternate name."""

    def __init__(self):
        self.lock = Lock()
        self.requests = []

    def reserve(self, session, now):
        with self.lock:
            self.requests = [t for t in self.requests if now - t < 86400]
            recent = [t for t in session.get("search_times", ()) if now - t < 3600]
            if (sum(now - t < 60 for t in recent) >= 6 or len(recent) >= 20
                    or sum(now - t < 60 for t in self.requests) >= 15):
                raise VideoError("Too many video searches. Please try again later or search on YouTube.")
            if len(self.requests) >= 90:
                raise VideoError("The app’s daily video search budget has been reached. Try again later.")
            self.requests.append(now)
            session["search_times"] = recent + [now]


@st.cache_resource
def _budget():
    return SearchBudget()


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    channel: str
    thumbnail: str
    seconds: int

    @property
    def duration(self):
        hours, rest = divmod(self.seconds, 3600)
        minutes, seconds = divmod(rest, 60)
        return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"

    @property
    def watch_url(self):
        return f"https://www.youtube.com/watch?v={self.id}"


def duration_seconds(value):
    parsed = DURATION.fullmatch(value) if isinstance(value, str) else None
    if not parsed or value.endswith("T"):
        return 0
    days, hours, minutes, seconds = (int(n or 0) for n in parsed.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def fits(seconds, preference):
    return seconds > 0 and (preference == "Any length" or
                            (preference == "Short videos" and seconds <= 180))


def _get(resource, params, key):
    if resource == "search":
        _budget().reserve(st.session_state, monotonic())
    try:
        response = requests.get(
            f"{API}/{resource}", params=params, headers={"X-Goog-Api-Key": key},
            timeout=(3.05, 8), allow_redirects=False,
        )
        if response.status_code == 429:
            raise VideoError("YouTube’s request limit has been reached. Try again later.")
        payload = response.json()
    except (requests.RequestException, ValueError, UnicodeError):
        raise VideoError("Couldn’t reach YouTube. Please try again later.") from None

    if not isinstance(payload, dict):
        raise VideoError("YouTube returned an unexpected response.")
    if response.status_code != 200 or "error" in payload:
        error = payload.get("error", {})
        reasons = error.get("errors") if isinstance(error, dict) else None
        if isinstance(reasons, list) and any(
            isinstance(e, dict) and e.get("reason") in QUOTA for e in reasons
        ):
            raise VideoError("YouTube’s request limit has been reached. Try again later.")
        raise VideoError("YouTube videos are temporarily unavailable. Please try again later.")
    items = payload.get("items")
    if not isinstance(items, list):
        raise VideoError("YouTube returned an unexpected response.")
    return [item for item in items if isinstance(item, dict)]


def _protein_names(primary):
    return {p.split()[-1] for p in primary if p in MEAT_AND_SEAFOOD}


RELEVANCE_VERSION = 32
REGIONAL = {"Bangladeshi", "Indian", "Pakistani"}


def _words(value):
    value = unicodedata.normalize("NFC", value.casefold())
    return " ".join("".join(c if c.isalnum() or unicodedata.category(c).startswith("M")
                            else " " for c in value).split())


def _mentions(text, name):
    phrase = _words(name)
    return bool(phrase) and (f" {phrase} " in f" {text} " or
                             phrase.replace(" ", "") in text.split())


def _relevant(snippet, dish, aliases, cuisine, proteins):
    title = _words(snippet["title"])
    # Later links and playlists often name completely different recipes.
    lead = _words(snippet.get("description", "").split("http", 1)[0][:240])
    names = (dish, *aliases)
    if not any(_mentions(title, name) for name in names):
        # Descriptions can clarify a title, but cannot rescue unrelated titles.
        if not any(_mentions(lead, name) for name in names):
            return False
        if not any(_mentions(title, name) for p in proteins for name in PROTEINS.get(p, ())):
            return False
    metadata = f"{title} {lead}".replace("fish sauce", "").replace("চিংড়ি মাছ", "চিংড়ি")
    if dish == "Khashir Mangsho" and re.search(
        r"\b(steak|biryani|biriyani|pulao|polao|tehari|khichuri|kebab|grill|roast|"
        r"head|liver|kidney|brain|chops|paya|soup|burger|tacos|pizza)\b"
        r"|বিরিয়ানি|বিরিয়ানি|তেহারি|পোলাও|খিচুড়ি|কাবাব|মাথা|কলিজা|মগজ|পায়া", title
    ):
        return False
    if "goat" in proteins and cuisine in REGIONAL and (
        any(_mentions(metadata, word) for word in
            ("goat", "khashir", "khasir", "Bangladeshi", "Bengali", "Bangla", "Indian", "Pakistani", dish))
        or "খাসি" in metadata or "বাংলাদেশি" in metadata
    ):
        proteins = proteins | {"mutton"}
    for protein, terms in PROTEINS.items():
        if protein in proteins:
            continue
        for term in terms:
            if term.isascii():
                if re.search(rf"(?<![a-z]){re.escape(term)}(?:pulao|biryani|recipe|curry)?(?![a-z])", metadata):
                    return False
            elif term in metadata:
                return False
    return True


def _video(item, dish, aliases, cuisine, proteins):
    try:
        snippet, status, details = item["snippet"], item["status"], item["contentDetails"]
        if (status.get("privacyStatus") != "public" or status.get("embeddable") is not True
                or status.get("uploadStatus") != "processed"
                or snippet.get("liveBroadcastContent", "none") != "none"
                or details.get("contentRating", {}).get("ytRating") == "ytAgeRestricted"):
            return None
        title, channel = snippet["title"], snippet["channelTitle"]
        if not all(isinstance(x, str) and x.strip() for x in (title, channel)):
            return None
        if not _relevant(snippet, dish, aliases, cuisine, proteins):
            return None
        seconds = duration_seconds(details["duration"])
        if not seconds:
            return None
        for size in ("medium", "high", "default"):
            url = snippet["thumbnails"].get(size, {}).get("url", "")
            parsed = urlsplit(url)
            if parsed.scheme == "https" and parsed.hostname in {"i.ytimg.com", "img.youtube.com"}:
                return Video(item["id"], title, channel, url, seconds)
    except (KeyError, AttributeError, TypeError, ValueError):
        # One malformed or unavailable video should not hide the rest.
        return None
    return None


@st.cache_data(ttl=6 * 3600, max_entries=256, show_spinner=False)
def _candidates(dish, cuisine, primary, aliases, language, preference, version, _key):
    # Public metadata only. Streamlit excludes underscore arguments from cache keys.
    proteins = _protein_names(primary)
    bengali = next((a for a in aliases if re.search("[ঀ-৿]", a)), dish)
    first = bengali if language == "Bengali" else dish
    alternate = dish if first != dish else next((a for a in aliases if a.isascii()), dish)
    if dish == "Khashir Mangsho" and first == dish:
        alternate = "Bangladeshi mutton curry"
    for name in dict.fromkeys((first, alternate)):
        terms = [name]
        if cuisine.casefold() not in name.casefold():
            terms.append(cuisine)
        if name == first:
            terms.extend(p for p in primary if p not in name.casefold())
            if dish == "Khashir Mangsho" and first == dish:
                terms.append("curry")
        terms.append("recipe")
        videos = _search(terms, dish, aliases, cuisine, proteins, language, preference, _key)
        # Retry once only for a batch with IDs but no relevant playable video.
        if videos is None:
            return []
        if videos:
            return videos
    return []


def _search(terms, dish, aliases, cuisine, proteins, language, preference, key):
    params = {
        "part": "snippet", "type": "video", "order": "relevance", "maxResults": 25,
        "videoEmbeddable": "true", "videoSyndicated": "true", "fields": "items(id/videoId)",
    }
    if language != "Any":
        params["relevanceLanguage"] = LANGUAGES[language]
        terms.append(f"in {language}")
    if preference == "Short videos":
        # This coarse API filter still needs the exact duration check in fits().
        params["videoDuration"] = "short"
    if proteins & {"lamb", "goat"}:
        terms.extend(["-beef", "-chicken"])
    params["q"] = " ".join(terms)
    ids = []
    for result in _get("search", params, key):
        identifier = result.get("id")
        vid = identifier.get("videoId") if isinstance(identifier, dict) else None
        if isinstance(vid, str) and VIDEO_ID.fullmatch(vid) and vid not in ids:
            ids.append(vid)
    if not ids:
        return None
    items = _get("videos", {
        "id": ",".join(ids), "part": "snippet,contentDetails,status",
        "fields": ("items(id,snippet(title,channelTitle,description,thumbnails,liveBroadcastContent),"
                   "contentDetails(duration,contentRating/ytRating),"
                   "status(privacyStatus,embeddable,uploadStatus))"),
    }, key)
    # videos.list can omit IDs or return them in a different order.
    indexed = {v["id"]: v for v in items if isinstance(v.get("id"), str)}
    return [video for vid in ids if vid in indexed
            if (video := _video(indexed[vid], dish, aliases, cuisine, proteins)) is not None]


def find_videos(recipe, language, preference, key):
    if not key:
        return []
    candidates = _candidates(recipe["name"], recipe["cuisine"], tuple(recipe["primary"]),
                             tuple(recipe.get("aliases", ())), language, preference, RELEVANCE_VERSION, key)
    return [video for video in candidates if fits(video.seconds, preference)][:5]
