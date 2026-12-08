# Board review fits one hand-off - 2026-12-08 (Claude Duet)

Found on Erek's deal desk board: an item's five finished tasks went to **Needs you** because the hand-off of their one review to funnypc
was refused as too long. The one review of a whole item (hub 1.79.0) carried up to 60,000 characters of answers, but a hand-off to a
computer took 20,000 at most. A leader called over its API was not limited, so the tests did not catch it.

Erek, Dec 8: "I think agents need a higher limit than 20k chars or tasks on the board need a better way to transfer, like a temp dir that is
cleared after 24 hrs unless usage on the agent that is supposed to pick it up runs out or the task is reported back to as completed by the
agent or by being marked as done"

## Which one, and why

The higher limit, for the board. A computer's AI Hub client already passes every task as a file: it writes the prompt to TASK.md in the
task's own folder (~/.config/ai-hub/tasks/<id>/) and starts the agent with a short line that points there, never with the task on the
command line (Windows caps a command line at 32,767 characters, 8,191 through cmd.exe). So the 20,000 limit was only the hub's own, and
raising it for board tasks works on every client already installed (funnypc's included), with no client update and no second store to keep
in step. Those task folders are the temp dir; they are kept today, because they hold any files the agent made and any change it could not
save (`aihub.py task save --id ID` saves it later). Clearing them by Erek's rule is a client change left for his word.

## What changed (hub 1.82.1, client unchanged)

- `prompt_handoff_create` takes `long` (the portal's board only): the prompt may run to 120,000 characters (`BOARD_PROMPT_MAX`); other
  quick tasks stay at 20,000. The receivers' poll carries the first 20,000 characters of a longer task, with `prompt_length`; taking it
  (`prompt_handoff_claim`, `handoff_take`) or `prompt_handoff_get` gives it whole, which is what every client runs.
- Every prompt the board hands out (work, fix, one task's review, an item's review, a breakdown) is cut to fit that, with 300 characters to
  spare, and the part that asks for the answer or the verdict always stays whole. An item's review keeps every task waiting for it: their
  details (up to 4,000 characters each) and answers (up to 20,000, the most an answer keeps) share the room the rest leaves, so 30 tasks
  still fit. One task's review and a fix carry the answer whole (20,000); the item's detail goes whole (8,000).
- `board_task_set` takes status `review`: a task in Needs you that has an answer goes back to Review; for an item, each of its tasks in
  Needs you with an answer does, and the item's count of tries and agents to avoid start again. The card shows **Review again** for both.
  An item's `tasks` list says whether each has an answer (`answered`).

## Tests

`BoardOrderAndReviewTests`: a big item of six tasks (8,000-character details, 20,000-character answers) is handed to the supervisor's
computer for its review, over 20,000 characters and within 120,000, with every task; the poll carries its start and taking it gives it whole
(this test fails on 1.82.0); work, fix, review, item review of 30 tasks and breakdown prompts with every field at its longest all fit; the
long limit is the portal's alone; Review again for a task and for an item, and its errors.

## Untried

Pressing Review again on the real deal desk board after the update (its five tasks in Needs you are the case it was made for), and a real
agent reading a TASK.md of 100,000 characters.
