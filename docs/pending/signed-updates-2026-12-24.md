# Signed client updates and contained project settings, 2026-12-24

Hub 1.283.0, client aihub-1.100.0. Erek, Dec 24: "Start the first" (of the bigger security builds: signed client updates, contained settings for agents that run alone).
Neither makes the hub meet FedRAMP or any other baseline, and nothing here says so.

- New in the client: update_signing.py (checks in `update`, `fetch_parts`, kit.py, worker_stack.py; receiver.py says "waits"), contained.py (switch_handoffs.py, answers_go_on.py,
  project_worker.py, worker_plans.py). New verbs: `signed-updates`, `project-settings`.
- New in the hub: hubstore/client_signatures.py (table client_signatures), ops client_signature_put and client_signatures, client_rounds.py waits for a signature, alert `client-signature`.
- deploy/opencode: PROJECT_SETTINGS in compose.yaml and start.mjs.
- Off as installed: signed updates. On as installed: a run with nobody there leaves a project's agent settings out, only where the project carries any.
- No new cryptography: signing is ssh-keygen's, checking is Ed25519 as for signed saves.

## Checks

client/tests/test_update_signing.py (with a real ssh-keygen where installed), client/tests/test_contained.py, hub_tests/client_signatures_cases.py, and the whole suite. The three agents' switches were
tried with the real programs against a stand-in model server.

## Not tried for real

- Several real computers, Windows, macOS, a real security key, a real Docker worker with PROJECT_SETTINGS, a real unattended hand-off in a project with settings.

## Risks

- Whoever loses the signing key updates each computer by hand after `signed-updates trust` with a new one.
- An unattended run that relied on a project's own tool servers or permissions does without them until somebody runs `project-settings allow`. The report says so.
- After a hub rollback before 1.283.0, computers that trust a key keep their client (the older hub has no signatures).
