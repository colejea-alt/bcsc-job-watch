#!/usr/bin/env python3
"""Watch the BCSC AppliTrack job board: report new, changed and removed postings.

Postings are tracked by JobID, so the board's "Openings as of <date>" header and
re-sorting never count as changes. Run with no args to check; --test to self-check.
"""
import csv, hashlib, html, json, os, re, subprocess, sys, urllib.parse
from datetime import datetime

DATA_URL = "https://www.applitrack.com/bcsck12/onlineapp/jobpostings/Output.asp?all=1&internal=internal"
JOB_LINK = "https://www.applitrack.com/bcsck12/onlineapp/default.aspx?AppliTrackJobId={}&AppliTrackLayoutMode=detail&AppliTrackViewPosting=1"
HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "data", "snapshot.json")
DASHBOARD = os.path.join(HERE, "dashboard.html")
HISTORY = os.path.join(HERE, "data", "history.csv")
# Star = her fit: certified teaching jobs, or ESL / early-grade titles. Never aides, subs or support staff.
STAR_WORDS = re.compile(r"\b(esl|ell|enl|el teacher|english learners?|english language|kindergarten|"
                        r"first grade|1st grade|grade 1|elementary teacher|classroom teacher)\b", re.I)
NOT_STAR = re.compile(r"assistant|\bta\b|substitute|\bsub\b|custod|cafeteria|food service|coach|psycholog|therapist|patholog|nurse", re.I)
# Phone push via the free ntfy app. In the cloud the topic comes from a secret; locally from this file.
_topic_file = os.path.join(HERE, "data", "ntfy_topic.txt")
NTFY_TOPIC = os.environ.get("BCSC_NTFY_TOPIC") or (open(_topic_file).read().strip() if os.path.exists(_topic_file) else "")


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").split())


def rich_text(s):
    """Posting HTML -> plain text that keeps paragraphs and bullets (shown via textContent, so no HTML runs)."""
    s = re.sub(r"(?i)<li[^>]*>", "\n• ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d|ul|ol|tr)>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(l.split()) for l in s.split("\n"))).strip()


def fetch():
    # curl, not urllib: python.org builds on macOS often lack SSL root certs.
    raw = subprocess.run(["curl", "-fsSL", "--max-time", "60", "-A", "Mozilla/5.0", DATA_URL],
                         capture_output=True, check=True).stdout.decode("cp1252", "replace")  # feed is Windows-1252
    parts = re.findall(r"document\.write\('((?:[^'\\]|\\.)*)'\)", raw)
    return "".join(p.replace("\\'", "'").replace('\\"', '"').replace("\\n", "\n") for p in parts)


def parse(page):
    jobs = {}
    for block in re.split(r"<ul class='postingsList'", page)[1:]:
        m = re.search(r"JobID:\s*(\d+)", block)
        if not m:
            continue
        head = block.partition("Additional Information")[0]
        # Description only: the block's tail also holds the next posting's "Openings as of <today>" header.
        desc = re.search(r"id='DescriptionText\d+_'[^>]*>(.*?)(?:<img src='https://www\.applitrack\.com/clear\.gif'|<div class='label' align='right')",
                         block, re.S)
        details = rich_text(desc.group(1)) if desc else ""
        title = re.search(r"id='wrapword'[^>]*>(.*?)</td>", head, re.S)
        fields = {text(k).rstrip(":"): text(v) for k, v in
                  re.findall(r"<span class=.label.\s*>(.*?)</span>.*?<span class=.normal.>(.*?)</li>", head, re.S)}
        jobs[m.group(1)] = {
            "title": text(title.group(1)) if title else "",
            "type": fields.get("Position Type", ""),
            "location": fields.get("Location", ""),
            "posted": fields.get("Date Posted", ""),
            "available": fields.get("Date Available", ""),
            "closing": fields.get("Closing Date", ""),
            "description": hashlib.sha1(details.encode()).hexdigest()[:12],
            "details": details,
        }
    return jobs


def diff(old, new):
    events = []
    for jid in new.keys() - old.keys():
        events.append(("NEW", jid, new[jid], ""))
    for jid in old.keys() - new.keys():
        events.append(("REMOVED", jid, old[jid], ""))
    for jid in new.keys() & old.keys():
        o = old[jid]
        # "details" is covered by the "description" hash. Snapshots from before details were stored
        # hashed the description differently, so skip that compare once instead of 68 false alerts.
        skip = {"details"} | (set() if "details" in o else {"description"})
        changed = [f"{k}: {o.get(k)!r} -> {v!r}" if k != "description" else "description edited"
                   for k, v in new[jid].items() if k not in skip and o.get(k) != v]
        if changed:
            events.append(("CHANGED", jid, new[jid], "; ".join(changed)))
    return sorted(events, key=lambda e: (e[0], e[2]["title"]))


def star(job):
    both = f"{job['title']} {job['type']}"
    fit = job["type"].startswith("Certified") or STAR_WORDS.search(both)
    return "⭐ " if fit and not NOT_STAR.search(both) else ""


def notify(title, body, click_url=None):
    print(f"{title}\n{body}")
    msg = body.replace('"', "'")[:240]
    if sys.platform == "darwin":  # Mac pop-up when run locally; the cloud run only pushes
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}" sound name "Glass"'],
                       check=False)
    if NTFY_TOPIC:
        cmd = ["curl", "-fsS", "--max-time", "30", "-H", "Title: " + title.encode("ascii", "ignore").decode(),
               "--data-binary", body, f"https://ntfy.sh/{urllib.parse.quote(NTFY_TOPIC)}"]
        if click_url:
            cmd[5:5] = ["-H", f"Click: {click_url}"]
        if subprocess.run(cmd, capture_output=True).returncode:
            print("ntfy push failed", file=sys.stderr)


def write_dashboard(jobs, now):
    rows = list(csv.DictReader(open(HISTORY))) if os.path.exists(HISTORY) else []
    for r in rows:
        r["star"] = bool(star(r))
    data = {"updated": now, "events": rows,
            "jobs": [dict(j, id=k, star=bool(star(j)), link=JOB_LINK.format(k)) for k, j in jobs.items()]}
    tpl = open(os.path.join(HERE, "dashboard_template.html")).read()
    # "<\/" keeps a posting title from closing the <script> tag early.
    with open(DASHBOARD, "w") as f:
        f.write(tpl.replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/")))


def main():
    try:
        jobs = parse(fetch())
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"Fetch failed, will retry next run: {e}", file=sys.stderr)
        return 1
    if not jobs:  # site layout changed or outage: keep the old snapshot, warn once per run
        notify("BCSC job watch needs a look", "Found 0 postings. The site may have changed layout.")
        return 1

    first_run = not os.path.exists(SNAPSHOT)
    old = {} if first_run else json.load(open(SNAPSHOT))
    events = diff(old, jobs)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    os.makedirs(os.path.dirname(SNAPSHOT), exist_ok=True)
    new_file = not os.path.exists(HISTORY)
    with open(HISTORY, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["checked_at", "event", "job_id", "title", "type", "location", "posted", "details", "link"])
        for kind, jid, job, details in events:
            w.writerow([now, "BASELINE" if first_run else kind, jid, job["title"], job["type"],
                        job["location"], job["posted"], details, JOB_LINK.format(jid)])
    json.dump(jobs, open(SNAPSHOT, "w"), indent=1, sort_keys=True)
    write_dashboard(jobs, now)

    if first_run:
        print(f"Baseline saved: {len(jobs)} postings. Alerts start on the next run.")
        return 0
    if not events:
        print(f"{now}: no changes ({len(jobs)} postings).")
        return 0
    lines = [f"{star(j)}{k}: {j['title']} @ {j['location']}" + (f" ({d})" if d else "") for k, jid, j, d in events]
    lines.sort(key=lambda l: not l.startswith("⭐"))
    counts = {k: sum(e[0] == k for e in events) for k in ("NEW", "CHANGED", "REMOVED")}
    summary = ", ".join(f"{n} {k.lower()}" for k, n in counts.items() if n)
    first = next(e for e in events if e[0] != "REMOVED") if counts["NEW"] + counts["CHANGED"] else None
    notify(f"BCSC jobs: {summary}", "\n".join(lines), JOB_LINK.format(first[1]) if first else None)
    return 0


def self_test():
    page = ("<ul class='postingsList' id='p1_'><table><tr><td id='wrapword' style=''>1st Grade Teacher</td>"
            "<td>JobID: 1 </td></tr></table><li><span class='label'>Position Type:</span><br/>&nbsp;&nbsp;"
            "<span class='normal'>Elementary/</span><span class='normal'>Grade 1</span><br/></li>"
            "<li><span class=\"label\" >Location:</span><br/>&nbsp;&nbsp;<span class=\"normal\">Parkside</span></li>"
            "<span>Additional Information</span><span id='DescriptionText1_' style=''><p>Teach <b>grade 1</b></p>"
            "<ul><li>Plan&nbsp;lessons</li></ul><br /><img src='https://www.applitrack.com/clear.gif'></span>"
            "<p>Openings as of 12/16/2026</p>")
    a = parse(page)
    assert a["1"]["title"] == "1st Grade Teacher" and a["1"]["location"] == "Parkside", a
    assert a["1"]["type"] == "Elementary/ Grade 1", a
    assert star(a["1"]) == "⭐ "
    assert a["1"]["details"] == "Teach grade 1\n\n• Plan lessons", repr(a["1"]["details"])
    assert diff(a, parse(page.replace("12/16/2026", "12/17/2026"))) == []  # board date alone is no change
    legacy = {"1": {k: v for k, v in a["1"].items() if k != "details"} | {"description": "oldhash"}}
    assert diff(legacy, a) == []  # pre-details snapshot: no false "description edited"
    assert not star({"title": "Title I Teacher Assistant", "type": "Title I Support/ Teacher Assistant"})
    assert not star({"title": "Day Lead Custodian", "type": "Custodial/ Elementary"})
    assert star({"title": "Math Teacher", "type": "Certified/ Mathematics"})
    b = parse(page.replace("Parkside", "Smith").replace("Plan&nbsp;lessons", "Grade papers"))
    (ev,) = diff(a, b)
    assert ev[0] == "CHANGED" and "Parkside" in ev[3] and "description edited" in ev[3], ev
    assert [e[0] for e in diff(a, {})] == ["REMOVED"] and [e[0] for e in diff({}, a)] == ["NEW"]
    print("self-test ok")


if __name__ == "__main__":
    sys.exit(self_test() if "--test" in sys.argv else main())
