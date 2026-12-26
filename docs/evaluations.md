# Model and workflow evaluations (hub 1.164.0)

The December 20 review (docs/orchestration-roadmap.md, larger proposal 2) asked to compare models, prompts, skills and routing on identical
inputs, with independent checks, latency, retries and disclosed cost, inside an explicit budget, and to adopt a route only on the owner's
approval.

## Sets

An evaluation set is a list of finished board tasks (up to 20). Add one from a task's Work Log page (Replay, Add to an evaluation set) or with
`board_eval_set_save(name, tasks, note, append)`. Each case keeps the task's replay record (hubstore/board_replay.py): its original revision,
its title and instructions with secrets taken out, its size, and the acceptance criteria the hub can check itself (file, text, check and
claims; see docs/acceptance.md). A task with none of those is refused: an evaluation needs a check that does not depend on the worker's word.

Saving makes a new version; an old version never changes, and its fingerprint names exactly what it holds. A case kept from an earlier
version keeps its record, so later runs of a set use the same inputs.

## Runs

Work Log, Evaluations: pick a set, a baseline and one to three more variants. A variant is a roster entry (the agent, model and computer:
the routing), optional extra instructions (a prompt change) and optional skills from the skill store (a skill change). Every case runs once
per variant as a replay preview of its own: no home computer, no deploy step, no secrets, held to that variant's agent, with the case's
criteria on it.

A run needs an explicit budget: the most runs (cases times variants, up to 40), the most known spend in USD and the hours the previews are
kept (1 to 168). Once the known spend reaches the budget, runs that have not started are cancelled. Spend comes from the usage each run's
agent reports: a tool's own cost, or an estimate from the prices in Usage and alerts. A run with no usage report has unknown cost, never
zero, and the comparison says for how many runs the cost is known.

Since hub 1.268.0 a variant can also say how hard its agent thinks (**Thinking**), so the same agent and model can be compared at two steps. The step is listed, not
adopted: set it in Settings, General, Thinking ([how-hard-agents-think.md](how-hard-agents-think.md)).

An evaluation runs each case once per variant. To repeat runs, vary more than the route or see how much results differ, use an [experiment](experiments.md).

## Comparison

`board_eval_compare(id)` (and the Work Log) shows per variant: cases passed (every criterion met), quality (share of criteria met; a case
that did not finish counts as none met), median run time, retries, known cost and its coverage, and the model's price where the hub has
one. Each variant is set against the baseline: cheaper (by measured cost when both are fully known, otherwise by price list), and better,
the same or worse on quality. A cheaper variant that meets fewer criteria is said to lose on quality. Recommended is the best quality, then
the lower cost, then the faster.

## Adopting a route

Adopt its route makes the variant's roster entry the first preferred route for a role (simple work, complex work, review or documentation)
in Setup and routing, for the hub or one project. It shows what would change first and changes nothing until the owner confirms
(`board_eval_adopt(..., approve=true)`). It is refused while the run is going, for a variant that did not finish every case, and for one
that lost on quality to the baseline. Prompt and skill changes are listed, not adopted: they belong in the project's own instructions.

Admin calls: `board_eval_set_save`, `board_eval_set_get`, `board_eval_sets`, `board_eval_run`, `board_eval_compare`, `board_eval_stop`,
`board_eval_adopt`.
