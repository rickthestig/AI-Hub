# Fixes from the review of the unreleased client (2026-12-22)

Base: tag m4 (hub 1.230.0 with client aihub-1.90.0, neither saved yet). Client only; the hub is unchanged.

## What changed

1. A restored hub, for a folder an older client left (no fingerprint in state.json): stopped only when the hub's revision is lower than the folder's,
   or when a file of the folder's record is not in the hub's revision of that number and the hub's complete file history never had that path. A
   differing file alone proves nothing: the hub merges saves onto its own start page and notes revisions. On the second kind of evidence `pull` goes on
   when nothing was edited here (home device deploys). Files recorded otherwise than on the hub are copied to `.aihub/kept` before pull or sync takes the
   hub's version, so a restore that is missed loses nothing. With a fingerprint nothing changed: any difference stops it.
2. The hub answers a used event id with the earlier revision. When that revision does not hold all of the save, it is sent again under a new id.
   The fingerprint then recorded is that of the hub's real list.
3. A file or folder that cannot be read no longer stops status, push, sync or pull. It stays, is named, and is never taken for deleted; what it was
   based on, and a choice it waits for, are remembered until it can be read. An unreadable `.aihubignore` does stop them, on purpose.
4. A long job cannot run twice: its process leaves `jobs/<id>.done` before it clears up, the receiver and a second process respect it, and the receiver
   no longer writes the job's file (starts are counted in `jobs/<id>.starts`). Marks go after an hour.
5. The backup before a switch, `modelswitch.py send`, unattended runs and switching back treat a save with files waiting for a choice as saved, and name them.
6. `save_problems.keep_unread` is gone (only a test used it).
7. Checks before going live, scheduled tests, repairs and board task checkouts skip paths computers never hold (`dist/x`) and name them.

From the second review (branch fix/client2):

8. One stale answer no longer looks like a restored hub: before check_restored stops anything it asks once more after 2 seconds (`ASK_AGAIN`), and the
   newer answer is what pull, sync and push then work with. Only a second answer that also says "restored" stops them.
9. `update --rollback` and `update --pin VERSION` restart the receiver as `update` does, after the pin is saved. A receiver that is not the systemd service
   keeps the newer code; when the program on disk answers `task job` with "unknown" (exit status 2), the receiver does the job itself, inside its loop. It
   loads its modules at the start, so it never mixes two versions.
10. A pull or sync cut off while writing no longer blocks later ones: `.aihub/writing.json` holds the folder's revision and, per path, the hashes it is about
   to have (null: deleted), written before the first file is touched and removed once state.json is saved. A file that holds a planned hash counts as synchronized;
   any other content is a local edit. Files that sync merged are left out, because they hold this folder's own work. Older clients ignore the file.
11. Windows: the read-only bit is cleared before a file is replaced or deleted and before staging is removed, and the file in place is read-only again
   afterwards. Leftovers in staging are tolerated. A failure says "Cannot write FILE (reason)", leaves that file as it was, and the next pull goes on.
12. Going back to a client before aihub-1.90.0 prints one warning line with the known project folders that have files waiting for a choice or
   ignored files the hub also holds.

## Files

client/aihubclient/: sync_rules.py, projects.py, sync_conflicts.py, receiver_jobs.py, receiver.py, save_problems.py, switch_back.py, switch_handoffs.py,
switch_return.py, maint_tests.py, development.py, teamwork.py. client/modelswitch.py (one name), client/SETUP.md. Tests:
client/tests/test_restore_and_unreadable.py (new), hub_tests/folder_sync_cases.py, client/tests/folder_hub.py, test_maint_tests.py, test_teamwork_cli.py,
test_receiver_reliability.py.
Second review: client/aihub.py, aihubclient/sync_rules.py, projects.py, sync_conflicts.py, receiver.py, receiver_jobs.py, SETUP.md; tests/test_client_second_review.py
(new), tests/folder_hub.py, tests/test_keep_changes.py, hub_tests/folder_sync_cases.py.

## Checks

Client suite: 740 tests pass (1 skipped). hub_tests folder_sync_cases (25) and receiver_cases (8) against a real hub: pass. Whole suite: 2525 tests, only the
7 known failures. The new tests fail on m4. The reviewer's scenarios (merged save and deploy, used event id, unreadable files as an ordinary user, job
race, backup) all behave. Its random test of two computers going from the older client to this one: 24 seeds of 60 steps, nothing lost, no false alarm.

Second review: client suite 753 tests pass (1 skipped); folder_sync_cases (25) and receiver_cases (8) pass; whole suite 2544 tests, only the 7 known failures. All but one
of the 13 new tests failed before the fixes. The reviewer's scripts: deploys 4 and 5 after a pin back run within seconds (before: never), 0 of 26 kill points
stuck (before: 9 of 23), read-only files replaced under simulated Windows rules, 20 seconds of saves against three deploying computers with no false alarm.

## Untried, risks

Windows and macOS were not tried: a file another program holds open on Windows counts as unreadable, so a deploy there goes on without it and says so.
A folder without a fingerprint whose hub was restored and then saved past the folder's revision, with only edited files lost, is not stopped; the copies
in `.aihub/kept` are what is left of that work.
Windows itself was not tried for 9 and 11 either (simulated on Linux). A folder an older client left half way has no `writing.json`: it needs a `sync`, with a choice
for files whose text does not merge.
A job the receiver does itself after a rollback holds up its loop until it is done, as in clients before aihub-1.90.0.
A real restore is reported about 2 seconds later than before.
