#!/usr/bin/env python3
"""Find Amazon Prime Video /detail/<ID> for every MX Player title.

Runs in GitHub Actions (this sandbox cannot reach primevideo.com).
For each title in data/mx_player.json: fetch the Prime Video search page,
extract /detail/<id> links with surrounding context, score by title
similarity, and write the best match to data/prime_video.json.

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
EXAMPLE_ID = "0HQOJ4J34A1ORBK2EM6NKXYQHA"  # provided by user; logged if seen

OVERRIDES = {
    # "Title As In mx_player.json": "PRIME_DETAIL_ID",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

STOP = {"the", "a", "an", "of", "to", "and"}


def tokens(text):
    return {w for w in re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split()
            if w and w not in STOP}


def similarity(a, b):
    A, B = tokens(a), tokens(b)
    if not A or not B:
        return 0.0
    return len(A & B) / min(len(A), len(B))


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "ignore")


def candidates(html):
    """Yield (prime_id, context_text) for each /detail/<id> occurrence."""
    seen = {}
    for m in re.finditer(r"/detail/([A-Z0-9]{10,})", html):
        pid = m.group(1)
        lo, hi = max(0, m.start() - 700), min(len(html), m.end() + 700)
        window = html[lo:hi]
        # visible text near the link: strip tags, keep alt/title/aria-label text too
        text = re.sub(r"<script[\s\S]*?</script>", " ", window)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        if pid not in seen or len(text) > len(seen[pid]):
            seen[pid] = text
    return seen


def find_for_title(title):
    q = urllib.parse.quote_plus(title)
    html = fetch(f"https://www.primevideo.com/search/ref=atv_nb_sr?query={q}")
    best = None
    for pid, ctx in candidates(html).items():
        score = similarity(title, ctx)
        # exact-ish containment of the full title in context scores high
        if re.sub(r"\s+", " ", title.lower()) in ctx.lower():
            score = max(score, 0.95)
        if best is None or score > best[0]:
            best = (score, pid, ctx[:220])
    return best, len(html)


def main():
    entries, missing, errors = [], [], []
    seen_example_for = None
    for e in MX["entries"]:
        title = e["title"]
        if title in OVERRIDES:
            pid = OVERRIDES[title]
            entries.append({"title": title, "type": e.get("type", "Anime"),
                            "primeId": pid,
                            "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                            "matchedText": "(manual override)", "score": 1.0})
            print(f"OVERRIDE {title} -> {pid}")
            continue
        try:
            best, size = find_for_title(title)
            if best and best[0] >= 0.5:
                score, pid, ctx = best
                if pid == EXAMPLE_ID:
                    seen_example_for = title
                entries.append({"title": title, "type": e.get("type", "Anime"),
                                "primeId": pid,
                                "primeUrl": f"https://www.primevideo.com/detail/{pid}",
                                "matchedText": ctx, "score": round(score, 3)})
                print(f"OK    {title} -> {pid} (score {score:.2f}, page {size}b)")
            else:
                missing.append(title)
                print(f"MISS  {title} (best={best})")
        except Exception as ex:  # noqa: BLE001
            errors.append({"title": title, "error": str(ex)[:220]})
            print(f"ERR   {title}: {ex}")
        time.sleep(1.2)

    data = {
        "generated_at": __import__("datetime").datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Prime Video search pages (/detail/<id> extraction, GitHub Actions)",
        "exampleIdBelongsTo": seen_example_for,
        "entries": entries,
        "missing": missing,
        "errors": errors,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nmatched {len(entries)}/{len(MX['entries'])} | missing {len(missing)} | errors {len(errors)}")
    if seen_example_for:
        print(f"Example ID {EXAMPLE_ID} belongs to: {seen_example_for}")


if __name__ == "__main__":
    main()
