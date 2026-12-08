# Dependency tracker per project - 2026-12-08 (Claude Duet)

Erek (Dec 8): "A dependency tracker should be available in project settings where dependencies can be put in along with current versions, or a
task can be sent to the board to find the projects dependancies, and this will be checked either after a revision is pushed or on a set
schedule".

What changed (hub 1.90.0, client unchanged):
- New hubstore/deps.py and hubstore/dep_remote.py (store.py MODULES, after readme_refresh), new tables dep_projects, dep_entries, dep_checks,
  dep_cache (no new columns anywhere else). Project Settings tab, Dependencies panel (static/js/deps.js), docs/dependencies.md.
- The list: typed in (hand, never changed by the hub), read from requirements*.txt, pyproject.toml, package.json, composer.json, Cargo.toml and
  go.mod (file, refreshed at each check), or found by an agent: "Find them on the board" adds a board task created_by 'dependency-scan'
  that answers with a BEGIN DEPENDENCIES block; a new scan replaces the earlier agent entries.
- Checks: latest version from the ecosystem's registry and advisories from OSV (querybatch, then each advisory once; cached 6 hours and 7
  days). After each save once the project is quiet (5 minutes by default, so a save in parts is checked once), on a routine-style schedule
  (at most hourly), both, or by hand; off until the owner turns it on; AI_DEP_LOOKUPS=0 turns lookups off hub-wide.
- Results: latest version, major/minor/patch, issues with severity, CVE ids, fix version and osv.dev link; mute per issue. New notify event
  'dependencies' (also a person event for maintainers); the hub alert 'deps-issues' names projects with open issues. MCP tool and RPC op
  project_deps_get for agents. Own background thread hubweb/maintenance._deps (60 s, woken by Check now and settings).
- docs/security-overview.md lists the new tables and the outbound lookups.
- The tidier-board thread's 1.89.0 routes created_by 'dependency-scan' into its Repeating jobs group and labels it in board.py, so this
  change does not touch board.py.

Checked: hub_tests/deps_cases.py (20 tests, fake registries and OSV, nothing leaves the test) pass in the cloud copy on SQLite and on a
throwaway PostgreSQL 16; the full suite there fails only the cases that fail without this change (missing icons, the MCP library).

Open: not tried against the real registries and OSV, with a real agent's scan, or on a multi-user hub with real maintainers. The Dependency
checks alert is not ticked on any destination yet (Settings, Alerts).

Next: turn checks on for a project and press Check now; tick Dependency checks on an alert destination.
