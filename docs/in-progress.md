# Work in progress

Baseline 519 · 2026-12-14 · Codex. IDs match [current state](../AI_CONTEXT.md). Record the revision, owner, paths, checks, remaining work and blockers when any item changes. Close by moving the result to [archive](plan-archive.md).

## NET — stalled portal

Observed a failed identity promise cached indefinitely and unbounded Home reads in static/js/base.js and home.js. Added a 15 second deadline for these reads and clear failed identity lookups. No automatic mutation replay. Authenticated deployment RPC worked. A separate unauthenticated Python request received Cloudflare 1010 and Windows curl reported offline certificate revocation checks.

Next verify recovery in a signed-in browser during a dropped request. Capture time, failed URL path, status and Ray ID only. Compare proxy and origin logs. Do not assume the browser, chat stream and command-line errors share a cause.

## KIT — agent visibility

517 delivered bundled skills for detected Codex and OpenCode installations. Isolated Windows installation produced both skills. Claude already gets a workflow skill. Added coordination guidance for Hub work. Automatic receiver client upgrades check the kit on non-Windows systems. Windows uses the portal or CLI. A project-sourced kit may differ from the bundle.

Next confirm plugin source, pin and version for each receiver, run an approved update including the kit and verify discovery after restart. Check Agy instructions separately. A skill does not install an MCP hook.

## RUN — always-on work

Client 1.53 and the Hub support retrying a lost claim response, bounded work attempts, stale controller recovery and matching-revision draft transfer on leased board work. Home shows the last draft timestamp. Missing board deployment receipts fail for operator inspection. See [the recovery drill](../deploy/opencode/README.md#recovery-drill).

The local drill uses a disposable database, a stubbed controller and simulated worker interruption. It checks one accepted proposal and deployment claim and rejects stale work. Next run the live Docker variant on eg-server with a 32-request cap on each of the two OpenCode runs. The host deployment remains simulated. Physical power loss, live account billing, and arbitrary external effects are outside this drill.

## FILES — file explorer and Markdown

Revision 520 base · Claude Duet (session_01QAzhixgeDGe2ZdqghALByJ) · hub 1.103.0. Paths: static/js/file-explorer.js, static/js/markdown.js, hooks in static/js/files.js, detail.js, index.html and style.css, portal_tests/markdown_test.js. Projects page and each Files tab switch between List and Explorer; Home has a File explorer button; Ask to trim files sends a board item that proposes before removing; .md files render safely with a Source button.

Checks: markdown_test.js and a stand-in DOM run in the cloud copy; the suite and layout check on eg-server's deploy. Next: try it in a real browser (wide and narrow), send one real trim request, then move this to the archive. Details: [pending note](pending/file-explorer-1.103.0.md).

## BACKUP — full backups to a computer or server folder

Revision 525 base · Claude Duet (session_01QAzhixFWc1HgqeBPbWDoWR) · hub 1.104.0 with client aihub-1.54.0 · task "Full hub backup to a computer or server space". Paths: hubstore/backup_full.py (label, scheduled test, carried secrets), hubstore/backup_check.py (the full restore test, no database on import), hubstore/backups.py, offsite.py, offsite_pull.py (offsite_held), offsite_targets.py (owner-only computers on multi-user hubs), alerts.py, hubweb/operations.py, portal_login.py, maintenance.py, static/js/offsite.js, deploy/verify_backup.py (--full), client/aihubclient/backups.py (auto, status, check), client/aihub.py, receiver.py, hub_tests/backup_full_cases.py, client/tests/test_backups_auto.py, docs/full-backups.md.

Checks: in the cloud copy, backup_full (8), offsite, restore, verify_backup and atrest cases (56 with them) and client backups tests (12) pass; the full suite there fails only the cloud-only cases it failed before. Suite and layout check on eg-server's deploy. Next: one real computer running `backups auto`, one Test now on the real hub, then move this to the archive. Details: [pending note](pending/full-backups-1.104.0.md).

## WORKER — review fixes for unattended work

Revision 522 base · Claude Duet (session_01QAzhiyj6ZzgsDqWZ8tRxHV) · hub 1.103.1, client aihub-1.53.1. Paths: client/aihubclient/tasks.py, agents.py, development.py, project_worker.py, client/aihub.py, client/SETUP.md, hubstore/revisions.py, hub_tests/board_cases.py, client tests, docs/agent-board.md. Docker probe only after docker-host setup and no console windows on Windows; worker saves through the MCP bridge fenced by the lease; `task save --id` accepted after the reply; an answer that finishes during a renewal is kept.

Checks: client tests and BoardTests in the cloud copy; the suite on eg-server's deploy. Next: update one Windows receiver and one Linux receiver, run one leased board task, then move this to the archive. Details: [pending note](pending/worker-fixes-1.103.1.md).

## LEAD — board reliability pass (Docker projects)

Revision 532 base · Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg) · hub 1.104.2 to 1.104.10 and client aihub-1.54.3 (1.104.5 also fixes a client test for GitHub's runners; 1.104.6 names a worker's time limit; 1.104.7 tells Docker workers and the leader there is no internet; 1.104.8 keeps a worker to its own task; 1.104.9 keeps a failed OpenCode run's output on the computer; 1.104.10 stages finished work when its review fails). Erek asked for a reliability pass on his Jobsite item before the queue goes on. 1.104.2: the leader breaks a Docker project's item down and reviews it on the computer's own Claude or Codex, outside Docker (hubstore/board.py _leader_pick, hubstore/prompt_handoffs.py _claim_environment); the stack leads only when no computer has the leader's agent. Earlier, 1.104.1: Paths: hubstore/board.py (_stack_leader, _leader_pick, _for_project, _answer_json), hub_tests/board_cases.py (BoardAgentCatalogTests). A Docker project's leader may only run on a Docker-ready receiver, and an OpenCode-stack receiver runs only OpenCode, so a claude or codex computer leader found no place and the item waited, said to have no computer listening. A ready stack now breaks it down with OpenCode (medium model); the wait note says the project runs in Docker; a JSON answer after the worker report is found.

Checks: the suite on eg-server's deploy. Next: re-add the Jobsite item (Erek deleted bt_90b20c3a548f) and follow it through task routing, OpenCode runs, saves, review and finish, fixing what stalls, then move this to the archive. Details: [reliability pass](pending/board-reliability-pass-2026-12-14.md), [1.104.1 note](pending/board-docker-leader-1.104.1.md).

## FLOW — Home to deployment

Codex added New task, moved widgets without resetting layouts, connected profile-only requests to the board controller, and held project syncs for approval after work finishes. The receiver CLI can pull Docker build images and advertise availability. Shared sign-in uses a foreground window and keeps the original page open.

Local board tests cover profile selection, completion, stale revision approval and cancellation. Mocked CLI checks cover image failure and settings preservation. Next verify real browser popup behavior, worker readiness and a disposable project with a configured deployment home. Avoid a live deploy just to test the form.
