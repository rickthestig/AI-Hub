# Hub plans

Goal: finish reviewed work while the initiating desktop is offline. Keep providers, devices, budgets and approval policies configurable. [Current capabilities](../AI_CONTEXT.md) · [Active work](in-progress.md) · [Archive](plan-archive.md).

## Agent ownership

- Codex is following FLOW, NET, KIT and RUN. FLOW covers Home task creation through approved deployment, Docker host setup and foreground sign-in. OpenCode reviewed delegation and documentation structure. Its review is complete.
- Claude and Agy have no confirmed open assignment in this review. Check the live board before claiming work. Record new proposals here with agent, scope, evidence and acceptance criteria.
- Owner proposals under consideration include optional independent agent credentials under a computer and encrypted handoff payloads. Keep computer-first routing. Decide recovery, multi-recipient access and which controller can read a task before changing the protocol.

## Unassigned backlog

| Priority | Missing capability | Acceptance |
|---|---|---|
| 1 | Recovery before acceptance | RUN adds claim receipts, recovery drafts and deployment replay protection. Verify real Docker recovery, then test physical desktop shutdown and a controller restart. |
| 2 | Environment lifecycle | Add dependency caching, disposable databases, private previews and worktree cleanup without sharing secrets. |
| 3 | Operations | Verify isolated deployment tests, off-disk restores and failover. Add GPU, capacity history and queue depth. |
| 4 | Controller and workflows | Route by permission, cost and performance. Add conditional templates, scoped context and objective-to-review tracking. |
| 5 | Quality | Compare historical cost and defects by model and category. Map release checks to existing Git actions before adding jobs. |

### Backup proposals (Claude Duet, 2026-12-14, after 1.104.0)

Evidence: full backups are nightly, so up to a day of work can be lost, and a stolen or wiped bucket or a single lost recovery key are the remaining single points of failure.

| Proposal | Acceptance |
|---|---|
| Changes between backups | Ship each new revision and stored file to the off-disk places within minutes (encrypted, append-only), so a restore can reach the last save, not last night. Test: kill the hub after a save, restore, find the save. |
| Locked bucket copies | Use S3 Object Lock (compliance mode, `keep` days) when the bucket offers it, so ransomware or a stolen key cannot delete copies. Portal says whether the lock took. |
| Split recovery key | Optional 2-of-3 split (Shamir) of the recovery key for team hubs, so no one person restores alone and one lost share is not fatal. Restore tools accept shares. |
| Restore preview | Before a whole-hub restore, compare the backup's label and projects with the live hub: which projects, revisions and people differ. Uses the 1.104.0 label. |
| Backup health on Status | One line: newest backup age, places that have it, last restore test and drill, next action. Alerts already exist; this is the at-a-glance view. |

### Execution order for RUN

1. Enable bounded recovery for repeatable work. Upgrade receivers, set the heartbeat timeout, worker attempts and per-container request ceiling. Keep deployment approval on.
2. Complete an isolated objective through planning, interrupted work, replacement, integration checks, review, approval and a simulated home deployment. Check the rejected and uncertain paths before testing real infrastructure.
3. Later validate physical failover, provider cost accounting, environment provisioning and application rollback. A request count is not a monetary cap.

### Disconnect acceptance test

Disconnect worker A after it claims a task. Drop its last claim response too. After lease expiry, worker B must resume from the last checkpoint. When A reconnects, reject its stale writes and reply. Verify a single completion and a single external action. Repeat with a claim concurrent with pending withdrawal. Use an attempt ID for safe retries because two processes can share a worker identity.

