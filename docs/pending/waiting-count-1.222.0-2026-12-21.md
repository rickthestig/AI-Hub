# Count in the tab and recent messages, hub 1.222.0 (2026-12-21)

Source: docs/audits/qol-2026-12-21/usability.md, Q-12, Q-22 and feature ideas 3 and 4. Part of the owner's "Build all 15".

## What changed

- static/js/polish.js: polishTitleCount(n) and the count in polishTitle (two small edits; a count of 0 gives the title of 1.210.1).
- static/js/waiting-count.js (new; names start with waiting): one more wrapper on window.api that hears the answers of
  approvals_inbox (count) and board_list without a project (home.js groupHome's attention total, or the same count without it),
  waitingPaint (title and icon), waitingIcon (a dot drawn on a canvas over the page's own 32 pixel icon; every icon link is pointed at
  the picture and put back at none), waitingTick (every 30 s: asks again only a read whose answer is older than 60 s, 120 s in a
  hidden tab, that this person may make, never while offline-banner.js says the hub is down).
- static/js/recent-messages.js (new; names start with recent): a base.js noticeListeners entry, the list in sessionStorage under
  aihub.recent-messages.<path>, recentLooksSecret, the bell through shortcuts.js hubToolButton, and its list (.hub-pop).
- static/style.css: one block at the end; position: relative moved into the quick tools' base rule of 1.220.0.
- static/index.html: the two script tags.

## Design choices

- No new operation. "The same refresh" is Home's and the Board's own reads; the slow second round exists only so that a tab in the
  background, where the portal's timers stop, still learns that something waits. It is two reads a minute at most, against Home's
  six every 15 seconds.
- The bell is not in #page-header, which is hidden on a project page: it is in the quick tools row above it, on every page.
- The list is a button with aria-expanded and a small non-modal dialog, not an ARIA menu: its lines are text to read, not commands.
- The tab icon carries a dot, not the number: a number at 16 pixels cannot be read, and the title has it.
- A repeat the offline banner takes down is not listed; the answer to a press is.

## Checks

- node portal_tests/waiting_count_test.js (new) and polish_test.js, through hub_tests/smalls_cases.py.

## Risks, and what was not tried in a real browser

- Nothing was seen in a browser. The canvas icon: a browser that keeps showing the SVG icon, or that refuses a data: icon, shows the
  plain one; changing the hub's own icon while the dot is up puts the old one back until a reload.
- A background tab now makes two reads every two minutes; a sign-in that ended while it was hidden shows its prompt on return, as any
  read would.
- recentLooksSecret errs on the side of dropping: a message with a long mixed code (a revision hash) is not kept.
