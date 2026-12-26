# Computers that update by themselves, 2026-12-23

Hub 1.265.0 with client aihub-1.98.0. Guide: docs/updates-by-themselves.md. Off as installed; nothing changes until somebody switches it on.

## What changed

- hubstore/client_rounds.py (new): the switch, the round, who goes first, when it stops. `cr_tick` runs in every maintenance round and at each check-in (worker_deploy.worker_after_checkin).
- hubweb/update_ops.py, static/js/client-updates.js (new): `client_updates`, `client_updates_set`, `client_updates_again`, `client_updates_leave`, and `me_...` for a person's own computers.
- One standing alert, `client-update` (alerts.py, Try again on Status); for a person's own computers an alert to that person (event `updates`, new for people).
- worker_deploy.py: with the switch on its computers are in the round; a version that went back on a worker is not asked again every hour, also with the switch off.
- Client: aihubclient/update_watch.py (new), a guard at the top of aihub.py, receiver.py (`start_anew`, a keeper where no service starts the receiver again), `update(trial=, newer=)`.
- New tables: `client_follow`, `client_rounds`, `client_round_keys`: go with the key and the person, move with a replaced key, 90 days for versions gone, in a person's export, name no project
  (so nothing for a copy), no secret (so nothing for encryption at rest). An older hub ignores them; tasks it left waiting are ordinary update tasks.

## Checks

- hub_tests/client_rounds_cases.py: whole rounds with made-up computers, stops, retry and leave, two looks at once, a release in the middle, a hub put back, workers, people, rights.
- client/tests/test_update_watch.py: a real copy of the client updates itself from a small hub on 127.0.0.1, works, and goes back when it raises at import, cannot load its receiver, or
  starts and cannot reach the hub.
- portal_tests/client_updates_test.js.

## Second look

- An update is whole or not at all (`install_whole`): the files are written beside their places first, `.client-trial/state.json` names old and new with their SHA-256 before the first
  is replaced, `aihub.py` comes last, a failure puts the old ones back in the same call, and the guard does it at the next start of any command after a kill or a power cut. The same for
  `update` and `--rollback` by hand. One update at a time (a lock file in `.client-trial/`). On a disk with no room at all the saved files themselves take the place.
- A trial counts only for the version that is there, and only starts that say something: not a second start, a clean stop, a hub that is away or one that refused this key for a
  pause. While on trial the receiver does not end with code 0 by itself, and the keeper starts it again whatever it ended with, but for a stop signal. One that got through to the hub
  each time has ten starts, not three. `agent --once` is judged too. No trial for a client before 1.98.0.
- The round: goes on when a silent computer is back and good, is done when nobody has an older client any more, does not take a pause for silence, does not take back a person's press.
  Its failed task is not told a second time as a failed device task. `lease_until` gets a whole number: on PostgreSQL every look at the round failed.
- `"auto_update_kit": false` holds for what the hub asks by itself. People's destinations made before get the event `updates` once (meta `notify_person_updates`).
- `.client-trial/` is left out by .aihubignore and .gitignore.
- client/tests/test_update_whole.py: the program is ended at every step an update, a way back and a repair take on the disk, and the disk is full from each step on (all steps with `AIHUB_EVERY_STEP=1`, else each fourth). By hand on a real
  full tmpfs too. `ClientRoundSecondLookTests` in client_rounds_cases.py; client_rounds_cases and true_alerts_cases also on PostgreSQL 16.

## Not tried

- A real Windows computer, macOS, and a real systemd service (its restart is the one that was used before). A real browser.

## Risks

- A fault in the guard itself would leave a computer on a client that does not start. A power cut that loses files which the disk had said were written is not covered. The hub then stops after 30 minutes, before a second computer is asked.
- The computer that this hub is deployed from is known by being a home of a project that holds hubstore/db.py. A hub installed another way has no such mark: pick who goes first.
