# Widgets: press them, ready-made ones, limits, copies, cost, 2026-12-22

Hub 1.240.0. No client change, no new operation, table or setting. Guide: docs/widgets.md.

## What changed

- static/js/widgets-open.js (new, on both pages): where a row opens (places), the pop-up with the rows behind a number, a bar or a part, and the page a
  source belongs to. Places are built from ids only, and only those the viewer may open: a project must be in their own list_projects answer, a page's
  tab must be there for their role.
- static/js/widgets.js: each reader gives its rows a `go`; numbers, bars, lines, bars across, donuts and "+N more" are buttons; the ready-made list
  before the builder; Limits and Adds up in the builder; Duplicate. A refresh keeps the keyboard's place, and nothing refreshes under an open pop-up.
- hubstore/widgets.py: WG_READY (sent as `ready`, filtered by what the viewer reads and whether they may build), `limits` and `measure` in a spec,
  the source `cost`, `days` for the audit trail, `beside` in widget_save and me_widget_save.
- hubstore/usage_cost.py: usage_cost and me_usage take `days` (1 to 90) and then answer {days, rows by project, agent and model, unpriced_tokens}. The
  month views are as they were. Rights are those the two operations have; on a person's page the source is offered only while people_see_own is on.
- static/js/widgets-arrange.js: Duplicate in a widget's Options.
- Text: half an emoji in a widget's title, note, words or labels is kept as the replacement character, one in an address or a path is refused, and one
  stored earlier is read the same way (it would have stopped every answer that holds the widget). The page cuts a copy's title between characters.
- Limits: a number the hub did not count to the end ("500+") is never Fine for "at or above", nor Warning or Bad for "at or below"; it says Not known.
  A value is rounded to four places before it is compared, and shows more figures where it would read like a limit it differs from.
- Quick tasks as a number: the open ones are asked for first (waiting_first), so a long list of finished ones never makes the number incomplete.
- Cost: usage_cost and me_usage take `project` with `days` (filtered in SQL, same rights), and each row carries its own `unpriced_tokens`.
- Reads: widgets that need the same read share one call, also while it is under way; a failed one is not kept. A read under way when a pop-up opens
  waits until it closes, so the keyboard goes back to what opened it.
- Bars and lines: a press beside the days opens the nearest one that has something.
- Arrange (1.236.0): a page reset on a phone no longer keeps the class is-one; the layout check's finger touches a widget below its bar and has to
  scroll the page.

## Noticed by people who have widgets

- A number of the Audit trail counted at most the newest 20 entries without saying so. It now reads up to 500 and says "500+" past that. A number of
  Quick tasks looks through up to 200, the open ones first, not the newest 50.
- An empty chart's line under it says "busiest 0", not 1.
- On a hub for more than one person where every source is offered, Cost and tokens joins them on people's own pages (their own usage, which the page
  shows them already). A hub whose owners chose a list keeps that list.

## Checks

- hub_tests/widget_ready_cases.py and portal_tests/widgets_open_test.js (new) and widgets_arrange_test.js (one step more) pass; so do widgets_test.js,
  widget_grid_test.js, ask_test.js and private_names_test.js, unchanged.
- The whole suite: 2728 tests, 7 failures, the known EndToEnd over_mcp ones.
- portal_tests/layout_check.py `widgets_pass`: every ready-made widget in a real Chromium at 1400 and 390 px, a bar opened with the keys, a row followed.
  Advisory: its notes are printed and never stop a deploy, because it has not run anywhere yet.

## Untried, and risks

- No browser has shown any of this: the ring's and the bars' press areas, the focus outline on them, 390 px and the see-through look.
- A chart of 90 days on a phone has bars of about 3 px: a finger opens the nearest day, which may be a neighbour. The pop-up names the day, and the
  line under the bars opens every day.
- The layout check's finger step now fails the check when the page does not scroll. No browser has run it in this form.
- A cost widget with a condition and more than 500 rows of project, agent and model still misses what is in Everything else.
- Going back to an older hub: a saved cost widget says its source is no longer offered; limits are ignored and stay until the widget is saved there.
