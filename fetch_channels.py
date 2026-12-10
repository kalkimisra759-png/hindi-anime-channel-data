#!/usr/bin/env python3
"""Fetch video lists from the four Hindi-dubbed anime channels with yt-dlp.

Run inside GitHub Actions (free public repo). Outputs data/channels.json,
which the workflow commits back to the repo so the agent can read it from
raw.githubusercontent.com.
"""
import json
import time
from pathlib import Path

import yt_dlp

CHANNELS = [
    ("Muse India", "@MuseIndiaChannel", "UCYYhAzgWuxPauRXdPpLAX3Q"),
    ("Muse Hindi Dub", "@Muse_HindiDub", "UCA9nLwuoOjfMJMNt6fG5Rlw"),
    ("Ani-One India", "@AniOneIN", "UC67pLBZ_z4Gd46t6mW7uHjA"),
    ("Anime Times India", "@animetimes-india", "UC5v1csFqhgKux_uYFPz8vsA"),
]

TABS = [("videos", "Videos"), ("playlists", "Playlists")]
LIMIT = 1000

YDL_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "extract_flat": True,
    "playlistend": LIMIT,
    "ignoreerrors": True,
    "retries": 3,
    "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
}


def fetch_tab(handle: str, tab: str) -> list[dict]:
    url = f"https://www.youtube.com/{handle}/{tab}"
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        info = ydl.extract_info(url, download=False)
    entries = []
    for item in (info.get("entries") or []) if info else []:
        if not item:
            continue
        entries.append({
            "id": item.get("id"),
            "title": item.get("title") or "",
            "url": f"https://www.youtube.com/watch?v={item.get('id')}",
            "duration": item.get("duration"),
        })
    return entries


def main():
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "channels": [],
    }
    for name, handle, channel_id in CHANNELS:
        record = {
            "name": name,
            "handle": handle,
            "channel_id": channel_id,
            "videos": [],
            "playlists": [],
            "errors": [],
        }
        for tab, label in TABS:
            try:
                entries = fetch_tab(handle, tab)
                record[tab] = entries
                print(f"{name} {label}: {len(entries)} entries")
            except Exception as exc:
                record["errors"].append(f"{tab}: {exc}")
                print(f"{name} {label} FAILED: {exc}")
        result["channels"].append(record)

    out = Path("data/channels.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
