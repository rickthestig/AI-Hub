# Which conversation comes back on each computer - 2026-12-07 (Claude Duet)

Hub 1.70.0 ships client aihub-1.31.0, the third of the small round-two features: the Computers page shows, under each computer, which agent
conversation a handoff picked up there carries on next, and Start fresh makes the next one there begin a new conversation.

- Client (client/aihubclient/conversations.py, wired into aihub.py, receiver.py and the agents' hooks): `report_conversations` sends, per
  project folder and agent, a 12-character fingerprint of the conversation (sha256 of its id, never the id), the folder relative to the
  project folder, when it was last active, until when a pickup still carries it on (switch.json handoff_resume_days; 0 means always new) and a
  short title (Claude Code's custom title or summary from the transcript's ends, else the first line of the first prompt; `<tag>` notices
  are skipped). It reports when a hook records a new conversation (one quick try, at most every 30 seconds, no log line) and at check-ins when
  the list changed or 6 hours passed. A hub without the op answers "Unknown operation" and the client stays quiet for a day.
- Start fresh is a device task of kind 'fresh' (project = the project, name = the agent): the client removes the record from
  .aihub/conversations.json, keeps the conversation's id in .aihub/conversations-dropped.json (last 50, local only) so a late hook of that
  conversation does not bring it back, and reports at once. The conversation stays in the agent; only its place as the next one goes. Older
  clients answer 'skipped'. Deploy status ignores these tasks.
- agent.json: "report_conversations": false (reports an empty list, so the hub forgets), "conversation_titles": false, "remote_fresh": false.
- Hub (hubstore/conversations.py, new table `conversations` only): conversations_report (computer keys only; refuses the portal, people's
  portal keys and apps; keeps only projects the key can read; titles and folders pass hubstore/redact.py; absolute folders, drive letters
  and `..` are stored as empty), conversations_list and conversation_fresh (admin), me_conversations and me_conversation_fresh (a person's
  own computers only, on a multi-user hub). Hub admins: auditors read the list, the security role starts fresh, and a narrower admin cannot
  start fresh on the hub account's own computers or a hub admin's.
- Portal: Computers page, "Comes back next" under each computer head (or under a key on no computer), folded after three, with Start fresh
  or a "Start fresh asked" pill (static/js/connections.js, style.css). Person's page: "What your computers carry on next"
  (static/js/me-conversations.js, me.html).
- Tests: hub_tests/conversations_cases.py (store, operations, permissions, people, the pages, and the real client's report and Start fresh
  with a stand-in hub) and the client suite (client/tests).
- Not tried: a real computer reporting to eg-server, the Start fresh click in a browser, Codex and OpenCode transcripts (they report no
  title of their own, so the first prompt's line is used).
