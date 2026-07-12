"""
recommender.py
---------------
This is the heart of the ML: given a movie title, find the N most similar
movies using cosine similarity over the TF-IDF vectors built in preprocess.py.

WHAT IS COSINE SIMILARITY, actually?
Each movie's TF-IDF row is a vector -- basically a list of numbers, one per
word in our vocabulary, pointing in some direction in high-dimensional space.
Cosine similarity measures the ANGLE between two vectors, not their length.
A small angle (cosine close to 1) means the two movies emphasize similar
words in similar proportions -- i.e. they're thematically similar. A large
angle (cosine close to 0) means they share almost no distinctive vocabulary.

We don't care about "length" here (e.g. a movie with a longer overview),
which is exactly why cosine similarity is preferred over something like
raw dot product or Euclidean distance for text data.
"""

from difflib import get_close_matches

import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity


class MovieRecommender:
    def __init__(self, df: pd.DataFrame, tfidf_matrix):
        self.df = df.reset_index(drop=True)
        self.tfidf_matrix = tfidf_matrix
        # Build a lowercase-title -> row-index lookup once, so repeated
        # searches don't have to rescan the whole dataframe every time.
        self.title_to_index = {
            title.lower(): idx for idx, title in enumerate(self.df["title"])
        }

    def _resolve_title(self, query: str):
        """
        Users won't always type the exact title casing/spelling. We do an
        exact (case-insensitive) match first, and fall back to a fuzzy
        "closest match" search so "hangoverr" still finds "The Hangover".
        """
        query_lower = query.lower().strip()
        if query_lower in self.title_to_index:
            return self.title_to_index[query_lower]

        close = get_close_matches(
            query_lower, self.title_to_index.keys(), n=1, cutoff=0.6
        )
        if close:
            return self.title_to_index[close[0]]
        return None

    def recommend(self, movie_title: str, top_n: int = 10):
        """
        Returns a list of dicts for the top_n movies most similar to
        movie_title, each with: title, similarity_score (0-1), genre_names,
        director, vote_average, vote_count.

        Returns None if the movie couldn't be found/matched at all.
        """
        idx = self._resolve_title(movie_title)
        if idx is None:
            return None

        # Compute similarity of this ONE movie against every other movie.
        # tfidf_matrix[idx] is a single row (1, n_words); cosine_similarity
        # against the full matrix gives us a similarity score for every movie.
        sim_scores = cosine_similarity(self.tfidf_matrix[idx], self.tfidf_matrix)[0]

        # Pair each score with its row index, sort descending, and drop the
        # movie itself (it will always have similarity 1.0 with itself).
        scored = list(enumerate(sim_scores))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        scored = [pair for pair in scored if pair[0] != idx][:top_n]

        results = []
        for movie_idx, score in scored:
            row = self.df.iloc[movie_idx]
            results.append(
                {
                    "id": int(row["id"]),
                    "title": row["title"],
                    "similarity_score": round(float(score), 4),
                    "genre_names": row["genre_names"],
                    "director": row["director"],
                    # Cast numpy types to native Python types -- FastAPI's
                    # JSON encoder can't serialize numpy.int64/float64 directly.
                    "vote_average": float(row["vote_average"]),
                    "vote_count": int(row["vote_count"]),
                }
            )
        return results

    def get_movie(self, movie_title: str):
        """
        Returns the searched movie's OWN data (not similar movies) --
        used to show it as a reference card so the person can directly
        compare "what I searched" against "what got recommended."
        Same dict shape as recommend()'s results, so it can be enriched
        with live ratings/poster via the same build_ranked_list() function.
        """
        idx = self._resolve_title(movie_title)
        if idx is None:
            return None

        row = self.df.iloc[idx]
        return {
            "id": int(row["id"]),
            "title": row["title"],
            "similarity_score": 1.0,
            "genre_names": row["genre_names"],
            "director": row["director"],
            "vote_average": float(row["vote_average"]),
            "vote_count": int(row["vote_count"]),
        }
