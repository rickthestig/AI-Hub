# README refresh on version rises - 2026-12-08 (Claude Duet)

Hub 1.84.0. Asked for by Erek: "An available agent should rebuild the readme with newest changes on minor revisions, pausing if necessary,
and evaluate if a more substantial rebuild of the readme is needed and pause the push until finished." Also: "the push should go once I
approve it and all git changes are on the hub fully". Owner's guide: docs/readme-refresh.md.

## What changed

- hubstore/readme_refresh.py (new): tables readme_refresh (per-project settings, the version seen and the last refresh) and readme_runs.
  Settings: on (null = on while linked to Git), trigger (minor default, patch, major), version_file, readmes, hold_push (default on),
  rewrite (agent default, ask), guidance. Versions read from the named file or the usual candidates (VERSION, package.json,
  pyproject.toml, Cargo.toml, setup.py, server.py's VERSION, __version__ ...). The first look only notes the version.
- A rise past the trigger opens a run; readme_refresh_tick (in hubweb/maintenance._board, after board_tick) puts a small board task
  (created by "README refresh") whose detail says what changed (changes_since from the last refresh), to pause for other agents' saves,
  lock the README files, refresh in the README's own voice, judge a rebuild and end with "README: refreshed" or "README: rewrite needed -
  why". A rebuild becomes a big task (supervisor) or waits for the owner (rewrite ask, alert, panel buttons). A cancelled or removed task,
  turning it off, or Send without waiting lets the push go. One board alert when no agent takes it within an hour. A rise while one is out
  queues one more run behind it.
- hubstore/git_link.py: _gl_readme (push_hold, evaluated in the link's own transaction so a version bump holds the push before the link can
  send it). Each save mode sends nothing while held (commits from Git still come in); offer mode makes no offer while held; the offer view
  has status 'readme'; git_link_get and git_link_status return readme.
- Admin ops readme_refresh_get/set/now/release/rewrite (get unaudited and in the auditor's reads). Board: created_by label "README refresh".
- Portal: project Settings tab, README refresh panel (static/js/readme-refresh.js); the Git link panel notes when the push waits for it.
- Docs: docs/readme-refresh.md, docs/git-link.md (Ask before sending), docs/agent-board.md, README.md, AI_CONTEXT.md.
- Tests: hub_tests/readme_refresh_cases.py (18).

## Not tried until it runs on eg-server

- A real worker picking up the refresh, and the hub's own push to GitHub (its Git link is still paused with files in conflict). On deploy
  the hub notes the version it is at as current; Refresh now in the panel brings the README up to date for it.
