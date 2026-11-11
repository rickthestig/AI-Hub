# AI Workspace Hub — test package

A self-hosted workspace for project files, prompts, revision history, handoffs and reusable skills across Codex, Claude Code and OpenCode. Includes a browser UI, per-device keys, downloadable client bundles and an MCP endpoint. This is an early test release for trusted users, not a multi-tenant hosted service.

## Start in a few minutes

Install Docker with Docker Compose v2 (`docker compose version`). On Windows/macOS, start Docker Desktop. No host Python or Node installation is needed to run the hub.

1. Download this repository as a ZIP and extract it, or clone it.
2. Open a terminal in its folder and run:

```sh
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
```

3. Open **http://localhost:8080/ai/** and sign in using the displayed username/password.

Or run `sh start.sh` on Linux/macOS, or `powershell -ExecutionPolicy Bypass -File .\start.ps1` on Windows. The first build downloads dependencies. Later starts reuse the saved database and credentials.

The login is generated locally; there are no shared default passwords. Data and credentials live in separate Docker named volumes. Only the gateway is published, bound to your own computer's loopback interface. This package does not connect to the author's server, databases or automation. Fresh installs include AI Workspace Hub and AI Hub Agent Kit as projects, each with a readable initial source checkpoint. Initialization runs once per project and preserves user edits on restart or upgrade.

If port 8080 is taken, copy `.env.example` to `.env` and change both `AI_HUB_PORT` and the port in `AI_HUB_ORIGIN`, then run the startup commands again.

## Try it

- Create a project; upload a small file and save a checkpoint. View history and download the file.
- Open **Skills** to add a SKILL.md file, paste a skill, or import a public GitHub/GitLab repository. Imported skill instructions are untrusted: read them before executing any scripts.
- Open **Connect devices**, create a device, and download its ZIP. It includes the Python client, setup instructions and its key. Keep that ZIP outside any project you commit.
- With Python 3.11+ on the client, follow the included SETUP.md. For local testing, loopback HTTP is accepted. Other computers require your own HTTPS deployment and reachable hostname; `localhost` on a second computer points at that second computer.
- MCP endpoint: `http://localhost:8080/ai/mcp`. Use the bundled client to install the stdio bridge into your coding app, or configure a supported remote client with a device bearer token.
- Optional home-device automation is available through the client. No automatic deployment agent or shell commands are enabled by this package.

After a major change, save a checkpoint with actual completed work, validation and remaining steps. Before context is exhausted, save a clear handoff and verify the checkpoint. Native chat history and hidden reasoning are not synchronized.

## Stop, restart and troubleshoot

```sh
docker compose stop                 # stop, keep all data
docker compose up -d --wait          # start again
docker compose logs --tail 100 hub gateway
docker compose run --rm init python deploy/init.py --show-login
```

`docker compose down` removes containers/network but keeps the volumes. **`docker compose down -v` permanently deletes this instance's database and credentials.** Back up your volumes before upgrades. Do not publish generated keys, passwords, volumes, client config or private project files on GitHub.

For internet or LAN use, place the gateway behind your own HTTPS reverse proxy, set `AI_HUB_ORIGIN=https://your-hostname`, and recreate the stack. Keep the container port bound to loopback when the proxy is on the same machine. There is no automatic TLS provisioning in this package.

## Validation and limitations

Run the application test suite without touching the persistent database:

```sh
docker compose run --rm --no-deps --entrypoint python hub -m unittest discover -s . -p test_hub.py
```

Tests use temporary data. The image includes Git so the full suite can run. The package's end-to-end release test is in `deploy/smoke.py` (requires host Python and a running stack); it creates a disposable project and skill in **this test instance**.

Device keys currently access all projects; any device can publish a new version of a skill. Do not invite untrusted users. Limits include 20 MiB per file, 50 MiB per client snapshot, and 5,000 files. No native Git server, automatic merge, quota enforcement, or off-machine backup is included. Do not use this test package as your only copy of important work.

## Upload to GitHub

Create an empty repository, extract this package, and upload the **contents** of the extracted folder (including dotfiles). Or use Git:

```sh
git init
git add .
git commit -m "Initial AI Workspace Hub test package"
git branch -M main
git remote add origin YOUR_NEW_REPOSITORY_URL
git push -u origin main
```

`.gitignore` excludes common secrets and generated state. Inspect `git diff --cached` before publishing. The included GitHub Actions workflow runs the server and desktop handoff tests. Open an issue with reproduction steps and sanitized logs if something fails.

No open-source license is granted yet; see NOTICE.md. Third-party dependencies retain their own licenses.

## Desktop handoff and model switching

The client includes modelswitch.py, cross-device handoffs, desktop launchers, incoming receiver notification/automatic modes, and Claude usage-limit hooks. See client/SETUP.md and client/DESKTOP_HANDOFF.md. Native desktop delivery requires setup on each receiving computer.

The built-in Hub project includes env.example as the sync-safe copy of .env.example. Copy it to .env when configuring a checkout. Built-in project IDs are builtin-ai-workspace-hub and builtin-ai-hub-agent-kit.
