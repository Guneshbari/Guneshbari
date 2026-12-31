#!/usr/bin/env python3
"""GitHub profile README SVG generator powered by live GitHub data."""
import os, json, hashlib, base64, io, textwrap, datetime as dt
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape as esc

USER = os.environ.get("GH_USER", "guneshbari")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
CITY, LAT, LON = "Mumbai", 19.076, 72.877
NAME = "Gunesh Bari"
STATUS = "Currently working on IntelliCache."

FONT = "'Courier New', Courier, monospace"
BG, CARD, LINE, GREEN, TEXT, MUTED = "#0d1117", "#111820", "#1f2a37", "#3ddc84", "#e6edf3", "#8b949e"

LANG_COLORS = {"Python": "#3572A5", "Lua": "#51a0ff", "QML": "#44a51c", "Shell": "#89e051",
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "C": "#888888", "C++": "#f34b7d",
    "Java": "#b07219", "HTML": "#e34c26", "CSS": "#563d7c", "Go": "#00ADD8", "Rust": "#dea584"}

FALLBACK = dict(followers=24, repos=22, stars=12, commits=900, prs=36, best=54, cur=54, year=1208,
    langs=["Python", "Lua", "QML", "Shell", "JavaScript"],
    pinned=[("omarchy-network", "Enhanced Network Manager for Omarchy with simultaneous Wi-Fi Repeater chaining, Hotspot AP with centered QR sharing, 1-click backend installer, and interactive Wired IPv4 static config.", 6, "QML"),
            ("arch-dotfiles", "This is the config i use in my daily workflow in omarchy setup. Feel free to use it and raise the issues if occured i will try my best to reslove them.", 0, "Lua"),
            ("AEGIS", "Adaptive Engine for Intelligent Caching & Scaling. An application-aware system that dynamically optimizes cache decisions and application scaling using workload, access patterns, latency, retrieval cost, and resource utilization.", 0, "Python"),
            ("IntelliCache", "Intelligent semantic caching that reduces LLM latency, API costs, and redundant inference through response reuse.", 1, "Python")],
    log=["IntelliCache: fix(test): eliminate", "IntelliCache: feat(stage-3.9): dist", "IntelliCache: feat(stage-3.9): dist",
         "IntelliCache: feat(stage-3.8b.1):", "IntelliCache: feat(stage-3.8b.1):", "IntelliCache: docs(stage-3.8b): d"],
    weeks=None)

import time, random
_CACHE = {}
def http(url, body=None):
    key = (url, body)
    if key in _CACHE and time.time() - _CACHE[key][0] < 45: return _CACHE[key][1]
    h = {"User-Agent": "guneshbari-readme-server", "Accept": "application/json"}
    if TOKEN: h["Authorization"] = f"bearer {TOKEN}"
    try:
        req = urllib.request.Request(url, data=body, headers=h)
        r = json.load(urllib.request.urlopen(req, timeout=4))
        _CACHE[key] = (time.time(), r); return r
    except Exception as e:
        print("warn:", url, e); return None

def gql(q):
    r = http("https://api.github.com/graphql", json.dumps({"query": q}).encode())
    return (r or {}).get("data", {}).get("user") if r else None

def streaks(days):
    """Calculate streaks from unique contribution dates, ignoring future calendar days."""
    daily = {}
    for date, count in days:
        daily[date] = max(daily.get(date, 0), int(count or 0))

    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    dated = sorted(
        (dt.date.fromisoformat(date), count)
        for date, count in daily.items()
        if dt.date.fromisoformat(date) <= today
    )

    best = run = 0
    previous = None
    for date, count in dated:
        if previous is not None and date != previous + dt.timedelta(days=1):
            run = 0
        run = run + 1 if count else 0
        best = max(best, run)
        previous = date

    current_day = today
    if daily.get(today.isoformat(), 0) == 0:
        current_day -= dt.timedelta(days=1)

    cur = 0
    while daily.get(current_day.isoformat(), 0) > 0:
        cur += 1
        current_day -= dt.timedelta(days=1)

    return best, cur

CAL = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}"

def load_core(d):
    """followers, repos, stars, languages, pinned repos, last-26-weeks calendar (1 GraphQL call)."""
    if not TOKEN: return
    prof = gql(f'''query{{user(login:"{USER}"){{contributionsCollection{{contributionYears {CAL}}}
      followers{{totalCount}} repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC,orderBy:{{field:STARGAZERS,direction:DESC}}){{totalCount
      nodes{{name description stargazerCount primaryLanguage{{name}} languages(first:3,orderBy:{{field:SIZE,direction:DESC}}){{nodes{{name}}}}}}}}
      pinnedItems(first:4,types:REPOSITORY){{nodes{{... on Repository{{name description stargazerCount primaryLanguage{{name}}}}}}}}}}}}''')
    if not prof: return
    cc = prof["contributionsCollection"]; d["_years"] = cc["contributionYears"]
    d["followers"] = prof["followers"]["totalCount"]; d["repos"] = prof["repositories"]["totalCount"]
    nodes = prof["repositories"]["nodes"]; d["stars"] = sum(n["stargazerCount"] for n in nodes)
    langs = {}
    for n in nodes:
        for l in n["languages"]["nodes"]: langs[l["name"]] = langs.get(l["name"], 0) + 1
    if langs: d["langs"] = sorted(langs, key=langs.get, reverse=True)[:10]
    pins = prof["pinnedItems"]["nodes"] or nodes[:4]
    d["pinned"] = [(p["name"], p["description"] or "", p["stargazerCount"], (p["primaryLanguage"] or {}).get("name", "")) for p in pins[:4]]
    calendar = cc["contributionCalendar"]
    d["city_days"] = [
        (day["date"], int(day["contributionCount"]))
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]
    d["weeks"] = [[x["contributionCount"] for x in w["contributionDays"]] for w in calendar["weeks"]][-26:]
    d["year"] = calendar["totalContributions"]

def load_years(d):
    '''lifetime commits, PRs and streaks: every year in a single GraphQL request.'''
    years = sorted(d.get("_years", []))
    if not years: return
    parts = " ".join(f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{totalCommitContributions totalPullRequestContributions {CAL}}}' for y in years)
    r = gql(f'query{{user(login:"{USER}"){{{parts}}}}}')
    if not r: return
    days = sorted((x["date"], x["contributionCount"]) for c in r.values() for w in c["contributionCalendar"]["weeks"] for x in w["contributionDays"])
    d["commits"] = sum(c["totalCommitContributions"] for c in r.values()); d["prs"] = sum(c["totalPullRequestContributions"] for c in r.values())
    d["best"], d["cur"] = streaks(days)

def load_log(d):
    """last 8 commits straight from the commits API (real time, unlike the events feed)."""
    repos = http(f"https://api.github.com/users/{USER}/repos?sort=pushed&per_page=5&type=owner") or []

    def fetch_repo_commits(repo):
        return http(f"https://api.github.com/repos/{USER}/{repo['name']}/commits?author={USER}&per_page=8") or []

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = pool.map(fetch_repo_commits, repos)
        items = [
            (commit["commit"]["author"]["date"], f'{commit["sha"][:7]} {commit["commit"]["message"].splitlines()[0]}')
            for commits in results
            for commit in commits
        ]

    items.sort(reverse=True)
    if items: d["log"] = [t for _, t in items[:8]]

import math
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

def sun_state(now=None):
    """Real solar position for Mumbai, computed locally (no network, instant)."""
    now = now or dt.datetime.now(IST)
    u = now.astimezone(dt.timezone.utc); n = u.timetuple().tm_yday
    decl = math.radians(-23.44 * math.cos(2 * math.pi * (n + 10) / 365))
    b = 2 * math.pi * (n - 81) / 364
    eot = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    t = (u.hour + u.minute / 60 + u.second / 3600 + LON / 15 + eot / 60) % 24
    lat = math.radians(LAT)
    el = math.degrees(math.asin(math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(math.radians(15 * (t - 12)))))
    half = math.degrees(math.acos(max(-1, min(1, (math.sin(math.radians(-0.83)) - math.sin(lat) * math.sin(decl)) / (math.cos(lat) * math.cos(decl)))))) / 15
    rise, sett = 12 - half, 12 + half
    up = rise <= t <= sett
    frac = (t - rise) / (2 * half) if up else ((t - sett) % 24) / (24 - 2 * half)
    name = "DAY" if el >= 6 else "NIGHT" if el < -6 else ("SUNRISE" if t < 12 else "SUNSET")
    age = (u - dt.datetime(2000, 1, 6, 18, 14, tzinfo=dt.timezone.utc)).total_seconds() / 86400
    return dict(el=el, up=up, frac=frac, name=name, moon=(age % 29.53059) / 29.53059, now=now)

def blend(stops, v):
    if v <= stops[0][0]: return stops[0][1]
    for (a, c1), (b, c2) in zip(stops, stops[1:]):
        if v <= b:
            k = (v - a) / (b - a)
            return "#" + "".join(f"{round(int(c1[i:i+2], 16) * (1 - k) + int(c2[i:i+2], 16) * k):02x}" for i in (1, 3, 5))
    return stops[-1][1]

SKY = [(-12, "#0d1224"), (-6, "#252a55"), (-1, "#8a4f6b"), (3, "#c9724a"), (9, "#7d93bd"), (20, "#4a86c5")]

def moon_pixels(cx, cy, phase, px=4):
    """Pixel moon showing tonight's real phase."""
    out, k = [], math.cos(2 * math.pi * phase)
    for r in range(-5, 6):
        for c in range(-5, 6):
            x, y = c / 5.3, r / 5.3
            if x * x + y * y > 1: continue
            edge = k * math.sqrt(1 - y * y)
            lit = x >= edge if phase < .5 else x <= -edge
            out.append(R(cx + c * px - 2, cy + r * px - 2, px, px, "#f3ead0" if lit else "#2a3150"))
    return "".join(out)

def weather():
    r = http(f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&current=weather_code,is_day")
    try:
        c = r["current"]; code = c["weather_code"]
        return bool(c["is_day"]), ("rain" if code >= 51 else "cloud" if code >= 2 else "clear")
    except Exception:
        return False, "cloud"

def R(x, y, w, h, f, extra=""): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{f}" {extra}/>'
STYLE = """<style>
@keyframes tw{0%,100%{opacity:.15}50%{opacity:1}}
@keyframes drift{from{transform:translateX(-70px)}to{transform:translateX(70px)}}
@keyframes fall{0%{transform:translateY(-14px);opacity:0}20%{opacity:.9}100%{transform:translateY(120px);opacity:0}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes blink{50%{opacity:0}}
@keyframes sway{0%,100%{transform:rotate(-2.5deg)}50%{transform:rotate(2.5deg)}}
@keyframes breathe{0%,100%{transform:scaleY(1)}50%{transform:scaleY(1.08)}}
@keyframes zz{0%{transform:translate(0,0);opacity:0}25%{opacity:1}100%{transform:translate(16px,-30px);opacity:0}}
@keyframes flick{0%,100%{opacity:.05}50%{opacity:.1}}
@keyframes steam{0%{transform:translateY(0);opacity:0}30%{opacity:.7}100%{transform:translateY(-24px);opacity:0}}
@keyframes pulse{0%,100%{opacity:.5}50%{opacity:1}}
@keyframes float{0%,100%{transform:translateY(2px)}50%{transform:translateY(-6px)}}
@keyframes shd{0%,100%{opacity:.5;transform:scaleX(1)}50%{opacity:.2;transform:scaleX(.7)}}
@keyframes dash{to{stroke-dashoffset:-20}}
.tw{animation:tw 3s ease-in-out infinite}.cl{animation:drift 16s ease-in-out infinite alternate}
.rn{animation:fall 1.1s linear infinite}.sp{animation:spin 3600s linear infinite}.sph{animation-duration:43200s}
.bk{animation:blink 1s steps(1) infinite}.sw{animation:sway 4s ease-in-out infinite}
.br{animation:breathe 3s ease-in-out infinite;transform-box:fill-box;transform-origin:50% 100%}
.zz{animation:zz 3s ease-out infinite}.fl{animation:flick 3s ease-in-out infinite}
.st{animation:steam 2.4s ease-in infinite}.pl{animation:pulse 2.5s ease-in-out infinite}.fy{animation:float 3s ease-in-out infinite}.shd{animation:shd 3s ease-in-out infinite;transform-box:fill-box;transform-origin:center}.dh{animation:dash 1.5s linear infinite}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
"""
def svg(w, h, body, css=""): return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" shape-rendering="crispEdges">{STYLE}{css}</style>{body}</svg>'

def identicon(seed, x, y, cell):
    h = hashlib.md5(seed.encode()).digest(); hue = h[0] * 360 // 256
    fg = f"hsl({hue},60%,48%)"; out = R(x, y, cell * 5, cell * 5, f"hsl({hue},40%,16%)")
    for r in range(5):
        for c in range(3):
            if h[1 + r * 3 + c] % 2:
                ex = f'class="pl" style="animation-delay:{(r * 5 + c) * 0.23:.2f}s;animation-duration:{2 + h[0] % 3}s"'
                out += R(x + c * cell, y + r * cell, cell, cell, fg, ex)
                if c < 2: out += R(x + (4 - c) * cell, y + r * cell, cell, cell, fg, ex)
    return out

def avatar(x, y, size):
    try:
        req = urllib.request.Request(f"https://github.com/{USER}.png?size=24", headers={"User-Agent": "guneshbari-readme-server"})
        raw = urllib.request.urlopen(req, timeout=8).read()
        mime = "image/png" if raw[:4] == b"\x89PNG" else "image/jpeg"
        return (f'<image x="{x}" y="{y}" width="{size}" height="{size}" preserveAspectRatio="none" '
                f'style="image-rendering:pixelated;image-rendering:crisp-edges" href="data:{mime};base64,{base64.b64encode(raw).decode()}"/>')
    except Exception as e:
        print("warn: avatar", e); return identicon(USER, x, y, size // 5)

def room(d, weather_data=None):
    _, wx = weather_data if weather_data is not None else weather()
    sun = sun_state(); day = sun["el"] > 0
    B = []
    ist = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
    ms = ist.minute * 60 + ist.second; hs = (ist.hour % 12) * 3600 + ms
    B.append(R(0, 0, 900, 420, "#1b2033"))
    for x in range(0, 900, 36): B.append(R(x, 0, 16, 330, "#202744"))
    sky = blend(SKY, sun["el"])
    B += [R(64, 36, 212, 162, "#0b0f1c"), R(72, 44, 196, 146, sky), '<clipPath id="win"><rect x="72" y="44" width="196" height="146"/></clipPath><g clip-path="url(#win)">']
    if wx != "rain" and not day:
        for i, (sx, sy) in enumerate([(95, 70), (130, 110), (230, 80), (110, 160), (215, 150), (180, 58), (85, 130), (250, 120)]):
            B.append(R(sx, sy, 3, 3, "#e6edf3", f'class="tw" style="animation-delay:{i * 0.45:.2f}s;animation-duration:{2 + i % 3}s"'))
    if wx == "clear":
        if day: B.append(R(210, 62, 22, 22, "#ffd84a", 'class="pl"'))
        else: B.append(moon_pixels(220, 72, sun["moon"], 2))
    cc = "#c9d3e6" if day else "#8a96ad"
    if wx in ("cloud", "rain"):
        for k, (cx, cy, dur) in enumerate([(150, 72, 15), (110, 128, 21), (190, 100, 18)]):
            B.append(f'<g class="cl" style="animation-duration:{dur}s;animation-delay:-{k * 5}s">{R(cx, cy, 52, 12, cc)}{R(cx + 10, cy - 10, 30, 10, cc)}</g>')
    if wx == "rain":
        for i in range(18): B.append(R(80 + i * 10, 48, 2, 10, "#7fb2ff", f'class="rn" style="animation-delay:-{(i * 0.37) % 1.1:.2f}s;animation-duration:{0.9 + (i % 3) * 0.2:.1f}s'))
    B += ['</g>', R(168, 44, 6, 146, "#0b0f1c"), R(72, 112, 196, 6, "#0b0f1c"), R(56, 198, 228, 10, "#6b4a30")]
    B += [R(296, 24, 308, 54, "#f3ead0"), R(300, 28, 300, 46, "none", 'stroke="#3b2f1e" stroke-width="3"'),
          f'<text x="450" y="63" text-anchor="middle" font-family="{FONT}" font-weight="bold" font-size="30" letter-spacing="4" fill="#3b2f1e">{esc(NAME.upper())}</text>']
    B += ['<circle cx="780" cy="58" r="26" fill="#f3ead0" stroke="#3b2f1e" stroke-width="4"/>',
          f'<line x1="780" y1="58" x2="780" y2="42" stroke="#3b2f1e" stroke-width="4" class="sp sph" style="transform-origin:780px 58px;animation-delay:-{hs}s"/>',
          f'<line x1="780" y1="58" x2="780" y2="36" stroke="#3b2f1e" stroke-width="3" class="sp" style="transform-origin:780px 58px;animation-delay:-{ms}s"/>',
          '<circle cx="780" cy="58" r="3" fill="#d9622b"/>']
    cols = ["#3b82c4", "#e8c53a", "#2f7fc1", "#d9622b", "#7b4bb7", "#3dbd6a", "#c44b6b", "#4bc4c4"]
    langs = d["langs"]
    for row, (sy, grp) in enumerate([(150, langs[:6]), (240, langs[6:12])]):
        B.append(R(640, sy, 220, 8, "#6b4a30")); bx = 652
        for i, l in enumerate(grp):
            hh = 44 + (i * 13) % 24; col = LANG_COLORS.get(l, cols[(i + row * 6) % len(cols)])
            B += [R(bx, sy - hh, 22, hh, col), R(bx, sy - hh, 22, 4, "#ffffff", 'opacity="0.25"'), R(bx + 4, sy - hh + 12, 14, 3, "#000000", 'opacity="0.3"')]
            bx += 28

    # Desk and centered monitor
    B += [R(250, 262, 400, 14, "#7a5230"), R(250, 276, 400, 6, "#5d3f26"),
          R(266, 282, 14, 48, "#5d3f26"), R(620, 282, 14, 48, "#5d3f26")]

    # Lamp is seated on the desk surface
    B += [R(260, 252, 32, 10, "#5d3f26"), R(273, 148, 6, 104, "#2a2f3d"),
          '<polygon points="240,148 318,148 298,108 260,108" fill="#e8c53a"/>',
          '<polygon points="240,148 318,148 350,260 210,260" fill="#e8c53a" opacity="0.06" class="fl"/>']

    # Monitor is centered on the canvas and desk
    B += [R(325, 96, 250, 150, "#3b4252"), R(333, 104, 234, 134, "#0b1020"),
          R(435, 246, 30, 16, "#3b4252"), R(410, 258, 80, 6, "#3b4252")]

    # Compact gaming PC tower on the right side of the desk
    B += ['<g class="gaming-pc">',
          R(590, 174, 48, 86, "#202938", 'rx="3" stroke="#65758b" stroke-width="2"'),
          R(595, 179, 38, 76, "#101722"),
          '<circle cx="614" cy="198" r="13" fill="#1b2635" stroke="#4dd7ff" stroke-width="2"/>',
          '<g transform="translate(614 198)"><g class="pc-fan">',
          '<rect x="-11" y="-11" width="22" height="22" fill="none"/>',
          '<path d="M0 -2 C-1 -5 0 -10 3 -10 C6 -9 5 -5 2 0 C5 -1 10 0 10 3 C9 6 5 5 0 2 C1 5 0 10 -3 10 C-6 9 -5 5 -2 0 C-5 1 -10 0 -10 -3 C-9 -6 -5 -5 0 -2Z" fill="#75dfff"/>',
          '</g><circle r="3" fill="#dce8f4"/></g>',
          '<circle cx="614" cy="231" r="13" fill="#1b2635" stroke="#b16cff" stroke-width="2"/>',
          '<g transform="translate(614 231)"><g class="pc-fan">',
          '<rect x="-11" y="-11" width="22" height="22" fill="none"/>',
          '<path d="M0 -2 C-1 -5 0 -10 3 -10 C6 -9 5 -5 2 0 C5 -1 10 0 10 3 C9 6 5 5 0 2 C1 5 0 10 -3 10 C-6 9 -5 5 -2 0 C-5 1 -10 0 -10 -3 C-9 -6 -5 -5 0 -2Z" fill="#c6a0ff"/>',
          '</g><circle r="3" fill="#dce8f4"/></g>',
          '<circle cx="629" cy="182" r="2" fill="#5ee6a8"/>',
          '</g>']

    # Mug and headphones occupy the remaining desk space without obscuring the monitor
    B += ['<g class="coffee-mug">',
          R(526, 248, 22, 12, "#d7e0e8", 'stroke="#526174" stroke-width="2"'),
          '<ellipse cx="537" cy="248" rx="11" ry="3" fill="#6b422c"/>',
          '<path d="M548 250 Q559 248 555 256 Q553 260 548 258" fill="none" stroke="#d7e0e8" stroke-width="4"/>',
          '<path d="M532 243 Q527 237 533 232 M541 243 Q547 236 541 230" fill="none" stroke="#c5d3df" stroke-width="2" stroke-linecap="square" class="st"/>',
          '</g>',
          '<g class="headphones">',
          '<path d="M565 248 V245 Q565 233 578 233 Q591 233 591 245 V248" fill="none" stroke="#252d3a" stroke-width="6"/>',
          R(561, 246, 8, 14, "#3b4252", 'stroke="#65758b" stroke-width="1"'),
          R(587, 246, 8, 14, "#3b4252", 'stroke="#65758b" stroke-width="1"'),
          R(563, 250, 4, 7, "#57c7ff"),
          R(589, 250, 4, 7, "#b16cff"),
          '</g>']
    log = list(d["log"][:6])
    if not log: log = ["No recent commits found"]
    while len(log) < 6: log += log
    log = log[:6]
    line_h = 13
    loop_h = len(log) * line_h
    css = f"""@keyframes scroll{{to{{transform:translateY(-{loop_h}px)}}}}
.sc{{animation:scroll {len(log) * 2.2}s linear infinite}}
@keyframes cat-patrol{{0%,58%,100%{{transform:translateX(0)}}68%{{transform:translateX(12px)}}78%,88%{{transform:translateX(28px)}}96%{{transform:translateX(12px)}}}}
@keyframes cat-legs{{0%,58%,88%,100%{{transform:translateY(0)}}64%,76%,94%{{transform:translateY(-2px)}}70%,82%{{transform:translateY(1px)}}}}
@keyframes cat-look{{0%,35%,100%{{transform:rotate(0)}}40%,47%{{transform:rotate(-3deg)}}52%,60%{{transform:rotate(2deg)}}}}
@keyframes cat-pose{{0%,58%,88%,100%{{transform:translateY(0) scaleY(1)}}64%,76%,94%{{transform:translateY(-1px) scaleY(1.015)}}}}
@keyframes cat-tail{{0%,100%{{transform:rotate(-3deg)}}25%{{transform:rotate(5deg)}}50%{{transform:rotate(-1deg)}}75%{{transform:rotate(4deg)}}}}
@keyframes cat-sleep{{0%,100%{{transform:scaleY(1)}}50%{{transform:scaleY(.94)}}}}
@keyframes cat-direction{{0%,49.99%,100%{{transform:scaleX(1)}}50%,99.99%{{transform:scaleX(-1)}}}}
@keyframes room-scene{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-2px)}}}}
.room-scene{{animation:room-scene 18s ease-in-out infinite;transform-box:fill-box;transform-origin:center}}
.cat-direction{{animation:cat-direction 14s step-end infinite;transform-box:fill-box;transform-origin:center}}
.pc-fan{{animation:spin 2.6s linear infinite;transform-box:fill-box;transform-origin:50% 50%}}
.cat-walk{{animation:cat-patrol 18s ease-in-out infinite}}
.cat-pose{{animation:cat-pose 18s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom}}
.cat-leg-a{{animation:cat-legs 18s ease-in-out infinite}}
.cat-leg-b{{animation:cat-legs 18s ease-in-out infinite reverse}}
.cat-head{{animation:cat-look 18s ease-in-out infinite;transform-box:fill-box;transform-origin:left bottom}}
.cat-tail{{animation:cat-tail 3.8s ease-in-out infinite;transform-box:fill-box;transform-origin:100% 100%}}
.cat-snooze{{animation:cat-sleep 3.2s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom}}
"""
    B += ['<clipPath id="scr"><rect x="339" y="132" width="222" height="88"/></clipPath>',
          '<text x="345" y="121" font-family="' + FONT + '" font-size="10" fill="#ffffff">$ git log --oneline</text>',
          '<g clip-path="url(#scr)"><g class="sc">']
    for off in (0, loop_h):
        for i, line in enumerate(log):
            B.append(f'<text x="345" y="{143 + off + i * line_h}" font-family="{FONT}" font-size="10" fill="#3ddc84">{esc(line[:34])}</text>')
    B += ['</g></g>', R(0, 320, 900, 12, "#6b4a30"), R(0, 332, 900, 88, "#5a3d2b")]
    for y in range(344, 420, 22): B.append(R(0, y, 900, 2, "#4a3223"))
    for x in range(40, 900, 110): B.append(R(x, 332, 2, 88, "#4a3223"))
    B += [R(150, 280, 44, 50, "#b5603c"), R(146, 276, 52, 8, "#c97246"),
          '<g class="sw" style="transform-origin:172px 278px">', R(168, 214, 8, 62, "#2f9e4f"), R(130, 230, 40, 10, "#3dbd6a"), R(176, 246, 40, 10, "#3dbd6a"),
          R(140, 258, 30, 8, "#2f9e4f"), R(160, 202, 24, 12, "#3dbd6a"), '</g>']
    if day:
        B += ['<g class="cat-walk"><g class="cat-pose">',
              '<g class="cat-tail">', R(650, 293, 18, 6, "#d9822b"), R(646, 286, 8, 8, "#d9822b"), '</g>',
              R(666, 290, 58, 24, "#d9822b"),
              '<g class="cat-head">', R(714, 280, 26, 24, "#d9822b"),
              R(716, 274, 8, 8, "#d9822b"), R(730, 274, 8, 8, "#d9822b"),
              R(734, 288, 3, 3, "#30251f"), R(741, 295, 5, 2, "#f0b070"), '</g>',
              '<g class="cat-leg-a">', R(674, 310, 8, 10, "#d9822b"), R(716, 310, 8, 10, "#d9822b"), '</g>',
              '<g class="cat-leg-b">', R(690, 310, 8, 10, "#f0b070"), R(728, 310, 8, 10, "#f0b070"), '</g>',
              '</g></g>']
    else:
        B += ['<g class="cat-snooze">',
              R(766, 296, 62, 22, "#d9822b"), R(780, 290, 44, 18, "#e08b35"),
              R(814, 282, 24, 24, "#d9822b"), R(814, 276, 8, 8, "#d9822b"), R(830, 276, 8, 8, "#d9822b"),
              R(820, 292, 3, 3, "#30251f"), R(826, 298, 5, 2, "#f0b070"),
              '<path d="M770 307 Q752 304 760 292 Q766 286 772 294" fill="none" stroke="#d9822b" stroke-width="7" stroke-linecap="square"/>',
              '</g>']
        for k in range(3):
            B.append(f'<text x="{850 + k * 7}" y="{292 - k * 12}" font-family="{FONT}" font-size="{14 + k * 2}" fill="#8a96ad" class="zz" style="animation-delay:{k}s">z</text>')
    scene = B[0] + '<g class="room-scene">' + "".join(B[1:]) + '</g>'
    return svg(900, 420, scene, css)

def about(d):
    B = [R(0, 0, 900, 150, CARD, 'rx="12"'), f'<rect x="1" y="1" width="898" height="148" rx="12" fill="none" stroke="{LINE}" stroke-width="2"/>',
         f'<text x="32" y="40" font-family="{FONT}" font-size="14" fill="{GREEN}">&gt; ABOUT</text>',
         f'<text x="32" y="78" font-family="{FONT}" font-size="28" font-weight="bold" fill="{TEXT}">{esc(NAME)}</text>',
         f'<text x="32" y="108" font-family="{FONT}" font-size="16" fill="{TEXT}">{esc(STATUS)}</text>',
         f'<text x="32" y="132" font-family="{FONT}" font-size="12" fill="{MUTED}">{d["followers"]} followers · {d["repos"]} repositories · ★ {d["stars"]} stars</text>',
         R(780, 28, 92, 92, "#ffffff"), R(784, 32, 84, 84, "#0b0f1c"), avatar(786, 34, 80), R(779, 27, 94, 94, "none", f'stroke="{GREEN}" stroke-width="2" class="pl"')]
    return svg(900, 150, "".join(B))

PIXEL_GLYPHS = {
    "0": ("01110","10001","10011","10101","11001","10001","01110"),
    "1": ("00100","01100","00100","00100","00100","00100","01110"),
    "2": ("01110","10001","00001","00010","00100","01000","11111"),
    "3": ("11110","00001","00001","01110","00001","00001","11110"),
    "4": ("00010","00110","01010","10010","11111","00010","00010"),
    "5": ("11111","10000","10000","11110","00001","00001","11110"),
    "6": ("01110","10000","10000","11110","10001","10001","01110"),
    "7": ("11111","00001","00010","00100","01000","01000","01000"),
    "8": ("01110","10001","10001","01110","10001","10001","01110"),
    "9": ("01110","10001","10001","01111","00001","00001","01110"),
    ",": ("00000","00000","00000","00000","00000","00110","00100"),
    "D": ("11110","10001","10001","10001","10001","10001","11110")
}

def pixel_text(value, x, y, scale=4, color=TEXT):
    out = ['<g shape-rendering="crispEdges">']
    cursor = x
    for char in str(value):
        glyph = PIXEL_GLYPHS.get(char)
        if glyph:
            for row, bits in enumerate(glyph):
                for col, bit in enumerate(bits):
                    if bit == "1":
                        out.append(R(cursor + col * scale, y + row * scale, scale, scale, color))
        cursor += 6 * scale
    out.append("</g>")
    return "".join(out)

def hud(d):
    B = [R(0, 0, 900, 84, CARD), f'<rect x="1" y="1" width="898" height="82" fill="none" stroke="{LINE}" stroke-width="2"/>']
    metrics = [
        (f'{d["year"]:,}', "CONTRIBUTIONS"),
        (f'{d["prs"]:,}', "PULL REQUESTS"),
        (f'{d["stars"]:,}', "STARS"),
        (f'{d["best"]}D', "BEST STREAK")
    ]
    for i, (value, label) in enumerate(metrics):
        x = 32 + i * 215
        B += [pixel_text(value, x, 15, 4, TEXT),
              f'<text x="{x}" y="72" font-family="{FONT}" font-size="12" fill="{MUTED}" letter-spacing="1">{label}</text>']
    return svg(900, 84, "".join(B))

def header(title, name=None):
    return (svg(900, 44, f'<text x="8" y="30" font-family="{FONT}" font-size="22" fill="{GREEN}">&gt; {esc(title.upper())}</text>'
        f'<line x1="190" y1="22" x2="900" y2="22" stroke="{GREEN}" stroke-width="2" stroke-dasharray="4 6" opacity="0.5" class="dh"/>'))

def card(d, i):
    if True:
        name, desc, stars, lang = d["pinned"][i]
        lines = textwrap.wrap(desc, 38)
        if len(lines) > 3: lines = lines[:3]; lines[2] = lines[2][:35].rstrip() + "…"
        B = [R(0, 0, 440, 130, CARD, 'rx="10"'), f'<rect x="1" y="1" width="438" height="128" rx="10" fill="none" stroke="{LINE}" stroke-width="2"/>',
             f'<g class="fy" style="animation-delay:-{i * 0.7:.1f}s">', identicon(name, 18, 20, 12), '</g>', R(30, 90, 36, 3, "#000000", 'class="shd"'),
             f'<text x="98" y="34" font-family="{FONT}" font-size="15" font-weight="bold" fill="{TEXT}">{esc(name)}</text>']
        for j, ln in enumerate(lines):
            B.append(f'<text x="98" y="{56 + j * 16}" font-family="{FONT}" font-size="12" fill="{MUTED}">{esc(ln)}</text>')
        B.append(f'<text x="98" y="118" font-family="{FONT}" font-size="14" fill="{GREEN}">★ {stars}</text>')
        if lang:
            B += [R(330, 108, 10, 10, LANG_COLORS.get(lang, "#8b949e")), f'<text x="346" y="118" font-family="{FONT}" font-size="12" fill="{MUTED}">{esc(lang)}</text>']
        return (svg(440, 130, "".join(B)))

def activity(d):
    weeks = d["weeks"]
    if not weeks:
        import random; random.seed(7)
        weeks = [[random.choice([0, 0, 1, 2, 3, 6, 11]) for _ in range(7)] for _ in range(26)]
    lv = lambda c: ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"][0 if c == 0 else 1 if c < 3 else 2 if c < 6 else 3 if c < 10 else 4]
    B = [R(0, 0, 900, 220, CARD, 'rx="12"'), f'<rect x="1" y="1" width="898" height="218" rx="12" fill="none" stroke="{LINE}" stroke-width="2"/>',
         f'<text x="32" y="40" font-family="{FONT}" font-size="14" fill="{GREEN}">&gt; ACTIVITY</text>']
    grid_width = 26 * 17 - 3
    grid_x = 42
    for wi, w in enumerate(weeks):
        for di, c in enumerate(w):
            B.append(R(grid_x + wi * 17, 64 + di * 17, 14, 14, lv(c), f'rx="2" class="pl" style="animation-delay:{wi * 0.15 + di * 0.04:.2f}s;animation-duration:4s"'))
    stats_x = 710
    for i, (label, value) in enumerate([
        ("CURRENT STREAK", f'{d["cur"]} days'),
        ("BEST STREAK", f'{d["best"]} days'),
        ("LAST 12 MONTHS", f'{d["year"]:,} contributions')
    ]):
        y = 78 + i * 50
        B += [f'<text x="{stats_x}" y="{y}" text-anchor="middle" font-family="{FONT}" font-size="11" fill="{MUTED}" letter-spacing="1">{label}</text>',
              f'<text x="{stats_x}" y="{y + 24}" text-anchor="middle" font-family="{FONT}" font-size="19" font-weight="bold" fill="{TEXT}">{value}</text>']
    return svg(900, 220, "".join(B))

def night_city(d, weather_data=None, now=None):
    """Stats banner + isometric city, lit by the real Mumbai sky."""
    parsed = []
    for date, count in d.get("city_days") or []:
        try: parsed.append((dt.date.fromisoformat(date), max(0, int(count))))
        except (TypeError, ValueError): continue
    parsed.sort(); parsed = parsed[-371:]
    W, H, TOP = 900, 480, 178
    lit = sum(1 for _, c in parsed if c)
    sun = sun_state(now); el = sun["el"]
    wx = (weather_data or (None, "clear"))[1]
    front = blend([(-6, "#202744"), (10, "#66759f")], el)
    side = blend([(-6, "#151a2d"), (10, "#47547a")], el)
    ox, oy = 400 + 460 * sun["frac"], 150 - 32 * math.sin(math.pi * sun["frac"])

    def iso(week, day, lift=0):
        return (108 + week * 13 - day * 8, TOP + week * 4.2 + day * 4.4 - lift)

    def poly(points, fill):
        return f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="{fill}"/>'

    def box(w0, d0, w1, d1, h, top, f, sd, lift=0):
        a, b, c, e = (w0, d0), (w1, d0), (w1, d1), (w0, d1)
        up = lambda q: iso(*q, lift=lift + h); down = lambda q: iso(*q, lift=lift)
        return (poly([up(e), up(c), down(c), down(e)], f) + poly([up(c), up(b), down(b), down(c)], sd) + poly([up(a), up(b), up(c), up(e)], top))

    B = [f'<clipPath id="card"><rect width="{W}" height="{H}" rx="12"/></clipPath><g clip-path="url(#card)">', R(0, 0, W, H, blend(SKY, el))]

    # anything in the sky stays between the stats bar and the rooftops
    rng = random.Random(5)
    def sky_spot():
        while True:
            x = rng.randrange(16, 880)
            floor = TOP - 80 + max(0, (x - 108) / 13) * 4.2
            if floor < 106: continue
            y = rng.randrange(100, int(floor))
            if abs(x - ox) > 40 or abs(y - oy) > 40: return x, y

    if el < -4 and wx != "rain":
        for i in range(36):
            x, y = sky_spot()
            B.append(R(x, y, 2, 2, "#e6edf3", f'class="tw" style="animation-delay:-{i * 0.37 % 4:.2f}s"'))
        for i in range(min(d["stars"], 30)):          # one gold star per GitHub star
            x, y = sky_spot()
            B.append(f'<g class="tw" style="animation-delay:-{i * 0.6:.1f}s">{R(x, y - 3, 3, 9, "#ffd84a")}{R(x - 3, y, 9, 3, "#ffd84a")}</g>')

    if sun["up"]:
        B.append(f'<g transform="translate({ox:.0f},{oy:.0f})">' + R(-14, -14, 28, 28, "#ffd84a") + R(-8, -20, 16, 6, "#ffd84a") + R(-8, 14, 16, 6, "#ffd84a")
                 + R(-20, -8, 6, 16, "#ffd84a") + R(14, -8, 6, 16, "#ffd84a") + '</g>')
    else:
        B.append(moon_pixels(round(ox), round(oy), sun["moon"]))

    if wx in ("cloud", "rain"):
        cc = blend([(-6, "#3a4260"), (10, "#d5deee")], el)
        for k, (x, y) in enumerate([(300, 108), (560, 100), (760, 164)]):
            if abs(x - ox) > 80 or wx == "rain":
                B.append(f'<g class="cl" style="animation-duration:{22 + k * 5}s">{R(x, y, 56, 12, cc)}{R(x + 12, y - 8, 30, 8, cc)}</g>')
    if wx == "rain":
        for i in range(34):
            x, y = sky_spot()
            B.append(R(x, y - 20, 2, 9, "#9cc4ff", f'class="rn" style="animation-delay:-{i * 0.13 % 1.1:.2f}s"'))

    # the bay: water fills everything below the island
    water = blend([(-6, "#101c3a"), (10, "#2c6391")], el)
    foam = blend([(-6, "#2d4470"), (10, "#8fc3e8")], el)
    B.append(poly([(0, 214), iso(-1, 10), iso(54, 10), (900, 432), (900, H), (0, H)], water))
    for i, (x, y) in enumerate([(120, 300), (175, 340), (24, 262), (420, 390), (500, 420), (610, 452), (130, 466), (360, 452), (850, 464), (445, 440)]):
        B.append(f'<g class="swell" style="animation-delay:-{i * 0.7:.1f}s">{R(x, y, 14, 2, foam)}{R(x + 18, y + 3, 8, 2, foam)}</g>')

    # island and road
    B.append(box(-1, -0.6, 54, 10, 12, "#161d29", "#2b3245", "#222839", lift=-12))
    B.append(poly([iso(-1, 7.6), iso(54, 7.6), iso(54, 9.6), iso(-1, 9.6)], "#2a3142"))
    (x1, y1), (x2, y2) = iso(-1, 8.6), iso(54, 8.6)
    B.append(f'<path d="M{x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f}" stroke="#aab4c8" stroke-width="1.2" stroke-dasharray="7 9" fill="none" class="dh"/>')

    cells = sorted(((i // 7, i % 7, c) for i, (_, c) in enumerate(parsed)), key=lambda t: iso(t[0], t[1])[1])
    for week, day, count in cells:
        h = 3 + min(count, 16) * 4.1
        g = [f'<g class="tower" style="animation-delay:{week * 0.075 - 12:.3f}s">']
        if count:
            roof = ["#1f9d4c", "#2fc45c", "#52e07c", "#b4ffd0"][0 if count < 3 else 1 if count < 6 else 2 if count < 10 else 3]
            g.append(box(week, day, week + .8, day + .8, h, roof, front, side))
            for row in range(min(8, int(h // 8))):
                for col, u in enumerate((.18, .55)):
                    if (week * 3 + day + row + col) % 3 == 0: continue
                    x, y = iso(week + u, day + .8, h - 3 - row * 8)
                    glow = ("#ffd84a" if (week + row * 2 + col) % 4 else "#7fdcff") if el < 3 else "#a9c6ee"   # lamps at night, glass by day
                    g.append(R(round(x, 1), round(y, 1), 1.8, 2.8, glow))
            if count >= 10:
                x, y = iso(week + .4, day + .4, h)
                g.append(R(round(x, 1), round(y - 7, 1), 1.6, 7, "#aab4c8") + R(round(x - .5, 1), round(y - 10, 1), 3, 3, "#ff5d5d", 'class="bk"'))
        else:
            g.append(poly([iso(week, day), iso(week + .8, day), iso(week + .8, day + .8), iso(week, day + .8)], "#2a3344"))
        g.append('</g>')
        B.append("".join(g))

    dx, dy = 55 * 13, 55 * 4.2
    for i, color in enumerate(["#d9622b", "#3ddc84", "#7fb2ff", "#e8c53a"]):
        lane, way = (7.8, "normal") if i % 2 == 0 else (8.9, "reverse")
        B.append(f'<g style="animation:drive {13 + i * 3}s linear -{i * 4.3:.1f}s infinite {way}">{box(-1, lane, -0.1, lane + .6, 5, color, color, "#1b2033", lift=2)}</g>')

    # the stats live in the scene: airship, star, lighthouse and boat
    ink, cream = "#2b2118", "#f3ead0"
    def words(x, y, text, size=11, fill=ink):
        return f'<text x="{x}" y="{y}" text-anchor="middle" font-family="{FONT}" font-size="{size}" font-weight="bold" letter-spacing="1" fill="{fill}">{text}</text>'
    def number(value, cx, y, scale, fill=ink):
        return pixel_text(value, cx - len(value) * scale * 3, y, scale, fill)

    # 1. airship towing the contributions flag
    B += ['<g class="fly"><g class="bob">',
          '<polygon points="24,14 232,14 232,80 24,80 44,47" fill="#f3ead0"/>', R(24, 14, 208, 4, "#d9622b"), R(24, 76, 208, 4, "#d9622b"),
          number(f'{d["year"]:,}', 136, 24, 4), words(136, 70, "CONTRIBUTIONS"),
          R(232, 22, 46, 2, "#c9d3e6"), R(232, 70, 46, 2, "#c9d3e6"),
          R(292, 16, 76, 58, "#d9622b"), R(280, 24, 100, 42, "#d9622b"), R(380, 34, 10, 22, "#d9622b"), R(268, 14, 16, 18, "#f0b070"), R(268, 58, 16, 18, "#f0b070"),
          R(296, 22, 60, 5, "#f0b070"), R(312, 74, 4, 6, cream), R(344, 74, 4, 6, cream), R(304, 79, 52, 11, "#6b4a30"),
          R(312, 82, 7, 5, "#ffd84a"), R(326, 82, 7, 5, "#ffd84a"), R(340, 82, 7, 5, "#ffd84a"), R(390, 30, 3, 30, "#c9d3e6", 'class="bk"'),
          '</g></g>']

    # 2. a giant gold star
    star = "802,4 815,32 846,35 823,56 830,87 802,71 774,87 781,56 758,35 789,32"
    B += [f'<g class="bob" style="animation-delay:-2s"><polygon points="{star}" fill="#ffd84a" stroke="#d99a1e" stroke-width="3"/>',
          number(f'{d["stars"]:,}', 802, 37, 3), words(802, 68, "STARS", 9), '</g>']

    # 3. lighthouse flying the streak
    B += [R(16, 436, 104, 14, "#5d6478"), R(28, 424, 80, 12, "#747c92"),
          '<polygon points="46,424 90,424 82,340 54,340" fill="#f3ead0"/>', '<polygon points="49,396 87,396 85,374 51,374" fill="#d9622b"/>',
          R(50, 336, 36, 6, "#2b3245"), R(56, 316, 24, 20, "#ffd84a", 'class="pl"'), '<polygon points="50,316 86,316 68,300" fill="#d9622b"/>',
          R(88, 345, 16, 3, "#c9d3e6"), R(98, 340, 108, 62, cream, 'rx="3"'), R(98, 340, 108, 5, "#d9622b"),
          number(f'{d["best"]}D', 152, 354, 4), words(152, 394, "BEST STREAK")]
    if el < 3:
        B.append('<polygon points="56,318 0,296 0,344" fill="#ffd84a" opacity="0.25" class="pl"/>')

    # 4. sailboat carrying pull requests
    B += ['<g class="bob" style="animation-delay:-1s">', R(304, 366, 4, 76, "#c9d3e6"),
          R(243, 374, 126, 54, cream), R(243, 374, 126, 4, "#3ddc84"), number(f'{d["prs"]:,}', 306, 385, 3), words(306, 420, "PULL REQUESTS"),
          '<polygon points="236,438 376,438 354,458 258,458" fill="#a8643a"/>', R(236, 434, 140, 6, "#7a5230"), '</g>']

    B += [f'<text x="420" y="470" font-family="{FONT}" font-size="11" fill="#e6edf3">{CITY.upper()} {sun["now"]:%H:%M} · {sun["name"]} · {lit} NIGHTS LIT</text>', '</g>']

    css = f"""
@keyframes wave{{0%{{transform:scaleY(.08)}}11%{{transform:scaleY(1.07)}}15%,80%{{transform:scaleY(1)}}91%,100%{{transform:scaleY(.08)}}}}
@keyframes drive{{0%{{transform:translate(0,0);opacity:0}}6%,92%{{opacity:1}}100%{{transform:translate({dx - 12}px,{dy - 4:.0f}px);opacity:0}}}}
@keyframes fly{{from{{transform:translateX(0)}}to{{transform:translateX(220px)}}}}
@keyframes bob{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(5px)}}}}
@keyframes swell{{0%,100%{{transform:translateX(0)}}50%{{transform:translateX(10px)}}}}
.fly{{animation:fly 24s ease-in-out infinite alternate}}.bob{{animation:bob 4s ease-in-out infinite}}.swell{{animation:swell 5s ease-in-out infinite}}
.tower{{animation:wave 12s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
"""
    return svg(W, H, "".join(B), css)

def render(q):
    global USER
    sec = q.get("section", "room")
    USER = os.environ.get("GH_USER", "guneshbari")   # locked to the owner: nobody can spend your API quota
    d = dict(FALLBACK)
    if sec == "header": return header(q.get("title", "Projects"))
    if sec == "room":
        with ThreadPoolExecutor(max_workers=3) as pool:
            core = pool.submit(load_core, d)
            log = pool.submit(load_log, d)
            conditions = pool.submit(weather)
            weather_data = conditions.result()
            core.result()
            log.result()
        return room(d, weather_data)
    if sec == "city":
        with ThreadPoolExecutor(max_workers=1) as pool:
            conditions = pool.submit(weather)
            load_core(d); load_years(d)
            return night_city(d, conditions.result())
    load_core(d)
    if sec == "about": return about(d)
    if sec == "hud": load_years(d); return hud(d)
    if sec == "card": return card(d, int(q.get("i", 0)))
    if sec == "activity": load_years(d); return activity(d)
    raise ValueError("unknown section")

from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        try: body = render(q)
        except Exception as e:
            body = svg(600, 40, f'<text x="8" y="26" font-family="{FONT}" font-size="14" fill="#f85149">README API error: {esc(str(e))}</text>')
        self.send_response(200)
        self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
        # GitHub re-checks on every view; Vercel's edge serves a <=60s-old copy so your API quota is safe
        live = q.get("section", "room") in ("room", "city")      # sky scenes must not go stale for long
        self.send_header("Cache-Control", f"public, max-age=0, s-maxage=60, stale-while-revalidate={600 if live else 86400}")
        self.end_headers(); self.wfile.write(body.encode("utf-8"))

if __name__ == "__main__":
    os.makedirs("preview", exist_ok=True)
    for name, q in [("room", {"section": "room"}), ("about", {"section": "about"}), ("hud", {"section": "hud"}), ("header", {"section": "header"}),
                    ("card", {"section": "card", "i": "0"}), ("activity", {"section": "activity"})]:
        open(f"preview/{name}.svg", "w").write(render(q))
    print("preview/ written")
