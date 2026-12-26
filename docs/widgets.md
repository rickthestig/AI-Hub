# Widgets

Hub 1.92.0; charts, column filters and Right now's tiles 1.97.0; Arrange 1.236.0; what a press opens, ready-made
widgets, limits, copies, and cost and tokens 1.240.0; your own pages and widgets on a project 1.244.0; Home made of widgets only, and the picker, 1.285.0. Code: hubstore/widgets.py (store), hubstore/widget_pages.py and static/js/widget-pages.js (your own pages), static/js/widgets.js (the page section, Customize and the builder), static/js/widgets-arrange.js and widget-grid.js (Arrange and its sums), static/js/widgets-open.js (what a press opens), the wiring in
hubweb/operations.py, hubweb/sso_ops.py, hubstore/admins.py and hubstore/access.py. Tests: hub_tests/widget_cases.py, widget_ready_cases.py and
portal_tests/widgets_test.js, widgets_open_test.js, widgets_arrange_test.js, widget_grid_test.js, and the arrange pass of portal_tests/layout_check.py in a real browser.

## What people see

Home and Status in the portal, and a person's own page on a hub for more than one person, have a section of widgets. **Add widget** opens the
picker, **Arrange** drags them on the page itself, and **Customize** arranges that page for the person who presses it:

- reorder it (Up and Down), make a panel small (one column) or wide (the whole row);
- take a built-in panel off (Add widget puts it back);
- take any of Right now's four tiles off (Saves, Computers, Waiting for you, Latest save) with the chips under it, or put one back. One
  always stays: to hide them all, take Right now off. A tile taken off makes no read, and the others share its row;
- edit or delete a widget of theirs;
- duplicate a widget (1.240.0): a copy of their own, or of a shared one they may read, beside the original and theirs to change;
- reset the page to the layout they started with.

Every change is saved at once and only for that person. Nothing a layout does changes what a panel shows or who may act on it.

| Page | Built-in panels |
| --- | --- |
| Home | Right now (the Animated look), Approvals, Agents now, and Home's own (below) |
| Status | Checks (the Animated look) |
| A person's own page | Your usage, Waiting for your yes |

A built-in panel someone took off is hidden, and on Home and Status it stops refreshing until it is put back. A built-in panel a later version adds joins the end of
every layout, so a panel someone took off never comes back by itself.

## Arrange: drag and resize (1.236.0)

**Arrange**, beside Customize, lets the person move and resize the widgets on the page itself. Done, or Escape, leaves it.

| To | Mouse | Finger or pen | Keyboard, on the widget's bar |
| --- | --- | --- | --- |
| Move | drag it from anywhere on it | drag its bar; the page scrolls everywhere else | the arrow keys |
| Resize | pull its right edge, lower edge or corner | the same | Shift with the arrow keys |
| Give up a move | Escape | | |
| Everything else | press the bar, or its three dots | tap them | Enter: Options |

- **Options** has the width, the height, Move up, Move down, To the top, Take it off and, for one of yours, Edit it. All that dragging does works
  from here too. Double-click the lower edge for a height that follows what is in the widget.
- Each change is saved at once. **Undo** takes back one step at a time; **Put it all back** returns to the page as it was when Arrange was opened.
- A page has twelve columns. A layout keeps each widget's first column (x), its width in columns (w, 3 to 12), its height in steps of 40 px (h, 0 for
  as tall as what is in it) and the order. How far down a widget sits is worked out, never kept, so widgets never overlap and leave no holes.
- In a small window or on a tablet the page shows halves: up to half a page wide is a half, wider is the whole row. A phone shows one column, in
  order. Moving a widget there changes the order and leaves its place on a wide screen alone, unless it goes to the other half.
- A page other than Home that nobody arranged is drawn as before, and opening Arrange without changing anything saves nothing. Reset in Customize goes back to it.

## Home is made of widgets (1.285.0)

There is one Home, and everything on it is a widget: it can be moved, resized and taken off like any other.

| It starts with | In Add widget |
| --- | --- |
| Needs attention, Continue, In progress, Recent changes, Computers | Totals, Needs attention by kind, Running now, Work queue, Integration checks, Deploys, Recent projects, Workers and orchestration, Quick notes (1.292.0, [quick-notes.md](quick-notes.md)), Canvas ([canvas.md](canvas.md), 1.294.0), Right now, Approvals, Agents now, Day by day |

- **Add widget** shows cards in groups: built in, yours, shared with you, and ready-made ones you change first. Each says what it shows; the search box
  narrows them. A press puts one on the page under the shorter column, so nothing already there moves; another press takes it off. **Build your own**
  starts an empty one.
- Home reads only what the widgets on it need (`HOME_NEEDS` in static/js/home.js), and draws a widget again only when it changed. A widget with
  nothing to show says "Nothing here right now." after a few seconds instead of leaving a hole.
- **Somebody who had arranged Home before** gets the smaller one with the widgets they built still on it, and a line that offers theirs back:
  **Bring mine back** or **Keep this one**. Until they choose, the old layout is kept. A Home the owners arranged for everyone, or a group, stays as it is.
- A Home layout carries `v: 2`. The hub refuses one without it, so a page left open from before the update cannot write over the new one: it asks for
  a refresh.
- What used to stand above the widgets (Coming up, Since you last looked, What's new) is in the notification pane behind the bell
  ([ui-redesign.md](ui-redesign.md)).

## Press a widget to get to what is behind it (1.240.0)

- **A row** opens what it is about. In a list its name is the link, in a table its first cell.

| Row | Opens |
| --- | --- |
| Saves, Projects, Project state, Deploy, Cost and tokens | the project |
| Board | the task |
| Waiting for a yes | that item in Settings, Approvals |
| Agents | the project it works in, else its computer |
| Computers | the computer on Connect devices |
| Quick tasks | the task with its whole prompt and answer |
| Audit trail | the whole entry, in a pop-up |
| Memories, Skills, A file | the memory, the skill, the file |

- **A number**, **a bar**, **a day of a line** and **a part of a donut** open the rows they count, in a pop-up that says what the rows have in
  common ("Only where Outcome is "failed"") and has a button to the page they belong to. So do "+3 more" and the line under bars.
- Many days make narrow bars, so a press anywhere on bars or a line opens the nearest day that has something. The pop-up says which day it is.
- With the keys: bars and lines are one stop. The arrows, Home and End go through the days, Enter opens one.
- A link is always to a place in this hub, made from the id the hub sent, never from a name or a text someone wrote. A row stays plain text when
  the viewer may not open its place: a project that is not in their list, or a page their role does not have.
- On a person's own page a row opens the project there, or goes to the part of the page it belongs to.
- While the page is being arranged, and in the builder's preview, nothing opens.

## Building a widget

**Build a widget** starts from a ready-made one (1.240.0) or from **Empty**. The ready-made ones are ordinary widgets: Needs me, Tasks that need
me, Failed calls this week, Cost per day, Cost by project, Tokens by model, Quiet computers, My projects by last save, Saves per day, Board by
status and Agents at work. Change anything before you save. Only those whose source the person may read are offered (hubstore/widgets.py WG_READY).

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
| Audit trail | audit_trail_list (portal only) | project, person, words, days | call, outcome, who, when | list, table, number, chart |
| Cost and tokens (1.240.0) | usage_cost, or me_usage on a person's page | project, days | project, agent, model, cost, tokens | number, bars, chart, table |

**Cost and tokens** adds up either cost or tokens ("Adds up"), for the last 14 days or the widget's Days (90 at most), in the hub's own days (its time
zone under Settings, Usage and alerts). Cost is at list prices, and tokens of a model without a price are said under it, for the
rows the widget counts. The rights are those of
the two reads: in the portal the roles that read Usage and cost, on a person's own page their own usage, and only while the owner shows people
theirs. The hub answers `days` with one row for each project, agent and model, at most 500; the cheapest past that are one row, Everything else.
A widget about one project sends `project` too, so those 500 rows are that project's own.

**Limits on a number** (1.240.0): **Warn at** and **Bad at**, either or both, for a number at or above them or at or below them. The number then shows
a color, a mark and a word: "Warning: at or above 10". Limits on a cost are in US dollars. Where the number and its limit would
read the same though they differ, both show more figures ("$0.7996", "below $0.80"). A number of the Audit trail counts up to 500 entries, one of
Quick tasks up to 200, the open ones first; past that it reads "500+". Its limit then speaks only when the rest cannot change it: "at or above"
when it is reached already, "at or below" when the number is above it. Otherwise it says "Not known: only the newest 500 were counted".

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
showing data. Each person keeps up to 100 widgets (40 before 1.244.0), and a page shows up to 20.

## Your own pages (1.244.0)

Beside Home, Status and people's own page you can keep up to 12 more pages of widgets, each with a name and an icon.

- **Page of widgets** in Home's New menu (New page beside Customize on a person's own page) starts one: **This week**, **Costs**, **One project at a glance** (it asks which) or **Agents and
  computers**, or an empty one. A ready-made page is ordinary widgets of yours, only those you may read, and you change them as any other.
- Once there is a page, tabs over Home lead to each, and Jump to lists them. A page has an address of its own (`#page/<id>`), so Back, a reload and a
  copied link keep it.
- **Page options**: name and icon, move left or right, Duplicate, and Remove with Undo. Duplicate copies your own widgets, so changing the copy
  leaves the first page alone. Remove also deletes your widgets that are on no other page and shared with nobody; Undo brings all of it back.
- On a hub for more than one person an owner shares a page with everyone or some groups. The page's own widgets are shared with it if the owner
  says so; the rest is left out for the others. Everyone sees it as the owner has it until they arrange it for themselves, and each widget still
  reads with the viewer's own rights. **Take off my tabs** hides a shared page. The owners' locks do not hold on these pages.
- Only the page that is open is read, so more pages do not make Home slower.

## Widgets on a project (1.244.0)

A project's Overview has a **Widgets** section. It is one line until you use it: start from the ready-made set or add your own. The arrangement is the
same for every project, and in Build a widget the project can be **This project**, which is the one you are looking at. Nobody but you sees your
section; on a hub for more than one person the owners' start layouts and locks do not apply there. It is in the portal, not on people's own page.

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
  built-in and shared widgets go in it (`left_out` names the rest). **Use the page as I arranged it** takes the owner's own arranged page, places included. Someone's own layout wins over a group's, a group's over everyone's, and that over the built-in one; a
  person in several groups gets the first group by name.
- **Locked**: a built-in or shared widget that stays on everyone's page whatever their layout. Owners are never held by a lock.
- **Sharing**: an owner shares one of their own widgets with everyone (they may add it to their pages); any owner stops sharing any of them.
  A widget no longer shared, or deleted, leaves the start layouts and locks.

## Operations

| Operation | Who | What |
| --- | --- | --- |
| `widgets_get` | portal (every admin role) | pages, built-in panels, layouts, widgets, sources, and for owners on a multi-user hub `settings` |
| `widget_save(spec, id, page, beside)` | portal | build (no id) or change one of yours; `page` puts a new one at the top of that page, and with `beside` (1.240.0, a widget's id) right after that one |
| `widget_delete(id)` | portal | delete one of yours |
| `widget_layout_set(page, layout)` / `widget_layout_reset(page)` | portal | your own layout `{order, size, removed, hidden, place}` of projects or status; hidden (1.97.0) is `{"right-now": [tiles taken off]}`; place (1.236.0) is `{id: {x, w, h}}`, left out it stays as it is and `{}` clears it |
| `widget_page_save(name, icon, id, ready, project, like)` | portal | make a page (no id), name one again, or with id `project` fill the section on a project's Overview |
| `widget_page_tabs(order, off)` / `widget_page_remove(id, undo)` | portal | the order of your tabs and the shared pages off them; remove one of yours |
| `widget_page_share(id, everyone, groups, widgets)` | owners, multi-user | share a page of yours, with `widgets` its own widgets too |
| `widget_share(id, shared)` | owners, multi-user | share yours, or stop sharing any |
| `widgets_hub_set(locked, members_build, member_sources, page, group, layout, clear)` | owners, multi-user | the settings above |
| `me_widgets_get`, `me_widget_save`, `me_widget_delete`, `me_widget_layout_set`, `me_widget_layout_reset`, `me_widget_page_save`, `me_widget_page_tabs`, `me_widget_page_remove` | a person on their own page | the same for page `me` |

Reading and arranging your own page count as reads for the audit trail, the guardrails and the stop switch; building, deleting, sharing and
the hub-wide settings are recorded like any other change. A person's widgets and layouts are in their data export and go when their data is
deleted (hubstore/data_rules.py).

Tables: `widget_defs` (id, owner, spec, shared), `widget_layouts` (person and page; person `''` is the hub's own account) and
`widget_settings` (one row of hub-wide settings). Since 1.244.0 `widget_pages` (id, owner, name, icon, whom it is shared with) and
`widget_page_tabs` (a person's order). A page's layout is a row of `widget_layouts` under its id, which an older hub after a rollback leaves alone.

## Not done

- No widgets from outside the hub: a widget reads only what the hub already offers.
- A page made here is not a start page of its own: Home stays the first tab.
- People's own pages have no widgets on a project.
- Charts count rows; they do not plot a value over time other than per day, and there is no chart across two columns.
- Conditions are all-of (and), not any-of (or).
- A cost widget has no person, computer or month to choose: Usage and cost on Status has those.
- Only Right now is made of tiles that come off one by one.
- The owners' start layouts and locks are set in the portal's Customize, not under Settings, People.
