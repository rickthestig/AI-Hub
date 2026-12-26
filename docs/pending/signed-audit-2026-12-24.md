# Signed audit entries, 2026-12-24

Hub 1.284.0, client unchanged (aihub-1.100.0). Erek, Dec 24: "Activity log" (his pick of the next bigger security build).
It does not make the hub meet FedRAMP or any other baseline, and nothing here says so.

- New: hubstore/audit_sign.py (table audit_trail_keys, column audit_trail.sig, meta audit_trail_signing, audit_trail_limits, audit_trail_check, file audit-mark.json in the data folder),
  deploy/check_audit_export.py. Changed: audit_trail.py (signing, checking, pruning in batches of 250 that check what goes), alerts `audit-changed`, `audit-cut`, `audit-unsigned`,
  hub_health.py, compliance.py, maintenance.py (a job "Audit trail check", the mark every few seconds), start_from.py, the panel (static/js/audit.js).
- On as installed. No new operation, no new setting.
- Cryptography: Ed25519 through the cryptography package, the private key sealed by hubstore/sealed.py; a row in docs/fips.md. hubstore/fips.py is unchanged.

## Checks

hub_tests/audit_sign_cases.py (one test for each way around it that three separate reviews found), the audit, retention, health and compliance tests on SQLite and on PostgreSQL 16, the whole
suite, and an upgrade, a rollback to 1.283.0 and another upgrade on the same data.

## Not tried for real

- The panel in a browser, a real standby taking over, the FIPS image, a trail with hundreds of thousands of entries (4,000 entries checked in 0.3 seconds).

## Risks

- After a new web token, a restored backup or a move, an alert says so for a week, and the entries signed before stay "not vouched for" until they age out.
- A trail that was really changed is no longer pruned: it grows until somebody looks at it.
