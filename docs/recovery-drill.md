# Unattended recovery drill (hub 1.162.0)

The December 20 review (docs/orchestration-roadmap.md, reliability item 5) asked for proof that board work recovers with nobody at the
keyboard. The drill (hubstore/recovery_drill.py) runs one disposable project through the whole path and checks each step:

1. **setup**: a project with a home computer, two worker computers that report their CPUs and memory, a supervisor, and an item that asks
   for a deploy when it is done. The supervisor answers the breakdown with one task, so the item is the task.
2. **claim** and **draft**: the first worker takes the task under a lease and leaves a recovery draft.
3. **shutdown**: the first worker stops checking in; its lease runs out and its claim expires.
4. **fallback** and **resume**: the board offers the task to the second worker, which starts from the first one's draft.
5. **stale_refused**: the first worker comes back and can neither report nor answer.
6. **proposal**, **review_wait** and **approval**: the second worker's change waits; nothing lands or deploys until it is approved.
7. **one_result**: exactly one proposal landed and the project is at revision 1.
8. **deploy_held**, **deploy_once**, **deployed** and **one_action**: one deploy waits for approval, a second approval is refused, the home
   computer takes the one sync, and there is nothing more to take. One external action in all.
9. **work_log**, **replay** and **capacity**: the Work Log shows both attempts (one expired), the replay plan starts from revision 0 with
   the routing records, and the capacity view shows both computers with nothing held.

## Running it

- Portal: Board, Work Log, Tools, **Recovery drill** (owners and admins), then **Run the drill**. Opening it runs nothing. It answers each step with OK or FAILED and a line on what it saw.
- Admin call: `recovery_drill_run(timeout=120)` (audited).
- Shell: `AI_DATA=$(mktemp -d) python -m hubstore.recovery_drill` prints one JSON line.

The drill runs in a separate Python process with a data folder of its own, deleted afterwards. It uses the code the hub is running but never
touches the hub's projects, board, keys or settings, and it makes no network connection. No real computer is involved: the workers and
the home are keys in the drill's own folder, and the deploy is simulated (the home reports it done).

## What it does not prove

- A real receiver's own recovery (reading the draft, writing the change); hub_tests/board_cases.py (the recovered objective test) runs the
  client's project worker against the drill path with a fake model, and `AIHUB_RECOVERY_SMOKE=1` runs it with a real one.
- A real Docker deploy and rollback: see docs/deploy-targets.md and the release safeguards in the roadmap.
