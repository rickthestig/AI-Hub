# Drift: desired and actual environments (hub 1.189.0)

Board, Work Log, Drift compares what you declared with what runs, and fixes the difference only when you approve.

## What is compared

- **Projects.** Pick a project and press Record as desired: its Docker profile and its internet allow list (on or off, the presets ticked
  and the sites added) become its desired environment. A later change to either shows as drift: the sites now allowed that were not, the
  ones taken away, internet turned on or off, a profile swapped.
- **Computers** seen in the last 7 days. The hub's own versions are the desired ones: the client it hands out, the worker stack files and the
  worker image they build (docs/worker-updates.md). An older client (not pinned), a stack folder that synced another set, or a worker image
  that reports older tools than wanted shows as drift.

Only versions, profile names and host names are compared and shown. Secret values never are: a project's secrets stay on its computers, keys
and OpenCode settings are not read, and free text a computer reports (its stack note) is left out.

## Findings

Check now keeps each finding until a later check no longer sees it. A project's finding is then verified fixed. A computer's is verified
only when that computer reported after the finding was last seen, as after it updated and rebuilt its worker image; until it does, the
finding waits for a fresh report.

## Exceptions

Add exception accepts one kind of drift for one project or computer for 1 to 30 days, with a reason. It is shown under the exception and not
counted. Once it expires, the finding counts again.

## Reconciliation

Propose a plan lists each finding that counts with its choices: for a project, put the desired environment back (restore) or take what is
there as the new desired environment (accept); for a computer, queue its update (the same task as Update all computers: the client, the
stack files and a checked rebuild of the worker image, not while board work runs there) or leave it. Nothing changes until the owner
approves the plan, with a fresh sign-in, picking per step; it can be declined.

## Operations

`drift_baseline_set(project_id)`, `drift_check()`, `drift_get()`, `drift_exception_add(kind, subject, reason, days)`,
`drift_exception_remove(id)`, `drift_plan()`, `drift_plan_decide(id, approve, choices)`. Admin operations; setting a desired environment,
exceptions and plan decisions are the owner's, and deciding a plan needs a fresh sign-in.
