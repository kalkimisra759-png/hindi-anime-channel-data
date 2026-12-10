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
    "extractor_args": {"youtube": {"player_client": ["android", "web", "tv", "mweb"]}},
}


def to_entries(info, kind: str) -> list[dict]:
    entries = []
    for item in (info.get("entries") or []) if info else []:
        if not item:
            continue
        vid = item.get("id") or ""
        url = (f"https://www.youtube.com/playlist?list={vid}" if kind == "playlist"
               else f"https://www.youtube.com/watch?v={vid}")
        entries.append({
            "id": vid,
            "title": item.get("title") or "",
            "url": url,
            "duration": item.get("duration"),
        })
    return entries


def fetch_tab(handle: str, tab: str) -> list[dict]:
    url = f"https://www.youtube.com/{handle}/{tab}"
    with yt_dlp.YoutubeDL(YDL_OPTS) as ydl:
        info = ydl.extract_info(url, download=False)
    return to_entries(info, "video")


def fetch_playlist(playlist_id: str) -> list[dict]:
    url = f"https://www.youtube.com/playlist?list={playlist_id}"
    opts = {**YDL_OPTS, "playlistend": 500}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return to_entries(info, "video")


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
        for playlist in record["playlists"]:
            try:
                videos = fetch_playlist(playlist["id"])
                playlist["video_count"] = len(videos)
                playlist["video_titles"] = [v["title"] for v in videos[:30]]
                print(f"  playlist {playlist['title'][:40]}: {len(videos)} videos")
            except Exception as exc:
                playlist["video_count"] = None
                record["errors"].append(f"playlist {playlist['id']}: {exc}")
        result["channels"].append(record)

    out = Path("data/channels.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
