# Repair proposals verified before approval (hub 1.168.0, client aihub-1.85.0)

MAINT-FIX, the second of the four requested priorities in the [next delivery sequence](orchestration-roadmap.md#next-delivery-sequence).
It builds on [scheduled tests](scheduled-tests.md) and [proposed changes](proposed-changes.md). Off by default, per scheduled test.

## Turning it on

Work Log, pick the project, Scheduled tests. Under a scheduled test: **Propose repairs when it fails**, how many patches to verify (1 to 5,
default 2) and, optionally, a **suite**: the name of a second computer check that must pass too (the project's required suite). Only
failures after it is turned on open a repair, and one repair is open per scheduled test at a time.

## What happens

1. **Reproduce.** When a scheduled run fails as a test failure (not an infrastructure failure, a time-out or a missed run), the hub opens a
   repair and runs the same check again on the same revision. A pass means the failure did not reproduce: the repair ends as flaky and
   nothing is proposed. An infrastructure failure blocks it.
2. **A patch.** A patch is a proposed change for the project. **Ask the board for a patch** writes one board task: the failing output is
   quoted as data, and the agent is asked for a proposed change, not a save. Any agent's proposed change that names the repair's id
   (`mfr_...`) in its title or body is attached by itself; any other waiting change can be attached by its `change:` id.
3. **Verify in isolation.** The hub applies the patch to the latest revision itself. When the project moved on since the failure was
   reproduced, it reproduces the failure on the newer revision first. The patched files are stored as blobs that only the testing computer
   may read. The computer downloads the revision into a fresh temporary folder, lays the patched files over it, and runs the failing check,
   then the suite, by the scheduled test's own rules (its image, network and time limit). The project itself does not change.
4. **Ready for a decision.** **Evidence** shows the failure on the base revision, the reproduction, the patch's diff and the results with
   the patch. The proposed change waits in Approvals, where its line names the repair and its state.

## What blocks the yes

Approvals lands a repair's patch only while the repair is verified, on the project's latest revision, and the patch is still the one that
was verified. Otherwise the yes is refused with the reason:

- **Not verified yet**, or **verification failed**: a patch that failed verification never lands, even after the repair moves on to
  another patch.
- **Stale base**: the project moved on after verification. **Verify again** reproduces on the new revision and verifies once more.
- **Budget spent**: each repair verifies at most its number of patches and asks for at most 4 computer runs per patch (plus the first
  reproduction). Then it is blocked.

Landing the change is the merge. Deploying it stays the project's own deploy rules and approvals, a separate decision.

Admin calls: `maint_fix_set`, `maint_fix_get`, `maint_fix_view`, `maint_fix_attach`, `maint_fix_ask_board`, `maint_fix_verify`,
`maint_fix_close`.

## Not done yet

- Nothing has run on a real Docker host; a computer needs aihub-1.85.0 to lay a candidate over a revision.
- The suite check's commands are bound at its first repair run, like the scheduled check's.
- A board worker in a project that saves directly (no staging) saves instead of proposing; ask for a proposed change in such projects, or
  attach one by hand.
