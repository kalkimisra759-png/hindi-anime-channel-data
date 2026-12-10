/* Hindi Dubbed Anime Atlas — interactive report logic */
const HINDI = /hindi|dub|हिंदी|डब|urdu/i;
const TELUGU = /telugu|తెలుగు/i;
const COMPLETE = /complete series|full series|all episodes|complete/i;
const SEASON = /season\s*(\d+)|[sS](\d+)\b/i;
const PROMO = /\bpv\b|announc|upcoming|reveal|teaser|预告/i;
const EPISODE = /ep(?:isode)?[\s\-:]*\d+/i;

let ITEMS = [];
let CHANNELS = [];
let filtered = [];

const $ = (s) => document.querySelector(s);
const clean = (t) => (t || "").replace(/\s*【[^】]*】\s*/g, " ").trim();
const seasonOf = (t) => {
  const m = SEASON.exec(t || "");
  return m ? `Season ${m[1] || m[2]}` : "";
};

function dubStatus(title, channel) {
  if (TELUGU.test(title)) return { label: "Telugu Dub", cls: "telugu" };
  if (HINDI.test(title)) return { label: "Hindi Dubbed", cls: "hindi" };
  if (/Muse Hindi Dub/.test(channel)) return { label: "Hindi Dubbed", cls: "hindi" };
  if (/Muse India/.test(channel)) return { label: "Likely Hindi", cls: "hindi" };
  return { label: "Unknown", cls: "other" };
}

function buildItems(data) {
  CHANNELS = data.channels || [];
  const items = [];
  CHANNELS.forEach((ch, ci) => {
    (ch.playlists || []).forEach((p) => {
      const title = clean(p.title);
      const s = dubStatus(p.title, ch.name);
      items.push({
        key: `${ci}-p-${p.id}`,
        raw: p.title,
        title,
        channel: ch.name,
        handle: ch.handle,
        channelId: ch.channel_id,
        type: "Playlist",
        episodes: p.video_count ?? 0,
        episodesKnown: p.video_count != null,
        episodeTitles: p.video_titles || [],
        url: p.url,
        dub: s,
        season: seasonOf(p.title),
        complete: COMPLETE.test(p.title),
        promo: PROMO.test(p.title),
        telugu: TELUGU.test(p.title),
      });
    });
    (ch.videos || []).forEach((v) => {
      const title = clean(v.title);
      if (!HINDI.test(v.title) && !EPISODE.test(v.title) && !PROMO.test(v.title)) return;
      const s = dubStatus(v.title, ch.name);
      items.push({
        key: `${ci}-v-${v.id}`,
        raw: v.title,
        title,
        channel: ch.name,
        handle: ch.handle,
        channelId: ch.channel_id,
        type: "Video",
        episodes: 0,
        episodesKnown: false,
        episodeTitles: [],
        url: v.url,
        dub: s,
        season: seasonOf(v.title),
        complete: COMPLETE.test(v.title),
        promo: PROMO.test(v.title),
        telugu: TELUGU.test(v.title),
      });
    });
  });
  return items;
}

function animateNumber(el, to) {
  let n = 0;
  const step = Math.max(1, Math.ceil(to / 45));
  const t = setInterval(() => {
    n = Math.min(to, n + step);
    el.textContent = n.toLocaleString();
    if (n >= to) clearInterval(t);
  }, 24);
}

function renderStats() {
  const episodes = ITEMS.reduce((a, x) => a + (x.episodes || 0), 0);
  const dubbed = ITEMS.filter((x) => x.dub.cls === "hindi").length;
  const vals = { channels: CHANNELS.length, shows: ITEMS.length, episodes, dubbed };
  document.querySelectorAll("[data-stat]").forEach((el) => animateNumber(el, vals[el.dataset.stat] || 0));
  const tickerWords = ITEMS.slice(0, 24).map((x) => `<span><b>◆</b> ${x.title}</span>`).join("");
  $("#ticker").innerHTML = tickerWords + tickerWords;

  const max = Math.max(1, ...CHANNELS.map((c) => (c.playlists || []).length + (c.videos || []).length));
  $("#channelBars").innerHTML = CHANNELS.map((c) => {
    const count = (c.playlists || []).length + (c.videos || []).length;
    return `<div class="bar-row"><span>${c.name}</span><div class="bar-track"><div class="bar-fill" style="width:${(count / max) * 100}%"></div></div><b>${count}</b></div>`;
  }).join("");
}

function renderPlatforms() {
  $("#platformGrid").innerHTML = CHANNELS.map((c) => `
    <article class="platform">
      <div class="p-mark">▶</div>
      <h4>${c.name}</h4>
      <div class="handle">${c.handle}</div>
      <p>Primary publication platform: <strong>YouTube</strong>. Publishes anime episodes, playlists and season bundles. Channel ID <code>${c.channel_id}</code>.</p>
      <a href="https://www.youtube.com${c.handle.startsWith("@") ? "/@" + c.handle.slice(1) : "/" + c.handle}/videos" target="_blank" rel="noopener">OPEN CHANNEL ↗</a>
    </article>`).join("");
}

function tagsFor(it) {
  const tags = [];
  if (it.dub.cls === "hindi") tags.push(`<span class="tag">HINDI AUDIO</span>`);
  if (it.telugu) tags.push(`<span class="tag">TELUGU</span>`);
  if (it.season) tags.push(`<span class="tag season">${it.season.toUpperCase()}</span>`);
  if (it.complete) tags.push(`<span class="tag complete">COMPLETE SERIES</span>`);
  if (it.promo) tags.push(`<span class="tag promo">PV / ANNOUNCEMENT</span>`);
  tags.push(`<span class="tag">${it.type.toUpperCase()}</span>`);
  return tags.join("");
}

function renderGrid() {
  const grid = $("#grid");
  const q = $("#search").value.trim().toLowerCase();
  const filter = document.querySelector(".chip.active").dataset.filter;
  const ch = $("#channelSelect").value;

  filtered = ITEMS.filter((it) => {
    if (ch !== "all" && it.channel !== ch) return false;
    if (q && !`${it.title} ${it.channel} ${it.season}`.toLowerCase().includes(q)) return false;
    if (filter === "hindi" && !(it.dub.label === "Hindi Dubbed" && !it.promo)) return false;
    if (filter === "telugu" && !it.telugu) return false;
    if (filter === "season" && !it.season) return false;
    if (filter === "complete" && !it.complete) return false;
    if (filter === "promo" && !it.promo) return false;
    return true;
  });

  $("#empty").hidden = filtered.length > 0;
  grid.innerHTML = filtered.map((it, i) => `
    <article class="card" data-key="${it.key}" style="animation-delay:${Math.min(i * 25, 500)}ms">
      <div class="card-top">
        <span class="card-idx">#${String(i + 1).padStart(3, "0")}</span>
        <span class="badge ${it.dub.cls}">${it.dub.label.toUpperCase()}</span>
      </div>
      <h3>${it.title}</h3>
      <div class="tags">${tagsFor(it)}</div>
      <div class="metrics">
        <div class="metric"><span>EPISODES</span><b>${it.episodesKnown ? it.episodes : "—"}<small> ${it.episodesKnown ? "videos" : "unknown"}</small></b></div>
        <div class="metric"><span>SEASON</span><b style="font-size:1rem">${it.season || "—"}</b></div>
      </div>
      <div class="progress"><i style="width:${it.episodesKnown ? Math.min(100, 12 + it.episodes / 3) : 6}%"></i></div>
      <div class="card-foot"><span>${it.channel.toUpperCase()}</span><span>${it.type.toUpperCase()} ↗</span></div>
    </article>`).join("");

  grid.querySelectorAll(".card").forEach((el) => el.addEventListener("click", () => openModal(el.dataset.key)));
}

function openModal(key) {
  const it = ITEMS.find((x) => x.key === key);
  if (!it) return;
  $("#mKicker").textContent = `// ${it.channel.toUpperCase()} · ${it.type.toUpperCase()} DOSSIER`;
  $("#mTitle").textContent = it.title;
  $("#mTags").innerHTML = tagsFor(it);
  $("#mMetrics").innerHTML = `
    <div><span>HINDI DUB</span><b>${it.dub.label}</b></div>
    <div><span>EPISODES</span><b>${it.episodesKnown ? it.episodes : "Unknown"}</b></div>
    <div><span>SEASON</span><b>${it.season || "Unspecified"}</b></div>`;
  const list = it.episodeTitles.length
    ? it.episodeTitles.map((t) => `<li>${t}</li>`).join("")
    : `<li>${it.type === "Video" ? "Single video entry — no playlist breakdown" : "Episode map not available"}</li>`;
  $("#mEpisodes").innerHTML = list;
  $("#mSource").href = it.url;
  $("#mChannel").href = `https://www.youtube.com/${it.handle}/videos`;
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
  let data = null;
  try {
    const res = await fetch("data/channels.json", { cache: "no-store" });
    if (res.ok) data = await res.json();
  } catch (e) { /* fall back to embedded data */ }
  if (!data && window.__DATA__) data = window.__DATA__;
  try {
    if (!data) throw new Error("no data");
    ITEMS = buildItems(data);
    $("#channelSelect").innerHTML = `<option value="all">ALL CHANNELS</option>` +
      CHANNELS.map((c) => `<option value="${c.name}">${c.name}</option>`).join("");
    renderStats();
    renderPlatforms();
    renderGrid();
  } catch (err) {
    $("#grid").innerHTML = `<div class="empty">Could not load channel data (${err.message}). Run the GitHub Actions workflow first.</div>`;
  }
}

init();
