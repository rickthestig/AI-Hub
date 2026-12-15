"""The AI Hub store, one module per area. Use it through store.py (`import store`), which imports the modules and re-exports everything.

Importing this package on its own does nothing, on purpose: `unittest discover` imports every package it walks past before
it loads test_hub.py, and the store must not open its database before the tests point AI_DATA at a temporary folder.

Module map, in import order (each imports only modules above it, so there are no import cycles):
  settings   tunables and limits, read once from AI_* environment variables
  db         SQLite connection and the core schema
  formats    pure value helpers (paths, trimming, checkpoint briefs, client info)
  lookups    small single-row lookups shared by the areas below
  identity   the hub's name, public address (PUBLIC_ORIGIN), sidebar links and the owner's own logo and tab icon (1.50.0; images.py checks them)
  policy     the owner's access settings (new keys, signatures, idle keys, new projects, skills, deploy approval)
  inbox      who may send work to each computer, client or app
  search     full-text index of current files, search operations
  blobs      content-addressed file storage and garbage collection
  parts      files stored in numbered parts
  projects   list, create and read projects and files
  redact     strip secrets from task output and logs before they are stored
  deploys    full task logs and deploy status (did a saved revision go live on its home device)
  tasks      per-device task queue
  holders    who is doing something: the key, its agent session and agent (docs/design-teamwork.md)
  save_hooks one place in the save path for teamwork checks and after-save steps (revisions._commit calls both)
  teamwork   teamwork settings (merge saves, locks, the scratchpad, the hub mode and multi-user mode's extra controls)
  secret_checks  secret checks on every save, memory, scratchpad post and handoff (hub 1.41.0): the known key formats from redact, warn or
             refuse by the owner's settings and a project's own mode; the save check, and secret_gate for the other areas
  revisions  checkpoints, diffs, restore, prune, archive, delete; merging a save made on an older revision
  textpatch  apply exact replacements and unified diffs to one file's text (pure)
  patches    patch_files: save a revision that changes part of some files (merge=true merges onto a newer revision)
  chunks     upload_part: one file sent in pieces over MCP
  file_versions  per-file versions: which revisions changed each file, its backfill, file_history, file_versions, changes_since
  review_rules  skill and memory review (hub 1.52.0): the rules that make a skill version or a hub-wide memory change wait for a yes, and
             the queue it waits in (content_reviews); before memory and skills, which check it
  memory     project and hub-wide memories
  users      other people on a multi-user hub: people and roles, which person each key belongs to, project members, the hub mode switch,
             the member check access.authorize adds, and the require-a-lock save check (docs/design-teamwork.md, subtask 4)
  access     protected projects, restricted keys, authorize() (with the member check from users)
  guardrails what each key may do (save, deploy, handoff, publish) and how fast (calls per minute and hour), a key's own pause, and the stop
             switch that stops every agent at once (hub 1.42.0); access.authorize and tokens.token_auth call it
  blob_delta changed parts only: block fingerprints of a stored file, a file built from a stored one and a delta, byte ranges of a file
  backups    verified database backups
  backup_full  full backups (hub 1.104.0): each backup's label, the scheduled full restore test, carried secrets; the test itself is
               backup_check.py, which opens no database so deploy/verify_backup.py --full can use it
  offsite_targets  where off-disk copies go: a folder on another disk, a storage bucket (offsite_bucket.py, S3 signing) or a computer
  offsite    off-disk backup copies: owner settings, encrypted copies (offsite_crypt.py, also used by deploy/restore_backup.py), restore drill
  offsite_pull  the computer side of off-disk copies: the one computer the owner picked fetches each copy and reports its checksum
  alerts     what needs the owner's attention
  status     health, disk use, hub status
  modes      per-computer handoff and launch modes
  key_life   how long a key may live (hub 1.51.0): replacement times, a key's last use and the hygiene view the keys lists show; tokens asks it
  tokens     client keys
  activity   usage reports, admin audit log, retention
  audit_trail  the audit trail: every change and refused call with the person, key, agent and address, chained so tampering shows;
             filters, export, retention and forwarding to syslog or a webhook (hubweb/audit_web.py decides what is recorded)
  computers  computers, enrollment, home devices
  agent_status  what each agent is doing now (working, asking, stopped), what it last did (results) and the owner's reply to it
  handoffs   continue a project on another computer
  prompt_handoffs  hand a task (a prompt alone) to a computer or a connector and get its reply back
  task_routing  route tasks sent to "auto": who listens, their tags, agents, usage left and load, and the owner's rules
                (prompt_handoffs calls it from inside its functions, never at import, so the order above still holds)
  task_inbox the owner's side of routing: the inbox, routing options, per-key settings and rules
  routines   routines and saved prompts: quick tasks the owner keeps, sent with a press or on a schedule
  skill_tags purpose tags for the skill store (the tag words are in skill_tag_rules.py)
  skills     shared skill store, and how often each skill is used
  briefing   brief_me (state, memories and skills ranked for a task, within a size) and memory_find (ranked word search); sources plug in
  skill_subs skill subscriptions (by tag, by name, pinned versions) and sync for computers and apps
  project_state  living project state: state page, history archive, pending notes merge, stale memories; a brief_me source
  webpush, notify, notify_send, notify_events  phone and chat alerts: the owner's destinations, sending, and the words of each alert
  locks      file and section locks with their holders: the save check, sections that follow their text, lock_files, unlock_files,
             locks_list, lock_break; plugs into agent_status (a stopped session's locks end) and brief_me (docs/design-teamwork.md)
  scratch    the agent scratchpad (intents, notes, questions, answers, done) and check_interference: closes intents on save, warns a
             save that changes someone else's intent; plugs into agent_status and the brief_me teamwork source (docs/design-teamwork.md)
  search_all search across everything: projects, files, checkpoint notes, memories, skills and handoffs in one query (portal search, Jump to)
  usage_days usage by day on the Status page: saves, handoffs, quick tasks and skill uses per computer, app and person, with quiet and busy flags
  removal_guard  removals need the owner's yes: a per-project setting; deleting files or restoring a revision by a key waits for a window the owner opens
  memory_tidy  the memory tidy-up queue: stale, never found, and possible duplicates or contradictions, for the Memories view (keep, edit, delete)
  memory_check  the weekly memory check (hub 1.80.0): the tidy-up queue once a week at the owner's day and time, a short summary to the
             'memories' alerts and webhooks, and on a multi-user hub each person's own check of the memories they may change; it only proposes
  approvals  one approvals inbox (hub 1.43.0): deploys and removals waiting for the owner's yes, and computers asking to sign in, in one list;
             the rules that make them wait in one place (the deploy and removal settings above, and per-person rules on a multi-user hub)
  sso        team sign-in (hub 1.44.0): OIDC providers, who signed in through which, groups to roles, people's browser sessions (hubweb/sso_web.py)
  admins     more than one hub admin (hub 1.45.0): co-owners and narrower admin roles on a multi-user hub, what each role may do, the alert and
             audit trail entry on every change, and the sealed break-glass account (hubweb/break_glass_web.py)
  groups     hub groups (hub 1.46.0): groups of people on a multi-user hub, a group as a project member, groups kept by team sign-in rules
  offboard   one-click offboarding (hub 1.46.0): disable a person and revoke every key, app, session and waiting piece of work at once
  scim       SCIM 2.0 provisioning (hub 1.46.0): the identity provider's people and groups, and its tokens (hubweb/scim_web.py is the HTTP side)
  notify_people  a person's own alerts (hub 1.49.0): their phones, computers and chat channels on their own page, as far as the owner allows
  key_networks   the networks each key is used from (hub 1.49.0): a key used from a new network raises the networks alert and an audit entry
  key_hygiene    key hygiene (hub 1.51.0): the longest life of a key with reminders, network limits per key, replacing a key with a grace
             period (or the computer replacing its own), and revoking every key and app of a person or of the hub account at once
  reviews        skill and memory review in the approvals inbox (hub 1.52.0): each waiting change with its diff, applied on a yes, and
                 the approvals alert when one starts waiting
  usage_cost     usage, cost and budgets (hub 1.54.0): tokens and cost per person, agent, project, model and key from what agents report,
                 the monthly view and CSV export, soft monthly budgets with alerts, and storage quotas per project, person or the hub
  holds, data_rules  retention, legal holds and data export (hub 1.55.0): how long each kind of record is kept, holds that stop
                 deletes and keep replaced memories, a project's or person's data as one export, and deleting it
  restores       restore one project or one person from a backup (hub 1.56.0): from the hub's backups or an off-disk copy, as a new
                 revision on top of the history, or a deleted project back whole; only adds, so legal holds keep everything
  sealed         secrets sealed in the database (hub 1.59.0): AES-GCM with a key derived from the web token, for the chat apps'
                 signing secrets and each event webhook's address and secret
  webhooks       signed event webhooks (hub 1.59.0): saves, handoffs, approvals, locks and sign-ins from the audit trail, posted to
                 the owner's own HTTPS receivers in the Standard Webhooks format, with retries, pausing and a guard on where they go
  chat_actions   chat actions (hub 1.59.0): Slack and Teams commands checked by each app's signature, chat accounts linked to hub
                 accounts with a one-time code, yes or no and quick tasks with that account's rights, and the daily digest
  git_remote, git_link  the two-way Git link (hub 1.60.0): a project linked to a GitHub or GitLab branch, saves as commits under the
                 saver's name, commits back as revisions, who may commit or must propose, pull requests in the approvals inbox, and a
                 CI gate on deploys; git_remote is the only part that talks to the forge
  board        the agent board (hub 1.61.0): backlog tasks handed to a roster of strong and worker agents as quick tasks, review and
                 fixes, usage left per agent, and the task controller that breaks products into tasks (docs/agent-board.md)
  board_tools  the tools board work needs (hub 1.87.0): the leader lists them, new ones wait for a person's OK in the approvals inbox, and
                 the approved list is kept per project; the AI Hub client gives Claude Code the approved ones in the task's folder
  admin_api    admin API keys and metrics (hub 1.65.0): scoped keys (aia_...) for IT's scripts, each scope a fixed list of operations, more
                 controls on a multi-user hub, and the hub's gauges for Prometheus or OpenTelemetry (hubweb/admin_api_web.py is the HTTP side)
  tracker_remote, trackers  the issue tracker link (hub 1.66.0): work starts from a Jira or Linear issue (a label, a comment command or the
                 portal) and what came of it is posted back as a comment; tracker_remote is the only part that talks to the tracker, and
                 hubweb/tracker_web.py takes the signed webhooks (docs/trackers.md)
  pgwire, pgsql, pgdb, pg_copy, pg_move, ha  PostgreSQL storage (hub 1.67.0, only with AI_DB_URL): pgwire is the built-in client, pgsql
                 translates the hub's SQLite SQL, pgdb is the sqlite3-like connection db.connect() returns, pg_copy exports backups as
                 SQLite files and copies hubs in, pg_move is the move command, and ha runs standby hubs (docs/postgres-and-standby.md)
  readme_refresh  README refresh on version rises (hub 1.84.0): when a save raises a project's version, an agent on the board refreshes
                 its README (and rebuilds it when needed), and the Git link holds its push until then (docs/readme-refresh.md)
  dep_remote, deps  the dependency tracker (hub 1.90.0): each project's dependencies with the versions in use (typed in, read from its
                 manifests or found by an agent on the board), checked for newer versions and known security issues after a save or on a
                 schedule; dep_remote is the only part that talks to the package registries and OSV (docs/dependencies.md)
  widgets        widgets (hub 1.92.0): each person arranges the panels at the top of Projects, Status and their own page, takes built-in
                 ones off, and builds their own (live data read with their own rights, links or a note); owners on a multi-user hub share
                 them, set the layout people start with and lock some (docs/widgets.md)
  accounts       accounts (hub 1.107.0): every hub is user-based; the hub's own account and each person hold many keys (computers and apps),
                 rename them, and their look and view choices sync between their devices; owners set people's sync and key limit (docs/accounts.md)

Importing a module runs its schema statements, in the same order the single-file store ran them.
"""
