# What is open to the outside, 2026-12-23

Hub 1.270.0, client unchanged.

## What changed

- `hubstore/open_doors.py` (new) reads every way in from where its feature keeps it; no table, no setting. `hubweb/open_ops.py` (new): one read, `open_doors`, for owners, security admins and auditors. Not for keys, MCP or the
  admin API.
- `static/js/open-doors.js` (new): a page of its own, the first in Settings, Security. Close calls the door's own operation. A figure on Status while something is open (`status.js`), an entry in Find a setting.
- `settings-page.js`: the new part "Open to the outside"; panels without a part of their own still go to "Agent stop and encryption"; a figure can lead to one panel of a tab (`settings:<tab>/<panel>`).
- `docs/open-to-the-outside.md` (new), `docs/security-overview.md`.

## Checks

- `hub_tests/open_doors_cases.py` (12 tests, SQLite and PostgreSQL 16): each kind is made over /api/rpc, is listed, says none of the secrets it told or their hashes, and is gone after its own Close; last use after a real
  visit; switches; roles; marks and order; 500 doors.
- `portal_tests/open_doors_test.js`: words, Close, late answers, no rights; once against a real server, where every door is closed with its own button. `hub_views_test.js` knows the new part.

## Untried

- A real browser at 390 px and a screen reader. A hub put back to 1.269.0 has nothing to undo: there is no new data.

## Risks

- "Opened by someone who left" goes by the name where a feature kept only the name (share links, progress pages, admin API keys, provisioning tokens, marketplace and plugin keys, other hubs): a renamed person shows too.
- Somebody who opens Security for the first time in a browser now lands on this page instead of Agent stop. A remembered part stays as it was.
