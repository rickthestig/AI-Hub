# Live demonstration on the always-on host (RUN-LIVE)

Hub 1.172.0 with client aihub-1.87.0. Priority 4 of the [next delivery sequence](orchestration-roadmap.md#next-delivery-sequence).

The roadmap's first demonstration, run for real on one Docker computer you pick, while your desktop is off. It shows that an approved
scheduled test on that computer catches a regression, that the hub carries a repair to one verified proposal, and that a dropped reply and
restarts of the receiver or the hub change nothing. It ends with one decision for you in Approvals.

## What it touches

Only things it makes for itself, all removed by **Clean up**:

- a project of its own, "RUN-LIVE demonstration …", with `calc.py` and `test_calc.py`; revision 2 breaks `add`;
- a key of its own, "RUN-LIVE drill …", which proposes the fix (no agent, no model, no provider call);
- a scheduled test of that project, check `aihub-drill`, on the computer you pick, with repairs on (one patch).

Nothing deploys: the project has no home computer. Approving the change lands it in the disposable project only.

## Before you start

On the computer (Docker installed, on all the time):

1. `aihub.py update` to client aihub-1.87.0.
2. Add `"allow_drills": true` to its agent.json and restart the receiver. Without it the computer refuses demonstration runs.

The drill check runs `python3 -m unittest -q` in a container of the image you give (default `python:3.12-slim`), without network, with no
socket or secrets, in a temporary folder. The project need not be installed on the computer.

## Running it

Board, Work Log, **Live demonstration**: pick the computer, keep or change the image, press **Start the demonstration**. Pressing Start is
your approval of the demonstration's scheduled test. Then it moves on by itself (the board's background look, about once a minute):

| Step | What is checked |
| --- | --- |
| A disposable project with a regression | Revision 1 works, revision 2 breaks `add`. |
| An approved scheduled test on the host | The run is sent at once with Run now. |
| The scheduled run caught the regression | It failed on revision 2. An infrastructure failure or a skip stops the demonstration with the computer's words. |
| The repair reproduced it | The same check failed again on the same revision. |
| A fix was proposed | The demonstration's key proposed `add` back, naming the repair. |
| The fix passed on the host | The candidate (the fix laid over revision 2 on the computer only) passed. |
| A dropped reply changed nothing | The hub drops the computer's reply once, so the computer runs it again; its second answer must leave one result and a verified repair. If the computer does not answer again within 45 minutes, the step passes with a note. |
| One controller, one proposal, one decision, no deploy | Counted on the hub. |
| Waiting for your decision | Approve or decline the change in Approvals. |

You may restart the computer's receiver or the hub at any time. The report shows how many restarts it saw (the hub notices its own new
process; a receiver restart is a check-in gap of over three minutes while the hub kept looking) and that no step ran twice. A step that does
not move on for two hours stops the demonstration.

The report also shows the cost: no provider calls, since the fix is written by the hub.

## Operations

Admin only: `run_live_start(computer, image)`, `run_live_get(id)`, `run_live_list()`, `run_live_cleanup(id)`. Start and Clean up are audited.
