# github-build: the public GitHub artifact (rickthestig/AI-Hub, main 4e81f12, hub 1.58.0, source_revision 307)

Work folder: `/tmp/claude-1000/s/589172505747/scratchpad/work/github-build/` (`repo/` = copy of the clone, `rootfs/` = exported image filesystem, `data-fresh/hub.sqlite3` = database of a hub nobody had used, `bundle/` = extracted device bundle, `release/` + `release-x/` = release assets, `hits-app.txt` = grep hits in `/app`).

How it was run: `podman system service` on a private socket + the docker-compose plugin, `docker compose -p ghbuild up -d --build --wait` exactly as the README says, with `.env` = `AI_HUB_PORT=18871`, `AI_HUB_ORIGIN=http://localhost:18871`. Build + start took 52 s, all three services healthy. First-run setup (setup code, password + TOTP) and portal sign-in were driven over HTTP; passkeys not tested.

## Direct answers the author asked for

| Question | Answer | Evidence |
|---|---|---|
| Author's hub-wide memories in a fresh install? | **No** | `memories`, `hub_memories`, `memory_marks` tables empty; `memory_search` => `[]`; `hub_status.memories` = 0 |
| Author's skills in the skill store? | **No** | `skills`, `skill_versions`, `skill_tags` empty; `skill_search` => `[]` |
| Author's projects (`ai-workspace-hub-6e1994`, `ai-hub-agent-kit-24db41`)? | **No** | `projects` holds only `builtin-ai-workspace-hub` and `builtin-ai-hub-agent-kit`; grep for `6e1994|24db41` over the image: 0 hits |
| Git link to `rickthestig/AI-Hub`? | **No** (feature does not exist in 1.58.0) | `grep -r git_link` over the image: 0 files. The only `rickthestig/AI-Hub` in the running system is the update source (finding 2) |
| Author's keys, people, computers, routines, OAuth clients, settings? | **No** | `tokens`, `users`, `homes`, `routines`, `oauth_clients`, `sso_*`, `hub_branding` all empty; `meta` has 7 neutral rows |
| Author's domain/hostnames/paths in the image? | **No** | grep of `rootfs/app` for `phpwizard|funnypc|eg-server|CRINGEUS|SCHEWL|/home/eg|/mnt/files|server_default`: 0 hits |
| Author's personal agent rules/memories as seeded *text*? | **Yes** (finding 1) | Agent Kit project files |
| Telemetry / outbound call on a fresh start? | **No** | hub started and answered `/healthz?full=1` with `--network none`; no error in its log |

Non-empty tables on an unused hub (115 tables total): `projects` 2, `checkpoints` 2, `builtin_seeds` 2, `blobs` 420, `file_versions` 428, `meta` 7, `usage_prices` 16, plus the search index.

## Findings

### 1. The seeded Agent Kit carries the author's own agent habits as standing rules ("without asking")
- **Kind**: owner-remnant + not-controllable
- **Mode**: both
- **Where**: `builtin/agent-kit/rules/ai-hub-rules.md:5`, `builtin/agent-kit/claude/memory/push-to-ai-hub-after-major-changes.md`, `.../ai-hub-means-ai-workspace.md`, `.../handoff-before-token-limit.md`, `builtin/agent-kit/claude/skill/ai-hub-workflow/SKILL.md`, `builtin/agent-kit/install_kit.py:83-88`; seeded into every database as project `builtin-ai-hub-agent-kit` (8 files); portal `static/index.html:48`.
- **What a new user gets**: a built-in project whose rules tell every agent "Always auto-backup ... Checkpoint to the hub after every major change ... without asking" and "Don't ask first". The three "memory" files are the author's own feedback memories, with their private history left in: `"ai hub" = the AI workspace ... Not a bar plugin. **Why:** reading it as an unrelated plugin wasted a turn and the user corrected it.` and `**Why:** work kept lagging behind the hub after the agent asked "want me to push?".` `install_kit.py` writes the rules block into `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.copilot/copilot-instructions.md`, by default for all detected apps (`--client` default `all`). The portal's "Update all computers" has `<input id="update-kit" type="checkbox" checked>Include the Agent Kit`, so the kit goes to computers by default. `SETUP.md` section 2 tells the receiving agent to install it.
- **Evidence**: files read from the image (`rootfs/app/builtin/agent-kit/`); `sqlite3 data-fresh/hub.sqlite3`: `projects` row `builtin-ai-hub-agent-kit | AI Hub Agent Kit | Agent rules, skills, memory templates and installer.`
- **Control today**: the user can edit or delete the project (README: a deleted built-in stays deleted) and untick the checkbox; there is no setting for "ask before pushing" and no neutral variant of the rules.
- **Suggested baseline**: ship neutral rules where auto-push is a choice made at install (`--auto-push ask|always`, default ask); drop the "bar plugin" memory and the personal "Why" lines; default the "Include the Agent Kit" checkbox off or ask once.
- **Severity**: medium (acts on the user's agents on every machine; text is not private data but is plainly one person's preferences)

### 2. Update source is the author's repository; default follows new commits, not only releases
- **Kind**: owner-remnant (intended upstream) / wrong-default
- **Mode**: both
- **Where**: `updater/config.default.json:2-3` (`"repo": "rickthestig/AI-Hub"`, `"source": "auto"`), `UPDATING.md:182`, `update.py` docstring ("as a release or as new commits").
- **What a new user gets**: `python update.py check|apply` on the host pulls from `rickthestig/AI-Hub`. `auto_install` is `false`, `hub_installs` is `true` and the portal's Updates setting is `install: "ask"` (`updates_status` => `{"check_hours": 6, "install": "ask", ...}`), so nothing installs without the owner. Nothing runs by itself: the updater is host-side, the container runs only uvicorn (`/proc` in the container shows one process), and no timer is installed by the README path (`updates_status.updater.seen: null, late: true`).
- **Control today**: client config (`update.json` via `python update.py configure --repo ...`), portal setting (Settings, Updates: check hours, ask/auto).
- **Suggested baseline**: fine as an upstream default; say in the README that updates come from the author's GitHub repo and that "auto" source can follow branch commits, and consider `source: release` as the default.
- **Severity**: low

### 3. Public git history still holds the author's domain and hostnames
- **Kind**: owner-remnant
- **Mode**: n/a (repo level)
- **Where**: older commits of `github.com/rickthestig/AI-Hub`: `static/index.html` in 3b2f251 (`<span class="eyebrow">PHPWIZARD / AI</span>`), `client/test_modelswitch.py`, `client/tests/test_handoff_receiver.py`, `client/tests/test_unattended.py`, `portal_tests/layout_check.py` in 2230bd5 / 5e09178 / ba4833d / 3f0e243 / c8766fc (`CRINGEUS` as overflow target, `eg-server` in comments).
- **Evidence**: `for rev in $(git rev-list --all); do git grep -IhoiE '(phpwizard|funnypc|eg-server|CRINGEUS|...)' $rev; done` => `PHPWIZARD / AI` x2, `CRINGEUS` in ~40 lines, `eg-server` x8. HEAD (4e81f12) is clean: 0 hits; `deploy/smoke.py` even asserts `b'phpwizard' not in SETUP.md`.
- **Control today**: none (history is public).
- **Suggested baseline**: if the domain and machine names should not be public, rewrite or squash history before wider announcement; otherwise accept.
- **Severity**: medium (reveals the live hub's domain to anyone who clones)

### 4. Author identity in the public repo and image (by design, list for completeness)
- **Kind**: owner-remnant
- **Where**: `NOTICE.md:4` (`Copyright (C) 2026 Erek Gilbertson`), `README.md:423` (`email Erek Gilbertson at erekg13@gmail.com`), commit identity `rickthestig <55009538+rickthestig@users.noreply.github.com>` (16 commits; 7 made in the GitHub web UI carry timezone `-0600`), release author `rickthestig`. Both files are copied into the image (`/app/NOTICE.md`, `/app/README.md`) and into the seeded project `builtin-ai-workspace-hub`, so the personal email is stored in every new hub's database and search index.
- **Control today**: none. **Suggested baseline**: a role address for licensing if a personal Gmail in every install is unwanted. **Severity**: low

### 5. The image and the seeded project carry the whole repository: tests, docs, CI, screenshots
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `Dockerfile` (`COPY . .`), `.dockerignore` (excludes only `.git`, `.env*`, `.aihub`, pycache, sqlite, `KEY.txt`, `web-token`, `*password*`, `*.zip`, `backups`), `builtin/projects.json` (420 files).
- **What a new user gets**: `/app` = 421 files, 9.1 MB, identical to `git ls-files` minus `.env.example`: `hub_tests/` 1.2 MB, `docs/` 4.2 MB (README screenshots), `client/tests/`, `portal_tests/`, `updater/tests/`, `.github/workflows/`, `Dockerfile`, `compose.yaml`, `start.ps1`, `MANIFEST.sha256`, `AI_CONTEXT.md`. Image 282 MB (includes `git`). `seed.py` then copies 420 of them into the database, so a hub nobody has used has a 16.5 MB database (`db_bytes: 16535552`, `file_bytes: 8539090`) and a first project that includes the release workflow and the test suite. No `.git`, no SBOM, no secrets in the image.
- **Evidence**: `comm` of `image-app-files.txt` vs `repo-files.txt`: only difference `.env.example`.
- **Control today**: none at build; the project can be deleted after install.
- **Suggested baseline**: add `hub_tests`, `portal_tests`, `**/tests`, `test_*.py`, `docs/images`, `.github`, `*.ps1`, `MANIFEST.sha256` to `.dockerignore` (keeping what `seed.py` needs, or seed only client + kit); make the "AI Workspace Hub" source project opt-in.
- **Severity**: low/medium

### 6. README says the release is 1.32.1 / aihub-1.18.2; the artifact is 1.58.0 / aihub-1.25.0
- **Kind**: wrong-default (docs)
- **Where**: `README.md:24` "This release holds the Hub 1.32.1 server ... (aihub-1.18.2)"; `server.py:31` `VERSION='1.58.0'`; `hub_status` => `"version": "1.58.0", "client": "aihub-1.25.0"`. Screenshot `docs/images/portal-computers.png` also shows `aihub-1.18.2`.
- **Severity**: low

### 7. "test" naming throughout what a stranger installs
- **Kind**: owner-remnant (naming of the author's test package)
- **Where**: `compose.yaml` `name: ai-workspace-test`, image `ai-workspace-test:local`, release asset `ai-workspace-hub-test.zip` (top folder `ai-workspace-hub-test/`), `SOURCE.json` `"edition": "standalone-test"`, `deploy/init.py:1` "Initialize a standalone test instance".
- **Control**: `-p` / `COMPOSE_PROJECT_NAME`. **Suggested baseline**: drop "test" from the public names. **Severity**: low

### 8. Three names for one product, and SWAG wording in shipped code
- **Kind**: owner-remnant
- **Where**: portal/OAuth name "AI Hub" (`hubstore/identity.py:36`, `resource_name: "AI Hub"`), README "AI Workspace Hub", client `SETUP.md` "AI Workspace", MCP tools `mcp__ai-workspace__*`. SWAG (the author's reverse proxy) is named in 13 shipped files: user-visible in `hubweb/recover.py:16` ("Now remove the SWAG auth_basic lines AND the injected Authorization line together." – only when no setup-code file, so not on this install), in `docs/design.md:105` which refers to `deploy/ai-hub.subfolder.conf.template`, a file the package does not ship, and `docs/provisioning.md:47`; the rest are comments and tests.
- **Control**: hub name is a portal setting (Settings: `hub_identity_set`) and `AI_HUB_NAME`. **Suggested baseline**: say "a reverse proxy with its own login" instead of SWAG; remove the reference to the unshipped template. **Severity**: low

### 9. `/ai` prefix, port 8790 and uid 1000 are fixed
- **Kind**: device-specific / owner-remnant
- **Where**: `hubweb/oauth_store.py:7` and `hubweb/portal_login.py:8` (`PUBLIC_PREFIX` default `/ai`), `deploy/nginx.conf.template` (every location hard-codes `/ai/`, `location = / { return 302 /ai/; }`), `deploy/init.py` (prints `origin+'/ai/'`, `os.chown(data,1000,1000)`), `Dockerfile` (`USER 1000:1000`, port 8790), `compose.yaml` (`user: "1000:1000"`), MCP allowlist `server.py:38` (`[origin host, 'localhost:*', '127.0.0.1:*', 'hub:8790']`).
- **What a new user gets**: the hub lives at `http://localhost:8080/ai/` although nothing else is on that origin; the prefix is the author's subfolder layout. `PUBLIC_PREFIX` is an env var but `compose.yaml`, the nginx template and `init.py` do not pass or honour it, so it cannot be changed without editing three files. uid 1000 is harmless with named volumes (worked under rootless podman); it matters only for the commented bind mount for off-disk copies.
- **Control today**: env var only (not wired through). **Suggested baseline**: serve at `/` in the standalone package or make the prefix one `.env` value. **Severity**: low

### 10. Access defaults suit one trusted person
- **Kind**: wrong-default
- **Mode**: multi (fine for single)
- **Where**: `hubstore/policy.py:19-20`; RPC `access_settings` on the fresh hub => `{"new_keys": "full", "new_keys_scope": "all", "connectors": "full", "connectors_scope": "all", "connector_sending": "allow", "skill_publish": "anyone", "deploys": "auto", "require_fingerprint": false, "protect_new_projects": false, "idle_key_days": 0}`; `approvals_settings.content` => `{"skills": "off", "memories": "off"}`; `secret_check_settings.mode` => `warn`; guardrails: no rate limits.
- **What a new user gets**: every new key and every connected app starts with full rights on all projects, anyone may publish skills, saves deploy at once on a home computer, skills and hub-wide memories need no review. Switching the hub to "more than one person" does not change these.
- **Control today**: portal settings (Settings, Security / Access; Approvals; Teamwork).
- **Suggested baseline**: when the mode changes to multi, offer a stricter preset (new keys scoped to granted projects, skill publishing by portal or first-publisher, deploys on approval).
- **Severity**: medium (multi), none (single)

### 11. Price list seeded for one vendor only
- **Kind**: owner-remnant (the author's agent mix)
- **Where**: `usage_prices` table, 16 rows, all `claude-*` (`meta.usage_prices_seeded`).
- **Control**: portal (Status, Usage and cost: `usage_price_set`). **Severity**: low

### 12. Notification wording names the author's desktop
- **Kind**: device-specific (docs only)
- **Where**: `client/SETUP.md:208` (also in the device bundle) "mako on Omarchy or Sway shows no buttons"; `client/aihubclient/receiver.py:142` comment; `client/tests/test_handoff_receiver.py:140`.
- **Severity**: low. The behaviour itself handles GNOME/KDE too.

### 13. README steps that need knowledge it does not give
- **Kind**: wrong-default (docs)
- `.env.example` cannot be copied from inside the image or the built-in project in the same way: `.dockerignore` excludes `.env.*`, so the image has only `env.example`; the README mentions both names. Works, but two identical files.
- Changing the port needs both `AI_HUB_PORT` and `AI_HUB_ORIGIN` (README says so); a mismatch is not detected at start, sign-in JSON calls then fail on the `Origin` check (read from `docs/design.md:103`, not run).
- The session cookie is `__Secure-aihub_session` on plain `http://localhost`; browsers accept that for localhost, but scripted clients (curl, Python cookiejar) will not send it back. Not documented.
- README covers Docker only; under podman it needs a compose provider plus a podman socket (no word on it). Not a defect.
- No step failed: build, `--wait`, `--show-login`, setup code, password + TOTP, sign-in, device bundle all worked first time.
- **Severity**: low

## Device bundle (step 5)
`create_device_bundle` => `ai-workspace-audit-laptop.zip` with `aihub.py`, `modelswitch.py`, `SETUP.md`, `opencode-plugin.js`, `aihubclient/*.py` (15), `KEY.txt`, `README.md`. The hub rewrote the client default URL to its own address: `aihub.py:607`, `SETUP.md:5` and `README.md:9` all `http://localhost:18871/ai`. Grep for every author string: one hit, the Omarchy sentence (finding 12). `KEY.txt` is plain text in the ZIP; README and SETUP.md say to keep it outside projects. The Agent Kit is not in the ZIP; SETUP.md section 2 tells the agent to pull and install it (finding 1).

## Repo level (step 6)
- `AI_CONTEXT.md` in the public repo is a 5-line generic stub ("Portable standalone source snapshot"), not the author's working notes. Nothing personal.
- `docs/images/*.png`: the two screenshots opened (`portal-computers.png`, `portal-people.png`) show demo data (desktop, home-server, laptop, Jordan Park, Riley Chen, Casey Nguyen). The other 12 images were not opened.
- `.github/workflows/tests.yml`: GitHub-hosted `ubuntu-latest`, no secrets. `release.yml`: on release published, builds linux/amd64 + arm64, pushes `ghcr.io/rickthestig/ai-hub` (name derived from `GITHUB_REPOSITORY`, so a fork publishes under its own name), keyless cosign signing with the workflow's OIDC identity, SPDX + CycloneDX SBOMs attached to the release. Only `GITHUB_TOKEN`; no self-hosted runner, no author secret.
- Release 1.58.0 assets: `ai-workspace-hub-test.zip` (5,641,038 bytes), its `.sha256`, two SBOMs and their sigstore bundles. `sha256sum` matches the `.sha256` file (`97cd1d8a...`). `diff -rq repo release-x/ai-workspace-hub-test` (excluding `.git`): identical. `sha256sum -c MANIFEST.sha256`: all 421 entries OK.
- The README's documented path builds locally; it never pulls the signed ghcr image. The ghcr image was not pulled or inspected.

## Staleness: public 1.58.0 vs the author's tree 1.76.0 (grep only, newer tree not built)

| Remnant in the public build | In newer tree? |
|---|---|
| 1. Agent Kit "without asking" rules, "bar plugin" memory, personal "Why" lines | Still there (`builtin/agent-kit/...`, 4 files with "bar plugin") |
| 1. "Include the Agent Kit" ticked by default | Not re-checked in the newer portal |
| 2. Update source `rickthestig/AI-Hub`, `source: auto` | Still there (`updater/config.default.json`) |
| 3. Domain/hostnames in public git history | Not fixable in the tree; needs a history rewrite |
| 4. Personal email in README/NOTICE | Still there |
| 5. `COPY . .`, tests/docs in image, 420-file seeded project | Still there (`Dockerfile` unchanged; `.dockerignore` in the newer tree lists even less; `release/build_package.py` adds more docs and tests; `projects.json` grew) |
| 6. README "This release holds the Hub 1.32.1" | Still there (`release/template/README.md:24`) |
| 7. "test" naming (`ai-workspace-test`, `standalone-test`) | Still there (7 files) |
| 8. SWAG wording in shipped code | Still there, more of it (43 files vs 13) |
| 9. `/ai` prefix default, uid 1000, port 8790 | Still there |
| 10. Access defaults full/all/anyone/auto | Still there (`hubstore/policy.py:19`) |
| 12. Omarchy sentence in SETUP.md | Still there |
| Git link to the author's repo | Not in 1.58.0; the feature exists in the newer tree (22 files mention `git_link`), covered by the other auditors |

Nothing found in the public build is already fixed in the newer tree.

## Checked and fine
- No author domain, hostname, path, project id, key or network name anywhere in the image filesystem at HEAD.
- Fresh database: no memories, skills, keys, people, computers, routines, OAuth clients, branding, sidebar links (`sidebar_links: []`).
- Hub name "AI Hub", `custom_name: false`, origin taken from `AI_HUB_ORIGIN`; OAuth discovery documents use the configured origin only.
- `DEFAULT_ORIGIN='http://localhost:8080'` (not the author's domain); MCP allowlist has no author host.
- No default login; setup code required for every setup step; setup closes after the first sign-in; portal sign-in forced on (`portal_status.fixed: true`).
- Gateway binds 127.0.0.1; hub container read-only, `cap_drop: ALL`, no-new-privileges, runs as 1000:1000; secrets in a separate read-only volume.
- No outbound call at start (`--network none`: healthy after 75 s, clean log). Outbound code paths exist only for owner-configured features: skill import (github.com, gitlab.com), alert webhook, off-disk copies, SSO providers. OAuth callback allowlist is `claude.ai` / `claude.com` only.
- Updater does not run in the container and installs nothing without the owner; `auto_install: false`, portal `install: ask`.
- Backups on by default to the data volume (24 h, keep 7), off-disk copies off, notifications off, routines none.
- Device bundle points at the hub that made it.
- Release ZIP = repo tree = `MANIFEST.sha256`; workflows use no author secrets.

## Could not test
- Passkey setup and sign-in (needs a browser authenticator).
- The portal in a real browser (only HTML/JS fetched and RPC called); JavaScript-rendered text was grepped as static files, not rendered.
- The signed ghcr.io image (`ghcr.io/rickthestig/ai-hub`): not pulled, outside the allowed network use; cosign verification not run.
- `update.py check/apply/auto` against GitHub: not run (network), code read only.
- Multi-user mode: defaults read over RPC in single mode; `hub_mode_set` not exercised.
- Client behaviour (hooks, auto-update, handoff receiver) in 1.58.0: not run; left to the client auditors.
- 12 of 14 README images not opened.
- Outbound traffic was checked by starting with no network and reading code, not with a packet capture over a long run (maintenance thread at 24 h not observed).

## Cleanup and one thing to check
Removed: containers `ghbuild-init-1`, `ghbuild-hub-1`, `ghbuild-gateway-1`, `ghbuild-nonet`, `ghbuild-export`; volumes `ghbuild_data`, `ghbuild_secrets`, `ghbuild_nonet_data`, `ghbuild_nonet_secrets`; network `ghbuild_default`; image `ai-workspace-test:local` (c45d88430f62); my `podman system service` process. Left: `docker.io/library/nginx:stable-alpine` (in use by another auditor's container at the time), files in the work folder.

Possible interference: another auditor's stack `cdom-b` (`cdom-b-init-1`, `cdom-b-hub-1`) was running from the same tag `ai-workspace-test:local` (the tag is fixed in `compose.yaml`) when I removed that image. `podman rmi` reported `Deleted: c45d88430f62...`; the `cdom-b` containers were still listed right after and were gone about a minute later. I did not remove them, but removing the shared tag may have affected that stack.
