# AI Hub Agent Kit

Rules and installer that teach every agent the user's AI Hub habits: auto-backup after major changes, and a verified handoff before a token/context limit.

Contents
- `rules/ai-hub-rules.md` canonical rules
- `claude/skill/ai-hub-workflow/` Claude Code skill
- `claude/memory/` Claude Code memory files
- `install_kit.py` idempotent installer (Claude Code, Codex, OpenCode, Copilot CLI; Copilot gets rules only)

Install (after the hub client is set up and this project is pulled):
`python3 install_kit.py` (all detected apps) or `python3 install_kit.py --client claude --aihub /path/to/aihub.py`
Add `--dry-run` to preview. Re-running updates in place; existing settings are preserved. Remove with `--uninstall`.
`aihub.py update` runs `install_kit.py` with no options on every computer, so the steps below apply there too.

## Unattended runs: let agents use the hub's tools

Board work and unattended quick tasks start an agent with nobody at the screen (`claude -p --permission-mode acceptEdits`,
`codex exec`, `agy -p --mode accept-edits`, `opencode run`). Those modes approve file edits but not MCP tools, and nobody is there
to approve one, so every AI Hub tool call is refused ("permission not granted", a soft deny, or a cancelled call) while the same
agent works fine at the keyboard.

**Setup step (automatic).** `install_kit.py` allows the hub's own MCP server, `ai-workspace` (the name `aihub.py install <agent>`
registers), and nothing else, in each agent that has a per-server setting:

| Agent | What the kit writes | Test (should list your projects, no prompt) |
|---|---|---|
| Claude Code | `"mcp__ai-workspace"` added to `permissions.allow` in `~/.claude/settings.json` | `claude -p "Call the ai-workspace list_projects tool and print the project names"` |
| Antigravity | `"mcp(ai-workspace/*)"` added to `permissions.allow` in `~/.gemini/antigravity-cli/settings.json` | `agy -p "Call the ai-workspace list_projects tool" --mode accept-edits` (a soft deny shows on stderr) |
| Gemini CLI | a policy file `~/.gemini/policies/ai-hub.toml` that allows `mcpName = "ai-workspace"` | `GEMINI_CLI_TRUST_WORKSPACE=true gemini -p "Call the ai-workspace list_projects tool"` |

It keeps every other setting, backs a file up before changing it (`*.aihub-kit-backup-*`), and leaves a file alone when it
cannot read it or when you list the server under `deny` or `ask` there. Choices:
- `python3 install_kit.py --no-allow-hub-tools` takes the rules out and keeps them out on later runs and `aihub.py update`
  (remembered in `~/.config/ai-hub/kit.json`); `--allow-hub-tools` turns it back on. `--uninstall` also takes them out.
- What this allows: any agent on this computer may call any AI Hub tool its key permits, without asking you first, also in
  interactive sessions. The key's own permissions on the hub still apply.

**By hand, for the other agents** (the kit does not write these yet; check them on your version first):
- **Codex**: in `~/.codex/config.toml`, under `[mcp_servers.ai-workspace]`, add `default_tools_approval_mode = "approve"`
  (per tool: `[mcp_servers.ai-workspace.tools.<tool>] approval_mode = "approve"`). Test:
  `codex exec --skip-git-repo-check "Call the ai-workspace list_projects tool and print the result"`. Codex's docs do not say
  whether `codex exec` honours it; if the call is still "cancelled", there is no narrow setting yet. Do not use
  `--dangerously-bypass-approvals-and-sandbox` for this: it turns every check off.
- **OpenCode**: `opencode run --auto` already approves every permission that is not denied, which covers the hub's tools and
  everything else. A narrower setup is `"permission": {"ai-workspace_*": "allow"}` in `~/.config/opencode/opencode.json` with
  runs started without `--auto`; check what your OpenCode does with an `ask` in `run` before relying on it.
- **GitHub Copilot CLI**: no config file; per run, `copilot -p "..." --allow-tool='ai-workspace'` allows that server's tools only.
  Avoid `--allow-all-tools`.
- **Qwen Code**: `"trust": true` on the `ai-workspace` entry under `mcpServers` in `~/.qwen/settings.json` (trusted folders only).
- **Cursor CLI** (now Grok Build): no working per-server setting was found; `--force` turns every check off, so the kit offers
  none. Grok Build may take `grok -p "..." --allow "MCPTool(ai-workspace__*)"` (not verified).

**Troubleshooting.** If an unattended run says a hub tool was refused or needs permission:
1. Run the test line for that agent above. If it prompts or refuses, run `python3 install_kit.py` (or `aihub.py update`) and read
   what it printed for that agent's settings file ("leave", "skip" and "unchanged" say why nothing changed).
2. Check the server name: `claude mcp list` (or the agent's own list) must show `ai-workspace`. If it is missing, run
   `aihub.py install <agent>`. A different name needs its own rule, such as `mcp__<name>` for Claude Code; a claude.ai connector
   shows up as `mcp__claude_ai_<Connector_Name>`.
3. Restart the agent, and the AI Hub receiver if it started the run, so they reload their settings.

## Unattended runs: commands a board task needs (opt-in)

A board task often has to run the project's own tools, such as `python3` and `uv` for tests. An unattended Claude Code run stops
at the first such command, because nobody can approve it. The kit can allow named programs, and only when you ask:

```sh
python3 install_kit.py --allow-commands python3,uv --commands-in /path/to/project   # that project folder only
python3 install_kit.py --remove-commands python3,uv --commands-in /path/to/project  # take them out again
```

- It writes `Bash(python3:*)`-style rules to the folder's `.claude/settings.local.json` and adds that file to the folder's
  `.aihubignore`, so the rule stays on this computer and never reaches other computers through the hub. `--commands-in user`
  writes them to `~/.claude/settings.json` instead, for every folder (unattended quick tasks run in
  `~/.config/ai-hub/tasks/<id>/`, so they need this one).
- Name programs the way the agent types them: `python3` does not cover `/usr/bin/python3`.
- **The trade-off, plainly:** allowing a program lets an unattended agent run it with any arguments. `python3`, `uv`, `node`
  and the like can run any code at all, so allowing one is close to allowing everything for that program's user, in the
  allowed folder and beyond it. Allow them only where the agent's work is trusted, and prefer one project folder over `user`.
  The kit refuses shells and wrappers (`bash`, `sh`, `pwsh`, `env`, `sudo`, `xargs` ...) and wildcards.
- Other agents need their own command rules (Codex's approval policy and sandbox, Antigravity's and Gemini CLI's permission
  rules, Copilot CLI's `--allow-tool='shell(python3)'`); see each one's permissions docs. The kit does not write those.
