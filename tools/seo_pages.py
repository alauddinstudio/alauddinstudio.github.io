"""Builds the search pages for Zaytun and Alif Garden (sales plan M1, 2026-12-01).

    python tools/seo_pages.py   (after tools/build.py: build.py rewrites sitemap.xml)

Writes:
  zaytun/memorize/index.html            all 114 surahs, days to memorize
  zaytun/memorize/<surah>/index.html    "How to memorize Surah X": daily plan
  alif-garden/qaida/index.html          Noorani Qaida: the 28 letters
  alif-garden/qaida/<letter>/index.html one letter: forms, sound, tracing sheet
and adds every page to sitemap.xml. Data: data/surahs.json (a copy of
alauddin-apps/apps/zaytun/assets/quran/surahs.json). Only plain facts
(ayah counts, letter forms); no religious rulings.
"""
import html
import json
import math
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://alauddinstudio.com"
E = html.escape
SURAHS = json.loads((ROOT / "data" / "surahs.json").read_text(encoding="utf-8"))
ZAYTUN_PLAY = "https://play.google.com/store/apps/details?id=com.alauddin.zaytun&referrer=utm_source%3Dalauddinstudio.com%26utm_medium%3Dwebsite%26utm_campaign%3Dzaytun-memorize"
ALIF_PLAY = "https://play.google.com/store/apps/details?id=com.alauddin.alifgarden&referrer=utm_source%3Dalauddinstudio.com%26utm_medium%3Dwebsite%26utm_campaign%3Dalif-qaida"
POPULAR = [67, 36, 18, 55, 56, 1, 112, 2]

PLAY_SVG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" '
            'd="M3.6 2.3 13.4 12l-9.8 9.7c-.4-.2-.6-.6-.6-1.1V3.4c0-.5.2-.9.6-1.1Zm11 8.5 '
            '2.7-2.7 3.4 2c.9.5.9 1.4 0 1.9l-3.4 2-2.7-2.7-.1-.1.1-.4Zm-1.2 1.2 2.6 2.6-11.7 '
            '6.7 9.1-9.3Zm0-1-9.1-9.3 11.7 6.7-2.6 2.6Z"/></svg>')

EXTRA_CSS = """
.seo { max-width: 860px; margin: 0 auto; }
.seo h1 { margin-bottom: 6px; }
.seo .ar { font-size: 44px; line-height: 1.6; direction: rtl; }
.seo table { width: 100%; border-collapse: collapse; margin: 12px 0 20px; background: var(--card); border-radius: 14px; overflow: hidden; }
.seo th, .seo td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--card-border); }
.seo .card { background: var(--card); border: 1px solid var(--card-border); border-radius: 18px; padding: 18px; margin: 14px 0; box-shadow: var(--shadow); }
.seo .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; }
.seo .grid a { display: block; padding: 12px; border-radius: 14px; background: var(--card); border: 1px solid var(--card-border); text-decoration: none; color: inherit; }
.seo .grid a b { display: block; }
.seo .forms { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; text-align: center; }
.seo .forms div { background: var(--card); border: 1px solid var(--card-border); border-radius: 14px; padding: 10px 4px; }
.seo .forms span { display: block; font-size: 40px; line-height: 1.8; }
.seo .trace { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.seo .trace span { font-size: 96px; line-height: 1.5; text-align: center; color: transparent; -webkit-text-stroke: 2px #9aa0a6; border: 1px dashed #c9ccd0; border-radius: 12px; }
.seo .pager { display: flex; justify-content: space-between; gap: 10px; margin: 20px 0; }
@media print {
  .topbar, .footer, .cta-row, .pager, .no-print, .sky, .particles { display: none !important; }
  .seo .trace span { -webkit-text-stroke: 2px #888; }
}
"""


def head(title, desc, url, depth, color, schema):
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{E(title)}</title>
  <meta name="description" content="{E(desc)}">
  <meta property="og:title" content="{E(title)}">
  <meta property="og:description" content="{E(desc)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="https://alauddinstudio.com/{'zaytun' if color == Z_COLOR else 'alif-garden'}/icon.png">
  <meta name="twitter:card" content="summary_large_image">
  <meta property="og:type" content="article">
  <link rel="canonical" href="{url}">
  <link rel="icon" href="{up}assets/favicon.png">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="preload" href="{up}assets/fonts/fredoka-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="{up}assets/fonts/nunito-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Amiri+Quran&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{up}assets/style.css">
  <style>:root {{ --c1: {color[0]}; --c2: {color[1]}; --bg: {color[2]}; }}{EXTRA_CSS}.ar, .forms span, .trace span {{ font-family: 'Amiri Quran', serif; }}</style>
  <script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
</head>
<body class="app-page">
  <div class="wrap">
    <header class="topbar">
      <a class="brand" href="{up}"><span class="brand-mark"><img src="{up}assets/logo-icon.svg" alt="" width="36" height="36"></span><span>Alauddin Studio</span></a>
    </header>
    <main class="seo">
"""


def foot(depth):
    up = "../" * depth
    return f"""    </main>
  </div>
  <footer class="footer">
    <div class="wrap">
      <p class="copy">© 2026 <a href="{up}">Alauddin Studio</a> · <a href="mailto:hello@alauddinstudio.com">hello@alauddinstudio.com</a></p>
    </div>
  </footer>
</body>
</html>
"""


def cta(play, line):
    return (f'<div class="card"><p><b>{E(line)}</b></p><div class="cta-row">'
            f'<a class="btn" href="{play}" target="_blank" rel="noopener">{PLAY_SVG}Get it on Google Play</a></div></div>\n')


def faq_schema(pairs):
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in pairs]}


def faq_html(pairs):
    return '<div class="faqs">' + "".join(
        f'<details class="faq"><summary>{E(q)}</summary><p>{E(a)}</p></details>' for q, a in pairs) + "</div>\n"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def write(path, text, urls, url):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    urls.append(url)


# ------------------------------------------------------------------ Zaytun
Z_COLOR = ("#5B6B2F", "#C8643B", "#FAF6EE")


def days(n, per):
    return math.ceil(n / per)


def surah_page(s, urls):
    n, name, ayat = s["n"], s["tname"], s["ayas"]
    url = f"{SITE}/zaytun/memorize/{slug(name)}/"
    title = f"How to Memorize Surah {name} ({ayat} Ayat): Daily Plan"
    d3, d5 = days(ayat, 3), days(ayat, 5)
    desc = (f"Memorize Surah {name} ({s['en']}) in about {d3} days at 3 ayat a day, "
            f"with daily revision the madrasa way: Sabaq, Sabqi, Manzil.")
    pairs = [
        (f"How long does it take to memorize Surah {name}?",
         f"Surah {name} has {ayat} ayat. At 3 new ayat a day it takes about {d3} days; at 5 a day, about {d5} days. "
         "Long ayat take longer, so go slower when an ayah is long, and revise every day."),
        ("What are Sabaq, Sabqi and Manzil?",
         "They are the three daily steps many madrasas use. Sabaq: today's new ayat. Sabqi: revise what you learned in the last 7 days. "
         "Manzil: revise older ayat so you never forget them."),
        ("How many ayat should I memorize a day?",
         "Start small: 1 to 3 ayat a day is enough for most people. It is better to keep a small daily habit than to learn a lot once and stop."),
    ]
    schema = {"@context": "https://schema.org", "@graph": [
        faq_schema(pairs),
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Zaytun", "item": f"{SITE}/zaytun/"},
            {"@type": "ListItem", "position": 2, "name": "Memorize the Quran", "item": f"{SITE}/zaytun/memorize/"},
            {"@type": "ListItem", "position": 3, "name": f"Surah {name}", "item": url}]}]}
    rows = []
    for day in range(1, min(d3, 7) + 1):
        a, b = 3 * (day - 1) + 1, min(3 * day, ayat)
        new = f"Ayah {a}" if a == b else f"Ayat {a}–{b}"
        rev = "—" if day == 1 else (f"Ayat 1–{3 * (day - 1)}" if day <= 7 else "Last 7 days")
        rows.append(f"<tr><td>Day {day}</td><td>{new}</td><td>{rev}</td></tr>")
    more = f"<p>…and so on, 3 ayat a day, until day {d3}.</p>" if d3 > 7 else ""
    prev_s = SURAHS[n - 2] if n > 1 else None
    next_s = SURAHS[n] if n < 114 else None
    pager = '<div class="pager">'
    pager += f'<a href="../{slug(prev_s["tname"])}/">← Surah {E(prev_s["tname"])}</a>' if prev_s else "<span></span>"
    pager += f'<a href="../{slug(next_s["tname"])}/">Surah {E(next_s["tname"])} →</a>' if next_s else "<span></span>"
    pager += "</div>"
    body = f"""      <p><a href="../">← All surahs</a></p>
      <h1>How to memorize Surah {E(name)}</h1>
      <p class="ar" lang="ar">{E(s['ar'])}</p>
      <p>Surah {n} · {E(s['en'])} · <b>{ayat} ayat</b></p>
      <div class="card"><b>Time needed</b>
        <table><tr><th>New ayat a day</th><th>Days</th></tr>
        <tr><td>3 ayat</td><td>about {d3} days</td></tr>
        <tr><td>5 ayat</td><td>about {d5} days</td></tr></table>
      </div>
      <h2>Your first week</h2>
      <table><tr><th>Day</th><th>Sabaq (new)</th><th>Sabqi (revise)</th></tr>{''.join(rows)}</table>
      {more}
      <h2>How to make it stick</h2>
      <ol>
        <li><b>Listen first.</b> Hear the ayah from a reciter 5 to 10 times before you try it alone.</li>
        <li><b>Read it, then hide it.</b> Read the ayah, cover it, say it, and check.</li>
        <li><b>Join it.</b> Once each ayah is ready, recite today's ayat together, then add yesterday's.</li>
        <li><b>Revise every day.</b> Sabqi for the last 7 days, Manzil for older ayat. Revision keeps it for life.</li>
        <li><b>Same time each day.</b> After Fajr or before sleep works well for many people.</li>
      </ol>
"""
    body += cta(ZAYTUN_PLAY, f"Zaytun plans Surah {name} for you: new ayat each day, Sabqi and Manzil revision, a reminder, and audio for every ayah.")
    body += f"<h2>Questions</h2>\n{faq_html(pairs)}{pager}\n"
    write(f"zaytun/memorize/{slug(name)}/index.html",
          head(title, desc, url, 3, Z_COLOR, schema) + body + foot(3), urls, url)


def zaytun_hub(urls):
    url = f"{SITE}/zaytun/memorize/"
    title = "Memorize the Quran: Daily Plan for Every Surah"
    desc = "How long each of the 114 surahs takes to memorize at 3 ayat a day, with a daily plan and revision the madrasa way."
    schema = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": url}
    pop = "".join(f'<a href="{slug(SURAHS[n - 1]["tname"])}/"><b>{E(SURAHS[n - 1]["tname"])}</b>'
                  f'{SURAHS[n - 1]["ayas"]} ayat · ~{days(SURAHS[n - 1]["ayas"], 3)} days</a>' for n in POPULAR)
    juz_amma = "".join(f'<a href="{slug(s["tname"])}/"><b>{E(s["tname"])}</b>{s["ayas"]} ayat</a>'
                       for s in SURAHS if s["n"] >= 78)
    rows = "".join(f'<tr><td>{s["n"]}</td><td><a href="{slug(s["tname"])}/">{E(s["tname"])}</a></td>'
                   f'<td>{s["ayas"]}</td><td>~{days(s["ayas"], 3)}</td></tr>' for s in SURAHS)
    body = f"""      <p><a href="../">← Zaytun</a></p>
      <h1>Memorize the Quran, one surah at a time</h1>
      <p>Pick a surah to see its daily plan. Days are for 3 new ayat a day, with daily revision (Sabaq, Sabqi, Manzil).</p>
      <h2>Popular</h2><div class="grid">{pop}</div>
      <h2>Juz Amma (Surah 78–114)</h2>
      <p>Juz Amma has 564 ayat: about 188 days at 3 ayat a day, or about 113 days at 5.</p>
      <div class="grid">{juz_amma}</div>
"""
    body += cta(ZAYTUN_PLAY, "Zaytun makes the plan for any surah and reminds you every day.")
    body += f'<h2>All 114 surahs</h2><table><tr><th>#</th><th>Surah</th><th>Ayat</th><th>Days</th></tr>{rows}</table>\n'
    write("zaytun/memorize/index.html", head(title, desc, url, 2, Z_COLOR, schema) + body + foot(2), urls, url)


# ------------------------------------------------------------- Alif Garden
A_COLOR = ("#FF8A3D", "#2EC4B6", "#FFF6E0")
# (letter, page name, slug, joins the next letter, sound for English speakers)
LETTERS = [
    ("ا", "Alif", "alif", False, "Carries a long “aa” sound, as in “father”."),
    ("ب", "Ba", "ba", True, "“b” as in “bat”."),
    ("ت", "Ta", "ta", True, "“t” as in “tap”, light."),
    ("ث", "Tha", "tha", True, "“th” as in “think”."),
    ("ج", "Jim", "jim", True, "“j” as in “jam”."),
    ("ح", "Ḥa", "haa", True, "A breathy “h” from the middle of the throat; no English letter."),
    ("خ", "Kha", "kha", True, "“kh”, like “ch” in Scottish “loch”."),
    ("د", "Dal", "dal", False, "“d” as in “dog”."),
    ("ذ", "Dhal", "dhal", False, "“th” as in “this”."),
    ("ر", "Ra", "ra", False, "A rolled “r”."),
    ("ز", "Zay", "zay", False, "“z” as in “zoo”."),
    ("س", "Sin", "sin", True, "“s” as in “sun”."),
    ("ش", "Shin", "shin", True, "“sh” as in “ship”."),
    ("ص", "Ṣad", "sad", True, "A heavy, full-mouth “s”."),
    ("ض", "Ḍad", "dad", True, "A heavy, full-mouth “d”."),
    ("ط", "Ṭa", "taa", True, "A heavy, full-mouth “t”."),
    ("ظ", "Ẓa", "zaa", True, "A heavy “th” as in “this”."),
    ("ع", "ʿAyn", "ayn", True, "From deep in the throat; no English letter."),
    ("غ", "Ghayn", "ghayn", True, "A soft gargle, like the French “r”."),
    ("ف", "Fa", "fa", True, "“f” as in “fish”."),
    ("ق", "Qaf", "qaf", True, "A deep “k” from the back of the throat."),
    ("ك", "Kaf", "kaf", True, "“k” as in “kite”."),
    ("ل", "Lam", "lam", True, "“l” as in “lamp”."),
    ("م", "Mim", "mim", True, "“m” as in “moon”."),
    ("ن", "Nun", "nun", True, "“n” as in “nose”."),
    ("ه", "Ha", "ha", True, "“h” as in “hat”."),
    ("و", "Waw", "waw", False, "“w” as in “water”, or a long “oo”."),
    ("ي", "Ya", "ya", True, "“y” as in “yes”, or a long “ee”."),
]
T = "ـ"  # tatweel: shows the joined forms


def forms(ch, joins):
    if joins:
        return [("Alone", ch), ("Start", ch + T), ("Middle", T + ch + T), ("End", T + ch)]
    return [("Alone", ch), ("Start", ch), ("Middle", T + ch), ("End", T + ch)]


def letter_page(i, urls):
    ch, name, sl, joins, sound = LETTERS[i]
    url = f"{SITE}/alif-garden/qaida/{sl}/"
    title = f"Arabic Letter {name} ({ch}) for Kids: Sound, Forms, Tracing Sheet"
    desc = f"Teach your child the Arabic letter {name} ({ch}): its sound, its 4 forms and a free printable tracing sheet. Noorani Qaida lesson, letter {i + 1} of 28."
    pairs = [
        (f"How do you say the letter {name}?", sound),
        (f"Does {name} join the next letter?",
         f"Yes. {name} joins the letter after it, so it changes shape at the start, middle and end of a word." if joins else
         f"No. {name} never joins the letter after it, so it looks almost the same everywhere in a word."),
        ("How long should a child practise?",
         "5 to 10 minutes a day is plenty for ages 4 to 8. Short, happy practice every day works better than one long lesson."),
    ]
    schema = {"@context": "https://schema.org", "@graph": [faq_schema(pairs), {
        "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Alif Garden", "item": f"{SITE}/alif-garden/"},
            {"@type": "ListItem", "position": 2, "name": "Noorani Qaida", "item": f"{SITE}/alif-garden/qaida/"},
            {"@type": "ListItem", "position": 3, "name": f"Letter {name}", "item": url}]}]}
    fs = "".join(f'<div><span lang="ar">{f}</span>{E(lab)}</div>' for lab, f in forms(ch, joins))
    prev_l = LETTERS[i - 1] if i > 0 else None
    next_l = LETTERS[i + 1] if i < 27 else None
    pager = '<div class="pager">'
    pager += f'<a href="../{prev_l[2]}/">← {E(prev_l[1])} {prev_l[0]}</a>' if prev_l else "<span></span>"
    pager += f'<a href="../{next_l[2]}/">{E(next_l[1])} {next_l[0]} →</a>' if next_l else "<span></span>"
    pager += "</div>"
    body = f"""      <p class="no-print"><a href="../">← All 28 letters</a></p>
      <h1>The Arabic letter {E(name)}</h1>
      <p class="ar" lang="ar" style="font-size:96px">{ch}</p>
      <p>Letter {i + 1} of 28 · {E(sound)}</p>
      <h2>Its 4 forms</h2>
      <div class="forms">{fs}</div>
      <h2>Tracing sheet</h2>
      <p class="no-print">Print this page and let your child trace each letter with a finger, then a pencil.
        <button class="btn" type="button" onclick="window.print()">Print</button></p>
      <div class="trace">{''.join(f'<span lang="ar">{ch}</span>' for _ in range(6))}</div>
      <h2>Tips for parents</h2>
      <ul>
        <li>Say the sound together 3 times, then point to the letter.</li>
        <li>Trace it in the air, then on paper, then find it on this page.</li>
        <li>Stop while it is still fun. Tomorrow, revise yesterday's letter first.</li>
      </ul>
"""
    body += cta(ALIF_PLAY, f"In Alif Garden your child hears, traces and plays with {name} and every other letter, and grows a garden with each star. Ages 4–8, no ads.")
    body += f"<h2>Questions</h2>\n{faq_html(pairs)}{pager}\n"
    write(f"alif-garden/qaida/{sl}/index.html",
          head(title, desc, url, 3, A_COLOR, schema) + body + foot(3), urls, url)


def qaida_hub(urls):
    url = f"{SITE}/alif-garden/qaida/"
    title = "Noorani Qaida for Kids: The 28 Arabic Letters (Free Printables)"
    desc = "The 28 Arabic letters for children 4 to 8: sounds, forms and free printable tracing sheets, the first lessons of the Noorani Qaida."
    schema = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": url}
    grid = "".join(f'<a href="{sl}/"><span class="ar" lang="ar" style="font-size:40px">{ch}</span><b>{E(name)}</b></a>'
                   for ch, name, sl, _, _ in LETTERS)
    body = f"""      <p><a href="../">← Alif Garden</a></p>
      <h1>Noorani Qaida for kids: the 28 Arabic letters</h1>
      <p>The Noorani Qaida starts with the letters of the Arabic alphabet, one by one. Pick a letter to hear how to say it, see its 4 forms and print a tracing sheet.</p>
      <div class="grid">{grid}</div>
      <h2>A simple plan</h2>
      <ol>
        <li><b>One letter a day</b>, 5 to 10 minutes.</li>
        <li><b>Revise first:</b> start with yesterday's letter.</li>
        <li><b>Short vowels next:</b> after all 28, add fatha, kasra and damma (ba, bi, bu).</li>
        <li><b>Then short surahs:</b> Al-Fatiha and Al-Ikhlas are a good start.</li>
      </ol>
"""
    body += cta(ALIF_PLAY, "Alif Garden turns these lessons into calm games: pop, trace, match and grow a garden. The first 5 letters are free.")
    write("alif-garden/qaida/index.html", head(title, desc, url, 2, A_COLOR, schema) + body + foot(2), urls, url)


def lastmod(url):
    """Date of the last commit that changed the page (blank if new)."""
    rel = url.replace("https://alauddinstudio.com/", "") + "index.html"
    try:
        d = subprocess.run(["git", "log", "-1", "--format=%cs", "--", rel], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        d = ""
    return f"<lastmod>{d}</lastmod>" if d else ""


def sitemap(urls):
    p = ROOT / "sitemap.xml"
    text = p.read_text(encoding="utf-8")
    # Drop the old generated block, then add the current one.
    text = re.sub(r"\n  <!-- seo_pages\.py -->.*?<!-- /seo_pages\.py -->", "", text, flags=re.S)
    block = "\n  <!-- seo_pages.py -->\n" + "".join(f"  <url><loc>{u}</loc>{lastmod(u)}</url>\n" for u in urls) + "  <!-- /seo_pages.py -->"
    text = text.replace("\n</urlset>", block + "\n</urlset>")
    p.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    urls = []
    zaytun_hub(urls)
    for s in SURAHS:
        surah_page(s, urls)
    qaida_hub(urls)
    for i in range(28):
        letter_page(i, urls)
    sitemap(urls)
    print(len(urls), "pages")
