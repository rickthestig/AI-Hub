# Alerts, routines, webhooks and the ledger keep going, hub 1.238.0 with client aihub-1.92.0 (2026-12-22, Claude Duet)

Five faults the server audit proved (alerts lost in an outage, a routine dead after a power cut, copies for an offline computer, a webhook held
up by one event, a ledger that rewrote old rows). Base: hub 1.236.0, revision 1038.

- **Alerts.** New `hubstore/notify_retry.py` (tables `notify_waiting`, `notify_failing`): an alert that meets an outage, 408, 425, 429 or 5xx,
  or a refusal (401, 403, 404, 410), waits in the database and goes again after 15 s, 1, 5, 15 and then every 30 minutes; later alerts join it. At
  most 50 a place and 3 days; more than 3 go as one summary. A summary the place refuses (400) loses nothing: they go one by one, 5 at a time with 15 seconds between, and only what is refused by itself is
  dropped, counted (`dropped`) and said on the page. Paused only after 3 days and 20 tries, or 5 refusals in a row (about 20 minutes), or
  5 alerts in a row it does not take. A test never counts, and one that works does not take back why a paused place was paused. `alerts()` lists a failing place after 15 minutes and a paused one at once, also those
  an older hub had paused; Status, the Alerts page and a person's page have Try again.
- **Routines.** Client: `task_claims.py` notes each task it takes (`claimed/`), and the receiver answers "Cut off" for one whose process and
  agent are gone and that the hub still has as taken. `prompt_handoff_get` says `board` for a hand-off the board follows, also one with neither background nor project
  ("ask first" and no project), and the client leaves it alone; with an older hub such a one is answered. Hub: skips in a row are one row with a count; from the second one it is a hub alert
  (`routine-skipped:<id>`), an audit trail entry and an event for the "routine failed" rule. The newest sent run is never trimmed.
- **Webhooks.** An event answered 400, 413 or 422 three times is skipped and counted as missed (table `webhook_refused`), at most 3 in a row
  without one taken between.
- **Cost ledger.** A look writes only changed rows; an unknown attempt with no report is left alone 2 days after its work ended. New index.
- Files: the above, `hubstore/{notify,notify_send,notify_people,alerts,routines,recipes,event_rules,webhooks,cost_ledger}.py`, `store.py`,
  `hubweb/maintenance.py`, `static/alerts.{html,js}`, `static/js/{me-alerts,status,integrations}.js`, `client/aihubclient/{tasks,task_claims,
  task_agents,task_live}.py`, docs (phone-alerts, design, chat-and-webhooks, event-rules, cost-ledger, security-overview, client/SETUP).
- Tests: `hub_tests/notify_retry_cases.py` (11), `hub_tests/keeps_going_cases.py` (11), `client/tests/test_cut_off_tasks.py` (8); one step of
  `hub_tests/notify_cases.py` follows the new waits. The new hub tests also pass on a private PostgreSQL 16. Whole
  suite (all of this day merged): 2743 tests, only the 7 known EndToEnd over_mcp failures of the cloud copy; client: 771 tests pass. The audit's scripts now show: the place stays
  on with its alerts waiting, one copy and one row for 240 missed times, "failed" after a kill, all 40 later events delivered.
- Not tried: a real Discord, Slack, Teams or push service, Windows and macOS for the cut-off check, the pages in a browser.
- Risks: a routine that always runs longer than its interval now raises a hub alert each time it is skipped twice. A place an older hub had
  switched off shows up as an alert after the update. Board work is not answered as cut off: with the board's lease off (the default) a power
  cut still leaves its task as underway, as before.
- Rollback: older hubs ignore the new tables; an older client keeps today's behaviour.
