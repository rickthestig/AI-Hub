# Experiments

One question, written down first; every combination of the settings run several times; then what the runs say, and how much they differ. For comparing models, prompts, programs or
parameters when one try is not enough: a paper, a thesis, or a choice you want to be sure of.

Open the project, then **Tools**, **Experiments** (hub 1.324.0, the hub's owners). Nothing runs until you press **Start**.

## What can run

| Kind | What happens | Needs |
|---|---|---|
| **A question to a model** | Your text goes to each chosen model, with the settings filled in where it says `{name}`. The model has no tools and sees nothing but that text. The hub reads the measures from the answer | A computer of yours with the AI Hub client: a model of your own there (Ollama and others), or Claude Code, Codex or OpenCode on your plan |
| **A command of the project** | A program in the project runs on a computer of yours, on a fixed revision in a folder of its own, in a Docker image if you name one. The last line it prints as JSON holds its measures | The command set up on that computer once (below). Client aihub-1.85.0 or newer |
| **A finished board task** | Agents do a finished task again, each in a copy of the project, and the hub checks the task's own acceptance criteria. It repeats what an [evaluation](evaluations.md) does once | A task with criteria the hub can check itself, agents on the board |

## Making one

1. **What do you want to know?** One question. It is kept with the results.
2. **What runs**, and on which models, computer or agents.
3. **What varies.** Give each thing a name and its settings, one a line. For a question, a right answer can stand behind it: `2 + 2 => 4`. Settings of several lines stand between lines with
   `---`. The names `revision` (a command) and `thinking` (a board task: low, medium, high, highest) mean what they say, and **More choices** has temperatures for models of your own.
4. **What counts.** The first measure decides; the others are shown beside it. For a question the hub can read: whether the answer is the expected one, whether it contains it, the last number in
   it, or a field of a JSON answer. Time, cost and tokens are always measured.
5. **How much**: runs of each combination, and where it stops, in dollars and hours.

Under the form the hub says how many runs that is and what they may cost, going by earlier runs, by what the agent used before or by the length of the text. When it can't know, it says so.
**Run one first** runs a single one and waits, so that you see the real cost before the rest.

### Setting up a command

In the project's folder on that computer, once, with your own program:

```
aihub.py checks add train "python3 aihub-trial/run.py python3 train.py --rate {rate} --seed {seed}"
```

`aihub-trial/run.py` is a small program the hub lays beside your files for each run. It fills in `{rate}`, `{seed}`, `{repeat}` and your other names and starts your program. Your program can
also read `aihub-trial/settings.json`, or the variables `AIHUB_RATE`, `AIHUB_SEED` and `AIHUB_REPEAT`. At the end it prints one line such as

```
{"accuracy": 0.91, "false_alarms": 3, "cost": 0.004}
```

A yes or no counts 1 or 0. `cost` (dollars) and `tokens` are optional and count towards the limit. The hub never sends a command: it only names the one on your computer, and stops the
experiment if that one changes.

## While it runs

- The plan is fixed at the start, with everything it names: the revision, the computer, the models. It gets a fingerprint. To change something, copy it.
- One run at a time, so that runs don't slow each other down (board tasks: up to four). All combinations run once in a mixed order, then all again in another one, so an early stop leaves every
  setting about equally often.
- **Stop** keeps what is done, and **Go on** runs only what is missing. A restart of the hub or a computer that was off does the same.
- It stops by itself at the limit in dollars (a run that would likely pass it is not sent), after the hours, after five runs in a row without a result, and when what a model or agent cost can't be known
  although there is a limit in dollars. A program that prints no `cost` is not stopped by it, and the page says so.
- A run that ended with an error is *failed* and counts as a result of the experiment. One that never ran properly (Docker, the network, the computer) is sent again twice, then it is *did not
  run*. Both stay in the list with the reason, and **Try again** keeps the earlier try.

## Reading the results

- **The strip**: each dot is a run, the bar the average with its 95 percent interval. The table has the same numbers, the average and the standard deviation between runs.
- **The sentences** compare every setting with the first one (or another, under **More choices**) for the measure that decides, inside each combination of the other settings. A difference is called one
  only with at least five runs on both sides and when chance alone would give it in fewer than 5 percent of cases, corrected for how many settings are compared, and the interval of the difference leaves zero out. Otherwise it says *no clear
  difference* or *too few runs*. While runs are still going there is no verdict.
- **What weakens it** stands beside it: failed runs that were left out, an early stop, runs you added after a look, an image or a model that changed on the way.

A result holds for the settings that ran. Repeats of the same question to a model show how much its answers vary, not how it would do on other questions: vary those too.

## Download for a paper

A ZIP with `README.md` (the plan, what happened, how the numbers are made), `runs.csv` (a row per run, missing ones included), `summary.csv`, `comparison.csv`, `table.tex` (LaTeX, booktabs),
`figure.svg`, `plan.json` and `raw.jsonl` with every run whole. It names your computers, so look through it before you publish it.

## Good to know

- To repeat an experiment, open it and press **Copy as a new one**: the same settings, seeds and revision.
- Seeds go to your program and to models that run on your own computers (client aihub-1.103.0). Claude Code, Codex and OpenCode take none, and the page says so: the same run can come out differently.
- Every owner of the hub sees a project's experiments; each runs on the computers and plans of the one who starts it, and only they can go on with it. Board tasks use the hub's own agents, so on a
  hub for several people only its own account starts those. Agents can't start an experiment. **Delete** also calls back what is still out.
- Raw data stays until you delete the experiment, unless the owner set a time for replies (Settings, Data): then the words of a run go and its numbers stay.
- At most 120 combinations, 100 runs of each, 1,000 runs in all (60 for board tasks), 100 experiments per project.

Numbers: Student's t interval for the average, Wilson's for a yes or no; a two-sided permutation test inside each combination of the other settings; Holm's correction.
Code: `hubstore/experiments.py` (the plan), `experiment_runs.py`, `experiment_results.py`, `experiment_stats.py`, `hubweb/experiment_ops.py`, `static/js/experiments.js`.
