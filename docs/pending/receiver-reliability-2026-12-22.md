# The receiver keeps its word: failed saves, lost answers, cut-off deploys, long jobs (2026-12-22)

Cause: the client audit of 2026-12-22 (reproductions t4 to t9). Written for the next hub and client release (the code says hub 1.230.0 and
client aihub-1.90.0; change both if the merge gives other numbers). One new hub table, no changed one.

## What changed

1. Failed end-of-turn saves (client/aihubclient/save_problems.py, agents.py hook): written to .aihub/save-problem.json before the save starts, told to
   the hub with the agent's status (`save_problem`), shown on Agents now (Home and Connect devices) until a later save works, and tried again by the
   receiver with the hook's own push_merging, as the same agent, after 1, 2, 5, 15, 30, 60 minutes and then hourly (daily after three days), never while an
   agent is at work in the folder. scan() leaves out one file that is too large, unreadable or not UTF-8 by name; push keeps the hub's version of it in the
   manifest, so it is never a deletion; sync stops, changing nothing, when the hub changed such a file.
2. Unsent answers (receiver_outbox.py): results of queued jobs and answers to prompt handoffs go to unsent/ (0700, files 0600) before they are sent, and
   again at each look until the hub takes them. A job or task offered again is answered from there. An answer the hub refuses (a lease that ran out)
   is left in the task's folder as answer.txt. At most 200 items, 50 MB, 14 days.
3. after-pull commands (receiver_state.py, .aihub/after-pull.json): owed from before the pull until they succeed.
4. Long jobs (receiver_jobs.py): jobs/<id>.json, run by `aihub.py task job --id ID` in a process of its own. One job with commands at a time on the
   computer, watches beside it, never two in one folder. hubstore/tasks.py tasks_claim takes `running`.
5. A non-JSON answer is a TransientError; the loop catches everything but stop signals, logs a fault once and backs off (30 s to 5 minutes for a fault
   of its own; an outage is retried at every look, as before). Last good agent.json in agent.last-good.json.
6. receiver_tidy.py: old task folders and receiver.log, once an hour.

Hub: hubstore/agent_status.py (table agent_save_problems), data_rules.py (hold copies, export, deletion, retention), revisions.py (project deletion),
tasks.py; static/js/agents-now.js, static/style.css.

## Decisions

- The after-pull marker says "owed", not only "last deployed": a revision the home folder saved itself, or that someone pulled by hand, answered "Already at
  revision N" before and still does. A plain comparison would have started deploys on computers that never had them for their own saves.
- General actions do not run in parallel with each other: two projects' deploys at once may need the same ports, memory or package locks.
- A job whose process died is not started again at once: the hub offers it again after 30 minutes, as before, and never repeats a board deploy.
- Folders that hold work found nowhere else (retained checkouts, patches, files the agent made) are never removed unless agent.json
  tasks.clean_kept_days says so, because client/SETUP.md tells people to look there.

## Checks

- client/tests: 705 tests pass (31 new, test_receiver_reliability.py).
- test_hub: 2437 tests, the 7 known failures in EndToEnd over_mcp and no other; new hub_tests/receiver_cases.py (8) and portal_tests/agents_now_test.js.
- The audit's scripts t4 to t10 against a real hub and real client processes: a quick task waits 5 s beside a long action (29 s before) and 4 s beside a watch
  (59 s before); an answer and a job's result arrive after a 45 s outage and nothing runs twice; Deploy again runs the commands; a save that failed with the
  hub away shows, is saved about a minute after the hub is back, and clears; a 21 MiB file is named and stays on the hub.

## Untried

Windows and macOS (the detached job process, emptying receiver.log while others have it open), a real systemd service restart with a job running, a real
Docker deploy and watch, PostgreSQL.

## Risks

- An older hub does not know `running`: the client then asks for no new jobs once one is 25 minutes old, so the hub never hands it out twice; quick
  tasks and handoffs go on.
- The first receiver update to this version happens with the old loop, which waits for its job as before.
- A person editing by hand in a folder whose save failed may find those edits saved by the receiver's next try, as the next turn's hook would have done.

## Merging with the sync work (feat/sync), which rewrites projects.py

Take feat/sync's projects.py and cli.py and add only this (its left_here() already keeps a file the scan passed over from becoming a deletion):
1. scan(): the skip() helper and its uses: too large, unreadable, name not UTF-8, unreadable folder. The helper raises when the caller gave no `left`,
   so feat/sync's `left={} if left is None else left` must not hide that. It also fills hub.SAVE_LEFT_OUT, which holds these files only, not
   private or generated ones (they would show on Agents now otherwise).
2. folder_plan(): files of an unreadable folder must count as left here: `out|={n for n in base if any(n.startswith(s) for s in hub.SAVE_LEFT_OUT if s.endswith('/'))}`.
3. cli.cmd_push(): the last line, save_problems.worked(hub, root).
