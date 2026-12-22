# Find the breaking revision

Hub 1.176.0. P1 BISECT of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

When a [scheduled test](scheduled-tests.md) passed on one revision and fails on a later one, the hub can find the revision that broke it by
running the same test on the saved revisions in between, halving the range each time. The runs use the schedule's own computers, image,
network and time limit, are pinned to their revision, go one at a time and stay out of the schedule's own report. They never open a
[repair](repair-proposals.md).

Board, Work Log, **Find the breaking revision** (with a project picked).

## Before it starts

**Estimate** names the two ends (by default the schedule's last pass and its failure after it), how many saved revisions lie between and how
many were pruned, the number of runs (both ends, about log2 of the revisions between, two to confirm) and the time they may take. **Start**
sets the budget: at most that many runs (default the estimate plus two, at most 40).

## The answer

- **Found**: revision N fails and revision N-1 (the one before it among those saved) passes, and each was run twice with the same result.
- **Narrowed to a range**: somewhere after revision A, up to revision B, with why:
  - a second run disagreed with the first (the test is flaky there);
  - a revision could not be tested (an infrastructure failure, a time-out, a skip or changed commands);
  - a revision in the range was pruned and has no files;
  - the runs ran out.
- **Stopped**: the bad end did not fail, or the good end did not pass, or the schedule was paused.

It never names a revision on weaker evidence than both neighbours tested twice.

## Operations

Admin: `bisect_estimate(project_id, schedule_id, good, bad)`, `bisect_start(..., budget)`, `bisect_get(id)`, `bisect_list(project_id)`,
`bisect_cancel(id)`. Start and cancel are audited.
