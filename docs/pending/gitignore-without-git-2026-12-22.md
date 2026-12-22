# .gitignore in folders without git, 2026-12-22

Hub 1.235.0, client aihub-1.91.0. Cause: the owner picked this one of the open choices ("start with the Git ignore change", Dec 22). Client only: no
operation, table, setting or stored data on the hub changed. An older client keeps working as before.

## What changed

- New client/aihubclient/gitignore.py reads .gitignore files the way git does (nested files, `!`, `**`, classes, escapes, bytes, case on Windows
  and macOS); it never runs git and never follows links. `sync_rules.no_git_ignore()` uses it only where the folder is not in a git repository.
- A file that this folder already shares (its record, or a conflict that waits) is not touched by a rule: edits and deletions go on. A file only the
  hub has is fetched, so a deploy that needs a built file keeps getting it. An own file with that name is never overwritten.
- `push` names a file the first time it stays here (state.json `kept_here`, up to 500 names). `status` has `left_out_by_gitignore` and
  `on_hub_although_in_gitignore`. `.aihubignore` `!name` sends one; `push --remove-ignored NAME` takes one off the hub (never without a name).

## Checks

- 16,000 random folders and rule files compared with `git check-ignore`: no difference. An independent review ran another 6,297: none.
- client/tests/test_gitignore.py (9 tests), test_folder_sync.py, hub_tests/folder_sync_cases.py. Client suite: 763 OK, 1 skipped.

## Untried, and risks

- A real Windows or macOS folder (case is simulated).
- A project without git whose .gitignore names something a computer needs from the others: a new file there is no longer sent. The push names it.
- A mixed set of computers: one on an older client still sends such files; they are shared from then on, as before.
