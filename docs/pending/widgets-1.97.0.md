# Widgets: charts, column filters and Right now's tiles - 2026-12-08 (Claude Duet)

Asked for by the owner on Dec 8, 2026: take any of the four tiles on Projects off, build graphs, and keep only the rows where a column has a
value (the Audit trail's "Fail" search also matched ok entries whose details mention a failure).

- **Right now's tiles** come off one by one in Customize (chips under Right now), as long as one stays; a tile taken off makes no read and the
  rest share the row. Owners can set them in the layout people start with too. Layout key `hidden`: `{"right-now": [...]}`.
- **Charts**: a new display, A chart, on Saves, Computers, Agents, Waiting for a yes, Quick tasks, Activity, Board and Audit trail. By day as
  bars or a line, or by a column as bars across or a donut.
- **Only rows where**: up to three conditions on a source's columns (contains, is, is not, does not contain). Tables now head their columns.
  Audit trail conditions on Outcome are asked of the hub as well.

Code: hubstore/widgets.py, static/js/widgets.js, static/ui/glance.js, static/style.css, static/ui/ui.css. Tests: hub_tests/widget_cases.py,
portal_tests/widgets_test.js. Docs: docs/widgets.md.

Not tried on a real hub yet: the charts' look in both themes and the Animated look beyond the layout check.
