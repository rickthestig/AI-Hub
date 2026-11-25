# AI Workspace Hub

A self-hosted workspace for project files, checkpoints, handoffs and reusable agent skills across Codex, Claude Code and OpenCode. This release includes the Hub 1.18.0 server, browser portal, Python clients, MCP tools and Docker setup.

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

## New in 1.18.0

- **Approve a new computer instead of copying a key:** run `python aihub.py setup` on the new computer. It shows a short code and its own name; enter the code in the portal under Connect devices, check the name, and approve. The computer receives its own key, already tied to that computer. Codes last 10 minutes and work once.

## New in 1.17.0

- **Your own sign-in from the first step:** there is no default login or password. The first page asks for a one-time setup code that only the computer running the Hub can show, then has you create a passkey, or a password with an authenticator app. From then on the portal requires that sign-in. The setup code stops working once your sign-in exists.

## New in 1.7.0

- **Verified database backups:** the server takes scheduled SQLite backups and checks their integrity and project/checkpoint contents. Status shows the latest backup and offers Back up now. Defaults: every 24 hours, seven copies, stored under `/data/backups`. These copies share the database's disk; use a separately mounted backup location for protection against disk loss. `AI_BACKUP_HOURS=0` disables scheduling; `AI_BACKUP_KEEP` controls retention.
- **Operational alerts:** low disk space, failed/overdue backups, failed device tasks and silent home clients appear in the portal. Receivers show alerts and hub-down/back notices. An optional HTTPS webhook uses `AI_ALERT_WEBHOOK`.
- **Client modes from the portal:** choose notify/auto/off for incoming handoffs and auto/desktop/terminal for launching each client. Receivers apply those fixed modes at their next check-in, every ten minutes.
- **Conflict merging:** `python aihub.py sync` merges newer Hub work with local edits when changes do not overlap. A conflicting push can merge automatically; `--no-merge` retains strict refusal. Overlapping, binary and deletion conflicts stop for manual resolution before changing files.
- **Optional unattended handoffs:** `python aihub.py headless on` enables non-interactive runs for the current project on this receiver. The sender sees running/done/failed reports. This is a local opt-in that permits agent file edits; the receiver and an appropriate CLI must be installed. Use `off` to disable it. Verify the CLI command on the receiving computer before relying on unattended execution.
- **Overflow routing:** configure `modelswitch.py overflow --to COMPUTER` to hand off when all local fallback agents run out of usage. The receiving computer selects its own models with `modelswitch.py handoff-model`. Configuration is optional; no overflow target or unattended project is enabled by this package.

Expired handoffs retain their expired status when replaced. Sent history includes timestamps and clear receiver feedback. The expanded tests cover access restrictions, reminders, update validation, merging and unattended execution. Native unattended agent commands still require validation on each target computer.

## Start the server

Install Docker with Docker Compose v2 (`docker compose version`). On Windows/macOS, start Docker Desktop. Host Python and Node are not required to run the server.

Open a terminal in this folder:

```sh
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
```

Open **http://localhost:8080/ai/**, enter the displayed setup code, and create your sign-in: a passkey, or a password with an authenticator app. Then sign in with it. Alternatively, run `sh start.sh` on Linux/macOS or `powershell -ExecutionPolicy Bypass -File .\start.ps1` on Windows.

The first build downloads dependencies. The setup code and the server's internal key are generated locally and stored separately from application data in Docker named volumes. The gateway binds to loopback by default. This standalone package does not connect to the author's installation.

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

To update the server from GitHub, run `python update.py check`, then `python update.py apply` (host Python 3.8+). It verifies the download, snapshots the files, image and data volumes, and rolls back on its own if the new version does not start healthy. See `UPDATING.md`. `python update.py rollback` returns to the version before the last update. To upgrade by hand instead, back up the persistent data and secrets volumes, then rebuild with `docker compose up -d --build --wait`; existing built-in project revisions are preserved. Back up important work off this machine as well.

After major project changes, save a checkpoint, keep `AI_CONTEXT.md` accurate, and verify the checkpoint before ending or handing off a session. Native chat history and hidden reasoning are not synchronized.

## Stop, restart and troubleshoot

```sh
docker compose stop
docker compose up -d --wait
docker compose logs --tail 100 hub gateway
docker compose run --rm init python deploy/init.py --show-login
```

`--show-login` prints the setup code again; `--new-code` replaces it before you use it. Lost your passkey and password? Run `docker compose exec hub python -m hubweb.recover --reset-factors`, which removes every sign-in method and opens setup again. The sign-in cookie is marked Secure, so use a browser that treats `http://localhost` as a secure address.

`docker compose down` keeps the named volumes. **`docker compose down -v` permanently deletes this instance's database and credentials.**

For receiver problems, inspect `receiver.log` beside the device config. Restart a receiver after updating its client files. On Linux, check the graphical session environment, notification support, URL handler and terminal configuration. Keep keys, logs and private handoff transcripts out of shared source folders.

## Validation and limits

Run the server tests against temporary test data:

```sh
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest discover -s . -p test_hub.py
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest test_builtin_seed
```

The Linux server suite also runs client regression tests. GitHub Actions includes the server, seed and client checks. `deploy/smoke.py` exercises a running standalone instance, including its built-in projects and Agent Kit installation; it requires host Python, creates test records in that instance and runs only before you create your sign-in.

Project limits include 20 MiB per file, 50 MiB per client snapshot and 5,000 files. Unrestricted keys have broad access unless project protection or key restrictions are configured. Shared skill publishing remains available to device clients. No native Git server, quota enforcement or automatic off-machine backup is included. Non-overlapping text merging is supported; unresolved conflicts require manual edits. Native desktop behavior needs verification on each receiving computer.

No open-source license is granted yet; see `NOTICE.md`. Third-party dependencies retain their own licenses.
