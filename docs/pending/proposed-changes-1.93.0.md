# Proposed changes - 2026-12-08 (Claude Duet)

Hub 1.93.0 (client unchanged, aihub-1.36.0). Agents can propose a change to a project that waits for review before it lands. Details:
docs/proposed-changes.md.

- New MCP tools: propose_change, proposals_mine and proposal_withdraw. A proposed change is kept with its edits and checked against the latest
  revision; nothing in the project changes until someone approves it.
- Proposed changes go through the Approvals inbox that already exists (new kind: change), on the Projects front page widget, Settings,
  Approvals and, for maintainers, their own page. Show changes gives the diff. A yes lands it as a new revision under the proposer's key.
- New project setting, Changes wait for review (Settings tab, off by default): pick which keys, computers, agents, people and groups must
  propose instead of saving, with defaults for the owner's keys and, on a hub for more than one person, everyone else's.
- New tables change_review and change_proposals.
- Not tried yet with a real agent on eg-server, in a real browser or with a real second person.
