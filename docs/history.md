# Admin API and metrics endpoint - 2026-12-07 (Claude Duet)

Hub 1.65.0 adds item 11 of the business features: scoped admin API keys for IT scripts and a metrics endpoint for Prometheus or an
OpenTelemetry Collector (docs/admin-api.md).

- Keys (`aia_...`, table `admin_api_keys`, hubstore/admin_api.py): made in Settings, Security, Admin API and metrics (static/js/admin-api.js),
  shown once, hash only. Scopes are fixed operation lists: read, projects, keys, people (multi-user only), audit, metrics. Optional
  networks and calls a minute (default 60). Never: file contents, saves, deletes, restores, the hub mode, admin roles, break-glass, the hub
  account's sign-in, SCIM tokens or admin API keys (API_NEVER).
- One-person hub: the hub account makes keys; end date optional (at most 730 days); keys act as the portal; the keys alert.
- Multi-user hub: owners only make and change keys (fresh sign-in, STEPUP), security admins revoke, auditors and security admins list;
  end date required (1 to 365 days, default 90; a key without one stops); a key acts like a narrower admin (admin_preflight: never an admin,
  an admin's keys or the hub account's keys; keys it makes are people's); the admins alert.
- HTTP (hubweb/admin_api_web.py): /admin-api/v1/whoami, /ops, POST /ops/{op}, /metrics. Its own public path in the Guard (server.py); the
  web token, sessions and computers' keys never open it. Every operation is an audit trail entry "Admin API: <name>" via admin-api.
- Metrics: counts and times only, Prometheus text 0.0.4 or OpenMetrics 1.0 by Accept. Request counts and times by kind of path come from
  hubweb/http_metrics.py (Counted wraps the whole app). Gauges are gathered at most every 15 seconds.
- Proxies: SWAG needs the new `location ^~ /ai/admin-api/` block (deploy/ai-hub.subfolder.conf.template); the standalone Caddyfile has it.
- Tests: hub_tests/admin_api_cases.py (16).

---

# Git link push offers: ask before sending a passing revision - 2026-12-07 (Claude Duet)

Hub 1.63.0, client unchanged. Asked for by Erek for the two-way Git link: "add the offer to sync after each passing revision, as long as
there is not another revision queued in the next 5 minutes". Setup: docs/git-link.md, Ask before sending.

- Link settings push (each_save default, offer) and quiet (minutes, 5 default, 0 to 1440). push offer with ci_gate is refused (each would
  wait on the other).
- hubstore/git_link.py: with push offer, _gl_sync sends the hub's side only while an approved offer stands (_gl_approved) and never past its
  revision (_gl_push upto; _gl_reconcile send=False keeps the hub's side and reconcile=1 while Git's commits still come in). Revisions the link
  saved itself from Git (event_id git:, no key) do not count as newer (_gl_own_after).
- _gl_offers_tick (each git_links_tick): the newest revision passed (_gl_passed: deploy_heads live on every home, or saved when no home) and
  nothing newer for quiet minutes: one row in git_push_offers (new table) and the approvals alert. States open, approved, sent, declined,
  replaced (a newer save), closed (setting off). Approvals kind git, id git:push-<id> (item offer true); maintainers never decide one that
  holds their own key's saves. Chat approve works under the git kind.
- Portal: git-link.js setting and where the next offer stands (offer in git_link_get and git_link_status); approvals.js shows Git push.
- Tests: GitLinkOfferTests in hub_tests/git_link_cases.py (emulated home computer deploys).

---

# Agent board: task controller, worker agents and a supervisor, usage-aware delegation, last results and replies - 2026-12-07 (Claude Duet)

Hub 1.61.0. Owner's guide: docs/agent-board.md. Asked for by Erek: agents "delegate tasks to another agent on the same PC or a different PC
and have a weaker sub agent review it in order to save usage, with the stronger agent being a supervisor and handling the big tasks"; agents
"report what was last done" and the user can "send a message back to have them fix an issue from the hub"; a backlog board (to do, underway,
done), adding tasks, describing products that a model breaks into tasks, usage percentage of each service to pick who gets work, "one task
controller agent and worker agents on a lesser model that the controller checks in with", a controller "like opencode or some DeepSeek",
"make the user supply the key for this unless it is using the free open code DeepSeek, but let the user control what model is used".

- hubstore/board.py (new tables only: board_tasks, board_events, board_agents, usage_levels; settings in meta 'board', controller key sealed
  in meta 'board_key' for purpose board-controller-key). Columns todo, underway, review, needs_you, done, cancelled. kind product: broken
  into tasks by the controller (backend api: OpenAI-compatible /chat/completions with the owner's key through webhooks' _wh_url and pinned
  _PinnedHTTP(S); backend computer: a quick task to one of the owner's computers, default opencode with "deepseek flash free"; none).
  _tasks_from parses the answer (JSON tasks with title, detail, size, priority, depends by index); after MAX_TRIES bad answers, Needs you.
- Roster (board_agents): target (computer pc-…, client key or connector), agent, model, tier strong|worker, max_parallel, projects, enabled.
  Nothing is tied to particular computers. Work goes out as ordinary prompt handoffs from 'web', so a receiver's own agent.json rules decide;
  prompt_handoffs gained a `model` column (hint; clients aihub-1.27.0 honour it) and handoff_prompt a `model` argument.
- Tick: hubweb/maintenance._board (thread aihub-board, every BOARD_TICK=15 s, woken by BOARD_WAKE after a change) calls board_tick:
  _collect reads answers of handoffs out (PASS/FIX verdicts for reviews, out-of-usage replies mark the agent empty EMPTY_FOR, declines and
  failures retry elsewhere), withdraws tasks nobody took within checkin_minutes, then _plan/_hand_out send ready tasks to the agent of the
  right tier that is listening (task_routing receivers), under its limit, at or above min_left, with the most usage left. Review by a worker
  (or strong/off); after max_fixes a worker's task moves to the supervisor, a supervisor's to needs_you. Prompt handoffs and cancels are
  sent outside board transactions (db.connect is pooled per thread: never call other store writers inside BEGIN IMMEDIATE).
- Usage levels: usage_left_report (device op and MCP tool; meters five_hour, seven_day, spend_limit, monthly, credits as percent left with
  optional resets_at), board_usage_set (owner types a level), and spent agents from task_routing. Stale levels drop after USAGE_FRESH.
- Results: agent_status_report/agent_status MCP take `result` (redacted with hubstore/redact.py, cut to 4000) into agent_results;
  agent_status_list shows it (cut 300), agent_results_list (admin) lists them, agent_reply (admin) hands the owner's message back to that
  client and agent as a quick task with the result.
- Multi-user: add_by (owner|maintainers|members) and people_need_yes; board work only to the owner's own keys (_owners uses
  inbox._same_person, as the hub's inbox rule already requires for 'web' senders); people see their projects' tasks only.
- Access: ADMIN ops board_* (board_settings_set in portal_login.STEPUP; reads in admins._READS), DEVICE ops board_add, board_list,
  board_task_get, usage_left_report (READ_OPS for the reads; board_add in WRITES, SENDS and guardrails HANDOFF_OPS; a restricted key must
  name one of its projects). MCP tools in hubweb/mcp_board.py. Notify event 'board'. audit_web SECRET_WORDS add message, detail, result.
- Portal: static/js/board.js, Connect devices, Board tab (settings-page.js viewTabs): columns, card dialog (fix, approve, cancel, done, back to
  To do, remove), add task/product dialog, roster editor with usage left, settings with controller presets and a write-only key box, What
  agents last did with replies. agents-now.js shows "Last done". Layout check seeds a roster entry, tasks and a product.
- Client aihub-1.27.0: the Stop hook sends the agent's final answer as `result` (aihubclient/agents.report_status through api_opt, so an
  older hub still gets the report without it; OpenCode's plugin sends none yet); a quick task's `model` is tried first when that agent here
  offers it (aihubclient/tasks.candidates `resolve`, through switch_handoffs.resolve_model); the Claude status line reports five_hour,
  seven_day and spend_limit as usage left (switch_usage.report_usage_left: every USAGE_LEFT_EVERY=600 s or after a 10-point move, never twice
  a minute, in STATE_DIR/usage-left.json; a hub without usage_left_report is left alone for a day).
- Tests: hub_tests/board_cases.py (the controller's HTTP call is stubbed; no real API is called), client/tests/test_board_client.py.
- Hub 1.62.0 (Erek, Dec 7: "A default leader agent should be set with a fallback, and options for sub agents based on preference then
  availability, with the same preference then availability on main agents"; the server "should have an installed agent handing task
  breakouts, delegation and management, maybe small local agent or something like opencode or a openai compatible key stored securely";
  "the task should be sent to a PC that is usually on ... the requested primary orchestrator agent, or if none available the fallback one,
  sub agents should be sent to a computer that is mostly online and has the needed tools installed"; "The board should also be on a primary
  tab instead of nested in a tab"):
  - Leaders: settings 'controller' (the leader) and 'fallback', each backend none|api|local|computer (_leader_set validates; local forces
    allow_local and needs no key). Keys sealed per leader: meta 'board_key' (board-controller-key) and 'board_key_fallback'
    (board-fallback-key). computer with computer '' = auto: _leader_where picks the owner's listening, unrestricted computer that has the
    agent, uptime >= usually_on (default 80) once known, best uptime first. _leader_pick tries the leader, then the fallback; a leader that
    failed on a product goes into its avoid as 'leader:<which>' and last in line; the product's reviewer holds 'leader:<which>' while out.
    The leader's delegation and check-ins stay the hub's own loop on the server (no agent with tools runs inside the hub).
  - New tables only: board_ranks(entry, rank) for preference (board_agent_set rank 1..50, 0 clears), board_needs(task, needs JSON),
    board_uptime(target, hour, samples) ('*' is the hub itself; one sample per UPTIME_SLOT=300 s from board_tick before its early return;
    kept 14 days; uptime over 7 days, unknown for the first 24 h). Settings pick_by (preference|usage), usually_on, mostly_online.
  - _pick: skips 'online too little' (uptime < mostly_online, default 50) and 'lacks <tools>'; order (prefer fix agent, preference, usage
    left) or (usage left, preference), then uptime, then load. Tools = routing tags + client-reported tools (lookups._client 'tools',
    task_routing receivers 'tools'). Breakdown prompt lists known tools; _tasks_from keeps only known needs; tasks inherit product needs.
  - board_settings adds leaders_now and tools; board_agents adds rank, uptime, tools (and uptime, tools for listening computers);
    board_controller_test(which). MCP board_add takes needs.
  - Portal: Board is a main nav section (board-tab, #board-view; views.js, admins.js, route.js #board/<tab>, command palette), tabs Tasks,
    Agents, Leader and settings, Agent results (settings-page.js viewTabs 'board'); roster and settings are their own panels; leader and
    fallback blocks with presets, Auto computer, where each would run now; preference in the roster form; needs in the add dialog.
  - Client aihub-1.28.0: device_info 'tools' (found_tools: developer tools on PATH from a fixed list, names only, "gpu" with nvidia-smi,
    up to 200 characters).
- Not tried for real: real computers taking board tasks, a real controller API, local model or OpenCode leader, the fallback taking over
  for real, the Board section in a browser (the deploy gate's layout check is its first look), uptime over a real week, a real second
  person.

## Hub 1.64.0 / client aihub-1.29.0 - 2026-12-07 (Claude, from Erek's touch-up)

- Erek: the leader picks from installed agents and their models (Claude with opus/mythos/fable, Codex/ChatGPT models, OpenCode), not only
  OpenCode; sub agents can be any agent and model (Claude Sonnet, GPT Sol, OpenCode's free DeepSeek Flash, Mistral 4 Large or GLM 5.3 on the
  computers that run his bridge); "by tools i meant agents on each pc, as the agents can fetch any tooling they need". Nothing is a fixed
  list of his: every computer reports its own.
- hubstore/agent_catalog.py (new table agent_models(device, agent, name, models JSON, unattended, at); rows go with the key). Device op
  agent_models_report(agents={agent: {name, models, unattended}}) replaces the key's list (limits 40 agents, 400 models each, 2000 in all,
  model 120 chars); READ_OPS and UNCOUNTED. _catalog(c); model_matches(wanted, models) = exact or every word in the id, like the client's
  resolve_model.
- task_routing._receivers rows: agents = enrolled info agents + catalog agents (fixes funnypc's 200-char cut once on 1.29.0), models
  {agent: [..]}, names, unattended (set, or None when the key reported nothing: an older client is not held to it). 'tools' is gone
  (lookups._client too).
- board.py: tool needs removed (board_needs CREATE dropped; the old table stays unused in existing databases; board_add/board_task_add
  have no needs; breakdown prompt has none). _lacks(key, agent, model): not installed / out of usage / cannot run unattended / no model
  like X (model only checked when the key reported a list). Roster target '' (ANY) = any of the owner's computers that has the agent (and
  model): _place picks per task (usage left, uptime, load) and an ANY entry's avoid is '<entry>@<key>', so a failed computer is skipped
  next time. Agent required for ANY. Leader 'computer' backend: agent any installed (default opencode), computer_model checked through
  _lacks on Auto and on a named computer. board_settings and board_agents return installed: [{agent, name, models, computers: [{target,
  label, listening, uptime, models, unattended}]}].
- Portal (board.js): "Agents on your computers" list with Add as worker / Add as supervisor; roster form's computer list starts with "Any
  computer that has the agent (and model)"; agent and leader agent selects from installed agents; model fields with a datalist of the
  reported models (still free text).
- Client aihub-1.29.0: found_tools and device_info 'tools' removed; agent_catalog() (modelswitch.detect + list_models + headless_argv);
  report_agent_models() from the receiver's check-in and enroll (looks at most hourly, sends on change or daily, quiet a day on "Unknown
  operation", never raises; state in agent-models.json beside the config). Claude Code models add fable and mythos (aliases not tried on a
  real Claude Code). Codex: models_from 'codex_config' reads model lines of ~/.codex/config.toml (CODEX_HOME) and slugs in
  models_cache.json. tasks.wanted_model: for an agent with no listing command, an exact plain model id goes through as given.
- Not tried for real: the catalog from real computers, Claude's fable/mythos aliases, Codex model discovery on a real install, bridge
  models through OpenCode, ANY placement with real computers.

---

# Two-way Git link: saves become commits, commits come back, pull requests and a CI gate - 2026-12-07 (Claude Duet)

Hub 1.60.0, client unchanged (aihub-1.26.0). Erek's business features queue #10. Setup: docs/git-link.md. Asked for by Erek: users should
"be able to control which computers and agents can touch the code", and "the multiuser vs single user should have different options, as
multiuser would need more controls than single user".

- hubstore/git_link.py (the link, its rules, sync, CI gate, pull requests, ops) and hubstore/git_remote.py (the only code that talks to GitHub
  or GitLab: REST only, no git binary; requests go only to the checked address, pinned, no redirects, like webhooks). New tables only:
  git_links, git_link_files, git_link_revs, git_ci, git_ci_holds, git_proposals, git_proposal_files, git_conflicts.
- Sync: hubweb/maintenance._git (thread aihub-git, every GIT_TICK=5 s, woken after a save) calls git_links_tick. Each hub revision is one
  commit (Git Data API: blobs, tree, commit, ref update with force false; a moved branch is a race that retries), authored by the saver
  (a person on a multi-user hub; the link's author_name/author_email otherwise), message trailers Hub-Revision and Hub-Project, optional
  Hub-Agent and Hub-Key (who_trailers). Never a co-author line. More than SQUASH_OVER=20 behind, or the branch moved meanwhile: one commit
  naming each revision. Git's commits come back as one revision "From Git: ..." saved with checkpoint(merge=True); same-line clashes pause
  the link (git_conflicts) until git_link_resolve keep hub|git, or on_conflict hub|git.
- Rules: save_hooks register_check refuses saves from a key, computer (pc- fingerprint), agent (agent_status name for the session) or, on a
  multi-user hub, person or group whose rule is propose or block; the strictest match wins; defaults owner (commit) and people (propose).
  A replaced key keeps its rules (key_rotations). The portal ('web') is never limited. Agents: MCP git_link_status and git_propose
  (hubweb/mcp_git.py; RPC ops with the hub naming the key, access WRITES/READ_OPS).
- Pull requests: git_propose opens hub/<id> branch and a PR (MR on GitLab); approvals kind git (approvals_source, approvals_decider,
  approvals_mine_source for maintainers when approvals_by is maintainers, never their own). ci_to_merge (default on for multi-user) refuses
  approve until checks passed. Decided at the forge is noticed (_gl_proposals_tick).
- CI gate: tasks._queue GATES/GATED hooks hold a project's sync until the checks on its commit pass (git_ci, git_ci_holds); failed alerts the
  owner (notify event git); no_ci allow|hold after ci_grace minutes; owner can still send it from Approvals (approvals DEPLOY_NOTES and
  deploys HELD_NOTES show the checks).
- Token sealed for 'git-token:<project>' (hubstore/sealed.py), never returned. git_link_set and git_link_resolve need a fresh sign-in
  (portal_login.STEPUP). Admins: git_links_list, git_link_get read-only (hubstore/admins.py).
- Private files never cross (clean_path refusals, client files, archives, keys, databases, exclude patterns); files over MAX_FILE stay in Git.
- Portal: project Settings tab, Git link (static/js/git-link.js, rendered from handoffs.js renderDetailExtras); approvals.js shows pull
  requests and the checks on held deploys; me.js shows checks.
- Tests: hub_tests/git_link_cases.py against hub_tests/fake_forge.py (an emulated GitHub and GitLab, including the CI and merge APIs).
- Not tried for real: a real GitHub or GitLab repository and token, real CI, GitHub Enterprise or self-managed GitLab, the portal panel in a
  browser, a real second person on a multi-user hub.

---

# Event webhooks and chat actions - 2026-12-04 (Claude Duet)

Hub 1.59.0, client unchanged (aihub-1.25.0). Erek's business features queue #9: signed webhooks for saves, handoffs, approvals, locks and
sign-ins, and acting from Slack or Teams (approve, send a quick task, daily digest). Setup: docs/chat-and-webhooks.md.

- Sealed settings: hubstore/sealed.py seals text with AES-256-GCM under a key derived (HKDF) from the web token file, so webhook addresses
  and secrets and the Slack and Teams secrets are never plain in the database, a backup or a log. A changed web token means entering them again.
- Event webhooks: hubstore/webhooks.py, tables `webhooks` and `webhook_events`, meta `webhooks_state`. Standard Webhooks format and
  signatures; events come from the audit trail (cursor) plus approval.waiting from the approvals inbox; backoff 30 s to 12 h, then a pause
  and an alert; 410 pauses at once; 3 days kept for webhooks that are behind; SSRF guard pinned to the checked address, no redirects.
  `data.by` only with the webhook's people setting (default on for one person, off for a team). Owner ops webhooks_list, webhook_add,
  webhook_set, webhook_secret_rotate, webhook_remove, webhook_test (add, set, rotate need a fresh sign-in).
- Chat actions: hubstore/chat_actions.py (tables `chat_links`, `chat_link_codes`, `chat_seen`; meta `chat_actions`) and hubweb/chat_web.py
  (POST /chat/slack, /chat/teams; the Guard lets them through with no portal or key auth, the handlers check the signature, time and
  replay). Commands help, link, waiting, approve, decline, task, digest, unlink. A chat account is linked by a one-time code made in the
  portal at a fresh sign-in (chat_link_code for the hub account and hub admins, me_chat_link_code for people) and acts with that account's
  rights now: admins through admin_may, people through approvals_mine and their own portal key (authorize, count_call). Audit entries
  chat_link (sign-in), chat_unlink, chat_approve, chat_decline, chat_task, chat_signature (refused sign-in).
- Daily digest: event `digest` (opt-in per alert destination), sent by chat_digest_tick from the new background thread
  hubweb/maintenance._integrations (webhooks every 5 s, digest every 30 s). Approvals alerts to Slack or Teams get a line on answering from chat.
- Portal: Settings, Integrations (static/js/integrations.js); a person's page, Chat accounts (static/js/me-chat.js).
- Proxies: SWAG needs the /ai/chat/ location (deploy/ai-hub.subfolder.conf.template); Caddy and deploy/host pass it already.
- Not tried for real: a real Slack app or Teams outgoing webhook, a real receiver, the portal panels in a browser.
- Tests: hub_tests/chat_webhooks_cases.py.

---

# Restore one project or person from a backup - 2026-12-04 (Claude Duet)

Hub 1.56.0, client unchanged (aihub-1.24.0). The improvement "Restore one project, or one person's work, from a copy without rolling back
the whole hub" (Settings, Data, Restore from a backup; design in docs/design.md).

- Pick one of the hub's backups or an off-disk copy (folder, bucket, or the copy waiting for a computer), open it, and see each project and
  person in it against the hub now. An off-disk copy is fetched, checked and opened with the hub's key once, and removed 30 minutes after
  its last use.
- A project the hub has: a preview of the files added, changed back and removed, the memories put back, and who changed those files since
  the copy. The restore is one new revision on top of the history, so it can be undone from History. Options: keep files made since the
  copy, memories or not, and undo only one key's (or on a multi-user hub one person's) changes that nobody else touched.
- A deleted project comes back with its history, memories, per-file versions, settings and (multi-user) members and groups, under its old
  name unless another project has it. Stored files the hub dropped are copied in from the copy and checked against their hashes.
- A person (multi-user hubs): account, hub role, memberships, groups and guardrail rule. They come back switched off; keys, sign-in, admin
  role, alert destinations, budgets and quotas never come back.
- Legal holds: a restore only adds, so history stays and replaced memories are copied under the hold. Owners only, after a fresh sign-in;
  every preview and restore is an audit trail entry, and each restore sends the 'data' alert.
- Tests: hub_tests/restore_cases.py (17).
- Not tried for real yet: the panel in a real browser, a restore from a bucket or a computer's copy, a big project's off-disk copy (time and
  disk), a person restore on a real team or with an identity provider.

---

# Retention, legal holds and data export - 2026-12-04 (Claude Duet)

Hub 1.55.0, client unchanged (aihub-1.24.0). The business feature "Retention, legal hold and data export" (Settings, Data; design in docs/design.md).

- Retention times for quick-task and handoff prompts, replies (and deploy task output), agent activity (Agents now rows, ended locks) and the
  audit trail. Unset kinds keep their built-in times (30, 30 and 14, 7, the trail's own days), so nothing goes sooner unless an owner says so;
  an hourly tick (data_rules_tick) applies a shorter time without waiting for new work. Nothing is purged automatically beyond those tidies.
- Legal holds on a project, or on a multi-user hub a person (with every key they hold or held while it was open). While open: the tidies skip
  what it covers, pruning history and deleting the project or person are refused (a 400 that names the hold), and anything a code path still
  removes (a revoked key's Agents now rows, a memory saved over or deleted) is copied to hold_copies by SQLite triggers. Ending a hold needs a
  reason; its copies stay until an owner clears them.
- Export one project or one person as JSON (history, memories, handoffs, tasks, scratchpad, locks, members, token reports, Agents now rows,
  audit entries, holds, copies; capped rows say which were cut). A hold never stops an export.
- Delete one project or one offboarded person: a preview, then the name typed. Audit entries stay for the trail's kept days; what a person
  made in projects stays, as offboarding keeps it.
- Roles: auditors read the tab; security admins also place holds and export (never an admin's data); retention, ending holds, clearing copies
  and deletes are owners', each after a fresh sign-in. Every change and export is an audit entry and the new 'data' alert (no hold reasons).
- One-person hubs get project holds, exports and deletes only; person options are multi-user. Nothing names a computer.
- Tests: hub_tests/retention_cases.py (21); the layout check seeds an open and an ended hold.
- Not tried for real yet: the Data tab in a real browser, a hold kept over weeks on the live hub, exports of a large project, the 'data'
  alert to real destinations, a person delete on a real team.

---

# Portal keeps your place, sign-ins come back, quick tasks say why they wait - 2026-12-03 (Claude Duet)

Hub 1.53.0, client aihub-1.23.0. Three portal problems Erek reported: quick tasks to computers did nothing, the "you come straight back"
popups landed on Projects, and a reload always went back to Projects.

- Reload: new static/js/route.js keeps the view, the open project, its tab and an older revision, and the tab of Connect devices, Skills and
  Settings after the # (history.replaceState, so no extra history entries) and opens it again on load or when the address changes.
  #project/<id>/<tab>/<revision>, #connections/<tab>, #skills/<tab>, #settings/<tab>, #memories, #status; Projects has none. Loaded after
  settings-page.js, before app.js, which calls routeStart. portal_tests/route_test.js runs it under node (settings_page_cases).
- Popups: base.js stepUp and the sign-in after a session ends pass pathname plus # as next; a hub admin's team sign-in step-up and the
  person's page (me.js) do too. hubweb/sso_web.py keeps next beside the session ref in the step-up request (a request from before 1.53.0
  holds the ref alone) and the Confirmed page goes straight back. A reload whose portal session has already ended still lands on Projects
  after signing in: that sign-in page is the server's and cannot see the #.
- Quick tasks: hubstore/prompt_handoffs.py now warns the sender when the computer's receiver has not asked for tasks in 5 minutes (from
  routing_seen), not only when its client is too old, and the portal's list gives each stuck task a hint (old client, receiver not running,
  receiver running but not taking it, a question nobody answered for 30 minutes, or the computer's own words). The Send to list marks
  clients too old to take tasks. Client aihub-1.23.0: the Linux notification's click on the notification itself ("default", all mako offers)
  counts as Open, and a computer with no desktop reports that instead of asking nobody (receiver_can_ask).
- Found on Erek's computers: CRINGEUS and SCHEWL run aihub-1.14.2 (no quick tasks); funnypc's mako never sent a yes; eg-server has no
  desktop, so tasks there need agent.json "tasks": {"mode": "auto", "from": ["web"]}.
- Not tried for real yet: the # restore and the step-up return in a real browser, the mako click on funnypc, a headless report from eg-server.

---

# Skill and memory review before sync - 2026-12-03 (Claude Duet)

Hub 1.52.0, client aihub-1.22.0 (no client change). First item after the business features in Erek's hub queue: new skill versions from
anyone but a maintainer wait, with their diff, until approved, and hub-wide memory edits wait the same way, so nothing reaches other
computers until someone approves it. docs/design.md, "Skill and memory review before sync", has the details.

- Store: hubstore/review_rules.py (rules in meta `content_review`, queue table `content_reviews`) and hubstore/reviews.py (inbox items,
  diffs, decisions, alert). New table only. Waiting changes never touch skill_versions or hub_memories, so sync, search and briefs skip them.
- One person or several: a one-person hub has off (default) or all, plus trusted keys; a multi-user hub adds others (its default), which
  lets members propose skills and hub-wide memories (before, they were refused) while viewers stay refused. Nothing names a computer.
- Deciding: the existing approvals inbox (no second inbox), with Show changes; hub maintainers decide others' changes on their own page
  when approvals_by is maintainers, never their own. A yes publishes as the proposing key; a no drops it.
- The approvals alert fires once per new waiting change and names who and what, never the text.
- Not tried for real yet: the new panels in a real browser, a real member proposing on a multi-user hub, the alert reaching real
  destinations, the diff on a maintainer's own page.
- Tests: hub_tests/content_review_cases.py; hub_tests/teamwork_users_cases.py updated for members proposing.

---

# Key hygiene - 2026-12-03 (Claude Duet)

Hub 1.51.0, client aihub-1.22.0. Next in Erek's business features queue (business features doc #3: a longest life with rotation reminders,
network limits per key, each key's last use, one button to revoke all of a person's keys and apps). docs/design.md, "Key hygiene", has the
details.

- Store: hubstore/key_life.py (settings in meta `key_hygiene`, the life check in token_auth) and hubstore/key_hygiene.py. New tables only:
  key_rotations, key_net_limits, key_use, key_life. Nothing is limited until the owner sets something: every new setting starts off.
- One person or several: on a one-person hub the settings are a computer's longest life, an app's, reminders and per-key networks; a
  multi-user hub adds people's own shorter life and people's networks, and revoke-all per person (People). Nothing names a computer.
- Replacing: key_rotate (now: new secret shown once; ask: the computer does it), key_rotate_own (client 1.22.0 does it when asked or a day
  before the reminder; `aihub.py rotate-key` by hand). Old key retires ten minutes after the new one's first use, else after 7 days (portal)
  or 1 day (computer); an unused self-made key is dropped and the old key stays. Audit key_replaced, key_replace_dropped.
- Networks: CIDR, local, anthropic; Guard 403 plus audit request_refused; warns before cutting off the address a key was last used from.
- Revoke all: preview, then confirm; signs the person out everywhere (an admin's), does not disable them; hub account's own keys owners only.
- Roles: security admin all of it; people admin replace and revoke-all; auditor reads the settings. Step-up for settings, replace, networks.
- Computers on clients older than 1.22.0 cannot replace their own key: Settings, Security, Key hygiene lists them (update with Update all
  computers or `aihub.py update`); their keys can still be replaced in the portal (Replace key, with the secret pasted into the config).
- Not tried for real yet: a computer replacing its own key on a real install, network limits behind SWAG and Cloudflare (the address comes
  from X-Real-IP, as the audit trail's does), the new portal panels in a real browser.
- Tests: hub_tests/key_hygiene_cases.py (21 tests).

---

# Logo and tab icon

Asked on 2026-12-03 (Erek's task): "The hub logo should be the tab logo, business should also be able to set their own logo". Hub 1.50.0.

- The hub's own mark: the sidebar's mark (static/index.html, `.brand .mark`) is now the tab icon's hub and spokes (static/favicon.svg's
  shapes on its 32-unit grid, drawn in the accent tile like before); it was an arrow. Circles are filled through `.mark svg circle`.
- Every page links the tab icon from oauth/assets/ (index.html and me.html as `oauth/assets/...`, alerts.html and login-setup.html as
  `../oauth/assets/...`), the public address the sign-in pages already used. It serves the static files unless the owner set their own.
- The owner's own pictures: Settings, then Name, logo and links (static/js/hub-identity.js; the Settings page's General panel opens the same
  dialog). Choose logo (also makes the tab icon from it), Choose tab icon (separate), Use the hub's own, and "Show the hub's name beside your
  logo". The browser draws the picked file (PNG, JPEG, WebP, GIF or SVG, up to 8 MB) onto canvases and sends only PNGs: a logo 128 pixels
  tall (96 or 64 if too big; at most 1024 wide, at most 8:1) and the icon at 32, 180 (on white, for phones), 192 and 512. Files are read as
  data: addresses because the portal's CSP allows data: images, not blob:.
- Store: hubstore/identity.py table hub_branding (name logo or icon-N, data, sha256, width, height, at) and meta branding_show_name.
  hub_branding() (also inside hub_identity()) says logo, icon, show_name, hide_name and version (12 hex of the stored hashes, or default),
  which pages add as ?v= so browsers fetch a new picture. Op hub_branding_set(logo_base64, icons_base64, show_name): '' and {} go back to the
  hub's own; icons must come in every size at once. Not in any admin role, so only owners (the hub account and co-owners) call it; audited,
  and audit_web leaves out every argument with base64 in its name.
- Checks: hubstore/images.py (not a store area). PNG only; every chunk's CRC, a valid non-interlaced IHDR, the image data must unpack to
  exactly the header's size (no bombs, nothing cut short), nothing after IEND, no unknown critical chunk; only IHDR, PLTE, IDAT, IEND, tRNS,
  sRGB, gAMA and cHRM are kept, so text and EXIF never reach the public address. SVG is never stored. Limits: logo 256 KB and 1024 px,
  icons 32/160/160/512 KB at exactly their size.
- Served: hubweb/app_icons.OWN_ASSETS and own_asset() answer /oauth/assets/{favicon.svg,favicon-32.png,apple-touch-icon.png,logo.png}
  (oauth_web.asset, with ETag and nosniff) and /app-icon/{icon-192,icon-512,icon-maskable-512}.png (server.py). favicon.svg then wraps the
  192 pixel PNG in an SVG `<image>` as a data: address. logo.png is 404 while there is no logo. With the owner's icon the app manifest lists
  only the plain icons, with ?v=, because their square is not drawn for a maskable crop. The alert icon (static/sw.js) follows /app-icon/.
- Shown: the sidebar (`.mark.own`, the logo up to 168 px wide and 32 tall, or the icon as a rounded square; the name can be hidden, and the
  link keeps it as its label), each person's page (me_info returns branding; me.js puts it above the hub's name) and the sign-in, consent
  and setup pages (oauth_page.logo_tag, the logo or else the icon above the form).
- Not tried in a real browser yet: the dialog's drawing and upload, the tab icon swapping after Save, the person's page and the sign-in
  page logo. Tests: hub_tests/branding_cases.py; hub_tests/icon_cases.py now expects the oauth/assets/ links.

---

# Security alerts, Teams and people's own alerts - 2026-12-03 (Claude Duet)

Hub 1.49.0, client unchanged (aihub-1.21.0). Next in Erek's business features queue (business features doc #4: alerts per
person, alerts on security events, a Teams format). docs/design.md, "Security alerts, Teams and people's own alerts", has the details.

- Security events (on by default; given once to older destinations, meta `notify_security`): `keys` (a key made, a computer signed in, an
  app connected), `networks` (a key used from a network it had not used before), `mode` (one person or several), and `people` now also
  covers a person added by hand or by a first team sign-in.
- Networks: hubstore/key_networks.py, table `key_networks`. IPv4 /24, IPv6 /48; local addresses and Anthropic's published ranges are one
  network each; CF-Connecting-IP only from Cloudflare's ranges. First network learned quietly. Guard checks computer and app keys once an
  hour per key and network (memory cache). Audit entry `key_new_network`. Only tells, never refuses.
- Teams: Workflows webhooks only (*.logic.azure.com /workflows/, *.environment.api.powerplatform.com /powerautomate/), Adaptive Card 1.4,
  no mentions, no links. webhook.office.com is refused (retired).
- People's own alerts (multi-user only): hubstore/notify_people.py, table `notify_person_targets`, page panel static/js/me-alerts.js,
  calls me_alerts, me_alert_push_add, me_alert_webhook_add (both step-up), me_alert_set, me_alert_remove, me_alert_test. Owner setting
  `people` off / push (default) / all. Alerts name the people they are about (`notify_event(people=)`); hub-wide alerts stay the owner's.
  Offboarding deletes their destinations; disabled people get nothing.
- Not tried for real yet: a real browser on the person's page, a real Teams channel, a real person's push, new-network detection behind
  SWAG and Cloudflare (the address comes from X-Real-IP, as the audit trail's does).
- Tests: hub_tests/alerts_people_cases.py (21 tests).

---

# Updates from GitHub releases and pushes, keeping your own changes - 2026-12-03 (Claude Duet)

Hub 1.48.0, client aihub-1.21.0. People download the hub from GitHub, so an install now keeps itself current from there: from the
latest release or from every new commit pushed to a branch, whichever the person who installed it chose. An update keeps the changes
and features someone added to their install, and asks only where they and the update changed the same lines. docs/design.md, "Updates
from GitHub", has the details; UPDATING.md is the owner's guide.

- Updater (release/template/update.py, updater/): brought up to date from the Nov 25 version (built for 1.14). New `configure` (repo,
  source release|branch|auto, branch, package folder, kept in update.json on the host, never set from the portal), branch pushes as
  updates (a new commit counts even with the same version; files checked against the commit's Git tree), `conflicts`, `resolve FILE
  --mine|--theirs|--merged`, `apply --prefer mine|theirs`, and `auto` for a timer. Exit code 11 means it stopped on conflicts.
- Keeping changes: backups/updates/installed.json and base/ record what was installed; each file is taken, kept, merged line by line, or
  left as a conflict, which stops the update before the snapshot. Files the package never had are never touched. Git clones merge into
  their own branch instead of refusing local commits. Older installs seed the record from MANIFEST.sha256 and the matching release.
- Hub: hubstore/updates.py (tables hub_update_requests, hub_update_reports), update_bridge.py (the updater's only way in: state and
  report), Settings, Updates in the portal (static/js/updates.js). One-person hub: Install, or installs by itself, check interval and an
  install window. Multi-user hub: always ask; the update waits in the approvals inbox for an owner (or the security admin role, if
  chosen). Declined updates are not offered again until Offer it again. Alert event `updates`; installs and decisions are in the audit
  trail.
- Approvals: KINDS gains `update`; approvals_decider() lets another area decide its own kind. Admin ops updates_status (read),
  updates_settings_set, update_check_now, update_choose; settings and choices need a fresh session (STEPUP).
- Clients: aihubclient/keep_changes.py and `.client-base/`: `aihub.py update` keeps a computer's own edits, merges where it can, and
  stops before writing anything on a conflict until `--keep-mine` or `--take-hub`.
- Tests: updater suite 67 (fake GitHub, fake Docker; run inside the hub suite by hub_tests/updater_cases.py, isolated from the hub
  tests' settings), hub_tests/updates_cases.py (11), client/tests/test_keep_changes.py (9).
- Not tried for real yet: update.py against the real GitHub repository and Docker on a real install, the timer, the Settings, Updates
  page in a real browser. Nothing was pushed to GitHub.

---

# Your own sign-in provider on a one-person hub - 2026-12-03 (claude-duet)

Hub 1.47.0, client unchanged (aihub-1.20.0). Erek asked that a single-user hub get SSO too, since many run their own provider in a
homelab, "just have it for the one account". The owner of a one-person hub can now sign in to the portal with their own OpenID Connect
provider (Keycloak, Authentik, Authelia, Entra ID, Google, Okta or any OIDC issuer). docs/design.md, "Your own provider on a one-person hub",
has the details; docs/team-sign-in.md has the setup steps.

- Store: hubstore/sso.py, new table `sso_owner(provider, sub, issuer, client_id, email, created, last_seen)`: at most one linked account
  per provider. A sign-in must match the provider's `sub`, issuer and client id; the email is shown only. A provider whose issuer or client
  changes, or that is removed, loses its link (audited `sso_owner_unlink`). The owner can also unlink.
- Linking: only from a fresh portal session (`sso_owner_link_begin`, step-up and hub-account-only, like `sso_owner_unlink`), through
  `/oauth/sso-start?link=1`. The callback finds the session by its hash, since the portal cookie is Strict.
- Sign-in: on a one-person hub the portal sign-in page offers each enabled, linked provider beside the passkey and password, which stay as
  the fallback. The same provider confirms a step-up (`prompt=login`, refreshes the session by hash) and approves a Claude app on the consent
  page. A provider with no link is never offered and `/oauth/sso-start` answers 404 for it.
- Settings, single mode: only the provider's own fields (name, issuer, client, secret or public client, scopes, on or off). Group rules,
  default roles and email domains are refused (`SSO_TEAM_ONLY`); editing in single mode keeps what a multi-user hub had set.
- Mode switch: a multi-user hub ignores the owner links and keeps them (team sign-in takes over); switching back to single brings them back.
- Portal: Settings, Sign-in and passkeys (static/login-setup.html `#sso`): add a provider, Link my account, Check, Edit, Turn off, Unlink,
  Remove. The multi-user Team sign-in panel (static/js/sso.js) is unchanged.
- Tests: hub_tests/sso_owner_cases.py (4 tests, the mock provider from sso_cases.py), and the single-mode checks in sso_cases.py.
- Not tried for real yet: a real provider (Erek makes the client in his own provider), the Sign-in and passkeys section in a real browser.

---

# Groups, one-click offboarding and SCIM provisioning - 2026-12-03 (Claude Duet)

Hub 1.46.0, client unchanged (aihub-1.20.0). The seventh of the 19 business features in the queue: on a multi-user hub, groups that
are added to projects as a whole, a one-press offboarding that takes away everything a person could still use and keeps their work, and
SCIM 2.0 provisioning so Okta, Entra ID or another identity provider creates, updates, turns off and groups people. docs/design.md,
"Groups, offboarding and provisioning", has the details; docs/provisioning.md is the owner's guide.

- Store: hubstore/groups.py, hubstore/offboard.py, hubstore/scim.py; new tables `hub_groups`, `group_members`, `group_projects`,
  `person_offboards`, `scim_users` (hubstore/db.py) and `scim_tokens`. A project role is the best of a person's own membership and their
  groups' roles there, still capped by the hub role.
- Groups: Settings, People, Groups and a Groups section in each project's Members panel. Owners, co-owners and people admins. A team
  sign-in rule `group = group g_...` fills a hub group at sign-in. Provider-made groups keep the provider's name and members; the hub
  chooses their projects.
- Offboarding: `person_offboard` previews, then with confirm disables the person, revokes every key (computers, apps, portal sign-in),
  ends sessions, drops waiting invites and approvals, withdraws waiting handoffs and quick tasks, ends locks and intents, and removes an
  admin role. Work, memberships and groups stay. Never oneself, never the last owner who can sign in; a people admin never offboards an
  admin.
- SCIM: hubweb/scim_web.py at /scim/v2 (SWAG: a new `/ai/scim/` location that turns the proxy login off and passes Authorization, added to
  deploy/ai-hub.subfolder.conf.template; the live SWAG config changes by hand; Caddy already routes it). Owner-made `scim_` bearer tokens,
  shown once, hashed. active false offboards or only disables (setting); DELETE offboards and unlinks; new people get the default role
  and an invite at the chosen team sign-in provider, or are linked to someone already signed in with that email. Handles Okta's and
  Entra's request shapes. 409 for the last owner, 403 on a one-person hub.
- Team sign-in: Entra's `xms_edov` claim now counts as a verified email (sso._verified), so invites and provisioned people work with Entra.
- Records: every group change, offboarding and SCIM call is in the audit trail (SCIM ones as "Provisioning: <token name>"); a new alert
  event `people` (on by default; destinations that pick events tick it).
- Admins: people admins get the group operations and offboarding; SCIM settings and tokens are owners only and need a fresh session.
- Tests: hub_tests/groups_cases.py and hub_tests/scim_cases.py (21 tests, a mock SCIM client). Full suite 717.
- Not tried for real yet: a real identity provider over SCIM, the new panels in a real browser, offboarding on the live hub, the SWAG
  location on eg-server.

---

# More than one hub admin - 2026-12-03 (Claude Duet)

Hub 1.45.0, client unchanged (aihub-1.20.0). The sixth of the 19 business features in Erek's queue: on a multi-user hub, co-owners and
narrower admin roles, each person signing in as themselves with team sign-in, plus a sealed break-glass account for when every admin is
locked out. docs/design.md, "More than one hub admin", has the details; docs/team-sign-in.md shows the group rule for admins.

- Store: hubstore/admins.py (new tables `hub_admins`, `break_glass`, `break_glass_tries`, `break_glass_sessions`).
- Roles: owner (co-owner), security, people, auditor. `ROLE_OPS` lists each role's portal operations; anything else is the owners' alone.
  `HUB_ACCOUNT_ONLY` stays with the hub's own account even for co-owners (its own sign-in factors, portal sign-in on or off, the app window,
  the hub mode). Owners only change roles and seal break-glass; nobody changes their own role; removing the last co-owner who can sign in
  needs confirm (the hub's own account always stays an owner). A narrower admin never acts on an admin or the hub account's keys.
- Rights come only through the person's team sign-in browser session (`ps_` portal key). A co-owner's calls run as the portal; a narrower
  admin's other calls run through their own key with member checks and guardrails. The stop switch never stops an admin's session.
- Server: `server.rpc` picks the operations from the role; `_actor`, `_break_glass` and `_session_fresh` are server-only arguments, stripped
  from what callers send. Admin calls need a fresh session through their provider (`portal_login.STEPUP` plus `admin_role_set`,
  `break_glass_seal`, `break_glass_unseal`). The older log names the admin, e.g. "Ann (security admin)". Co-owners also get the portal's
  downloads (blobs, project ZIPs, clients); narrower admins don't.
- Records: `admins_changed` diffs who is an admin and who can sign in around every `ADMIN_WATCH` call and every team sign-in; each change is
  an `admin_change` audit trail entry and the always-on `admins` alert (every destination, no rate limit).
- Group rules: `group = admin owner|security|people|auditor` in a provider's rules. Hand-set roles are never touched; sync never takes the
  last co-owner who can sign in (it keeps them and alerts).
- Approvals: an admin's yes or no names them (`approval_approve_as`, `approval_decline_as`).
- Break-glass: `break_glass_seal` (owners, fresh session) makes a one-time code shown once, whole or split in two; only an HMAC is kept.
  `/oauth/break-glass` (hubweb/break_glass_web.py; own CSP, form-action self) works only while portal sign-in is on and a code is sealed.
  A use signs that browser in as the hub's own account for one hour (fresh the whole time, labelled "Break-glass account") and spends the
  code. Wrong tries: 5 per address or 20 in all per 10 minutes lock the page. Use, first wrong try and lockout alert every destination; a
  banner stays in every admin's portal until an owner acknowledges it (`break_glass_ack`).
- Portal: Settings, People, Admins and Break-glass panels (static/js/admins.js), owners only for changes. Narrower admins see only their
  tabs and a "Signed in as" bar; the sign-in link is hidden for admins. Single-user hubs see nothing new.
- Tests: hub_tests/admins_cases.py (14 tests, using sso_cases' mock provider).
- Not tried for real yet: a real provider, the panels and the break-glass page in a real browser, sealing or using a code on the live hub.

---

# Team sign-in with SSO - 2026-12-03 (claude-duet)

Hub 1.44.0, client unchanged (aihub-1.20.0). The fifth of the 19 business features in Erek's queue: on a multi-user hub, people sign in
themselves through an OpenID Connect provider (Entra ID, Google, Okta, Keycloak or any OIDC issuer) and get their own page, `/me`.
docs/design.md, "Team sign-in with SSO", has the details; docs/team-sign-in.md is the owner's setup guide for each provider.

- Store: hubstore/sso.py (new tables `sso_providers`, `sso_identities`, `sso_invites`, `sso_members`, `sso_sessions`, `sso_requests`).
  A person is matched by the provider's `sub`, never the email; an invite links a person the owner added to a verified email.
- Protocol: hubweb/oidc.py (discovery, code flow with PKCE S256, nonce, state, ID token signature/iss/aud/azp/exp/nonce, key rotation,
  userinfo for groups). PyJWT and cryptography, already in requirements.txt. Routes: hubweb/sso_web.py (`/oauth/sso-start`,
  `/oauth/sso-callback`, binding cookie `__Secure-aihub_sso`).
- Groups to roles: per provider, `group = role` or `group = role @ project`; highest hub role wins; default role or turned away; with
  sync on each sign-in resets the role and rule-made memberships (sso_members). Hand-set memberships are never touched.
- Sessions: the portal's cookie name, a person's session (8 h, 2 h idle, fresh 5 min), acting through the person's `ps_` portal key, so
  membership, scoping, guardrails, the stop switch and the audit trail apply as for any of their keys. Only while portal sign-in is on.
  The Guard checks a person's session also when SWAG adds the web token (it no longer honours it).
- Person ops (hubweb/sso_ops.py PERSON, never ADMIN or DEVICE): me_info, me_keys, me_key_create, me_key_revoke, me_app_window_open,
  me_device_lookup, me_device_approve, me_approvals, me_approval_decide. Step-up for the four that admit a client or decide.
- Apps: the consent page offers team sign-in; the code becomes the person's `oc_` key (oauth_person_codes, refused if the person was
  disabled meanwhile).
- Approvals: new multi-user setting `approvals_by` (owner, maintainers). Maintainers decide only in projects they maintain, never their own.
- Owner: Settings, People, Team sign-in (static/js/sso.js); the owner's passkey or password sign-in is unchanged and is never offered SSO.
- Tests: hub_tests/sso_cases.py (19 tests, a mock provider signing real RS256 and ES256 tokens).
- Not tried for real yet: a real provider (Erek's Keycloak needs a new client he makes), the /me page and the Team sign-in panel in a real
  browser (the deploy gate's layout check covers the owner's portal only), a real Claude app connecting through team sign-in.

---

# One approvals inbox - 2026-12-03 (Claude Duet, for Erek)

Hub 1.43.0, client unchanged (aihub-1.20.0). The fourth of the 19 business features in Erek's queue: everything that waits for the owner's
yes is in one list, Settings, Approvals, with the rules that make it wait. docs/design.md, "One approvals inbox", has the details.

- Store: hubstore/approvals.py (new tables `approval_rules`, `approval_grants`, `approval_decisions`; one new column `removal_asks.key`).
  The rules are the older settings themselves (access settings' deploys, deploy_rules, removal_guard, teamwork's people_deploys), so the
  older operations keep working and a rollback keeps every choice.
- Waiting: held deploys (with revision, summary, computer and who saved), removal asks from the last 7 days, and computers asking to sign
  in (listed only: they are approved with the code on the computer's own screen, never from the list).
- Deciding (portal only): a deploy is approved for the revision shown (a newer save waiting is a conflict). A yes to a removal lets that one
  key remove files and restore revisions in that project for an hour and answers its other asks there; an ask from before 1.43.0 names no
  key, so a yes opens the project's 15-minute window for everyone. A no dismisses it. A yes and a rule change need a fresh sign-in.
- Multi-user hubs: the owner can make one person's deploys or removals always wait, in every project, and set people_deploys there. A
  single-user hub has no people rules.
- Alerts: a new default event `approvals` for new held deploys and removal asks; destinations that chose the older `removal_asked` still
  get removals, once. A tap on a phone alert opens the tab.
- Records: decisions stay in the inbox's Recently decided list (the newest 200) and in the audit trail with the decision and who asked.
- Portal: static/js/approvals.js (Waiting, What waits for your yes, Recently decided). Deploy approval moved there from Connections, Access
  settings; the project's removals panel points there too.
- Tests: hub_tests/approvals_cases.py; portal_tests/layout_check.py seeds a held deploy, a removal ask, a decision and a person's rule.
- Not tried for real yet: the tab in a real browser (the deploy gate's layout check is the first), a phone alert's tap opening the tab, and
  a real agent asking and getting a yes. Only the owner decides: other people have no portal sign-in yet (the SSO task).

---

# Agent guardrails and a stop switch - 2026-12-03 (Claude Duet, for Erek)

Hub 1.42.0, client unchanged (aihub-1.20.0). The third of the 19 business features in Erek's queue: each key can be limited to some actions
and to a rate, and one owner switch stops every agent at once. docs/design.md, "Agent guardrails and a stop switch", has the details.

- Store: hubstore/guardrails.py (new table `guardrail_rules`, settings in `meta('guardrails')`, the switch in `meta('agents_stop')`).
- Actions: save, deploy, handoff, publish; reading is always allowed. A key without deploy may still save, but what it would send to a home
  computer waits for the owner's approval. Rates: calls per minute and per hour (0 is no limit); the client's own check-ins and file
  transfers are not counted. Over a rate: HTTP 429 with Retry-After on /api/rpc, which the client already retries.
- Defaults: a single-user hub ships with no limits. On a multi-user hub other people's keys meet the people default (300 a minute, 6000 an
  hour, every action) or that person's own rule, and the stricter of that and the key's own rule applies.
- Stop switch (owner only, portal): pause turns every key away at sign-in; read only lets keys read and report but refuses every change, new
  work and deploy. The portal is never limited, so the owner can always let agents run again. A stopped hub raises the `agents-stopped` alert.
- Recorded: every refused call (detail `guardrail`: stop, action, rate or paused) and every use of the switch and the rules, in the audit trail.
- Agents can read their own limits with the MCP tool `guardrails_mine`.
- Portal: static/js/guardrails.js (Settings > Security > Stop every agent, and Agent guardrails with defaults, people on a multi-user hub, keys).
- Tests: hub_tests/guardrail_cases.py; portal_tests/layout_check.py seeds a paused key, a person's rule and a refused deploy.
- Not tried for real yet: the panels in a real browser (the deploy gate's layout check is the first), a real computer's client meeting a 429
  or a paused key, and the switch stopping and resuming live agents.

---

# Secret checks on every save - 2026-12-03 (Claude Duet, for Erek)

Hub 1.41.0, client unchanged (aihub-1.20.0). The second of the 19 business features in Erek's queue: the secret formats that were only
stripped from task output and deploy logs are now looked for in every save, memory, scratchpad post and handoff. docs/design.md,
"Secret checks", has the details.

- Store: hubstore/secret_checks.py (new table `secret_check_projects`, settings in `meta('secret_checks')`); the formats are shared with
  hubstore/redact.py (`KNOWN_FORMATS`, a few added: Stripe, Google OAuth, npm, Hugging Face, SendGrid, Telegram, Discord webhooks, PGP keys).
- Default is warn: saves go through with a warning naming kind, file and line, never the value. Refuse is a hub, per-area or per-project
  setting; the portal and the hub itself are never refused. On a multi-user hub, `people` can hold other people's keys to a stricter mode.
- Recorded: each warning or refusal is a `secret_found` audit trail entry; the `secrets` alert is opt-in.
- Portal: static/js/secret-checks.js (Settings > Security > Secret checks; the project's Settings tab); base.js shows a notice on warned saves.
- Tests: hub_tests/secret_check_cases.py; portal_tests/layout_check.py seeds a refused-save row.
- Not tried for real yet: the panels in a real browser (the deploy gate's layout check is the first), the alert reaching a real channel,
  and how long the check adds to a very large save from a real computer.

---

# Complete audit trail - 2026-12-03 (Claude Duet, for Erek)

Hub 1.40.0, client unchanged (aihub-1.20.0). The first of the 19 business features in Erek's queue: every change and every refused call is
recorded with the person, the key, the agent and its session, the computer and the network address, and the owner can search, filter, watch
live, export and check it. docs/design.md, "Audit trail", has the details.

- Store: hubstore/audit_trail.py (new table `audit_trail`, settings and forwarding state in `meta`). Entries are hash-chained; pruning keeps
  an anchor; the older portal log is copied in once and still written as before.
- What is recorded: hubweb/audit_web.py, fed by server.py (the Guard and `_rpc_call`), every MCP tool (wrapped at registration in
  hubweb/mcp_tools.register), the sign-in pages (oauth_web.py, device_signin_web.py, setup_web.py) and project downloads (archive.py).
- Owner settings: reads by keys (auto: on when the hub has more than one person), keep days (365) and most entries (500000), and a copy of
  each new entry to a syslog server and/or an https webhook (for a SIEM). hubweb/maintenance._audit sends and prunes.
- Portal: static/js/audit.js on Settings, Security (search, result, kind, who, project, operation, dates, Live, Load older, Export CSV or
  JSON, Check the chain, and the settings). The command palette entry is now "Audit trail".
- Tests: hub_tests/audit_trail_cases.py (store, forwarding with fake senders, the web side through TestClient, the MCP wrapper, the panel's
  wiring, and AuditTrailMcpTests on EndToEnd's live server). portal_tests/layout_check.py seeds three entries.
- Not tried for real yet: forwarding to a real syslog server or SIEM webhook, and the panel in a real browser (the deploy gate's layout
  check is the first browser to open it).

---

# Changed parts only: faster pushes and pulls - 2026-12-03 (Claude Duet, for Erek)

Hub 1.39.0, client aihub-1.20.0. Erek's "faster pushes" ask, before every other build. A changed file of 256 KiB or more now moves only its
changed blocks, both ways; everything else falls back to the whole file, so nothing can come out wrong (every result is checked against
its SHA-256). docs/design.md, "Changed parts only", has the protocol.

- Hub: hubstore/blob_delta.py (blob_signature, blob_delta_put, check_ranges, range_batches, read_ranges, BlobReader for random access to a
  file in one row or in parts). hubweb/uploads.py: `?base=&size=` on the blob PUT (_put_delta) and `POST /api/blob/{hash}/ranges`
  (blob_ranges). blob_signature is a DEVICE operation and in READ_OPS. No new tables.
- Client: aihubclient/delta.py (delta_signature, delta_matches, delta_encode, delta_upload, delta_locate, delta_download); settings DELTA_*
  and _NO_DELTA in aihub.py. upload_blobs tries the delta first (bases from the pending record), fetch_file takes a basis (pull: the local
  file; sync: the local file when only the hub changed it). A whole download that was cut off resumes instead of switching to a delta.
- The search is pure Python where blocks shifted (about 3 MB/s); unchanged stretches are checked a block at a time at disk speed. It gives up
  after 2 MiB with no block in common, or once more than 70% of the file differs.
- Tests: hub_tests/blob_delta_cases.py (store, HTTP, the client's search, and DeltaSyncTests on EndToEnd's live server: push and pull with
  changed parts, a rewritten file, an older hub, a file edited mid-push, a wrong assembly, sync with local edits). client/tests
  test_client_split covers the new module. hub_tests/store_cases.py's fake fetch_file takes basis.
- Measured locally (19 MiB file, 10 Mbit/s each way, client 1.19.0 vs 1.20.0): a small edit pushed in 0.5 s instead of 18.2 s and pulled in
  0.2 s instead of 18.0 s; 1 KB inserted near the start 0.4 s and 0.2 s instead of 18 s; 100 scattered edits 1.3 s and 1.2 s instead of
  18 s; a rewritten file costs about 0.5 s more than before (the fingerprints and the search).
- Small files (under 1 MiB) still ride whole inside the checkpoint request on push.
- Computers move to it with Update all computers or `aihub.py update`; until then they send and fetch whole files as before.

---

# AGPL v3 with a paid commercial license, and a security policy - 2026-12-04 (Claude Duet, for Erek)

Erek first chose the Business Source License 1.1 (2026-12-03), then switched the hub to the GNU AGPL v3 with a paid license
(Erek, Dec 4: "i like AGPL with a paid license"): dual licensing. SECURITY.md sends reports through the GitHub Security tab.

- release/template/LICENSE: the GNU AGPL v3 text exactly as the FSF publishes it (gnu.org/licenses/agpl-3.0.txt), so GitHub recognises
  the license. Never edit it; hub_tests/package_cases.py checks its SHA-256. The hub is AGPL-3.0-only (version 3 only, no "or later").
- release/template/NOTICE.md: copyright (C) 2026 Erek Gilbertson, a short summary of the AGPL, the commercial license for companies that
  don't want the AGPL's conditions (email erekg13@gmail.com), third-party licenses and a link to SECURITY.md.
- release/template/README.md: the License section says the same in a few lines.
- release/template/SECURITY.md: private reports through the repository's Security tab (Report a vulnerability, GitHub private vulnerability
  reporting), never public issues; latest release supported; what to include; best effort, no fixed response times.
- release/build_package.py: LEGAL lists the three files; the build stops if one is missing; SOURCE.json says license AGPL-3.0-only.
- hub_tests/package_cases.py: the three files ship, LICENSE is the unchanged AGPL text (SHA-256), NOTICE.md names the AGPL and the
  commercial license, and the build's LEGAL list.
- Dual licensing works only while Erek can license all of the code: before the hub takes outside contributions, contributors need to agree
  that he may also license their changes commercially (a contributor license agreement). Not set up; Erek's call.
- GitHub private vulnerability reporting is off: GitHub offers it only on public repositories, and rickthestig/AI-Hub is private. Once it is
  public: Settings, Advanced Security, Private vulnerability reporting, Enable. Until then SECURITY.md's fallback (an issue that asks for a
  private channel and gives no details) applies.
- Not on GitHub yet: the next push (after the security audit's fixes) carries these files, only on Erek's word.

---

# Handoffs carry on the same conversation, and a tidier git mirror - 2026-12-03 (Claude Duet, for Erek)

Hub 1.38.0, client aihub-1.19.0. Computers get the client with `aihub.py update`.

## Same conversation on a handoff (client)
- Erek's choice (docs/history.md): same-computer resume. Each computer keeps its own latest conversation per agent in the project folder's
  `.aihub/conversations.json` (local only: .aihub is never uploaded): `{agent: {session, at, cwd, transcript}}`.
- Written by the agents' hooks (client/aihubclient/agents.py `remember_conversation`, called from `hook` for every hook but claude-tool):
  Claude's session_id and transcript_path, Codex's thread-id, OpenCode's session (opencode-status). Ids must match `[\w.:-]{1,128}`;
  `handoff-*` ids and runs with AIHUB_UNATTENDED in the environment are left out (run_headless sets it for unattended runs); the same id is
  written at most once a minute. Also written by pickup itself (session '' when the hook has not filled one in yet).
- Read by `modelswitch.py pickup` (switch_handoffs.handoff_conversation): a record younger than `handoff_resume_days` (switch.json, default
  14; 0 = always new) is reopened with the agent's `resume` flags (claude --resume, codex resume, opencode --session) when the id is known
  and its transcript still exists, else its `continue_` flags (most recent conversation in that folder); it opens in the recorded folder when
  that is inside the project, else the project root. The opening prompt adds that the project is now at revision N, so check the real files.
- New conversation: `pickup --new-conversation`, a desktop launch (the app's link always opens a new chat), headless pickups, an agent with
  no resume/continue flags, or no record. A window launch (receiver popup) passes the session to build_argv too.
- Constants CONVERSATIONS and SESSION_ID live in modelswitch.py (client modules keep no state of their own: test_client_split).
- Tests: client/tests/test_handoff_conversations.py (11).

## Git mirror tidied (deploy/git_mirror.py)
- Same behaviour, flattened: mirror() no longer nests 8 deep. Helpers: is_private, Repo (runs git with a fixed author and no prompts),
  _branch_start, _content_rows, _write_object, _commit_revision. Still refuses a branch with unrelated history, content that fails its
  SHA-256 and a non-bare or public destination; private paths (.git, .aihub, keys, tokens, configs, backups, .env*, .zip/.key/.pem/.db,
  .sqlite) never go in.
- deploy/test_git_mirror.py rewritten against the real blob tables (primary keys) and now runs in the deploy gate: test_hub.py imports it,
  and the git tests skip where git is missing.

---

# Classic view made from the main page, and the memory tidy-up queue - 2026-12-03 (Claude Duet, for Erek)

Hub 1.37.0.

## Classic view
- static/classic.html is gone. /classic is now hubweb/portal_look.classic_page(static/index.html): the same page without look.js (so the
  static/ui/ layers are never added), without the Look switch (only look.js runs it) and without the note about look.js. server.py builds it
  again whenever index.html's modification time changes. A new panel in index.html shows in both looks with no second copy to update.
- classic_page raises if index.html no longer holds the look.js script tag or the Look switch exactly once; hub_tests/look_cases.py checks
  this on the real page, so an edit that breaks it fails the tests rather than the visitor.
- Tests that read both pages now read index.html only; release/build_package.py ships index.html alone.

## Memory tidy-up queue
- Store: hubstore/memory_tidy.py, `memory_tidy(limit=40)`, portal only (ADMIN, UNAUDITED). No new table: it reads memories, hub_memories
  and memory_marks. Reasons, in queue order: same_name (same name in another scope, different text: a possible contradiction), similar
  (same name and text, or 60% of words in common; texts under 5 words are never compared; only pairs one agent reads together: hub-wide
  with anything, or two in one project), stale (the existing stale flag), never_found (no search has found it, saved over 30 days ago).
- Keep is memory_review: a memory marked still true after its last save stays off for the stale period (90 days when the flag is off).
- Portal: Memories view, panel "Memories to check" above the Library (static/js/memory-tidy.js), Keep, Edit (the memory dialog), Delete;
  memories() calls memoryTidyRefresh().
- Tests: hub_tests/memory_tidy_cases.py. Layout check seeds a project memory that shares the hub-wide one's name.

---

# Removals need your yes - 2026-12-03 (Claude Duet, for Erek)

Hub 1.36.0. A per-project setting, off by default, on the project's Settings tab ("Removals need your yes"). It is the "Lock a project" idea
from the next-ideas list; it is named this way because the hub already has file locks (hubstore/locks.py) and protected projects (only keys
granted to the project may change it, hubstore/access.py), and this is neither.

- Store: hubstore/removal_guard.py. Tables removal_guard(project, since, allow_until) and removal_asks (the last 20 refused asks per project).
  removal_gate() runs at the top of checkpoint (a non-empty `deleted`), patch_files (a {"delete": true} edit) and restore_revision (any restore
  of another revision), before their save transaction, so a refused ask is recorded and committed. A dry run is refused the same way and
  records nothing. The portal ('web') and callers inside the hub ('') are the owner and never stopped; every key is, the owner's own agents
  and computers included, and on a multi-user hub other people's keys too.
- Admin ops (portal only): removal_guard_set(project_id, on), removal_allow(project_id, minutes) (1 to 1440; 0 ends a window; opening a window
  clears the asks), removal_guard_get (read, not audited). project_rule now also answers removals_need_yes and removals_allowed_until, so a
  key can see the rule before it tries.
- Alert: 'removal_asked' (on by default for alert destinations): "Removal needs your yes: <project>".
- Portal: static/js/removal-guard.js (both pages, before handoffs.js), rendered with the other project extras. Allow for 15 minutes, 1 hour or
  4 hours, End now, and the asks with who asked and what.
- Not turned on for any project, the hub's own included: that is the owner's choice. A client sync that deletes files in a project with the
  setting on fails with the 403 message until the owner allows removals.
- Tests: hub_tests/removal_guard_cases.py. The layout check seeds the setting with one ask.

---

# Side-by-side compare and the restore preview - 2026-12-03 (Claude Duet, for Erek)

Hub 1.35.0. The diff dialog (static/js/history.js) gains a side-by-side view, and restoring a revision now shows what it would do first.

- Side by side: a "Side by side" / "Unified" button in the file header of the diff. Old lines on the left, new on the right, each with its line
  number; a run of removed lines is paired with the added lines that replace it, and the part of a paired line that differs is marked (a line
  rewritten almost entirely is shown plain). The choice is remembered in the browser (localStorage aihub-diff-side). Windows 760px wide or
  less always get the unified view and no button.
- Restore preview: "Restore this revision" (static/js/actions.js) no longer asks with a browser confirm. It opens the diff dialog comparing the
  latest revision with the one to restore: "come back" (files the restore brings back), "removed" (files it takes away), "changed back", with a
  line saying the restore becomes a new revision and nothing leaves the history. The Restore button (#diff-restore, both pages) does the restore
  with base_revision = the latest shown, so a save made meanwhile is refused as a conflict. It is disabled when nothing would change.
- No server change: the preview is diff_revisions(latest, older).
- Tests: hub_tests/diff_view_cases.py (the preview matches what restore_revision does; the portal wiring), portal_tests/diff_view_test.js (the
  side-by-side rows with a stand-in DOM; skipped without node). The layout check now opens the restore preview, a file in it and side by side.

---

# Search across everything - 2026-12-03 (Claude Duet, for Erek)

Hub 1.33.0. One query over projects, current files, checkpoint notes, memories (project and hub-wide), skills and handoffs (projects handed
between computers, and quick tasks with their replies).

- Store: hubstore/search_all.py, `search_everything(query, limit=6, kinds=None)`, portal only (ADMIN, in UNAUDITED as a read). No new table:
  it reads what the other areas keep. Every word must appear (casefold) except in files, which go through the full-text index
  (hubstore/search.py) and match whole words. Notes and handoffs look at the newest 2000 rows each. Groups are capped (1 to 25, default 6)
  and `counts` says how many each found (files and skills stop at 50). An unknown `tag:` word gives no skills instead of an error.
- Portal: "Everything" is the first choice of the Projects search (static/js/search-all.js renders the groups and opens each hit where it
  lives: file preview, project or revision, memory dialog, skill dialog, or a small dialog with a quick task's prompt and answer).
- Jump to (animated look, static/ui/command-palette.js): from three letters it also asks search_everything for files, notes, memories and
  handoffs (limit 4 each, 250 ms after typing stops) and lists them under the name matches as "Found in ...".
- Tests: hub_tests/search_all_cases.py.
- Not done: no ranking across groups, and no search inside older revisions' files (search_files covers current files only).

---

# Teamwork: the four parts together (hub 1.32.1) - 2026-12-03 (Claude Duet cloud)

Merge into docs/history.md and AI_CONTEXT.md.

Checked merged saves, locks, the scratchpad with check_interference, and people with roles working on one multi-user project, and fixed the seams between them:

- A key that can no longer change a project now ends its locks and open intents (`_end_work` in hubstore/users.py): a revoked key (tokens_revoke_in), a person disabled or made a hub-wide viewer (person_set), a member made a viewer or removed (project_member_set, in that project only), and every other person's key when the hub goes back to one person (hub_mode_set). Locks end as broken by the owner and intents as closed by the owner, with the reason, and the holder hears it once if the key works again. Before, they stayed until they expired, and under enforce they held everyone else up.
- require_lock is ignored while locks are off (`_require_lock`), and teamwork_settings_set refuses to turn that pair on. The pair can still arise across a switch to one person and back; saving then needs no lock, since nobody could take one.
- check_interference no longer advises merge=true when merge_saves is never: it says to save on the latest revision, or to read the changes again and redo the change there.
- project_delete forgets the project's locks, scratchpad entries and members (before, people_list still showed deleted projects).
- The portal says so: its confirm texts for switching to one person, disabling a person, removing a member and revoking a person's key mention that their locks and intents end, and a project's Locks and Scratchpad panels refresh after a member change (static/js/people.js peopleRefreshWork). The layout check seeds a person's section lock (with a long note) and folder lock, so the Locks panel is laid out at every width.
- hub_tests/teamwork_together_cases.py runs the parts together: two people's agents and the owner's on one guide, a viewer, a maintainer breaking a lock, require_lock, the switch to one person and back, and the same story over RPC; plus a test for each fix above.

Left as they are:

- check_interference counts the lines either side of an insertion, so it can report a conflict that the save itself would let through (it errs on the strict side).
- patch_files with dry_run=true does not run the lock and intent checks; only a real save does.
- No person has clicked through Hub mode, People, Members, Locks or the Scratchpad in a real browser yet; only the deploy gate's layout check covers those screens.

---

# Teamwork subtask 3: the agent scratchpad and check_interference

Asked by Erek on 2026-12-02: a scratchpad agents can coordinate on, to verify that no change interferes with another.
Design: docs/design-teamwork.md (subtask 3 of 4). Hub 1.31.0.

- New module hubstore/scratch.py, last in store.MODULES (after locks, whose helpers it reuses). New table `scratch` (hubstore/db.py): id
  (sp_...), project, kind (intent, note, question, answer, done), reply_to, key, key_label, session, agent, user (None until subtask 4),
  paths (JSON list of {path, start_line?, end_line?, heading?}), base_revision, anchor_revision (the revision its line numbers refer to),
  text (at most 4 KB), close_on_save, minutes, created, expires (intents), closed, closed_by (save, done, agent stopped, expired, owner,
  answered), close_note, told. Not project files: never in revisions, ZIP downloads or release packages.
- Tools (MCP: hubweb/mcp_scratch.py; RPC: OPS, the hub names the author's key in server._rpc_args):
  - `scratchpad_post(project_id, kind, text, paths, base_revision, reply_to, minutes, close_on_save, session, agent)`. An intent needs
    paths (files, folders ending in /, {path, start_line, end_line} or {path, heading}; lines in base_revision's numbering, moved to the
    latest). Posting the same paths again from the same key and session renews it. The answer lists `overlaps`: others' open intents and
    active locks on the same files or lines. An answer needs reply_to and closes an open question. done closes the author's open intents
    (the one in reply_to, those overlapping paths, or else all of them in the project).
  - `scratchpad_read(project_id, since (time or sp_ id), open_only, limit 1-200, session)`, newest first; `now` for the next since.
  - `check_interference(project_id, base_revision, paths | edits, session, agent)`: changed_since_base (each path's revisions since the
    base from file_versions, who saved them, mine, touched_your_lines for named lines), others' overlapping locks and open intents, and with
    patch_files edits on an older base a dry-run merge (revisions._merge_base and patches._apply, nothing saved). Edits give exact line
    spans. Verdict: clear, changed (saved since the base, nothing else in the way) or conflict (others' lock or intent overlaps, others
    changed lines you named, or the edits would not merge, including when merge_saves is never). Reasons and advice say what to do.
  - `scratchpad_close(project_id, entry_id, reason)`: portal only (ADMIN, audit-logged), for an open intent or question.
  - scratchpad_post is a WRITE; scratchpad_read and check_interference are READ_OPS (read-only keys may read and check, not post).
- Intents close when their author (holders.same_holder: key and session) saves a revision changing one of their paths (close_on_save,
  default true; false renews it on the new revision instead), posts done, reports stopped to agent_status (STOPPED hook, only with a
  session), or expires (lazily and in `scratch_tick`). Lines move with their text after every save (save_hooks.register_after); lines all
  removed, or a deleted file, become the whole file.
- The save check (save_hooks.register_check): a save that changes what someone else's open intent covers (a line range only when the save
  changes those lines) gets a warning naming them and the intent. Never refused: intents announce, locks refuse.
- Teamwork settings (hubstore/teamwork.py), the same in both modes: scratchpad (on), scratch_days (7; 1, 3, 7, 14, 30), intent_minutes
  (60; 15 to 480), intent_saves (warn or off).
- Limits: 4 KB of text and 100 paths per entry, 50 open intents per key and session in a project, 1,000 entries per project (the oldest
  not open go first), intents at most 480 minutes. Entries older than scratch_days go in scratch_tick (open intents end by themselves).
- Notices (told once, only to a caller that sent a session): an intent the owner closed, a question that was answered.
- brief_me: the `teamwork` source now lists "Open intents (N)" and "Open questions (N)" after the locks (it re-registers the same source).
- Agents now (LISTED hook): each row has `intents`, the open intents of its key and session; the portal shows "N open intents".
- Portal: static/js/scratchpad.js, loaded from files.js: an Agent scratchpad panel in each project's Settings tab (newest first, Open
  only, Close on open intents and questions). Settings, Teamwork: an Agent scratchpad panel (on or off, days kept, intent length, save
  warning; Use the defaults).
- Agent kit rules: rule 13 "Say what you are about to change, and check before you save". MCP instructions: one sentence.
- Not done: client commands for the scratchpad (agents on computers get the tools through `aihub.py mcp`). Who may read the scratchpad in
  a multi-user hub is subtask 4.
- Tests: hub_tests/teamwork_scratch_cases.py (store, life cycle, interference, settings, RPC and access, ZIP, portal pieces, MCP mixin).

---

# Teamwork subtask 2: file, folder and section locks with who holds each

Asked by Erek on 2026-12-02: locks on files, and on the section of a file in use, that show which person or agent holds each.
Design: docs/design-teamwork.md (subtask 2 of 4). Hub 1.30.0.

- New module hubstore/locks.py, last in store.MODULES. New table `locks` (hubstore/db.py): id (lk_...), project, path (a folder ends in
  /), kind (file or section), start_line, end_line, heading, anchor_revision, anchor_hash, key, key_label, session, agent, user (None until
  subtask 4), note, minutes, acquired, expires, renewed, state (active, released, expired, broken, lost), ended, ended_by, end_reason, told.
- Tools (MCP: hubweb/mcp_locks.py; RPC: OPS): `lock_files(project_id, locks, minutes, session, agent, wait_seconds)` is all or nothing
  and answers ok=false with who holds each lock in the way, its note and expiry; taking your own lock again renews it; a path that does
  not exist yet can be claimed. `unlock_files(project_id, lock_ids | paths | neither = all yours)`, `locks_list(project_id,
  include_ended, session)` (mine=true on your own). `lock_break(project_id, lock_id, reason)` is portal-only (ADMIN, audit-logged).
  lock_files and unlock_files are WRITES (read-only keys can only list; restricted keys and protected projects as for saving);
  locks_list is in READ_OPS. A lock refusal on save is HTTP 409 with `details.locks`, like a merge conflict.
- Holders: hubstore/holders.py. The same key with no session on one side counts as the same holder, with a warning, so older clients'
  pushes never trip over their own agent's locks.
- Sections: by start_line/end_line (1-based, inclusive) or by a Markdown `heading` (the heading line to the line before the next heading
  of the same or higher level; headings in fenced code don't count; a heading that appears twice is refused). Only text files up to 2 MiB
  without NUL bytes. An after-save hook (save_hooks.register_after) maps each section through the save's line changes (difflib, no
  autojunk); a section whose lines were all removed, or whose file was deleted, becomes `lost`. Holders hear once (notices) about lost
  and broken locks on their next lock_files, unlock_files, locks_list (with session) or save.
- The save check (save_hooks.register_check) looks only at files whose hash changes and at locks held by others. A whole-file or folder
  lock is touched by any change; a section only by a change inside it or a line inserted strictly inside it. Setting `locks`: off (no
  locks, nothing checked; lock_files refuses), warn (the save goes through with `warnings`; single-user default) or enforce (the save is
  refused with the holder, note and expiry; multi-user default). The portal owner's saves (key web) and the hub's own (no key, e.g. a
  notes merge) are only warned.
- Leases: `lock_minutes` (default 15) when the caller names none, `lock_max` (default 120) at most (longer asks are cut, with a warning).
  A save by the holder that changes a locked file renews that lock. Expired locks end lazily on every call and in the maintenance tick
  (`locks_tick`), which also forgets ended locks after 7 days and those of deleted projects. `release_on_stop` (on): a session that
  reports stopped to agent_status (hubstore/agent_status.py STOPPED hook) releases its locks; a stop with no session releases nothing.
- Teamwork settings (hubstore/teamwork.py): locks, lock_minutes, lock_max, release_on_stop, checked by `_choice` (no booleans);
  teamwork_settings_set refuses a default length longer than the longest lock.
- brief_me: a `teamwork` source (before skills) pins "Locks held now (N)" with each lock's place, holder and expiry.
- Agents now (agent_status_list LISTED hook): each row has `locks`, the number of active locks its key and session hold.
- Alerts (hubstore/notify.py): lock_refused and lock_broken, both opt-in (`NT_OPT_IN`: off unless the owner ticks them).
- Portal: static/js/locks.js, loaded from files.js (no page change): a badge on locked files in Files (tooltip: what, who, until when), a
  Locks panel in each project's Settings tab (active and, ticked, recently ended; Break asks for a reason). Settings, Teamwork: a Locks
  panel (mode, default and longest length, release on stop; Use the defaults). Agents now shows "holds N locks".
- Agent kit rules: rule 12 "Lock what a merge can't settle". MCP instructions: one sentence on lock_files, unlock_files and locks_list.
- Not done (follow-up): client commands `aihub.py lock`, `unlock`, `locks`. Agents on computers already get the lock tools through
  `aihub.py mcp`, which passes every hub tool through, so no client update is needed for them.
- Tests: hub_tests/teamwork_locks_cases.py (store, settings, RPC and access, portal pieces, and an MCP mixin on EndToEnd).

---

# Teamwork design: file versions, partial sync, locks, an agent scratchpad and more than one user - 2026-12-02 (Claude Duet cloud)

Design only; nothing is built yet. docs/design-teamwork.md is the plan for four subtasks, saved in this order, each only after the one before is live:
1. Per-file versions and partial file sync: a file_versions table, `read_file` line ranges, `file_history`, `file_versions`, `changes_since`, and `merge=true` on patch_files and checkpoint so a save on an older revision merges line by line on the hub. Also builds the shared pieces: holders (key plus session), save checks and hooks called from `_commit`, the `meta('teamwork')` settings and a Teamwork tab on the Settings page.
2. File and section locks with holders: `lock_files`, `unlock_files`, `locks_list`, `lock_break`; leases; sections by lines or Markdown heading, re-anchored on every save; Off, Warn (single-user default) or Enforce (multi-user default).
3. Agent scratchpad: intents, notes, questions and done posts per project, and `check_interference` (what changed since my base, overlapping locks and intents, a dry-run merge).
4. More than one user: single-user mode (default, as today) or multi-user mode with people, roles, project members, a member check in `access.authorize` and more settings.

Recommendation: lock whole files by default; section locks are an option for big shared files.

---

# Alerts and the installable app: phone push, Discord and Slack, Install app - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the hub alert notes.

State: saved for deploy with the hub version bump in server.py. No client change, so computers need no update.
Asked for by Erek, from the "AI Hub: what to build next" doc: "Phone alerts and an installable app" and "Outgoing notifications to chat apps". His rule: people who download the hub control their own setup, nothing is tied to his computers.
- Off by default: a fresh or downloaded hub sends nothing until its owner opens Settings > Alerts and notifications, adds a destination and turns alerts on. A test alert (Send test) works while off. No address, key or account of anyone's is built in; each hub makes its own push sender key (VAPID, meta key notify_vapid) the first time it is needed.
- Store: hubstore/webpush.py (VAPID ES256 JWT and the RFC 8291 aes128gcm body, cryptography only), hubstore/notify.py (settings in meta key notify {enabled, contact}; table notify_targets: id nt_…, kind push/discord/slack, name, endpoint UNIQUE, keys, events, enabled, failures, last_ok, last_error; at most NT_MAX 30), hubstore/notify_send.py (a background queue and one sender thread, so a hook never waits on the network), hubstore/notify_events.py (the wording). store.py MODULES ends with webpush, notify, notify_send, notify_events.
- Events: handoffs (a handoff or quick task you sent is done or failed), asking (an agent switched to asking; one per agent session per NT_ASK_QUIET 60 s), deploys (a home deploy failed), alerts (a hub alert line appears or clears, from maintenance alerts_tick). Each destination picks its events; all four by default. Hooks: handoffs.py handoff_report, prompt_handoffs.py reply, agent_status.py on the change to asking, deploys.py failed branch, maintenance.py alerts loop.
- Content: names and states only (project, computer, agent, revision), never a prompt, reply, task text, file or key; titles cut to 80 and lines to 300 with an ellipsis; aih_ tokens redacted. Discord sends with allowed_mentions parse [] and the hub's name as username; Slack escapes & < > so no <!channel> or links. A push payload is title, body, event, encrypted to the browser.
- Where it may send: push endpoints only on the browser push services (fcm.googleapis.com, android.googleapis.com, push.services.mozilla.com, notify.windows.com, push.apple.com, and their subdomains); webhooks only https discord.com/discordapp.com (ptb, canary) /api/webhooks/ and hooks.slack.com/services/. No redirects are followed. A webhook address is a secret: shown masked everywhere (portal, notify_settings, audit), never logged.
- Failure handling: HTTP 404/410 from a push service removes that phone (it unsubscribed); other errors count failures and NT_FAIL_LIMIT 5 in a row pauses the destination until the owner turns it back on (which clears the count). NT_RATE 30 messages per destination per NT_WINDOW 600 s; the rest are dropped.
- RPC (ADMIN, portal only, a device key gets Unknown operation): notify_settings (UNAUDITED), notify_configure(enabled, contact), notify_push_add(subscription, name, events), notify_webhook_add(kind, url, name, events), notify_target_set(id, name, events, enabled), notify_target_remove(id), notify_test(id). notify_push_add and notify_webhook_add are in portal_login.STEPUP (they send data out of the hub). contact is an optional mailto: or https: address for push services; default is the hub's own address.
- Installable app: /ai/manifest.webmanifest is built per request from store.hub_name(), so a renamed or downloaded hub installs under its own name; its icons /ai/app-icon/icon-192.png, icon-512.png and icon-maskable-512.png are drawn by hubweb/app_icons.py (the favicon design, no image files). /ai/sw.js (from static/sw.js, scope /ai/) shows pushes and opens the portal on a tap; it has no fetch handler and caches nothing. Both need the portal sign-in like any portal page. index.html and classic.html link the manifest (crossorigin use-credentials) and a theme-color; static/manifest.json is gone.
- Portal: static/alerts.html, alerts.css, alerts.js (CSP-clean, no innerHTML), linked from the settings menu as "Alerts and notifications" (app.js ORDER after signin-link). It turns alerts on or off, adds this device (asks the browser's permission, subscribes with the hub's public key), adds a Discord or Slack webhook, picks events per destination, pauses, removes, tests, and shows Install app where the browser offers it (iPhone: Share > Add to Home Screen, then turn on alerts from the installed app).
- Backups: notify_targets and meta notify_vapid sit in the hub database, so a database backup carries webhook addresses and the push sender key. Keep backups as private as the database itself.
Validation: hub_tests/notify_cases.py (21 tests: RFC 8291 test vector, a browser key opens what the hub encrypts, VAPID JWT verifies; a fresh hub in a subprocess is off with no destinations and its own key; host and key checks and masking; routing by event and nothing sent while off; mention safety; push headers and payload; 410 removal, failure pause and re-enable; rate limit; test alert while off with the hub name; cutting and redaction; settings checks and NT_MAX; real hooks for handoffs, quick tasks, asking once, deploy failed and hub alerts; RPC placement, step-up and device refusal; no secret in audit or settings; sw.js and manifest served, renamed with the hub, signed-in only; portal links and CSP rules).
Not verified live: a real phone receiving a push, and a real Discord or Slack channel.

---

# Settings page, a Settings tab per project, and tabs on Connect devices and Skills - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the portal and access settings notes.

State: saved for deploy as hub 1.27.0 (portal and one read op; no client change, no new table), on top of revision 200. Asked for by Erek: "a per project settings page would be useful, as well as a security tab in the hub settings and other tabs for the more widespread changes in some of the more congested areas of the hub". Nothing here names Erek's computers or data: a downloaded hub gets the same pages, empty until its owner fills them.
- Layout chosen: the hub's own Settings page with three tabs, General (name and links, appearance switches), Security (sign-in and passkeys, the access settings, the portal audit log) and Projects (project state defaults, a way into one project's settings); a Settings tab on every project (access and limits, state page and notes, archive or delete); Connect devices split into Computers, Add a computer, Apps and Tasks (quick tasks, task inbox, routines); Skills split into Library, Add skills and Who gets which.
- Ways in: Settings menu, All settings (first item); on phones, where the sidebar's menu is hidden, a Settings button in the section list (.nav-phone); Jump to (Settings, Security settings, Portal audit log, Project state defaults); links where things moved from (under Your computers, on Status, in Handoff and on the project's state card).
- Moved, ids kept: the access settings panel (#access-panel, connections.js) is built in Settings, Security (#security-access) when the page has it, else where it was; #project-access moved from Handoff to the project's Settings tab; the state settings form (#state-form, state.js) moved from the Overview card's folded details to #state-settings-home in that tab; #audit-list is built by the Settings page, so status.js no longer reads audit_list. No URL changed; the portal has no hash routes.
- static/js/settings-page.js (both looks, loaded after hub-identity.js, before app.js): tabBar() is the project tabs' bar (tablist, arrow keys, Home and End, the sliding underline); viewTabs() files each panel of a view (and each panel inside a .columns pair) under a tab by its id or what it holds, so panels other scripts add later (agents now, activity by computer, quick tasks, task inbox, routines, who gets which skills) find their tab with no change to those scripts; a MutationObserver re-sorts when one is added or shown. revealIn(node) shows the tab that holds a node; "/" and Jump to call it before focusing a field. A tab with nothing to show says so.
- New op: project_state_defaults_get (ADMIN, unaudited, only reads the '*' row of project_state_settings). project_state_defaults still writes them.
- Phones (760 px and narrower): a tab bar that does not fit wraps to a second row, and the selected tab carries its own underline in place of the sliding one (static/settings-menu.css).
- Server messages that named "Access settings" now say "Settings, Security, Access settings".
- portal_tests/layout_check.py opens every tab of every view, the Settings page's tabs and the project's Settings tab, and counts the views it checked.
Rollback: an older release ignores the new script and op; its pages carry their own markup.
Validation: hub_tests/settings_page_cases.py (both pages' markup and script order, the script's tabs and ids, the other scripts following the moves, the layout check covering the new tabs, the read op being the owner's, unaudited and read-only). Full suite in a venv from requirements.txt; portal scripts checked with node --check.
Not verified here: the layout check in a real browser (this workspace cannot download Chromium), so the deploy gate's layout check is the first real-browser look.

---

# Off-disk backup copies: an encrypted copy of each backup in a place the owner picks, with a restore drill - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the backups and alerts notes.

State: part 1 of 3 (the hub side) saved as revision 198 (hub 1.26.0); part 2 of 3 (the portal panel) as revision 199 (hub 1.26.1); part 3 of 3 (the computer's fetch command, aihub.py backups pull) as client aihub-1.18.0. Asked for by Erek from the "what to build next" list: "backups sit on the same disk as the hub, so one dead drive loses both. Copy them nightly to a place the owner picks (another computer through a handoff, or a storage bucket) and run a restore drill once." People who download the hub set up their own: copies are off in a new hub, no place is set, and nothing names Erek's computers. Erek's own hub stays off until he says yes.
- Places (up to 4): a folder (only under a folder the person who runs the hub lists in AI_BACKUP_COPY_DIRS, empty by default, so the portal can never write anywhere else; meant for a second disk or a network share mounted into the container; a folder on the hub's own disk works but raises a warning), an S3-compatible bucket (endpoint, bucket, region, access key, secret, optional prefix; AWS, Cloudflare R2, Backblaze B2, MinIO; https only except loopback), or one of the owner's computers (a device key, not a connector or restricted key) that fetches each copy.
- "Through a handoff" became a fetch: handoffs carry prompts, not files, so a computer place gets its copy by asking the hub (offsite_pending, then GET /api/offsite/<name>, then offsite_received with the checksum). The copy waits in DATA/offsite-outbox until fetched.
- Every copy is encrypted (AES-256-GCM in 1 MiB chunks, file format in hubstore/offsite_crypt.py; .aihb). The hub makes one key the first time it is needed and keeps it in meta; the owner writes down its recovery key (13 groups of 4 letters and digits). A copy never travels with its key, so a bucket or computer holding copies cannot open them. Losing the hub's disk and the recovery key means no copy can be opened, which is why an alert asks until the owner ticks "I wrote it down".
- How it runs: the maintenance thread calls offsite_run when copies are on and the last run is `hours` old (default 24; an hour after a failure). A run takes the newest backup (a fresh one first when it is older than `hours`), encrypts it once into DATA/offsite-work (needs twice the backup's size free), delivers it to every place (folder: .partial then rename; bucket: PUT with its SHA-256; computer: the outbox), records each copy in offsite_copies (target, name, bytes, sha256 of the sealed file, sha256 of the backup inside, made, received), and keeps the newest `keep` (default 7) in each folder or bucket. For a computer the outbox keeps only the newest copy and the newest one fetched; the computer keeps its own number.
- Restore drill: after the first copy to each place (again after a failed drill), every `drill_days` (default 30; 0 = no repeats) and on Copy now or Run the drill, each place's newest copy is read back, its checksum and the backup inside are checked against what was sent, it is decrypted and opened as a hub database (integrity check). A computer place's drill waits until the computer has fetched a copy, and then checks the outbox's copy.
- Restoring: deploy/restore_backup.py (now in the release package): `python deploy/restore_backup.py COPY.aihb --out hub.sqlite3`, asks for the recovery key (or --key-file), checks the copy and the database, and prints the steps to put it back. It needs only the cryptography package.
- Ops (ADMIN, portal only): offsite_get (unaudited read: settings, places without their secrets, last run, each place's copies and drill), offsite_set(enabled, hours, keep, drill_days, targets, key_saved) and offsite_key() (both need a fresh portal sign-in: offsite_key shows the recovery key), offsite_copy_now(wait), offsite_drill(target, wait). DEVICE: offsite_pending, offsite_received (also allowed for read-only keys). Status has an `offsite` summary.
- Portal (hub 1.26.1): static/js/offsite.js, loaded by status.js so both looks have it. Status shows an "off-disk copies" stat and an Off-disk copies panel under the stats: on or off, schedule, last copy or error; Copy now and Turn on or off (shown once a place exists); the recovery key (Show recovery key asks for a fresh sign-in, then "I wrote it down" sets key_saved); one row per place with its newest copy, fetch, error, same-disk warning and drill result, and Run the drill, Edit and Remove; Add a place (folder from the offered list, bucket fields with the secret blank to keep it, or a computer from devices_list without app keys); and How often and how many. Every save sends all places back (offsiteKeep: id and fields, never a secret); removing the last place while on also turns copies off. The panel refreshes with Status and every 20 s (3 s while a copy or drill runs), and keeps a place being edited, the add form and a shown key.
- Computer (client aihub-1.18.0): client/aihubclient/backups.py, `aihub.py backups pull --dest FOLDER [--keep N]` (default 7). It asks offsite_pending, downloads each copy through /remote/offsite/<name> into a hidden .partial file, keeps it only when its SHA-256 matches the hub's, reports it with offsite_received and removes all but the newest N copy files in FOLDER (only hub-YYYYmmdd-HHMMSS.sqlite3.aihb files are counted or removed). A copy already in FOLDER is reported without a second download. Nothing runs it by itself: the owner runs it by hand or from a scheduled task on that computer. The computer cannot open the copies.
- Alerts, only while copies are on: offsite-failed, offsite-stale (no copy for 2 x hours + 1 h), offsite-drill:<place>, offsite-same-disk:<place>, offsite-fetch:<place> (a computer has not fetched), offsite-key (recovery key not written down).
- Settings: AI_BACKUP_COPY_DIRS (comma-separated folders inside the container) in the release and standalone compose files and env examples, with a commented volume line for a second disk. Erek's own compose.yaml is not changed; that is part of turning it on.
Rollback: a release without these modules leaves the offsite_copies table and the meta keys unused and copies nothing; copies already made stay where they are.
Validation: hub_tests/offsite_cases.py (file format round trip, wrong key, tampered and cut-short copies; S3 signing against the AWS example signature, host styles; a new hub has copies off; folder copy encrypted, restorable and pruned; Copy now makes a fresh backup; place checks; bucket checksum and secret kept out of reads; drill catches a changed copy; computer fetch, wrong computer and checksum; owner-only ops, sign-in step-up and audit; overdue alerts; the restore tool). Full suite on rev 197 plus part 1: 387 run, all pass (1 skipped), also as a read-only copy; with part 2 (the panel's place round trip and a check that it calls only portal ops): 389, all pass; revision 199's deploy passed the portal layout check (60 views). Part 3: client/tests/test_backups.py (fetch, check, report, prune, a copy already here, a damaged or vanished download leaves nothing, unknown names refused, an older hub, the command line) and an end-to-end test of the real client against the live test server (fetch through /remote/, the drill then passes, the copy opens with the recovery key, keep 2, a copy changed on its way is refused and stays pending). The panel was also driven in a small fake page outside the suite (add, edit, remove, Copy now, drill, key, schedule); the deploy's portal layout check is its only real-browser test.
Not verified live: a real bucket (signing checked against AWS's published example and a fake bucket), a real second disk, and a real computer fetching (tested only against the test server).

---

# Routines and saved prompts: send a quick task with one press or on a schedule - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the quick tasks (prompt handoffs) and task inbox notes.

State: saved for deploy as hub 1.25.0 (hub only; no client change), on top of revision 196. Asked for by Erek from the "what to build next" list: "Scheduled routines: run a saved prompt on a chosen computer or agent on a schedule (nightly tests, a weekly memory tidy), with results in the activity feed", with "Saved handoff prompts" folded in. People who download the hub set up their own: a new hub has no routines, nothing names Erek's computers, and nothing runs until the owner adds one.
- How to use: portal, Connect devices, "Routines and saved prompts" (under the quick tasks and task inbox panels). New routine or saved prompt: name, Send to (the quick task form's own list: a computer, one client, an app, Auto with optional tags, or any), agent there, When (only when I press Send now; every N minutes, hours or days; or a time of day on chosen days), the task, and On. Each row has Send now, Edit, Turn off/on and Delete, shows the schedule in words, the next run, the last run with its status and answer, and Runs (earlier runs).
- Each run is an ordinary prompt handoff from the web portal (prompt_handoff_create('web', ...)), so nothing new can run anywhere: a computer asks its person first unless its own agent.json lets that agent run unattended, an app sees it when it checks its handoffs, Auto goes through task routing, and inbox rules apply. The quick tasks list names the routine that sent a task (operations.prompt_handoffs_list adds `routine`).
- The ideas list said "results in the activity feed": the hub has no single activity feed, so results show on the routine (last run, Runs) and in the quick tasks list.
- hubstore/routines.py, own tables only: routines (id, name, prompt, target stored resolved like rule targets: key id, pc-..., label:<app>, auto[:tags] or '' for anyone; agent; schedule text; tz; utc_offset; enabled; next_run) and routine_runs (routine, at, how schedule|now, outcome sent|skipped|failed, handoff, detail; the newest 50 per routine are kept). Quick tasks themselves are still pruned after 30 days; a run whose task is gone shows "older than 30 days".
- Schedules: '' (saved prompt), "every 30m" / "every 6h" / "every 2d" (15 minutes to 7 days; an interval keeps its rhythm), "daily 02:00", "weekdays 07:30", "weekends 09:00", "mon,thu 18:00". Stored in one canonical form. Times are in the IANA zone the portal sends (the browser's). A container can lack time zone data (requirements.txt does not add tzdata): then the browser's offset from UTC is used and the routine says it does not follow summer time.
- Running: a background thread (hubweb/maintenance.py _routines, every 30 s, started in server.py lifespan unless AI_BACKGROUND=0) calls store.routines_tick(): each due routine's next time is moved on in one transaction before anything is sent, so a run is never sent twice; a time missed while the hub was down runs once. A scheduled run is skipped (recorded as skipped) while the routine's previous task still waits or runs, so an offline computer does not pile up copies; a task sent to a key that was since removed does not count. A run the target refuses (removed key, inbox rule) is recorded as failed with the reason, and the schedule goes on. Send now works whether the routine is on or off and leaves the schedule alone.
- Ops (ADMIN, portal only; not for keys or MCP): routines_list and routine_runs(id, limit) (unaudited reads), routine_save(id, name, prompt, to, agent, schedule, tz, utc_offset, enabled), routine_delete(id), routine_run(id). Saving the same schedule keeps its next time; a changed schedule or turning it on counts from now. Up to 100 routines.
- Portal: static/js/routines.js, loaded by prompt-handoffs.js beside task-inbox.js, so both looks get it with no page change. A routine being edited keeps its form through the 20-second refresh.
Rollback: a release without the module leaves the two tables unused and sends nothing.
Validation: hub_tests/routine_cases.py (schedule parsing and next times in UTC, a fixed offset and America/Chicago where the machine has time zone data; a new hub has no routines (fresh database in a subprocess); saved prompt sent and answered; schedule due once, skipped while open, sent again once answered; off and on; targets stored resolved and auto routed; refused and removed targets recorded; input checks; unknown zones; run cap and delete; the background loop surviving a busy database; RPC owner-only and audit). Full suite on rev 193 plus this change: 357 run, all pass (1 skipped), also as a read-only copy with no network; on rev 196 plus this change: 371 run, all pass (1 skipped), also as a read-only copy with no network. Portal script checked with node --check.
Not verified live: a scheduled run reaching a real computer, and the panel in a real browser (no Playwright here, so the layout check was skipped).

---

# Hub name, address and sidebar links

Asked by Erek on 2026-12-02: "start breaking out the tasks in the next hub ideas" (the three name and address items from "AI Hub: what to build next"). He has not picked a new name, so the default stays "AI Hub".

- hubstore/identity.py is the one place for the hub's identity. ORIGIN is PUBLIC_ORIGIN, else DEFAULT_ORIGIN; server.py, device_bundle.py, hubweb/oauth_store.py and hubweb/login_creds.py all use store.ORIGIN, and device ZIPs swap store.DEFAULT_ORIGIN+'/ai' in the client files.
- The name is an owner setting (meta key hub_name, empty means the default). DEFAULT_NAME is AI_HUB_NAME, else "AI Hub". It shows in the tab title and sidebar of both portal pages, the sign-in, consent and setup pages, the Sign-in and passkeys page, the passkey site name (rp_name), the authenticator app's issuer and the OAuth resource_name. The MCP server's own name and instructions use DEFAULT_NAME, fixed at start.
- Sidebar links are an owner setting too (meta key sidebar_links, a JSON list of {label,url}, up to 8). An address is a path on the hub (starting with /) or an http(s) address; anything else is refused, and a stored value that does not parse shows no links. Links to other sites open in a new tab.
- The address stays configuration, not a setting: it sets the OAuth issuer and the passkey site, so changing it from the portal could lock everyone out.
- Ops: hub_identity (read, not audited) and hub_identity_set(name, links), both admin. Portal: Settings, then Name and links (static/js/hub-identity.js, loaded before app.js).
- First start of this version: a hub that already has projects gets the old Server monitor link (/fleet/) as its one link; a new hub gets none. A downloaded package starts with none either way (build_package.py sets LEGACY_LINKS=[] and DEFAULT_ORIGIN to localhost), and the portal pages no longer carry the link at all.
- Left as they were: product names in messages ("AI Hub client"), the alert webhook title, the device ZIP file name prefix and the client's built-in address.
- Hub 1.24.0. Tests: hub_tests/identity_cases.py.

---

# Small gaps from the next ideas list: downloads, setup with a key file, the recovery line, ids on approve and deny - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md (versions, packaging, device sign-in) and docs/design.md, then delete this note.

State: saved for deploy as hub 1.23.1 and client aihub-1.17.1, on top of revision 193. Asked for by Erek: "Let's think of some names and start breaking out the tasks in the next hub ideas" (the Fixes section, and "Ids on approve and deny results" under Improvements, of the Claude Doc "AI Hub: what to build next").

- Downloads carry the sign-in page and the settings menu. release/build_package.py FILES adds static/settings-menu.css, static/login-setup.html, static/login-setup.css, static/login-setup.js and static/qr-code.js. Before, a downloaded copy had a dead "Sign-in and passkeys" link and an unstyled settings menu.
- hub_tests/package_cases.py (new, imported by test_hub.py) walks every local file index.html and classic.html link, following linked pages from their own folder, and checks each one exists; where release/ exists it also checks each one is in FILES. A new static file a portal page loads must go into FILES, or this test fails.
- No dead Server monitor link in downloads. build_package.portal_page() takes any <a ... href="/fleet/">...</a> out of both portal pages, next to the address and title swaps it already made. Finding none is fine (owner-set sidebar links will replace the hardcoded anchor); an href="/fleet/" that survives stops the build.
- Packaged test runs: icon_cases.test_package_carries_the_icon, and the two build-script tests in package_cases, are skipped when release/build_package.py is absent, as it is in every package. Before, that icon test failed in packages.
- setup --key-file and --paste keep device_seed. client/aihub.py setup copies device_seed from the existing config whichever way the key came; before, only device sign-in did, so a computer without an operating-system id got a new signature and its keys stopped matching it. No config, or one that cannot be read, just means there is no seed to keep.
- The recovery line works on any install. static/login-setup.html now says docker exec <container> python -m hubweb.recover with the name from docker ps, or python -m hubweb.recover in the hub's folder with AI_DATA set when there is no Docker; hubweb/recover.py's docstring says the same. Install-specific docs keep their exact commands (deploy/HOME_DEVICE.md, deploy/standalone/README.md, release/template/README.md).
- Approve and deny results carry an id. device_code_approve and device_code_deny return id: the computer's id (pc-..., the same as computer; its key only exists once the computer collects it), so the audit log names the computer even when no key name was given. deploy_approve returns {approved, id, revision} and deploy_reject {declined, id}. docs/history.md's line that these results "carry no id" describes the old behaviour.

Tests: package_cases (new), device_signin_cases (ids, and the deny's audit target), sending_rules_cases (deploy ids), device_signin_client_cases (setup with a key file keeps the seed), icon_cases (skipped in packages).

---

# Tab icon

Asked by Erek on 2026-12-02: "think of a better name for it and set a tab icon". The name is still open (options are in the
"AI Hub: what to build next" doc, Cairn suggested); nothing was renamed. The icon is name-neutral so it survives a rename.

- Design: a hub-and-spoke mark (one larger centre node joined to three outer nodes) on a rounded tile in the portal's own accent
  green. static/favicon.svg switches colouring with the browser's colour scheme: deep green #1e7a4c with a white mark in light mode,
  the dark theme's mint #a7e8c3 with a #0f2a1c mark in dark mode, so it reads on light and dark tab strips. Drawn on a 32-unit grid
  and checked at 16 and 32 px.
- Fallbacks: static/favicon-32.png (light colouring, for browsers without SVG icons) and static/apple-touch-icon.png (180 px,
  full-bleed square for home-screen icons, stored as a 16-colour palette PNG of about 1.5 KB). No .ico, so build_package.py's
  BINARY list did not change.
- Where it is linked: static/index.html and static/classic.html (href static/...), static/login-setup.html (relative to static/),
  and every page that uses consent.css (connector consent, portal sign-in, first-run setup) through oauth_page.ICON_HEAD, which
  LOOK_HEAD includes. Those pages are public, so oauth_page.ASSETS serves the same three files under /oauth/assets/ (PNG read as
  bytes); /static stays behind the portal login. The PNG link comes first with sizes="32x32" so browsers that support SVG pick the SVG.
- To change the icon: replace the three files in static/ (keep the names). The sign-in pages read them once at start.
- Package: release/build_package.py FILES lists the three files.
- Tests: hub_tests/icon_cases.py (files are valid, every page links them, the links resolve, /oauth/assets/ serves them publicly).
  The PNG check walks every chunk's checksum: revisions 190 and 191 each stored apple-touch-icon.png with part of it missing
  (a stretch of the long base64 text written into the save call went missing), which a header-only check passed. Revision 192
  replaced it with the smaller palette PNG and the read-back matched.
- Saved in four parts: revision 190 (icon files, sign-in pages, package), 191 (index.html), 192 (classic.html and the
  palette home-screen icon), then the tests and this note. Each part passes the test run on its own.

---

# Smaller fixes from the hub review - 2026-12-02 (Claude Duet cloud)

Merge into docs/history.md. AI_CONTEXT.md is already updated (versions, client layout, memory budget, the MCP save size, open items).

State: saved for deploy as hub 1.23.0 and client aihub-1.17.0, on top of revision 177 (skill sync and living project state). Asked for by Erek:
"Also all the smaller improvements from the first hub improvements task should be done as well" (the "Smaller improvements" list of the hub review).

What changed:
- Portal caching: server.py answers `/`, `/classic`, `/static/*` and `/client/*` with `Cache-Control: no-cache`, so a browser asks again each
  time (an unchanged file is a 304 from its ETag) and the first load after a deploy runs the new portal. Test in hub_tests/server_cases.py.
- Handoff loose ends: hubstore/handoffs.py `handoff_report` takes no more reports on a handoff that was superseded, cancelled or expired, or
  that the reporting computer already reported done; once a handoff is claimed, only the computer that claimed it may report. `handoffs_list`
  now names `expired` among the states. Tests in hub_tests/handoff_cases.py.
- Container memory: hubweb/bodies.py `BodyBudget`, wired into server.py's Guard, lets request bodies over 1 MiB in only while their total stays
  within 96 MiB; the rest wait in arrival order, up to 30 s, then get 503 with Retry-After (`AI_BODY_BUDGET_BYTES`, 0 turns it off;
  `AI_BIG_BODY_BYTES`; `AI_BODY_WAIT_SECONDS`). deploy/load_check.py starts a throwaway hub and measures peak memory: four 50 MiB checkpoints
  at once peaked at 817 MiB without the budget (past `mem_limit: 512m`) and 326 MiB with it.
- Client pinning: `aihub.py update --pin [version]` keeps a computer on its client (a saved older version can be put back first) and `--unpin`
  follows the hub again (agent.json "pin_client"). Update and the update task skip a pinned client; the hub's Update all computers skips pinned
  computers and says how many kept their version, sends them no update notice, and the portal shows "pinned". Tests in
  hub_tests/device_cases.py and the client tests.
- Client split: aihub.py (about 600 lines, was 1,270) and modelswitch.py (about 400, was 1,670) keep their command line, settings, connection,
  sign-in and update code. The rest moved unchanged into client/aihubclient/: projects, agents, kit and receiver for aihub.py; switch_launch,
  switch_back, switch_handoffs and switch_usage for modelswitch.py. Each moved function takes the program first and reads its settings and
  helpers through it, so tests that patch aihub.X still reach it, and the programs keep a one-line function under every moved name. A computer
  that has the programs without the folder fetches the missing modules from the hub, for the same client version only, each checked against
  its SHA-256 and compiled before it is written. Skill sync's hook and receiver calls (aihub-1.16.0) carry over. Tests:
  client/tests/test_client_split.py.
- Docs: docs/design.md (pinning, the split client, handoff report rules, the MCP size cap, the memory budget, portal caching, first-run setup,
  Agents now, and the sign-in page's new place under Settings); client/DESKTOP_HANDOFF.md rewritten as a general guide to the receiver and its
  launch modes; release/template/README.md says to copy client/aihubclient/ too.

How it was checked, on revision 177 plus these changes: test_hub.py 338 tests OK (1 skipped: the layout check needs a browser), client tests
127 OK, client/test_modelswitch.py 41 OK, deploy/test_home_deploy.py 15 OK, node --check on the changed scripts. The load check was run in the
cloud workspace, not on eg-server.

Still open:
- Not tried on a real computer yet: the split client (receiver, hooks and modelswitch on Windows, macOS and Linux), client pinning, and the
  load check on eg-server itself.
- The MCP library caps each /mcp request at 4 MiB, so a checkpoint through MCP carries about 3 MiB of files; bigger changes go in parts.
- From the review, left to other work: paged and sorted skill search (built with skill sync), tagging each deploy and showing the deployed
  version (deploy status), the Agents now rollout on other computers (installs on the owner's devices), deleting the portal-fix staging project
  (the owner's step).

Next action: deploy the last revision of this save. Then run `aihub.py update` on one computer, check `aihub.py status`, the receiver and an
agent hook there, and only then use Update all computers.

---

# Skill sync and follows, and living project state - 2026-12-02 (Claude Duet cloud; hub 1.22.0, client aihub-1.16.0)

Asked for by Erek, from the hub review: "Let's put the skill sync and subs and living project state in a different task", with users who download the hub able to "set up their own experience". The review asked: let each computer or agent follow tags or pinned versions, get updates pushed and see which skills get used; page skill search and sort it by use; split AI_CONTEXT.md into a short state page plus an archive, merge pending notes on deploy, and flag memories nobody has touched in months.

State: saved for deploy (hub 1.22.0, built on revision 170). Client aihub-1.16.0 ships with `aihub.py update` (or "Update all computers"); older clients keep working and simply do not sync skills. New tables only, created on start; an older hub ignores them after a rollback.
- Skill follows (hubstore/skill_subs.py): every computer and app, one computer or one key follows skills by purpose tag or by name, optionally held at a version. The owner sets them in the portal (Skills > Who gets which skills); a toggle there decides whether computers and apps may change their own (`skill_follow`, `aihub.py skills follow`). Nothing is followed by default, so existing installs change nothing.
- Skill sync: `skill_sync(have)` (RPC device op and MCP tool) answers what the caller should hold, the changed files and what to remove. Client aihub-1.16 (client/aihubclient/skills.py) syncs at receiver start and every round into ~/.claude/skills (and existing ~/.codex/skills, ~/.config/opencode/skills; agent.json `skills.dirs`, `"sync": false` to stop), never touches folders it did not write, leaves edited skills alone and removes what is no longer followed. `aihub.py skills sync|list|follow|unfollow`.
- Usage: opens through MCP (`skill_get`, `skill_read_file`), installs by the sync and Claude Code Skill tool loads (PostToolUse hook, `skill_used`) are counted; skill cards show uses and how many agents hold the skill; `skill_search` pages (`offset`) and sorts (`sort` newest, uses, name); the portal sorts A to Z, newest or most used.
- Living project state (hubstore/project_state.py): per-project state page, history archive and notes folder (defaults AI_CONTEXT.md, docs/history.md, docs/pending), owner defaults for every project; `project_notes_merge`, and merge `on_save` or `on_deploy` (when a home computer reports its sync done); automatic merges wait while a save says "part N of M" with N below M. `project_state` gives it whole: state page text, notes, latest save and next steps, recent saves, stale memories, settings. brief_me reads it through the `living` source registered with briefing.register_source (before memories): notes not merged yet rank above other matches, history entries count when they match the task, stale memories are general context, and the state page is pinned when a project keeps it somewhere other than AI_CONTEXT.md (brief_me's `state` source already pins AI_CONTEXT.md). The recent block lists a note's title without its " - date (who)" ending. Portal: Project > Overview > Current state (read the page, Merge notes now, settings; static/js/state.js, loaded by handoffs.js so the portal pages are unchanged).
- Memory freshness (hubstore/memory.py): searches with a query mark memories used; "Still true" (`memory_review`) marks one checked; untouched for 90 days (owner setting, 0 = off) is flagged in Memories ("Not touched lately").
- This hub's own AI_CONTEXT.md became the short state page (with a "Reading project state" section); docs/history.md holds its old text, and the hub merges new notes above it; AGENTS.md tells agents to write a note per change. Design details: docs/design-skills-and-state.md.
Validation: local mirror of revision 170 plus this change: hub suite 334 tests pass (1 skipped: the browser layout check), client suites 159 pass, `node --check` on every portal script. Rebased by text onto revisions 161 to 170: store.py MODULES, hubstore/__init__.py, hubweb/operations.py (ADMIN, UNAUDITED), hubweb/mcp_tools.py and test_hub.py keep their lines; patch_files saves (RPC and MCP) also run the on-save merge.
Open items: skill sync not yet tried on a real computer (needs "Update all computers" or `aihub.py update`, then a follow in the portal). Portal screens checked by the deploy gate's layout check, not in a browser by me.

---

# Task inbox and routing: send a quick task to "auto" and the hub picks the computer and agent - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the quick tasks (prompt handoffs) notes.

State: saved for deploy (hub only; no client change, clients from aihub-1.15.0 take routed tasks unchanged). Builds on rev 146's quick tasks.
Asked for by Erek: "the big task, the task inbox and routing" (review: "queue work once and let the hub pick the computer and agent by what it can do, who is online and which plan still has usage left"), with people who download the hub setting up their own experience: routing rules are the owner's, nothing names Erek's computers, and existing installs behave as before.
- How to use: send a quick task with to="auto", or "auto:tag1,tag2" (up to 8 tags) to need computers the owner tagged. The portal's Send to list has "Auto: the hub picks" with an optional Needs tags field; MCP handoff_prompt(to="auto") and `aihub.py task send --to auto` (the client passes `to` through) work the same. Plain targets (a computer, a key, a connector, or empty for anyone) work exactly as before unless the owner turns on route_anyone, which routes empty-target tasks too.
- Storage: routed tasks stay rows in prompt_handoffs with to_device='route'; new columns routed_to (the key it is offered to now, '' while it waits in the inbox) and route (JSON: needs, agent asked, tried keys, mode ''|held|assigned|free, note, at). Both are added with ALTER TABLE when missing. A key only sees a routed task while routed_to is that key (poll query), so an older release just lets them expire after HANDOFF_DAYS.
- hubstore/task_routing.py (the core, no ops): picks among keys that listen (routing_seen, written by each key's prompt_handoffs_poll at most every 30 s; apps check through handoffs_waiting, which polls too), carry the needed tags, have the asked agent (client-reported agents), have usage left (usage_reports from the model switch; a report counts until its reset, else usage_hours, at most 7 days) and are under their open-task limit. Never the sender's own key or computer, an expired or project-restricted key, a key set off, or an app unless the owner allows apps. Ranking: owner rule's prefer list, then priority, then known agent, fewer open tasks, most recently seen. When the computer's first agent is out of usage it asks for the next one with usage left. A pass runs from receivers' polls at most every 10 s; a task moves on when its key declines it, fails it with an out-of-usage reply (OUT_OF_USAGE in prompt_handoffs.py), stops listening, or has not taken it within reroute_minutes; after 10 keys it ends as declined/failed as usual. A task nobody can take waits in the inbox with a note naming the closest reasons ("Waiting in the task inbox: b: busy; c: lacks the tag gpu").
- hubstore/task_inbox.py (owner, ADMIN ops): routing_get, routing_set(options, rules), routing_receiver_set(device_id, mode, tags, priority, max_open), task_inbox_list, task_inbox_assign(handoff_id, to), task_inbox_route(handoff_id). routing_get and task_inbox_list are unaudited reads. Options with defaults (all in meta key 'task_routing'): enabled True, route_anyone False, apps False, usage_everywhere False (one computer's out-of-usage report counts everywhere when on), online_minutes 5, reroute_minutes 10, max_open 2 (0 = no limit), usage_hours 5. Rules are ordered, first match wins: when {words in the prompt, agent, sender, needs tag} then prefer [computers, keys, connector names or tag:x], only (limit to that list), agent (set it), hold (keep it in the inbox for the owner to assign). Rule targets are stored resolved (key id, pc-…, label:<name>) so renames do not change them. Per-key mode: '' follows the options, on (also for an app), off (never routed to).
- Portal: static/js/task-inbox.js, loaded by prompt-handoffs.js so both looks get it with no page change. A Task inbox panel on Connect devices lists waiting and running routed tasks with Assign, Route again and Withdraw, and holds the per-key settings, the options and the rules editor (ordered, with up and down).
- Access settings (rev 152-160): routing keeps the owner's inbox rules (hubstore/inbox.py). It never offers a task to a key whose rule refuses the task's sender (the waiting note leaves that reason out unless nothing else explains it), and task_inbox_assign refuses such a key. A named target still goes through _inbox_check as before; a routed one is checked per candidate. Op names avoid inbox_list/inbox_set, which are Access settings' ops.
- MCP: handoff_prompt's text mentions "auto" and "auto:gpu"; no new tools.
Rollback: removing the two modules and the hooks leaves routed rows that nobody polls; they expire after HANDOFF_DAYS. The extra columns and tables are harmless to older code.
Validation: hub_tests/task_inbox_cases.py (store, RPC and MCP: tags and round trip, inbox wait, decline and out-of-usage hand-on, max tries, agents and usage left, load, priority, sender and restricted and app exclusions, quiet and slow keys, owner rules, options and per-key settings, portal ops, a connector sending to auto, inbox rules). Local mirror suite on rev 160 plus this change: 263 run, all pass except one Access settings skill-publishing case that needs rev 160's skills.py, which the local copy does not have (1 skipped); portal script checked with node --check and a fake-DOM run. Rebased onto rev 161 (patch tools, deploy status, brief me) by text: store.py MODULES, hubstore/__init__.py, operations.py, mcp_tools.py and test_hub.py each keep rev 161's lines unchanged (checked by hash); no names clash with rev 161's new modules; rev 161's own tests were not run locally.
Not verified live: a real computer taking a routed task, and the panel in a real browser.

---

# Sign-in and passkeys: easy to find, clear to set up - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the portal and connector sign-in section.

State: saved for deploy (portal pages and three server messages; no change to how sign-in is checked, no new operation, table or environment
variable). Asked for by Erek: "Portal sign in and password enrollment needs to be cleaned up a little, it is hard to find where the setup is
and how to add a new password or passkey".

Where it is now:
- Settings menu (bottom of the sidebar, index.html and classic.html): a line, then "Sign-in and passkeys" (an <a id="signin-link">; app.js ORDER
  keeps it last after Theme, Colours, Look and Motion). Styles for the link and the <hr> are in static/settings-menu.css (linked after palettes.css).
- Connect devices > Apps: a "Sign-in and passkeys" button in place of the small link at the end of the note.
- Jump to (Ctrl+K): "Sign-in and passkeys", "Add a passkey" (#passkeys), "Set up or change the password" (#password).

The page (static/login-setup.html, .js, .css, plus static/qr-code.js), renamed from "Connector sign-in":
- At a glance: passkey count, password state (On, Not finished, Off), portal sign-in; a warning when nothing is set up.
- Passkeys: list with added and last-used dates and Remove; "Add a passkey on this device" needs no name (the default is the device and
  browser, such as "Windows · Edge", numbered when taken). Clear messages for a cancelled prompt and for a page opened at another address
  than PUBLIC_ORIGIN (passkeys only work at the hub's own address; the page warns before you try).
- Password and authenticator: two steps. Password typed twice; "Change your password" once one is set. The authenticator step shows a QR code
  of the otpauth:// link (static/qr-code.js: byte mode, level M, versions 1-15, no dependencies, CSP-safe SVG), the setup key in groups of
  four with Copy, and the link for a phone. Connecting a different app asks first, because login_totp_begin pauses password sign-in until a
  code is confirmed.
- Removing the last working way to sign in asks first and says what happens (locked out when portal sign-in is on).
- Portal sign-in: the steps in order (add a way, Test sign-in, Require sign-in, then remove the proxy login), On/Off state, Sign out at the top,
  and the recovery command. Test sign-in builds its `next` from the page's own path, so it no longer assumes the /ai prefix.
- Apps: open the 10-minute window (refreshes while open), the connector address with Copy, and how approval works.
- Step-up: a stale session (403 with stepup) shows "Confirm it is you", which signs in at /oauth/portal?stepup=1 with `next` back to the same
  section. The rest of the portal (static/js/base.js api()) now offers the same sign-in in the same tab instead of an error that said to open
  a new tab.

Server text only: oauth_page.py NONE_SET_UP and setup_page.py point to Settings, Sign-in and passkeys; oauth_web.py's registration error points
to Connect devices, Apps, Allow a new app.
Docs: deploy/HOME_DEVICE.md and deploy/standalone/README.md now say Settings, Sign-in and passkeys (and Allow a new app). Still to change at the
next merge: docs/design.md, the enrollment line under "Sign-in factors", still says ("Connect devices" -> Set up connector sign-in).

Validation: node --check on the changed scripts; a fake-DOM run of login-setup.js (nothing set up, password then code, step-up banner and its
link, window open, last-passkey warning); every QR mask and versions 1, 3, 7, 8, 12 and 15 read back by an independent reader (format and
version bits against the published tables, Reed-Solomon check, text decoded); palette_contrast.py still 0 below target;
test_hub.py on revision 160 plus these changes: 250 tests, 1 failure unrelated to sign-in (DeviceBundleUrlTests, the test machine's origin).
Not yet tried in a real browser or with a real authenticator app.

---

# Patch tools, chunked uploads, deploy status with full logs, brief_me - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the MCP tool notes.

State: saved for deploy (hub 1.21.0). Server-side only: no client update, no change to the pinned deploy script on a home computer, and existing installs keep working (new tables only, created on start; an older hub ignores them after a rollback).
Asked for by Erek: patch and deploy tools with diff changes, deploy status and full logs, and "brief me". Generalized owner-set access, skill sync and the living project state, and the task inbox are separate tasks.
- patch_files (hubstore/patches.py + textpatch.py): change part of a file instead of resending it. Edits per path: {old,new[,all]} exact replacement (unique unless all; an LF `old` also matches a CRLF file), {diff} a unified diff of one file (placed by its start line, found nearby if it moved, loose match on trailing spaces; untouched lines keep their endings; "\ No newline" markers honoured, without them the file keeps the ending it had), {content} whole text, {hash} a file already uploaded, {delete:true}. Up to 500 edits, one revision, same base-revision check as checkpoint ("Conflict: server revision is N") and same event_id de-duplication, size limits and manifest checks. dry_run returns the would-be revision and a diff preview (cut at 60000). Refuses binary, non-UTF-8 and parts-stored files for text edits.
- upload_part (hubstore/chunks.py, MCP and device RPC): a large file in pieces (up to 4 MiB each, 1024 parts) for connectors, which cannot reach the blob endpoint. Parts go to big_parts; when all are in and the SHA-256 matches they become one ordinary blob (read_file, search and patch_files work on it), then a {hash} edit saves it. A file the hub already has returns complete at once; a wrong total or a file over the size limit discards the parts. This replaces the staging-project workaround.
- Deploy status and full logs (hubstore/deploys.py, redact.py): tasks_report strips secrets (private keys, Authorization/Bearer, known key prefixes, JWTs, user:pass@ in URLs, KEY=value for password/secret/token/api_key and the like) from device task output, keeps the last 8000 characters on the task row as before, and the whole log in task_logs (up to 2,000,000 characters, start and end kept when longer). deploy_heads tracks per project and home device the pulled, live and failed revision: a sync whose output has "Pulled revision A -> B" applies B; "Already at revision N" deploys nothing; a failed sync without a pull counts against its revision; a `run` task named deploy (DEPLOY_ACTIONS) applies what was pulled, so it is the retry. Logs go with their task (14 days), heads with their project.
  - deploy_status(project_id, revision=latest, wait_seconds 0-45 over MCP): state live (every home device applied it or newer), deploying, waiting, approval (held by the owner's deploy setting from the access settings work, hubstore/policy.py), declined (the owner said no), failed (with errors, log_tail and the task id), unknown, or no_home (with the `aihub.py link --after-pull` hint). deploy_log(task_id, offset, limit 1000-200000, find): the whole log, paged, or matching lines with line numbers.
  - Portal: Status, device tasks: a finished task's Result has a Full log button (static/js/status.js) that loads deploy_log in place of the 300-character tail.
- brief_me and memory_find (hubstore/briefing.py): memory_find ranks the project's and hub-wide memories by words (BM25, light stemming, names count double) where memory_search is one substring. brief_me(project_id, task, max_chars 1000-60000 default 8000, sources) returns one Markdown brief: latest save with next steps and AI_CONTEXT.md (pinned), earlier saves, memories and skills ranked by the task's words; each source gets its share of the room first (state 0.35, memories 0.45, skills 0.2), what is left goes to the next best matches, then general context; reports what was included and omitted.
  - Pluggable: register_source(name, title, share, fn, before=None) adds a source; fn(c, project_id, query_words, item_max) returns items dict(title, text, ref, score, pinned). The living project state (its own task) plugs in here, for example `register_source('living','Living project state',0.3,fn,before='memories')`, without changing brief_me.
- Access: patch_files is a write (protected projects and restricted keys as checkpoint; hashes in edits must be the key's own uploads when restricted). memory_find, brief_me, deploy_status, deploy_log are READ_OPS; deploy_log is limited to granted projects for restricted keys. upload_part needs a key that can write.
- MCP INSTRUCTIONS point agents at brief_me at the start of a task, patch_files for small changes and deploy_status after a save.
Validation: hub_tests/patch_cases.py, deploy_cases.py, brief_cases.py (store and live-server MCP tests). test_hub 304 OK, run on top of the access settings save (revision 160) (1 skipped: the layout check, no Chromium in the cloud mirror).
Not verified live: a real home device's deploy reported through deploy_status (needs this revision deployed first), and the Full log button in a browser.

---

# Access settings: the owner decides which computers, keys and apps may read, write, deploy and send work - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the access and keys section, and add hubstore/policy.py and hubstore/inbox.py to the module map.

State: saved for deploy (hub code only; no client change, no new environment variable). Asked for by Erek: "I want users who download this to be able to control which computers and agents can touch the code so I don't want to set any specific things ... I would like to generalize other aspects so that users can set up their own experience as well."

Every default is the behaviour from before. A hub whose owner never opens Access settings works exactly as it did, Erek's included.

Settings (Connections page, new "Access settings" panel under Your computers; changing one is a step-up: the portal asks to confirm the sign-in):
- new_keys / connectors: full (default), write (no publishing) or read. What a key made in the portal, and an app approved through OAuth, starts with. Keys approved by device sign-in keep the permission picked on the approval page; only the project scope applies to them.
- new_keys_scope / connectors_scope: all (default) or granted (the key starts limited to projects granted to it). An app approved again keeps the grants of its earlier keys with the same name.
- connector_sending: allow (default) or block. Block stops approved apps (oc_ keys) from handoff_create, prompt_handoff_create and task_create.
- skill_publish: anyone (default, any key allowed to publish), first (only the key that first published a skill, and the portal, publish its new versions) or portal.
- deploys: auto (default), approve (every save waits for approval before home computers pull it or run its task) or granted (saves by keys granted to the project go at once, others wait). Each project can override it: deploy_rule_set, and a "Saves reach home computers" select on the project's handoff form.
- require_fingerprint: a key works only on the computer that first used it. AI_REQUIRE_FINGERPRINT=1 still forces it on (the panel then shows it as set by the server).
- protect_new_projects: a new project is protected and granted to the key that created it.
- idle_key_days: 0 (never, default) or a number of days after which an unused computer key is paused (401 with a message to wake it in the portal). Apps are never paused. A Wake button on the key row sets it as used now.
- Inbox rules ("Who may send work"), per computer (pc-…), key or app (label:connector: <name>): anyone (default; no row), own (its own clients and the portal) or listed (the portal plus named keys, computers or labels). Checked in handoff_create, prompt_handoff_create and task_create, and senders that are not allowed are left out of what the receiver polls or claims.

Storage: meta('access_policy') holds only the settings that differ from the defaults (removed when all are back to default). New tables deploy_rules(project, mode, since) and inbox_rules(receiver, mode, allowed, updated). Tasks gain a 'held' status: a held sync folds into the newest save; deploys_held lists them, deploy_approve(id, revision) releases one (Conflict when a newer save arrived, so the owner approves what they saw), deploy_reject skips it. The alerts list shows "deploys-held" while any wait. Unsetting a home or revoking a key also clears its held tasks.

Ops (portal only, admin): access_settings, access_settings_set (step-up), key_wake, deploy_rule_set, deploys_held, deploy_approve (step-up), deploy_reject, inbox_set, inbox_list.

Sign-in files touched (for the separate sign-in and password/passkey cleanup task): hubweb/portal_login.py only adds 'access_settings_set' and 'deploy_approve' to STEPUP; hubweb/device_signin.py only adds one store._new_key(c,key_id,chosen=True) call in _issue; hubweb/oauth_store.py only adds one store._new_key(c,token_id,connector=True) call in exchange_code. No sign-in page, flow or factor changed.

Known limits:
- A device pulls the latest revision when it runs a sync task, not the revision that was approved. With deploys set to approve, a save that lands between a device claiming an approved task and pulling could ride along. Closing it needs the client to pull task['revision']; left for a client release so it does not overlap other client work.
- The timing settings (handoff days, silent minutes, backups) stay environment-only.
- The setup-specific parts (hub address, title) were already generalized by the release builder; deploy/home-deploy.py is Erek's own script and is not shipped.
- The hub version was not bumped here, so it does not collide with other saves in the same round.

Validation: hub_tests/policy_cases.py (AccessSettingsTests, 4 tests) and hub_tests/sending_rules_cases.py (SendingRulesTests, 4 tests). Full test_hub run in a cloud mirror of rev 151: 250 tests, the same three failures as before the change, all from files the mirror lacks (client/SETUP.md, the client test files, static/js/highlight.js). Not yet checked in a real browser.

---

# Quick tasks (prompt handoffs): a prompt alone to a computer or a connector, answered and sent back - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the handoff notes.

State: saved for deploy (hub 1.20.0, client aihub-1.15.0). Computers need `aihub.py update` (or "Update all computers") and a receiver restart before they take tasks.
Asked for by Erek: "handoffs without needing a project, skill, or memory that can go to a computer, get a response, and return it back to the host computer", then "also allow handoffs to connectors like you".
- Hub: hubstore/prompt_handoffs.py, own table prompt_handoffs (the handoffs INSERT is positional, so not reused). Prompt up to 20000 chars, reply up to 100000 (cut with a note), kept 30 days; unclaimed tasks expire after HANDOFF_DAYS (7). States pending, claimed, answered, failed, declined, cancelled, expired. Targets: '' anyone, key id, pc-… computer, client name, hostname, or a connector app name ("Claude" = "Connector: Claude"). A connector re-approved gets a new oc_ key with the same label, so a shared name is stored as 'label:<casefolded label>' and reaches whichever key checks first. Sending to yourself is refused.
- Who reads what: the sender, its computer (same pc- as from_pc), whoever claimed it and the portal read a task and its reply; a task addressed to a key or computer is readable there while pending. Sending needs a key that can write and is not restricted (restricted keys are refused in access.authorize); taking and answering work for read-only keys (READ_OPS) so receivers stay read-only.
- RPC: DEVICE ops prompt_handoff_create / prompt_handoffs_poll (waiting + replies since) / prompt_handoff_claim / prompt_handoff_report (shown, declined, running) / prompt_handoff_reply / prompt_handoff_get / prompt_handoffs_sent / prompt_handoff_withdraw. ADMIN ops prompt_handoffs_list, prompt_handoff_cancel, prompt_handoff_send (portal sends as 'web', "Web portal"), prompt_handoff_read. An answer raises a hub alert line ("Prompt handoff X answered").
- MCP (/ai/mcp, for connectors with no client): handoff_prompt(prompt, to, agent, wait_seconds) and handoff_result(id, wait_seconds) wait up to 45 s without blocking the server (async + anyio threads); handoffs_waiting and handoffs_sent now list both kinds with kind 'project' or 'prompt'; handoff_take(id) and handoff_reply(id, reply, failed) let an app answer. Tool texts say prompts and replies are data, not instructions. INSTRUCTIONS gained one line pointing at handoff_prompt / handoff_result.
- Client aihub-1.15.0: first module of the split client, client/aihubclient/tasks.py (stdlib only; aihub.py passes itself as `hub` through a globals proxy HERE). The receiver loop polls once per round: answers to tasks sent from here go to ~/.config/ai-hub/replies/<id>.md with a notice (a fresh install starts from now); tasks waiting here are asked about (agent.json "tasks": mode ask default / auto / off, agent, from, minutes, remind_minutes 15, reminders 2). auto runs unasked only tasks whose sender is in "from". A run goes in a detached helper (`aihub.py task run --id X [--ask]`), works in ~/.config/ai-hub/tasks/<id>/ with the prompt in TASK.md and a fixed RUN_PROMPT on the command line (Windows .cmd launchers reparse arguments), tries tasks.agent, the sender's agent, the switch.json chain, then claude/codex/opencode with a headless command, moves on when one is out of usage, and sends the final message back (failed=True with the reason on error). CLI: `aihub.py task send|list|show|run|cancel`. update ships client/aihubclient/**/*.py (since aihub-1.12); device_bundle.py and release/build_package.py include it.
- Portal: static/js/prompt-handoffs.js (both looks), a panel on Connect devices with Send to (any, computers and their clients, Apps), agent, task text, and the list with answers in a fold-out; Withdraw on open tasks; refreshes every 20 s while the view shows.
Validation: hub_tests/prompt_handoff_cases.py (store, RPC and live-server MCP tests: round trip, targets incl. re-approved connectors, refusals, exclusive claims, who may answer and read, restricted and read-only keys, expiry, withdraw, version warning, a 2 s wait returning early while other requests are served) and client/tests/test_prompt_handoffs.py (ask/auto/off, reminders, answers saved, TASK.md written and the prompt never in argv, decline, out-of-usage fallback, failure reply, `aihub.py task` reaches the module). test_hub 266 OK (1 skipped: the layout check, no Chromium in the cloud mirror); client suites 118 + 41 OK; deploy tests OK. The layout check runs in the deploy gate.
Not verified live: a real computer taking a task (needs the update) and a Claude Duet session answering one through handoffs_waiting.

---

# Skill purpose tags

Asked by Erek on 2026-12-02: "all skills should have generated tags to better filter them by purpose, eg web dev, security, etc".

- 17 purpose tags plus Other, up to four per skill: Security, AI Hub, Science & lab, Mobile & native, 3D & graphics,
  Animation & video, UI & design, Web dev, AI & agents, Research & papers, Data & ML, Testing & debugging, Code quality,
  DevOps & infra, Writing & docs, Planning & decisions, Hardware & devices.
- Code: hubstore/skill_tags.py (scoring, storage, refresh) and hubstore/skill_tag_rules.py (the words per tag). Tags live in their
  own `skill_tags` table, so a rollback just ignores it.
- Scoring: a keyword found in the name counts 3 points, in the description 2, in the first 8000 characters of SKILL.md 1 (capped
  per part at 9, 6 and 4). Clauses that point at other skills ("for X use Y", "Don't use for", "prefer Z", "rather than") are
  dropped first. A tag needs 3 points from the name and description, or 2 there plus body support; tags under 30% of the best
  one are dropped. Nothing qualifies: the best body match, else any hint, else Other. A `tags:` frontmatter line (ids or labels)
  adds declared tags first.
- When: `skill_publish` tags each new version. At start the hub tags every skill that is untagged or was tagged under an older
  `RULES` number (bump it after editing the words; all 358 skills take about 4 s).
- Search: `skill_search(query, limit, tag)` and `tag:<id>` words in the query (MCP and RPC; several tags comma separated must all
  match; an unknown tag is an error that lists the tags). `skill_catalog`, `skill_get`, search results and `skill_publish` return
  `tags`. `skill_tags_list` (read op) gives the counts behind the portal's Purpose chips under the Skills filter box
  (static/js/skills.js); cards show their tags and the skill dialog lists them.
- Tuned on the 358 skills in the store on 2026-12-02 from names and descriptions (bodies were not read for tuning): 1 skill
  (ask-emil) stays Other from those alone.
- Tests: hub_tests/skill_tag_cases.py (store level, plus one RPC class that needs the server test deps).

---

# Agents now: the agent_status tool carries the check-in rules - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to "Agents now: stays small, and OAuth connectors (Claude Duet) can report".

State: saved for deploy (hub code only; no client change). Asked for by Erek: "make sure this duet agent check in behavior is saved so it performs correctly when others use this", then "Add to the tool too".
- hubweb/mcp_tools.py: the agent_status tool description, which every /mcp agent sees in tools/list, now holds the check-in rules for agents with no AI Hub client: working with a short task when work starts; asking with the question as task only while a real question or choice waits on the user; stopped when finished, including when the work only waits for the user to mark it done; the same agent and session on every call so stopped clears the entry; a coordinator passes the rules to its helper sessions and stops a helper's entry with the helper's agent and session if the helper did not. The Claude Code `mcp_tool` hook recipe is kept, shorter. Agents with aihub.py are still told they need not call it.
- Still not in the hub's MCP INSTRUCTIONS (earlier decision: every agent reads them, and client agents report by themselves).
- The same rules are also kept as hub-wide memory agents-now-checkin-for-connector-agents and skill duet-agents-now-checkin.
Validation: hub_tests/agent_status_cases.py (AgentStatusMcpTests, run on EndToEnd) checks that the tools/list description holds each rule; it fails on the old description. Full test_hub run in a cloud mirror of rev 138: same results before and after the change (the mirror lacks the hub-only setup files and uses the package's device_bundle.py, so its one device-bundle failure is the mirror's, not the hub's).

---

# Portal extras and colour themes

Added after the rev 124/125 portal fixes, from the private portal preview Erek approved (renproton X post) and the SolutionB2u
"Japanese gradient vol 1" colours.

- Jump to: Ctrl K / ⌘K or the sidebar button opens a search over pages, actions, projects and skills (static/ui/command-palette.js).
- Projects: sort by last updated, name or most saves, and pin projects to the top; kept in the browser's localStorage
  (`aihub-project-sort`, `aihub-pins`), nothing saved to the hub (static/ui/project-order.js).
- Skills: family chips above the Library that fill the filter (static/ui/skill-groups.js).
- Connect devices: a line saying how many enrolled clients are behind the hub's client (static/ui/client-versions.js).
- Colours: 33 colour themes plus Default, on both looks, chosen with the Colours button in the sidebar and kept per browser
  (`aihub-palette`). The dialog groups them as Gradients (the 9 "Japanese gradient vol 1" themes), More gradients (20 themes with
  the colours sampled from heydamir's "20 textured gradients" X post) and Textured gradients (4 themes, Ember Rain, Signal Bloom,
  Satin Dune and Lilac Tide, with the colours sampled from zahragr8r's textured gradients X post, Dec 2026).
- Textures: 25 textures, redrawn as our own SVG or CSS masks (hatching, flow lines, film grain, digits, rings, engraving, triangles,
  LED dots, hex dots, fluted glass, waves, contours, ascii, braille, mezzotint, diamonds, Bayer dither, pixel dither, scanlines,
  halftone, and from zahragr8r's post Voronoi mosaic, bokeh, pixel sort, satin folds and stepped bands). Any texture goes with any colour theme, Default included; None is the default. Chosen in the same dialog and kept as
  `aihub-texture` (a texture id or `none`) and `aihub-texture-strength` (subtle, the default, or bold). The texture is drawn on
  `.hub-texture`, a fixed layer that is static markup first in `<body>` (z-index -1, aria-hidden), in the theme's colours: Subtle fades in
  from the top right, Bold washes the page. Panels and cards keep their surfaces. Hidden for prefers-contrast: more, forced colours and
  print. Strength is capped per theme and scheme so body text keeps 7:1 and muted text 4.5:1 with the texture's most visible colour
  fully under them (Bold is the cap, Subtle 70% of it).
- No flash on reload: static/palettes.css is linked in the page head and static/js/theme-boot.js, a small blocking script after the
  stylesheets, sets `data-theme`, `data-scheme`, `data-palette`, `data-texture` and `data-texture-strength` on `<html>` from
  localStorage before the first paint. static/app.js only adds the Colours button and dialog and updates those attributes (it adds the
  stylesheet and layer itself only on a page that lacks them). palettes.css is generated and contrast-checked by
  `python portal_tests/palette_contrast.py static/palettes.css` (exits 1 if any pair is below target).
- Sign-in pages: the passkey sign-in, connector consent and setup pages (hubweb/oauth_page.py, hubweb/setup_page.py) use the portal's
  colour tokens and load palettes.css and theme-boot.js from /oauth/assets, with the texture layer, so they follow the chosen Theme,
  Colours and texture in that browser. static/login-setup.html does the same, and its inline style moved to the new static/login-setup.css
  (the CSP blocks style attributes).
- Settings menu: the sidebar's bottom holds Jump to and one Settings button. Settings opens a small panel above it with Theme,
  Colours, Look and Motion (markup `.settings`, `#settings-toggle`, `#settings-menu` in static/index.html and static/classic.html; the
  behaviour is the Settings block in static/app.js; the styles are generated into static/palettes.css). Theme and Look are in the menu
  markup; Colours (static/app.js) and Motion (static/ui/core.js) still put themselves after `#theme-toggle`, so they land in it. Escape,
  a click outside or opening Colours closes it. Narrow screens still hide the whole row, as before.
- Colours dialog: the colour and texture swatches no longer shrink to a thin line when the list is taller than the dialog
  (`flex:none` on the swatches and max-content grid rows; the grid scrolls instead).

Not yet checked in a real browser from the cloud session (no browser there); the deploy's layout check covers the Animated page only.

---

# Portal fixes: vector animations, live search, short lists, Connect devices, wide screens - 2026-11-30 (Claude Duet cloud)

State: SAVED as revision 124, in one piece (the files were first copied to the project "Hub portal fix staging" and this revision refers to them by hash; that project runs nothing and can be deleted). This note is in docs/pending/ because the cloud session could not send AI_CONTEXT.md as well: merge it at the top of AI_CONTEXT.md (above the "Portal look" section, with a --- line) and delete this file. NOT checked in a real browser before saving: the cloud machine had no usable browser, so the eg-server deploy gate's layout check (now at 2560, 1400 and 390 px) is the first real-browser run. Asked for by Erek (8 issues): replace the videos with vector animations; search clears when emptied and fills live; Newest skills was empty; animated areas clipped at the edges; scale for wide screens; long lists show the first rows with a way to expand; organize Connect devices; replace the "What X does" explainers with useful live information.
- Animated look rebuilt as plain scripts (static/ui/, map in static/ui/README.md): no libraries, no videos, no canvas, no build step, every drawing SVG or CSS, every figure from a read the portal already makes. look.js loads core.js, the pieces and start.js (async=false); each piece starts in its own try/catch. Pieces: glance (Projects "Right now": saves today/this week, computers online, what waits, latest save), spark-cards, save-facts (Overview: the revision a save becomes, last save, warning when an older revision is open), file-map, change-bars (Compare), prune-preview (Storage: what "Keep the newest N" keeps), handoff-target (Handoff: the computer picked, online or last seen, agents, mode, what already waits), computer-strip (Connect devices), newest-skills (reads the catalog the Skills page reads: this was the empty panel), memory-scopes (press a part to filter), checks and storage-chart (Status), bursts. The Motion switch (and reduced motion) stops movement only. Panels use min-width:0, wrapping headings, and ellipsis or overflow:hidden inside their own boxes, so nothing runs past its card (the clipping).
- Deleted (recoverable from revision 123): static/ui/{adopt-styles,libs-layer,remotion-layer,lume-ring}.js, the four Manim videos under static/ui/manim/, and all of ui-src/ (Remotion, library and Manim sources). release/build_package.py still ships static/ui/** unchanged; its comment "(built from ui-src/)" is now out of date.
- Live search (static/js/projects.js): results update while typing (short delay, stale replies dropped by a sequence number); emptying the box clears them (clearSearch()).
- Short lists (static/js/helpers.js fold(): first rows plus a "Show all N" button, .fold-toggle in style.css): status handoffs, usage limits, audit entries, device tasks (bad ones pinned), project handoffs, history (selected revision pinned), connected apps.
- Connect devices (index.html connections-view, static/js/connections.js): "Your computers" first, each row with Settings and Revoke, its other controls on a line under it only when Settings is open; "Add a computer" as numbered steps (approve a code, or the manual way and the bundle in two <details>); "Apps" last. Same element ids, so /classic still works.
- Memories: a summary at the top (static/js/memories.js renderMemorySummary, #memory-summary-panel; absent on /classic and skipped there).
- Wide screens (style.css): from 1800 px main is no longer capped and search results and cards use more columns; from 2300 px and 3200 px type, sidebar and gutters step up.
- portal_tests/layout_check.py: WIDTHS = (2560, 1400, 390), so the gate now also checks a wide screen (60 views instead of 40).
Validation in the cloud: node --check on every portal script; eslint over all portal scripts as one scope (clean apart from browser globals); a jsdom run of the Animated page with fake reads for every portal op (live search, clear, Settings rows, Newest skills 6 cards, memory scope filter, Status checks and chart, every fold and its expand, save facts, prune preview, handoff target, file map; 0 video or canvas elements; no errors) and the same on Classic-style markup. NOT verified: pixel layout, clipping and wide screens in a real browser (the gate's screenshots are in /home/eg/server/ai-hub-layout/rN), light theme by eye, Classic in a real browser.
Deploy of 124 (eg-server, 08:33-08:37 UTC): tests passed, the portal layout check failed, so 124 never went live (hub memory deploy-r124-result); the problem lines were lost because the deploy's task result keeps only the last 8000 characters. An isolated rerun of the same check on 124 by Codex on eg-server passed, 60 views and no problems (hub memory layout-r124-problems), so the cause is unknown (a flake under load, or a different environment). Revision 125 changes only portal_tests/layout_check.py: it now writes problems.txt next to the screenshots (pass, fail, or the traceback when it crashes) and prints the first 40 problems to stderr, so the next failure can be read from /home/eg/server/ai-hub-layout/rN/problems.txt. Saving 125 also retries the deploy.
Next: open the portal in a browser at a wide and a narrow width in both themes, Animated and Classic; if the gate refuses a revision, read rN/problems.txt and the screenshots, fix and save again.

---

# OAuth redirect investigation — 2026-12-02 (eg-server)

State: COMPLETE — read-only production investigation; findings saved in project memory `aihub-oauth-redirects-findings`.
- Container `ai-hub-hub-1`, Compose `/home/eg/server/ai-hub/compose.yaml`, service `hub`; startup user unit `/home/eg/.config/systemd/user/aihub-compose.service`.
- `PUBLIC_ORIGIN=https://phpwizard.cc`; `AI_OAUTH_REDIRECTS` not set; `PUBLIC_PREFIX` not set (code defaults to `/ai`). Redacted environment inventory is in the memory.
- Validation: both running OAuth files byte-identical to this clean revision 140 checkout; deployed marker revision 140. `take_registration` precedes `register_client`.
- Read-only SQLite query confirms Codex registered an HTTP 127.0.0.1 loopback callback and passed that rule. Gemini's supplied HTTPS Google callback matches neither the built-in Claude callbacks nor loopback, and no extra allowlist is configured.
- No app/configuration changes, restarts, or registration window opened. Only this context and the requested memory were updated.
Open items: none for investigation. Next action: report findings; enabling Gemini requires a separate configuration change.

---

# Agents now: stays small, and OAuth connectors (Claude Duet) can report - 2026-11-30 (funnypc, Claude Code; client aihub-1.14.2)

State: LIVE (rev 137 deployed; funnypc on aihub-1.14.2). Checked live on the portal: the cloud plugin's mcp_tool hooks report working and stopped through /ai/mcp, and a stopped row leaves at one minute without a reload.
Asked for by Erek: "i can see this widget getting massive with large numbers of sessions, have stopped ones disappear after 1 min, as they can always reappear after it is restarted, also the /ai/mcp oauth hook for duet will likely need an update for this to be supported on oauth using plugins".
- Portal (static/js/agents-now.js, both panels): a stopped session leaves 60 s after it stopped (a timer fades it out and redraws from the same answer, no extra request), a stale one after 2 h; the front page shows at most 6 rows, then "+N more" (opens Connect devices), and is one summary line when nothing is active. The hub still keeps the rows (20 per key, 7 days); only the view hides them.
- /ai/mcp: new MCP tool agent_status(state, task, session, folder, project_id, agent='claude') for any client or connector key (OAuth keys may only use /mcp, so this is their only way to report). Flat string arguments so Claude Code `mcp_tool` hooks can pass ${prompt}, ${session_id}, ${cwd}; answers nothing on success (an mcp_tool hook's answer is treated like hook stdout and UserPromptSubmit would add it to the conversation). Not in the hub's MCP INSTRUCTIONS on purpose (every agent reads them). Connector rows have no computer: the portal groups them under the app's name.
- Client aihub-1.14.2: hook payloads may carry `agent` (validated) so the Agent Kit plugin can label Codex turns; session_id was already read.
- Agent Kit (project ai-hub-agent-kit, plugin/): prompt and Stop now forward session_id and agent; new Notification and PostToolUse hooks (Claude Code only) run the client's claude-notify / claude-tool in-process, only with a client that has report_status (an older client's hook() would push on an unknown mode). Needed because the plugin installer removes every `aihub.py hook claude*` settings entry, which includes the ones `aihub.py install claude` adds. New `python plugin/install.py cloud [server] [out]`: a status-only plugin (aihub-status) whose hooks are mcp_tool calls to agent_status, for sessions without aihub.py (Duet over OAuth).
Validation: test_hub 239 OK (1 skipped), incl. a live /mcp test where an oc_ connector key reports; plugin tests 13 OK; layout check 60 views passed (its rounds reseed, so it cannot show the 60 s expiry).
LIVE CHECK (same day, Browser 1): `install.py cloud ai-workspace` rendered the status plugin; `claude -p ... --plugin-dir <it>` in a scratch folder that is NOT a hub project (so aihub.py reported nothing) showed on the front page as Claude · duet-sim-folder · Working with its prompt, then Stopped; a stopped row left the panel on its own once it was 60 s old (no reload). Browser and hub clocks agree (checked), so expiry uses the browser clock as the rest of the portal does.
Not verified: the hub connector's server name inside a Duet session (check /mcp there, then `install.py cloud "<name>"`) and whether Duet loads plugin marketplaces.

---

# Live agent activity on the hub ("Agents now") - 2026-11-30 (funnypc, Claude Code; hub 1.19.0, client aihub-1.14)

State: LIVE (revs 133-135 deployed; hub 1.19.0, client aihub-1.14.1). All three states checked live on the real portal from funnypc.
Asked for by Erek: "the hub should have info on what each client and agent is currently working on and if they are stopped, asking, or working"; then "follow the visual style of the hub, use the ui and animation skills in the hub, and put it on the front page as well".
- Hub: hubstore/agent_status.py (new table agent_status, one row per (key, agent, session), REFERENCES tokens ON DELETE CASCADE, newest 20 per key, rows older than 7 days dropped; `updated` is the hub's clock). Device op agent_status_report(agent, state working|asking|stopped, session, project_id, folder, task): task is whitespace-collapsed and cut to 200 chars, an empty task keeps the last one (so Stop keeps the prompt), folder is reduced to its name. In READ_OPS (read-only keys report too); restricted keys are refused for projects they are not granted (authorize). Admin op agent_status_list (UNAUDITED; never in OPS: it holds prompt text) joins computer id/name, client label and project name; stale=true for working/asking rows with no news for 30 min. store.py MODULES gets agent_status after computers. server VERSION 1.19.0.
- Client aihub-1.14 (client/aihub.py): report_status() = one try, 3 s timeout, never prints (Claude injects UserPromptSubmit stdout), errors suppressed, only in enrolled folders (root_at), last state per session cached in .aihub/agent-status.json. Hooks: claude-prompt -> working + prompt; claude (Stop) -> stopped BEFORE the push; new claude-notify (Notification: permission_prompt/elicitation_dialog -> asking; idle_prompt ignored, it fires ~60 s after every finished turn); new claude-tool (PostToolUse: back to working only if this session last reported asking, so no call per tool otherwise); codex notify -> stopped with the input message (Codex has no start event, so it never shows working); opencode-status (plugin). `aihub.py install claude` now also adds Notification and PostToolUse hooks (30 s timeout); it only appends, so rerun it after updating.
- OpenCode plugin (client/opencode-plugin.js): makeOnStatus fires `hook opencode-status` without awaiting, outside the push queue, on state changes only: v2 session.execution.started -> working (with the last user message), permission.asked -> asking, permission.replied -> working, execution succeeded/failed/interrupted -> stopped; v1 session.status busy/idle, permission.updated, session.idle. Rerun `aihub.py install opencode` to get it.
- Unattended handoff runs (modelswitch.run_headless) report working/stopped per agent under session handoff-<id>.
- Portal: static/js/agents-now.js (loaded by index.html AND classic.html, after connections.js; build_package picks up static/js/*.js). Compact panel on the Projects front page under the "Right now" tiles (busy agents plus those stopped in the last hour, up to 6; hidden until any agent has reported; "All agents" opens Connect devices) and the full list on Connect devices under Your computers. Grouped by computer; per row: state dot, agent, client, project (opens it) or folder, task (clamped), state pill, time ago; order: needs you, working, stopped, stale. Refreshes every 20 s while either view shows and the tab is visible. Styles in static/style.css (.now-*), hub tokens only. Motion per the hub skills animate/choreograph: one entrance per panel, rows updated in place (keyed) so a state change only recolours the dot plus one soft background flash, a new row fades in once, the working dot has a slow linear ripple (transform/opacity only), nothing moves under reduced motion.
- portal_tests/layout_check.py seeds three agent rows per sample client (long unbroken task) so the deploy gate lays out both panels.
Privacy: only folders enrolled as hub projects report; the first 200 characters of each prompt reach the hub and are shown only in the signed-in portal. No MCP tool exposes the list (left out on purpose).
Validation: test_hub.py on a read-only copy with no network (loopback only) 236 OK, 1 skipped (layout), incl. 6 new tests in hub_tests/agent_status_cases.py (store, rpc permissions, audit, prune, stale, cascade, restricted keys; client hook sequence claude prompt/notify/tool/stop, codex, opencode, silence on failure). Layout check with Playwright + system Chromium locally: 60 views passed (screenshots checked by eye: dark/light 1400, 390 phone). Rev 133 deployed and passed the gate (hub serves aihub-1.14); funnypc updated to aihub-1.14, `install claude` added Notification + PostToolUse hooks (no duplicates), `install opencode` refreshed the plugin.
- FIXED (rev 134): the intermittent portal layout-gate failure (r124, and 2 of 7 local runs here) was hub_status answering 500: it checked hub.sqlite3-wal exists and then stat()ed it, and SQLite deletes the -wal file when the last connection closes (traceback caught: FileNotFoundError in hubstore/status.py). New hubstore/formats.file_size() returns 0 for a vanished file; used by hub_status and the same pattern in backups.backup_now. Regression test HubStatusRaceTests. test_hub 237 OK (1 skipped).
- LIVE CHECK 2026-11-30 (Browser 1, phpwizard.cc portal): the front page showed Agents now -> FUNNYPC -> Claude (client Claude Omarchy) -> AI Workspace Hub -> Working, from this very Claude Code session (the hooks were picked up without a restart). Seen there: Claude Code passes its own notices (<task-notification>...) through UserPromptSubmit, which showed as the task. Client aihub-1.14.1: a prompt that starts with a tag like that still reports working but keeps the last real task. Layout check with the WAL fix: 6 of 6 passed.
- LIVE CHECK, all states (same day): a fresh interactive Claude (tmux, manual mode) in this folder, prompt needing Bash approval -> the front page showed it as Needs you (sorted first, its prompt as the task, summary "1 working · 1 waiting for you"); after Erek approved, the row turned Stopped and kept the task. Its Stop hook pushed nothing (folder clean). Also looked at by eye: Connect devices (full panel under Your computers) and the Classic look (/classic: compact panel directly under search). Not run: the hub code-audit skill (reviewed by hand). Not yet seen live: Codex (stopped only) and OpenCode status reports.
Next: other computers (eg-server, SCHEWL, CRINGEUS): press Update all computers in the portal, then run `aihub.py install claude` (and `install opencode` where OpenCode is used) on each from the INSTALLED client copy, so the new hooks/plugin are added. Optional: check an OpenCode session shows working/asking/stopped; merge the docs/pending notes; add a short Agents now paragraph to docs/design.md and the release README.

---

# Usage-limit switch back returns to the same conversation - 2026-11-30 (funnypc, Claude Code)

State: COMPLETE in code and tests; NOT yet tried in a live limit-and-reset cycle. Asked for by Erek: "if an agent hits usage limit it passes it back to the same session once usage is back".
- Found on funnypc's switch-state.json: the low-usage path recorded `origin.session: ""` (the instruction ran `modelswitch.py now`, which had no --session), so `back` opened a NEW conversation; one weekly-limit switch recorded no way back at all (origin was only planned with --new-window or --back-in); work sent on to the overflow computer never had a way back.
- client/modelswitch.py: `now --session ID --transcript PATH`; low_instruction() adds them from the armed flag (id must match [\w.-]+, transcript must have no quote). plan_back() records the origin for every out-of-usage switch (rate_limit, "% left", switch_on kinds, or --new-window/--back-in), including the overflow path (origin gets sent_to, back-wait is started). back_session(): the recorded id when the agent has `resume` and the transcript still exists, else LAST_SESSION (`continue_` flags: claude --continue, codex resume --last, opencode --continue), else ''. AGENTS: codex resume=['resume','{session}'], opencode resume=['--session','{session}']. cmd_back syncs from the hub (instead of pushing) when the work went to another computer, and asks to check that computer finished (`modelswitch.py sent`). build_argv handles LAST_SESSION. origin.cwd = the folder the conversation ran in; back reopens the agent THERE (Claude keeps conversations per folder, so --resume from the project root could miss a session started in a subfolder). `back --new-window [--yes]` lets a stand-in agent hand the task back (the switch back runs in its own terminal window). launch() drops the session when the next agent is not the one that ran out (with codex now resumable, Claude's id would otherwise reach `codex resume` and fail).
- Not covered: desktop-app launches (deep links open a new conversation; the Claude app already continues by itself and back-wait notices that); agents without resume flags. Ordinary handoff pickups (send/pickup between computers, unattended runs) still open a NEW conversation each time; Erek chose 'same computer' resume for those too, offered as the follow-up.
Validation: client/test_modelswitch.py 41 OK (8 new SameConversation tests), client/tests 103 OK, test_hub.py on a scratch copy 230 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1). Codex arg order checked on codex-cli 0.172.0 (`codex -m M resume ID`, `codex exec --approve-for-me resume ...` parse). Claude 2.1.333 has --resume/--continue; opencode 2.4.3 has --session/--continue.
Live test 2026-11-30 on funnypc: Claude Code session 631ccd15 (cwd /home/eg, not a hub project, so nothing pushed) switched to OpenCode with `now --session`, OpenCode asked to hand back with `back --new-window --yes` -> PASSED: OpenCode opened in a foot window with the continuation prompt, ran `back --new-window --yes`, and a new window started `claude --resume 631ccd15-53a8-4a9e-b8d4-abad103345f5 "You (Claude Code) stopped on a usage limit..."`; that window had the whole earlier conversation (same chat, not a new one). origin was consumed, back-wait exited, OpenCode changed nothing. Limit: a CLI cannot hand input to a Claude window that is still open, so the conversation continues in a NEW WINDOW; close the old one.
Next: computers get it with `aihub.py update` (modelswitch.py changed; CLIENT string unchanged at aihub-1.13). Watch the next real low-usage switch: switch-state.json origin.session should be the Claude session id, and `back` should reopen it.

---

# Portal look: Animated or Classic - 2026-11-29 (SCHEWL, Claude Code)

State: LIVE (rev 122 deployed about 9 minutes after saving) and checked in a real browser on phpwizard.cc: Animated loads ui.css + the three layers and shows Hub Pulse on first load; Look -> Classic reloads into the plain portal with no static/ui requests and no Motion switch; /ai/classic renders all 16 projects; switched back to Animated (the hub's setting is Animated). The one "Applying inline style" CSP error also appears on /ai/classic, which loads no static/ui code, so it does not come from the animation layers (likely Cloudflare's injected scripts). The setup step was checked in a browser on a local throwaway hub (phpwizard.cc never shows first-run setup). Asked for by Erek: "save a separate pre-animation version as an alternative, and let the user choose between the two in the setup".
- Setting: hubweb/portal_look.py, one hub-wide value 'animated' (default) or 'classic', stored in login_secrets kind 'portal_look' (no new table; recover.py does not reset it). Admin ops portal_look (unaudited read) and portal_look_set, wired in hubweb/operations.py.
- Why "/" does not switch pages: the eg-server deploy staging runs on a clone of the live database and compares GET / with static/index.html byte for byte ("Web UI mismatch"), so "/" always serves static/index.html. index.html is the rev 119 page plus a Look button (hidden until look.js shows it) and static/js/look.js after app.js; look.js asks portal_look and adds static/ui/ui.css + adopt-styles.js, remotion-layer.js, libs-layer.js (in order, async=false) only for 'animated'. The Look button switches the hub-wide setting and reloads.
- Saved pre-animation version: static/classic.html = byte-identical copy of the rev 119 static/index.html, served at /classic (same sign-in as "/"). It is a frozen snapshot: it loads the current static/js files, so if a later change needs new elements in index.html, update classic.html too or retire it.
- Setup: first_run step 'look' (needs the setup code like every step); setup_page.py shows "Animations and graphs" / "Classic" after the code and before the sign-in choice. phpwizard.cc has no setup-code file, so first-run setup never appears there: on the live hub the choice is the Look button in the sidebar.
- Package: release/build_package.py now ships static/classic.html and static/ui/** (rev 120 had left static/ui out), strips the hostname from both pages, and scans the .mp4/.webm videos as bytes instead of crashing on them. style.css: #look-toggle styled like #theme-toggle.
Validation: test_hub.py on a read-only copy 230 OK (3 skipped), incl. 3 new PortalLook tests (hub_tests/look_cases.py); node --check look.js OK; package build OK and lists the new files. Local hub in the browser pane: setup code -> look step -> Classic -> sign-in choice, portal_look then returned classic; / matched index.html and /classic matched classic.html byte for byte.
Next: nothing required. Optional: check light theme and phone width in both looks.

---

# Portal animations and graphs - 2026-11-29 (installed on SCHEWL from hub-ui-update.zip built in Claude Duet)

State: LIVE. Saved as rev 120; the eg-server deploy served it about 6 minutes later (static/ui/ui.css went from 404 to 200). Checked in a real browser (desktop app browser pane, signed in): Projects shows the Hub Pulse panel (computers around the hub, stat tiles), Status shows Hub Health graphs, the sidebar has a Motion toggle; adopt-styles.js, remotion-layer.js, libs-layer.js and the Manim webm all load with 200.
Console after load: one CSP "Applying inline style" violation on first load only (none while switching views; source not pinned down, possibly Cloudflare Rocket Loader/Zaraz, which the site injects). Note: the live CSP includes a style nonce, unlike the template memory says.
- Added: static/ui/ (adopt-styles.js, remotion-layer.js, libs-layer.js, lume-ring.js, ui.css, manim/prune-{dark,light}.{mp4,webm}) and ui-src/ (TypeScript/Remotion/Manim sources; build notes in ui-src/README.md). static/index.html changed only by one stylesheet link (static/ui/ui.css) and three deferred scripts at the end (adopt-styles.js first, so library <style> elements become adopted sheets under the portal CSP style-src 'self').
- Zip checked before install: 47 files, only static/index.html, static/ui/, ui-src/.
Validation: test_hub.py against a read-only copy (no .aihub, secrets or SQLite), pinned requirements in a scratch venv: 227 OK (3 skipped). Layout gate (Playwright) runs only on the eg-server deploy gate.
Risk to watch: the bundles contain library code paths using eval/new Function/blob: (blocked by script-src 'self' / img-src 'self' data:). If a layer fails in the browser, check the console for CSP errors; the classic portal scripts load first and do not depend on static/ui/.
Next: optionally trace the one inline-style CSP violation (securitypolicyviolation listener before load); check light theme and phone width. To back out, revert static/index.html to the rev 119 copy.

---

# Device sign-in for new computers - 2026-11-25 (hub 1.18.0, client aihub-1.13; Claude Duet cloud)

State: IMPLEMENTED and tested in the cloud copy; NOT TRIED on a real computer or in a real browser yet. Asked for by the owner ("I like the device sign in"); closes the open item "a device-code approval flow so aihub.py can request a key".
- Flow: `python aihub.py setup --url https://HUB/ai` without `--key-file` asks the hub for a code (RFC 8628 shape, JSON bodies). It prints an 8-letter code (XXXX-XXXX), the portal address and the computer's name and `pc-` id, then waits up to 15 minutes (SIGNIN_WAIT). The owner opens the portal, Connect devices, Approve a new computer, types the code, checks the computer (name, `pc-` id, platform, client, address, keys already on it), picks the key name and permission (write = sync, the default; read-only; publish) and approves or denies. The computer's next poll gets its key, already bound to its signature; setup saves it and enrolls.
- Hub: hubweb/device_signin.py (logic; new table device_requests only, so a rollback to 1.17 is safe) and hubweb/device_signin_web.py (public POST /oauth/device/code and /oauth/device/token, JSON only, another site's Origin refused). Admin ops device_code_lookup, device_code_approve (in portal_login.STEPUP: a signed-in browser needs a fresh sign-in), device_code_deny, device_codes_waiting (never lists codes, so a code can only be read off the computer itself). Wired in hubweb/operations.py and server.py (VERSION 1.18.0, routes). Portal: static/js/signin.js, panel in static/index.html, refreshed from static/js/connections.js. With portal sign-in off, approval works with the web token like every other admin op.
- Security: codes last 10 minutes and work once; only SHA-256 hashes of both codes are stored and neither is logged (the audit entry names the key or computer). The key is created only at pickup, returned once, bound to the asking fingerprint; a poll with another fingerprint ends the request. Limits: 5 requests per address (X-Real-IP) per 10 minutes, 20 alive across the hub; polls every 5 s, slow_down adds 5 up to 60; an approved request has at least 2 minutes to be collected.
- Client aihub-1.13: `setup` with no key uses device sign-in; `--paste` types a key from the portal; against an older hub (401/404/405) it says so and asks for a pasted key. Installed clients keep working (they already have keys). Still one flat file (SPLIT RULE).
Validation: test_hub 227 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1, no Playwright here), incl. 8 DeviceSignIn and 3 DeviceSignInClient tests; client/tests 103 OK. The layout check runs on the deploy gate only. NOT verified: setup on a real computer against the live hub, the portal panel and its step-up prompt in a real browser.
Saved: revisions 103-111 (103 modules, 104 wiring + hub tests, 105 portal panel, 106-107 client/aihub.py through a hash-checked draft, 108-111 client tests + test_hub.py; a bad copy of test_hub.py at 108 was put back at 109 and saved again through a checked draft), then this note and the docs (client/SETUP.md, release/template/README.md, docs/design.md).
Modular-code: new files 21-111 lines, functions at most 22 lines; code-audit script not run (reviewed by hand against its rules). client/aihub.py is 1158 lines (the known monolith).
Noticed, not changed: an exported package lacks deploy/setup, so hub_tests/setup_cases.py gives 5 errors there; `setup --key-file` (paste flow) does not keep device_seed (fallback signature seed on computers without a machine id); approve/deny results carry no `id`, so the audit target falls back to the name.
Next: `python aihub.py update` on a computer to get aihub-1.13, then on a new computer (or a fresh config) run `setup` without a key, approve the code in the portal and check that the key shows under Connect devices bound to that computer.

---

# First-run setup: your own sign-in is the first step, no default login - 2026-11-25 (hub 1.17.0; Claude Duet cloud)

State: COMPLETE in code and tests; NOT RUN IN DOCKER (no Docker daemon on the cloud machine). Asked for by the user ("setup process with account creation (passkey or password with TOTP) - no default web auth ... also have option for fully local on device ver").
- New: hubweb/first_run.py (logic), hubweb/setup_web.py (routes /oauth/setup, /oauth/setup/app.js, POST /oauth/setup/{check,password,totp,passkey_options,passkey_add}), hubweb/setup_page.py (page + script, strict CSP). Open only while AI_SETUP_CODE_FILE exists (16+ characters) AND no sign-in method works. Every step needs the setup code; wrong codes count toward the password lockout (5 per address, 30 overall, 10 min). When a method works, portal sign-in is turned on and the browser is sent to /oauth/portal?next=/ai/.
- server.py: anonymous GET / goes to setup while it is open, else to the sign-in page when sign-in is on OR the hub is a first-run hub (first_run.entry); hub_status warns while setup is open; lifespan logs the setup URL (never the code) and turns sign-in on for a first-run hub that has a method but had it off (installs upgraded from the 1.16 Basic stage). portal_login: login_portal_set(on=false) is refused on first-run hubs, status() reports fixed=true there. oauth_page: the sign-in page links to setup while it is open. recover.py messages mention setup on first-run hubs; --reset-factors reopens setup.
- Production (SWAG) is unchanged: it has no setup-code file (default path /run/secrets/setup_code does not exist), so every branch above behaves as before.
- Standalone (compose.standalone.yaml): no Basic login and no injected web token any more. init.sh creates /secrets/setup-code once (20 characters, 31-letter alphabet), "init show" prints it with the URL, "init new-code" replaces it. AI_HUB_PORTAL_SIGNIN / AI_HUB_LOGIN_USER are gone (old snippet files and login-password stay in the volume, unused). Caddyfile no longer imports them.
- Local package (release/template): nginx has no auth_basic and no injected token, sets X-Real-IP, adds the two host-root OAuth discovery paths; init.py writes the setup code (--show-login prints it, --new-code replaces it); compose passes AI_SETUP_CODE_FILE; smoke.py uses the web token through the gateway and refuses an instance that already has a sign-in; README updated (1.17.0, setup steps, recovery).
- release/build_package.py builds again: added origin rewrites for hubweb/oauth_store.py and hubweb/login_creds.py, exports portal_tests/ (portal_cases needs syntax_test.js), and in the exported copy only rewrites hub_tests/oauth_cases.py's Host to localhost:8790 and the fake Agent Kit id in client/tests/test_handoff_receiver.py (both named this installation). Design notes for this change live here and in first_run.py's docstring; docs/design.md was not edited.
Validation: test_hub 204 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1, no Playwright here) incl. 7 new FirstRunSetup tests; client suites run inside it. Rechecked on top of hub revision 87 (the GitHub self-update files): package export builds; the exported package's own test_hub (204), test_builtin_seed and updater tests (35) pass. The exported server under uvicorn, with lifespan: anonymous / -> setup (401), wrong code 403, right code 200, password + TOTP -> done, setup then closed (403), / -> sign-in, proxied web token refused. init.sh run locally with sh (files, owner 1000, 0400, show, new-code). NOT verified: caddy validate / nginx -t, a real docker compose up of either stack, a real browser passkey on http://localhost (the session cookie is __Secure- and Secure).
Saved: hub revisions 88-94, in seven parts that each passed the deploy gate's tests (88 setup modules, 89 server.py wiring, 90-92 sign-in pieces, sign-in page, settings page and tests, 93 standalone, 94 release package). Saved after the GitHub self-update work finished (revision 87) and the user said yes. This note was added afterwards from one of the user's computers, because the cloud session could not send a file this size.
Modular-code: new files 19-53 lines; code-audit skill not run (its script was not downloaded or run); reviewed by hand.
Next: on a Docker machine, bring up release/template (or the exported ZIP) and the standalone stack with the local-test settings, create a passkey through setup in a real browser, and run deploy/smoke.py on a fresh instance. The GitHub self-update work (release/template/updater/, update.*, UPDATING.md) belongs to another task; an install updated from 1.16 by update.py will ask for the setup code unless it already has a passkey or password sign-in (show it with deploy/init.py --show-login).

Re-verified 2026-11-25 from revision 95 (Claude Code on CRINGEUS/Windows, fresh venv from requirements.txt): `unittest discover -s . -p test_hub.py` with AIHUB_SKIP_LAYOUT=1 = 204 run, OK, 3 skipped (layout, the Linux client-suite runner, the Windows symlink test; the note's "1 skipped" counts Linux only). Spot checks that match the note: VERSION 1.17.0; first_run.py 53, setup_web.py 19, setup_page.py 40 lines; setup is open only when the setup-code file holds 16+ characters AND no sign-in method exists; the code is compared with hmac.compare_digest and wrong codes feed the lockout; the default path /run/secrets/setup_code does not exist under SWAG, so production is unchanged. NOT re-run here: the Docker stacks, caddy/nginx validation, a real browser passkey, the exported package build. `docs/pending/ai-context-first-run.md` was merged into this file and deleted, as its next_steps asked. docs/design.md has no first-run paragraph yet (the design is in first_run.py's docstring and this section): add one when convenient.

Revision 96 (another task, pulled and merged without conflict): GitHub updater builder hookup (update.sh/update.py executable, package Actions run the updater tests, README points to `python update.py check/apply/rollback` and UPDATING.md). Not reviewed here.

---

# Setup script with three choices - 2026-11-25 (hub 1.17.0 unchanged; Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED; option 1 run for real, options 2 and 3 only as dry runs and unit tests (no Docker on this computer). `python setup.py [--dry-run] [host|local|domain]` asks "1) this computer only, no Docker, 2) Docker on this computer only, 3) Docker with your own domain" (text in deploy/setup/choices.json) and runs that option; nothing starts without a yes, and with no tty and no choice it prints the options and exits 2.
- Modules (deploy/setup/): `menu.py` (question), `shell.py` (run/dry-run, yes/no, Docker check), `option_host.py` (creates .venv, installs requirements.txt, `host.py init`, offers `run`; `service` is only suggested), `option_local.py` (asks for a folder, builds the package with release/build_package.py, offers `docker compose up -d --build --wait` and `init --show-login`), `option_domain.py` (validates the domain, writes .env from deploy/standalone/env.example, offers the compose up and `init show`). deploy/host/host.py gained the verb `init` (secrets without starting). `.venv` added to .aihubignore, .dockerignore, .gitignore. README has a "Set up your own hub" section.
- Validation: dry runs of all three; real `setup.py host` (venv + pip + init OK, setup code unchanged); 5 new tests (hub_tests/setup_cases.py): test_hub 216 OK (3 skipped); code-audit on deploy/setup and deploy/host: 0 errors, 0 warnings. release/build_package.py builds on Windows (checked while building the local package; output has the zip and folder). NOT verified: options 2 and 3 with real Docker, the local package start, certificate issuance. setup.py itself is not exported into the GitHub package (the package is already option 2).
- Running now (this session, the owner asked): host-only hub on http://localhost:8790/ai/, data in C:\Users\erekg\.ai-hub; the owner has not yet created the sign-in (setup code in C:\Users\erekg\.ai-hub\secrets\setup-code). The stray folder C:\c still needs deleting by hand.

---

# Host-only version (no Docker) - 2026-11-25 (hub 1.17.0 unchanged; Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED and run for real on Windows; third run mode next to SWAG production and the two Docker packages (owner chose "No Docker"). deploy/host/: `host.py [--config PATH] run|show|new-code|service` (orchestrator), `config.py` + `config.default.json` (optional config.json overrides: host 127.0.0.1, port 8790, origin, data_dir/secrets_dir under ~/.ai-hub, backups, webhook), `secrets_files.py` (web token + 20-character setup code, same alphabet as the Docker init), `serve.py` (sets AI_DATA, WEB_TOKEN_FILE, AI_SETUP_CODE_FILE, PUBLIC_ORIGIN, PUBLIC_PREFIX=/ai; runs uvicorn), `gateway_app.py` (the nginx/Caddy path mapping in-process: / and /ai -> /ai/, /ai/X -> /X, /ai/mcp, /ai/remote/ -> /api/, the two OAuth discovery paths, 404 elsewhere, X-Real-IP from the socket), `service.py` (writes a systemd user unit or a .cmd launcher and prints the enable command; enables nothing), README.md. release/build_package.py now exports deploy/host (not config.json); .aihubignore skips deploy/host/config.json.
Validation (Windows, venv): ran `host.py run` with scratch dirs on port 18791: /healthz 200, / and /ai redirect to /ai/, /ai/ 401 (setup redirect page), /ai/oauth/setup 200, discovery JSON 200, /nope 404, anonymous RPC and MCP 401, wrong setup code 403, right code 200. 6 new tests (hub_tests/host_cases.py): test_hub 211 OK (3 skipped). code-audit on deploy/host: 0 errors, 0 warnings. NOT verified: a full passkey/password sign-in in a real browser over http://localhost (Secure cookie on localhost), `service` enabled on a real systemd/Windows Task Scheduler, Linux/macOS, running behind an HTTPS proxy, the exported package build.
Owner cleanup: my first test run used an MSYS-style path and created a stray folder `C:\c\Users\erekg\AppData\Local\Temp\claude\...` (test data only); the session's safety check refused to delete it. Delete `C:\c` by hand.

---

# Client updates: package files, saved versions, rollback - 2026-11-25 (client aihub-1.12; hub 1.17.0 code, Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED and tested locally, first step of backlog items 3 and 2 (prerequisite for splitting the client). Not pushed to any computer yet.
- hubweb/clients.py `client_files` also lists `client/aihubclient/**/*.py` (none exist yet). client/aihub.py `update()` installs those names too (`package_name_ok`: `aihubclient/<plain path>.py` only), verifies and compiles everything first, keeps `.bak`, and saves replaced files in `.client-versions/<old version>/` (newest 3, `KEEP_VERSIONS`). New `update --versions` and `update --rollback [VERSION]` (compile-checked, undoable). CLIENT aihub-1.12. Docs: docs/design.md "Client versions and package files", client/SETUP.md.
- Tests: 5 new client tests (package install + hashes, name validation, save and rollback, rollback errors, keep newest 3), 1 hub test (package files served, `have` honoured). Validation (Windows, venv): test_hub 205 OK (3 skipped), client/tests 103 OK, test_modelswitch 33 OK.
- SPLIT RULE: roll out aihub-1.12 to every computer first (it stays one flat file). Only then ship thin entry points plus `aihubclient/`; a pre-1.12 client would install entry points without their modules. Also add `client/aihubclient/` to release/build_package.py FILES at that point. Package files that disappear from the hub are not deleted locally yet.
- Code-audit run on client/ (2026-11-25, skill code-audit, modular-code rules): before 11 errors / 10 warnings, after 10 / 11. Fixed: `main()` split into `build_parser()` + `main()` (behaviour unchanged, all suites green). Remaining errors are the monolith itself: aihub.py 1116 lines / 87 functions, modelswitch.py 1599 lines / 67 functions, `switch()` 106 lines, 16 and 23 CLI options (the split must move option defaults into a JSON defaults file), test files over the limits (test_handoff_receiver.py 768 lines). Warnings: `sync()` nests 5 deep (extract the per-file merge), `build_parser()` over 50 lines, several modelswitch `cmd_*` over 50 lines, absolute Windows path hits in test_modelswitch_windows.py and in a docstring example in `split_command` (false positives). No `.audit.json` in client/ yet: add one with the split. The manual review checklist and the system check were not run. Do the split only after aihub-1.12 is on every computer.
- Next: (a) push, let it deploy, run `aihub.py update` on each computer, check `--versions`; (b) split client/aihub.py then modelswitch.py into aihubclient/ modules (house style: modular-code skill, code-audit at the end); (c) the code-cleanup-skills git module (below); (d) handoff controls once the owner says what is missing.

---

# Backlog from the owner's writeup - 2026-11-25 (planning only, nothing built)

1. Setup with account creation (passkey, or password + TOTP); no default web auth (insecure unless behind SWAG, where the user has a domain); also an option for a fully local, on-device version. DONE in 1.17.0 for standalone and the local package (section above). To confirm: "fully local" = release/template with its loopback gateway; ask whether a no-Docker single-process mode is also wanted.
2. File versioning for client and hub updates. OPEN. Today `client_files` serves two flat files with a SHA-256 and `aihub.py update` keeps one `.bak`; the hub's rollback is the deploy gate's image and backups. Wanted: explicit versions and history for what updates install, pin/rollback of a client, the same for hub releases (release/template/updater/ is related).
3. Simplify the client code. OPEN. `client/aihub.py` (~1070 lines) and `client/modelswitch.py` (~1600) are monolithic. First make `aihub.py update` able to deliver more than two flat files without breaking installed clients, then split the way hubstore/hubweb were split.
4. Modules on git for the other code functions: the Agent Kit and the owner's code-cleanup skills (modular-code and code-audit) added to a project (answered 2026-11-25). OPEN. Idea: shared modules in their own git repos, pulled into the hub, kit and client by version instead of copied.
5. Better inter-agent handoff controls. OPEN, unspecified. Candidates: sender picks agent/mode, receiver accept/decline/reassign, cancel and re-send, per-project policy on who may hand off to whom, clearer sender-side status (`handoffs_sent` and reports exist), limits for unattended runs.
Suggested order: 3 (enables 2 and 4), then 2, then 4; design 5 once the owner says what is missing.

---

# Device bundles point at the hub that made them - 2026-11-24 (hub 1.16.4; Claude Code on SCHEWL/Windows)

COMPLETE. device_bundle.py replaces `CLIENT_DEFAULT` (production URL in client/aihub.py and client/SETUP.md) with `PUBLIC_ORIGIN + PUBLIC_PREFIX` in the ZIP and README; byte-identical on production. release/build_package.py has two exact-line rewrites for it; hub_tests/device_cases.py DeviceBundleUrlTests. Cosmetic leftover: the "· phpwizard" portal title in static/index.html.

---

# Standalone mode without SWAG - 2026-11-24 (hub 1.16.3, no code change; SCHEWL/Windows), login model replaced by 1.17.0

`compose.standalone.yaml` (project `ai-hub-standalone`): `init` (one-shot), `ai-hub` (same image/hardening as production, no published ports), `gateway` (caddy:2.8.4-alpine, 80/443, Let's Encrypt). `deploy/standalone/`: Caddyfile (same routes as the SWAG template; X-Real-IP set from the real client; Host forced to `ai-hub:8790` on /ai/mcp so any domain works), init.sh, env.example, README (domain/DDNS, port forwards, recovery). SUPERSEDED by 1.17.0: the stage-1 Basic login and injected web token are gone; first-run setup replaces them. NOT verified: caddy validate, a real `docker compose up`, certificate issuance, port forward, passkey on a non-production domain.
Next (Docker machine, scratch folder, never the deploy checkout): local test with `AI_HUB_DOMAIN=http://localhost`, `AI_HUB_ORIGIN=http://localhost:18080`, ports 18080/18443 on 127.0.0.1; `docker compose -f compose.standalone.yaml config`; validate the Caddyfile inside the running gateway (its /secrets imports need the volume); check /ai/ and anonymous RPC/MCP return 401 (MCP with WWW-Authenticate resource_metadata), discovery JSON is served, and an MCP initialize with a device key works.

---

# Portal and connector sign-in, live on eg-server - 2026-11-24 (hubs 1.15.0 to 1.16.3)

- 1.15.0 OAuth 2.1 authorization server so Claude Duet can connect: discovery docs, RFC 7591 registration limited to Claude callbacks + loopback, PKCE S256, rotating refresh with reuse revocation; approval by passkey OR password+TOTP; each approval becomes a named, revocable `oc_` key limited to /mcp. Modules hubweb/login_creds.py, oauth_store.py, oauth_web.py, oauth_page.py; static/login-setup.html/js; tests hub_tests/oauth_cases.py.
- 1.16.0 portal sign-in (hubweb/portal_login.py): server-side sessions in cookie `__Secure-aihub_session`, fresh-sign-in step-up for sensitive ops, connector registration only inside a 10-minute / 3-use window, per-IP password throttle (passkeys never locked), refusal of the proxy-injected web token while sign-in is required, break-glass `hubweb/recover.py`.
- 1.16.1 passkeys from password managers (no getPublicKey): the key is read from the attestationObject (hubweb/webauthn_cose.py: CBOR + COSE ES256/RS256/Ed25519). Not verified with a real LastPass passkey.
- 1.16.2 `recover --enable-portal`; Connect devices page reordered, "Connected apps" list (admin op `connectors_list`; `key_policy` never edits an `oc_` key's expiry) in 1.16.3.
- Done by Codex on eg-server (user confirmed Claude Duet works): backed up and edited /home/eg/server/app/nginx/proxy-confs/ai-hub.subfolder.conf: added the four top-level OAuth/discovery locations, then removed the `/ai/` block's two auth_basic lines and the injected Authorization header together (nested MCP/remote blocks kept). `nginx -t` and reload OK; public /ai/ now answers 401 with a redirect to /ai/oauth/portal, anonymous RPC/MCP 401. Backups (local only, private, never upload): `ai-hub.subfolder.conf.backup-20261124-110746` and `-112605` in that folder. The container is `ai-hub-hub-1`, so break-glass is `docker exec ai-hub-hub-1 python -m hubweb.recover` (docs say `ai-hub`); to undo: recover (turns sign-in off), restore the backup, `nginx -t`, reload.
- Open: (the device-code approval flow for `aihub.py` was added in 1.18.0, see the top section); close the connector window when not in use (expires after 10 minutes); `~/Projects/ai-hub` on funnypc is stale, `~/Projects/ai-hub-r70` is the bound folder. Not verified: passkey prompt in a real browser; Duet's tool calls independently.

---

# Earlier history, summarized (2026-11-05 to 2026-11-22; full texts are in hub revisions up to 95, design details in docs/design.md)

## Code layout (server-side refactor, 2026-11-22, hub 1.14.0, behaviour unchanged)
`store.py` is a facade over `hubstore/` (21 modules by area, map and import order in `hubstore/__init__.py`; re-exports every old name and passes `store.X=...` assignments on to the modules; tunables in `hubstore/settings.py`). `server.py` keeps app wiring, rpc and Guard; pieces in `hubweb/` (mcp_tools, operations, clients, uploads, archive, maintenance, bodies, then the sign-in modules above). `static/app.js` became 14 scripts in `static/js/` plus a small `app.js` loaded last. `test_hub.py` is an entry point; tests live in `hub_tests/` by area. PITFALL (keep fixed): `unittest discover` imports packages before `test_hub.py` sets AI_DATA, so `hubstore/__init__.py`, `hubweb/__init__.py` and `hub_tests/__init__.py` must stay import-free, otherwise tests open the real `/data` (on Windows `C:\data\hub.sqlite3`; that stray folder holds only test data and can be deleted). Not done: Cache-Control no-cache on `/` (a browser may mix cached old and new scripts until Ctrl+F5); `deploy/git_mirror.py` `mirror()` nests 8 deep.
Test command: `python -m unittest discover -s . -p test_hub.py` in a venv from requirements.txt (system Python lacks starlette's test dependency). Windows skips: symlink test, Linux client suites; `deploy/test_home_deploy.py` needs fcntl (Linux only); `AIHUB_SKIP_LAYOUT=1` skips the browser layout check.

## Operations on eg-server (Codex, Linux)
- Deploy gate: pinned script /home/eg/server/ai-hub-home-deploy.py (previous copy `.bak`) builds once, tests (hub + deploy tests + `node --check` + portal layout check with `AIHUB_PORTAL_CHECK=required`), stages in an isolated network with a copied DB, then promotes with automatic rollback. Layout-check venv /home/eg/server/portal-check-venv (Playwright 1.65.2, bootstrapped without ensurepip; skill `python-venv-without-ensurepip` v1 in the skill store); screenshots in /home/eg/server/ai-hub-layout/rN. Deploy checkout /home/eg/server/ai-hub-home is managed only by the agent: never edit or use it as a working folder. Compose, SWAG and live data are changed by hand only (the deploy refuses compose edits).
- Autostart: `aihub-compose.service` (user systemd, lingering on) starts the stack after boot; `aihub-agent.service` syncs project tasks. Backups: /home/eg/server/ai-hub-deploy-backups; `ai-hub-deployed.json` holds the current image and latest backup. Migrations must stay backward compatible (new tables, no new columns on `projects`/`checkpoints`) so a rollback works.
- Proxy: live SWAG conf has `client_max_body_size 15000m`; Cloudflare caps proxied bodies at 100 MiB on Free/Pro, the practical ceiling for large files.

## Hub features by version (details in docs/design.md)
1.4 (Nov 10) summary-form history, diff/restore/prune/archive/delete, /healthz, handoffs between computers, portal redesign, `modelswitch.py` (limit hook, switch, send/pickup). 1.5 computer signatures and client enrollment (pc- ids, whole-computer handoffs). 1.6 protected projects and restricted keys, handoff reports/reminders/expiry, self-update (`aihub.py update`). 1.7 verified backups, alerts, portal-controlled modes, sync merging (`merge3`), unattended handoffs (`headless`), overflow routing. 1.8 per-project no-file-size-limit rule (+1.8.1 MAX_BLOB 413 and disk-space 507). 1.9 content search (FTS5), key permissions/expiry, per-project retention, project memories, ZIP download, webhook events, reported agent limits, git mirror helper. 1.10 files stored in 32 MiB parts (client aihub-1.9), read-only keys can enroll and receive. 1.11 hub-wide memories and Memories tab. 1.12 file previews and storage stats. 1.13 syntax highlighting. 1.14 update-all-computers, folder registry (`remember_folder`), portal layout check (40 views). Client aihub-1.10 also updates the Agent Kit; aihub-1.11 handles remote update tasks. Portal cleanup (Nov 17): flat mint theme, filler text removed, search-row width fix.
Client behaviour: launch_mode `auto` per agent (desktop app if registered, else terminal; terminal opens in a new window), Linux receiver asks via notify-send/zenity/kdialog, Windows receiver is a per-user login helper; desktop apps still need Send pressed. Claude desktop deep link `claude://code/new?folder=&q=`, Codex `codex://new?path=&prompt=`. Switch back is skipped when the agent already continued by itself.

## Standalone GitHub package (release/build_package.py, template in release/template/)
Exports an allowlist of the app with portable Compose, launchers, built-in projects (AI Workspace Hub and AI Hub Agent Kit seeded on first run by deploy/seed.py; user edits and deletions survive restarts), the client tests and docs. PERMANENT OWNER RULES: never put GitHub upload/publishing instructions in any README (enforced by exporter checks; see release/README.md); keep both built-in projects and the no-license NOTICE in every build; never export keys, settings, logs or private history. Output goes to outputs/ai-hub-github (folder, ZIP, checksum only). Last full refresh was 1.7.0; 1.17.0 export builds again (see first-run section). Not exercised: native Windows GUI, hosted Actions.

## Open items carried over
- Protect this hub project in the portal and grant only the deploying keys (still open since 1.6.0: any device key can push code that auto-deploys and that `aihub.py update` installs everywhere).
- Backups share the database disk: mount another disk and set `AI_BACKUP_DIR`; set `AI_ALERT_WEBHOOK` if wanted; `proxy_request_buffering off;` for `/ai/remote/`; retention and a private git-mirror remote need owner decisions.
- Never verified in real use: unattended `claude -p` / `codex exec` command lines, real >1 GiB transfers through Cloudflare, the webhook, overflow routing, the Files/search previews and Memories tab in the live portal.
- Small gaps: `handoff_report` accepts reports on finished handoffs; `handoffs_list` docstring omits `expired`; `client/DESKTOP_HANDOFF.md` still describes strict desktop mode; `mem_limit: 512m` against a 72 MiB body cap.
