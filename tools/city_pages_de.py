"""German Paincast pressure pages: /paincast/de/ and /paincast/de/<city>/.

    python tools/city_pages_de.py              # fetch MET Norway, write the pages
    python tools/city_pages_de.py --save DIR   # also keep MET's answers
    python tools/city_pages_de.py --from DIR   # build from saved answers (no network)

The numbers come from tools/city_pages.py (same MET forecast, same hourly
series and 12-hour changes as the app). Only the words differ. Cities:
data/paincast_cities_de.json; one with a future "from" date waits, so the
pages go live a batch at a time.

The words follow alauddin-apps docs/paincast/store_listing/claims.md:
weather and the user's own diary only, never what the body will do.
"""
import argparse
import json
import pathlib
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import city_pages as cp
from city_pages import E, STRONG, WATCH, HOURLY_HOURS, PLAY_SVG, UTC, floor_hour

cp.UNIT.setdefault("DE", ("hPa", 1.0, 0))

ROOT = cp.ROOT
SITE = cp.SITE
ALL = json.loads((ROOT / "data" / "paincast_cities_de.json").read_text(encoding="utf-8"))
CITIES = [c for c in ALL if c.get("from", "") <= datetime.now(UTC).date().isoformat()]
OUT = ROOT / "paincast" / "de"

DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]
LEVEL = {"calm": "Ruhig", "watch": "Wechselnd", "strong": "Starke Änderung"}
TREND = {"falling": "fallend", "rising": "steigend", "steady": "gleichbleibend"}


# ---------------------------------------------------------------- words and numbers

def num(v, digits=0):
    return f"{v:.{digits}f}".replace(".", ",")


def hpa(v):
    return f"{num(v)} hPa"


def change(v, sign=True):
    text = f"{num(abs(v), 1 if abs(v) < 10 else 0)} hPa"
    return (("−" if v < 0 else "+") + text) if sign else text


def local(t):
    return t.astimezone(ZoneInfo("Europe/Berlin"))


def hour(t):
    return local(t).strftime("%H:%M")


def zone_name(t):
    return "MESZ" if local(t).dst() else "MEZ"


def day(t, short=False):
    d = local(t)
    if short:
        return f"{DAYS[d.weekday()]} {d.day}."
    return f"{DAYS[d.weekday()]}., {d.day}. {MONTHS[d.month - 1]}"


def part_of_day(start, end):
    h = local(start + (end - start) / 2).hour
    return "nachts" if h < 6 else "vormittags" if h < 12 else "nachmittags" if h < 18 else "abends"


def day_change(d, now):
    if d["level"] == "calm" or d["from"] is None:
        return "Den ganzen Tag stabil"
    word = "Abfall" if d["change"] < 0 else "Anstieg"
    if d["to"] > now + timedelta(hours=HOURLY_HOURS):
        return f"{word} {part_of_day(d['from'], d['to'])}"
    return f"{word} {hour(d['from'])}–{hour(d['to'])}"


def when(e, now):
    if e["from"] <= now:
        if local(e["to"]).date() == local(now).date():
            return f"jetzt bis {hour(e['to'])}"
        return f"jetzt bis {day(e['to'])}, {hour(e['to'])}"
    mid = day(e["from"] + (e["to"] - e["from"]) / 2)
    if e["to"] > now + timedelta(hours=HOURLY_HOURS):
        return f"{mid}, {part_of_day(e['from'], e['to'])}"
    if local(e["from"]).date() != local(e["to"]).date():
        return f"{day(e['from'])}, {hour(e['from'])} – {day(e['to'])}, {hour(e['to'])}"
    return f"{mid}, {hour(e['from'])}–{hour(e['to'])}"


def sentence(e, now):
    kind = "Druckabfall" if e["change"] < 0 else "Druckanstieg"
    return f"{kind} um {change(e['change'], sign=False)} in 12 Stunden, {when(e, now)}"


def play(slug=None):
    return cp.PLAY.format(campaign=f"pressure-de-{slug}" if slug else "pressure-de") + "&hl=de"


# ---------------------------------------------------------------- page parts

def foot():
    return """      <h2>Ratgeber</h2>
      <ul>
        <li><a href="../../../paincast/de/normaler-luftdruck-hpa/">Normaler Luftdruck: Was ist hoch, was niedrig?</a></li>
      </ul>
    </main>
  </div>
  <footer class="footer">
    <div class="wrap">
      <p class="copy">Nur Wetterinformationen, keine medizinische Beratung. Vorhersagedaten: <a href="https://api.met.no/" rel="noopener">MET Norway</a>, <a href="https://creativecommons.org/licenses/by/4.0/deed.de" rel="noopener">CC BY 4.0</a>.</p>
      <p class="copy">© 2026 <a href="../../../">Alauddin Studio</a> · <a href="mailto:hello@alauddinstudio.com">hello@alauddinstudio.com</a></p>
    </div>
  </footer>
</body>
</html>
"""


def cta(text, slug=None, depth=3):
    up = "../" * depth
    return (f'<aside class="card cta"><img src="{up}paincast/icon.png" alt="" width="64" height="64"><div>'
            f'<b>{E(text)}</b><p>Paincast beobachtet die Vorhersage für deinen Ort und hat ein Schmerztagebuch mit einem Tipp. '
            f'So siehst du, wie deine eigenen Einträge zum Luftdruck passen.</p>'
            f'<a class="btn" href="{play(slug)}" target="_blank" rel="noopener">{PLAY_SVG} Paincast bei Google Play</a></div></aside>\n')


def faq(city, a):
    name = city["name"]
    n = len(a["days"])
    pairs = [
        (f"Was ist normaler Luftdruck in {name}?",
         f"Auf Meereshöhe liegt der Durchschnitt bei etwa 1013 hPa. An den meisten Tagen bleibt er zwischen etwa "
         f"1000 und 1030 hPa. In den nächsten {n} Tagen bewegt sich der Luftdruck in {name} voraussichtlich "
         f"zwischen {num(a['low'])} und {hpa(a['high'])}."),
        ("Was ist eine starke Luftdruckänderung?",
         f"Paincast nennt eine Änderung um {num(STRONG)} hPa oder mehr innerhalb von 12 Stunden eine starke Änderung, "
         f"ab {num(WATCH, 1)} hPa eine Änderung, die man im Blick behalten kann. In der App kannst du 4, 6 oder 8 hPa wählen."),
        ("Warum fällt und steigt der Luftdruck?",
         "Der Luftdruck fällt meist, wenn ein Tiefdruckgebiet heranzieht, oft mit Wolken, Wind, Regen oder Schnee. "
         "Zieht es weiter, steigt er wieder und ruhigeres Wetter folgt."),
        ("Was hat Wetterfühligkeit mit dem Luftdruck zu tun?",
         "Manche Menschen sagen, dass sie Wetterwechsel spüren, zum Beispiel als Kopfschmerzen oder Gelenkschmerzen. "
         "Die Forschung ist uneinheitlich: Manche scheinen zu reagieren, viele nicht. Mit Paincast notierst du dein "
         "Befinden mit einem Tipp und siehst, wie deine eigenen Einträge zum Luftdruck passen. Das sind "
         "Wetterinformationen, keine medizinische Beratung."),
        ("Woher kommt diese Vorhersage?",
         f"Aus der Vorhersage von MET Norway für {name} (CC BY 4.0). Diese Seite wird jeden Morgen neu berechnet. "
         "Die Paincast-App prüft die Vorhersage über den Tag und kann dich 24–48 Stunden vor einer starken Änderung hinweisen."),
    ]
    if a["series"].station:
        m = round(a["altitude"])
        pairs.append((f"Warum liegt der Luftdruck in {name} so nah am Meereshöhen-Wert?",
                      f"Vorhersagen geben den Luftdruck „auf Meereshöhe“ an, damit man Orte vergleichen kann. {name} liegt "
                      f"etwa {m} m hoch, wo dieser Wert mit der Tageswärme schwankt. Diese Seite folgt dem Luftdruck in der "
                      "Höhe der Stadt und zeigt ihn auf der gewohnten Meereshöhen-Skala, damit die Änderungen echte sind."))
    return pairs


def faq_html(pairs):
    return cp.faq_html(pairs)


def schema(url, title, desc, now, crumbs, pairs, about=None):
    page = {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": desc,
            "dateModified": now.isoformat(timespec="minutes"), "inLanguage": "de-DE",
            "publisher": {"@type": "Organization", "name": "Alauddin Studio", "url": SITE}}
    if about:
        page["about"] = about
    return {"@context": "https://schema.org", "@graph": [
        page,
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": x}} for q, x in pairs]},
    ]}


def nearby(city, n=5):
    rows = sorted(((cp.km(city, c), c) for c in CITIES if c is not city), key=lambda r: r[0])
    return [(c, d) for d, c in rows[:n]]


# ---------------------------------------------------------------- pages

def city_page(city, a, now):
    name, slug = city["name"], city["slug"]
    url = f"{SITE}paincast/de/{slug}/"
    days = a["days"]
    n = len(days)
    nxt = a["events"][0] if a["events"] else None
    h = floor_hour(now)
    when_now = f"{hour(h)} {zone_name(h)}"
    now_line = (f"<p>Luftdruck in {E(name)} um {E(when_now)}: <b>{E(hpa(a['now_hpa']))}</b>, "
                f"in den nächsten 12 Stunden {TREND[a['trend']]}.</p>")
    if nxt:
        cls = "lead-strong"
        lead = f"<p>Nächste starke Änderung: <b>{E(sentence(nxt, now))}</b>.</p>"
        meta = f"Nächster starker {'Druckabfall' if nxt['change'] < 0 else 'Druckanstieg'}: {when(nxt, now)}."
    elif a["biggest"] and a["biggest"]["level"] == "watch":
        cls = "lead-watch"
        lead = (f"<p>Keine starke Änderung in den nächsten {n} Tagen. Die größte ist ein "
                f"<b>{E(sentence(a['biggest'], now))}</b>.</p>")
        meta = f"Keine starke Änderung in den nächsten {n} Tagen."
    else:
        cls = "lead-calm"
        lead = f"<p>Keine starke Änderung in den nächsten {n} Tagen: Der Luftdruck bleibt recht stabil.</p>"
        meta = f"Keine starke Änderung in den nächsten {n} Tagen."
    rows = "".join(
        f'<tr><td class="n">{E(day(d["day"]))}</td><td class="n">{num(d["min"])}–{num(d["max"])}</td>'
        f'<td><span class="pill {d["level"]}">{LEVEL[d["level"]]}</span>{E(day_change(d, now))} '
        f'<span class="muted">{E(change(d["change"]))}</span></td></tr>' for d in days)
    title = f"Luftdruck {name} aktuell: heute & 9-Tage-Prognose"
    desc = cp.fit(f"Luftdruck in {name} heute und für die nächsten 9 Tage, Stunde für Stunde, in hPa. {meta} Täglich aktualisiert.",
                  f"Luftdruck in {name} heute und für die nächsten 9 Tage, Stunde für Stunde. {meta} Täglich aktualisiert.",
                  f"Luftdruck in {name} heute und für die nächsten 9 Tage, Stunde für Stunde. {meta}",
                  f"Luftdruck in {name} heute und für die nächsten 9 Tage, Stunde für Stunde, in hPa.")
    pairs = faq(city, a)
    sch = schema(url, title, desc, now,
                 [("Paincast", f"{SITE}paincast/"), ("Luftdruck in Deutschland", f"{SITE}paincast/de/"), (name, url)],
                 pairs, {"@type": "City", "name": f"{name}, {city['region']}",
                         "geo": {"@type": "GeoCoordinates", "latitude": city["lat"], "longitude": city["lon"]}})
    svg = cp.chart(city, a, short_day=lambda t: day(t, short=True),
                   title=f"Luftdruck-Prognose für {name}, hPa",
                   desc=f"{num(a['low'])}–{hpa(a['high'])} in den nächsten {n} Tagen. "
                        f"Markiert: starke Änderungen ({num(STRONG)} hPa oder mehr in 12 Stunden).")
    note = ""
    if a["series"].station:
        note = (f" Gezeigt in der Höhe von {E(name)} (etwa {round(a['altitude'])} m) auf der Meereshöhen-Skala, "
                "damit die Tageswärme keine Änderung vortäuscht.")
    near = "".join(f'<li><a href="../{c["slug"]}/">{E(c["name"])}</a> <span class="muted">{round(d)} km</span></li>'
                   for c, d in nearby(city))
    others = "".join(f'<li><a href="../{c["slug"]}/">{E(c["name"])}</a></li>' for c in CITIES if c is not city)
    stale_ms = int(now.timestamp() * 1000)
    body = f"""      <p class="crumbs"><a href="../../">Paincast</a> › <a href="../">Luftdruck in Deutschland</a> › {E(name)}</p>
      <h1>Luftdruck {E(name)} heute</h1>
      <p class="updated">Nächste {n} Tage · Aktualisiert {E(day(now))}, {E(when_now)} · {E(city["region"])}</p>
      <p class="stale" id="stale" hidden>Stand: {E(day(now))} – die neueste Vorhersage gibt es in Paincast.</p>
      <script>if (Date.now() - {stale_ms} > 129600000) document.getElementById("stale").hidden = false;</script>
      <div class="card answer {cls}">{now_line}{lead}<p class="cta-top"><a class="btn" href="{play(slug)}" target="_blank" rel="noopener">{PLAY_SVG} Hinweise für {E(name)}</a> <span class="muted">24–48 Stunden vor starken Änderungen</span></p></div>
      <div class="card"><figure>{svg}<figcaption>Luftdruck in hPa, Ortszeit. Markiert: starke Änderungen ({num(STRONG)} hPa oder mehr in 12 Stunden).{note}</figcaption></figure></div>
      <h2>Die nächsten {n} Tage im Überblick</h2>
      <div class="card tbl"><table><thead><tr><th>Tag</th><th>Luftdruck (hPa)</th><th>Änderung</th></tr></thead><tbody>
      {rows}
      </tbody></table></div>
      {cta(f"Ein Hinweis 24–48 Stunden vor starken Luftdruckänderungen in {name}.", slug)}
      <h2>Fragen und Antworten</h2>
      {faq_html(pairs)}
      <h2>Städte in der Nähe</h2>
      <ul class="cities">{near}</ul>
      <h2>Weitere Städte</h2>
      <ul class="cities">{others}</ul>
      <p class="src">Daten: MET Norway Locationforecast (CC BY 4.0), zu einer stündlichen Reihe umgerechnet wie in der Paincast-App. Änderungen über 12 Stunden. Stunden nach den ersten {HOURLY_HOURS} kommen aus 6-stündlichen Schritten, deshalb zeigen diese Tage eine Tageszeit statt Uhrzeiten.</p>
"""
    return cp.head(title, desc, url, "de-DE", sch, depth=3, alternates=[("de-DE", url)]) + body + foot()


def hub_page(results, now):
    url = f"{SITE}paincast/de/"
    title = "Luftdruck heute in Deutschland: 9-Tage-Prognose"
    desc = (f"Luftdruck aktuell und für die nächsten 9 Tage in {len(CITIES)} deutschen Städten, jeden Morgen neu. "
            "Wann kommt der nächste starke Druckabfall oder -anstieg?")
    rows, soon = [], []
    for c in CITIES:
        a = results.get(c["slug"])
        link = f'<a href="{c["slug"]}/">{E(c["name"])}</a>'
        if a is None:
            rows.append(f'<tr><td>{link}</td><td colspan="2" class="muted">Heute kein Update</td></tr>')
            continue
        e = a["events"][0] if a["events"] else None
        if e:
            word = "Abfall" if e["change"] < 0 else "Anstieg"
            cell = f'<span class="pill strong">{word}</span>{E(when(e, now))} <span class="muted">{E(change(e["change"]))}</span>'
            if e["from"] <= now + timedelta(hours=72):
                soon.append((abs(e["change"]), c, e))
        else:
            cell = '<span class="pill calm">Ruhig</span>Keine starke Änderung'
        rows.append(f'<tr><td>{link}</td><td>{cell}</td><td class="n">{num(a["now_hpa"])}</td></tr>')
    soon.sort(key=lambda r: -r[0])
    soon_html = ""
    if soon:
        soon_rows = "".join(
            f'<tr><td><a href="{c["slug"]}/">{E(c["name"])}</a></td><td><span class="pill strong">'
            f'{"Abfall" if e["change"] < 0 else "Anstieg"}</span>{E(when(e, now))}</td><td class="n">{E(change(e["change"]))}</td></tr>'
            for _, c, e in soon[:10])
        soon_html = f"""      <h2>Die stärksten Änderungen der nächsten 3 Tage</h2>
      <div class="card tbl"><table><thead><tr><th>Stadt</th><th>Wann</th><th>Änderung in 12 Stunden</th></tr></thead><tbody>{soon_rows}</tbody></table></div>
"""
    pairs = [
        ("Was ist normaler Luftdruck?",
         "Auf Meereshöhe liegt der Durchschnitt bei etwa 1013 hPa. An den meisten Tagen bleibt er zwischen etwa 1000 und "
         "1030 hPa. Wichtiger als der Wert ist oft die Änderung: Um 6 hPa oder mehr in 12 Stunden ist eine starke Änderung."),
        ("Wie oft werden diese Seiten aktualisiert?",
         "Jeden Morgen, aus der neuesten Vorhersage von MET Norway. Die Paincast-App prüft über den Tag und kann dich "
         "24–48 Stunden vor einer starken Änderung an deinem Ort hinweisen."),
        ("Was hat Wetterfühligkeit mit dem Luftdruck zu tun?",
         "Manche Menschen sagen, dass sie Wetterwechsel spüren, zum Beispiel als Kopfschmerzen oder Gelenkschmerzen. "
         "Die Forschung ist uneinheitlich: Manche scheinen zu reagieren, viele nicht. Ein Tagebuch neben dem Luftdruck "
         "zeigt dir dein eigenes Muster. Das sind Wetterinformationen, keine medizinische Beratung."),
        ("Meine Stadt fehlt. Bekomme ich trotzdem eine Prognose?",
         "Ja. Paincast zeigt die Luftdruck-Prognose für jeden Ort der Welt: Stadt oder Postleitzahl suchen oder den Standort nutzen."),
    ]
    sch = schema(url, title, desc, now,
                 [("Paincast", f"{SITE}paincast/"), ("Luftdruck in Deutschland", url)], pairs)
    body = f"""      <p class="crumbs"><a href="../">Paincast</a> › Luftdruck in Deutschland</p>
      <h1>Luftdruck heute in Deutschland</h1>
      <p class="updated">Aktualisiert {E(day(now))}, {hour(now)} {zone_name(now)} · Daten: MET Norway</p>
      <div class="card answer lead-calm"><p>Der Luftdruck der nächsten 9 Tage für {len(CITIES)} deutsche Städte. Eine starke Änderung heißt: um {num(STRONG)} hPa oder mehr innerhalb von 12 Stunden.</p></div>
{soon_html}      <h2>Alle Städte</h2>
      <div class="card tbl"><table><thead><tr><th>Stadt</th><th>Nächste starke Änderung</th><th>Jetzt (hPa)</th></tr></thead><tbody>
      {"".join(rows)}
      </tbody></table></div>
      {cta("Ein Hinweis 24–48 Stunden vor starken Luftdruckänderungen an deinem Ort.", depth=2)}
      <h2>Fragen und Antworten</h2>
      {faq_html(pairs)}
      <p lang="en">In English: <a href="../pressure/">pressure forecast for the US, UK, Canada and Australia</a></p>
"""
    return cp.head(title, desc, url, "de-DE", sch, depth=2,
                   alternates=[("de-DE", url), ("en", f"{SITE}paincast/pressure/"), ("x-default", f"{SITE}paincast/pressure/")]) + body + foot().replace("../../../", "../../")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", metavar="DIR")
    ap.add_argument("--from", dest="src", metavar="DIR")
    ap.add_argument("--now", help="ISO time to build for (tests)")
    args = ap.parse_args()
    now = datetime.fromisoformat(args.now).astimezone(UTC) if args.now else datetime.now(UTC)
    results, failed = {}, []
    for i, city in enumerate(CITIES):
        try:
            if args.src:
                met = json.loads((pathlib.Path(args.src) / f'{city["slug"]}.json').read_text(encoding="utf-8"))
            else:
                if i:
                    time.sleep(0.4)  # gentle on MET
                met = cp.fetch(city)
                if args.save:
                    out = pathlib.Path(args.save)
                    out.mkdir(parents=True, exist_ok=True)
                    (out / f'{city["slug"]}.json').write_text(json.dumps(met), encoding="utf-8")
            a = cp.analyse(city, met, now)
        except Exception as e:  # one city failing keeps its old page
            failed.append(city["slug"])
            print(f'{city["slug"]}: {e}', file=sys.stderr)
            continue
        results[city["slug"]] = a
        page = OUT / city["slug"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(city_page(city, a, now), encoding="utf-8", newline="\n")
        e = a["events"][0] if a["events"] else None
        print(f'{city["slug"]:14} {len(a["days"])} Tage  next: {change(e["change"]) + " " + when(e, now) if e else "-"}'
              f'{"  (station)" if a["series"].station else ""}')
    (OUT / "index.html").write_text(hub_page(results, now), encoding="utf-8", newline="\n")
    print(f"{len(results)} pages, {len(failed)} failed" + (f": {' '.join(failed)}" if failed else ""))
    if len(failed) > len(CITIES) // 2:
        sys.exit(1)


if __name__ == "__main__":
    main()
