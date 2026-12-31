# Smart Recipe Finder

Your Food, Your Choice.

A free Python 3.12 and Streamlit app with 148 original, locally stored recipe write-ups across 15 cuisine categories. The collection includes 47 Bangladeshi, 29 Indian and 14 Pakistani recipes. Browse, match ingredients, filter and read instructions without an account, API key, database or AI service.

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Run from the directory containing `app.py`.

```shell
uv python install 3.12
uv sync --locked
uv run pytest -q
uv run streamlit run app.py --server.address 127.0.0.1
```

Open [the local app](http://127.0.0.1:8501) or use the address printed in the terminal. Press Ctrl+C to stop.

## Find a dish

- Browse the catalog, type a comma-separated list such as `rice, ডিম, tomatoes`, or select a name from the searchable ingredient list. **Add** builds the list. **Find recipes** includes pending text and enables extra video searches. Tap a chip to remove it or use **Clear all**. Enter up to 12 distinct names with at least one letter and at most 50 characters each.
- **Home** shows all four meal categories and a scrollable cuisine row. Tap a photo to browse **Recipes**. Navigation keeps ingredients, results and filters in this session. Use the magnifier for autocomplete and the plus button for comma-separated ingredients. Tap an active filter to remove it.
- The meal options are **Any**, **Breakfast**, **Main Meal**, **Snacks** and **Dessert**. Main Meal covers both lunch and dinner. A recipe can appear in several categories.
- Use **Search filters** to narrow by cuisine, meal or difficulty. **Others** includes Afghan, Indonesian, Spanish, Mexican, Greek, Japanese and Korean dishes. **Include recipes with missing ingredients** shows complete and partial matches. **Only recipes I can make now** requires every main ingredient. **Find Recipes** applies the filters and closes the panel. **Reset** keeps your ingredients.
- **Surprise Me** prefers complete matches, then draws from eligible recipes using the most available ingredients. Without ingredients, it uses the filtered catalog unless the ready-only filter is on.
- **View Recipe** opens measured ingredients and English cooking instructions. Timings within individual steps guide preparation. If no dish fits, you can search YouTube with your actual ingredients and selected video preferences.
- **Browse Recipe Videos** opens an in-app YouTube browser. **Search on YouTube** works with or without a key. Closing the dialog or choosing **Back to recipes** preserves your ingredients and filters.

## Optional YouTube Data API v3 setup

The local recipe catalog needs no credentials. To enable individual videos, the app operator supplies a server-side key. Visitors do not need to sign in.

1. Choose or create a project in [Google Cloud Console](https://console.cloud.google.com/). Enable [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com).
2. Open [Credentials](https://console.cloud.google.com/apis/credentials), choose **Create credentials → API key** and restrict the key to **YouTube Data API v3**. If the server has fixed outbound IPs, restrict it to those IPs as well. Browser referrer restrictions are unsuitable for this server-side client. Use the project's free quota and monitor usage in the Cloud console.
3. Create `.streamlit/secrets.toml` locally. Put this top-level setting above any TOML sections and replace the placeholder privately.

   ```toml
   YOUTUBE_API_KEY = "YOUR_KEY_HERE"
   ```

4. Restart Streamlit from the project root. For Community Cloud, use the app's **Secrets** settings instead of uploading the file. Never put the key in source, public URLs, chat, screenshots or logs. The local secrets file is ignored by Git. Rotate a key immediately if exposed.
5. For a live smoke test, choose a dish, click **Browse Recipe Videos**, review the privacy terms and agree to load YouTube content. Check thumbnail, title, channel and duration. Choose **Select video**, then press play. **Watch on YouTube** opens the selected video directly if embedded playback is blocked.

See [Google's API registration guide](https://developers.google.com/youtube/registering_an_application), [key security guidance](https://cloud.google.com/docs/authentication/api-keys-best-practices) and [Streamlit Secrets](https://docs.streamlit.io/develop/concepts/connections/secrets-management).

### Video behavior and quota

Uncached searches, including alternate queries, are limited to six per minute and twenty per hour per session. The server also allows at most fifteen per minute and ninety in a rolling 24 hours per process. Cached hits do not count. These counters reset on restart and are independent across replicas. Google's [project quotas](https://developers.google.com/youtube/v3/determine_quota_cost) remain the authoritative limit. Monitor usage and restrict the key to the YouTube Data API. When limits apply, users can still use the search link.

- A first request after consent uses [search.list](https://developers.google.com/youtube/v3/docs/search/list) for up to 25 candidates and, if IDs exist, one batched [videos.list](https://developers.google.com/youtube/v3/docs/videos/list) call. If a batch of IDs produces no playable dish matches, the app tries at most one alternate name. It stops on API errors. Cache keys include the dish aliases and relevance version. No requests are made while matching ingredients. Public metadata is cached in memory for up to six hours across sessions, with a maximum of 256 searches. Restarting clears the cache. Only reopen the browser to retry after an error.
- The query uses the dish, cuisine, primary ingredients and selected language. Results retain YouTube's relevance order. The app skips unavailable or non-embeddable entries and requires a dish name or alias in the title or a corroborated description. It rejects conflicting proteins. Regional names such as Bangladeshi mutton curry can identify Khashir Mangsho without making generic mutton interchangeable with goat in the pantry. Metadata can be incomplete or ambiguous. Neither the actual ingredients nor the spoken language have been verified.
- The browser shows up to five eligible videos. **Any length** is the default and has no duration limit. **Short videos** includes videos up to and including 3 minutes based on YouTube’s reported duration, regardless of format. External search links add a duration hint but cannot enforce the limit.
- If there is no key, no suitable result, a network failure or a quota error, use **Search on YouTube**. If a configured key repeatedly fails, check API enablement, restrictions and [quota](https://developers.google.com/youtube/v3/determine_quota_cost). Playback can also depend on region, browser settings and changes made by the uploader.

## Matching rules

The engine normalizes Unicode, case, whitespace, spelling variants and known aliases from `data/aliases.json`. It deduplicates equivalent names and scores the number of available required ingredients divided by the total required, rounded to a whole percent. Spices, optional toppings and pantry staples do not affect the score.

At least one primary ingredient must match. Secondary ingredients count toward the score but cannot qualify a recipe alone. A primary protein must be available or have a supported substitution alongside another exact primary match. Suggested substitutions leave the original ingredient missing. The ready-only filter requires zero missing main ingredients.

Specific names narrow the match. For example, ভাত (cooked rice) works for Egg Fried Rice, while চাল (dry rice) works for Jeera Rice. The general term `rice` searches both. Specific lentils and noodles also narrow the results. A 100% score covers main ingredients only. Check the measured ingredients, pantry and seasonings in **View Recipe**.

When you specify a recognized meat or seafood, recommendations must use one of those choices. Different meats and seafood never substitute for each other. Lamb, mutton and goat have separate entries. For example, Pakistani cuisine with rice and lamb returns Lamb Yakhni Pulao at 67% (missing onion) and Lamb Biryani at 40% (missing onion, yogurt and tomato).

Complete matches come first, followed by more matched primary ingredients, more total matches, higher percentage, fewer missing ingredients, more available swaps and alphabetical name. Without ingredients, the app follows catalog order.

## Project files

- `app.py`, `logo.svg` and `style.css` implement the responsive UI. Poppins, Inter and Noto Sans Bengali are served locally from `static/fonts/` with their SIL Open Font Licenses.
- `engine.py` loads the local JSON files, normalizes names, suggests swaps and ranks results. `recipes.py` validates input and builds encoded video searches.
- `data/recipes.json` contains meal categories, multilingual dish aliases, ingredient roles, quantities, seasoning, pantry items, methods, variety constraints and local image names. Every required ingredient belongs to exactly one of the primary or secondary lists. Total time and serving metadata remain in the file only.
- `static/feast.webp` is an original AI-generated banner.
- `static/youtube-icon.png` is the unmodified 20px red small-use YouTube Icon from the [official branding guide](https://developers.google.com/youtube/terms/branding-guidelines). It links to YouTube and is used for attribution only. The icon and linked videos belong to their respective owners.
- `static/recipes/` contains 148 individually matched, original AI-generated serving images created with OpenAI image generation for this project. They are photorealistic depictions and can show optional garnishes. No third-party photographs were incorporated. Each 440 × 264 WebP loads locally with browser lazy loading. A missing file leaves a text-only card.
- `youtube.py` reads public YouTube metadata using HTTPS and an API key header. `video_ui.py` provides the consent dialog, results and embedded player. The app does not download videos or autoplay them.
- `tests/` contains pytest and Streamlit AppTest checks. YouTube responses are mocked, so tests need no live key and use no API quota.
- Cooking temperature reference for the recipe instructions: [FoodSafety.gov safe minimum temperatures](https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures).
- Rice handling guidance follows the [Food Standards Agency](https://www.food.gov.uk/print/pdf/node/4286#page=2). Check ingredient labels and allergens before cooking. The recipe methods have not been kitchen-tested as part of the software checks.

## Favourites and settings

Use a heart on a card, in recipe details, beside a video result or in the player to save or remove it. **Favourites** shows saved recipes independently of current search filters. Each video bookmark uses a YouTube video ID and a local dish name. The image comes from the recipe catalog. The embedded player loads only after consent and never autoplays. An unavailable video can be removed individually.

**Settings** saves cuisine, video language and length as defaults for this visit and future visits. Changing search filters temporarily leaves those defaults intact. **Reset preferences** restores Any cuisine, Any language and Any length. **Clear saved favourites** asks for confirmation and leaves preferences intact.

`personal.py` validates browser data and `storage.js` connects Streamlit to localStorage. The key `smart-recipe-finder.profile.v1` belongs to the current origin (scheme, hostname and port) and browser profile. Use the same address after restarting. Different devices and profiles do not sync. People using one shared browser profile share these saves. Clearing site data or closing a private session can erase them. If storage is blocked or full, changes may last only for this session.

No API keys, account information, search history, YouTube titles, channel names, durations or thumbnails are written to the profile. The server reads saved choices into the current session. Public search metadata uses a separate six-hour cache. The [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) govern data retention.

Run `uv run --locked pytest -q` for the Python suite. The browser bridge has additional dependency-free tests using `node --test tests/storage.test.mjs`. Node is only needed for those tests.

## Privacy and deployment

The app uses temporary Streamlit session state and stores no personal accounts or search history. Its optional video browser uses YouTube API Services. After consent, Google receives catalog search terms and preferences. Loading thumbnails and embedded content can share device and network data with Google. YouTube can use cookies and display ads. External searches send the query to YouTube. By using YouTube features you agree to the [YouTube Terms of Service](https://www.youtube.com/t/terms). See [Google's Privacy Policy](https://policies.google.com/privacy) and the [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies).

1. When ready, push the project to a public GitHub repository, including `data/`, `static/`, `.streamlit/config.toml`, all Python app files, `storage.js`, `style.css`, `logo.svg`, `pyproject.toml`, `uv.lock`, `.python-version` and `requirements.txt`. The supplied `.gitignore` excludes local environments, caches and secrets.
2. At [Streamlit Community Cloud](https://share.streamlit.io/), choose **Create app**, then select the existing repository, branch `main` and entry point `app.py`.
3. In **Advanced settings**, choose Python **3.12**. Configure the optional YouTube secret or leave it blank for search links only. Select **Deploy**. Check public access in a signed-out browser.

Keep static serving enabled for the recipe images. Keep the Streamlit pin in both dependency files aligned and regenerate the lockfile with `uv lock` after version changes. See [Streamlit deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).
