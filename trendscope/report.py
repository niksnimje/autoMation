"""Write the analysis as an HTML dashboard, JSON, CSV and a terminal summary."""
import csv
import json
from datetime import datetime
from html import escape

from .config import IST
from .navigation import TABS_CSS, THEME_CSS

CSV_FIELDS = ["list", "rank", "kind", "title", "channel", "url", "category", "age_h",
              "duration_s", "views", "vph", "recent_vph", "acceleration", "engagement",
              "likes", "comments", "subs", "views_per_sub", "chart_rank", "published"]


def num(n):
    if n is None:
        return "–"
    n = float(n)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(n) >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suf
    return f"{n:.0f}" if n == int(n) else f"{n:.2f}"


def dur(s):
    if not s:
        return "live"
    h, m, sec = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def ist(iso):
    return datetime.fromisoformat(iso).astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")


# ----------------------------------------------------------------- terminal
def console(r, top=10):
    line = "=" * 78
    print(f"\n{line}\n TREND REPORT  {r['region']}  |  last {r['hours']}h  |  {ist(r['generated'])}\n{line}")

    def vids(title, rows, extra=None):
        if not rows:
            return
        print(f"\n{title}")
        for i, v in enumerate(rows[:top], 1):
            rec = f" | abhi {num(v['recent_vph'])}/h" if v["recent_vph"] is not None else ""
            ex = extra(v) if extra else ""
            print(f" {i:>2}. {num(v['vph']):>6}/h  {num(v['views']):>6} views  "
                  f"{v['age_h']:>4}h{rec}{ex}  {v['title'][:60]}  — {v['channel'][:25]}")

    vids("🚀 SABSE TEZ BADHNE WALE SHORTS (views/hour)", r["fast_shorts"])
    vids("🚀 SABSE TEZ BADHNE WALE LONG VIDEOS", r["fast_long"])
    vids("💥 BREAKOUT (chhote channel, bade views)", r["breakout"],
         lambda v: f" | {v['views_per_sub']}x subs")
    vids("🎵 NAYE MUSIC / AUDIO (last 24h)", r["music_new"])
    if r["songs"]:
        print("\n🎧 TOP SONGS (Apple Music chart)")
        for s in r["songs"][:top]:
            yt = f"  [YouTube: {s['yt_videos']} videos]" if s.get("yt_videos") else ""
            print(f" {s['rank']:>2}. {s['song']} — {s['artist']}{yt}")
    if r["hashtags"]:
        print("\n#️⃣  TRENDING HASHTAGS (Shorts):  " +
              "  ".join(f"{h['tag']}({h['videos']})" for h in r["hashtags"][:15]))
    if r["searches"]:
        print("\n🔍 GOOGLE SEARCH TRENDS")
        for t in r["searches"][:top]:
            print(f"  {t['traffic']:>6}  {t['query']}")
    for w in r["warnings"]:
        print(f"\n ! {w}")
    print(f"\nQuota used: {r['stats']['quota_units']} units")


# ----------------------------------------------------------------- csv / json
def write_csv(r, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:   # BOM -> Excel shows Hindi
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for name in ("fast_shorts", "fast_long", "breakout", "trending_chart",
                     "music_chart", "music_new"):
            for i, v in enumerate(r[name], 1):
                w.writerow({**v, "list": name, "rank": i})


def write_json(r, path):
    path.write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


# ----------------------------------------------------------------- html
CSS = THEME_CSS + """
.warn{background:var(--warn-bg);color:var(--warn-text);border-radius:8px;padding:8px 12px;margin-bottom:8px;font-size:13px}
nav{display:flex;gap:6px;flex-wrap:wrap;position:sticky;top:0;background:var(--bg);padding:8px 0;z-index:2}
nav button{border:1px solid var(--border);background:var(--surface);color:var(--text);border-radius:999px;
padding:6px 12px;cursor:pointer;font:inherit}nav button.on{background:var(--accent);border-color:var(--accent);color:#fff}
section{display:none}section.on{display:block}
.head{display:flex;justify-content:space-between;align-items:end;gap:10px;flex-wrap:wrap;margin:12px 0 8px}
.head h2{font-size:17px;margin:0}.head p{margin:2px 0 0;color:var(--muted);font-size:13px}
.head input{padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);color:var(--text);min-width:220px}
.tbl{overflow-x:auto;background:var(--surface);border:1px solid var(--border);border-radius:10px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid var(--border);text-align:right;vertical-align:middle;white-space:nowrap}
th{position:sticky;top:0;background:var(--surface-2);font-size:12px;color:var(--muted);font-weight:600;cursor:pointer;user-select:none}
th.l,td.l{text-align:left;white-space:normal}th[aria-sort=descending]::after{content:" ▼"}th[aria-sort=ascending]::after{content:" ▲"}
tr:hover td{background:var(--surface-2)}
.vid{display:flex;gap:10px;align-items:center;min-width:320px;max-width:520px}
.vid a{color:var(--text);text-decoration:none;font-weight:500}.vid a:hover{color:var(--accent);text-decoration:underline}
.vid small{display:block;color:var(--muted)}
.tag{display:inline-block;font-size:11px;padding:1px 6px;border-radius:4px;border:1px solid var(--border);color:var(--muted);margin-right:4px}
.tag.new{border-color:var(--accent);color:var(--accent)}
.up{color:var(--good)}.down{color:var(--bad)}
.meter{display:flex;align-items:center;gap:8px;justify-content:flex-end}
.meter i{display:block;height:6px;border-radius:3px;background:var(--accent);min-width:2px}
.meter s{display:block;width:80px;height:6px;border-radius:3px;background:var(--accent-soft);text-decoration:none}
.empty{padding:24px;text-align:center;color:var(--muted)}
.note{color:var(--muted);font-size:12px;margin-top:20px}
a{color:var(--accent)}
h3{font-size:15px;margin:18px 0 8px}
.filters{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:end;margin:0 0 10px;
background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:10px 12px}
.filters input{padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);min-width:0;flex:1 1 220px}
.filters label{display:flex;flex-direction:column;gap:3px;font-size:12px;color:var(--muted)}
.filters select{padding:6px 8px;border:1px solid var(--border);border-radius:8px;background:var(--bg);color:var(--text);font:inherit;font-size:13px}
.shown{margin-left:auto;color:var(--muted);font-size:12px;align-self:center}
.det{border:1px solid var(--border);background:var(--surface-2);color:var(--text);border-radius:8px;
padding:6px 10px;cursor:pointer;font:inherit;font-size:13px;white-space:nowrap}.det:hover{border-color:var(--accent);color:var(--accent)}
.demo{background:var(--accent-soft);border:1px solid var(--accent);border-radius:10px;padding:10px 14px;margin-bottom:12px}
.demo code{background:var(--surface-2);padding:1px 5px;border-radius:4px}
dialog#det{border:1px solid var(--border);border-radius:14px;padding:0;background:var(--surface);color:var(--text);
width:min(760px,calc(100vw - 24px));max-height:calc(100vh - 32px)}
dialog#det::backdrop{background:#000a}
.dlg{position:relative;padding:20px;overflow:auto;max-height:calc(100vh - 34px)}
.x{position:absolute;top:10px;right:10px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);
border-radius:999px;width:34px;height:34px;cursor:pointer}
.dhead{display:flex;gap:14px;align-items:flex-start;padding-right:36px}
.dhead img{width:160px;max-height:180px;object-fit:cover;border-radius:8px;flex:none;background:var(--surface-2)}
.dhead h2{font-size:17px;margin:4px 0;overflow-wrap:anywhere}.dmeta{margin:0;color:var(--muted);font-size:13px}
.dstats{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:14px 0}
.dstats div{background:var(--surface-2);border-radius:8px;padding:8px 10px}
.dstats span{display:block;font-size:11px;color:var(--muted)}.dstats b{font-variant-numeric:tabular-nums}
.dsec{margin-top:12px}.dlab{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}
.dlab button{border:0;background:var(--accent-soft);color:var(--accent);border-radius:6px;padding:4px 10px;cursor:pointer;font:inherit;font-size:12px}
.dbox{margin:0;background:var(--surface-2);border-radius:8px;padding:10px 12px;white-space:pre-wrap;overflow-wrap:anywhere;
font:inherit;font-size:13px;max-height:260px;overflow:auto}
.dfoot{display:flex;justify-content:space-between;margin:14px 0 0;font-size:13px}#d-copied{color:var(--good)}
@media (max-width:600px){.dhead{flex-direction:column}.dhead img{width:100%}.dstats{grid-template-columns:repeat(2,1fr)}}
.links{margin:0 0 6px;display:flex;gap:14px;flex-wrap:wrap;font-size:13px}
.cnt{font-size:11px;opacity:.75;margin-left:2px}
.tag.hot{border-color:#e8590c66;color:#e8590c}
.th{position:relative;display:block;flex:none;border-radius:6px;overflow:hidden;background:var(--surface-2)}
.th img{display:block;width:100%;height:100%;object-fit:cover}
.th em{position:absolute;right:4px;bottom:4px;background:#000c;color:#fff;font:600 10px/1 system-ui;padding:3px 4px;border-radius:3px;font-style:normal}
.vid .th{width:112px;height:63px}
.vid a{overflow-wrap:anywhere}
.ob{margin:6px 0 22px}.obh{display:flex;justify-content:space-between;align-items:center;gap:8px}
.obh h3{margin:0}
.link{border:0;background:none;color:var(--accent);cursor:pointer;font:inherit;padding:4px 0;white-space:nowrap}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px;margin-top:10px}
.card{display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--border);border-radius:10px;
overflow:hidden;color:var(--text);text-decoration:none;transition:border-color .15s}
.card:hover{border-color:var(--accent)}
.card .th{border-radius:0;aspect-ratio:16/9}
.cb{padding:10px 12px;display:flex;flex-direction:column;gap:4px}
.cb b{font-size:17px;font-variant-numeric:tabular-nums;color:var(--accent)}
.ct{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:500}
.cb small{color:var(--muted);font-size:12px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.lst{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:6px 0 22px}
.lst ol{margin:8px 0 0;padding-left:22px}.lst li{padding:4px 0}.lst li a{color:var(--text)}
.lst small{color:var(--muted)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.chip{background:var(--surface);border:1px solid var(--border);border-radius:999px;padding:4px 10px}
.chip small{color:var(--muted)}
.setup{background:var(--surface);border:1px solid var(--accent);border-radius:10px;padding:4px 18px 10px;margin-bottom:16px}
.setup code{background:var(--surface-2);padding:1px 5px;border-radius:4px}
.setup li{margin:4px 0}
.top{position:fixed;right:16px;bottom:16px;border:1px solid var(--border);background:var(--surface);color:var(--text);
border-radius:999px;width:40px;height:40px;cursor:pointer;font-size:18px}
@media (max-width:600px){.cards{grid-template-columns:repeat(2,1fr);gap:8px}.cb b{font-size:15px}
.head input{min-width:0;width:100%}h1{font-size:19px}.wrap{padding:16px 12px 60px}}
"""

JS = """
const tabs=[...document.querySelectorAll('nav button')];
function show(id){tabs.forEach(b=>b.classList.toggle('on',b.dataset.t===id));
document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===id));
try{localStorage.setItem('tab',id)}catch(e){}}
tabs.forEach(b=>b.onclick=()=>show(b.dataset.t));
document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{show(b.dataset.go);scrollTo({top:0,behavior:'smooth'})});
const VD=JSON.parse(document.getElementById('vdata').textContent),dlg=document.getElementById('det');
let cur=null;const $=id=>document.getElementById(id);
function chips(el,list){el.replaceChildren();if(!list.length){el.textContent='–';return}
 list.forEach(t=>{const c=document.createElement('span');c.className='chip';c.textContent=t;el.appendChild(c)})}
document.querySelectorAll('.det').forEach(b=>b.onclick=()=>{const d=VD[b.dataset.vid];if(!d)return;cur=d;
 $('d-thumb').src=d.thumb;$('d-meta').textContent=`${d.type} · ${d.category} · ${d.uploaded}`;
 $('d-title').textContent=d.title;$('d-title2').textContent=d.title;$('d-channel').textContent=d.channel;
 $('d-desc').textContent=d.description||'(Description khali hai)';chips($('d-tags'),d.tags);chips($('d-hash'),d.hashtags);
 const st=[['Views',d.views],['Views/hour',d.vph],['Likes',d.likes],['Comments',d.comments],['Engagement',d.engagement],
  ['Length',d.length],['Subscribers',d.subs],['Language',d.language]];
 $('d-stats').replaceChildren(...st.map(([k,v])=>{const e=document.createElement('div');const s=document.createElement('span');
  s.textContent=k;const b=document.createElement('b');b.textContent=v;e.append(s,b);return e}));
 const o=$('d-open');if(d.url&&d.url.startsWith('http')){o.href=d.url;o.hidden=false}else{o.hidden=true}
 $('d-copied').textContent='';dlg.showModal()});
dlg.querySelector('[data-close]').onclick=()=>dlg.close();
dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()});
dlg.querySelectorAll('[data-copy]').forEach(b=>b.onclick=async()=>{if(!cur)return;const k=b.dataset.copy;
 const t=Array.isArray(cur[k])?cur[k].join(k==='tags'?', ':' '):cur[k];
 try{await navigator.clipboard.writeText(t);$('d-copied').textContent='✓ Copied'}catch(e){$('d-copied').textContent='Copy nahi hua — text select karke copy karo'}});
document.querySelector('.top').onclick=()=>scrollTo({top:0,behavior:'smooth'});
let saved=null;try{saved=localStorage.getItem('tab')}catch(e){}
show(saved&&document.getElementById(saved)?saved:tabs[0].dataset.t);
document.querySelectorAll('th').forEach(th=>th.onclick=()=>{
 const t=th.closest('table'),i=[...th.parentNode.children].indexOf(th),body=t.tBodies[0];
 const dir=th.getAttribute('aria-sort')==='descending'?1:-1;
 t.querySelectorAll('th').forEach(h=>h.removeAttribute('aria-sort'));
 th.setAttribute('aria-sort',dir<0?'descending':'ascending');
 const val=r=>{const c=r.children[i];const v=c.dataset.v;return v!==undefined?parseFloat(v):c.textContent.trim().toLowerCase()};
 [...body.rows].sort((a,b)=>{const x=val(a),y=val(b);
  if(typeof x==='number'&&typeof y==='number'){return dir*((isNaN(x)?-1e18:x)-(isNaN(y)?-1e18:y))}
  return dir*String(x).localeCompare(String(y))}).forEach(r=>body.appendChild(r))});
function applyF(sec){const g=k=>{const e=sec.querySelector(`[data-f="${k}"]`);return e?e.value:''};
 const q=g('q').toLowerCase(),age=parseFloat(g('age')),mv=parseFloat(g('views')),kind=g('kind');
 let shown=0,total=0;sec.querySelectorAll('tbody tr').forEach(r=>{total++;
  const d=r.dataset,ok=r.textContent.toLowerCase().includes(q)
   &&(isNaN(age)||d.age===undefined||parseFloat(d.age)<=age)
   &&(isNaN(mv)||d.views===undefined||parseFloat(d.views)>=mv)
   &&(!kind||d.kind===undefined||d.kind===kind);
  r.style.display=ok?'':'none';if(ok)shown++});
 const s=sec.querySelector('.shown');if(s)s.textContent=`${shown} / ${total} dikh rahe hain`}
document.querySelectorAll('section').forEach(sec=>{
 sec.querySelectorAll('[data-f]').forEach(el=>{
  if(el.dataset.f==='reset'){el.onclick=()=>{sec.querySelectorAll('input[data-f],select[data-f]').forEach(x=>x.value='');applyF(sec)}}
  else{el.oninput=el.onchange=()=>applyF(sec)}});
 if(sec.querySelector('.filters'))applyF(sec)});
"""


def td(text, v=None, cls=""):
    attr = f' data-v="{v}"' if v is not None else ' data-v="NaN"' if text == "–" else ""
    return f'<td{attr}{f" class={cls}" if cls else ""}>{text}</td>'


def badges(v):
    out = []
    if v.get("chart_rank"):
        prev = v.get("chart_prev_rank")
        if prev is None and v.get("_chart_compared"):
            out.append(f'<span class="tag new">NEW · Trending #{v["chart_rank"]}</span>')
        else:
            d = (prev or v["chart_rank"]) - v["chart_rank"]
            arrow = f' <span class="up">▲{d}</span>' if d > 0 else \
                f' <span class="down">▼{-d}</span>' if d < 0 else ""
            out.append(f'<span class="tag">Trending #{v["chart_rank"]}{arrow}</span>')
    if (v.get("acceleration") or 0) >= 1.5:
        out.append('<span class="tag hot" title="Abhi apni average se 1.5x+ tez badh rahi hai">🔥 Speeding up</span>')
    if (v.get("views_per_sub") or 0) >= 3 and v["views"] >= 20000:
        out.append(f'<span class="tag hot" title="Views subscribers se {v["views_per_sub"]}x">💥 {num(v["views_per_sub"])}x subs</span>')
    return "".join(out)


def ago(h):
    return f"{round(h * 60)} min pehle" if h < 1 else f"{h:.0f} ghante pehle" if h < 48 else f"{h / 24:.0f} din pehle"


def uploaded(iso):
    return datetime.fromisoformat(iso).astimezone(IST).strftime("%d %b, %I:%M %p")


def video_cell(v):
    kind = {"short": "SHORT", "long": "VIDEO", "live": "LIVE"}[v["kind"]]
    return (f'<td class="l"><div class="vid"><a class="th {v["kind"]}" href="{escape(v["url"])}" target="_blank" rel="noopener">'
            f'<img loading="lazy" src="{escape(v["thumb"])}" alt=""><em>{kind} · {dur(v["duration_s"])}</em></a>'
            f'<div><a href="{escape(v["url"])}" target="_blank" rel="noopener">{escape(v["title"])}</a>'
            f'<small>{escape(v["channel"])} · {escape(v["category"] or "")}</small>'
            f'<small title="Upload time">🕒 {uploaded(v["published"])} ({ago(v["age_h"])})</small>{badges(v)}</div></div></td>')


def card(v, metric=None):
    if v.get("recent_vph") is not None:   # ranked by current speed -> show that big
        metric = metric or f'{num(v["recent_vph"])} views/h abhi'
        rec = f' · avg {num(v["vph"])}/h'
    else:
        metric = metric or f'{num(v["vph"])} views/h'
        rec = ""
    return (f'<a class="card" href="{escape(v["url"])}" target="_blank" rel="noopener">'
            f'<div class="th {v["kind"]}"><img loading="lazy" src="{escape(v["thumb"])}" alt="">'
            f'<em>{dur(v["duration_s"])}</em></div><div class="cb"><b>{metric}</b>'
            f'<span class="ct">{escape(v["title"])}</span>'
            f'<small>{escape(v["channel"])} · {num(v["views"])} views · {ago(v["age_h"])}{rec}</small>'
            f'<div>{badges(v)}</div></div></a>')


def card_block(title, tab, rows, n=6, metric=None):
    if not rows:
        return ""
    cards = "".join(card(v, metric(v) if metric else None) for v in rows[:n])
    return (f'<div class="ob"><div class="obh"><h3>{title}</h3>'
            f'<button class="link" data-go="{tab}">Sab dekho ({len(rows)}) →</button></div>'
            f'<div class="cards">{cards}</div></div>')


def meter(value, peak):
    w = 0 if not peak or value is None else max(2, round(80 * value / peak))
    return f'<td data-v="{value or 0}"><div class="meter">{num(value)}<s><i style="width:{w}px"></i></s></div></td>'


def video_table(rows, top, rank_col="#"):
    rows = rows[:top]
    if not rows:
        return '<div class="tbl"><div class="empty">Koi data nahi mila.</div></div>'
    peak = max(v["vph"] for v in rows)
    tips = [(rank_col, ""), ("Video", ""),
            ("Details", "Title, description, tags, category — sab ek jagah"),
            ("Length", "Video ki lambai"), ("Views", "Total views"),
            ("Views/hour", "Total views ÷ upload se ab tak ke ghante (average growth speed)"),
            ("Engagement %", "(Likes + comments) ÷ views"),
            ("Subscribers", "Channel ke subscribers"),
            ("Category", "YouTube par video kis category mein upload hui")]
    head = "<tr>" + "".join(f'<th{" class=l" if h == "Video" else ""} title="{t}">{h}</th>'
                            for h, t in tips) + "</tr>"
    body = []
    for i, v in enumerate(rows, 1):
        body.append(f'<tr data-age="{v["age_h"]}" data-views="{v["views"]}" data-kind="{v["kind"]}">'
                    + td(i, i) + video_cell(v)
                    + f'<td><button type="button" class="det" data-vid="{escape(v["id"])}">📄 Details</button></td>'
                    + td(dur(v["duration_s"]), v["duration_s"]) + td(num(v["views"]), v["views"])
                    + meter(v["vph"], peak) + td(v["engagement"], v["engagement"])
                    + td(escape(v.get("category") or "–"))
                    + "</tr>")
    return f'<div class="tbl"><table><thead>{head}</thead><tbody>{"".join(body)}</tbody></table></div>'


def simple_table(cols, rows):
    """cols: list of (header, key_or_fn, numeric, left)"""
    if not rows:
        return '<div class="tbl"><div class="empty">Koi data nahi mila.</div></div>'
    head = "".join(f'<th{" class=l" if left else ""}>{h}</th>' for h, _, _, left in cols)
    body = []
    for r in rows:
        cells = []
        for _, key, numeric, left in cols:
            val = key(r) if callable(key) else r.get(key)
            if numeric:
                cells.append(td(num(val), val if val is not None else None))
            else:
                cells.append(f'<td{" class=l" if left else ""}>{val}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


VIDEO_TABS = {"shorts", "long", "breakout", "chart", "audio"}


def filters(sid, title):
    if sid == "overview":
        return ""
    box = f'<input type="search" data-f="q" placeholder="Search title / channel…" aria-label="Search {escape(title)}">'
    if sid not in VIDEO_TABS:
        return f'<div class="filters">{box}</div>'
    age = "".join(f'<option value="{h}">{t}</option>' for h, t in
                  [("", "Kabhi bhi"), ("1", "Last 1 ghanta"), ("3", "Last 3 ghante"), ("6", "Last 6 ghante"),
                   ("12", "Last 12 ghante"), ("24", "Last 24 ghante"), ("72", "Last 3 din")])
    views = "".join(f'<option value="{v}">{t}</option>' for v, t in
                    [("", "Koi bhi"), ("10000", "10K+"), ("100000", "1 lakh+"), ("1000000", "10 lakh+")])
    kind = ('<label>Type<select data-f="kind"><option value="">Sab</option><option value="short">Shorts</option>'
            '<option value="long">Long videos</option></select></label>') if sid in ("chart", "audio", "breakout") else ""
    return (f'<div class="filters">{box}<label>Upload kab hua<select data-f="age">{age}</select></label>'
            f'<label>Min views<select data-f="views">{views}</select></label>{kind}'
            f'<button type="button" class="link" data-f="reset">Reset</button><span class="shown"></span></div>')


def section(sid, title, desc, content):
    return (f'<section id="{sid}"><div class="head"><div><h2>{title}</h2><p>{desc}</p></div></div>'
            f'{filters(sid, title)}{content}</section>')


SETUP = """<div class="setup"><h3>YouTube data ke liye API key chahiye (5 minute)</h3><ol>
<li><a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noopener">Google Cloud Console</a>
mein <b>YouTube Data API v3</b> enable karo.</li>
<li><a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener">Credentials</a> →
<b>Create credentials → API key</b>.</li>
<li>Project folder mein <code>.env</code> file banao: <code>YOUTUBE_API_KEY=aapki_key</code></li>
<li>Phir se chalao: <code>python main.py</code></li></ol>
<p>Abhi sirf Google Searches aur Apple Music songs dikh rahe hain.</p></div>"""


def overview(r):
    h = r["hours"]
    songs = "".join(
        f'<li><a href="{escape(x["url"])}" target="_blank" rel="noopener"><b>{escape(x["song"])}</b></a>'
        f' <small>{escape(x["artist"])}</small>'
        + (f' <span class="tag hot">YouTube: {x["yt_videos"]} videos</span>' if x.get("yt_videos") else "")
        + "</li>" for x in r["songs"][:10])
    searches = "".join(f'<li><b>{escape(t["query"])}</b> <small>{escape(t["traffic"])} searches</small></li>'
                       for t in r["searches"][:10])
    tags = "".join(f'<span class="chip">{escape(t["tag"])} <small>{t["videos"]}</small></span>'
                   for t in r["hashtags"][:20])

    def lst(title, tab, items):
        return (f'<div class="ob lst"><div class="obh"><h3>{title}</h3>'
                f'<button class="link" data-go="{tab}">Sab dekho →</button></div><ol>{items}</ol></div>'
                if items else "")

    out = (card_block(f"🚀 Sabse tez Shorts (last {h}h)", "shorts", r["fast_shorts"])
           + card_block(f"🎬 Sabse tez long videos (last {h}h)", "long", r["fast_long"])
           + card_block("💥 Breakout — chhote channel, bade views", "breakout", r["breakout"],
                        metric=lambda v: f'{num(v["views_per_sub"])}x subs')
           + card_block(f"🎵 Naye songs / audio (last {h}h)", "audio", r["music_new"])
           + card_block("📈 YouTube Trending abhi", "chart", r["trending_chart"],
                        metric=lambda v: f'#{v["chart_rank"]} · {num(v["vph"])} views/h')
           + '<div class="two">' + lst("🎧 Top songs (Apple Music)", "audio", songs)
           + lst("🔍 Google par trending searches", "search", searches) + "</div>"
           + (f'<div class="ob"><div class="obh"><h3>#️⃣ Trending hashtags (Shorts)</h3>'
              f'<button class="link" data-go="tags">Sab dekho →</button></div><div class="chips">{tags}</div></div>'
              if tags else ""))
    return out or '<div class="tbl"><div class="empty">Koi data nahi mila.</div></div>'


DETAIL_LISTS = ("fast_shorts", "fast_long", "breakout", "trending_chart", "music_chart", "music_new")


def details_json(r):
    """Per-video info for the Details popup (JSON safe to embed in <script>)."""
    out = {}
    for name in DETAIL_LISTS:
        for v in r[name]:
            if v["id"] in out:
                continue
            out[v["id"]] = {
                "title": v["title"], "channel": v["channel"], "category": v["category"] or "–",
                "type": {"short": "Short", "long": "Long video", "live": "Live"}[v["kind"]],
                "description": v.get("description", ""),
                "tags": v.get("all_tags") or v.get("tags", []),
                "hashtags": ["#" + h for h in v.get("hashtags", [])],
                "language": v.get("language") or "–", "uploaded": uploaded(v["published"]),
                "length": dur(v["duration_s"]), "views": num(v["views"]), "likes": num(v["likes"]),
                "comments": num(v["comments"]), "vph": num(v["vph"]),
                "engagement": f'{v["engagement"]}%', "subs": num(v["subs"]),
                "url": v["url"], "thumb": v["thumb"],
            }
    return json.dumps(out, ensure_ascii=False).replace("</", "<\\/")


DIALOG = """<dialog id="det" aria-labelledby="d-title"><div class="dlg">
<button type="button" class="x" data-close aria-label="Band karo">✕</button>
<div class="dhead"><img id="d-thumb" alt=""><div><p id="d-meta" class="dmeta"></p>
<h2 id="d-title"></h2><p id="d-channel" class="dmeta"></p></div></div>
<div class="dstats" id="d-stats"></div>
<div class="dsec"><div class="dlab"><b>Title</b><button type="button" data-copy="title">Copy</button></div>
<p id="d-title2" class="dbox"></p></div>
<div class="dsec"><div class="dlab"><b>Tags</b><button type="button" data-copy="tags">Copy</button></div>
<div id="d-tags" class="chips"></div></div>
<div class="dsec"><div class="dlab"><b>Hashtags</b><button type="button" data-copy="hashtags">Copy</button></div>
<div id="d-hash" class="chips"></div></div>
<div class="dsec"><div class="dlab"><b>Description</b><button type="button" data-copy="description">Copy</button></div>
<pre id="d-desc" class="dbox"></pre></div>
<p class="dfoot"><span id="d-copied"></span><a id="d-open" target="_blank" rel="noopener">YouTube par kholo ↗</a></p>
</div></dialog>"""


def write_html(r, path, top=50, links=""):
    for name in ("fast_shorts", "fast_long", "breakout", "trending_chart", "music_chart", "music_new"):
        for v in r[name]:
            v["_chart_compared"] = bool(r["chart_compared_to"])
    h, st = r["hours"], r["stats"]
    growth_note = ("Ranking pichhle run se ab tak ki growth speed se hoti hai (🔥 = tez ho rahi hai)."
                   if r["has_growth_history"] else
                   "Har video ka title, description, tags aur category ‘📄 Details’ button mein milega.")
    demo = ('<div class="demo">🧪 <b>DEMO DATA</b> — YouTube API key set nahi hai, isliye ye nakli '
            'sample videos hain (asli YouTube data nahi). Asli data ke liye <code>.env</code> mein '
            '<code>YOUTUBE_API_KEY</code> daalo.</div>' if r.get("demo") else "")

    def best(rows):
        if not rows:
            return "–", ""
        v = rows[0]
        speed = v["recent_vph"] if v["recent_vph"] is not None else v["vph"]
        return num(speed) + "/h", escape(v["title"][:60])

    kpis = [("Videos analysed", num(st["videos"]), f"{st['recent']} new in last {h}h"),
            ("New Shorts", num(st["shorts"]), ""), ("New long videos", num(st["long"]), ""),
            ("Fastest Short", *best(r["fast_shorts"])),
            ("Fastest long video", *best(r["fast_long"])),
            ("Breakout videos", num(len(r["breakout"])), "views ≥ subscribers × ratio")]
    kpi_html = "".join(f'<div class="kpi"><span>{a}</span><b>{b}</b><small title="{c}">{c}</small></div>'
                       for a, b, c in kpis)
    warn = "".join(f'<div class="warn">⚠ {escape(w)}</div>' for w in r["warnings"])

    song_cols = [("#", "rank", True, False),
                 ("Song", lambda s: f'<a href="{escape(s["url"])}" target="_blank" rel="noopener">{escape(s["song"])}</a>', False, True),
                 ("Artist", lambda s: escape(s["artist"]), False, True),
                 ("Released", "released", False, False),
                 ("YouTube videos using it", "yt_videos", True, False),
                 ("Unke views/hour", "yt_vph", True, False),
                 ("Top YouTube video", lambda s: f'<a href="{escape(s["yt_top"])}" target="_blank" rel="noopener">open</a>' if s.get("yt_top") else "–", False, False)]
    search_cols = [("Search", lambda t: f"<b>{escape(t['query'])}</b>", False, True),
                   ("Searches", "traffic_num", True, False),
                   ("News", lambda t: "<br>".join(
                       f'<a href="{escape(n["url"])}" target="_blank" rel="noopener">{escape(n["title"])}</a>'
                       f' <small>({escape(n["source"])})</small>' for n in t["news"]) or "–", False, True)]
    tag_cols = [("Hashtag", "tag", False, True), ("Shorts using it", "videos", True, False),
                ("Total views/hour", "vph", True, False)]
    cat_cols = [("Category", lambda c: escape(c["category"]), False, True),
                ("Videos", "videos", True, False), ("Shorts", "shorts", True, False),
                ("Long", "long", True, False), ("Median views/hour", "median_vph", True, False),
                ("Top views/hour", "top_vph", True, False), ("Total views", "views", True, False)]

    chart_note = (f"Pichhle chart ({ist(r['chart_compared_to'])}) se compare: NEW = abhi chart mein aayi, "
                  f"▲▼ = rank change. {r['chart_dropped']} videos chart se bahar hui."
                  if r["chart_compared_to"] else "YouTube ka official Trending chart (rank order).")

    sections = [
        ("shorts", "🚀 Fast Shorts", f"Last {h} ghante mein upload hue Shorts, sabse tez growth (views/hour) pehle.",
         video_table(r["fast_shorts"], top)),
        ("long", "🎬 Fast Long videos", f"Last {h} ghante mein upload hui normal (long) videos, sabse tez growth pehle.",
         video_table(r["fast_long"], top)),
        ("breakout", "💥 Breakout", "Chhote channels jinki nayi video ke views unke subscribers se kai guna zyada hain — "
         "matlab algorithm push kar raha hai. ‘Views ÷ Subs’ se sorted.", video_table(r["breakout"], top)),
        ("chart", "📈 YouTube Trending", chart_note, video_table(r["trending_chart"], top, "Rank")),
        ("audio", "🎵 Audio / Music",
         "Upar: YouTube Music trending chart. Beech mein: last 24h ke naye songs/audio sabse tez growth wale. "
         "Neeche: Apple Music top songs aur YouTube par kitni videos unhe use kar rahi hain.",
         "<h3>YouTube Music Trending</h3>" + video_table(r["music_chart"], top, "Rank")
         + f"<h3>Naye songs (last {h}h) — fastest</h3>" + video_table(r["music_new"], top)
         + "<h3>Top songs chart (Apple Music) × YouTube</h3>" + simple_table(song_cols, r["songs"][:top])),
        ("tags", "#️⃣ Hashtags", "Trending Shorts mein sabse zyada use hone wale hashtags (generic tags jaise #shorts hata diye).",
         simple_table(tag_cols, r["hashtags"])),
        ("search", "🔍 Google Searches", "Google Trends: abhi log kya search kar rahe hain (approx searches + related news).",
         simple_table(search_cols, r["searches"][:top])),
        ("cats", "🗂 Categories", f"Last {h}h ki nayi videos — kaunsi category sabse tez chal rahi hai (median views/hour).",
         simple_table(cat_cols, r["categories"])),
    ]
    counts = {"shorts": len(r["fast_shorts"]), "long": len(r["fast_long"]),
              "breakout": len(r["breakout"]), "chart": len(r["trending_chart"]),
              "audio": len(r["music_chart"]) + len(r["music_new"]) + len(r["songs"]),
              "tags": len(r["hashtags"]), "search": len(r["searches"]), "cats": len(r["categories"])}
    sections.insert(0, ("overview", "⭐ Overview", "Har list ke top results ek nazar mein. "
                        "Card par click = video khulegi, ‘Sab dekho’ = poori list.", overview(r)))
    nav = "".join(f'<button data-t="{s[0]}">{s[1]}'
                  + (f' <span class="cnt">{counts[s[0]]}</span>' if s[0] in counts else "")
                  + "</button>" for s in sections)
    body = "".join(section(*s) for s in sections)

    html = f"""<!doctype html><html lang="hi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trend Report {escape(r['region'])}</title><style>{CSS}{TABS_CSS}</style></head><body><div class="wrap">
<h1>YouTube Trend Report · {escape(r['region'])}</h1>
{f'<div class="page-links">{links}</div>' if links else ''}<p class="sub">{ist(r['generated'])} · window: last {h} hours · search language: {escape(r['language'])} · quota used: {st['quota_units']} units</p>
{demo}{warn}{f'<div class="kpis">{kpi_html}</div>' if st["videos"] else SETUP}<nav>{nav}</nav>{body}
<p class="note">Views/hour = total views ÷ upload se ab tak ke ghante. {growth_note}
Shorts pehchaan: ≤ 3 min + vertical video. Column header par click karke sort karo.</p>
</div><button class="top" title="Upar jao" aria-label="Upar jao">↑</button>{DIALOG}
<script type="application/json" id="vdata">{details_json(r)}</script><script>{JS}</script></body></html>"""
    path.write_text(html, encoding="utf-8")


def write_history_index(folder, keep_days=14):
    """List of older reports (newest first); deletes ones older than keep_days."""
    from datetime import timedelta, timezone
    now = datetime.now(timezone.utc)
    items = []
    for f in folder.glob("report_*_*.html"):
        try:
            region, day, hm = f.stem.split("_")[1:4]
            ts = datetime.strptime(day + hm, "%Y%m%d%H%M").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if now - ts > timedelta(days=keep_days):
            f.unlink()
            continue
        items.append((ts, region, f.name))
    items.sort(reverse=True)
    today = now.astimezone(IST).date()
    days = sorted({ts.astimezone(IST).strftime("%Y-%m-%d") for ts, _, _ in items},
                  reverse=True)
    options = ['<option value="">Saare din</option>']
    for day in days:
        date = datetime.strptime(day, "%Y-%m-%d").date()
        label = "Aaj · " if date == today else "Kal · " if date == today - timedelta(days=1) else ""
        options.append(f'<option value="{day}">{label}{date:%d %b %Y}</option>')

    rows, last_day = [], None
    for ts, region, name in items:
        local = ts.astimezone(IST)
        day = local.strftime("%Y-%m-%d")
        if day != last_day:
            rows.append(f'<h3 data-day="{day}">{local:%d %b %Y}</h3>')
            last_day = day
        rows.append(f'<a class="chip" data-day="{day}" href="{escape(name)}">'
                    f'{local:%I:%M %p} · {escape(region)}</a> ')
    html = f"""<!doctype html><html lang="hi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Purani Trend Reports</title>
<style>{CSS}</style></head><body><div class="wrap"><p class="links"><a href="../index.html">← Latest report</a></p>
<h1>📅 Purani reports</h1><p class="sub">Last {keep_days} din ki har run ki report (IST time).</p>
<div class="filters"><label>Report ka din<select id="day-filter">{"".join(options)}</select></label></div>
{"".join(rows) or '<p class="empty">Abhi koi purani report nahi hai.</p>'}</div></body></html>"""
    html = html.replace("</body>", """<script>
const dayFilter=document.querySelector('#day-filter');
dayFilter.onchange=()=>document.querySelectorAll('[data-day]').forEach(el=>{
 el.hidden=Boolean(dayFilter.value)&&el.dataset.day!==dayFilter.value});
</script></body>""")
    (folder / "index.html").write_text(html, encoding="utf-8")
