# AI Workspace Hub

Self-hosted project files, prompts, versioned checkpoints and handoffs for Codex, Claude Code and OpenCode across Linux and Windows.

Portal: https://phpwizard.cc/ai/ · MCP endpoint: https://phpwizard.cc/ai/mcp

## Set up your own hub

`python setup.py` asks how to run it, or pass the choice: `python setup.py host|local|domain` (`--dry-run` shows every command without running it; nothing starts without your yes).
1. `host`: on this computer only, no Docker (a Python program; `deploy/host/README.md`).
2. `local`: Docker, reachable only from this computer (builds the local package with `release/build_package.py`).
3. `domain`: Docker with its own HTTPS gateway and your domain (`deploy/standalone/README.md`).
All three start with first-run setup: no default login; you create a passkey, or a password with an authenticator app, using a one-time setup code only someone on the machine can read.

## Components
- `store.py`: SQLite storage, checkpoints, conflict checks, device tokens, per-project rules (the portal can exempt one project from the file-size limits; every other project keeps the defaults). The code lives in `hubstore/`, one module per area (map in `hubstore/__init__.py`); `store.py` re-exports it so `import store` callers are unchanged. Tunables are in `hubstore/settings.py`.
- `server.py`: authenticated Starlette API (rpc, Guard, routes). Its pieces are in `hubweb/` (MCP tools, RPC operation tables, blob upload/download, ZIP archive, maintenance; map in `hubweb/__init__.py`).
- `static/`: project browser, history, search, resume prompts, device pairing. `index.html` loads the portal as ordered classic scripts sharing one scope: `static/js/*.js` by area, then `static/app.js`, which starts it.
- `device_bundle.py`: per-device ZIP (client, SETUP.md, plugin, KEY.txt) built in memory.
- `client/aihub.py`: standard-library sync client, MCP stdio bridge, integration installers.
- `client/modelswitch.py`: detects the agent CLIs on a computer; when one hits its usage limit it checkpoints, continues in the chosen next one and offers to switch back after the reset; `send`/`pickup` move a task between computers (`client/SETUP.md` sections 8 and 9). Tests: `python3 -m unittest client/test_modelswitch.py`.
- `client/SETUP.md`: instructions a receiving agent follows. `client/opencode-plugin.js`: OpenCode adapter.
- `deploy/`: proxy template and the home-device deploy action. Protocol details are in `docs/design.md`.

## Deployment
Source `/home/eg/server/ai-hub`, data `/mnt/files/.ai-hub/hub.sqlite3`, Compose project `ai-hub` on network `server_default`, behind SWAG. Browser access uses the SWAG login; devices and MCP use per-device bearer tokens. Pushing to this project deploys automatically (`deploy/HOME_DEVICE.md`). Manual deployment of the synchronized home checkout: `python3 /home/eg/server/ai-hub-home-deploy.py` (candidate build, isolated staging, promotion and code/image rollback); reload SWAG only after `docker exec swag nginx -t` passes.

Secrets (web-token, device keys, client config, databases, backups) are never uploaded. The proxy template contains `REPLACE_WITH_WEB_TOKEN`, which must match the private `web-token` file.

## Tests
```sh
pip install -r requirements.txt httpx
python3 -m unittest discover -s . -p test_hub.py
for f in static/app.js static/js/*.js; do node --check "$f"; done
```
`test_hub.py` is the entry point; the tests live in `hub_tests/` by area. Keep `hubstore/__init__.py` and `hub_tests/__init__.py` free of imports: test discovery imports packages before `test_hub.py` points `AI_DATA` at a temporary folder.

Large files: a project with the no-file-size-limit rule sends files over 64 MiB in 32 MiB parts (resumable, no single-request or 1 GB ceiling); see `docs/design.md`.

Read AI_CONTEXT.md before continuing development.

## Your own address and path in 1.85

The source names no real installation: the hub defaults to `http://localhost:8080` (set `PUBLIC_ORIGIN` for your domain) and `aihub.py setup --url` to `http://localhost:8080/ai`. The hub points the client files it hands out (device bundle, portal download, `/client/`) at its own address, and `aihub.py update` still matches them. Setup refuses a hub URL that is not HTTPS unless the hub is on this computer; `--allow-http` also allows a hub on the local network, with a warning. `AI_HUB_PATH` (default `/ai`) sets where the hub lives behind the bundled nginx and Caddy gateways, and `AI_TRUSTED_PROXY` says which proxies may pass the client address. `release/build_package.py` no longer rewrites the source; it stops on a private string in the shipped files (`--check-source` runs only that check; extra patterns come from the file named in `AIHUB_PRIVATE_WORDS`). New computers find the Agent Kit by themselves only when its project is protected; otherwise pass `aihub.py update --kit-only --kit-project <ID>`.

## PostgreSQL and a standby hub in 1.67

SQLite stays the default and needs no setup. A team that outgrows one container can keep the hub's data in PostgreSQL instead (set `AI_DB_URL`), move an existing hub there and back with `python -m hubstore.pg_move`, and run a standby hub on a second machine that takes over by itself when the active one stops (`AI_FAILOVER=1`). Backups stay SQLite files. See `docs/postgres-and-standby.md` for compose examples.

## Issue trackers in 1.66

Start work from a Jira (Cloud, Server or Data Center) or Linear issue: add a label (`ai-hub`), comment `/aihub`, or start it from the portal. The link's rules make it a quick task, a project handoff or a board task, and when the work ends the hub posts the answer, or only how it ended, back to the issue as a comment and takes the label off. Tokens and webhook secrets are sealed, and every webhook is checked against its signature. A multi-user hub adds more controls: a link can act as one person, and work waits for a yes in the approvals inbox by default. Set it up in Settings, Integrations, Issue trackers; see `docs/trackers.md`.

## Admin API and metrics in 1.65

IT scripts manage people, keys and projects with admin API keys of their own: each key has scopes (read, projects, keys, people, audit, metrics), and every call it makes is in the audit trail under its name. Prometheus, Grafana Alloy or an OpenTelemetry Collector scrape the hub's metrics with a key that has the metrics scope. A multi-user hub adds more controls: only owners make keys, every key has an end date, and a key never changes an admin. Make keys in Settings, Security, Admin API and metrics; see `docs/admin-api.md`.

## Agent board in 1.61

A backlog board in its own Board section: add tasks, or describe a product that a leader you pick breaks into tasks (Claude Code, Codex, OpenCode or another agent and model your computers report, on your usually-on computer; a small model on the server itself; or any OpenAI-compatible API with your own key), with a fallback leader for when it is not available. Workers on a lesser model take small tasks and review finished work, a supervisor on a stronger model takes big tasks and what keeps failing review, and each task goes to the agent you prefer that can take it, then the one with the most usage left, on a computer that is online enough and has that agent and model (any agent a computer reports can be a worker or the supervisor). Agents report what they last did, and you can send any result back with a fix. See `docs/agent-board.md`.

## Git link in 1.60

A project can be linked to a branch on GitHub or GitLab, both ways: each save becomes a commit under the name of who saved it, commits made in Git come back as revisions, changes to the same lines pause the link until you pick a side, and keys, computers or agents you choose open pull requests (approved in Settings, Approvals) instead of committing. Deploys can wait for the checks on their commit. Set it up in the project's Settings tab, Git link; see `docs/git-link.md`.

## README refresh in 1.84

When a save raises a project's version (by default its minor number), an available agent on the board brings the README up to date with what changed, pausing for other agents' saves first, and says whether it needs a bigger rebuild, which then goes to the supervisor (or asks you). A push to Git waits until the README is saved. Set it up in the project's Settings tab, README refresh; see `docs/readme-refresh.md`.

## Syntax highlighting in 1.13

File previews and search excerpts are coloured for Python, web files (HTML, XML, SVG source, CSS/SCSS/Less, JavaScript/TypeScript, JSON), PowerShell (.ps1/.psm1/.psd1) and Bash/sh/zsh. Files without an extension are recognised by their `#!` line. The highlighter is built into `static/app.js` (no library; the CSP allows only the portal's own scripts) and only wraps text in spans, so file content is never run or parsed as HTML. Files over 300,000 characters are shown without colours. Tests: `node portal_tests/syntax_test.js static/app.js` (also run by `test_hub.py` when Node is installed).

## File previews and storage in 1.12

The Files tab lists each file with its size; selecting one previews it beside the list (on a phone it opens full screen). Text and code are shown as text, PNG/JPEG/GIF/WebP/BMP/ICO/AVIF/SVG images as pictures (up to 10 MiB; text up to 2 MiB); anything else, and files stored in parts, get their size and a Download link. File-content search results show the matching excerpt with the words highlighted, and open that file's preview at the matching revision. Hub status shows **file storage**: every stored file version once, the size of all projects' latest revisions, and unfinished uploads. Previews never run a file's content: HTML, XML, Markdown and SVG source are shown as text, SVG images only inside `<img>`, and images use `data:` URLs (allowed by the proxy's CSP), never frames or `blob:` URLs. New read operation: `file_sizes`.

## Memories in 1.11

The portal **Memories** tab lists every memory, filtered by name, text or scope, and lets you add, edit and delete them. A memory is either **hub-wide** (every project and agent sees it: your preferences, your computers, standing facts) or belongs to one project. Agents call `memory_search` with the project id and get that project's memories plus the hub-wide ones; `memory_save` with `project_id=""` and `hub_wide=true` writes a hub-wide one; `memory_delete` removes one. Changing hub-wide memories needs the key's publishing permission (the same switch as skills) and is refused to keys limited to their granted projects. The author is always the calling key.

## Project tools in 1.9

Choose **File contents** in portal search to search the latest revision of each project. The index covers UTF-8 text files up to 512 KiB. Agents can use `search_files`, `memory_save` and `memory_search` through MCP. Memories belong to a project and follow its access rules. The Files tab downloads a ZIP of the selected revision.

Connect devices → Key permissions sets read-only access, skill publishing and an optional UTC expiry. Project access offers opt-in weekly retention. Status shows portal administration events and the latest reported agent limits. Devices need client 1.8 to report limits. The existing alert webhook also receives opened, completed and failed handoff events.

For an off-site mirror, configure a dedicated bare Git repository on the server with a private origin and server-managed authentication. Run the following from a host with Python 3.11+ and Git. Schedule the same command to catch up as new checkpoints arrive. The script reads SQLite in read-only mode, exports retained snapshots oldest first, and uses ordinary fast-forward pushes to a per-project branch. Keep the remote URL and credentials outside this checkout.

```sh
python3 deploy/git_mirror.py /path/to/hub.sqlite3 PROJECT_ID /path/to/dedicated-bare-repo
```
