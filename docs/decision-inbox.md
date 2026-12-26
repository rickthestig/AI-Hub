# Decision inbox

Hub 1.174.0. P0 DECISION-INBOX of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

Home's **Needs your attention** shows one entry per incident instead of one per Approvals item. Items about the same thing are one incident:

- a repair's proposed changes (`repair:<id>`);
- a project's held deployments (`deploy:<project>`);
- the same ask repeated (same kind, project and wording, numbers aside);
- a plan that waits for your look (`plan:<item>`, hub 1.264.0): it opens the plan's own page ([agent-board.md](agent-board.md#look-at-the-plan-first-hub-12640));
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

## Several small things together (hub 1.263.0)

In Settings, Approvals and in the Approvals panel on Home, lessons, suggestions and changes to hub-wide memories have a tick in front. Tick some, or **All shown**, and press **Keep** or **Drop** once.
Deploys, changes, removals, computers and people have none: they are decided one by one.

- Each is decided the way a single one is, by the same rights, and shows on its own under Recently decided.
- Left out, with the reason: one that was decided already or changed since the list was loaded, one that looks like [planted instructions](planted-instructions.md), and a memory change that deletes a
  memory or that is older than the memory now. Look at those by themselves.
- One **Undo** brings back every lesson and suggestion you dropped together, for as long as for a single one. A dropped memory change can't come back, so the hub asks first. Keep has no Undo.
- Keep asks for a sign-in from the last minutes, as Approve does.

## Operations

Admin: `decision_inbox()`, `decision_page(key)` (a key or any Approvals item id), `decision_defer(key, hours)`, `decision_reopen(key)`,
`decision_looked(key)`, `decision_note(key, what)`. Deferring and notes are audited. `approvals_keep_many(items)` (a fresh sign-in) and `approvals_drop_many(items)`: 1 to 100 lessons, suggestions and
memory changes, each `{id, at}` as `approvals_inbox` gave it; the answer names the ones left out and why.
