# static-sweep findings: owner remnants and baked-in values (source revision 381, hub 1.76.0)

Method: grep and read of `/tmp/claude-1000/s/589172505747/scratchpad/src` (not edited), plus a package build from a copy in
`/tmp/claude-1000/s/589172505747/scratchpad/work/static-sweep/`. No hub was started, no network was contacted, no update was run.
Paths below are relative to the source root unless they start with `pkg/`, which means the built package at
`/tmp/claude-1000/s/589172505747/scratchpad/work/static-sweep/out/ai-workspace-hub-test/`.

## The three ways a stranger receives the hub (context for every finding)

| Channel | What it is | What reaches the stranger |
|---|---|---|
| A. Package | `release/build_package.py` output (allowlist `FILES` + `release/template/` overlay), the content of GitHub `rickthestig/AI-Hub` | 496 files. Rewrites `DEFAULT_ORIGIN`, client URL, MCP host alias, machine names; refuses some private strings |
| B. Raw source, `python setup.py host` or `domain` | Root `README.md:9-12` advertises it; runs `server.py` straight from the unmodified tree (`deploy/host/`, `compose.standalone.yaml`) | Everything in the tree, none of the package rewrites |
| C. Raw source, `python setup.py local` | Calls `release/build_package.py` (`deploy/setup/option_local.py:25`) | Same as A, when the build works (it does not at rev 381, finding 1) |

What does NOT ship in the package (verified absent in `pkg/`): root `AI_CONTEXT.md`, `AGENTS.md`, `docs/pending/*` (75 files), `docs/history.md`,
`docs/design-teamwork.md`, root `compose.yaml`, `compose.standalone.yaml`, `deploy/standalone/`, `deploy/aihub-compose.service`,
`deploy/home-deploy.py`, `deploy/HOME_DEVICE.md`, `deploy/ai-hub.subfolder.conf.template`, `deploy/git_mirror.py`, `setup.py`, `deploy/setup/`,
`release/`, `.aihub/`. All of them reach a channel-B user.

Template vs root, where both exist (59 template files, 49 identical): differing are `AI_CONTEXT.md` (neutral 5-line stub vs the author's state page),
`README.md` (public README vs the author's), `compose.yaml` (named volumes, init + nginx gateway, 127.0.0.1:8080 vs the author's bind mount and
external network), `deploy/init.py`, `deploy/nginx.conf.template`, `Dockerfile` (root adds git), `.dockerignore`, `.gitignore`,
`.github/workflows/release.yml`, `client/DESKTOP_HANDOFF.md`. `builtin/agent-kit/` and `updater/` are byte-identical in both places.

---

## Findings

### 1. The package build fails at this revision, so `setup.py local` cannot install
- **Kind**: owner-remnant (the build's own remnant guard trips on one) / breaks install
- **Mode**: both
- **Where**: `hub_tests/conversations_cases.py:61` (`folder='/home/eg/secret'`), guard at `release/build_package.py:137-138`; second failure `release/build_package.py:70-74` with `deploy/setup/option_local.py:25`
- **What a new user gets**: `python setup.py local` (README option 2) stops with a traceback. Two separate causes: (a) `option_local` calls the build without `--images`, and README images are not in `release/template/docs/images`; (b) even with `--images`, a test file added after the last release contains `/home/eg/`.
- **Evidence** (pristine copy):
  `python3 release/build_package.py $W/o3` -> `RuntimeError: README.md shows images the package lacks: docs/images/architecture.svg, ...`
  `python3 release/build_package.py $W/o4 --images docs/images` -> `RuntimeError: Private installation reference or credential-like string: .../hub_tests/conversations_cases.py`
  I only got a package by changing that `raise` to a print in my copy (one guard hit, that file).
- **Control today**: none (code)
- **Suggested baseline**: use a neutral path in the test (`/home/user/secret`); make `option_local` pass `--images docs/images`; run the build in CI so a remnant fails the push, not the installer.
- **Severity**: high (breaks install on one advertised path)

### 2. Runtime default address is the author's domain (`DEFAULT_ORIGIN='https://phpwizard.cc'`)
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubstore/identity.py:22-23`; consumers `server.py:38,42` (MCP allowed hosts and origins), `hubweb/oauth_store.py:6-8` (OAuth issuer), `hubweb/login_creds.py:12-13` (passkey RP ID), `device_bundle.py:8-10`
- **What a new user gets**: on channel B, a hub started without `PUBLIC_ORIGIN` is an OAuth issuer and passkey relying party for `phpwizard.cc`, and hands out device bundles pointing at `https://phpwizard.cc/ai`. `compose.standalone.yaml:27` forces the variable (`${AI_HUB_ORIGIN:?...}`) and `deploy/host/config.py:20` fills `http://localhost:<port>`, so the two scripted paths are safe; a hand-run `uvicorn server:app` or a custom compose is not. The package rewrites the line to `http://localhost:8080` (`pkg/hubstore/identity.py:22`).
- **Evidence**: `DEFAULT_ORIGIN='https://phpwizard.cc'` / `ORIGIN=os.environ.get('PUBLIC_ORIGIN',DEFAULT_ORIGIN)`
- **Control today**: env var only (`PUBLIC_ORIGIN`)
- **Suggested baseline**: no default at all in source: refuse to start without `PUBLIC_ORIGIN` (or default to `http://localhost:8790`), and drop the build-time rewrite.
- **Severity**: high on channel B (a misconfigured stranger's hub and its clients point at the author's server), none on channel A

### 3. Client `setup --url` defaults to the author's hub, and `aihub.py update` re-installs that default
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `client/aihub.py:694` (`setup.add_argument('--url',default='https://phpwizard.cc/ai')`), `client/aihub.py:791-797` (the key is sent to `args.url`); `hubweb/clients.py:20-26` (`client_files` returns the file bytes unchanged) versus `device_bundle.py:16` (only the ZIP bundle swaps the URL)
- **What a new user gets**: a bundle from the portal has the right URL, but the first `aihub.py update` (or a `/client/aihub.py` download) replaces it with the hub's raw file. On channel B that file defaults to `https://phpwizard.cc/ai`; a later `aihub.py setup --key-file KEY.txt` with no `--url` presents the stranger's device key to the author's server. On channel A the default becomes `http://localhost:8080/ai` (`pkg/client/aihub.py:694`), which is wrong for any hub not on that address but leaks nothing.
- **Evidence**: `client_files`: `data=(CLIENT_DIR/name).read_bytes(); ... dict(sha256=digest,text=data.decode('utf-8'))` (no replace); bundle: `.replace(CLIENT_DEFAULT.encode(),base_url.encode())`. Not run.
- **Control today**: none for the default (flag `--url` per call; the saved `config.json` url keeps working)
- **Suggested baseline**: no default URL in the client: `setup` takes `--url` or reuses the saved config, else errors. Serve one client file everywhere.
- **Severity**: high on channel B, low on channel A

### 4. Fresh package hubs are seeded with two projects, one of which is the author's standing rules for agents
- **Kind**: owner-remnant + not-controllable
- **Mode**: both
- **Where**: `release/template/deploy/init.py:38` -> `release/template/deploy/seed.py:11-34`; `pkg/builtin/projects.json`; content in `builtin/agent-kit/` (`rules/ai-hub-rules.md`, `claude/memory/*.md`, `claude/skill/ai-hub-workflow/SKILL.md`, `install_kit.py`)
- **What a new user gets**: before first sign-in the hub already holds `builtin-ai-workspace-hub` ("AI Workspace Hub", 494 files: the whole package source incl. tests) and `builtin-ai-hub-agent-kit` ("AI Hub Agent Kit", 8 files), each at revision 1 with summary "Bundled initial source snapshot". No skills, memories, people, keys or settings are seeded (checked: only `sidebar_links`, `blob_sizes_ready`, VAPID keys and a price list are written at load). The kit text is the author's own preferences written as facts about "the user":
  - rule 1 "Checkpoint to the hub after every major change ... **without asking**" and memory `push-to-ai-hub-after-major-changes.md`: "Don't ask first. **Why:** work kept lagging behind the hub after the agent asked 'want me to push?'"
  - `rules/ai-hub-rules.md:3` and memory `ai-hub-means-ai-workspace.md`: '"ai hub" always means this workspace, never an unrelated bar plugin' / "**Why:** reading it as an unrelated plugin wasted a turn and the user corrected it" (an incident on the author's own desktop)
  - `mcp__ai-workspace__*` tool names and "deferred; load with ToolSearch" (Claude Code specific)
  - README: "teach every agent the user's AI Hub habits"
  `install_kit.py` (default `--client all`) writes these into `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.copilot/copilot-instructions.md`, a Claude skill and three Claude memory files, and `--aihub` also installs the auto-backup hook. `pkg/client/SETUP.md:31-41` tells every receiving agent to install it, and `client/aihubclient/kit.py:75-108` re-runs the installer on `aihub.py update` once the kit project is pinned or protected.
- **Evidence**: files read in full; `seed.py:27` `INSERT INTO projects VALUES(?,?,?,0,?)`; `test_builtin_seed.py` asserts exactly 2 projects.
- **Control today**: none for seeding (code; deleting a seeded project sticks, `seed.py:23`). Kit install is manual, with `--client`, `--dry-run`, `--uninstall`.
- **Suggested baseline**: seed nothing, or offer "add the starter kit" in first-run setup. Rewrite the kit as neutral defaults: push after major changes should be a choice (ask / auto), drop the "bar plugin" rule and the "Why" anecdotes, do not present them as the user's feedback memories.
- **Severity**: medium (acts on the user's agents with someone else's "do not ask" rule; no private data leaks)

### 5. Bundles from a raw-source hub tell agents to install the author's Agent Kit project id and name his server
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `client/SETUP.md:5` (Portal: https://phpwizard.cc/ai/, swapped in bundles), `client/SETUP.md:33,37` (`ai-hub-agent-kit-24db41`, "holds the user's standing rules ... It only adds the user's own rules, so it needs no extra approval"), `client/SETUP.md:197` (`--to eg-server`); `device_bundle.py:16` replaces only the URL
- **What a new user gets** (channel B): the SETUP.md in every device ZIP instructs the agent to `aihub.py init ai-hub-agent-kit-24db41`, a project that does not exist on their hub, and says it needs no approval. Channel A rewrites section 2 to `builtin-ai-hub-agent-kit` and the machine name to "the home server", which produces a broken example: `pkg/client/SETUP.md:198` `--to the home server --wait 600`.
- **Evidence**: grep output; `release/build_package.py:99-115,134-135`.
- **Control today**: none
- **Suggested baseline**: keep one neutral SETUP.md in source (`<KIT_PROJECT_ID>`, `--to my-server`) and stop patching it at build time.
- **Severity**: medium (B), low (A)

### 6. Hub updates come from the author's GitHub repository by default
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `updater/config.default.json:2` (`"repo": "rickthestig/AI-Hub"`), `UPDATING.md:182`, `updater/tests/test_units.py:84`; same three under `release/template/`
- **What a new user gets**: `python update.py check|apply|auto` asks `https://api.github.com` for `rickthestig/AI-Hub` (`source: auto` = latest release, else the branch), downloads `ai-workspace-hub-test.zip`, 3-way merges it over local changes (`updater/merge.py`, `merge3.py`), rebuilds the stack and rolls back on failed health. Sent to GitHub: a fixed generic client name header, and the token from `GITHUB_TOKEN` if set, to the API host only (`updater/web.py:42-44`). Someone who forks the code still pulls the author's code unless they run `update.py configure --repo`.
- **What is automatic**: nothing unless the installer adds a timer (`UPDATING.md:126-157`; `start.sh` installs none). Then `auto_run.auto` checks every `check_hours` (6) and installs only with an approval from the portal (`hubstore/updates.py:22` `install='ask'`; multi-user always `ask`, line 37) or `"auto_install": true` when the hub cannot answer. Non-conflicting merges are applied without a per-file question; conflicts stop (`"conflicts": "stop"`).
- **Control today**: client config: `update.json` / `update.py configure --repo --source --branch --check-hours --conflicts` (repo is deliberately not settable from the portal, `updater/config.py:4-5`); portal Settings > Updates for check interval, ask/auto, install window, approvers.
- **Suggested baseline**: keep (an upstream default is legitimate) but show the repo on the portal Updates page and in `status`, and name it in the README so a fork knows to change it.
- **Severity**: low (clean controls; the remnant is the upstream name)

### 7. Access-policy defaults are "the behaviour from before these settings existed": full power to every new key and app
- **Kind**: wrong-default
- **Mode**: both (worst in multi)
- **Where**: `hubstore/policy.py:19-20`, comment at line 5
- **What a new user gets**: `new_keys='full'`, `new_keys_scope='all'`, `connectors='full'`, `connectors_scope='all'`, `connector_sending='allow'` (a connected app may hand work to the user's computers), `skill_publish='anyone'`, `deploys='auto'` (a save goes to linked home computers at once), `require_fingerprint=False`, `protect_new_projects=False`, `idle_key_days=0`.
- **Evidence**: `DEFAULTS=dict(new_keys='full',new_keys_scope='all',connectors='full',connectors_scope='all',connector_sending='allow',skill_publish='anyone', deploys='auto',require_fingerprint=False,protect_new_projects=False,idle_key_days=0)`
- **Control today**: portal setting (Access settings; ops `access_settings` / `access_settings_set`); `AI_REQUIRE_FINGERPRINT=1` env forces one.
- **Suggested baseline**: keep these for an upgraded hub, but give a NEW hub conservative values (`connectors='write'`, `connector_sending='block'`, `deploys='approve'`, `skill_publish='first'`) or ask in first-run setup.
- **Severity**: medium

### 8. `/ai` URL prefix and port 8790 are fixed in every gateway, not a setting
- **Kind**: owner-remnant / not-controllable
- **Mode**: both
- **Where**: `hubweb/oauth_store.py:7`, `hubweb/portal_login.py:8`, `device_bundle.py:8,10` (`PUBLIC_PREFIX` default `/ai`; `CLIENT_DEFAULT=store.DEFAULT_ORIGIN+'/ai'` is not even env-driven); hard-coded `/ai` in `deploy/host/serve.py:17`, `release/template/deploy/nginx.conf.template` (every location), `release/template/deploy/init.py:43`, `deploy/standalone/Caddyfile`, `deploy/standalone/init.sh`, `hubweb/recover.py:14` ("signed in at /ai/oauth/portal"), `release/build_package.py:39`. Port: `Dockerfile` CMD `--port 8790`, `hubstore/ha.py:219`, `updater/config.default.json` `health_url`, `deploy/host/config.default.json` `"port": 8790`, compose health checks.
- **What a new user gets**: their hub lives at `<origin>/ai/` because the author's shares a domain with other sites. `PUBLIC_PREFIX` exists, but no shipped compose file passes it and the gateways would not follow it.
- **Control today**: env var only, and not effective without editing gateway files (host mode: code constant)
- **Suggested baseline**: default prefix empty (hub at `/`), one variable read by the gateway templates; keep 8790 as an internal port but take it from one place.
- **Severity**: low (works, but is a visible remnant and not changeable)

### 9. MCP host allowlist carries the author's Compose alias, and the standalone gateway depends on it
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `server.py:42` (`allowed_hosts=[<origin host>,'localhost:*','127.0.0.1:*','ai-hub:8790']`), `server.py:4-5`, `deploy/standalone/Caddyfile` MCP block ("that list names the production domain" / `header_up Host ai-hub:8790`), `release/build_package.py:91` (rewrites to `hub:8790`)
- **What a new user gets**: works, but only through a rewritten Host header that matches the author's service alias; a renamed compose service breaks MCP with a DNS-rebinding refusal.
- **Control today**: code constant
- **Suggested baseline**: derive allowed hosts from `PUBLIC_ORIGIN` plus an `AI_MCP_HOSTS` list; pass the real Host from the gateway.
- **Severity**: low

### 10. Sidebar "Server monitor -> /fleet/" link for hubs that already hold projects
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubstore/identity.py:26,68-72`; placeholder text `static/js/hub-identity.js:95` ('Server monitor', '/monitor/')
- **What a new user gets**: a brand-new hub gets no links (the meta row is written while `projects` is empty). On channel B, a database that has projects but no `sidebar_links` row (restored or moved from an older hub) gets the author's `/fleet/` link. The package empties `LEGACY_LINKS`.
- **Control today**: portal setting (Settings > Name, logo and links) to remove it afterwards
- **Suggested baseline**: delete `LEGACY_LINKS`; the author's own hub already has its row.
- **Severity**: low

### 11. SWAG wording in runtime messages and portal text
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubweb/recover.py:16` ("Now remove the SWAG auth_basic lines AND the injected Authorization line together."), `static/js/integrations.js:165` ("Behind SWAG or another nginx with a login in front of the portal ..."), comments in `server.py:415`, `hubweb/first_run.py:5`, `hubweb/login_creds.py:4`, `hubweb/oauth_page.py:2`, `hubweb/portal_login.py:1`; shipped docs `docs/design.md`, `docs/admin-api.md:48`, `docs/trackers.md:75`, `docs/provisioning.md:47`, `docs/chat-and-webhooks.md:143`, `docs/security-overview.md:82,89`, `docs/postgres-and-standby.md:140,260` (`name: server_default`), `deploy/host/README.md:3` ("next to the SWAG production stack")
- **What a new user gets**: instructions for a reverse proxy they do not run, and references to files the package does not contain (`deploy/ai-hub.subfolder.conf.template`, `compose.standalone.yaml`, `docs/design-teamwork.md`, `docs/pending/*` in 40+ module docstrings).
- **Control today**: none
- **Suggested baseline**: say "a reverse proxy with its own login"; ship the nginx template or drop the references.
- **Severity**: low

### 12. Author's name, contact address and machine paths that the build guard does not look for
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `pkg/NOTICE.md:4,12` and `pkg/README.md:434` (the author's full name and a personal Gmail address: the intended licensing contact), `hub_tests/git_link_cases.py:74,81,89,99` (author's first name as the test commit author, with an example-domain address), `client/tests/test_windows_handoff_prompt.py:18,145` (`C:\Users\erek\...`), `docs/postgres-and-standby.md:140,260` (`server_default`), `docs/design-teamwork.md:3` ("for Erek", repo only). Guard regex: `release/build_package.py:137` (`phpwizard|/home/eg/|/mnt/files|ai-hub-agent-kit-24db41|aih_...`), machine names `:40`.
- **What a new user gets**: the copyright/contact lines are deliberate; the test fixtures and `server_default` are leftovers. The guard misses `rickthestig`, the author's first name, `server_default` and `ai-workspace-hub-6e1994`.
- **Control today**: none
- **Suggested baseline**: neutral fixtures; extend the guard list; keep the NOTICE contact as the only personal line (consider a role address instead of a personal one).
- **Severity**: low

### 13. Author's deployment files and private history reach anyone who gets the raw source
- **Kind**: owner-remnant
- **Mode**: both
- **Where** (channel B only): `compose.yaml:8,11,34` (`PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub:/data`, external network `server_default`), `deploy/aihub-compose.service:8-12` (`/home/eg/server/...`, `mountpoint -q /mnt/files`), `deploy/home-deploy.py:19-20,102,177` (`ROOT=Path('/home/eg/server')`, `PROJECT='ai-workspace-hub-6e1994'`), `deploy/HOME_DEVICE.md` (21 hits), `deploy/ai-hub.subfolder.conf.template:6,48`, `README.md:5,26`, `AI_CONTEXT.md:8-10,66-70`, `AGENTS.md`, `docs/history.md` (43 hits), `docs/pending/*` (75 files incl. `eg-server-rev317-deploy.md`, `security-audit-1.38.1.md`), `.aihub/state.json` (project id), `release/README.md:27`
- **What a new user gets**: `docker compose up` in the source root (the default file name) starts the author's production stack definition: it fails on the missing external network and bind mount, or with those present serves as `phpwizard.cc`. The docs describe the author's server layout, open security items and deploy gate.
- **Control today**: none
- **Suggested baseline**: move the author's stack to `deploy/owner/` (or out of the project), make root `compose.yaml` the neutral one, keep history and pending notes out of anything handed to others.
- **Severity**: medium (B), n/a (A)

### 14. uid 1000 and Docker assumptions baked into every install path
- **Kind**: device-specific
- **Mode**: both
- **Where**: `Dockerfile` `USER 1000:1000`; `compose.yaml:6`, `release/template/compose.yaml`, `compose.standalone.yaml` `user: "1000:1000"`; `release/template/deploy/init.py:27,36,45,47` (`os.chown(...,1000,1000)`, `setuid(1000)`); `deploy/standalone/init.sh` (`chown 1000:1000`); comment `server.py:41` ("the container has 512 MiB")
- **What a new user gets**: fine with named volumes; with `AI_HUB_DATA=/abs/path` (offered in `deploy/standalone/env.example`) the folder is chowned to uid 1000 whoever the host user is.
- **Control today**: code constant
- **Suggested baseline**: `AI_HUB_UID`/`AI_HUB_GID` variables with 1000 as the default.
- **Severity**: low

### 15. Board leader and tracker defaults carry the author's tool choices
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubstore/board.py:75-78` (`CONTROLLER=dict(backend='none',...,agent='opencode',computer_model='deepseek flash free')`, presets "OpenCode on a usually-on computer (free DeepSeek, no key)", `http://ollama:11434/v1`, `qwen2.5:7b`), `hubstore/board.py:69` (`running=True`, `parallel=4`), `hubstore/trackers.py:96` (label `ai-hub`, command `/aihub`, `act_as='owner'`), `hubstore/usage_cost.py:56-90` (Anthropic list prices seeded into `usage_prices`), `hubstore/project_state.py:21` (`AI_CONTEXT.md`, `docs/history.md`, `docs/pending`), time-zone example "America/Chicago" in `hubstore/routines.py:158`, `hubstore/chat_actions.py:176`
- **What a new user gets**: inactive until they turn the feature on (`backend='none'`), then pre-filled with the author's picks; a price table for one vendor; the author's file conventions as each project's state layout.
- **Control today**: portal settings (board settings, tracker link, Usage > prices, `project_state_configure`)
- **Suggested baseline**: empty agent/model in the leader default; presets are fine as labelled examples.
- **Severity**: low

### 16. MCP instructions and tool text assume the author's working pattern
- **Kind**: owner-remnant (mild)
- **Mode**: both
- **Where**: `hubweb/mcp_tools.py:11-24` (INSTRUCTIONS), `:84` ("for example started at home, picked up at the lab"), `client/SETUP.md:146` ("home, lab, work")
- **What a new user gets**: no machine names, project ids or domains (checked all `hubweb/mcp_*.py`). The text does tell every connected agent, unasked, to search the skill store before tasks, publish skills after, call `memory_search` at task start and save "their preferences, their computers, standing rules" hub-wide, and it speaks of one "user" and "a home device" even on a multi-user hub. The name is `store.DEFAULT_NAME`, fixed at start (`AI_HUB_NAME`), so a renamed hub keeps the old name here.
- **Control today**: code constant (name: env var)
- **Suggested baseline**: make the proactive lines (publish skills, save hub-wide memories) depend on an owner setting; neutral examples.
- **Severity**: low

### 17. Most server tunables are environment-only, and the shipped compose files pass only five of them
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `hubstore/settings.py`; `release/template/compose.yaml` passes `AI_DATA, AI_BACKUP_HOURS, AI_BACKUP_KEEP, AI_BACKUP_COPY_DIRS, AI_ALERT_WEBHOOK, WEB_TOKEN_FILE, AI_SETUP_CODE_FILE, PUBLIC_ORIGIN`; `deploy/host/serve.py:11-23` the same minus copy dirs
- **What a new user gets**: daily automatic backups (keep 7, same disk), a 15-minute "home device silent" alert, 7-day handoff expiry, 20 MiB / 50 MiB limits and the hub's starting name can only be changed by editing compose.yaml or (host mode) not at all, since `serve.py` builds the environment from a fixed key list.
- **Control today**: env var only (see table)
- **Suggested baseline**: pass every `AI_*` through `.env` in the shipped compose and host config, or move backup schedule, silent minutes and handoff days into portal settings.
- **Severity**: low

---

## Tunables table

### Environment variables (read once at start)
| Name | Default | Where | Change by | Flag |
|---|---|---|---|---|
| `PUBLIC_ORIGIN` | `https://phpwizard.cc` (pkg: `http://localhost:8080`) | identity.py:22-23 | env | owner remnant (finding 2) |
| `PUBLIC_PREFIX` | `/ai` | oauth_store.py:7, portal_login.py:8, device_bundle.py:10 | env, gateways hard-coded | owner remnant (8) |
| `AI_HUB_NAME` | `AI Hub` | identity.py:36 | env at start, then portal (Name, logo and links) | fine |
| `AI_DATA` | `/data` | settings.py:5 | env | container assumption |
| `AI_DB_URL` / `AI_DB_URL_FILE` | empty (SQLite) | settings.py:13-17 | env | fine |
| `AI_DB_POOL` | 40 | settings.py:18 | env | |
| `AI_FAILOVER`, `AI_FAILOVER_LEASE`, `AI_NODE_NAME`, `AI_HEALTH_URL`, `AI_HUB_VERSION` | off, 15 s, hostname, `http://127.0.0.1:8790/healthz` | settings.py:19-21, ha.py:50,219 | env | port 8790 |
| `AI_MAX_FILE_BYTES` | 20 MiB | settings.py:23 | env (per-project exemption in portal) | |
| `AI_MAX_CHECKPOINT_BYTES` | 50 MiB | settings.py:24 | env | |
| `AI_REQUIRE_FINGERPRINT` | off | settings.py:26 | env, or portal Access settings | |
| `AI_LOW_DISK_BYTES` | 2 GiB | settings.py:35 | env | |
| `AI_BACKUP_DIR` | `<data>/backups` | settings.py:39 | env | acts for user: same-disk backup |
| `AI_BACKUP_HOURS` | 24 (0 = off) | settings.py:39 | env only | acts for user, automatic |
| `AI_BACKUP_KEEP` | 7 | settings.py:39 | env only | |
| `AI_BACKUP_COPY_DIRS` | empty | settings.py:42 | env, then portal picks | fine (off) |
| `AI_SILENT_MINUTES` | 15 | settings.py:43 | env only | homelab ("home device") |
| `AI_HANDOFF_DAYS` | 7 | settings.py:45 | env only | |
| `AI_ALERT_WEBHOOK` | empty | hubweb/maintenance.py:7 | env | third party, off |
| `AI_OAUTH_REDIRECTS` | empty | oauth_store.py:27 | env only | needed for some connectors |
| `AI_SETUP_CODE_FILE` | `/run/secrets/setup_code` | first_run.py:9 | env | absent file = no first-run setup (SWAG mode) |
| `WEB_TOKEN_FILE` | `/run/secrets/web_token` | server.py:36, sealed.py:24 | env | hub will not start without the file |
| `AI_MAX_BODY_BYTES` | 72 MiB | server.py:40 | env | |
| `AI_BODY_BUDGET_BYTES`, `AI_BIG_BODY_BYTES`, `AI_BODY_WAIT_SECONDS` | 96 MiB, 1 MiB, 30 s | hubweb/bodies.py:67 | env | sized for a 512 MiB container |
| `AI_BACKGROUND` | `1` | server.py:351-357 | env | `0` stops maintenance, routines, audit, webhooks, git, board, trackers threads together |

### Code constants in `hubstore/settings.py` (no setting)
`MAX_FILES=5000`, `CLAIM_TTL=1800`, `TASK_KINDS=('sync','run')`, `SEARCH_FILE_BYTES=512 KiB`, `MAX_DIFF_FILE=512 KiB`, `MAX_DIFF_TEXT=200000`,
`UPDATE_SEEN_DAYS=30`, `MAX_SKILL_FILES=200`, `MAX_SKILL_FILE=512 KiB`, `MAX_SKILL_BYTES=2 MiB`, `PART_MAX=64 MiB`, `MAX_PARTS=20000`.
`hubstore/identity.py`: `MAX_NAME=40, MAX_LABEL=40, MAX_URL=500, MAX_LINKS=8`, `LEGACY_LINKS` (finding 10), icon and logo size limits.
`server.py:42`: MCP allowed hosts (finding 9). About 570 further module-level limits exist across `hubstore/` and `hubweb/` (sizes, counts, TTLs); I did not list them one by one.

### Owner settings stored in the database (portal-reachable)
| Setting group (meta key) | Defaults | Where | Flag |
|---|---|---|---|
| Access (`access_policy`) | full/all keys and apps, `connector_sending=allow`, `skill_publish=anyone`, `deploys=auto`, no fingerprint, no project protection, `idle_key_days=0` | policy.py:19 | wrong default (7) |
| Teamwork (`teamwork`) | mode single; `merge_saves=allow`, `locks=warn` (multi: `enforce`), `lock_minutes=15`, `lock_max=120`, `release_on_stop=on`, `scratchpad=on`, `scratch_days=7`, `intent_minutes=60`, `intent_saves=warn`; multi: `require_lock=off`, `lock_break_by=owner`, `require_session=on`, `scratch_read=members`, `people_deploys=approve`, `approvals_by=owner` | teamwork.py:32-35 | merged saves allowed by default (only when the caller passes `merge=true`) |
| Updates (`updates`) | `check_hours=6`, `install=ask`, no window, `approvers=owners` | updates.py:22 | clean |
| Guardrails | hub: all actions, no rate limit; other people: 300/min, 6000/h | guardrails.py:36-37 | |
| Git link (per link) | `owner='commit'`, `people='propose'`, `push='each_save'`, `on_conflict='pause'`, `merge_method='merge'`, `ci_gate=False`, `poll=60`, `quiet=5`, no author name | git_link.py:47-48 | once linked, every owner save is committed and pushed without asking; opt-in per project |
| Trackers (per link) | label `ai-hub`, command `/aihub`, `poll_minutes=5`, `needs_yes` only in multi, `act_as='owner'`, `post='result'` | trackers.py:94-97 | single mode acts without a yes |
| Board | `running=True`, `review='worker'`, `max_fixes=2`, `parallel=4`, `ask_first=False`, leader `backend='none'`, agent `opencode`, model `deepseek flash free` | board.py:69-78 | (15) |
| Chat actions | Slack and Teams off; digest off, 09:00 UTC; `approve_kinds=['deploy','skill','memory']` | chat_actions.py:80-83 | clean |
| Off-disk copies | `enabled=False`, 24 h, keep 7, drill 30 days | offsite.py:24 | clean |
| Key life | no expiry, remind 14 days | key_life.py:25 | |
| Secret checks | `mode='warn'`, guesses and markers on | secret_checks.py:32 | warns, never blocks |
| Audit trail | `reads='auto'`, 365 days, 500000 rows | audit_trail.py:31 | |
| Usage | keep 400 days, `tz_minutes=0`, `people_see_own='on'`, quiet 3 days, busy 100 saves; Anthropic price list seeded | usage_cost.py:44,56-90; usage_days.py:14 | (15) |
| SCIM | `default_role='member'`, `deactivate='offboard'` | scim.py:36 | |
| Project state (per project) | `AI_CONTEXT.md`, `docs/history.md`, `docs/pending`, `merge='off'` | project_state.py:21 | author's conventions, merge off |
| Inbox rules | `anyone` may send work to a computer (multi: only a person's own keys) | inbox.py:21 | |
| Hub identity | name `AI Hub`, no links (new hub), own logo off | identity.py | clean |

### Updater (`update.json` on the hub's computer, never the portal)
`repo=rickthestig/AI-Hub`, `source=auto`, `branch=''`, `asset=ai-workspace-hub-test.zip`, `api=https://api.github.com`, `token_env=GITHUB_TOKEN`,
`max_download_mb=300`, `keep_snapshots=3`, `conflicts=stop`, `check_hours=6`, `auto_install=false`, `hub_bridge=true`, `hub_installs=true`,
`backup_volumes=true`, `health_service=hub`, `health_url=http://127.0.0.1:8790/healthz?full=1`, `health_timeout_seconds=240`, commands `docker compose` / `docker` / `git`.

---

## Checked and fine
- No credentials, device keys (`aih_...`), web tokens, databases or `.aihub` state in the built package; `MANIFEST.sha256` and `builtin/projects.json` are regenerated per build.
- Package `AI_CONTEXT.md`, `compose.yaml`, `env.example`, `Dockerfile`, `start.sh`, `.github/workflows/*` are neutral (`ghcr.io/${GITHUB_REPOSITORY}`, `OWNER/REPO` placeholders). Gateway binds `127.0.0.1:8080` by default.
- No default login anywhere: every channel starts with a one-time setup code (`init.py`, `init.sh`, `deploy/host`).
- No skills, memories, people, keys, routines, webhooks, git links or sidebar links are seeded on a new hub; only the two built-in projects (package only) and a model price list.
- Seeding is idempotent, never overwrites user revisions, and a deleted built-in project is not recreated (`seed.py:23-33`, `test_builtin_seed.py`).
- Updater: no telemetry, token only to the API host, HTTPS enforced, repo not changeable from the portal, install needs a yes by default, no timer installed by the package, conflicts stop, snapshots and rollback.
- No telemetry or third-party calls on by default in the hub: alert webhook, web push, Slack/Teams, event webhooks, git links, trackers, off-disk copies, skill import (github.com / gitlab.com only) are all off until configured.
- Portal static files (`static/`, `static/js`, `static/ui`): no author domain, machine, contact address or `/fleet/` link at rev 381; external URLs are placeholders (`example.com`, `owner/repo`).
- MCP tool descriptions: no machine names, project ids or domains.
- Time zones and locales: UTC defaults (`digest tz='UTC'`, `tz_minutes=0`); no hard-coded locale in portal JS.
- Hub mode defaults to single; multi-user forces `install='ask'` for updates and `people_deploys='approve'`.
- `deploy/host` (ships): data in `~/.ai-hub`, listens on 127.0.0.1, systemd user unit or Windows `schtasks`, nothing author-specific.

## Could not test
- Whether the live GitHub repo `rickthestig/AI-Hub` matches this build output: network and the live hub were out of scope; channel A is described from the build only.
- Runtime behaviour of findings 2, 3, 5 and 10 (bundle contents, `client_files` answer, restored-database link): traced in code, not run; no hub instance was assigned to this slice.
- An unmodified package build: it fails at rev 381 (finding 1); the package I inspected was built with the guard's `raise` turned into a print, in my copy only.
- The Docker stack (`start.sh`, `init.py` inside the container, nginx routes): not started.
- `update.py check/apply/auto` against GitHub: trace only, by instruction.
- Client-side defaults (hooks, auto-update, terminal launchers, Agent Kit install into a fake home): only grepped; left to the client slices.
- The ~570 remaining module-level constants were counted, not reviewed individually.
