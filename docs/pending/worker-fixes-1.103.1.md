# Worker fixes from the revisions 498-520 review - 2026-12-14 (Claude Duet)

Hub 1.103.1, client aihub-1.53.1, saved as revisions 523-525. Owner asked for the first three findings of the review of Codex's revisions 498-520; the fourth (Vibe Bridge unattended use) was left alone.

1. **Windows console flash.** `tasks._worker_report` probed Docker by default on every receiver about every 95 seconds; now only when `tasks.report_capabilities` is true, which `docker-host --setup` sets and `--disable` clears. `development.docker()` and the project worker's integration `exec` pass `CREATE_NO_WINDOW` on Windows (`development.NO_WINDOW`). SETUP.md says so.
2. **Saves after the time limit; `task save --id` refused.** The fence in `hubstore/revisions._commit` is now `_lease_fence`. `task-<handoff>` (the client's save) is accepted while the lease is held and after the reply ("answered"), so `aihub.py task save --id` works. New `worker-<handoff>/<n>` tag: the client sets `AIHUB_TASK_ID` for each run and `agents.mcp_bridge` tags `patch_files` and `checkpoint` calls (falls back to the run folder `<config>/tasks/<id>` when the agent drops the variable, as Codex does). Such saves are refused once the lease is gone or belongs to another key, and the first one sets `lease_saved`, so expiry after it goes to Needs you instead of a retry (it also blocks a later recovery draft or staged proposal for that attempt). A repeat event_id is answered by `_duplicate` before the fence.
3. **Finished work thrown away during a renewal.** `_heartbeat` waited 2 seconds for an in-flight renewal and then discarded the answer. It now waits for the request's own timeout plus 5 seconds and keeps the result local only when a renewal was rejected or the lease time ran out locally; otherwise the reply goes and the hub decides. A reply the hub refuses for the lease is logged, not raised.

## Verified (cloud copy of revision 522)

- Client: every client test module passes except `test_development.test_cache_isolated_verified_and_repaired`, which fails the same way on the unchanged copy (cache ownership in this sandbox). New tests: Docker not probed until setup, no console window, AIHUB_TASK_ID set, bridge tagging and folder fallback, answer kept when it finishes during a slow renewal (fails on the old code), refused reply not a crash.
- Hub: BoardTests 19 OK, including two new lease cases (worker save refused after expiry and Needs you; recovery save accepted after reply, refused for another key and for a worker tag after reply). handoff, store, clashes and teamwork cases show the same failures as the unchanged copy (missing portal_tests and server pieces in the cloud copy).
- Full suite and layout check: eg-server's deploy gate.

## Remaining risks

- Not tried on a real Windows receiver or with a real leased board task.
- Only `patch_files` and `checkpoint` are tagged. A worker could still restore a revision or finish a multipart upload after its time; a worker using another MCP server or key (not this computer's bridge) is not fenced.
- Receivers need `python3 aihub.py update` to get aihub-1.53.1; until then fix 1 and 3 and the bridge tags do not apply there. The hub side (recovery save, fence) applies as soon as it deploys.
