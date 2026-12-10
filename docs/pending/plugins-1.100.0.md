# Plugins - 2026-12-10 (Claude Duet)

Asked for by the owner on Dec 9, 2026, as one of three features for 2.0: plugins, so that others can add widgets, agents and board jobs
without touching the hub's core code. The owner also asked to "transition the agent kit to either a preinstalled plugin or a part of the
code": it is now the first plugin that comes with the hub.

- **Settings, Plugins** (new tab): hub-wide switches, Add a plugin (file, ZIP or GitHub, with Check first), and a row per plugin with Turn
  on (each permission ticked), Turn off, Settings, Use, Update and Remove, and its recent log.
- **Permissions**: widgets, agents, board, computers. A plugin is installed off. Security admins may turn plugins off, and auditors read.
- **Widgets** join the widget section as "from the X plugin". Nobody edits or deletes them, and on multi-user hubs owners pick which
  groups may place them.
- **Board jobs** run at most once an hour, in the projects an owner picks. A run is skipped while the last one is open.
- **Updates** come from GitHub releases. Safe ones go in by themselves on one-person hubs, and anything new waits. Owners' settings and
  people's layouts are kept.
- **Agent Kit**: builtin/plugins/agent-kit. Client aihub-1.40.0 installs the hub's hash-checked files into plugins/agent-kit. Hubs and
  computers that used a kit project keep it.

Code: hubstore/plugins.py (new tables plugins, plugin_pending, plugin_runs, plugin_log), hubstore/widgets.py, hubstore/board.py,
hubstore/admins.py, hubweb/operations.py, hubweb/maintenance.py, static/js/plugins.js, static/js/settings-page.js, static/js/widgets.js,
static/js/admins.js, client/aihubclient/kit.py. Tests: hub_tests/plugin_cases.py, client/tests/test_kit_plugin.py. Docs: docs/plugins.md.

Not tried on a real hub yet: a real GitHub release, a real computer installing the bundled kit, the tab in a browser, PostgreSQL.
