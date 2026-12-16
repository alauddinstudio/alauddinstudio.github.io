"""Paincast's city pressure pages (trial sales plan §3-1, 2026-12-03).

    python3 tools/city_pages.py              fetch MET Norway, write the pages
    python3 tools/city_pages.py --save DIR   also keep MET's answers in DIR
    python3 tools/city_pages.py --from DIR   build from saved answers (no network)

Writes paincast/<city>/index.html for every city in data/paincast_cities.json
and the list of all cities at paincast/pressure/index.html. The GitHub Action
.github/workflows/paincast-cities.yml runs this every morning and commits the
pages. build.py lists the pages in sitemap.xml and links them from the
Paincast page; this script never touches sitemap.xml.

The numbers follow the app (alauddin-apps: apps/paincast/lib/logic/pressure.dart):
an hourly series, the correction to the city's own height from 500 m up,
12-hour changes, 6 hPa = "Big change" (the app's normal setting) and the
day cards' words. Data: MET Norway Locationforecast 2.0, CC BY 4.0, named on
every page. Weather facts only, no health claims
(alauddin-apps: docs/paincast/store_listing/claims.md).
"""

import argparse
import hashlib
import html
import json
import math
import pathlib
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALL_CITIES = json.loads((ROOT / "data" / "paincast_cities.json").read_text(encoding="utf-8"))
# A city with a future "from" date waits (build.py does the same), so pages go live a batch at a time.
CITIES = [c for c in ALL_CITIES if c.get("from", "") <= datetime.now(timezone.utc).date().isoformat()]
HISTORY = ROOT / "data" / "paincast_history"
HISTORY_DAYS = 7
# What usually moves the pressure in each city (hand-written, weather only).
NOTES = json.loads((ROOT / "data" / "paincast_city_notes.json").read_text(encoding="utf-8"))
# Day by day for each city, kept for good: local date -> [lowest, highest, biggest 12-hour change] in hPa,
# from the same saved forecast hours as the history. It grows every day, so each page's record is its own.
RECORD = ROOT / "data" / "paincast_record.json"
SITE = "https://alauddinstudio.com/"
NWS = "https://api.weather.gov/"
MET = "https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat:.2f}&lon={lon:.2f}"
# MET's terms: name the client and give a contact.
AGENT = "alauddinstudio.com Paincast city pages (+https://alauddinstudio.com/paincast/pressure/; hello@alauddinstudio.com)"
PLAY = ("https://play.google.com/store/apps/details?id=com.alauddin.paincast&referrer="
        "utm_source%3Dalauddinstudio.com%26utm_medium%3Dwebsite%26utm_campaign%3D{campaign}")
UTC = timezone.utc
E = html.escape
VER = hashlib.md5(b"".join((ROOT / "assets" / f).read_bytes().replace(b"\r\n", b"\n") for f in ("style.css", "app.js"))).hexdigest()[:8]

STRONG = 6.0            # hPa in 12 hours: "Big change" (Sensitivity.normal in the app)
WATCH = STRONG * 0.6    # from here up: "Changing"
STATION_FROM = 500.0    # metres; PressureSeries.stationFromMeters
THERMAL_WEIGHT = 0.3    # PressureSeries._thermalWeight
HOURLY_HOURS = 60       # MET's steps are hourly for about this long, then 6-hourly

COUNTRY = {
    "US": "United States", "GB": "United Kingdom", "CA": "Canada", "AU": "Australia",
}
LANG = {"US": "en-US", "GB": "en-GB", "CA": "en-CA", "AU": "en-AU"}
# Label, factor from hPa, decimals: the unit people there know.
UNIT = {"US": ("inHg", 0.0295300, 2), "GB": ("hPa", 1.0, 0), "AU": ("hPa", 1.0, 0), "CA": ("kPa", 0.1, 1)}
COLORS = {"calm": "#4FA593", "watch": "#D9A55B", "strong": "#D9786A"}
LEVEL_TEXT = {"calm": "Calm", "watch": "Changing", "strong": "Big change"}

PLAY_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" '
            'd="M3.6 2.3 13.4 12l-9.8 9.7c-.4-.2-.6-.6-.6-1.1V3.4c0-.5.2-.9.6-1.1Zm11 8.5 '
            '2.7-2.7 3.4 2c.9.5.9 1.4 0 1.9l-3.4 2-2.7-2.7-.1-.1.1-.4Zm-1.2 1.2 2.6 2.6-11.7 '
            '6.7 9.1-9.3Zm0-1-9.1-9.3 11.7 6.7-2.6 2.6Z"/></svg>')

CSS = """
.pc { max-width: 880px; margin: 0 auto; }
.pc h1 { margin: 4px 0 6px; font-size: clamp(30px, 6vw, 46px); }
.pc h2 { margin: 28px 0 10px; font-size: clamp(22px, 4.5vw, 28px); }
.pc p { line-height: 1.55; }
.pc a:not(.btn) { color: color-mix(in srgb, var(--c1) 85%, black); }
.pc .crumbs { font-size: 13px; color: var(--ink-soft); margin: 10px 0 0; }
.pc .crumbs a { color: inherit; }
.pc .updated { color: var(--ink-soft); margin: 0 0 12px; font-size: 14px; }
.pc .card { background: var(--card); border: 1px solid var(--card-border); border-radius: 18px; padding: 16px 18px; margin: 14px 0; box-shadow: var(--shadow); }
.pc .answer { font-size: 18px; }
.pc .answer p { margin: 0 0 6px; }
.pc .answer p:last-child { margin: 0; }
.pc .lead-strong { border-left: 6px solid #D9786A; }
.pc .lead-watch { border-left: 6px solid #D9A55B; }
.pc .lead-calm { border-left: 6px solid #4FA593; }
.pc figure { margin: 0; }
.pc svg.chart { width: 100%; height: auto; display: block; }
.pc svg.chart text { font-size: 12px; }
.pc figcaption { font-size: 13px; color: var(--ink-soft); margin-top: 6px; }
.pc .tbl { overflow-x: auto; }
.pc table { width: 100%; border-collapse: collapse; }
.pc th, .pc td { padding: 9px 8px; text-align: left; border-bottom: 1px solid rgba(60, 50, 120, 0.1); font-size: 15px; vertical-align: top; }
.pc th { font-size: 13px; color: var(--ink-soft); font-weight: 800; }
.pc td.n { white-space: nowrap; }
.pc .pill { display: inline-block; padding: 2px 9px; margin-right: 6px; border-radius: 99px; font-size: 12px; font-weight: 800; white-space: nowrap; }
.pc .calm { color: #2F7D6B; background: rgba(79, 165, 147, 0.16); }
.pc .watch { color: #8A5E16; background: rgba(217, 165, 91, 0.22); }
.pc .strong { color: #A9473A; background: rgba(217, 120, 106, 0.2); }
.pc .muted { color: var(--ink-soft); font-size: 13px; white-space: nowrap; }
.pc .cta { display: flex; gap: 16px; align-items: flex-start; }
.pc .cta img { border-radius: 16px; flex: none; }
.pc .cta p { margin: 6px 0 12px; }
.pc .cities { columns: 3 170px; column-gap: 18px; padding: 0; margin: 0; list-style: none; }
.pc .cities li { break-inside: avoid; padding: 4px 0; }
.pc .stale { background: #FFF2D6; border-radius: 12px; padding: 10px 14px; }
.pc .cta-top { margin-top: 12px !important; font-size: 15px; display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
.pc .src { font-size: 13px; color: var(--ink-soft); }
@media (max-width: 560px) {
  .pc .cta { flex-direction: column; }
  .pc th, .pc td { font-size: 14px; padding: 8px 5px; }
  .pc svg.chart text { font-size: 22px; }
  .pc svg.chart .alt { display: none; }
}
"""


# ---------------------------------------------------------------- data

def fetch(city):
    req = urllib.request.Request(MET.format(lat=city["lat"], lon=city["lon"]), headers={"User-Agent": AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.load(res)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def parse(met):
    """MET's compact JSON to (points, altitude); points are (utc time, sea-level hPa, °C or None)."""
    points = []
    for step in met["properties"]["timeseries"]:
        d = step["data"]["instant"]["details"]
        p = d.get("air_pressure_at_sea_level")
        if p is None:
            continue
        t = datetime.fromisoformat(step["time"].replace("Z", "+00:00")).astimezone(UTC)
        points.append((t, float(p), d.get("air_temperature")))
    coords = (met.get("geometry") or {}).get("coordinates") or []
    altitude = float(coords[2]) if len(coords) > 2 and coords[2] is not None else 0.0
    return points, altitude


# ---------------------------------------------------------------- the app's pressure logic

def floor_hour(t):
    return t.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def _minutes(d):
    return int(d.total_seconds() // 60)


def _hourly(pts, first, hours, value):
    out = [0.0] * (hours + 1)
    k = 0
    for h in range(hours + 1):
        t = first + timedelta(hours=h)
        while k < len(pts) - 2 and not pts[k + 1][0] > t:
            k += 1
        a, b = pts[k], pts[min(k + 1, len(pts) - 1)]
        span = _minutes(b[0] - a[0])
        if span <= 0 or not t > a[0]:
            out[h] = value(a)
        else:
            f = min(max(_minutes(t - a[0]) / span, 0.0), 1.0)
            out[h] = value(a) + (value(b) - value(a)) * f
    return out


def _to_station(v, temps, altitude):
    """Sea-level pressure to the pressure at the city's height, kept near the sea-level scale."""
    g, r = 9.80665, 287.05

    def factor(c):
        return math.exp(-g * altitude / (r * (c + 273.15 + 0.0065 * altitude / 2)))

    shift = 1013.25 * (1 - factor(15))
    n = len(v)
    acc = [0.0] * (n + 1)
    for i in range(n):
        acc[i + 1] = acc[i] + temps[i]
    for i in range(n):
        lo = 0 if n <= 25 else min(max(0, i - 12), n - 25)
        hi = n - 1 if n <= 25 else lo + 24
        mean = (acc[hi + 1] - acc[lo]) / (hi - lo + 1)
        v[i] = v[i] * factor(mean + THERMAL_WEIGHT * (temps[i] - mean)) + shift


def level_for(change):
    c = abs(change)
    return "strong" if c >= STRONG else "watch" if c >= WATCH else "calm"


class Series:
    """PressureSeries from the app: hourly hPa from [start] (UTC)."""

    def __init__(self, points, altitude=0.0):
        pts = sorted(points, key=lambda p: p[0])
        self.start = floor_hour(pts[0][0])
        hours = int((floor_hour(pts[-1][0]) - self.start).total_seconds() // 3600)
        self.values = _hourly(pts, self.start, hours, lambda p: p[1])
        self.station = False
        if altitude >= STATION_FROM:
            with_t = [p for p in pts if p[2] is not None]
            if with_t:
                temps = _hourly(with_t, self.start, hours, lambda p: p[2])
                _to_station(self.values, temps, altitude)
                self.station = True

    def time_at(self, i):
        return self.start + timedelta(hours=i)

    @property
    def end(self):
        return self.time_at(len(self.values) - 1)

    def index_of(self, t):
        i = int((floor_hour(t) - self.start).total_seconds() // 3600)
        return i if 0 <= i < len(self.values) else None

    def max_change_at(self, frm, to, centered=False):
        best, at = 0.0, None
        for i in range(12, len(self.values)):
            t = self.time_at(i - 6 if centered else i)
            if t < frm or not t < to:
                continue
            c = self.values[i] - self.values[i - 12]
            if at is None or abs(c) > abs(best):
                best, at = c, i
        return best, at

    def change_window(self, end):
        v = self.values
        total = v[end] - v[end - 12]
        half = abs(total) / 12 / 2
        sign = (total > 0) - (total < 0)

        def moving(k, rate=None):
            return (v[k] - v[k - 1]) * sign >= (half if rate is None else rate)

        a, b = end - 12, end
        while a + 1 < b and not moving(a + 1):
            a += 1
        while b - 1 > a and not moving(b):
            b -= 1
        # Still changing as fast as the average past the 12 h (a fall of a
        # day or more): the hours go on as long as it does (pressure.dart
        # changeWindow, 2026-12-03).
        if total != 0:
            full = abs(total) / 12
            if a == end - 12:
                while a > 0 and moving(a, full):
                    a -= 1
            if b == end:
                while b + 1 < len(v) and moving(b + 1, full):
                    b += 1
        return self.time_at(a), self.time_at(b)

    def events(self, after):
        """Big changes after [after], one per run of strong hours."""
        v, out = self.values, []
        run_start, peak_i, peak = None, 0, 0.0
        for i in range(12, len(v) + 1):
            c = v[i] - v[i - 12] if i < len(v) else 0.0
            strong = i < len(v) and abs(c) >= STRONG
            same_way = run_start is None or (c < 0) == (peak < 0)
            if strong and same_way:
                if run_start is None:
                    run_start = i
                if abs(c) > abs(peak):
                    peak, peak_i = c, i
                continue
            if run_start is not None:
                w = self.change_window(peak_i)
                if self.time_at(peak_i) > after:
                    out.append({"peak": self.time_at(peak_i), "change": peak, "from": w[0], "to": w[1]})
                run_start, peak = None, 0.0
            if strong:
                run_start, peak, peak_i = i, c, i
        return out

    def days(self, now, zone):
        """One summary per local day from now's day, as in the app's forecast screen."""
        out = []
        local = now.astimezone(zone)
        day = datetime(local.year, local.month, local.day, tzinfo=zone).astimezone(UTC)
        while day < self.end:
            d = day.astimezone(zone)
            nxt = (datetime(d.year, d.month, d.day) + timedelta(days=1)).replace(tzinfo=zone).astimezone(UTC)
            in_day = [x for i, x in enumerate(self.values) if day <= self.time_at(i) < nxt]
            if len(in_day) >= 6:
                change, end_i = self.max_change_at(day, nxt, centered=True)
                w = None if end_i is None else self.change_window(end_i)
                out.append({
                    "day": day, "min": min(in_day), "max": max(in_day), "change": change,
                    "level": level_for(change),
                    "from": None if w is None else (w[0] if w[0] > day else day),
                    "to": None if w is None else (w[1] if w[1] < nxt else nxt),
                })
            day = nxt
        return out


# ---------------------------------------------------------------- words and numbers

def unit(city):
    return UNIT[city["country"]]


def value_text(city, hpa, with_unit=True):
    label, factor, dec = unit(city)
    text = f"{hpa * factor:.{dec}f}"
    return f"{text} {label}" if with_unit else text


def both(city, hpa):
    """30.06 inHg (1018 hPa); 1018 hPa; 101.8 kPa (1018 hPa)."""
    main = value_text(city, hpa)
    return main if unit(city)[0] == "hPa" else f"{main} ({hpa:.0f} hPa)"


def range_text(city, lo, hi):
    """29.53–30.42 inHg (1000–1030 hPa); 1000–1030 hPa; 100.0–103.0 kPa (1000–1030 hPa)."""
    main = f"{value_text(city, lo, False)}–{value_text(city, hi)}"
    return main if unit(city)[0] == "hPa" else f"{main} ({lo:.0f}–{hi:.0f} hPa)"


def change_text(city, hpa, sign=True):
    """The app's formatChange: −0.24 inHg, +6.2 hPa, −0.6 kPa."""
    label, factor, _ = unit(city)
    v = hpa * factor
    digits = 2 if label == "inHg" else (1 if abs(v) < 10 else 0)
    text = f"{abs(v):.{digits}f} {label}"
    return (("−" if v < 0 else "+") + text) if sign else text


def threshold_text(city, hpa):
    """6 hPa (0.18 inHg): the threshold in hPa and, if different, the local unit."""
    label = unit(city)[0]
    return f"{hpa:g} hPa" if label == "hPa" else f"{hpa:g} hPa ({change_text(city, hpa, sign=False)})"


def hour_text(city, t):
    local = t.astimezone(ZoneInfo(city["tz"]))
    if city["country"] == "GB":
        return local.strftime("%H:%M")
    h = int(local.strftime("%I"))
    ampm = local.strftime("%p")
    return f"{h} {ampm.lower()}" if city["country"] == "AU" else f"{h} {ampm}"


def day_text(city, t, short=False):
    local = t.astimezone(ZoneInfo(city["tz"]))
    if short:
        return f"{local.strftime('%a')} {local.day}"
    if city["country"] in ("GB", "AU"):
        return f"{local.strftime('%a')} {local.day} {local.strftime('%b')}"
    return f"{local.strftime('%a')}, {local.strftime('%b')} {local.day}"


def part_of_day(city, start, end):
    mid = (start + (end - start) / 2).astimezone(ZoneInfo(city["tz"]))
    return ("overnight" if mid.hour < 6 else "in the morning" if mid.hour < 12
            else "in the afternoon" if mid.hour < 18 else "in the evening")


def day_change_text(city, d, now):
    """The app's dayChangeText: Drop 3 PM–9 PM; Rise in the morning (6-hourly days); Steady all day."""
    if d["level"] == "calm" or d["from"] is None:
        return "Steady all day"
    word = "Drop" if d["change"] < 0 else "Rise"
    if d["to"] > now + timedelta(hours=HOURLY_HOURS):
        return f"{word} {part_of_day(city, d['from'], d['to'])}"
    return f"{word} {hour_text(city, d['from'])}–{hour_text(city, d['to'])}"


def event_when(city, e, now):
    """Tue, Dec 9, 3 PM–9 PM; Tue, Dec 9, in the afternoon (only 6-hourly data there); now until 9 AM."""
    if e["from"] <= now:
        zone = ZoneInfo(city["tz"])
        if e["to"].astimezone(zone).date() == now.astimezone(zone).date():
            return f"now until {hour_text(city, e['to'])}"
        return f"now until {day_text(city, e['to'])}, {hour_text(city, e['to'])}"
    day = day_text(city, e["from"] + (e["to"] - e["from"]) / 2)
    if e["to"] > now + timedelta(hours=HOURLY_HOURS):
        return f"{day}, {part_of_day(city, e['from'], e['to'])}"
    a, b = e["from"].astimezone(ZoneInfo(city["tz"])), e["to"].astimezone(ZoneInfo(city["tz"]))
    if a.date() != b.date():
        return f"{day_text(city, e['from'])}, {hour_text(city, e['from'])} – {day_text(city, e['to'])}, {hour_text(city, e['to'])}"
    return f"{day}, {hour_text(city, e['from'])}–{hour_text(city, e['to'])}"


def event_sentence(city, e, now):
    kind = "drop" if e["change"] < 0 else "rise"
    return f"a {kind} of {change_text(city, e['change'], sign=False)} in 12 hours, {event_when(city, e, now)}"


def full_name(city):
    return f'{city["name"]}, {city["region"]}'


def play(city=None):
    return PLAY.format(campaign=f"pressure-{city['slug']}" if city else "pressure-cities")


# ---------------------------------------------------------------- one city's numbers

def analyse(city, met, now):
    points, altitude = parse(met)
    if len(points) < 24:
        raise ValueError("too few forecast steps")
    s = Series(points, altitude)
    zone = ZoneInfo(city["tz"])
    i_now = s.index_of(now) or 0
    later = s.values[min(i_now + 12, len(s.values) - 1)] - s.values[i_now]
    trend = "falling" if later <= -1 else "rising" if later >= 1 else "steady"
    days = s.days(now, zone)
    events = s.events(now)
    best, best_i = s.max_change_at(now, s.end + timedelta(hours=1))
    biggest = None
    if best_i is not None:
        w = s.change_window(best_i)
        biggest = {"change": best, "from": w[0], "to": w[1], "level": level_for(best)}
    ahead = s.values[i_now:]
    return {
        "series": s, "altitude": altitude, "now_hpa": s.values[i_now], "now_i": i_now, "trend": trend,
        "days": days, "events": events, "biggest": biggest,
        "low": min(ahead), "high": max(ahead), "zone": zone,
    }


# ---------------------------------------------------------------- the last 7 days
#
# MET gives forecasts, not past readings. Each morning's run keeps the next 24
# hours of its own short-range forecast in data/paincast_history/<city>.json
# (UTC hour -> hPa, the same series the page shows). Strung together, those
# make the "last 7 days" part of the page. The page says where they come from.

def hour_key(t):
    return floor_hour(t).strftime("%Y-%m-%dT%H")


def load_history(city):
    f = HISTORY / f'{city["slug"]}.json'
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def update_history(city, a, now, save=True):
    """Adds the next 24 forecast hours to the city's history; returns the past hours as [(utc time, hPa)]."""
    h = load_history(city)
    s, i_now = a["series"], a["now_i"]
    for i in range(i_now, min(i_now + 24, len(s.values))):
        h[hour_key(s.time_at(i))] = round(s.values[i], 2)
    oldest = hour_key(now - timedelta(days=HISTORY_DAYS + 1))
    h = {k: v for k, v in sorted(h.items()) if k >= oldest}
    if save:
        HISTORY.mkdir(parents=True, exist_ok=True)
        (HISTORY / f'{city["slug"]}.json').write_text(json.dumps(h, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    start, end = hour_key(now - timedelta(days=HISTORY_DAYS)), hour_key(now)
    return [(datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=UTC), v) for k, v in h.items() if start <= k < end]


def load_record():
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def update_record(record, city, now):
    """Adds each finished local day in the saved history to the city's record (never changes a day already kept)."""
    zone = ZoneInfo(city["tz"])
    hours = {datetime.strptime(k, "%Y-%m-%dT%H").replace(tzinfo=UTC): v for k, v in load_history(city).items()}
    today = now.astimezone(zone).date()
    days = {}
    for t, v in hours.items():
        days.setdefault(t.astimezone(zone).date(), []).append((t, v))
    mine = record.setdefault(city["slug"], {})
    for d, pts in days.items():
        key = d.isoformat()
        if d >= today or key in mine or len(pts) < 23:  # only full days (23 on a clock-change day)
            continue
        changes = [v - hours[t - timedelta(hours=12)] for t, v in pts if t - timedelta(hours=12) in hours]
        if len(changes) < 20:
            continue
        big = max(changes, key=abs)
        vals = [v for _, v in pts]
        mine[key] = [round(min(vals), 1), round(max(vals), 1), round(big, 1)]


def save_record(record):
    record = {k: dict(sorted(v.items())) for k, v in sorted(record.items())}
    RECORD.write_text(json.dumps(record, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def km(a, b):
    r = math.pi / 180
    x = math.sin((b["lat"] - a["lat"]) * r / 2)
    y = math.sin((b["lon"] - a["lon"]) * r / 2)
    return 12742 * math.asin(math.sqrt(x * x + math.cos(a["lat"] * r) * math.cos(b["lat"] * r) * y * y))


def dist_text(city, d):
    return f"{round(d * 0.621):,} mi" if city["country"] in ("US", "GB") else f"{round(d):,} km"


def nearby(city, n=6):
    """The closest other live cities, any country, with the distance."""
    others = sorted((km(city, c), c) for c in CITIES if c is not city)
    return [(c, d) for d, c in others[:n]]


def date_text(d):
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def local_section(city, a, record):
    """'What to expect': the city's height, what moves its pressure, and our own day-by-day record."""
    name = city["name"]
    parts = []
    m = round(a["altitude"])
    if m >= 30:
        local = 1013.25 * (1 - 2.25577e-5 * m) ** 5.25588
        parts.append(f"<p>{E(name)} sits about {m:,} m ({round(m * 3.28084):,} ft) above sea level. Like most forecasts, "
                     f"this page gives pressure on the sea-level scale, so places can be compared. The air at the city's own "
                     f"height is thinner: on an average day a barometer there that isn't set to sea level reads about "
                     f"{E(both(city, local))}.</p>")
    else:
        parts.append(f"<p>{E(name)} is close to sea level, so the numbers here are close to what a home barometer reads.</p>")
    if NOTES.get(city["slug"]):
        parts.append(f"<p>{E(NOTES[city['slug']])}</p>")
    days = sorted(record.get(city["slug"], {}).items())
    if len(days) >= 3:
        lo = min(days, key=lambda d: d[1][0])
        hi = max(days, key=lambda d: d[1][1])
        big = max(days, key=lambda d: abs(d[1][2]))
        n_big = sum(1 for _, v in days if abs(v[2]) >= STRONG)
        first = datetime.fromisoformat(days[0][0])
        dd = lambda k: date_text(datetime.fromisoformat(k))
        parts.append(
            f"<p><b>Our record for {E(name)}</b> ({len(days)} days since {E(date_text(first))}): the lowest was "
            f"{E(both(city, lo[1][0]))} on {E(dd(lo[0]))} and the highest {E(both(city, hi[1][1]))} on {E(dd(hi[0]))}. "
            f"{n_big} of those days had a big change; the biggest was a {'drop' if big[1][2] < 0 else 'rise'} of "
            f"{E(change_text(city, big[1][2], sign=False))} in 12 hours on {E(dd(big[0]))}.</p>")
        months = {}
        for k, v in days:
            months.setdefault(k[:7], []).append(v)
        if len(months) >= 2:
            rows = "".join(
                f'<tr><td class="n">{datetime.strptime(mo, "%Y-%m").strftime("%b %Y")}</td>'
                f'<td class="n">{value_text(city, min(v[0] for v in vs), False)}–{value_text(city, max(v[1] for v in vs), False)}</td>'
                f'<td class="n">{sum(1 for v in vs if abs(v[2]) >= STRONG)} of {len(vs)}</td></tr>'
                for mo, vs in sorted(months.items(), reverse=True)[:12])
            parts.append(f'<div class="card tbl"><table><thead><tr><th>Month</th><th>Range ({unit(city)[0]})</th>'
                         f'<th>Days with a big change</th></tr></thead><tbody>{rows}</tbody></table></div>')
        parts.append('<p class="muted">The record is built from the short-range forecast this page saves each morning, '
                     'not from station readings.</p>')
    return f"      <h2>Pressure in {E(name)}: what to expect</h2>\n      " + "\n      ".join(parts) + "\n"


# US cities: real readings from the National Weather Service instead. Its
# observations API keeps the last 7 days for each station. barometricPressure
# there is the station's altimeter setting: pressure at the station brought to
# sea level with a standard atmosphere, so it sits on the same scale as the
# rest of the page and the day's heat doesn't fake a change.

def nws_get(path):
    req = urllib.request.Request(path if path.startswith("http") else NWS + path,
                                 headers={"User-Agent": AGENT, "Accept": "application/geo+json"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.load(res)


def nws_station(city):
    """(id, name): the city's own "nws" entry, else the first station NWS lists for the point."""
    if city.get("nws"):
        return city["nws"], city.get("nws_name", city["nws"])
    pt = nws_get(f'points/{city["lat"]:.4f},{city["lon"]:.4f}')
    st = nws_get(pt["properties"]["observationStations"])["features"][0]["properties"]
    return st["stationIdentifier"], st["name"]


def nws_past(city, now):
    """The last 7 days of station readings as [(utc hour, hPa)], one per hour (the hour's last reading)."""
    sid, name = nws_station(city)
    start = (now - timedelta(days=HISTORY_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    by_hour, feats = {}, []
    url = f"stations/{sid}/observations?start={start}"
    for _ in range(6):  # NWS pages 500 readings; busy stations need two or three pages for 7 days
        page = nws_get(url)
        feats += page["features"]
        url = (page.get("pagination") or {}).get("next")
        if not url or not page["features"] or page["features"][-1]["properties"]["timestamp"] < start:
            break
    for f in feats:
        p = f["properties"]
        v = (p.get("barometricPressure") or {}).get("value")
        if v is None:
            continue
        t = datetime.fromisoformat(p["timestamp"]).astimezone(UTC)
        if t > now or t < now - timedelta(days=HISTORY_DAYS):
            continue
        h = floor_hour(t)
        if h not in by_hour or t > by_hour[h][0]:
            by_hour[h] = (t, v / 100)
    past = [(h, round(v, 2)) for h, (_, v) in sorted(by_hour.items())]
    return past, {"id": sid, "name": name}


def past_summary(city, a, past, now, station=None):
    """None until there are at least 12 past hours. With a station the hours are its readings
    and "now" is its latest one; else they are saved forecast hours and "now" is the forecast's."""
    if len(past) < 12:
        return None
    if station:
        latest = past[-1]
        pts = past
        if floor_hour(now) - latest[0] > timedelta(hours=3):
            return None  # the station has gone quiet
    else:
        latest = (floor_hour(now), a["now_hpa"])
        pts = past + [latest]
    hours = (latest[0] - pts[0][0]).total_seconds() / 3600
    by_t = dict(pts)
    ago = by_t.get(latest[0] - timedelta(hours=24))
    vals = [v for _, v in pts]
    return {"hours": hours, "days": max(1, round(hours / 24)), "ago24": ago, "low": min(vals), "high": max(vals),
            "points": pts, "latest": latest[1], "station": station}


def history_chart(city, a, p):
    zone = a["zone"]
    label, factor, dec = unit(city)
    pts = p["points"]
    vals = [v * factor for _, v in pts]
    t0, t1 = pts[0][0], pts[-1][0]
    span = max((t1 - t0).total_seconds(), 3600)
    W, H, L, R, T, B = 720, 220, 72, 10, 14, 44
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.12, 1.5 * factor)
    lo, hi = lo - pad, hi + pad

    def x(t):
        return L + (W - L - R) * (t - t0).total_seconds() / span

    def y(v):
        return T + (H - T - B) * (hi - v) / (hi - lo)

    parts = []
    step = nice_step(hi - lo)
    v = math.ceil(lo / step) * step
    while v <= hi:
        yy = y(v)
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#2B2140" stroke-opacity="0.08"/>')
        tick = f"{v:.{max(dec, 0 if step >= 1 else len(f'{step:g}'.split('.')[1]))}f}"
        parts.append(f'<text x="{L - 8}" y="{yy:.1f}" dy="0.35em" text-anchor="end">{tick}</text>')
        v += step
    local = t0.astimezone(zone)
    day = datetime(local.year, local.month, local.day, tzinfo=zone).astimezone(UTC)
    labels = 0
    while day < t1:
        d = day.astimezone(zone)
        nxt = (datetime(d.year, d.month, d.day) + timedelta(days=1)).replace(tzinfo=zone).astimezone(UTC)
        a0, a1 = max(day, t0), min(nxt, t1)
        if day > t0:
            parts.append(f'<line x1="{x(day):.1f}" x2="{x(day):.1f}" y1="{T}" y2="{H - B}" stroke="#2B2140" stroke-opacity="0.12"/>')
        if (a1 - a0) >= timedelta(hours=8):
            alt = ' class="alt"' if labels % 2 else ""
            labels += 1
            parts.append(f'<text{alt} x="{(x(a0) + x(a1)) / 2:.1f}" y="{H - B + 28}" text-anchor="middle">{E(day_text(city, day, short=True))}</text>')
        day = nxt
    line = "M" + " L".join(f"{x(t):.1f},{y(v * factor):.1f}" for t, v in pts)
    parts.append(f'<path d="{line}" fill="none" stroke="#8B80D9" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>')
    parts.append(f'<circle cx="{x(t1):.1f}" cy="{y(vals[-1]):.1f}" r="4.5" fill="#4B4A9E"/>')
    title = f"Barometric pressure in {full_name(city)} over the last {p['days']} days, {label}"
    desc = f"{range_text(city, p['low'], p['high'])}. The dot is {'the latest reading' if p['station'] else 'now'}."
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ht hd" '
            f'font-family="Nunito, system-ui, sans-serif" font-size="12" fill="#6B6182">'
            f'<title id="ht">{E(title)}</title><desc id="hd">{E(desc)}</desc>' + "".join(parts) + "</svg>")


def past_section(city, a, p):
    if not p:
        return ""
    name = city["name"]
    n = p["days"]
    span = "24 hours" if n <= 1 else f"{n} days"
    lines = []
    if p["ago24"] is not None:
        ch = p["latest"] - p["ago24"]
        lines.append(f"<p>24 hours ago: <b>{E(both(city, p['ago24']))}</b>. {'Latest reading' if p['station'] else 'Now'}: <b>{E(both(city, p['latest']))}</b> "
                     f"({E(change_text(city, ch))} since yesterday).</p>")
    lines.append(f"<p>Range over the last {span}: <b>{E(range_text(city, p['low'], p['high']))}</b>.</p>")
    st = p["station"]
    if st:
        source = (f"Readings from the {E(st['name'])} weather station ({E(st['id'])}), "
                  "National Weather Service. The dot is the latest reading.")
    else:
        source = ("Past hours come from MET Norway's short-range forecast, saved each morning by this page, "
                  "not from a weather station.")
    return f"""      <h2>{E(name)} pressure over the last {span}</h2>
      <div class="card answer">{"".join(lines)}</div>
      <div class="card"><figure>{history_chart(city, a, p)}<figcaption>Pressure in {unit(city)[0]}, local time. {source}</figcaption></figure></div>
"""


# ---------------------------------------------------------------- the chart

def nice_step(span):
    raw = span / 5
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def chart(city, a, short_day=None, title=None, desc=None):
    """short_day, title, desc: another language's words (tools/city_pages_de.py)."""
    s, zone = a["series"], a["zone"]
    label, factor, dec = unit(city)
    start = a["now_i"]
    vals = [v * factor for v in s.values[start:]]
    n = len(vals)
    W, H, L, R, T, B = 720, 280, 72, 10, 14, 44
    lo, hi = min(vals), max(vals)
    pad = max((hi - lo) * 0.12, 1.5 * factor)
    lo, hi = lo - pad, hi + pad

    def x(i):
        return L + (W - L - R) * i / max(n - 1, 1)

    def y(v):
        return T + (H - T - B) * (hi - v) / (hi - lo)

    def xt(t):
        return x((t - s.time_at(start)).total_seconds() / 3600)

    parts = []
    for e in a["events"]:
        x0, x1 = max(L, xt(e["from"])), min(W - R, xt(e["to"]))
        if x1 > x0:
            parts.append(f'<rect x="{x0:.1f}" y="{T}" width="{x1 - x0:.1f}" height="{H - T - B}" fill="{COLORS["strong"]}" opacity="0.16"/>')
    step = nice_step(hi - lo)
    v = math.ceil(lo / step) * step
    while v <= hi:
        yy = y(v)
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="#2B2140" stroke-opacity="0.08"/>')
        tick = f"{v:.{max(dec, 0 if step >= 1 else len(f'{step:g}'.split('.')[1]))}f}"
        parts.append(f'<text x="{L - 8}" y="{yy:.1f}" dy="0.35em" text-anchor="end">{tick}</text>')
        v += step
    # Local midnights, and each day's short name in the middle of its part.
    first = s.time_at(start)
    local = first.astimezone(zone)
    day = datetime(local.year, local.month, local.day, tzinfo=zone).astimezone(UTC)
    last = s.end
    labels = 0
    while day < last:
        d = day.astimezone(zone)
        nxt = (datetime(d.year, d.month, d.day) + timedelta(days=1)).replace(tzinfo=zone).astimezone(UTC)
        a0, a1 = max(day, first), min(nxt, last)
        if day > first:
            parts.append(f'<line x1="{xt(day):.1f}" x2="{xt(day):.1f}" y1="{T}" y2="{H - B}" stroke="#2B2140" stroke-opacity="0.12"/>')
        if (a1 - a0) >= timedelta(hours=8):
            # On phones every other day's name hides (.alt), so the bigger letters fit.
            alt = ' class="alt"' if labels % 2 else ""
            labels += 1
            parts.append(f'<text{alt} x="{(xt(a0) + xt(a1)) / 2:.1f}" y="{H - B + 28}" text-anchor="middle">{E(short_day(day) if short_day else day_text(city, day, short=True))}</text>')
        day = nxt
    line = "M" + " L".join(f"{x(i):.1f},{y(val):.1f}" for i, val in enumerate(vals))
    area = f"{line} L{x(n - 1):.1f},{H - B} L{x(0):.1f},{H - B} Z"
    parts.append(f'<path d="{area}" fill="url(#pcfill)"/>')
    parts.append(f'<path d="{line}" fill="none" stroke="#4B4A9E" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>')
    parts.append(f'<circle cx="{x(0):.1f}" cy="{y(vals[0]):.1f}" r="4.5" fill="#4B4A9E"/>')
    title = title or f"Barometric pressure forecast for {full_name(city)}, {label}"
    desc = desc or (f"{range_text(city, a['low'], a['high'])} over the next {len(a['days'])} days. "
            f"Shaded: big changes ({threshold_text(city, STRONG)} or more in 12 hours).")
    return (f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ct cd" '
            f'font-family="Nunito, system-ui, sans-serif" font-size="12" fill="#6B6182">'
            f'<title id="ct">{E(title)}</title><desc id="cd">{E(desc)}</desc>'
            '<defs><linearGradient id="pcfill" x1="0" x2="0" y1="0" y2="1">'
            '<stop offset="0" stop-color="#8B80D9" stop-opacity="0.35"/><stop offset="1" stop-color="#8B80D9" stop-opacity="0.03"/>'
            '</linearGradient></defs>' + "".join(parts) + "</svg>")


# ---------------------------------------------------------------- pages

def fit(*options, limit=160):
    """The first option that fits in `limit` characters (Google cuts meta text near there).
    If none fits, the last one is cut at a sentence or word end."""
    for o in options:
        if len(o) <= limit:
            return o
    o = options[-1][:limit]
    cut = max(o.rfind(". "), o.rfind(", "), o.rfind(" "))
    return (o[:cut].rstrip(" ,.") + ".") if cut > 80 else o


def head(title, desc, url, lang, schema, depth=2, alternates=()):
    """alternates: (hreflang, url) pairs, written as <link rel="alternate">; include the page itself."""
    up = "../" * depth
    alt = "".join(f'\n  <link rel="alternate" hreflang="{h}" href="{u}">' for h, u in alternates)
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{E(title)}</title>
  <meta name="description" content="{E(desc)}">
  <meta name="theme-color" content="#4B4A9E">
  <meta property="og:title" content="{E(title)}">
  <meta property="og:description" content="{E(desc)}">
  <meta property="og:image" content="{SITE}paincast/icon.png">
  <meta property="og:url" content="{url}">
  <meta property="og:type" content="website">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="canonical" href="{url}">{alt}
  <link rel="icon" href="{up}assets/favicon.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@500;600;700&family=Nunito:wght@500;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{up}assets/style.css?v={VER}">
  <style>:root {{ --c1: #4B4A9E; --c2: #B9B3F0; --bg: #F3F3FC; }}{CSS}</style>
  <script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
</head>
<body class="app-page">
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="{up}"><span class="brand-mark"><img src="{up}assets/logo-icon.svg" alt="" width="36" height="36"></span><span>Alauddin Studio</span></a>
      <nav class="nav"><a href="{up}paincast/">Paincast</a></nav>
    </header>
    <main class="pc">
"""


def foot(depth=2):
    up = "../" * depth
    return f"""      <h2>Pressure guides</h2>
      <ul>
        <li><a href="{up}paincast/normal-barometric-pressure/">What is normal barometric pressure?</a></li>
        <li><a href="{up}paincast/barometric-pressure-and-headaches/">Barometric pressure and headaches</a></li>
        <li><a href="{up}paincast/barometric-pressure-and-joint-pain/">Barometric pressure and joint pain</a></li>
        <li><a href="{up}paincast/barometric-pressure-and-fibromyalgia/">Barometric pressure and fibromyalgia</a></li>
      </ul>
    </main>
  </div>
  <footer class="footer">
    <div class="wrap">
      <p class="copy">Weather information only, not medical advice. Forecast data: <a href="https://api.met.no/" rel="noopener">MET Norway</a>, <a href="https://creativecommons.org/licenses/by/4.0/" rel="noopener">CC BY 4.0</a>.</p>
      <p class="copy">© 2026 <a href="{up}">Alauddin Studio</a> · <a href="mailto:hello@alauddinstudio.com">hello@alauddinstudio.com</a></p>
    </div>
  </footer>
</body>
</html>
"""


def cta(text, city=None, depth=2):
    up = "../" * depth
    return (f'<aside class="card cta"><img src="{up}paincast/icon.png" alt="" width="64" height="64"><div>'
            f'<b>{E(text)}</b><p>Paincast watches the forecast for your own place and keeps a one-tap pain diary, '
            f'so you can see how your entries line up with the pressure.</p>'
            f'<a class="btn" href="{play(city)}" target="_blank" rel="noopener">{PLAY_SVG} Get Paincast on Google Play</a></div></aside>\n')


def stale_note(city, now):
    """Shown only if the daily update stopped and the page is more than a day and a half old."""
    ms = int(now.timestamp() * 1000)
    return (f'<p class="stale" id="stale" hidden>This forecast is from {E(day_text(city, now))}. '
            f'Open Paincast for the latest.</p>\n'
            f'<script>if (Date.now() - {ms} > 129600000) document.getElementById("stale").hidden = false;</script>\n')


def faq(city, a):
    name = city["name"]
    pairs = [
        (f"What is normal barometric pressure in {name}?",
         f"At sea level the average is about {both(city, 1013.25)}. Most days it stays within about "
         f"{range_text(city, 1000, 1030)}. Over the next {len(a['days'])} days {name} is forecast to move within "
         f"{range_text(city, a['low'], a['high'])}."),
        ("What counts as a big pressure change?",
         f"Paincast calls a change of {threshold_text(city, STRONG)} or more within 12 hours a big change, and "
         f"{threshold_text(city, round(WATCH, 1))} or more a change worth watching. In the app you can pick 4, 6 or 8 hPa."),
        ("Why does air pressure fall and rise?",
         "Pressure usually falls as a low-pressure system moves in, often with cloud, wind, rain or snow. "
         "It rises again as the system moves away and calmer weather follows."),
        ("Can pressure changes affect how I feel?",
         "Some people say they feel weather changes, for example as headaches or aching joints. Research is mixed: "
         "some people seem to react and many don't. Paincast lets you log how you feel with one tap and see how your "
         "own entries line up with the pressure. It is weather information, not medical advice."),
        ("Where does this forecast come from?",
         f"From MET Norway's forecast for {name} (CC BY 4.0). This page updates every morning. The Paincast app "
         "checks the forecast through the day and can alert you 24–48 hours before a big change."),
    ]
    if NOTES.get(city["slug"]):
        pairs.insert(2, (f"When does {name} get big pressure changes?", NOTES[city["slug"]]))
    if a["series"].station:
        m = round(a["altitude"])
        pairs.append((f"Why does {name}'s pressure look close to sea level?",
                      f"Forecasts give pressure \"at sea level\" so that places can be compared. {name} is about "
                      f"{m:,} m ({round(m * 3.28084):,} ft) up, where that sea-level number swings with the day's heat. "
                      "This page follows the pressure at the city's own height and keeps it on the familiar sea-level "
                      "scale, so the changes it shows are real ones."))
    return pairs


def faq_html(pairs):
    return '<div class="faqs">' + "".join(
        f'<details class="faq"><summary>{E(q)}</summary><p>{E(x)}</p></details>' for q, x in pairs) + "</div>\n"


def other_cities(current):
    code = current["country"]
    items = "".join(
        f'<li><a href="../{c["slug"]}/">{E(full_name(c))}</a></li>'
        for c in CITIES if c["country"] == code and c is not current)
    return f"<h3>{E(COUNTRY[code])}</h3><ul class=\"cities\">{items}</ul>"


def city_page(city, a, now, p=None, record=None):
    name, slug = city["name"], city["slug"]
    url = f"{SITE}paincast/{slug}/"
    label = unit(city)[0]
    days = a["days"]
    n_days = len(days)
    nxt = a["events"][0] if a["events"] else None
    hour = floor_hour(now)  # the number shown is this hour's
    when_now = f"{hour_text(city, hour)} {hour.astimezone(a['zone']).strftime('%Z')}"
    now_line = (f"<p>Pressure in {E(name)} at {E(when_now)}: <b>{E(both(city, a['now_hpa']))}</b>, "
                f"{a['trend']} over the next 12 hours.</p>")
    if nxt:
        lead_cls = "lead-strong"
        lead = f"<p>Next big change: <b>{E(event_sentence(city, nxt, now))}</b>.</p>"
        meta_next = f"Next big {'drop' if nxt['change'] < 0 else 'rise'}: {event_when(city, nxt, now)}."
    elif a["biggest"] and a["biggest"]["level"] == "watch":
        b = a["biggest"]
        lead_cls = "lead-watch"
        lead = (f"<p>No big change in the next {n_days} days. The largest is "
                f"<b>{E(event_sentence(city, b, now))}</b>.</p>")
        meta_next = f"No big change in the next {n_days} days."
    else:
        lead_cls = "lead-calm"
        lead = f"<p>No big change in the next {n_days} days: the pressure stays fairly steady.</p>"
        meta_next = f"No big change in the next {n_days} days."
    rows = []
    for d in days:
        lvl = d["level"]
        rows.append(
            f'<tr><td class="n">{E(day_text(city, d["day"]))}</td>'
            f'<td class="n">{value_text(city, d["min"], False)}–{value_text(city, d["max"], False)}</td>'
            f'<td><span class="pill {lvl}">{LEVEL_TEXT[lvl]}</span>{E(day_change_text(city, d, now))} '
            f'<span class="muted">{E(change_text(city, d["change"]))}</span></td></tr>')
    updated = f"{day_text(city, now)}, {when_now}"
    # MET's forecast always reaches 9 days. The past part grows from the saved history.
    if p and p["days"] >= 6:
        title = fit(f"{name} Barometric Pressure: Today, Last 7 Days & Forecast",
                    f"{name} Barometric Pressure Today & Forecast", limit=60)
    elif p and p["ago24"] is not None:
        title = fit(f"{name} Barometric Pressure: Today, Last 24 Hours & Forecast",
                    f"{name} Barometric Pressure Today & Forecast", limit=60)
    else:
        title = fit(f"{name} Barometric Pressure Today & 9-Day Forecast",
                    f"{name} Barometric Pressure Today & Forecast", limit=60)
    past_words = f"the last {'7 days' if p['days'] >= 6 else '24 hours'} and " if p and p["ago24"] is not None else ""
    # Lead with the live number: it is what the searcher wants and it changes every day.
    # Google cuts the description near 160 characters, so drop the least useful parts until it fits.
    now_part = f"Barometric pressure in {full_name(city)} now: {both(city, a['now_hpa'])}, {a['trend']}."
    hourly = f"Hour by hour for {past_words}the next 9 days."
    desc = fit(f"{now_part} {hourly} {meta_next} Updated daily.",
               f"{now_part} {hourly} {meta_next}",
               f"{now_part} {meta_next} Updated daily.",
               f"{now_part} {meta_next}",
               f"{now_part} Hour by hour for the next 9 days.")
    pairs = faq(city, a)
    if p and p["ago24"] is not None:
        pairs.insert(0, (f"What was the barometric pressure in {name} yesterday?",
                         f"24 hours ago it was about {both(city, p['ago24'])}; "
                         f"{'the latest reading is' if p['station'] else 'now it is'} {both(city, p['latest'])}, "
                         f"{change_text(city, p['latest'] - p['ago24'])} since then. Over the last "
                         f"{'24 hours' if p['days'] <= 1 else str(p['days']) + ' days'} it moved within "
                         f"{range_text(city, p['low'], p['high'])}."))
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
         "dateModified": now.isoformat(timespec="minutes"), "inLanguage": LANG[city["country"]],
         "about": {"@type": "City", "name": full_name(city),
                   "geo": {"@type": "GeoCoordinates", "latitude": city["lat"], "longitude": city["lon"]}},
         "publisher": {"@type": "Organization", "name": "Alauddin Studio", "url": SITE}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Paincast", "item": f"{SITE}paincast/"},
            {"@type": "ListItem", "position": 2, "name": "Pressure forecast by city", "item": f"{SITE}paincast/pressure/"},
            {"@type": "ListItem", "position": 3, "name": full_name(city), "item": url}]},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in pairs]},
    ]}
    near_html = "".join(f'<li><a href="../{c["slug"]}/">{E(full_name(c))}</a> <span class="muted">{dist_text(city, d)}</span></li>'
                        for c, d in nearby(city))
    note = ""
    if a["series"].station:
        note = (f" Shown at {E(name)}'s own height (about {round(a['altitude']):,} m), "
                "on the sea-level scale, so the day's heat doesn't fake a change.")
    body = f"""      <p class="crumbs"><a href="../">Paincast</a> › <a href="../pressure/">Pressure by city</a> › {E(full_name(city))}</p>
      <h1>{E(name)} barometric pressure today</h1>
      <p class="updated">Next {n_days} days · Updated {E(updated)} · {E(COUNTRY[city["country"]])}</p>
      {stale_note(city, now)}<div class="card answer {lead_cls}">{now_line}{lead}<p class="cta-top"><a class="btn" href="{play(city)}" target="_blank" rel="noopener">{PLAY_SVG} Get alerts for {E(name)}</a> <span class="muted">24–48 hours before big changes</span></p></div>
      <div class="card"><figure>{chart(city, a)}<figcaption>Pressure in {label}, local time. Shaded: big changes ({E(threshold_text(city, STRONG))} or more in 12 hours).{note}</figcaption></figure></div>
{past_section(city, a, p)}      <h2>Next 9 days, day by day</h2>
      <div class="card tbl"><table><thead><tr><th>Day</th><th>Pressure ({label})</th><th>Change</th></tr></thead><tbody>
      {"".join(rows)}
      </tbody></table></div>
{local_section(city, a, record or {})}      {cta(f"Get an alert 24–48 hours before big pressure changes in {name}.", city)}
      <h2>Questions and answers</h2>
      {faq_html(pairs)}
      <h2>Nearby cities</h2>
      <ul class="cities">{near_html}</ul>
      <h2>More cities</h2>
      {other_cities(city)}
      <p>Not near these cities? <a href="../near-me/">Find the closest forecast to you</a>, or see <a href="../pressure/">all {len(CITIES)} cities</a>.</p>
      <p class="src">Data: MET Norway Locationforecast (CC BY 4.0), turned into an hourly series the same way as in the Paincast app. Changes are over 12 hours. Hours after the first {HOURLY_HOURS} come from 6-hourly steps, so those days show a part of the day instead of clock times.{" Past readings: National Weather Service (public domain)." if p and p["station"] else ""}</p>
"""
    return head(title, desc, url, LANG[city["country"]], schema) + body + foot()


def hub_page(results, now):
    url = f"{SITE}paincast/pressure/"
    title = "Barometric Pressure by City: US, UK, Canada, Australia"
    desc = (f"Free 9-day barometric pressure forecasts for {len(CITIES)} cities in the US, UK, Canada and Australia, "
            "updated every morning. See when the next big drop or rise comes.")
    sections = []
    for code, country in COUNTRY.items():
        cities = [c for c in CITIES if c["country"] == code]
        label = UNIT[code][0]
        rows = []
        for c in cities:
            a = results.get(c["slug"])
            if a is None:
                rows.append(f'<tr><td><a href="../{c["slug"]}/">{E(full_name(c))}</a></td><td colspan="2" class="muted">No update today</td></tr>')
                continue
            e = a["events"][0] if a["events"] else None
            if e:
                word = "Drop" if e["change"] < 0 else "Rise"
                cell = (f'<span class="pill strong">{word}</span>{E(event_when(c, e, now))} '
                        f'<span class="muted">{E(change_text(c, e["change"]))}</span>')
            else:
                cell = '<span class="pill calm">Calm</span>No big change'
            rows.append(f'<tr><td><a href="../{c["slug"]}/">{E(full_name(c))}</a></td><td>{cell}</td>'
                        f'<td class="n">{value_text(c, a["low"], False)}–{value_text(c, a["high"], False)}</td></tr>')
        sections.append(f"""      <h2>{E(country)}</h2>
      <div class="card tbl"><table><thead><tr><th>City</th><th>Next big change</th><th>Range ({label})</th></tr></thead><tbody>
      {"".join(rows)}
      </tbody></table></div>""")
    pairs = [
        ("What counts as a big pressure change?",
         f"A change of {STRONG:g} hPa (0.18 inHg) or more within 12 hours. That is what Paincast calls a big change "
         "with its normal setting; in the app you can pick 4, 6 or 8 hPa."),
        ("How often do these pages update?",
         "Every morning, from MET Norway's latest forecast. The Paincast app checks through the day and can alert you "
         "24–48 hours before a big change at your own place."),
        ("My city is not on the list. Can I still get a forecast?",
         "Yes. Paincast gives a forecast for any place in the world: search a city or ZIP code, or use your location."),
    ]
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
         "dateModified": now.isoformat(timespec="minutes"),
         "publisher": {"@type": "Organization", "name": "Alauddin Studio", "url": SITE}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Paincast", "item": f"{SITE}paincast/"},
            {"@type": "ListItem", "position": 2, "name": "Pressure forecast by city", "item": url}]},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in pairs]},
    ]}
    soon = biggest_soon(results, now)
    soon_rows = "".join(
        f'<tr><td><a href="../{c["slug"]}/">{E(full_name(c))}</a></td><td><span class="pill strong">{"Drop" if e["change"] < 0 else "Rise"}</span>'
        f'{E(event_when(c, e, now))}</td><td class="n">{E(change_text(c, e["change"]))}</td></tr>' for _, c, e in soon)
    soon_html = (f"""      <h2 id="this-week">Biggest pressure changes in the next 3 days</h2>
      <div class="card tbl"><table><thead><tr><th>City</th><th>When</th><th>Change in 12 hours</th></tr></thead><tbody>{soon_rows}</tbody></table></div>
      <p>Not sure which city is closest? <a href="../near-me/">Find the forecast near you</a>.</p>""" if soon else
                 '      <p><a href="../near-me/">Find the forecast near you</a>.</p>')
    body = f"""      <p class="crumbs"><a href="../">Paincast</a> › Pressure by city</p>
      <h1>Barometric pressure forecast by city</h1>
      <p class="updated">Updated {now.strftime("%a, %b")} {now.day}, {now.strftime("%H:%M")} UTC · Data: MET Norway</p>
      <div class="card answer lead-calm"><p>The next 9 days of air pressure for {len(CITIES)} cities in the United States, the United Kingdom, Canada and Australia. A big change means {STRONG:g} hPa (0.18 inHg) or more within 12 hours.</p></div>
{soon_html}
{chr(10).join(sections)}
      {cta("Get an alert 24–48 hours before big pressure changes where you live.")}
      <h2>Questions and answers</h2>
      {faq_html(pairs)}
      <p lang="de">Auf Deutsch: <a href="../de/">Luftdruck heute in Deutschland</a></p>
"""
    return head(title, desc, url, "en", schema, alternates=[("en", url), ("de-DE", f"{SITE}paincast/de/"), ("x-default", url)]) + body + foot()


def near_me_page(results, now):
    """/paincast/near-me/: finds the closest city page in the browser. The location never leaves the phone."""
    url = f"{SITE}paincast/near-me/"
    title = "Barometric Pressure Near Me: Today & 9-Day Forecast"
    desc = (f"Find the barometric pressure near you: tap once and we open the nearest of our {len(CITIES)} city "
            "pages, with today's pressure, the last 24 hours and the next 9 days.")
    data = [{"s": c["slug"], "n": full_name(c), "c": c["country"], "a": c["lat"], "o": c["lon"]} for c in CITIES]
    pairs = [
        ("How do I find the barometric pressure near me?",
         "Tap “Use my location”. Your browser asks for permission, then this page opens the forecast for the closest "
         "city we cover. Or pick a city from the list below."),
        ("Is my location sent anywhere?",
         "No. The distance to each city is worked out in your browser. Nothing about your location is sent to us or saved."),
        ("What if there is no city near me?",
         "The Paincast app gives a 9-day pressure forecast for any place in the world, by location, city or ZIP code, "
         "and can alert you 24–48 hours before a big change."),
        ("What is normal barometric pressure?",
         "At sea level the average is about 1013 hPa (29.92 inHg). Most days it stays between about 1000 and 1030 hPa "
         "(29.5 to 30.4 inHg). A change of 6 hPa (0.18 inHg) or more within 12 hours is a big change."),
    ]
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
         "publisher": {"@type": "Organization", "name": "Alauddin Studio", "url": SITE}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Paincast", "item": f"{SITE}paincast/"},
            {"@type": "ListItem", "position": 2, "name": "Pressure near me", "item": url}]},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in pairs]},
    ]}
    lists = "\n".join(
        f'<h3>{E(country)}</h3><ul class="cities">' + "".join(
            f'<li><a href="../{c["slug"]}/">{E(full_name(c))}</a></li>' for c in CITIES if c["country"] == code) + "</ul>"
        for code, country in COUNTRY.items())
    script = """<script>
(function () {
  var cities = %s;
  var btn = document.getElementById("locate"), out = document.getElementById("near");
  function km(a, b, c, d) {
    var r = Math.PI / 180, x = Math.sin((c - a) * r / 2), y = Math.sin((d - b) * r / 2);
    return 12742 * Math.asin(Math.sqrt(x * x + Math.cos(a * r) * Math.cos(c * r) * y * y));
  }
  function show(text) { out.hidden = false; out.innerHTML = text; }
  btn.addEventListener("click", function () {
    if (!navigator.geolocation) { show("Your browser cannot share a location. Pick a city below."); return; }
    btn.disabled = true; btn.textContent = "Finding you…";
    navigator.geolocation.getCurrentPosition(function (p) {
      var la = p.coords.latitude, lo = p.coords.longitude;
      var near = cities.map(function (c) { return { c: c, d: km(la, lo, c.a, c.o) }; })
                       .sort(function (x, y) { return x.d - y.d; }).slice(0, 3);
      var unitMi = near[0].c.c === "US" || near[0].c.c === "GB";
      function dist(d) { return unitMi ? Math.round(d * 0.621) + " mi" : Math.round(d) + " km"; }
      var links = near.map(function (n) {
        return '<li><a href="../' + n.c.s + '/">' + n.c.n + '</a> <span class="muted">' + dist(n.d) + '</span></li>';
      }).join("");
      if (near[0].d <= 150) {
        show('<p>Closest forecast: <b><a href="../' + near[0].c.s + '/">' + near[0].c.n + '</a></b> (' + dist(near[0].d) +
             ' away). Opening it…</p><ul>' + links + '</ul>');
        setTimeout(function () { location.href = "../" + near[0].c.s + "/"; }, 1200);
      } else {
        show('<p>We don’t have a city page near you yet. The closest are:</p><ul>' + links +
             '</ul><p>For your exact place, the Paincast app gives a 9-day forecast anywhere in the world.</p>');
      }
      btn.disabled = false; btn.textContent = "Use my location";
    }, function () {
      show("No location was shared. Pick a city below."); btn.disabled = false; btn.textContent = "Use my location";
    }, { timeout: 15000, maximumAge: 600000 });
  });
})();
</script>
""" % json.dumps(data, separators=(",", ":"))
    body = f"""      <p class="crumbs"><a href="../">Paincast</a> › Pressure near me</p>
      <h1>Barometric pressure near me</h1>
      <p class="updated">{len(CITIES)} cities in the United States, the United Kingdom, Canada and Australia · Updated every morning</p>
      <div class="card answer lead-calm"><p>Tap once to open the pressure forecast closest to you: today's pressure, the last 24 hours and the next 9 days, with the next big drop or rise.</p>
      <p class="cta-top"><button class="btn" id="locate" type="button">Use my location</button> <span class="muted">Your location stays on your phone</span></p>
      <div id="near" hidden></div></div>
      {cta("Get a 9-day forecast for your exact place, and an alert 24–48 hours before big changes.", depth=2)}
      <h2>All cities</h2>
{lists}
      <h2>Questions and answers</h2>
      {faq_html(pairs)}
{script}"""
    return head(title, desc, url, "en", schema) + body + foot()


def biggest_soon(results, now, hours=72, limit=10):
    """The biggest changes starting within the next few days, across all cities."""
    rows = []
    for c in CITIES:
        a = results.get(c["slug"])
        if not a:
            continue
        for e in a["events"]:
            if e["from"] <= now + timedelta(hours=hours):
                rows.append((abs(e["change"]), c, e))
                break
    rows.sort(key=lambda r: -r[0])
    return rows[:limit]


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", metavar="DIR", help="keep MET's answers here")
    ap.add_argument("--from", dest="src", metavar="DIR", help="build from saved answers, no network")
    ap.add_argument("--now", help="ISO time to build for (tests)")
    ap.add_argument("--only", nargs="*", help="city slugs (default: all)")
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now).astimezone(UTC) if args.now else datetime.now(UTC)
    results, failed = {}, []
    record = load_record()
    for i, city in enumerate(CITIES):
        if args.only and city["slug"] not in args.only:
            continue
        try:
            if args.src:
                met = json.loads((pathlib.Path(args.src) / f'{city["slug"]}.json').read_text(encoding="utf-8"))
            else:
                if i:
                    time.sleep(0.4)  # gentle on MET
                met = fetch(city)
                if args.save:
                    out = pathlib.Path(args.save)
                    out.mkdir(parents=True, exist_ok=True)
                    (out / f'{city["slug"]}.json').write_text(json.dumps(met), encoding="utf-8")
            a = analyse(city, met, now)
            past = update_history(city, a, now, save=not args.src)
            if not args.src:
                update_record(record, city, now)
            p = None
            if city["country"] == "US" and not args.src:
                try:
                    obs, station = nws_past(city, now)
                    p = past_summary(city, a, obs, now, station)
                except Exception as e:  # NWS down: fall back to the saved forecast hours
                    print(f'{city["slug"]}: NWS {e}', file=sys.stderr)
            p = p or past_summary(city, a, past, now)
        except Exception as e:  # one city failing keeps its old page
            failed.append(city["slug"])
            print(f'{city["slug"]}: {e}', file=sys.stderr)
            continue
        results[city["slug"]] = a
        page = ROOT / "paincast" / city["slug"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(city_page(city, a, now, p, record), encoding="utf-8", newline="\n")
        e = a["events"][0] if a["events"] else None
        print(f'{city["slug"]:14} {len(a["days"])} days  next: '
              f'{change_text(city, e["change"]) + " " + event_when(city, e, now) if e else "-"}'
              f'{"  (station)" if a["series"].station else ""}')
    if not args.src:
        save_record(record)
    if not args.only:
        hub = ROOT / "paincast" / "pressure" / "index.html"
        hub.parent.mkdir(parents=True, exist_ok=True)
        hub.write_text(hub_page(results, now), encoding="utf-8", newline="\n")
        near = ROOT / "paincast" / "near-me" / "index.html"
        near.parent.mkdir(parents=True, exist_ok=True)
        near.write_text(near_me_page(results, now), encoding="utf-8", newline="\n")
    print(f"{len(results)} pages, {len(failed)} failed" + (f": {' '.join(failed)}" if failed else ""))
    # Half the cities failing means MET or the network is down: fail the run so it shows.
    if len(failed) > len(CITIES) // 2:
        sys.exit(1)


if __name__ == "__main__":
    main()
