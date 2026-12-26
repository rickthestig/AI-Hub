# Projects in groups

*Hub 1.295.0. No new client needed.*

With many projects, one list says little. Give a project a **group**, a **colour** and a **mark**, and Projects shows them in parts that fold. As long as no project has a group, the page
looks as it always did.

## Sort many at once

Projects, **More**, **Sort into groups** (or type "group" in Jump to).

- **Suggestions** come from the projects' names and from the links between them. **Use** takes one, **Not now** puts it away. No model is asked.
- Tick the projects that belong together, type a group and press **Put in this group**. A name that exists already is offered as you type. **No group** takes the ticked ones out.
- **Archive the quiet ones** lists the projects without a save for 90 days first. Tick the ones to archive. Nothing is ticked for you, and everything in them is kept.
- The message after each step has **Undo**.

On a hub with more than twelve projects and no group, Projects offers this in one line. **No thanks** puts that line away for good.

## One project

Open it, **More**, **Edit name and description**: the group, one of eight colours, and a mark, which is one emoji or one or two letters. The colours follow the theme you chose.

## On Projects

- Each group is a part with its count, in the list and in the Explorer. What has no group stands under **Other projects**.
- Press a part's name to close or open it. Its **More** moves it up or down, or renames the group. The name of another group puts the two together.
- The filter opens every part that has a match and leaves your choices alone. The sort order and **Show archived** hold in every part. Projects you pinned stand on top, in a part of their own.
- The mark and the colour stand before the project's name here, on Home, on the board and in Jump to.

## Who

- The groups, colours and marks are the hub's: everybody sees the same. Owners set them, and on a hub for several people the maintainers of a project set those of that project.
- The order of the groups and which are closed are yours, and follow your account.
- An agent that lists the projects is told the group of each, and nothing else. A group gives no right and changes no work.
- A copy of a project keeps its group, colour and mark. They are in the project's export, and go when it is deleted.

## Where the code is

`hubstore/project_groups.py` (one table, `project_looks`), `hubweb/project_group_ops.py`, `static/js/project-groups.js` (`pgMark` is the one way to show a mark). Tests:
`hub_tests/project_groups_cases.py`, `portal_tests/project_groups_test.js`, and `groups_pass` in `portal_tests/layout_check.py`.
