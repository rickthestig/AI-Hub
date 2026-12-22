# Impact map

Hub 1.124.0. When a library or an API changes in one project, the hub flags the other projects that use it, so a change in one place does not quietly break another.

## How the hub knows one project uses another

Nobody has to type anything in for the first three:

- **Package:** a project publishes a package (the name in its `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod` or `composer.json`) and another project lists that package among its dependencies, in its own manifests or in its Settings tab, Dependencies. A save that changes files under the package's folder flags every project that uses it, with the version change when there is one. A new major version is called out, since it may break them.
- **Copied file:** a file that a save changed or removed is also in another project, as it was before the change (a shared module copied across projects). Files under 256 bytes and the usual per-project files (LICENSE, README.md, AI_CONTEXT.md, .gitignore and the like) never count.
- **Outside library:** a save moves an outside library to a new major version, and another project still uses an older one. Worth a look when the projects share code or run side by side. The hub setting Outside libraries picks major versions only (default), any version change, or off.
- **Said by a person or agent:** "this project uses that one", optionally only for some paths (the files of an API, such as `api/` or `openapi.yaml`). Any save that changes those paths flags it. Add one on the project's Overview, Impact map, "Say this project uses another one", or with `impact_use_set`.

## When

In the background, once a project's newest work save has been quiet for 5 minutes (setting Quiet minutes), so a save in parts is looked at once. The hub's own start page and notes merge revisions do not count as work. The first time the hub sees a project it only notes where it stands, so turning the map on never flags old changes. One flag stays open per pair of projects and kind of use; a later change updates it rather than adding another.

## Where it shows

- **Project Overview, Impact map:** what this project uses, what uses it, and "Changes in other projects to check", each with Checked, Drop and Check on the board. "Show checked and dropped" brings back the closed ones, with Open again.
- **Check on the board** adds a small board task in the flagged project to look the change over; when that task is done, the flag is marked checked by itself.
- **Agents:** `impact_map` (the map and open flags of a project), `impact_check` (who is affected if I change these paths, asked before a change), `impact_use_set`, `impact_use_remove`, `impact_flag_set`, `impact_flag_board`.
- **brief_me** (source "impact") and the live part of each project's start page.
- **Status, the alerts list:** "Changes in other projects to check".
- **Alert event "Impact map"** (Settings, Alerts): one alert per save that raises flags, opening the Projects page.

## Who sees what

A flag names two projects, so it is shown only to a key or a person who may read both. A key restricted to some projects sees only flags and uses between those projects; on a multi-user hub a person sees only the projects they are a member of. brief_me and the start page have no caller, so they show a flag only when everyone who may read the flagged project may also read the other one. The alert goes to the people who are members of both projects.

## Settings

Settings for the whole hub (owners), on any project's Overview, Impact map: on or off, quiet minutes, outside libraries (major, any, off), copied files on or off, alert on or off. `impact_settings` reads and changes them from the portal.

## Limits

- At most 2000 changed paths are looked at in one save, 200 flags raised by one save, 500 open flags per project; closed flags are removed after 60 days.
- Packages are matched by name within an ecosystem (PyPI, npm, Cargo, Go, Composer). A package published under another name than the one others install, or used without being listed as a dependency, is not seen; say it by hand.
- The map looks at what changed, not at whether the change breaks the other project. A flag is a reason to look, not a verdict.

## Links

Hub 1.157.0 (Work Log P2). A project can keep items in its impact map: requirements, decisions, defects, releases and notes. Each names
the files it is about (paths or patterns) and may link to the revisions responsible, board tasks and other items in any project.

- `impact_trace(item)`: the item with its links followed: the revisions saved after it was made that changed its files (with the checks
  before going live on each), its board tasks with their outcome, linked items both ways, and the projects it reaches (those that use this
  project where its files fall in what they use, and the open flags those changes raised).
- `impact_portfolio`: every project's open defects, requirements and releases, its open flags, failed checks on the changes behind its items
  and the projects they reach, worst first.
- In the portal: Work Log, Projects and lessons, **Portfolio** and **Impact items** (pick a project first; Trace on each item).

Operations: `impact_item_set`, `impact_item_remove`, `impact_items`, `impact_trace`, `impact_portfolio` (portal). Code:
hubstore/impact_links.py; tests: hub_tests/worklog_p2b_cases.py.

Hub 1.170.0: the [project graph](project-graph.md) draws a revision's packages, tests, services, checks and releases with the evidence for every edge, and traces changed files through them.
