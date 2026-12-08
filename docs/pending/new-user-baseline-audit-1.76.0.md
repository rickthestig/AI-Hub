# New-user baseline audit of hub 1.76.0 (rev 381) and the public 1.58.0 build - 2026-12-07 (funnypc, Claude Code)

Asked by Erek: audit the hub as a new user, single and multi-user, and report what is not set to a user-controllable baseline; also test the Docker build on a user's own domain and the build from the public GitHub repo. This note is the report; the seven auditors' detail files with file and line evidence are in `docs/audits/new-user-baseline-1.76.0/`. Line numbers refer to revision 381: check each finding against the current tree before fixing it. Nothing here is fixed yet.


## The short answer

**Your data does not leak into a new install.** A hub built from the public GitHub repo starts with none of your memories, skills, projects, keys, computers, git link, domain or hostnames, and makes no outbound call at start.

**What a new user does inherit falls into four groups:**

1. **Your domain as a code default, in the raw source only.** `phpwizard.cc` is the fallback origin of the server and the default `--url` of the client. The release build rewrites both; an install from the source tree (`setup.py host` or `domain`) does not, and a client `update` puts your URL back.
2. **Your working habits as fixed rules.** The Agent Kit writes "always auto-backup without asking" into every agent's global rules, the Stop hook uploads every prompt and answer, and neither has a switch.
3. **Defaults that suit one trusted person.** Git links push on every save, deploys run automatically, new keys get everything, board work runs unattended. Almost all have a portal setting, but the starting value is the permissive one and nobody is asked.
4. **Single-user leftovers that a team inherits.** After switching to multi-user, every person reads all hub-wide memories and the whole skill store, and your earlier settings silently override the stricter multi-user defaults.

Separately, **two of the three documented install routes do not complete** at revision 381, and the public repo is 18 versions behind your tree.

## What a stranger actually gets

Which remnants someone inherits depends on the route, so every finding below names it.

| Route | What it is | Rewrites your details? | Works at rev 381? |
|---|---|---|---|
| Public GitHub repo, `start.sh` | The built package, hub 1.58.0 | Yes | Yes: built and started first time |
| `setup.py local` | Builds the package from source, then Docker | Yes | **No**: the package build fails twice |
| `setup.py domain` | Source tree + bundled Caddy gateway | **No** | Yes, after setting two env values |
| `setup.py host` | Source tree, no Docker | **No** | Starts, but its client refuses it |
| Repo-root `compose.yaml` / `start.sh` in the source tree | Your own deployment | **No** | Fails; if forced, runs as `phpwizard.cc` |

The root cause of most owner remnants: removing your details is a step in `release/build_package.py`, not a property of the source. Anything that runs the source directly gets the un-rewritten values.

## 1. Owner remnants

| # | Remnant | Where | Reaches | Control today |
|---|---|---|---|---|
| 1.1 | Server falls back to `https://phpwizard.cc` when `PUBLIC_ORIGIN` is unset: OAuth issuer, passkey ID, MCP allowlist, bundle URL | `hubstore/identity.py:22` | Source routes; package default is `http://localhost:8080` | Env var only |
| 1.2 | Client `setup --url` defaults to `https://phpwizard.cc/ai` | `client/aihub.py:694` | Source routes, via "Download aihub.py" and `aihub.py update` | None; only the device ZIP is rewritten |
| 1.3 | **`aihub.py update` restores your URL** on a bundle-installed client (observed: default flipped from the local hub to yours) | `hubweb/clients.py:21-27` | Source routes | None |
| 1.4 | Package build of the same download button points at `http://localhost:8080/ai` whatever the hub's real address is | package client | Package on a real domain | None |
| 1.5 | Bundle `SETUP.md` tells the agent to `init ai-hub-agent-kit-24db41` "with no extra approval"; that id exists only on your hub. Example target is `eg-server` | `client/SETUP.md` | Source routes; package leaves a broken `--to the home server` | None |
| 1.6 | Repo-root `compose.yaml`: `PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub`, network `server_default`, SWAG token file | `compose.yaml` | Source tree | Edit the file |
| 1.7 | Your deployment and notes in the tree and in the `domain` image: `AI_CONTEXT.md`, `docs/history.md`, 75 `docs/pending/*` notes including the security audit, `deploy/home-deploy.py` (`/home/eg/server`, `ai-workspace-hub-6e1994`), `deploy/aihub-compose.service`, README "Deployment" | several | Source routes | None (not in the package) |
| 1.8 | Self-update source is `rickthestig/AI-Hub`; default follows new commits, not only releases | `updater/config.default.json:2` | All routes | `update.json` on the hub computer only |
| 1.9 | Your Gmail address and name in `NOTICE.md` and the package README, copied into every hub's seeded project | `NOTICE.md:12` | All routes | By design; listed for completeness |
| 1.10 | Public git history still contains `PHPWIZARD / AI`, `CRINGEUS` and `eg-server` in older commits; HEAD is clean | repo history | Anyone who clones | Rewrite history or accept |
| 1.11 | SWAG wording in runtime messages, portal text and docs (13 files in 1.58.0, 43 in your tree); "mako on Omarchy" in SETUP.md; sidebar "Server monitor → /fleet/" link | several | All routes | None |
| 1.12 | Board form pre-filled with `opencode` / "deepseek flash free"; price list seeded with Claude models only | board, usage | All routes | Portal, after the fact |
| 1.13 | README says the release is 1.32.1 / aihub-1.18.2; the artifact is 1.58.0 / aihub-1.25.0 | `release/template/README.md:24` | Package | — |

1.2 and 1.3 are the ones to fix first. From the code, a new user who updates and then runs a bare `aihub.py setup` sends their hostname, OS user name and device fingerprint to your hub. That last step was traced, not run, to avoid contacting your server.

The build's leak guard checks `phpwizard`, `/home/eg/`, `/mnt/files` and the kit project id. It does not check `server_default`, `swag`, `6e1994`, `rickthestig`, your name or your address.

## 2. Behaviour that acts for the user

The first table is your "auto-merge to git" question in its real form.

### Git, deploys and other outside systems

| Action | Default on a fresh hub | Scope | Control |
|---|---|---|---|
| Git link: what the owner's saves do | **Commit** | Per link | Portal, only after linking |
| Git link: when commits are pushed | **On each save** | Per link | Portal, only after linking |
| Git link: other people's saves | Propose (pull request) | Per link | Portal |
| Pull request merge | Never automatic; needs Approve with a fresh sign-in | — | — |
| Merge with failing or missing checks | Allowed on a single-user hub (`ci_to_merge` off, `no_ci='allow'`) | Per link | Portal |
| Commit author | `AI Hub <ai-hub@users.noreply.invalid>`; on a multi-user hub **each person's sign-in email** | Per link / none | Name settable; the email rule has no setting |
| Home-device deploy after a save | **Auto** | Hub-wide and per project | Portal; multi-user adds approval for other people's saves |
| Tracker link: start work from a labelled issue | Runs without a yes and posts the result back | Per link, opt-in | Portal |
| Hub self-update | Nothing runs unless the user installs a timer; then asks before installing; stops on conflicts | Hub computer | `update.json` |
| Alerts, webhooks, routines, off-disk copies | Off or empty, nothing pre-filled | — | Portal / env |

In the test, linking a project committed the hub-only file to `main` and imported the Git-only file on the first tick, with no preview. The Link form sends no settings (`static/js/git-link.js:47-50`) and pre-fills the branch with `main`, so "ask me first" cannot be chosen before the first push. This is a direct push, not a merge.

### On the user's own computer

| Action | Default | Control |
|---|---|---|
| Stop hook pushes a checkpoint every turn, with the full prompt and the agent's last answer | On | **None.** A test prompt containing a password was stored on the hub verbatim |
| Status report: 200 characters of each prompt, 4000 of each answer, to the Agents page | On | **None** |
| Token counts per turn and Claude "usage left" meters reported | On | **None** |
| Conversation titles uploaded | On | Config |
| Portal-triggered transcript backfill: 400 days, including folders never enrolled | Allowed | Config |
| Portal update request: every running receiver installs client code from the hub and reruns the kit installer | Accepted | Hand-edit `agent.json` (`remote_update: false`) or `update --pin` |
| Portal sets a computer's handoff mode to `auto` | Accepted, no client-side refusal (traced) | None on the client |
| Board work runs an agent unattended with edit permission | On (`running: true`, `ask_first: false`); inert until a roster agent is added | Portal |
| Agent Kit rules written into global `CLAUDE.md` / `AGENTS.md` / Copilot instructions | One fixed profile; `update` overwrites edits; bundle checkbox ticked by default | None |
| Enrollment sends hostname, OS user, platform, installed agents and models | On | None |

The kit's rules are yours: "Always auto-backup … without asking", "Don't ask first", plus three feedback memories with their history ("not a bar plugin … the user corrected it"). A package hub seeds the kit as a built-in project and there is no setting to skip that.

Clean on a new computer: handoffs `notify`, tasks `ask`, headless off, client auto-update off, empty switch chain, no kit project. Your own `"handoffs": "auto"` and `kit_project` are settings you chose, not inherited defaults.

### Access defaults

`hubstore/policy.py:19-20`: new keys full access on all projects, connected apps the same, apps may send work, anyone publishes skills, deploys auto, no guardrail limits, review and removal guard off, new projects unprotected. All are portal settings; first-run setup asks about none of them. A 20-second-old key deleted files, restored a revision, wrote a hub-wide memory and published a skill.

## 3. Multi-user: what a team inherits from a single-user hub

Run on a fresh 1.76.0 hub with an owner, a maintainer, a member, a viewer and a stranger arriving through a fake identity provider.

| # | Finding | Severity | Control |
|---|---|---|---|
| 3.1 | **Hub-wide memories reach everyone.** A viewer in zero projects reads all of them through `memory_search`, `memory_find` and `brief_me`, and the hub's instructions tell every agent to fetch them | High | None; no warning at the switch |
| 3.2 | **The whole skill store is readable by every person**, full text and files | High | None; no read scope |
| 3.3 | **A hub-wide maintainer bypasses content review.** One deleted the owner's hub-wide memory and published a new version of the owner's skill, which the owner's key then received | High | The multi default `others` exempts maintainers |
| 3.4 | **Single-user settings carry over.** `locks: off` and `merge_saves: never` stayed in force over the multi default `enforce`; a member overwrote a locked file | Medium | Portal, but silent |
| 3.5 | Access defaults in section 2 are not tightened by the switch; people's keys never expire | Medium | Portal |
| 3.6 | Adding someone to an old project exposes its history: checkpoint prompts, handoff notes, board, scratchpad, your key labels. A viewer also gets the whole people directory | Medium | None |
| 3.7 | One hard-wired owner with no person record: any personless key is the owner and reaches every project, audited as `web` | Medium | None |
| 3.8 | First single sign-on reset a hand-set maintainer to the provider's default viewer | Medium | `sync` on by default |
| 3.9 | Without an identity provider, team members exist only as keys the owner mints and can see | Medium | None |
| 3.10 | Held work waits silently: alerts off, approvals go to the owner only | Medium | Portal |
| 3.11 | Agent-facing text assumes one user ("the user's preferences, their computers"); all 59 tools listed to a viewer | Medium | Code constant |

On your live hub, 3.1 would hand new members your public profiles, machine paths, hardware plans and standing coding rules. Your live hub is also the case in 3.4: `locks` and `lock_minutes` are your own settings and would carry over.

Holds as it should: project isolation before membership, computers and keys lists limited to your own, work sent only to your own computers, deploys to someone else's computer held, lock breaking owner-only, core offboarding, and a reversible mode switch.

## 4. Docker and the user's own domain

**Once `PUBLIC_ORIGIN` is set, the hub is clean on a user's domain.** Four shapes ran end to end on stand-in names:

| Shape | Result |
|---|---|
| Own hostname through the bundled Caddy (`hub.newuser.test`) | Works |
| `/ai` of an existing site behind the user's own proxy (`www.existing-site.test`) | Works |
| Domain root (`PUBLIC_PREFIX` empty) | Works |
| `/tools/hub` of an existing site | Works |

In each, first-run setup, password and authenticator sign-in, cookies, redirects, content security policy, all OAuth discovery documents, the passkey ID, the device ZIP, the device API, MCP and the OAuth connector flow named the user's origin. `phpwizard.cc` as a Host was refused with 421.

What gets in a newcomer's way:

| # | Finding | Severity |
|---|---|---|
| 4.1 | `setup.py local` cannot build: `option_local.py` omits `--images`, 19 README images are missing from the source, and `/home/eg/secret` in `hub_tests/conversations_cases.py:61` trips the build's own guard | High |
| 4.2 | Repo-root `compose.yaml` and `start.sh` are your deployment (1.6). `docker compose up` fails on `server_default`, then `start.sh` fails with "no such service: init" | High |
| 4.3 | `/ai` is fixed unless the user hand-writes a gateway. `PUBLIC_PREFIX` works, but neither compose file passes it and `/ai` is literal 25, 8 and 31 times in the three proxy templates | Medium |
| 4.4 | The only template for "part of an existing site" is your SWAG file; the package README gives it one sentence | Medium |
| 4.5 | Behind the user's own proxy, the package's nginx gateway records every sign-in under one address: five wrong passwords from anyone locked everyone out for 600 s | Medium |
| 4.6 | Only Claude's OAuth callbacks are built in; `AI_OAUTH_REDIRECTS` is an env var neither compose file passes | Medium |
| 4.7 | `domain` and `local` build different hubs: the `domain` image carries your notes, has no git and seeds no built-in projects | Medium |
| 4.8 | Changing domain later is undocumented. Password, sessions, device keys and OAuth tokens survive; enrolled clients' saved URL and connector URLs do not; passkeys stop working (from the code) | Medium |
| 4.9 | A proxy that forwards a different Host (LAN IP, `host:443`) gets `421 Invalid Host header` on MCP only; undocumented. The Caddyfile comment about the allowlist "naming the production domain" is stale | Low |
| 4.10 | uid 1000 and data-folder ownership are fixed; port 8790 fixed | Low |
| 4.11 | Host install: database and backups are world-readable and hold the authenticator secret in clear | Medium |
| 4.12 | Host install hands out a client that refuses `http://localhost` ("HTTPS URL required"); the package allows loopback only, so a LAN http hub still fails | High for that route |

The public image is a plain `COPY . .`: 421 files and 282 MB including tests, CI workflows and 4.2 MB of screenshots, 420 of which are also seeded into the database.

**Not proven without a real domain:** Let's Encrypt issuance on ports 80 and 443, passkeys in a real browser, and a real Claude connector. Your spare domain would close exactly those three.

## 5. Public repo versus your tree

- The public repo is at **1.58.0**; your tree is at **1.76.0**. A new user downloading today gets no git link, no board and no multi-user teamwork fixes from the last 18 versions.
- **Nothing found in the public build is fixed in the newer tree.** The kit rules, update source, image contents, stale README line, `/ai` prefix and price list are all still there.
- Your live hub's git link to that repo shows Git 382 revisions behind and 129 files in conflict, which is why the two have drifted.
- Fine in the public repo: its `AI_CONTEXT.md` is a five-line stub, workflows use GitHub-hosted runners with keyless signing, the release ZIP matches the repo tree and all 421 manifest entries verify.

## Suggested baseline, in order

1. **Make the source neutral, not the build.** Default origin `http://localhost:8080`, client `--url` required or taken from the bundle, kit project id resolved at run time. That closes 1.1 to 1.5 on every route.
2. **Ask at the point of action.** Git link form: choose commit / propose / ask, and push timing, before linking, with a preview of the first sync. First-run setup: one page for key access, deploys and review.
3. **Give the kit and hooks a profile.** At least "ask before saving" beside "save without asking", and switches for prompt upload, status text and usage reporting.
4. **Gate the multi-user switch.** Show what becomes shared (hub-wide memories, skills, project history), reset teamwork settings to the multi defaults unless confirmed, and add a read scope for memories and skills.
5. **Fix the install routes.** The `local` build, the repo-root compose file, the http refusal on the host route, and one documented reverse-proxy recipe with `PUBLIC_PREFIX` wired through.
6. **Widen the leak guard** to `server_default`, `swag`, `6e1994`, `rickthestig`, your name and address, and run it against the source tree too.

## Limits of this audit

- **Not tested anywhere:** passkeys, the portal rendered in a browser, Windows and macOS paths, real agent CLIs, a real GitHub or CI run (the hub's in-process fake forge was used), real identity providers, alert delivery, rootful Docker (rootless podman with the compose plugin was used).
- **Traced in code, not run:** the bare `setup` that would contact your hub, the sign-in email as commit author, portal-set `auto` handoffs, board background runs.
- **Changes made to proceed, in copies only:** `tls internal` in the Caddyfile, stub README images, one test-fixture path, the build guard downgraded to a print for inspection.
- Two container auditors shared an image tag; one removed it while the other's last stack was up. The affected auditor had already recorded its results and skipped two smaller runs (a bind-mounted data folder, and the client against the stand-in hubs).
- About 570 module-level constants were counted, not reviewed one by one.

## Detail files

`docs/audits/new-user-baseline-1.76.0/static-sweep.md` (includes the full tunables table), `single-user.md` (settings and background-jobs tables), `multi-user.md`, `git-deploy.md` (table of every automatic action), `client-side.md` (per-device state files and what each installer writes), `container-domain.md`, `github-build.md`.
