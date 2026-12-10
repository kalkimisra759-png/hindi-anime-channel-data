#!/usr/bin/env python3
"""Find Amazon Prime Video /detail/<ID> for every MX Player title.

Runs in GitHub Actions (this sandbox cannot reach primevideo.com).
Per title, tries (in order):
  1. Prime Video search page structured entries (JSON-LD name+url pairs,
     exact-title <a> links) — accepts only exact/contained title matches.
  2. Bing  site:primevideo.com search result blocks.
  3. DuckDuckGo html   site:primevideo.com search result blocks.
Writes data/prime_video.json with best match + top candidates for review.
Manual overrides (title -> prime ID) can be pinned in OVERRIDES below.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MX = json.loads((ROOT / "data" / "mx_player.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "prime_video.json"
EXAMPLE_ID = "0HQOJ4J34A1ORBK2EM6NKXYQHA"

OVERRIDES = {
    # "Title As In mx_player.json": "PRIME_DETAIL_ID",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
STOP = {"the", "a", "an", "of", "to", "and"}


def norm_text(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (t or "").lower())).strip()


def tokens(text):
    return {w for w in norm_text(text).split() if w and w not in STOP}


def similarity(a, b):
    A, B = tokens(a), tokens(b)
    if not A or not B:
        return 0.0
    return len(A & B) / min(len(A), len(B))


def fetch(url, tries=2):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as ex:  # noqa: BLE001
            last = ex
            time.sleep(3 + i * 3)
    raise last


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def prime_page_candidates(html):
    """(id, linked_title_text) pairs from Prime search page HTML/JSON."""
    pairs = {}
    # JSON-LD ListItem style: "name":"<title>", ... "url":".../detail/<id>"
    for m in re.finditer(
            r'"name"\s*:\s*"((?:[^"\\]|\\.){2,120})"[^}]{0,300}?'
            r'"url"\s*:\s*"[^"]*?/detail/([A-Z0-9]{10,})', html):
        pairs[m.group(2)] = m.group(1)
    # reverse order: url before name
    for m in re.finditer(
            r'"url"\s*:\s*"[^"]*?/detail/([A-Z0-9]{10,})[^"]*"[^}]{0,300}?'
            r'"name"\s*:\s*"((?:[^"\\]|\\.){2,120})"', html):
        pairs.setdefault(m.group(1), m.group(2))
    # <a href="/detail/<id>" ...>inner text / aria-label / title</a>
    for m in re.finditer(
            r'<a[^>]+href="[^"]*?/detail/([A-Z0-9]{10,})[^"]*"[^>]*>([\s\S]{0,400}?)</a>', html):
        inner = clean(m.group(2))
        if inner:
            pairs.setdefault(m.group(1), inner)
    for m in re.finditer(
            r'href="[^"]*?/detail/([A-Z0-9]{10,})[^"]*"[^>]*(?:aria-label|title)="([^"]{2,120})"', html):
        pairs.setdefault(m.group(1), m.group(2))
    return pairs


def engine_candidates(html):
    """(id, result_title) pairs from Bing/DDG result HTML."""
    pairs = {}
    # split into result blocks by primevideo links, take preceding heading text
    for m in re.finditer(r"primevideo\.com/detail/([A-Z0-9]{10,})", html):
        pid = m.group(1)
        window = html[max(0, m.start() - 900): m.end() + 200]
        heads = re.findall(r"<h2[^>]*>([\s\S]{0,300}?)</h2>", window)
        title = clean(heads[-1]) if heads else ""
        if title:
            pairs[pid] = title
    return pairs


def best_match(title, pairs):
    """Return (score, id, matched_text) best exact-ish match or None."""
    nt = norm_text(title)
    best = None
    for pid, text in pairs.items():
        nx = norm_text(text)
        if not nx:
            continue
        if nx == nt or nt in nx or nx in nt:
            score = 1.0
        else:
            score = similarity(title, text)
        if best is None or score > best[0]:
            best = (score, pid, text[:160])
    return best


def top_candidates(title, pairs, n=3):
    scored = []
    for pid, text in pairs.items():
        scored.append((round(similarity(title, text), 2), pid, text[:80]))
    return sorted(scored, reverse=True)[:n]


def find_for_title(title):
    tried = {}
    # 1) Prime Video search page
    try:
        q = urllib.parse.quote_plus(title)
        html = fetch(f"https://www.primevideo.com/search/ref=atv_nb_sr?query={q}")
        pairs = prime_page_candidates(html)
        tried["prime"] = top_candidates(title, pairs)
        b = best_match(title, pairs)
        if b and b[0] >= 0.99:
            return b, "prime-search"
    except Exception as ex:  # noqa: BLE001
        tried["prime_error"] = str(ex)[:160]
    time.sleep(1.0)
    # 2) Bing
    try:
        q = urllib.parse.quote_plus(f'site:primevideo.com/detail "{title}"')
        html = fetch(f"https://www.bing.com/search?q={q}")
        pairs = engine_candidates(html)
        tried["bing"] = top_candidates(title, pairs)
        b = best_match(title, pairs)
        if b and b[0] >= 0.99:
            return b, "bing"
    except Exception as ex:  # noqa: BLE001
        tried["bing_error"] = str(ex)[:160]
    time.sleep(1.0)
    # 3) DuckDuckGo html
    try:
        q = urllib.parse.quote_plus(f"site:primevideo.com/detail {title}")
        html = fetch(f"https://html.duckduckgo.com/html/?q={q}")
        pairs = engine_candidates(html)
        tried["ddg"] = top_candidates(title, pairs)
        b = best_match(title, pairs)
        if b and b[0] >= 0.99:
            return b, "ddg"
    except Exception as ex:  # noqa: BLE001
        tried["ddg_error"] = str(ex)[:160]
    return None, tried


def main():
    entries, missing, errors = [], [], []
    example_for = None
    for e in MX["entries"]:
        title = e["title"]
        if title in OVERRIDES:
            pid = OVERRIDES[title]
            entries.append({"title": title, "type": e.get("type", "Anime"), "primeId": pid,
                            "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                            "source": "override", "matchedText": "(manual override)", "score": 1.0})
            print(f"OVERRIDE {title} -> {pid}")
            continue
        try:
            result, info = find_for_title(title)
            if result and isinstance(result, tuple):
                score, pid, text = result
                if pid == EXAMPLE_ID:
                    example_for = title
                entries.append({"title": title, "type": e.get("type", "Anime"), "primeId": pid,
                                "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                                "source": info, "matchedText": text, "score": round(score, 3)})
                print(f"OK    {title} -> {pid} via {info} ({score:.2f})")
            else:
                missing.append({"title": title, "candidates": info})
                print(f"MISS  {title} | {str(info)[:300]}")
        except Exception as ex:  # noqa: BLE001
            errors.append({"title": title, "error": str(ex)[:220]})
            print(f"ERR   {title}: {ex}")
        time.sleep(1.2)

    data = {
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Prime Video /detail/<id> extraction (GitHub Actions): prime-search, Bing, DuckDuckGo",
        "exampleIdBelongsTo": example_for,
        "entries": entries,
        "missing": missing,
        "errors": errors,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nmatched {len(entries)}/{len(MX['entries'])} | missing {len(missing)} | errors {len(errors)}")
    if example_for:
        print(f"Example ID {EXAMPLE_ID} belongs to: {example_for}")


if __name__ == "__main__":
    main()
