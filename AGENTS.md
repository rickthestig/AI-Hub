# Project instructions

Read AI_CONTEXT.md before changing this app. Consult relevant README.md sections as needed. Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration, or live SQLite data. Preserve live services, project history and existing credentials.

Before ending a task or handing off: write what you changed, how you checked it, what is still open and the next action in a new note, docs/pending/<short-name>.md (first line `# Title - YYYY-MM-DD (who)`), and change the lines of AI_CONTEXT.md that are no longer true. AI_CONTEXT.md is the short state page; the hub merges notes into docs/history.md. Then push to this AI Hub project and verify the revision with `status`.

## Delegation for Hub development

For substantial Hub changes, check board assignments, locks, scratchpad intent and the current revision. Split independent, low-risk work into small tasks with named files, acceptance tests and a budget. Use approved lower-cost OpenCode workers when available. Keep secrets, access decisions, final review and integration with the controller. Review each returned diff and run the relevant tests locally before accepting it. Report failed or unavailable delegation honestly.

A board manager uses only its board assignments and routing policy. Never start a second delegation chain. A worker completes its own assignment without spawning more workers. Skip delegation for tiny changes, overlapping edits or tasks without authorization or budget.

For the Hub codebase, read AI_CONTEXT.md first. Record proposals and their author in docs/orchestration-roadmap.md. Mark active IDs in AI_CONTEXT.md and update docs/in-progress.md with scope, evidence, blockers and next action on every change. Move completed or replaced entries to docs/plan-archive.md, link their successor and remove stale active rows. Preserve other agents' work.
