# Unattended Claude runs use the computer's own AI Hub server (client aihub-1.40.1)

## Why

Board work handed to Claude Code on eg-server ("Claude - Worker") had every AI Hub call refused: brief_me, scratchpad_read, locks_list and
changes_since all came back "you haven't granted it yet", though the task's folder had the right allow rule (mcp__ai-workspace) and the
computer had the latest client and Agent Kit. Claude Code also loads the connectors of the claude.ai account it is signed in to, and that
account has the AI Hub connector, so the run called mcp__claude_ai_Ai_Hub__... tools. The rule never covered those names, and an unattended
run cannot ask. Tried on eg-server (Claude Code 2.1.340): with ENABLE_CLAUDEAI_MCP_SERVERS=false and the same rule, the run called
mcp__ai-workspace__list_projects and got its answer.

## Changed

- client/aihubclient/task_tools.py: run_env(agent, allow, env) gives an unattended Claude Code run ENABLE_CLAUDEAI_MCP_SERVERS=false, unless
  the rules written for the run name a claude.ai connector (mcp__claude_ai_...) or the computer's environment already sets it, and
  MCP_TIMEOUT=90000 unless set (one trial run timed out connecting to ai-workspace at Claude Code's 30-second default).
- client/aihubclient/tasks.py: execute() passes that environment to each Claude Code run, after the project's secrets (aihub-1.39.0).
- client/aihub.py: CLIENT aihub-1.40.1. Tests in client/tests/test_task_tools.py (RunEnvTests) and test_board_client.py.

## Not changed

- Nothing is widened: no new allow rule, no bypass, no change to ~/.claude on any computer. Codex and OpenCode runs are as before.
- Project handoffs picked up headless (switch_handoffs.py, modelswitch pickup) still start Claude Code with the account's connectors on.
- Computers pick this up with `python aihub.py update`.
