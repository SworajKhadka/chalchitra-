"""
preprocess.py
--------------
Loads the raw TMDB movies + credits CSVs, extracts the fields we care about
(genres, overview, keywords, top cast, director), and combines them into a
single text "soup" per movie. That soup is what we'll feed into TF-IDF.

WHY a "soup"? TF-IDF works on plain text. A movie doesn't come as plain text
by default -- its genres/cast/director are structured data. So we flatten
everything into one text blob per movie, e.g.:

    "comedy bachelorparty lasvegas wedding bradleycooper edhelms
     zachgalifianakis toddphillips three buddies wake up from a
     bachelor party..."

Then TF-IDF treats each movie's soup like a "document" and turns it into a
vector of word-importance scores. Movies with overlapping important words
end up with similar vectors -- which is exactly what we want for finding
"movies like Hangover".
"""

import ast
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer


def _safe_literal_eval(value):
    """
    TMDB stores genres/cast/crew/keywords as strings that LOOK like Python
    lists of dicts, e.g. '[{"name": "Comedy"}]'. ast.literal_eval turns that
    string back into an actual Python list. If the field is missing/broken,
    we just return an empty list instead of crashing.
    """
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError, TypeError):
        return []


def _extract_names(list_of_dicts, key="name", limit=None):
    """Pull out the 'name' field from a list of dicts, e.g. genres or cast."""
    names = [d.get(key, "") for d in list_of_dicts if isinstance(d, dict)]
    if limit:
        names = names[:limit]
    return names


def _extract_director(crew_list):
    """Find the person whose job is 'Director' in the crew list."""
    for member in crew_list:
        if isinstance(member, dict) and member.get("job") == "Director":
            return member.get("name", "")
    return ""


def load_and_prepare(
    movies_path="data/tmdb_5000_movies.csv",
    credits_path="data/tmdb_5000_credits.csv",
):
    """
    Loads the two CSVs, merges them on movie id, engineers the 'soup' text
    feature, and returns a clean DataFrame ready for TF-IDF.
    """
    movies = pd.read_csv(movies_path)
    credits = pd.read_csv(credits_path)

    # The public TMDB 5000 dataset has a known data quality issue: a handful
    # of rows share duplicate 'id' values. Deduplicating here, before the
    # merge, guarantees each id maps to exactly one movie.
    movies = movies.drop_duplicates(subset="id", keep="first")
    credits = credits.drop_duplicates(subset="movie_id", keep="first")

    # credits.csv has its own 'title' column -- drop it before merging so we
    # don't end up with duplicate/conflicting title columns after the join.
    credits = credits.drop(columns=["title"], errors="ignore")
    credits = credits.rename(columns={"movie_id": "id"})

    df = movies.merge(credits, on="id", how="left")

    # Parse the stringified-list columns into real Python objects.
    df["genres_parsed"] = df["genres"].fillna("[]").apply(_safe_literal_eval)
    df["keywords_parsed"] = df["keywords"].fillna("[]").apply(_safe_literal_eval)
    df["cast_parsed"] = df["cast"].fillna("[]").apply(_safe_literal_eval)
    df["crew_parsed"] = df["crew"].fillna("[]").apply(_safe_literal_eval)

    df["genre_names"] = df["genres_parsed"].apply(_extract_names)
    df["keyword_names"] = df["keywords_parsed"].apply(_extract_names)
    # Only take top 3 cast members -- the lead actors matter more for
    # "similar vibe" than someone's 40th supporting role credit.
    df["cast_names"] = df["cast_parsed"].apply(lambda x: _extract_names(x, limit=3))
    df["director"] = df["crew_parsed"].apply(_extract_director)

    df["overview"] = df["overview"].fillna("")

    def build_soup(row):
        # Strip spaces from multi-word names so "Todd Phillips" becomes
        # "toddphillips" -- otherwise TF-IDF would treat "Todd" and
        # "Phillips" as separate, generic words shared by unrelated people.
        genres = " ".join(row["genre_names"]).lower()
        keywords = " ".join(row["keyword_names"]).lower()
        cast = " ".join(n.replace(" ", "") for n in row["cast_names"]).lower()
        director = row["director"].replace(" ", "").lower()
        overview = row["overview"].lower()
        # Repeat genres/director text so they carry more weight than the
        # free-form overview text, which is longer but less precise.
        return f"{genres} {genres} {keywords} {cast} {director} {director} {overview}"

    df["soup"] = df.apply(build_soup, axis=1)

    # Keep only what the rest of the app needs downstream.
    df = df.reset_index(drop=True)
    return df[["id", "title", "genre_names", "director", "vote_average", "vote_count", "soup"]]


def build_tfidf_matrix(df):
    """
    Converts the 'soup' text column into a TF-IDF matrix.

    TF-IDF (Term Frequency - Inverse Document Frequency) scores each word in
    each movie's soup by: how often it appears in THIS movie (TF) vs. how
    common it is across ALL movies (IDF). Common words like "the" or "movie"
    get a low score everywhere. Distinctive words like "lasvegas" or a rare
    director's name get a high score only where they matter -- which is
    exactly the signal we want for similarity.
    """
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf_matrix = vectorizer.fit_transform(df["soup"])
    return vectorizer, tfidf_matrix


if __name__ == "__main__":
    # Quick manual check when running this file directly.
    data = load_and_prepare()
    print(data[["title", "genre_names", "director"]].head())
    vec, matrix = build_tfidf_matrix(data)
    print("TF-IDF matrix shape:", matrix.shape)
