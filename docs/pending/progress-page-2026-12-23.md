# Show progress to someone (hub 1.260.0)

An owner makes a page that someone without an account opens to see how work stands: words the owner wrote, and steps whose state follows the board. A new address that opens without a
sign-in, so it is worth a review of its own. No page exists until an owner makes one, and the hub sends the address to nobody.

## Changed

- New: `hubstore/progress_store.py` (three tables, made early for holds and a project's deletion), `hubstore/progress_pages.py` (what a page shows, `outward_words`), `hubweb/progress_web.py` (the page),
  `hubweb/progress_ops.py` (nine portal operations), `static/js/progress-page.js`, `docs/progress-page.md`, `hub_tests/progress_pages_cases.py`, `portal_tests/progress_page_test.js`.
- `server.py`: a branch of its own in the Guard behind the calendar's, two routes, and `progress_ops.opens` beside `health_ops.behind`: a `progress_set` that adds a step, turns a page on or sets
  another end asks for the fresh sign-in of `progress_make`. So does `share_links_hub_set` with `on` true, since it opens every page and link again; `share_links_get` says how many
  (`reopens`) and the portal asks first. An owner of a hub before this release turned share links on without that sign-in.
- `hubweb/share_web.py`: `_page` takes a style of its own; the share page's answer is the same as before. `audit_web.py`: of these operations only ids, the end, how long a note is and how many steps.
- `share-links.js`: the panel is called Pages people outside can open and lists the progress pages too. The switch is the old one (`share_links_on`). `share_links.py`: the words of two answers.
- One line each in `store.py`, `data_rules.py` (hold, export without what opens a page), `revisions.py`, `project_copy.py` (stays behind), `admins.py`, `portal_login.py`, `operations.py`, `detail.js`,
  `handoffs.js`, `project-tools.js`, `settings-intents.js`, `glossary-terms.js`, `audit.js`, `index.html`, `style.css`, and the guides on share links, copies, the demo hub and security.

## Differences from the plan

- `progress_visits` is not there: the page keeps a count and when it was opened last, and `progress_pages_get` has both.
- A task for a person: `people_state` gives a moment, which is the day before in UTC for somebody east of Greenwich. The page reads the zone of the date as well (tz, utc_offset, no word) and shows the day
  that was meant.
- An item that is being broken into tasks, or that needs somebody before any of its tasks went out, is Not started: nothing has begun.
- A step shown as started never goes back to Not started, so a board task put back in To do reads In progress.
- A note can be changed or taken away. A page that people outside read must be correctable.
- Text such as "Access token: abc" is refused, though a save would only store it: this check is stricter, since the reader is a stranger. Written without the colon it goes through.
- The steps and notes tables carry the project as well, as other tables do for holds and exports.

## Checks

`ProgressPageTests`, `ProgressStateTests`, `ProgressLeakTests` (a word of its own in every text column of the board and the tasks for people, in project, files, memory and scratchpad; the page in every
state), `ProgressHttpTests`, `ProgressPortalTests` (the form to a visitor over a real server). The first four also on PostgreSQL 16.
The whole suite with 2 workers and a budget of 840 s (540 s was not enough on this machine): 3505 tests, the 7 known failures and no other.

After a review (K-A), each with a test that fails on the code before: the switch, exports of a security admin (`DR_OWNERS_ROWS` in data_rules.py), names past the eighth, who a page is for,
a person's task that moved to another project, a half-written note, a visit while a save holds the database (0.25 s, then counted later), and the day of "Updated".
A share link still waits for the database to count its visit: that part is older and was left as it is.

## Risks

- A link is passed on. Said where it is made; hence the end after 90 days, New address, Turn off.
- "Updated" for a step that started is the day its work last went out; for one that was done and put back it is the day the hub noticed.
- The board's words stand in the field when an item is ticked, so an owner who doesn't read them puts them outside. The form says so, and Look at it shows them.
- A first name of somebody on the hub is asked about only as it is written ("Will", not "will").

## Not tried

No real browser: the look at 390 px, in print, with a screen reader and in Look at it (a shadow root with the page's own style) was not seen, nor dragging a step. No real proxy.
