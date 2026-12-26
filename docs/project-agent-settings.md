# Settings for agents that a project carries

Client aihub-1.100.0, with hub 1.283.0 for Docker workers. As installed; nothing to set.

A project can hold settings for coding agents: hooks that run a command when a session starts, tool servers that are programs, permissions, plugins. Open such a project
yourself and your agent asks whether you trust it. When an agent runs with nobody there, nobody is asked, and Claude Code and OpenCode start those programs. So whoever can save to a
project could start a program on the computer that works on it alone.

**A run with nobody there now leaves the project's own settings out.** Your own settings on the computer, the hub's tools and your sign-ins stay. A project without such
files runs exactly as before, and so does every session that you open yourself.

| Agent | Files | How they are left out |
| --- | --- | --- |
| Claude Code | `.claude/`, `.mcp.json` | `--setting-sources`; your own `.claude/settings.local.json` still counts, unless the project brings it |
| Codex | `.codex/` | the folder counts as not trusted for this run |
| OpenCode | `.opencode/`, `opencode.json`, `opencode.jsonc` | `OPENCODE_DISABLE_PROJECT_CONFIG` |

These switches also keep the agent from loading CLAUDE.md or AGENTS.md by itself, so the run is told to read them first. The line that says which agent runs a hand-off or answer says so too; a Docker worker's agent is told.

It holds for unattended hand-offs, for a session that goes on with your answer from the hub, and for Docker workers.

## Let a project's settings in

Look at the files, then in the project's folder (or in the folder below it where the agent works): `python aihub.py project-settings allow`. It lists them and asks. The yes is for these files as they are now, on this computer. When one
changes, all are left out again until you look.

- `python aihub.py project-settings` lists what a project carries and how it stands. `forget` takes the yes back.
- `python aihub.py project-settings use` lets every project's settings in on this computer, as before; `leave` is the opposite.

`allow` and `use` need a person at a terminal. For Docker workers the yes is the one of the computer that runs them.

## What it does not do

- **Other agents**: Antigravity, Gemini, Qwen and those you add to `switch.json` have no switch known here. They run as before.
- **A hand-off that opens an agent in a window by itself** (hand-off mode `auto`) is a session like one you open. Claude Code and Codex ask there; OpenCode does not, so use `notify` for projects others may save to.
- **Scripts**: an allowed setting that starts a script of the project starts the script as it is then. The yes covers the settings, not what they call.
- **The project's code**: an agent may still run the project's tests or build. That is its work; see [checks before going live](live-checks.md) and the Docker workers for keeping it apart.
- An old Claude Code without `--setting-sources` is not started in such a project while nobody is there; the hand-off says so. Update it, or allow the settings.
- A Docker worker on OpenCode needs the worker files of hub 1.283.0. They come by themselves, or with `aihub.py update`.

Tried with Claude Code 2.1.358, Codex 0.180 and OpenCode 1.19.6 and 2.2.6. Code: `client/aihubclient/contained.py`; tests: `client/tests/test_contained.py`.
