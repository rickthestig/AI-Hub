# Agent flight recorder (hub 1.127.0)

The flight recorder keeps a record of what each agent did on the hub: its calls and saves, board work, what it showed in Agents now and the
results it reported, with the agent, model, computer, key, person, project, board task and session behind each one. Each entry's details are
encrypted, and the entries are chained by hash, so a changed or removed entry shows when the chain is checked. Find it in **Settings,
Security, Flight recorder**. Code: [`hubstore/flight_recorder.py`](../hubstore/flight_recorder.py),
[`static/js/flight-recorder.js`](../static/js/flight-recorder.js), [`static/js/me-flight.js`](../static/js/me-flight.js); tests:
[`hub_tests/flight_recorder_cases.py`](../hub_tests/flight_recorder_cases.py).

## Where it reads from

The recorder never sits in an agent's path: it reads in the background, every few seconds, from what the hub already keeps, so it never
slows down or blocks an agent and current agent connections are unchanged.

| Source | Becomes | Notes |
|---|---|---|
| The audit trail ([`hubstore/audit_trail.py`](../hubstore/audit_trail.py)) | `change`, `read` or `refused` entries | Saves (`checkpoint`, `patch_files`, `restore_revision`) add the model, computer and summary the save recorded. Reads only when the setting is on and the audit trail records reads. Keys turned away at the door, sign-ins and the recorder's, detections' and person-page reads are left out. |
| The portal and a person's own browser | `change` entries | Only what steers agents: stop and resume, key revokes and guardrails, hand-offs, approvals, deploy approvals, Start fresh and every board change. Other portal clicks stay in the audit trail only. |
| The board's events (`board_events`) | `board` entries | With the task's title, status, project and the agent, model and computer it was given to. |
| Agents now (`agent_status`) | `status` entries | One entry each time an agent's state or task changes. The `agent_status` call itself is not recorded twice. |
| Reported results (`agent_results`) | `result` entries | Cut to 2,000 characters; can be turned off. |

A session that works on a board task carries that task to its later entries, so **This task** shows a task's whole story: the board's
events, the hand-off, the agent's saves and its result.

The first look after the update reads the audit trail and the board back as far as the kept days, and only notes what Agents now shows. While
the recorder is off, its read mark keeps moving, so turning it back on records nothing from the time it was off.

## The timeline

Settings, Security, Flight recorder shows the newest entries first, with filters for agent, computer, project and kind, a search (operation,
agent, computer, key name or model) and **This agent**, **This task** and **This session** buttons on each entry. **Show older** pages back.
On a team hub each person also sees their own agents' entries on their own page (**Your agents' record**), without key ids.

## Evidence

- **Check the chain** checks every kept entry from the oldest one (or the last pruned entry's hash, kept as the anchor): each entry's hash is
  SHA-256 of the previous hash, a newline and the JSON array `[id, at, source, kind, op, outcome, project, task, session, agent, model,
  computer, key, key_label, person, user, ref, body_hash]`, where `body_hash` is SHA-256 of the details before encryption. It also counts
  details that no longer open (a replaced web token or another hub's key); the chain still holds for those.
- **Export JSON** and **Export CSV** give the entries shown by the filters (up to 50,000), each with its hash and the hash before it, plus the
  chain check and how the hashes work. The panel shows the file's own SHA-256 so it can be noted down with the file.
- A **detection case** ([docs/detections.md](detections.md)) shows what its key did from an hour before its first match to an hour after
  its last, with **Export as evidence** for that window.
- Project and person data exports ([`hubstore/data_rules.py`](../hubstore/data_rules.py)) include their recorder entries.

## Encryption

Each entry's details are encrypted with the data key ([docs/encryption.md](encryption.md)) when encryption at rest is on, and with the hub's
seal key (from the web token) when it is off. Turning encryption at rest on or off never changes the chain, since the hash covers the details
before encryption; older entries keep opening with the key they were written with. Only if neither key can be had are details kept plain,
and the panel says so (the compliance report shows the recorder as partial then).

## Retention and legal holds

Entries are kept 365 days by default (30 days to 10 years, owners change it). Pruning runs once an hour, removes the oldest entries first and
stops at the oldest entry a legal hold covers (its project, person or key), so nothing after a held entry goes either. The last pruned entry's
hash is kept so the chain check still starts from a known point.

## Settings and who can see it

| Setting | Default | |
|---|---|---|
| On | on | Off keeps what was recorded and records nothing new. |
| Days kept | 365 | 30 to 3650. |
| Agents' reads | off | Only where the audit trail records reads. |
| Results | on | Agents' reported results. |

Portal only (no agent key reaches it). Owners, security admins and auditors read, check and export; only owners change its settings. A person
on a team hub sees only their own agents' entries on their own page. Exports are recorded in the audit trail.

## Not tried for real

Real agents on real computers, a real legal hold over a year, a real browser, PostgreSQL storage (plain SQL; the `user` column is quoted by
`pgsql.py`).
