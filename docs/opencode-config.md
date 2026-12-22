# OpenCode for board workers

Hub 1.131.0, client aihub-1.64.0. Settings, Infrastructure, **OpenCode for board workers**.

Board work that goes to OpenCode runs in a locked-down Docker container on one of the hub account's computers
([agent board](agent-board.md), [deploy/opencode](../deploy/opencode/README.md)). This page sets what else that OpenCode gets: MCP
servers for the services you use, instructions, agents, formatters, language servers and tools. The hub still picks the model, its
gateway, the server and the permissions, and the hub's own tools never go into a worker: it hands back a patch, which keeps work from
colliding.

## The config

OpenCode's own JSON (comments and trailing commas are fine), for example:

```jsonc
{
  // GitHub through its own MCP server
  "mcp": {
    "github": {
      "type": "remote",
      "url": "https://api.githubcopilot.com/mcp/",
      "headers": {"Authorization": "Bearer {file:/run/aihub-keys/GITHUB_TOKEN}"}
    }
  },
  "instructions": ["Run the project's own tests before you finish."]
}
```

Three ways to get it there:

- **Type or paste it**, or **open a file**, then Check, then Save and use (or Save as a draft).
- **Set it up with AI.** Name the services you use in plain words ("GitHub for code, Sentry for errors, Linear for issues"). One of the
  hub account's computers that has OpenCode writes the config on the free OpenCode DeepSeek model (`opencode/deepseek-v4-flash-free`),
  in the background, in a task folder of its own. The answer comes back as a **draft version**: look it over and press Use this draft.
  The setup gets no keys; it names the key files to add.
- **Put an older version back.** Every save is a numbered version (the last 30 are kept, and the one in use always is). View any
  version, use it again, or use no config at all.

A config is for **all board work**, or for **one project** (Config for, at the top): a project's own config is used instead of the
hub's for that project's tasks.

What the hub does with a config:

- **Fields the hub owns are left out**, and Check lists them: `model`, `small_model`, `provider`, `providers`, `server`, `share`,
  `autoupdate`, `permission`, `username`, `disabled_providers`, `enabled_providers`. The worker's start script drops them again.
- **A key in the config is refused.** Anything the hub's secret checks take for a key, token or password stops the save; put it in a
  key file and write `{file:/run/aihub-keys/NAME}`. `{env:NAME}` is empty in the worker, so Check warns about it.
- **The AI Hub's own MCP server is refused** (the `ai-workspace` server that `aihub.py` installs).
- **Sites**: a remote MCP server is reached through the gateway's allow list, so Check lists the sites the config names. Add them to the
  project's internet allow list (the project's Settings, Internet for Docker workers) or the server can't be reached.
- At most 64 KB.

## Key files

A key file is one key, token or file the config reads as `{file:/run/aihub-keys/NAME}`; NAME is capital letters, digits and `_`
(like `GITHUB_TOKEN`), and the text is at most 64 KB.

- **Add** one with its name and text (or open a file), with a note such as where it came from or when it ends. Adding the same name
  again makes a **new version**; the last 10 are kept.
- **Sealed and never shown again.** The hub seals each version as it arrives (AES-256-GCM, a key derived from the hub's web token, bound
  to the name and the version) and never returns it to the portal, an agent or an MCP tool. The panel shows names, versions, sizes,
  notes and when each was last given to a worker.
- **Pin** a version, or leave it on the newest. **Remove** one version or all of them.
- Adding and removing need a recent sign-in.
- A key the hub doesn't hold can stay on the computer instead: `aihub.py secrets set NAME`, allowed for the project and for OpenCode
  ([secrets](secrets.md)). The receiver uses that one when the hub has none of that name.
- Four names are for Codex and Claude Code rather than OpenCode (hub 1.137.0): `CODEX_AUTH_JSON` (your ChatGPT plan's sign-in, renewed by
  Codex and saved back as a new version), `CLAUDE_CODE_OAUTH_TOKEN` (your Claude plan's), and the fallbacks `OPENAI_API_KEY` and
  `ANTHROPIC_API_KEY`. They are checked by shape only and never put in an OpenCode config: [plan sign-ins](plan-signins.md).

## How a worker gets them

1. A computer of the hub account claims board work for OpenCode.
2. Its client (aihub-1.64.0 or newer) asks the hub for the config in use for that work's project (`opencode_worker_config`), then for
   the key files it names (`opencode_key_fetch`). The hub answers only while that computer holds the work: board work it claimed, with
   its lease still running. A person's computer, another computer, finished work, ordinary hand-offs and the AI setup get nothing. Each
   fetch is recorded.
3. The client writes the config and the key files into that attempt's private folder (mode 600) and mounts them read-only into the
   OpenCode container only: the config at `/task/user-config`, the keys at `/run/aihub-keys`. The gateway never sees them. The folder is
   removed with the attempt.
4. The worker's start script adds the config under the hub's own settings.
5. Key values are cut from the answer, the report and the live view, and a patch that holds one is withheld.

An older client, an older stack folder (compose.yaml and start.mjs from before hub 1.131.0) or an older hub runs the work as before,
without the config; the client log says why.

## The test before use

Hub 1.136.0. Before any worker uses a config, the hub tests it (hubstore/opencode_config_test.py):

1. **Schema.** Every top-level field is one OpenCode knows, and the fields the hub lets through have the shape OpenCode wants (an MCP
   server is `{"type": "remote", "url": ...}` or `{"type": "local", "command": [...]}`, instructions are a list of text).
2. **Models.** A model named in an agent, mode or command must be one a worker has; a worker runs the one model the board picked.
3. **Internet.** A remote MCP server must use HTTPS on port 443, and its site must be on the project's internet allow list (a project's
   config). For the hub's config the test lists each site every project will need.
4. **A live try.** The hub sends each remote MCP server (up to 8) the MCP `initialize` request, with the key files the config names, and
   reads only the status. A server that turns the key away (401, 403), is missing (404), fails (5xx) or can't be reached fails the test; other answers
   only warn. Only public internet addresses are tried, redirects aren't followed, and no reply text or key is shown or stored.

A config that fails is saved as a draft with its reasons, and the version in use stays in use; Use on a failed version is refused. The
AI setup's drafts get the same test. Each version row shows a test pill and its first problem, with a **Test** button to run it again;
the editor has **Test** too. A new key file version is tried against the configs in use that read it. One that fails is shown as failed
and is not given to workers while an earlier version passes.

## Who can change it

Owners. On a hub for more than one person, board work goes only to the hub account's computers, so the config and key files are the hub
account's and no narrower admin role (security admin, auditor, people admin) reaches this panel. People's own computers never get them.

## What to know

- **The model in the worker can read the key files it was given.** That is what they are for. Give each one the least it needs (a
  read-only token, one repository), and prefer a token that ends.
- The keys are only as safe as the hub's web token file: whoever holds it and a copy of the database can open them (as for the hub's
  other sealed values, [security overview](security-overview.md)).
- A key file that holds an AI Hub key would give the worker the hub's tools anyway: don't add one.

Settings needed on a computer: `aihub.py update`, then copy the hub's `deploy/opencode` folder over its stack folder (the new
`no-user-config` and `no-keys` folders, compose.yaml and start.mjs). start.mjs is now mounted from the stack folder, so this needs no
image rebuild.
