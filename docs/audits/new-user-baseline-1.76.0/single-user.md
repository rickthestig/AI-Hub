# single-user: findings (new person, single-user mode, server/portal side)

How it was run: source copied to `work/single-user/hub`, venv inside it, then the README's option 1 by hand:
`host.py --config work/single-user/hostcfg.json init` and `run` (port 18801, data and secrets in the work folder, fake `HOME`).
First-run setup (password + TOTP) and portal sign-in driven over HTTP with `work/single-user/tools/hubc.py`; device key made with
`tokens_create`; `/ai/remote`-style RPC via `/ai/api/rpc`, MCP via `/ai/mcp`. Full dump of the fresh hub's settings:
`work/single-user/initial_state.json`. Server stopped at the end; nothing was written to the real home.

"Raw source" below means the folder as given (the one README's `python setup.py host` runs from). `release/build_package.py`
rewrites several of the values below for the packaged edition; where that is so it is said.

---

## Findings

### 1. Clients served by a raw-source hub default to the author's hub (`https://phpwizard.cc/ai`)
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `client/aihub.py:694` (`setup --url` default), `hubweb/clients.py:21-27` (`client_files`), `server.py` `Mount('/client',...)`; rewrite exists only in `device_bundle.py:16` and `release/build_package.py:97`
- **What a new user gets**: the device ZIP is rewritten to the hub's own address, but the two other ways a client file leaves the hub are not: the `client_files` op (what `aihub.py update` installs) and `/ai/client/aihub.py`. After the first `aihub.py update`, that computer's `aihub.py setup` with no `--url` talks to `phpwizard.cc`: a device sign-in request, or with `--key-file` the new user's key, goes to the author's server.
- **Evidence** (ran): `client_files` as a device key -> `aihub.py : ...setup.add_argument('--url',default='https://phpwizard.cc/ai')`; `GET /ai/client/aihub.py` -> same line; `GET /ai/client/SETUP.md` -> `Portal: https://phpwizard.cc/ai/`. The update path on a client was not run (client slice).
- **Control today**: none (code constant; only the package build replaces it, and with `http://localhost:8080`, which is also not the hub's real address)
- **Suggested baseline**: no default URL in the client at all (require `--url` or read it from config), and have `client_files` and `/client/` apply the same rewrite as the bundle, from `PUBLIC_ORIGIN` + `PUBLIC_PREFIX`.
- **Severity**: high

### 2. Without `PUBLIC_ORIGIN` the hub silently becomes `https://phpwizard.cc`
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubstore/identity.py:22-23` (`DEFAULT_ORIGIN='https://phpwizard.cc'`), read by `server.py`, `device_bundle.py`, `hubweb/oauth_store.py`, `hubweb/login_creds.py`
- **What a new user gets**: anyone who starts `uvicorn server:app` without that variable (the documented fallback) gets OAuth issuer, passkey RP ID, MCP allowed host/origin and every device bundle pointing at the author's domain. No error, no warning.
- **Evidence** (ran, import only, `PUBLIC_ORIGIN` unset): `ORIGIN https://phpwizard.cc | bundle url https://phpwizard.cc/ai | issuer https://phpwizard.cc/ai | rp_id phpwizard.cc`; MCP `allowed_hosts ['phpwizard.cc','localhost:*','127.0.0.1:*','ai-hub:8790']`, `allowed_origins ['https://phpwizard.cc']`. `host.py` does set it (`deploy/host/serve.py:17`), so option 1 is not affected.
- **Control today**: env var only (`PUBLIC_ORIGIN`); the package build rewrites the default to `http://localhost:8080`
- **Suggested baseline**: no default; refuse to start (as the empty web token already does) when `PUBLIC_ORIGIN` is missing.
- **Severity**: high

### 3. Option 1 ("host") hands out a client that refuses the hub's own address
- **Kind**: wrong-default (breaks the documented path)
- **Mode**: both
- **Where**: `client/aihub.py:791` (`if not args.url.startswith('https://'): raise RuntimeError('HTTPS URL required')`); host default origin `http://localhost:<port>` (`deploy/host/config.py:19`)
- **What a new user gets**: hub runs, portal works, device ZIP downloads with `--url` default `http://localhost:18801/ai`, and the first client command fails. Only the package build patches this check to allow loopback (`release/build_package.py:98`).
- **Evidence** (ran, fake HOME): unpacked my bundle, `python3 aihub.py --config <fake>/config.json setup --key-file KEY.txt` -> `AI Workspace: HTTPS URL required`.
- **Control today**: none
- **Suggested baseline**: allow `http://` for loopback hosts in the source client, as the packaged client does.
- **Severity**: high (breaks install on the README's simplest path)

### 4. Device bundle SETUP.md tells the agent to install the author's Agent Kit project, which does not exist
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `client/SETUP.md:31-40` (id `ai-hub-agent-kit-24db41`), shipped by `device_bundle.py:16`; also `client/SETUP.md:197` example `--to eg-server`
- **What a new user gets**: section 2 of the SETUP.md in their own ZIP says to `init ai-hub-agent-kit-24db41`, pull it and run `install_kit.py`, "It only adds the user's own rules, so it needs no extra approval". On a host install there is no such project and no built-in one either (`deploy/seed.py` is only called from `deploy/init.py`, the Docker init).
- **Evidence** (ran): bundle `SETUP.md:33,37` contain the id; `get_project ai-hub-agent-kit-24db41` -> `Project not found`; `get_project builtin-ai-hub-agent-kit` -> `Project not found`; `list_projects` on the fresh hub -> `[]`.
- **Control today**: none (package build swaps the section for the `builtin-...` id)
- **Suggested baseline**: SETUP.md names no project id; the kit step is optional and conditional on the hub listing a kit project. Seed (or do not seed) the same way in all three install options.
- **Severity**: medium

### 5. The Agent Kit itself is the author's standing rules, presented as "the user's own"
- **Kind**: owner-remnant / not-controllable
- **Mode**: both
- **Where**: `builtin/agent-kit/rules/ai-hub-rules.md`, `builtin/agent-kit/claude/memory/*.md`, `builtin/agent-kit/install_kit.py:83-86` (writes `~/.claude/CLAUDE.md`, `~/.claude/skills/`, `~/.codex/AGENTS.md`), seeded as project `builtin-ai-hub-agent-kit` by `deploy/seed.py` (Docker installs)
- **What a new user gets**: rule 1 "Always auto-backup... Checkpoint to the hub after every major change... without asking"; "never an unrelated bar plugin"; memories written as the author's corrections ("Why: reading it as an unrelated plugin wasted a turn and the user corrected it", "work kept lagging... after the agent asked 'want me to push?'"). Installed into the new user's global agent instructions.
- **Evidence**: files quoted above (read, not installed). Not seeded on my host install (finding 4), so not run.
- **Control today**: none for the content (the user may skip or `--uninstall` the kit)
- **Suggested baseline**: ship neutral rules with "ask before pushing" as default and auto-push as an opt-in line; drop the author's memories; SETUP.md should say the kit changes global agent instructions and needs the user's yes.
- **Severity**: medium

### 6. `/ai` URL prefix is fixed in the host install
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `deploy/host/serve.py:18` (`'PUBLIC_PREFIX': '/ai'`), `deploy/host/gateway_app.py:14-30`, `hubweb/oauth_store.py:7` default `/ai`; not in `config.default.json`
- **What a new user gets**: portal at `http://localhost:<port>/ai/`, MCP at `/ai/mcp`, client RPC at `/ai/remote/`; `/` redirects there.
- **Evidence** (ran): `GET /` -> `302 location: /ai/`; discovery document `"issuer":"http://localhost:18801/ai"`.
- **Control today**: code constant (host); env var `PUBLIC_PREFIX` elsewhere
- **Suggested baseline**: a `prefix` key in the host config, default empty.
- **Severity**: low

### 7. MCP host allowlist always includes the author's container name and port
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `server.py:42` (`'ai-hub:8790'`)
- **Evidence** (ran, device key): `tools/list` with `Host: ai-hub:8790` -> 200; `Host: myhub.lan:18801` -> `421 Invalid Host header`; `Host: 192.168.1.5:18801` -> 421; `Origin: http://127.0.0.1:18801` -> `403 Invalid Origin header` (only the exact `PUBLIC_ORIGIN` passes).
- **What a new user gets**: no harm, but a name from another install is accepted, while a second name of their own (LAN name, IP) is refused with no setting.
- **Control today**: code constant; `PUBLIC_ORIGIN` for the one real host
- **Suggested baseline**: allowlist = `PUBLIC_ORIGIN` host + loopback + an env/portal list of extra hosts; drop `ai-hub:8790`.
- **Severity**: low

### 8. Host install defaults: port 8790, data in `~/.ai-hub`, `.venv` in the source folder, no questions asked
- **Kind**: owner-remnant / wrong-default
- **Mode**: both
- **Where**: `deploy/host/config.default.json` (port 8790, `~/.ai-hub/data`, `~/.ai-hub/secrets`, backups 24 h / keep 7), `deploy/setup/option_host.py`
- **What a new user gets**: `python setup.py host` asks one thing ("Start the hub now?"). Port, data folder, origin and backup schedule are taken from the defaults; changing them means writing `deploy/host/config.json` by hand, and `setup.py` has no `--config`.
- **Evidence** (ran): `python3 setup.py --dry-run host` prints venv, pip, `host.py init`, then the one question. `python3 setup.py` without a terminal -> exit 2.
- **Control today**: client config file (`deploy/host/config.json`), not offered by setup
- **Suggested baseline**: setup asks for (or at least prints) port and data folder before creating anything; pick a neutral default port.
- **Severity**: low

### 9. Database and backups are world-readable and hold the TOTP secret in clear
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `deploy/host/secrets_files.py:46` (`data_dir` made with default umask; only `secrets_dir` is 0700), `hubweb/login_creds.py:71`
- **Evidence** (ran, umask 0022): `data/` is `drwxr-xr-x`, `hub.sqlite3` and `backups/hub-*.sqlite3` are `-rw-r--r--`; the backup's `login_secrets` rows: `totp {'secret': 'IXCSA2RFOOGZ...', 'active': True}`, `password {salt, hash}`.
- **What a new user gets**: on a shared computer any local account can read every project, the key hashes and the authenticator secret.
- **Control today**: none (the user can chmod by hand)
- **Suggested baseline**: create `data_dir` and backups 0700/0600, as the secrets folder already is.
- **Severity**: medium

### 10. Scheduled local backups start by themselves and have no portal setting
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `hubweb/maintenance.py:13-19`, `hubstore/settings.py` (`AI_BACKUP_HOURS` 24, `AI_BACKUP_KEEP` 7, `AI_BACKUP_DIR`), host keys `backup_hours`/`backup_keep`
- **Evidence** (ran): hub started 22:01:25; `backups_list` at 22:02 -> `hub-20261207-220226.sqlite3` (60 s after start) in `<data>/backups/`; `backup_now` adds one, `kept: 2`. Portal ops are `backups_list`, `backup_now` only.
- **Control today**: env var only (host: config file)
- **Suggested baseline**: fine as a default (local, same disk); show schedule and folder in the portal and let the owner change hours/keep there.
- **Severity**: low

### 11. Access defaults give every new key and app everything
- **Kind**: wrong-default
- **Mode**: single (multi-user has its own defaults; not tested)
- **Where**: `hubstore/policy.py` DEFAULTS; portal Access settings (`access_settings_set`), Approvals (`approvals_settings`), guardrails (`guardrails_default_set`)
- **What a new user gets** (dump of the fresh hub): `new_keys: full`, `new_keys_scope: all`, `connectors: full`, `connectors_scope: all`, `connector_sending: allow`, `skill_publish: anyone`, `deploys: auto`, `require_fingerprint: false`, `protect_new_projects: false`, `idle_key_days: 0`; guardrails `actions: save, deploy, handoff, publish`, no rate limit; content review `skills: off, memories: off`; removal guard off.
- **Evidence** (ran, with a key 20 s old): created a project, deleted a file (`checkpoint ... deleted`), `restore_revision`, saved a hub-wide memory, `skill_publish` (live at once, `skill_search` finds it), `prompt_handoff_create` with no target -> `to_label: "any computer or connector"`.
- **Control today**: portal settings (named above), all changeable; `AI_REQUIRE_FINGERPRINT` also as env
- **Suggested baseline**: acceptable for one person; the first-run flow should show these four or five choices (deploy auto/approve, apps may send work, who publishes skills) instead of deciding them silently. `policy.py`'s own text says every default is "the behaviour from before these settings existed", i.e. the author's.
- **Severity**: medium

### 12. Agent board runs work on the user's computers without asking, by default
- **Kind**: not-controllable (default on)
- **Mode**: both
- **Where**: `hubstore/board.py:70` (`ask_first=False`, `running` true), `client/SETUP.md:209`
- **What a new user gets**: `board_settings` on a fresh hub: `running: true, ask_first: false`. SETUP.md: board work "runs in the background... the receiver runs it without a question or a notification, in `ask` and `auto` mode alike". Nothing runs until the owner puts an agent on the roster (`board_agents` is empty) and a receiver is running.
- **Evidence** (ran): `board_settings` dump; `board_add` as a device key accepted, item waits with "pick a leader... or put an agent on the board". `board_settings_set {"ask_first": true}` -> 200. Receiver side not run.
- **Control today**: portal setting (`board_settings_set ask_first`), client config (`agent.json "board": "ask"`)
- **Suggested baseline**: `ask_first: true`; background running is the opt-in.
- **Severity**: medium

### 13. Board, price list and tag rules are pre-filled with the author's tools
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `hubstore/board.py` (controller defaults and presets), `hubstore/usage_cost.py` (`UC_SEED`), `hubstore/skill_tag_rules.py`
- **What a new user gets**: board leader form pre-filled `agent: opencode`, `computer_model: "deepseek flash free"`; presets "OpenCode... (free DeepSeek, no key)", `http://ollama:11434/v1` + `qwen2.5:7b`, DeepSeek API, OpenRouter. `usage_prices` seeded with 16 models, all Claude (`claude-fable-5` ... `claude-sonnet-5-5`); other vendors' tokens count as unpriced. Skill tags come from a fixed keyword table (keywords such as `claude duet`, `mantis`; a large "Science & lab" set); my test skill was tagged `agents` on publish.
- **Evidence** (ran): `board_settings`, `usage_cost_settings`, `skill_publish` -> `"tags": ["agents"]`.
- **Control today**: board and prices: portal (`board_settings_set`, `usage_price_set`); tag rules: code constant
- **Suggested baseline**: empty leader form; price list either empty or covering the common vendors with a "list prices as of" date; tag rules as data the owner can edit.
- **Severity**: low

### 14. Apps can connect over OAuth only from Claude's callbacks
- **Kind**: device-specific (one agent vendor)
- **Mode**: both
- **Where**: `hubweb/oauth_store.py:28-36` (`CALLBACKS`, loopback, `AI_OAUTH_REDIRECTS`)
- **What a new user gets**: registering a connector with any other redirect -> "Redirect URIs must be Claude callbacks or loopback addresses". Key networks also special-case Anthropic's published connector addresses and Cloudflare (`hubstore/key_networks.py` docstring).
- **Evidence**: code read; registration not run.
- **Control today**: env var only (`AI_OAUTH_REDIRECTS`)
- **Suggested baseline**: an owner-editable list in the portal next to "Allow a new app".
- **Severity**: low

### 15. Portal's Updates page points a host install at a Docker-only updater
- **Kind**: device-specific
- **Mode**: both
- **Where**: `static/js/updates.js:48`, `UPDATING.md` ("Docker running, the same as for start.sh"), `updater/config.default.json` (`"repo": "rickthestig/AI-Hub"`, `health_url ...:8790`)
- **Evidence** (ran): fresh `updates_status` -> `updater: {seen: null, late: true}`, settings `check_hours: 6, install: ask`; `update_check_now` -> `{"asked": true, "seen": null}` and nothing happens. The hub process itself never contacts GitHub (see background table).
- **Control today**: portal (`updates_settings_set`) for the choices; the repository is a file on the server
- **Suggested baseline**: hide or reword the page when no updater exists for this install type; `deploy/host/README.md` already says "replace the source folder".
- **Severity**: low

### 16. Notices and docs that name the author's setup
- **Kind**: owner-remnant (docs/cosmetic)
- **Mode**: both
- **Where and what**:
  - `README.md:26` "Deployment": `/home/eg/server/ai-hub`, `/mnt/files/.ai-hub/hub.sqlite3`, network `server_default`, SWAG, `python3 /home/eg/server/ai-hub-home-deploy.py`. First file a stranger reads.
  - Every answer to an un-enrolled client carries: "Update aihub.py and modelswitch.py from the hub (a new device ZIP, or the client/ folder of the AI Workspace Hub project)". That project does not exist on a new hub (ran: `device_register`, `checkpoint` answers).
  - `hubstore/identity.py:26` `LEGACY_LINKS` "Server monitor" -> `/fleet/` (not shown on my fresh hub: `hub_identity` -> `links: []`; it applies only to a database that has projects but no `sidebar_links` key).
  - `static/js/integrations.js:165` and several server messages mention SWAG (`hubweb/recover.py:16`).
  - `SOURCE.json` in the source says `source_revision 307, edition standalone-test`.
  - `deploy/host/README.md` calls the author's stack "the SWAG production stack".
- **Control today**: none
- **Suggested baseline**: move the author's deployment notes out of README; neutral wording in notices.
- **Severity**: low

### 17. Things first-run setup decides without asking
- **Kind**: wrong-default (informational)
- **Mode**: single
- **Where**: `hubweb/first_run.py`, `hubweb/setup_page.py`
- **What it asks**: setup code; look (animated or classic); passkey name (pre-filled "My passkey") or password (12+) and authenticator code. Nothing else.
- **What it decides**: hub name "AI Hub" (env `AI_HUB_NAME`, portal `hub_identity_set`); authenticator label `AI Hub (localhost)`; passkey account name `operator` (`setup_page.py`, constant); hub mode `single`; portal sign-in on and `fixed: true` (cannot be turned off on this install type); session cookie 12 h, `Secure`; every default in findings 10-13.
- **Evidence** (ran): four POSTs to `/ai/oauth/setup/{check,look,password,totp}`; then `portal_whoami` -> `{"hub_account": true, "name": "Hub account", "role": "owner", "mode": "single"}`.
- **Control today**: portal for name, look, mode; none for `operator`
- **Suggested baseline**: add one screen: hub name, and the handful of "acts for you" choices.
- **Severity**: low

---

## Fresh hub: settings and who controls them (all values from `initial_state.json`, single mode)

| Area (portal op to read / write) | Default on a new hub | Other controls |
|---|---|---|
| Hub mode (`teamwork_settings` / `hub_mode_set`) | `single` | - |
| Teamwork (`teamwork_settings` / `teamwork_settings_set`) | merge_saves allow, locks warn, lock_minutes 15, lock_max 120, release_on_stop on, scratchpad on, scratch_days 7, intent_minutes 60, intent_saves warn; `own: []` | constants `TEAMWORK_DEFAULTS` (`hubstore/teamwork.py:32-35`). Matches the description in `teamwork_settings`' docstring; the docstring omits `approvals_by` from the multi-only list it explains |
| Access (`access_settings` / `access_settings_set`) | see finding 11 | `AI_REQUIRE_FINGERPRINT` |
| Guardrails (`guardrails_settings` / `guardrails_default_set`, `guardrail_key_set`, `agents_stop`) | all four actions, per_minute 0, per_hour 0, stop null | - |
| Key hygiene (`key_hygiene_settings` / `key_hygiene_set`) | max_days 0, app_max_days 0, remind_days 14 | - |
| Key networks (`key_nets_set`; alert `networks`) | no limits; new-network alert only if alerts are on | constants in `key_networks.py` |
| Alerts (`notify_settings` / `notify_configure`, `notify_*`) | enabled false, no destinations, contact ""; a VAPID key pair is made at first start | `AI_ALERT_WEBHOOK` (env only, empty), `AI_SILENT_MINUTES` 15, `AI_LOW_DISK_BYTES` 2 GiB (env only) |
| Backups (`backups_list` / `backup_now`) | on, 24 h, keep 7, `<data>/backups` | env only: `AI_BACKUP_HOURS`, `AI_BACKUP_KEEP`, `AI_BACKUP_DIR` |
| Off-disk copies (`offsite_get` / `offsite_set`) | enabled false, no places, hours 24, keep 7, drill_days 30 | `AI_BACKUP_COPY_DIRS` (env only) gates folder targets |
| Review rules (`approvals_settings` / `approval_rule_set`) | skills off, memories off, no trusted keys | - |
| Approvals / deploys (`approvals_settings`, `deploy_rule_set`) | deploys.hub auto; nothing waiting; pass 60 min | - |
| Secret checks (`secret_check_settings` / `secret_check_settings_set`) | mode warn, all areas "same", guesses on, markers on, skip_paths [] | - |
| Data rules (`data_settings` / `data_retention_set`) | prompts 30 d, replies 30 d (tasks 14), activity 7 d, audit 365 d / 500000 rows; no holds | `AI_HANDOFF_DAYS` 7 (env only) |
| History pruning (`access_list.retention` / `retention_set`) | off: history kept in full | - |
| Removal guard (`removal_guard_list` / `removal_guard_set`) | off for every project | - |
| Memory tidy (`memory_settings`, `memory_tidy`) | stale_days 90; a queue only, deletes nothing | - |
| Skill tags (`skill_tags_list`) | none stored; rules are built in | code constant |
| Skill subscriptions (`skill_subscriptions`) | none; self_service true | - |
| Routines (`routines_list` / `routine_save`) | none | - |
| Task routing (`routing_get` / `routing_set`) | enabled true, but only tasks sent to "auto"; route_anyone false, apps false | - |
| Board (`board_settings` / `board_settings_set`) | running true, ask_first false, review worker, parallel 4, controller backend none | - |
| Updates (`updates_status` / `updates_settings_set`) | check_hours 6, install ask | updater's own `update.json` on the server |
| Usage (`usage_settings`, `usage_cost_settings`) | quiet_days 3, busy_saves 100, keep_days 400, tz 0, 16 seeded prices; no budgets, no alert rules | - |
| Audit trail (`audit_trail_settings`) | reads auto (off in single mode), keep 365 d, no forwarding | - |
| Chat / digest (`chat_settings`) | Slack off, Teams off, digest off (09:00 UTC) | - |
| Project state (`project_state_defaults_get`) | state file `AI_CONTEXT.md`, archive `docs/history.md`, notes `docs/pending`, merge off | - |
| Issue trackers, Git links, webhooks, SSO, SCIM, admin API, break-glass | none configured | - |
| Branding / identity (`hub_identity` / `hub_identity_set`, `hub_branding_set`) | name "AI Hub", no links, built-in mark, no logo | `AI_HUB_NAME`, `PUBLIC_ORIGIN` |
| Look (`portal_look` / `portal_look_set`) | what setup asked | - |
| Limits | 20 MiB file, 50 MiB checkpoint, 72 MiB body | env only (`AI_MAX_*`); per-project exemption in portal (`project_limit`) |

Present before the user creates anything: no projects, skills, memories, computers, keys, routines, people, groups, admins, connectors,
webhooks (all lists empty; `hub_status` counts 0). Present: 16 price rows, the sign-in rows, a VAPID key, one backup after 60 s.

## Background jobs with `AI_BACKGROUND` at its default (`server.py` lifespan, `hubweb/maintenance.py`)

| Thread | Schedule | Does | Outbound network by default | Control |
|---|---|---|---|---|
| maintenance | first at 60 s, then every 300 s | backup when due (24 h); off-disk copies when on; history pruning for projects with retention on; alert bookkeeping (+ `AI_ALERT_WEBHOOK`, + owner's destinations); file-version backfill; ends expired locks, forgets ended ones after 7 d; closes intents, drops scratchpad entries after 7 d; key hygiene; drops token reports after 400 d, budget/quota alerts; usage alert rules; hourly retention tidies (30/30/7 d); closes opened restore copies after 30 min | none | env for backups and webhook; portal for the rest |
| routines | 30 s | sends due routines (none exist) | none | portal |
| audit | 5 s; prune hourly | forwards audit entries (no destination set), prunes after 365 d | none | portal |
| integrations | 5 s / 30 s | event webhooks (none), daily digest (off) | none | portal |
| git | 5 s | Git links (none) | none | portal |
| board | 15 s | hands board tasks to roster agents (roster empty) | none | portal |
| trackers | 15 s | Jira/Linear links (none) | none | portal |

All seven are switched together by `AI_BACKGROUND=0` (env only). No telemetry, no update check and no other outbound call was found in
the server process (`grep` for `urlopen`, `http.client`, `socket.create_connection` across `server.py`, `hubstore/`, `hubweb/`: only
owner-configured destinations, the env webhook, and the standby health probe). Update checks are a separate program (`update.py`).

## Checked and fine
- No default login: setup needs the code from a 0600 file; wrong code refused; setup closes after the first sign-in method; TOTP codes cannot be replayed (my immediate second use of the same step was refused).
- After setup the shared web token is not honoured through the host gateway (it always sets `X-Real-IP`); the portal needs the session.
- Admitting a client (`tokens_create`, `create_device_bundle`) needs a fresh sign-in (step-up list in `hubweb/portal_login.py:14`).
- A fresh hub holds no projects, skills, memories, computers, keys, routines, people or sidebar links from the author.
- Portal HTML/JS served to the browser: no author domain, hostname, path or link; external URLs in `static/` are placeholders only (`example.com`, provider endpoints). Title, sidebar name, manifest and authenticator label all use "AI Hub".
- Device ZIP: `KEY.txt` holds only the new key; `README.md`, `SETUP.md:5` and the client's `--url` default point at this hub (`http://localhost:18801/ai`); no author path or token inside. Remnants in it are finding 4 only.
- Project ZIP download works for the portal and is refused for a device key (403).
- Alerts, off-disk copies, webhooks, chat apps, routines, Git links, trackers, SSO: all off or empty until the owner sets them up.
- Handoff or quick task to a computer that does not exist: refused ("No device with that id or name"), over RPC and MCP.
- Checkpoint, patch_files, read, search, restore, memories (project and hub-wide), skill publish/search/get, locks (released on `stopped`), scratchpad, agent status, board item, usage reports, `brief_me`, manual backup: all worked as a new user with one key.
- MCP at `/ai/mcp`: 59 tools, works with the hub's own host and loopback; other hosts 421, other origins 403.
- `host.py service` only writes a unit file and prints the enable command (read, not run).

## Could not test
- Passkey setup and sign-in: needs a browser authenticator (`navigator.credentials`); only the password + TOTP path was driven.
- The portal in a real browser (rendering, pre-filled form fields beyond what the ops return): only the HTML/JS text and the ops behind it were read.
- `python setup.py host` end to end as written: it takes no config path and would write `~/.ai-hub`; I ran its dry run and then the same `host.py` steps with `--config`.
- Client behaviour after `aihub.py update` (finding 1's last step), the receiver, hooks and the kit installer: client slice; the bundled client could not even connect (finding 3).
- Multi-user defaults, Git link, deploys to a home device, Docker options 2 and 3, the updater: left to the other auditors. Struck in passing: `compose.yaml` carries `PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub:/data` and network `server_default`; `deploy/init.py:35` chowns data to uid 1000.
- Scheduled behaviour over time (24 h backup repeat, 7/30-day tidies): schedules read from code; only the first backup at 60 s was observed.
