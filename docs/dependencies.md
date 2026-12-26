# Dependency tracker

Hub 1.90.0. Each project can keep a list of the packages it depends on and the versions it uses, and the hub checks that list for newer
versions and known security issues, after a save or on a schedule. It works for any project on the hub, whoever owns it. Set it up in the
project's Settings tab, **Dependencies**.

## Filling the list

There are three ways, and they can be mixed:

- **By hand.** Under *Add or change a dependency*, pick the kind (Python, JavaScript, Rust, Go, Ruby, PHP, .NET, Java, or Other), type the
  name, the version in use (`2.32.3`, or a range such as `^1.2` or `>=1.4,<2`) and, if you like, the file that declares it and a note. A
  dependency you add or change stays exactly as you wrote it: files and scans never change it.
- **From the project's own files.** *Read from files* reads `requirements*.txt`, `pyproject.toml` (PEP 621 and Poetry), `package.json`,
  `composer.json`, `Cargo.toml` and `go.mod` in the latest revision (folders such as `node_modules/`, `vendor/`, `.venv/`, `dist/`, `build/`
  and `target/` are skipped). With *Read the project's own manifests at each check* on (the default), every check reads them again, so a save
  that bumps a version updates the list, and a dependency a file no longer lists leaves it.
- **Found by an agent on the board.** *Find them on the board* puts a task on the agent board (Board, created by *Dependency scan*). The
  agent that takes it reads the manifests and lockfiles of any language, and what Dockerfiles, compose files, CI workflows and install
  scripts pin, without changing any file, and ends its answer with a block the hub reads:

  ```
  BEGIN DEPENDENCIES
  pypi | requests | 2.32.3 | requirements.txt
  npm | react | ^18.3.1 | web/package.json
  other | postgres (Docker image) | 16 | docker-compose.yml
  END DEPENDENCIES
  ```

  The list from a scan replaces what the previous scan found; what you typed stays. An answer without the block changes nothing (the panel
  says so). One scan per project is on the board at a time. Board work follows the board's own settings: which agents take it, and the tools
  it may use (docs/agent-board.md).

## What a check does

For each dependency it asks the package's registry for its newest release (PyPI, npm, crates.io, the Go module proxy, RubyGems, Packagist,
NuGet or Maven Central; a pre-release only when there is nothing else) and asks [OSV](https://osv.dev) which advisories affect the version in
use. OSV gathers the GitHub advisory database, PyPI, Go, RustSec and others. A range is checked at its lowest version (`^1.2.3` as 1.2.3); a
dependency with no version (or `*`, `latest`, a Git address or a path) gets its latest version but no advisory check. *Other* is listed only.

Each dependency then shows:

- its latest version and how far behind it is (**major**, **minor** or **patch**), or *current*;
- its known issues: severity (critical, high, moderate, low), the advisory id with a link to it on osv.dev, its CVE ids, a one-line summary
  and the first version that fixes it;
- anything that went wrong (not found in the registry, not looked up yet).

**Mute** hides one issue for one dependency (it stops counting and stops alerting; *Unmute* brings it back). The panel lists the last checks
with what each found. Registry answers are kept for 6 hours and advisories for 7 days, shared by all projects, so checking often costs little.
A check looks up at most 400 packages at a time; the rest follow at the next check.

## When it checks

Checks are **off** for every project until you turn them on: nothing is sent anywhere before that. Turning them on checks at once. Then:

| Check | When |
|---|---|
| After each save (default) | Once the project has been quiet for a few minutes after a save (5 by default; 0 to 120), so a save sent in parts is checked once |
| On a schedule | A schedule like a routine's: `daily 06:00`, `weekdays 07:30`, `mon,thu 18:00` or `every 12h` (at most once an hour), in your browser's time zone |
| Both | After each save and on the schedule |
| Only when I press Check now | Never by itself |

*Check now* works whatever the setting. A finished scan is checked when checks are on (or the list was checked before).

## Alerts

*Alert me about* picks what the **Dependency checks** alert (Settings, Alerts) sends: new known security issues (the default), also newer
versions, or nothing. Each issue is told once per dependency; a new version is told once. On a multi-user hub the project's maintainers get it
on their own destinations when they chose it. While a project has open (not muted) issues and its alerts are on, the hub's alerts list names
it (*Known security issues in the dependencies of ...*), which also reaches the destinations that chose hub alerts.

## New packages

Hub 1.272.0: a package that a change adds can be looked up before it comes in, and wait for your yes. In the same panel, off until switched on: [new-packages.md](new-packages.md).

## For agents

`project_deps_get(project_id)` (MCP tool and RPC op, any key that may read the project) returns the list: each dependency's version, latest
version, how far behind it is and its open issues with the fixing version. An agent updating dependencies can read it first.

## Privacy and turning lookups off

Only package names, versions and the ecosystem go out, over https, to the registries above and api.osv.dev; never code, file paths or the
project's name. Each address is checked like an event webhook's (never a private or local address), redirects are not followed and answers
are capped. On a hub that must not reach the internet, set `AI_DEP_LOOKUPS=0`: the lists, file reading and board scans still work, and checks
say lookups are off.

## Settings (deps_set)

`on`, `check` (save, schedule, both, manual), `schedule`, `tz` and `utc_offset` (the schedule's clock; the portal sends the browser's),
`quiet` (minutes), `alert` (security, all, off), `from_files` (true or false). Portal operations: `deps_get`, `deps_set`, `deps_entry_set`,
`deps_entry_remove`, `deps_mute`, `deps_read_files`, `deps_find`, `deps_check_now`. Code: hubstore/deps.py (list, checks, scans, views),
hubstore/dep_remote.py (the only part that talks out), static/js/deps.js (the panel), hub_tests/deps_cases.py.
