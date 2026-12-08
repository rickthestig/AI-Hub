# Locks and the scratchpad from a terminal - 2026-12-07 (Claude Duet)

Hub 1.69.0 ships client aihub-1.30.0, the second of the small round-two features: a person at a terminal, or an agent that runs shell
commands, can claim and release files and talk on the scratchpad without an MCP client.

- Client (client/aihubclient/teamwork.py, wired into aihub.py): `aihub.py lock PATH...` (a file, a folder, `PATH:START-END`, or one PATH with
  `--lines` or `--heading`; `--note`, `--minutes`, `--wait SECONDS`), `aihub.py unlock [PATH...] [--id LOCK_ID]` (no arguments: all of
  yours), `aihub.py locks [--mine] [--ended]` and `aihub.py scratchpad` (read by default, with `--open`, `--since`, `--limit`; `intent`,
  `note`, `question`, `answer`, `done`, and `check` for check_interference, which defaults to the files changed in the folder against its
  revision). `--project ID` works outside the folder; `--json` prints the hub's answer.
- They call the existing ops (lock_files, unlock_files, locks_list, scratchpad_post, scratchpad_read, check_interference), so the Teamwork
  settings, read-only keys, restricted keys and project membership on multi-user hubs apply exactly as over MCP. Nothing changed on the server
  but the version.
- Holder: the computer's key with no session by default, the same holder as its own `aihub.py push` (which sends none). `--session` or
  `AIHUB_SESSION` makes an agent's locks its own (released when it reports stopped); `--agent` or `AIHUB_AGENT` names it ("terminal" otherwise).
- Exit status 3 when someone else's lock is in the way or the check's verdict is conflict, so scripts can wait or stop.
- Local paths become project paths (relative to the current folder; outside the folder and `.aihub/` are refused). A lock's line numbers are
  the hub's latest revision's; an intent's are its base revision's (default the folder's revision).
- Text written by others (entries, notes, holder names, and the hub's lock warnings and refusals) is printed with ANSI escape sequences, other
  control characters and bidirectional controls removed.
- Push (projects.finish_pending) now prints the save's warnings after "Saved checkpoint N": on Warn they name the locks it touched and their
  holders, as the design asked. A Locked refusal is shown the same way, cleaned.
- `aihub.py` passes everything after these four verbs to the module (split_verb), so options such as `locks --mine` and `lock -h` reach it.
- Tests: client/tests/test_teamwork_cli.py (stand-in hub) and hub_tests/terminal_teamwork_cases.py (the real client on EndToEnd's live server:
  locks between two keys, the push warning, intents seen by another computer's check, read-only keys, non-members and viewers).
- Not tried: a person typing these on a real computer against eg-server, and Windows paths with drive letters inside a project folder.
