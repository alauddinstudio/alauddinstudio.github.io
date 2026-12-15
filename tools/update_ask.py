"""Ask old app builds again, once a day, to update. Never locks anyone.

Old builds (Paincast 1.0.3-1.0.7) ask about a new version only while the
`latest` number in <app>/app.json is higher than the one the user last
said "Later" to. Raising it by one a day asks them again the next day,
through Google Play's own update sheet. The broken lock page of those
builds comes only with `min`, which this never touches.

It starts by itself. Once the Play Store page shows `wait_for` (the first
build that stays quiet when Play has nothing newer for the phone), it
waits one more day for Play to reach every phone. Then it sets `latest`
to `build` and adds one each day until `until`. Config and state live in
tools/update_ask.json. It never fails the daily build: a problem is
printed and that app is skipped.

    python3 tools/update_ask.py [--today YYYY-MM-DD]

Why and how: alauddin-apps/docs/app_kit/update-flow.md.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "tools", "update_ask.json")


def play_version(package):
    """The version the public Play Store page shows, or None."""
    url = f"https://play.google.com/store/apps/details?id={package}&hl=en&gl=US"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as res:
        html = res.read().decode("utf-8", "replace")
    m = re.search(r'\[\[\["(\d+(?:\.\d+)+)"\]\]', html)
    return m.group(1) if m else None


def as_tuple(v):
    return tuple(int(x) for x in v.split("."))


def step(app, c, today):
    """One app, one day. True when the config changed."""
    if today > datetime.date.fromisoformat(c["until"]):
        print(f"{app}: past {c['until']}, nothing to do")
        return False
    if not c.get("live_seen"):
        v = play_version(c["package"])
        print(f"{app}: Play shows {v}, waiting for {c['wait_for']}")
        if v and as_tuple(v) >= as_tuple(c["wait_for"]):
            c["live_seen"] = today.isoformat()
            print(f"{app}: {v} is live; asking starts tomorrow")
            return True
        return False
    if today <= datetime.date.fromisoformat(c["live_seen"]):
        print(f"{app}: live since today; asking starts tomorrow")
        return False
    if c.get("last_day") == today.isoformat():
        print(f"{app}: already raised today")
        return False
    path = os.path.join(ROOT, c["dir"], "app.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    android = data["android"]
    old = int(android.get("latest", 0))
    new = c["build"] if old < c["build"] else old + 1
    android["latest"] = new
    notes = data.get("notes")
    if isinstance(notes, dict):
        # Builds 12+ show the notes only when their `build` is `latest`.
        notes["build"] = new
        notes["version"] = c["wait_for"]
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")
    c["last_day"] = today.isoformat()
    print(f"{app}: latest {old} -> {new}")
    return True


def main():
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if len(sys.argv) == 3 and sys.argv[1] == "--today":
        today = datetime.date.fromisoformat(sys.argv[2])
    with open(CONFIG, encoding="utf-8") as f:
        config = json.load(f)
    changed = False
    for app, c in config.items():
        try:
            changed = step(app, c, today) or changed
        except Exception as e:  # never break the daily build
            print(f"{app}: skipped ({e!r})")
    if changed:
        with open(CONFIG, "w", encoding="utf-8") as f:
            f.write(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
