# What is wrong, with a fix button, 2026-12-22

Hub 1.248.0. No client change, no new setting. Guide: docs/hub-health.md.

## What changed

- hubstore/hub_health.py (new): one look at everything. HEALTH_WORDS gives each alert of alerts() plain words, what it means and a fix or steps; HH_CHECKS
  adds clients, webhooks, Git links, trackers, other hubs, sealed secrets, failed saves, keys that run out, waiting work, backups off, small or on one disk,
  the pace of the disk, failed hub updates. HH_FIXES are the only things a button can run. A fix settles only after a new look (_hh_settle).
- hubweb/health_ops.py (new): hub_health, hub_health_fix, hub_health_leave, me_health; two more checks (first-run setup, portal sign-in), which were warnings
  of hub_status. behind() and audited() tell server.py whose fresh sign-in and name count.
- server.py: the two fresh sign-in checks and the audit entries use that name; for every other call nothing changes.
- hubstore/computers.py: update_request(device=) asks one computer or key, same rules.
- hubweb/maintenance.py: the round is a function of its own (_maintenance_round) under a lock, so one job of it can run again from Status; health_tick is its
  last job.
- static/js/hub-health.js, static/js/me-health.js (new), status.js (the banners give way), route.js (#status/wrong, #status/tasks), glance.js, ui/checks.js,
  nav-simple.js (the number on More), index.html, me.html, style.css.
- Tables, new only: hh_quiet, hh_asked, hh_seen, hh_sizes. An older hub ignores them.

## Different from the plan

- A fourth table, hh_seen (id, since, project): the plan had since-when come from the facts, but a webhook or tracker does not keep when it began to fail,
  and "for over an hour" needs it.
- hub_health has no operation behind "run a stopped job": there is no such button elsewhere, so it is audited as hub_health_fix.
- The tracker's fix is Check (tracker_link_check), not Look now: only that one clears a link the tracker refused.

## Lines that were left, and fixes that were cut off

- A left line that stands for several things (failed tasks, held deploys, detections, dependency issues, impact, plain connections, waiting work) keeps how
  many there were (hh_quiet.many) and is back when there are more. The number sinks with what is settled, every five minutes.
- A fix that was running, or a test or copy that the hub does itself, says "The hub stopped before it was done" once the hub has started again since (or
  after 10 minutes), and can be pressed again.
- Rows of projects that an older hub deleted meanwhile go at the next tick.

## Noticed by people

- The yellow banners on Status are gone; the list says the same with more. A hub with backups on its own disk, or without portal sign-in, sees an amber line.
- The number beside Status counts what can lose work.

## Checks

- hub_tests/hub_health_cases.py: 44 tests, on SQLite and (all but the page's) on PostgreSQL 16. portal_tests/hub_health_test.js runs the page against a real
  local hub.

## Untried, and risks

- No browser has shown it. The layout check looks at Status at 2560, 1400, 900 and 390 px on the deploy gate.
- An older client is said a week after the first tick of this version, so nobody sees that line in the first week.
- The disk line needs three days of sizes.
