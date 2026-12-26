# Acceptance criteria and working previews (hub 1.163.0, client aihub-1.81.0)

The December 20 review (docs/orchestration-roadmap.md, larger proposal 1) asked for objective acceptance next to the diff: what done means,
checked against the exact candidate, and the running application to look at before saying yes.

## Acceptance criteria

In a board task's pop-up (or an item's: its tasks follow it), Acceptance criteria takes one line each. A plain line is a criterion an owner
marks by hand; a line that starts with a kind has the hub read it from the candidate:

| Line | Met when |
|---|---|
| `file: README.md \| There is a README` | the path exists in the candidate (`file: secret.txt (absent) \| ...` for one that must not) |
| `text: README.md \| python app.py \| It says how to start` | the file in the candidate contains the text |
| `check: syntax \| Python syntax passes` | that check before going live passed on the candidate's revision |
| `claims: \| The claims check out` | the hub's check of the worker's claims says verified, and is not stale |

The candidate is the change the task's run staged for approval, or the revisions it saved, named by a fingerprint
(hubstore/board_verify.py). Each criterion reads Met, Not met or Waiting, with what it went by. A manual criterion is marked with a note on
what was looked at, and the mark counts only for that candidate: a new round or another save asks again, so a yes never carries over to
something nobody looked at.

The worker's prompt lists the criteria. The task pop-up, the Work Log (`work_log_task`, `acceptance`) and the approvals inbox (a worker's
change shows "N of M acceptance criteria met") show where they stand. Criteria never block a decision by themselves: the owner decides.

Admin calls: `board_acceptance_set(task, criteria)`, `board_acceptance_get(task)`, `board_acceptance_mark(task, criterion, met, note)`.

## Previews

Start a preview in the task's pop-up (1, 4, 24 or 72 hours). The hub copies the candidate's files into a preview project of its own (no
secrets, no members, no other home), makes a computer that allows Docker deploys its target with a stack of its own, and the computer
(client aihub-1.81.0) starts it with:

- every published port bound to 127.0.0.1 on a port Docker picks, so nothing is reachable from outside that computer;
- `AIHUB_PREVIEW=1` and `AIHUB_SYNTHETIC_DATA=1` in each service, so the project can seed sample data instead of real data.

The deploy's answer names the local addresses (`Preview at http://127.0.0.1:PORT (service)`), shown in the pop-up. Open one on that
computer. Since hub 1.246.0 you can also open it on another device for a while, through the hub and after signing in, once you turn that on
([open-previews.md](open-previews.md)). The hub still opens no port, proxy route or share link: the computer calls out for it.

A preview is taken down (`deploy_teardown`: `docker compose down --volumes`, then its folder and agent.json entry go) and its project
deleted when it expires, when you press Stop, when its task ends, or when the candidate changes (it shows Out of date at once). A computer
that never answers the teardown has the preview project deleted after a day; its containers then need `docker compose -p STACK down -v`
by hand. A computer on an older client skips preview tasks.

Since hub 1.312.0 a project can also run as it is now, without a task: a plugin's screen asks for it ([point-and-fix.md](point-and-fix.md)) and the hub asks you
first. Everything above holds for it. It needs a compose file in the project. A project has one of these at a time, next to those of its tasks. It says which
revision it shows and goes on when the project moves on. It is taken down when its time is up, when you press Stop, or when the project is deleted.

Admin calls: `board_preview_start(task, hours, computer)`, `board_preview_stop(id)`, `board_preview_get(id)`, `board_previews(task)`.
