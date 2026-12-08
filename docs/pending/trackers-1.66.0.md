# Issue tracker link for Jira and Linear - 2026-12-07 (Claude Duet)

Hub 1.66.0 adds item 12 of the business features: start a quick task, a project handoff or a board task from a Jira or Linear issue, and
post the result back to the issue as a comment (docs/trackers.md).

- Links (tables `tracker_links`, `tracker_items`, `tracker_seen`; hubstore/trackers.py): Jira Cloud (email + API token), Jira Server or
  Data Center (personal access token, optionally on the owner's network) or Linear (personal API key). Token and webhook secret sealed
  (`tracker-token:<id>`, `tracker-hook:<id>`); a Jira webhook secret the hub makes is shown once. Up to 20 links, 10 rules each.
- Starts: the trigger label (webhook or polling), a comment command (webhook only) or tracker_start in the portal. The hub reads the
  issue itself with the link's token; the webhook only names it. The link's own account never starts work. Scope limits to project or
  team keys; authors limits who may start work (webhook only, so no polling).
- Rules: first matching label, else the rule with no label: quick task (prompt_handoff_create), project handoff (handoff_create) or board
  task (board_add), with agent, model, project, size and instructions.
- Ends: one comment (result redacted and cut to reply_max, status only, or off), optional ack when it starts, trigger label off, done
  label on. Failed posts retry with back-off, up to 8 tries. Closed items kept 90 days.
- One-person hub: the hub account's work, starts at once unless needs_yes. Multi-user hub: act_as (hub account or a person's portal key:
  authorize, count_call and turned-away checks apply), needs_yes on and post status by default; approvals kind `tracker` for admins and
  project maintainers (/me). Changes need a fresh sign-in (STEPUP).
- HTTP (hubweb/tracker_web.py): POST /trackers/{jira|linear}/{link id}, 1 MiB, signature (X-Hub-Signature sha256 / Linear-Signature),
  time window (Jira 1 hour, Linear 5 minutes), replay mark. Refusals are tracker_signature sign-in entries. Its own public path in the
  Guard (server.py); background thread aihub-trackers (hubweb/maintenance.py).
- Portal: Settings, Integrations, Issue trackers (static/js/trackers.js); approvals inbox and /me show the issue.
- Proxies: SWAG needs the new `location ^~ /ai/trackers/` block (deploy/ai-hub.subfolder.conf.template); the standalone Caddyfile has it.
- Tests: hub_tests/tracker_cases.py (38), against stand-in Jira and Linear only.
- To try for real (Erek): Jira Cloud link + webhook secret; comment command; Linear link + signing secret; polling with Look now;
  multi-user act_as and a maintainer's yes.
