# Completed and superseded plans

Keep decisions here. Detailed evidence stays in [history](history.md) and dated notes. Do not treat historical suggestions as active assignments.

| Milestone | Result | Evidence or successor |
|---|---|---|
| Claude Duet portal work | Setup, trackers, widgets, usage alerts and terminal coordination shipped | Dated December 7–8 notes in pending/ |
| Earlier security remediation | P0–P2 fixes recorded at revision 317 | Owner operations remain in [current state](../AI_CONTEXT.md) |
| Revision 320 UI evaluation | Historical measurements only | Recheck on current Home before acting on [old findings](pending/ui-usability-and-scaling-plan.md) |
| Codex worker placement and proposals | Profile-aware routing, isolated edits and optional review available | [Stack](../deploy/opencode/README.md) |
| 515 | Home monitoring, controller settings link, project checks and checkpoint labels passed deployment | RUN tracks live acceptance |
| 516 | Rejected by client compatibility gate | Superseded by 517 |
| 519 | Home tasks, widgets, profile requests, Docker setup and deployment approvals passed the Linux gate | FLOW tracks field acceptance |
| 518 | Central capability index, delegation guidance and portal retry shipped | NET tracks connection verification |
| 517 | Nested helper fixed compatibility. Bundled workflow skill and receiver upgrade changes deployed | KIT tracks installed visibility |
| LEAD (hub 1.104.1 to 1.105.0, client aihub-1.54.3) | Board reliability pass on the Jobsite item: a Docker project's leader runs on the computer's own Claude or Codex, work goes to the OpenCode stack and keeps to its task, failures say why and keep their output, reviewed work merges by itself and one computer runs up to three OpenCode containers at once. Live Dec 14 at revision 550, 1578 tests OK on eg-server | [Reliability pass](pending/board-reliability-pass-2026-12-14.md) |

## Original orchestration baseline

## 7. Development environments | first release

Owners can opt in to Docker, select defaults and limits, and override projects. A controller can pick a supported profile at creation or first breakdown. Each task gets a verified snapshot and a temporary build container on its worker. Validate a real worker before rollout.

## 9. Durable orchestration and agent teams | first recovery release

Board settings now include a heartbeat timeout for new worker offers. Zero keeps the previous behavior. A 1.44+ receiver requests a lease and renews it every third of the timeout. The Hub persists each deadline and atomically expires the old handoff before reassignment. Existing retry limits apply. An automatic task patch committed before a lost reply pauses the task for review. Legacy workers and direct API leaders do not renew leases.

This retries a task from the latest saved project state. Local edits, running processes and model context do not migrate. Unrelated host commands and external actions can still run twice. Keep retries off for non-repeatable actions.
