# Removal guard for several projects at once - 2026-12-07 (Claude Duet)

Hub 1.75.0 (client unchanged, aihub-1.32.0), the seventh of the small round-two features: the removal guard ("Removals need your yes",
hub 1.36.0) can be turned on or off for many projects in one go, from the Projects page.

- Projects page: a Removal guard button beside Show archived ("Removal guard (on for 3)") opens a pop-up with one row per project: a box to
  pick it, whether the guard is on, an open allow window and how many asks wait. Pick all, Pick none and Pick the ones that are off; archived
  projects stay out of the list until Show archived. Turn on for N and Turn off for N act on the picked ones; turning off asks first and says
  how many waiting asks it forgets. Each guarded project's card shows a small "Asks before removals" mark. Nothing else moved onto the page,
  per the 1.74.0 rule: key information on the page, the details in a pop-up.
- Settings, Projects: a Removal guard panel says how many projects have it on and opens the same pop-up (SETTINGS_SLOTS removal-bulk-panel).
  One project's allow windows and asks stay on that project's Settings tab and in Settings, Approvals.
- Store (hubstore/removal_guard.py): removal_guard_list() and removal_guard_set_many(project_ids, on). All or nothing: an id that is not a
  project changes nothing. Up to 500 at once; repeats count once. Turning it off forgets the asks, as for one project. Answers changed and
  unchanged.
- Rights: the same as removal_guard_set. One-person hub: the hub's own account. Multi-user hub: owners (the hub account, co-owners) and
  security admins change it; auditors see the list and the marks, the pop-up shows them read-only; people admins see neither. Both
  operations are portal only (ADMIN): agents, computers and other people's keys cannot call them (400 Unknown operation). Turning it on or
  off for several needs a fresh sign-in on a signed-in browser (portal_login.STEPUP), as for one. The pop-up's note on who may change it
  shows only on a multi-user hub.
- Audit: one line per project that changed (operation removal_guard_set_many, target the project), plus the audit trail's record of the call.
- Not turned on for any real project: the guard stays the owner's choice.
- Tests: hub_tests/removal_guard_bulk_cases.py; settings_page_cases counts the new slot; the layout check opens the pop-up from Projects.
- Untried by a person: the pop-up in the real portal at each width, a security admin and an auditor on a real multi-user hub, a fresh sign-in
  prompt on a signed-in browser.
