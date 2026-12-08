# Setup guide - 2026-12-08 (Claude Duet)

Hub 1.94.0 (client unchanged, aihub-1.36.0). A guided setup for people who download the hub. Details: docs/setup-guide.md.

- New page static/setup-guide.html (script setup-guide.js, styles setup-guide.css), opened from Settings, General, Setup guide, and offered by a
  small panel on the Projects front page of a fresh hub (static/js/setup-guide-nudge.js) until the owner finishes it or hides it.
- Steps for one person: who uses the hub, name and logo, sign-in (passkeys, password, portal sign-in, own provider for the one account),
  what new keys and apps may do (Open as installed, or Careful), the board (background, ask first, off), updates (ask or install by itself;
  where updates come from is update.py configure on the hub's computer), backups and alerts, what a new Git link does, the Agent Kit (tools
  allowed without asking, the end-of-turn hook's uploads, opt-outs), and keeping your own copy on GitHub (the release-on-push workflow).
- A hub for a team adds people, hub admins and break-glass, what every person can read (hub-wide memories and skills) with skill and memory
  review, teamwork settings that carried over from one-person use with a button back to the team defaults, and records; updates ask who
  approves instead of offering install-by-itself.
- No default changed. Buttons call the settings' own operations (hub_mode_set, access_settings_set, board_settings_set,
  updates_settings_set, hub_identity_set, teamwork_settings_set, approval_rule_set), with their own fresh sign-in and audit lines.
- New owner-only portal operations setup_guide, setup_guide_offered (reads), setup_guide_mark and setup_guide_finish. State is one meta value
  (setup_guide); no new table or column. The server decides at its first start whether the hub is fresh; a hub with keys, people or projects
  of its own (built-in ones aside) is marked existing and never offered the guide on its front page.
- Tested in the cloud copy: the new cases, a fresh hub and an in-use hub started with uvicorn, and the page's script run against the fresh hub
  with a stand-in DOM (Careful access, keep board, rename, switch to a team and back, finish). Not tried in a real browser or on a real
  multi-person hub.
