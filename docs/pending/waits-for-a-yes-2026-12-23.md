# Work that waits for a yes: groups, replies and hidden text (hub 1.258.2)

No new operation, table or setting. Found while looking at work from outside; work from GitHub that waits for a yes was open to it as well.

## Changed

- `hubstore/board.py`: a task that waits for a yes is refused in a task group, and so is a task in a group that has one. Where it stands in one all the same (an older hub let it in), the group does not go out, what such a
  group made does not land by itself (`_group_lands`, the first of `MERGE_HOLDS`), and it is not marked done with the others. The hand-out looks again at the yes of the whole group.
- `board_task_reply` and `board_task_fix` keep `needs_yes`: words to a card are not its yes. The history says so.
- `hubstore/git_work.py`: `_plain` also takes out variation selectors, fillers and the other characters that show as nothing, and makes every kind of space an ordinary one. They go before the look for secrets, which
  they could split.
- `static/js/board.js`, `board-views.js`: the reply box, the Task group field and Set task group say it.

## Checks

`hub_tests/waits_yes_cases.py`, `portal_tests/waits_yes_test.js`: each fails on the code before it, but for the one that says other work goes out as before. The board's, the Git link's and the cloud agents' classes: 401 tests, OK.

## Risks

- Whoever used a reply as the yes has to press Approve now.
- An emoji with a variation selector comes from GitHub without it: a heart may show in black.
