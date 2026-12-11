"""Generate one trend-aware, channel-personalized Shayari per India calendar day."""
import json
from datetime import datetime
from html import escape
from pathlib import Path
import re

import requests

from .config import IST
from .navigation import TABS_CSS, THEME_CSS, app_tabs

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_THEMES = ("romantic", "motivational", "dosti", "mixed")
DEFAULT_LANGUAGE = "Hinglish"
DEFAULT_LINES = 4


class ShayariError(RuntimeError):
    pass


def _trend_context(report):
    signals = []
    for row in report.get("searches", [])[:6]:
        if row.get("query"):
            signals.append(f"Google trend: {row['query']}")
    videos = (report.get("fast_shorts", []) + report.get("fast_long", [])
              + report.get("trending_chart", []))
    for video in videos[:6]:
        if video.get("title"):
            signals.append(f"YouTube trend: {video['title']}")
    for row in report.get("hashtags", [])[:6]:
        if row.get("tag"):
            signals.append(f"Hashtag: {row['tag']}")
    return signals or ["Aaj ke trend report mein clear topic signal available nahi tha."]


def build_prompt(report, themes=DEFAULT_THEMES, language=DEFAULT_LANGUAGE,
                 line_count=DEFAULT_LINES, style_notes="", channel_videos=None,
                 topic="", feedback=""):
    trends = "\n".join(f"- {item}" for item in _trend_context(report))
    channel_style = []
    for video in (channel_videos or [])[:5]:
        if video.get("title"):
            channel_style.append(
                f"- {video['title']} (public views/day: {video.get('views_per_day', 0)})")
    channel_context = "\n".join(channel_style) or "No channel video samples were configured."
    themes_text = ", ".join(themes) if themes else "mixed"
    return f"""Create one original {line_count}-line Shayari in {language}.
Channel preference themes: {themes_text}.
Style notes from the creator: {style_notes or "No extra style notes yet."}
Public videos that performed well on this channel (use only as broad tone/topic context;
never copy their wording):
{channel_context}
Today's trend signals (use one relevant signal naturally; do not force unrelated trends):
{trends}
Requested topic: {topic or "Choose a relevant topic from today's trend signals."}
Creator feedback/change request: {feedback or "None"}
Requirements: exactly {line_count} concise, original poetic lines; natural {language}, emotional
and easy to speak aloud; no copied lyrics or existing poetry; avoid unsupported claims.
Return only valid JSON with keys "title", "theme", "lines" (array of exactly {line_count}
strings), "trend_connection" (one short sentence), "caption", and "hashtags" (array of 3-6
strings without #)."""


def _parse_response(payload, line_count):
    if not isinstance(payload, dict):
        raise ShayariError("Gemini returned an unexpected response shape.")
    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError, TypeError) as error:
        details = payload.get("error")
        message = (details.get("message", "Gemini returned no text.")
                   if isinstance(details, dict) else "Gemini returned no text.")
        raise ShayariError(message) from error
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ShayariError("Gemini response was not valid JSON.") from error
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list):
        raise ShayariError("Gemini response is missing the Shayari lines array.")
    lines = [str(line).strip() for line in lines if str(line).strip()]
    if len(lines) != line_count:
        raise ShayariError(
            f"Gemini returned {len(lines)} non-empty lines; exactly {line_count} were requested.")
    data["lines"] = lines
    data["title"] = str(data.get("title", "Aaj ki Shayari")).strip()
    data["theme"] = str(data.get("theme", "mixed")).strip()
    data["trend_connection"] = str(data.get("trend_connection", "")).strip()
    data["caption"] = str(data.get("caption", "")).strip()
    hashtags = data.get("hashtags", [])
    data["hashtags"] = [str(tag).strip().lstrip("#") for tag in hashtags
                        if str(tag).strip()][:6] if isinstance(hashtags, list) else []
    return data


def generate(report, api_key, model="gemini-3.5-flash-lite", themes=DEFAULT_THEMES,
             language=DEFAULT_LANGUAGE, line_count=DEFAULT_LINES, style_notes="",
             channel_videos=None, topic="", feedback=""):
    if not api_key:
        raise ShayariError("GEMINI_API_KEY is missing.")
    if not isinstance(line_count, int) or not 1 <= line_count <= 8:
        raise ShayariError("SHAYARI_LINES must be between 1 and 8.")
    prompt = build_prompt(report, themes, language, line_count, style_notes,
                          channel_videos, topic, feedback)
    try:
        response = requests.post(
            API.format(model=model),
            headers={"x-goog-api-key": api_key},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json"}},
            timeout=60)
    except requests.RequestException as error:
        raise ShayariError(f"Gemini API request failed: {error}") from error
    if response.status_code != 200:
        try:
            error_response = response.json()
            error_details = error_response.get("error", {}) \
                if isinstance(error_response, dict) else {}
            message = error_details.get("message", response.text[:300])
        except ValueError:
            message = response.text[:300]
        raise ShayariError(f"Gemini API request failed ({response.status_code}): {message}")
    try:
        payload = response.json()
    except ValueError as error:
        raise ShayariError("Gemini API returned invalid JSON.") from error
    return _parse_response(payload, line_count)


def daily(report, cache_path, api_key, today, **options):
    topic, feedback = options.get("topic", ""), options.get("feedback", "")
    if not topic and not feedback and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ShayariError(f"Could not read Shayari cache {cache_path}: {error}") from error
        if cached.get("date") == today:
            return cached, ""
    if not api_key:
        return None, "Set GEMINI_API_KEY to generate the daily Shayari."
    result = generate(report, api_key, **options)
    result.update(date=today, generated_at=datetime.now(IST).isoformat())
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, ""


def write_html(data, path, report_link, personal_link, shayari_link,
               message="", action_url="", profile=None):
    tabs = app_tabs("shayari", report_link, shayari_link, personal_link)
    profile = profile or {
        "themes": DEFAULT_THEMES,
        "language": DEFAULT_LANGUAGE,
        "line_count": DEFAULT_LINES,
    }
    themes_label = ", ".join(escape(str(theme)) for theme in profile["themes"])
    poem = ""
    if data:
        lines = "".join(f"<p>{escape(line)}</p>" for line in data.get("lines", []))
        tags = " ".join(f"#{escape(tag)}" for tag in data.get("hashtags", []))
        poem = (f'<article class="panel poem"><span class="badge">{escape(data.get("theme", ""))}</span>'
                f'<h2>{escape(data.get("title", "Aaj ki Shayari"))}</h2>'
                f'<div class="lines">{lines}</div><p class="muted">'
                f'{escape(data.get("trend_connection", ""))}</p>'
                f'<p>{escape(data.get("caption", ""))} {tags}</p></article>')
    notice = f'<div class="notice">⚠ {escape(message)}</div>' if message else ""
    feedback = f"""<section class="panel form"><h2>Agli Shayari ke liye topic ya feedback</h2>
<p class="muted">Feedback copy karke GitHub Actions ke manual run mein paste karein. API key browser mein nahi jaati.</p>
<label for="topic">Topic (optional)</label><input id="topic" maxlength="160" placeholder="Jaise: dosti aur nayi shuruaat">
<label for="feedback">Kya badalna hai?</label><textarea id="feedback" maxlength="1000"
placeholder="Jaise: aur simple Hinglish, kam rhyming, zyada hopeful ending"></textarea>
<button id="copy-request" type="button" class="btn">Copy request</button>
<a class="btn ghost" href="{escape(action_url, quote=True)}" target="_blank" rel="noopener">Open manual Shayari generation</a>
<p id="copy-status" class="status" aria-live="polite"></p></section>""" if action_url else ""
    html = f"""<!doctype html><html lang="hi-Latn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Daily Shayari</title>
<style>{THEME_CSS}{TABS_CSS}
.poem{{padding:22px;border-left:4px solid var(--accent)}}.poem h2{{font-size:19px;margin:10px 0 0}}
.lines{{font-size:clamp(19px,3.4vw,25px);font-weight:600;line-height:1.7;margin:16px 0}}.lines p{{margin:0}}
</style></head><body><div class="wrap">
<h1>✍️ Aaj ki Shayari</h1>{tabs}
<p class="sub"><span class="badge">DAILY CREATOR MODE</span> Trend-aware, original, {profile["line_count"]}-line {escape(str(profile["language"]))} · themes: {themes_label}.</p>
{notice}{poem}{feedback}</div>
<script>const button=document.getElementById('copy-request');if(button)button.addEventListener('click',async()=>{{
const topic=document.getElementById('topic').value.trim(),feedback=document.getElementById('feedback').value.trim();
const text=[topic?'Topic: '+topic:'',feedback?'Feedback: '+feedback:''].filter(Boolean).join('\\n');
const status=document.getElementById('copy-status');if(!text){{status.textContent='Pehle topic ya feedback likhein.';return}}
try{{await navigator.clipboard.writeText(text);status.textContent='Copied. Manual Action run ke matching fields mein paste karein.'}}
catch{{status.textContent='Copy nahi hua; text manually copy karein.'}}
}});</script></body></html>"""
    path.write_text(html, encoding="utf-8")
