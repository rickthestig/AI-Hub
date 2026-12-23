# A deploy stops at its own revision, 2026-12-22

Hub 1.246.0, client aihub-1.94.0 (needed on the home computer; the hub's side is unchanged).

## Cause

The receiver takes up to five tasks in one go and works through them one after the other. A sync task named its revision, but the client pulled the
hub's newest one. On 2026-12-22 revisions 1092 and 1093, parts 1 and 2 of 8 and held by the hub, went live with the task for 1091. In the same way a
revision that waited for checks or for the owner's yes could go live with the task before it.

## What changed

- `projects.pull` takes `revision`, and `sync_rules.no_further` gets the hub's answer for it when the hub is further on: that revision's files, its
  checkpoint, and state.json's revision, file list and fingerprint. Only the receiver's sync task passes it.
- Never below what the folder already has. A failed deploy that is still owed runs again on the folder's own revision, not on a newer one.
- As before: a pull or sync by hand, a task without a revision, a hub put back from a backup (its newest, or the stop that names the choice), a folder
  already ahead ("Already at revision"), local edits, and a pull that was cut off.
- A revision whose files the hub no longer keeps fails with the hub's own words and changes nothing. A later save has a task of its own.

## The hub

Nothing there counted on a sync going further. A save while a task runs always queues one of its own (`tasks._queue` only folds into a waiting or
held one). The deploy heads take the revision the client reports, so the deploy state of the later save is now its own.

## Checks

- `client/tests/test_sync_task_revision.py` (8). In `hub_tests/folder_sync_cases.py`, through a real hub over HTTP: two parts held while a claimed task
  waits, a save made during the next deploy, and a save that waits for a yes. They fail on the code before.
- `PreviewOpenLimitsTests` (hub 1.246.0) no longer replaces unittest's own `id`, which broke the parallel runner, and takes 10 seconds instead of 45: the
  relay's look every 2 seconds is a constant (`preview_relay.LOOK`, unchanged) that the class shortens, and it waits for what happens instead of for time to pass.

## Not changed, and risks

- The setup of a Docker stack (`deploy_setup`) starts nothing, but still pulls the newest revision. A sync task that follows in the same batch then deploys
  what the setup pulled.
- Two saves close together can mean two deploys where the first used to take both.
- An older client keeps pulling the newest until it is updated.
