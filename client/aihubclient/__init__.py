"""Modules of the AI Hub client, installed beside aihub.py and modelswitch.py by `aihub.py update` (aihub-1.12 and later). Since client aihub-1.17.0
most of both programs lives here: the programs keep their command line, settings, connection and update code, and a one-line function under
each moved name that loads its module (aihub.client_part). A computer that has the programs without this folder fetches the modules of the
same version from the hub on first use, each checked against the hub's SHA-256.

  tasks           prompt handoffs: take tasks sent here, bring back answers to tasks sent from here
  skills          skill sync: install and update the hub skills this computer follows, report Claude Code's uses
  projects        project folders: scan, push, pull and sync
  sync_rules      what push, pull and sync agree on: which paths move, ignored files, a hub put back from a backup, writing to disk
  sync_conflicts  files changed both here and on the hub: they wait one by one for sync --mine, --theirs or --resolved
  delta           changed parts only: push, pull and sync move just the changed blocks of a file (aihub-1.20.0, hub 1.39.0)
  agents          agent hooks, the MCP bridge, install codex|claude|opencode
  token_usage     token reports: the tokens each Claude Code or Codex turn used, for Usage and cost (aihub-1.24.0, hub 1.54.0)
  kit             the Agent Kit step of update
  receiver        the receiver: check-ins, queued tasks, project handoffs sent here
  switch_launch   modelswitch: open an agent (desktop app or terminal)
  switch_back     modelswitch: switch agents and switch back
  switch_handoffs modelswitch: send, overflow, inbox and pickup between computers
  switch_usage    modelswitch: status line, guard, install, status, detect, choose
  keep_changes    update: keep, merge or ask about changes made to the client's files on this computer (aihub-1.21.0)
  teamwork        lock, unlock, locks and scratchpad: the hub's locks and agent scratchpad from a terminal (aihub-1.30.0, hub 1.30.0/1.31.0)
  conversations   which conversation each agent carries on next here, for the portal, and its Start fresh (aihub-1.31.0, hub 1.70.0)
  model_lists     the models each agent offers here, for the board: listing commands, --help, settings files (aihub-1.32.0, hub 1.73.0)
  hub_patch       save a change a task run left as hub-changes.patch on its project (aihub-1.34.0, hub 1.81.0)
  usage_here      the usage-limit stats this computer keeps, and reporting a limit to the hub (aihub-1.34.0, hub 1.81.0)
  preview_line    a preview that runs here, passed on to a person's other device through the hub (aihub-1.94.0, hub 1.246.0)
  task_talk       a conversation with an agent here, one quick task per message, in the agent's same conversation (aihub-1.93.0, hub 1.241.0)
  task_files      the pictures and files that came with a task, in its folder (aihub-1.93.0, hub 1.241.0)
  cloud_agents    a board task handed to a provider's cloud with its own command and sign-in, and its result brought back (aihub-1.95.0, hub 1.247.0)
  undo            files as they were before an agent worked in a project folder: what this computer keeps for some days (aihub-1.98.0, docs/undo-on-a-computer.md)
  tool_list       aihub.py tools: the hub's list of tool servers and permissions, compared with this computer's agents and written after a yes here (aihub-1.99.0, hub 1.279.0)
  tool_files      the settings files of Claude Code, Codex, Gemini CLI and OpenCode: read, and changed entry by entry (aihub-1.99.0)
  tool_check      whether a tool server's tools changed since they were allowed: aihub.py tools check (aihub-1.99.0)
  talk_find       aihub.py find: an old conversation by its words, here and, where that was switched on, for the portal (aihub-1.99.0, hub 1.280.0)
  undo_back       aihub.py undo: bring them back; what the hub hears of it, and a person's requests in the portal (aihub-1.98.0, hub 1.266.0)
  task_tools      the tools a project's owner approved for board work, as Claude Code allow rules in a task's folder (aihub-1.36.0, hub 1.87.0)
"""
