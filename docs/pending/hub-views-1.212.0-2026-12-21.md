# One-person and team views, hub 1.212.0 (2026-12-21)

From section E of docs/audits/qol-2026-12-21/generic.md (E2 option a, E3, the mechanical part of E6). Release note:
docs/releases/1.212.0.md. Built in a cloud copy with no browser; the version stamp and the tracking pages are the coordinator's.

## What changed

- New static/js/hub-views.js (index.html, after settings-groups.js and before route.js). The mode comes from portal_whoami (`mode`,
  which it already answered) through portalWho; until it answers nothing is folded or filtered. No new operation, no schema change, no
  client change.
- The fold. On a one-person hub each tab that has such panels gets one header panel `#hv-fold-<tab>` ("For teams and audits", built like
  the other Settings folds: `.settings-fold`, a button with aria-expanded) and the folded panels are moved to sit right after it, last in
  their pane. Closed, they carry `.hv-off` (display none), never `hidden`, so Find a setting still lists them. One choice for all tabs:
  `hub.settings.open.for-teams` in localStorage, synced by the existing `hub.settings.open.` prefix (prefs-sync.js).
- The list, and why (also in the script, above HV_FOLD):
  - Data: Legal holds (`settings-data-holds`): answers a legal request to keep records.
  - Security: Admin API and metrics (`settings-admin-api`): for IT tools and scrapers. Detections, Flight recorder, Signed provenance,
    Policy as code, Compliance evidence (`settings-detections`, `settings-flight`, `settings-provenance`, `settings-policy-code`,
    `settings-compliance`): what a security team and an auditor read. These five are each a part of the Security tab; a part with
    nothing left to show leaves the tab's menu while the group is closed.
  - Plugins: What this hub publishes (`market-publish`): this hub's own marketplace feed for other hubs.
  - Not folded, on purpose: the audit trail, guardrails, secret checks, key hygiene, share links, issue trackers, chat actions,
    browsing and installing from other marketplaces (one person uses them; the audit listed trackers and chat under E2, but a person with
    their own Linear or Slack would lose them from view). People, roles, groups, team sign-in, provisioning and hub admins were already
    multi-user only, and so were a project's Members panel and the "Other people's keys" rule of Changes wait for review, so no
    project-level panel needed folding.
- Ways in that open the group for the visit only (hvVisit, not saved): revealIn (wrapped: the search, openHubSettings with a panel, Jump
  to), an address that names a folded part at load (the hash as given, read before route.js rewrites it) or on hashchange. The group's
  own button saves. Find a setting gets one more intent while there is a group (pushed into SI_INTENTS, taken out on a multi-user hub).
- Needs a look: data_settings (open holds), detection_cases (counts.open), admin_api_list (expired keys). All three were already reads
  that are not audit-logged. Asked only on a one-person hub while the group is closed and Settings is opened, at most once a minute.
- Mine and Everyone: connections.js hands every key and who is reading to hvComputers and lists what comes back. Mine is keys with no
  person for the hub account, keys of their own person for a hub admin (`user` in tokens_list against `user` in portal_whoami). Choice:
  `aihub.computers.scope`, added to SYNCED in prefs-sync.js.
- Small edits in shared files: settings-page.js (the parts menu ignores `.hv-off` panels and exposes `t.sort`; the Hub mode form calls
  hvModeChanged), connections.js (three places), board.js (bTeamWords around four sentences), status.js (one), command-palette.js (one
  line), prefs-sync.js (one key), style.css (one block at the end), test_hub.py (one import).

## Checks run here

- portal_tests/hub_views_test.js passes: the rules, the fold on the stand-in page, the real tabBar and settingsSubs cut from
  settings-page.js and run with it, Mine and Everyone, and the places in shared scripts it relies on.
- hub_tests/hub_views_cases.py, 4 cases, pass: the mode in portal_whoami across a switch, whose each key is and which roles read the key
  list, the three quiet reads, and the node tests.
- portal_tests/private_names_test.js passes.
- The whole suite once, on a machine shared with other builds: 2313 tests, 8 failures and 16 errors. Against the cloud baseline (9 and
  15) the EndToEnd cases are the same; the one difference is `LinuxClientTests ... client/tests`, which ran out of its 120 seconds
  (an error) instead of failing. Run on its own afterwards it gave the baseline's result: 661 tests, the one `test_task_wrap` failure.
  Nothing under client/ changed.
- Not run: portal_tests/layout_check.py (no browser here) and the PostgreSQL run (no query was added).

## Risks and what was not tried

- No real browser. Unseen: the header's look in both themes, the count pill inside the heading button at 390 px, the row of
  buttons inside the open group, the chips above the computers.
- The deploy gate's sample hub is multi-user (portal_tests/layout_check.py seed), so the gate lays out Mine and Everyone on the
  Computers tab but never the closed group, and it now sees only the hub account's rows there (Mine), not a person's row.
- Moving panels: on a one-person hub the folded panels change place inside their pane. A script that later inserts something relative
  to one of them would follow it. A watcher keeps the group last when panels arrive later; if another script also insists on the last
  place it gives up after 20 moves in two seconds and leaves the order.
- After switching one-person to multi-user without a reload the panels go back before their old neighbour; one that had no neighbour
  left stays last until the next load.
- A one-person owner who had Security open on a folded part lands on its first part until they open the group.
- hvSwapIn rewrites four sentences only when it finds the exact words; if someone rewords one of them the swap silently stops.
- Left for a decision (not built): E4 (what agents are told about hub-wide memories), E5, E7 (carried-over defaults in the mode
  switch's confirm), E8 (limiting Update all computers and share links on a team hub).
