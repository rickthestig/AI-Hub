# Restore one file from the restore preview - 2026-12-07 (Claude Duet)

Hub 1.68.0 adds the first of the small round-two features: the restore preview (a past revision's Restore this revision) has a Restore
button on each file, so one file can come back from that revision without restoring the whole revision.

- Server (hubstore/revisions.py): `restore_revision` takes optional `paths` (RPC op and MCP tool). Each named file comes back as it was in
  that revision; one the revision did not have is removed; every other file stays as in the latest. It saves a new revision on top of the
  latest (base_revision must be current), never rewrites history. Summary defaults to "Restored <path> from revision N" (or "Restored N
  files ..."); the latest revision's prompt and next steps are kept; metadata adds `restored_files` and `restored_paths` (first 50).
- Same rules as a whole restore: the removal guard asks the owner for a yes (the ask names the file), approvals and person rules apply,
  multi-user hubs need the member role (viewers are refused), locks and secret checks run in `_commit`, and the audit trail and webhooks
  record the paths. A path in neither revision is refused before any ask is made; a file that already matches saves nothing.
- Portal (static/js/history.js): in the restore preview each row has Restore, or Remove (with a confirm) for a file that revision did not
  have. After it, the preview stays open on what is left and the project stays on the revision being restored from. History shows
  "restored 1 file from N".
