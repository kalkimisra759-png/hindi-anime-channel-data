/* Hindi Dubbed Anime Atlas — interactive report.
   Data: data/shows.json (built by scripts/build_tracker.py from the raw dump).
   Every show is Hindi dubbed; promos/PVs/clutter were removed at build time. */
"use strict";

let SHOWS = [];
let MX = [];
let CHANNELS = [];
let TOTALS = {};
let filtered = [];
let lastFocused = null;
let openShowKey = null;

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const CHANNEL_COLORS = {
  "Muse India": "#ff4d6d",
  "Muse Hindi Dub": "#ffb02e",
  "Ani-One India": "#22d3ee",
  "Anime Times India": "#2ee6a8",
  "Amazon MX Player": "#00a8e1",
};

/* ---------- deterministic poster art ---------- */
function hashHue(name) {
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return h % 360;
}
function palette(name) {
  const h = hashHue(name);
  return { a: `hsl(${h} 85% 54%)`, b: `hsl(${(h + 55) % 360} 85% 40%)` };
}
function monogram(name) {
  const words = name.replace(/[^A-Za-z0-9 ]/g, " ").trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "?";
  return (words[0][0] + (words[1] ? words[1][0] : "")).toUpperCase();
}
function channelDots(channels) {
  return `<span class="channel-dots" aria-hidden="true">${channels.map((c) =>
    `<i style="background:${CHANNEL_COLORS[c] || "#8b5cf6"}" title="${esc(c)}"></i>`).join("")}</span>`;
}

/* ---------- artwork ---------- */
window.posterFail = (img) => {
  const list = (img.dataset.fallbacks || "").split("|").filter(Boolean);
  if (list.length) {
    const next = list.shift();
    img.dataset.fallbacks = list.join("|");
    img.classList.remove("loaded");
    img.src = next;
  } else if (img.classList.contains("drawer-img")) {
    img.hidden = true;
  } else {
    img.remove();
  }
};
function posterTag(show, cls) {
  const url = show.poster;
  if (!url) return "";
  const fallbacks = (show.posterCandidates || []).filter((u) => u && u !== url).join("|");
  return `<img class="${cls}" src="${esc(url)}" data-poster-key="${esc(show.key)}" data-fallbacks="${esc(fallbacks)}" alt="" loading="lazy" aria-hidden="true" onload="this.classList.add('loaded')" onerror="posterFail(this)">`;
}
function slugKey(t) {
  return String(t).toLowerCase().replace(/×/g, " x ").replace(/\(\d{4}\)/g, " ").replace(/[^a-z0-9]+/g, " ").trim().replace(/\s+/g, " ");
}
const ANILIST_SEARCH = {
  "Bleach: Thousand-Year Blood War": "Bleach: Sennen Koukaisen-hen",
  "A Mortal's Journey": "Fanren Xiu Xian Zhuan",
  "Legend of Exorcism": "Zhu Yao",
  "Heaven Official's Blessing": "Tian Guan Ci Fu",
  "Welcome to Demon School! Iruma-kun": "Mairimashita! Iruma-kun",
  "Re:ZERO -Starting Life in Another World-": "Re:Zero kara Hajimeru Isekai Seikatsu",
  "That Time I Got Reincarnated as a Slime": "Tensei shitara Slime Datta Ken",
  "Campfire Cooking in Another World with My Absurd Skill": "Tondemo Skill de Isekai Hourou Meshi",
  "Kuroko's Basketball": "Kuroko no Basket",
};
function normTokens(t) {
  return new Set(String(t || "").toLowerCase().replace(/[^a-z0-9]+/g, " ").split(/\s+/).filter((w) => w && !["the", "a", "an", "of", "to"].includes(w)));
}
function titleSimilar(showName, cand) {
  const A = normTokens(showName), B = normTokens(cand);
  if (!A.size || !B.size) return false;
  let n = 0;
  A.forEach((w) => { if (B.has(w)) n++; });
  return n / Math.min(A.size, B.size) >= 0.6;
}
function applyPoster(show, url) {
  if (!url) return;
  const old = show.poster;
  show.poster = url;
  const escKey = show.key.replace(/"/g, "");
  document.querySelectorAll(`img[data-poster-key="${escKey}"]`).forEach((img) => {
    const fallbacks = [...new Set([img.src, old, ...(show.posterCandidates || [])].filter((u) => u && u !== url))];
    img.dataset.fallbacks = fallbacks.join("|");
    if (img.src !== url) { img.classList.remove("loaded"); img.src = url; }
  });
  const mkImg = (cls) => {
    const img = new Image();
    img.className = cls; img.alt = ""; img.setAttribute("aria-hidden", "true"); img.loading = "lazy";
    img.dataset.posterKey = show.key;
    img.dataset.fallbacks = (show.posterCandidates || []).join("|");
    img.onload = () => img.classList.add("loaded");
    img.onerror = () => window.posterFail(img);
    img.src = url;
    return img;
  };
  document.querySelectorAll(`.card[data-key="${escKey}"] .card-poster`).forEach((p) => {
    if (!p.querySelector(".card-img")) p.prepend(mkImg("card-img"));
  });
  document.querySelectorAll(`.spot-card[data-key="${escKey}"] .spot-mono`).forEach((p) => {
    if (!p.querySelector(".spot-img")) p.appendChild(mkImg("spot-img"));
  });
  document.querySelectorAll(`.mx-row[data-mx-key="${escKey}"] .mx-thumb`).forEach((p) => {
    if (!p.querySelector("img")) p.appendChild(mkImg("mx-thumb-img"));
  });
  if (openShowKey === show.key) {
    const m = $("#mImg");
    if (m) { m.dataset.fallbacks = (show.posterCandidates || []).join("|"); m.onerror = () => window.posterFail(m); m.src = url; m.hidden = false; }
  }
}
async function fetchTimeout(url, opts, ms = 8000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try { return await fetch(url, { ...opts, signal: ctrl.signal }); }
  finally { clearTimeout(timer); }
}
async function fetchAniList(term, show) {
  // GET GraphQL: simple request, no CORS preflight (POST+JSON can be blocked)
  const query = "query($s:String){Media(search:$s,type:ANIME){bannerImage,coverImage{extraLarge large},title{english romaji}}}";
  const url = `https://graphql.anilist.co?query=${encodeURIComponent(query)}&variables=${encodeURIComponent(JSON.stringify({ s: term }))}`;
  const r = await fetchTimeout(url, {});
  if (!r.ok) return null;
  const j = await r.json();
  const m = j && j.data && j.data.Media;
  if (!m) return null;
  const img = m.bannerImage || (m.coverImage && (m.coverImage.extraLarge || m.coverImage.large));
  if (!img) return null;
  if (ANILIST_SEARCH[show.name]) return img;
  const t = m.title || {};
  return (titleSimilar(show.name, t.english) || titleSimilar(show.name, t.romaji)) ? img : null;
}
async function fetchJikan(term, show) {
  const r = await fetchTimeout(`https://api.jikan.moe/v4/anime?q=${encodeURIComponent(term)}&limit=3&sfw`, {});
  if (!r.ok) return null;
  const j = await r.json();
  const items = (j && j.data) || [];
  for (const it of items) {
    const img = it.images && it.images.jpg && (it.images.jpg.large_image_url || it.images.jpg.image_url);
    if (!img) continue;
    if (ANILIST_SEARCH[show.name]) return img;
    if (titleSimilar(show.name, it.title_english) || titleSimilar(show.name, it.title)) return img;
  }
  return null;
}
async function fetchKitsu(term, show) {
  const r = await fetchTimeout(`https://kitsu.io/api/edge/anime?filter[text]=${encodeURIComponent(term)}&page[limit]=3`, {});
  if (!r.ok) return null;
  const j = await r.json();
  const items = (j && j.data) || [];
  for (const it of items) {
    const a = it.attributes || {};
    const img = (a.coverImage && (a.coverImage.large || a.coverImage.original)) || (a.posterImage && (a.posterImage.large || a.posterImage.original));
    if (!img) continue;
    if (ANILIST_SEARCH[show.name]) return img;
    const titles = [a.titles && a.titles.en, a.canonicalTitle, a.titles && a.titles.en_jp];
    if (titles.some((t) => titleSimilar(show.name, t))) return img;
  }
  return null;
}
async function loadExternalPosters() {
  let cache = {};
  try { cache = JSON.parse(localStorage.getItem("atlasPostersV2") || "{}"); } catch { cache = {}; }
  try {
    const old = JSON.parse(localStorage.getItem("atlasPostersV1") || "{}");
    for (const k in old) { if (typeof old[k] === "string" && !cache[k]) cache[k] = old[k]; }
  } catch { /* ignore */ }
  // MX-only shows first (they have no poster yet), then the rest
  const queue = [...SHOWS.filter((s) => s.mxOnly), ...SHOWS.filter((s) => !s.mxOnly)];
  let cursor = 0;
  let changed = false;
  const saveCache = () => { try { localStorage.setItem("atlasPostersV2", JSON.stringify(cache)); } catch { /* ignore */ } };
  async function worker() {
    while (cursor < queue.length) {
      const show = queue[cursor++];
      try {
        if (cache[show.key]) { if (show.poster !== cache[show.key]) applyPoster(show, cache[show.key]); continue; }
        const term = ANILIST_SEARCH[show.name] || show.name;
        let url = null;
        try { url = await fetchAniList(term, show); } catch { /* next source */ }
        if (!url) {
          await new Promise((res) => setTimeout(res, 350));
          try { url = await fetchJikan(term, show); } catch { /* next source */ }
        }
        if (!url) {
          await new Promise((res) => setTimeout(res, 200));
          try { url = await fetchKitsu(term, show); } catch { /* gradient/YT fallback stays */ }
        }
        if (url) { cache[show.key] = url; changed = true; applyPoster(show, url); saveCache(); }
      } catch { /* one show must never kill the queue */ }
    }
  }
  await Promise.all([worker(), worker(), worker(), worker()]);
  if (changed) saveCache();
}

/* ---------- stats ---------- */
function animateNumber(el, to) {
  if (el._anim) clearInterval(el._anim);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = to.toLocaleString(); return; }
  let n = 0;
  const step = Math.max(1, Math.ceil(to / 45));
  el._anim = setInterval(() => {
    n = Math.min(to, n + step);
    el.textContent = n.toLocaleString();
    if (n >= to) clearInterval(el._anim);
  }, 24);
}
function renderStats() {
  const vals = {
    channels: CHANNELS.filter((c) => c.name !== "Amazon MX Player").length,
    shows: SHOWS.length,
    episodes: TOTALS.unique_episodes || 0,
    videos: TOTALS.episode_videos || 0,
  };
  document.querySelectorAll("[data-stat]").forEach((el) => animateNumber(el, vals[el.dataset.stat] || 0));
  const words = SHOWS.map((s) => `<span><b>◆</b> ${esc(s.name)}</span>`).join("");
  $("#ticker").innerHTML = words + words;

  const max = Math.max(1, ...CHANNELS.map((c) => c.episode_videos || 0));
  $("#channelBars").innerHTML = CHANNELS.map((c) => `
    <div class="bar-row"><span>${esc(c.name)}</span><div class="bar-track"><div class="bar-fill" style="width:${((c.episode_videos || 0) / max) * 100}%"></div></div><b>${(c.episode_videos || 0).toLocaleString()}</b></div>`).join("");
}

/* ---------- spotlight (biggest vaults) ---------- */
function renderSpotlight() {
  const top = [...SHOWS].sort((a, b) =>
    (b.episode_unique_count - a.episode_unique_count) || a.name.localeCompare(b.name)).slice(0, 3);
  $("#spotlight").innerHTML = top.map((s) => {
    const p = palette(s.name);
    return `<button type="button" class="spot-card" data-key="${esc(s.key)}" style="--spot-a:${p.a};--spot-b:${p.b}" aria-label="Open ${esc(s.name)} episode list">
      <span class="spot-mono" aria-hidden="true">${esc(monogram(s.name))}${posterTag(s, "spot-img")}</span>
      <span><span class="spot-name">${esc(s.name)}</span><br /><span class="spot-meta">${s.episode_unique_count} Hindi episodes · ${esc(s.channels.join(" + "))}</span></span>
      <span class="spot-arrow" aria-hidden="true">→</span>
    </button>`;
  }).join("");
  document.querySelectorAll(".spot-card").forEach((el) =>
    el.addEventListener("click", () => openDrawer(el.dataset.key, el)));
}

/* ---------- filtering / sorting ---------- */
function seasonLabels(show) {
  return (show.seasons || []).map((s) => s.season).filter(Boolean);
}
function isMulti(show) {
  if (seasonLabels(show).length > 1) return true;
  const fs = (show.mx && show.mx.freeSeasons) || "";
  return /Seasons\s*1\s*[–-]\s*[2-9]/i.test(fs);
}
function chipCounts() {
  return {
    all: SHOWS.length,
    hindi: SHOWS.length,
    complete: SHOWS.filter((s) => s.compilation_count > 0).length,
    multi: SHOWS.filter((s) => isMulti(s)).length,
    donghua: SHOWS.filter((s) => s.isDonghua || (s.mx && s.mx.type === "Donghua")).length,
  };
}
function activeFilter() {
  return document.querySelector(".chip.active")?.dataset.filter || "hindi";
}
function applySort(list) {
  const mode = $("#sortSelect").value;
  const arr = [...list];
  if (mode === "episodes-desc") arr.sort((a, b) => b.episode_unique_count - a.episode_unique_count || a.name.localeCompare(b.name));
  else if (mode === "episodes-asc") arr.sort((a, b) => a.episode_unique_count - b.episode_unique_count || a.name.localeCompare(b.name));
  else if (mode === "seasons-desc") arr.sort((a, b) => seasonLabels(b).length - seasonLabels(a).length || b.episode_unique_count - a.episode_unique_count);
  else arr.sort((a, b) => a.name.localeCompare(b.name));
  return arr;
}
function filtersActive() {
  return $("#search").value.trim() !== "" ||
    $("#channelSelect").value !== "all" ||
    $("#sortSelect").value !== "az" ||
    activeFilter() !== "hindi";
}

function renderFeatured() {
  const wrap = $("#featuredBanner");
  if (!wrap || !SHOWS.length) return;
  const feat = [...SHOWS].sort((a, b) => (b.episode_unique_count - a.episode_unique_count) || a.name.localeCompare(b.name))[0];
  if (!feat) return;
  const p = palette(feat.name);
  const seasons = seasonLabels(feat);
  wrap.innerHTML = `
    <button type="button" class="featured-card" data-key="${esc(feat.key)}" style="--a:${p.a};--b:${p.b}" aria-label="Open the ${esc(feat.name)} episode vault">
      ${posterTag(feat, "featured-img")}
      <span class="featured-overlay">
        <span class="featured-kicker">★ Featured vault</span>
        <span class="featured-title">${esc(feat.name)}</span>
        <span class="featured-meta">${feat.episode_unique_count} Hindi episodes${seasons.length ? ` · ${esc(seasons.join(" · "))}` : ""} · ${esc(feat.channels.join(" + "))}</span>
        <span class="featured-cta">Open episode vault →</span>
      </span>
    </button>`;
  const btn = wrap.querySelector(".featured-card");
  if (btn) btn.addEventListener("click", () => openDrawer(feat.key, btn));
}

function renderGrid() {
  const grid = $("#grid");
  const q = $("#search").value.trim().toLowerCase();
  const filter = activeFilter();
  const ch = $("#channelSelect").value;
  const maxEps = Math.max(1, ...SHOWS.map((s) => s.episode_unique_count || 0));

  let list = SHOWS.filter((show) => {
    if (ch !== "all") {
      if (ch === "Amazon MX Player") { if (!show.mx) return false; }
      else if (!show.channels.includes(ch)) return false;
    }
    if (q && !`${show.name} ${show.channels.join(" ")} ${seasonLabels(show).join(" ")}`.toLowerCase().includes(q)) return false;
    if (filter === "complete") return show.compilation_count > 0;
    if (filter === "multi") return isMulti(show);
    if (filter === "donghua") return !!(show.isDonghua || (show.mx && show.mx.type === "Donghua"));
    return true; // "all" and default "hindi" — every show here is Hindi dubbed, promo-free
  });
  list = applySort(list);
  filtered = list;

  const counts = chipCounts();
  document.querySelectorAll("[data-count]").forEach((el) => { el.textContent = counts[el.dataset.count] ?? ""; });

  const epsSum = list.reduce((a, s) => a + s.episode_unique_count, 0);
  $("#resultCount").innerHTML = `Showing <b>${list.length}</b> of ${SHOWS.length} shows · <b>${epsSum.toLocaleString()}</b> Hindi episodes`;
  $("#resetFilters").hidden = !filtersActive();
  $("#searchClear").hidden = $("#search").value === "";

  $("#empty").hidden = list.length > 0;
  grid.innerHTML = list.map((show, i) => {
    const p = palette(show.name);
    const seasons = seasonLabels(show);
    const seasonTags = seasons.slice(0, 3).map((s) => `<span class="tag season">${esc(s.toUpperCase())}</span>`).join("") +
      (seasons.length > 3 ? `<span class="tag season">+${seasons.length - 3} MORE</span>` : "");
    const extraTags =
      ((show.isDonghua || (show.mx && show.mx.type === "Donghua")) ? `<span class="tag donghua">DONGHUA</span>` : "") +
      (show.compilation_count ? `<span class="tag complete">COMPLETE SERIES</span>` : "") +
      (show.extra_count ? `<span class="tag extra">OVA / EXTRA</span>` : "") +
      (show.channels.length > 1 ? `<span class="tag">${show.channels.length} CHANNELS</span>` : "");
    const seasonCount = seasons.length || (show.seasons && show.seasons.length ? 1 : 0);
    const mxEps = show.mx && show.mx.hindiEpisodes != null ? ` · ${show.mx.hindiEpisodes} EPS` : "";
    const mxPill = show.mx ? `<a class="mx-pill" href="${esc(show.mx.url)}" target="_blank" rel="noopener" aria-label="Watch ${esc(show.name)} on Amazon MX Player">MX PLAYER${mxEps} ↗</a>` : "";
    return `
    <article class="card" tabindex="0" role="button" aria-haspopup="dialog"
             aria-label="Open episode list for ${esc(show.name)}"
             data-key="${esc(show.key)}" style="--a:${p.a};--b:${p.b};animation-delay:${Math.min(i * 35, 520)}ms">
      <div class="card-poster" aria-hidden="true">
        ${posterTag(show, "card-img")}
        <span class="card-mono">${esc(monogram(show.name))}</span>
        <span class="card-badges">
          <span class="badge hindi">● HINDI DUBBED</span>
          <span class="badge eps">${show.mxOnly ? "MX · FREE" : `${show.episode_unique_count} EPS`}</span>
        </span>
      </div>
      <div class="card-body">
        <h3>${esc(show.name)}</h3>
        <div class="card-tags">${seasonTags}${extraTags}${mxPill}</div>
        ${show.mxOnly ? `
        <div class="card-metrics">
          <div class="metric"><span>Hindi eps free</span><b>${esc(String((show.mx && (show.mx.hindiEpisodes ?? show.mx.freeEpisodes)) ?? "—"))}<small> on MX</small></b></div>
          <div class="metric"><span>Platform</span><b style="font-size:1rem">MX Player</b></div>
          <div class="metric"><span>Free arcs</span><b style="font-size:.82rem;line-height:1.3">${esc((show.mx && show.mx.freeSeasonsShort) || (show.mx && show.mx.freeSeasons) || "—")}</b></div>
        </div>` : `
        <div class="card-metrics">
          <div class="metric"><span>Episodes</span><b>${show.episode_unique_count}<small> unique</small></b></div>
          <div class="metric"><span>Videos</span><b>${show.episode_video_count}</b></div>
          <div class="metric"><span>Seasons</span><b>${seasonCount || "—"}</b></div>
        </div>`}
        <div class="progress" aria-hidden="true"><i style="width:${Math.max(4, Math.min(100, (Math.sqrt(show.episode_unique_count) / Math.sqrt(maxEps)) * 100))}%"></i></div>
        <div class="card-foot">
          <span>${channelDots(show.channels)}${esc(show.channels.join(" · ").toUpperCase())}</span>
          <span class="card-cta">${show.mxOnly ? "WATCH FREE ↗" : "EPISODES →"}</span>
        </div>
      </div>
    </article>`;
  }).join("");

  grid.querySelectorAll(".mx-pill").forEach((el) => el.addEventListener("click", (e) => e.stopPropagation()));
  grid.querySelectorAll(".card").forEach((el) => {
    el.addEventListener("click", () => openDrawer(el.dataset.key, el));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDrawer(el.dataset.key, el); }
    });
  });
}

/* ---------- Amazon MX Player section ---------- */
function renderMx() {
  const wrap = $("#mxGroups");
  if (!wrap || !MX.length) return;
  const groups = new Map();
  for (const m of MX) {
    if (!groups.has(m.type)) groups.set(m.type, []);
    groups.get(m.type).push(m);
  }
  wrap.innerHTML = [...groups.entries()].map(([type, items]) => `
    <h3 class="mx-group-title">${esc(type)} <span class="mx-count">${items.length} titles</span></h3>
    <div class="mx-grid">
      ${items.map((m) => `
      <article class="mx-row" data-mx-key="${esc(m.matchedKey || slugKey(m.title))}">
        <div class="mx-row-head">
          <span class="mx-thumb" aria-hidden="true">${esc(monogram(m.title))}${posterTag((SHOWS.find((x) => x.key === (m.matchedKey || slugKey(m.title))) || {}), "mx-thumb-img")}</span>
          <h4>${esc(m.title)}</h4>
        </div>
        <span class="mx-free">FREE · ${esc(m.freeSeasonsShort || m.freeSeasons)}</span>
        <span class="mx-sub">${esc(mxEpsLine(m))}</span>
        <div class="mx-actions">
          <a class="mx-watch" href="${esc(m.url)}" target="_blank" rel="noopener">Watch on MX Player ↗</a>
          ${m.primeUrl ? `<a class="mx-prime" href="${esc(m.primeUrl)}" target="_blank" rel="noopener">Prime Video ↗</a>` : ""}
          ${m.matchedKey ? `<button type="button" class="mx-yt" data-open-show="${esc(m.matchedKey)}">YouTube episodes ↓</button>` : ""}
        </div>
      </article>`).join("")}
    </div>`).join("");
  wrap.querySelectorAll("[data-open-show]").forEach((btn) =>
    btn.addEventListener("click", () => openDrawer(btn.dataset.openShow, btn)));
}

/* ---------- platforms ---------- */
function renderPlatforms() {
  $("#platformGrid").innerHTML = CHANNELS.map((c, i) => `
    <article class="platform">
      <div class="p-mark" aria-hidden="true">${esc(monogram(c.name))}</div>
      <h4>${esc(c.name)}</h4>
      <div class="handle">${esc(c.handle)}</div>
      ${c.name === "Amazon MX Player" ? `
      <p><span class="p-count">${(c.episode_videos || 0).toLocaleString()}</span><br />
      Hindi-dubbed episodes free across ${(c.raw_videos || 0).toLocaleString()} titles (${MX.filter((m) => m.type === "Anime").length} anime + ${MX.filter((m) => m.type === "Donghua").length} donghua) — ad-supported, no subscription, no Prime needed.<br />
      <code>${esc(c.channel_id)}</code></p>` : `
      <p><span class="p-count">${(c.episode_videos || 0).toLocaleString()}</span><br />
      Hindi-dubbed episode videos in this report (${(c.raw_videos || 0).toLocaleString()} in the raw dump) on YouTube.<br />
      <code>${esc(c.channel_id)}</code></p>`}
      <a href="${esc(c.url)}" target="_blank" rel="noopener">Open channel ↗</a>
    </article>`).join("");
}

/* ---------- episode drawer ---------- */
function epNumber(e) { return e.ep_in_season ?? e.ep_global ?? null; }

function episodeItems(items, bubbleFn) {
  return `<div class="ep-grid">${items.map((e) => `
    <div class="ep-item">
      <a class="ep-link" href="${esc(e.url)}" target="_blank" rel="noopener" title="${esc(e.title)}">
        <span class="ep-no" aria-hidden="true">${esc(bubbleFn(e))}</span>
        <span class="ep-text"><span class="ep-title">${esc(e.title)}</span><span class="ep-ch">${esc(e.channel)}</span></span>
      </a>
      <button type="button" class="ep-copy" data-copy="${esc(e.url)}" aria-label="Copy link for ${esc(e.title)}">Copy</button>
    </div>`).join("")}</div>`;
}

function groupedEpisodes(show) {
  if (!show.episodes.length) return `<p class="ep-empty">No individual episode videos — see Complete Series videos below.</p>`;
  const groups = new Map();
  for (const e of show.episodes) {
    const label = e.season ? `Season ${e.season}` : "Sequential episodes";
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(e);
  }
  return [...groups.entries()].map(([label, items]) => `
    <h5 class="ep-season-title">${esc(label)} · ${items.length} video${items.length === 1 ? "" : "s"}</h5>
    ${episodeItems(items, (e) => epNumber(e) ?? "–")}`).join("");
}

function mxEpsLine(mx) {
  if (!mx) return "";
  const parts = [];
  if (mx.hindiEpisodes != null) parts.push(`${mx.hindiEpisodes} Hindi-dubbed episodes free`);
  else if (mx.freeEpisodes != null) parts.push(`Episodes in free seasons: ${mx.freeEpisodes}`);
  else parts.push("All available Hindi episodes free");
  if (mx.totalStatus) parts.push(`Series status: ${mx.totalStatus}`);
  if (mx.audioOptions) parts.push(`Audio: ${mx.audioOptions}`);
  if (mx.releaseDate) parts.push(`MX release: ${mx.releaseDate}`);
  return parts.join(" · ");
}

function openDrawer(key, returnFocusEl) {
  const show = SHOWS.find((s) => s.key === key);
  if (!show) return;
  lastFocused = returnFocusEl || document.activeElement;
  openShowKey = show.key;
  const mImg = $("#mImg");
  if (mImg) {
    mImg.dataset.fallbacks = (show.posterCandidates || []).filter((u) => u !== show.poster).join("|");
    mImg.onerror = () => window.posterFail(mImg);
    if (show.poster) { mImg.src = show.poster; mImg.hidden = false; }
    else mImg.hidden = true;
  }

  const p = palette(show.name);
  const hero = $("#mHero");
  hero.style.setProperty("--a", p.a);
  hero.style.setProperty("--b", p.b);
  $("#mMono").textContent = monogram(show.name);
  $("#mKicker").textContent = `${show.channels.join(" · ")} · Hindi Dubbed`;
  $("#mTitle").textContent = show.name;

  const tags = [`<span class="tag">HINDI AUDIO ●</span>`];
  seasonLabels(show).forEach((s) => tags.push(`<span class="tag season">${esc(s.toUpperCase())}</span>`));
  if (show.compilation_count) tags.push(`<span class="tag complete">COMPLETE SERIES VIDEO</span>`);
  if (show.extra_count) tags.push(`<span class="tag extra">OVA / MOVIE EXTRA</span>`);
  $("#mTags").innerHTML = tags.join("");

  $("#mMetrics").innerHTML = show.mxOnly ? `
    <div><span>Hindi dub</span><b>Yes ●</b></div>
    <div><span>Platform</span><b style="font-size:1.05rem">Amazon MX Player</b></div>
    <div><span>Hindi episodes free</span><b style="font-size:1.05rem">${esc(String((show.mx && (show.mx.hindiEpisodes ?? show.mx.freeEpisodes)) ?? "All available"))}</b></div>` : `
    <div><span>Hindi dub</span><b>Yes ●</b></div>
    <div><span>Unique episodes</span><b>${show.episode_unique_count}</b></div>
    <div><span>Episode videos</span><b>${show.episode_video_count}</b></div>`;

  $("#mSeasons").innerHTML = show.mxOnly
    ? `<span class="season-chip is-complete">Free on Amazon MX Player<small>${esc((show.mx && show.mx.freeSeasons) || "")} · Series: ${esc((show.mx && show.mx.totalStatus) || (show.mx && show.mx.audioOptions) || "Hindi audio in player")}</small></span>`
    : (show.seasons || []).map((s) => {
    const lab = s.season || "Sequential";
    const comp = s.complete_via_compilation;
    return `<span class="season-chip${comp ? " is-complete" : ""}">${esc(lab)}<small>Ep ${s.min}–${s.max} · ${s.count_unique} unique${comp ? " · Complete ✓" : ""}</small></span>`;
  }).join("") || `<span class="season-chip">—</span>`;

  $("#mEpisodes").innerHTML = show.mxOnly ? `
    <div class="mx-panel">
      <p>Stream free on Amazon MX Player · ${esc((show.mx && show.mx.freeSeasons) || "")}</p>
      <p class="mx-panel-eps">${esc(mxEpsLine(show.mx))}</p>
      <a class="btn btn-mx" href="${esc(show.mx.url)}" target="_blank" rel="noopener">Watch on MX Player ↗</a>
      ${show.mx.primeUrl ? `<a class="btn btn-prime" href="${esc(show.mx.primeUrl)}" target="_blank" rel="noopener">Prime Video ↗</a>` : ""}
      <small>Not part of the YouTube dump — no per-episode YouTube links for this title. If the MX Player opens in Japanese/Mandarin audio, tap the player settings (gear icon) → Audio → <strong>Hindi</strong>.</small>
    </div>` : groupedEpisodes(show);

  const compSec = $("#mCompilationsSection");
  compSec.hidden = !(show.compilations && show.compilations.length);
  if (show.compilations?.length) $("#mCompilations").innerHTML = episodeItems(show.compilations, () => "▶");

  const extraSec = $("#mExtrasSection");
  extraSec.hidden = !(show.extras && show.extras.length);
  if (show.extras?.length) $("#mExtras").innerHTML = episodeItems(show.extras, () => "✦");

  const primeBtn = $("#mPrime");
  if (primeBtn) {
    if (show.mx && show.mx.primeUrl) { primeBtn.href = show.mx.primeUrl; primeBtn.hidden = false; }
    else { primeBtn.hidden = true; primeBtn.removeAttribute("href"); }
  }
  const mxBtn = $("#mMx");
  if (show.mx && show.mx.url) { mxBtn.href = show.mx.url; mxBtn.hidden = false; } else { mxBtn.hidden = true; mxBtn.removeAttribute("href"); }
  const srcBtn = $("#mSource");
  if (show.first_url && !show.mxOnly) { srcBtn.href = show.first_url; srcBtn.hidden = false; } else { srcBtn.hidden = true; srcBtn.removeAttribute("href"); }
  const chMeta = CHANNELS.find((c) => c.name === show.channels[0]);
  const chBtn = $("#mChannel");
  if (chMeta && !show.mxOnly) { chBtn.href = chMeta.url; chBtn.hidden = false; } else { chBtn.hidden = true; chBtn.removeAttribute("href"); }

  $("#modal").hidden = false;
  document.body.classList.add("drawer-open");
  $(".drawer-body").scrollTop = 0;
  const closeBtn = document.querySelector(".drawer-close");
  if (closeBtn) closeBtn.focus();
}
function closeDrawer() {
  openShowKey = null;
  $("#modal").hidden = true;
  document.body.classList.remove("drawer-open");
  if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
}

/* focus trap inside drawer */
function trapTab(e) {
  if ($("#modal").hidden || e.key !== "Tab") return;
  const panel = $("#drawerPanel");
  const focusables = [...panel.querySelectorAll("a[href], button:not([disabled])")].filter((el) => el.offsetParent !== null);
  if (!focusables.length) return;
  const first = focusables[0], last = focusables[focusables.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

/* ---------- toast / copy ---------- */
let toastTimer = null;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.hidden = false;
  requestAnimationFrame(() => el.classList.add("show"));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.classList.remove("show"); setTimeout(() => { el.hidden = true; }, 350); }, 2200);
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    ta.remove();
    return ok;
  }
}

/* ---------- events ---------- */
function resetFilters() {
  $("#search").value = "";
  document.querySelectorAll(".chip").forEach((c) => {
    const on = c.dataset.filter === "hindi";
    c.classList.toggle("active", on);
    c.setAttribute("aria-pressed", on ? "true" : "false");
  });
  $("#channelSelect").value = "all";
  $("#sortSelect").value = "az";
  $("#searchClear").hidden = true;
  renderGrid();
}

function bindEvents() {
  $("#search").addEventListener("input", () => { $("#searchClear").hidden = $("#search").value === ""; renderGrid(); });
  $("#searchClear").addEventListener("click", () => { $("#search").value = ""; $("#searchClear").hidden = true; renderGrid(); $("#search").focus(); });
  document.querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
    document.querySelectorAll(".chip").forEach((c) => { c.classList.remove("active"); c.setAttribute("aria-pressed", "false"); });
    chip.classList.add("active");
    chip.setAttribute("aria-pressed", "true");
    renderGrid();
  }));
  $("#channelSelect").addEventListener("change", renderGrid);
  $("#sortSelect").addEventListener("change", renderGrid);
  $("#resetFilters").addEventListener("click", resetFilters);
  $("#emptyReset").addEventListener("click", resetFilters);
  document.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", closeDrawer));
  document.addEventListener("keydown", (e) => {
    trapTab(e);
    if (e.key === "Escape") {
      if (!$("#modal").hidden) closeDrawer();
      else if (document.activeElement === $("#search") && $("#search").value) { $("#search").value = ""; renderGrid(); }
    }
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "")) {
      e.preventDefault();
      $("#search").scrollIntoView({ behavior: "smooth", block: "center" });
      $("#search").focus();
    }
  });
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-copy]");
    if (!btn) return;
    const ok = await copyText(btn.dataset.copy);
    toast(ok ? "✓ Episode link copied" : "Copy failed — open the episode and copy from the address bar");
    if (ok) { const old = btn.textContent; btn.textContent = "Copied ✓"; setTimeout(() => { btn.textContent = old; }, 1600); }
  });
}

/* reveal-on-scroll */
function initReveal() {
  const els = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    els.forEach((el) => el.classList.add("in"));
    return;
  }
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); } });
  }, { threshold: 0.12 });
  els.forEach((el) => io.observe(el));
  /* failsafe: never leave content invisible if the observer lags */
  setTimeout(() => els.forEach((el) => el.classList.add("in")), 3000);
}

/* ---------- init ---------- */
function skeletonCards(n) {
  return Array.from({ length: n }, () => `
    <div class="skel-card" aria-hidden="true"><div class="skel-poster"></div>
    <div class="skel-lines"><div class="skel-line w85"></div><div class="skel-line w60"></div><div class="skel-line w40"></div></div></div>`).join("");
}

async function init() {
  bindEvents();
  initReveal();
  $("#grid").innerHTML = skeletonCards(6);
  try {
    const res = await fetch("data/shows.json", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading data/shows.json`);
    const data = await res.json();
    SHOWS = data.shows || [];
    CHANNELS = data.channels || [];
    TOTALS = data.totals || {};
    MX = data.mxPlayer || [];
    $("#channelSelect").innerHTML = `<option value="all">All channels</option>` +
      CHANNELS.map((c) => `<option value="${esc(c.name)}">${esc(c.name)}</option>`).join("");
    renderStats();
    renderSpotlight();
    renderPlatforms();
    renderMx();
    renderFeatured();
    renderGrid();
    loadExternalPosters();
  } catch (err) {
    $("#grid").innerHTML = `<div class="empty" style="grid-column:1/-1">
      <div class="empty-glyph" aria-hidden="true">!</div>
      <h3>Could not load show data</h3>
      <p>${esc(err.message)}. Open this site via GitHub Pages so <code>data/shows.json</code> loads.</p>
      <button class="btn btn-primary" type="button" onclick="location.reload()">Retry</button></div>`;
    $("#resultCount").textContent = "";
  }
}

init();
