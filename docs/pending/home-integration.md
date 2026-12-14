# Home and staged integration checks - 2026-12-14 (Codex)

Home opens at the portal root. Projects remains available at #projects. Home shows the work queue, decisions, recent projects, worker health and pending integration results according to portal permissions.

Hub client 1.50 adds opt-in per-project checks for OpenCode proposals. The receiver tests disjoint edits against the same base in a fresh offline profile. An operator can allow one repair per attempt. The Hub rechecks the candidate when the proposal is submitted. Pending results survive restarts and are flagged for retesting when the project or proposal set changes. See deploy/opencode/README.md.
