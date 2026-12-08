# Agent Kit: permissions for unattended runs - 2026-12-08 (Claude Duet)

## Why
Headless agent runs (board work, quick tasks) approve file edits but not MCP tools, and nobody is there to approve one, so every AI Hub
tool call was refused. Erek fixed it on funnypc by hand with `"permissions": {"allow": ["mcp__ai-workspace"]}` in ~/.claude/settings.json
and confirmed it works. A board worker on funnypc also stopped on every `python3` and `uv` command for the same reason.

## Changed
- `builtin/agent-kit/install_kit.py` (and the release/template copy; same as the Agent Kit project, rev 28): with no options, and so on
  every `aihub.py update`, it allows the hub's own MCP server and nothing else in each detected agent that has a per-server setting:
  Claude Code `mcp__ai-workspace` in ~/.claude/settings.json, Antigravity `mcp(ai-workspace/*)` in ~/.gemini/antigravity-cli/settings.json,
  Gemini CLI a policy file ~/.gemini/policies/ai-hub.toml. Other keys are kept, a backup is made before a change, an unreadable file or a
  deny/ask entry for the server leaves the file alone. `--no-allow-hub-tools` takes the rules out and is remembered in
  ~/.config/ai-hub/kit.json; `--allow-hub-tools` undoes it; `--uninstall` takes them out.
- Opt-in `--allow-commands python3,uv --commands-in <folder|user>` (Claude Code): `Bash(<name>:*)` rules in the folder's
  .claude/settings.local.json (added to .aihubignore) or ~/.claude/settings.json. Shells, wrappers and wildcards are refused.
  `--remove-commands` takes them out. README states the trade-off (python3/uv can run anything).
- README: setup table with test lines, by-hand steps for Codex (`default_tools_approval_mode = "approve"`, unverified in `codex exec`),
  OpenCode, Copilot CLI (`--allow-tool='ai-workspace'`), Qwen (`trust`), Cursor/Grok (no narrow option), and troubleshooting.
- client/SETUP.md: a paragraph in the tasks section.

## Checked
In a throwaway HOME: adds and keeps other keys, idempotent, opt-out persists, opt-in works, deny/ask respected, bad JSON skipped,
Gemini policy write/remove (TOML parses), commands allow/remove and .aihubignore, bash and `*` refused, uninstall, `--client codex`
(test_builtin_seed, smoke) unchanged.

## Not done (notes)
- The client's OpenCode headless command is `opencode run --auto`, which approves everything not denied: a blanket bypass. Left as is.
- receiver.py `receive_handoff` reports a project handoff as `shown` before checking whether a question can reach a screen; tasks.py
  already tells the sender (aihub-1.23.0). Same check there would explain project handoffs on no-desktop computers.
- The hub refuses a handoff to the sending computer (prompt_handoffs.py `_mine`, handoffs.py "That is this computer") by design.
