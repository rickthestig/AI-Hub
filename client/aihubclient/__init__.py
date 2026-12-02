"""Modules of the AI Hub client, installed beside aihub.py and modelswitch.py by `aihub.py update` (aihub-1.12 and later). Since client aihub-1.17.0
most of both programs lives here: the programs keep their command line, settings, connection and update code, and a one-line function under
each moved name that loads its module (aihub.client_part). A computer that has the programs without this folder fetches the modules of the
same version from the hub on first use, each checked against the hub's SHA-256.

  tasks           prompt handoffs: take tasks sent here, bring back answers to tasks sent from here
  skills          skill sync: install and update the hub skills this computer follows, report Claude Code's uses
  projects        project folders: scan, push, pull and sync
  agents          agent hooks, the MCP bridge, install codex|claude|opencode
  kit             the Agent Kit step of update
  receiver        the receiver: check-ins, queued tasks, project handoffs sent here
  switch_launch   modelswitch: open an agent (desktop app or terminal)
  switch_back     modelswitch: switch agents and switch back
  switch_handoffs modelswitch: send, overflow, inbox and pickup between computers
  switch_usage    modelswitch: status line, guard, install, status, detect, choose
"""
