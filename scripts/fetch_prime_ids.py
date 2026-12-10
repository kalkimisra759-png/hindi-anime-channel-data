#!/usr/bin/env python3
"""Find Amazon Prime Video /detail/<ID> for every MX Player title.

Runs in GitHub Actions (this sandbox cannot reach primevideo.com).
Sources per title (exact/contained title match required to accept):
  1. Prime Video search page — per-ID nearby JSON strings scored precisely.
  2. Bing results (ck/a redirect decoding) — result heading titles.
  3. DuckDuckGo html results (uddg redirect decoding).
Writes data/prime_video.json with best match + top candidates for review.
Manual overrides (title -> prime ID) can be pinned in OVERRIDES below.
"""
import base64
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

OVERRIDES = {}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
DETAIL_RE = re.compile(r"/detail/([A-Z0-9]{10,})")


def norm_text(t):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (t or "").lower())).strip()


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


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


def exact_or_contained(title, cand):
    nt, nc = norm_text(title), norm_text(cand)
    return bool(nt and nc and (nt == nc or nt in nc or nc in nt))


def prime_candidates(html, title):
    """Map detail-id -> best nearby JSON string by exact/contained match."""
    out = {}
    for m in DETAIL_RE.finditer(html):
        pid = m.group(1)
        if pid.startswith("B0") and len(pid) == 10:
            continue  # ASIN in /dp/ style links, not the 26-char detail id
        window = html[max(0, m.start() - 400): m.end() + 400]
        strings = re.findall(r'"((?:[^"\\]|\\.){3,90})"', window)
        best_txt, best_hit = "", 0
        for s in strings:
            if exact_or_contained(title, s):
                best_txt, best_hit = s, 2
                break
            if best_hit == 0 and norm_text(title) and norm_text(s) and (
                    norm_text(s) in norm_text(title) or norm_text(title) in norm_text(s)):
                best_txt, best_hit = s, 1
        if best_hit and (pid not in out or best_hit > out[pid][1]):
            out[pid] = (best_txt, best_hit)
    return out


def bing_candidates(html):
    pairs = {}
    blocks = re.split(r'<li class="b_algo"', html)
    for block in blocks[1:]:
        hm = re.search(r"<h2[^>]*>([\s\S]{0,400}?)</h2>", block)
        title = clean(hm.group(1)) if hm else ""
        ids = set()
        for href in re.findall(r'href="([^"]+)"', block):
            for cand in [href, urllib.parse.unquote(href)]:
                ids.update(DETAIL_RE.findall(cand))
            # Bing ck/a redirect: u=a1<base64url>
            um = re.search(r"[?&]u=a1([A-Za-z0-9_-]+)", href)
            if um:
                s = um.group(1)
                s += "=" * (-len(s) % 4)
                try:
                    dec = base64.urlsafe_b64decode(s).decode("utf-8", "ignore")
                    ids.update(DETAIL_RE.findall(dec))
                except Exception:  # noqa: BLE001
                    pass
        for pid in ids:
            if title:
                pairs.setdefault(pid, title)
    return pairs


def ddg_candidates(html):
    pairs = {}
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>([\s\S]{0,300}?)</a>', html):
        href, text = urllib.parse.unquote(m.group(1)), clean(m.group(2))
        ids = DETAIL_RE.findall(href)
        for pid in ids:
            if text:
                pairs.setdefault(pid, text)
    if not pairs:
        for m in re.finditer(r'href="([^"]*uddg=[^"]+)"', html):
            href = urllib.parse.unquote(m.group(1))
            for pid in DETAIL_RE.findall(href):
                pairs.setdefault(pid, "")
    return pairs


def pick(title, pairs):
    """Return (id, matched_text) if any candidate exactly/contained-matches."""
    for pid, text in pairs.items():
        if text and exact_or_contained(title, text):
            return pid, text
    return None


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
        found, notes = None, {}
        try:
            q = urllib.parse.quote_plus(title)
            html = fetch(f"https://www.primevideo.com/search/ref=atv_nb_sr?query={q}")
            pairs = prime_candidates(html, title)
            exact = {p: t for p, (t, hit) in pairs.items() if hit >= 1}
            notes["primeExact"] = exact
            hit = pick(title, exact)
            if hit:
                found = (hit[0], hit[1], "prime-search")
        except Exception as ex:  # noqa: BLE001
            notes["prime_error"] = str(ex)[:160]
        if not found:
            time.sleep(1.0)
            try:
                q = urllib.parse.quote_plus(f'site:primevideo.com/detail "{title}"')
                html = fetch(f"https://www.bing.com/search?q={q}")
                pairs = bing_candidates(html)
                notes["bing"] = dict(list(pairs.items())[:6])
                hit = pick(title, pairs)
                if hit:
                    found = (hit[0], hit[1], "bing")
            except Exception as ex:  # noqa: BLE001
                notes["bing_error"] = str(ex)[:160]
        if not found:
            time.sleep(1.0)
            try:
                q = urllib.parse.quote_plus(f"site:primevideo.com/detail {title}")
                html = fetch(f"https://html.duckduckgo.com/html/?q={q}")
                pairs = ddg_candidates(html)
                notes["ddg"] = dict(list(pairs.items())[:6])
                hit = pick(title, pairs)
                if hit:
                    found = (hit[0], hit[1], "ddg")
            except Exception as ex:  # noqa: BLE001
                notes["ddg_error"] = str(ex)[:160]
        if found:
            pid, text, src = found
            if pid == EXAMPLE_ID:
                example_for = title
            entries.append({"title": title, "type": e.get("type", "Anime"), "primeId": pid,
                            "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                            "source": src, "matchedText": text[:160], "score": 1.0})
            print(f"OK    {title} -> {pid} via {src} ({text[:60]})")
        else:
            missing.append({"title": title, "candidates": notes})
            print(f"MISS  {title} | {str(notes)[:320]}")
        time.sleep(1.2)

    data = {
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Prime /detail/<id> extraction (GitHub Actions): Prime search JSON, Bing, DuckDuckGo",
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
