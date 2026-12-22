# The live demonstration, hub 1.172.0 with client aihub-1.87.0 - 2026-12-21 (Claude Duet)

What changed: RUN-LIVE from the next delivery sequence. hubstore/run_live.py (table rl_runs): run_live_start/get/list/cleanup (admin) and
rl_sweep in the board's background look. It builds a disposable project with a regression and a key of its own, approves a scheduled test of
the built-in check aihub-drill with repairs on (MAINT-TEST and MAINT-FIX), Run now, then records each step once: caught, reproduced, the
hub's own fix proposed through propose_change naming the repair, verified on the host, the verify task handed out again (a dropped reply)
with its second answer ignored, then counts (one controller from ha.status, one proposal, one waiting decision, one verification result, no
deploy tasks) and waits for the owner in Approvals. A hub restart is noticed by a new process id; a receiver restart by a check-in gap over
three minutes while the hub kept looking. Client: maint_tests runs aihub-drill (python3 -m unittest -q) only with agent.json allow_drills
true, an image and no network. Portal: Board, Work Log, Live demonstration.

How it was checked: hub_tests/run_live_cases.py (6: the whole run to one verified decision and approval landing the fix, start refused for an
offline computer, bad image or second run, a host without the drill stops it with the steps, restarts noted and nothing done twice, a stuck
step fails it, ops registered); client tests DrillTests (allowed only with allow_drills true, image and no network); both full suites.

Open: not run on eg-server or any real computer, no real restart tried, not opened in a real browser. Risks: a computer that stays offline
after the dropped reply passes that step with a note (45 minutes); the receiver-restart count is a heuristic.

Next action: on eg-server, aihub.py update, add "allow_drills": true, restart the receiver, then Work Log, Live demonstration, Start; restart
the receiver and the hub once during it; approve the change in Approvals; Clean up.
