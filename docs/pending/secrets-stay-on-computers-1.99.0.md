# Secrets stay on computers (hub 1.99.0, client aihub-1.39.0) - 2026-12-09 (Claude Duet)

Asked by Erek (Dec 9), one of three for the 2.0 release: "lets add those 3 for the 2.0 release". From the round-two list: a project lists the
secret names it needs; each computer fills them from its own store when an agent runs; the hub never holds a value.

## Changed
- hubstore/project_secrets.py (new; tables secret_names, secret_presence): names per project or hub-wide (scope ''), with note, computers,
  agents, uses (tasks, board, handoffs, deploys, checks, actions, terminal) and required. project_secrets_get/set, hub_secrets_get/set (admin;
  set: owners and security admins), secret_names_for and secret_presence_report (computer keys only, never 'web', ps_ or oc_), and
  plain_secrets_seal, called from maintenance: after 15 minutes of uptime it seals values older hubs kept plain.
- Sealed with hubstore/sealed.py: alert webhook addresses (notify.py `_nt_open`, `alert-hook:<id>`), the audit trail forward header
  (audit_trail.py), the team sign-in client secret (sso.py, `sso-client:<id>`) and S3 bucket secrets (offsite_targets.py, `offsite-bucket:<id>`).
- secret_checks.find(names=...) flags NAME=value for listed names; the save check and secret_gate pass the project's names.
- Portal: static/js/project-secrets.js (project Settings panel; hub-wide panel on Settings, Security). MCP tool project_secrets_get.
- Client aihub-1.39.0: aihubclient/secrets_local.py (`aihub.py secrets`), env filled and output scrubbed in tasks.py, receiver.run_commands
  (deploys, actions, checks) and switch_handoffs.run_headless; push and a task's hub-changes.patch refuse files holding a kept value
  (HMAC fingerprints); presence report at check-in.
- Tests: hub_tests/project_secrets_cases.py, client/tests/test_secrets_local.py; alerts_people_cases writes the web token its subprocess hub
  needs; settings_page_cases counts the new slot.

## Not done / untried
- Real keychains (Windows Credential Manager, macOS keychain, secret-tool) untried; the tests use the stored and env stores.
- Codex and OpenCode get the variables like any program; nothing narrows them further.
- An interactive handoff pickup (a person opening it) gets no secrets: only unattended runs, tasks, commands and `aihub.py secrets run`.
