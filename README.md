# TrendScope — YouTube Trend Analytics

TrendScope tracks recent YouTube growth, trending videos, Shorts, music, hashtags,
Google searches, and category activity. It also generates a daily, trend-aware
Shayari and optional suggestions based on a channel's **public** YouTube data.

## Dashboard

The generated site has three modern navigation tabs:

| Tab | What it shows |
|---|---|
| Analytics | Trending videos, growth, music, hashtags, Google searches, and categories |
| Shayari | Several original Hinglish Shayari per day, plus a Generate button that learns your taste |
| Personal Analytics | Public channel video performance and suggestions for titles, descriptions, tags, and improvements |

TrendScope does not upload videos, access YouTube Studio, or request OAuth. Public
channel suggestions use views, likes, comments, titles, descriptions, and tags;
they cannot measure retention or impressions, and do not guarantee virality.

## Local setup

1. Enable YouTube Data API v3 in Google Cloud and create an API key.
2. Install project dependencies with `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`; set `YOUTUBE_API_KEY` and, for Shayari,
   `GEMINI_API_KEY`.
4. Run `python main.py`.

PowerShell:

```powershell
Copy-Item .env.example .env
python main.py
```

Useful options:

```powershell
python main.py --region IN,US
python main.py --hours 12 --top 30
python main.py --lang any
python main.py --shayari-topic "dosti aur nayi shuruaat" --shayari-feedback "simple words, hopeful ending"
```

Generated files go to `output/`: `report_IN.html`, `shayari_IN.html`,
`personal_analytics_IN.html`, JSON/CSV data, and historical reports.

Every video row has a **📄 Details** button that opens the video's title,
description, tags, hashtags, category, language and stats (with copy buttons).

**Demo data:** if `YOUTUBE_API_KEY` is not set, the Analytics tab shows clearly
labelled fake sample videos (banner: "DEMO DATA") so the layout can be checked
offline. Demo data is never saved into growth history. Set `DEMO_DATA=0` to
turn it off.

## Shayari preferences

The default profile is Hinglish, four lines, with romantic, motivational,
friendship, and mixed themes. Adjust these `.env` values to personalize it:

```ini
SHAYARI_THEMES=romantic,motivational,dosti,mixed
SHAYARI_LANGUAGE=Hinglish
SHAYARI_LINES=4
SHAYARI_COUNT=4
SHAYARI_STYLE_NOTES=simple words, emotional, easy to speak aloud
```

Trend signals, the style preferences, and the channel's strongest public videos
are used as prompt context. This is prompt-based personalization, not model
fine-tuning. `SHAYARI_COUNT` (1-8) sets how many Shayari the daily run makes.

The Shayari page also has a **Generate** button. Save your Gemini API key once in
the page's key box: it stays only in that browser's localStorage and requests go
straight to Google. Every Generate sends your saved taste (notes plus the Shayari
you marked 👍/👎), so results follow your preferences over time. Taste is stored per
browser; use **Copy for GitHub** and paste it into `SHAYARI_STYLE_NOTES` so the
daily run follows it too.

## Public Personal Analytics

Set `YOUTUBE_CHANNEL` to a channel URL, `@handle`, or channel ID. The tool reads
public channel statistics and recent public uploads using `YOUTUBE_API_KEY`.
There is no OAuth sign-in, Studio access, upload scope, or private metrics. If
the channel identifier is blank, the Personal Analytics tab displays setup
instructions.

## Scheduled GitHub Pages report

`.github/workflows/trend-report.yml` runs twice daily (08:00 and 18:00 India
time) and publishes the dashboard to:

**https://niksnimje.github.io/autoMation/**

In the repository's **Settings → Secrets and variables → Actions**:

- Add secret `YOUTUBE_API_KEY`.
- Add secret `GEMINI_API_KEY` for daily Shayari.
- Optionally set variable `YOUTUBE_CHANNEL` to your public channel handle/ID.
- Optionally set `SHAYARI_THEMES`, `SHAYARI_LANGUAGE`, `SHAYARI_LINES`, and
  `SHAYARI_STYLE_NOTES`.

Set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**,
then run **Actions → Trend Report → Run workflow** once. Scheduled runs use the
GitHub-hosted runner; they do not depend on your PC being on. Manual runs also
accept an optional Shayari topic and feedback.

The repository is public, so the generated pages are public too. Only public
channel data and the generated Shayari are included; do not put secrets or
private notes in the style variables.

## Trend data and quota

YouTube Data API `search.list` costs 100 units per page. With one region and
`SEARCH_PAGES=2`, a normal trend run is approximately 830 units; two scheduled
runs use approximately 1,700 units/day. Public channel analytics adds only a
small number of list/detail requests. YouTube's standard daily quota is
typically 10,000 units.

YouTube's public API does not expose which Shorts audio was used or private
retention/impressions. Audio trend signals combine music charts and video
titles. Search results and growth estimates are approximate.

## Project files

```text
main.py
trendscope/youtube.py             YouTube Data API public-data client
trendscope/collect.py             trend collection and ranking
trendscope/report.py              Analytics HTML/CSV/JSON output
trendscope/shayari.py             daily Shayari generation and page
trendscope/personal_analytics.py  public channel performance suggestions
trendscope/store.py               SQLite snapshots for growth history
```
