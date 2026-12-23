"""Sets a game's `new_build` in data/games.json by itself once its new version is live on Play.

The games show their update card only while `new_build` is higher than the phone's build
(cozy-idle-games/docs/how_to/game_update.md). Setting it by hand meant waiting for the
review. Instead, when a build is sent to Play, its game entry gets

    "next": {"version": "1.0.1", "build": 9}

and this script (GitHub Action .github/workflows/game-live.yml, every 3 hours) reads the
public Play Store page. Once the page shows that version or newer, it sets
`new_build` = 9, puts the same version and build into `notes` (if there are notes) and
removes `next`. `min_build` is never touched: a lock stays a hand decision.

    python3 tools/game_live.py           # check every game that has "next"
    python3 tools/game_live.py --dry     # only print

Never fails the workflow: a problem is printed and that game is skipped.
Exit status 0 always; prints CHANGED when games.json was written.
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES = os.path.join(ROOT, "data", "games.json")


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


def step(game):
    """One game. True when its entry changed."""
    nxt = game.get("next")
    if not isinstance(nxt, dict):
        return False
    slug = game.get("slug")
    v = play_version(game["pkg"])
    print(f"{slug}: Play shows {v}, waiting for {nxt['version']} (build {nxt['build']})")
    if not v or as_tuple(v) < as_tuple(nxt["version"]):
        return False
    build = int(nxt["build"])
    if int(game.get("new_build") or 0) < build:
        game["new_build"] = build
    notes = game.get("notes")
    if isinstance(notes, dict):
        notes["version"] = nxt["version"]
        notes["build"] = build
    del game["next"]
    print(f"{slug}: {v} is live, new_build = {game['new_build']}")
    return True


def main():
    dry = "--dry" in sys.argv
    with open(GAMES, encoding="utf-8") as f:
        data = json.load(f)
    changed = False
    for game in data.get("games", []):
        try:
            changed = step(game) or changed
        except Exception as e:  # never break the workflow
            print(f"{game.get('slug')}: skipped ({e!r})")
    if changed and not dry:
        with open(GAMES, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        print("CHANGED")


if __name__ == "__main__":
    main()
