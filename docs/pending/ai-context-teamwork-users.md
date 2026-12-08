# Teamwork subtask 4: more than one person, and single or multi-user settings (pending merge into AI_CONTEXT.md and docs/design.md)

Asked by Erek on 2026-12-02: multiple user capabilities, with different options for a one-person and a multi-user hub ("multiuser would need
more controls than single user"), so that whoever downloads the hub controls which computers and agents can touch the code.
Design: docs/design-teamwork.md (subtask 4 of 4). Hub 1.32.0.

- New module hubstore/users.py, in store.MODULES after memory and before access (access imports its gate). New tables (hubstore/db.py):
  `users` (id u_..., name unique without case, role maintainer|member|viewer, disabled time, created, note), `token_users` (token -> user;
  a key with no row is the owner's; 'req:<device hash>' rows hold the person chosen at device sign-in until the key is issued) and
  `project_members` (project, user, role, added). The owner has no row: one per hub, the portal's owner.
- Mode: meta 'teamwork' {"mode": "multi"}; set only by `hub_mode_set(mode, confirm)` (ADMIN, own audit entry, UNAUDITED in operations).
  Going back to single with other people's keys and no confirm changes nothing and lists them (`turned_off`). People, keys, memberships and
  the multi-user settings are kept across switches. lookups._multi_user, _key_person and _teamwork_meta read it without importing teamwork.
- Single-user hub: exactly as before. token_auth turns other people's keys away (403 "This key is X's, and this hub is now a one-person
  hub"), so nothing below runs. teamwork_settings shows no multi-only keys and teamwork_settings_set refuses them.
- Multi-user settings (hubstore/teamwork.py MULTI_ONLY, defaults merged into TEAMWORK_DEFAULTS['multi']; locks default to enforce there):
  require_lock off|on (save check users._require_lock: every changed file needs a lock its saver holds; the portal and the hub's own saves
  exempt), lock_break_by owner|maintainers, require_session on|off (holders: another person's key is `strict`, so a save with a different or
  missing session is not the lock or intent holder; the owner's keys keep the old rule), scratch_read members|editors (the design said
  "anyone who can read the project", which is every member here, so the choice became "viewers too" or "not viewers"), people_deploys
  approve|rule (a person's save queued for a computer that is not theirs is held for the owner, lookups._foreign_work in tasks._queue).
- Access (access.authorize -> users._person_gate, only for another person's key on a multi-user hub): disabled people refused; hub-wide
  ops (create_project, skill_publish, hub-wide memories) need hub role maintainer; any op naming a project (or a handoff, task or deploy log
  of one) needs membership, with the effective role = lower of hub role and membership role: viewer for READ_OPS and project_members,
  maintainer for project_member_set and lock_break, member otherwise; scratch_read editors also refuses viewers scratchpad_read and
  check_interference. The key's own limits (read-only, restricted, no-publish, expiry, protected) still apply. access.scoped filters
  projects to members' projects (_readable), devices_list and computers_list to the person's own keys, alerts to none; a person's new
  project makes them its maintainer.
- Work between people: on a multi-user hub inbox._inbox_check refuses handoffs, prompt handoffs, tasks and routing to another person's key
  or computer ("That receiver is someone else's"); people send only to their own keys. The owner's keys likewise cannot send to people.
- Attribution: holders._key_label is "Name (key label)" for a person's key, so History, file history (`by`), locks, the scratchpad,
  deploys_held (`saved_by`) and the audit log name the person; holders carry `user` (and `person`, `strict` while saving);
  agent_status_list adds `person`.
- Tools: ADMIN people_list, person_add(name, role, note), person_set(id, name, role, disabled, note), hub_mode_set,
  project_member_set (portal). OPS project_members(project_id) and project_member_set(project_id, user, role '' removes) for maintainers'
  keys, and lock_break (now also for maintainers when lock_break_by is maintainers; the owner's keys still break only in the portal). MCP:
  hubweb/mcp_people.py (project_members, project_member_set, lock_break); server._rpc_args names the calling key for all three.
- Keys: tokens_create(label, user), create_device_bundle(label, user), device_code_approve(..., user) tie a new key to a person;
  tokens_list shows user and person; revoking a key drops its row.
- Portal: Settings, Teamwork gains Hub mode (one person or more than one; going back asks to confirm and lists the keys that stop) and
  More than one person (the five settings, Use the defaults), shown only in multi mode. A People tab (settings-page.js tabBar t.show hides
  it on a one-person hub; arrow keys skip hidden tabs) built by static/js/people.js (loaded from files.js; names start with people): add a
  person with a role, change role, disable or enable, revoke their keys, their projects with effective roles. Each project's Settings tab
  gets Members (after Access and limits): add, change role, remove. A "Whose key" picker on device sign-in approval and the key ZIP form;
  key rows in Connections show the person. index.html and classic.html gained a user icon.
- Not done (follow-ups): other people signing in to the portal or connecting their own Claude Duet over OAuth (both stay owner-only:
  people work through keys the owner makes); enrollment asks no person (it adds no key); client commands.
- Tests: hub_tests/teamwork_users_cases.py (single unchanged, mode switch, people and keys, each role, key limits on top, disabled,
  switching back, members, attribution, own-keys-only work, held deploys, require_lock, lock breaking, sessions, scratch_read, RPC,
  device sign-in, portal pieces, MCP mixin). Two subtask-2 tests now expect lock_break as a tool that refuses the owner's keys.
