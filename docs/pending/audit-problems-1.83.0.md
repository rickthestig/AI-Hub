# Logs for refused and failed actions - 2026-12-08 (Claude Duet)

Hub 1.83.0 (client unchanged, aihub-1.34.0). Every refused or failed action now says what was attempted, why it was stopped, and who did
it: the person, the key, the agent, its session and the computer, with the project and the time. It shows on Settings, Security, Audit
trail and goes into its exports.

- Why (hubstore/audit_trail.py): each refused or failed entry has detail.reason, one word from AT_REASONS, and detail.why, the hub's own
  message (up to 500 characters, was 200), with anything that looks like a secret removed (hubstore/redact.py). audit_trail_reason(error)
  picks the reason from the exception: permission, guardrail, rate_limited, locked, secret, stale_base (a save on an older revision),
  removal_guard, legal_hold, git_link (a Git link rule), quota, save_check; a failure is invalid or error (with error_type). An exception may
  name its own reason with an audit_reason attribute. A long detail is cut around reason and why, never through them.
- Refused, not failed: a stale base ("Conflict:"), a legal hold, a Git link rule and a storage quota were recorded as failed before; they
  are refusals now, so they count under Refused and the per-address cap on refused calls.
- Failed reads and check-ins by keys (hubweb/audit_web.py) are recorded too, even with reads off, once per 10 minutes for the same key,
  operation and target, so a client stuck in a loop cannot fill the trail. Portal reads stay out.
- Sign-in pages, the Guard and refused-call counts give a reason too: sign_in, key (a key turned away), permission, rate_limited,
  many_refused.
- Background work (audit_trail_problem, never raises; later=True inside another transaction, written by audit_trail_flush from the audit
  thread and before each list, export or summary):
  - task_failed: a sync, deploy or run a computer reported failed, under that computer's key, with the error lines of its log and who asked.
  - handoff_failed and handoff_declined: a project handoff another computer failed or declined, with its reason and the sender.
  - prompt_handoff_failed and prompt_handoff_declined: a quick task, routine run or board task an agent failed or declined, with the agent
    and the start of the reason (300 characters, secrets removed). An out-of-usage failure that the router passed on is recorded too.
  - board_needs_you: a board task the agents could not finish, under the board agent (and its computer) that last had it.
  - git_link_failed (the first failure in a row, and when it alerts), git_link_paused (a conflict) and git_checks_failed.
  - routine_failed, backup_failed and offsite_copy_failed.
  - approval_declined: what the owner or a maintainer declined, under the key that asked (the decision itself stays under whoever decided).
- Filters: outcome problems (refused or failed), reason, and who now also matches an agent's or a computer's name. The CSV export has
  reason and why columns after via; the JSON export and filters carry reason.
- audit_trail_problems(days, project): counts by reason, operation, agent, computer and person with the newest ten. Admin read,
  unaudited; owners, security admins, auditors (admins._READS) and admin API keys with the audit scope.
- Portal (static/js/audit.js, style.css): Result has "Refused or failed", a Reason filter, a line above the list with the last seven days'
  counts and a button per top reason, each refused or failed entry shows its reason as a pill and a "Why:" line.
- Nothing secret is stored: the why passes through redact(), arguments go through summary() as before, and no reply, prompt or file
  content is kept beyond a failure's first 300 characters.
- Tests: hub_tests/audit_problems_cases.py (18). No new tables or columns.
