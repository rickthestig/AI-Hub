# New-user baseline audit: triage against hub 1.81.0 (rev 391) - 2026-12-08 (Claude Duet)

Checks every finding of `docs/pending/new-user-baseline-audit-1.76.0.md` (run on rev 381, hub 1.76.0) against the current tree. Method: `diff_revisions 381..391` (551 files unchanged; the changed ones were read as diffs), then the code each finding names was read at rev 391. Read and plan only: nothing here is fixed. Rev 392 (1.82.0, approvals on the front page) touches none of the files these findings name. Rounds A and B below are being built now and will save after the README refresh.

## Result in one line

**None of the findings is fixed.** Two moved: the live Git link now has 0 conflicts (was 129) and the pending-notes pile is smaller. Two new items arrived with 1.78.0 to 1.81.0.

## Still holds (code unchanged since rev 381 unless noted)

### 1. Owner remnants
| # | Holds? | Evidence at rev 391 |
|---|---|---|
| 1.1 | Yes | `hubstore/identity.py` unchanged: `DEFAULT_ORIGIN='https://phpwizard.cc'` |
| 1.2 | Yes | `client/aihub.py` changed only its CLIENT line (aihub-1.34.0); `setup --url` still defaults to `https://phpwizard.cc/ai` |
| 1.3 | Yes | `hubweb/clients.py` unchanged: `aihub.py update` still restores the un-rewritten client |
| 1.4 | Yes | package client and `release/build_package.py` rewrite unchanged |
| 1.5 | Yes | `client/SETUP.md` changed in rev 390 (task save, out-of-usage section) but still names `ai-hub-agent-kit-24db41` |
| 1.6 | Yes | `compose.yaml` unchanged (`PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub`, `server_default`) |
| 1.7 | Yes, smaller | 31 `docs/pending/*` notes (was 75; the ai-context notes were merged); `security-audit-1.38.1.md` still there; this audit added 8 more files; `deploy/home-deploy.py`, `deploy/aihub-compose.service`, `AI_CONTEXT.md` still Erek's |
| 1.8 | Yes | `updater/config.default.json` unchanged |
| 1.9 | Yes (by design) | `NOTICE.md` unchanged |
| 1.10 | Yes | public history not rewritten |
| 1.11 | Yes | no change touched the SWAG wording, SETUP.md mako line or the sidebar link |
| 1.12 | Yes | `hubstore/board.py` CONTROLLER still `agent='opencode'`, `computer_model='deepseek flash free'` |
| 1.13 | Yes | `release/template/README.md` unchanged |
| Leak guard (6) | Yes | `build_package.py` changed only to read `AI_SOURCE_REVISION`; guard list unchanged |

### 2. Behaviour that acts for the user
| Finding | Holds? | Evidence |
|---|---|---|
| Git link starts at owner=commit, push=each_save; Link form sends no settings and pre-fills `main` | Yes | `GL_DEFAULTS` unchanged apart from new `push_by='version'`, `version_file=''`; the Link button code is unchanged. 1.81.0 only renamed the choices ("Save on the hub (Git gets them as commits)", "Pull request only (nothing saved on the hub)", "No saves at all") and added "ask once for each version", which applies only once push is set to ask |
| Merge with failing or missing checks allowed on a single-user hub | Yes | `ci_to_merge=None`, `no_ci='allow'` unchanged |
| Commit author is each person's sign-in email on a multi-user hub | Yes | unchanged |
| Home-device deploy auto | Yes | `hubstore/policy.py` DEFAULTS `deploys='auto'` |
| Access defaults: new keys full on all projects, apps the same, apps may send, anyone publishes skills, no protection | Yes | `hubstore/policy.py` DEFAULTS unchanged; first-run setup unchanged |
| Board runs unattended | Yes | `board.py` DEFAULTS `running=True`, `ask_first=False`, `any_agent=True` |
| Agent Kit: one fixed "without asking" rules profile; update overwrites | Yes | `builtin/agent-kit/*` unchanged |
| Stop hook uploads every prompt and answer; status text; token and usage-left reports; no switch | Yes | client modules for these unchanged |
| Portal update request, portal-set auto handoffs, backfill, enrollment details | Yes | unchanged |

### 3. Multi-user
3.1 to 3.10 hold: `hubstore/memory.py`, `skills.py`, `reviews.py`, `review_rules.py`, `teamwork.py`, `modes.py`, `sso.py`, `users.py` are unchanged since rev 381. 3.11 holds: the hub's MCP instructions still say "their preferences, their computers".

Useful precedent: the weekly memory check (1.80.0) already scopes each person to the memories they may change, and hub-wide ones only for a hub-wide maintainer. The read scope for 3.1 can reuse that rule.

### 4. Docker and own domain
4.1 to 4.12 hold: `compose.yaml`, `compose.standalone.yaml`, `deploy/*` (setup options, Caddyfile, nginx and SWAG templates, host files), `setup.py`, `hub_tests/conversations_cases.py` and `device_bundle.py` are unchanged.

### 5. Public repo versus the tree
Changed since the audit: the live Git link to `rickthestig/AI-Hub` now shows **0 conflicts** (was 129), still never synced (391 revisions behind), push set to ask first, and an offer for **version 1.81.0** is due. The public repo is still behind (1.58.0 per memory, not re-checked on GitHub). Everything the audit found in the public build is still in the tree, so syncing does not fix any of it.

## New since the audit
- **N1. Release on push ships in the package template** (`release/template/.github/workflows/build-and-release.yml`, 1.78.0). Anyone who keeps the package in a GitHub repo gets a public release and a signed ghcr.io image the first time they push a new VERSION to main. Medium. Erek asked for this on his repo; whether new users inherit it on is his call (D5).
- **N2. Out-of-usage reports** (`usage_limit_hit`, 1.81.0): the model switch reports by itself when an agent runs out, with no switch. Folds into the reporting finding in section 2.
- The weekly memory check (1.80.0) starts **off**: baseline-friendly, no action.

## Proposed fix order (highest severity first)
Each round is one build, saved in the hub's queue order. Rounds A and B need no decision.

1. **Round A, High: neutral source.** 1.2 and 1.3 first (a fresh client that updates and runs a bare `setup` contacts Erek's hub), then 1.1 (`DEFAULT_ORIGIN` to `http://localhost:8080`), 1.4 (download points at the hub's own origin), 1.5 (kit id resolved at run time), and the wider leak guard run on the source tree too (6, 1.13).
2. **Round B, High: install routes.** 4.1 (`setup.py local` build: `--images`, missing README images, fixture path), 4.12 (host client refuses http on loopback and LAN), 4.3 (`PUBLIC_PREFIX` through both compose files and templates), 4.6, 4.5.
3. **Round C, High: multi-user switch** (after D3). Read scope for hub-wide memories and skills (3.1, 3.2), content review for hub-wide maintainers (3.3), what the switch resets (3.4, 3.5).
4. **Round D, Medium: ask at the point of action** (after D1, D2, D4). Git link form chooses commit or propose and push timing before the first sync, with a preview; one first-run page for key access, deploys and review; kit profiles and switches for prompt upload, status text and usage reports; board ask-first.
5. **Round E, Medium and Low.** 3.6 to 3.11, 4.2 and 1.6 (after D7), 4.4, 4.7 to 4.11, 1.7, 1.8 (after D6), 1.11, 1.12, N1 (after D5).

## Decisions for Erek (proposed, not picked)
- **D1. Git link defaults for a new link.** (a) Keep commit plus push on each save, and make the Link form show both before the first sync with a preview; or (b) start new links at "Ask me after it passes" (your own setting today), still asked in the form. Either way your current link keeps its settings.
- **D2. Access defaults on a fresh hub.** (a) Keep today's open defaults and ask on one first-run page; or (b) start stricter (new keys write-only on granted projects, apps may not send work, deploys need approval, skills published by the portal only), also shown on that page.
- **D3. The multi-user switch.** Who reads hub-wide memories and the skill store (everyone, members of at least one project, or hub-wide maintainers only); whether hub-wide maintainers go through content review; whether the switch resets locks and save merging to the multi-user defaults or asks.
- **D4. Agent Kit and hooks for new installs.** Default rules profile "ask before saving" or "save without asking"; prompt and answer upload on or off by default. Your computers keep what they have.
- **D5. Release on push in the package.** Ship it on, off, or off with a one-line way to turn it on.
- **D6. Self-update source default.** Follow new commits (today) or releases only.
- **D7. Repo-root `compose.yaml` and `start.sh`.** Move your deployment under `deploy/` and put a neutral compose file at the root (your home deploy would need its path updated), or keep them and fix only the docs.
- **D8. Public git history (1.10).** Rewrite to drop the old hostnames, or accept it.

## Limits
- Read from the code at rev 391; nothing was run. Findings the audit traced but did not run stay untested.
- The public GitHub repo was not re-read; its version comes from the hub's memory.
