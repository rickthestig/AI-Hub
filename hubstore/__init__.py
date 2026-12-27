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
  hosted_limits  a hosted team's plan limits (hub 1.135.0, docs/hosted-hub.md): off unless AI_HOSTED_LIMITS is set; imports only save_hooks,
             which imports nothing, and registers its save check when projects imports it
  real_work  the newest real work of a project and the last next steps anyone named, past the hub's own saves (hub 1.307.0); projects, briefing and project_state use it
  projects   list, create and read projects and files
  redact     strip secrets from task output and logs before they are stored
  faults     what a database error means (busy, disk full, other), and the background jobs that keep failing (hub 1.228.0)
  deploys    full task logs and deploy status (did a saved revision go live on its home device)
  tasks      per-device task queue
  holders    who is doing something: the key, its agent session and agent (docs/design-teamwork.md)
  save_hooks one place in the save path for teamwork checks and after-save steps (revisions._commit calls both)
  teamwork   teamwork settings (merge saves, locks, the scratchpad, the hub mode and multi-user mode's extra controls)
  secret_checks  secret checks on every save, memory, scratchpad post and handoff (hub 1.41.0): the known key formats from redact, warn or
             refuse by the owner's settings and a project's own mode; the save check, and secret_gate for the other areas
  planted    planted instructions (hub 1.234.0, pure): the signs in a text of something hidden from people or asked of the agents reading it
  planted_marks  what the hub does with them: marks and cautions, Texts to look at, "It's fine" by a text's hash, the hold on marked skills and
             plugin updates, and the background look; before memory and skills, which call it
  revisions  checkpoints, diffs, restore, prune, archive, delete; merging a save made on an older revision
  textpatch  apply exact replacements and unified diffs to one file's text (pure)
  patches    patch_files: save a revision that changes part of some files (merge=true merges onto a newer revision)
  chunks     upload_part: one file sent in pieces over MCP
  file_versions  per-file versions: which revisions changed each file, its backfill, file_history, file_versions, changes_since
  review_rules  skill and memory review (hub 1.52.0): the rules that make a skill version or a hub-wide memory change wait for a yes, and
             the queue it waits in (content_reviews); before memory and skills, which check it
  undo       undo for deletes (hub 1.214.0): what the portal's delete of a memory, routine, widget or lesson keeps for an hour (undo_bin)
             and how undo_restore puts it back as it was; before memory, routines, widgets and lessons, which register with it
  memory_versions  earlier versions of memories (hub 1.229.0): what every save over and delete of a memory keeps first, how many and how long
  memory     project and hub-wide memories
  memory_keep  memory housekeeping for the portal (hub 1.215.0): rename, move between hub-wide and a project, one action on several
             memories (delete with one undo, mark still true, move), and import with a preview that replaces nothing unseen
  memory_history  a memory's earlier versions to read (memory_history, also an MCP tool), recently deleted memories, bringing one back and
             removing the versions for good; after access, which a person's own restore goes through
  users      other people on a multi-user hub: people and roles, which person each key belongs to, project members, the hub mode switch,
             the member check access.authorize adds, and the require-a-lock save check (docs/design-teamwork.md, subtask 4)
  access     protected projects, restricted keys, authorize() (with the member check from users)
  guardrails what each key may do (save, deploy, handoff, publish) and how fast (calls per minute and hour), a key's own pause, and the stop
             switch that stops every agent at once (hub 1.42.0); access.authorize and tokens.token_auth call it
  blob_delta changed parts only: block fingerprints of a stored file, a file built from a stored one and a delta, byte ranges of a file
  partials   half-written backup files (hub 1.228.0): written under a lock, removed when a killed hub left them
  backups    verified database backups
  backup_full  full backups (hub 1.104.0): each backup's label, the scheduled full restore test, carried secrets; the test itself is
               backup_check.py, which opens no database so deploy/verify_backup.py --full can use it
  offsite_targets  where off-disk copies go: a folder on another disk, a storage bucket (offsite_bucket.py, S3 signing) or a computer
  fips       FIPS mode (hub 1.281.0, docs/fips.md): which module does the cryptography, sealing values, what stands before a switch
  offsite    off-disk backup copies: owner settings, encrypted copies (offsite_crypt.py, also used by deploy/restore_backup.py), restore drill
  offsite_pull  the computer side of off-disk copies: the one computer the owner picked fetches each copy and reports its checksum
  alerts     what needs the owner's attention
  status     health, disk use, hub status
  modes      per-computer handoff and launch modes
  key_life   how long a key may live (hub 1.51.0): replacement times, a key's last use and the hygiene view the keys lists show; tokens asks it
  tokens     client keys
  agent_keys each agent's own key under its computer's key (hub 1.115.0): issued by the computer, revoked and allowed again in the portal;
             tokens.token_auth signs one in as its computer's key and names the agent
  activity   usage reports, admin audit log, retention
  audit_trail  the audit trail: every change and refused call with the person, key, agent and address, chained so tampering shows;
             filters, export, retention and forwarding to syslog or a webhook (hubweb/audit_web.py decides what is recorded)
  computers  computers, enrollment, home devices
  agent_status  what each agent is doing now (working, asking, stopped), what it last did (results) and the owner's reply to it
  agent_asks  what an agent on a computer waits for its person to answer (hub 1.251.0): shown to that person alone, answered once, a command
             allowed only as it was shown (hubweb/ask_ops.py, static/js/agent-asks.js, docs/answer-an-agent.md)
  conversation_carry  a handoff that takes the sending computer's agent conversation along, sealed for the receiving computer (off
             by default; docs/conversation-carry.md)
  handoffs   continue a project on another computer
  ask_files  pictures and files sent with a quick task, a message of a conversation or a board item (hub 1.241.0): sizes, names, the secret check, who
             gets them (docs/talk-with-an-agent.md)
  prompt_handoffs  hand a task (a prompt alone) to a computer or a connector and get its reply back
  talks      conversations with an agent (hub 1.241.0): each message is a quick task, and the next one goes on where the last one ran
             (hubweb/talk_ops.py, static/js/talk.js, docs/talk-with-an-agent.md)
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
  notify_retry  alerts that could not be sent: kept, sent again after growing waits, folded into one, and when a destination is paused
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
  weekly_digest  the weekly digest of agent work (hub 1.114.0): once a week, what every agent did across the projects (saves, board, hand-offs,
             approvals), what looks stuck and what needs the owner; a short summary to the 'weekly' alerts and webhooks, the whole on Status
  approvals  one approvals inbox (hub 1.43.0): deploys and removals waiting for the owner's yes, and computers asking to sign in, in one list;
             the rules that make them wait in one place (the deploy and removal settings above, and per-person rules on a multi-user hub)
  sso        team sign-in (hub 1.44.0): OIDC providers, who signed in through which, groups to roles, people's browser sessions (hubweb/sso_web.py)
  person_passkeys  passkeys of people who came with an invite link (hub 1.332.0): what is kept, who may sign in with one, the questions asked of a browser
  invites    invite somebody with a link (hub 1.332.0): links that let one person make a passkey, once (docs/invite-links.md, hubweb/invite_web.py)
  admins     more than one hub admin (hub 1.45.0): co-owners and narrower admin roles on a multi-user hub, what each role may do, the alert and
             audit trail entry on every change, and the sealed break-glass account (hubweb/break_glass_web.py)
  groups     hub groups (hub 1.46.0): groups of people on a multi-user hub, a group as a project member, groups kept by team sign-in rules
  offboard   one-click offboarding (hub 1.46.0): disable a person and revoke every key, app, session and waiting piece of work at once
  scim       SCIM 2.0 provisioning (hub 1.46.0): the identity provider's people and groups, and its tokens (hubweb/scim_web.py is the HTTP side)
  notify_people  a person's own alerts (hub 1.49.0): their phones, computers and chat channels on their own page, as far as the owner allows
  key_networks   the networks each key is used from (hub 1.49.0): a key used from a new network raises the networks alert and an audit entry
  key_moves      what follows a computer when its key is replaced (hub 1.237.0): every table and setting that names a key, and which records keep the old one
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
  board_tools_found  the ordinary programs work needs that nobody named any for (hub 1.323.0): from its words and the project's files
  agent_runs   the hub's own runs out on a computer, as rows of Agents now (hub 1.323.0)
  admin_api    admin API keys and metrics (hub 1.65.0): scoped keys (aia_...) for IT's scripts, each scope a fixed list of operations, more
                 controls on a multi-user hub, and the hub's gauges for Prometheus or OpenTelemetry (hubweb/admin_api_web.py is the HTTP side)
  tracker_remote, trackers  the issue tracker link (hub 1.66.0): work starts from a Jira or Linear issue (a label, a comment command or the
                 portal) and what came of it is posted back as a comment; tracker_remote is the only part that talks to the tracker, and
                 hubweb/tracker_web.py takes the signed webhooks (docs/trackers.md)
  pgwire, pgsql, pgdb, pg_copy, pg_move, ha  PostgreSQL storage (hub 1.67.0, only with AI_DB_URL): pgwire is the built-in client, pgsql
                 translates the hub's SQLite SQL, pgdb is the sqlite3-like connection db.connect() returns, pg_copy exports backups as
                 SQLite files and copies hubs in, pg_move is the move command, and ha runs standby hubs (docs/postgres-and-standby.md)
  readme_refresh  README refresh on version rises (hub 1.84.0): when a save raises a project's version, an agent on the board refreshes
                 its README (and rebuilds it when needed), and the Git link holds its push until then (docs/readme-refresh.md); every so many
                 versions the refresh condenses it too, and readme_condense (hub 1.306.4) compares it before and after
  dep_remote, deps  the dependency tracker (hub 1.90.0): each project's dependencies with the versions in use (typed in, read from its
                 manifests or found by an agent on the board), checked for newer versions and known security issues after a save or on a
                 schedule; dep_remote is the only part that talks to the package registries and OSV (docs/dependencies.md)
  widgets        widgets (hub 1.92.0): each person arranges the panels at the top of Projects, Status and their own page, takes built-in
                 ones off, and builds their own (live data read with their own rights, links or a note); owners on a multi-user hub share
                 them, set the layout people start with and lock some (docs/widgets.md)
  accounts       accounts (hub 1.107.0): every hub is user-based; the hub's own account and each person hold many keys (computers and apps),
                 rename them, and their look and view choices sync between their devices; owners set people's sync and key limit (docs/accounts.md)
  share_links    read-only share links (hub 1.116.0): a view-only page of one project for someone with no hub access; off by default,
                 each link ends or can be turned off, private files and files the secret checks flag are never shown (docs/share-links.md)
  compliance     compliance evidence (hub 1.118.0): a report of what the hub's own settings and records show for SOC 2 and NIST SP
                 800-53 (FedRAMP High), kept with a digest; evidence, not an audit opinion (docs/compliance-evidence.md)
  lessons        the lessons loop (hub 1.119.0): what board reviews keep asking agents to fix is offered back as a memory or a change
                 to a skill; a person keeps, edits or drops each one (nothing by itself unless the auto setting says so) (docs/lessons.md)
  board_shots    screenshots in the board's UI review (hub 1.121.0): workers' before and after pictures of the pages they changed, kept
                 with the task, sent to the reviewer and shown in the task pop-up (docs/agent-board.md)
  board_live     watch and steer (hub 1.122.0): a worker's client sends what its agent prints, cleaned of secrets; the task pop-up shows it
                 live, and the owner nudges, pauses, resumes or takes over the work (docs/agent-board.md)
  board_fast     Move to review and skip review (hub 1.134.0): send under-way work to review now with what it has so far, and let a
                 task, item or project skip the leader's review when its checks pass (a project that requires review keeps it) (docs/agent-board.md)
  board_pickup   who has the work (hub 1.141.0): each open card's pickup phase (blocked, dispatched, claimed, running, finalizing, batch
                 review, reviewing), heartbeat and progress, alerts on untaken or quiet work, a board task's answer waking the board at once,
                 and how long each step took (docs/agent-board.md)
  start_page     the self-updating start page (hub 1.123.0): the hub keeps a "Where the work stands" part of each project's state page,
                 worked out fresh for readers and written into the file after new work; people's text and hand edits are kept (docs/start-pages.md)
  docs_tidy      docs that tidy themselves (hub 1.326.0): project_state's merge mode tidy folds finished notes, work sections, a long history and
                 old release pages into a line each, keeps what they leave open, and names the revision before (docs/tidy-docs.md)
  impact         the impact map (hub 1.124.0): when a package, a shared file, an outside library or a declared API changes in one project,
                 the other projects that use it are flagged to check, shown only to who may read both (docs/impact-map.md)
  demo           the try-it demo hub (hub 1.125.0, AI_DEMO=1; not in store.py, server.py imports it before the database opens): its own
                 folder only, sample projects, a visitor's list of calls, no connections out, a reset every night (docs/demo-hub.md)
  detections     detection rules (hub 1.126.0): rules read the audit trail and open a case when an agent does something risky (many
                 deletes, a key from another computer or a new network, refused bursts); cases are acknowledged, closed with a note, muted,
                 alerted and kept as evidence (docs/detections.md)
  flight_recorder  the agent flight recorder (hub 1.127.0): an encrypted, hash-chained record of what each agent did (calls, saves,
                 board work, Agents now, results), read in the background; legal holds stop pruning; evidence exports
                 (docs/flight-recorder.md)
  provenance     signed provenance (hub 1.128.0): a signed, chained record of who made each save (key, agent, computer, person,
                 reported model) and what it changed; computers' request signatures checked (docs/provenance.md)
  policy_code    policy as code (hub 1.129.0): the hub's rules exported and loaded as one versioned JSON file, with a dry run over recent
                 activity, admin-only and audited (docs/policy-as-code.md)
  opencode_setup the OpenCode config board workers use (hub 1.131.0): typed, from a file or built by an AI setup on the free DeepSeek
                 model, in versions; key files in versions, sealed, fetched only by the computer holding the board work
                 (docs/opencode-config.md)
  meaning        search by meaning (hub 1.132.0): a small local model (model2vec format, read in plain Python) finds memories, skills and
                 project files about a query in other words; off until the owner takes a model; word search stays (docs/meaning-search.md)
  file_edit      the portal's code editor (hub 1.133.0): whether the caller may change a project's files from the portal and whether a
                 save would land or wait for review; the editor saves through patch_files, locks and propose_change (docs/file-editor.md)
  worker_deploy  Docker workers keep themselves up to date (hub 1.136.0): the hub hands out deploy/opencode and queues the client update
                 for an idle worker computer with an older client; the client syncs its stack folder and rebuilds the worker image only
                 when its files changed (docs/worker-updates.md)
  plan_signins   Codex and Claude Code in the OpenCode worker container (hub 1.137.0), signed in with the account's ChatGPT or Claude plan
                 from its key files; one board task at a time holds a Codex sign-in, and a renewed one comes back as the next version
                 (docs/plan-signins.md)
  plugin_app, plugin_store, plugin_calls   plugins with screens of their own (hub 1.310.0): the part app of plugin.json, its files, parts and
                 permissions; what a plugin keeps in a project; the one checked way from a screen into the hub (docs/plugin-api.md)
  plugin_previews  the previews.* calls of a plugin's screen (hub 1.312.0): list, start, stop and open previews of its project (docs/plugin-api.md)
  marketplace    the skill and plugin marketplace (hub 1.138.0): a hub lists skills and plugins in a feed signed with its provenance
                 key; other hubs add it with a feed key, pin its key, install, update and review; off by default (docs/marketplace.md)
  setup_discovery  setup discovery and the routing preview (hub 1.142.0): read-only, what the hub can use for AI work (computers,
                 agents, models, leaders, hardware) and where each kind of work would go now, with sample setups; sends nothing
                 (docs/setup-discovery.md)
  setup_found    what computers found when they looked for AI on themselves (hub 1.144.0, client aihub-1.72.0): GPUs, Docker GPU access and
                 model services on their own loopback address; off until an owner turns it on; finding a service turns nothing on
  setup_models   models in a computer's own Ollama (hub 1.147.0, client aihub-1.75.0): Details, Download and Remove, each after the
                 owner's press (Download and Remove confirmed), and limits per computer (pause, quiet hours, idle unload, largest download)
  route_rules    roles and routing without code (hub 1.149.0): hub and project rules the board keeps when it hands out work (where data
                 may go, allowed computers, preferred routes per role, daily caps on requests, tokens, minutes and spend) and a dry run
  recipes        automation recipes (hub 1.150.0): routines with a job the hub knows (project status, summaries, README and release
                 notes proposals, failed-check summaries, board duplicates and triage), run on a schedule, after a save or when checks
                 fail; proposals land only on a person's yes (docs/recipes.md)
  profiles       portable profiles (hub 1.151.0): board, routing and local AI settings as one file without secrets or device ids,
                 computers by hostname and remapped on import, starter profiles, preview, all-or-nothing load and rollback (docs/profiles.md)
  deploy_targets Docker stacks computers report as deploy targets (hub 1.153.0, client aihub-1.78.0): only from a computer whose own
                 agent.json allows Docker deploys; an owner picks a new stack or one to join for a project, in Settings or the board's Add
                 box; the computer checks the project's compose file before each deploy (docs/deploy-targets.md)
  board_verify   verified outcomes (hub 1.154.0): a finished answer's claims (files, tests, a revision, a deploy) checked against what its
                 run saved, staged, checked and deployed; a mismatch goes to review; stale after later edits (docs/verified-outcomes.md)
  release_parts  saves in parts (hub 1.154.0): a deploy waits for the final "part N of M" and the files it expects (docs/verified-outcomes.md)
  maint_tests    scheduled tests on a pinned revision (hub 1.167.0, client aihub-1.84.0): a project's computer check run on a schedule on
                 one of up to three Docker hosts, each occurrence recorded once before it is sent, missed and infrastructure failures kept
                 apart from test failures, never touching the checks before going live (docs/scheduled-tests.md)
  maint_fix      repair proposals verified before approval (hub 1.168.0, client aihub-1.85.0): a scheduled test's failure reproduced, a
                 patch (a proposed change from the board or any key) laid over the revision on the testing computer only, the failing check
                 and the suite run on it, and a yes in Approvals that lands it only while verified on the latest revision (docs/repair-proposals.md)
  graph          the project knowledge graph (hub 1.170.0): packages, tests, services, checks, releases and linked items of one revision,
                 every edge with its file and revision or hub record; a trace from changed files, a comparison of two revisions; projects the
                 caller may not read are left out entirely (docs/project-graph.md)
  run_live       the live demonstration on the always-on host (hub 1.172.0, client aihub-1.87.0): a disposable project with a regression,
                 an approved scheduled test that catches it, a verified repair, a dropped reply and restarts survived, one decision left for
                 the owner in Approvals; Clean up deletes what it made (docs/run-live.md)
  cost_ledger    the cost ledger (hub 1.173.0): each board attempt's estimate, hold and reported cost reconciled once; duplicate, late and
                 corrected reports, unknown cost kept visible across restarts and months (docs/cost-ledger.md)
  revision_names a short name on a revision (hub 1.243.0): shown in History, found by search, never pruned
  review_store   the tables of the two below, made early: files a person marked as read, and their notes on lines
  people_store   the tables of people_tasks, made early for holds and a project's deletion, and how long a finished one stays (hub 1.259.0)
  progress_store the tables of progress_pages, made early for holds and a project's deletion (hub 1.260.0)
  online_store   the tables of online_pages, made early for the same reasons (hub 1.333.0)
  outside_store  the tables of outside, made early for the same reason (hub 1.261.0)
  online_pages, online_checks   put it online (hub 1.333.0): a page of a project at an address of its own under a host for pages alone; what is looked at
                 before (files, secrets, fields for passwords, names); off by default (docs/put-it-online.md)
  review_guide   a change in the order to read it (hub 1.243.0), by rules: core, what uses it, tests, documents, folded; reading marks
  review_notes   notes on a line, sent together to the agent that made the change, and what became of their place in the next version
  decision_inbox the decision inbox (hub 1.174.0): one review page per incident from Approvals, with evidence, risk, cost, owner and next
                 safe action; defer keeps its place and a newer revision voids an earlier look (docs/decision-inbox.md)
  automation_control  automation control per project (hub 1.175.0): hand-outs, merges and deploys by themselves or not, a time window,
                 spend caps and stop conditions; dry run, pause and resume with checks (docs/automation-control.md)
  regress_bisect find the revision that broke a scheduled test (hub 1.176.0): an estimate first, halving on saved revisions, both ends and
                 the answer run twice, a range with why for flaky, untestable or pruned revisions (docs/bisect.md)
  contracts      contract rehearsal before approval (hub 1.177.0): a provider's contracts/provides.json against its consumers' contracts/uses
                 files, the failing consumer and test named, unverified ones marked, rehearsals in disposable containers (docs/contracts.md)
  fair_queue     a fair queue for board work (hub 1.178.0): projects in turns, interactive before maintenance, reserved slots, aging,
                 and why one task waits with what another computer would change (docs/fair-queue.md)
  decision_memory  project decisions for agents (hub 1.179.0): instructions with evidence, revision, owner and expiry, replaced ones kept
  incidents        the service recovery workspace (hub 1.188.0): failures and alerts grouped into incidents, evidence and suspicions apart, remediation on approval
  drift            desired and actual environments (hub 1.189.0): project baselines and computer versions compared, exceptions, owner-approved reconciliation
  continuity       recovery objectives by project (hub 1.190.0): RTO and RPO per project, isolated rehearsal of losing the host, who would miss
  model_pool       shared local inference (hub 1.191.0): consenting GPU hosts, placement that reuses loaded models, moves when a host goes, no cloud fallback
  peer_jobs        delegation between hubs (hub 1.192.0): a time-limited job on approved files, one result to a contract, review and publication at the source
  extension_lab    plugin development and compatibility (hub 1.193.0): checks before install, a local test hub with evidence, update review
  offline          disconnected review and planning (hub 1.194.0): opted-in desktops keep summaries, queue drafts, sync once with conflicts and access checks
  release_set      coordinated releases (hub 1.187.0): one versioned plan across projects, providers first, rehearsed in order, irreversible steps decided
  fixtures         data environments for tests (hub 1.186.0, client aihub-1.88.0): fixture instances with their own dataset and volumes, reset, expiry
  takeover         human and agent handoff (hub 1.185.0): a board task taken over with one writer's lease, corrected and handed back
  repro            reproducible workspaces (hub 1.184.0): a failed attempt's revision, image digest, lockfiles, test and fixtures reopened elsewhere
  merge_queue      the merge queue (hub 1.183.0): queued changes tested alone and together in order on temporary revisions, incompatible pairs held
  support_bundle   support bundles (hub 1.182.0): a redacted incident bundle (versions, flight recorder, deploy gate, Work Log), previewed, never sent
  route_shadow     routing shadow runs (hub 1.181.0): a proposed routing policy replayed on recorded hand-outs, changes, violations, costs, quality
  event_rules      "when this happens, do that" (hub 1.233.0): a project's rules, looked at in the routines' background thread; once per event,
                   a cool-down, a cap, no loops, and events' text quoted as data; board items, routines and alerts through their own paths
  setup_package    setup packages (hub 1.180.0): one project's files, template, decisions and policy carried to another hub, preview, import, undo
                 in history, a small packet per task with sources and token savings, access checked on every read (docs/project-decisions.md)
  widget_pages     pages of widgets people make (hub 1.244.0): name, icon, ready-made ones, copies, tabs, sharing and removing with Undo
  prompt_blanks    blanks such as {{goal}} in saved prompts and routines (hub 1.244.0): their kinds, filling them in, and each person's last answers
  task_templates   board tasks kept for later (hub 1.244.0): title, detail, size, priority, criteria, first choice of agent, blanks
  azure_remote, azure_boards  Azure DevOps (hub 1.330.0): Azure Repos, Boards and Pipelines in the shape of git_remote and git_work_remote for the Git
                 link, and Azure Boards in the shape of tracker_remote's Jira for the issue tracker link
  git_work_remote, git_work  work from GitHub and GitLab (hub 1.245.0): a linked repository's issues, failed checks and the hub's own pull requests
                   as board work, each once, quoted as data, read at intervals with the link's token; "Fixes #12" in the commit that closes an issue
  board_table      what the board's table shows that the board does not carry (hub 1.244.0): runs, and reported cost and tokens, per open task
  cloud_agents     board tasks handed to a provider's cloud on a person's own plan (hub 1.247.0): the switches, what a computer can start, one
                 run per task, and its result back as a staged change; the computer talks to the provider, the hub never does
  hub_health       what is wrong with this hub (hub 1.248.0): the alerts in plain words and checks of its own, each with one fix that runs what a
                   button elsewhere does, "fixed" only after a new look, and lines left for a while; after everything it looks at
  again_key, again the same failure in several runs (hub 1.249.0): which line tells what went wrong and what of it stays the same (pure), and the
                   problems made of them, with their runs, the board task that looks at one, and whether it came back
  bring_in         rules and chats a person already has, compared and saved as memories one by one, with one Undo (hub 1.250.0, docs/bring-in.md)
  text_runs        a model gets a text and gives a text back, with no tools (hub 1.252.0): who can write, by the routing rules of the projects the text is
                   from; a quick task given to exactly that writer (client/aihubclient/text_runs.py)
  hub_answers      Ask the hub (hub 1.252.0): the sources for a question that its asker may read, an answer written from them on request, and how long
                   both stay (hubweb/answer_ops.py, static/js/hub-answers.js, docs/ask-the-hub.md)
  session_lessons  what a finished session taught, offered to its person to keep as a memory or in a skill (hub 1.253.0, docs/lessons.md): by a press, by
                   itself where they switched it on, or by an agent (suggest_keep); nothing is kept without them
  project_ready    what helps an agent find its way in a project, and what is missing (hub 1.254.0, docs/ready-for-agents.md), from what the hub holds:
                   no program runs; after the board, the start page, scheduled tests and checks before going live, which it reads
  project_copy     a new project from a revision of another (hub 1.255.0, docs/copy-a-project.md), in one transaction: every table that names a project is
                   either copied or left with a reason, and no limit gets lost
  calendar_feed    what runs next as a calendar feed (hub 1.255.0, docs/week.md): an address a calendar app reads without a sign-in, off until an owner
                   makes it, without names unless they say so (hubweb/calendar_web.py, hubweb/calendar_ops.py)
  plans            what a plan costs a month beside what the same work would have cost by use, per period from its renewal day (hub 1.256.0,
                   docs/does-my-plan-pay-off.md); no figure where too little is known
  cost_stops       a price limit on a board task or item (hub 1.257.0, docs/stop-at-a-price.md): what its runs use is counted while they work, and at the
                   limit the agent is stopped and the task needs a person; nothing unfinished goes in by itself
  circles          a run that repeats itself without getting anywhere (hub 1.267.0, docs/going-in-circles.md): first told, then paused, and its owner says how it
                   goes on
  wake_up          a sleeping computer woken when work waits for it (hub 1.258.0, docs/other-computers.md): by another of its person's computers on the
                   same network, only where both were switched on at the computer itself (hubweb/wake_ops.py, client/aihubclient/wake.py)
  people_tasks     tasks for people (hub 1.259.0, docs/tasks-for-people.md): yours, somebody's on this hub or somebody's without an account, with reminders, and
                   agent work that waits for them; no key and no model reads them (hubweb/people_ops.py)
  outside          Start from outside (hub 1.261.0, docs/start-from-outside.md): an address a script or another service calls to start work an owner wrote;
                   each start waits for a yes, and the words that come are quoted data (hubweb/outside_web.py, hubweb/outside_ops.py)
  agent_rules      Rules for agents (hub 1.263.0, docs/project-decisions.md): the packet of decision_memory.py wherever an agent begins: brief_me, project_state,
                   start_page, project_rules, and the prompt of a quick task, conversation or routine of a project
  review_words     which sentences of a person's review read like a rule (hub 1.263.0, docs/lessons.md), decided without a model
  board_plans      Look at the plan first (hub 1.264.0, docs/agent-board.md): the leader's tasks for an item wait for a person, who corrects them, before any reaches
                   the board (hubweb/plan_ops.py)
  board_assumed    what a worker took for granted (hub 1.264.0, docs/agent-board.md), with Right, Wrong and Keep as a rule
  approvals_many   several lessons, suggestions and memory changes decided at once (hub 1.263.0), each by the function that decides one
  local_undo       Undo on a computer (hub 1.266.0, docs/undo-on-a-computer.md): which moments of project folders a computer keeps for itself, as times and
                   counts without a name, and a person's requests to bring one back (hubweb/local_undo_ops.py, client/aihubclient/undo.py)
  thinking         how hard agents think, by kind of work (hub 1.268.0, docs/how-hard-agents-think.md): a step from low to highest per kind, roster entry or
                   task, given to the computer with the hand-off, what it really ran at, and what each step cost (hubweb/thinking_ops.py)
  open_doors       what is open to the outside (hub 1.270.0, docs/open-to-the-outside.md): every share link, page, address, key and service that lets somebody in, read
                   from where each is kept, with its last use, its end and how it is closed (hubweb/open_ops.py); it keeps nothing itself
  take_out         Take this work back out (hub 1.271.0, docs/take-work-back-out.md): what one task, item or revision changed goes and what came later stays, as a
                   proposed change (hubweb/take_out_ops.py)
  new_packages, package_lists, known_packages
                   New packages (hub 1.272.0, docs/new-packages.md): a package that a change adds is looked at before it comes in, a check before going live;
                   package_lists reads what a project's files name, known_packages finds a name that looks like a well known one, dep_remote.dep_facts asks the
                   public lists (hubweb/new_packages_ops.py)
  look_limit       Waiting for you: at most N (hub 1.273.0, docs/waiting-for-you.md): while that many things of a project wait for a person, agents start nothing
                   new there; and Send it now for one task (hubweb/look_ops.py)
  plan_room        When there is room (hub 1.274.0, docs/when-there-is-room.md): marked tasks and routines go out only when a plan would otherwise lose its
                   allowance: enough is left and it resets soon (hubweb/room_ops.py)
  read_sets        reading in sets (hub 1.275.0): stands in for the connection while a page of the board or the Work Log is read, so small questions about each
                   task are asked once for all of them
  work_sum         what the Work Log keeps of each finished task (hub 1.275.0, docs/work-log.md), when a kept row counts, and how the rows are made
  person_steps     people as a step (hub 1.276.0, docs/recipes.md): a flow's step that a person does, and a rule that gives a person a task; each a task of people_tasks
  self_runs        everything that runs by itself (hub 1.276.0, docs/runs-by-itself.md): flows, routines, rules, addresses, tests, checks and repeating work, each with its last
                   run and its next, read from where each is kept (hubweb/self_ops.py); it keeps nothing itself
  unsaved          Not saved yet (hub 1.277.0, docs/not-saved-yet.md): how many files of a project's folder on a computer are not on the hub, as counts and
                   times without a name, and Save it now (hubweb/unsaved_ops.py, client/aihubclient/unsaved.py)
  app_errors       New errors after a deploy (hub 1.278.0, docs/new-errors-after-a-deploy.md): what the log of an app that a computer deploys says since a
                   revision and did not before, its states, one alert and a draft for the board (hubweb/app_error_ops.py, client/aihubclient/app_errors.py)
  break_in         Break-in test (hub 1.325.0, docs/break-in-test.md): an agent attacks a sealed copy of a project's own app on one of the owner's computers; runs, the
                   limit in dollars, holes with a proof that is sent again after the fix (hubweb/break_in_ops.py, client/aihubclient/break_in.py)
  talk_find        Find a conversation (hub 1.280.0, docs/find-a-conversation.md): which computers one may search; the search itself is in memory alone (hubweb/find_line.py)
  talk_sessions    Conversations that began at a computer, in Talk (hub 1.337.0, docs/talk-with-an-agent.md): whose they are, which one a conversation of Talk goes on
                   in, the closed ones and which saves were from one; what was said is in memory alone (hubweb/talk_line.py, session_ops.py)
  quick_notes      Quick notes (hub 1.292.0, docs/quick-notes.md): a thought, a link or a picture a person keeps before they know where it belongs, theirs alone, and what
                   each became (hubweb/note_ops.py); its files are rows of ask_files
  tool_list        Tools and permissions (hub 1.279.0, docs/tools-and-permissions.md): one list of tool servers and rules for the agents on the owner's computers,
                   its versions, and how it stands on each computer; applied only after a yes there (hubweb/tool_ops.py, client/aihubclient/tool_list.py)
  file_lines       Why is this line here (hub 1.293.0, docs/who-wrote-this.md): for each line of a text file the revision that last wrote it, who saved that and
                   what was asked, worked out from the file's versions when somebody asks; it keeps nothing itself
  project_groups   Projects in groups (hub 1.295.0, docs/projects-in-groups.md): a project's group, colour and mark, several at once, and suggestions by rules
                   (hubweb/project_group_ops.py)
  day_by_day       Day by day (hub 1.296.0, docs/day-by-day.md): what happened across the projects on a day or in a week, and how much on each day of a year (hubweb/day_ops.py);
                   it keeps nothing itself
  write_ups        Write it up (hub 1.297.0, docs/write-it-up.md): facts of a project's history that a person ticks, and a text for a CV, a portfolio, a status update,
                   a handover or a talk that a chosen writer makes from exactly those (hubweb/write_ops.py); write_ups_store keeps the last drafts
  project_lead     Project lead (hub 1.320.0, docs/project-lead.md): one lasting chat per project that puts work on the board, looks at what comes back and asks a person
                   only what is theirs to decide, within a weekly limit in dollars (hubweb/lead_ops.py); off by default. lead_store keeps what it knows
  bring_work       Bring your work over (hub 1.331.0, docs/bring-your-work.md): things from a Notion or Trello export, a table or a pasted list as quick notes and paused
                   tasks, never twice, and one import out again (hubweb/bring_work_ops.py, static/js/bring-work.js, bring-work-read.js)
  first_plans      Say what you want to make (hub 1.331.0, docs/say-what-you-want.md): a few questions, a short plan to correct, then a project whose first work stands on the
                   board under one price limit (hubweb/first_plan_ops.py); first_plans_store keeps what was asked
  file_moves       Moved files (hub 1.299.0, docs/file-editor.md): where a file came from, worked out from the files a revision added and took away, and which files
                   name a file; it keeps nothing itself (hubweb/manage_ops.py, static/js/file-manage.js)
  find_files       Find anything, replace everywhere (hub 1.300.0, docs/find-and-replace.md): files by name in every project, exact text in one project and the edits that
                   replace it, the hub's search with filters, which remembered places are still there (hubweb/find_file_ops.py); reads only, it keeps nothing
  my_words         My words (hub 1.305.0, docs/my-words.md): short texts a person keeps under a name and puts into a box by typing /, theirs alone, and copies of a
                   request's files for Use again (hubweb/words_ops.py)
  app_tester       The app tester (hub 1.322.0, docs/app-tester.md): runs in which an agent uses a private copy of a project's app as a person would, with their
                   limits and what they used, and the faults it put on the board (hubweb/tester_ops.py, client/aihubclient/app_tester.py)
  experiments      Experiments (hub 1.324.0, docs/experiments.md): one question, many settings, run several times. experiments is the plan, experiment_runs sends the runs
                   and takes what comes back, experiment_stats does the arithmetic, experiment_results makes tables and files (hubweb/experiment_ops.py);
                   experiments_store keeps them
  project_bin      The bin (hub 1.328.0, docs/project-bin.md): deleted projects kept for 30 days with everything the delete took, brought back or removed for good

Importing a module runs its schema statements, in the same order the single-file store ran them.
"""
