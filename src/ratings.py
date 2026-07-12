"""
ratings.py
----------
Fetches IMDb / Rotten Tomatoes / Metacritic scores from the OMDb API for a
given movie title, caches them locally so we don't re-hit the API (OMDb's
free tier is rate-limited to 1000 requests/day), and computes a single
"weighted rating" score per movie using the same formula IMDb itself uses
for its Top 250 list.

WHY WEIGHTED, NOT JUST AVERAGE?
A movie with a 9.5/10 IMDb score from only 40 votes is NOT more trustworthy
than a movie with 8.2/10 from 500,000 votes -- the first number is basically
noise. The Bayesian formula below pulls low-vote-count movies' scores back
toward the overall dataset average, proportional to how few votes they have.
This is the exact same idea behind IMDb's own "weighted rating" system.
"""

import json
import os
import requests

CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "ratings_cache.json")
OMDB_URL = "http://www.omdbapi.com/"


def _load_cache():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r") as f:
            return json.load(f)
    return {}


def _save_cache(cache):
    with open(CACHE_PATH, "w") as f:
        json.dump(cache, f, indent=2)


def fetch_ratings(title: str, api_key: str, cache: dict = None):
    """
    Fetches ratings for a single movie title from OMDb.
    Returns a dict: {"imdb": float or None, "rotten_tomatoes": float or None,
                      "metacritic": float or None} -- all normalized to a
    0-10 scale so they're directly comparable.

    Uses a local JSON cache so the same title is never fetched twice across
    runs. Pass in an existing `cache` dict to batch multiple lookups without
    re-reading/writing the file every single call.
    """
    own_cache = cache is None
    if own_cache:
        cache = _load_cache()

    key = title.lower().strip()
    if key in cache:
        return cache[key]

    result = {"imdb": None, "rotten_tomatoes": None, "metacritic": None}
    try:
        response = requests.get(
            OMDB_URL, params={"t": title, "apikey": api_key}, timeout=5
        )
        data = response.json()

        if data.get("Response") == "True":
            # IMDb rating already comes as X/10.
            if data.get("imdbRating") not in (None, "N/A"):
                result["imdb"] = float(data["imdbRating"])

            # Ratings list contains RT (as "xx%") and Metacritic (as "xx/100")
            for source in data.get("Ratings", []):
                if source["Source"] == "Rotten Tomatoes":
                    pct = source["Value"].replace("%", "")
                    result["rotten_tomatoes"] = round(float(pct) / 10, 2)
                elif source["Source"] == "Metacritic":
                    score = source["Value"].split("/")[0]
                    result["metacritic"] = round(float(score) / 10, 2)
    except (requests.RequestException, ValueError, KeyError):
        # Network hiccup or unexpected response shape -- fail soft, keep Nones.
        pass

    cache[key] = result
    if own_cache:
        _save_cache(cache)
    return result


def combined_average(ratings: dict):
    """Simple average across whichever sources actually returned a value."""
    values = [v for v in ratings.values() if v is not None]
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def bayesian_weighted_rating(rating: float, vote_count: int, dataset_mean: float, min_votes: int = 1000):
    """
    IMDb's formula: WR = (v / (v + m)) * R + (m / (v + m)) * C

    v = number of votes for this movie
    m = minimum votes required to be treated as "trustworthy" (tune this --
        higher m means low-vote movies get pulled harder toward the mean)
    R = this movie's own average rating
    C = the mean rating across the whole dataset

    Intuition: as v grows relative to m, WR approaches R (we trust the movie's
    own score more). As v shrinks, WR is dragged toward C (the safe default).
    """
    if rating is None or vote_count is None:
        return None
    v, m, R, C = vote_count, min_votes, rating, dataset_mean
    return round((v / (v + m)) * R + (m / (v + m)) * C, 3)
