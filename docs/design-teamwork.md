# Teamwork: file versions, partial sync, locks, an agent scratchpad and more than one user

Design only, 2026-12-02 (Claude Duet cloud, for Erek). Nothing here is built yet; hub 1.28.0, project revision 206 when written. Four subtasks build it, in the order given under "Save order". Each subtask updates the Status section at the end.

## Why

Today a save writes a whole new project revision. A save made on an older revision is refused (patch_files, checkpoint) or merged on the computer (`aihub.py sync`, merge3). That works for one person with a few agents, but:
- two agents on the same project keep refusing each other and re-reading everything;
- nobody can say "I am changing this file, or this part of it, keep off for 20 minutes";
- agents can't tell each other what they are about to touch, or check that their change won't collide with someone else's;
- every key belongs to the owner, so a second person can only get a key that looks like the owner.

Goals:
1. Per-file versions, and moving one file or part of one file instead of a whole project, so agents push and pull faster.
2. Locks on files, and optionally on a section of a file, showing who holds each one.
3. A scratchpad per project where agents post what they intend and check for interference before saving.
4. More than one user: a single-user mode as simple as today, and a multi-user mode with more controls.

Rules this design keeps:
- New tables only; never new columns on `projects` or `checkpoints`, so a rollback stays safe. An older hub simply ignores the new tables.
- Off or harmless by default. A newly installed hub is single-user, locks warn instead of block, and nothing names any particular computer or person: each owner sets up their own hub.
- Single-user mode shows no people, roles or members. It still gets the time-saving parts (versions, partial sync, merged saves, locks, scratchpad) with a short list of settings.
- One place in the save path for every check, so later subtasks register into it instead of editing the save code again.

## Recommendation on section locks

Lock whole files by default and offer section locks as an option. As an option they are not too granular; as the default they would be, for three reasons:
- Most collisions disappear without any lock once the hub merges saves line by line (subtask 1): two agents editing different parts of hubweb/operations.py both succeed. Locks are for what a merge can't settle: the same lines, a rewrite of a whole file, binary files.
- Agents rarely stay inside the lines they planned. A change to one function also adds an import at the top or a helper below. So a section lock only blocks others inside the section; edits elsewhere in the file are allowed as long as nobody else holds those lines.
- Line numbers move as others save. The hub keeps each section on its text by re-anchoring it on every save (subtask 2). That's worth it only in big files many agents edit at once.

So whole-file locks are the normal tool, and section locks are for big shared files such as AI_CONTEXT.md, docs/design.md, hubweb/operations.py, hubweb/mcp_tools.py and static/js/settings-page.js. In Markdown files a section can be named by its heading instead of line numbers.

## Shared pieces (subtask 1 builds them; later subtasks only add to them)

### Holder: who is doing something
`hubstore/holders.py`: `holder(device_id, session='', agent='')` returns `{key, label, session, agent, user}` (user stays None until subtask 4). Every new feature records a holder.

The session matters because one key is often shared by many agents at once: every Claude Duet thread uses the same OAuth connector key, and one computer key serves every agent on that computer. The session is the same string agents already send to `agent_status`.

Matching rule, used by locks and the scratchpad: two holders are the same when key and session match. A call from the same key with no session counts as the same holder, with a warning, because older clients and agents send none. In multi-user mode the owner can require a session.

### Save checks and save hooks
`hubstore/save_hooks.py` holds two lists:
- `register_check(fn)`: `fn(c, project_id, base_manifest, new_manifest, holder, settings)` runs before a save is written. It returns warnings or raises `Refused(message, details)`. Locks (subtask 2) register here.
- `register_after(fn)`: `fn(c, project_id, revision, old_manifest, new_manifest, holder)` runs in the same transaction right after the revision is written. File versions (1), section re-anchoring (2) and closing intents (3) register here.

`hubstore/revisions.py` calls both from `_commit`, which already serves checkpoint, patch_files and restore_revision, so every way of saving is covered. `_commit` gains one keyword argument, `holder=None`, so old callers keep working. A save's answer gains `warnings` when a check warned.

### Teamwork settings
`hubstore/teamwork.py`: `meta('teamwork')` JSON over a DEFAULTS overlay, with CHOICES and a `_checked` validator, the same pattern as the access settings in hubstore/policy.py. Defaults depend on the hub mode (single or multi); an owner's own choice always wins over a default. Ops: `teamwork_settings` (effective values, for any key) and `teamwork_settings_set` (portal only, audit-logged). Each subtask adds its keys.

Portal: a Teamwork tab on the Settings page (`SETTINGS_TABS` in static/js/settings-page.js), made by subtask 1 with one panel per subtask after it.

### A `session` argument on saves
patch_files, checkpoint, restore_revision and upload_part (MCP tools and RPC ops) gain an optional `session`. Callers that don't send one keep working.

### Agent instructions and the brief
- The AI Hub MCP server instructions and the agent kit's rules (release/template/builtin/agent-kit/rules/ai-hub-rules.md) get one or two sentences per subtask on when to use the new tools.
- A `teamwork` brief source (`briefing.register_source`), added by subtask 2 and extended by 3, lists active locks and open intents, so an agent sees them in its first `brief_me`.

## Data model (all new tables)

`file_versions` (subtask 1)
- project, path, revision, hash (empty when deleted), size, op (add, change or delete), key, session, created
- Primary key (project, path, revision); index (project, revision).
- One row per file a revision changed, written by a save hook.
- Backfilled from saved manifests in the background on first start, and again whenever the hub finds a gap (for example after a rollback and saves on the older hub). `meta('file_versions_backfill')` remembers how far each project got. Pruned revisions have no manifest, so the backfill compares the nearest revisions that do.

`locks` (subtask 2)
- id (`lk_...`), project, path (a file, or a folder ending in `/`), kind (file or section)
- Sections: start_line, end_line (1-based, inclusive), heading (when taken by heading), anchor_revision, anchor_hash (hash of the locked lines when taken)
- Holder: key, key_label, session, agent, user; note
- acquired, expires, renewed, state (active, released, expired, broken or lost), ended, ended_by
- Index (project, state, path). Ended locks are kept 7 days for the Locks panel, then deleted.

`scratch` (subtask 3)
- id (`sp_...`), project, kind (intent, note, question, answer or done), reply_to
- Author: key, key_label, session, agent, user
- paths (JSON list of `{path, start_line?, end_line?}`), base_revision, text (at most 4 KB)
- created, expires, closed, closed_by
- Index (project, created).

`users`, `token_users`, `project_members` (subtask 4)
- users: id (`u_...`), name, role (owner, maintainer, member or viewer), disabled, created, note
- token_users: token (primary key), user. A key with no row is the owner's.
- project_members: project, user, role (maintainer, member or viewer), added; primary key (project, user)

Settings live in `meta('teamwork')`, not a table.

## Subtask 1: per-file versions and partial file sync

Builds:
- The shared pieces above: holders.py, save_hooks.py and its call from `_commit`, teamwork.py, the Teamwork tab, the `session` argument.
- The `file_versions` table, its save hook and the backfill.
- Reading part of a file, and only what changed.
- Merging, on the hub, a save made on an older revision.
- Client (optional, same subtask or a follow-up): `aihub.py pull` and `sync` fetch changed text files as diffs instead of whole files.

Tools and ops (MCP tool and RPC op of the same name; the read ones work for any key that can read the project):
- `read_file` gains `start_line` and `line_count`: just those lines, plus `total_lines`, the whole file's `hash` and the `revision`. Binary files already resume with an HTTP Range on the blob download.
- `file_history(project_id, path, limit=50)`: the revisions that changed this file, newest first, with op, hash, size, time, the save's summary and who saved it (key label, session, agent; the person in multi-user mode).
- `file_versions(project_id, paths=[], revision=None)`: for each path its hash and the revision that last changed it. A cheap "did anything I care about change?".
- `changes_since(project_id, since_revision, paths=[], max_bytes=1 MiB)`: what changed since a revision, per file: op, old and new hash, and a unified diff (whole text for a new file; `binary: true` and the hash for binary files). `truncated` lists the paths left out when it passes max_bytes. Built on the existing `_file_diff`.
- `patch_files` and `checkpoint` gain `merge` (default false). With `merge=true` a stale base_revision is no longer refused outright:
  - files nobody changed since the base save as usual;
  - an `{old, new}` edit applies when `old` still occurs exactly once in the current text;
  - a `{diff}` edit applies when its hunks still match the current text (moved lines are fine, changed context is not);
  - a `{content}` edit, or a changed file in a checkpoint, is merged three ways (base, current, new) by lines, and succeeds when the two changes don't touch the same lines;
  - `{delete}`, `{hash}` (binary or stored in parts) and anything overlapping are refused;
  - all or nothing: if any file can't be merged, nothing is saved, and the answer lists each conflict with the current hash so the caller re-reads and redoes just those files;
  - the answer adds `merged_over` (the revisions saved since the base) and `others_changed` (paths others changed that this save didn't touch, to pull with `changes_since`);
  - `dry_run=true` with `merge=true` says whether it would merge cleanly, without saving.

Setting (both modes): Merge saves made on an older revision: Allow (default) or Never.

Portal: a History link on each file in the Files view (static/js/files.js), using `file_history`.

Why first: it adds the save hooks, holders and settings every later subtask uses, and `file_versions` is what locks need to re-anchor sections and what the scratchpad needs to answer "what changed since my base".

## Subtask 2: file and section locks, with holders

Builds: the `locks` table, the lock check registered in save_hooks, section re-anchoring registered as an after-save hook, the tools, the Locks panel, the settings and two alerts.

Tools and ops:
- `lock_files(project_id, locks=[{path, start_line?, end_line?, heading?, note?}], minutes=15, session, agent, wait_seconds=0)`: all or nothing. Returns lock ids and expiry, or, for each lock it couldn't take, who holds the one in the way, its note and when it expires. `wait_seconds` (0 to 45) keeps trying, like `deploy_status`. Taking a lock you already hold renews it. A path that doesn't exist yet can be locked, to claim a new file. A path ending in `/` locks every file under that folder (whole files only).
- `unlock_files(project_id, lock_ids=[] or paths=[], session)`: releases your own locks.
- `locks_list(project_id, include_ended=false)`: locks with holder, range, note and expiry.
- `lock_break(project_id, lock_id, reason)`: the portal owner, and in multi-user mode the project's maintainers. Audit-logged.
- Taking a lock needs write access to the project; read-only keys can only list. Restricted keys and protected projects follow the same rules as saving.

Leases: 15 minutes by default, 120 at most (settings). A save by the holder that touches a locked file renews it. A lock ends when released, when it expires, when it is broken, or (setting, on by default) when its holder reports `stopped` to `agent_status` with the same session. A handoff doesn't carry locks; whoever picks it up takes their own.

Sections:
- By line range, or in Markdown by `heading`: that heading's line through the line before the next heading of the same or higher level.
- Each section remembers the revision and text it was taken on. When a save changes the file, the after-save hook maps the range through the line changes (difflib opcodes), so it keeps covering the same text. If a save removes every line of it, the lock becomes `lost` and its holder is told on their next call.

The check on each save looks only at files whose hash changes and only at locks held by someone else:
- a whole-file or folder lock: any change to the file touches it;
- a section lock: a changed or deleted line inside the section, or a line inserted strictly inside it, touches it; changes elsewhere in the file don't;
- deleting or renaming a file touches every lock on it.

What happens then is the Locks setting: Off (no locks at all), Warn (the save goes through and its answer lists whose locks it touched; the single-user default) or Enforce (the save is refused with the holder, note and expiry; the multi-user default). The portal owner can always save, with the warning.

Portal:
- Files view: a lock badge on locked files, with holder and expiry.
- Project Settings tab: a Locks panel with active and recently ended locks and a Break button.
- Agents now: how many locks each agent session holds.
- Alerts (hubstore/notify_events.py): "a save was refused because of a lock" and "a lock was broken", both off by default.

Settings: Locks Off, Warn or Enforce; default lock length; longest lock; release locks when an agent stops.

Client: `aihub.py lock <path>[:start-end] [--minutes N] [--note ...]`, `aihub.py unlock`, `aihub.py locks`; a push names the locked paths and their holders.

## Subtask 3: agent scratchpad and interference check

Builds: the `scratch` table and tools, `check_interference`, closing intents on save, the scratchpad part of the teamwork brief source, and the agent-kit lines.

The scratchpad is a short-lived message board per project, not project files: it isn't in revisions, ZIP downloads or release packages (it is private history), only in the hub's database backups.

Tools and ops:
- `scratchpad_post(project_id, kind, text, paths=[], base_revision?, reply_to?, minutes?, session, agent)`. Kinds:
  - intent: "I'm about to change these paths (or lines) on top of revision N". Expires (60 minutes by default) and closes itself when its author saves a revision touching those paths, posts done, or stops.
  - note, question, answer: free text; an answer replies to a question.
  - done: closes the author's open intents and says what was saved.
- `scratchpad_read(project_id, since?, open_only=false, limit=50)`.
- `check_interference(project_id, base_revision, paths=[] or edits=[], session)`, the "will my change collide?" check. It answers with:
  - changed_since_base: for each path, the revisions saved since base_revision and who saved them (from file_versions);
  - locks: other holders' locks that overlap;
  - intents: other holders' open intents that overlap;
  - with `edits` (patch_files format): a dry-run merge onto the current revision (subtask 1), saying whether it would merge cleanly and where it wouldn't;
  - verdict: clear, changed (but merges cleanly) or conflict.

Settings: Scratchpad On (default) or Off; keep entries for N days (7 by default).

Limits: 4 KB per entry, 1,000 entries per project (oldest closed ones go first), 50 open intents per holder.

Agent instructions (MCP instructions and agent kit): in a project other agents may be changing, post an intent and call `check_interference` before saving, lock big shared files you are about to rewrite, and post done when finished.

## Subtask 4: more than one user, and single or multi-user settings

Builds: `users`, `token_users` and `project_members`; the mode switch; the access check; attribution; the People tab and the project Members panel; the multi-user settings.

Modes (Settings, Teamwork, Hub mode):
- Single-user (default): today's hub. Every key is the owner's; no People tab, members or roles. The Teamwork settings are the short list: merge saves, locks (Warn), lock lengths, release locks when an agent stops, scratchpad on or off and how long to keep it.
- Multi-user: all of that, plus:
  - People (Settings, People tab): add a person with a role, disable them, see and revoke their keys.
  - Keys: each new key, device sign-in approval and enrollment asks which person it is for (the owner by default). Existing keys stay the owner's.
  - Project members (project Settings tab, Members panel): who can see or change the project, and with which role. A project with no members stays owner-only.
  - Locks default to Enforce.
  - Require a lock to save (off by default; when on, saving a file needs the saver's own lock on it).
  - Who may break locks: owner only, or project maintainers too.
  - Require a session on saves (on by default).
  - Who can read the scratchpad: project members (default) or anyone who can read the project.
  - Attribution: History, file history, Locks, the scratchpad and Agents now show the person's name.

Roles:
- owner: everything. The portal owner; one per hub.
- maintainer: change member projects, break locks in them, manage their members.
- member: read and change member projects, take locks, post.
- viewer: read member projects and their scratchpad.

Access: `access.authorize` gets one more check, in multi-user mode only and only for keys tied to someone other than the owner: the person must be enabled and a member of the project with a role that allows the op. The key's own limits (read-only, restricted and grants, no-publish, expiry, protected projects) still apply on top, and both must allow it. Keys with no person behave exactly as today.

Switching back to single-user: the portal lists the other people's keys that would stop working and disables them. People and memberships are kept, so switching back to multi-user restores them.

Audit log: adding, changing and disabling people, membership changes and mode switches.

Not in these four (a follow-up): other people signing in to the portal, or connecting their own Claude Duet over OAuth. Both sign-ins are owner-only today, so in multi-user mode other people work through keys the owner issues (computer keys, or device sign-in the owner approves).

## Settings at a glance

| Setting | Single-user | Multi-user | Subtask |
|---|---|---|---|
| Hub mode | Single (default) | Multi | 4 |
| Merge saves made on an older revision | Allow or Never | Allow or Never | 1 |
| Locks | Warn (default), Off, Enforce | Enforce (default), Warn, Off | 2 (multi default: 4) |
| Default and longest lock | 15 and 120 minutes | same | 2 |
| Release locks when an agent stops | On | On | 2 |
| Scratchpad, and how long to keep it | On, 7 days | same | 3 |
| Require a lock to save | not shown | Off (default) or On | 4 |
| Who may break locks | owner | owner, or project maintainers too | 4 |
| Require a session on saves | not shown | On (default) or Off | 4 |
| Who can read the scratchpad | not shown | project members or anyone who can read the project | 4 |
| People, roles, project members | not shown | shown | 4 |

## Save order, and how the subtasks avoid conflicts

Order: 1, then 2, then 3, then 4.

Every subtask:
- May build at any time once subtask 1 is live, but saves only after the previous subtask's last save is live (`deploy_status`: live).
- Right before each save, reads the latest revision and its summary. If the latest save says "part N of M" and isn't the last part, waits. Bases every save on the latest revision; if the hub refuses a stale base, re-reads and redoes, never forces.
- Runs the full tests before saving (the deploy gate runs them again) and bumps the hub's minor version (1.29.0, 1.30.0, 1.31.0 and 1.32.0 if nothing else saves in between, otherwise the next free one).
- Adds its own test cases (hub_tests/teamwork_versions_cases.py, teamwork_locks_cases.py, teamwork_scratch_cases.py, teamwork_users_cases.py) and its own note (docs/pending/ai-context-teamwork-<part>.md), and updates the Status section below. None edits AI_CONTEXT.md directly; it is over its 8 KB limit and the note merge handles it.
- Puts new code in new modules (hubstore/file_versions.py, locks.py, scratch.py, users.py and their hubweb parts), added to store.py's MODULES and the map in hubstore/__init__.py, which stays import-free.

Only subtask 1 edits hubstore/revisions.py and hubstore/patches.py; the others register in save_hooks instead.

Files more than one subtask touches, each with a small addition, in order:

| File | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| hubstore/db.py | file_versions | locks | scratch | users, token_users, project_members |
| hubstore/teamwork.py | creates it, merge setting | lock settings | scratchpad settings | mode, multi-user settings and defaults |
| hubstore/holders.py | creates it | | | the person behind a key |
| hubstore/access.py | new ops in READ_OPS and WRITES | same | same | the member check |
| hubweb/operations.py, hubweb/mcp_tools.py | version tools | lock tools | scratchpad tools | people and member ops |
| static/js/settings-page.js | Teamwork tab | lock settings | scratchpad settings | People tab, Members panel |
| static/js/files.js | History link | lock badge | | |
| MCP instructions, agent-kit rules | one line | one line | two lines | |
| store.py, hubstore/__init__.py | one module | one module | one module | one module |

Subtask 4 also touches key creation (hubstore/tokens.py), device sign-in approval (hubweb/device_signin.py) and enrollment, to ask which person a new key is for.

Fastest path: subtask 1 alone; then 2 and 3 built side by side, 2 saving first and 3 rebasing on it; 4 built alongside 3 and saved last.

## What each subtask's tests cover

1. file_versions written on every way of saving and backfilled (including after a gap); read_file ranges; changes_since diffs and truncation; merges that are clean, overlapping, binary, deleted, refused as a whole, and dry runs; callers with no session or merge behave as before.
2. Whole-file, folder and section locks; heading sections; re-anchoring through lines inserted and deleted above, inside and below; lost sections; Off, Warn and Enforce; the same key with and without a session; expiry and renewal; release when an agent stops; breaking and the audit log; read-only and restricted keys.
3. Intents opening and closing on a save, on done, on stop and on expiry; check_interference with paths and with edits; limits and retention; the scratchpad stays out of ZIP downloads and release packages.
4. Single-user mode unchanged (the existing suite passes untouched); each role allows and refuses the right ops; disabled people; key limits still apply on top; switching back to single-user disables others' keys; attribution.

## Status

- 2026-12-02: design written (this file). Subtasks 1 to 4 not started.
- 2026-12-02: subtask 1 built and saved (hub 1.29.0, revisions 211 to 213): holders, save checks and hooks, teamwork settings with the Teamwork tab, the session argument, file_versions with its hook and backfill, read_file line ranges, file_history, file_versions, changes_since, merged saves (merge=true on patch_files and checkpoint) and the History button on files. Not done: the client's pull and sync still fetch whole files (a follow-up). Notes: docs/pending/ai-context-teamwork-versions.md. Subtasks 2 to 4 not started.
- 2026-12-02: subtask 2 built and saved (hub 1.30.0): the locks table, lock_files, unlock_files, locks_list (MCP and RPC) and lock_break (portal, audit-logged); whole files, folders and sections by lines or Markdown heading, moved with their text on every save; Off, Warn (single-user default) or Enforce (multi-user default), with the portal owner's and the hub's own saves only warned; expiry, renewal and release when an agent reports stopped; lock settings in the Teamwork tab, lock badges in Files, a Locks panel with Break in each project's Settings tab, lock counts in Agents now, a Teamwork section in brief_me and two opt-in alerts. Not done: the client's `aihub.py lock`, `unlock` and `locks` commands (agents on computers reach the lock tools through `aihub.py mcp`, which passes every hub tool through). Notes: docs/pending/ai-context-teamwork-locks.md. Subtasks 3 and 4 not started.
- 2026-12-02: subtask 3 built and saved (hub 1.31.0): the scratch table, scratchpad_post, scratchpad_read and check_interference (MCP and RPC) and scratchpad_close (portal, audit-logged); intents on files, folders and lines (moved with their text) that close on their author's save, done, stop or expiry; notes, questions and answers; a save warning when a save changes what someone else's open intent covers (setting intent_saves); check_interference with paths or patch_files edits (changes since the base and who made them, others' locks and intents, a dry-run merge, and a verdict); scratchpad settings in the Teamwork tab, an Agent scratchpad panel in each project's Settings tab, open intents in Agents now and brief_me, and agent-kit rule 13. Not done: client commands for the scratchpad (agents on computers reach the tools through `aihub.py mcp`). Notes: docs/pending/ai-context-teamwork-scratchpad.md. Subtask 4 not started.
- 2026-12-03: subtask 4 built and saved (hub 1.32.0): users, token_users and project_members; the hub mode switch (Settings, Teamwork, Hub mode; going back to one person lists the other people's keys and turns them off until switching back, keeping people and memberships); the access check for other people's keys (membership, the lower of hub and project role, disabled people, key limits still on top; lists filtered to their projects and their own computers); attribution as "Name (key label)" in History, file history, locks, the scratchpad, held deploys, the audit log and Agents now; the People tab, each project's Members panel, a "Whose key" picker on device sign-in and the key ZIP, people on key rows; the multi-user settings (require a lock to save, who may break locks, require a session on saves, who reads the scratchpad) plus two the design did not list: work goes only between one person's own keys, and people_deploys (a person's save waits for the owner before a computer that is not theirs deploys it). Changes from the design: "who can read the scratchpad" became every member or members who can change the project (anyone who can read a project is a member here); "require a session" tells another person's agents and client pushes apart (a save with another or no session is not the lock's holder) rather than refusing saves without one, so people's `aihub.py push` keeps working; lock_break is now also a tool, for project maintainers when the owner allows it. Not done: other people signing in to the portal or connecting Claude Duet over OAuth (follow-up, as planned); enrollment asks no person (it makes no key). Notes: docs/pending/ai-context-teamwork-users.md. All four subtasks are built.
- 2026-12-04: two-person trial (hub 1.58.0, client aihub-1.25.0). A test person and the owner on two simulated computers, each running the real client and its Stop hook against a copy of the hub: multi-user mode, a person with a key and project membership, whole-file and section locks on Enforce with their holders, merged saves and a real conflict, intents closing on stop, check_interference, brief_me, per-file versions, access limits (other projects, handoffs to the owner's computers), people_deploys approved and pulled by a real home agent, Agents now attribution, lock breaking, require_lock, switching to one person and back, disabling the person and revoking the key. Fixed: a refused save (Conflict or Locked) left `.aihub/pending.json`, so push, sync and pull refused once anyone else saved (the client now drops it and clears old leftovers); the Stop hook used a plain push, so a turn's work was lost to a newer save (it now merges first); a held deploy named only its newest saver (now everyone whose saves it would send); the approval message pointed to an old place; a refusal did not say when a hub-wide role caps a project role. Tests: hub_tests/teamwork_trial_cases.py. Not tried: real people on their own computers, and the teamwork panels in a real browser. Notes: docs/pending/ai-context-teamwork-trial.md.
- 2026-12-07: the client commands both subtasks left for later (hub 1.69.0, client aihub-1.30.0): `aihub.py lock`, `unlock`, `locks` and `scratchpad` (read, intent, note, question, answer, done, check) in client/aihubclient/teamwork.py, over the hub's own lock and scratchpad calls, so its settings and permissions apply; a push prints the save's warnings, which name the locks it touched and their holders. Notes: docs/pending/terminal-locks-scratchpad-1.69.0.md.
