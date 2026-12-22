# Completed and superseded plans

## December 2026 delivery notes

Archived by Codex on 2026-12-21. The first maintenance review shipped in revision 869. Its deployment ran 2,154 tests with 15 skipped and zero failures, 30 deployment tests and 394 layout views. The admin-only preview still needs a signed-in portal check. These are historical summaries. Follow the [current sequence](orchestration-roadmap.md#next-delivery-sequence) for unfinished work and successors.

MAINT (Codex, Dec 21). Opt-in maintenance reviews summarize recorded checks, dependency scans and README status. Owners can request a plan from the latest report. Next evaluate scheduled execution of approved project checks and track repair outcomes.

HOLDS (Codex, Dec 20). Optional monthly USD holds cover concurrent board sends and active assignments. Each scope uses a fixed owner estimate. Next reconcile delayed usage against individual attempts.

BUDGET (Codex, Dec 20). Monthly USD routing limits are opt-in for the hub and individual projects. Fresh checks before board dispatch include retries and reviews. Existing budget alerts remain independent. See HOLDS for concurrent assignments and remaining reconciliation work.

PLAN (Codex, Dec 20). Opt-in generation of milestone drafts through existing controller routing. Recipe flows now finish when recovery depends on a blocked step. Failed runs offer a reviewable controller brief for unresolved tasks. Optional per-flow agent step caps count all branches before dispatch. Next compare outcomes with forecasts and track actual spend across retries. Never silently start a proposed revision.

FORECAST (Codex, Dec 20). Added historical medians and conditional release gate suggestions. Next measure prediction error before using estimates to guide budgets. Keep draft planning separate from execution.

MILESTONES (Codex, 2026-12-20). Reuse recipe flows for durable project milestones. Manual scenario estimates come first. Follow with measured cost coverage, per-size runtime estimates, and controller-proposed plans requiring owner review.

OBJECTIVES (Codex, Dec 20). Project progress now builds on persistent board items. A manual preflight checks current availability for a sample size. Future simulation should include predicted task count, time and cost ranges with evidence and confidence.

NAVUX (Codex, Dec 20). Personal navigation and direct project shortcuts reuse the existing route system. Continue with persistent project objectives, milestone checks and simulation before dispatch. Keep preferences separate from authorization.

DECISIONS (Codex, Dec 20). First Home decision groups and recent-project shortcuts implemented. Next unify navigation without replacing saved routes, then preserve project context across tasks and reviews.

## 2026-12-15 - Codex, local implementation against 682

Added manifest suggestions and opt-in review for Docker OpenCode proposals. Reused the existing integration preview and project environment settings. See ENV / REVIEW for rollout and remaining work.

Keep decisions here. Detailed evidence stays in [history](history.md) and dated notes. Do not treat historical suggestions as active assignments.

| Milestone | Result | Evidence or successor |
|---|---|---|
| Claude Duet portal work | Setup, trackers, widgets, usage alerts and terminal coordination shipped | Dated December 7–8 notes in pending/ |
| Earlier security remediation | P0–P2 fixes recorded at revision 317 | Owner operations remain in [current state](../AI_CONTEXT.md) |
| Revision 320 UI evaluation | Historical measurements only | Recheck on current Home before acting on [old findings](history.md) |
| Codex worker placement and proposals | Profile-aware routing, isolated edits and optional review available | [Stack](../deploy/opencode/README.md) |
| 515 | Home monitoring, controller settings link, project checks and checkpoint labels passed deployment | RUN tracks live acceptance |
| 516 | Rejected by client compatibility gate | Superseded by 517 |
| 519 | Home tasks, widgets, profile requests, Docker setup and deployment approvals passed the Linux gate | FLOW tracks field acceptance |
| 518 | Central capability index, delegation guidance and portal retry shipped | NET tracks connection verification |
| 517 | Nested helper fixed compatibility. Bundled workflow skill and receiver upgrade changes deployed | KIT tracks installed visibility |
| OCSTART (client aihub-1.55.1) | A board attempt whose OpenCode stack won't start now says why: compose's own words, the container states and their last log lines, cleaned of secrets, on the board and in failed-run/stack-startup.log. It showed the cause: the rebuilt worker image's start.mjs was unreadable by the worker's user; the Dockerfile now sets its mode. Saved Dec 15 | [Startup error](history.md) |
| LEAD (hub 1.104.1 to 1.105.0, client aihub-1.54.3) | Board reliability pass on the Jobsite item: a Docker project's leader runs on the computer's own Claude or Codex, work goes to the OpenCode stack and keeps to its task, failures say why and keep their output, reviewed work merges by itself and one computer runs up to three OpenCode containers at once. Live Dec 14 at revision 550, 1578 tests OK on eg-server | [Reliability pass](history.md) |
| LESSONS (hub 1.119.0, client unchanged aihub-1.57.0) | Lessons from reviews: fixes that board reviews and Send back to fix keep asking for become offers in Board, Lessons and Approvals, kept as a project or hub-wide memory or a line in a skill, or dropped; kept memory lessons are named in board work and review prompts; nothing is kept by itself unless Keep by themselves is turned on. Saved Dec 15 as revisions 628-631; live at revision 632 (Teams chat test fix), 1708 tests OK, 14 skipped, on eg-server | [Lessons loop](history.md) |
| IMPACT (hub 1.124.0, client unchanged aihub-1.60.0) | Impact map across projects: when a package a project publishes, a file copied into other projects, an outside library (new major version) or a declared API changes in one project, the other projects that use it get a flag on their Overview (Impact map, with Checked, Drop and Check on the board), in impact_map and impact_check, brief_me, the live start page, the alerts list and the Impact map alert; shown only to keys and people who may read both projects. Saved and live Dec 15 as revision 643, 1743 tests OK, 14 skipped, layout check 370 views, on eg-server | [Impact map](history.md) |
| DEMO (hub 1.125.0, client unchanged aihub-1.60.0) | Try-it demo hub: AI_DEMO=1 (deploy/demo/compose.yaml, 127.0.0.1:8791 only) starts only in its own marked folder, seeds three sample projects, lets visitors without a key use the portal with a list of safe calls and write caps, blocks connections out, runs no outside jobs and resets its folder every night. Making it public is the owner's decision (docs/demo-hub.md). Saved as revisions 646 and 647, live Dec 15, 1753 tests OK, 14 skipped, layout check 370 views, on eg-server | [Demo hub](history.md) |
| DETECT (hub 1.126.0, client unchanged aihub-1.60.0) | Detection rules: rules read the audit trail in the background and open reviewable cases (many deletes, a key from another computer or a new network, an old key still in use, refused bursts, a secret refused, a legal hold touched, many reads, own rules by operation name); acknowledge, close with a note and mute; alerts (event Detections), webhook detection.opened, Status line, compliance entry; portal only, owners and security admins act, auditors read. Saved Dec 15 as revisions 651-654, live at revision 654, 1769 tests OK, 14 skipped, on eg-server | [Detections](history.md) |
| FLIGHT (hub 1.127.0, client unchanged aihub-1.60.0) | Agent flight recorder: an encrypted (data key when encryption at rest is on, else the seal key), hash-chained record of what each agent did (calls, saves with agent, model and computer, handoffs, board work, Agents now changes, results), read in the background from the audit trail and board; timeline by agent, computer, project, task or session in Settings, Security, Flight recorder; chain check; JSON and CSV evidence exports; a detection case's window with Export as evidence; legal holds stop pruning and retention applies otherwise; project and person exports include it; on multi-user hubs a person's page shows only their own agents. Saved Dec 15 as revisions 658-662, live at revision 662, 1788 tests OK, 14 skipped, on eg-server | [Flight recorder](history.md) |
| PROV (hub 1.128.0, client aihub-1.61.0) | Signed provenance: every save gets a record (key, agent and person as the hub verified them; model, computer and session as reported; files changed) signed by the hub's own Ed25519 key and chained per project; computers on client aihub-1.61.0 register signing keys (the computer and each agent) and sign their save requests, and the record says whether that checked out; version and file history show a Signed mark and a Provenance pop-up (Check the chain, Export as evidence that checks with `ssh-keygen -Y verify`); Settings, Security, Signed provenance (hub keys, computers' keys, Require signed saves, off by default); a person's page lists their own signed saves. Saved Dec 15 as revisions 666-670 plus 672 (the portal script left out of part 3), live at revision 672, 1806 tests OK, 14 skipped, on eg-server | [Signed provenance](history.md) |
| POLICY (hub 1.129.0, client unchanged aihub-1.61.0) | Policy as code: Settings, Security, Policy as code exports the hub's rules (guardrails, approvals, access, internet allow lists, retention, Require signed saves, detections and the like) as one JSON file; a file (pasted, opened or kept in a project at a revision) gets a dry run of what the new rules would have held over recent days; a load is admin only, needs a fresh sign-in, is audited, goes in whole or not at all, and is kept as a numbered version. Saved Dec 15 as revisions 675-677 plus 679 (a test that assumed no other project kept its own rules), live at revision 679, 1822 tests OK, 14 skipped, on eg-server | [Policy as code](history.md) |

## Original orchestration baseline

## 7. Development environments | first release

Owners can opt in to Docker, select defaults and limits, and override projects. A controller can pick a supported profile at creation or first breakdown. Each task gets a verified snapshot and a temporary build container on its worker. Validate a real worker before rollout.

## 9. Durable orchestration and agent teams | first recovery release

Board settings now include a heartbeat timeout for new worker offers. Zero keeps the previous behavior. A 1.44+ receiver requests a lease and renews it every third of the timeout. The Hub persists each deadline and atomically expires the old handoff before reassignment. Existing retry limits apply. An automatic task patch committed before a lost reply pauses the task for review. Legacy workers and direct API leaders do not renew leases.

This retries a task from the latest saved project state. Local edits, running processes and model context do not migrate. Unrelated host commands and external actions can still run twice. Keep retries off for non-repeatable actions.
