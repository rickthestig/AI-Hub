# Repair proposals verified before approval, hub 1.168.0 with client aihub-1.85.0 - 2026-12-21 (Claude Duet)

What changed: MAINT-FIX from the next delivery sequence. hubstore/maint_fix.py (new tables mf_settings, mf_repairs): opt-in per scheduled test
(attempts 1 to 5, optional suite check); a failing scheduled run opens a repair that reproduces it on the same revision (a pass ends it as
flaky); a patch is a proposed change (board task via maint_fix_ask_board with the output quoted as data, auto-attached when it names the
repair id, or maint_fix_attach); verification applies the patch to the latest revision in the hub (reproducing again first when the project
moved), stores the changed files as blobs readable only by the testing computer (staged_by) and queues the failing check, then the suite, with
an overlay; a failed verification records the patch as failed and waits for another until the budget is spent. hubstore/proposals.py gained
DECIDE_GUARDS and ITEM_EXTRAS: a repair's patch lands in Approvals only while verified on the latest revision and unchanged; a failed patch
never lands. hubstore/maint_tests.py: _plan takes a revision, an overlay, a check and its fingerprint for repair runs, which stay out of the
schedule's own report. Client aihub-1.85.0 lays the overlay over the downloaded revision. Portal: repairs under each scheduled test
(settings, Ask the board, Attach, Verify again, Evidence, Close) and the repair's line in Approvals.

How it was checked: hub_tests/maint_fix_cases.py (7: reproduce, patch, verify with suite and land; stale base and verify again; flaky; budget
spent blocks the yes; second patch after a failed one and attach by hand; the board task; off by default), the proposals and scheduled tests
cases, the full hub and client suites in the cloud copy (only the known cloud-only failures).

Open: nothing has run on a real computer. Risks: a board worker in a project without staging saves directly instead of proposing; the patch
text blobs stay until the blob clean-up removes unreferenced ones.

Next action: once aihub-1.85.0 is on eg-server, turn repairs on for one scheduled test, break its test on purpose, ask the board for a patch
and approve it after the evidence shows both results.
