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
    """Contribution island: a city in the sea, lit by the real Mumbai sky. Stats live in the scene."""
    parsed = []
    for date, count in d.get("city_days") or []:
        try: parsed.append((dt.date.fromisoformat(date), max(0, int(count))))
        except (TypeError, ValueError): continue
    parsed.sort(); parsed = parsed[-371:]
    W, H, HORIZON = 900, 520, 140
    lit = sum(1 for _, c in parsed if c)
    sun = sun_state(now); el = sun["el"]; day = el > 0
    wx = (weather_data or (None, "clear"))[1]
    mix = lambda night, noon: blend([(-6, night), (10, noon)], el)      # night colour -> day colour
    ink, cream = "#2b2118", "#f3ead0"

    def iso(week, d_, lift=0):
        return (180 + week * 11.6 - d_ * 7.5, 185 + week * 3.8 + d_ * 4.1 - lift)

    def poly(points, fill, extra=""):
        return f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="{fill}" {extra}/>'

    def box(w0, d0, w1, d1, h, top, f, sd, lift=0):
        a, b, c, e = (w0, d0), (w1, d0), (w1, d1), (w0, d1)
        up = lambda q: iso(*q, lift=lift + h); down = lambda q: iso(*q, lift=lift)
        return (poly([up(e), up(c), down(c), down(e)], f) + poly([up(c), up(b), down(b), down(c)], sd) + poly([up(a), up(b), up(c), up(e)], top))

    def words(x, y, text, size=9, fill=ink):
        return f'<text x="{x}" y="{y}" text-anchor="middle" font-family="{FONT}" font-size="{size}" font-weight="bold" fill="{fill}">{text}</text>'

    def number(value, cx, y, fill=ink):
        return pixel_text(value, cx - len(value) * 6, y, 2, fill)

    B = [f'<clipPath id="card"><rect width="{W}" height="{H}" rx="12"/></clipPath><g clip-path="url(#card)">',
         R(0, 0, W, HORIZON, blend(SKY, el)), R(0, HORIZON, W, H - HORIZON, mix("#101c3a", "#2c6391")), R(0, HORIZON, W, 3, mix("#2d4470", "#8fc3e8"))]

    # ---------- sky ----------
    rng = random.Random(5)
    if el < -4 and wx != "rain":
        for i in range(55):
            B.append(R(rng.randrange(10, 890), rng.randrange(6, 130), 2, 2, "#e6edf3", f'class="tw" style="animation-delay:-{i * 0.37 % 4:.2f}s"'))
        B.append(f'<g class="shoot">{R(0, 0, 22, 2, "#ffffff")}{R(22, 0, 4, 2, "#ffd84a")}</g>')
    ox, oy = 90 + 720 * sun["frac"], 100 - 34 * math.sin(math.pi * sun["frac"])
    if sun["up"]:
        B.append(f'<circle cx="{ox:.0f}" cy="{oy:.0f}" r="27" fill="#ffd84a" opacity="0.25" class="pl"/>'
                 + f'<g transform="translate({ox:.0f},{oy:.0f})">' + R(-12, -12, 24, 24, "#ffd84a") + R(-7, -17, 14, 5, "#ffd84a") + R(-7, 12, 14, 5, "#ffd84a")
                 + R(-17, -7, 5, 14, "#ffd84a") + R(12, -7, 5, 14, "#ffd84a") + '</g>')
    else:
        B.append(moon_pixels(round(ox), round(oy), sun["moon"], 3))
    cloud = mix("#343c5c", "#e8eef8")
    for k in range(7 if wx in ("cloud", "rain") else 4):
        x, y, s_ = (40 + k * 197) % 820, 22 + (k * 41) % 88, 1 + (k % 3) * 0.25
        B.append(f'<g class="cl" style="animation-duration:{20 + k * 4}s;animation-delay:-{k * 7}s"><g transform="translate({x},{y}) scale({s_})">'
                 f'{R(0, 8, 54, 10, cloud)}{R(8, 2, 22, 8, cloud)}{R(24, -3, 18, 12, cloud)}</g></g>')
    if day and wx != "rain":
        def bird(x, y):
            up = R(x, y, 4, 2, ink) + R(x + 4, y + 2, 4, 2, ink) + R(x + 8, y, 4, 2, ink)
            flat = R(x, y + 3, 4, 2, ink) + R(x + 4, y + 2, 4, 2, ink) + R(x + 8, y + 3, 4, 2, ink)
            return f'<g class="flap">{up}</g><g class="flap" style="animation-delay:-.3s">{flat}</g>'
        for k, (y, dur) in enumerate([(74, 26), (112, 34)]):
            B.append(f'<g class="across" style="animation-duration:{dur}s;animation-delay:-{6 + k * 13}s">{bird(0, y)}{bird(20, y + 9)}{bird(38, y - 4)}</g>')
        # hot-air balloon
        B.append('<g class="bob" style="animation-delay:-2s">' + R(846, 68, 30, 34, "#e8657a") + R(840, 74, 42, 22, "#e8657a") + R(856, 68, 10, 34, "#ffd84a")
                 + R(854, 102, 2, 9, ink) + R(866, 102, 2, 9, ink) + R(853, 110, 16, 9, "#7a5230") + '</g>')
    if wx == "rain":
        for i in range(50):
            B.append(R(rng.randrange(10, 890), rng.randrange(10, 130), 2, 9, "#9cc4ff", f'class="rn" style="animation-delay:-{i * 0.13 % 1.1:.2f}s"'))
    foam = mix("#2d4470", "#8fc3e8")
    for i, (x, y) in enumerate([(40, 180), (620, 168), (810, 190), (850, 300), (790, 250), (30, 300), (200, 480), (420, 440), (560, 490), (690, 470), (335, 400), (60, 232)]):
        B.append(f'<g class="swell" style="animation-delay:-{i * 0.7:.1f}s">{R(x, y, 14, 2, foam)}{R(x + 18, y + 3, 8, 2, foam)}</g>')

    # ---------- island: surf, cliff, beach, grass ----------
    coast = [(-4, 2), (-2, -2.5), (8, -3.2), (20, -2.4), (33, -3.4), (46, -2.6), (55, -2), (58, 3), (57.5, 9), (55, 13), (44, 14.2), (30, 13), (18, 14.4), (6, 13.2), (-1, 13.8), (-4, 9)]
    grow = lambda k: [iso(27 + (w - 27) * (1 + k / 31), 5.5 + (q - 5.5) * (1 + k / 9)) for w, q in coast]
    shore = grow(0)
    B += [poly([(x, y + 9) for x, y in grow(1.3)], foam, 'opacity="0.55" class="pl"'), poly([(x, y + 9) for x, y in shore], mix("#4a3b2a", "#a9845a")),
          poly(shore, mix("#6b5a40", "#e6cb8f")), poly(grow(-1.5), mix("#163524", "#4f9d4a"))]

    def tree(w, q, k=1.0):
        x, y = iso(w, q); leaf = mix("#1d4a30", "#2f7d3a")
        return R(round(x - 1.5), round(y - 8 * k), 3, round(8 * k), "#6b4a30") + R(round(x - 6 * k), round(y - 16 * k), round(12 * k), round(9 * k), leaf) + R(round(x - 3 * k), round(y - 20 * k), round(6 * k), round(5 * k), leaf)

    def palm(w, q):
        x, y = (round(v) for v in iso(w, q)); leaf = mix("#1f5a38", "#3dbd6a")
        return (f'<g class="sw" style="transform-origin:{x}px {y}px">' + R(x - 2, y - 24, 4, 24, "#8a5a34") + R(x - 14, y - 27, 12, 4, leaf) + R(x + 2, y - 27, 12, 4, leaf)
                + R(x - 9, y - 32, 8, 5, leaf) + R(x + 1, y - 32, 8, 5, leaf) + R(x - 17, y - 23, 5, 5, leaf) + R(x + 12, y - 23, 5, 5, leaf) + '</g>')

    for i in range(1, 27):
        B.append(tree(i * 2.05, -1.9 - (i % 2) * 0.5, 0.8 + (i % 3) * 0.15))

    # ---------- city ----------
    B.append(box(-1, -0.6, 54, 10, 4, mix("#161d29", "#313a4c"), "#2b3245", "#222839"))
    B.append(poly([iso(-1, 7.6, 4), iso(54, 7.6, 4), iso(54, 9.6, 4), iso(-1, 9.6, 4)], "#2a3142"))
    (x1, y1), (x2, y2) = iso(-1, 8.6, 4), iso(54, 8.6, 4)
    B.append(f'<path d="M{x1:.1f} {y1:.1f} L{x2:.1f} {y2:.1f}" stroke="#aab4c8" stroke-width="1.2" stroke-dasharray="7 9" fill="none" class="dh"/>')
    front, side = mix("#202744", "#66759f"), mix("#151a2d", "#47547a")
    cells = sorted(((i // 7, i % 7, c) for i, (_, c) in enumerate(parsed)), key=lambda t: iso(t[0], t[1])[1])
    for week, wd, count in cells:
        h = 3 + min(count, 16) * 3.8
        g = [f'<g class="tower" style="animation-delay:{week * 0.075 - 12:.3f}s">']
        if count:
            roof = ["#1f9d4c", "#2fc45c", "#52e07c", "#b4ffd0"][0 if count < 3 else 1 if count < 6 else 2 if count < 10 else 3]
            g.append(box(week, wd, week + .8, wd + .8, h, roof, front, side, lift=4))
            for row in range(min(8, int(h // 8))):
                for col, u in enumerate((.18, .55)):
                    if (week * 3 + wd + row + col) % 3 == 0: continue
                    x, y = iso(week + u, wd + .8, h + 1 - row * 7.5)
                    glow = ("#ffd84a" if (week + row * 2 + col) % 4 else "#7fdcff") if el < 3 else "#a9c6ee"
                    g.append(R(round(x, 1), round(y, 1), 1.6, 2.6, glow))
            if count >= 10:
                x, y = iso(week + .4, wd + .4, h + 4)
                g.append(R(round(x, 1), round(y - 6, 1), 1.5, 6, "#aab4c8") + R(round(x - .5, 1), round(y - 9, 1), 3, 3, "#ff5d5d", 'class="bk"'))
        g.append('</g>')
        B.append("".join(g))
    dx, dy = 55 * 11.6, 55 * 3.8
    for i, color in enumerate(["#d9622b", "#3ddc84", "#7fb2ff", "#e8c53a"]):
        lane, way = (7.8, "normal") if i % 2 == 0 else (8.9, "reverse")
        B.append(f'<g style="animation:drive {15 + i * 3}s linear -{i * 4.3:.1f}s infinite {way}">{box(-1, lane, -0.1, lane + .6, 4, color, color, "#1b2033", lift=5)}</g>')

    # beach life
    B += [palm(w, q) for w, q in [(1, 12), (9, 12.2), (24, 11.8), (38, 12.4), (50, 11.8), (55.8, 5), (55.5, 1)]]
    for w, color in [(16, "#e8657a"), (31, "#7fb2ff"), (45, "#ffd84a")]:
        x, y = (round(v) for v in iso(w, 11.8))
        B.append(R(x, y - 10, 2, 10, cream) + R(x - 8, y - 13, 18, 4, color) + R(x - 4, y - 16, 10, 3, color))

    # ---------- stats living in the sea ----------
    # lighthouse on a rock: best streak
    B += ['<polygon points="8,492 30,462 92,458 126,492" fill="#5d6478"/>', '<polygon points="34,462 76,462 69,380 41,380" fill="#f3ead0"/>',
          '<polygon points="37,432 73,432 71,410 39,410" fill="#d9622b"/>', R(39, 375, 32, 5, "#2b3245"), R(45, 359, 20, 16, "#ffd84a", 'class="pl"'),
          '<polygon points="39,359 71,359 55,345" fill="#d9622b"/>']
    if el < 3: B.append('<polygon points="45,361 0,340 0,386" fill="#ffd84a" opacity="0.25" class="pl"/>')
    B += ['<g class="tag">', R(72, 388, 80, 36, cream, 'rx="3"'), R(72, 388, 80, 4, "#d9622b"), number(f'{d["best"]}D', 112, 397), words(112, 420, "BEST STREAK"), '</g>']
    # floating star: GitHub stars
    B += ['<g class="bob" style="animation-delay:-1.5s"><g class="tag">',
          '<polygon points="245,392 257,418 285,421 264,440 270,468 245,454 220,468 226,440 205,421 233,418" fill="#ffd84a" stroke="#d99a1e" stroke-width="3"/>',
          number(f'{d["stars"]:,}', 245, 424), words(245, 449, "STARS", 8), '</g>', R(218, 472, 54, 3, foam), '</g>']
    # sailboat: pull requests
    B += ['<g class="cruise"><g class="bob"><g class="tag">', R(759, 182, 3, 62, "#e6edf3"), R(718, 190, 86, 36, cream), R(718, 190, 86, 4, "#3ddc84"),
          number(f'{d["prs"]:,}', 761, 199), words(761, 222, "PULL REQUESTS"),
          '<polygon points="712,238 812,238 796,254 728,254" fill="#a8643a"/>', R(712, 235, 100, 4, "#7a5230"), '</g></g></g>']

    # ---------- airship: crosses the whole sky and turns around at the edges ----------
    total = f'{d["year"]:,}'
    def ship(right):
        hull_x, flag_x = (150, 0) if right else (0, 138)
        nose, tail = (hull_x + 82, hull_x - 8) if right else (hull_x - 8, hull_x + 82)
        return ('<g class="tag">' + R(flag_x, 16, 118, 36, cream) + R(flag_x, 16, 118, 4, "#d9622b") + R(flag_x, 48, 118, 4, "#d9622b")
                + number(total, flag_x + 59, 25) + words(flag_x + 59, 46, "CONTRIBUTIONS")
                + R(118, 23, 32 if right else 20, 1.5, "#e6edf3") + R(118, 43, 32 if right else 20, 1.5, "#e6edf3")
                + R(hull_x + 10, 14, 62, 40, "#d9622b") + R(hull_x, 21, 82, 26, "#d9622b") + R(nose, 28, 8, 12, "#d9622b") + R(tail, 12, 10, 14, "#f0b070")
                + R(tail, 42, 10, 14, "#f0b070") + R(hull_x + 16, 19, 46, 4, "#f0b070") + R(hull_x + 22, 55, 38, 8, "#6b4a30")
                + R(hull_x + 28, 57, 5, 4, "#ffd84a") + R(hull_x + 39, 57, 5, 4, "#ffd84a") + R(hull_x + 50, 57, 5, 4, "#ffd84a") + '</g>')
    B += [f'<g class="east">{ship(True)}</g>', f'<g class="west" opacity="0">{ship(False)}</g>']

    status = f'{CITY.upper()} {sun["now"]:%H:%M} · {sun["name"]} · {lit} {"DAYS ACTIVE" if day else "NIGHTS LIT"}'
    B += [R(590, 492, 298, 20, "#111820", 'rx="5" opacity="0.85"'), words(739, 506, status, 11, "#e6edf3"), '</g>']

    css = f"""
@keyframes wave{{0%{{transform:scaleY(.08)}}11%{{transform:scaleY(1.07)}}15%,80%{{transform:scaleY(1)}}91%,100%{{transform:scaleY(.08)}}}}
@keyframes drive{{0%{{transform:translate(0,0);opacity:0}}6%,92%{{opacity:1}}100%{{transform:translate({dx - 12:.0f}px,{dy - 4:.0f}px);opacity:0}}}}
@keyframes east{{0%{{transform:translateX(24px);opacity:1}}49.9%{{transform:translateX(636px);opacity:1}}50%,100%{{transform:translateX(636px);opacity:0}}}}
@keyframes west{{0%,49.9%{{transform:translateX(636px);opacity:0}}50%{{transform:translateX(636px);opacity:1}}99.9%{{transform:translateX(24px);opacity:1}}100%{{opacity:0}}}}
@keyframes across{{from{{transform:translateX(-80px)}}to{{transform:translateX(960px)}}}}
@keyframes flap{{0%,49%{{opacity:1}}50%,100%{{opacity:0}}}}
@keyframes shoot{{0%,88%{{transform:translate(700px,10px);opacity:0}}90%{{opacity:1}}100%{{transform:translate(520px,90px) rotate(-24deg);opacity:0}}}}
@keyframes bob{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(4px)}}}}
@keyframes cruise{{from{{transform:translateX(-50px)}}to{{transform:translateX(30px)}}}}
@keyframes swell{{0%,100%{{transform:translateX(0)}}50%{{transform:translateX(10px)}}}}
.tower{{animation:wave 12s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom}}
.east{{animation:east 48s linear infinite}}.west{{animation:west 48s linear infinite}}
.across{{animation:across 30s linear infinite}}.flap{{animation:flap .6s steps(1) infinite}}.shoot{{animation:shoot 9s linear infinite}}
.bob{{animation:bob 4s ease-in-out infinite}}.cruise{{animation:cruise 26s ease-in-out infinite alternate}}.swell{{animation:swell 5s ease-in-out infinite}}
@media (max-width:600px){{.tag{{transform:scale(1.25);transform-box:fill-box;transform-origin:center}}}}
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
