# Project decisions for agents

Hub 1.179.0. P1 MEMORY of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

Each project keeps a reviewable history of decisions: instructions for agents, each with its evidence, the revision it was made on, its
owner and an optional expiry. Board, Work Log, **Decisions** (with a project picked).

## A decision

- **Text**: one instruction, such as "Use the v2 orders API for checkout".
- **Evidence**: up to ten of a revision, a file, a hub item or a note.
- **Revision**: the revision it was made on (default the latest). **Owner**: who answers for it. **Expiry**: after so many days it stops
  counting.
- **Replaces**: a decision it takes the place of. The old one stays in the history, marked replaced and pointing at the new one, and never
  goes into a new packet. A decision can also be withdrawn.

## Packets

For each piece of board work, the hub builds a small packet: the active decisions that fit the task best (by shared words), within about
1,600 characters, each naming its decision id, revision and owner. It goes into the work prompt. **Show packet** shows the packet for any
task text, with its size in tokens against handing over every decision and memory of the project.

## Access

Every read checks the caller's access then: a key whose grant or project membership was removed gets nothing from its next call. Projects a
key may not read answer as not found.

## Operations

For keys and the portal (the hub names the caller): `decision_add(project_id, text, evidence, revision, owner, expires_days, replaces)`,
`decision_withdraw(project_id, id, note)`, `decisions_list(project_id, history)`, `decision_packet(project_id, task, max_chars)`.
