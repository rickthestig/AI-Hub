# Invite someone with a link - 2026-12-26 (Claude Duet)

Hub 1.332.0, client unchanged. Erek picked it ("9, 10, 11, 12,13,14"). Off until the hub's own account turns it on ([guide](../invite-links.md)). A fresh reader reviewed the code before the save and found nine things, mostly in taking access back; all are fixed. It also led to an older fault: offboarding left an approved app's code, which became a key of the hub's own account.

Checks: hub_tests/invite_cases.py with a software authenticator, portal_tests/invites_test.js, the hub's suite.

## Still open

- **Invite links:** A real person with a real passkey on a phone and a computer, a password manager, and the lost-passkey path. It was tried with a software authenticator only.
