# Carry a conversation to another computer, hub 1.171.0 with client aihub-1.86.0 - 2026-12-21 (Claude Duet)

What changed: round-two big feature 8 (Erek, Dec 21: "Work on this" on the task "Carry a conversation to another computer"). A handoff can
take the sending computer's agent conversation along, sealed for the receiving computer; off by default (transcripts can hold secrets).
Hub: hubstore/conversation_carry.py (new tables conv_carry_rules, conv_carry_keys, conv_carry; device ops conversation_key_set,
handoff_conversation_keys, handoff_conversation_put, handoff_conversation_get, computer key only; portal ops conversation_carry_get/set/
withdraw), the handoff rows say what came with them (hubstore/handoffs.py), the project's access panel has the switch and a handoff row a
Withdraw conversation button (static/js/handoffs.js). Client aihub-1.86.0: aihubclient/conversation_carry.py (X25519, HKDF-SHA256, SHAKE256
stream with HMAC-SHA256; Claude Code and Codex session files, OpenCode export and import, agents.<name>.carry for others),
aihubclient/carry_redact.py (the hub's patterns), `modelswitch.py send --with-conversation`, `carry accept on|off|status|send`, and
`pickup` opens and carries it on. Docs: docs/conversation-carry.md, client/SETUP.md, docs/security-overview.md.

How it was checked: hub_tests/conversation_carry_cases.py (9: wiring, each switch needed, sent once and fetched once by the claiming client,
a copy sealed for another client, content gone when the handoff ends or the setting goes off or after 72 hours, one person's keys only,
the portal setting audited, the client's patterns equal the hub's, and two computers end to end through the real store with a Claude Code
conversation holding a secret and the sender's folder) and client/tests/test_conversation_carry.py (12: RFC 7748 vectors, sealing and
tampering, cleaning, send with and without the flag and "always", pickup with and without accepting, Codex, a foreign conversation, an
export and import agent); the full hub and client suites in the cloud copy (only the known cloud-only failures).

Open: nothing has run between two real computers or with real agents. Risks: Claude Code's folder naming for very long paths; Windows to
Linux folder changes inside a conversation; OpenCode's import keeping the id; the patterns cannot catch every private detail; the hub
relays the public keys, so only a hub you run should carry conversations.

Next action: `aihub.py update` (aihub-1.86.0) on two computers, tick the switch on one test project, `modelswitch.py carry accept on` on the
receiver, then `modelswitch.py send --to THAT_COMPUTER --with-conversation` from a Claude Code conversation and `pickup` there.
