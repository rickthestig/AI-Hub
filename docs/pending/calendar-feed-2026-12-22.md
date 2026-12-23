# A calendar feed of what runs next (hub 1.255.0)

An owner makes an address that a calendar app reads: the next 14 days of the week page as events. Off until made. It is the first address since share links that opens
without a sign-in, so it is worth a review of its own.

## Changed

- New: `hubstore/calendar_feed.py` (table `calendar_feeds`, the text), `hubweb/calendar_web.py` (the address), `hubweb/calendar_ops.py` (five portal operations, owners only),
  `static/js/calendar-feed.js`, `hub_tests/calendar_feed_cases.py`, `portal_tests/calendar_feed_test.js`.
- `server.py`: a branch of its own in the Guard, as share links have. The path never goes to the audit trail.
- `hubstore/week.py`: `saved` on what is sent later, so the feed can tell a saved prompt's name from a quick task's words.
- `offboard.py`, `data_rules.py` (export without the hash, deletion), `key_moves.py`, `admins.py`, `portal_login.py` (fresh sign-in for make, new address, names), `audit.js`,
  `catch-up.js` and `week.js` (the button), `index.html`, `docs/week.md`, `docs/security-overview.md`, `users.py`, `scim.py`.

## For the copy of a project (table walk)

`calendar_feeds` has no project column: it is a person's, never a project's. Nothing to copy, nothing to leave.

## Differences from the plan

- No sealed copy of the address: the box shows it once and nothing would ever read the copy. Lost it: New address.
- The row is deleted on Turn off instead of being marked.
- The row of somebody who is disabled or no owner any more goes in that same change (admins.py `_no_owner`, users.py, scim.py), not at the next reading.
- Copy works on a hub at a plain http address (copy.js copyText).
- While the stop switch is on the feed is an empty calendar, not a 404: some calendar apps drop an address that answers 404.
- The tick also covers names of flows and scheduled tests, and its words say so.

## Checks

`CalendarFeedTests`, `CalendarTextTests`, `CalendarFeedHttpTests`, `CalendarFeedPageTests` (page scripts to a real server and back). Private words of every kind are put in and looked
for with both ticks.

## Worth knowing

The hub writes no request log, and the token is in no line of its audit trail. A proxy in front that logs requests logs this address too, as it does a share link's.

## Not tried

No real calendar app has read it. Google, Apple and Outlook may show an event's words or refresh times their own way. PostgreSQL was not run here.
