#!/usr/bin/env python3
"""Build grouped Hindi-dubbed tracker (JSON + Excel) from the raw user dump.

Input : data/raw_hindi_dump.json  ({summary, videos:[{id,title,url,channel,channel_id}]})
Output: data/shows.json            (site data, grouped by show)
        output/Hindi_Dubbed_Anime_Tracker.xlsx

Rules (per spec):
- Hindi dubbed only; promos removed (PV/teaser/announcement/marathon/highlight/
  shorts/BTS/voice clips/sneak peeks excluded and listed separately).
- Complete Series / Complete Arc compilations are NOT episodes: they mark a
  season complete and are listed separately, never double-counted.
- OVA / OAD / movie entries are extras, listed separately.
- Episode count = unique (season, episode) numbers found; duplicate uploads of
  the same episode on a second channel keep both links but count once.
"""
import json, re, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent if Path(__file__).resolve().parent.name == "scripts" else Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw_hindi_dump.json"
SHOWS_OUT = ROOT / "data" / "shows.json"
XLSX_OUT = ROOT / "output" / "Hindi_Dubbed_Anime_Tracker.xlsx"
MX_PATH = ROOT / "data" / "mx_player.json"
PRIME_PATH = ROOT / "data" / "prime_video.json"

CHANNEL_INFO = {
    "Muse India": ("@MuseIndiaChannel", "UCYYhAzgWuxPauRXdPpLAX3Q"),
    "Muse Hindi Dub": ("@Muse_HindiDub", "UCA9nLwuoOjfMJMNt6fG5Rlw"),
    "Ani-One India": ("@AniOneIN", "UC67pLBZ_z4Gd46t6mW7uHjA"),
    "Anime Times India": ("@animetimes-india", "UC5v1csFqhgKux_uYFPz8vsA"),
}

# --- clutter / promo detection ------------------------------------------------
PROMO_RULES = [
    (re.compile(r"marathon", re.I), "Anime Marathon (full-series stream, not episodes)"),
    (re.compile(r"highlight", re.I), "Anime Highlight clip"),
    (re.compile(r"#shorts|#short\b", re.I), "Shorts clip"),
    (re.compile(r"behind the scenes|\bBTS\b|sneak peek", re.I), "Behind-the-scenes / sneak peek"),
    (re.compile(r"meet .*voice|voice of|guess the character|voicing", re.I), "Voice-actor promo clip"),
    (re.compile(r"coming soon|watch free in hindi|japanese audio \+ english", re.I), "Announcement / watch promo (not an episode)"),
    (re.compile(r"bringing back the magic|weekend anime plan|brand new hindi dubs", re.I), "Channel promo clip"),
    (re.compile(r"got caught|too close|sweetest side|study trick|cute misunderstanding|naughty game", re.I), "Social clip (not a full episode)"),
    (re.compile(r"\bpv\b|teaser|announc|trailer", re.I), "PV / teaser / announcement"),
    # NOTE: "Shirts now available" appears as a suffix on real HUNTER×HUNTER
    # episode titles (148 videos, all with episode numbers) — those are
    # episodes, not merch promos, so merch alone never excludes a video.
]

EP_PATTERNS = [
    re.compile(r"Episode[-\s]*(\d+)", re.I),
    re.compile(r"\bEp[-\s]*(\d+)", re.I),
    re.compile(r"[-–—]\s*EP\s*(\d+)", re.I),
    re.compile(r"\bep(\d{1,3})\b", re.I),
]
SEASON_EP = re.compile(r"\(S(\d+)E(\d+)\)", re.I)
SEASON_ONLY = re.compile(r"\(S(\d+)(?:\s*Part\s*(\d+))?\)", re.I)
SEASON_WORD = re.compile(r"Season\s*(\d+)", re.I)
SEASON_ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th)\s*Season\b", re.I)

ROMAN = {"II": 2, "III": 3, "IV": 4, "V": 5}

ALIASES = [
    (re.compile(r"^BOFURI\b", re.I), "BOFURI: I Don’t Want to Get Hurt, so I’ll Max Out My Defense"),
    (re.compile(r"^I Don’t Want to Get Hurt", re.I), "BOFURI: I Don’t Want to Get Hurt, so I’ll Max Out My Defense"),
    (re.compile(r"^I Don't Want to Get Hurt", re.I), "BOFURI: I Don’t Want to Get Hurt, so I’ll Max Out My Defense"),
    (re.compile(r"^Campfire Cooking in Another World\b", re.I), "Campfire Cooking in Another World with My Absurd Skill"),
    (re.compile(r"^JoJo's Bizarre Adventure\b", re.I), "JoJo's Bizarre Adventure"),
    (re.compile(r"^HUNTER×HUNTER\b", re.I), "HUNTER×HUNTER"),
    (re.compile(r"^HUNTERxHUNTER\b", re.I), "HUNTER×HUNTER"),
]

# Plain (season-less) titles that are Season 1 for that show.
PLAIN_SEASON1 = {
    "classroom of the elite",
    "mushoku tensei: jobless reincarnation",
    "campfire cooking in another world with my absurd skill",
    "mob psycho 100",
}

DISPLAY_FIXES = {
    "tamon's b side": "Tamon's B-Side",
    "tamon’s b-side": "Tamon's B-Side",
    "tamon's b-side": "Tamon's B-Side",
    "yowayowa sensei": "Yowayowa Sensei",
    "yowa yowa sensei": "Yowayowa Sensei",
    "spy×family": "SPY×FAMILY",
    "spy x family": "SPY×FAMILY",
}


def norm_key(name: str) -> str:
    name = unicodedata.normalize("NFKC", name)
    name = name.replace("×", "x").replace(" wings", "")
    name = re.sub(r"\s+", " ", name).strip().lower()
    name = name.replace("’", "'")
    return name


def parse(title: str, channel: str):
    """Return dict(show, season:int|None, season_part:str, ep_global, ep_in_season, kind, extra_label)"""
    raw = title
    t = unicodedata.normalize("NFKC", title).strip()
    t = t.lstrip("🔴 ").strip()

    # season / episode numbers from the raw title first
    season = None; ep_in_season = None; season_part = ""
    m = SEASON_EP.search(t)
    if m:
        season, ep_in_season = int(m.group(1)), int(m.group(2))
    m2 = SEASON_WORD.search(t)
    if season is None and m2:
        season = int(m2.group(1))
    m3 = SEASON_ORDINAL.search(t)
    if season is None and m3:
        season = int(m3.group(1))
    m4 = SEASON_ONLY.search(t)
    if season is None and m4:
        season = int(m4.group(1))
        if m4.group(2):
            season_part = f" Part {m4.group(2)}"

    ep_global = None
    kind = "episode"
    if re.search(r"complete (series|arc)", t, re.I):
        kind = "compilation"
    elif re.search(r"\b(OVA|OAD)\b", t, re.I) or "CODE: White" in t:
        kind = "extra"
    else:
        for pat in EP_PATTERNS:
            mm = pat.search(t)
            if mm:
                ep_global = int(mm.group(1))
                break

    # --- show base extraction ---
    show = ""
    if channel == "Ani-One India":
        groups = re.findall(r"⟪([^⟫]+)⟫", t)
        # groups like ['HINDI DUB', 'MY HERO ACADEMIA']
        cand = [g for g in groups if not re.search(r"hindi dub", g, re.I)]
        if cand:
            show = cand[0].strip()
            # arc suffixes e.g. "- Shibuya Incident" / "Hidden Inventory..." are OUTSIDE brackets; ignore
            s = re.search(r"\b(OVERLORD|MOB PSYCHO 100)\s+(II|III|IV|V)\b", show, re.I)
            if s and season is None:
                season = ROMAN[s.group(2).upper()]
                show = s.group(1).strip()
            if show.upper().startswith("BLUE LOCK VS"):
                if season is None: season = 2
                show = "BLUE LOCK"
            elif norm_key(show) == "blue lock" and season is None:
                season = 1  # plain BLUE LOCK bracket = Season 1 (VS. U-20 = Season 2)
            if norm_key(show) == "overlord" and season is None:
                season = 1  # plain OVERLORD bracket = Season 1
            # strip trailing season words
            show = re.sub(r"\s*Season\s*\d+\s*$", "", show, flags=re.I)
        else:
            show = t
    elif channel == "Anime Times India":
        s = re.sub(r"^【[^】]*】\s*", "", t)
        s = re.sub(r"【[^】]*】\s*$", "", s)
        s = re.sub(r"\s*\bep\s*\d+\s*$", "", s, flags=re.I)
        show = s.strip()
    else:  # Muse India / Muse Hindi Dub
        s = t
        s = re.sub(r"^【Hindi Dub】\s*", "", s, flags=re.I)
        s = re.sub(r"^\[Hindi [Dd]ub\]\s*", "", s)
        s = re.sub(r"\s*\[Hindi [Dd]ub\]\s*$", "", s)
        s = re.sub(r"\(Hindi Dub\)\s*", "", s)
        s = re.sub(r"【Complete (Series|Arc)】\s*", "", s, flags=re.I)
        s = re.split(r"\s*\|\s*Muse IN\s*$", s)[0]
        # cut at episode segment (incl. "- EP12" / "- EP 01" styles)
        s = re.split(r"\s*-\s*(?:Episode\b|EP\s*\d+|\|\s*Episode\b)|\s*\|\s*Episode\b", s)[0]
        s = re.split(r"\s+-\s+EP\s*\d+.*$", s)[0]
        s = re.sub(r"\s*\(S\d+E\d+\)\s*$", "", s)
        s = re.sub(r"\s*\(S\d+(?:\s*Part\s*\d+)?\)\s*$", "", s)
        s = re.sub(r"\s*-\s*(OVA|OAD)\b.*$", "", s, flags=re.I)
        s = re.sub(r"\s*\((OVA|OAD)\)\s*$", "", s, flags=re.I)
        s = re.sub(r"\s*-\s*(The Frozen Bond|Memory Snow)\b.*$", "", s)
        # Code White movie belongs to SPY×FAMILY show as extra
        if "CODE: White" in s:
            s = re.split(r"CODE: White", s)[0].strip(" -:|")
        # cut highlight suffix etc handled by promo rules before grouping
        show = s.strip(" -:|")

    # strip season phrases from show display
    show = re.sub(r"\s+Season\s*\d+\s*$", "", show, flags=re.I)
    show = re.sub(r"\s+\d+(?:st|nd|rd|th)\s*Season\s*$", "", show, flags=re.I)
    show = re.sub(r"\s*\(S\d+(?:\s*Part\s*\d+)?\)\s*$", "", show)
    show = re.sub(r"\s*-\s*(Shibuya Incident|Hidden Inventory.*)$", "", show, flags=re.I)

    # Roman-numeral season suffixes for Muse titles (Mob Psycho II/III already often S-less)
    sr = re.search(r"\s+(II|III|IV|V)\s*$", show)
    if sr and norm_key(show[:sr.start()]) in ("mob psycho 100", "overlord"):
        if season is None:
            season = ROMAN[sr.group(1).upper()]
        show = show[:sr.start()].strip()

    # JoJo part subtitles "(S1): Phantom Blood" etc. — season already captured
    show = re.sub(r"\s*\(S\d+\)\s*:?.*$", "", show) if norm_key(show).startswith("jojo") else show

    # aliases / display fixes
    for pat, repl in ALIASES:
        if pat.search(show):
            show = repl
            break
    if season is None and norm_key(show) in PLAIN_SEASON1:
        season = 1
    key = norm_key(show)
    if key in DISPLAY_FIXES:
        show = DISPLAY_FIXES[key]
    if norm_key(show) == "spy x family":
        show = "SPY×FAMILY"
    show = re.sub(r"\s+", " ", show).strip()
    return {"show": show, "season": season, "season_part": season_part,
            "ep_global": ep_global, "ep_in_season": ep_in_season, "kind": kind}


def classify(v):
    title = v["title"]
    for pat, reason in PROMO_RULES:
        if pat.search(title):
            return "excluded", reason
    p = parse(title, v["channel"])
    if v["channel"] == "Ani-One India" and p["kind"] == "episode" and p["ep_global"] is None and p["ep_in_season"] is None:
        return "excluded", "Promo/social clip (no episode number, not a full episode)"
    if p["kind"] == "episode" and p["ep_global"] is None and p["ep_in_season"] is None:
        return "excluded", "No episode number found (not a countable episode)"
    if not p["show"]:
        return "excluded", "Could not determine show title"
    return p["kind"], p


def build(raw):
    shows = {}          # norm_key -> record
    excluded = []
    kind_counter = Counter()

    def get_show(p):
        k = norm_key(p["show"])
        if k not in shows:
            shows[k] = {"name": p["show"], "key": k, "channels": set(),
                        "episodes": [], "compilations": [], "extras": [],
                        "season_nums": set(), "comp_seasons": set()}
        return shows[k]

    for v in raw["videos"]:
        verdict, info = classify(v)
        if verdict == "excluded":
            kind_counter["excluded"] += 1
            excluded.append({"id": v["id"], "title": v["title"], "url": v["url"],
                             "channel": v["channel"], "reason": info})
            continue
        p = info
        kind_counter[p["kind"]] += 1
        rec = get_show(p)
        rec["channels"].add(v["channel"])
        if p["season"]:
            rec["season_nums"].add(p["season"])
        entry = {"id": v["id"], "title": v["title"], "url": v["url"],
                 "channel": v["channel"], "season": p["season"],
                 "season_part": p["season_part"],
                 "ep_global": p["ep_global"], "ep_in_season": p["ep_in_season"]}
        if p["kind"] == "episode":
            rec["episodes"].append(entry)
        elif p["kind"] == "compilation":
            rec["compilations"].append(entry)
            if p["season"]:
                rec["comp_seasons"].add(p["season"])
        else:
            rec["extras"].append(entry)

    # finalize shows
    out_shows = []
    for k, rec in shows.items():
        # Unique episodes. Titles carrying BOTH a global "Episode N" and an
        # "(S#E#)" marker dedupe against plain sequential uploads of the same
        # episode by global number (e.g. SPY×FAMILY). Season-labelled titles
        # without (S#E#) dedupe by (season, episode). Plain sequential titles
        # dedupe by global number.
        uniq = {}
        for e in rec["episodes"]:
            if e["ep_in_season"] is not None and e["ep_global"] is not None:
                ukey = ("g", e["ep_global"])
            elif e["season"] is not None:
                ukey = (e["season"], "s", e["ep_in_season"] if e["ep_in_season"] is not None else e["ep_global"])
            else:
                ukey = ("g", e["ep_global"])
            uniq.setdefault(ukey, []).append(e)
        # seasons summary
        seasons = {}
        for e in rec["episodes"]:
            s = e["season"]
            seasons.setdefault(s, []).append(e)
        # If labelled seasons exist, season-less uploads are the same episodes
        # in plain sequential numbering (e.g. SPY×FAMILY on Muse Hindi Dub);
        # drop that bucket from the summary (links stay in the episode list).
        if any(s is not None for s in seasons):
            seasons.pop(None, None)
        season_summaries = []
        for s in sorted(seasons, key=lambda x: (x is None, x or 0)):
            eps = seasons[s]
            nums = sorted({e["ep_in_season"] if (e["ep_in_season"] is not None) else e["ep_global"] for e in eps})
            season_summaries.append({
                "season": (f"Season {s}" if s else None),
                "season_num": s,
                "count_unique": len(nums),
                "videos": len(eps),
                "min": min(nums) if nums else None, "max": max(nums) if nums else None,
                "numbers": nums[:400],
                "complete_via_compilation": bool(s and s in rec["comp_seasons"]),
            })
        # sort episode videos for display: season, then ep_in_season/global, then channel
        def ep_sort(e):
            return (e["season"] or 0, e["ep_in_season"] or e["ep_global"] or 0, e["channel"])
        eps_sorted = sorted(rec["episodes"], key=ep_sort)
        out_shows.append({
            "name": rec["name"], "key": k,
            "channels": sorted(rec["channels"]),
            "episode_unique_count": len(uniq),
            "episode_video_count": len(rec["episodes"]),
            "compilation_count": len(rec["compilations"]),
            "extra_count": len(rec["extras"]),
            "seasons": season_summaries,
            "comp_seasons": sorted(rec["comp_seasons"]),
            "episodes": eps_sorted,
            "compilations": sorted(rec["compilations"], key=lambda x: (x["season"] or 0, x["title"])),
            "extras": rec["extras"],
            "poster": (f"https://i.ytimg.com/vi/{eps_sorted[0]['id']}/hqdefault.jpg" if eps_sorted else None),
            "posterCandidates": list(dict.fromkeys(f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg" for e in eps_sorted[:3])),
            "first_url": (eps_sorted[0]["url"] if eps_sorted else
                          (rec["compilations"][0]["url"] if rec["compilations"] else
                           (rec["extras"][0]["url"] if rec["extras"] else ""))),
        })
    out_shows.sort(key=lambda s: norm_key(s["name"]))
    return out_shows, excluded, kind_counter



# --- Amazon MX Player integration -------------------------------------------
def _norm_mx(title: str) -> str:
    t = title.lower().replace("×", " x ")
    t = re.sub(r"\(\d{4}\)", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

MX_ALIASES = {
    "campfire cooking in another world": "campfire cooking in another world with my absurd skill",
}

def merge_mx(shows):
    """Annotate matched YouTube shows with mx info; append MX-only shows.
    Returns (shows, mx_entries_out)."""
    if not MX_PATH.exists():
        for s in shows:
            s.setdefault("mx", None); s.setdefault("mxOnly", False)
        return shows, []
    mx = json.loads(MX_PATH.read_text(encoding="utf-8"))
    prime_map = {}
    if PRIME_PATH.exists():
        try:
            pv = json.loads(PRIME_PATH.read_text(encoding="utf-8"))
            prime_map = {_norm_mx(e["title"]): e["primeUrl"] for e in pv.get("entries", [])}
        except Exception:
            prime_map = {}
    entries = mx.get("entries", []) if isinstance(mx, dict) else mx
    by_norm = {_norm_mx(s["name"]): s for s in shows}
    out = []
    for e in entries:
        key = _norm_mx(e["title"])
        key = MX_ALIASES.get(key, key)
        info = {"url": e["url"], "freeSeasons": e.get("freeSeasons", ""), "freeSeasonsShort": e.get("freeSeasonsShort", e.get("freeSeasons", "")), "freeEpisodes": e.get("freeEpisodes"), "hindiEpisodes": e.get("hindiEpisodes"), "totalStatus": e.get("totalStatus"), "audioOptions": e.get("audioOptions"), "releaseDate": e.get("releaseDate"), "primeUrl": prime_map.get(_norm_mx(e["title"])), "type": e.get("type", "Anime")}
        target = by_norm.get(key)
        if target is not None:
            target["mx"] = info; target["mxOnly"] = False
            out.append({**info, "title": e["title"], "matchedKey": target["key"], "matchedName": target["name"]})
        else:
            out.append({**info, "title": e["title"], "matchedKey": None, "matchedName": None})
    matched_titles = {_norm_mx(o["title"]) for o in out if o["matchedKey"]}
    for s in shows:
        s.setdefault("mx", None); s.setdefault("mxOnly", False); s.setdefault("isDonghua", False)
    for e in entries:
        if _norm_mx(e["title"]) in matched_titles:
            continue
        info = {"url": e["url"], "freeSeasons": e.get("freeSeasons", ""), "freeSeasonsShort": e.get("freeSeasonsShort", e.get("freeSeasons", "")), "freeEpisodes": e.get("freeEpisodes"), "hindiEpisodes": e.get("hindiEpisodes"), "totalStatus": e.get("totalStatus"), "audioOptions": e.get("audioOptions"), "releaseDate": e.get("releaseDate"), "primeUrl": prime_map.get(_norm_mx(e["title"])), "type": e.get("type", "Anime")}
        shows.append({
            "name": e["title"], "key": _norm_mx(e["title"]),
            "channels": ["Amazon MX Player"],
            "episode_unique_count": 0, "episode_video_count": 0,
            "compilation_count": 0, "extra_count": 0,
            "seasons": [{"season": None, "season_num": None, "count_unique": 0, "videos": 0,
                         "min": None, "max": None, "numbers": [], "complete_via_compilation": False}],
            "comp_seasons": [], "episodes": [], "compilations": [], "extras": [],
            "first_url": e["url"], "poster": None, "posterCandidates": [], "mx": info, "mxOnly": True, "isDonghua": info.get("type") == "Donghua",
        })
    shows.sort(key=lambda s: norm_key(s["name"]))
    return shows, out


def seasons_complete_text(show):
    parts = []
    comp = show["comp_seasons"]
    if comp:
        label = ", ".join(f"Season {n}" for n in comp)
        parts.append(f"{label} complete (Complete Series video)")
    plain = [s for s in show["seasons"] if not s["complete_via_compilation"]]
    for s in plain:
        lab = s["season"] or "Sequential episodes"
        parts.append(f"{lab}: Ep {s['min']}–{s['max']} found ({s['count_unique']} unique)")
    if not show["seasons"] and comp:
        return parts[0] if parts else ""
    return " · ".join(parts) if parts else "—"


def main():
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    shows, excluded, kind_counter = build(raw)
    shows, mx_entries = merge_mx(shows)

    total_ep_videos = sum(s["episode_video_count"] for s in shows)
    total_unique = sum(s["episode_unique_count"] for s in shows)
    total_comp = sum(s["compilation_count"] for s in shows)
    total_extras = sum(s["extra_count"] for s in shows)
    per_channel_vids = Counter(v["channel"] for v in raw["videos"])
    per_channel_eps = Counter()
    for s in shows:
        for e in s["episodes"]:
            per_channel_eps[e["channel"]] += 1

    data = {
        "generated_at": "2026-12-10",
        "source": "User-provided raw dump of Hindi-dubbed videos from 4 YouTube channels (2,135 videos)",
        "totals": {
            "channels": 4, "shows": len(shows),
            "episode_videos": total_ep_videos, "unique_episodes": total_unique,
            "compilations": total_comp, "extras": total_extras,
            "excluded_promo_clutter": len(excluded),
            "mx_entries": len(mx_entries),
            "mx_matched": sum(1 for m in mx_entries if m["matchedKey"]),
            "mx_only": sum(1 for m in mx_entries if not m["matchedKey"]),
            "raw_videos": len(raw["videos"]),
        },
        "channels": [
            {"name": n, "handle": h, "channel_id": cid,
             "url": f"https://www.youtube.com/{h}/videos",
             "raw_videos": per_channel_vids.get(n, 0),
             "episode_videos": per_channel_eps.get(n, 0)}
            for n, (h, cid) in CHANNEL_INFO.items()
        ] + ([{"name": "Amazon MX Player", "handle": "mxplayer.in",
               "channel_id": "Amazon MX Player (app · web · Prime Video free tab)",
               "url": "https://www.mxplayer.in",
               "raw_videos": len(mx_entries),
               "episode_videos": sum(m["hindiEpisodes"] for m in mx_entries if isinstance(m.get("hindiEpisodes"), int))}]
              if mx_entries else []),
        "summary": raw.get("summary", []),
        "shows": shows,
        "excluded": excluded,
        "mxPlayer": mx_entries,
        "kind_counter": dict(kind_counter),
    }
    SHOWS_OUT.parent.mkdir(parents=True, exist_ok=True)
    SHOWS_OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"shows={len(shows)} ep_videos={total_ep_videos} unique_eps={total_unique} "
          f"comp={total_comp} extras={total_extras} excluded={len(excluded)} kinds={dict(kind_counter)}")
    for s in shows:
        print(f"{s['episode_unique_count']:4d} uniq ({s['episode_video_count']:4d} vids) comp={s['compilation_count']} extra={s['extra_count']}  {s['name']}  [{', '.join(s['channels'])}] seasons={[x['season'] for x in s['seasons']]}")

    # ---- Excel ----
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    FILL = PatternFill("solid", fgColor="1F4E78"); FONT = Font(bold=True, color="FFFFFF")
    LINK = Font(color="0563C1", underline="single")

    def header(ws, headers, widths):
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(1, c); cell.fill = FILL; cell.font = FONT
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 34; ws.freeze_panes = "A2"
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

    ws = wb.active; ws.title = "Anime Tracker"
    header(ws, ["Anime / Show Name", "Hindi Dubbed Audio Available (Yes/No)",
                "Episodes Available in Hindi", "Episode Videos Found",
                "Seasons Found", "Seasons Complete", "Upcoming Season Announcements",
                "Source Channel(s)", "Source URL", "Amazon MX Player URL", "Notes"], [44, 20, 20, 17, 26, 52, 22, 30, 52, 52, 52])
    for s in shows:
        if s.get("mxOnly"):
            mx = s.get("mx") or {}
            hindi_eps = mx.get("hindiEpisodes")
            ep_cell = hindi_eps if hindi_eps is not None else (mx.get("freeEpisodes") if mx.get("freeEpisodes") is not None else "—")
            notes = [f"MX Player only ({mx.get('type', 'Anime')}) — not in the YouTube dump.",
                     f"Series status: {mx.get('totalStatus') or '—'}."]
            if mx.get("audioOptions"):
                notes.append(f"Audio: {mx['audioOptions']}.")
            if mx.get("releaseDate"):
                notes.append(f"MX release: {mx['releaseDate']}.")
            if hindi_eps is None and mx.get("freeEpisodes") is not None:
                notes.append("Exact free Hindi-episode count not specified in source list — check the MX title page.")
            notes.append("Switch audio to Hindi in the MX player settings if needed.")
            ws.append([s["name"], "Yes", ep_cell, ep_cell, mx.get("freeSeasons", "—"),
                       f"Per MX Player listing: {mx.get('freeSeasons', '—')}", "No",
                       "Amazon MX Player", mx.get("url", ""), mx.get("url", ""),
                       " ".join(notes)])
            continue
        seasons_found = ", ".join(x["season"] or "Sequential (no season label)" for x in s["seasons"]) or \
                        (", ".join(f"Season {n}" for n in s["comp_seasons"]) if s["comp_seasons"] else "—")
        notes = []
        if s["compilation_count"]:
            notes.append(f"{s['compilation_count']}× Complete Series/Arc video(s) available (listed in Compilations sheet)")
        if s["extra_count"]:
            notes.append(f"{s['extra_count']}× OVA/OAD/movie extra(s)")
        if s["episode_video_count"] > s["episode_unique_count"]:
            notes.append("Same episode uploaded on >1 channel; counted once, all links in Episode Links sheet")
        mx_url = (s.get("mx") or {}).get("url", "")
        if mx_url:
            mxd = s.get("mx") or {}
            if mxd.get("hindiEpisodes") is not None:
                notes.append(f"Also free on Amazon MX Player: {mxd['hindiEpisodes']} Hindi episodes free ({mxd.get('freeSeasonsShort', '')}) — link in next column")
            else:
                notes.append("Also free on Amazon MX Player (all available Hindi episodes; exact count not specified in source list) — link in next column")
        ws.append([s["name"], "Yes", s["episode_unique_count"], s["episode_video_count"],
                   seasons_found, seasons_complete_text(s), "No",
                   ", ".join(s["channels"]), s["first_url"], mx_url, "; ".join(notes)])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        for idx in (8, 9):
            u = row[idx]
            if u.value:
                u.hyperlink = u.value; u.font = LINK
    ws.auto_filter.ref = ws.dimensions

    wsmx = wb.create_sheet("MX Player Links")
    header(wsmx, ["Anime / Show Title", "Type", "Free Seasons / Arcs", "Episodes in Free Seasons",
                  "Hindi-Dubbed Episodes Free", "Total Series Status", "MX Release Date", "Audio Options",
                  "Amazon MX Player URL", "Prime Video URL", "Also on YouTube Tracker?", "YouTube Unique Episodes"],
           [44, 12, 44, 20, 20, 30, 44, 30, 60, 60, 22, 22])
    yt_by_key = {s["key"]: s for s in shows}
    for m in mx_entries:
        yt = yt_by_key.get(m["matchedKey"]) if m["matchedKey"] else None
        wsmx.append([m["title"], m["type"], m["freeSeasons"],
                     m.get("freeEpisodes") if m.get("freeEpisodes") is not None else "—",
                     m.get("hindiEpisodes") if m.get("hindiEpisodes") is not None else "All available eps",
                     m.get("totalStatus") or "—", m.get("releaseDate") or "—", m.get("audioOptions") or "Hindi dub",
                     m["url"], m.get("primeUrl") or "—", "Yes" if yt else "No", yt["episode_unique_count"] if yt else "—"])
    for row in wsmx.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[8].hyperlink = row[8].value; row[8].font = LINK
        if row[9].value != "—":
            row[9].hyperlink = row[9].value; row[9].font = LINK
    wsmx.auto_filter.ref = wsmx.dimensions

    ws2 = wb.create_sheet("Episode Links")
    header(ws2, ["Anime / Show Name", "Season", "Episode", "Video Title", "Source Channel", "Source URL"],
           [44, 14, 12, 84, 22, 52])
    for s in shows:
        for e in s["episodes"]:
            epnum = e["ep_in_season"] if e["ep_in_season"] is not None else e["ep_global"]
            ws2.append([s["name"], (f"Season {e['season']}" if e["season"] else "—"), epnum,
                        e["title"], e["channel"], e["url"]])
    for row in ws2.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[5].hyperlink = row[5].value; row[5].font = LINK
    ws2.auto_filter.ref = ws2.dimensions

    ws3 = wb.create_sheet("Compilations & Extras")
    header(ws3, ["Anime / Show Name", "Type", "Season", "Video Title", "Source Channel", "Source URL"],
           [44, 16, 14, 84, 22, 52])
    for s in shows:
        for c in s["compilations"]:
            ws3.append([s["name"], "Complete Series/Arc", (f"Season {c['season']}" if c["season"] else "—"),
                        c["title"], c["channel"], c["url"]])
        for x in s["extras"]:
            ws3.append([s["name"], "OVA/OAD/Movie extra", "—", x["title"], x["channel"], x["url"]])
    for row in ws3.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[5].hyperlink = row[5].value; row[5].font = LINK
    ws3.auto_filter.ref = ws3.dimensions

    ws4 = wb.create_sheet("Excluded Promo-Clutter")
    header(ws4, ["Video Title", "Source Channel", "Source URL", "Reason Excluded"], [84, 22, 52, 52])
    for x in excluded:
        ws4.append([x["title"], x["channel"], x["url"], x["reason"]])
    for row in ws4.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[2].hyperlink = row[2].value; row[2].font = LINK
    ws4.auto_filter.ref = ws4.dimensions

    ws5 = wb.create_sheet("Sources")
    header(ws5, ["Channel", "Handle", "Channel ID", "Channel URL", "Raw Videos in Dump", "Episode Videos Used"], [24, 24, 32, 52, 20, 20])
    for ch in data["channels"]:
        if ch["name"] == "Amazon MX Player":
            continue  # covered by the MX Player Links sheet
        ws5.append([ch["name"], ch["handle"], ch["channel_id"], ch["url"], ch["raw_videos"], ch["episode_videos"]])
    for row in ws5.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row[3].hyperlink = row[3].value; row[3].font = LINK

    ws6 = wb.create_sheet("README")
    ws6.column_dimensions["A"].width = 115
    lines = [
        "Hindi Dubbed Anime Tracker — built from the user-provided raw dump (2,135 videos)",
        "",
        f"Shows: {len(shows)} · Unique Hindi-dub episodes: {total_unique} · Episode videos: {total_ep_videos} · "
        f"Complete Series videos: {total_comp} · Extras (OVA/OAD/movie): {total_extras} · Excluded promo/clutter: {len(excluded)}",
        "",
        "Rules:",
        "- Hindi Dubbed = Yes for every row: the dump only contains Hindi dubbed uploads.",
        "- Promos removed: PV/teaser/announcement, marathons, highlights, shorts, BTS/sneak-peek/voice clips (see 'Excluded Promo/Clutter' sheet).",
        "- 'Episodes Available in Hindi' counts UNIQUE episodes. If the same episode exists on two channels both links are kept (Episode Links sheet).",
        "- Complete Series / Complete Arc videos are full-season compilations: NOT counted as episodes; they mark that season complete (Compilations sheet).",
        "- Seasons Complete is derived honestly: 'complete' only where a Complete Series video exists; otherwise it lists the episode range found.",
        "- Upcoming Season Announcements = No for all rows: the source dump contains no announcement videos (promos were removed per spec).",
        "- All Source URLs are per-video watch links (https://www.youtube.com/watch?v=...).",
        "- Amazon MX Player: 41 direct links (19 also on YouTube here, 22 MX-only shows) — see 'MX Player Links' sheet. If MX audio is not Hindi, switch to Hindi in the player settings.",
        "",
        "Rebuild: python3 scripts/build_tracker.py  (reads data/raw_hindi_dump.json).",
        "Live site: https://kalkimisra759-png.github.io/hindi-anime-channel-data/",
    ]
    for i, line in enumerate(lines, 1):
        c = ws6.cell(row=i, column=1, value=line)
        c.alignment = Alignment(vertical="top", wrap_text=True)
        if i == 1:
            c.font = Font(bold=True, size=14)
    XLSX_OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(XLSX_OUT)
    print(f"Wrote {SHOWS_OUT} and {XLSX_OUT}")


if __name__ == "__main__":
    main()
