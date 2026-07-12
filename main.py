from dotenv import load_dotenv
load_dotenv()

"""
main.py
-------
FastAPI backend. On startup, it loads the dataset once and builds the TF-IDF
matrix once (this is fast -- no training loop, just vectorizing text -- so
it happens instantly even on a laptop). Every /recommend request then just
does a cosine similarity lookup against the already-built matrix, which is
very cheap.

Run with:  uvicorn main:app --reload
Then open: http://127.0.0.1:8000
"""

import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from src.preprocess import load_and_prepare, build_tfidf_matrix
from src.recommender import MovieRecommender
from src.ranker import build_ranked_list, preliminary_rank
from src.tmdb import fetch_movie_details, fetch_poster_url

# ---- Config ----
# Put your real OMDb key here, or set the OMDB_API_KEY environment variable.
# Get a free key at https://www.omdbapi.com/apikey.aspx
OMDB_API_KEY = os.environ.get("OMDB_API_KEY", "your_omdb_api_key_here")
TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "your_tmdb_api_key_here")

app = FastAPI(title="Movie Recommender API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Load data + build ML pipeline ONCE at startup ----
df = load_and_prepare(
    movies_path="data/tmdb_5000_movies.csv",
    credits_path="data/tmdb_5000_credits.csv",
)
vectorizer, tfidf_matrix = build_tfidf_matrix(df)
recommender = MovieRecommender(df, tfidf_matrix)
DATASET_MEAN_RATING = df["vote_average"].mean()


@app.get("/api/recommend")
def recommend(
    movie: str = Query(..., description="Movie title to base recommendations on"),
    top_n: int = Query(6, ge=1, le=20),
    alpha: float = Query(0.5, ge=0.0, le=1.0, description="similarity vs rating weight"),
):
    # Phase 1: wide net using cosine similarity only (cheap, local, no network).
    CANDIDATE_POOL_SIZE = 40
    similar = recommender.recommend(movie, top_n=CANDIDATE_POOL_SIZE)
    if similar is None:
        raise HTTPException(
            status_code=404,
            detail=f"Couldn't find a movie matching '{movie}' in the dataset.",
        )

    # Phase 2: rank using local data only, then trim to what we'll display.
    preliminary = preliminary_rank(similar, dataset_mean_rating=DATASET_MEAN_RATING, alpha=alpha)
    top_candidates = preliminary[:top_n]

    # Phase 3: spend network calls (OMDb + TMDB posters) only on the trimmed list.
    effective_tmdb_key = "" if TMDB_API_KEY == "your_tmdb_api_key_here" else TMDB_API_KEY
    effective_omdb_key = "" if OMDB_API_KEY == "your_omdb_api_key_here" else OMDB_API_KEY

    ranked = build_ranked_list(
        top_candidates,
        api_key=effective_omdb_key,
        dataset_mean_rating=DATASET_MEAN_RATING,
        alpha=alpha,
        tmdb_api_key=effective_tmdb_key,
    )

    # Also enrich the SEARCHED movie itself, so the frontend can show it as
    # a reference card to compare recommendations against.
    reference_movie = recommender.get_movie(movie)
    reference_enriched = None
    if reference_movie is not None:
        reference_enriched = build_ranked_list(
            [reference_movie],
            api_key=effective_omdb_key,
            dataset_mean_rating=DATASET_MEAN_RATING,
            alpha=alpha,
            tmdb_api_key=effective_tmdb_key,
        )[0]

    return {"query": movie, "reference": reference_enriched, "results": ranked}


@app.get("/api/movie/{movie_id}")
def movie_details(movie_id: int):
    """Fetches fuller info for the detail modal when a user clicks a movie card."""
    if TMDB_API_KEY == "your_tmdb_api_key_here":
        raise HTTPException(status_code=503, detail="TMDB_API_KEY is not configured on the server.")

    details = fetch_movie_details(movie_id, TMDB_API_KEY)
    if details is None:
        raise HTTPException(status_code=404, detail=f"No TMDB details found for movie id {movie_id}.")
    return details


@app.get("/api/titles")
def list_titles():
    """Used by the frontend to power a simple autocomplete/suggestions list."""
    return {"titles": sorted(df["title"].tolist())}


# A small curated set of well-known titles for the landing page's poster
# collage background. Best-effort: any title not in the local dataset, or
# with no poster available, is silently skipped.
CURATED_LANDING_TITLES = [
    "The Godfather", "Pulp Fiction", "The Dark Knight", "Fight Club",
    "Forrest Gump", "Inception", "The Shawshank Redemption", "Interstellar",
    "Goodfellas", "The Matrix", "Se7en", "The Departed",
]


@app.get("/api/landing-posters")
def landing_posters():
    if TMDB_API_KEY == "your_tmdb_api_key_here":
        return {"posters": []}

    poster_cache = {}
    posters = []
    for title in CURATED_LANDING_TITLES:
        movie = recommender.get_movie(title)
        if movie is None:
            continue
        poster_url = fetch_poster_url(movie["id"], TMDB_API_KEY, cache=poster_cache, size="w780")
        if poster_url:
            posters.append({"title": movie["title"], "poster_url": poster_url})
    return {"posters": posters}


# ---- Serve the frontend ----
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def serve_index():
    return FileResponse(os.path.join("static", "index.html"))
