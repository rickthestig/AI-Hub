# Board: the tools the work needs, approved per project - 2026-12-08 (Claude Duet)

Hub 1.87.0, client aihub-1.36.0. Erek asked that the task-splitting agent "assess which tools are needed, and prompt the user to approve before
starting work, which will give the project and tasks the tools it needs on a project by project basis".

- The leader's breakdown answer carries `tools`: kind command, mcp, network or credential, a name and a one-line reason (hubstore/board_tools.py
  cleans them: shells and wildcards refused, at most 25, names checked per kind, broad programs flagged).
- New tables: `project_tools` (the project's approved list, who approved it and when) and `board_tools` (one row per item: what it asked for,
  its state needs_ok, approved, declined, nothing_new or not_asked, who asked and who decided).
- An item whose list has anything new waits as "Needs your OK on tools"; `_plan` hands out none of its tasks until it is answered. It is an
  approvals inbox kind (`tools`, id `tools:<item>`): approve (fresh sign-in, audited) adds the tools to the project and lets other waiting
  items there that now need nothing new go ahead; decline lets the tasks run without them. Maintainers decide on /me when Approvals are set to
  maintainers, never on their own item. `board_tools_edit` (portal) changes the list while it waits; `project_tools_remove` takes one off.
- Board setting `ask_tools` (default on). Off: nothing waits and nothing is granted.
- Every work prompt says which tools were approved and which were not. `project_tools_get` is a read for the portal, keys and MCP.
- Client aihub-1.36.0 (aihubclient/task_tools.py): before a board task for a project runs, the project's approved commands and MCP servers go
  into the task folder's `.claude/settings.local.json` as `Bash(<name>:*)` and `mcp__<name>`, replacing an earlier run's list and dropping
  any wider setting; an unreachable or older hub leaves the task as before. Codex and OpenCode runs are not narrowed (said in the portal).
- Portal: the board pop-up's "Tools it needs" with Approve tools, Edit tools and Decline tools; the card label; the setting; Approvals and /me
  list each tool with its reason.

Choice to check: a declined list lets the tasks run without the new tools (the agent is told) rather than cancelling the item.

Untried: a real leader listing tools, a real Claude Code run with the allow rules, a maintainer on a real multi-user hub, PostgreSQL.
