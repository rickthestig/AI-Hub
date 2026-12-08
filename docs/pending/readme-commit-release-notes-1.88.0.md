# Commit messages, release notes and full README runs - 2026-12-08 (Claude Duet)

Erek asked (Dec 8) for more descriptive commit messages from the hub's Git link, written by the README generator along with the README; for
README depth to follow the change (minor edits normally, a full run like the earlier Claude-made README with animations and screenshots only
for a big feature, which the agent judges, or when a box is ticked); and for good release notes.

- hubstore/readme_refresh.py: settings full_next (the box for the next refresh), commit_message (on by default) and release_notes
  (docs/releases/{version}.md by default, empty for none); rewrite gains never (a full run only when the owner asks). readme_runs gains
  commit_msg and full. The refresh task asks for minor edits, the release notes file and a commit message block (BEGIN/END COMMIT MESSAGE);
  "README: full run needed" sends it to a supervisor-tier full run (old "rewrite needed" still counts). The full-run task sets the standard
  (the README's fullest earlier version: hero picture, diagram, feature table, screenshots and animated tours from a throwaway copy with
  made-up data). The hub cleans the message (no co-author, sign-off or Hub- lines; subject at most 72; dropped if secret_checks finds
  anything). readme_refresh_now(full=true) is Full README run now. commit_message_for, message_waits and version_at are for the Git link.
- hubstore/git_link.py: _gl_message leads with the refresh's message when a version rise is among the revisions; otherwise a clause-cut
  subject, and for several revisions "Version X: <main change> (+N more)" with the revision list below; secrets become [redacted].
  _gl_push sends the held revisions as one commit (reconcile, squash) when a refresh message waits for them.
- .github/workflows/build-and-release.yml and the release template copy: the Notes step leads with docs/releases/<tag>.md when it exists.
- static/js/readme-refresh.js: Full README run now, the box, the commit message checkbox, the release notes path, Only when I ask; runs show
  full run and the commit subject.
- docs/readme-refresh.md (Depth, commit messages and release notes), docs/git-link.md, README.md, AI_CONTEXT.md, docs/releases/1.88.0.md.

Untried: a real full run with screenshots (needs an agent on a computer with a browser such as Playwright with Chromium; Pillow for animated
WebP), a real push with a refresh-written message, a real GitHub release opening with the notes. The hub's own GitHub push still waits for
Erek's approval.
