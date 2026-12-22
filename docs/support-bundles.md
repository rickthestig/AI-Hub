# Support bundles (hub 1.182.0)

When something goes wrong and you want to report it (a GitHub issue, a message to whoever helps you), a support bundle gives you one
redacted file with what the hub knows about it, and you decide what goes in.

## Making one

Work Log, Support bundle. Pick a project in the Work Log filters for its deploy state, and give a board task id for its Work Log. Choose how
many hours to look back (1 to 336) and press Preview bundle. Each section shows what it holds and opens to show its content:

| Section | In by default | What it holds |
|---|---|---|
| The hub | yes | Hub version, Python version, SQLite or PostgreSQL, operating system family |
| Worker versions | yes | Each computer's client version and agents, named computer 1, 2 and so on |
| Flight recorder timeline | yes | When, kind, operation, outcome, agent and model: no bodies, keys, people or sessions |
| Flight recorder details | no | What each entry did, redacted: can hold prompts and file names |
| Deployment gate | yes | Deploy state per home computer, its steps, failed step and revisions |
| Deploy log lines | no | The end of the last deploy log and its errors, redacted |
| Work Log of the task | yes | Outcome, attempts (stage, agent, model, time, status) and event kinds |
| Task text and outputs | no | The task's title, event texts, replies and output tails, redacted: can hold prompts and file contents |

Untick what you don't want, tick an off-by-default section only after reading its preview, then Download bundle.

## What is taken out

Everything goes through the hub's secret patterns (keys, tokens, passwords, private keys), then private paths (home and user folders),
email addresses and IP addresses are replaced, and every name that points at your hub (computer hostnames and key labels, people, project
names and ids) becomes a placeholder such as `computer 1` or `project A`. Patterns are not certainty: read the file before you share it.

## Sharing

The hub never sends a bundle anywhere. Downloading it is the only way out, and sharing it is your own act. Previews are kept for a day;
each export is recorded with the sections it kept (`support_bundles`).

## Operations

`support_bundle_preview(project_id, task_id, hours)`, `support_bundle_export(id, sections)`, `support_bundles()`. Admin operations; export
is audited.
