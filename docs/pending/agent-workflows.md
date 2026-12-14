# Agent attribution, recovery and project workflows - 2026-12-13 (Codex)

Client 1.42.0 detects the CLI session and supports --agent. Revision 499 had an empty model and a key named claude desktop. History labels the key separately. Offline push queues one snapshot and retry --wait resends on reconnect.

Added retention, key hygiene and secret check drafts, project links, three starter templates, deployment status, connection checks, quick task performance, optional completion-based routing tie breaks, memory comparisons and board dependency navigation.

Tested in a separate copy of 499. Chrome passed 286 layouts plus desktop and phone workflow checks. Verified attribution in History, CLI offline snapshot creation, recovery and routing. 30 focused cases passed. The Windows hub and client suites reproduced the same 24 and 21 failures/errors respectively as before, with no new failing cases.

Next verify deployment and the checkpoint label. Routing is opt-in. Templates create starter files in a follow-up save. Offline snapshots use the standard client size limits.
