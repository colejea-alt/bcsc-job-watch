# BCSC job watch

Checks the BCSC AppliTrack job board (internal view, which includes all public postings plus the internal-only ones) every hour, 7am–9pm. Alerts on **new**, **changed** (closing date, location, title, description edits) and **removed** postings. ⭐ marks certified teaching jobs and ESL / K-1 roles.

## Get alerts on a phone
1. Install the free **ntfy** app (iPhone or Android).
2. Tap **+** and subscribe to the topic in `data/ntfy_topic.txt`. Keep the server as ntfy.sh.
3. Do the same on a second phone if wanted.

## Files
- `data/history.csv` — every event ever seen, with links. Open in Numbers or Excel to see how postings move over time.
- `data/snapshot.json` — the last seen state of the board.
- `data/run.log` — output of each scheduled run.

## Commands
```bash
python3 bcsc_jobs.py          # check now
python3 bcsc_jobs.py --test   # self-test
launchctl bootout gui/$(id -u)/com.bcsc.jobwatch   # stop the schedule
```

Runs only while the Mac is awake. A run missed during sleep happens once on wake.

## Dashboard
Open `dashboard.html` in any browser. Every hourly check rewrites it. It shows open postings over time, new vs. removed per week, a searchable list of open jobs (with a ⭐-only filter) and the activity log. Edit the page's layout in `dashboard_template.html`.
