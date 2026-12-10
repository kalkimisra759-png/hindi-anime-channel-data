#!/usr/bin/env python3
"""One-off debug: save raw search-page responses for offline inspection."""
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}

def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status, r.geturl(), r.read().decode("utf-8", "ignore")

def main():
    out = []
    targets = [
        ("prime", "https://www.primevideo.com/search/ref=atv_nb_sr?query=Demon+Slayer%3A+Kimetsu+no+Yaiba"),
        ("bing", "https://www.bing.com/search?q=" + urllib.parse.quote_plus('site:primevideo.com/detail "Demon Slayer: Kimetsu no Yaiba"')),
        ("google", "https://www.google.com/search?q=" + urllib.parse.quote_plus('site:primevideo.com/detail "Demon Slayer: Kimetsu no Yaiba"') + "&gbv=1"),
    ]
    debug_dir = ROOT / "data" / "prime_debug"
    debug_dir.mkdir(exist_ok=True)
    for name, url in targets:
        try:
            status, final, html = fetch(url)
            (debug_dir / f"{name}.html").write_text(html, encoding="utf-8")
            out.append(f"{name}: HTTP {status} final={final[:120]} size={len(html)} "
                       f"detailIds={html.count('/detail/')} titleMentions={html.lower().count('demon slayer')}")
            print(out[-1])
        except Exception as ex:  # noqa: BLE001
            out.append(f"{name}: ERROR {ex}")
            print(out[-1])
    (debug_dir / "summary.txt").write_text("\n".join(out), encoding="utf-8")

if __name__ == "__main__":
    main()
