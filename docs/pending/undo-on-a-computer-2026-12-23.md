# Undo on a computer (item 71): client aihub-1.98.0 and hub 1.266.0

Before an agent works in a hub folder, the computer keeps a copy of that moment, for itself. `aihub.py undo` and the portal bring it back.

## Client (goes out with aihub-1.98.0; works with every older hub)

- New: `client/aihubclient/undo.py` (keeping: SQLite list of file versions, contents by SHA-256, budget, second half in a process of its own, limits), `client/aihubclient/undo_back.py`
  (bringing back, `aihub.py undo`, `undo_report`, the `undo` task), `client/tests/test_undo.py`.
- Called from: `agents.py` (claude-prompt, claude-tool, opencode-status with a prompt, codex after its turn), `sync_rules.py` apply (pull, sync, settling a clash, `push --after-restore`),
  `receiver.py` (before an action; the task; the report at check-in), `switch_handoffs.py`, `answers_go_on.py`. `receiver_jobs.py`: an `undo` task runs beside the loop.
- `sync_rules.py` own_store and `projects.py` scan: the copies are left out of a save also when somebody enrolled the folder above them (a home folder).
- `aihub.py`: `undo_keep`, `report_undo`; `cli.py`, `cli_parser.py`: the verb `undo`.

## Hub

- New: `hubstore/local_undo.py` (tables `local_undo`, `local_undo_folders`, `local_undo_asks`), `hubweb/local_undo_ops.py`, `static/js/local-undo.js`, `hub_tests/local_undo_cases.py`,
  `portal_tests/local_undo_test.js`, `portal_tests/local_undo_live.js`, `docs/undo-on-a-computer.md`.
- `tasks.py`: the kind `undo` for a restricted key, no failure entry for one; `alerts.py` does not count it. `tokens.py`: revoking or unbinding a key takes its rows along.
- One line each: `store.py`, `access.py`, `admins.py`, `guardrails.py`, `audit_web.py`, `operations.py`, `sso_ops.py`, `server.py` (COMPUTER_ONLY), `key_moves.py`, `project_copy.py`, `revisions.py`,
  `data_rules.py` (retention list, tidy, both exports), `connections.js`, `project-tools.js`, `status.js`, `audit.js`, `index.html`, `me.html`, `style.css`.
- At-rest encryption: nothing to add, the tables hold no secret (`atrest.py` FIELDS are secrets).

## Decided here

- `dist`, `build`, `target`, `bin`, `obj` are left out only beside a build file, since a folder of that name may be somebody's own. `.ssh`, `.aws`, `.gnupg` are left out: keys, not work.
- A moment goes after 7 days also when it is a project's newest: the copies may hold secrets.
- The hub gets no folder name either. Two folders of one project on a computer are "folder 1" and "folder 2".
- An owner may ask any computer, as the brief says (Wake it is narrower: only their own).
- No choice of days and GB in the portal: `agent.json` has them.

## Checks

Whole suite: 3,688 tests, the 7 known failures and no other (2 workers, `AIHUB_TEST_BUDGET=2400` on a busy machine). Client tests: 993, all pass. `LocalUndo*` and `test_undo.py`: 13 and 51.
Tried with 200,000 small files on Linux: the first prompt waited 1.8 s, the rest took 31 s in the background; after that a prompt waited under 0.3 s and the look took 2 s in the background.

## Not tried

- Windows and macOS: only stand-ins (a disk that ignores case, a read-only file). The lock (`msvcrt`), junctions and cloud-only files on Windows have never run.
- A real Claude Code, Codex or OpenCode turn. A network drive as home. A power cut (contents are checked against their hash when they are brought back, and are not flushed to disk one by one).

## Second look

- A file that changed, or was made, before a background copy reached it is listed as not to be had back. Before, an earlier version came back under that moment's name. One that was deleted comes back in its last kept version, and every answer says "in an older version". Every moment that is not complete now says so when it is brought back.
- `--exact` needs a complete moment, and leaves alone what is in a folder nobody could look into then.
- Two keeps at once, or `undo clear` during one: the new moment has all files, not only the changed ones.
- The days, the gigabytes and the daily look for copies no list names also hold while undo is off, the disk is nearly full or no agent works: at check-in, at most once an hour (`undo.tidy`). It waits while somebody keeps or brings back. `undo clear` deletes every copy.
- `undo/.gitignore` keeps an older client (`update --rollback`) from sending the copies of an enrolled home folder.
- Before a pull or sync writes over files, it waits up to half its 15 seconds for a keep at work.
- Free disk: below the larger of 5 GB and 5 percent, and 5 percent counts as 20 GB at most.
- The question, the portal and the guides say that the next save sends the old files to the hub.
- Hub: a project the computer's key may not read is neither written down nor shown.
- Checks: `client/tests/test_undo.py` 65 tests, `hub_tests/local_undo_cases.py` 14.

## Risks

- Up to two seconds before a prompt goes on, in every enrolled folder, on every computer with the new client. `aihub.py undo off` ends it.
- Copies of `.env` files stay up to 7 days on the computer after the file itself is deleted.
- With an older client put back (`update --rollback`), the copies stay in `undo` until somebody deletes that folder. `aihub.py undo clear` first.
