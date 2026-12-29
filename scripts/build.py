"""Builds the profile SVGs from live GitHub data. Standard library only.

Run:  python scripts/build.py
GITHUB_TOKEN is optional locally; the workflow provides it.
"""
import datetime as dt
import hashlib
import html
import json
import math
import os
import random
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# ---------------------------------------------------------------- edit here
USER = "aliahmadi1382"
PROMPT = "ali@ahmadi"
ABOUT = [
    ("Builds", "Windows apps, web apps"),
    ("Interfaces", "Persian, English"),
]
PROJECTS = [
    ("Kill Switch", "per-app VPN kill switch"),
    ("Spacio", "disk space, made visible"),
    ("MarketLens", "auto parts price tracker"),
    ("Title Generator", "eBay titles in batches"),
    ("FocusBoard", "Kanban in a single file"),
]
BUTTONS = [
    ("kill-switch", "Kill Switch", "shield", f"https://github.com/{USER}/Kill_Switch"),
    ("title-generator", "Title Generator", "tag", "https://title-generator-nine.vercel.app"),
    ("repositories", "Repositories", "peaks", f"https://github.com/{USER}?tab=repositories"),
]
TELEGRAM = "Noneologist"  # your username without the @; the button appears once this is set
# -------------------------------------------------------------------------

if TELEGRAM:
    BUTTONS.insert(0, ("telegram", "Telegram", "plane", f"https://t.me/{TELEGRAM}"))
RAW = f"https://raw.githubusercontent.com/{USER}/{USER}/main/assets/"
OUT = Path(__file__).resolve().parent.parent / "assets"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
FONT = "ui-monospace,SFMono-Regular,'Cascadia Mono',Menlo,Consolas,'DejaVu Sans Mono',monospace"

# Electric blue into magenta, taken from the AR avatar. Amber is kept for what is lit: moon, lantern, cursor.
THEMES = {
    "dark": dict(
        bg="#0C0820", edge="#2B1F57", ink="#F1ECFF", mute="#A096CC", dots="#4A3D80",
        key="#5CC8FF", accent="#E58BFF", warm="#FFC46B", snow="#FFFFFF", snow2="#C9B8FF",
        hill="#5B3FC4", tree="#38E1E8", orb="#FFE2A8", orb2="#3A2C6B", sky="#CFC4FF",
        g1="#2FB4FF", g2="#8B5CFF", g3="#FF4FD8",
        ramp=["#1B1438", "#40298F", "#7340DB", "#BC5CFA", "#FBC2FF"]),
    "light": dict(
        bg="#F8F5FF", edge="#D9CCF7", ink="#1D1240", mute="#655A8C", dots="#BDB0DF",
        key="#005FB3", accent="#A015B8", warm="#9A4B00", snow="#5B3FD0", snow2="#9C8AE6",
        hill="#7A5FD6", tree="#007F8C", orb="#F08A00", orb2="#F08A00", sky="#8E82BF",
        g1="#0077DB", g2="#6D3BEB", g3="#D0189F",
        ramp=["#E8E1F8", "#CDB4F7", "#A677EE", "#7A35D3", "#430A8A"]),
}


# ---------------------------------------------------------------- data
def fetch(url, body=None):
    headers = {"User-Agent": "profile-readme-builder"}
    if TOKEN and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {TOKEN}"
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
        return r.read().decode("utf-8")


def calendar_graphql():
    query = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}}}"""
    reply = json.loads(fetch("https://api.github.com/graphql", {"query": query, "variables": {"u": USER}}))
    cal = reply["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    level = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"], level[d["contributionLevel"]])
            for w in cal["weeks"] for d in w["contributionDays"]]
    return cal["totalContributions"], days


def calendar_html():
    page = fetch(f"https://github.com/users/{USER}/contributions")
    counts = {}
    for cell, text in re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)', page):
        n = re.match(r"\s*([\d,]+) contribution", text)
        counts[cell] = int(n[1].replace(",", "")) if n else 0
    days = []
    for tag in re.findall(r'<td[^>]*ContributionCalendar-day[^>]*>', page):
        date, cell, lvl = (re.search(p, tag) for p in (r'data-date="([^"]+)"', r'\bid="([^"]+)"', r'data-level="(\d)"'))
        if date and cell and lvl:
            days.append((dt.date.fromisoformat(date[1]), counts[cell[1]], int(lvl[1])))
    total = re.search(r"([\d,]+)\s+contributions?\s+in the last year", page)
    if not days or not total:
        raise RuntimeError("GitHub's contribution page could not be read")
    return int(total[1].replace(",", "")), sorted(days)


def load():
    user = json.loads(fetch(f"https://api.github.com/users/{USER}"))
    repos = json.loads(fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner"))
    own = [r for r in repos if not r["fork"] and r["name"].lower() != USER.lower()]
    langs = {}
    with ThreadPoolExecutor(4) as pool:
        per_repo = list(pool.map(lambda r: json.loads(fetch(r["languages_url"])), own))
    for sizes in per_repo:
        for name, size in sizes.items():
            langs[name] = langs.get(name, 0) + size
    try:
        if not TOKEN:
            raise RuntimeError("no token")
        total, days = calendar_graphql()
    except Exception as e:
        print(f"GraphQL calendar unavailable ({e}); reading the public page", file=sys.stderr)
        total, days = calendar_html()
    weeks = {}
    for d, n, lvl in days:
        sunday = d - dt.timedelta(days=(d.weekday() + 1) % 7)
        weeks.setdefault(sunday, []).append((d, n, lvl))
    last = max(own, key=lambda r: r["pushed_at"])
    return dict(
        since=dt.date.fromisoformat(user["created_at"][:10]), repos=len(own),
        stars=sum(r["stargazers_count"] for r in own), followers=user["followers"],
        langs=sorted(langs.items(), key=lambda kv: -kv[1]), total=total,
        active=sum(n > 0 for _, n, _ in days), weeks=sorted(weeks.items()),
        last=(last["name"], dt.date.fromisoformat(last["pushed_at"][:10])))


# ---------------------------------------------------------------- helpers
def age(a, b):
    y, m, d = b.year - a.year, b.month - a.month, b.day - a.day
    if d < 0:
        m -= 1
        d += (b.replace(day=1) - dt.timedelta(days=1)).day
    if m < 0:
        y, m = y - 1, m + 12
    return ", ".join(f"{n} {u}{'' if n == 1 else 's'}" for n, u in ((y, "year"), (m, "month"), (d, "day")) if n)


def moon(day):
    """Phase 0..1 (0 = new, .5 = full), share of the disc lit, and name."""
    noon = dt.datetime(day.year, day.month, day.day, 12)
    p = ((noon - dt.datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400 / 29.530588853) % 1
    names = ["new moon", "waxing crescent", "first quarter", "waxing gibbous",
             "full moon", "waning gibbous", "last quarter", "waning crescent"]
    return p, (1 - math.cos(2 * math.pi * p)) / 2, names[int(p * 8 + .5) % 8]


def nice(d):
    return f"{d.day} {d:%b}"


def run(x, y, s, cls, cw, extra=""):
    """Text pinned to the character grid, whatever monospace font the viewer has."""
    lead = len(s) - len(s.lstrip(" "))
    s, x = s.strip(" "), x + lead * cw
    if not s:
        return ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" textLength="{len(s) * cw:.1f}"{extra}>'
            f'{html.escape(s)}</text>')


def sweep(name, x1, x2, t):
    return (f'<linearGradient id="{name}" gradientUnits="userSpaceOnUse" x1="{x1:.1f}" y1="0" x2="{x2:.1f}" y2="0">'
            f'<stop offset="0" stop-color="{t["g1"]}"/><stop offset=".5" stop-color="{t["g2"]}"/>'
            f'<stop offset="1" stop-color="{t["g3"]}"/></linearGradient>')


def svg(w, h, t, title, css, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{html.escape(title)}"><title>{html.escape(title)}</title><style>'
            f'text{{font-family:{FONT};white-space:pre}}{css}'
            f'</style><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{t["bg"]}" '
            f'stroke="url(#n)" stroke-opacity=".7"/><defs>{sweep("n", 0, w, t)}</defs>{body}</svg>\n')


# ---------------------------------------------------------------- Damavand
AW, AH = 54, 36


def scene(mode, day):
    """Character grid of (char, class). Sky objects that move are returned separately."""
    rnd = random.Random(5610)  # the summit's height in metres
    grid = [[(" ", "") for _ in range(AW)] for _ in range(AH)]
    peak, top, base = 24, 9, 29

    def surface(c):
        d = max(0, abs(c - peak) - 2.6)
        spread = 13.5 if c < peak else 15.5
        return top + (base - top) * (1 - math.exp(-d / spread)) * 1.16 + .25 * math.sin(c * 1.7)

    rib = [rnd.uniform(-1, 1) for _ in range(AW)]
    for c in range(AW):
        s = surface(c)
        snowline = 5.5 + 3.2 * math.sin(c * 1.25) + 2.2 * rib[c]
        for r in range(AH):
            if r < s:
                continue
            depth, lit = r - s, c + .35 * (r - top) * math.sin(r * .8 + c * .5) > peak + 1
            grain = rnd.random()
            if r - top < 9 and depth < snowline + 2 or depth < .9 and r < 20:
                grid[r][c] = (("@" if grain < .55 else "%", "sn") if lit else ("+" if grain < .5 else "=", "sd"))
            else:
                grid[r][c] = (("#" if grain < .45 else "*", "rk") if lit else (":" if grain < .55 else "-", "rd"))
    for c in range(AW):  # foothills
        h = 29.5 + 1.6 * math.sin(c * .21 + 1) + .9 * math.sin(c * .53)
        for r in range(AH):
            if r >= h:
                grid[r][c] = ("~" if (r * 3 + c) % 7 == 0 else ("=" if rnd.random() < .5 else "-"), "hl")
    # cypresses, the tree of Persian gardens
    shape = [" . ", " # ", "/#\\", "###", "###", "###", " | "]
    for c0, r0, cut in ((4, 28, 0), (9, 29, 1), (45, 28, 0), (50, 29, 1), (40, 30, 2)):
        rows = shape[:1] + shape[1 + cut:]
        for i, line in enumerate(rows):
            for j, ch in enumerate(line):
                if ch != " " and r0 + i < AH:
                    grid[r0 + i][c0 - 1 + j] = (ch, "tr")
    # moon with tonight's real phase, or the sun
    p, _, _ = moon(day)
    cx, cy, ry = 43.5, 5, 3.6
    for r in range(AH):
        for c in range(AW):
            x, y = (c - cx) / (ry * 1.9), (r - cy) / ry
            if x * x + y * y > 1:
                continue
            if mode == "light":
                grid[r][c] = ("@" if x * x + y * y < .55 else "o", "ob")
            else:
                edge = math.cos(2 * math.pi * p) * math.sqrt(max(0, 1 - y * y))
                on = x > edge if p < .5 else x < -edge
                grid[r][c] = (("@" if (c * 5 + r * 3) % 7 else "o", "ob") if on else (".", "od"))
    stars = []
    while mode == "dark" and len(stars) < 26:
        c, r = rnd.randrange(AW), rnd.randrange(0, 19)
        if grid[r][c][0] == " " and all(abs(c - a) + abs(r - b) > 3 for a, b, _ in stars):
            stars.append((c, r, rnd.choice("..+*")))
    return grid, stars, (peak, top)


def art(mode, day, x0, y0, cw, lh):
    grid, stars, (pc, pr) = scene(mode, day)
    out = []
    for r, row in enumerate(grid):
        c, line = 0, ""
        while c < AW:
            cls, start = row[c][1], c
            while c < AW and row[c][1] == cls:
                c += 1
            if cls:
                line += run(x0 + start * cw, y0 + r * lh, "".join(ch for ch, _ in row[start:c]), cls, cw)
        if line:
            # the mountain rises row by row from its foot; the sky is already there
            out.append(f'<g class="up" style="animation-delay:{(AH - r) * .035:.2f}s">{line}</g>')
    for i, (c, r, ch) in enumerate(stars):
        out.append(run(x0 + c * cw, y0 + r * lh, ch, "st", cw, f' style="animation-delay:-{i * .73 % 5:.2f}s"'))
    if mode == "light":
        cloud = ["  .-~~-.", ".(      )~.", " `~~~~~~~`"]
        body = "".join(run(x0 + 3 * cw, y0 + (3 + i) * lh, s, "cl", cw) for i, s in enumerate(cloud))
        out.append(f'<g class="drift">{body}</g>')
    # Damavand still vents gas near its summit
    for i in range(3):
        out.append(run(x0 + (pc - .5 + i * .6) * cw, y0 + (pr - 1) * lh, "~", "sm", cw, f' style="animation-delay:{i * 2}s"'))
    return "".join(out)


def art_css(t):
    fills = dict(sn="snow", sd="snow2", hl="hill", tr="tree", ob="orb", od="orb2",
                 st="sky", cl="sky", sm="snow2")
    css = "".join(f".{k}{{fill:{t[v]}}}" for k, v in fills.items())
    css += ".rk,.rd{fill:url(#k)}.rd{fill-opacity:.55}"
    return css + """
.up{animation:up .5s both ease-out}@keyframes up{from{opacity:.15;transform:translateY(8px)}}
.st{animation:tw 5s infinite ease-in-out}@keyframes tw{50%{opacity:.2}}
.sm{animation:sm 6s infinite linear both}@keyframes sm{0%{opacity:0}25%{opacity:.9}100%{opacity:0;transform:translate(-26px,-34px)}}
.drift{animation:dr 24s infinite alternate ease-in-out}@keyframes dr{to{transform:translateX(46px)}}
.cur{animation:bl 1.1s infinite steps(1)}@keyframes bl{50%{opacity:0}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}.sm{opacity:.5}}"""


# ---------------------------------------------------------------- hero card
def info(data, day, cols):
    _, lit, phase = moon(day)
    rows = [[(PROMPT, "nm"), (" " + "─" * (cols - len(PROMPT) - 1), "dt")]]

    def kv(k, v):
        rows.append([(k, "ky"), (" " + "." * (cols - len(k) - len(v) - 2) + " ", "dt"), (v, "in")])

    def head(s):
        rows.append([])
        rows.append([(s, "hd"), (" " + "─" * (cols - len(s) - 1), "dt")])

    kv("On GitHub for", age(data["since"], day))
    for k, v in ABOUT:
        kv(k, v)
    kv("Moon tonight", f"{phase}, {lit:.0%} lit")
    head("Projects")
    for k, v in PROJECTS:
        kv(k, v)
    head("Languages")
    size = sum(v for _, v in data["langs"]) or 1
    for name, v in data["langs"][:4]:
        rows.append(("bar", name, v / size))
    head("This year")
    kv("Contributions", f"{data['total']:,} over {data['active']} days")
    kv("Repositories", f"{data['repos']}, {data['stars']} star{'' if data['stars'] == 1 else 's'}")
    kv("Last push", f"{data['last'][0]}, {nice(data['last'][1])}")
    return rows


def hero(data, mode, day, mobile):
    t = THEMES[mode]
    fs, cw, lh = (14, 8.4, 20) if mobile else (13, 7.8, 18.2)
    cols = 52 if mobile else 56
    acw, alh = (7.6, 13.4) if mobile else (6.7, 12.6)
    rows = info(data, day, cols)
    if mobile:
        w, ax, ay = 484, 37, 32
        ix, iy = 24, ay + AH * alh + 24
        h = int(iy + (len(rows) + 1) * lh + 18)
    else:
        w, ax = 880, 24
        h = int((len(rows) + 2) * lh + 44)
        ix, iy, ay = 880 - 28 - cols * cw, 40, (h - AH * alh) / 2 + 10
    bar = ix + 17 * cw
    out = [f'<defs>{sweep("k", ax + 6 * acw, ax + 46 * acw, t)}{sweep("b", bar, bar + (cols - 22) * cw * .5, t)}</defs>',
           art(mode, day, ax, ay, acw, alh)]
    y = iy
    for i, row in enumerate(rows):
        g = ""
        if isinstance(row, tuple):
            _, name, share = row
            x1, pct = ix + 17 * cw, f"{share:.0%}"
            bw = (cols - 17 - 5) * cw
            g = (run(ix, y, name, "ky", cw)
                 + f'<rect x="{x1:.1f}" y="{y - 8:.1f}" width="{bw:.1f}" height="7" rx="2" fill="{t["ramp"][0]}"/>'
                 + f'<rect class="gr" x="{x1:.1f}" y="{y - 8:.1f}" width="{bw * share:.1f}" height="7" rx="2" '
                   f'fill="url(#b)" style="transform-origin:{x1:.1f}px 0"/>'
                 + run(ix + (cols - len(pct)) * cw, y, pct, "in", cw))
        else:
            c = 0
            for s, cls in row:
                g += run(ix + c * cw, y, s, cls, cw)
                c += len(s)
        if g:
            out.append(f'<g class="ln" style="animation-delay:{.3 + i * .05:.2f}s">{g}</g>')
        y += lh
    y += lh * .4
    out.append(run(ix, y, ">", "ky", cw)
               + f'<rect class="cur" x="{ix + 2 * cw:.1f}" y="{y - 11:.1f}" width="{cw:.1f}" height="14" fill="{t["warm"]}"/>')
    css = (f'text{{font-size:{fs}px}}.up text,.st,.sm,.cl{{font-size:{acw / .6:.1f}px}}'
           f'.nm{{fill:{t["warm"]};font-weight:700}}.hd{{fill:{t["accent"]};font-weight:700}}'
           f'.ky{{fill:{t["key"]}}}.in{{fill:{t["ink"]}}}.dt{{fill:{t["dots"]}}}'
           '.ln{animation:ln .3s both}@keyframes ln{from{opacity:.15}}'
           '.gr{animation:gr 1s 1.2s both ease-out}@keyframes gr{from{transform:scaleX(0)}}' + art_css(t))
    return svg(w, h, t, f"{PROMPT}: {data['total']:,} contributions in the last year, {data['repos']} repositories", css, "".join(out))


# ---------------------------------------------------------------- the year as a ridge
def trek(xs, ys):
    """Times the walk by slope: strolls the flat, hauls itself uphill step by step, trots down.

    Returns the total seconds, position keys (t, x, y), one (start, end, angle, climbing)
    per week-to-week leg, and the moment each leg is half done.
    """
    beat = .6  # one stride; every duration is a multiple of half a beat so the legs stay in step
    t, keys, legs, mids = 0, [(0, xs[0], ys[0])], [], []
    for i in range(len(xs) - 1):
        dx, rise = xs[i + 1] - xs[i], ys[i] - ys[i + 1]
        angle, start = math.degrees(math.atan2(rise, dx)), t
        climbing = rise > 5
        if climbing:
            n = max(2, round(math.hypot(dx, rise) / 8))
            for k in range(1, n + 1):  # heave up, then hang there for a breath
                x, y = xs[i] + dx * k / n, ys[i] - rise * k / n
                keys += [(t + beat * .45, x, y), (t + beat, x, y)]
                t += beat
        else:
            t += beat if rise > -5 else max(beat, round(math.hypot(dx, rise) / 45 / .3) * .3)
            keys.append((t, xs[i + 1], ys[i + 1]))
        legs.append((start, t, angle, climbing))
        mids.append((start + t) / 2)
        if climbing and (i + 2 == len(xs) or ys[i + 2] > ys[i + 1]):  # catch a breath on top
            t += 2 * beat
            keys.append((t, xs[i + 1], ys[i + 1]))
    t += 2 * beat
    keys.append((t, xs[-1], ys[-1]))
    return t, keys, legs, mids


def climber(t):
    """Two poses, two frames each. Drawn on level ground facing right; the slope tilts them."""
    def limb(*pts):
        return '<polyline points="' + " ".join(f"{x},{y}" for x, y in pts) + '"/>'

    def frame(cls, limbs, head, pack, lamp):
        return (f'<g class="{cls}"><g fill="none" stroke="{t["ink"]}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
                f'{"".join(limb(*pts) for pts in limbs)}</g><circle cx="{head[0]}" cy="{head[1]}" r="2.5" fill="{t["ink"]}"/>'
                f'<rect {pack} rx="1" fill="{t["accent"]}"/><rect x="{lamp[0]}" y="{lamp[1]}" width="{lamp[2]}" height="{lamp[2]}" rx=".8" fill="{t["warm"]}"/></g>')

    upright = 'x="-4.4" y="-14" width="3.8" height="6.5"'
    walk = (frame("fa", [[(0, -7.5), (.8, -13)], [(0, -7.5), (-1.5, -4), (-4, -1)], [(0, -7.5), (2.2, -4), (3.6, -1)], [(.8, -12.4), (5, -9.5)]],
                  (1.6, -16.6), upright, (4, -9.4, 3.4))
            + frame("fb", [[(0, -7.5), (.8, -13)], [(0, -7.5), (.4, -4), (-1, -1)], [(0, -7.5), (1.6, -4), (1, -1)], [(.8, -12.4), (5, -9)]],
                    (1.6, -16.6), upright, (4, -8.9, 3.4)))
    # bent double: one frame reaches, the other pulls the body up to the hands
    climb = (frame("fa", [[(-4, -6), (4, -8.6)], [(-4, -6), (-6.5, -4), (-10, -1)], [(-4, -6), (-.5, -4.6), (-3, -1)],
                          [(4, -8.6), (9, -6.5), (12.5, -1)], [(4, -8.6), (5, -4.5), (6, -1)]],
                   (7.6, -10.8), 'x="-4" y="-12.6" width="7.4" height="4.2" transform="rotate(-18 0 -9)"', (9, -12.2, 2.2))
             + frame("fb", [[(-3, -7.4), (4.4, -7.4)], [(-3, -7.4), (-5.6, -5), (-5.4, -1)], [(-3, -7.4), (1.4, -5.4), (-1, -1)],
                            [(4.4, -7.4), (8.4, -5.4), (8, -1)], [(4.4, -7.4), (3, -4), (4.6, -1)]],
                     (8, -8.4), 'x="-3" y="-12.4" width="7.4" height="4.2"', (9.4, -9.8, 2.2)))
    sweat = "".join(f'<circle class="sw" cx="6" cy="-14" r="1.1" fill="{t["key"]}" style="animation-delay:{d}s"/>' for d in (0, .6))
    return (f'<g class="hk"><g class="tl"><circle cx="5" cy="-9" r="27" fill="url(#l)"/>'
            f'<g class="pw">{walk}</g><g class="pc">{climb}{sweat}</g></g></g>')


def ridge(data, mode, mobile):
    t = THEMES[mode]
    weeks = data["weeks"][-26:] if mobile else data["weeks"][-53:]
    n = len(weeks)
    w, left = (484, 48) if mobile else (880, 56)
    step = (w - left - 24) / n
    cell = step - 3
    foot, tall, gy = 178, 104, 212
    totals = [sum(d[1] for d in days) for _, days in weeks]
    most = max(max(totals), 1)
    xs = [left + i * step + cell / 2 for i in range(n)]
    ys = [foot - 4 - tall * v / most for v in totals]
    h = int(gy + 7 * step + 40)
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"M{xs[0]:.1f},{foot} L{line.replace(' ', ' L')} L{xs[-1]:.1f},{foot} Z"
    fs = 13
    cw = 7.8
    scope = "last 6 months" if mobile else "last year"
    headline = f"{sum(totals) if mobile else data['total']:,} contributions in the {scope}"
    out = [run(24, 34, headline, "in b", cw),
           f'<defs><clipPath id="m"><path d="{area}"/></clipPath>{sweep("r", left, w - 24, t)}<linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
           f'<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity=".15"/>'
           f'</linearGradient><radialGradient id="l"><stop offset="0" stop-color="{t["warm"]}" stop-opacity=".55"/>'
           f'<stop offset="1" stop-color="{t["warm"]}" stop-opacity="0"/></radialGradient><mask id="f"><path d="{area}" fill="url(#g)"/></mask></defs>',
           f'<path d="{area}" fill="url(#r)" fill-opacity=".45" mask="url(#f)"/>']
    # contour lines, clipped to the mountain, like a trail map
    out.append(f'<g clip-path="url(#m)" stroke="url(#r)" stroke-opacity=".35">'
               + "".join(f'<path d="M{left} {y}H{w - 24}"/>' for y in range(foot - 12, foot - tall - 6, -12)) + "</g>")
    out.append(f'<polyline points="{line}" fill="none" stroke="url(#r)" stroke-width="2.5" stroke-linejoin="round"/>')
    k = totals.index(most)
    side = "end" if xs[k] > w / 2 else "start"
    out.append(f'<circle cx="{xs[k]:.1f}" cy="{ys[k]:.1f}" r="4" fill="{t["warm"]}" stroke="{t["bg"]}" stroke-width="2"/>'
               f'<text x="{xs[k] + (-10 if side == "end" else 10):.1f}" y="{ys[k] + 2:.1f}" text-anchor="{side}" class="mu">'
               f'summit: {most} in a week</text>')
    # calendar
    seen, last_x = None, -99
    for i, (sunday, days) in enumerate(weeks):
        x = left + i * step
        first = days[0][0]
        if first.month != seen:
            if seen is not None or first.day <= 14:
                if x - last_x > 30 and x < w - 45:
                    out.append(f'<text x="{x:.1f}" y="{gy - 9}" class="mu">{first:%b}</text>')
                    last_x = x
            seen = first.month
        for d, _, lvl in days:
            r = (d.weekday() + 1) % 7
            out.append(f'<rect x="{x:.1f}" y="{gy + r * step:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.5" fill="{t["ramp"][lvl]}"/>')
    for r, s in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="24" y="{gy + r * step + cell - 2:.1f}" class="mu">{s}</text>')
    ly, lx = h - 24, w - 24 - 5 * 15 - 34
    out.append(f'<text x="{lx - 8}" y="{ly + 10}" text-anchor="end" class="mu">Less</text><text x="{w - 24}" y="{ly + 10}" text-anchor="end" class="mu">More</text>'
               + "".join(f'<rect x="{lx + i * 15}" y="{ly}" width="12" height="12" rx="2.5" fill="{c}"/>' for i, c in enumerate(t["ramp"])))
    # outline of the week the walker is crossing
    out.append(f'<rect class="wk" x="{-step / 2:.1f}" y="{gy - 1.5:.1f}" width="{step:.1f}" height="{7 * step:.1f}" rx="4" '
               f'fill="none" stroke="{t["warm"]}" stroke-width="1.5"/>')
    # the climber: one pass over the year, naming each week as it is crossed
    dur, keys, legs, mids = trek(xs, ys)
    out.append(climber(t))
    # On a phone the readout sits under the headline so the two never collide.
    ry = 56 if mobile else 34
    show = []
    for i, (sunday, _) in enumerate(weeks):
        s = f"week of {nice(sunday)}: {totals[i]}"
        out.append(f'<text x="{24 if mobile else w - 24}" y="{ry}" text-anchor="{"start" if mobile else "end"}" '
                   f'class="rd{" last" if i == n - 1 else ""}" style="animation-name:w{i}">{s}</text>')
        on, off = 100 * (mids[i - 1] if i else 0) / dur, 100 * (mids[i] if i < n - 1 else dur) / dur
        show.append(f"@keyframes w{i}{{" + (f"0%{{opacity:0}}{on:.2f}%{{opacity:1}}" if i else "0%{opacity:1}")
                    + (f"{off:.2f}%,to{{opacity:0}}}}" if i < n - 1 else "to{opacity:1}}"))
    move = "".join(f"{100 * s / dur:.2f}%{{transform:translate({x:.1f}px,{y:.1f}px)}}" for s, x, y in keys)
    beam = "".join(f"{100 * s / dur:.2f}%{{transform:translateX({x:.1f}px)}}" for s, x, _ in keys)
    tilt, pose, was = "0%{transform:rotate(0)}", "0%{opacity:0}", False
    for k, (a, b, angle, climbing) in enumerate(legs):
        # hands and feet follow the slope on the way up; on the way down he only leans back
        turn = -angle if climbing else max(-12, min(14, -angle * .3))
        tilt += f"{100 * (a + .15) / dur:.2f}%,{100 * b / dur:.2f}%{{transform:rotate({turn:.0f}deg)}}"
        if climbing != was:
            pose += f"{100 * a / dur:.2f}%{{opacity:{int(climbing)}}}"
            was = climbing
        top = legs[k + 1][0] if k + 1 < len(legs) else dur
        if climbing and top > b:  # stands up while resting on a summit
            tilt += f"{100 * (b + .2) / dur:.2f}%,{100 * top / dur:.2f}%{{transform:rotate(0)}}"
            pose += f"{100 * b / dur:.2f}%{{opacity:0}}"
            was = False
    walkpose = pose.replace("opacity:0", "opacity:x").replace("opacity:1", "opacity:0").replace("opacity:x", "opacity:1")
    css = (f'text{{font-size:{fs}px}}.b{{font-weight:700}}.in{{fill:{t["ink"]}}}.mu{{fill:{t["mute"]};font-size:11px}}'
           f'.rd{{fill:{t["warm"]};opacity:0;animation:{dur:.1f}s infinite steps(1)}}{"".join(show)}'
           f'.hk{{animation:hk {dur:.1f}s infinite linear;transform:translate({xs[-1]:.1f}px,{ys[-1]:.1f}px)}}@keyframes hk{{{move}}}'
           f'.wk{{animation:wk {dur:.1f}s infinite linear;transform:translateX({xs[-1]:.1f}px)}}@keyframes wk{{{beam}}}'
           f'.tl{{animation:tl {dur:.1f}s infinite linear}}@keyframes tl{{{tilt}to{{transform:rotate(0)}}}}'
           f'.pc{{opacity:0;animation:pc {dur:.1f}s infinite steps(1)}}@keyframes pc{{{pose}to{{opacity:0}}}}'
           f'.pw{{animation:pw {dur:.1f}s infinite steps(1)}}@keyframes pw{{{walkpose}to{{opacity:1}}}}'
           '.fa{animation:fa .6s infinite steps(1)}.fb{opacity:0;animation:fb .6s infinite steps(1)}'
           '@keyframes fa{0%{opacity:1}50%,to{opacity:0}}@keyframes fb{0%{opacity:0}50%,to{opacity:1}}'
           '.sw{opacity:0;animation:sw 1.2s infinite ease-out}@keyframes sw{0%{opacity:1;transform:none}70%,to{opacity:0;transform:translate(-11px,-5px)}}'
           '@media (prefers-reduced-motion:reduce){*{animation:none!important}.last{opacity:1}}')
    return svg(w, h, t, headline, css, "".join(out))


# ---------------------------------------------------------------- buttons
ICONS = {
    "shield": ["1111111", "1000001", "1011101", "1001001", "1001001", "0100010", "0011100"],
    "tag": ["1111000", "1000100", "1010010", "1000001", "0100010", "0010100", "0001000"],
    "plane": ["0000011", "0001101", "0110001", "1000110", "0111010", "0001010", "0000100"],
    "peaks": ["0000000", "0001000", "0011100", "0010110", "0110011", "1100001", "1111111"],
}


def button(label, icon, mode, pos, mobile):
    """The gaps live inside the images, so the row lines up with the cards."""
    t, n = THEMES[mode], len(BUTTONS)
    fs = (11 if n > 3 else 14) if mobile else 14
    w, h, gap, cw = (468 // n, 68, 6, fs * .6) if mobile else (880 // n, 52, 8, fs * .6)
    x0, bw = pos * gap / (n - 1), w - gap
    ix, iy = (x0 + (bw - 21) / 2, 13) if mobile else (x0 + (bw - 33 - len(label) * cw) / 2, 15.5)
    tx, ty = (x0 + (bw - len(label) * cw) / 2, 54) if mobile else (ix + 33, 31)
    px = "".join(f'<rect x="{ix + c * 3:.1f}" y="{iy + r * 3}" width="3" height="3"/>'
                 for r, row in enumerate(ICONS[icon]) for c, on in enumerate(row) if on == "1")
    # each button carries its own slice of the blue-to-magenta sweep
    body = f'<defs>{sweep("s", -pos * w, (n - pos) * w, t)}</defs><g fill="url(#s)">{px}</g>' + run(tx, ty, label, "in", cw)
    card = svg(w, h, t, label, f'text{{font-size:{fs}px}}.in{{fill:{t["ink"]}}}', body)
    return card.replace(f'<rect x=".5" y=".5" width="{w - 1}"', f'<rect x="{x0 + .5:.1f}" y=".5" width="{bw - 1}"', 1).replace("url(#n)", "url(#s)")


def picture(files, name, alt, width):
    def src(variant):
        # the address changes with the drawing, so browsers never mix old and new cards
        file = f"{name}-{variant}.svg"
        return f"{RAW}{file}?v={hashlib.sha256(files[file].encode()).hexdigest()[:10]}"
    return (f'<picture><source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="{src("dark-mobile")}">'
            f'<source media="(max-width: 600px)" srcset="{src("light-mobile")}">'
            f'<source media="(prefers-color-scheme: dark)" srcset="{src("dark")}">'
            f'<img width="{width}" alt="{alt}" src="{src("light")}"></picture>')


def readme(files):
    width = "25%" if len(BUTTONS) == 4 else f"{int(1000 / len(BUTTONS)) / 10}%"
    links = "".join(f'<a href="{url}">{picture(files, "link-" + slug, label, width)}</a>' for slug, label, _, url in BUTTONS)
    return "\n\n".join((
        picture(files, "hero", "Ali Ahmadi builds Windows and web apps in C#, TypeScript and Python. "
                "Mount Damavand drawn in text characters, beside live GitHub stats.", "100%"),
        f"<p>{links}</p>",
        picture(files, "year", "My contributions over the last year, drawn as a mountain ridge above the calendar", "100%"))) + "\n"


def main():
    data, day = load(), dt.datetime.now(dt.timezone.utc).date()
    files = {}
    for mode in THEMES:
        for size in ("", "-mobile"):
            files[f"hero-{mode}{size}.svg"] = hero(data, mode, day, bool(size))
            files[f"year-{mode}{size}.svg"] = ridge(data, mode, bool(size))
            for pos, (slug, label, icon, _) in enumerate(BUTTONS):
                files[f"link-{slug}-{mode}{size}.svg"] = button(label, icon, mode, pos, bool(size))
    OUT.mkdir(exist_ok=True)
    for name, content in files.items():  # only reached when every fetch succeeded
        (OUT / name).write_text(content, encoding="utf-8", newline="\n")
    (OUT.parent / "README.md").write_text(readme(files), encoding="utf-8", newline="\n")
    print(f"{len(files)} files, {data['total']:,} contributions, moon: {moon(day)[2]}")


if __name__ == "__main__":
    main()
