# Incidents: the service recovery workspace (hub 1.188.0)

When several services fail at once, the Incidents panel puts what the hub sees in one place, so you can find where it started and decide what
to do.

## Signals

The hub gathers, read-only: failed scheduled tests (the schedule's own runs), failed deploys on home computers, releases that release
safeguards paused, and alerts sent in from a monitor (`incident_alert`, kept as text with keys taken out). An alert that says the same thing
again (the same project and text once numbers, ids and times are taken out) is counted on the first one.

## Incidents

Work Log, Incidents, Look for incidents (1 to 168 hours back). Projects that use one another (the project graph and contract files) and fail
in that time are one incident; an unrelated failure is another. Each incident shows:

- per project: its signals with their counts, its last known healthy revision (the newest that passed its observation after going live,
  else the newest its scheduled test passed on) and the revisions saved since;
- evidence: what was observed (a run that failed on a revision, a deploy that failed, an alert and how often);
- suspected causes, each with why: a provider that fails upstream of its users, changes since the last healthy revision;
- a suggested runbook: which project to look at first and what to compare;
- the timeline of signals, saves and decisions.

## Remediation

Nothing changes on its own. Propose pause (no new hand-outs, merges or deploys for that project) or bring back the healthy revision (saved as
a new revision on top, only when going back is known to be compatible: the same compose file and data schema, docs/release-safeguards.md).
A proposed step runs only when the owner approves it, with a fresh sign-in; it can be declined. Close the incident with a follow-up note;
the note, the decisions and the timeline stay for review.

## Operations

`incident_alert(project_id, text, source)`, `incident_scan(hours)`, `incident_get(id)`, `incidents_list(state)`,
`incident_remediation_propose(id, project_id, action)`, `incident_remediation_approve(id, remedy, approve)`, `incident_close(id, follow_up)`.
Admin operations; approving a remediation is the owner's, with a fresh sign-in.
