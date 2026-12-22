# The cost ledger, hub 1.173.0 - 2026-12-21 (Claude Duet)

What changed: P0 COST-LEDGER. hubstore/cost_ledger.py (tables cl_attempts, cl_reports, cl_state): cl_sweep takes each new board_attempts row
once (estimate from route_rules reserve_usd, month in the Usage and cost time zone) and moves held/unknown attempts on; reports reach it through
usage_cost.UC_ENTRY_HOOKS from usage_tokens_report entries with handoff/attempt, seq, final (only the key the hand-off was sent to or claimed
by); settle once, corrections counted as adjustments; ops cost_ledger and cost_ledger_attempt (admin reads); report_usage takes handoff,
seq, final; Work Log, Cost ledger in the portal.

How it was checked: hub_tests/cost_ledger_cases.py (5: out-of-order, duplicate and corrected reports settle once; a retry has its own
identity; unknown cost carried across a restart and a new month, then settled by a late report; only the hand-off's key reports, unpriced
tokens shown; ops); usage_cost cases; the full hub suite.

Open: the client does not send handoff with its transcript reports yet, so client-only board work stays unknown in the ledger; not opened in a
real browser. Risks: an attempt with no reports at all is unknown forever until one arrives (by design); first look takes 45 days of attempts.

Next action: open Work Log, Cost ledger on the real hub after board work; consider a client change that tags board hand-off sessions.
