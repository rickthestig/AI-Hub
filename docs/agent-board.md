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

Open it in the portal: **Board** (its own section, with tabs Tasks, Agents, Leader and settings, Agent results).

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
- **Use tools** (Board settings, on by default) gives board work the tools its leader names. Off, nothing is added to the project's list and
  board work gets no tools beyond its folder and the hub's own MCP server (client aihub-1.38.0 or newer leaves the project's rules out). Each
  item or task can choose for itself: a **Use tools** box in **Add to the board**, and **Use tools** or **Don't use tools** on its pop-up
  (`board_task_set use_tools`). An agent's `board_add` takes `use_tools` too. The old setting `ask_tools` is still accepted and does nothing.
- **Edit tools** on a pop-up changes an unfinished item's list; new ones join the project's list unless Use tools is off for it.
  `project_tools_remove` takes one off the project again.
- `project_tools_get` (MCP tool and client call) reads a project's list and what each kind of agent does with it. An agent adding a ready
  task with `board_add` (kind task) may pass `tools`.

What each agent does with the list: the AI Hub client (aihub-1.36.0) writes the project's commands and MCP servers into the task's folder as
Claude Code allow rules (`.claude/settings.local.json`: `Bash(<name>:*)`, `mcp__<name>`), nothing wider and never a bypass; an MCP server
still has to be set up on that computer. Codex (`--sandbox workspace-write`) and OpenCode (`run --auto`) have no per-folder allow list, so
their runs are not narrowed per project. Network hosts and credential names are listed for the agent in the task itself; no agent here
narrows them per project.

### Folders outside a task's own (hub 1.98.0, client aihub-1.38.0)

Board work runs in its own task folder (`~/.config/ai-hub/tasks/<id>/` on the computer). When it must read or change files elsewhere, for
example publishing a site into its web root, it asks, and you decide each folder:

- A worker ends its answer with one line per folder: `NEED FOLDER: /absolute/path | read or write | why`. The task goes back to **To do**
  and waits as **Waits for your OK on a folder outside its own**; nothing goes out until you answer. The leader can name folders on a task of
  its breakdown too (`"folders": [...]`), and that task waits the same way.
- Answer in **Approvals** (kind Folder) or on the task's pop-up: **Allow** or **Decline**. Allowed, the task goes out again and carries on
  where it stopped, with the folder in its prompt. Declined, it goes on without it and is told not to ask again; a folder inside one you
  declined is not asked for again either.
- **Allow a folder** on a task's pop-up gives one before anyone asks; on an item it holds for all its tasks. **Remove** takes one off.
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

- the AI Hub client (aihub-1.27.0 or newer), which reports Claude Code's own five-hour and weekly meters as it runs;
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

**Leader and settings** picks the **leader**, the model that breaks every new item into tasks, and a **fallback leader** for when the leader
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
- **A small item stays one task**: when the leader answers with a single task, the item itself becomes that task, worded as the leader
  wrote it, so a one-line fix is not split for nothing.
- **Items** (above the columns) lists items being broken into tasks and those whose tasks are on the board ("3 of 5 tasks done"). Open
  one to see what you asked for, the leader's answer and its tasks. An item is done when all of its tasks are.
- **Add as one task**: an item still waiting to be broken down (for example with no leader and no agent set up) can go on the board as
  one task, as you wrote it.
- Agents add work too, with the MCP tool `board_add` (a restricted key only to its own projects): by default it is an item the leader
  breaks into tasks; `kind` `task` adds one ready task as written, for an agent that has already done the breaking down.
- The hub adds work itself for the README refresh (hub 1.84.0, docs/readme-refresh.md): when a save raises a project's version, a small
  task created by *README refresh* asks a worker to bring the README up to date, and a big one asks the supervisor for a rebuild when needed.
  Since hub 1.89.0 these wait in **Repeating jobs**, not in the columns (below).
- **Repeating jobs** (hub 1.89.0): work that comes back again and again, such as README refreshes and dependency scans, is grouped in one
  folded **Repeating jobs** section above the columns instead of crowding them. It shows each job (open runs, how many need you, done and
  cancelled, the last one finished) and its open runs as cards; a run that needs you still counts in the board's summary. Each run still
  belongs to its own project and saves there. A task is a run when the hub adds it for one of its own jobs (created by `readme-refresh` or
  `dependency-scan`) or when it is added with `repeating` set to a job name (`board_add(..., repeating="log-rotate")`: lower-case letters,
  digits and hyphens, up to 40). A job the hub does not know is labelled from its name ("Log rotate").

## 6. What happens to a task

1. **To do** until the tasks it waits for are done and an agent of its tier can take it.
2. **Underway** with that agent. A task nobody takes within the check-in time is withdrawn and offered to another agent. One that an agent
   declines, cannot do or runs out of usage on goes to another; after three tries it needs you.
3. **Review**. By default (hub 1.79.0) the leader reviews: a finished task of an item waits in Review until none of the item's tasks is
   still to do or underway, then the leader gets all of them in one review (a task that is not part of an item goes to the leader alone).
   You can pick a worker or the supervisor to review each task on its own instead, or nobody. The reviewer answers PASS or FIX with what to
   change; a review of a whole item names the tasks to fix by number, and the ones it does not name are done.
4. A FIX goes back to the agent that did it, with the notes. After the number of fix rounds you set, a worker's task moves up to the
   supervisor, and a supervisor's to **Needs you**.
5. **Done**. Open any card to read the result, the review and the history, **Reply to the agent**, **Approve**, **Cancel**,
   **Mark done**, **Back to To do** or **Remove**.

A task in **Needs you** that has an answer (its review could not go out, or came back unclear) has **Review again**, which sends it back to
**Review** for another look. An item's card has it too when any of its tasks waits on you with an answer: they all go back, to be reviewed
together (hub 1.82.1). A task the board hands to a computer may run to 120,000 characters (other quick tasks stay at 20,000): the computer
writes it to TASK.md in the task's own folder and its agent reads it from there, so it never goes on a command line, and every AI Hub client
already does this. Longer details and answers are cut to share the room, and every task of an item's review is still in it.

### Replying to the agent (hub 1.81.0)

Every task's card has **Reply to the agent**, whatever its state but cancelled. With an answer to fix, your reply sends it back to the agent
that did it, as a fix. With no answer yet (waiting, or stuck after failing), it goes out again with your words beside what happened. While
its work or review is out, your reply waits on the card and goes back with the answer as soon as it comes. An item not broken into tasks
yet takes your reply to the leader; an item that has tasks lists them, and you open one to reply to its agent.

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
  left in a group runs as usual. Tasks without a group still run side by side, up to the container limit.
- **Pause and Resume**: **Pause** in a task's pop-up keeps a To do task from going out until you press **Resume**. Pausing an item holds
  all of its tasks (and its breakdown and review). Work already out finishes first; only the next hand-out waits. A group waits while any
  of its tasks is paused.
- **To do folds**: when To do has more than six cards, or tasks of more than one item, or any group, it is folded by item. Each fold says
  how many tasks it holds and how many wait on others or are paused; a group's tasks sit in one box; **Show N more** opens a long fold.
  The folds you close stay closed while the page is open.
- Agents with the hub's tools see `paused` and `group` on each task (board_list, board_task_get). Setting them is the portal's (and the
  admin API's `board_task_set`: `paused` true or false, `group` a name of up to 60 characters or empty).

### Code and UI review, your skills, and internet for Docker workers (hub 1.110.0, client aihub-1.55.0)

- **The review reads the code**: the reviewer (the leader, or whoever reviews) is told to look at what the work changed, not only at the
  agent's answer, with the hub's changes_since, diff_revisions or read_file when it has them, and to name the file and line in each FIX.
- **UI work gets a UI check**: when a task, its item or its answer looks like UI work (HTML, CSS, JSX and the like, or words such as page,
  layout, dashboard, button), the reviewer also checks that the UI looks finished and fits the project, works at phone and desktop widths,
  has loading, empty and error states, and can be used by keyboard with visible focus, labels and readable contrast. Your skill store's UI
  skills are the bar (web-design-guidelines, frontend-ui-engineering and accessibility-engineering, those you have), and the core rules of
  the first one are pasted into the review prompt, so an API leader with no hub tools has them too. Board settings: **The reviewer reads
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
**Send to that agent** hands your message back to the same computer and agent as a quick task, with that result. Agents now shows the
same result under each agent.

## On a hub for more than one person

- **Who may add tasks**: only you, a project's maintainers, or its members (not viewers). Agents and people name the project they add to.
- **Other people's tasks wait for a maintainer's yes**, on by default.
- Board work goes only to the owner's own computers and apps, as every task the portal sends does. People see only their projects' tasks.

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
