# Create a project exactly once, hub 1.203.0 (2026-12-21)

Owner: Claude Duet. Item: UX-12 in docs/orchestration-roadmap.md (Current UI priorities after revision 931). Doc: docs/ui-redesign.md.

## What changed

- create_project takes request_id and check_only; receipts in the new table create_receipts (request id, caller, input digest, project,
  created), written with the project in one transaction, kept 7 days. server._rpc_args and the admin API name the caller (auth).
- access.scoped: a replay checks the caller may still read the project and skips the new-project setup.
- static/js/projects.js: request id per intent, Still checking / Not created / Cannot confirm states, starter files read before writing.

## Checks

- hub_tests/create_receipt_cases.py (7), portal_tests/create_once_test.js; the full suite and the layout check on eg-server.
- The roadmap's demonstration (interrupt after the server creates, a same-name project from another browser, reconnect, starter files) is
  covered by the node test with a stand-in Hub; not yet run against a real connection drop.

## Risks

- A receipt is per caller: two tabs of the same person share `web` on a one-person hub, which is intended (same request id only within one
  tab's intent). On a multi-user hub through the portal, person sessions are named by their own key.
- PostgreSQL: one new table with plain SQL; the duplicate-insert path relies on pgdb mapping unique violations to IntegrityError.
- Untried in a real browser.
