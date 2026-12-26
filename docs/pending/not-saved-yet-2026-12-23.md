# Not saved yet (item 80): client aihub-1.99.0 and hub 1.277.0

Each project says how many files its folders on the computers hold that the hub does not, since when and at which revision, with **Save it now**.

## Client (goes out with aihub-1.99.0; quiet for an hour at a time with an older hub)

- New: `client/aihubclient/unsaved.py` (the look, the word to the hub, the `save_here` task, `aihub.py unsaved`), `client/tests/test_unsaved.py`.
- `receiver.py`: a round in the loop (2 seconds at most), the task. `receiver_jobs.py`: a `save_here` task runs beside the loop. `aihub.py` (`unsaved_tick`), `cli.py`, `cli_parser.py`: the verb.
- `projects.py` scan: a folder is asked once whether it is a link, not once for each of its files. 5,000 files: 1.1 s before, 0.3 s now. What it finds is the same.

## Hub

- New: `hubstore/unsaved.py` (tables `unsaved_computers`, `unsaved_folders`, `unsaved_asks`, and `unsaved_hours` in `meta`), `hubweb/unsaved_ops.py`, `static/js/unsaved.js`, `hub_tests/unsaved_cases.py`,
  `portal_tests/unsaved_test.js`, `portal_tests/unsaved_live.js`, `docs/not-saved-yet.md`.
- `prompt_handoffs.py` (the line in a prompt), `handoffs.py` (the line before a handoff's note, in the answer of a claim only), a source of `brief_me`.
- `tasks.py`, `alert_faults.py`: the kind `save_here`, no alarm for one that did not work: the page says it.
- One line each: `store.py`, `access.py`, `admins.py`, `guardrails.py`, `audit_web.py`, `operations.py`, `sso_ops.py`, `server.py` (COMPUTER_ONLY), `key_moves.py`, `project_copy.py`, `revisions.py`, `tokens.py`,
  `data_rules.py` (retention list, tidy, both exports), `connections.js`, `detail.js`, `handoffs.js`, `status.js`, `audit.js`, `settings-intents.js`, `index.html`, `me.html`, `style.css`.
- At-rest encryption: nothing to add, the tables hold no secret.

## Decided here

- A save from the portal is the save at the end of a turn (`push_merging`): newer work of others is fetched and merged first. A plain push would only have said "Conflict" on a folder that is behind.
- The folder's last name goes to the hub, as with an agent's status. It tells two folders of one project apart.
- The line for an agent leaves out the folder's name, says nothing to a cloud agent, and comes with the first message of a conversation only.
- On a hub for several people `brief_me` does not know whose computer asks, so its source stays empty there; tasks and handoffs know.
- No tool in the project's Tools menu: the fold stands at the top of Overview.

## Checks

`Unsaved*`: 21 tests, one with the real client, server and page. `test_unsaved.py`: 25. `unsaved_test.js`.

## Not tried

- Windows and macOS. A real agent's turn. A network drive. A real browser (the page scripts ran in node).

## Risks

- The receiver's loop can be busy for up to 2 seconds in a round, and for up to 5 more where git is slow. A folder of more than about 10,000 files is never looked at to the end; no project can hold more than 5,000 anyway.
- Files over 256 MB that changed are not read: "not all looked at".
