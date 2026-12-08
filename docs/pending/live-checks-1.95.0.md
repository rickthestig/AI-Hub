# Checks before going live - 2026-12-08 (Claude Duet)

Hub 1.95.0 with client aihub-1.37.0. Each project can have checks that a saved revision must pass before a home computer deploys it.
Details: docs/live-checks.md.

- Project Settings tab, Checks before going live: files that must or must not be there, size limits, text that must or must not appear,
  files that must parse (JSON, Python, TOML, YAML), no keys or passwords, no known security issues in its dependencies, or a command such as
  the tests on a computer you pick.
- Settings, Projects: checks every project must pass.
- A failed check holds the deploy, alerts once per revision (Deploys event) and shows in Settings, Approvals, where a yes sends it anyway.
  A check set to refuse turns away an agent's save at once; the portal's own saves are never turned away.
- Client aihub-1.37.0: `aihub.py checks add NAME "COMMAND"` sets up a check on a computer; the hub only names it, and the computer runs it
  on a temporary copy of the revision.
- Works with the Git link's checks on the same deploy, and push offers wait for these checks too.
- On a hub for more than one person, send_anyway picks who may send a failed revision anyway (whoever decides deploys, or only the owner).
- New tables live_checks, live_check_runs, live_check_results and live_check_holds. Off by default: nothing changes until checks are added.
- Not tried yet on eg-server with a real computer check, in a real browser or with a real second person.
