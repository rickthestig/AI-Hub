"""The AI Hub store, one module per area. Use it through store.py (`import store`), which imports the modules and re-exports everything.

Importing this package on its own does nothing, on purpose: `unittest discover` imports every package it walks past before
it loads test_hub.py, and the store must not open its database before the tests point AI_DATA at a temporary folder.

Module map, in import order (each imports only modules above it, so there are no import cycles):
  settings   tunables and limits, read once from AI_* environment variables
  db         SQLite connection and the core schema
  formats    pure value helpers (paths, trimming, checkpoint briefs, client info)
  lookups    small single-row lookups shared by the areas below
  identity   the hub's name, public address (PUBLIC_ORIGIN) and sidebar links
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
  revisions  checkpoints, diffs, restore, prune, archive, delete; merging a save made on an older revision
  textpatch  apply exact replacements and unified diffs to one file's text (pure)
  patches    patch_files: save a revision that changes part of some files (merge=true merges onto a newer revision)
  chunks     upload_part: one file sent in pieces over MCP
  file_versions  per-file versions: which revisions changed each file, its backfill, file_history, file_versions, changes_since
  memory     project and hub-wide memories
  users      other people on a multi-user hub: people and roles, which person each key belongs to, project members, the hub mode switch,
             the member check access.authorize adds, and the require-a-lock save check (docs/design-teamwork.md, subtask 4)
  access     protected projects, restricted keys, authorize() (with the member check from users)
  backups    verified database backups
  offsite_targets  where off-disk copies go: a folder on another disk, a storage bucket (offsite_bucket.py, S3 signing) or a computer
  offsite    off-disk backup copies: owner settings, encrypted copies (offsite_crypt.py, also used by deploy/restore_backup.py), restore drill
  offsite_pull  the computer side of off-disk copies: the one computer the owner picked fetches each copy and reports its checksum
  alerts     what needs the owner's attention
  status     health, disk use, hub status
  modes      per-computer handoff and launch modes
  tokens     client keys
  activity   usage reports, admin audit log, retention
  computers  computers, enrollment, home devices
  agent_status  what each agent is doing now (working, asking, stopped)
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

Importing a module runs its schema statements, in the same order the single-file store ran them.
"""
