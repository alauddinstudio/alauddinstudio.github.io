"""Keeps low-value generated pages out of Google, after every build.

    python3 tools/prune.py      (last, after build.py and seo_pages.py)

data/noindex.json lists page paths ("paincast/omaha/"). Each one:
  - stays live (the apps and other pages still link to it),
  - gets <meta name="robots" content="noindex,follow"> in its <head>,
  - is taken out of sitemap.xml (so IndexNow skips it too).
To index a page again, take its path out of the list and run the build.
Why (2026-12-30): from 2026-12-21 Google showed the whole site far less.
About 300 of the 352 sitemap pages came from templates, and 168 of them had
no Google impression in 90 days. See docs/common/website_seo_plan.md.
"""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://alauddinstudio.com/"
TAG = '<meta name="robots" content="noindex,follow">'


def main():
    paths = json.loads((ROOT / "data" / "noindex.json").read_text(encoding="utf-8"))["paths"]
    tagged = 0
    for p in paths:
        f = ROOT / p / "index.html"
        if not f.exists():
            print("missing:", p)
            continue
        html = f.read_text(encoding="utf-8")
        if 'name="robots"' in html:
            continue
        html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  ' + TAG, 1)
        f.write_text(html, encoding="utf-8", newline="\n")
        tagged += 1
    sm = ROOT / "sitemap.xml"
    text = sm.read_text(encoding="utf-8")
    drop = {BASE + p for p in paths}
    loc = re.compile(r"<loc>([^<]+)</loc>")
    lines = [l for l in text.split("\n") if not ((m := loc.search(l)) and m.group(1) in drop)]
    kept = "\n".join(lines)
    removed = text.count("<url>") - kept.count("<url>")
    sm.write_text(kept, encoding="utf-8", newline="\n")
    print(f"noindex: {len(paths)} pages ({tagged} newly tagged), {removed} left sitemap.xml, {kept.count('<url>')} remain")


if __name__ == "__main__":
    main()
