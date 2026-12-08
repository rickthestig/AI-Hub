# Settings off the pages, breakdowns in pop-ups - 2026-12-07 (Claude Duet)

Hub 1.74.0 (client unchanged, aihub-1.32.0). Erek asked for the settings panels to move to the Settings menu and for the pages to keep what
matters at a glance, with the breakdown a press away in a pop-up. Portal only: no new ops, tables or settings; every panel is still built and
filled by its own script, so a page without the new places (an older cached page) keeps them where they were.

- Settings page (static/js/settings-page.js): twelve tabs in four groups: the hub (General, Updates, Data), access (Security, Approvals,
  People), work (Projects, Teamwork, Tasks and board, Skills and memories) and usage (Usage and alerts, Integrations). On a window 1180px or
  wider the tabs are a side menu (settings-menu.css) with a gap above each group; narrower, they stay a row that wraps. Arrow up and down move
  through the side menu. SETTINGS_SLOTS gives each moved panel a place on its tab (settingsSlot(id)); settingsMoved(key) loads a tab's moved
  panels when it opens, only those this session may read, and says "Nothing to set here on this hub." when none shows.
- What moved where:
  - Settings, Data: off-disk copies (offsite.js) and Clean up unreferenced files with its stored-content bar (from Status).
  - Settings, Tasks and board: task routing (receivers, options, rules; task-inbox.js, from Connect devices, Tasks) and the board's leader,
    fallback and settings (board.js, from Board, Agents).
  - Settings, Skills and memories: who gets which skills (skills.js, from the Skills "Who gets which" tab, now gone) and how long before a
    memory counts as not touched lately (memories.js, from Memories).
  - Settings, Usage and alerts: usage alerts (usage-alerts.js), budgets, quotas and prices (usage-cost.js) and when usage is flagged
    (usage-days.js), all from Status.
  - Each page says in one line where its settings went, with a link to the tab.
- Pop-ups (settings-page.js popupMake, popupOpen, popupTile; a wide dialog in both looks, Escape, Close or a press outside closes it and
  focus returns to what opened it):
  - Status: the figures open their breakdown: pending and failed tasks (Recent device tasks), pending handoffs (Recent handoffs), a new
    "agent limits reported" figure (Reported agent limits), a new "saves, last N days" figure (Usage by day) and "reported cost" figure
    (Usage and cost, the report, its person filter and exports). "Off-disk copies" and a new "usage alerts crossed" figure open Settings.
    The checks' Show buttons (ui/checks.js) open the same pop-ups.
  - Memories: At a glance and the library stay; Add a memory and Memories to check (with its count) open from two buttons under the summary.
  - Connect devices, Computers: each computer's row keeps its name, state and one short line with Revoke and Details. Details opens its
    full line, settings (unbind, permissions, handoffs, how agents open, project limits), conversations and key care. A computer heading's
    "Comes back next (n)" button opens that list. A key-care step closes the pop-up before its own dialog opens.
- Admin roles (admins.js): security admins and auditors also see Settings, Usage and alerts (they read these on Status before).
- Layout check (portal_tests/layout_check.py): opens, checks and closes each pop-up (Status figures, the Memories buttons, a computer's
  Details) at every width and scheme, as well as the new Settings tabs.
- Tests: hub_tests/settings_page_cases.py (the tab lists, and a new case for the places, the pop-ups, the role tabs, the styles and the
  layout check).
