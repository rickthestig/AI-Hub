# Fixes from the review of other agents' Dec 4 changes - 2026-12-07 (Claude Duet)

Hub 1.60.1, client aihub-1.26.1. Three bugs found when the revisions other agents saved from Dec 4 (314 to 322) were reviewed.

- **Big uploads held the write lock**: `blob_finish` (hubstore/parts.py) copied every part of a file into `big_parts` in one
  `BEGIN IMMEDIATE` transaction, so a file of many gigabytes held the database's write lock for the whole copy (other writers gave up after
  30 s) and grew the WAL by its whole size. Now the hash is checked in a read snapshot, the finish is claimed in the new table
  `big_finishing` (with an incomplete `big_blobs` row, so `gc_blobs` still collects an abandoned one), and parts move one per short
  transaction with a heartbeat. A part sent again, or another call taking over, stops it with "retry blob_finish"; the retry carries on from
  the parts already moved. Another device's finish of the same file waits until the first has been idle 15 minutes (`FINISH_STALE`).
  Large deletes of parts go in chunks. `PRAGMA journal_size_limit` (64 MiB) lets the WAL file shrink again after a checkpoint.
- **Deleting a project wiped legal-hold copies and usage totals**: `_PROJECT_MAYBE` (hubstore/revisions.py) included `usage_tokens` and
  `hold_copies`. A plain project delete now keeps both; `project_data_delete` and `person_data_delete` (hubstore/data_rules.py) keep the
  copies another open hold still covers (a person's hold, or a project's).
- **Windows hand-offs were cut and could run text**: client aihub-1.26.0 started an npm shim (`claude.cmd`, `codex.cmd`) with the whole
  hand-off as an argument. cmd.exe re-reads a .cmd program's command line, so the prompt stopped at its first newline and `&`, `|`, `%` or
  quotes in it could start other commands. Client aihub-1.26.1 (client/aihubclient/switch_launch.py) gives such a program only arguments
  cmd.exe cannot misread: one line pointing at the hand-off file, or no prompt (the clipboard and the file) when even that line is unsafe; a
  model name or session id it could misread stops the start. The same holds for a desktop launcher that is a .cmd and for Windows Terminal,
  where `;` starts another tab.

Tests: hub_tests/review_fixes_cases.py (10) and client/tests/test_windows_handoff_prompt.py (9). Not tried: a real upload of several
gigabytes, and a real Windows computer. Left as they were (minor, from the same review): Entra's recent-sign-in check for the step-up, and
token backfill counting twice when two clients report the same transcripts.
