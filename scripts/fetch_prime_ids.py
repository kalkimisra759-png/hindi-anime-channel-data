#!/usr/bin/env python3
"""Find Amazon Prime Video /detail/<ID> for every MX Player title.

Runs in GitHub Actions (this sandbox cannot reach primevideo.com).
Per title, tries (in order):
  1. Bing search — result blocks whose ck/a redirect decodes to a
     primevideo.com/detail/<id> link; anchor text must token-match title.
  2. Prime Video search page — per-ID nearby JSON strings (token match).
  3. DuckDuckGo html — uddg redirect decoding.
Acceptance requires token-sequence containment (no substring false hits).
Writes data/prime_video.json with best match + candidates for review.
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

OVERRIDES = {
    # Verified from captured Bing result: "Demon Slayer: Kimetsu no Yaiba - Prime Video"
    "Demon Slayer: Kimetsu no Yaiba": "0SJWRMEX7E9V2W3XFP5T8079Y8",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
DETAIL_RE = re.compile(r"/detail/([A-Z0-9]{10,})")


def tok_seq(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split()


def contained(short, long):  # token-sequence containment, no substring hits
    s, l = tok_seq(short), tok_seq(long)
    if not s or not l or len(s) > len(l):
        return False
    return any(l[i:i + len(s)] == s for i in range(len(l) - len(s) + 1))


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


def ck_decode(href):
    """Decode a Bing ck/a href to its target URL (or return href)."""
    href = href.replace("&amp;", "&")
    m = re.search(r"[?&]u=a1([A-Za-z0-9_-]+)", href)
    if m:
        s = m.group(1) + "=" * (-len(m.group(1)) % 4)
        try:
            return base64.urlsafe_b64decode(s).decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            return href
    return urllib.parse.unquote(href)


def bing_candidates(html):
    """[(prime_id, anchor_text)] from Bing result blocks."""
    pairs = []
    blocks = re.split(r'<li[^>]*class="[^"]*\bb_algo\b', html.replace("&amp;", "&"))
    for block in blocks[1:]:
        for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]{0,300}?)</a>', block):
            target = ck_decode(m.group(1))
            ids = DETAIL_RE.findall(target)
            text = clean(m.group(2))
            for pid in ids:
                if pid.startswith("B0") and len(pid) == 10:
                    continue
                pairs.append((pid, text))
    return pairs


def prime_candidates(html, title):
    out = {}
    for m in DETAIL_RE.finditer(html):
        pid = m.group(1)
        if pid.startswith("B0") and len(pid) == 10:
            continue
        window = html[max(0, m.start() - 400): m.end() + 400]
        for s in re.findall(r'"((?:[^"\\]|\\.){3,90})"', window):
            if contained(title, s) or contained(s, title):
                if len(tok_seq(s)) >= 2:
                    out.setdefault(pid, s)
                    break
    return out


def ddg_candidates(html):
    pairs = []
    for m in re.finditer(r'href="([^"]+)"[^>]*>([\s\S]{0,300}?)</a>', html):
        href = urllib.parse.unquote(m.group(1).replace("&amp;", "&"))
        ids = DETAIL_RE.findall(href)
        text = clean(m.group(2))
        for pid in ids:
            if pid.startswith("B0") and len(pid) == 10:
                continue
            pairs.append((pid, text))
    return pairs


def pick(title, pairs):
    for pid, text in pairs:
        t = re.sub(r"\s*-\s*Prime Video\s*$", "", text, flags=re.I)
        if text and (contained(title, t) or contained(t, title)):
            return pid, text
    return None


def find_for_title(title):
    notes = {}
    # 1) Bing (proven source): site query p1+p2, then loose query
    for label, qtext, first in [
        ("bing", f'site:primevideo.com/detail "{title}"', 1),
        ("bingp2", f'site:primevideo.com/detail "{title}"', 11),
        ("bing2", f'"{title}" prime video watch online', 1),
    ]:
        try:
            u = "https://www.bing.com/search?q=" + urllib.parse.quote_plus(qtext)
            if first > 1:
                u += f"&first={first}"
            html = fetch(u)
            pairs = bing_candidates(html)
            notes[label] = pairs[:6]
            hit = pick(title, pairs)
            if hit:
                return hit, label
        except Exception as ex:  # noqa: BLE001
            notes[label + "_error"] = str(ex)[:160]
        time.sleep(1.0)
    # 2) Prime Video search page
    try:
        q = urllib.parse.quote_plus(title)
        html = fetch(f"https://www.primevideo.com/search/ref=atv_nb_sr?query={q}")
        pairs = list(prime_candidates(html, title).items())
        notes["prime"] = pairs[:6]
        hit = pick(title, pairs)
        if hit:
            return hit, "prime-search"
    except Exception as ex:  # noqa: BLE001
        notes["prime_error"] = str(ex)[:160]
    # 3) DuckDuckGo html
    try:
        q = urllib.parse.quote_plus(f"site:primevideo.com/detail {title}")
        html = fetch(f"https://html.duckduckgo.com/html/?q={q}")
        pairs = ddg_candidates(html)
        notes["ddg"] = pairs[:6]
        hit = pick(title, pairs)
        if hit:
            return hit, "ddg"
    except Exception as ex:  # noqa: BLE001
        notes["ddg_error"] = str(ex)[:160]
    return None, notes


def main():
    # cumulative: keep previous finds so re-runs only add
    prev = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            prev = {e["title"]: e for e in old.get("entries", [])}
        except Exception:  # noqa: BLE001
            prev = {}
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
        if title in prev and title not in OVERRIDES:
            entries.append(prev[title])
            print(f"KEEP  {title} -> {prev[title]['primeId']} (previous run)")
            continue
        try:
            result, info = find_for_title(title)
            if result:
                pid, text = result
                if pid == EXAMPLE_ID:
                    example_for = title
                src = info if isinstance(info, str) else "?"
                entries.append({"title": title, "type": e.get("type", "Anime"), "primeId": pid,
                                "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                                "source": src, "matchedText": text[:160], "score": 1.0})
                print(f"OK    {title} -> {pid} via {src} ({text[:60]})")
            else:
                missing.append({"title": title, "candidates": info})
                print(f"MISS  {title} | {str(info)[:300]}")
        except Exception as ex:  # noqa: BLE001
            errors.append({"title": title, "error": str(ex)[:220]})
            print(f"ERR   {title}: {ex}")
        time.sleep(1.2)

    # reverse-probe the user-supplied example ID: which title is it?
    example_probe = []
    try:
        html = fetch("https://www.bing.com/search?q=" + urllib.parse.quote_plus(f'"{EXAMPLE_ID}"'))
        example_probe = bing_candidates(html)[:6]
    except Exception as ex:  # noqa: BLE001
        example_probe = [f"error: {ex}"]

    data = {
        "exampleProbe": example_probe,
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Prime /detail/<id> extraction (GitHub Actions): Bing ck/a decoding, Prime search JSON, DuckDuckGo",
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
