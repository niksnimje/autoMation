"""Trend-aware, channel-personalized Shayari.

Do tarah se banti hai:
1. Daily auto (GitHub Actions / main.py): har din kuch Shayari, alag-alag themes par.
2. Browser mein "Generate" button: user ki apni Gemini key (sirf uske browser mein
   save hoti hai) + uski saved pasand (notes, 👍/👎) ke saath turant nayi Shayari.
"""
import json
from datetime import datetime
from html import escape
import re

import requests

from .config import IST
from .navigation import TABS_CSS, THEME_CSS, app_tabs

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_THEMES = ("romantic", "motivational", "dosti", "mixed")
DEFAULT_LANGUAGE = "Hinglish"
DEFAULT_LINES = 4
DEFAULT_COUNT = 4          # daily auto run mein kitni Shayari
MAX_COUNT = 8

TOPIC_DEFAULT = "Choose relevant topics from today's trend signals."
FEEDBACK_DEFAULT = "None"
TASTE_DEFAULT = "No saved taste yet."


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
                 topic="", feedback="", count=1, taste=""):
    trends = "\n".join(f"- {item}" for item in _trend_context(report))
    channel_style = []
    for video in (channel_videos or [])[:5]:
        if video.get("title"):
            channel_style.append(
                f"- {video['title']} (public views/day: {video.get('views_per_day', 0)})")
    channel_context = "\n".join(channel_style) or "No channel video samples were configured."
    themes_text = ", ".join(themes) if themes else "mixed"
    return f"""Create {count} different original Shayari in {language}.
Each Shayari must have exactly {line_count} lines.
Channel preference themes: {themes_text}. Spread the Shayari across different themes/angles.
Style notes from the creator: {style_notes or "No extra style notes yet."}
Creator's saved taste (learned from their notes, likes and dislikes; follow it closely):
{taste or TASTE_DEFAULT}
Public videos that performed well on this channel (use only as broad tone/topic context;
never copy their wording):
{channel_context}
Today's trend signals (use relevant signals naturally; do not force unrelated trends):
{trends}
Requested topic: {topic or TOPIC_DEFAULT}
Creator feedback/change request for this batch: {feedback or FEEDBACK_DEFAULT}
Requirements: exactly {line_count} concise, original poetic lines per Shayari; natural
{language}, emotional and easy to speak aloud; no copied lyrics or existing poetry; avoid
unsupported claims; every Shayari in the batch must feel different.
Return only valid JSON of the form {{"shayaris": [...]}} with {count} items. Each item has
keys "title", "theme", "lines" (array of exactly {line_count} strings), "trend_connection"
(one short sentence), "caption", and "hashtags" (array of 3-6 strings without #)."""


def browser_prompt_template(report, **options):
    """Prompt with placeholders that the page's Generate button fills in."""
    return build_prompt(report, **options, topic="__TOPIC__", feedback="__FEEDBACK__",
                        count="__COUNT__", taste="__TASTE__")


def _parse_item(data, line_count):
    lines = data.get("lines") if isinstance(data, dict) else None
    if not isinstance(lines, list):
        raise ShayariError("Gemini response is missing the Shayari lines array.")
    lines = [str(line).strip() for line in lines if str(line).strip()]
    if len(lines) != line_count:
        raise ShayariError(
            f"Gemini returned {len(lines)} non-empty lines; exactly {line_count} were requested.")
    hashtags = data.get("hashtags", [])
    return {
        "title": str(data.get("title", "Aaj ki Shayari")).strip(),
        "theme": str(data.get("theme", "mixed")).strip(),
        "lines": lines,
        "trend_connection": str(data.get("trend_connection", "")).strip(),
        "caption": str(data.get("caption", "")).strip(),
        "hashtags": [str(tag).strip().lstrip("#") for tag in hashtags
                     if str(tag).strip()][:6] if isinstance(hashtags, list) else [],
    }


def _parse_response(payload, line_count):
    """Gemini ka jawab -> Shayari ki list. Galat items chhod deta hai."""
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
    if isinstance(data, dict) and isinstance(data.get("shayaris"), list):
        raw = data["shayaris"]
    elif isinstance(data, list):
        raw = data
    else:
        raw = [data]
    items, errors = [], []
    for entry in raw:
        try:
            items.append(_parse_item(entry, line_count))
        except ShayariError as error:
            errors.append(error)
    if not items:
        raise errors[0] if errors else ShayariError("Gemini returned no Shayari.")
    return items


def generate(report, api_key, model=DEFAULT_MODEL, themes=DEFAULT_THEMES,
             language=DEFAULT_LANGUAGE, line_count=DEFAULT_LINES, style_notes="",
             channel_videos=None, topic="", feedback="", count=DEFAULT_COUNT, taste=""):
    if not api_key:
        raise ShayariError("GEMINI_API_KEY is missing.")
    if not isinstance(line_count, int) or not 1 <= line_count <= 8:
        raise ShayariError("SHAYARI_LINES must be between 1 and 8.")
    if not isinstance(count, int) or not 1 <= count <= MAX_COUNT:
        raise ShayariError(f"SHAYARI_COUNT must be between 1 and {MAX_COUNT}.")
    prompt = build_prompt(report, themes, language, line_count, style_notes,
                          channel_videos, topic, feedback, count, taste)
    try:
        response = requests.post(
            API.format(model=model),
            headers={"x-goog-api-key": api_key},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json"}},
            timeout=90)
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
    return _parse_response(payload, line_count)[:count]


def daily(report, cache_path, api_key, today, **options):
    """Din mein ek baar banao; topic/feedback diya ho to dobara banao."""
    topic, feedback = options.get("topic", ""), options.get("feedback", "")
    if not topic and not feedback and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ShayariError(f"Could not read Shayari cache {cache_path}: {error}") from error
        if cached.get("date") == today and cached.get("items"):
            return cached, ""
    if not api_key:
        return None, "Set GEMINI_API_KEY to generate the daily Shayari."
    result = {"date": today, "generated_at": datetime.now(IST).isoformat(),
              "items": generate(report, api_key, **options)}
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, ""


def _poem_html(item, index):
    lines = "".join(f"<p>{escape(line)}</p>" for line in item.get("lines", []))
    tags = " ".join(f"#{escape(tag)}" for tag in item.get("hashtags", []))
    caption = f'<p>{escape(item.get("caption", ""))} {tags}</p>' \
        if item.get("caption") or tags else ""
    trend = f'<p class="muted">{escape(item.get("trend_connection", ""))}</p>' \
        if item.get("trend_connection") else ""
    return (f'<article class="panel poem" data-daily="{index}">'
            f'<span class="badge">{escape(item.get("theme", "") or "shayari")}</span>'
            f'<h2>{escape(item.get("title", "Aaj ki Shayari"))}</h2>'
            f'<div class="lines">{lines}</div>{trend}{caption}</article>')


PAGE_CSS = """
.poems{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr));gap:16px;margin:0 0 16px}
.poems .panel{margin:0}
.poem{padding:20px;border-left:4px solid var(--accent);display:flex;flex-direction:column}
.poem .badge{align-self:flex-start}.poem h2{font-size:17px;margin:10px 0 0}
.lines{font-size:clamp(17px,2vw,20px);font-weight:600;line-height:1.65;margin:14px 0}.lines p{margin:0}
.poem .actions{margin-top:auto;padding-top:6px}
.poem .btn{margin:8px 6px 0 0;padding:5px 10px;font-size:12px}
.section-title{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;
margin:24px 0 10px}.section-title h2{font-size:18px;margin:0}
.row{display:flex;gap:12px;flex-wrap:wrap;align-items:end}.row>div{flex:1 1 220px}
.form select{padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--bg);
color:var(--text);font:inherit}
.check{display:flex!important;gap:6px;align-items:center;font-weight:400!important;color:var(--text)!important}
.check input{width:auto!important;display:inline!important}
.status.bad{color:var(--bad)}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.chip{display:inline-flex;align-items:center;gap:6px;background:var(--surface-2);border:1px solid var(--border);
border-radius:999px;padding:4px 6px 4px 12px;font-size:13px}
.chip button{border:0;background:transparent;color:var(--muted);cursor:pointer;font-size:15px;line-height:1}
details.key{margin-top:16px;border-top:1px solid var(--border);padding-top:12px}
details.key summary{cursor:pointer;font-weight:600}
button[disabled]{opacity:.6;cursor:wait}
"""

# Plain string (f-string nahi), isliye JS ke braces safe hain. Model ka text hamesha
# textContent se lagta hai, innerHTML se nahi.
PAGE_JS = r"""
(()=>{
const cfg=JSON.parse(document.getElementById('shayari-config').textContent);
const $=id=>document.getElementById(id);
const KEY='shayari_gemini_key',TASTE='shayari_taste',MINE='shayari_mine';
const load=(k,d)=>{try{const v=JSON.parse(localStorage.getItem(k));return v==null?d:v}catch(e){return d}};
const save=(k,v)=>localStorage.setItem(k,JSON.stringify(v));
let taste=load(TASTE,{});for(const k of ['notes','liked','disliked'])if(!Array.isArray(taste[k]))taste[k]=[];
let mine=load(MINE,[]);if(!Array.isArray(mine))mine=[];
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e};
const btn=(cls,text,fn)=>{const b=el('button',cls,text);b.type='button';b.onclick=fn;return b};
const sig=s=>(s.lines||[]).join(' / ');
const tagsOf=s=>(s.hashtags||[]).map(t=>'#'+t).join(' ');

function remember(kind,s){
  const other=kind==='liked'?'disliked':'liked',x=sig(s);
  taste[kind]=[x,...taste[kind].filter(v=>v!==x)].slice(0,6);
  taste[other]=taste[other].filter(v=>v!==x);
  save(TASTE,taste);renderTaste();
}
function actions(s){
  const bar=el('div','actions'),st=el('div','status');
  bar.append(
    btn('btn ghost','👍 Pasand aayi',()=>{remember('liked',s);st.className='status';st.textContent='Yaad rakh liya: aisi Shayari aur milegi.'}),
    btn('btn ghost','👎 Pasand nahi',()=>{remember('disliked',s);st.className='status';st.textContent='Noted: aisi kam milegi. Wajah "Meri pasand" mein likh sakte ho.'}),
    btn('btn ghost','📋 Copy',async()=>{
      const text=(s.lines||[]).join('\n')+(s.caption?'\n\n'+s.caption:'')+(tagsOf(s)?' '+tagsOf(s):'');
      try{await navigator.clipboard.writeText(text);st.textContent='Copied.'}catch(e){st.textContent='Copy nahi hua.'}}),
    st);
  return bar;
}
function card(s){
  const a=el('article','panel poem');
  a.append(el('span','badge',s.theme||'shayari'),el('h2',null,s.title||'Shayari'));
  const box=el('div','lines');(s.lines||[]).forEach(l=>box.append(el('p',null,l)));a.append(box);
  if(s.trend_connection)a.append(el('p','muted',s.trend_connection));
  const extra=[s.caption,tagsOf(s)].filter(Boolean).join(' ');if(extra)a.append(el('p',null,extra));
  a.append(actions(s));return a;
}
document.querySelectorAll('[data-daily]').forEach(a=>{const s=cfg.daily[+a.dataset.daily];if(s)a.append(actions(s))});

function renderMine(){
  const list=$('mine-list');list.textContent='';mine.forEach(s=>list.append(card(s)));
  $('mine-section').hidden=!mine.length;
}
function tasteText(){
  const out=[];
  taste.notes.forEach(n=>out.push('- '+n));
  if(taste.liked.length){out.push('Shayari the creator LIKED (match this feel, never copy the words):');taste.liked.forEach(x=>out.push('- '+x))}
  if(taste.disliked.length){out.push('Shayari the creator DISLIKED (avoid this feel):');taste.disliked.forEach(x=>out.push('- '+x))}
  return out.join('\n');
}
function addNote(n){n=n.trim();if(!n)return;taste.notes=[...taste.notes.filter(v=>v!==n),n].slice(-15);save(TASTE,taste);renderTaste()}
function renderTaste(){
  const box=$('notes');box.textContent='';
  taste.notes.forEach((n,i)=>{const c=el('span','chip',n);c.append(btn('','×',()=>{taste.notes.splice(i,1);save(TASTE,taste);renderTaste()}));box.append(c)});
  if(!taste.notes.length)box.append(el('span','muted','Abhi koi note nahi. Neeche likh ke add karo.'));
  $('taste-count').textContent='👍 '+taste.liked.length+' pasand · 👎 '+taste.disliked.length+' nahi pasand';
}
$('note-add').onclick=()=>{addNote($('note').value);$('note').value=''};
$('note').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('note-add').click()}});
$('taste-reset').onclick=()=>{if(confirm('Saari saved pasand mita dein?')){taste={notes:[],liked:[],disliked:[]};save(TASTE,taste);renderTaste()}};
$('taste-copy').onclick=async()=>{
  const st=$('taste-status');
  try{await navigator.clipboard.writeText(tasteText()||'');st.textContent='Copied. GitHub Variables mein SHAYARI_STYLE_NOTES ki value mein paste karo.'}
  catch(e){st.textContent='Copy nahi hua.'}
};
$('mine-clear').onclick=()=>{if(confirm('Browser mein bani saari Shayari hata dein?')){mine=[];save(MINE,mine);renderMine()}};

function renderKey(){
  const k=localStorage.getItem(KEY)||'';
  $('key-state').textContent=k?'✓ Key saved (…'+k.slice(-4)+')':'Key abhi save nahi hai.';
}
$('key-save').onclick=()=>{const k=$('key').value.trim();if(k){localStorage.setItem(KEY,k);$('key').value=''}renderKey()};
$('key-remove').onclick=()=>{localStorage.removeItem(KEY);renderKey()};

$('gen').onclick=async()=>{
  const key=localStorage.getItem(KEY)||'',st=$('gen-status'),b=$('gen');
  st.className='status';
  if(!key){st.className='status bad';st.textContent='Pehle neeche "Gemini API key" mein apni key save karo.';$('key-box').open=true;return}
  const topic=$('topic').value.trim(),fb=$('feedback').value.trim(),n=+$('count').value||3;
  if(fb&&$('keep').checked)addNote(fb);
  const fill=(t,k,v)=>t.split(k).join(v);
  let prompt=cfg.prompt;
  prompt=fill(prompt,'__COUNT__',String(n));
  prompt=fill(prompt,'__TOPIC__',topic||cfg.defaults.topic);
  prompt=fill(prompt,'__FEEDBACK__',fb||cfg.defaults.feedback);
  prompt=fill(prompt,'__TASTE__',tasteText()||cfg.defaults.taste);
  b.disabled=true;st.textContent='Shayari ban rahi hai…';
  try{
    const r=await fetch('https://generativelanguage.googleapis.com/v1beta/models/'+encodeURIComponent(cfg.model)+':generateContent',
      {method:'POST',headers:{'Content-Type':'application/json','x-goog-api-key':key},
       body:JSON.stringify({contents:[{parts:[{text:prompt}]}],generationConfig:{responseMimeType:'application/json'}})});
    const p=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error((p.error&&p.error.message)||('HTTP '+r.status));
    let t=(((p.candidates||[])[0]||{}).content||{}).parts;t=((t||[])[0]||{}).text||'';
    t=t.trim().replace(/^```(?:json)?\s*|\s*```$/gi,'');
    const d=JSON.parse(t);
    let list=Array.isArray(d)?d:(Array.isArray(d.shayaris)?d.shayaris:[d]);
    list=list.filter(s=>s&&Array.isArray(s.lines)&&s.lines.length).map(s=>({
      title:String(s.title||'Shayari'),theme:String(s.theme||'shayari'),
      lines:s.lines.map(String).filter(l=>l.trim()),trend_connection:String(s.trend_connection||''),
      caption:String(s.caption||''),hashtags:Array.isArray(s.hashtags)?s.hashtags.map(h=>String(h).replace(/^#/,'')).slice(0,6):[]}));
    if(!list.length)throw new Error('Gemini se Shayari nahi aayi, dobara try karo.');
    mine=[...list,...mine].slice(0,30);save(MINE,mine);renderMine();
    st.textContent=list.length+' nayi Shayari ban gayi ✓';
    $('mine-section').scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){st.className='status bad';st.textContent='⚠ '+(e.message||e)}
  finally{b.disabled=false}
};
renderTaste();renderMine();renderKey();
})();
"""


def write_html(data, path, report_link, personal_link, shayari_link,
               message="", action_url="", profile=None, browser=None):
    """browser = {"model": ..., "prompt": browser_prompt_template(...)} -> Generate button."""
    tabs = app_tabs("shayari", report_link, shayari_link, personal_link)
    profile = profile or {
        "themes": DEFAULT_THEMES,
        "language": DEFAULT_LANGUAGE,
        "line_count": DEFAULT_LINES,
    }
    themes_label = ", ".join(escape(str(theme)) for theme in profile["themes"])
    items = (data or {}).get("items") or ([data] if data and data.get("lines") else [])
    notice = f'<div class="notice">⚠ {escape(message)}</div>' if message else ""

    daily_html = ""
    if items:
        when = escape(str((data or {}).get("date", "")))
        daily_html = (f'<div class="section-title"><h2>📅 Aaj ki auto Shayari</h2>'
                      f'<span class="muted">{when} · roz GitHub Actions se banti hai</span></div>'
                      f'<div class="poems">{"".join(_poem_html(s, i) for i, s in enumerate(items))}</div>')

    generator = taste_html = script = ""
    if browser:
        generator = """<section class="panel form"><h2>✨ Nayi Shayari banao</h2>
<p class="muted">Generate dabao, Shayari turant isi page par ban jayegi. Aapki saved pasand (neeche
"Meri pasand") har baar saath jaati hai, isliye jitna 👍/👎 karoge utna aapka taste samjhega.</p>
<div class="row"><div><label for="topic">Topic (optional)</label>
<input id="topic" maxlength="160" placeholder="Jaise: dosti aur nayi shuruaat"></div>
<div style="flex:0 0 auto"><label for="count">Kitni Shayari</label>
<select id="count"><option>1</option><option selected>3</option><option>5</option></select></div></div>
<label for="feedback">Is baar kya chahiye / kya badalna hai?</label>
<textarea id="feedback" maxlength="1000" placeholder="Jaise: aur simple Hinglish, kam rhyming, zyada hopeful ending, 2 line mein punch"></textarea>
<label class="check"><input type="checkbox" id="keep" checked> Ye baat "Meri pasand" mein save karo (agli baar bhi yaad rahe)</label>
<button id="gen" type="button" class="btn">✨ Generate</button>
<div id="gen-status" class="status" aria-live="polite"></div>
<details class="key" id="key-box"><summary>🔑 Gemini API key</summary>
<p class="muted">Key sirf <b>aapke is browser</b> mein save hoti hai (localStorage). Website, GitHub
ya kisi aur ke paas nahi jaati; seedha Google ko request jaati hai. Doosre phone/laptop par ek baar
phir se daalni padegi. Public/shared computer par save mat karna.</p>
<input id="key" type="password" autocomplete="off" placeholder="AIza…">
<button id="key-save" type="button" class="btn">Save key</button>
<button id="key-remove" type="button" class="btn ghost">Remove key</button>
<div id="key-state" class="status"></div></details></section>
<section id="mine-section" hidden><div class="section-title"><h2>🆕 Meri banayi Shayari</h2>
<button id="mine-clear" type="button" class="btn ghost">Sab hatao</button></div>
<div class="poems" id="mine-list"></div></section>"""
        github_note = (f' Daily auto run ka manual trigger: <a href="{escape(action_url, quote=True)}" '
                       f'target="_blank" rel="noopener">GitHub Actions</a>.' if action_url else "")
        taste_html = f"""<section class="panel form"><h2>❤️ Meri pasand</h2>
<p class="muted">Ye notes aur aapke 👍/👎 har Generate par Gemini ko bheje jaate hain.
<span id="taste-count"></span></p>
<div class="chips" id="notes"></div>
<div class="row"><div><label for="note">Naya note</label>
<input id="note" maxlength="300" placeholder="Jaise: mujhe 2nd line mein twist pasand hai, Urdu shabd kam"></div>
<div style="flex:0 0 auto"><button id="note-add" type="button" class="btn">+ Add</button></div></div>
<button id="taste-copy" type="button" class="btn ghost">📋 Copy for GitHub (daily auto Shayari)</button>
<button id="taste-reset" type="button" class="btn ghost">Reset</button>
<div id="taste-status" class="status" aria-live="polite"></div>
<p class="muted">Daily auto Shayari GitHub par banti hai, use bhi aapka taste chahiye to "Copy for GitHub"
karke repo ke Variables mein <code>SHAYARI_STYLE_NOTES</code> mein paste kar do.{github_note}</p></section>"""
        config = {"model": browser.get("model") or DEFAULT_MODEL,
                  "prompt": browser["prompt"], "daily": items,
                  "defaults": {"topic": TOPIC_DEFAULT, "feedback": FEEDBACK_DEFAULT,
                               "taste": TASTE_DEFAULT}}
        config_json = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
        script = (f'<script type="application/json" id="shayari-config">{config_json}</script>'
                  f'<script>{PAGE_JS}</script>')

    html = f"""<!doctype html><html lang="hi-Latn"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Daily Shayari</title>
<style>{THEME_CSS}{TABS_CSS}{PAGE_CSS}</style></head><body><div class="wrap">
<h1>✍️ Aaj ki Shayari</h1>{tabs}
<p class="sub"><span class="badge">DAILY CREATOR MODE</span> Trend-aware, original, {profile["line_count"]}-line {escape(str(profile["language"]))} · themes: {themes_label}.</p>
{notice}{generator}{daily_html}{taste_html}</div>
{script}</body></html>"""
    path.write_text(html, encoding="utf-8")
