# Tools and permissions (item 87): client aihub-1.99.0 and hub 1.279.0

One list of tool servers (MCP) and rules, written by owners on the hub, applied by each computer after a yes typed there.

## Client (goes out with aihub-1.99.0 and hub 1.277.0; quiet with a hub before 1.279.0)

- New: `client/aihubclient/tool_list.py` (command, comparing, state, report), `tool_files.py` (JSON with comments edited by position, Codex's TOML by marked blocks, the four agents' files), `tool_check.py` (names and hashes of a server's tools),
  `client/tests/test_tool_list.py`. One line each: `aihub.py` (report_tools), `cli.py`, `cli_parser.py`, `receiver.py` (check-in), `receiver_jobs.py` (_load_all), `__init__.py`; `SETUP.md`.
- agent.json `tools`: `report`, `tighten`, `weekly`, all absent as installed. State and copies: `tools/` beside the config, 0700, with a `.gitignore` of `*`, so that a save of an enrolled home folder leaves it out, also by an older client.

## Hub

- New: `hubstore/tool_list.py` (`tool_lists`, `tool_reports`), `hubweb/tool_ops.py`, `static/js/tool-list.js`, `hub_tests/tool_list_cases.py`, `portal_tests/tool_list_test.js`, `portal_tests/tool_list_live.js`, `docs/tools-and-permissions.md`.
- One line each: `store.py`, `access.py`, `admins.py`, `guardrails.py`, `audit_web.py`, `operations.py`, `server.py` (COMPUTER_ONLY), `key_moves.py`, `tokens.py`, `data_rules.py` (90 days, tidy), `hubstore/__init__.py`, `audit.js`, `settings-page.js`,
  `settings-intents.js`, `index.html`, `style.css`.
- Exports: neither table belongs to a project or to a person other than the hub's own account (another person's computer keeps no row). At-rest encryption: no secret in them.

## Decided here

- A server with keys starts through `aihub.py tools run`, so no value is ever in an agent's file, and the same line works in all four agents.
- allow and ask go before a person's own entries in OpenCode and below them in Gemini, never after: the list cannot loosen what somebody wrote there. never goes last, where it holds.
- `--tighten-only` works on lists, not on files: the strictest mix of the accepted and the new list is applied like any other.
- An undo of the page's list is a new version; an undo on the computer is the bytes of before.

## Checks

`test_tool_list.py` 24, `ToolList*` 10 (also on PostgreSQL), one of them with the real client in a pseudo terminal, a local server over HTTP and the page's own script. 60,000 made-up JSON texts changed and read back (not in the suite).

## Not tried

- The real Claude Code, Codex, Gemini CLI and OpenCode reading what was written. The forms are from their documentation as known here: Codex's `rules/*.rules`, Gemini's `policies/*.toml` and OpenCode's order of `permission` are the ones to look at first.
- Windows (batch files through `cmd /c` are tested with a stand-in) and macOS. A real tool server.
