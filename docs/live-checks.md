# Checks before going live

Hub 1.95.0. A project can have a set of checks that each saved revision must pass before a home computer deploys it. Saving still works as
before; it is the deploy that waits. A failed check holds the deploy until a later revision passes, or until someone sends it anyway in
Settings, Approvals. Nothing changes for a project with no checks.

## Where to set them

- A project's own checks: the project's Settings tab, Checks before going live.
- Checks every project must pass: Settings, Projects, Checks before going live, for every project. A project shows them but cannot turn
  them off.
- Who may change them: the hub's own account, its co-owners and security admins. An auditor can read them. Agents cannot change them.
- Admin operations (portal and admin API): `live_checks_get(project_id)`, `live_checks_set(project_id, settings)`,
  `live_checks_hub_get()`, `live_checks_hub_set(settings)` and `live_checks_run_now(project_id, revision)`.

Up to 20 checks per project and 20 hub-wide. Each check has a name, can be turned off without being removed, and keeps its id when changed.

## Kinds of check

The hub runs these itself, on the revision's own files:

| Kind | Passes when |
| --- | --- |
| `files_present` | each pattern matches at least one file (like `README.md` or `docs/*.md`) |
| `files_absent` | no file matches any pattern (like `*.log` or `dist/*`) |
| `size_limit` | no file is over `max_file_kb`, the files add up to no more than `max_total_mb`, and there are no more than `max_files` |
| `text_absent` | no file holds the text (`case` for exact case) |
| `text_present` | at least one file holds the text |
| `syntax` | every JSON, Python, TOML and YAML file (pick with `formats`) reads without an error; YAML only where the hub can read it |
| `no_secrets` | no file holds what the hub's secret checks see as a key, a token or a password; the result names the file, never what it found |
| `deps_clean` | none of the project's dependencies (Settings, Dependencies) has a known issue of `severity` or worse that is not muted |
| `new_packages` | each package that a save adds is real, at least `days` old, from the public list and not one letter from a well known one, or you said yes to it (hub 1.272.0, [new-packages.md](new-packages.md)). It asks public lists, so it runs beside the save: `on_fail` is `hold` or `say` |

A pattern without a `/` matches a file name in any folder; a pattern with a `/` matches the whole path. Most kinds take optional
`patterns` to narrow them to some files. Files over 1 MiB are not read for text, syntax or secrets.

A `computer` check runs a command on a computer, on a fresh copy of the revision, such as the project's tests:

- On that computer, in the project's folder: `aihub.py checks add tests "python3 -m pytest -q"` (more than one command: give each in its
  own quotes; they run in turn and the first that fails fails the check). `aihub.py checks list` shows them and `aihub.py checks remove tests` removes one. They are kept in that computer's
  `agent.json`, so the hub never sends a command: it only names the check, and a computer runs only the checks its owner set up there.
- In the panel: the check's name, the computer (its home computer by default) and how many minutes it has to answer (30 by default,
  at most 240). The hub asks the computer at its next check-in.
- The computer downloads that revision into a new temporary folder, runs the commands there one after another, and deletes the folder.
  The project's own folder on that computer is not touched. A command that fails, or a check that computer does not have, fails the check.
- A newer save replaces a waiting check: the computer is asked about the newest revision only.
- No answer within the time limit fails the check.

## What happens on a save

1. The save is kept as usual.
2. A check set to `refuse` (any kind but `computer`) is run before the save is kept, for agents' and computers' keys: a revision that fails it
   is turned away with the check's name and what failed, and nothing is saved. The portal's own saves are never turned away; their deploy
   waits instead.
3. Each home computer's deploy waits as "held" while the checks run. The project's deploy status says so.
4. When every check passes, the deploy goes on its own, unless the project's own deploy rule asks for a yes anyway. A yes given while the
   checks still run sends the revision at once, without waiting for them; Approvals says so (hub 1.329.0).
5. When a check fails, the deploy stays held, the failure is on the deploy status and in the audit trail's problems, and one alert goes out
   for that revision (event: Deploys, also to Alerts; on a hub for more than one person, to the project's maintainers too). Settings,
   Approvals shows the deploy with what failed; a yes sends it anyway.

The Git link's checks and these checks hold the same deploy together: it goes once both have passed. A push to Git on a project without a
home computer also waits for these checks to pass.

Run again on the latest revision runs the checks again, for example after fixing a computer.

## On a hub for more than one person

`send_anyway` decides who may send a revision whose checks failed:

- `approvers` (default): whoever decides deploys in that project, including maintainers when Approvals are by maintainers.
- `owner`: only the hub's owner; such deploys are left off maintainers' own lists.

## Not covered

- Checks do not run on revisions saved before they were added, except the project's latest revision, which is checked right away.
- A computer check needs the computer's client to be aihub-1.37.0 or later.
