"""Builds every page of alauddinstudio.com from data/games.json: the studio home, the games and the apps.

Run after any change to data/games.json:  python tools/build.py
"""
import datetime
import hashlib
import html
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent


def icon(path):
    """Small WebP copy of an icon for <img> tags (the PNG stays: games, og:image and schema use it).
    Made here when Pillow is installed; without it (the daily Action) an existing .webp is used, else the PNG."""
    png = ROOT / path
    webp = png.with_suffix(".webp")
    if not webp.exists() or webp.stat().st_mtime < png.stat().st_mtime:
        try:
            from PIL import Image
            im = Image.open(png).convert("RGBA")
            im.thumbnail((256, 256))
            im.save(webp, "WEBP", quality=85, method=6)
        except Exception:
            pass
    return path[:-4] + ".webp" if webp.exists() else path
DATA = json.loads((ROOT / "data" / "games.json").read_text(encoding="utf-8"))
SITE = DATA["site"]
GAMES = DATA["games"]
APPS = DATA["apps"]
COMPANY = SITE["company"]
BASE = SITE["policy_base"]
STUDIO_URL = BASE
# The studio home shows these games first; the rest keep their order after them.
STUDIO_GAMES = sorted(GAMES, key=lambda g: SITE["studio_first"].index(g["slug"]) if g["slug"] in SITE["studio_first"] else len(GAMES))
# Apps earn the most, so the home page shows them first, in release order.
STUDIO_APPS = sorted(APPS, key=lambda a: SITE.get("apps_first", []).index(a["slug"]) if a["slug"] in SITE.get("apps_first", []) else len(APPS))
E = html.escape
# Changes whenever the CSS/JS changes, so browsers never mix a new page with an old cached file.
# Line endings are made LF first, so a Windows checkout (CRLF) gives the same hash as the server.
PLAY_DEV = "https://play.google.com/store/apps/dev?id=5978494099891833542"


def org_ld():
    """The studio as one Organization, used on the home and About pages (sameAs: our own store and social profiles)."""
    same = [PLAY_DEV] + sorted({u for a in APPS for _, u in a.get("social", [])})
    return {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL,
            "logo": STUDIO_URL + "assets/logo-512.png", "email": SITE["email"], "foundingDate": "2026",
            "address": {"@type": "PostalAddress", "addressCountry": "BD"}, "sameAs": same}


VER = hashlib.md5(b"".join((ROOT / "assets" / f).read_bytes().replace(b"\r\n", b"\n") for f in ("style.css", "app.js"))).hexdigest()[:8]

STATUS = {
    "live": ("Live", "live"),
    "testing": ("In testing", "testing"),
    "soon": ("Coming soon", "soon"),
}

PLAY_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 2.5v19l10-9.5z" fill="#fff" opacity=".95"/>'
    '<path d="M14 12l3.2 3.1L21 13c.9-.5.9-1.5 0-2l-3.8-2.1z" fill="#fff" opacity=".7"/>'
    '<path d="M4 2.5L14 12l3.2-3.1L5.4 2.2c-.5-.3-1-.2-1.4.3z" fill="#fff" opacity=".85"/>'
    '<path d="M4 21.5c.4.5.9.6 1.4.3l11.8-6.7L14 12z" fill="#fff" opacity=".6"/></svg>'
)
APPLE_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M16.4 12.6c0-2.5 2-3.7 2.1-3.8-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.8.9-.8 0-2-.9-3.3-.9-1.7 0-3.3 1-4.2 2.6-1.8 3.1-.5 7.7 1.3 10.2.9 1.2 1.9 2.6 3.2 2.6 1.3-.1 1.8-.8 3.3-.8s2 .8 3.3.8c1.4 0 2.3-1.3 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9 0 0-2.7-1-2.8-4.2zM14 5.2c.7-.8 1.2-2 1-3.2-1 .1-2.2.7-2.9 1.5-.6.7-1.2 1.9-1 3.1 1.1.1 2.2-.6 2.9-1.4z"/></svg>'
)
CHROME_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="#DB4437"/>'
    '<path d="M20.66 7A10 10 0 0 1 12 22l4.33-7.5A5 5 0 0 0 16.33 9.5 5 5 0 0 0 12 7z" fill="#FFCD40"/>'
    '<path d="M12 22A10 10 0 0 1 3.34 7l4.33 7.5A5 5 0 0 0 12 17z" fill="#0F9D58"/>'
    '<circle cx="12" cy="12" r="4.2" fill="#fff"/><circle cx="12" cy="12" r="3.3" fill="#4285F4"/></svg>'
)


def play_url(g, campaign=None):
    """The Play listing. The referrer shows in Play Console (Third-party referrals) which page sent the install."""
    ref = f"utm_source%3Dalauddinstudio.com%26utm_medium%3Dwebsite%26utm_campaign%3D{campaign or g['slug']}"
    return f"https://play.google.com/store/apps/details?id={g['pkg']}&referrer={ref}"


def social_links(g):
    return "".join(f'<a href="{url}" target="_blank" rel="noopener">{E(label)}</a>' for label, url in g.get("social", []))


def faq_ld(pairs):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", " ", a)}}
        for q, a in pairs]}


def policy(g, page):
    return SITE["policy_base"] + g["policy"] + page + ".html"


def ld(data):
    return f'\n  <script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def git_date(path):
    """Date of the last commit that touched this file (YYYY-MM-DD), or None if it is new or git is missing."""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(path)], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:
        return None
    return out or None


def write_seo_files(folder, base, paths, daily=()):
    """daily: pages rebuilt every morning (the Paincast city pages); they get today's date as lastmod.
    Every other page gets the date of the last commit that changed it.
    The block seo_pages.py adds (Quran and Qaida pages) is kept, so running build.py alone no longer drops it."""
    (folder / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}sitemap.xml\n", encoding="utf-8", newline="\n")
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()

    def lastmod(p):
        d = today if p in daily else git_date(folder / p / "index.html")
        return f"<lastmod>{d}</lastmod>" if d else ""

    urls = "".join(f"  <url><loc>{base}{p}</loc>{lastmod(p)}</url>\n" for p in paths)
    old = folder / "sitemap.xml"
    kept = ""
    if old.exists():
        m = re.search(r"  <!-- seo_pages\.py -->.*?<!-- /seo_pages\.py -->\n", old.read_text(encoding="utf-8"), flags=re.S)
        kept = m.group(0) if m else ""
    (folder / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}{kept}</urlset>\n',
        encoding="utf-8", newline="\n",
    )
    print("built robots.txt and sitemap.xml for", base)


def head(title, desc, image, url, prefix, color, extra="", favicon="favicon.png", lang="en"):
    return f"""<!doctype html>
<html lang="{lang}" class="no-js">
<head>
  <meta charset="utf-8">
  <script>document.documentElement.className = "js";</script>
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{E(title)}</title>
  <meta name="description" content="{E(desc)}">
  <meta name="theme-color" content="{color}">
  <meta property="og:title" content="{E(title)}">
  <meta property="og:description" content="{E(desc)}">
  <meta property="og:image" content="{image}">
  <meta property="og:url" content="{url}">
  <meta property="og:type" content="website">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="canonical" href="{url}">
  <link rel="icon" href="{prefix}assets/{favicon}">
  <link rel="preload" href="{prefix}assets/fonts/fredoka-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="{prefix}assets/fonts/nunito-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="{prefix}assets/style.css?v={VER}">{extra}
</head>"""


def backdrop():
    return """  <div class="sky" aria-hidden="true"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div></div>
  <div class="particles" aria-hidden="true"></div>"""


def studio_mark(prefix=""):
    return f'<img src="{prefix}assets/logo-icon.svg" alt="" width="36" height="36">'


def topbar(prefix, right, name=COMPANY, mark=None):
    """Every page shows the studio's logo and name, linking to the studio home at prefix."""
    mark = mark or studio_mark(prefix)
    return f"""    <header class="topbar">
      <a class="brand" href="{prefix or './'}"><span class="brand-mark">{mark}</span><span>{name}</span></a>
      <nav class="nav">{right}</nav>
    </header>"""


def badge(g):
    label, cls = STATUS[g["status"]]
    return f'<span class="badge {cls}"><span class="dot"></span>{label}</span>'


def footer(prefix, links, name=COMPANY, mark=None, line="Small, gentle games made with love.", made="", home=None):
    mark = mark or studio_mark(prefix)
    return f"""  <footer class="footer">
    <div class="wrap">
      <div class="foot-top">
        <a class="brand" href="{home or prefix or './'}"><span class="brand-mark">{mark}</span><span>{name}</span></a>
        <p>{line}</p>
      </div>
      {links}{made}
      <p class="copy">© 2026 <a href="{STUDIO_URL}">{COMPANY}</a> · <a href="mailto:{SITE['email']}">{SITE['email']}</a></p>
    </div>
  </footer>
  <script src="{prefix}assets/app.js?v={VER}"></script>
</body>
</html>
"""


def build_home():
    """The games page, /games/; the site's root is the studio home."""
    cards = []
    for i, g in enumerate(GAMES):
        cards.append(f"""      <a class="game-card reveal" href="../{g['slug']}/" style="--c1:{g['color']};--c2:{g['color2']};--d:{i * 0.07:.2f}s">
        <div class="art"><img src="../{icon(f'assets/icons/{g['slug']}.png')}" alt="{E(g['name'])} icon" loading="lazy" width="256" height="256">{badge(g)}</div>
        <h3>{E(g['name'])}</h3>
        <p>{E(g['tagline'])}</p>
        <span class="go">Explore →</span>
      </a>""")
        if g["status"] == "live":
            store = f'<a class="btn card-play" href="{play_url(g, "games")}" target="_blank" rel="noopener">{PLAY_ICON} Google Play</a>'
            cards[-1] = f'      <div class="card-col">\n{cards[-1]}\n        {store}\n      </div>'

    collage = "".join(
        f'<img class="ci ci{i}" src="../{icon(f'assets/icons/{g["slug"]}.png')}" alt="{E(g["name"])}" width="256" height="256">'
        for i, g in enumerate(GAMES[:6])
    )
    testing = [g for g in GAMES if g["status"] == "testing"]
    tester_band = ""
    if testing:
        chips = "".join(
            f'<a class="chip" href="../{g["slug"]}/#test" style="--c1:{g["color"]}"><img src="../{icon(f'assets/icons/{g["slug"]}.png')}" alt="" width="28" height="28">{E(g["name"])}</a>'
            for g in testing
        )
        tester_band = f"""
    <section class="band reveal" id="testers">
      <div class="band-inner">
        <span class="eyebrow">Early access</span>
        <h2>Play before everyone else</h2>
        <p>Some of our games are still in closed testing on Google Play. Join as a tester, play for free and help us make them even cozier.</p>
        <div class="chips">{chips}</div>
      </div>
    </section>"""

    links = "".join(
        f'<div><b>{E(g["name"])}</b><a href="{policy(g, "privacy")}">Privacy</a><a href="{policy(g, "support")}">Support</a></div>'
        for g in GAMES
    )
    page = f"""{head(f"Cozy games by {COMPANY}", "Small, gentle idle games with cute critters. Bees, bakeries, blossoms, fluffy sheep and more.", BASE + "assets/og-games.png", BASE + "games/", "../", "#FFF6E6", extra=ld({"@context": "https://schema.org", "@type": "CollectionPage", "name": f"Cozy games by {COMPANY}", "url": BASE + "games/", "isPartOf": {"@type": "WebSite", "name": COMPANY, "url": BASE}, "mainEntity": {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": g["name"], "url": BASE + g["slug"] + "/"} for i, g in enumerate(GAMES)]}}))}
<body data-particles='["🐝","🌸","🥐","🫧","❄️","🧶","🍃","✨"]'>
{backdrop()}
  <div class="wrap">
{topbar("../", '<a href="#games">Games</a><a href="#why">About</a><a href="#contact">Contact</a>')}

    <section class="hero home-hero">
      <div class="hero-text">
        <span class="pill"><span class="dot"></span> {len(GAMES)} games and counting</span>
        <h1>Little <span class="rainbow">cozy</span> worlds</h1>
        <p>We make small, gentle games you can enjoy in a few minutes a day. Bees, bakeries, blossoms, fluffy sheep and more on the way.</p>
        <div class="cta-row">
          <a class="btn" href="#games">See the games</a>
          {'<a class="btn ghost" href="#testers">Become a tester</a>' if testing else ''}
        </div>
      </div>
      <div class="collage" aria-hidden="true">{collage}</div>
    </section>

    <section id="games">
      <div class="section-head reveal"><span class="eyebrow">Our games</span><h2>Pick a cozy world</h2></div>
      <div class="grid">
{chr(10).join(cards)}
      </div>
    </section>

    <section class="why" id="why">
      <div class="section-head reveal"><span class="eyebrow">Why you'll love them</span><h2>Cozy by design</h2></div>
      <div class="why-grid">
        <div class="why-card reveal" style="--d:0s"><span class="why-ic">📴</span><b>Plays offline</b><span>No internet needed. Play on the bus, in bed, anywhere.</span></div>
        <div class="why-card reveal" style="--d:.07s"><span class="why-ic">🤗</span><b>No stress, ever</b><span>No timers that punish you. Nobody leaves angry.</span></div>
        <div class="why-card reveal" style="--d:.14s"><span class="why-ic">💤</span><b>Grows while you rest</b><span>Your farm, shop or salon keeps working while you're away.</span></div>
        <div class="why-card reveal" style="--d:.21s"><span class="why-ic">🎨</span><b>Made with love</b><span>Cute critters, soft art and gentle music made just for each game.</span></div>
      </div>
    </section>
{tester_band}

    <section class="contact reveal" id="contact">
      <span class="why-ic big">💌</span>
      <h2>Say hello</h2>
      <p>Found a bug, have an idea, or just want to tell us which critter you love most? We read every message.</p>
      <a class="btn" href="mailto:{SITE['email']}">Email us</a>
    </section>
  </div>
{footer("../", '<div class="foot-links">' + links + '</div>')}"""
    out = ROOT / "games" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print("built", out.relative_to(ROOT))


def build_game(g):
    slug = g["slug"]
    status = g["status"]
    others = [o for o in GAMES if o is not g]

    if status == "live":
        # Android on Google Play now; iPhone waits for the App Store ("ios" = Apple ID).
        cta = f'<a class="btn" href="{play_url(g)}" target="_blank" rel="noopener">{PLAY_ICON} Download on Google Play</a>'
        if g.get("ios"):
            cta += f'<a class="btn" href="https://apps.apple.com/app/id{g["ios"]}" target="_blank" rel="noopener">{APPLE_ICON} Download for iPhone</a>'
        else:
            cta += f'<span class="btn ghost disabled">{APPLE_ICON} iPhone coming soon</span>'
    elif status == "testing":
        cta = '<a class="btn" href="#test">✨ Become a tester</a>'
    else:
        cta = '<span class="btn ghost disabled">🌱 Coming soon</span>'
    # Live games already show two store buttons, so the third one stays off.
    more = "" if status == "live" else '<a class="btn ghost" href="#about">What\'s inside</a>'

    if g.get("video"):
        # the store preview video, playing with its sound in the phone (app.js)
        visual = (
            f'<div class="phone has-video"><video src="../assets/video/{slug}.mp4" poster="../assets/video/{slug}.jpg" '
            f'autoplay loop playsinline preload="auto" aria-label="{E(g["name"])} gameplay video"></video>'
            '<button class="sound" type="button" aria-label="Turn sound off">🔊</button></div>'
        )
    elif g["shots"]:
        visual = f"""<div class="phone"><img src="../assets/shots/{slug}-1.jpg" alt="{E(g['name'])} screenshot" width="432" height="768"></div>"""
    else:
        visual = f'<div class="icon-stage big"><div class="ring"></div><img src="../{icon(f'assets/icons/{slug}.png')}" alt="" width="256" height="256"></div>'
    if g["shots"]:
        shots = "".join(
            f'<img src="../assets/shots/{slug}-{i}.jpg" data-big="../assets/shots/{slug}-{i}@2.jpg" alt="{E(g["name"])} screenshot {i}" loading="lazy" width="432" height="768">'
            for i in range(1, g["shots"] + 1)
        )
        gallery = f"""
    <section class="gallery reveal" aria-label="Screenshots">
      <button class="arrow prev" type="button" aria-label="Previous screenshots">‹</button>
      <div class="shots" style="--n:{g['shots']}">{shots}</div>
      <button class="arrow next" type="button" aria-label="Next screenshots">›</button>
    </section>"""
    else:
        gallery = ""

    features = "".join(
        f'<div class="feat reveal" style="--d:{i * 0.07:.2f}s"><span class="feat-ic">{ic}</span><b>{E(t)}</b><span>{E(x)}</span></div>'
        for i, (ic, t, x) in enumerate(g["features"])
    )

    inapp = tester = ""
    if status == "testing":
        inapp = f"""
    <div class="inapp" id="inapp">
      <b>Open this page in Chrome</b>
      <p>Google Play sign-in doesn't work inside Messenger or Facebook.</p>
      <a class="btn light" id="chrome" href="#">{CHROME_ICON} Open in Chrome</a>
      <div class="ios-hint">Tap <b>•••</b> at the top, then <b>Open in browser</b>.</div>
    </div>"""
        tester = f"""
    <section class="tester" id="test">
      <div class="section-head reveal"><span class="eyebrow">Closed testing</span><h2>Become a tester</h2><p>Two quick steps. Thank you for helping! 💛</p></div>
      <div class="steps">
        <div class="step reveal" id="step-optin">
          <div class="step-head">
            <span class="num"><span>1</span></span>
            <div><h3>Join the test</h3><div class="sub">Opens Google Play. Tap <b>"Become a tester"</b>.</div></div>
          </div>
          <a class="btn" id="optin" href="https://play.google.com/apps/testing/{g['pkg']}" target="_blank" rel="noopener">✨ Join the test</a>
        </div>
        <div class="step reveal" id="step-install">
          <div class="step-head">
            <span class="num"><span>2</span></span>
            <div><h3>Install from Google Play</h3><div class="sub">Opens the game in the Play Store app.</div></div>
          </div>
          <a class="btn" id="install" href="{play_url(g)}" target="_blank" rel="noopener">{PLAY_ICON} Install on Google Play</a>
        </div>
      </div>
      <div class="notes reveal">
        <h3>A few small things</h3>
        <ul>
          <li><span class="ic">📧</span><span>Stay signed in with the <b>same Gmail</b> you gave us.</span></li>
          <li><span class="ic">🔄</span><span>See <b>"Item not found"</b>? Switch to that Gmail in the Play Store (tap your profile picture).</span></li>
          <li><span class="ic">📅</span><span>Please <b>keep the game installed for 14 days</b>. It really helps!</span></li>
          <li><span class="ic">🙏</span><span>Please <b>don't tap "Leave"</b> on the test page for at least 14 days. It helps the game launch on Google Play.</span></li>
        </ul>
      </div>
      <button class="btn ghost" id="share" type="button">🔗 Share this page</button>
    </section>"""

    more_games = "".join(
        f'<a class="mini" href="../{o["slug"]}/" style="--c1:{o["color"]}"><img src="../{icon(f'assets/icons/{o["slug"]}.png')}" alt="" loading="lazy" width="256" height="256"><span>{E(o["name"])}</span></a>'
        for o in others
    )
    links = (
        f'<div class="foot-links one"><div><b>{E(g["name"])}</b>'
        f'<a href="{policy(g, "privacy")}">Privacy Policy</a><a href="{policy(g, "support")}">Support</a></div></div>'
    )
    about = "".join(f"<p>{E(x)}</p>" for x in g["about"])
    faq = "".join(f'<details class="faq"><summary>{E(q)}</summary><p>{E(x)}</p></details>' for q, x in g["faq"])
    particles = json.dumps(g["particles"], ensure_ascii=False)
    style = f'\n  <style>:root {{ --c1: {g["color"]}; --c2: {g["color2"]}; }}</style>'
    desc = g["description"] + (" Join the closed test on Google Play." if status == "testing" else "")
    style += ld({
        "@context": "https://schema.org", "@type": "VideoGame", "name": g["title"], "description": g["intro"],
        "url": BASE + slug + "/", "image": BASE + "assets/icons/" + slug + ".png", "applicationCategory": "Game",
        "operatingSystem": "Android, iOS", "publisher": {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL},
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
    }) + ld(faq_ld(g["faq"]))

    page = f"""{head(g["title"], desc, BASE + "assets/icons/" + slug + ".png", BASE + slug + "/", "../", g["color"], style)}
<body data-game="{slug}" data-status="{status}" data-particles='{particles}'>
{backdrop()}
  <div class="wrap">
{topbar("../", '<a href="../games/#games">All games</a>')}
{inapp}
    <section class="hero game-hero">
      <div class="hero-text">
        <div class="title-row"><img class="app-icon" src="../{icon(f'assets/icons/{slug}.png')}" alt="" width="256" height="256">{badge(g)}</div>
        <h1>{E(g['name'])}</h1>
        <p>{E(g['tagline'])}</p>
        <div class="cta-row">{cta}{more}</div>
      </div>
      <div class="hero-visual">{visual}</div>
    </section>
{gallery}
    <section class="about" id="about">
      <div class="section-head reveal"><span class="eyebrow">What's inside</span><h2>A cozy little story</h2><p>{E(g['intro'])}</p></div>
      <div class="feats">{features}</div>
      <div class="story reveal">{about}</div>
    </section>

    <section class="about" id="faq">
      <div class="section-head reveal"><span class="eyebrow">Good to know</span><h2>Questions and answers</h2></div>
      <div class="faqs">{faq}</div>
    </section>
{tester}
    <section class="more">
      <div class="section-head reveal"><span class="eyebrow">More from {COMPANY}</span><h2>Other cozy worlds</h2></div>
      <div class="minis">{more_games}</div>
    </section>
  </div>
{footer("../", links)}"""
    out = ROOT / slug / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print("built", out.relative_to(ROOT))


def studio_card(g, href, icon, i, highlights):
    """Every card opens its own page (details, then the store buttons); only live ones say Live."""
    live = g["status"] == "live"
    target = href
    state = badge(g) if live else badge({"status": "soon"})
    label = STATUS[g["status"] if live else "soon"][0]
    chips = "".join(f"<li>{E(h)}</li>" for h in highlights)
    return f"""      <a class="game-card reveal" href="{target}" style="--c1:{g['color']};--c2:{g['color2']};--d:{i * 0.07:.2f}s">
        <div class="art"><img src="{icon}" alt="{E(g['name'])} icon" loading="lazy" width="256" height="256">{state}</div>
        <h3 data-status="{E(label)}">{E(g['name'])}</h3>
        <p>{E(g['tagline'])}</p>
        <ul class="highlights">{chips}</ul>
        <span class="go">Explore →</span>
      </a>"""


def build_studio():
    """The company home page, the site's root."""
    game_cards = [
        studio_card(g, f"{g['slug']}/", icon(f"assets/icons/{g['slug']}.png"), i, [f"{f[0]} {f[1]}" for f in g["features"][:3]])
        for i, g in enumerate(STUDIO_GAMES)
    ]
    app_cards = [studio_card(a, f"{a['slug']}/", icon(f"{a['slug']}/icon.png"), i, a["highlights"]) for i, a in enumerate(STUDIO_APPS)]
    any_live = any(g["status"] == "live" for g in GAMES + APPS)
    store_note = "Find them on Google Play, with more on the way." if any_live else "Coming soon to Google Play and the App Store."
    icons = [(icon(f"{a['slug']}/icon.png"), a["name"]) for a in STUDIO_APPS[:4]] + [(icon(f"assets/icons/{g['slug']}.png"), g["name"]) for g in STUDIO_GAMES[:2]]
    collage = "".join(f'<img class="ci ci{i}" src="{src}" alt="{E(name)}" width="256" height="256">' for i, (src, name) in enumerate(icons))
    legal = "".join(
        f'<div><b>{E(a["name"])}</b><a href="{a["slug"]}/privacy.html">Privacy</a><a href="{a["slug"]}/">Support</a></div>'
        for a in STUDIO_APPS
    ) + "".join(
        f'<div><b>{E(g["name"])}</b><a href="{g["policy"]}privacy.html">Privacy</a><a href="{g["policy"]}support.html">Support</a></div>'
        for g in STUDIO_GAMES
    )
    game_links = "".join(f'<a href="{g["slug"]}/">{E(g["name"])}</a>' for g in STUDIO_GAMES)
    app_links = "".join(f'<a href="{a["slug"]}/">{E(a["name"])}</a>' for a in STUDIO_APPS)
    by_slug = {a["slug"]: a for a in APPS}
    social = "".join(
        f'<span class="social-row"><i>{E(by_slug[k]["name"])}</i>{social_links(by_slug[k])}</span>' for k in SITE["social"]["apps"]
    )
    links = f"""<div class="foot-cols">
        <div><b>Apps</b>{app_links}</div>
        <div><b>Games</b>{game_links}</div>
        <div><b>Studio</b><a href="about/">About us</a><a href="#contact">Contact</a></div>
        <div><b>{E(SITE["social"]["title"])}</b>{social}</div>
      </div>
      <details class="legal"><summary>Privacy and support</summary><div class="legal-rows">{legal}</div></details>"""
    desc = "Alauddin Studio makes useful apps and cozy games for Android and iPhone."
    extra = '\n  <link rel="apple-touch-icon" href="assets/apple-touch-icon.png">' + ld({"@context": "https://schema.org", "@graph": [
        org_ld(), {"@type": "WebSite", "@id": STUDIO_URL + "#site", "name": COMPANY, "url": STUDIO_URL, "publisher": {"@id": STUDIO_URL + "#org"}}]})
    page = f"""{head(COMPANY + ": useful apps and cozy games", desc, STUDIO_URL + "assets/og.png", STUDIO_URL, "", "#EEF5FF", extra)}
<body class="studio">
{backdrop()}
  <div class="wrap">
{topbar("", '<a href="#apps">Apps</a><a href="#games">Games</a><a href="#contact">Contact</a>', COMPANY, studio_mark())}

    <section class="hero home-hero studio-hero">
      <div class="hero-text">
        <span class="pill"><span class="dot"></span> Little ideas, a touch of magic</span>
        <h1>Apps and games, made with <span class="rainbow">care</span></h1>
        <p>{COMPANY} makes useful apps and cozy games for Android and iPhone.</p>
        <div class="cta-row">
          <a class="btn" href="#apps">See the apps</a>
          <a class="btn ghost" href="#games">See the games</a>
        </div>
      </div>
      <div class="collage" aria-hidden="true">{collage}</div>
    </section>

    <section id="apps">
      <div class="section-head reveal"><span class="eyebrow">Our apps</span><h2>Useful little helpers</h2><p>Simple apps that each solve one everyday problem. {store_note}</p></div>
      <div class="grid center">
{chr(10).join(app_cards)}
      </div>
    </section>

    <section id="games">
      <div class="section-head reveal"><span class="eyebrow">Our games</span><h2>Cozy worlds to relax in</h2><p>Gentle idle and merge games you can enjoy at your own pace.</p></div>
      <div class="grid">
{chr(10).join(game_cards)}
      </div>
    </section>

    <section class="why" id="about">
      <div class="section-head reveal"><span class="eyebrow">About us</span><h2>Small studio, big care</h2><p>We are an independent studio. We take one clear idea at a time and polish it until it feels right.</p></div>
      <div class="why-grid">
        <div class="why-card reveal" style="--d:0s"><span class="why-ic">🌱</span><b>One clear idea</b><span>Each game and app does one thing and does it well.</span></div>
        <div class="why-card reveal" style="--d:.07s"><span class="why-ic">🎨</span><b>Made with care</b><span>Soft art, simple screens and details we are proud of.</span></div>
        <div class="why-card reveal" style="--d:.14s"><span class="why-ic">🔒</span><b>Clear about privacy</b><span>Every game and app has its own plain privacy policy.</span></div>
        <div class="why-card reveal" style="--d:.21s"><span class="why-ic">💬</span><b>Real support</b><span>Your email reaches the people who build the app.</span></div>
      </div>
    </section>

    <section class="contact reveal" id="contact">
      <span class="why-ic big">💌</span>
      <h2>Say hello</h2>
      <p>Found a bug, have an idea, or want to work with us? We read every message.</p>
      <a class="btn" href="mailto:{SITE['email']}">Email us</a>
    </section>
  </div>
{footer("", links, COMPANY, studio_mark(), "Little ideas, a touch of magic.", f'<p class="made">Made with care by {COMPANY}</p>')}"""
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print("built index.html")


# The words around each app's guides. The call-to-action box must only say what the app really does.
GUIDE_TEXT = {
    "leafcure": {
        "eyebrow": "Plant care", "list": "Plant problem guides", "more": "More plant guides",
        "cta_title": "Not sure what you are looking at?",
        "cta": "Snap a photo in Leafcure. It names the plant, suggests the likely problem and gives treatment steps. Your first 2 scans are free.",
    },
    "zaytun": {
        "eyebrow": "Hifz help", "list": "Hifz guides", "more": "More hifz guides",
        "cta_title": "Let Zaytun plan it for you",
        "cta": "Zaytun plans your Sabaq, Sabqi and Manzil every day and reminds you. Loop and slow down each ayah, hide words to test yourself, and record your recitation. Offline, no ads, with a 7-day free trial of Premium.",
    },
    # Paincast: weather facts and the user's own diary only, never a health claim
    # (alauddin-apps: docs/paincast/store_listing/claims.md).
    "paincast": {
        "eyebrow": "Pressure explained", "list": "Pressure guides", "more": "More pressure guides",
        "cta_title": "Know before the pressure changes",
        "cta": "Paincast watches the 9-day barometric pressure forecast for your place and can alert you 24 to 48 hours before big changes. Its one-tap diary lets you see how your own entries line up with the pressure. Weather information, not medical advice.",
    },
    # Quitkin: a tracking app for adults, not a medical device. Guides only repeat Smokefree.gov / health-service advice.
    "quit-pet": {
        "eyebrow": "Quit vaping", "list": "Guides for quitting vaping", "more": "More guides",
        "cta_title": "Count each puff, and watch your buddy",
        "cta": "Quitkin counts each puff with one tap, shows your vape-free time and the money you saved, and your buddy's room gets brighter as you cut down. Your log stays on your phone. A tracking app for adults, not medical advice.",
    },
    "wrapnest": {
        "eyebrow": "Gift planning", "list": "Gift planning guides", "more": "More gift guides",
        "cta_title": "Put every gift on one list",
        "cta": "Wrapnest keeps everyone on your list for a birthday, Christmas or any other day, with a budget for each person and what is bought and wrapped. No account, and your lists stay on your phone. Up to 3 people are free.",
    },
    "kinring": {
        "eyebrow": "Family time", "list": "Guides for staying close", "more": "More guides",
        "cta_title": "See the number for your own parents",
        "cta": "Kinring shows about how many more times you may see Mom or Dad, and a quiet daily nudge tells you who needs your time today. Free for one person, and your family list stays on your phone.",
    },
    "toolbill": {
        "eyebrow": "For tradespeople", "list": "Estimate and invoice guides", "more": "More guides",
        "cta_title": "Send the estimate before you leave",
        "cta": "Toolbill makes an estimate on your phone in 1 minute, turns it into an invoice with one tap, and into a receipt when you get paid. Works offline, no login. Your first 3 jobs are free.",
    },
    "alif-garden": {
        "eyebrow": "For parents", "list": "Guides for parents", "more": "More guides for parents",
        "cta_title": "Make letter practice a game",
        "cta": "In Alif Garden your child hears, traces and plays with every Arabic letter, and each star grows a garden. Ages 4 to 8, no ads, no data collected. The first 5 letters are free.",
    },
}


def load_guides(slug, lang="en"):
    """content/<app>/<guide>.html: a JSON header between <!--  --> and then the article body.

    A guide whose "date" is still in the future is left out. The daily workflow runs this build,
    so it goes live by itself on that day (a few pages a week, never a big batch)."""
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    out = []
    for f in sorted((ROOT / "content" / slug).glob("*.html")):
        meta, body = f.read_text(encoding="utf-8").split("-->", 1)
        g = json.loads(meta.replace("<!--", "", 1))
        if g["date"] > today or g.get("lang", "en") != lang:
            continue
        g.update(slug=f.stem, body=body.strip())
        out.append(g)
    return sorted(out, key=lambda g: g["order"])


def guide_list(app_slug):
    guides = load_guides(app_slug)
    if not guides:
        return ""
    cards = "".join(f'<a href="{g["slug"]}/"><b>{E(g["h1"])}</b><span>{E(g["teaser"])}</span></a>' for g in guides)
    return f"""

    <section class="about" id="guides">
      <div class="section-head reveal"><span class="eyebrow">{GUIDE_TEXT[app_slug]["eyebrow"]}</span><h2>{GUIDE_TEXT[app_slug]["list"]}</h2></div>
      <div class="guide-list">{cards}</div>
    </section>"""


def load_cities(slug, lang=""):
    """data/<app>_cities.json: the cities with a daily pressure page (Paincast). tools/city_pages.py writes the pages.
    lang="de": data/<app>_cities_de.json, the German pages under <app>/de/ (tools/city_pages_de.py)."""
    f = ROOT / "data" / f"{slug}_cities{'_' + lang if lang else ''}.json"
    if not f.exists():
        return []
    # A city with a future "from" date waits, so new pages go live a batch at a time.
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    return [c for c in json.loads(f.read_text(encoding="utf-8")) if c.get("from", "") <= today]


def city_paths():
    return [p for a in APPS for p in ([f'{a["slug"]}/pressure/', f'{a["slug"]}/near-me/'] if load_cities(a["slug"]) else [])
            + [f'{a["slug"]}/{c["slug"]}/' for c in load_cities(a["slug"])]
            + ([f'{a["slug"]}/de/'] if load_cities(a["slug"], "de") else [])
            + [f'{a["slug"]}/de/{c["slug"]}/' for c in load_cities(a["slug"], "de")]]


def city_list(app_slug):
    cities = load_cities(app_slug)
    if not cities:
        return ""
    countries = {"US": "USA", "GB": "UK", "CA": "Canada", "AU": "Australia"}
    featured = ["new-york", "chicago", "boston", "london", "manchester", "toronto", "sydney", "melbourne", "adelaide", "brisbane", "perth"]
    picks = [c for c in cities if c["slug"] in featured] or cities[:7]
    cards = "".join(f'<a href="{c["slug"]}/"><b>{E(c["name"])}</b><span>{E(c["region"])}, {countries.get(c["country"], c["country"])}</span></a>' for c in picks)
    cards += f'<a href="pressure/"><b>All {len(cities)} cities</b><span>USA, UK, Canada, Australia</span></a>'
    cards += '<a href="near-me/"><b>Near me</b><span>Open the forecast closest to you</span></a>'
    if load_cities(app_slug, "de"):
        cards += '<a href="de/" lang="de"><b>Deutschland</b><span>Luftdruck heute, auf Deutsch</span></a>'
    return f"""

    <section class="about" id="cities">
      <div class="section-head reveal"><span class="eyebrow">Free forecast</span><h2>Pressure forecast by city</h2><p>The next 9 days of air pressure, updated every morning.</p></div>
      <div class="guide-list">{cards}</div>
    </section>"""


GUIDE_DE = {
    "paincast": {
        "more": "Weitere Ratgeber zum Luftdruck",
        "cta_title": "Wissen, bevor sich der Luftdruck ändert",
        "cta": "Paincast beobachtet die 9-Tage-Luftdruckprognose für deinen Ort und kann dich 24 bis 48 Stunden vor starken Änderungen hinweisen. Mit dem Ein-Tipp-Tagebuch siehst du, wie deine eigenen Einträge zum Luftdruck passen. Wetterinformation, keine medizinische Beratung.",
    },
}


def build_guides():
    paths = []
    for a, lang in [(a, l) for a in APPS for l in ("en", "de")]:
        guides = load_guides(a["slug"], lang)
        de = lang == "de"
        up = "../" if de else ""
        for g in guides:
            path = f'{a["slug"]}/{"de/" if de else ""}{g["slug"]}/'
            url = BASE + path
            prefix = "../../" + up
            image = BASE + path + g["image"] if g.get("image") else BASE + a["slug"] + "/icon.png"
            hero = ""
            if g.get("image"):
                hero = (f'<figure><img src="{g["image"]}" alt="{E(g["image_alt"])}" width="{g["image_size"][0]}" height="{g["image_size"][1]}">'
                        f'<figcaption>{g["image_credit"]}</figcaption></figure>')
            # Our own YouTube video on the same question (header "video"): shown after the box, lazy, with VideoObject.
            video, video_ld = "", ""
            if g.get("video"):
                v = g["video"]
                video = (f'<h2>{"Video" if de else "Watch"}: {E(v["title"])}</h2>'
                         f'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{v["id"]}" title="{E(v["title"])}" loading="lazy" '
                         f'allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>')
                video_ld = ld({"@context": "https://schema.org", "@type": "VideoObject", "name": v["title"], "description": v["description"],
                               "thumbnailUrl": f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg", "uploadDate": v["date"],
                               "duration": f"PT{v['seconds']}S", "embedUrl": f"https://www.youtube.com/embed/{v['id']}",
                               "publisher": {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL}})
            words = GUIDE_DE[a["slug"]] if de else GUIDE_TEXT[a["slug"]]
            play = play_url(a, ("de-" if de else "") + g["slug"]) + ("&hl=de" if de else "")
            btn = f'{a["name"]} bei Google Play' if de else f'Get {a["name"]} on Google Play'
            box = (f'<aside class="guide-cta"><img src="{up}../icon.png" alt="" width="56" height="56"><div><b>{E(words["cta_title"])}</b>'
                   f'<p>{E(words["cta"])}</p>'
                   f'<a class="btn" href="{play}" target="_blank" rel="noopener">{PLAY_ICON} {E(btn)}</a></div></aside>')
            faq = "".join(f'<details class="faq"><summary>{E(q)}</summary><p>{E(x)}</p></details>' for q, x in g["faq"])
            sources = "".join(f'<li><a href="{u}" target="_blank" rel="noopener">{E(t)}</a></li>' for t, u in g["sources"])
            others = "".join(f'<li><a href="../{o["slug"]}/">{E(o["h1"])}</a></li>' for o in guides if o is not g)
            style = f"""
  <style>:root {{ --c1: {a['color']}; --c2: {a['color2']}; --bg: {a['bg']}; }}</style>""" + ld({
                "@context": "https://schema.org", "@type": "Article", "headline": g["h1"], "description": g["description"],
                "image": image, "datePublished": g["date"], "dateModified": g["updated"], "mainEntityOfPage": url,
                "author": {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL},
                "publisher": {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL},
            }) + ld(faq_ld(g["faq"])) + video_ld + ld({
                "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": COMPANY, "item": STUDIO_URL},
                    {"@type": "ListItem", "position": 2, "name": a["name"], "item": BASE + a["slug"] + "/"},
                    {"@type": "ListItem", "position": 3, "name": g["h1"], "item": url}]})
            page = f"""{head(g["title"], g["description"], image, url, prefix, a["color"], style, lang=lang)}
<body class="app-page">
{backdrop()}
  <div class="wrap">
{topbar(prefix, f'<a href="{up}../">{E(a["name"])}</a><a href="{up}../#guides">{"Alle Ratgeber" if de else "All guides"}</a>', COMPANY, studio_mark(prefix))}
    <article class="guide">
      <h1>{E(g["h1"])}</h1>
      <p class="updated">{"Aktualisiert" if de else "Updated"} {g["updated_text"]}</p>
      <p class="answer">{g["answer"]}</p>
      {hero}
      {g["body"]}
      {box}
      {video}
      <h2>{"Fragen und Antworten" if de else "Questions and answers"}</h2>
      <div class="faqs">{faq}</div>
      <h2>{"Quellen" if de else "Sources"}</h2>
      <ul>{sources}</ul>
      {f'<h2>{words["more"]}</h2>{chr(10)}      <ul>{others}</ul>' if others else ""}
    </article>
  </div>
{footer(prefix, "", COMPANY, studio_mark(prefix), "Little ideas, a touch of magic.")}"""
            out = ROOT / path / "index.html"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(page, encoding="utf-8", newline="\n")
            print("built", out.relative_to(ROOT))
            paths.append(path)
    return paths


def build_app_page(a):
    """An app's page, in the same style as a game page. It is also the Support URL in the stores, so the help stays on it."""
    slug = a["slug"]
    url = f"{STUDIO_URL}{slug}/"
    prefix = "../"
    # Android: the store page once live, else the Play test link (only testers on the list can install from it).
    android = play_url(a) if a["status"] == "live" else a.get("test_link")
    if android:
        cta = f'<a class="btn" href="{android}" target="_blank" rel="noopener">{PLAY_ICON} Download for Android</a>'
    else:
        cta = '<span class="btn ghost disabled">🌱 Android coming soon</span>'
    if a.get("ios"):
        cta += f'<a class="btn" href="https://apps.apple.com/app/id{a["ios"]}" target="_blank" rel="noopener">{APPLE_ICON} Download for iPhone</a>'
    else:
        cta += f'<span class="btn ghost disabled">{APPLE_ICON} iPhone coming soon</span>'
    features = "".join(
        f'<div class="feat reveal" style="--d:{i * 0.07:.2f}s"><span class="feat-ic">{ic}</span><b>{E(t)}</b><span>{E(x)}</span></div>'
        for i, (ic, t, x) in enumerate(a["features"])
    )
    steps = "".join(
        f'<div class="feat reveal" style="--d:{i * 0.07:.2f}s"><span class="feat-ic step-no">{i + 1}</span><b>{E(t)}</b><span>{E(x)}</span></div>'
        for i, (t, x) in enumerate(a["steps"])
    )
    faq = "".join(f'<details class="faq"><summary>{E(q)}</summary><p>{answer}</p></details>' for q, answer in a["faq"])
    shots = "".join(
        f'<img src="shots/{i}.jpg" data-big="shots/{i}@2.jpg" alt="{E(a["name"])} screenshot {i}" loading="lazy" width="432" height="970">'
        for i in range(1, a["shots"] + 1)
    )
    dark = a.get("dark_shots", True)  # first half light, second half dark
    per_row = a["shots"] // 2 if dark else a["shots"]
    note = "Light and dark themes. Screens show sample data." if dark else "Screens show sample data."
    gallery = f"""    <section class="gallery tall reveal" aria-label="Screenshots">
      <button class="arrow prev" type="button" aria-label="Previous screenshots">‹</button>
      <div class="shots" style="--n:{per_row}">{shots}</div>
      <button class="arrow next" type="button" aria-label="Next screenshots">›</button>
      <p class="sample">{note}</p>
    </section>"""
    others = "".join(
        f'<a class="mini" href="../{o["slug"]}/" style="--c1:{o["color"]}"><img src="../{icon(f'{o["slug"]}/icon.png')}" alt="" loading="lazy" width="256" height="256"><span>{E(o["name"])}</span></a>'
        for o in APPS if o is not a
    )
    home = f'<a class="mini" href="../" style="--c1:#2B2A6B"><img src="../assets/logo-512.png" alt="" loading="lazy" width="256" height="256"><span>All games and apps</span></a>'
    links = (
        f'<div class="foot-links one"><div><b>{E(a["name"])}</b><a href="privacy.html">Privacy Policy</a><a href="#help">Support</a>'
        '<a href="https://www.apple.com/legal/internet-services/itunes/dev/stdeula/">Terms of Use</a></div></div>'
    )
    follow = f'\n      <p class="follow"><span>Follow:</span>{social_links(a)}</p>' if a.get("social") else ""
    guides = guide_list(slug) + city_list(slug)
    made = f'<p class="made">Made with care by {COMPANY}</p>'
    if a.get("credit"):
        made += f'<p class="credit">{E(a["credit"])}</p>'
    particles = json.dumps(a["particles"], ensure_ascii=False)
    style = f"""
  <link rel="apple-touch-icon" href="../assets/apple-touch-icon.png">
  <style>:root {{ --c1: {a['color']}; --c2: {a['color2']}; --bg: {a['bg']}; }}</style>""" + ld({
        "@context": "https://schema.org", "@type": "MobileApplication", "name": a["title"], "description": a["description"],
        "url": url, "image": url + "icon.png", "applicationCategory": a["category"], "operatingSystem": "Android, iOS",
        "publisher": {"@type": "Organization", "@id": STUDIO_URL + "#org", "name": COMPANY, "url": STUDIO_URL},
    }) + ld(faq_ld(a["faq"])) + ld({
        "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": COMPANY, "item": STUDIO_URL},
            {"@type": "ListItem", "position": 2, "name": a["name"], "item": url}]})

    page = f"""{head(a.get("seo_title", a["title"]), a["description"], url + "icon.png", url, prefix, a["color"], style)}
<body class="app-page" data-particles='{particles}'>
{backdrop()}
  <div class="wrap">
{topbar(prefix, '<a href="#features">Features</a><a href="#help">Help</a><a href="#contact">Contact</a>', COMPANY, studio_mark(prefix))}

    <section class="hero game-hero">
      <div class="hero-text">
        <div class="title-row"><img class="app-icon" src="{icon(f'{slug}/icon.png')[len(slug) + 1:]}" alt="" width="256" height="256">{badge(a)}</div>
        <h1>{E(a['name'])}</h1>
        <p class="app-tag">{E(a['tag'])}</p>
        <p>{E(a['lead'])}</p>
        <div class="cta-row">{cta}</div>
      </div>
      <div class="hero-visual"><div class="phone tall"><img src="shots/1.jpg" alt="{E(a['name'])} screenshot" width="432" height="970"></div></div>
    </section>
{gallery}

    <section class="about" id="features">
      <div class="section-head reveal"><span class="eyebrow">What it does</span><h2>Everything in one simple app</h2></div>
      <div class="feats">{features}</div>
    </section>

    <section class="about" id="how">
      <div class="section-head reveal"><span class="eyebrow">How it works</span><h2>Three easy steps</h2></div>
      <div class="feats three">{steps}</div>
    </section>

    <section class="about" id="help">
      <div class="section-head reveal"><span class="eyebrow">Help</span><h2>Questions and answers</h2></div>
      <div class="faqs">{faq}</div>
    </section>

    <section class="contact reveal" id="contact">
      <span class="why-ic big">💌</span>
      <h2>Contact us</h2>
      <p>Questions, bugs or ideas? We usually reply within 2 days.</p>
      <a class="btn" href="mailto:{SITE['email']}?subject={E(a['name'])}">Email us</a>{follow}
    </section>{guides}

    <section class="more">
      <div class="section-head reveal"><span class="eyebrow">More from {COMPANY}</span><h2>Keep exploring</h2></div>
      <div class="minis">{others}{home}</div>
    </section>
  </div>
{footer(prefix, links, COMPANY, studio_mark(prefix), "Little ideas, a touch of magic.", made)}"""
    out = ROOT / slug / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    print("built", out.relative_to(ROOT))


def build_about():
    """/about/: who makes the site and how its pages are made (the "who, how and why" Google's quality guidelines ask about)."""
    url = BASE + "about/"
    apps = "".join(f'<li><a href="../{a["slug"]}/">{E(a["name"])}</a>: {E(a["tagline"])}</li>' for a in STUDIO_APPS)
    games = ", ".join(f'<a href="../{g["slug"]}/">{E(g["name"])}</a>' for g in STUDIO_GAMES)
    desc = "Alauddin Studio is a small independent app and game studio in Bangladesh. Who we are, what we make and how our guides and pressure pages are made."
    extra = ld({"@context": "https://schema.org", "@graph": [
        org_ld(),
        {"@type": "AboutPage", "@id": url, "url": url, "name": "About " + COMPANY, "description": desc,
         "about": {"@id": STUDIO_URL + "#org"}, "isPartOf": {"@id": STUDIO_URL + "#site"}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": COMPANY, "item": STUDIO_URL},
            {"@type": "ListItem", "position": 2, "name": "About", "item": url}]}]})
    page = f"""{head("About " + COMPANY + ": who we are and how we work", desc, STUDIO_URL + "assets/og.png", url, "../", "#EEF5FF", extra)}
<body class="app-page">
{backdrop()}
  <div class="wrap">
{topbar("../", '<a href="../#apps">Apps</a><a href="../#games">Games</a><a href="../#contact">Contact</a>', COMPANY, studio_mark("../"))}
    <article class="guide">
      <h1>About {COMPANY}</h1>
      <p class="answer">{COMPANY} is a small independent studio in Bangladesh, started in 2026. We make simple Android and iPhone apps that each solve one everyday problem, and gentle idle games. Everything on this site is written and checked by the people who build the apps.</p>
      <h2>What we make</h2>
      <ul>{apps}</ul>
      <p>Games: {games}.</p>
      <h2>How our pages are made</h2>
      <ul>
        <li><b>Guides</b> answer one real question each. Every guide lists the sources it draws on at the bottom, and shows when it was last updated. Health-related guides only repeat public advice from health services and universities, and are not medical advice.</li>
        <li><b>Paincast pressure pages</b> are rebuilt every morning from the MET Norway forecast (CC BY 4.0). For US cities, the past 7 days come from National Weather Service station readings. They are weather information, not medical advice.</li>
        <li><b>Quran memorization plans and Noorani Qaida letter pages</b> are made from each surah's ayah count and each letter's forms, to help learners plan their practice in Zaytun and Alif Garden.</li>
        <li>We do not buy reviews or links, and we do not publish pages just to fill the site. Pages that do not help anyone are taken out of search.</li>
      </ul>
      <h2>Privacy</h2>
      <p>Every app and game has its own plain privacy policy, linked from its page. We collect as little as we can.</p>
      <h2>Contact</h2>
      <p>Found a mistake on a page, or have a question? Email <a href="mailto:{SITE['email']}">{SITE['email']}</a>. Your message reaches the people who build the apps, and we fix errors we are told about.</p>
      <p>Find all our apps on <a href="{PLAY_DEV}" target="_blank" rel="noopener">Google Play</a>.</p>
    </article>
  </div>
{footer("../", "", COMPANY, studio_mark("../"), "Little ideas, a touch of magic.")}"""
    out = ROOT / "about" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    print("built about/index.html")


build_home()
for game in GAMES:
    build_game(game)
build_studio()
build_about()
for app in APPS:
    build_app_page(app)
guide_paths = build_guides()
write_seo_files(ROOT, BASE, ["", "about/", "games/"] + [g["slug"] + "/" for g in GAMES + APPS] + guide_paths + city_paths(), set(city_paths()))
