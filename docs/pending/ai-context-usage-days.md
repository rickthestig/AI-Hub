# Usage by day - 2026-12-03 (Claude Duet, for Erek)

Hub 1.34.0. A panel on the Status page under the overview: what each computer, app and person did each day.

- Store: hubstore/usage_days.py. `usage_days(days=14, tz_minutes=0)` (portal only, unaudited read) buckets saves (checkpoints, by the key
  label the server records in metadata.auth, else the reported device), projects handed off and taken (handoffs), quick tasks sent and taken
  (prompt_handoffs) and skill uses, per day at the viewer's midnight (the portal passes -getTimezoneOffset()). Rows carry the projects, models
  and agents (agent_status, matched by the save's session) behind the saves.
- Skill uses: skill_usage keeps totals only, so hubstore/skills.py now also writes skill_use_log (one row per get, file read or reported use;
  not sync deliveries), kept 120 days (USE_LOG_DAYS). New table only. Uses before 1.34.0 are not in the panel.
- Flags (`usage_settings`, kept in meta as usage_quiet_days and usage_busy_saves, audited): quiet = active on two days or more in the period
  and nothing for quiet_days (default 3); busy = a day with busy_saves saves or more (default 100). 0 turns either off. Flagged rows sort first.
- Portal: static/js/usage-days.js (both looks, before status.js): rows with a bar per day, a 7, 14 or 30 day choice and "When to flag".
- Tests: hub_tests/usage_days_cases.py.
- Not done: no per-person filter on a multi-user hub (the portal is the owner's), and no alert when a flag appears.
