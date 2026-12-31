from urllib.parse import parse_qs, urlsplit

import pytest

from recipes import ingredients, suggestions


@pytest.mark.parametrize("raw", ["", "  ", ", ،，", "!!!", "a" * 51,
                                 ",".join(f"item{i}" for i in range(13))])
def test_invalid_input(raw):
    with pytest.raises(ValueError):
        ingredients(raw)


def test_normalization():
    assert ingredients("Egg, egg,  red   pepper، ডাল，عدس、,") == [
        "Egg", "red pepper", "ডাল", "عدس"
    ]


def test_encoded_links():
    names = ["fish & chips", "ডাল", "50%+? #豆", "أرز"]
    links = list(suggestions(names, "Middle Eastern", "Arabic", "Main Meal", "Short videos"))
    assert len(set(links)) == 3
    for query, url in links:
        parsed = urlsplit(url)
        assert url.isascii() and " " not in url
        assert (parsed.scheme, parsed.netloc, parsed.path, parsed.fragment) == (
            "https", "www.youtube.com", "/results", ""
        )
        assert parse_qs(parsed.query) == {"search_query": [query]}
        assert all(x in query for x in names + ["Middle Eastern", "Arabic", "main meal", "up to 3 minutes"])


def test_defaults_and_other():
    assert next(suggestions(["rice"]))[0] == "rice recipe"
    query, _ = next(suggestions(["rice"], "Others", video="Short videos", other="Korean"))
    assert query == "Korean rice recipe short video up to 3 minutes"


def test_no_empty_links():
    with pytest.raises(ValueError):
        list(suggestions([]))
