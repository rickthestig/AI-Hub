# Weekly digest of agent work

Hub 1.114.0. Once a week the hub sums up what every agent did across your projects, what looks stuck and what needs you, and sends a short summary to your alerts. The whole digest is on the **Status** page, in the **Weekly digest** panel under the figures.

## What it covers

The digest covers the seven days before its time. It reads, and never changes:

| Part | Where it comes from |
|---|---|
| Saves | every revision saved in the week, per project (with the revision range) and per agent or key that saved it |
| Board | tasks added, done, cancelled and failed in the week, who did the work (the board's own names for agents), items done, and why each failed task failed |
| Agents | the finished reports agents sent when they stopped (Status, Agents now), per agent and computer |
| Hand-offs | quick tasks and project hand-offs sent in the week, by state; approvals decided in the week |
| Looks stuck | board tasks in Underway or Review that have not moved for 48 hours (paused tasks are left out), quick tasks and hand-offs still open after 24 hours, clashes waiting to be settled |
| Needs you | board tasks in Needs you with the reason, approvals waiting for your yes, agents asking a question now, and how many tasks for people are due within seven days or late (a number only, 1.262.0) |

"Looks stuck" and "Needs you" are read at the moment the digest is made, not over the week. Text an agent wrote goes through the hub's secret filter and is cut short.

## Turning it on

It is off until you turn it on. On the Status page, open **Weekly digest**, press **Settings**, tick **Send the digest every week**, choose the day, time and time zone (your browser's zone is filled in), and press **Save**. Turning it on or changing the time starts from the next time, never a past one. If the hub was down at the time, that week's digest is sent once when it is back.

- **Also send a quiet week:** by default a week with nothing in it is kept but not sent.
- **Send now** makes the digest of the last seven days at once, keeps it and sends its summary.
- **Past digests** lists the digests made so far; **Open** shows that week in full as it was.

## Where the summary goes

The alert's event is **Weekly digest** (`weekly`). Every alert destination you had before 1.114.0 was given it once, so phones, desktop apps, Slack, Teams and Discord that are on get it; untick it on a destination in Settings, Alerts to stop it there. A tapped phone alert opens the Status page. The alert carries counts only, never a task's title or an agent's words, for example:

> Dec 8 to Dec 14: 42 saves in 5 projects by 4 agents; board: 9 done, 1 failed, 12 added; 6 hand-offs sent. 2 things need you, 1 looks stuck. Status, Weekly digest has the rest.

Webhooks that pick the **weekly** category get `digest.weekly` with the same counts (no project, no titles).

## Who sees it

Only the hub's owner: it reads every project. Admin roles do not get it. On a hub for more than one person, people do not get a digest of their own yet.

## Calls

Portal operations (owner only): `weekly_digest_settings`, `weekly_digest_settings_set`, `weekly_digest_preview` (the last seven days, not kept or sent), `weekly_digest_now`, `weekly_digest_log`, `weekly_digest_get`. The background tick runs with the daily digest and the weekly memory check (hubweb/maintenance.py). Code: hubstore/weekly_digest.py, static/js/weekly-digest.js; tests: hub_tests/weekly_digest_cases.py.
