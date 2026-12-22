# Support bundles, hub 1.182.0 - 2026-12-21 (Claude Duet)

What changed: P2 SUPPORT. hubstore/support_bundle.py (table sb_bundles): support_bundle_preview gathers eight sections (hub, worker
versions, flight recorder timeline, flight recorder details, deployment gate, deploy log lines, Work Log of the task, task text and outputs),
each redacted (hubstore/redact.py, then private paths, emails, IP addresses and this hub's computer, key, person and project names as
placeholders); the three that can hold prompts, file contents or log text, and the task's text, are off by default. support_bundle_export
gives the kept sections as one JSON text to download; the hub sends nothing. support_bundles lists the previews of the last day. Portal:
Work Log, Support bundle.

How it was checked: hub_tests/support_bundle_cases.py (4: a fixture with a key, a prompt, file contents, a private path, an email, a
hostname and the project's name exports none of them by default; sections can be removed, and opted-in ones keep the key, path, host and
email out; nothing is handed out; bad input and wiring); the full suite.

Open: not tried on a real incident. Risks: redaction is by pattern; names shorter than four characters are not replaced.

Next action: preview a bundle for a real failed task, read every section and download it.
