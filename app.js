/* Hindi Dubbed Anime Atlas — show-card report logic.
   Data: data/shows.json (grouped by show; built by scripts/build_tracker.py
   from data/raw_hindi_dump.json). Every show here is Hindi dubbed and all
   promo/PV/clutter videos have been removed (listed in the Excel sheet). */
let SHOWS = [];
let CHANNELS = [];
let TOTALS = {};
let filtered = [];

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function animateNumber(el, to) {
  let n = 0;
  const step = Math.max(1, Math.ceil(to / 45));
  const t = setInterval(() => {
    n = Math.min(to, n + step);
    el.textContent = n.toLocaleString();
    if (n >= to) clearInterval(t);
  }, 24);
}

function seasonsText(show) {
  return (show.seasons || []).map((s) => s.season || "Sequential").join(" · ") || "—";
}

function tagsFor(show) {
  const tags = [`<span class="tag">HINDI AUDIO</span>`];
  (show.seasons || []).forEach((s) => {
    if (s.season) tags.push(`<span class="tag season">${esc(s.season.toUpperCase())}</span>`);
  });
  if (show.compilation_count > 0) tags.push(`<span class="tag complete">COMPLETE SERIES VIDEO</span>`);
  if (show.extra_count > 0) tags.push(`<span class="tag">OVA / MOVIE EXTRA</span>`);
  if (show.channels.length > 1) tags.push(`<span class="tag">${show.channels.length} CHANNELS</span>`);
  return tags.join("");
}

function renderStats() {
  const vals = {
    channels: CHANNELS.length,
    shows: SHOWS.length,
    episodes: TOTALS.unique_episodes || 0,
    videos: TOTALS.episode_videos || 0,
  };
  document.querySelectorAll("[data-stat]").forEach((el) => animateNumber(el, vals[el.dataset.stat] || 0));
  const words = SHOWS.slice(0, 32).map((s) => `<span><b>◆</b> ${esc(s.name)}</span>`).join("");
  $("#ticker").innerHTML = words + words;

  const max = Math.max(1, ...CHANNELS.map((c) => c.episode_videos || 0));
  $("#channelBars").innerHTML = CHANNELS.map((c) => `
    <div class="bar-row"><span>${esc(c.name)}</span><div class="bar-track"><div class="bar-fill" style="width:${((c.episode_videos || 0) / max) * 100}%"></div></div><b>${(c.episode_videos || 0).toLocaleString()}</b></div>`).join("");
}

function renderPlatforms() {
  $("#platformGrid").innerHTML = CHANNELS.map((c) => `
    <article class="platform">
      <div class="p-mark">▶</div>
      <h4>${esc(c.name)}</h4>
      <div class="handle">${esc(c.handle)}</div>
      <p>Primary publication platform: <strong>YouTube</strong>. ${(c.episode_videos || 0).toLocaleString()} Hindi-dubbed episode videos used in this report (${(c.raw_videos || 0).toLocaleString()} in the raw dump). Channel ID <code>${esc(c.channel_id)}</code>.</p>
      <a href="${esc(c.url)}" target="_blank" rel="noopener">OPEN CHANNEL ↗</a>
    </article>`).join("");
}

function renderGrid() {
  const grid = $("#grid");
  const q = $("#search").value.trim().toLowerCase();
  const filter = document.querySelector(".chip.active")?.dataset.filter || "hindi";
  const ch = $("#channelSelect").value;
  const maxEps = Math.max(1, ...SHOWS.map((s) => s.episode_unique_count || 0));

  filtered = SHOWS.filter((show) => {
    // Default "HINDI DUBBED" chip: every show in shows.json is Hindi dubbed
    // and promo-free (promos were removed at build time).
    if (ch !== "all" && !show.channels.includes(ch)) return false;
    if (q && !`${show.name} ${show.channels.join(" ")} ${seasonsText(show)}`.toLowerCase().includes(q)) return false;
    if (filter === "hindi") return true;
    if (filter === "complete") return show.compilation_count > 0;
    if (filter === "multi") return (show.seasons || []).filter((s) => s.season).length > 1;
    return true;
  });

  $("#empty").hidden = filtered.length > 0;
  grid.innerHTML = filtered.map((show, i) => `
    <article class="card" data-key="${esc(show.key)}" style="animation-delay:${Math.min(i * 25, 500)}ms">
      <div class="card-top">
        <span class="card-idx">#${String(i + 1).padStart(3, "0")}</span>
        <span class="badge hindi">HINDI DUBBED</span>
      </div>
      <h3>${esc(show.name)}</h3>
      <div class="tags">${tagsFor(show)}</div>
      <div class="metrics">
        <div class="metric"><span>EPISODES IN HINDI</span><b>${show.episode_unique_count}<small> unique · ${show.episode_video_count} videos</small></b></div>
        <div class="metric"><span>SEASONS</span><b style="font-size:1rem">${esc(seasonsText(show))}</b></div>
      </div>
      <div class="progress"><i style="width:${Math.max(4, Math.min(100, (show.episode_unique_count / maxEps) * 100))}%"></i></div>
      <div class="card-foot"><span>${esc(show.channels.join(" · ").toUpperCase())}</span><span>${show.episode_video_count} EPISODE LINK${show.episode_video_count === 1 ? "" : "S"} ↗</span></div>
    </article>`).join("");

  grid.querySelectorAll(".card").forEach((el) => el.addEventListener("click", () => openModal(el.dataset.key)));
}

function epLabel(e) {
  const num = e.ep_in_season ?? e.ep_global;
  const season = e.season ? `S${e.season} ` : "";
  return `${season}Episode ${num ?? "—"}`;
}

function linkList(items, labelFn) {
  return items.map((e) => `
    <li><a class="ep-link" href="${esc(e.url)}" target="_blank" rel="noopener">
      <span class="ep-no">${esc(labelFn(e))}</span><span class="ep-title">${esc(e.title)}</span><span class="ep-ch">${esc(e.channel)}</span>
    </a></li>`).join("");
}

function openModal(key) {
  const show = SHOWS.find((s) => s.key === key);
  if (!show) return;
  $("#mKicker").textContent = `// ${show.channels.join(" · ").toUpperCase()} · HINDI DUBBED DOSSIER`;
  $("#mTitle").textContent = show.name;
  $("#mTags").innerHTML = tagsFor(show);
  $("#mMetrics").innerHTML = `
    <div><span>HINDI DUB</span><b>Yes</b></div>
    <div><span>EPISODES IN HINDI</span><b>${show.episode_unique_count}</b></div>
    <div><span>EPISODE VIDEOS</span><b>${show.episode_video_count}</b></div>`;

  const seasonsEl = $("#mSeasons");
  if (seasonsEl) {
    seasonsEl.innerHTML = (show.seasons || []).map((s) => {
      const lab = s.season || "Sequential episodes";
      const comp = s.complete_via_compilation ? " — complete (Complete Series video)" : "";
      return `<li>${esc(lab)}: Episodes ${s.min}–${s.max} found (${s.count_unique} unique)${comp}</li>`;
    }).join("") || "<li>No season breakdown available</li>";
  }
  $("#mEpisodes").innerHTML = show.episodes.length
    ? linkList(show.episodes, (e) => epLabel(e))
    : `<li>No individual episode videos — see Complete Series videos below.</li>`;

  const compSection = $("#mCompilationsSection");
  if (compSection) {
    compSection.hidden = !(show.compilations && show.compilations.length);
    if (show.compilations?.length) $("#mCompilations").innerHTML = linkList(show.compilations, () => "FULL SEASON");
  }
  const extraSection = $("#mExtrasSection");
  if (extraSection) {
    extraSection.hidden = !(show.extras && show.extras.length);
    if (show.extras?.length) $("#mExtras").innerHTML = linkList(show.extras, () => "EXTRA");
  }
  $("#mSource").href = show.first_url || "#";
  const chMeta = CHANNELS.find((c) => c.name === show.channels[0]);
  $("#mChannel").href = chMeta ? chMeta.url : "#";
  $("#modal").hidden = false;
}

function bindEvents() {
  $("#hero").addEventListener("click", () => $("#report").scrollIntoView({ behavior: "smooth" }));
  $("#hero").addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") $("#report").scrollIntoView({ behavior: "smooth" });
  });
  $("#search").addEventListener("input", renderGrid);
  document.querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
    document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    renderGrid();
  }));
  $("#channelSelect").addEventListener("change", renderGrid);
  document.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", () => $("#modal").hidden = true));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#modal").hidden = true; });
}

async function init() {
  bindEvents();
  try {
    const res = await fetch("data/shows.json", { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading data/shows.json`);
    const data = await res.json();
    SHOWS = data.shows || [];
    CHANNELS = data.channels || [];
    TOTALS = data.totals || {};
    $("#channelSelect").innerHTML = `<option value="all">ALL CHANNELS</option>` +
      CHANNELS.map((c) => `<option value="${esc(c.name)}">${esc(c.name.toUpperCase())}</option>`).join("");
    renderStats();
    renderPlatforms();
    renderGrid();
  } catch (err) {
    $("#grid").innerHTML = `<div class="empty">Could not load show data (${esc(err.message)}). Open this site through GitHub Pages (https://kalkimisra759-png.github.io/hindi-anime-channel-data/) so data/shows.json loads.</div>`;
  }
}

init();
