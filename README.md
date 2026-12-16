# World news globe

A glowing wireframe globe with world news pins, a year slider back to 1990, and country, state and county statistics.
`index.html` is the whole page; everything it shows is in `data/`.

The news comes from `crawler/crawler.py`, which GitHub runs every 8 hours and which saves a fresh `data/events.json`.

## Put it online (free, about 10 minutes)

1. **Make a repository.** On GitHub, choose **New repository**, give it a name, set it to **Public** (free GitHub Pages needs public, unless you have a paid plan), and create it.
2. **Upload the files.** On the new repository's page, choose **Add file > Upload files** and drag in everything from this folder, including the `.github` folder and `.nojekyll`, then **Commit changes**.
   Some computers hide folders whose names start with a dot. If `.github` didn't upload, choose **Add file > Create new file**, type `.github/workflows/news.yml` as the name, paste in the contents of that file, and commit.
3. **Let the crawler save its work.** **Settings > Actions > General > Workflow permissions**: choose **Read and write permissions** and save.
4. **Turn on the website.** **Settings > Pages**: under **Build and deployment**, pick **Deploy from a branch**, branch **main**, folder **/ (root)**, and save. After a minute or two the page shows your site's address.
5. **Run the crawler once now.** **Actions > Update news > Run workflow**. When it finishes (about a minute), the site shows the new pins. After that it runs on its own every 8 hours, at 00:17, 08:17 and 16:17 UTC (4:17 PM, 12:17 AM and 8:17 AM Pacific). A globe left open in a browser picks up each new run within about 20 minutes, with no reload needed.

## Optional: let Claude write the summaries

Without this, the crawler uses its own rules: it picks the clearest outlet headline and the first sentences of that outlet's summary.
With it, Claude rewrites each incident's headline and summary in neutral wording of its own, picks the category and names the place.

1. Get an API key from the Claude Console (console.anthropic.com > API keys).
2. In the repository: **Settings > Secrets and variables > Actions**.
   - **Secrets** tab: add `ANTHROPIC_API_KEY` with the key.
   - **Variables** tab: add `CLAUDE_MODEL` with the model ID you want to use, from Anthropic's models overview page.
3. Each run sends one request per 12 incidents, so usually about 5 to 15 requests every 8 hours. API use is billed to the Console account.

If either is missing, or a request fails, the crawler quietly falls back to its own rules.

## How the crawler works

1. **Read the feeds.** It downloads each public RSS or Atom feed listed in `crawler/feeds.json` and keeps stories from the last 72 hours. A feed that fails is skipped and named in the run log.
2. **Group the stories.** Stories with closely matching headlines, or with similar wording and the same names in them, are treated as one incident. A second pass joins incidents reported at the same city, in the same category, within 36 hours.
3. **Sort into a category.** Keyword lists score each incident for the nine map categories: conflict, politics, disasters, economy, tech, health, crime, protests and culture. Words in the headline count double.
4. **Find the place.** It looks for place names in the headline and summary, using a built-in list of 250 countries, 2,575 states and provinces and 5,559 cities (`crawler/gazetteer.json`). A city wins when its country is also mentioned or it is large; otherwise it falls back to the state, then the country. Place names that are also common words (Mobile, Reading, Nice and so on) are ignored. Stories with no place are left off the map.
5. **Write the summary.** It keeps the most central headline and up to about two sentences of summary, or Claude's rewrite if that step is on.
6. **Save.** The new incidents (up to 150 per run, those covered by the most outlets first) replace earlier pins of the same story. Pins from earlier runs stay for 7 days. Past events for the year slider are kept as they are. Each card shows the date and time of the first report, the outlets, and links to the original articles.

## Storm tracks

`crawler/storms.py` runs in the same workflow and updates `data/storms.json`, which the storm button on the globe reads.

- **Archive:** the page ships with 3,057 storm tracks from 1990 to September 2024, from IBTrACS, the global best-track archive kept by NOAA. Every 3 days the script downloads NOAA's file of the last three years of storms and adds or updates them.
- **Active storms:** on every run it downloads NOAA's file of active storms. A storm whose last position is under two days old shows in Latest news with a ring at its current position.
- **Current positions:** it also reads GDACS, the UN and EU disaster alert feed, for tropical cyclone positions and wind speeds.
- **Strength colors:** the line color follows the wind at each point on the Saffir-Simpson scale, from tropical depression (gray blue) to Category 5 (magenta).
- If a source fails, the step logs it and keeps the file as it was, and the news still updates. These sources could not be reached where this was built, so check the first run's log.

To test it without the internet: `python crawler/storms.py --fixtures tests/storms --out test-storms.json --now 2026-12-14T22:00:00Z` (the active storm in `tests/storms` is made up).

## Change it

- **Outlets:** edit `crawler/feeds.json`. Each entry is a name, shown on the pins, and a feed address. The addresses there are the outlets' usual public feeds but could not be tested where this was built, so check the first run's log and swap any that fail.
- **How often:** edit the `cron` line in `.github/workflows/news.yml`. `17 */8 * * *` means minute 17 of every 8th hour, in UTC; `17 */4 * * *` would be every 4 hours.
- **How far back and how long pins stay:** add `--max-age 48` or `--keep-days 3` to the `python crawler/crawler.py` line in the workflow. Pins older than that leave the main map and move to `data/news-archive`, one file per month, with `index.json` listing every day. The globe's day list next to Latest news shows each day, new ones included, and loads an archived day when you pick it. Add `--no-archive` to drop old pins instead.

## Run it on your own computer

Needs Python 3.9 or newer.

```
python crawler/crawler.py                 # fetch the feeds and update data/events.json
python -m http.server 8000                # then open http://localhost:8000
```

To try it without the internet, using the sample feeds in `tests/feeds` (made-up stories):

```
python crawler/crawler.py --fixtures tests/feeds --out test-events.json --now 2026-12-14T22:00:00Z --no-ai
```

For the Claude step on your own computer: `pip install anthropic`, sign in with `ant auth login` (or set `ANTHROPIC_API_KEY`), and set `CLAUDE_MODEL`.

## Notes

- Outlets' feeds are meant for readers and aggregators; check each outlet's terms if you plan wider use. In rule-based mode the cards show the outlets' own short headlines and summaries with a link back to the article.
- Storm data: IBTrACS v04 (NOAA National Centers for Environmental Information) and GDACS.
- Place list: GeoNames (CC BY 4.0) and the world-countries data set (ODbL). Other data credits are in the page's menu.
