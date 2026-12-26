# Test drive: around Home, search, Status, Settings, Skills (hub 1.307.0)

Faults F1 to F13 of the first list, and from the second F12 (Approvals on Home), F16 (Home, Agents now) and F19 (Review, "week", "routine").

## What changed
- **F1, F2, F19 search.** New `static/js/word-match.js`: one matcher and one list of everyday words (WM_SAID) for `settings-page.js`, `settings-intents.js` and `static/ui/command-palette.js`. Files stay under pages (`find-names.js`), but a file called exactly what was typed is first. Four new requests in Find a setting; Jump to offers those requests too.
- **F3, F12.** `style.css`: rows start at one place, the title is an ordinary widget title.
- **F4.** `tasks_list(open_first)` in `hubstore/tasks.py`; without it the order is as before. `status.js` keeps waiting rows in sight.
- **F5.** `widgets.js`, `help.js`, `style.css`: fixed height, focus in the search, Help opens with an empty search.
- **F6, F10.** `skills.js`, `memories.js`, `index.html`. A marked skill, or a text with a comment in it, stays raw.
- **F7.** `hub_status` has `clients_late` from `hub_health.py`; `checks.js` follows it. "Copies off the disk" is left out of what is fine while off, so the page says 33 things checked, not 34.
- **F8, F16.** `catch-up.js`, `waiting-count.js`, `approvals.js`, `approvals-widget.js`, `agents-now.js`. No new reads on a timer.
- **F9, F19.** `views.js`, `route.js` (#work-log, #work-log/item), `polish.js`; `board.js` (one line: the project's name). A menu kept before 1.307.0 keeps Review.
- **F11, F12, F13.** `route.js`, `updates.py`, `updates.js`, `git_link.py`, `account.js`, `app.js`, `home-calm.js`, `display.js`, `display-settings.js`, `part-folds.js`, `settings-menu.css`.

## Checks
`portal_tests/word_match_test.js` (111 phrases), `around_test.js`, more in `route_test.js`, `navigation_preferences_test.js`; cases in hub_health, lifecycle, git_link, updates and smalls.

## Untried and risks
- No real browser: heights, the ragged rows and the gaps are checked in the stylesheet only.
- Left out: a higher floor for "similar" skills. It is the owner's setting (Skills and memories, Search by meaning), and agents use it too.
- The words people use are a guess: add missing ones to WM_SAID.
