const movieInput = document.getElementById("movieInput");
const searchBtn = document.getElementById("searchBtn");
const resultsDiv = document.getElementById("results");
const statusDiv = document.getElementById("status");
const modeButtons = document.querySelectorAll(".mode-btn");
const alphaCaption = document.getElementById("alphaCaption");
let currentAlpha = 0.5;

const modeCaptions = {
  "1.0": "Showing the most thematically similar movies to your search, regardless of rating.",
  "0.5": "Showing a mix of thematically similar movies and their overall rating quality.",
  "0.0": "Showing the highest-rated movies among a wide pool of similar titles."
};

modeButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    modeButtons.forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentAlpha = parseFloat(btn.dataset.alpha);
    alphaCaption.textContent = modeCaptions[btn.dataset.alpha];
  });
});
const titleSuggestions = document.getElementById("titleSuggestions");
const landingTitleSuggestions = document.getElementById("landingTitleSuggestions");

// Populate the autocomplete list once, on page load.
fetch("/api/titles")
  .then((res) => res.json())
  .then((data) => {
    data.titles.forEach((title) => {
      const option = document.createElement("option");
      option.value = title;
      titleSuggestions.appendChild(option);

      const landingOption = document.createElement("option");
      landingOption.value = title;
      landingTitleSuggestions.appendChild(landingOption);
    });
  })
  .catch(() => {
    // Fails silently -- autocomplete is a nice-to-have, not critical.
  });

async function fetchRecommendations() {
  const movie = movieInput.value.trim();
  if (!movie) {
    statusDiv.textContent = "Type a movie title first.";
    return;
  }

  const alpha = currentAlpha.toFixed(2);

  statusDiv.textContent = "Finding similar movies...";
  resultsDiv.innerHTML = "";

  try {
    const response = await fetch(
      `/api/recommend?movie=${encodeURIComponent(movie)}&top_n=8&alpha=${alpha}`
    );

    if (!response.ok) {
      const err = await response.json();
      statusDiv.textContent = err.detail || "Something went wrong.";
      return;
    }

    const data = await response.json();
    statusDiv.textContent = `Recommendations based on "${data.query}"`;
    renderReference(data.reference);
    renderResults(data.results);
  } catch (e) {
    statusDiv.textContent = "Couldn't reach the server. Is the backend running?";
  }
}

function renderReference(movie) {
  const container = document.getElementById("referenceCard");
  if (!movie) {
    container.innerHTML = "";
    return;
  }

  const genres = (movie.genre_names || []).join(", ") || "—";
  const imdb = movie.omdb_ratings?.imdb ?? "N/A";
  const rt = movie.omdb_ratings?.rotten_tomatoes ?? "N/A";
  const meta = movie.omdb_ratings?.metacritic ?? "N/A";
  const posterHtml = movie.poster_url
    ? `<img class="poster" src="${movie.poster_url}" alt="${movie.title} poster" />`
    : `<div class="poster poster-placeholder"><span class="poster-icon">🎬</span><span class="poster-title">${movie.title}</span></div>`;

  container.innerHTML = `
    <p class="reference-label">You searched for</p>
    <div class="card reference-card" data-movie-id="${movie.id}">
      <div class="reference-poster-wrap">${posterHtml}</div>
      <div class="reference-info">
        <h2>${movie.title}</h2>
        <div class="meta">${genres} • dir. ${movie.director || "Unknown"}</div>
        <div class="reference-scores">
          <div class="score-row"><span>IMDb</span><span>${imdb}</span></div>
          <div class="score-row"><span>Rotten Tomatoes</span><span>${rt}</span></div>
          <div class="score-row"><span>Metacritic</span><span>${meta}</span></div>
          <div class="score-row"><span>Weighted Rating</span><span>${movie.weighted_rating ?? "N/A"}</span></div>
        </div>
      </div>
    </div>
  `;
  container.querySelector(".reference-card").addEventListener("click", () => openDetailsModal(movie));
}

function renderResults(results) {
  resultsDiv.innerHTML = "";

  results.forEach((movie) => {
    const card = document.createElement("div");
    card.className = "card";
    card.dataset.movieId = movie.id;

    const genres = (movie.genre_names || []).join(", ") || "—";
    const imdb = movie.omdb_ratings?.imdb ?? "N/A";
    const rt = movie.omdb_ratings?.rotten_tomatoes ?? "N/A";
    const meta = movie.omdb_ratings?.metacritic ?? "N/A";
    const posterHtml = movie.poster_url
      ? `<img class="poster" src="${movie.poster_url}" alt="${movie.title} poster" />`
      : `<div class="poster poster-placeholder">
           <span class="poster-icon">🎬</span>
           <span class="poster-title">${movie.title}</span>
         </div>`;

    card.innerHTML = `
      ${posterHtml}
      <h3>${movie.title}</h3>
      <div class="meta">${genres} • dir. ${movie.director || "Unknown"}</div>
      <div class="score-row"><span>Similarity</span><span>${(movie.similarity_score * 100).toFixed(1)}%</span></div>
      <div class="score-row"><span>IMDb</span><span>${imdb}</span></div>
      <div class="score-row"><span>Rotten Tomatoes</span><span>${rt}</span></div>
      <div class="score-row"><span>Metacritic</span><span>${meta}</span></div>
      <div class="score-row"><span>Weighted Rating</span><span>${movie.weighted_rating ?? "N/A"}</span></div>
      <div class="final-score">Final Score: ${(movie.final_score * 100).toFixed(1)}%</div>
    `;
    card.addEventListener("click", () => openDetailsModal(movie));
    resultsDiv.appendChild(card);
  });
}

async function openDetailsModal(movie) {
  const modal = document.getElementById("detailsModal");
  const body = document.getElementById("detailsBody");

  const genres = (movie.genre_names || []).join(", ") || "—";
  const posterHtml = movie.poster_url
    ? `<img class="modal-poster" src="${movie.poster_url}" alt="${movie.title} poster" />`
    : `<div class="poster poster-placeholder modal-poster"><span class="poster-icon">🎬</span><span class="poster-title">${movie.title}</span></div>`;

  // Show what we already know immediately (already have this from the
  // recommend response) -- no need to block the whole modal on a network
  // call just to show info the person already saw on the card.
  body.innerHTML = `
    ${posterHtml}
    <h2>${movie.title}</h2>
    <p class="modal-meta">${genres} • dir. ${movie.director || "Unknown"}</p>
    <p class="modal-loading">Loading extended details...</p>
  `;
  modal.classList.add("open");

  try {
    const response = await fetch(`/api/movie/${movie.id}`);
    const loadingEl = document.querySelector(".modal-loading");
    if (!response.ok) {
      // TMDB genuinely has no record for this id, or the request failed --
      // keep showing the local info already rendered above instead of
      // replacing it with a blunt error message.
      if (loadingEl) loadingEl.textContent = "Extended details aren't available for this title.";
      return;
    }
    const d = await response.json();
    if (loadingEl) {
      loadingEl.outerHTML = `
        ${d.tagline ? `<p class="tagline">"${d.tagline}"</p>` : ""}
        <p class="modal-meta">${d.runtime_minutes ? d.runtime_minutes + " min" : ""} ${d.release_date ? "• " + d.release_date : ""}</p>
        <p>${d.overview || ""}</p>
      `;
    }
  } catch (e) {
    const loadingEl = document.querySelector(".modal-loading");
    if (loadingEl) loadingEl.textContent = "Couldn't reach the server for extended details.";
  }
}

document.getElementById("modalClose").addEventListener("click", () => {
  document.getElementById("detailsModal").classList.remove("open");
});
document.getElementById("detailsModal").addEventListener("click", (e) => {
  if (e.target.id === "detailsModal") e.target.classList.remove("open");
});

searchBtn.addEventListener("click", fetchRecommendations);
movieInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") fetchRecommendations();
});

function loadHeroCollage() {
  const tiles = Array.from(document.querySelectorAll(".hero-tile-img"));
  let usedUrls = new Set();

  function setTileImage(img, url) {
    img.classList.remove("loaded");
    const preload = new Image();
    preload.onload = () => {
      img.src = url;
      requestAnimationFrame(() => img.classList.add("loaded"));
    };
    preload.src = url;
  }

  fetch("/api/landing-posters")
    .then((res) => res.json())
    .then((data) => {
      const pool = (data.posters || []).map((p) => p.poster_url).filter(Boolean);
      if (pool.length === 0) return;

      tiles.forEach((img, idx) => {
        const url = pool[idx % pool.length];
        usedUrls.add(url);
        setTileImage(img, url);
      });

      setInterval(() => {
        if (pool.length <= tiles.length) return;
        const tileIdx = Math.floor(Math.random() * tiles.length);
        const candidates = pool.filter((u) => !usedUrls.has(u));
        if (candidates.length === 0) return;
        const nextUrl = candidates[Math.floor(Math.random() * candidates.length)];
        const img = tiles[tileIdx];
        img.classList.remove("loaded");
        setTimeout(() => {
          usedUrls.delete(img.src);
          usedUrls.add(nextUrl);
          setTileImage(img, nextUrl);
        }, 700);
      }, 6000);
    })
    .catch(() => {});
}

function goToAppWithQuery(query) {
  document.getElementById("landingView").style.display = "none";
  document.getElementById("appView").style.display = "block";
  if (query) {
    document.getElementById("movieInput").value = query;
    fetchRecommendations();
  }
}

const MOVIE_QUOTES = [
  { text: "Here's looking at you, kid.", movie: "Casablanca" },
  { text: "I'll be back.", movie: "The Terminator" },
  { text: "May the Force be with you.", movie: "Star Wars" },
  { text: "You can't handle the truth!", movie: "A Few Good Men" },
  { text: "Life is like a box of chocolates.", movie: "Forrest Gump" },
  { text: "I'm gonna make him an offer he can't refuse.", movie: "The Godfather" },
  { text: "Why so serious?", movie: "The Dark Knight" },
  { text: "There's no place like home.", movie: "The Wizard of Oz" },
];

function rotateQuotes() {
  const el = document.getElementById("rotatingQuote");
  let i = 0;
  function show() {
    const q = MOVIE_QUOTES[i % MOVIE_QUOTES.length];
    el.style.opacity = 0;
    setTimeout(() => {
      el.textContent = `"${q.text}" — ${q.movie}`;
      el.style.opacity = 1;
    }, 300);
    i++;
  }
  show();
  setInterval(show, 4000);
}

document.getElementById("landingSearchBtn").addEventListener("click", () => {
  goToAppWithQuery(document.getElementById("landingMovieInput").value.trim());
});
document.getElementById("landingMovieInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") goToAppWithQuery(document.getElementById("landingMovieInput").value.trim());
});
document.getElementById("skipSearchLink").addEventListener("click", (e) => {
  e.preventDefault();
  goToAppWithQuery(null);
});

loadHeroCollage();
rotateQuotes();
