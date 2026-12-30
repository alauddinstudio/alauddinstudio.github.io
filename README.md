# alauddinstudio.com

The whole Alauddin Studio website lives in this one repo. When you push here, GitHub Pages updates https://alauddinstudio.com within a minute or two.

## Three rules

1. **Change the site only here.** The `cozy-idle-games` and `alauddin-apps` repos hold no copy of the site, and should not.
2. **Don't hand-edit the game and app pages.** To change their text, edit `data/games.json`, then run:
   ```
   python3 tools/build.py
   python3 tools/seo_pages.py
   python3 tools/prune.py
   ```
   `prune.py` runs last: every page listed in `data/noindex.json` gets `noindex,follow` and leaves `sitemap.xml` (the page itself stays live).
   `build.py` rewrites `sitemap.xml` (it keeps the Quran and Qaida block that `seo_pages.py` adds, so running it alone is safe). Every URL gets a `lastmod`: today for the daily city pages, otherwise the date of the page's last git commit. Run `seo_pages.py` too when you change the Quran or Qaida pages.
3. **Never change a page's address.** These addresses are set in Play Console, AdMob and the game code.
4. **Run `git pull` before you start.** A GitHub Action commits the Paincast city pages every day (09:17 UTC), so your copy falls behind.

## What each file does

| File or folder | What it is | Edit by hand? |
|---|---|---|
| `data/games.json` | Text, status and colors for every game and app. The games read it at launch to show the "More cozy games" list | Yes, every change starts here |
| `content/<app>/*.html` (`leafcure`, `zaytun`) | Guides: a JSON header, then the article. `build.py` makes `<app>/<file name>/` from each. A guide whose `date` is in the future stays hidden; the daily workflow builds the site, so it goes live by itself on that day. The words around each app's guides are in `GUIDE_TEXT` in `build.py`. An optional `"video"` in the header (`id`, `title`, `description`, `date` = YouTube upload time, `seconds`) shows our own YouTube video on the same question, with `VideoObject` schema | Yes. Never rename a published file, the name is its address |
| `tools/build.py` | Builds all pages from `games.json` | Only to change the design |
| `data/noindex.json`, `tools/prune.py` | Generated pages kept out of Google (168 city, surah and Qaida pages with 0 impressions in 90 days, set 2026-12-30). They stay live and linked. Take a path out of the list to index it again | List: yes |
| `about/` | Who runs the site and how the pages are made, with the studio's `Organization` schema (built by `build_about()` in `build.py`) | No, the build makes it |
| `data/paincast_cities.json` | The cities for the Paincast pressure pages (name, place, time zone). A city with a future `"from"` date stays hidden until that day, so new cities go live a batch at a time. US cities also have `"nws"`: the National Weather Service station whose readings fill the "last 7 days" part (pick a big airport that reports every hour; a new US city without one gets the first station NWS lists for its point) | Yes. Never change a published `slug`, it is the page address |
| `tools/city_pages.py` | Builds `paincast/<city>/` and `paincast/pressure/` from the MET Norway forecast. Run `python3 tools/build.py` after adding a city, so the sitemap gets it | Only to change the design or the pressure logic (it copies the Paincast app's logic) |
| `data/paincast_cities_de.json`, `tools/city_pages_de.py` | German pressure pages: `paincast/de/` ("Luftdruck heute in Deutschland") and `paincast/de/<city>/`. Same MET forecast and pressure logic as `tools/city_pages.py` (imported), German words only; no history part. Same `"from"` batches. The daily workflow runs it after `city_pages.py`. Words follow Paincast's `claims.md` (weather and the user's own diary only) | Cities: yes. Never change a published `slug` |
| `paincast/<city>/`, `paincast/pressure/`, `paincast/near-me/` | City pressure pages, the list of all cities (with the biggest changes of the next 3 days) and the near-me page, rebuilt daily by `.github/workflows/paincast-cities.yml` | No, the daily build overwrites them |
| `data/paincast_history/<city>.json` | The next 24 forecast hours saved by each daily run; the city pages build their "last 24 hours / last 7 days" part from it (labelled as saved forecasts, not station readings). US cities show real NWS station readings instead (api.weather.gov, last 7 days, no key) and fall back to this file when NWS fails or the station has been quiet for over 3 hours | No, the daily build writes it |
| `index.html`, `games/`, `honeybee/`, `bakery/`, `flower/`, `petsalon/`, `sheep/`, `wooltree/`, `leafcure/index.html`, `paincast/index.html`, `kinring/index.html`, `robots.txt`, `sitemap.xml` | Pages made by the build | No, the next build overwrites them |
| `honey-bee/`, `cozy-bakery/`, `flower-shop/`, `pet-salon/`, `sheep-merge/`, `tiny-caravan/`, `whisker-village/`, and the root `privacy.html` and `support.html` (Wool Tree) | Game Privacy and Support pages. Each folder's `index.html` just sends visitors to `support.html`, because the games link to addresses like `alauddinstudio.com/pet-salon` | Yes, hand-written |
| `leafcure/privacy.html`, `paincast/privacy.html`, `kinring/privacy.html` | App Privacy pages | Yes, hand-written |
| `assets/` | Design (`style.css`, `app.js`), logo, game icons, screenshots, videos | Yes. But don't rename files in `assets/icons/` or `assets/shots/`, the games load images by these names |
| `app-ads.txt` | AdMob file | No, it must stay at the root |
| `CNAME` | The `alauddinstudio.com` domain | No |
| `google*.html` | Search Console verification | No, deleting them cancels verification |
| `.nojekyll` | Tells GitHub to serve files exactly as they are | No |

## More details

- Day-to-day guide (what each page holds, taking a game live, adding a new game or app, domain and accounts): [`docs/cozyidle_website.md`](https://github.com/Alauddinahmed9282/cozy-idle-games/blob/main/docs/cozyidle_website.md) in the `cozy-idle-games` repo.
- Architecture (what each repo does, what changed on 2026-11-02): [`docs/common/website_architecture.md`](https://github.com/Alauddinahmed9282/cozy-idle-games/blob/main/docs/common/website_architecture.md). The same file is also in `alauddin-apps/docs/common/`.
