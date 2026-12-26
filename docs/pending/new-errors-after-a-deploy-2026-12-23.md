# New errors after a deploy (item 81): client aihub-1.99.0 and hub 1.278.0

A project that a computer deploys into Docker says which errors its log has since a revision and did not have before; a press puts one on the board. Off until an owner turns it on for the project.

## Client (goes out with aihub-1.99.0; quiet for an hour at a time with an older hub)

- New: `client/aihubclient/app_errors.py` (when, reading `docker logs`, finding errors, cleaning, keys, telling the hub), `client/tests/test_app_errors.py`.
- `receiver.py` (asks every ten minutes, in the loop only), `receiver_jobs.py` (a look is a job beside the loop), `aihub.py` (`app_errors_tick`).
- `docker_deploy.py`: one look before a deploy takes the old containers away, not for app previews. It can add up to about 20 seconds to a deploy, for a project where it is on.

## Hub

- New: `hubstore/app_errors.py` (tables `app_error_watch`, `app_error_looks`, `app_errors`), `hubweb/app_error_ops.py`, `static/js/app-errors.js`, `hub_tests/app_errors_cases.py`, `portal_tests/app_errors_test.js`,
  `docs/new-errors-after-a-deploy.md`.
- `release_guard.py`: what the safeguards say of a revision names its new errors, and `release_status` has the number.
- One line each: `store.py`, `access.py`, `admins.py`, `guardrails.py`, `audit_web.py`, `operations.py`, `server.py` (COMPUTER_ONLY), `key_moves.py`, `project_copy.py`, `revisions.py`, `tokens.py`,
  `data_rules.py` (retention list, tidy, export), `project-tools.js` (New errors under Test and check), `detail.js`, `handoffs.js`, `board.js`, `audit.js`, `settings-intents.js`, `index.html`, `style.css`.
- At-rest encryption: nothing to add. The messages are cleaned on the computer and once more here.

## Decided here

- Owners only, no page for members and no tool for agents: a log may say what only an owner should read.
- One alert for a revision and computer, also when more errors come later. None after the release safeguards spoke.
- A task is a person's press. Nothing puts one on the board by itself.
- Fixed means: a later revision has run for a day without it. An app that nobody used that day looks fixed too; it's back when it comes again.
- The errors of a computer go when its key is revoked.

## Checks

`AppErrors*`: 21 tests, one with the real client, a real server and a stand-in `docker`. `test_app_errors.py`: 28. `app_errors_test.js`.

## Not tried

- A real Docker and its logging drivers, a real app's log, Windows and macOS, a real browser, PostgreSQL.

## Risks

- A plain log without levels in a known form is read as well as its words allow: an error may be missed, or a line be taken for one. **Ignore** is there for the second.
- Cleaning is by pattern. A secret in a form nobody knows, or a person's name in a message, can come through to the hub's owners.
- An error that first comes in the first hour after turning it on counts as usual.
