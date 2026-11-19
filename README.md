# AI Workspace Hub — standalone release 2.1.0

A self-hosted workspace for project files, checkpoints, handoffs and reusable agent skills across Codex, Claude Code and OpenCode. This standalone package release includes the Hub 1.14.0 server and aihub-1.11 clients from source revision 69, together with the browser portal, MCP tools and Docker setup.

## Features

- **Built-in projects:** new installations include AI Workspace Hub and AI Hub Agent Kit with readable source checkpoints. The Kit contains standing rules, agent skills, memory templates and an installer. Restarting or upgrading preserves project edits and revisions; deleted built-ins stay deleted.
- **Project history:** save files, prompts and continuation notes; compare and restore revisions; search context; archive projects; inspect storage and prune old checkpoints.
- **Shared skills:** browse and publish versioned skills, upload files or paste SKILL.md, and import public GitHub/GitLab repositories. Read imported instructions and scripts before running them.
- **Computer enrollment:** clients on the same machine appear under one computer, with detected agents and launch details. Address a handoff to a computer or a particular client. Use `aihub.py enroll --agent codex` and `aihub.py computers` to register and inspect clients.
- **Project access controls:** the portal can protect a project so only granted keys may change it, or restrict a device key to its granted projects. Protection alone does not hide a project. Existing keys remain unrestricted until an administrator changes their access.
- **Client updates:** `python aihub.py update --check` checks the Hub's client version; `python aihub.py update` installs its Python client files after hash and syntax checks, keeping previous copies as `.bak`. Linux users can run the included `client/aihub-update.sh` helper. Device credentials and settings are retained.
- **Optional automatic client updates:** set `"auto_update": true` at the top level of the receiving client's `agent.json`. A running Linux receiver checks at startup and every ten minutes, installs an update when the Hub advertises a newer client version, and restarts itself. This setting requires the background receiver; it does not update an inactive client or upgrade the server. Windows receivers still need manual updating/restart.
- **Handoff feedback:** senders can see whether a receiver showed, declined, opened or failed to open a handoff, including launch details or an error. Unanswered prompts have bounded reminders; pending requests expire after seven days by default.
- **Desktop and terminal launch:** automatic mode chooses an installed desktop app or available CLI for each agent. Strict desktop and terminal modes remain available. Background CLI pickup opens a terminal window. Desktop composers require pressing Send.
- **Incoming receiver:** Windows login startup and a Linux user service support notify, automatic and off modes. Linux notifications offer an Open action with dialog fallbacks. `modelswitch.py pickup` also receives a handoff manually.
- **Agent integrations:** MCP tools, backup hooks, Claude usage-limit switching and optional home-device automation. Home-device commands run only when configured locally.
- **Portal operations:** dark/light appearance, responsive project views, computer/client grouping, handoff history, access controls and server health/storage information.

## New in standalone 2.1.0

- **File previews and sizes:** inspect text, code and supported images from the Files tab or search results. Search matches are highlighted; large, multipart and unsupported files provide download links. Status separates stored file versions, latest files and unfinished uploads.
- **Expanded syntax highlighting:** Python, JavaScript/TypeScript, JSON, CSS, HTML/XML/SVG, PowerShell and Bash, with extension/shebang detection and dark/light colours. Preview text is rendered as text nodes.
- **Update computers from the portal:** Connect devices can queue client updates for eligible enrolled clients, optionally including the Agent Kit. Version indicators show clients behind the server. A running compatible receiver is required; local `remote_update: false` refuses these requests.
- **Agent Kit updates:** `python aihub.py update` also refreshes the local Kit, preserving local edits by refusing conflicting pulls. `--no-kit`, `--kit-only` and `--check` let you control the update. Agent folders are remembered automatically. Background auto-update remains client-only unless a queued update explicitly includes the Kit.
- **Browser regression checks:** bundled `portal_tests/layout_check.py` checks 40 desktop/mobile and dark/light views; `portal_tests/syntax_test.js` tests language tokenization. The layout check needs Playwright and Chromium, separate from the server runtime.

## Included since standalone 2.0.0

The package version is separate from the upstream server and client versions. The 2.0.0 baseline gathered all changes since the previous 1.7.0 package.

- **Shared memories:** save and search project facts and hub-wide preferences through MCP. The portal Memories tab supports browsing, scope filtering, adding, editing and deleting memories. The built-in Agent Kit includes memory workflow rules and the Windows Claude memory-folder fix.
- **File-content search:** SQLite full-text search indexes current UTF-8 files up to 512 KiB. Checkpoints, restores and deletions keep the index current.
- **Large resumable uploads:** projects explicitly exempted from file-size limits can upload large files in 32 MiB parts with aihub-1.9, resume missing parts after interruption, and verify the complete file hash. Downloads, revision ZIPs and storage reclamation support multipart files. Disk-space safeguards reject uploads that cannot fit.
- **Key permissions and activity:** administrators can set read-only access, skill-publishing permission and optional UTC expiry, and inspect recent successful administrative operations. Read-only clients can enroll and receive work while remaining unable to modify projects.
- **Optional retention:** enable per-project pruning to retain the latest 30 checkpoints plus one per older UTC week. Retention is off until configured.
- **Portal improvements:** download a selected revision as a ZIP, view basic code highlighting and reported agent usage/reset estimates. The flat mint theme is restored; search controls and mobile layouts are corrected and redundant panels removed.
- **Handoff fixes:** switch-back prompts are suppressed when the original agent has already resumed. Handoff webhook events supplement existing feedback and alerts. Every client key that should receive targeted handoffs needs its own running receiver using that key's configuration.
- **Optional Git mirror:** `deploy/git_mirror.py` mirrors retained checkpoints, including multipart files, to a dedicated private bare repository. No destination, credentials or schedule are preconfigured; inspect its command-line help and source before enabling it.
- **Portability fixes:** corrected quoted Windows commands and UTF-8 handling, upload size errors, temporary upload cleanup and stale project/key records.

## Included operational features

- **Verified database backups:** the server takes scheduled SQLite backups and checks their integrity and project/checkpoint contents. Status shows the latest backup and offers Back up now. Defaults: every 24 hours, seven copies, stored under `/data/backups`. These copies share the database's disk; use a separately mounted backup location for protection against disk loss. `AI_BACKUP_HOURS=0` disables scheduling; `AI_BACKUP_KEEP` controls retention.
- **Operational alerts:** low disk space, failed/overdue backups, failed device tasks and silent home clients appear in the portal. Receivers show alerts and hub-down/back notices. An optional HTTPS webhook uses `AI_ALERT_WEBHOOK`.
- **Client modes from the portal:** choose notify/auto/off for incoming handoffs and auto/desktop/terminal for launching each client. Receivers apply those fixed modes at their next check-in, every ten minutes.
- **Conflict merging:** `python aihub.py sync` merges newer Hub work with local edits when changes do not overlap. A conflicting push can merge automatically; `--no-merge` retains strict refusal. Overlapping, binary and deletion conflicts stop for manual resolution before changing files.
- **Optional unattended handoffs:** `python aihub.py headless on` enables non-interactive runs for the current project on this receiver. The sender sees running/done/failed reports. This is a local opt-in that permits agent file edits; the receiver and an appropriate CLI must be installed. Use `off` to disable it. Verify the CLI command on the receiving computer before relying on unattended execution.
- **Overflow routing:** configure `modelswitch.py overflow --to COMPUTER` to hand off when all local fallback agents run out of usage. The receiving computer selects its own models with `modelswitch.py handoff-model`. Configuration is optional; no overflow target or unattended project is enabled by this package.

Expired handoffs retain their expired status when replaced. Sent history includes timestamps and clear receiver feedback. The expanded tests cover access restrictions, reminders, update validation, merging and unattended execution. Native unattended agent commands still require validation on each target computer. Check the installed CLI help: some Codex versions use `exec --approve-for-me` instead of the bundled `--full-auto` default. Set the supported command in local `switch.json` under `agents.codex.headless`, preserving `{prompt}`, and enable unattended mode only for the intended project.

## Start the server

Install Docker with Docker Compose v2 (`docker compose version`). On Windows/macOS, start Docker Desktop. Host Python and Node are not required to run the server.

Open a terminal in this folder:

```sh
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
```

Open **http://localhost:8080/ai/** and use the displayed login. Alternatively, run `sh start.sh` on Linux/macOS or `powershell -ExecutionPolicy Bypass -File .\start.ps1` on Windows.

The first build downloads dependencies. Credentials are generated locally and stored separately from application data in Docker named volumes. The gateway binds to loopback by default. This standalone package does not connect to the author's installation.

If port 8080 is occupied, copy `.env.example` to `.env` and change both `AI_HUB_PORT` and the port in `AI_HUB_ORIGIN`. The built-in Hub source project supplies the same harmless template as `env.example`, which can also be copied to `.env`.

For LAN or internet access, use your own HTTPS reverse proxy, set `AI_HUB_ORIGIN=https://your-hostname`, and recreate the stack. Keep the container port on loopback when the reverse proxy is on this computer. TLS provisioning is not included. A second computer must use your reachable HTTPS hostname; its `localhost` refers to itself.

## Connect agents and use the built-in projects

Open **Connect devices** in the portal and create a device client. Download its bundle and follow `SETUP.md` with Python 3.11+ on that computer. Keep the bundle and its key outside projects you synchronize. Each client uses its own revocable key.

Setup enrolls the client under its computer. Existing installations can run `python aihub.py enroll --agent codex` (or the appropriate agent). `python aihub.py computers` lists computers and their clients. The MCP endpoint is `http://localhost:8080/ai/mcp`; the client can install its stdio bridge into supported coding apps.

Built-in project IDs:

- Hub: `builtin-ai-workspace-hub`
- Agent Kit: `builtin-ai-hub-agent-kit`

Pull the Agent Kit from this instance and inspect its installer before running it. `client/SETUP.md` covers its installation and preserving local changes. `client/DESKTOP_HANDOFF.md` covers receiver and launch setup.

To receive notifications, run `python aihub.py install agent --handoff-mode notify`. Use `--handoff-mode auto` only when you want incoming requests to open automatically. The receiving computer needs a running receiver and a usable graphical session for desktop/terminal windows. Native app URL handlers and terminal emulators must be installed on that computer.

## Updates and backups

Client updates come from this server's bundled client source. Control who can change or replace that source and protect the Hub project when enabling access restrictions. Client updates do not upgrade the server image itself.

Before a server upgrade, back up the persistent data and secrets volumes. Rebuild with `docker compose up -d --build --wait`; existing built-in project revisions are preserved. Back up important work off this machine as well.

After major project changes, save a checkpoint, keep `AI_CONTEXT.md` accurate, and verify the checkpoint before ending or handing off a session. Native chat history and hidden reasoning are not synchronized.

## Stop, restart and troubleshoot

```sh
docker compose stop
docker compose up -d --wait
docker compose logs --tail 100 hub gateway
docker compose run --rm init python deploy/init.py --show-login
```

`docker compose down` keeps the named volumes. **`docker compose down -v` permanently deletes this instance's database and credentials.**

For receiver problems, inspect `receiver.log` beside the device config. Restart a receiver after updating its client files. On Linux, check the graphical session environment, notification support, URL handler and terminal configuration. Keep keys, logs and private handoff transcripts out of shared source folders.

## Validation and limits

Run the server tests against temporary test data:

```sh
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest discover -s . -p test_hub.py
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest test_builtin_seed
```

The Linux server suite also runs client regression tests. GitHub Actions includes the server, seed and client checks. `portal_tests/layout_check.py` runs with the server requirements, Playwright and Chromium installed; run `node portal_tests/syntax_test.js static/app.js` for tokenizer coverage. `deploy/smoke.py` exercises a running standalone instance, including its built-in projects and Agent Kit installation; it requires host Python and creates test records in that instance.

Default project limits are 20 MiB per file, 50 MiB per client snapshot and 5,000 files. Administrators can exempt individual projects from the file and snapshot size limits; the file-count limit remains. Unrestricted keys have broad access unless project protection or key restrictions are configured. Skill publishing follows key permissions. No native Git server, disk quota enforcement or automatic off-machine backup is included. Non-overlapping text merging is supported; unresolved conflicts require manual edits. Native desktop behavior needs verification on each receiving computer.

No open-source license is granted yet; see `NOTICE.md`. Third-party dependencies retain their own licenses.
