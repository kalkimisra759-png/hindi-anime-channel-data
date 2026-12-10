# Hindi Dubbed Anime Atlas + Tracker

Free self-hosted report (GitHub Pages) and Excel tracker for anime/shows
available with **Hindi dubbed audio** on YouTube.

- Live site: https://kalkimisra759-png.github.io/hindi-anime-channel-data/
- Excel tracker: `output/Hindi_Dubbed_Anime_Tracker.xlsx` (also downloadable from the site)
- Channels: Muse India, Muse Hindi Dub, Ani-One India, Anime Times India

## Data (current — user-provided raw dump)

`data/raw_hindi_dump.json` is the full dump of 2,135 Hindi-dubbed videos
(1,456 Muse India · 395 Muse Hindi Dub · 258 Ani-One India · 26 Anime Times India).

`scripts/build_tracker.py` groups those videos by show and writes:

- `data/shows.json` — site data (42 shows, 1,699 unique Hindi episodes,
  2,063 episode videos, 35 Complete Series/Arc videos, 9 OVA/OAD/movie extras)
- `output/Hindi_Dubbed_Anime_Tracker.xlsx` — sheets: Anime Tracker (show,
  Hindi Dubbed = Yes, unique episode count, seasons found/complete, upcoming
  announcements = No, source channels/URLs), Episode Links (per-video
  `watch?v=` links), Compilations & Extras, Excluded Promo-Clutter, Sources, README.

Rules: promos removed (PV/teaser/announcement, marathons, highlights, shorts,
BTS/sneak-peek/voice clips — 28 videos, listed in the Excel). Complete Series
videos are never counted as episodes; they mark a season complete. The same
episode uploaded on two channels keeps both links but counts once.

Rebuild any time with:

```bash
python3 scripts/build_tracker.py
```

## Legacy pipeline

`fetch_channels.py` + `.github/workflows/fetch.yml` (daily GitHub Actions,
yt-dlp) still refresh `data/channels.json`. The site no longer reads that
file — it reads `data/shows.json`. Website files: `index.html`, `styles.css`, `app.js`.
