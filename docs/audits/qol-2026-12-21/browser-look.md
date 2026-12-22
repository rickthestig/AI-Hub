# What a look in a real browser found (2026-12-21, hub 1.210.1 live)

The owner signed in and the signed-in portal was looked at, looking only, at 1440, 900 and 500 px wide (light theme, sample of pages:
Home, Projects, one project, Board, Status, Settings). Not seen: the dark theme, a real phone at 390 px, touch, and pop-ups.
The four code audits beside this file stand; this page adds what only the eye finds.

## Fixed in 1.210.2

- **Phone menu strip.** Below 761 px the menu is one strip. "Try the shorter menu" (1.210.0) wrapped to three lines in it, the strip grew
  to about 86 px and every entry stretched with it, so the current page showed as a circle. The entries keep their own height now, the
  trial link stays on one line, and the 36 px gap under the hub's name (meant for the sidebar) is 8 px on a phone.
- **Project cards.** The "Latest:" box cut its text at two lines, but the top of a third line showed through the box's padding. The cut
  is on an inner span now.

## Seen working as 1.210.1 intended

- The tab title follows the page ("Board · AI Hub", "<project> · AI Hub").
- "5 files in revision 2" on a project's Files tab; Upload files is a button a keyboard reaches.
- Settings at 900 px: the tab bar wraps to three rows and scrolls away with the page.

## Seen, not changed

Outside the hub's code:

- A large heading with the site's own tagline shows under the sign-in card and at the foot of every portal page, and one more copy is
  added each time the page changes (twelve after a dozen page changes). The text is nowhere in this project, and only the bundled
  Agent Kit plugin is installed, so it comes from the web server in front of the hub. A new person sees it first.

Home:

- Three styles of card title on one page: large ("Needs your attention", "Deploys", "Recent projects"), bold body size ("Since you
  last looked") and small capitals ("SAVES", "COMPUTERS").
- The grid is ragged: Deploys, Recent projects and Workers start at different heights, and Audit trail and Approvals leave a hole
  beside them.
- The row under the title spreads four things across the full width, and three of them (File explorer, Refresh, New task above)
  look like plain text.
- Customize sits on the corner of the Agents now card.
- Recent projects mixes "14 h ago" with "12/13/2026, 7:35:50 PM", and the long form wraps to two lines.
- A failed task's row shows the worker's raw error text.

Board:

- The page is titled "Agent board"; the menu and the tab say "Board". Status is "Hub status" the same way.
- "Nothing open · 1 needs you" stands above a Needs you column that shows 0: the one is inside the folded Repeating jobs row.
- The toolbar mixes four looks in one row (pills, a solid button, text buttons, a larger label with a menu).
- The board rebuilds every card at least every 20 seconds (and after each 3-second stamp that moved) and does not put keyboard focus
  back (static/js/board.js has no focus restore), so a keyboard or screen-reader user loses their place.

Status:

- Tiles stretch to the tallest one in their row, so most are half empty.
- The same fact shows up to four times (a banner, a tile and two rows of Checks for the failed device tasks).
- "task(s)" and "file(s)" in several lines; the coloured top line on a warning tile stops short of its corners.

A project:

- The header takes about 300 px before any content at 1440 by 813: the name, a row of Pin, Archive and Delete, a row of New task,
  Deployment, Environment and Tools, then the tabs.
- New task is the solid green button here; on Home it is plain text beside a green New project.
- The Settings tab is 18 panels on one page. Its menus stretch 1000 px wide, two buttons there look like plain text, and several
  labels are internal words ("Receiver policy", "Scratch folder only").

Projects and Settings:

- 31 cards with no count and no filter by name; 13 carry the stand-in description; times are given to the second.
- No menu entry is marked while Settings is open at desktop width.
- Settings, Plugins: the "Skill or plugin" menu is a plain drop-down of 364 entries.
- Skills draws all 364 cards at once (the page's accessibility tree was about 377,000 characters).

## After 1.210.2 went live

Both fixes were looked at again at 500 px: the menu strip is one line high with the current page as an ordinary pill, and a project
card's "Latest:" box shows two lines and an ellipsis with nothing under them.
