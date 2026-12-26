# The agent board

Hub 1.61.0 (leader, fallback, preference and uptime: hub 1.62.0; agents and models from your computers: hub 1.64.0; every item broken
into tasks first: hub 1.73.0). A backlog board whose tasks the hub hands to your agents, on this
computer or any other. Whatever you add is an **item**: a **leader** (the task controller) breaks it into tasks and puts them in order
before any of it reaches the board; a **fallback leader** does it when the leader is not available or has just failed. **Workers** on a lesser model take the small tasks and review finished
work. A **supervisor** on a stronger model takes the big tasks and the ones that keep failing review. Work goes to the agent you prefer that
can take it now, then the one with the most usage left, on a computer that is online enough and has that agent (and model). Agents fetch
whatever tools a task needs themselves, so the board routes by agent, not by tools. The hub itself
(on the server, always on) hands the tasks out, checks in on them and sends finished work for review. You can send any result back with your
own message, and see what each agent last did.

Open it in the portal: **Board** (its own section, with tabs Tasks, Completed, Lessons, Sub agents, Agent results). Its
leader and settings stand in **Settings, Tasks and board**.

## 1. Put agents on the roster

Nothing goes to an agent that is not on the roster. **Agents on your computers** lists every agent your computers report (Claude Code,
Codex, OpenCode, Antigravity, any agent a computer describes in its `switch.json` ...), with the models each offers there and which computers
have it; **Add as worker** or **Add as supervisor** puts one on the roster. Or open **Add an agent** and fill in:

- **Computer or app**: *Any computer that has the agent (and model)*, so the board picks the computer each time (the one with the most usage
  left, then online most, then least busy), or one that is listening for tasks (its AI Hub client runs `aihub.py tasks`, or a connected app
  such as Claude Duet). You can also type a computer's name, one client's name or a connector's name.
- **Tier**: *Worker* (a lesser model: small tasks and reviews) or *Supervisor* (big tasks, and what fails review).
- **Agent** and **model**: which agent to run (claude, codex, opencode ...; needed for *any computer*) and which model it should use. The
  model field lists the models your computers report for that agent; you can also type a loose name such as `sonnet`, `gpt sol`,
  `deepseek flash free`, `mistral large 4` or `glm 5.3`, which finds the model whose name has every word. Leave the model empty to let the
  computer choose. Computers with client aihub-1.27.0 or newer start the agent with that model; older ones ignore it.
- **Tasks at once**, your **preference** (1 is your first choice; empty for none) and, if you like, **only these projects**.

**Cloud agents** (hub 1.247.0, [cloud-agents.md](cloud-agents.md)): Codex Cloud and Claude Code in the cloud are a kind of their own, off as shipped. They are
added under **Cloud agents**, never taken for "any agent", and take only tasks of projects that allow them.

The same computer can be on the roster more than once, for example Claude with Opus as the supervisor and OpenCode with a free model as a
worker. Nothing on the board is tied to particular computers or models: every hub sets up its own roster from what its computers report.

**Agents and models (client aihub-1.29.0 or newer).** Each computer's AI Hub client reports the agents installed there, the models each
offers and whether it can run a task with nobody there: Claude Code's model names (`opus`, `sonnet`, `haiku`, `fable`, `mythos`; add more
under `agents.claude.models` in that computer's `switch.json`), every model `opencode models` lists (including models OpenCode reaches through a
local bridge, such as Mistral or GLM models, on the computers that run the bridge), and the models in Codex's own `config.toml` and its profiles.
Client aihub-1.32.0 fills in the other agents too (Copilot, Gemini, Cursor, Kimi, Grok, Kilo, Goose, Mistral Vibe ...): the models their own
`--help` names, their own `models` command when the help lists one, and the model names in their own settings files (model keys only;
client/SETUP.md, "Models for the agent board").
It looks again at most once an hour and sends the list when it changes. A computer on an older client counts with the agents it
named when it enrolled, and its models are not checked: the model field then says which computers to update (Connect devices, **Update
all computers**). You can always type the exact model name instead.

Each computer still decides whether a task runs: the board sends ordinary quick tasks from the portal, so a computer's own `agent.json`
rules apply (ask the person there, or run unattended where it allows tasks from the portal).

## 2. Preference, then availability

Among the agents of a task's tier that can take it now, the board picks by **your preference** first, then **usage left**, then how much of
the week the computer is online, then how busy it is. Set **Pick among agents by** to *Usage left, then your preference* to put usage first.
The same order holds for supervisors and workers.

An agent cannot take a task now when its computer is not listening, it is at its limit, it is out of usage or below the level you set, its
computer was online less than **mostly online** percent of the last week (default 50; 0 turns it off), or the computer does not have the
agent, cannot run it unattended or has no model like the one the entry names.

**Uptime**: every five minutes the hub notes which computers are listening for tasks. A computer's uptime is the share of the last week it
listened, and stays unknown (and is not held against it) for its first day.

### Tools the work needs (hub 1.87.0, client aihub-1.36.0)

When the leader breaks an item into tasks it also lists the tools the work needs beyond reading and editing files, each with a one-line
reason: a **command** (a program name such as `pytest` or `npm`; never a shell or a wildcard), an **MCP server**, a **network** host, or a
**credential** (the name of an environment variable, never its value). Shells (`bash`, `pwsh`, `sudo` ...) and wildcards are refused; a
program that can run other code (`python3`, `node`, `npm`, `uv`, `docker`, `git` ...) is marked so you know what a yes allows.

- The approved list belongs to the **project**. A tool the project already has never asks again, and neither does the hub's own MCP server.
- Since hub 1.98.0 nothing waits for an OK on tools: the tools the leader names are added to the project's list at once and its tasks go
  out. The OK you give is on folders outside a task's own instead (below). Lists that waited under 1.87.0 were granted when 1.98.0 started.
- **Use tools** (Settings, Tasks and board; on by default) gives board work the tools its leader names. Off, nothing is added to the project's list and
  board work gets no tools beyond its folder and the hub's own MCP server (client aihub-1.38.0 or newer leaves the project's rules out). Each
  item or task can choose for itself: a **Use tools** box in **Add to the board**, and **Use tools** or **Don't use tools** on its pop-up
  (`board_task_set use_tools`). An agent's `board_add` takes `use_tools` too. The old setting `ask_tools` is still accepted and does nothing.
- **Edit tools** on a pop-up changes an unfinished item's list; new ones join the project's list unless Use tools is off for it.
  `project_tools_remove` takes one off the project again.
- `project_tools_get` (MCP tool and client call) reads a project's list and what each kind of agent does with it. An agent adding a ready
  task with `board_add` (kind task) may pass `tools`.

**When nobody named any** (hub 1.323.0): a ready task without `tools`, an item kept as one task, or a plan whose leader named none. When such
work goes to an agent (or to its reviewer), the hub adds the ordinary programs it needs to the project's list, and the task's history says so:

- the ones the title, detail or acceptance criteria name as a command: in backticks (`` `pytest -q` ``) or with arguments (npm test). A word in a
  sentence, or one the task says not to use, does not count;
- the ones the project's files show: `python3` for Python files with tests or settings, `node` and `npm` for a `package.json`, `node` for plain
  JavaScript, `go`, `cargo`, `mvn`, `gradle`, `dotnet` and the like.

They come from a short fixed list: never a shell, `docker`, `git`, `ssh`, a program that fetches others (`npx`, `pip`), a network host or a
credential. Nothing is added while the task waits for a yes, with Use tools off, for a project whose work runs in containers, or when you took that
program off the project's list before (until you add it again yourself). For work from outside (an address, a Git issue, a tracker, a plugin) only
the project's files count, never its words.

What each agent does with the list: the AI Hub client (aihub-1.36.0) writes the project's commands and MCP servers into the task's folder as
Claude Code allow rules (`.claude/settings.local.json`: `Bash(<name>:*)`, `mcp__<name>`), nothing wider and never a bypass; an MCP server
still has to be set up on that computer. Codex (`--sandbox workspace-write`) and OpenCode (`run --auto`) have no per-folder allow list, so
their runs are not narrowed per project. Network hosts and credential names are listed for the agent in the task itself; no agent here
narrows them per project.

### Folders outside a task's own (hub 1.98.0, client aihub-1.38.0)

Board work runs in its own task folder (`~/.config/ai-hub/tasks/<id>/` on the computer). When it must read or change files elsewhere, for
example publishing a site into its web root, it asks, and you decide each folder:

- A worker ends its answer with one line per folder: `NEED FOLDER: /absolute/path | read or write | why`. The task goes back to **To do**
  and waits as **Waits for your OK on a folder outside its own**; nothing goes out until you answer, and it counts as something that needs you. The leader can name folders on a task of
  its breakdown too (`"folders": [...]`), and that task waits the same way.
- Answer in **Approvals** (kind Folder) or on the task's pop-up, where the question stands at the top (hub 1.323.0): **Allow** or **Decline**. Until
  then its card says **Needs your OK on a folder**, and Needs me and the line over the columns count it. Allowed, the task goes out again and carries on
  where it stopped, with the folder in its prompt. Declined, it goes on without it and is told not to ask again; a folder inside one you
  declined is not asked for again either.
- **Allow a folder** on a task's pop-up (under **Settings of this task**) gives one before anyone asks; on an item it holds for all its tasks. **Remove** takes one off.
  (`board_folder_allow`, `board_folder_remove`; portal only.)
- Never allowed: the root, system folders (`/etc`, `/usr`, `C:/Windows` ...), a home folder as a whole or anything above one, folders that
  hold keys (`.ssh`, `.gnupg`, `.aws`, `.claude` ...), the AI Hub client's own folder, wildcards, `~`, `..` and relative paths.
- Reviews and breakdowns get every folder read only. On a multi-user hub a project's maintainers may decide on their own page, never for a
  task they added.

What the computer does: the AI Hub client (aihub-1.38.0) asks the hub what the task it took may use (`board_task_access`, only for a task its
own key claimed), checks each folder again, and writes Claude Code rules in the task's folder: read gives `Read(//path/**)`; write gives
`Read(//path/**)` and `Edit(//path/**)` and adds the folder to `additionalDirectories`, so the unattended run may change and delete files
there. Windows paths are written as `//c/path`. Codex and OpenCode are not narrowed to folders: they run as they are set up on that computer.

## 3. Usage left

Levels come from:

- the AI Hub client (aihub-1.27.0 or newer), which reports Claude Code's own five-hour and weekly meters as it runs; since aihub-1.102.0 also after board work and
  quick tasks with nobody at the computer, when Claude Code's service said how much is used, and for Codex from its own record of the run (no extra call);
- any agent, with the MCP tool `usage_left_report`;
- you, under **Usage left** (for a service that reports nothing);
- a task's answer that says the agent is out of usage, which marks it empty until its reset (or for an hour);
- an agent that ran out (hub 1.81.0): the AI Hub client (aihub-1.34.0) tells the hub when a switch or a task run hits a limit, and the agent
  that takes over is asked to look at the computer's own usage stats (`modelswitch.py usage --agent NAME --report`) and report them, or to
  call the MCP tool `usage_limit_hit`.

Where an agent that ran out counts as out (hub 1.81.0): on a hub for one person, on every computer and app, since one plan most likely
covers them all; on a hub for more than one person, on that person's computers and apps only, never on other people's. Task routing's
options can widen it to everyone on the hub (one shared plan) or narrow it to the computer that hit the limit (a plan per computer). Only
hub admins see these reports, on the Status page under agent limits, with where each one counts; a person's own task notes never mention
another person's keys.

## 4. The leader and the fallback

**Leader and settings** (in Settings, Tasks and board) picks the **leader**, the model that breaks every new item into tasks, and a **fallback leader** for when the leader
is not available or has just failed on an item (that item then goes to the fallback at once). With neither set up, the **supervisor** on
the roster (else a worker) breaks items down as a quick task; with no agent on the roster either, the item waits. Each can be:

- **An agent on one of your computers (Claude Code, Codex, OpenCode ...)**: the leader's work goes to a computer as a quick task. Pick the
  agent and its model from what your computers report (for example Claude Code with `opus`, `mythos` or `fable`, Codex with a GPT model,
  or OpenCode with free DeepSeek, which needs no key), then a computer, or leave it on **Auto**: the computer that has that agent (and a
  model like it) listening now and is online most of the week (at least the **usually on** percent you set, default 80), since the board
  is meant to run around the clock.
- **A model on this server or your own network (no key needed)**: any OpenAI-compatible model server the hub can reach, such as Ollama.
  This is the leader installed with the hub: the hub on your server asks it directly, with no computer involved.
- **A model API with your key**: any OpenAI-compatible chat API (presets for DeepSeek and OpenRouter, or your own address and model). You
  type your own key: it is stored sealed and never shown again, each leader with its own. The hub calls the API only to break items into
  tasks, through the same address guard as webhooks (https only; a server on your own network only when you tick that box).
- **None**: you write the tasks yourself.

**Test the leader** and **Test the fallback leader** make one real call (an API may charge a few tokens) or send one short test task. The
line under each says where it would run now. You choose the models either way. Changing these settings needs a sign-in from the last few
minutes.

### A small model on the server (optional)

To run the leader on the hub's own server with no key, add a model server beside the hub, for example Ollama in the same Docker Compose
file (with `ollama:` under the file's top-level `volumes:`), pull a small model once, and pick the preset **A small model on this server**:

```yaml
  ollama:
    image: ollama/ollama
    volumes: [ollama:/root/.ollama]
    restart: unless-stopped
```

Then run `docker compose exec ollama ollama pull qwen2.5:7b` and use the address `http://ollama:11434/v1` with model `qwen2.5:7b`. A model
this small breaks simple items into tasks well enough; keep a stronger fallback (OpenCode or an API) for larger ones. The hub never
installs or downloads a model by itself.

## 5. Add work

- **Add**: a title, as much detail as you like, the project the work is in, priority and any tasks it waits for. Anything from one fix
  to a whole product is an **item**. The leader breaks it into tasks (up to 30) with sizes, priorities and which waits for which, and only
  those tasks reach the board; the tasks keep the item's priority (if you changed it) and wait for what the item waits for.
- **Look at the plan first** (hub 1.264.0): tick it, and the leader's tasks for this item wait for you before any of them reaches the board. See
  [below](#look-at-the-plan-first-hub-12640).
- **Templates** (hub 1.244.0, [prompt-blanks.md](prompt-blanks.md)): keep tasks you add often, with their detail, size, priority, what done means and
  who gets them first, and start from one in Add.
- **A small item stays one task**: when the leader answers with a single task, the item itself becomes that task, worded as the leader
  wrote it, so a one-line fix is not split for nothing.
- **Items** (above the columns) lists items being broken into tasks and those whose tasks are on the board ("3 of 5 tasks done"). Open
  one to see what you asked for, the leader's answer and its tasks. An item is done when all of its tasks are.
- **Add as one task**: an item still waiting to be broken down (for example with no leader and no agent set up) can go on the board as
  one task, as you wrote it.
- **Files** (hub 1.241.0): Add takes pictures and files, by the button, by paste into the details or by drop. The leader is told their names and an
  API leader sees the pictures; each worker gets them in a folder beside the project, and they are not saved into the project. A worker's computer
  needs client aihub-1.93.0 for a task with files; an older one is passed over, and the board says so. They go 30 days after the task finished.
- Agents add work too, with the MCP tool `board_add` (a restricted key only to its own projects): by default it is an item the leader
  breaks into tasks; `kind` `task` adds one ready task as written, for an agent that has already done the breaking down.
- The hub adds work itself for the README refresh (hub 1.84.0, docs/readme-refresh.md): when a save raises a project's version, a small
  task created by *README refresh* asks a worker to bring the README up to date, and a big one asks the supervisor for a rebuild when needed.
  Since hub 1.89.0 these wait in **Repeating jobs**, not in the columns (below).
- **From outside** (hub 1.261.0, [start-from-outside.md](start-from-outside.md)): an address an owner made adds work when a script or a service calls it. Its card says
  "From outside" with the address's name, and as installed it waits for your yes before it runs. What a Docker worker makes of it waits for you too. It joins no
  task group with other work.
- **Repeating jobs** (hub 1.89.0): work that comes back again and again, such as README refreshes and dependency scans, is grouped in one
  folded **Repeating jobs** section above the columns instead of crowding them. It shows each job (open runs, how many need you, done and
  cancelled, the last one finished) and its open runs as cards; a run that needs you still counts in the board's summary. Each run still
  belongs to its own project and saves there. A task is a run when the hub adds it for one of its own jobs (created by `readme-refresh` or
  `dependency-scan`) or when it is added with `repeating` set to a job name (`board_add(..., repeating="log-rotate")`: lower-case letters,
  digits and hyphens, up to 40). A job the hub does not know is labelled from its name ("Log rotate").

## 6. What happens to a task

1. **To do** until the tasks it waits for are done and an agent of its tier can take it.
2. **Underway** with that agent. A task nobody takes within the check-in time is withdrawn and offered to another agent. One that an agent
   declines, cannot do or runs out of usage on goes to another; after three tries it needs you, unless an agent on the board has not
   tried it yet (failover, hub 1.117.0).
3. **Review**. By default (hub 1.79.0) the leader reviews: a finished task of an item waits in Review until none of the item's tasks is
   still to do or underway, then the leader gets all of them in one review (a task that is not part of an item goes to the leader alone).
   You can pick a worker or the supervisor to review each task on its own instead, or nobody. The reviewer answers PASS or FIX with what to
   change; a review of a whole item names the tasks to fix by number, and the ones it does not name are done. A check that the reviewer's computer
   refuses to run is no reason for a FIX by itself (hub 1.323.0).
4. A FIX goes back to the agent that did it, on the same computer, with the notes. When that agent is only busy, the task waits for it, at most the
   check-in time after the FIX (hub 1.323.0); when it is gone, switched off or out of usage, another agent takes it at once. After the number of fix rounds you set, a worker's task moves up to the
   supervisor, and a supervisor's to **Needs you**.
5. **Done**. Open any card to read the result, the review and the history, **Reply to the agent**, **Approve**, **Cancel**,
   **Mark done**, **Back to To do** or **Remove**.

A task in **Needs you** that has an answer (its review could not go out, or came back unclear) has **Review again**, which sends it back to
**Review** for another look. An item's card has it too when any of its tasks waits on you with an answer: they all go back, to be reviewed
together (hub 1.82.1). A task the board hands to a computer may run to 120,000 characters (other quick tasks stay at 20,000): the computer
writes it to TASK.md in the task's own folder and its agent reads it from there, so it never goes on a command line, and every AI Hub client
already does this. Longer details and answers are cut to share the room, and every task of an item's review is still in it.

### Look at the plan first (hub 1.264.0)

As installed, the leader's tasks for an item go on the board at once. You can look at them first: tick **Look at the plan first** in Add for one item, or choose in the
board's settings **Never**, **Big items** (more than a number of tasks you set, 4 to begin with) or **Always**. Needs you and Approvals then show "Plan ready: 5 tasks", and an alert says so.
Nothing of the plan is on the board, and no agent can take any of it, before you press **Start**.

On the plan's page (address `#decision/plan:<item>`) you see each task with its words, its size, what it waits for, who would probably do it, and about what such a task used in this project
lately (only where at least three finished ones have a known price). You can:

- change a task's title, words, size and what it waits for, move it up or down, add one, and join two into one;
- **Drop** a task. **Undo** or **Put back** brings it back. What waited for it then waits for what it waited for;
- write a note on a task or on the whole plan, for the leader.

Every change is kept by itself. Two tasks that would wait for each other are refused, with their names. When the plan was changed or started on another screen, nothing is written over: the
page says so, leaves what you typed in view and offers the newer plan.

- **Start** puts the tasks on the board as you see them. The project's rules, limits, pauses and approvals hold for each, as always. Your order counts before the leader's priorities.
- **Ask for a new plan** sends your changes and notes back to the leader. That is one more planning run, and the hub says which one before you press. The plan you had stays if no new one comes.
- **Cancel the item** ends it. **Reply**, **Add as one task** and **Back to To do** on the item work as they do for any item in Needs you.

Good to know:

- One yes, not two: work that waited for a yes and got it (from outside, from Git, from a tracker, another person's) goes on without this look, even with **Always**. The tick in Add always counts.
- An item that the leader leaves as one task waits only with **Always** or the tick. Repeating jobs, planning drafts and profile choices never wait.
- A plan that waits two weeks gets one reminder. Nothing starts or ends by itself, and a restart of the hub changes nothing.
- Only owners of the hub change or start a plan, in the portal. No key and no agent can. Auditors and security admins read it.
- A hub put back to an older version shows an ordinary item in Needs you: **Back to To do** plans it again.

Operations (portal): `board_plan_get(id)`, `board_plan_save(id, version, tasks, note, moved)`, `board_plan_start(id, version)`, `board_plan_again(id, version)`, `board_plan_settings()`,
`board_plan_settings_set(mode, more_than)` (a fresh sign-in), and `plan_first` in `board_task_add`.

### Tasks that wait for each other, and one bad task (hub 1.228.0)

- A task whose prerequisite was **cancelled** goes to Needs you and names it. **Back to To do** on it goes on without the cancelled one; or
  put the cancelled one back to To do first, then this one, and it waits again. A prerequisite that was **removed** is not waited for.
  An **item** that waits for a cancelled task is held the same way once, before it is broken down. Tasks of one item that already wait for the
  same cancelled task come to Needs you together, in one alert.
- When a leader's breakdown makes two tasks wait for each other (or go round in a longer circle), the board leaves out the part that closes
  the circle and says so in the task's history. A circle an older hub made comes to Needs you on one of its tasks; **Back to To do** lets
  that one go first. `board_task_set` refuses `depends` that would make a circle. Tasks of one group may depend on each other, as in a
  breakdown, since one agent does them in one go.
- A task the board itself stumbles over (an answer it cannot use, a fault in the hub) goes to Needs you with a plain reason and the answer,
  and the other tasks go on. The error is in the hub's log. Before, one such task stopped the whole board until it was removed. When it is an
  item's review, the item stays Underway and its finished tasks come to Needs you: **Review again** on the item sends them out for review again.
- **Back to To do** on an item that was already broken into tasks goes on with those tasks. On a cancelled item, the tasks cancelled with it
  come back too, one that had an answer straight to its review. An item with nothing left to go on with (all done) is broken down again.
- When the hub stops while an API or local leader is thinking, the work is asked again as soon as the hub is back, whatever **Retry
  interrupted work after missed heartbeats** says. That setting is for work on computers. Work left more than a day ago is not asked again by
  itself, since a model may cost money: it comes to Needs you, and **Back to To do** (or **Review again**) asks again.

### Replying to the agent (hub 1.81.0)

Every task's card has **Reply to the agent**, whatever its state but cancelled. With an answer to fix, your reply sends it back to the agent
that did it, as a fix. With no answer yet (waiting, or stuck after failing), it goes out again with your words beside what happened. While
its work or review is out, your reply waits on the card and goes back with the answer as soon as it comes. An item not broken into tasks
yet takes your reply to the leader; an item that has tasks lists them, and you open one to reply to its agent. On a card that waits for a yes
a reply is not that yes (since hub 1.258.2): your words are kept with the task, and it starts when you press **Approve**.

### Changes an agent could not save (hub 1.81.0, client aihub-1.34.0)

A task for a project asks its agent to save with `patch_files`. An agent that cannot (it has no AI Hub tools, or saving needs an approval
nobody can give while it runs unattended) writes its whole change to `hub-changes.patch` in its run folder instead, with
`hub-changes.json` (`{"base_revision": N, "summary": "..."}`) beside it. The computer's AI Hub client then saves that patch on the project
with its own key, merged onto the latest revision, and the answer says which revision it became. Renames, binary files and paths outside the
project are refused, and the answer says how to save it by hand: `aihub.py task save --id ID` on that computer (`--file` for a patch under
another name, `--project` for a task from before 1.81.0, `--base` for the revision it was made on, `--dry-run` to check it first). Git link
rules still apply: a key whose saves go to a pull request has its save refused.

With leases on (hub 1.103.1, client aihub-1.53.1), a worker's saves stop when its time does. The client runs each task with `AIHUB_TASK_ID`
set, and its AI Hub MCP bridge (`aihub.py mcp`) tags every `patch_files` and `checkpoint` save the agent makes as `worker-ID/N` (an agent
that passes MCP servers only part of its environment is still recognised by its run folder). The hub refuses such a save once the lease ran
out, was revoked or went to another computer, and remembers the first one, so an attempt that saved and then lost its lease stops in Needs
you instead of being retried over the saved change. `aihub.py task save --id ID` still works after the task answered, so the save-by-hand
step its answer gives is not refused. Other saving tools (restore, uploads in parts) are not tagged.

**Stop every agent** (Settings, Security) stops all hand-outs at once; answers already out are still collected.

### In the background (hub 1.76.0, client aihub-1.33.0)

Board work, the leader's breakdown on a computer included, runs in the background: the computer that takes it runs it with no question and
no notification, and the board shows the answer when it comes back. To be asked first instead:

- **For all board work**: tick **Ask on the computer before board work runs** in the board's settings.
- **For one item or task**: tick **Ask on the computer before its work runs** when you add it, or open its card and press **Ask before it
  runs** (or **Run in the background** to go back). An item's tasks follow the item. Work already out keeps how it was sent. Agents can pass
  `ask` to `board_add` too.
- **On one computer**: `"board": "ask"` under `"tasks"` in its `agent.json` asks about board work like any other task.

Only the portal can send a task to run in the background. A computer with a client older than aihub-1.33.0 still asks; the portal's task
list then says to update it (Update all computers, or `aihub.py update` there). Since aihub-1.33.0 a question on a computer's screen also
comes down by itself once its task is taken, withdrawn or expires, and after 15 minutes with nobody answering; two AI Hub clients on one
computer never ask about the same task at once. Notifications an older client left on screen stay until you clear them in the desktop's
notification list.

### Sub agents in your order, any agent when none can, one review per item (hub 1.79.0)

- **Sub agents** (the Board's tab, formerly Agents) lists the agents that take board work in the order you prefer them: **Move up** and
  **Move down** set it (supervisors and sub agents each have their own order). Of those that can take a task now, the first in your order
  gets it (or the one with the most usage left, if you pick by usage). Agents can call `board_agent_order` with the ids in order.
- **When none of them can take a task** (the list is empty, or every agent on it is offline, out of usage or lacks the agent), any agent
  installed on your computers may take it: one board task at a time on each computer, only where its AI Hub client is aihub-1.33.0 or newer
  (so it runs in the background) and runs that agent unattended, the one with the most usage left first. An agent on the list that is only
  busy is waited for, so its limit holds. Turn this off with **When no sub agent on the list can take a task, any agent on your computers
  may** in the board's settings. The card names the agent and computer, such as "codex on eg-server (any available agent)".
  A computer that runs the OpenCode stack may hold up to **OpenCode containers one computer may run at once** (3 by default, 1 to 10) of a
  Docker project's tasks at once, each in its own containers (hub 1.105.0).
- **One review per item**: Who reviews finished work is **The leader** by default. A board that had the old default (a worker) moves to it
  once on updating; a supervisor or nobody stays as chosen. A task that depends on one waiting for that review goes ahead.

### Merged by itself after its review (hub 1.105.0)

An OpenCode worker in a Docker project stages its change instead of saving it. With **Merge each task's work into the project by itself**
on (the default), the board lands that change once the worker has answered and its review has run, as if approved in Approvals (the
decision is recorded as made by the board), and the task moves on. A change that no longer applies cleanly waits for you in Approvals or on
the clash screen, and the task says why. Deploying after an item still asks for your yes. Turn the setting off to approve each change by
hand.

### Task groups, Pause and a To do that folds (hub 1.108.0)

- **Task groups**: tasks of one item that share a **group** name go to one agent as one prompt. It does them in order, in one copy of the
  project, and saves once at the end, so they never read and write a shared copy or clash with each other. The leader names a group when it
  breaks an item down (for tasks that change the same files or are steps of one change); you can set or clear one in a task's pop-up
  (**Task group**, **Save group**) while it is still in To do and nothing of its group has gone out. The group goes out when every task
  it waits on outside the group is finished; a big task in it sends the whole group to a strong agent. The first task (the lead) carries
  the run; the others wait beside it and finish with it ("Done together with ..."), or wait for the item's review with it. A lone task
  left in a group runs as usual. Tasks without a group still run side by side, up to the container limit. A task that waits for a yes joins no
  group before you said it (since hub 1.258.2), and a group with one in it neither goes out nor lands by itself.
- **Pause and Resume**: **Pause** in a task's pop-up keeps a To do task from going out until you press **Resume**. Pausing an item holds
  all of its tasks (and its breakdown and review). Work already out finishes first; only the next hand-out waits. A group waits while any
  of its tasks is paused.
- **To do folds**: when To do has more than six cards, or tasks of more than one item, or any group, it is folded by item. Each fold says
  how many tasks it holds and how many wait on others or are paused; a group's tasks sit in one box; **Show N more** opens a long fold.
  The folds you close stay closed while the page is open.
- Agents with the hub's tools see `paused` and `group` on each task (board_list, board_task_get). Setting them is the portal's (and the
  admin API's `board_task_set`: `paused` true or false, `group` a name of up to 60 characters or empty).

### Work that waits for a person (hub 1.259.0)

A task or item that is still in To do can wait until a person has done something: **Let it wait for a person** in its pop-up, or pick it when you press
**Give someone a task** above the columns. The card says who it waits for. It goes on when that task is ticked, and its agent gets what the person wrote, as a
quote; so do the leader that plans an item and whoever reviews the work. **Resume** lets it go without them, but **Resume** on many cards at once leaves such work out and says so.
You can pause it too: that pause stays when the person is done, and Resume ends it before it lets the work go. Agents see `waits_person` and `paused_too` on the task, and
never who or what. The whole guide: [tasks-for-people.md](tasks-for-people.md).

### Code and UI review, your skills, and internet for Docker workers (hub 1.110.0, client aihub-1.55.0)

- **The review reads the code**: the reviewer (the leader, or whoever reviews) is told to look at what the work changed, not only at the
  agent's answer, with the hub's changes_since, diff_revisions or read_file when it has them, and to name the file and line in each FIX.
- **UI work gets a UI check**: when a task, its item or its answer looks like UI work (HTML, CSS, JSX and the like, or words such as page,
  layout, dashboard, button), the reviewer also checks that the UI looks finished and fits the project, works at phone and desktop widths,
  has loading, empty and error states, and can be used by keyboard with visible focus, labels and readable contrast. Your skill store's UI
  skills are the bar (web-design-guidelines, frontend-ui-engineering and accessibility-engineering, those you have), and the core rules of
  the first one are pasted into the review prompt, so an API leader with no hub tools has them too. In Settings, Tasks and board: **The reviewer reads
  the code itself, and checks the UI ...** (`ui_review`, on by default).
- **Skills in work prompts**: each work prompt names up to five skills from your store that may fit the task (the UI skills first for UI
  work) and says where to read them. Board setting `skill_hints`, on by default.
- **Skills inside Docker workers**: client aihub-1.55.0 keeps a read-only copy of the whole skill store next to its config
  (worker-skills/, refreshed at most every 10 minutes before a task) and mounts it at /task/skills in the OpenCode container, where
  OpenCode finds the skills by itself. `"worker_skills": false` under `tasks` in agent.json turns it off.
- **Internet for Docker workers**: off by default. In a project's Settings, **Internet for Docker workers**, its owner can let OpenCode
  workers reach a list of sites over HTTPS: npm and PyPI are ticked by default, GitHub, Go, Maven and Rust crates can be ticked, any can
  be unticked, and other sites added by host name (up to 40). The task's gateway enforces the list (deploy/opencode/README.md); the
  worker's result names any site it was refused. Changing it needs a fresh sign-in (`project_egress_set`).

### Changing settings while work is out (hub 1.112.0)

You can change a project's settings while its board work runs, for example to turn on internet for a test, change its Docker
environment, or turn off a board setting that gets in the way.

- **What gets the new settings**: every hand-out made after the change. That is new work, tasks still in To do, work that is retried or
  goes back to To do after a failure or timeout, paused work when you press **Resume**, and anything you restart.
- **Work offered to an agent but not taken yet** goes back in line by itself and is offered again with the new settings. That costs no try.
- **Work that is running** keeps the settings it started with (its container and prompt are already set up). Its card says **Settings
  changed since it started (...)**, and its pop-up has **Restart with current settings**. Restart withdraws the run, throws away what it
  did so far and sends the task out again; a task that was in its review is reviewed again. Restart is refused once the run has staged a
  change to save (wait for it to land, or cancel it).
- What counts: a project's **Docker environment**, its **Internet for Docker workers** list, the hub's Docker defaults (for every
  project), and the board settings that shape prompts (**Use tools**, **UI review**, **skill hints**).
- The admin API's `board_task_set` takes `restart: true` (on its own); board_list and board_task_get show `settings_newer` on work that is
  out.
- **Underway, Review and Needs you fold** the same way To do does: by item, with a group's tasks in one box. Each fold's line says what
  matters in that column: in Underway how many run on older settings or have run long, in Review how many wait to be reviewed together,
  and in Needs you how many have an answer to look at.

### Failover to another agent (hub 1.117.0)

When an agent fails or runs out of usage, the board hands the work to another one, and when those are all out or have failed it goes back
to the other options rather than stopping. **Fail over** in Settings, Tasks and board is on by default.

- **One agent fails or runs out**: the next agent of the same tier takes it, as before. Running out of usage is not a try.
- **Every agent of the tier is out of usage, offline or has tried it**: the other tier takes it. A supervisor takes a worker's task, and a
  worker takes a supervisor's (a busy agent of the tier is waited for instead). The task's history says why.
- **Both leaders are out or offline**: the supervisor on the board breaks the item down (or does its review), else a worker.
- **A task that used up its tries** (Worker attempts, three for a review) goes to an agent on the board that has not tried it yet before it
  needs you, up to ten tries in all. When every agent has tried it, it needs you.
- **Every agent is out of usage**: the task waits in To do, not Needs you. Its card says when the first agent's usage resets, and it goes out
  by itself then. An agent whose usage reset is picked again, even one that ran out on this task before.
- **Who has it now**: when another agent takes over, the card in Underway and Review says who took over from whom and why (it ran out of
  usage, it could not do it and what it said, or nobody took it in time), and so does the pop-up and the history. When no other agent could
  take it and the same one tries again, it says that instead.
- Turn **Fail over** off to keep each job to its own tier and leaders: then a task that used up its tries needs you, as before.
- board_settings and board_settings_set take `failover`; board_list and board_task_get show `took_over` (`gone`, `took`, `why`, `at`,
  `again`).

### Lessons from reviews (hub 1.119.0)

Fixes that reviews send back (and fixes you send back yourself) are offered in Board, **Lessons** as lessons to keep: in this project's
memories, as a hub-wide memory or as a line in a skill. Alike fixes join one offer and count up. You keep, edit or drop each one (also from
Approvals, kind Lesson); nothing is kept by itself unless an owner turns on Keep by themselves. Kept memory lessons are named in the board's
work and review prompts for their project. See [Lessons from reviews](lessons.md).

### Screenshots in the UI review (hub 1.121.0, client aihub-1.59.0)

When a task changes a user interface, its worker is asked for a picture of each page it changes before and after (a headless browser that is
already there; never one installed for the task), left in `shots/` of its task folder. The client sends them to the hub with the answer and
they show side by side in the task's pop-up under Screenshots. The review gets them: attached for an API leader, in `shots/` of its task
folder for a computer reviewer, and through the `board_shot_get` tool for any agent. With none, the reviewer judges the UI from the code and
says it could not see the page. Turn it off in Settings, Tasks and board (UI screenshots). The OpenCode image has Chromium and `aihub-shot` once it is
rebuilt. See [the release notes](releases/older.md).

### Fuller worker image (hub 1.130.0, client aihub-1.63.0)

The OpenCode worker image has Python 3 with pip, venv and uv, Node.js with npm and corepack, gcc and make with the common headers, git,
ripgrep, curl, jq and sqlite3, so a Docker worker can run a project's own checks (`uv run pytest`, `npm run build`) once the project's
internet allow list lets the packages in. Downloads are cached for one attempt only. AI Hub tools stay out of the worker's container
(Erek, 2026-12-15: "i think we keep tools out as it prevents conflicting changes"): a worker hands back a patch and its receiver saves
it. Worker health shows the tools of each receiver's image and says when it needs `provision.py --build`. See [the
stack](../deploy/opencode/README.md) and [the release notes](releases/older.md).

### Who has the work, and finished work moved on at once (hub 1.141.0)

Every open card says where its work is, from the hub's own record of the hand-off: Blocked (naming the tasks it waits for), Sent but not
taken yet, Taken, Running, Finishing, Waits for its item's review (naming the item's tasks still open), Waits for a reviewer, Being
reviewed, or Will try again (with the last failure and, after a usage limit, the next reset). It adds when that started, who took it, the
last check-in (a lease heartbeat or the live view, which a client sends every 20 seconds), the last real output, and the model. A hand-off
that was sent is not counted as taken until a computer claims it.

Two Board settings warn you: "Warn when nobody has taken a sent task within" and "Warn when an agent working on a task has not checked in
for" (10 minutes each by default, 0 turns one off). Each warning goes once per hand-off to the task's history and your Board alerts. Work
from a client that sends no heartbeat at all is never called stalled, since nothing could say so.

A board task's answer now wakes the board's own loop as soon as it is stored, so finished work moves to review (and a dependent task
goes out) within a second or two instead of up to 15. The Board page asks the hub every 3 seconds whether anything moved (a small stamp,
`board_stamp`) and redraws only when it did, or when a minute passed; the 20-second refresh is only used where that check gives no answer.
A redraw leaves a card that did not change alone, so focus, selected text and a press that is going on stay (hub 1.231.0). In the task panel the
card you press last is the one that shows, an action on one task never brings it back over another, and what you type in its boxes stays while
it is drawn again. The hub keeps the time of each step
(sent to taken, taken to answered, answered to moved on, and moved on to shown on an open Board page) for 30 days; `board_pickup_timings`
gives the count, median and 95th percentile of each, against a goal of 5 seconds from answer to shown. See [the release
notes](releases/older.md).

### Change a task where you see it (hub 1.239.0)

- **Edit** in a task's pop-up changes its title, detail, size (Small or Big), priority and what it waits for. Only what you changed is saved, and
  each change is a line in the task's history. What you typed and did not save is there again when you press Edit later, until you reload the page.
- If someone else, or the leader, changed the same task after you opened it, the save is refused and nothing changes: the form shows both texts,
  you pick, and Save goes again. (`board_task_set` takes `was`, the fields as you read them, and refuses when one is another one now.)
- A change saved in the moment the board hands the task out is not lost: that run is held back or withdrawn, and the next look sends the new words.
- While its work is out, that run keeps what it was given and the change reaches the next one; a review that goes out later reads the new words.
  **Save and restart** saves, then asks the same question as Restart with current settings.
- An item's priority can go to its tasks still in To do too: tick **Also its N waiting tasks** (`with_tasks`). Work that is out keeps its own.
- **⠿** on a card opens a small menu with the priority and the card's moves; a priority set there has **Undo**.

### Your own order, and moving cards (hub 1.239.0)

To do shows waiting tasks in the order the hub tries them (docs/fair-queue.md), and the first that can go has **Next**. A task ahead of it that
cannot go yet (paused, waiting for another task or for your OK) keeps its place and is passed over. Items and task groups fold as before, in that
order too.

- **Drag ⠿** with a mouse, a finger or a pen, and a line shows where the card lands. Or put the keyboard on ⠿: up and down move the card one place,
  left and right go to the column beside it, Enter opens the menu with First of all, Up one, Down one and Last of all. Escape puts a held card back.
- The card then stands **right behind the one you put it behind** and says **Placed by you**. That place goes before aging, priority and turns. It
  holds for that task only: the others keep the hub's order, and new work comes in as always. Once the task ahead has gone out, yours is behind the
  one before that. Moving, changing or finishing one task never shifts the others among themselves. **Last of all** stays last: new work goes before
  it. The place ends when the work is finished or cancelled, with **Back to the hub's own order** in the menu, or for all of them with
  **Reset** over the column. Every move has **Undo**, and is a line in the task's history. Undo is refused when someone moved the same task again since.
- With more than one owner, a place and the history name the co-owner who gave it. A co-owner reads "the hub account" for what its own sign-in did.
- A task moves inside its item, and an item moves whole by the ⠿ on its heading, with the tasks a filter hides. An item whose tasks all wait for
  your yes says so instead. The tasks of one task group go out with the first one, so they stand together where that one stands, whatever the
  priority of the others. One that was sent back on its own stands on its own.
- Over another column the card says what letting go does, or why it cannot go there. The moves are those the board always had, with their questions:
  Underway to Review (Move to review), Underway to To do (stop it and send it again), Needs you to To do or, with an answer, to Review.
- With no place given, the board hands out exactly what it did before. Admin API: `board_task_place(ids, before | after | first | last)`,
  `board_task_place(ids, reset=true)` (no ids: every one), `board_task_place(undo=...)` with the `undo` of an earlier answer. The portal's
  `board_list` carries `queue` (order, next, runs_ahead, goes_with for the tasks that go out with another one, placed).

### Many at once, and finding work (hub 1.239.0)

- **Select** also has Set priority, Back to To do, Review again and Cancel tasks. The question says how many change, which are left out and why, how many
  running tasks stop or how many new runs or reviews start. Those that fail stay ticked. Back to To do leaves a task alone that has left Needs you
  while the question was open. **Select all** beside a column's name takes the whole column
  (what the filter shows of it), and Shift takes every card between two ticks. Approving, deploying, Remove and Mark done stay one at a time.
- **Find on the board**, over the columns, narrows the tasks that are loaded: words in the title, the first 600 characters of the detail (the bar says so when one is longer;
  the hub's search looks at all of it), note, group, item and project, **Needs me**,
  **Stuck** (nobody took it, its agent went quiet or stopped, or its last try failed), and under **More filters** the project, agent, computer and
  priority. Each column says "4 of 31", and **Clear** shows everything. A card the filter hides is no longer ticked. Finished work is on the
  Completed tab, which has its own search by title; **Search finished tasks** beside your words takes them there.
- The filter is part of the page's address, so a reload keeps it and **Copy link** shares it (it opens the hub to nobody). **Save view** names it: up
  to 12 views, kept with your account when its choices are synced, else in this browser. Jump to lists them.
- The hub's search (Projects, Everything) and Jump to find board tasks and items by title and detail, finished ones too, within what the board
  shows the one who asks.

### The board as a table (hub 1.244.0)

**Table**, beside Board and List, shows every open task and item as a row. It is the same board: the same filter, Select and its bulk actions, the
same pop-up and links (a title is a link, so it opens in a new tab too), and Previous and Next follow the rows.

- **Columns** picks them and their order: title, state, project, item, priority, agent, computer, waits for, changed, runs, cost and tokens. Drag a
  heading's right edge to resize it; with the keys, the left and right arrows on that edge do it (Shift for bigger steps) and Enter gives the usual width back.
- **Press a heading** to sort by it, again for the other way round, a third time for the board's own order: what needs you first, then what is in
  review and underway, then To do as it goes out. Empty cells stay last.
- **Group** by item, project, agent or state. By item, the item is the heading, with its state. A group folds.
- **Runs, cost and tokens** are what the hub knows: how often the task was sent out, and what those runs reported (an item adds up its tasks). A cost
  nobody reported shows a dash, and a **+** means that some runs reported none; point at the cell to read which. Agents' clients do not yet tie every report to its task ([Cost
  ledger](cost-ledger.md)), so many tasks have none.
- **Export CSV** saves the rows and columns on show, folded groups too, for a spreadsheet. A text that a spreadsheet would run as a formula gets a ' in front.
- Your columns, widths, sorting and groups stay as you left them, with your account when its choices are synced, else in this browser. **Save view**
  keeps them with the filter under a name; press the name again to go back to what you had.
- The first 400 rows show at once, the rest with one press. On a phone a row is two lines, the title and the next three columns, with Sort beside the groups.
- Code: static/js/board-table.js, hubstore/board_table.py. Tests: hub_tests/board_table_cases.py, portal_tests/board_table_test.js.

### Completed work (hub 1.89.0)

The columns are **To do**, **Underway**, **Review** and **Needs you**; each scrolls on its own when it gets long. Finished work leaves them:

- **Completed** (a row under the columns): done and cancelled items, and tasks that are not part of an item, newest first. **Show more**
  adds a dozen at a time (up to 100 here); **Open the Completed tab** has the rest.
- **Completed tab** (Board, next to Tasks): **By project** (each project with how much is done and cancelled and when it last finished;
  open one to page through its work; work that names no project is under *No project*), **Everything**, **Individual tasks** (every finished
  task on its own, those of items too, with the item it was part of) and **Repeating jobs** (finished runs; a job's **All its runs** opens
  just that job). Search finds words in titles. Open any card for its whole story, as on the board.
- **Board work** on each project's **Overview**: the project's open board work (repeating runs marked) and its latest finished tasks, with
  a link to all of them on the Completed tab. Tasks always kept their project; this shows them there.
- A key sees only the projects it may read, here as on the board.

## 7. What agents last did

**What agents last did** lists the result each agent sent when it last finished (computers with client aihub-1.27.0 or newer send it with
their stopped report; any agent can pass `result` to the MCP tool `agent_status`). Secret-looking values are removed before it is stored.
Agents now also lists the work the hub has out on a computer, though it runs in a folder that reports nothing (hub 1.323.0): board work by its title,
`Reviews: ...`, `Breaks down: ...`, and quick tasks and conversations by their kind only. A row goes when the run ends.

**Send to that agent** hands your message back to the same computer and agent as a quick task, with that result. Agents now shows the
same result under each agent.

### What the agent assumed (hub 1.264.0)

Agents fill in what a task leaves open. The hub now asks each worker to end its answer with up to five lines about what it took for granted, and shows them on the finished task and on its page
in the Work Log, under **What the agent assumed**:

- **Right** is a mark for you. **Take back** undoes it.
- **Wrong** asks what it should be, and sends the task back to its agent with that sentence, as **Reply to the agent** does.
- **Keep as a rule** opens the box for a [rule for agents](project-decisions.md) with the words in it. Edit them first: a rule holds for the tasks that come after.

Nothing waits for your answer, and an answer without such lines changes nothing. The reviewer gets the open ones too, as the agent's words to check. A new answer to the same task replaces the
ones you did not answer. One that you called wrong is shown again when the agent makes it again, and the reviewer gets it with what it should be. Not asked for in repeating jobs and in work that a cloud agent does. An agent may leave one out: the hub shows what it said, not what is true.

Operation (portal): `board_assumed_answer(id, answer, words)`, answer `right`, `wrong` (with words), `rule` or empty.

### A task's pop-up (hub 1.323.0)

What a person comes for is at the top: the summary, what waits for a yes, and, while the work is out, Watch and steer. The summary keeps up with the board while the pop-up is
open; when the work moves on the whole task is read again, but not while you type in it. Its settings (task group, not before, when there is room, waiting for a person, stop at a
price, thinking, skip review, folders) are in one fold, **Settings of this task**, which is open when one of them is set. A **Result** is drawn as Markdown. For work done in a
container it begins with the worker's last words; the reviewer's words and the worker's report are in folds below it.

## 8. Watch and steer a running task

Hub 1.122.0 with client aihub-1.60.0. Open a task while its work is out on a computer (Underway or Review): **Watch and steer** shows what
the agent prints, a few seconds behind, with the project's secrets taken out on the computer and known key formats removed again on the hub.
It stands right under the summary at the top (hub 1.323.0). Some agents print only when they finish: until then the box says that nothing is printed yet.
While someone watches, the computer sends every 2 seconds; otherwise every 20. The hub keeps the last 200,000 characters of each run, for 2
days.

Claude Code shows what it does as it does it (client aihub-1.102.0): what it says, and one line for each tool it uses, such as "Reads words.py", "Changes words.py" or
"Runs: python3 -m unittest". What a file or a command said is not shown. This needs a Claude Code that can print its events (`--output-format stream-json`; the
computer asks its `--help` once for each version) and its built-in command: with a command of your own in switch.json, or an older version, only its answer shows,
at the end. The task's answer is the same either way.

- **Send the note**: the agent stops and carries on with your note. Claude Code, OpenCode and Antigravity carry on in the same conversation
  (their `--continue` in the task's own folder); Codex and other agents start again with the note and the end of what they printed.
- **Pause the agent** and **Let it go on**: its processes stop where they are (a Docker worker's containers are paused). Paused time does not
  count against the run's time limit, and a pause ends by itself after 2 hours.
- **Take over**: the agent stops, its folder stays on that computer, the task moves to Needs you, and its note says where the folder is. On
  that computer, `aihub.py task takeover --id ID` opens the agent there on its last conversation; `aihub.py task save --id ID` saves what
  it changed.
- **Steers** lists each one with who sent it and what the computer did with it. At most 5 can wait at once.

Anyone who may read the task can watch; only the hub owner (and co-owners) can steer. A computer on an older client shows why there is no
live view (it needs aihub-1.60.0: `aihub.py update`), and its runs go on as before. A Docker OpenCode worker can be watched, paused and
taken over, but not sent a note yet. On Windows a pause stops the agent's own process; programs it started go on.

To have a run stop by itself once it has used about so many dollars, see [Stop at a price](stop-at-a-price.md) (hub 1.257.0). One that repeats the same step without getting anywhere is paused by itself and you are asked: see
[Stop a run that goes in circles](going-in-circles.md) (hub 1.267.0).
How hard an agent thinks, by kind of work, for one agent on the list or for one task: [How hard agents think](how-hard-agents-think.md) (hub 1.268.0).
To undo what one finished task changed and keep what came later: [Take one task's work back out](take-work-back-out.md) (hub 1.271.0).

Where [New packages](new-packages.md) is switched on (hub 1.272.0), the board does not merge a change by itself while a package it adds is being looked at or waits for your yes. The
task's page names each package and what was found.
How many things of a project may wait for you before agents start nothing new there: [Waiting for you: at most N](waiting-for-you.md) (hub 1.273.0).
Work that goes out only when a plan would otherwise lose what it has left: [When there is room](when-there-is-room.md) (hub 1.274.0).

## 9. Move to review and skip review

Hub 1.134.0 with client aihub-1.65.0.

**Move to review.** An Underway task's card and its pop-up have **Move to review**. It sends the task to review now, with the work done so far:

- Work running on a computer with client aihub-1.65.0 or newer: the hub asks that computer to wrap up. The client stops the agent and hands
  back what it has: its answer, a patch it already wrote, or, for a Docker OpenCode worker that had not written one, a patch of its checkout as
  the agent left it (text files only, at most 500 files and 2 MB). That goes through the usual steps (the project's checks, a staged change
  landing), then the task goes to review on its own, marked as moved early, without waiting for the item's other tasks. The reviewer is told
  the agent was stopped early and the work may be unfinished. It is reviewed even when the board's review is off or the task skips review.
- Work running on an older client: when an earlier round left an answer (a task sent back with a fix), that answer goes to review and the
  run is withdrawn. Otherwise the button says the computer needs `aihub.py update`.
- Work not taken by a computer yet, a leader's work through its API, a run that already finished, or a task being taken over: refused, with
  what to do instead (Pause or Cancel, or wait for its answer).

If the wrap fails on the computer, the agent goes on and the task is handled as usual when it finishes; its history says so. If the run
finished just before the wrap reached it, its own answer is reviewed, still marked as moved early.

**Skip review (put working code first).** A task that skips review goes straight to Done once its own checks pass, with no leader or worker
review. A Docker project's checks preset and the client's own gates still run, and a staged change still lands first. Set it:

- per task or item in the pop-up, under Skip review (follow its item and project, skip review, or always review it);
- when adding, with the Add box's **Skip review** checkbox;
- per project in Settings, Tasks and board, under Projects that skip review (Review it again takes a project off).

It is off unless set. A task's own choice wins over its item's, and an item's over its project's. A project whose checks preset starts with
`review-` (required review) is never skipped: required review wins, and the pop-up and the settings say so. Only the portal sets skip review;
a computer or app adding a task can't. The Done note says why it skipped review.

## On a hub for more than one person

- **Who may add tasks**: only you, a project's maintainers, or its members (not viewers). Agents and people name the project they add to.
- **Other people's tasks wait for a maintainer's yes**, on by default.
- Board work goes only to the owner's own computers and apps, as every task the portal sends does. People see only their projects' tasks.
- **Watch and steer** (1.122.0): people who can read a task watch it; only owners steer it.

## For agents

MCP tools: `board_add` (takes `repeating`, hub 1.89.0), `board_list`, `board_completed` (hub 1.89.0), `board_task_get`,
`usage_left_report`, `usage_limit_hit`; `handoff_prompt` takes `model`;
`agent_status` takes `result`.
The same operations work over the RPC API for computer keys. A computer key reports its agents and models with `agent_models_report`
(`{"claude": {"name": "Claude Code", "models": ["opus", ...], "unattended": true}}`; the AI Hub client does it by itself).

Since hub 1.89.0 `board_list` leaves runs of repeating jobs out of `columns` and `items` and lists them under `repeating` (`open`: the open
runs; `jobs`: each job's `open`, `needs_you`, `done`, `cancelled` and `last`), and gives `completed_total`. Every task carries `job` and
`job_label` (empty for ordinary work). `board_completed(view, project_id, job, query, offset, limit)` pages through finished work: `view`
`all` (items and tasks not part of one), `tasks`, `runs` or `projects` (a summary per project, `project_id` `(none)` for work with no
project); `limit` 1 to 100; `more` says whether another page waits.
