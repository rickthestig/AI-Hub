# Ask the hub, and text runs, 2026-12-22

Hub 1.252.0, client aihub-1.96.0 (needed for an answer in words; sources need nothing). Guide: docs/ask-the-hub.md.

## What changed

- hubstore/text_runs.py (new, shared with 1.253.0 and 1.254.0): a model gets a text and gives a text back. A quick task made by `prompt_new`, with a row in the new
  table `text_runs` and exactly one writer {computer, agent, model}. `text_run_writers(owner, projects, sender=...)` says who can write, own models first. The routing
  rules of every project the text is from are asked when it is offered, when it starts and when the computer takes it. Table `text_agents`: which agents of a computer can.
  Limits: 18,000 characters in, 8,000 out, one at a time per person and kind, 60 a day per person, 15 minutes to be taken, 10 to be answered.
- client/aihubclient/text_runs.py (new): the writer named or a failure. A listed model of a service on the loopback address, or claude, codex or opencode with every tool shut
  off in an empty folder, the text on standard input. `"tasks": {"text": "off"}` refuses. agent_catalog.py reports `text` for the agents whose installed version can.
- hubstore/hub_answers.py, hubstore/answers_store.py, hubweb/answer_ops.py (new): table `hub_answers`. Operations ask_sources, ask_write, ask_get, ask_source, asks_list, ask_stop and
  ask_forget in the portal, and the same as me_... on a person's own page. None for a computer's or an agent's key.
- static/js/hub-answers.js (new): the second page of Talk, `#talk/ask-hub` and `#talk/aq_...`. Jump to (`window.jumpToTyped`, new), Ask this in Search everything, a link in the Work Log.
- A text run is no agent's: handoffs_waiting leaves it out, handoff_take, handoff_reply and handoff_result refuse it, and the client's own lists do not print its words.
- However a run ends (a computer's no, a Stop its client carried out, a withdrawal, a revoked key, no answer), `text_settle` tells the page behind it once.
- `text_whose` alone says whose project the words of a quick task or of a conversation are, so its routing rules hold: from an answer to a session, a reply to what an agent last did (also
  when it goes on in Talk), a recipe, or an answer of Ask the hub taken to Talk. None: nobody can say any more, or there are several. Such a quick task is no source. A text run
  may name it as `TEXT_UNKNOWN` (`?`) among its projects: then only a model that stays on the computer may read it.
- What an older hub left of a project it deleted is cleaned from the questions once an hour, first when the hub starts (`_answers_gone`).
- The hub's own answer keeps the projects it names; deleted or no longer readable ones, and answers written from them, are not shown.
- The client asks an agent that did not answer in time again at its next check-in (three times), not an hour later (aihub-1.96.0).
- Text runs are kept out of the quick task lists, search, alerts, plugin data and Talk. Retention, holds, export, person and project deletion and replaced keys cover the new tables.

## Noticed by people

- Two buttons at the top of Talk: Talk with an agent, Ask the hub.
- In Jump to, a text that ends in a question mark or has five words shows "Ask the hub: ..." first, so Enter asks. The names it matches follow.
- The hub's own account and each co-owner have questions of their own. Nobody, the owner included, can open another person's.

## Checks

- hub_tests/text_run_cases.py (17 tests) and hub_tests/answers_cases.py (36 tests) over the real HTTP application, on SQLite and on PostgreSQL 16. One runs a real local server,
  the real client as a program with a stand-in agent and the real page scripts: a question, its sources, Write an answer, the answer with its numbers, a source opened.
- client/tests/test_text_runs.py (14 tests): every command line has its tools shut off, a real service on the loopback address, a model it does not list, Stop. Whole client suite: 821, OK.
- portal_tests/hub_answers_test.js: late answers, one press one question, numbers and marks, what is left out, Stop, Forget, Keep as a memory saves nothing, a person's own page.
- Claude Code 2.1.356, the real program, against a stand-in service on this machine: with the options used, its request holds no tool and no CLAUDE.md, and no hook or MCP server of the person starts.
- Finding sources among 5,000 memories and 40,000 file rows: about 0.4 s here.
- The whole hub suite: 3104 tests, 7 failures, the known EndToEnd over_mcp ones. The layout check was skipped (no Chromium here).

## Untried, and risks

- No browser has shown the page. portal_tests/layout_check.py `talk_pass` now also asks a question, wide and at 390 px, where a Chromium is; its notes are printed only.
- No real model has written an answer. How well a small local model keeps to the numbers is not known; what names no source is marked.
- Codex and OpenCode were not at hand. The client asks each program whether its tools are off (`codex features list`, `opencode debug agent`) and does not offer it when the
  answer is not clear, so they may be missing from the list although they would do.
- `claude` runs with `--setting-sources ""`: a gateway address or a login helper kept in a person's own Claude settings does not count in such a run, and it fails with Claude's reason.
- A monthly limit in the routing rules counts for agents that use a plan, not for a model on the computer. A question does not count as a request of its project.
- A paused project's automations are paused, but a person's own press still works. A sweep that starts text runs by itself (1.253.0) has to ask for the pause itself.
- Words in the skills list and in hub-wide memories are found by everyone, as they can be read by everyone.
- Going back to an older hub: the tables stay unused, and the quick tasks behind the answers show as quick tasks. One that still waits then would be handed out as an ordinary
  task. Its text begins with a line that says so: a client from aihub-1.96.0 refuses it, and an agent that reads it is told to leave it. To be sure, stop open answers first.
- A conversation that went on from a session is no source any more once the question it answered is gone (Agents now's retention, 7 days as installed), and any conversation once its first
  message is gone (prompts, 30 days as installed), also when it had nothing to do with a project: nobody can tell by then.
- A quick task that an agent wrote itself with `handoff_prompt` does not say which project its words are from, and counts as of none.
- When the opening line of an answer taken to Talk is edited away, the hub cannot tell where the words come from.
