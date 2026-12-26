# Plugins with screens, 2026-12-26 (Claude Duet)

Hub 1.310.0, no client change. Guides: docs/plugin-api.md (people who write plugins), docs/plugins.md (owners), docs/plugin-threat-model.md.

Cause: Erek, Dec 26: "add 4 as a plugin, extending plugin functionality to be able to create that, also adding a plugin API or reference so that
others can more easily add to it, also make 3 a plugin". 4 is a research library, 3 is point and fix; they follow as 1.311.0 and 1.312.0.

## What changed

- plugin.json keeps format 1 and gets the optional part `app`: screens, opens, files, data, board, previews, sites, parts. Older plugins are read as before.
- hubstore/plugin_app.py: that part, its permissions (a reach is part of the permission's name), the files, the parts, the address of the files.
  plugin_store.py: what a plugin keeps. plugin_calls.py: the one way in of a screen. New tables: plugin_code, plugin_items, plugin_asks.
- hubweb/plugin_web.py: GET /oauth/plugin/<token>/<path>, with a policy that allows the plugin's own files alone. plugin_ops.py, mcp_plugins.py.
- static/js/plugin-host.js: the frame and what the page does for it. plugin-tabs.js, plugin-app.js, me-plugins.js, plugin.html; plugin-sdk.js, plugin-ui.css.
- The marketplace refuses plugins with screens: a listing holds a manifest, not files.

## Choices

- Nothing of a plugin runs on the server, no sign-in changes, no stored data changes, and nothing opens to the outside: the address of a plugin's
  files is given to signed-in people, holds no data and ends within two days.
- Large libraries of others are not copied into a plugin. plugin.json names their address and SHA-256, and the hub fetches them when an owner turns the plugin on.

## Checks

- hub_tests/plugin_app_cases.py, plugin_host_cases.py, plugin_starter_cases.py and their portal_tests, a pass in layout_check.py, the whole suite.
- An independent security review before the save: containment held; four serious and five smaller faults were found and fixed (agents' tools without a project, a picture
  opened by itself, archives that eat memory, a request cut after the yes, the wording of updates, a version swapped before the yes, slow searches, broken ZIPs that stopped update checks).

## Untried and risks

- Firefox and Safari, a real phone, PostgreSQL, a real GitHub release with screens. WebRTC can carry data out, and no rule of a page stops it (threat model, What remains).
- A rollback leaves the new tables alone; plugins with screens then show as plugins without anything to do.
