# Arrange: widgets you drag and resize, 2026-12-22

Hub 1.236.0. Cause: the owner, Dec 22: "keep working on improvements, like draggable and resizable widgets like in service now". No client change, no
new operation or table. Guide: docs/widgets.md, "Arrange".

## What changed

- hubstore/widgets.py: a layout may hold `place` {id: {x, w, h}}; WG_HOME names Home's own panels, which join the order only on an arranged page.
  `size` is kept beside it (wide above half), so an older hub reads the same rows. A layout sent without `place` (a tab from before the update) keeps
  the places there are; `place: {}` clears them.
- static/js/widget-grid.js (new): the sums. Twelve columns; a widget keeps its column, width, height and rank, never how far down it sits, so
  nothing overlaps on any screen. static/js/widgets-arrange.js (new): the Arrange mode. static/js/widgets.js draws an arranged page and saves.
- Saves go one at a time and only the newest of a page is sent, so a held key or a slow line cannot leave an older layout on the hub. An answer
  that comes while someone holds a widget waits. A save that fails puts the page back as the hub has it.
- static/js/home.js, home-calm.js: each panel is marked `data-part`; homeShow() hands them to the widget section when Home is arranged.
- `shown('projects')` counts Home too: built widgets on Home were read once and never again since Home got its own view.
- For everyone (owners): an arranged start layout keeps its places; "Use the page as I arranged it" copies the owner's page.

## Checks

- hub_tests/widget_cases.py (new cases for places, Home's panels, an older tab), portal_tests/widget_grid_test.js and widgets_arrange_test.js (new):
  mouse, finger, keys, Options, Undo, Escape, a phone, a small window, a held key, late and failed saves, a deleted widget.
- portal_tests/layout_check.py `arrange_pass`: the same in a real Chromium on the deploy gate, with a real mouse at 1400 and 900 px and real touches at
  390 px, then a reload. A fault there stops the deploy.
- An independent review found twelve faults the first tests missed (saves out of order, a failed save, a panel taken off that came back); all fixed,
  each with a test, but the two under Untried.

## Untried, and risks

- Safari and Firefox, a real phone and a pen. A set-height widget scrolls with the keyboard only in browsers that let a scrolling box take focus.
- A real hub for more than one person: locks and start layouts with places are tested on the test hub only.
- A very long page: rows are 4 px, and Chromium allows far more rows than eighty widgets need, but nobody has tried eighty.
