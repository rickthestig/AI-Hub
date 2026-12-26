# Verified outcomes (Work Log P0)

Hub 1.154.0 with client aihub-1.80.0. The first milestone of the [Work Log plan](orchestration-roadmap.md#work-log-and-verified-outcomes):
the hub checks what a board worker says it did against what it actually saved, checked and deployed, and shows the two side by side.

## Claims next to evidence

When a worker hands back finished work, the hub reads the claims in its answer and checks each one against evidence the hub holds itself
(`hubstore/board_verify.py`):

| Claim in the answer | Evidence | Verified when |
|---|---|---|
| A file added, changed or removed ("Removed docs/x.md", "updated src/app.py") | The saves its run made (tagged `task-<handoff>` or `worker-<handoff>/<n>`), or the change it staged for approval | The file is there and new, changed, or really gone. An empty file left behind is not a removal. |
| Tests passed | The integration check on its staged candidate, or the checks before going live on its revision | A recorded check passed. A failed check is a mismatch. |
| A revision it saved | The project's revisions | The revision exists and is one of its saves. A revision that does not exist is a mismatch. |
| A deploy that went live | The deploy heads of the project's home computers | Its revision is live. A failed deploy is a mismatch. |

What counts as a claim about a file (hub 1.323.0): a name with a file ending, a well-known name in a folder (`deploy/Dockerfile`), or any path the project has
or had; "save/load" is none. The words must say it of that file ("removed the toggle from app.js" changed it). A revision counts where the words say it was
saved, not where they name the one the work began from. Of a container worker's answer only its own part is read, not its advisory reviewer's words.

Each claim is **verified**, **does not match** (with the exact difference) or **no evidence**. A line that denies ("did not change X") is
not read as a claim.

- **A mismatch goes to review.** The task goes to Review with the discrepancy, even where it would have skipped review (skip review, or
  the board's review off), and the review prompt lists the discrepancy for the reviewer.
- **Missing evidence leaves it unverified.** It is shown as such, never as passed.
- **A later edit makes the check stale.** A save by anyone else that changes a file the check looked at, while the task is still open,
  marks the check stale with the file and revision. A new round of the same task replaces the earlier candidate's check.
- **Closing by hand is recorded.** Marking a task Done records who closed it and the findings still unresolved, in the task's history.
- The board card shows one line (all verified, or how many do not match). The task pop-up lists every claim with its evidence under
  **Claims checked**. `board_task_get` returns the same as `verified`.

Areas can add requirements of their own (`BV_REQUIREMENTS`). A README refresh is checked before its review: it may change only the README
files and the release notes (a full run its pictures too), its commit subject must be 72 characters or fewer, and the release notes it was
asked for must be saved and not empty.

## The five fixes

| Fix | What changed |
|---|---|
| Keep README refreshes in order | A finished refresh now marks the revisions it was given as covered (`to_rev`), not the revision the project had reached when it finished. The documentation save is kept apart (`saved_revision` on each run). A run queued behind another covers what came after its start exactly once, and a reversed range is never sent (it ends as skipped with the reason). |
| Check deletions against the saved manifest | A diff whose new side is `/dev/null` removes the file instead of leaving it empty, and counts as a removal for the removal guard. A worker's patch now carries the removal of an empty file (before, it had no lines to diff and was left out). A truncated file stays a change. |
| Distinguish silence from a lost worker | Each running card shows its lease health (healthy, late, lost) apart from time since output. A new board setting, `quiet_alert_minutes` (default 30, 0 off), warns once when an agent still checks in but prints nothing. The wait doubles while its last line shows a build, an install or a test run, and an agent can announce a quiet step with a line `AIHUB-QUIET <minutes>` (up to 240). A warning never hands the work out again. |
| Publish complete releases | A save whose summary says "part N of M" holds what it sends to the project's home computers until part M is saved (`hubstore/release_parts.py`). The final part may name the files the whole change must hold ("Expected files: a.py, b.md" in its summary or next steps). A missing part or file keeps the deploy waiting and tells the owner once. Every part stays a revision of its own. While parts still come in, nobody is asked: the deploy stands under "Still coming in" in Settings, Approvals, in no count, with **Send it now** for whoever knows better. When nothing came for an hour, or the save ended incomplete, it waits for the owner as an approval. A project whose deploys always need a yes asks for it once, when the save is whole (1.241.1). A deploy sent before the first part, which the home computer only gets to later, stops at its own revision (client aihub-1.94.0; an older client pulled the newest one, parts and all). The checks before going live then run on the assembled revision. A series nobody finished in 12 hours expires and what waited stays in Approvals. `release_parts_list` shows them. |
| Verify recovery after a failed deployment | After a failed Docker deploy, the client checks the result of each command that puts the earlier images back, then confirms each service runs one of those images and is running and healthy. A first deploy that fails stops the services it started, so a failed new version does not stay up next to a stack's other services. It ends with one line, `Recovery: confirmed|failed|unknown|none - ...`, which `deploy_status` shows per home as `recovery` with the next step. A failed or unknown recovery is named in the status message. |

A review that asks for the same fix twice in a row now stops and asks you instead of another identical round. The last change is kept.

## Not checked yet

- A real worker's answer on the live board (claims read from real answers, false matches).
- A real Docker deploy failing on eg-server and its recovery line.
- A real save in parts deploying on eg-server.
