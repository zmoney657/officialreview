# OfficialReview.com

NFL officiating crew stats, trends and weekly matchup leans. Built from open [nflverse](https://github.com/nflverse) data and published with GitHub Pages.

## How it works
- `fetch_data.sh` downloads schedules, officials, team colors and play-by-play for the last six seasons.
- `compute.py` works out crew, team and betting/fantasy stats and this week's slate.
- `build.py` puts the numbers into `site_template.html` and writes `site/index.html`.
- `.github/workflows/deploy.yml` rebuilds and redeploys on every push, on a Tue/Wed/Thu schedule during the season, and on demand (Actions tab, then "Run workflow").

## Weekly routine: referee assignments
Assignments usually post midweek (Football Zebras). Open `assignments.json` on GitHub, click the pencil, type each referee next to the game (keys look like `MIN@NE`), and commit. The site rebuilds in about two minutes. Name spelling must match the referee list on the site. At the start of a new week, replace the file's keys with the new games (the site shows them on the cards).

## Run locally
    pip install -r requirements.txt
    bash fetch_data.sh
    python build.py
    open site/index.html
