# Alerts that are true and open the right place, 2026-12-23

Hub 1.262.0, no client change. Guides: docs/phone-alerts.md, docs/other-computers.md (Always on, or comes and goes), docs/week.md.

## What changed

- hubstore/places.py (new): the address of one thing in the portal. static/js/alert-place.js (new): opens it, or its list with "That is already settled." once. static/js/route.js asks it first.
- hubstore/computer_use.py, hubweb/true_ops.py, static/js/computer-use.js (new): table `computer_use`; `computer_uses`, `computer_use_set` (owners), `me_computer_uses`, `me_computer_use_set`.
- hubstore/alert_faults.py (new): table `alert_faults`; one alert for one fault, and `failed_open`, the one function behind the number of failed device tasks.
- hubstore/people_tasks.py `people_due`, `people_due_count`: for week.py, calendar_feed.py, chat_actions.py, weekly_digest.py.
- notify_send.py: `unless=` (events whose places heard of it already), **Open it** in Slack, Teams and Discord, a page for every event (`NT_ROUTES`), panels of a person's page (`NT_PERSON_ROUTES`).
- New tables: `computer_use` (goes with the last key, moves with a key that is on no computer, in a person's export), `alert_faults` (30 days, goes with the project, moves with a key, in a
  project's export, not copied). No secret in either, so nothing for encryption at rest. An older hub ignores both.

## Where each alert opens

| Function or caller | Place |
| --- | --- |
| alert_handoff | the project, Handoff |
| alert_prompt_handoff | the conversation, or that quick task (#connections/quick/id) |
| alert_asking; alert_ask | the project or Computers; the question itself on the person's own devices |
| alert_deploy_failed, alert_deploy_works | the project |
| alert_hub (alerts_tick) | Status, at that problem (#status/wrong/id) |
| alert_lock_refused, alert_lock_broken | the project |
| alert_removal_asked, alert_deploy_held | that decision (the Allow button as before) |
| alert_secret_found | the project, else Settings, Security |
| alert_planted_found | Settings, Security, Agent security |
| alert_people, alert_person_new; alert_admins; alert_mode | Settings: People; Hub admins; Teamwork |
| alert_key_new, alert_key_network, alert_key_due | the key's Details, or Apps |
| alert_keys_revoked | Computers |
| alert_review_waiting, clashes, proposals, trackers, peer_hubs (changes that wait), git_link (pull request, push offer) | that decision |
| board (needs you, item, done), board_pickup, board_folders, outside (say yes) | that board task |
| readme_refresh | the board task, or the project's README refresh |
| lessons; session_lessons | that lesson; Board, Lessons |
| flow_starts; recipes; send_later | that flow; that routine; that task sent later |
| event_rules; outside; deps; git_link; peer_hubs; impact | the project (an alert of a rule), else the panel of the project: rules, Start from outside, Dependencies, Git link, Share with another hub, Impact map |
| live_checks, release_guard, release_parts | the project |
| again | Status, Keeps coming back |
| usage_alerts; usage_cost | Settings, Usage; Status, Usage and cost |
| weekly_digest; chat_digest; memory_check | Status, Weekly digest; Home; Settings, Skills and memories |
| updates; webhooks; trackers (stopped); admin_api; data_rules; detections; chat account linked | their page in Settings |
| people_tasks | that task, or Your tasks on a person's page |

## Choices

- A decision that was decided meanwhile still opens its review page, which says Approved, Declined or Settled elsewhere. The list and the word are for what the hub does not have any more.
- The bell in the portal keeps only messages this browser tab showed. No alert stands there, so nothing there opens a place.
- A failure whose last line says nothing about what went wrong is always told, also "exit code 1" alone: the client ends every failed command with it, so it tells no two failures apart.
- A failure nobody was told of (alerts off) does not count as said: the next one is an alert, and no "Works again" follows.
- A "Resolved" line now says "laptop is back", and nothing when somebody only said that it comes and goes.
- Every owner sees all tasks for people on the Board, so the seven days and the feed show the same ones. Late ones are not in the feed.
- A kept weekly digest holds numbers of tasks for people, no words, since it outlives them.
- The names `tasks_failed_7d` and `aihub_tasks_failed_7d` stay; they count what still fails now.

## Checks

- hub_tests/true_alerts_cases.py (33 tests: every sender names a place, the table of faults, restart and sleep, two computers, a team over HTTP, days of tasks). portal_tests/alert_place_test.js.
- Changed on purpose: notify_cases, alerts_people_cases, hub_health_cases, weekly_digest_cases, chat_webhooks_cases, calendar_feed_cases, git_link_cases (a stand-in without `open`), look_live_test.js.

## Second look

- "Failed: exit status 1" and "3 failed" are no word to go by: each such failure is told (two different ones were taken for the same).
- Failed work that is over: a scheduled test when that check of its schedule passed later (its task has a new name each run), a client update when any later one worked or the client is
  the hub's by now (not when the Agent Kit failed). A failed plan sign-in is left out: its own page says it.
- The key of a home that ran out still counts as a silent home, and the alert says so.
- A person sets how a computer is used only when every key on it is theirs. Tests: `SecondLookTests` in true_alerts_cases.py.

## Not tried

- A real phone, a real Slack, Teams or Discord message, a real browser (390 px, both looks), a screen reader. PostgreSQL. A hub computer that really sleeps.
- The desktop app opens an address of the portal; for a person's own page (#me-...) it opens the hub's start page as before, until the app is built again.
- Also: on PostgreSQL every leased claim of board work was refused (a time with a fraction in a whole-number column, prompt_handoffs.lease_until, older than this release). The column becomes a DOUBLE PRECISION at the first start; SQLite is unchanged. Proved with hub_tests.board_cases.BoardTests on PostgreSQL 16: 6 errors before, none after.
