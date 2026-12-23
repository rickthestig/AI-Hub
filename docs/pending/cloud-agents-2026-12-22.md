# Cloud agents: a board task on your own plan, 2026-12-22

Hub 1.247.0, client aihub-1.95.0. Off as shipped. Guide and what each provider allows, with links and dates: docs/cloud-agents.md.

## What changed

- hubstore/cloud_agents.py (new): the switches, what each computer can start, the checks before a task goes, the runs, Give it, Stop, Bring its result
  back. Tables cloud_projects, cloud_choice, cloud_runs and cloud_ready; settings in meta `cloud_agents`. No new column on an older table.
- client/aihubclient/cloud_agents.py (new): reads what `codex` and git can do, starts `codex exec --cloud --json`, watches it, reads the branch or pull
  request with git and stages the change. tasks.py, task_live.py and the map in `__init__.py` call it.
- static/js/cloud-agents.js (new): the pop-up on the board, on Sub agents and in Jump to; the card's line, link and Stop; the part in a task's window.
- Shared hub files: board.py (a cloud entry in the list, picking, sending, collecting, the tick), agent_catalog.py, prompt_handoffs.py (the poll says
  cloud agents are on; a cloud task goes only to a client that can do it), route_rules.py (a hook), board_live.py, board_fast.py, board_replay.py,
  evals.py, takeover.py, setup_discovery.py, data_rules.py (export), key_moves.py, revisions.py, admins.py, access.py, guardrails.py, demo.py, store.py,
  hubweb/operations.py, hubweb/audit_web.py. Portal: board.js, board-arrange.js, board-views.js, agents-now.js, glossary-terms.js, index.html, style.css.

## Decisions

- Claude Code is handed over by hand. Its docs say that `claude -p` rejects `--cloud` with a task. `claude -p --environment <pool>` starts one, but only on a
  self-hosted environment. The hub does not fake a terminal.
- Codex 0.175.0 removed `codex cloud` and `codex apply`, so no command reads the result. The task asks the agent to push a branch of its own, and the
  computer reads it. Where no branch comes, a pull request's link brings the work back.
- Neither provider has a stop command. Stop ends the hub's waiting and says to stop it on the page.
- A cloud task is never started twice by itself, since that spends the person's plan. The client asks (`cloud_report` state starting) right before the start
  and needs the answer. Any end after that without a clear no goes to Needs you, and a failure told after the provider took the task is no such no: a lost connection, a restart, 30 minutes of silence (SILENT), four
  hours plus one (LATE), or a fetch nobody took. A run whose task moved on has its hand-off withdrawn. Restart and take over are refused for it, changed
  board settings leave it alone, and a reply waits for its result.
- A task that anything but a person's Back to To do puts back while its cloud work may be going on needs that person again (`cloud_tick`).
- **One rule, where a run is started** (`_start` in `cloud_report`, `_once`): a task that a provider may have had before starts there again only when a person
  asked for it since. The person's own act sets the mark (table `cloud_asked`: Back to To do, a fix, a reply, Give it, handing back a takeover), the start uses
  it up, a clear no gives it back, and it goes when the task leaves To do and Underway. Whatever else puts a task back, it is stopped there and needs you.
  This holds for a round after a review too: with other agents on the list one of those does it, else it needs you.
- Everything else that may say no (project, board, pause, agent, Git link, rules, group) is asked at that moment by the same function as at the hand-out
  (`_may_go`). After such a no the task is back in To do and no try is counted.
- `cloud_runs.since` names the tasks another agent finished after that run, so an old run holds nothing up. That a provider had a task is kept as long as
  the task; what the run said goes after 90 days.
- After a stop or a failure only a person starts it again (`cloud_held`): replies that waited, `hubstore/git_work.py`, Review again and the plan (`cloud_again`) leave it alone.
  A task marked done drops the waiting reply and says so. Checks that pass do not take it off the board, since the next failure would start another.
- A run remembers the other tasks of its group (`cloud_runs.mates`). They need you when the first one goes, instead of going out on their own.
- The words for a cloud agent have plain titles (`board._to_agent`) and leave out the line of `git_work.py` that forbids a push. Follow-ups and reviews of
  pull requests are refused with the reason, since a cloud agent has no `git_propose`.
- A task group goes whole, and every task of it passes the checks.
- OpenAI's terms and its documentation do not settle whether a program may take the output. The switch says so with the link and leaves it to the person.
- A change from the cloud always waits for a yes, unless the owner picks "Do as with other board work".
- Text a person or an agent wrote that looks like it holds a secret holds the task back.

## Checks

- The whole suite: 2892 tests, 7 failures, the known EndToEnd over_mcp ones. The client's suite: 791 tests, passed, 1 skipped.
- hub_tests/cloud_agents_cases.py (new): the switches, the checks before a task goes, rights, and the whole way with the real receiver on a real local
  server, a stand-in Codex and a folder that plays GitHub: out, back as a change, approved; a pull request fetched; Stop.
- portal_tests/cloud_agents_test.js (new): the real page scripts asking a real local server, from the switch to the result. No browser: a stand-in page.
- hub_tests CloudRuleTests: the rule in every state a run can be in, every way a task comes back (listed there), with the earlier checks on and switched off,
  and every way a person asks again.
- hub_tests CloudOnceTests and CloudGroupTests, and the client's test_nothing_starts_without_the_hubs_answer: every way a task could have started twice,
  and what a task group sends. The page test covers the question before Back to To do.
- client/tests/test_cloud_agents.py (new): versions, sign-in kinds, option names, how a run ends, what cannot come back.
- ask_test.js and private_names_test.js pass.

After the last round of fixes: this feature's own classes (49 tests, the link now made as the portal makes it), work from GitHub and the Git link (121), the
board, take over, routing and moved keys (309), the client's file and its page tests. Not the whole suite.

After the rule was moved to the start: this feature's classes (66 tests), work from GitHub, the board, its folders, routing and take over (about 400). Not the whole suite.

## Untried, and risks

- **No real provider was used.** Codex's options, its JSON lines and whether its cloud agent can push a branch are taken from the documentation. The
  docs do not say when it pushes. If it does not, every Codex task ends with "there is no branch", and its pull request has to be pasted.
- `codex login status` is used only when `codex login --help` lists it, and its wording ("Logged in using ChatGPT") may differ.
- Which of Codex's messages count as a clear no (REFUSED in the client: not signed in, usage limit, an unknown option) is a guess at its wording. One that is
  missed only means that the task needs you.
- A hub message between "may I start" and the start itself can still be lost with the computer. Then nothing was started and the task needs you all the same.
- Git on the computer has to read a private repository over https without asking. If it cannot, the task says so.
- No browser has shown the screens: 390 px, both looks and the card's row of buttons are unseen.
- Windows: the start and the stop of the program were not run there.
- PostgreSQL: plain SQL that the converter knows, not run on a real server here.

## The owner's steps

Connect GitHub at the provider; update the computer's client; sign Codex in with ChatGPT; turn it on under Board, Cloud agents; add one; allow a project; try
one small task. Decide whether members may use their own plans (not built: the board hands work only to the owner's computers).

Rolling back: an older hub starts and leaves the tables alone, but does not know the agent names codex-cloud and claude-cloud. Remove the cloud agents from
the list first, or an older hub sends their work to the computer as an ordinary task naming an agent it does not have.
