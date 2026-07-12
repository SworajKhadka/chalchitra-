"""
tmdb.py
-------
Fetches poster images and extra movie details (runtime, tagline, release date)
directly from TMDB's API, using the movie `id` already in our dataset.
"""

import json
import os
import requests

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "tmdb_cache.json")
TMDB_BASE_URL = "https://api.themoviedb.org/3"
IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w342"


def _load_cache():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r") as f:
            return json.load(f)
    return {}


def _save_cache(cache):
    with open(CACHE_PATH, "w") as f:
        json.dump(cache, f, indent=2)


def fetch_poster_url(movie_id: int, api_key: str, cache: dict = None, size: str = "w342"):
    """
    Returns a full poster image URL for the given TMDB movie id, or None if
    no poster is available / the request fails.

    `size` controls image resolution: small card thumbnails use the default
    "w342", while larger uses (like the landing page hero collage) should
    pass a bigger size like "w780" -- otherwise a small image gets stretched
    across a much larger element and looks blurry/pixelated.

    IMPORTANT: a failed request (timeout, network hiccup) is NOT cached --
    only a genuinely successful response is.
    """
    own_cache = cache is None
    if own_cache:
        cache = _load_cache()

    key = f"poster_{size}_{movie_id}"
    if key in cache:
        return cache[key]

    image_base = f"https://image.tmdb.org/t/p/{size}"

    for attempt in range(2):
        try:
            response = requests.get(
                f"{TMDB_BASE_URL}/movie/{movie_id}",
                params={"api_key": api_key},
                timeout=8,
            )
            data = response.json()
            poster_path = data.get("poster_path")
            poster_url = f"{image_base}{poster_path}" if poster_path else None
            cache[key] = poster_url
            if own_cache:
                _save_cache(cache)
            return poster_url
        except (requests.RequestException, ValueError):
            continue

    return None


def fetch_movie_details(movie_id: int, api_key: str):
    """
    Returns fuller details for the movie detail modal: runtime, tagline,
    release date, full overview, poster, and genres. Always hits the API
    fresh (not cached) since this is only called once per user click, not
    once per recommendation list -- caching isn't worth the complexity here.
    Retries once on transient failure before giving up.
    """
    for attempt in range(2):
        try:
            response = requests.get(
                f"{TMDB_BASE_URL}/movie/{movie_id}",
                params={"api_key": api_key},
                timeout=8,
            )
            data = response.json()
            if not data.get("id"):
                return None

            poster_path = data.get("poster_path")
            return {
                "title": data.get("title"),
                "tagline": data.get("tagline"),
                "overview": data.get("overview"),
                "runtime_minutes": data.get("runtime"),
                "release_date": data.get("release_date"),
                "genres": [g["name"] for g in data.get("genres", [])],
                "poster_url": f"{IMAGE_BASE_URL}{poster_path}" if poster_path else None,
            }
        except (requests.RequestException, ValueError, KeyError):
            continue  # transient failure -- try once more

    return None
