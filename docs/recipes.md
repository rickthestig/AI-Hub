# Automation recipes (hub 1.150.0)

A routine (Connect, Routines and saved prompts) can carry an **automation recipe**: a set job on one project that the hub knows how to
read for, run and check, instead of a free-form task. This is section 4 of the generalization plan (GENERALIZE in docs/orchestration-roadmap.md), built on
routines, the quick-task inbox, the start page and proposed changes. There is no new scheduler and no new credential store.

## The recipes

| Recipe | AI | What it does |
|---|---|---|
| Project maintenance review | no | Compares recorded checks and summarizes dependency and README status. An optional repair plan requires confirmation. |
| Project status | no | Writes where the work stands (the start page's live part: latest saves, next steps, the board, notes not merged), worked out by the hub. |
| Summary of the changes | yes | Sends the changed, allowed files since the last run to the agent and keeps its short summary, which cites revisions. |
| README update proposal | yes | Asks for one unified diff of README.md (or another file you name) against the source revision; you send it for review. |
| Release notes | yes | The same for release notes at the top of CHANGELOG.md (or another file). |
| Failed-check summary | no | When checks before going live fail on a revision, lists what failed and the files that revision changed. |
| Board duplicates | no | Lists open board tasks of the project whose words mostly match. |
| Board triage | yes | Asks for a suggested priority and size for each open task, with a reason. It changes nothing on the board. |

## When it runs

- **On its schedule** (or Run now): the routine's own schedule, as for any routine.
- **After a save, once the project is quiet**: a save marks the recipe due; it runs once no save has come for the quiet minutes (default 10),
  or after 6 hours of steady saving. A burst of saves runs it once. Only saves after the recipe was made count.
- **When checks before going live fail** (failed-check summary only).

A recipe never starts itself again: the hub's own revisions (start page, notes merge) are ignored, and so is a save that only changes the
recipe's own output file or files it leaves out. "Only when these change" limits a save recipe to some paths.

Each run is identified by the recipe and its source revision (or, for board recipes, the board's open tasks), so a replayed save or tick never
runs twice for the same thing. Most runs a day (default 6) holds for scheduled and triggered runs; Run now is not counted. A failed AI run
(refused, failed, expired) is tried again at most twice, 15 and then 60 minutes later.

## What the agent is given

Only what changed between the last run and the source revision, as diffs cut to a budget, with the save summaries. Left out, and listed so
the agent can say what it could not see: files the project's `.aihubignore` names, the recipe's own exclusions, credential-like files, files
that are not text and anything the secret checks flag. The data is quoted, with a note that it cannot change the instructions, grant tools
or change policy, and that the agent must change nothing and answer in its reply only.

An AI recipe goes as a quick task to the computer or app the routine sends to, so it follows that computer's own rules (it asks first unless
its agent.json lets that agent run unattended). It is refused for a project whose routing rules keep work off cloud services, and on a hub
for more than one person it must go to one named computer or app of someone in the project. It counts against the project's caps for its
role (summary, README and release notes are documentation; triage is review).

## Proposals and undo

A README or release notes answer is kept on the run. **Send for review** turns its diff into a proposed change under the key that answered,
in Settings, Approvals; nothing lands until someone says yes there. With approval "Sent for review by itself" this happens as soon as the
answer comes. It is refused when:

- the answer changes any file other than the recipe's output, or has no diff;
- the file changed after the source revision (stale: run the recipe again rather than undo newer work).

**Undo** withdraws a proposal that still waits. Text a run writes changes nothing in the project, so there is nothing else to undo. Pause
(turning the routine off) stops scheduled and triggered runs; a recipe whose project is deleted pauses itself.

## Preview

Preview, in the form or for a saved routine, shows the source revision, the files it would show and the ones it leaves out with why, and the
text it would write or the prompt it would send. It sends and saves nothing.

Your own words in a recipe may hold blanks such as `{{goal}}` (hub 1.244.0, [prompt-blanks.md](prompt-blanks.md)).

## Operations

`routine_save(..., recipe={kind, project, trigger, paths, exclude, role, approval, destination, output, max_day, quiet})` ({} removes it),
`recipe_choices`, `recipe_preview`, `recipe_runs`, `recipe_propose`, `recipe_undo` (portal, owner and admins). Code: hubstore/recipes.py,
hooks in hubstore/routines.py; tests: hub_tests/recipe_cases.py.

## Flows

Hub 1.157.0 (Work Log P2). A recipe can carry a flow: up to 20 steps that run as board tasks in the recipe's project. Open it with **Flow**
on the recipe's row (Connect devices, Tasks, Routines and saved prompts), or make one in the project: Tools, [Runs by itself](runs-by-itself.md), New, **New flow** (1.276.0), with no routine to set up first. Steps are drawn in columns, so steps in the same column run side by side.

- A step is a **task** (an agent does what its title and detail say), an **approval** (waits for you to press Approve in the flow's run;
  no agent takes it, and since 1.280.2 Resume on the board does not let it go), a **task for a person** (1.276.0, below) or a **deploy** (an agent prepares the work, then the board's usual deployment follows, held for approval as always).
- **After**: the steps it waits for. **When**: once they succeed (the default), only if one of them fails (a recovery step), or once they
  have all ended however they ended (always). **Paths**: the step runs only when the save the run starts from changed a matching path;
  otherwise it is skipped and the steps after it go on.
- A failed step (its board task needs you or was cancelled) keeps every step after it waiting, deploy steps included, and starts its
  recovery steps.
- **Preview** walks the flow without running anything: tick steps to fail (a failed branch) and it says which steps run, are skipped, wait
  for approval, run to recover, are not needed or stay blocked, and lists the deploy steps that stay blocked.
- **Run it now** starts a run on the project's latest revision; Runs shows each step's state with Approve on approval steps.

Operations: `recipe_flow_get`, `recipe_flow_set`, `recipe_flow_preview`, `recipe_flow_run`, `recipe_flow_runs`, `recipe_flow_approve`
(portal). Code: hubstore/recipe_flows.py; tests: hub_tests/worklog_p2b_cases.py. The recipe's own schedule or trigger
runs the recipe's job, not the flow. The flow has its own, below.

### A step for a person

Hub 1.276.0. Pick **Task for a person** as the kind of a step. Say what there is to do, who does it (you, somebody in the project, or somebody without an account), and how many days they have. 0 is no date.

- The person gets it as an ordinary [task for people](tasks-for-people.md) once the steps before it are done, with its reminders. The days count from then. While every agent is stopped, or the project's automation is paused or outside its hours,
  nobody is asked yet, and the run says so.
- The flow waits until they press **Done**. What they write goes to the agents of the next steps as a quote, also through an approval in between.
- If they are late, say they can't, leave the hub, or you cancel the task, the flow stops: the step's board task goes to Needs you, with an alert. Mark it done there and the flow goes on. Pick **Go on without them** for a step that must not stop it.
- On the board such a step is called "For a person" with the step's name. What the person is asked does not stand there, since agents read the board.
- Deleting the flow's routine takes the task back from the person. A run that is under way goes on with the steps it began with when you only change the flow.
- These steps don't count towards the agent step limit.

An older hub treats such a step as an approval of yours: it waits, and no agent gets it.

### Let a flow start by itself

Hub 1.242.0. A flow starts only when you press Run it now, until you turn on more. Open the flow and unfold **Start by itself**:

- **On a schedule:** every so often, or at a time of day on chosen days, in your time zone. "Leave a planned time out when nothing new was saved" skips a time when
  nobody saved anything since the last run.
- **After a save** to its project, once nobody saved for the quiet minutes (10, or what you set; 6 hours of steady saving at most). Several saves start one run,
  and a step's Paths are compared with all of them. You can name the files that count.
- **An event rule** can start it too: in the project's Settings tab, [When this happens, do that](event-rules.md), pick **Start a flow**.

Press **Try it over** first: it lists when these settings would have started the flow over the last days, from the saves the hub still has, and the next planned
times. It starts nothing.

What always holds:

- The run is the one Run it now makes. Approvals, the step limit, the project's policy, pause and budgets, and the rules for where work goes hold the same.
- One run at a time. A planned time during a run is left out; a save waits and starts one run afterwards.
- At most 4 starts in 24 hours, or what you set (1 to 24). Event rules count too. At the limit a planned time is left out; a save waits until the limit lets it
  start, with the saves after it, and the flow says so.
- A run starts whole: when one of its steps cannot be added to the board, none stays there.
- No loops: a save that any flow or event rule made never starts a flow, also when you started that run by hand. A save by a key or an app while an agent
  works for this flow counts as its own too, since an agent may save with another key. A save you make in the portal always counts.
- While every agent is stopped, the project is archived, paused or outside its window, or the routine is turned off, a planned time is left out and a save waits.
- A time missed while the hub was off starts one run when it is back, not one for each.
- Three starts in a row that fail turn it off, and it says why.

A run that ends well says nothing. A step that waits for your approval sends one alert (Alerts, "A task on the agent board needs you"), and a step that fails
shows on the board as always. **What it decided lately** lists each start with how it ended, and each time or save that did not start one, with why (kept 30 days).
[The next seven days](week.md) shows its planned times.

Operations: `flow_starts_get`, `flow_starts_set`, `flow_starts_try`, `flow_starts_log` (portal, owners). Code: hubstore/flow_starts.py, static/js/flow-starts.js; tests:
hub_tests/flows_cases.py.

## Not built yet

Applying triage suggestions to the board, recipes that open board items, a weekly limit, and recipes for more than one project at once.

## Milestones and execution estimates

Open the flow editor for a project recipe. Add work steps, choose Add milestone, describe the evidence to check and add the approval milestone. It depends on all existing success steps. Steps added later can depend on the milestone. Check their After settings, especially after adding parallel branches. A skipped path counts as satisfied. A failed prerequisite prevents approval of a success milestone.

Under Estimate duration and cost, enter optional minutes and USD per agent step, then choose Preview. Preview uses the selected failure scenario. A failed attempt and a recovery task each count as work. Skipped, blocked and unnecessary steps do not. The parallel figure follows the longest dependency chain with unlimited workers. Sequential time adds the work together. Neither includes approval delays, queueing, additional retries or deployment time. A blank input uses the project median for each size. The Hub considers up to 100 most recently completed tasks per size over 90 days. It sums timed attempts per task, including recorded retries and reviews. Cost samples require a project-matched report with a known cost for every recorded handoff and no unpriced rows. This cannot detect omitted provider charges. Each metric needs five usable tasks per active size. Missing data makes that total unknown. The preview shows separate counts for time and cost. These inputs are temporary planning assumptions, not limits.

Save the flow before running it. New runs keep their own step definitions, including approval requirements. Older runs started before this release still depend on the saved recipe. Runs report approvals as available once their prerequisites are satisfied. Changing the project of a running recipe stops further scheduling for that run.

### Explore a scenario

Select small or large on each work step. Enter one changed path per line to test path filters. A blank list assumes every filter matches. Choose failed steps and preview. Expand Step timing and branch decisions to see dependencies and estimated start and finish offsets under ideal parallel execution. Failed attempts count as work, blocked or skipped steps do not. No resources are reserved.

Add milestone also lists success-path deployments that lack a direct approval prerequisite with matching or unrestricted paths. Draft approval adds a checkpoint with the same path filters and prerequisites, retaining the original deployment dependencies. Review the draft and save explicitly. Recovery and always-run deployments are left alone.

## Plan with the controller

In Connect devices, Tasks, Routines and saved prompts, open Flow on a project recipe. Expand Plan with the controller. Describe the goal and how to verify it, then choose Request a plan. Confirmation submits one planning item to the board. The usual controller routing, retries and provider charges apply. Keep credentials out of goals. The board must be running and have a suitable controller available.

Leave the editor while the controller works. Reopen it or use Refresh drafts. The five newest non-cancelled planning requests are shared across recipes for this project. A completed planning request means a draft is ready, not that the proposed work ran.

Review the proposed steps, then Load into editor. A draft contains up to six milestones and twenty total steps, including an approval after each milestone. Work is sequential unless the controller explicitly proposes parallel tasks. Check for conflicting edits, review all instructions and preview the branches. Loading replaces the editor contents after confirmation if steps are present. Saving and running are separate actions. Generated steps do not select deployment actions or grant tool access.

## Recover a failed flow and limit its size

Open the recipe flow and select **Refresh runs**. Expand a failed run to compare its recorded steps with current board status. For a run with a saved plan and ordinary tasks still marked needs_you, **Review recovery draft** fills the goal editor. Verify any existing recovery work first. Task titles and identifiers appear in the draft. Failure notes stay on screen. Only **Request a plan** and confirmation send the edited text. Loading the result replaces the editor steps. Save to replace the recipe or copy selected repairs manually. The old run stays in history.

Under **Step limit and estimates**, enter a whole number from 1 to 20 and save. Zero disables the limit. Every task and deploy definition counts, even on alternative or path-filtered branches. Human approvals do not count. You can save an oversized flow for editing. The server rejects its launch before creating any tasks. This does not cap model requests, retries or dollars. API clients can omit max_agents on a nonempty save to keep the current limit. Removing the flow clears it.

## Project maintenance review

In Connect, open Routines and saved prompts. Add a routine, expand Automation recipe and select **Project maintenance review (no AI)**. Choose a project, preview it and set a schedule or an after-save trigger. Choose alerts for notifications. A schedule can pick up scans that finish after the save. Unchanged scheduled results stay quiet. A recurring failure after recovery is reported again.

The report reads the latest work revision, the previous completed check run, the latest dependency scan and README refresh history. A regression requires a previous pass with the same check ID and definition. A missing result is unknown. An older dependency scan needs verification. README presence alone says nothing about accuracy. Configure checks, scans and README updates separately.

If action is suggested, open the latest report and select **Request repair plan**. The Hub checks for changes, then shows the proposed request including check labels. Confirming can use provider credits under board routing rules. It sends no raw failure logs. Review the controller draft in Flow under Plan with the controller. Loading, saving and running remain separate decisions.
