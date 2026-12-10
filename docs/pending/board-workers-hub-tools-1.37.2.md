# Board workers on Claude Code may call the hub's own tools - 2026-12-09 (Claude Duet)

## Why
Claude Code board workers on eg-server refused every AI Hub call (brief_me, read_file, patch_files, checkpoint) with "you haven't
granted it yet", so the "add commands to personal website" item failed twice and an earlier task could not save. Unattended runs
(`claude -p --permission-mode acceptEdits`) only allowed the hub's MCP server when the Agent Kit had put `mcp__ai-workspace` into
~/.claude/settings.json on that computer. eg-server never got that rule: the kit runs only on `aihub.py update`, and only when the
"AI Hub Agent Kit" project is pinned on the computer, enrolled in a kit folder there, or protected in the portal (it is not protected).
The task folder's .claude/settings.local.json (client aihub-1.36.0) listed only the project's approved tools, never the hub's own server,
which the hub says needs no approval.

## Changed (client aihub-1.37.2)
- client/aihubclient/task_tools.py: every task run on a computer gets `mcp__ai-workspace` in its folder's allow rules (board work, quick
  tasks and handoffs), plus the project's approved commands and MCP servers for board work as before. The Agent Kit's opt-out
  (~/.config/ai-hub/kit.json "allow_hub_tools": false, from install_kit.py --no-allow-hub-tools) leaves it out here too. When the hub
  cannot say what is approved, the hub's own rule is still written. Still never defaultMode or additionalDirectories.
- client/aihubclient/tasks.py: the answer's "Files it made" line leaves out .claude/settings.local.json, which the client writes itself.
- client/tests/test_task_tools.py: 9 cases (hub rule, opt-out, unreadable kit.json, other tasks, rerun).

## Not changed
- A board task still runs only inside its own folder (~/.config/ai-hub/tasks/<id>/). A task that must write elsewhere, such as publishing
  a website into a web root, cannot run unattended: its shell is refused outside that folder. The leader should plan such a step for a
  person or an interactive session, or the hub needs an approved-folder kind of tool (not built).
- An MCP server registered under another name than ai-workspace needs its own rule (`mcp__<name>`).
