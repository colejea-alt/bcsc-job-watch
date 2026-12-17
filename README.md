# BCSC job watch

Checks the BCSC AppliTrack job board (internal view: all public postings plus the internal-only ones) every hour, about 7am–9pm Indiana time, on GitHub Actions. No computer needs to be on. Alerts on **new**, **changed** (closing date, location, title, description edits) and **removed** postings. ⭐ marks certified teaching jobs and ESL / K-1 roles.

## Dashboard
Published to GitHub Pages after every check (link in the repo's About box / Actions run). It has the open-postings line, new vs. removed by week, a sortable and filterable "Open now" table (click a row for the full posting) and the activity log. Layout lives in `dashboard_template.html`.

## Phone alerts
1. Install the free **ntfy** app (iPhone or Android).
2. Subscribe to the private topic (stored as the `BCSC_NTFY_TOPIC` repository secret; the owner has it).

## Files
- `data/history.csv` — every event ever seen, with links.
- `data/snapshot.json` — the last seen state of the board, including full descriptions.
- `.github/workflows/check.yml` — the hourly schedule. Actions tab → "Check BCSC jobs" → **Run workflow** for a manual check.

## Run locally
```bash
python3 bcsc_jobs.py --test   # self-test
python3 bcsc_jobs.py          # check now (writes dashboard.html)
```
