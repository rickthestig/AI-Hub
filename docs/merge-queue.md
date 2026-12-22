# Merge queue (hub 1.183.0)

Two agents change an API and one of its users in different files. Each change passes its tests alone, and together they fail. A project's
merge queue finds that before either lands.

## How it works

Changes that wait for review (docs/proposed-changes.md) go into the project's queue in the order you mean them to land. The queue runs one of
the project's scheduled tests (docs/scheduled-tests.md), with its computers, image and approved commands, on temporary revisions: the latest
revision with the queued changes' edits laid over it. Nothing is saved to the project; the testing computer alone may read the files.

1. Each change is tested alone. One that fails alone is marked "fails on its own".
2. The changes that pass alone are tested together in order, one more each time: the first two, the first three and so on.
3. When adding a change makes the combination fail, it is tested with each earlier change in turn. The first pair that fails is the
   incompatible pair: both are held, with the other named, and nothing in them is edited or declined. The failing test is the evidence (its
   revision, the changes in order and the run's output), so you can reproduce it. When no single earlier change explains it, the change is
   held against the combination. Changes whose edits cannot even be applied together are held as a conflict.
4. The queue goes on with the rest, so unrelated changes still reach "passes in queue order".

Results belong to the revision they ran on. When the project moves on (a change lands, someone saves), older results are stale and the queue
tests again. A queue runs at most 40 tests per revision; one test at a time per project.

Landing stays an approval: Approvals shows each queued change's place in the queue beside it, and the queue never lands, declines or edits a
change. A project whose branch is owned by a Git queue keeps that queue (docs/git-link.md); this one is for changes reviewed on the hub.

## Using it

Work Log, Merge queue, with a project picked: choose the scheduled test, Turn on, then add waiting changes by their id (`change:...`, as
Approvals shows it) and order them with Up and Down. Tests on this revision shows each test with its result; Evidence shows what it ran.

## Operations

`merge_queue_set(project_id, schedule_id, on)`, `merge_queue_add(project_id, proposal_id)`, `merge_queue_remove(project_id, proposal_id)`,
`merge_queue_order(project_id, order)`, `merge_queue_view(project_id)`, `merge_queue_test(project_id, id)`. Admin operations; the view and
the evidence are not audited. Queue tests are scheduled-test runs of kind `merge` and stay out of the schedule's own report.
