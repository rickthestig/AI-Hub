# Usage alerts and a person filter - 2026-12-07 (Claude Duet)

Hub 1.71.0 (client unchanged, aihub-1.31.0), the fourth of the small round-two features: lines on usage that alert once when they are
crossed, and a filter by person on Status, Usage and cost.

- Kinds (hubstore/usage_alerts.py): usage left low (an agent's meter the client reports for the board, or one the owner types in, at or
  under a share; any agent or one, any limit or one), tokens or cost over an amount in a day, week (from Monday) or month (the hub's months),
  a computer gone quiet (a key bound to a computer not seen for this many hours; only keys seen in the last 30 days count), and a busy day
  (this many saves or tokens today, optionally also this many times its usual day, the average of the 14 days before).
- Scopes: the hub, a project or agent (amount), one key, and on a multi-user hub a person or each person (amount). A person's own rule is
  about all their own usage or one of their own keys, nothing else.
- One alert per crossing: a state row per rule and thing crossed; nothing again while it stays crossed; it re-arms when the line is clear
  (usage back up, the meter reset, the computer seen, a new day, week or month). A changed rule starts over and may alert at once. Checked
  within a minute of a token report (usage_cost.UC_REPORTED hook) and every few minutes by the maintenance loop (usage_alerts_tick).
- Where alerts go: an admin's rule to the owner's destinations (the new `usage` alert event), the new `usage` webhook category
  (`usage.alert`, with the project for a project rule; `by` only when the webhook names people) and, while the owner shows people their own
  usage, the person it is about. A person's own rule goes only to that person's own destinations (notify_event only_people), never the
  owner's and never a webhook. Every alert is kept 90 days (at most 2000) and listed with the rules. Once, existing alert destinations get
  the `usage` event added (meta notify_usage_alerts); nothing alerts until someone makes a rule.
- Ops: usage_alerts (admin read, unaudited, auditors too), usage_alert_set and usage_alert_remove (owners); me_usage_alerts,
  me_usage_alert_set and me_usage_alert_remove (a person's own page; refused unless the hub has several people and the owner shows people
  their own usage). A person's rules wait while the owner hides their usage, and person rules wait on a one-person hub.
- Person filter (hubstore/usage_cost.py): usage_cost and usage_cost_export take person (a person's id, or owner for the hub owner's own keys)
  on a multi-user hub; the view returns person and people; the CSV name ends with the person. Budgets and quotas stay whole.
- person_data_delete counts and deletes a person's own rules, the rules about them and their alerts; person_export includes them.
- New tables only: usage_alert_rules, usage_alert_state, usage_alert_log.
- Portal: Status, Usage and cost: a person select (multi-user hubs) and a Usage alerts panel with the rules, an add form and the latest
  alerts (static/js/usage-alerts.js, usage-cost.js, style.css). Person's page, Your usage: "Your usage alerts" and "Latest alerts about you"
  (static/js/me-usage.js, me.html, me.css).
- Tests: hub_tests/usage_alerts_cases.py (24: each kind, one alert per crossing, re-arming, changes, webhooks, people, the person filter,
  deleting a person, tidying, wiring).
- Not tried: alerts reaching a real phone, Slack, Teams or Discord from eg-server; a real computer's usage-left report crossing a line; a
  real second person setting their own alerts; PostgreSQL.
