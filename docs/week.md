# The next seven days

Hub 1.242.0. One page that shows what your hub will do this week, day by day. Open it from Home, **What runs next**, **See the next seven days**, or with Jump to
(Ctrl K). On a phone it is a list, on a wide screen seven columns.

## What is on it

| Kind | What it shows |
| --- | --- |
| Routines | each time a routine or recipe on a schedule runs |
| Flows | each planned start of a flow that [starts by itself](recipes.md#let-a-flow-start-by-itself), and one that waits for its project to be quiet |
| Scheduled tests | each planned run |
| Automation windows | when a project's work may start by itself |
| Update window | when an approved hub update may install (hubs for more than one person, where a window is set) |
| Sent later | [quick tasks and saved prompts](send-later.md) that wait for their time |
| Board tasks | tasks and items with **Not before** |

- Press a line to open what it is.
- Something that runs many times a day is one line: "12 times, 00:00 to 22:00".
- Days and times are in the time zone you read the hub in. A clock change before a run is said on its line.
- **Would not run now** says why something on the list would be left out if its time were now, for example a paused project.
- The buttons at the top hide a kind until you leave the page.

Work that waits for something other than a time, such as a rule, a save or another task, is not on it. Looking at the week sends nothing and changes nothing.

Owners, security admins and auditors see it. Only owners see the words of a quick task that is sent later; for the others its line says "A quick task". For scripts: `week_runs` (portal), next to `upcoming_runs` for the next hours. Code: `hubstore/week.py`,
`static/js/week.js`; tests: `hub_tests/flows_cases.py`.
