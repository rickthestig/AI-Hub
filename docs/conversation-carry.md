# Carry a conversation to another computer

Hub 1.171.0 with client aihub-1.86.0. A handoff moves a project's files to another of your computers, and since hub 1.70.0 the agent there carries on
that computer's own latest conversation. With conversation carrying, a handoff can also take the **sending** computer's conversation along,
so the agent on the other computer picks up exactly where you left off: same conversation, same history, the project's newer files.

It is **off** until you turn it on, because a transcript can hold anything the agent read: keys, files, other people's details.

Code: [`hubstore/conversation_carry.py`](../hubstore/conversation_carry.py) (the hub), [`client/aihubclient/conversation_carry.py`](../client/aihubclient/conversation_carry.py)
(the computers), [`client/aihubclient/carry_redact.py`](../client/aihubclient/carry_redact.py) (the secret patterns, the hub's own).

## Turn it on

Three switches, all off by default. All three must be on before anything leaves a computer.

1. **The project.** In the portal open the project, **Settings** tab, the access panel: tick **Handoffs may carry the sending computer's
   agent conversation** (owners). Turning it off again deletes every conversation of the project still waiting on the hub.
2. **The receiving computer.** On the computer that should take conversations, run once:

   ```sh
   python modelswitch.py carry accept on
   ```

   This makes the computer's key pair: the private half stays in `conversation-key.json` beside the client's config (readable by you only),
   the hub gets only the public half. `carry accept off` takes the public half off the hub and deletes the private half.
3. **The sending computer.** Send the handoff with the conversation:

   ```sh
   python modelswitch.py send --to DESK --with-conversation
   ```

   Or put `"carry_conversations": "always"` in that computer's `switch.json` to send it with every `send` (`--without-conversation` skips it
   once). `python modelswitch.py carry send` attaches it to the project's latest waiting handoff, for one sent from the portal or by an agent.

`python modelswitch.py carry status` says how this computer is set.

## What happens

On the sending computer, `send` makes the handoff as before, then:

1. asks the hub whether this handoff may carry a conversation and, if so, for the receiving computer's public keys. It may not when the
   project setting is off, when the handoff names no computer ("any device"), or when no client there accepts conversations;
2. takes this computer's latest conversation on the project (the one `pickup` would carry on here, from `.aihub/conversations.json`), or
   that of the agent named with `--from`;
3. **cleans every string in it**: the hub's own secret patterns (key formats, bearer tokens, passwords in addresses, `password=` style
   settings) and the values of the secrets this computer keeps for the project (`aihub.py secrets`). If a kept secret's value is still
   found anywhere, nothing is sent. Claude's thinking blocks whose text had to change are left out, because their signature would no longer
   match;
4. compresses it and seals it for each receiving client (below), and sends the sealed copy to the hub. `send` prints how many values were
   replaced and how big it was.

On the receiving computer, `pickup` claims the handoff as before, then fetches the conversation (once), opens it, changes the sending
computer's project folder in it to this computer's, writes it where the agent keeps its conversations, and opens the agent in it. The agent
is told, as with any handoff, that the project has moved on and to check the real files.

| Agent | What travels | Where it goes on the receiving computer |
|---|---|---|
| Claude Code | the session file (`~/.claude/projects/<folder>/<id>.jsonl`; `CLAUDE_CONFIG_DIR` is followed) | the same place for this computer's folder, then `claude --resume <id>` |
| Codex | the rollout file (`~/.codex/sessions/.../rollout-...-<id>.jsonl`; `CODEX_HOME` is followed) | today's sessions folder, then `codex resume <id>` |
| OpenCode | `opencode export <id>` | `opencode import <file>` (a private temporary file, deleted after) |
| Others | `agents.<name>.carry` in `switch.json`: `{"export": ["tool", "export", "{session}"], "import": ["tool", "import", "{file}"]}` | as the agent's own import does |

If the receiving computer does not accept conversations, the conversation cannot be opened, `pickup --new-conversation` is used, the pickup
runs unattended (`--headless`), or the agent opens as a desktop app, the agent starts a new conversation as before and `pickup` says why.
A file the receiving computer already had under the same conversation id is kept once as `<file>.before-aihub`.

## What the hub keeps, and for how long

- **The sealed content**, its size and SHA-256, the agent's name, which client keys it was sealed for, and a summary with no text in it
  (how many lines and bytes, how many values of each kind were replaced). The hub cannot open the content, and neither can a copy of its
  database or a backup.
- It gives the content **once**, only to the client that claimed the handoff and only if it was sealed for that client, then deletes it.
- Content not fetched is deleted when the handoff is replaced, cancelled or expires, after 72 hours in any case, when the project setting is
  turned off, or when an owner presses **Withdraw conversation** on the handoff. The record (who sent what to whom, when, how big) goes after
  the prompts retention time (Settings, Data).
- On a hub for more than one person a conversation only travels between keys of **one person** (or the hub account's own keys), whatever the
  inbox rules allow for the handoff itself.
- Sending, fetching, withdrawing and the project setting are in the audit trail; the content never is. Only a computer's own key (not an
  agent's key) publishes a key, sends or fetches. Sending counts as a handoff for a key's guardrails.
- The handoff's row in the portal and in `modelswitch.py sent` shows that a conversation came with it and whether it was fetched.

## How it is sealed

The client uses Python's standard library only, so the sealing is written out in
[`conversation_carry.py`](../client/aihubclient/conversation_carry.py) and checked against RFC 7748's test vectors:

- each receiving client has an **X25519** key pair (RFC 7748);
- each sending makes a new random 32-byte content key; for each receiving client it makes a new X25519 key pair, derives a key from the
  shared secret with **HKDF-SHA256** (RFC 5869) and seals the content key with it;
- the content is sealed with keys derived from the content key: **SHAKE256** as the key stream with a new random nonce, then
  **HMAC-SHA256** over everything (encrypt, then MAC); the tag is checked before anything is opened.

This is not a FIPS-validated module, so a hub in FIPS mode ([fips.md](fips.md)) refuses to carry conversations. The hub only relays public keys, so a hub you do not control could hand out a key of its own; carry
conversations only through a hub you run. The private key is used in plain Python arithmetic, which is not constant-time; it opens only
conversations sent to that computer.

## What cleaning cannot promise

The patterns catch the usual shapes of keys and passwords and the values your computer keeps; they cannot know everything that is private.
A conversation that read a customer's file, a private note or a secret in a form no pattern knows still carries it. Turn carrying on only
for projects where that is acceptable, and only between your own computers.

## Not tried yet

Nothing here has run between two real computers. Untried: real Claude Code, Codex and OpenCode resuming a carried conversation (Claude Code
keeps conversations under a folder named after the working folder with every other character changed to `-`; a very long folder name may be
shortened by Claude Code in a way this does not follow), Windows to Linux folder changes inside the conversation, OpenCode's import keeping
the conversation's id, and very large conversations (the hub takes at most 24 MiB once sealed).
