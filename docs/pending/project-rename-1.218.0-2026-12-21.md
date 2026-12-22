# Rename a project and edit its description, hub 1.218.0 (2026-12-21)

Cause: the owner asked for every feature idea of the quality-of-life audit to be built; this is idea 9 (finding Q-33,
docs/audits/qol-2026-12-21/usability.md). Slug: project-rename. No schema change, no client change.

## What changed

- hubstore/projects.py: `project_rename(project_id, name=None, description=None)` and `_rename_by` (who may, and the name the audit log
  gives them). Leave a field out to keep it. Rules as in `create_project`: the name is text of 1 to 120 characters (the ends are trimmed
  here; `create_project` stores what it is given), the description is kept up to 10,000 characters. Nothing but the two columns of the
  project's row changes: not `updated`, not the revision, so no home sync, deploy or start page revision is set off. The same values
  again change nothing and leave no audit line. Answers the project with `changed` and, for a new name, `was`.
- hubweb/operations.py: registered in OPS (not ADMIN), because a project maintainer's own key must reach it, as with
  `project_member_set`. It is not an MCP tool: nothing in the existing design has agents rename projects, and the store refuses the owner's
  own computers and apps on both kinds of hub.
- server.py: one line in `_rpc_args`, the hub names the caller (`auth`), never the caller.
- hubstore/access.py: `project_rename` is in WRITES, so a read-only key is refused and a protected project needs a key granted to it.
  The member check then asks for a member at least; the store asks for a maintainer and says so in its own words.
- hubstore/admins.py: in ADMIN_ACTOR_OPS, so a co-owner's call carries `_actor` and the audit log names them ("Ann (co-owner)").
- hubweb/audit_web.py: the audit trail's entry keeps the result's `was` (the old name, whole); the new name is already there as the
  argument.
- hubstore/peer_hubs.py `_sync`: a linked hub copies the host project's name on every look, not only when the link is made.
- static/js/project-rename.js (new, loaded after project-tools.js): `prCheck` (the rules, pure), `prMay` (who sees the button), the pop-up
  (`prDialog`, `prOpen`, `prSave`), `prApply` (what changes on screen) and `prSync`, which runs after every `renderDetail` (it wraps
  `window.renderDetail`; detail.js is not edited). static/style.css: one block at the end. static/index.html: the script tag.
- static/js/me.js: `renameTools`, a small form on a person's own page for a maintainer of the opened project (a person who is no hub
  admin never sees the portal).

## Who may

| Caller | One-person hub | Multi-user hub |
|---|---|---|
| The hub's own account, in the portal | yes | yes |
| A co-owner (team sign-in) | no such role | yes, named in the audit log |
| A narrower hub admin (security, people, auditor) | no such role | only as a maintainer of that project, through their own key |
| A person's key or page | their keys do not work at all | a maintainer of that project; a member or viewer is refused |
| The owner's own computers, apps and agents | refused | refused |
| The admin API | not added (see Left out) | not added |

Archive and delete stay the owners' alone, as before; rename follows the wider "manage this project" set that already holds
`project_member_set`.

## Everything that uses a project's name

Searched in hubstore/, hubweb/, server.py, client/ and static/ for every read of `projects.name`, every table with a name column next to
a project, and every place a name is written into a file, a message or another hub.

| Place | Uses | On a rename |
|---|---|---|
| Lists and pages: list_projects, get_project, Home, board, approvals, handoffs, usage and cost, deploy targets, impact map, webhooks list, plugins, trackers, profiles, conversations, key hygiene, legal holds view | the row's name, read each time, by id | Safe as it is |
| Search everything (hubstore/search_all.py) | name, description and id, read each time; no stored index | Safe. The old words still find the project through its id |
| Context index, file search, search by meaning | file contents, memories and skills only; never the project's name | Nothing to re-index |
| Memories | keyed by project id; `project_name` is joined in when listed | Safe |
| Board | tasks hold the project id; a task's prompt gets "Project: name (id)" when it is handed out | New hand-outs use the new name. Prompts already handed out keep the old one: explained |
| Handoffs | hold the id; `project_name` is joined in; the client prints what the hub sends | Safe |
| Client (client/) and folders on computers | a folder is bound by `.aihub/state.json` (the id); the name is only printed | Folder names are the person's own and are not changed: explained in the pop-up and the release notes |
| Agent Kit | computers that did not pin a kit find it by the reserved name (client/aihubclient/kit.py), and the bundled plugin looks for the one protected project with that name (hubstore/plugins.py) | A live project with the reserved name keeps its name (refused, with the reason); a second live one cannot take it, as in create_project; archived projects do not count |
| Git link | repository and branch are set by hand; commit messages come from the saves and the README refresh | Safe. The alert "Send to Git?" names the project fresh |
| Deploy targets and stack names | `stack_for` and the client's `stack_name` use the project id | Safe. The id (and so the stack) still spells the first name: explained |
| Share links | the token maps to the id; the public page prints the row's name | The public page shows the new name at once: said in the release notes |
| Hub-to-hub sharing, host side | the share is by id; the share code carries the name of the moment | Safe. A code made earlier names the old name until the first look |
| Hub-to-hub sharing, guest side | `peer_links.remote_name`, copied when the link was made | Follow-up in this version: `_sync` refreshes it on each look. A guest hub older than 1.218.0 keeps the old one |
| Start page and state page (hubstore/start_page.py, project_state.py) | `# name` as the first line when the page is first written; `# History: name` when the history file is first written | Not rewritten: outside the hub's own part the page is the people's text, and a new revision would set off a sync and a deploy. Explained |
| Starter files from the create form | README.md and AI_CONTEXT.md titles | Files: kept. Explained |
| Exports: project data export, setup package, ZIP | the name of the moment inside; ZIP file names use the id | Safe. Packages already downloaded keep the old name |
| Backups | whole database | Safe. Restoring an older backup brings the older name back, as it does everything else |
| Alerts, webhooks, digests | the name of the moment in each message; webhook project filters hold ids | Safe. Sent messages keep the old name |
| Legal holds | `legal_holds.name` is the name when the hold was placed; the view prefers the live name | Safe. A hold stops deletes, not a rename; the audit log and trail keep the old name |
| Audit log and audit trail | lines written earlier name the project by id | Safe |
| Stage projects (release guard) | a copy called "Stage: name rN" | A copy made earlier keeps its own name |
| Portal state in the browser | pins, order and routes hold ids | Safe |

## Checks

- hub_tests/project_rename_cases.py (new, imported at the end of test_hub.py): 20 cases, all pass here. Rules and their wording against
  create_project, the reserved name, an archived project, the audit log and trail, a one-person hub, every role on a multi-user hub over
  the store and over /api/rpc (maintainer, member, viewer, outsider, the owner's computer, a disabled person, a protected project, a
  read-only key), a co-owner and a narrower admin through team sign-in, a plain maintainer's page session, and the places that follow
  (lists, search, handoffs, memories, brief, state, setup package, share link, a linked hub) or keep the old name (start page, id).
- portal_tests/project_rename_test.js (new): the rules in the pop-up, who sees the button, the two buttons' places, the pop-up's fields,
  focus, refusal kept in the pop-up, what changes on screen, Cancel and Escape, a page without the heading.
- portal_tests/private_names_test.js and `node --check` of both scripts pass.
- The full suite at this commit (cloud copy, 2,329 tests): the 9 failures and 15 errors this copy always shows, and one more error,
  SetupPackageTests.test_profile_goes_in_only_when_asked_and_is_previewed ("The package would name a key or computer of this hub"). It
  passes alone and in one process after these classes, and the next full run (with 1.219.0 on top, 2,337 tests) matched the baseline
  exactly. It depends on which other classes share its worker process; this hub's own notes already record it as such.

## Risks and what was not tried

- Not seen in a real browser. The button sits in `.ph-meta` (a wrapping row), not in `.project-actions`, so the layout check's row
  overlap rule does not apply to it; its width at 390 px was not measured. The pop-up is a plain `<dialog>` made by script, opened with
  `openDialog` and closed with `shut`; focus goes back to the button through the portal's own handler in access-keys.js.
- `prSync` wraps `window.renderDetail`. Another script that wraps it too composes with this one; one that replaces it after this script
  loads would drop the button's refresh (the buttons would stay as they were for the project before).
- A narrower hub admin costs one extra `project_members` read per project opened, to learn whether they are its maintainer.
- The name is trimmed on rename but not at creation, so renaming " Name " to "Name" counts as a change.
- A rename does not bump `updated`: lists sorted by last save do not move.

## Left out on purpose

- No MCP tool and no admin API scope entry: the task asked for portal-only unless the design clearly expects otherwise. Adding
  `project_rename` to the admin API's `projects` scope is one line in hubstore/admin_api.py if it is wanted.
- The heading's red "Delete project" (Q-32) is left as it is, as asked.
- No check that someone else changed the name while the pop-up was open: only the fields you changed are sent, so two people editing
  different fields do not undo each other; two people editing the same field, the last Save wins and both are in the audit log.
