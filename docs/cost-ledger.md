# Cost ledger

Hub 1.173.0. P0 COST-LEDGER of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

[Reserve per assignment](setup-discovery.md) holds an estimate for each active board hand-out. Provider usage arrives later, sometimes twice,
out of order or corrected. The cost ledger reconciles the two for each attempt and keeps four amounts apart: **estimated**, **held**,
**settled** and **unknown**. An estimate is never added to a cost.

## Attempts

Every time the board hands work out (breakdown, work, review, fix), it records an attempt. A retry is a new attempt with its own id
(`att:<number>`). The ledger takes each attempt once, with:

- the estimate that held for its project at that time (the reserve per assignment; none when no reserve is set);
- its month, in the Usage and cost months (Settings, Usage and alerts, time zone).

## Reports

A usage report counts for an attempt when it names the hand-off: `usage_tokens_report` entries (from a computer) and the `report_usage` tool
take `handoff`, `seq` and `final`. Only the key the hand-off was sent to, or that took it, can report on it; other reports are not counted
for it (they still count in Usage and cost).

- Each report is kept by attempt, key and event. The same event with the same seq is a duplicate; a lower seq arrived late. Neither changes
  anything. A higher seq is a correction and replaces the report.
- A report is priced from Usage and cost's price list when it has no cost of its own. Tokens of a model without a price are shown as
  unpriced, never guessed.

## States

| State | Meaning |
| --- | --- |
| Held | The work is still out. Its estimate is held. |
| Settled | A final report came, or the work ended and the reports went quiet for 6 hours. It settles once: a later correction changes the amount and is counted as a correction, never a second settlement. |
| Unknown | The work ended and nothing (or nothing final) came. It stays unknown, in its own month and under "still unknown from earlier months", across restarts, until a report settles it. The hub stops looking at it two days after the work ended (1.238.0); a report that comes later still settles it. |

## Where

Board, Work Log, **Cost ledger**: the month's totals, the unknown attempts carried from earlier months, and each attempt with its estimate,
state, cost and number of reports. Ops (admin): `cost_ledger(month, project)` and `cost_ledger_attempt(id)`.

## Not yet

The AI Hub client does not yet send `handoff` with the token reports it reads from transcripts, so board work reported by the client alone
lands as unknown in the ledger (it still counts in Usage and cost). Agents and harnesses that know their hand-off can report with
`report_usage` and `handoff`.
