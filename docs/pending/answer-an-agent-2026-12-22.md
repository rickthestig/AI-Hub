# Answer a waiting agent where you are, 2026-12-22

Hub 1.251.0, client aihub-1.96.0. Guide: docs/answer-an-agent.md. Off until `aihub.py answers on` is run at a computer.

## What changed

- hubstore/agent_asks.py, hubweb/ask_ops.py (new): table `agent_asks`. Device operations `agent_ask_open`, `agent_ask_look`, `agent_ask_close`; a person's
  `agent_asks_list`, `agent_ask_get`, `agent_ask_answer`, `agent_ask_allow` (and `me_...`). Allow needs a fresh portal sign-in; the web token alone is refused.
- client/aihubclient/answers.py (new): the switch, the waiter behind Claude Code's `PermissionRequest` hook, and what the OpenCode plugin runs.
  answers_go_on.py (new): an answer to a turn that ended with a question goes on in a copy of that session.
- static/js/agent-asks.js (new): the card at the top of Talk (`#talk/ask/<id>`) and on a person's own page, rows on Home (both kinds), Answer on Agents now.
- static/js/agents-now.js: `NOW_ACTIONS`, a list of functions that give a button for a row. Other scripts add theirs there.
- hubstore/notify_send.py: `notify_event(private=...)`, other words for one person's own devices. notify_events.py `alert_ask` uses it.
- hubstore/talks.py: a conversation that begins with `go_on`. client tasks.py has one line for it (task_talk.elsewhere).
- Kept, held, exported, deleted and moved with a replaced key like `agent_status`.

## Different from the brief

- Allow is refused when anything in the command was blanked as a secret, not only when it was cut: a command can be written to look like one.
- A yes counts for 60 seconds. Older ones are void, so a laptop that wakes up runs nothing.
- Go ahead on a plan needs the fresh sign-in too, and does not grant what the plan asks to do unasked (`allowedPrompts`).
- Ask files are one per question, not one per session: two tool calls can ask one after the other.
- `answers on` refuses to run inside an agent, and without a terminal to read from and write to. `--no-text` stays until `--text`; `--for` names the only agents.
- The device operations have more reasons to close: `ran` (it got a no and ran all the same) and `left` (the answer could not be used). Either comes after the answer
  was taken, corrects the card and writes `agent_ask_overtaken` in the audit trail. The client keeps a note of each no until that call's result shows (PostToolUse, or
  at the end of the turn Claude Code's own record, since a failed command fires no hook of ours).
- `go_on` in a claim holds the id of the question. The hub ends such a quick task as failed at the claim when its question is gone, closed, or followed by another
  one of that session, and does not give it to a client before 1.96; the client runs it only when its own note has that id.
- `notify_targets.added_by` (new column): '' the hub's account, a person's id, `?` not known. Private words go only on a match; `?` never matches. When the column is added, the
  destinations that are there become the hub account's if nobody else is on the hub at that moment, and stay `?` otherwise.
- An answer to a session (`go_on`), and what the person writes after it in that conversation, is no agent's to see or take over MCP (`talk_no_agent`); a poll says `go_on` for it,
  so the client leaves it out of its own lists for agents too.
- It is kept with a first line (`AK_LINE`, in the client `task_talk.ANSWER_LINE`) that the hub takes off wherever it shows or gives it out.
- A co-owner's message in the portal to a computer of their own goes out with the key of their own page: the portal's reaches only the hub account's computers.
- "May I run", and labels such as Command, only for Bash and PowerShell (Claude Code) and bash (OpenCode). Any other tool is the first part of the card.
- What is written out as `[U+...]` goes by the characters' own kind (unicodedata) and a list of fillers that show as blanks.
- OpenCode: a tool with a `permission` or `patterns` input of its own can be refused, not allowed.
- On Windows, where the agent does not say its process, a waiter stays 30 minutes.
- A No at the keyboard stops Claude Code's hook with SIGTERM (measured); the waiter closes its question then.
- Codex: left out, as it could not be measured here.

## Checks

- hub_tests/agent_asks_cases.py (39 tests) over the real HTTP application, among them one against this hub on a real port with the real page script, and two with the
  real Claude Code 2.1.356 in a terminal against a stand-in for its API (allow, no with words, choices, No at the keyboard, a no that comes while the command runs already,
  also one that then fails, the agent killed, off again; and
  going on in a copy of a session, twice). Those two are skipped where `claude` is not installed.
- client/tests/test_answers.py (50 tests), client/tests/opencode_ask_test.mjs (stand-ins).
- portal_tests/agent_asks_test.js, route_test.js, agents_now_test.js.

## Untried, and risks

- No browser has shown the card: neither the wide layout nor 390 px, in neither look.
- No real OpenCode, no real phone, no Windows. On Windows a Claude Code that starts through a batch file cannot take Go on with it, and says so.
- Claude Code's `idle_prompt` notice (about a minute after a turn) was given by hand in the test, not waited for.
- A changed hub could answer a question by itself on the computers that switched this on.
- Going back to an older hub: an answer to a session that still waits is given out there as a task of its own. Its first line then tells: a client from aihub-1.96.0 refuses it and runs
  nothing, and an agent that reads it is told to leave it. On that older hub an agent can take it over MCP.
- Somebody who was on the hub and was deleted before it got 1.251.0 has left no trace that is looked at: a phone they added in the portal then counts as the hub account's.
- On an older hub the table stays, unused; the hook gets "Unknown operation" and leaves the dialog alone.
