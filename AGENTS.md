# Project instructions

Read AI_CONTEXT.md before changing this app. Consult relevant README.md sections as needed. Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration, or live SQLite data. Preserve live services, project history and existing credentials.

Before ending a task or handing off: write a new note, docs/pending/<short-name>.md: first line `# Title - YYYY-MM-DD (who)`, then one or two sentences on what you changed, how you checked it, and under `## Still open` one point each for what is left. Take your section out of docs/in-progress.md, delete the lines of docs/open-items.md you settled, and change the lines of AI_CONTEXT.md that are no longer true. The hub folds notes into docs/history.md, one line each, and keeps what is open. Then push to this AI Hub project and verify the revision with `status`.

## Delegation for Hub development

For substantial Hub changes, check board assignments, locks, scratchpad intent and the current revision. Split independent, low-risk work into small tasks with named files, acceptance tests and a budget. Use approved lower-cost OpenCode workers when available. Keep secrets, access decisions, final review and integration with the controller. Review each returned diff and run the relevant tests locally before accepting it. Report failed or unavailable delegation honestly.

A board manager uses only its board assignments and routing policy. Never start a second delegation chain. A worker completes its own assignment without spawning more workers. Skip delegation for tiny changes, overlapping edits or tasks without authorization or budget.

For the Hub codebase, read AI_CONTEXT.md first. Record proposals and their author in docs/orchestration-roadmap.md. While you build, keep one section in docs/in-progress.md (who, base revision, paths, what blocks it). When you finish, take that section out, leave one note in docs/pending whose heading `## Still open` holds what is left, and take a built proposal out of the roadmap. The hub folds notes into one line each by itself (docs/tidy-docs.md). Preserve other agents' work.
