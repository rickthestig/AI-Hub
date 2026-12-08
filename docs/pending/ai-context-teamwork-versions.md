# Teamwork subtask 1: per-file versions, partial sync and merged saves (pending merge into AI_CONTEXT.md and docs/design.md)

Asked by Erek on 2026-12-02: per-file versions so several people and agents can share a project, and moving one file or part of one
file instead of a whole project. Design: docs/design-teamwork.md (subtask 1 of 4). Hub 1.29.0.

- Shared pieces later subtasks build on:
  - hubstore/holders.py: `holder(device_id, session, agent)` gives {key, label, session, agent, user} (user stays None until subtask 4);
    `same_holder(a, b)` matches key and session, and treats a call with no session from the same key as the same holder, with a warning.
  - hubstore/save_hooks.py: `register_check(fn)` runs before a save is written (returns warnings or raises `Refused(message, details)`,
    which the server answers as HTTP 409 with `details`); `register_after(fn)` runs in the same transaction right after it. `_commit` in
    hubstore/revisions.py calls both, so checkpoint, patch_files and restore_revision are all covered. `_commit(..., holder=None)`.
  - hubstore/teamwork.py: `meta('teamwork')` over defaults per hub mode (always single until subtask 4). Ops `teamwork_settings` (read) and
    `teamwork_settings_set` (portal only, audit-logged; null resets a key). One key so far: merge_saves, allow (default) or never.
  - Settings page: a Teamwork tab (static/js/settings-page.js) with the merge setting; later subtasks add their panels there.
  - patch_files, checkpoint, restore_revision and upload_part take an optional `session` (the same string agents send to agent_status).
    A save records it in file_versions and in the revision's metadata (upload_part only checks it; the save that uses the file records it).
- New table `file_versions` (project, path, revision, hash, size, op, key, session, created): one row per file a revision changed,
  written by an after-save hook. Old revisions are backfilled from saved manifests by the maintenance tick (50 revisions per
  transaction, up to 5000 per tick); `meta('file_versions_backfill')` keeps each project's mark, a gap (for example saves made while an
  older hub ran) or a mark past the latest revision redoes that project, and pruned revisions are compared with the nearest saved one.
  Tools answer `complete: false` while a project is still being filled in.
- New read tools (MCP and RPC, any key that can read the project): `file_history(project_id, path, limit)` (who changed a file and when),
  `file_versions(project_id, paths, revision)` (each file's hash and the revision that last changed it), `changes_since(project_id,
  since_revision, paths, max_bytes)` (per-file unified diffs, text of new files, binary flagged; past max_bytes, default 1 MiB, the rest
  are listed in `truncated`). `read_file` takes `start_line` and `line_count` and now always returns `revision`.
- Merged saves: patch_files and checkpoint take `merge=true`. A save made on an older revision then merges onto the latest one instead of
  being refused: files nobody else changed save as usual; `{old,new}` must still occur once (`all:true` on a file others changed is a
  conflict); a `{diff}` must still apply; `{content}` and checkpoint files are merged three ways by lines (hubstore/textpatch.py
  `merge3`); `{delete}` and `{hash}` on a file others changed are conflicts (both sides deleting is fine). All or nothing: any conflict
  saves nothing and the 409 answer lists each conflict with the current hash. The answer adds `merged_over`, `others_changed` and
  `merged`; the revision's metadata records `merged_base`. `dry_run=true` with `merge=true` answers would_merge or the conflicts without
  saving. merge_saves=never refuses as before. A pruned base can't be merged.
- Portal: History buttons in the file pane and the file dialog (static/js/files.js) list a file's versions; View previews one.
- Agent kit rules: rule 11 "Share projects without stepping on each other". MCP instructions: one sentence on session, ranges,
  file_versions/changes_since, merge=true and file_history.
- Not done yet (follow-up): the client's `aihub.py pull` and `sync` still fetch whole files; they could use changes_since.
- Tests: hub_tests/teamwork_versions_cases.py (store level, server ops, and an MCP mixin on the EndToEnd class).
