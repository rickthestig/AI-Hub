# Rules for agents

Hub 1.179.0 as "project decisions"; since hub 1.263.0 they reach every agent that starts with the hub, and are called **Rules for agents**.

A rule is one short instruction from you for whoever works on a project, such as "Use the v2 orders API for checkout" or "Never touch deploy/ without asking". Open a project, **Tools**,
**Rules for agents** (also in the Work Log's tools; a search for Decisions still finds it).

## Where a rule reaches

- Agents on the board, with their work.
- Agents that ask the hub at the start of their work, on any computer: `brief_me` has a part of its own for them, the first one; `project_state` and `start_page` carry them as `rules`; the MCP tool
  `project_rules(project_id, task)` gives them all, the ones that fit the task first. In a short `brief_me` a long rule is cut and says so; `project_rules` has it whole. The Agent Kit's rules tell agents to read them.
- Quick tasks, conversations and routines about a project. The rules stand at the end of the prompt when the computer takes it. A later message in a conversation brings only the ones added since the last
  one a computer took, and names the ones that no longer hold. When that message failed, its rules come again.

An agent that never asks the hub does not see them, and the hub cannot tell whether one follows them. A rule is never written into the project's files or its start page, since files can be public.
A quick task that is about no project gets none.

## A rule

- **Rule**: one instruction, up to 1,000 characters.
- **Holds for**: this project, or every project. Only the hub's owner gives one for every project, in the portal.
- **More**: why it holds (a file, a revision number or a few words), how many days it lasts, and which rule it takes the place of. The old one stays in the history and goes to nobody.
- **Take back** ends it. Show earlier ones to see what was replaced, taken back or ran out.

What you ask for in a review of a change is offered as a rule by itself ([lessons.md](lessons.md)). A rule that a key added and not a person says so wherever an agent reads it.

## Packets

An agent gets a small packet: the active rules that fit the task best (by shared words), within about 1,600 characters, each naming its id, its revision and who gave it. **See what an agent gets** shows
it for any task.

## Access

Every read checks the caller's access then: a key whose grant or project membership was removed gets nothing from its next call. Projects a key may not read answer as not found. A read-only key reads
rules and gives none. When a project is deleted its rules go with it; a project's export holds them.

## Operations

For keys and the portal (the hub names the caller): `project_rules(project_id, task)`, `decision_add(project_id, text, evidence, revision, owner, expires_days, replaces)`,
`decision_withdraw(project_id, id, note)`, `decisions_list(project_id, history)` (`for_all`: the ones for every project), `decision_packet(project_id, task, max_chars)`. For the owner, `project_id` ""
means every project. Code: `hubstore/decision_memory.py`, `hubstore/agent_rules.py`, `static/js/agent-rules.js`.
