# Board round five: usage limits, changes an agent could not save, replying to the agent, Git link offers by version and clearer choices (hub 1.81.0, client aihub-1.34.0) - 2026-12-07 (Claude Duet)

Erek, Dec 7 and 8:

- "If a out of usage handoff is hit tell the agent that picks up to update the hub with the info that the usage limit has been hit, the
  agent should look at on device usage stats, in a single hub it is likely that all agents of that type will be at the limit as well, for
  multiuser, that users agents of that type will be out, but not necessarily others, the admin will also be able to see this but not other
  users"
- "another issue with the board, one of the agents made changes but could not upload, also there is no area to reply to the agent in the
  task popup"
- On the Git link: "when it said pull reqs i thought it meant it pushed a github pull req that would be checked and refused if any issues
  came up, maybe clear up the wording"

## Usage limits

- Where a report counts: on a hub for one person, every computer and app (one plan most likely covers them all; before, only the computer
  that reported it unless usage_everywhere was on). On a hub for more than one person, the reporting person's computers and apps, never
  other people's. Routing options: usage_everywhere (everyone on the hub) and the new usage_per_computer (only that computer).
- `usage_limit_hit(agent, resets_at, meters)` (MCP and the computer API): records the limit for the agent on every key in that scope, marks
  the board's usage level empty until the reset, and answers where it counts. The board's own "ran out of usage" handling spreads the same way.
- A person's task notes no longer mention other people's keys (task routing's why-not list skipped them only when closed).
- Only hub admins see the reports: the Status page's agent limits now say where each one counts.
- Client aihub-1.34.0: `modelswitch.py usage [--agent NAME] [--report] [--json]` reads this computer's own stats (Claude Code's meters,
  which the status line now keeps with their reset times; meters that ran low; switches made because an agent ran out) and reports the
  agents that are out. A switch reports by itself (one two-second try; also for folders that are not hub projects), a task run that hits a
  limit reports it, and the continuation prompt asks the agent that takes over to run `modelswitch.py usage --agent NAME --report` (or call
  `usage_limit_hit`). An older hub gets `usage_report` instead, which counts on that computer only.

## Changes an agent could not save

The deal desk run on eg-server ended "The upload required interactive approval, which was unavailable in this unattended run", leaving
`deal-desk-source-adapters.patch` in its run folder: the agent's own approval for the hub's write tool could not be given with nobody there.

- A board task for a project now carries the project on its hand-off (prompt_handoffs.project; only the portal sets it). Its prompt says to
  save with patch_files and, when that cannot work, to write the whole change to `hub-changes.patch` with `hub-changes.json`
  (`base_revision`, `summary`) and say so. Review, item review and breakdown prompts do not ask for saves.
- Client aihub-1.34.0 (`aihubclient/hub_patch.py`): after a successful run of such a task it splits `hub-changes.patch` into one edit per
  file (diff, new file as content, removed file as delete) and saves it with the computer's key, merged onto the latest revision, event id
  `task-<id>` so a retry never saves twice. Renames, copies, binary changes, quoted paths and paths outside the project refuse the whole
  patch. The answer says which revision it became, or why not and how to retry. A patch under another name is pointed out, not saved.
- `aihub.py task save --id ID [--project P] [--base N] [--file F] [--summary S] [--dry-run]` saves one by hand. For the deal desk run:
  `aihub.py task save --id c59497ac0a2093dc --project <deal desk project id> --base 11 --dry-run`, then without `--dry-run`.

## Replying to the agent

- `board_task_reply(id, message)` (admin): any task but a cancelled one, or an item not broken into tasks yet. With an answer or a review to
  fix it goes back to work as a fix (a reviewer's FIX notes waiting are kept, the reply after them); with no answer yet it goes out again
  with the reply beside what happened (the work prompt's "The owner replied"). While its work or review is out the reply waits in the new
  table board_replies and goes back with the answer once it comes (board_tick); replies to a task cancelled meanwhile are dropped.
- The task pop-up has **Reply to the agent** in place of the old send-back box (board_task_fix stays for agents and older pages). Waiting
  replies show on the card. An item's task list links to each task, and an item that has tasks says to reply on one of them.

## Push offers once for each version

Erek, Dec 8: "make sure it works by version number like the previous pushes and not by the revision".

- Git link setting `push_by`: `version` (the default) or `revision` (each passing revision, as in 1.63.0 to 1.79.0); `version_file` names
  the file that holds the version ('' finds it: VERSION, version.txt, package.json, pyproject.toml, Cargo.toml, setup.cfg, setup.py, then
  the top folder's .py files with a `VERSION =` or `__version__ =` line; this hub's own is server.py). No new columns: the version is read
  from the revision's files when needed (cached by file hash).
- By version, an offer is made only when the newest passing revision names another version than the one at the revision Git last got. It
  covers every revision since then: "send version 1.81.0 to owner/app@main (revisions 385 to 390)". Revisions that keep Git's version show
  as `same_version` in the panel and wait for the next version. A decline still lets the next passing revision ask again. A project with no
  version anywhere falls back to one offer per revision.
- The alert reads "Send to Git? Version V of PROJECT"; the Settings panel has **When asking, ask: Once for each version / After each
  revision** and **File that names the version**.

## Git link wording

The choices now read **Save on the hub (Git gets them as commits)**, **Pull request only (nothing saved on the hub)** and **No saves at
all**, with a line under "Who may change the code" saying that a pull request is not a check that lets good saves through: the save is
turned away, and the change reaches the hub only once someone merges it. The refusal an agent gets, git_link_status, git_propose and
docs/git-link.md say the same.

## Not tried for real

A real agent writing hub-changes.patch and the client saving it on eg-server; a real offer by version on this hub's own link; `modelswitch.py usage` on a computer with real status line
data; a real second person's keys; a reply while real work is out; the reworded Git link page on a phone.
