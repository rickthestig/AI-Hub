# Display choices for dates, times and money, hub 1.217.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/ usability Q-16 and feature idea 7; generic A9, A10, A14, A15. Release notes: docs/releases/1.217.0.md.
Built in a cloud copy with no browser. No operation, table or client change.

## What changed, and why

- `static/js/display.js` (new, loaded right after base.js; on a person's own page before me.js; on alerts.html too).
  The one place that formats: `fmtDateTime`, `fmtDate`, `fmtTime`, `fmtExact` (to the second, always with the zone: hover text),
  `fmtAgo`, `fmtWhen` (what a list shows: ago or exact, by the choice), `timeTag` (a `<time>` with `title` and `datetime`), `fmtMoney`,
  `weekStart`, `weekOrder`. The choices are one JSON value in localStorage, `aihub-display`, holding only what differs from the default
  (`clock`, `zone`, `zoneName`, `lists`, `week`, `usd`, `cur`, `rate`, `rateDay`). `displaySet` writes it, `displayApply` redraws every
  `time[data-t]` and fires `aihub-display`. It follows `aihub-prefs` (another device) and `storage` (another tab).
  It is NOT wrapped in a function, on purpose: other scripts call its names (portal_tests/private_names_test.js would refuse calls
  into a wrapped script). Nothing at its top level may throw: the portal's scripts are served as one bundle (server.py `_build_assets`).
- The wrappers (`displayWrap`): while a clock, a zone or the zone name is chosen, `Date.prototype.toLocaleString`, `toLocaleDateString`,
  `toLocaleTimeString` and `Intl.DateTimeFormat` get the choices as defaults, so the roughly 100 call sites that were not edited follow
  them too. Rules: off entirely while nothing is chosen (the browser's own functions are put back); what a caller passed (`hour12`,
  `hourCycle`, `timeZone`, `timeZoneName`) wins; a caller that names a language (`'en-CA'`, the way ISO-like strings are made) is left
  alone; `Intl.DateTimeFormat()` with no fields is left alone, because the portal reads the browser's own zone from it and sends it to
  the hub beside `getTimezoneOffset()` (routines, digests, the automation window); a re-entrant call passes straight through; if the
  browser refuses the merged options the caller's own call runs. The zone name is added only to exact times (hour with minutes) and
  never beside `dateStyle`/`timeStyle`, which refuse it.
- `static/js/display-settings.js` (new): the panel. `displaySettingsBuild()` is called by settings-page.js right after Appearance
  (panel id `settings-display`); on me.html it fills `#me-display` by itself. Controls keep their ids `display-*`.
- `static/js/prefs-sync.js`: `aihub-display` added to `SYNCED`. The account store needs nothing (hubstore/accounts.py takes any name
  that matches `ACC_NAME_RE` and a value up to 2,000 characters).
- `static/js/views.js`: `date`, `shortDate`, `ago`, `timeEl`, `paintTime` now call display.js; its 30-second repaint moved there.
- One-line edits, each a private helper routed through display.js: the "when" helpers of account, admin-api, admins, agent-keys,
  compliance, data-rules, deps, detections, flight-recorder, groups, integrations, key-hygiene, locks, marketplace, me, meaning,
  opencode-config, plugins, policy-code, profiles, provenance, restores, scim, scratchpad, share-links, trackers, usage-alerts; the "ago"
  helpers of widgets.js, ui/core.js, board.js (`boardAgo`), blockers.js (`uxAgo`), setup-discovery.js, deploy-targets.js;
  Home's "Updated" line (home.js, home-calm.js). Scripts that a node test runs alone keep their old text as the fallback behind
  `typeof fmtX==='function'`.
- Money: usage-cost.js, me-usage.js, approvals.js, catch-up.js, setup-discovery.js and six places in board.js call `fmtMoney`.
  Labels: "US dollars" in the three "Measured in" selects and the two price fields.
- Week: weekly-digest.js, memory-tidy.js and routines.js order their days with `weekOrder()`; the values sent stay 0 for Monday.
- Server text: seven `raise ValueError` time zone examples (chat_actions, plugins, maint_tests, deps, memory_check, routines,
  weekly_digest); `hubweb/share_web.py` `_date` and one message in `hubstore/board.py` print ISO dates.
- `static/style.css`: one block at the end, "Dates, times and money (hub 1.217.0)". `static/me.html`: the section and two script tags.

## Checks run

- `node portal_tests/display_choices_test.js`: 562 checks under US English, 435 with `LC_ALL=de_DE.UTF-8` (exact wording is only
  compared in US English), also with `TZ=America/Chicago` in the environment (the test sets UTC itself).
- `node portal_tests/private_names_test.js`, every other portal node test, `python3 portal_tests/palette_contrast.py`.
- `test_hub.DisplayChoicesPortalTests`, `DisplayChoicesAccountTests`, `DisplayChoicesPeopleTests`, `DisplayChoicesServerTextTests`
  (hub_tests/display_choices_cases.py): 10 tests pass.
- The full suite once in the cloud copy (2319 tests): the same environment-only failures and errors as /home/user/tools/baseline.txt
  (the EndToEnd MCP cases and `LinuxClientTests ... client/tests`, which timed out here instead of failing), plus one of this change's
  own, fixed afterwards: `ClashTests.test_the_pages` pins static/clashes.html to two scripts, so display.js was taken off that page
  again and the class rerun.

## Not tried in a real browser

- The panel's layout (390 px, 2560 px, both looks, both themes), the zone list with about 420 entries on a phone, the focusable
  example time.
- The wrappers in Safari and Firefox. Firefox has no week information for a language, so "from this browser's language" is Monday there.
- prefs-sync carrying the value between two real browsers (the account store side is tested).

## Risks

- Wrapping the browser's date functions is global. It is off until a person chooses a clock, a zone or the zone name; the first place
  to look if a time reads wrong after a choice is `displayMerge` in display.js.
- A page drawn before a choice keeps its plain-text times until that view refreshes; `<time>` elements change at once.
- Chosen zone, device zone: anything computed with `getHours()` or sent with `getTimezoneOffset()` still uses the device's zone on
  purpose. A person who picks another display zone and sets a routine for "09:00" is setting 09:00 in the device's zone, as the
  routine form's own label says.
- index.html, me.html, settings-page.js and board.js are edited by other features too: each edit here is one line or one tag.

## What remains

- About 38 inline `new Date(x*1000).toLocaleString()` calls still show seconds (21 in board.js Work Log tools, the rest one or two
  each in approvals, encryption, file-editor, files, guardrails, key-hygiene, people, project-templates, settings-page, share-links,
  status). They follow the clock and zone through the wrappers; they were left to keep this change small beside other work in those
  files. Replacing each with `fmtDateTime(x)` is mechanical.
- `static/js/usage-cost.js` asks "budget in dollars" in a native prompt that another feature replaces: it should read "in US dollars".
- board-views.js `bvMins` ("5 min", a duration) and helpers.js `dur` were left as durations.
- Server-rendered text left alone: `hubstore/weekly_digest.py` writes "Dec 14 to Dec 20" (a test pins it);
  `hubstore/automation_control.py` and `hubstore/maint_tests.py` write English weekday names (`%a`); about a dozen messages say
  "HH:MM UTC" (board, restores, usage alerts). The fix the audit suggests is to return the timestamp beside the text and let the page
  format it.
- The Clashes page (static/clashes.html) and the setup pages do not load display.js: a test pins the Clashes page to its two scripts.
- connections.js still asks for a key's expiry "in UTC (YYYY-MM-DD)".
- File sizes (Q-17) are not part of this.
