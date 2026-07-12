# Movie Recommender

A content-based movie recommendation system, built as a real ML project — not just an API wrapper.

## The problem this solves

When I want to watch a movie, I usually pick something like *The Hangover*, get a list of similar
suggestions, then manually check IMDb and Rotten Tomatoes ratings for each one before deciding
what to actually watch. This project automates both halves of that process:

1. **Finding similar movies** — a real ML technique (TF-IDF + cosine similarity), not a lookup table.
2. **Ranking them by trustworthy rating data** — pulled live from OMDb (IMDb/RT/Metacritic), combined
   using the same statistical formula IMDb itself uses for its Top 250 (Bayesian weighted rating).

## How it works

### 1. Content-based filtering (the ML core)
Each movie's genres, keywords, top 3 cast members, and director are combined into a single text
"soup." That soup is vectorized with **TF-IDF** (`scikit-learn`), which scores each word by how
distinctive it is to that movie versus the whole dataset. Movies get compared using **cosine
similarity** — the angle between their TF-IDF vectors — so movies sharing themes, cast, or a
director end up close together, regardless of how long their plot descriptions are.

No training step, no GPU — this runs instantly on a laptop.

### 2. Rating aggregation with Bayesian weighting
Raw average ratings are misleading: a movie with 9.5/10 from 40 votes isn't more trustworthy than
one with 8.2/10 from 500,000 votes. The weighted rating formula pulls low-vote-count movies back
toward the dataset average, proportional to how few votes they have:

```
WR = (v / (v + m)) * R + (m / (v + m)) * C
```
- `v` = vote count for the movie
- `m` = minimum votes threshold (tunable)
- `R` = the movie's own rating
- `C` = mean rating across the dataset

### 3. Final ranking
`final_score = alpha * similarity_score + (1 - alpha) * normalized_weighted_rating`

`alpha` is adjustable in the UI — slide it toward "Similarity" to prioritize movies closest in
theme, or toward "Rating" to prioritize quality regardless of how close the match is.

## Tech stack

- **Backend:** FastAPI (Python) — exposes `/api/recommend` and `/api/titles`
- **ML:** pandas + scikit-learn (TfidfVectorizer, cosine_similarity)
- **Ratings:** OMDb API, with local JSON caching to avoid re-hitting rate limits
- **Frontend:** plain HTML/CSS/JS — no framework, just `fetch()` and DOM manipulation

## Project structure

```
movie-recommender/
├── data/
│   ├── tmdb_5000_movies.csv     # sample data included; swap for full Kaggle dataset
│   ├── tmdb_5000_credits.csv    # sample data included; swap for full Kaggle dataset
│   └── ratings_cache.json       # auto-created OMDb response cache
├── src/
│   ├── preprocess.py            # load/clean data, build the TF-IDF matrix
│   ├── recommender.py           # cosine similarity lookup
│   ├── ratings.py                # OMDb fetch + Bayesian weighted rating
│   └── ranker.py                 # blends similarity + rating into final score
├── static/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── main.py                       # FastAPI app
├── requirements.txt
└── README.md
```

## Running it locally

```bash
pip install -r requirements.txt

# Optional but recommended: get a free OMDb API key at
# https://www.omdbapi.com/apikey.aspx and set it before running
export OMDB_API_KEY=your_key_here

uvicorn main:app --reload
```

Then open **http://127.0.0.1:8000** in your browser.

Without an OMDb key, the app still works fully — it just uses the local TMDB `vote_average`
instead of live IMDb/RT/Metacritic scores.

## Using the real dataset

This repo ships with a small 10-movie sample dataset (in the exact TMDB format) so everything
runs out of the box for testing. For the real project:

1. Download **"TMDB 5000 Movie Dataset"** from Kaggle.
2. Replace `data/tmdb_5000_movies.csv` and `data/tmdb_5000_credits.csv` with the real files.
3. No code changes needed — `preprocess.py` already expects this exact column format.

## What I'd explain in an interview

- **Why TF-IDF over plain word counts?** Common words (genre names appearing across the whole
  dataset, or generic overview words) get automatically down-weighted, so rare/distinctive terms
  drive the similarity score instead.
- **Why cosine similarity over Euclidean distance?** It measures direction, not magnitude — so a
  movie with a long overview isn't penalized against one with a short overview.
- **Why not just average the OMDb scores?** Naive averaging lets low-vote-count movies rank
  artificially high. The Bayesian formula is the same fix IMDb uses internally.
- **Limitation:** this is content-based, so it needs metadata (genre/cast/plot) to work and can't
  capture "people with taste like yours also liked X" patterns — that's what collaborative
  filtering is for.

## Possible future improvements

- **Collaborative filtering** using the MovieLens dataset (user-rating matrix + cosine similarity
  or matrix factorization via the `surprise` library) — recommends based on user taste patterns
  instead of movie content, and can surface non-obvious matches content-based filtering would miss.
- **Hybrid model** — blend content-based and collaborative scores together.
- **Poster images** via the TMDB API for a more visual UI.
- Persist the ratings cache to SQLite instead of JSON for concurrent access at scale.
