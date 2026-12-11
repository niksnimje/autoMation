"""TrendScope — last 24h mein kya trend kar raha hai (Shorts, long videos, audio).

Examples:
  python main.py                      # India, last 24h, report browser mein khulega
  python main.py --region IN,US       # do countries
  python main.py --hours 12 --top 30
  python main.py --no-open --search-pages 1   # kam quota (cron / GitHub Actions)
"""
import argparse
import shutil
import sys
import webbrowser
from datetime import datetime

from trendscope import collect, personal_analytics, report, shayari
from trendscope.config import DATA_DIR, IST, OUTPUT_DIR, Settings, env, load_dotenv
from trendscope.navigation import app_tabs
from trendscope.shayari import ShayariError
from trendscope.store import Store, utcnow
from trendscope.youtube import YouTube, YouTubeError


def main():
    load_dotenv()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--region", default=env("REGION", "IN"), help="Country code(s), comma separated. Default IN")
    p.add_argument("--hours", type=int, default=int(env("HOURS", "24")), help="Window in hours. Default 24")
    p.add_argument("--lang", default=env("LANGUAGE", "auto"),
                   help="Search language (hi, en, ...). auto = region ke hisaab se, any = koi filter nahi")
    p.add_argument("--search-pages", type=int, default=int(env("SEARCH_PAGES", "2")),
                   help="Pages per search (50 videos/page, 100 quota units/page). Default 2")
    p.add_argument("--top", type=int, default=50, help="Rows per table. Default 50")
    p.add_argument("--no-open", action="store_true", help="Report browser mein mat kholo")
    p.add_argument("--shayari-topic", default=env("SHAYARI_TOPIC"),
                   help="Optional topic for a manual Shayari regeneration")
    p.add_argument("--shayari-feedback", default=env("SHAYARI_FEEDBACK"),
                   help="Optional style feedback for a manual Shayari regeneration")
    a = p.parse_args()

    cfg = Settings(api_key=env("YOUTUBE_API_KEY"), hours=a.hours, language=a.lang,
                   search_pages=max(1, a.search_pages), top=a.top,
                   regions=[r.strip().upper() for r in a.region.split(",") if r.strip()])
    OUTPUT_DIR.mkdir(exist_ok=True)
    store = Store(DATA_DIR / "snapshots.db")
    now = utcnow()
    stamp = now.strftime("%Y%m%d_%H%M")

    history = OUTPUT_DIR / "history"
    history.mkdir(exist_ok=True)

    def links(prefix, current, region):
        regions = " ".join(
            f'<a href="{prefix}report_{x}.html">🌍 {x}</a>' for x in cfg.regions
            if x != region) \
            if len(cfg.regions) > 1 else ""
        tabs = app_tabs(
            current, f"{prefix}report_{region}.html",
            f"{prefix}shayari_{region}.html",
            f"{prefix}personal_analytics_{region}.html")
        quick = f'{regions} <a href="{prefix}history/index.html">📅 Purani reports</a> ' \
                f'<a href="{prefix}videos_{region}.csv">⬇ CSV</a>'
        return f'<div class="page-navigation">{tabs}<div class="quick-links">{quick}</div></div>'

    pages = []
    for region in cfg.regions:
        r = collect.analyse(cfg, region, store, now)
        report.console(r)
        html = OUTPUT_DIR / f"report_{region}.html"
        report.write_html(r, html, cfg.top, links("", "analytics", region))
        report.write_json(r, OUTPUT_DIR / f"report_{region}.json")
        report.write_csv(r, OUTPUT_DIR / f"videos_{region}.csv")
        # dated copy so you can look back at older days (links point one folder up)
        report.write_html(r, history / f"report_{region}_{stamp}.html", cfg.top,
                          links("../", "analytics", region))
        channel_identifier = env("YOUTUBE_CHANNEL")
        personal_data = personal_analytics.unavailable(channel_identifier)
        if not channel_identifier:
            personal_data["message"] = (
                "Public channel stats ke liye YOUTUBE_CHANNEL mein apna channel URL, "
                "@handle, ya channel ID set karein. OAuth/upload permission ki zarurat nahi.")
        elif not cfg.api_key:
            personal_data["message"] = "YOUTUBE_API_KEY set karein; channel data public API se aayega."
        else:
            try:
                personal_data = personal_analytics.analyse(
                    YouTube(cfg.api_key), channel_identifier, r)
            except YouTubeError as error:
                personal_data["message"] = f"Personal Analytics load nahi hua: {error}"
                print(f"  ! Personal Analytics: {error}")
        personal_page = OUTPUT_DIR / f"personal_analytics_{region}.html"
        personal_analytics.write_html(
            personal_data, personal_page, f"report_{region}.html",
            f"shayari_{region}.html", personal_page.name)

        themes = [item.strip() for item in env(
            "SHAYARI_THEMES", ",".join(shayari.DEFAULT_THEMES)).split(",") if item.strip()]
        try:
            shayari_lines = int(env("SHAYARI_LINES", str(shayari.DEFAULT_LINES)))
        except ValueError:
            shayari_lines = 0
        try:
            shayari_count = int(env("SHAYARI_COUNT", str(shayari.DEFAULT_COUNT)))
        except ValueError:
            shayari_count = 0
        gemini_model = env("GEMINI_MODEL", shayari.DEFAULT_MODEL)
        prompt_options = dict(
            themes=themes,
            language=env("SHAYARI_LANGUAGE", shayari.DEFAULT_LANGUAGE),
            line_count=shayari_lines if 1 <= shayari_lines <= 8 else shayari.DEFAULT_LINES,
            style_notes=env("SHAYARI_STYLE_NOTES"),
            channel_videos=personal_data.get("top_videos", []))
        try:
            if not 1 <= shayari_lines <= 8:
                raise ShayariError("SHAYARI_LINES must be a whole number between 1 and 8.")
            if not 1 <= shayari_count <= shayari.MAX_COUNT:
                raise ShayariError(
                    f"SHAYARI_COUNT must be a whole number between 1 and {shayari.MAX_COUNT}.")
            shayari_data, shayari_message = shayari.daily(
                r, DATA_DIR / f"shayari_{region}.json", env("GEMINI_API_KEY"),
                datetime.now(IST).date().isoformat(),
                model=gemini_model, count=shayari_count, **prompt_options,
                topic=a.shayari_topic, feedback=a.shayari_feedback)
        except ShayariError as error:
            shayari_data, shayari_message = None, str(error)
            print(f"  ! Shayari generation failed: {error}")
        shayari_page = OUTPUT_DIR / f"shayari_{region}.html"
        shayari.write_html(
            shayari_data, shayari_page, f"report_{region}.html",
            f"personal_analytics_{region}.html", shayari_page.name,
            shayari_message,
            "https://github.com/niksnimje/autoMation/actions/workflows/trend-report.yml",
            {"themes": themes, "language": env("SHAYARI_LANGUAGE", shayari.DEFAULT_LANGUAGE),
             "line_count": prompt_options["line_count"]},
            {"model": gemini_model,
             "prompt": shayari.browser_prompt_template(r, **prompt_options)})
        pages.append(html)
        print(f"\nReport: {html}")
        print(f"Shayari: {shayari_page}")
        print(f"Personal Analytics: {personal_page}")

    report.write_history_index(history)
    if pages:   # website home page = first region's report
        shutil.copy(pages[0], OUTPUT_DIR / "index.html")

    if pages and not a.no_open and sys.stdout.isatty():
        webbrowser.open(pages[0].as_uri())


if __name__ == "__main__":
    main()
