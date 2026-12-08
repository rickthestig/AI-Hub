# Board: sub agents in order, any agent when none can, one review per item (hub 1.79.0) - 2026-12-07 (Claude Duet)

Erek, Dec 7: "it doesn't seem that the tasks are being picked up by sub agents, there is no option to prioritize sub agents too, also
instead of sending each completed subtask to the leader agent to check, send results of all of them to the leader for one comprehensive
review so it doesn't get inundated with requests".

## Why tasks were not picked up

On the real hub the leader broke "improve the deal desk" into 8 tasks, and all 8 sat in To do with "No agent is on the board's roster yet":
the board hands work only to agents on its list, and the list was empty. Three of the four computers also run AI Hub clients older than
aihub-1.33.0 (funnypc 1.32.0 and 1.25.0, CRINGEUS 1.26.0, SCHEWL 1.14.2 and offline), which ask before running board work instead of
running it in the background. The leader's breakdown also said it was written without the project's files (no hub tools in that run).

## What changed

- `board_agent_order(ids)` (admin): the list's order becomes each agent's preference (1, 2, 3 ...); left out: none. The portal's Board
  tab Agents is now **Sub agents**, in that order, with **Move up** and **Move down**; each tier keeps its own order.
- Setting `any_agent` (on by default): when no agent on the list can take a task and none is only busy, any agent installed on the owner's
  computers takes it, one board task per computer, only on clients aihub-1.33.0 or newer that report the agent as unattended; most usage
  left, then uptime. Ids `any:<agent>@<target>` keep failures and avoids per computer. `board_agents` shows where one would go now.
- Review `leader` (new default; a stored `worker` moves to it once): an item's finished tasks wait in Review (stage `batch`) until none of
  its tasks is to do or underway, then one review of all of them goes to the leader (API or computer; with no leader set up, the supervisor
  or any agent). The verdict names tasks by number (`FIX:` then `2: ...` lines); named ones get a fix round, the rest are done; a FIX that
  names none needs you. Dependencies on a task waiting for that review count as met. A task with no item gets the leader's review alone.
- No new tables or columns: settings in meta 'board', the one-time move in meta 'board_review_leader'.

## Tests

hub_tests/board_cases.py BoardOrderAndReviewTests (9 cases, an API stub only, never a real model); two older notes' wording updated.

## Untried

Real computers taking work through the fallback, a real leader reviewing a whole item, the portal's Move up and Move down on a phone.
