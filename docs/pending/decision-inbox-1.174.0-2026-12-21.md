# The decision inbox, hub 1.174.0 - 2026-12-21 (Claude Duet)

What changed: P0 DECISION-INBOX. hubstore/decision_inbox.py (tables di_pages, di_items, di_events): decision_inbox folds approvals_inbox's
waiting items into incidents (repair, project deploy, repeated ask, else the item), counts repeats from every item ever folded, keeps
deferred apart; decision_page builds evidence (review_diff files, maint_fix_view runs), risk, cost (cost ledger attempts through
prompt_handoffs.worker_proposal), owner, next safe action and history; decision_defer/reopen/looked/note. A newer revision than the one looked
at or deferred on voids the earlier look; a repair's guard already refuses the stale yes. Portal: Home rows per incident (Deferred group),
approvals.js approvalsDecisionOpen dialog, route #decision/<key> (route.js via approvalsDecisionHash), reread on online and visibilitychange.

How it was checked: hub_tests/decision_inbox_cases.py (4: a deferred repair comes back to the same diff and a newer revision voids the old yes;
a decline through Approvals and the page still opens; three held deploys collapse into one entry; ops); the full hub suite.

Open: not tried on a real phone or browser; no server-side collapse of the phone alerts themselves (the phone already replaces alerts by tag).
Risks: incident keys for "same ask" use wording with numbers removed, so two different asks with the same words fold together.

Next action: open Home on a phone with a waiting repair, defer it, save a revision, come back to the page.
