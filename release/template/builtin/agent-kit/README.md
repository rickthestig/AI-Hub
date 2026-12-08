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
