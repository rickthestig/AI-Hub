# Steady times in the week and the calendar feed, and faults seen on the live hub (hub 1.258.1)

No new operation, table or setting.

## Changed

- `hubstore/week.py`: a routine or flow whose time had passed was shown at "now", and with an interval schedule every later run was counted from there, so its time, and its id in the calendar feed, moved with every
  look. They keep the rhythm of the planned time, as `routines_tick` and the flows do. A scheduled test with nothing planned yet counts from when it was made, as its own look does. `wk_flows` gives the planned time, `upcoming.py` shows a passed one as now.
- `hub_tests/calendar_feed_cases.py`: the test that failed on a deploy looks at its own rows, with the second reading 90 seconds later.
- `hubstore/cost_ledger.py`: attempts carry the task's `title`. `static/js/board.js`: the Task column, why a cost is unknown, no second title in a tool, labels that hold their field, the form of Scheduled tests.
- `static/js/helpers.js`, `access-keys.js`: `withBusy` remembers its button for a pop-up and gives it the focus back; no notice about a list on a page you left. `listEnd` and `fold` share one button.
- `static/js/base.js`, `views.js`: `noticeSettled`: only errors that a press raised leave, with that button's next success or a change of page.
- `static/js/markdown.js`: `mdInto`, for the start page and the state page on Overview.
- `static/js/agents-now.js`, `settings-page.js`, `static/style.css`, `hubstore/maint_tests.py` (words).

## Checks

`hub_tests/look_three_cases.py`, `portal_tests/look_three_test.js`; each fails on the code before it. 131 classes near the changes: 561 tests, OK.

## Not tried

The style changes and the focus were not seen in a browser.
