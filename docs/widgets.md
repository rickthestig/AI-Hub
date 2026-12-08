# Widgets

Hub 1.92.0; charts, column filters and Right now's tiles 1.97.0. Code: hubstore/widgets.py (store), static/js/widgets.js (the page section, Customize and the builder), the wiring in
hubweb/operations.py, hubweb/sso_ops.py, hubstore/admins.py and hubstore/access.py. Tests: hub_tests/widget_cases.py and
portal_tests/widgets_test.js.

## What people see

Projects and Status in the portal, and a person's own page on a hub for more than one person, start with a section of panels. Under it,
**Customize** arranges that page for the person who presses it:

- reorder it (Up and Down), make a panel small (one column) or wide (the whole row);
- take a built-in panel off, or put it back;
- take any of Right now's four tiles off (Saves, Computers, Waiting for you, Latest save) with the chips under it, or put one back. One
  always stays: to hide them all, take Right now off. A tile taken off makes no read, and the others share its row;
- add a widget they built, or one an owner shared;
- build a widget, or edit or delete one of theirs;
- reset the page to the layout they started with.

Every change is saved at once and only for that person. Nothing a layout does changes what a panel shows or who may act on it.

| Page | Built-in panels |
| --- | --- |
| Projects | Right now (the Animated look), Approvals, Agents now |
| Status | Checks (the Animated look) |
| A person's own page | Your usage, Waiting for your yes |

A built-in panel someone took off is hidden, and on Projects and Status it stops refreshing until it is put back. A built-in panel a later version adds joins the end of
every layout, so a panel someone took off never comes back by itself.

## Building a widget

A widget is one of:

- **Live data**: a read the hub already offers, a few filters, and how to show it (a number, a list, bars per day, a table, text or a
  chart), how many rows and how often to read it again (never, or every 30 seconds to every hour).
- **Links**: up to 20 labelled https:// addresses. They open in a new tab with `rel=noopener noreferrer`.
- **A note**: up to 4000 characters of plain text. The hub's secret checks read it, as they read a memory.

| Source | Reads | Filters | Columns | Shows as |
| --- | --- | --- | --- | --- |
| Saves | project_activity_summary | project, days | project, saves | number, bars, chart, list, table |
| Projects | list_projects | words | project, revision, last save | list, number, table |
| Computers | computers_list | words | computer, now, last seen | list, number, table, chart |
| Agents | agent_status_list (portal only) | project, computer, person, words | agent, computer, state, project, task | list, number, table, chart |
| Waiting for a yes | approvals_inbox, or me_approvals on a person's page | project | what, project, asked by, when | list, number, table, chart |
| Quick tasks | prompt_handoffs_list (portal only) | words | task, state, to, when | list, number, table, chart |
| Activity | usage_days (portal only) | person, days | who, done | number, bars, chart, table |
| Memories | memory_find | project, words (needed) | memory, where, text | list, table |
| Skills | skill_search | words (needed) | skill, about | list, table |
| Project state | project_state | project (needed) | | text |
| A file | read_file (the first 80 lines) | project and path (needed) | | text |
| Deploy | deploy_status | project (needed) | | text |
| Board | board_list (portal only) | project | task, where, updated | list, number, table, chart |
| Audit trail | audit_trail_list (portal only) | project, person, words | call, outcome, who, when | list, table, number, chart |

**Only rows where** (1.97.0): up to three conditions on the source's columns, each a column, how it matches (contains, is, is not, does not
contain; case does not matter) and a value, such as Outcome is failed. A row stays when every condition holds. The builder offers the values
its preview read. A table's heads are the source's columns, a number counts the rows that match, and the widget says its conditions under
it. The Audit trail's own Words filter searches every field of an entry, its details too, so "fail" there also finds ok entries whose details
mention a failure: Outcome is failed keeps only the failed ones. A condition on Outcome that names one outcome (or refused and failed) is
also asked of the hub, so the newest matching entries come back rather than the matching few of the newest. A widget with conditions or a
chart reads up to 200 rows where the source pages (Quick tasks, Audit trail).

**Charts** (1.97.0): a chart counts rows (Saves and Activity add up their numbers) by day or by a column:

- by day, over the last 14 days (or the widget's Days): bars or a line;
- by a column's values, the biggest first: bars across (eight at most, the rest as Other) or a donut (six at most).

A line counts by day and a donut by a column. Columns that say how long ago (When, Last seen, Updated) are not counted by. The colours come from the palette (accent and info,
then softer shades of each), so they follow the look and light or dark.

A widget only says what to read. The browser reads it with the viewer's own key or role each time it shows, so a widget never shows anyone
more than they could read already. Nobody builds on a source they may not read, and a shared widget someone may not read says why instead of
showing data. Each person keeps up to 40 widgets.

## One person or several

**A hub for one person.** The hub's own account arranges Projects and Status and builds widgets. There are no other settings.

**A hub for more than one person.** Everyone arranges their own pages:

- Hub admins arrange Projects and Status and build on what their admin role reads. Sources every key may call (saves, projects, computers,
  memories, skills, project state, a file, deploy) are open to every role. The member check still decides what those reads answer.
- People arrange their own page and build on the sources the owners offer there.

Owners (the hub's own account and co-owners) also get **For everyone** in Customize:

- **Building**: whether people and admins who are not owners build widgets. Widgets already built stay.
- **What people may build on**: the sources offered on people's own pages.
- **The layout people start with**: on Projects, Status or people's own page, for everyone or for a group, Right now's tiles included. Only
  built-in and shared widgets go in it (`left_out` names the rest). Someone's own layout wins over a group's, a group's over everyone's, and that over the built-in one; a
  person in several groups gets the first group by name.
- **Locked**: a built-in or shared widget that stays on everyone's page whatever their layout. Owners are never held by a lock.
- **Sharing**: an owner shares one of their own widgets with everyone (they may add it to their pages); any owner stops sharing any of them.
  A widget no longer shared, or deleted, leaves the start layouts and locks.

## Operations

| Operation | Who | What |
| --- | --- | --- |
| `widgets_get` | portal (every admin role) | pages, built-in panels, layouts, widgets, sources, and for owners on a multi-user hub `settings` |
| `widget_save(spec, id, page)` | portal | build (no id) or change one of yours; `page` puts a new one at the top of that page |
| `widget_delete(id)` | portal | delete one of yours |
| `widget_layout_set(page, layout)` / `widget_layout_reset(page)` | portal | your own layout `{order, size, removed, hidden}` of projects or status; hidden (1.97.0) is `{"right-now": [tiles taken off]}` |
| `widget_share(id, shared)` | owners, multi-user | share yours, or stop sharing any |
| `widgets_hub_set(locked, members_build, member_sources, page, group, layout, clear)` | owners, multi-user | the settings above |
| `me_widgets_get`, `me_widget_save`, `me_widget_delete`, `me_widget_layout_set`, `me_widget_layout_reset` | a person on their own page | the same for page `me` |

Reading and arranging your own page count as reads for the audit trail, the guardrails and the stop switch; building, deleting, sharing and
the hub-wide settings are recorded like any other change. A person's widgets and layouts are in their data export and go when their data is
deleted (hubstore/data_rules.py).

Tables: `widget_defs` (id, owner, spec, shared), `widget_layouts` (person and page; person `''` is the hub's own account) and
`widget_settings` (one row of hub-wide settings).

## Not done

- No widgets from outside the hub: a widget reads only what the hub already offers.
- No drag and drop: Customize uses Up and Down buttons.
- Charts count rows; they do not plot a value over time other than per day, and there is no chart across two columns.
- Conditions are all-of (and), not any-of (or).
- Only Right now is made of tiles that come off one by one.
- The owners' start layouts and locks are set in the portal's Customize, not under Settings, People.
