"""Tells Bing (and the other IndexNow search engines) which pages changed.

    python tools/indexnow.py                 pages changed in the last commit
    python tools/indexnow.py --since REF     pages changed since a git ref
    python tools/indexnow.py --all           every URL in sitemap.xml
    python tools/indexnow.py --dry-run ...   print the URLs, send nothing

The daily workflow runs it after its push. The key below is public by design:
IndexNow checks it against /<key>.txt on the site, so it proves the site is ours.
Google does not use IndexNow; it reads sitemap.xml.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOST = "alauddinstudio.com"
SITE = f"https://{HOST}/"
KEY = "96c183ab0f04e61c178441ff8a0791bf"
ENDPOINT = "https://api.indexnow.org/indexnow"


def sitemap_urls():
    return re.findall(r"<loc>([^<]+)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))


def changed_urls(since):
    out = subprocess.run(["git", "diff", "--name-only", since, "HEAD"], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    known = set(sitemap_urls())
    urls = []
    for f in out:
        if f == "index.html":
            u = SITE
        elif f.endswith("/index.html"):
            u = SITE + f[: -len("index.html")]
        else:
            continue
        if u in known:  # only pages we want found (not drafts or redirects)
            urls.append(u)
    return urls


def send(urls):
    for i in range(0, len(urls), 10000):
        body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"{SITE}{KEY}.txt",
                           "urlList": urls[i:i + 10000]}).encode()
        req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"IndexNow: {len(urls[i:i + 10000])} URLs, HTTP {r.status}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--since", default="HEAD~1")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    urls = sitemap_urls() if args.all else changed_urls(args.since)
    if not urls:
        print("IndexNow: nothing changed")
        return
    if args.dry_run:
        print("\n".join(urls))
        print(len(urls), "URLs")
        return
    try:
        send(urls)
    except Exception as e:  # never fail the daily build over this
        print(f"IndexNow failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
