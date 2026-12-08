# Approvals on the Projects front page - 2026-12-08 (Claude Duet)

Hub 1.82.0 (client unchanged, aihub-1.34.0). Erek asked: "approvals should be a clickable widget on the main page". Portal only: no new ops,
tables or settings on the hub.

- The Projects front page has an Approvals panel (static/js/approvals-widget.js) above Agents now, in both looks. It reads the same
  approvals inbox as Settings, Approvals (approvals_inbox) and says how many wait and of which kinds ("3 waiting for your yes: 1 deploy,
  2 removals"), or "Nothing is waiting for your yes." The oldest four show as rows, then "+N more".
- Each row's name (kind, what, project, who asked, when) is a button that opens Settings, Approvals at that item: the tab scrolls to it,
  focuses it and flashes it once (approvals.js approvalsFocusOn; with reduced motion an outline instead). An item decided meanwhile says so.
  All approvals opens the tab.
- Each row's buttons are Settings, Approvals' own (approvals.js approvalsRow): Approve and Decline (Allow and Dismiss for a removal),
  Enter its code for a computer asking to sign in, Show changes for a skill version or hub-wide memory change, Open it for a pull request or
  issue. So a yes asks the same question, needs the same fresh sign-in (STEPUP) and is checked against the same role on the hub; nothing
  new can be decided from the front page.
- Who sees it: whoever may read the inbox (portalMay approvals_inbox: the hub's own account, its owners and admins whose role includes
  approvals). Anyone else never sees the panel. People who decide in their own projects on a hub for more than one person keep their own
  page (me.html), unchanged.
- It refreshes every 30 seconds while Projects shows and the tab is visible, on coming back to the tab, and after every decision anywhere in
  the portal (approvalsLoad paints it). The Settings, Approvals tab count updates with it.
- It is a .panel, so the see-through setting (1.77.0) applies to it. On a phone the buttons drop under the name.
- Tests: hub_tests/approvals_widget_cases.py (wiring) and portal_tests/approvals_widget_test.js (the panel in a small stand-in page: counts,
  kinds, rows, +N more, clear state, hidden without the right, opening an item). Layout check: the seeded deploy that waits shows on the
  Projects view at every width.
