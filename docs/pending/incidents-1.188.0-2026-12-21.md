# Incidents, hub 1.188.0 - 2026-12-21 (Claude Duet)

What changed: INCIDENT (longer-term features, wave 2). hubstore/incidents.py (tables in_signals, in_incidents, in_remedies): signals from
failed own scheduled-test runs, failed sync tasks, paused release runs and incident_alert (duplicates by a fingerprint of project, kind and
text without numbers or ids); incident_scan joins failing projects linked by contracts._consumers into one incident (union-find, open
incidents kept and grown); incident_get (healthy revision from release_good or passing runs, changes since, evidence apart from suspected
causes, runbook, timeline); remediation pause (automation_control.control_pause) or restore (restore_revision of the healthy revision when
release_guard.rg_compatible says so), proposed then approved by the owner with step-up; incident_close with a follow-up. Portal: Work Log,
Incidents.

How it was checked: hub_tests/incidents_cases.py (3: three services that use one another fail and are one incident while an unrelated failure
is another, three alerts are one signal counted three times, healthy revision and changes since, evidence and suspected causes, the runbook
starts at the provider; a restore runs only on approval and brings back the healthy files as a new revision, decline, not-in-incident refused,
close needs a note; wiring); the full suite.

Open: not tried with a real outage; no webhook endpoint for alerts yet (incident_alert is an admin operation). Risks: grouping follows
contract and graph links only.

Next action: after a real failure, look for incidents and read one.
