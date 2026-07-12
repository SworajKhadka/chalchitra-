"""
ranker.py
---------
Takes the output of recommender.py (movies similar to the searched title,
each with a similarity_score) and blends it with rating data from ratings.py
to produce ONE final ranked list -- this is the piece that mirrors what you
described doing manually: "check IMDb/RT scores of the recommended movies
and pick the best one".

FINAL SCORE FORMULA:
final_score = alpha * similarity_score + (1 - alpha) * normalized_rating

alpha controls how much weight goes to "how similar is this to what I
searched" vs "how good is this movie, period". alpha=0.5 is a balanced
default -- tune it and mention in your interview WHY you picked that value.
"""

from .ratings import fetch_ratings, combined_average, bayesian_weighted_rating
from .tmdb import fetch_poster_url


def preliminary_rank(similar_movies: list, dataset_mean_rating: float, alpha: float = 0.5):
    """
    A FAST, network-free ranking pass over a large candidate pool, using
    only the local TMDB vote_average/vote_count already in memory. No OMDb
    or poster API calls happen here -- this keeps response times fast even
    with a wide candidate pool, since expensive network calls only happen
    later on the small trimmed list (see build_ranked_list).
    """
    scored = []
    for movie in similar_movies:
        weighted_rating = bayesian_weighted_rating(
            rating=movie.get("vote_average"),
            vote_count=movie.get("vote_count", 0),
            dataset_mean=dataset_mean_rating,
        )
        normalized_rating = (weighted_rating or 0) / 10
        final_score = alpha * movie["similarity_score"] + (1 - alpha) * normalized_rating
        scored.append({**movie, "final_score": round(final_score, 4)})

    scored.sort(key=lambda m: m["final_score"], reverse=True)
    return scored


def build_ranked_list(similar_movies: list, api_key: str, dataset_mean_rating: float, alpha: float = 0.5, tmdb_api_key: str = ""):
    """
    similar_movies: output of MovieRecommender.recommend() -- list of dicts
                     with at least 'title', 'similarity_score', 'vote_average',
                     'vote_count'.
    api_key: OMDb API key.
    dataset_mean_rating: average vote_average across the whole local dataset,
                          used as C in the Bayesian formula.
    alpha: weight given to similarity vs. rating in the final blended score.

    Returns the same list of dicts, each enriched with:
        - omdb_ratings: {"imdb": ..., "rotten_tomatoes": ..., "metacritic": ...}
        - weighted_rating: Bayesian-adjusted rating (0-10 scale)
        - final_score: blended similarity + rating score, used for sorting
    Sorted descending by final_score.
    """
    cache = {}
    poster_cache = {}
    enriched = []

    for movie in similar_movies:
        omdb_ratings = fetch_ratings(movie["title"], api_key, cache=cache)
        omdb_avg = combined_average(omdb_ratings)

        poster_url = None
        if tmdb_api_key:
            poster_url = fetch_poster_url(movie["id"], tmdb_api_key, cache=poster_cache)

        # Prefer live OMDb data when available; fall back to the local TMDB
        # vote_average so the app still works if OMDb has no entry / API
        # key is missing / rate limit hit.
        base_rating = omdb_avg if omdb_avg is not None else movie.get("vote_average")

        weighted_rating = bayesian_weighted_rating(
            rating=base_rating,
            vote_count=movie.get("vote_count", 0),
            dataset_mean=dataset_mean_rating,
        )

        normalized_rating = (weighted_rating or 0) / 10  # scale to 0-1 to match similarity_score
        final_score = alpha * movie["similarity_score"] + (1 - alpha) * normalized_rating

        enriched.append(
            {
                **movie,
                "omdb_ratings": omdb_ratings,
                "weighted_rating": weighted_rating,
                "final_score": round(final_score, 4),
                "poster_url": poster_url,
            }
        )

    enriched.sort(key=lambda m: m["final_score"], reverse=True)
    return enriched
