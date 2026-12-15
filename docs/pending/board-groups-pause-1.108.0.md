# Task groups, Pause and To do folds (hub 1.108.0), 2026-12-15

Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg), on Erek's ask of Dec 15: "To do's need to scale better, task groups should also be implemented, with the task group getting the one prompt sent to them instead of reading and writing to a shared source, they merge their commits at the end ... maybe have option to pause tasks in to-do if needed".

## What changed

- hubstore/board.py: new tables board_paused and board_groups (new tables only, no change to old ones). `board_task_set` takes `paused` and `group`; `_view` shows both. `_plan` first settles each group (`_group_follows`): the earliest task of a group (by created) is its lead; the other To do members follow it, finish with it ("Done together with ...") or wait for the item's review with it. The lead waits until every task the group depends on outside itself is done (or in review), takes a strong agent when any member is big, and gets `_work_prompt(..., group)`: one prompt with every member's title and detail (cut to fit), told to save once. The leader's breakdown prompt explains groups and its JSON carries "group". Paused tasks and items are skipped by breakdown, hand-out and item review; a group waits while any member is paused.
- static/js/board.js and style.css: To do folds by item past six cards, groups in one box, Show more; Paused and Task group labels; pop-up Task group field and Pause/Resume button.
- hub_tests/board_cases.py: five new cases (pause a task, pause an item, a group as one prompt finishing together, a paused member holds the group and a lone member runs alone, the leader's groups through an item review).
- docs/agent-board.md, docs/releases/1.108.0.md.

## Checks

- Cloud copy: board cases 105 OK; `node --check static/js/board.js`.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- A group's members finish on the lead's answer alone; if the agent skipped one, the item review is what catches it.
- Joining a group is refused once any of that group's work has gone out, so a group never splits mid-run.
- Pause does not stop a run already out; it only holds the next hand-out.
- A big group is one long run: an agent may hit its usage limit partway; the retry gets the whole group again with the last failure.
- Untried: a real leader naming groups, a real OpenCode run of a group, the folds in a real browser at narrow widths.
