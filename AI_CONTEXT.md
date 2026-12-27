# AI Workspace Hub | start here

Read this page first, then only the guide of the area you change. The live board owns assignments: check it, the locks, the scratchpad's intents and the latest revision before you start.

| Look here | For |
|---|---|
| [In progress](docs/in-progress.md) | What someone is building now, one section each. Nothing finished stands there. |
| [Open items](docs/open-items.md) | Choices that wait on Erek, what only he can do, what was never tried for real |
| [Known limits](docs/known-limits.md) | Faults and risks to know before changing or running a part |
| [Hub plans](docs/orchestration-roadmap.md) | Proposals that are not built, and which id was built in which version |
| [History](docs/history.md), docs/releases/ | When something came. Read only when you need the past. |

## When you start and when you finish

1. **Start:** post an intent (scratchpad_post) with your paths, and add one section to docs/in-progress.md: who, base revision, paths, what blocks it. A few lines.
2. **Finish:** take that section out. Leave one note, docs/pending/<short-name>.md: `# Title - YYYY-MM-DD (who)`, one or two sentences on what changed, the checks, and `## Still open` with one point each for what is left.
3. **Settle:** delete the lines of docs/open-items.md and docs/known-limits.md you made untrue, take a built proposal out of the plans, and change what is no longer true here.
4. A new version gets a page in docs/releases/ and a line in its feature's guide. Do not tell the same thing in more places.

The hub does the rest by itself (merge setting tidy, [guide](docs/tidy-docs.md)): it folds each finished note into one line of the history, puts what is under Still open on the open items page, and keeps this page's neighbours short. Everything older is in the revision each line names: `read_file` with `revision=`. A comment in the code that names a page of docs/pending, docs/audits, docs/work-items.md or docs/generalization-plan.md means that page as it was at revision 1628.

## Capabilities and limits

| Area | What exists | Where to start |
|---|---|---|
| Home | New project, continue project, customizable widgets, queue, approvals, active runs, request counts, elapsed time, workers, controller and recent projects. Counts measure admissions, not cost. | static/js/home.js |
| Projects | Templates, links, manifest search, file list and explorer (static/js/file-explorer.js), a code editor with a diff before saving ([Editor](docs/file-editor.md)), Markdown previews, trim requests to the board, ZIP, revision diff, restore, retention, archive, protected and multipart saves. Offline retry queues one snapshot. | client/aihubclient/projects.py, hubstore/ |
| Collaboration | Locks, intent, scratchpad, interference checks, conflict resolution, staged proposals and approvals. | [Teamwork](docs/design-teamwork.md), [Clashes](docs/clashes.md) |
| Computers | Enroll, scope keys, inspect capabilities, hand off to a computer or agent, notify or run, update and pin clients. Agent labels are distinct from authentication. | client/SETUP.md, client/aihubclient/receiver.py |
| Board | Recurring tasks, dependencies, breakdown, routing, review, fallback, lease expiry and retries. Leased OpenCode workers can pass a bounded recovery draft, never a live process. | [Board](docs/agent-board.md), hubstore/board.py |
| Execution | docker-host setup, controller profile requests, default and per-project Docker profiles, OpenCode workers, optional medium review, combined checks and bounded repair. Controller runs externally. | [Stack](deploy/opencode/README.md), hubstore/environments.py |
| Knowledge | Skills, subscriptions, memories, freshness, project state, handoff context, Agent Kit and optional search by meaning (a local model). Instructions and app hooks install separately. | [State](docs/design-skills-and-state.md), [Plugins](docs/plugins.md), [Meaning](docs/meaning-search.md) |
| Access | Setup, team sign-in, roles, approvals, device and app keys, audit, local secrets and encryption at rest. No general client-to-client E2EE. | [Security](docs/security-overview.md), [Encryption](docs/encryption.md), [FIPS mode](docs/fips.md) |
| Integrations | MCP, admin API, GitHub/GitLab/Azure DevOps links, tracker sync, README refresh, chat, webhooks and peer projects. Check existing workflows before adding CI. | hubweb/, [Git](docs/git-link.md), .github/workflows/ |
| Operations | Optional board completion approval for home syncs, deploy queue, logs, checks, dependencies, usage and alerts, widgets, backups, restore, SQLite or PostgreSQL standby. | [Checks](docs/live-checks.md), [Restore](docs/restore-drill.md), [Full backups](docs/full-backups.md), [Start from a backup](docs/start-from-backup.md), [Accounts and sync](docs/accounts.md), [Standby](docs/postgres-and-standby.md) |

## Versions and where it runs

- The version is `VERSION` in server.py and `CLIENT` in client/aihub.py; docs/releases/ says what each brought. Production is eg-server: Docker Compose container `ai-hub-hub-1` (/home/eg/server/ai-hub/compose.yaml) behind SWAG at https://phpwizard.cc/ai, started after boot by the user unit `aihub-compose.service`.
- Saving this project queues a home sync and the deployment gate (tests, then a layout check in a browser, about 12 minutes). A checkpoint is not a live release: check deploy_status and deploy_log. Fix a failing revision before you save on top of it.
- server.py wires RPC, MCP and access checks. hubstore/__init__.py maps data modules. Both portal themes share static/js/. Client CLI delegates to client/aihubclient/ (commands in cli.py, options in cli_parser.py, names passed on through FORWARDED in aihub.py).
- Test a local copy first: unittest cases in hub_tests/ through test_hub and client/tests, then the Linux gate. See README.md for setup. An agent's cloud copy reaches neither Debian's mirror, huggingface.co nor Flathub, so a few icon, picture and package tests fail there only: compare with a run on the revision before.

## Rules for changing this hub

- Never put GitHub upload or publishing instructions in any README; keep both built-in projects and LICENSE (the unchanged GNU AGPL v3 text; the hub is dual-licensed, AGPL-3.0-only or a paid commercial license), NOTICE.md and SECURITY.md in every build; never export keys, settings, logs or private history (release/README.md).
- Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration or live SQLite data.
- A push to GitHub waits for Erek's yes.
- A save in several parts says "part N of M" in its summary; others wait for the last part before saving. Automatic note merges wait too.
- A save through MCP is one request of at most 4 MiB (the MCP library's cap), so about 3 MiB of files: save bigger changes in parts.
- docs/security-overview.md says what the hub stores and how each secret is kept: fix it when a change touches keys, sign-in, storage or backups. Ciphers, keys and password hashes belong to the FIPS work (docs/fips.md); nothing may say the hub is compliant or certified.
- Migrations stay backward compatible: new tables only, never new columns on `projects` or `checkpoints`, so a rollback still works.
- SQL must also run on PostgreSQL (hubstore/pgsql.py translates the hub's SQLite queries): after adding queries, run the suite with `AIHUB_TEST_POSTGRES` (docs/postgres-and-standby.md, Tests).
- OpenCode worker containers get no AI Hub tools or key (Erek, 2026-12-15: "i think we keep tools out as it prevents conflicting changes"). Workers hand back a patch and the receiver saves it under the task's lease. A required review is only as true as the receiver that reports it: the hub has no signature of its own over the verdict.

## Recent changes
<!-- aihub:recent -->
- 2026-12-26: Docs that tidy themselves, and the first clean-up (in docs/history.md)
- 2026-12-26: Test drive: around Home, search, Status, Settings, Skills (in docs/history.md)
- 2026-12-26: Test drive, the board part (in docs/history.md)
- 2026-12-26: Test drive: projects and files (in docs/history.md)
- 2026-12-26: Second test drive: Settings, search, Status (in docs/history.md)
- 2026-12-26: Second test drive, projects, files and the Board (in docs/history.md)
<!-- /aihub:recent -->

<!-- aihub:start -->
## Where the work stands

_Kept by AI Hub from the project's saves and board (revision 1716, 2026-12-27 19:50 UTC)._ Write your own notes outside the two marker lines. If anyone changes this part, the hub stops rewriting it until someone lets it take over again (the project's Overview, Start page).

**Latest save (revision 1716, 2026-12-27):** Refresh the README for 1.337.0: changed README.md, 1.337.0.md, release/template/README.md

**Next steps (from revision 1707):** See the Research library and Point and fix open on the live hub, on a phone and on a computer (docs/pending/plugin-screens-start-2026-12-27.md).

**Earlier saves:**
- Revision 1714, 2026-12-27: Hub 1.337.0, part 3 of 3: every ongoing conversation with an agent stands in Talk, with its answers, the files it saved, a reply that goes on in it, and Close in place of Archive.
- Revision 1713, 2026-12-27: Hub 1.337.0, part 2 of 3: the hub's side of conversations that began at a computer, in Talk: listing, reading, replying, closing, and which saves were from one.
- Revision 1712, 2026-12-27: Hub 1.337.0, part 1 of 3: client aihub-1.107.0. `aihub.py talks on` lets its person read this computer's conversations with agents in Talk and write back; a save says which conversation it was from.
- Revision 1709, 2026-12-27: Docs: the Research library opens on the live hub since 1.336.1
- Revision 1707, 2026-12-27: Hub 1.336.1: plugin screens open behind Cloudflare's Rocket Loader, and say why when they do not start. Part 1 of 1

**Open on the board:** nothing.

**Notes not merged yet:** 14 in docs/pending (they go into docs/history.md).

Locks, intents and open questions change by the minute: brief_me (or locks_list and scratchpad_read) gives them as they are now.
<!-- /aihub:start -->
