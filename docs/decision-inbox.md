# Decision inbox

Hub 1.174.0. P0 DECISION-INBOX of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

Home's **Needs your attention** shows one entry per incident instead of one per Approvals item. Items about the same thing are one incident:

- a repair's proposed changes (`repair:<id>`);
- a project's held deployments (`deploy:<project>`);
- the same ask repeated (same kind, project and wording, numbers aside);
- every other change, clash or Git item on its own.

An entry says how many times it came ("came 3 times") and whether something changed since you last looked.

## The review page

Tap an entry to open its page (address `#decision/<key>`, so it comes back after a sign-in, a reload or a lost connection):

| Part | What it shows |
| --- | --- |
| Next safe action | What to do now, in one line. |
| Risk | A newer revision since you looked, the change made on an older revision, files removed, conflicts, a repair not verified, whether a yes deploys. |
| Evidence | The changes in the order to read them, with files marked as read and notes on a line ([reviewing changes](reviewing-changes.md), hub 1.243.0); a repair's failing run and the fix's passing run (and the suite). |
| Cost | The cost ledger's board attempts behind the change: settled, still unknown, estimated. |
| Who decides | Who may say yes, and who asked. |
| History | Deferred, brought back, notes. |

Approve and Decline are the ordinary Approvals yes and no (Decline on an incident with several items declines them all). **Defer a day**
puts the incident aside until then and remembers the revision you looked at it on.

## A newer revision

When a newer revision arrives after you looked at or deferred an incident, its page says so and that the earlier verification no longer
counts. For a repair, the yes is refused until it is verified again on the latest revision (the repair's own guard,
[repair proposals](repair-proposals.md)), so an old approval cannot land a stale fix.

## Operations

Admin: `decision_inbox()`, `decision_page(key)` (a key or any Approvals item id), `decision_defer(key, hours)`, `decision_reopen(key)`,
`decision_looked(key)`, `decision_note(key, what)`. Deferring and notes are audited.
