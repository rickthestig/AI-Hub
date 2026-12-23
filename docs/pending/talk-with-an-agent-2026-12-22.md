# Talk with an agent, and files with a request, 2026-12-22

Hub 1.241.0, client aihub-1.93.0 (needed for a conversation that goes on, and for files). Guide: docs/talk-with-an-agent.md.

## What changed

- hubstore/talks.py, hubweb/talk_ops.py (new): conversations. Tables `talks` and `talk_turns`. Every message is a quick task made by `prompt_new`
  (hubstore/prompt_handoffs.py), so routing, limits, alerts, secret checks, audit and retention are those of quick tasks.
- hubstore/ask_files.py (new): table `ask_files`. A file waits under the person who sent it until a request names it, then it belongs to that quick
  task or board item. A client below 1.93 never sees or takes a task with files: naming it is refused, auto, anyone and the board pass it over.
- `prompt_handoff_create('web', prompt, to, agent)` keeps its signature and is the function to send one prompt now. Routines and flows are untouched.
- client/aihubclient/task_talk.py and task_files.py (new): a later message runs in the first one's folder with the agent's own way to go on. When that
  cannot be, nothing runs and the hub is told why. Files go in `files/` of the task's folder, checked by SHA-256, and never through a link.
- client/aihubclient/receiver_tidy.py: a conversation's folder stays 30 days after its last message.
- static/js/talk.js, static/js/request-files.js (new) and a Talk page in the portal, the same on a person's own page (static/me.html). Files in Talk, the
  quick task form and the board's Add. Reply in Agents now and under What agents last did, Continue on a quick task, Jump to, g then a.
- hubstore/board.py: files of an item go with its tasks; the leader is told their names, an API leader gets the pictures.
- hubstore/key_moves.py, data_rules.py, admins.py, access.py: a replaced key keeps its conversations; a person's export and deletion include them.

- `talk_send` and `me_talk_send` take `again`: a message of the same conversation whose files go along once more, as copies (Send it again).
- Before a message goes, what is past its retention time is removed first and not quoted; the conversation itself stays (`talks_tidy` spares one for an hour).
- Co-owners can use Reply under What agents last did. What you typed is kept per account in the browser. An answer to a sent message no longer brings you
  back to Talk after you left it.

## Noticed by people

- A new entry, Talk, in the menu. Reply under What agents last did opens a conversation instead of the small form.
- An alert about an answer leads to its conversation when it has one.
- The hub owner's own quick task list still shows people's quick tasks as before, so a message somebody sends in Talk is in it, as every quick task is.

## Checks

- hub_tests/talk_cases.py (22 tests, all but the page ones also on PostgreSQL) over the real HTTP application, and one that runs a real local server, the real client as a program with a stand-in
  agent, and the real page scripts: a file and a message go out, the answer comes back, a second message goes on in the same conversation.
- client/tests/test_task_talk.py (13 tests): stand-ins for claude, codex and opencode that keep records as those programs do. Whole client suite: 784, OK.
- portal_tests/talk_test.js: late answers, drafts per account, a second press, leaving the page, a message sent again with its files, Stop, starting afresh, files on their way.
- The whole hub suite: 2779 tests, 7 failures, the known EndToEnd over_mcp ones. The layout check was skipped (no Chromium here).

## Untried, and risks

- No browser has shown the page: neither the wide layout nor 390 px. portal_tests/layout_check.py `talk_pass` looks at both where a Chromium is, and its
  notes are printed only.
- The real claude, codex and opencode were not run. The flags are those of their documentation (`claude --resume` was read from its help text). An agent
  that names its flags otherwise makes the message fail with a reason, and Start afresh works.
- A database without room for files: up to 25 MB per request, and 100 MB waiting per person for at most 24 hours. Backups grow with them.
- Going back to an older hub: conversations and files stay in their tables unused; the quick tasks behind them show as quick tasks.
- An older client that takes a first message answers it; the page says before the second one that the computer needs an update.
