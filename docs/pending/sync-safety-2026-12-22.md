# Sync safety: no lost files, no stuck folders (2026-12-22)

From the sync audit of the project folders client (`push`, `pull`, `sync`, the end-of-turn hook). Base: revision 981 (hub 1.226.0, client aihub-1.89.0).
Client and hub change together, but each works with the other's older version.

## What changed

1. An ignored local file that differs from the hub's is never overwritten or deleted: it stays, the hub's version is not brought in, a line names it.
2. A hub put back from a backup is noticed (lower revision, or the same number with other files) before anything is touched. `push --after-restore`
   and `pull --after-restore` go on. state.json keeps the fingerprint of the hub's file list (`hub`); a folder of an older client is compared by its
   file list and the hub's file history.
3. Files changed on both sides wait one by one (`sync --mine`, `--theirs`, `--resolved`); the rest is combined and saved, also by the hook. They show
   on the clash screen through an ordinary save with merge=true that the hub refuses and keeps. No new hub operation.
4. Renames of case only, file to folder and folder to file arrive with pull and sync, also on a disk that ignores case (simulated).
5. One rule for paths (`hubstore/sync_names.py`, `client/aihubclient/sync_rules.py`, compared by a test). pull and sync skip and name what computers
   never hold; push and status list what was left out. A save that adds such a path on the hub gets a warning. Nothing left out before is sent now.
6. A file ignored later stays on the hub and on other computers; `push --remove-ignored` removes it. `data/` and `/secret.txt` work in .aihubignore.
7. A replaced or renamed file keeps its permissions.
8. A lock left by a crash is told from a running sync by its holder's start time (`sync.lock.owner`); git paths are read as UTF-8; a damaged
   state.json or pending.json gives a plain message, and `aihub.py repair` rebuilds the record without touching a file. JSON records are flushed to disk.

## Files

New: client/aihubclient/sync_rules.py, client/aihubclient/sync_conflicts.py, hubstore/sync_names.py, hub_tests/folder_sync_cases.py,
client/tests/test_folder_sync.py, client/tests/folder_hub.py. Changed: client/aihubclient/projects.py, cli.py, cli_parser.py, __init__.py,
receiver_handoffs.py (the lock check), client/aihub.py (save flushes, Lock, two lines of FORWARDED), store.py (one module name), test_hub.py (one line),
hub_tests/sync_cases.py, client/tests/test_client_reshape.py, test_selective_push.py, test_p1_p2_client.py, client/SETUP.md, docs/clashes.md,
docs/full-backups.md, docs/start-from-backup.md. No migration, no new table, no new operation, no setting.

## Checks

- The audit's reproductions against a real hub process (case and folder renames, ignored files, odd names, refused hub paths, damaged records, reused lock
  number, permissions, code page, restored hub): each fault is gone.
- `python3 -m unittest test_hub.FolderSyncTests`: 22 tests, OK. Client: 689 tests, OK (1 skipped); test_modelswitch: 41, OK.
- Whole suite: 2451 tests, 7 failures, all the known EndToEnd over_mcp ones of this machine's MCP library, 1 skipped.
- Random work on three folders and one hub in memory, with and without a disk that ignores case, and with restores: about 1,500 runs of 40 steps during the work, no
  line lost, no save stopped by anything but a file that waits, and every run settled to the same files everywhere. 18 of them are in the client tests.

## Untried

A real Windows or macOS computer (case, lock start time, code page: simulated or read from the documentation), a real restored hub outside the test
server, and the clash screen in a browser with a clash that came from a folder.

## Risks

- `sync` now changes the folder (the files that do combine) where it used to stop with nothing changed when one file conflicted. It still ends with an error.
- An older client put back on a folder with waiting files (`update --rollback`) does not know them: its next push sends this folder's version of them.
  The hub's version stays in the history.
- With a folder older than this client and more than 50 differing files at its own revision, the folder is taken for one whose hub was restored.
- `push` asks the hub for the project's file list each time (instead of the size rule alone): a larger answer, the same number of requests.
