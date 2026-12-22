# Agent keys (hub 1.115.0, client aihub-1.56.0)

Each agent on a computer (Claude Code, Codex, OpenCode and any other agent the client serves) signs in with its own key. Before 1.115.0 every
agent on a computer shared the computer's one key.

## How it works

- The computer's key, the one you enroll once, stays the parent. The AI Hub client asks the hub for a key for each agent it serves when it
  enrolls, after `aihub.py update` and when its receiver checks in, and keeps them in its config next to the computer's key.
- The agent's MCP bridge (`aihub.py mcp --agent <name>`) and its hooks (`aihub.py hook claude-...`, `aihub.py hook opencode-status`) sign in
  with that agent's key. `aihub.py install <agent>` writes `--agent <name>` into the agent's MCP settings; without it the client guesses the
  agent from its own environment variables, and uses the computer's key when it can't tell.
- An agent key acts as its computer: same projects, permissions, person, guardrails, networks and lifetime. The hub checks every rule of the
  parent key, including the computer's signature, on each call.

## What it adds

- The audit trail names the agent from its key, not from what the caller says it is (a different claim is kept beside it).
- Revoke one agent without touching the computer or its other agents: **Settings, Security, Agent security, Agent keys**. A revoked agent
  stays blocked on that computer (the computer can't give itself a new key for it) until an owner presses **Allow again**, and it is turned
  away rather than falling back to the computer's key.
- Each agent key shows its own last use.
- Revoking the computer's key revokes its agent keys. Replacing the computer's key moves them to the new one.

## Limits

- Agents that run as the same user on one computer can read each other's keys, and the computer's own key, from the client's config. Agent
  keys separate what each agent is recorded and revoked as; they do not wall agents off from each other. Run agents as different users for that.
- An agent key can't make or replace keys or enroll the computer (`agent_key_issue`, `key_rotate_own`, `device_enroll`, `agent_keys_mine`).
- At most 20 agents per computer. Names are lower-case letters, digits, dots, dashes and underscores, up to 40 characters.
- Per-agent permissions (one agent limited to fewer projects than its computer) are not built.

## Operations

| Who | Operation |
|---|---|
| A computer's own key | `agent_key_issue(agent)`, `agent_keys_mine` |
| Portal, owners | `agent_keys_list`, `agent_key_revoke(id)`, `agent_key_allow(id)` |

Table `agent_keys` (new): id, parent key, agent, the secret's SHA-256, created, last seen, revoked and by whom. No secret is ever stored or shown.
