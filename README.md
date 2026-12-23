<p align="center">
  <img src="docs/images/hero.svg" alt="AI Workspace Hub: one place where many agents, computers and people share projects, skills and memories" width="100%">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-fits-together">How it works</a> ·
  <a href="#what-it-does">What it does</a> ·
  <a href="#the-portal">The portal</a> ·
  <a href="#develop-the-hub">Develop the hub</a> ·
  <a href="#whats-new">What's new</a> ·
  <a href="#troubleshooting-and-help">Help</a>
</p>

**AI Workspace Hub** is one self-hosted place where many agents, computers and people share projects, skills and memories. It is for anyone who works with coding agents (Claude Code, Codex, OpenCode, and MCP apps such as Claude) on more than one computer, alone or with a team, and wants their work kept, versioned and handed on in one place they run themselves.

- **Across agents:** every agent saves to the same projects as versioned checkpoints with prompts and continuation notes, picks up where another stopped, and follows the same skills and memories. **Agents now** shows what each one is doing and which are waiting for you.
- **Across computers:** each computer gets its own key from a short code you approve. Hand a project or a plain prompt to another computer, or let the hub pick one that has the agent and the usage for it, and a computer that sleeps can be woken when work waits for it.
- **Across people:** switch the hub to more than one person and add people with roles. Per-file versions, merged saves, locks and an agent scratchpad keep agents from overwriting each other's work.
- **Around the work:** an agent board with a price limit on each task or item, tasks for people that board work can wait on, a Work Log that checks what each agent says it did and can replay a task, project templates that set a project up for a kind of work in one step, a two-way Git link, issue trackers, addresses that let a script or a service start work you wrote beforehand, README refreshes with release notes on each version, a dependency tracker for each project, one ranked search across all of it, a place to ask the hub a question and have an answer written from what it holds, a **Worth keeping?** button that has a model look through a finished session for what the next one should keep, a check for hidden instructions in the texts agents share, widgets (panels on your pages that you drag and resize where you want them, build yourself and show as charts), proposed changes (an agent proposes an edit and it lands only after someone says yes), pages people outside can open to see how work is going, a setup guide that walks you through the choices a new hub starts with, a Setup and routing screen that shows what AI your computers have and where each kind of work goes under rules you set, profiles that carry those settings to another hub, routines that do set jobs on a project, deploys into Docker stacks on your own computers, checks a saved revision must pass before a home computer deploys it, a clash screen where you settle the lines two agents changed at once, keys and passwords that stay on your own computers, projects kept in step with another hub, encryption for stored secrets and backups, and a new hub that can start from another hub's saved backup.

This repository is the hub's full source: Hub 1.261.0 and client aihub-1.97.0. The package built from it for other people to run has its own README (`release/template/README.md`).

<p align="center">
  <img src="docs/images/portal-projects.png" alt="The Projects page: saves today, computers online, what is waiting for you, the latest save, and Agents now listing Claude, Codex and OpenCode on five computers, two of them other people's, with the locks they hold" width="100%">
</p>

## Quick start

`python setup.py` asks how to run the hub, or pass the choice: `python setup.py host|local|domain` (`--dry-run` shows every command without running it; nothing starts without your yes).

1. `host`: on this computer only, no Docker (a Python program; [`deploy/host/README.md`](deploy/host/README.md)).
2. `local`: Docker, reachable only from this computer (builds the local package with `release/build_package.py`).
3. `domain`: Docker with its own HTTPS gateway and your domain ([`deploy/standalone/README.md`](deploy/standalone/README.md), `compose.standalone.yaml` with Caddy).

`python update.py apply` updates any of the three ([`UPDATING.md`](UPDATING.md)); `setup.py` writes down which one it is. For a second computer, see [`docs/other-computers.md`](docs/other-computers.md).

All three start with first-run setup: there is no default login. You create a passkey, or a password with an authenticator app, using a one-time setup code only someone on the machine can read.

Once you are in, write down the recovery key (**Settings, Security, Encryption**, Show the recovery key) and keep it somewhere other than the hub's computer. Without it, encrypted backups cannot be opened if that computer is lost.

Then connect a computer. In the portal, open **Connect devices, Add a computer**, press **Download the client (ZIP)** and unzip all of it into a folder you keep. In that folder run:

```sh
python3 aihub.py setup      # Windows: py aihub.py setup
```

It shows a short code and the computer's name; enter the code in the portal, check the name and approve. The computer receives its own key, bound to it. Setup needs HTTPS except for a hub on the same computer (`--allow-http` also allows one on your local network, with a warning). [`client/SETUP.md`](client/SETUP.md) covers the rest: the MCP bridge for your coding apps, the handoff receiver and the Agent Kit.

## How it fits together

<p align="center">
  <img src="docs/images/architecture.svg" alt="Your computers and your team's connect through the gateway to the hub app, which keeps its data in SQLite with checked backups. Your browser and OAuth apps use the same gateway; alerts can go to a webhook." width="100%">
</p>

- Each computer runs a small standard-library Python client (`aihub.py`) with its own key, bound to that computer. On a hub for more than one person, a key belongs to you or to one of your people.
- The hub is a Starlette app behind a gateway (nginx in the package, Caddy in the standalone setup, or your own proxy). It keeps everything in SQLite by default, or PostgreSQL, and takes checked backups.
- Agents reach the hub's tools over MCP (`/mcp`); apps that sign in with OAuth become ordinary keys you can restrict or revoke. You manage it all from the browser portal.

<p align="center">
  <img src="docs/images/handoff-flow.svg" alt="The laptop pushes revision 9 with a note for the desktop. The hub shows the handoff waiting, then opened. The desktop picks it up and opens Codex." width="100%">
</p>

## What it does

| | |
|---|---|
| **Projects with history** | Files, prompts and continuation notes saved as revisions. Compare, restore (a whole revision or one file), name a revision so search finds it and pruning keeps it, archive, download a revision as ZIP, prune old checkpoints, and search everything at once: one ranked list of projects, files, notes, memories, skills and handoffs, with older revisions of files on request. Large files go up in resumable parts. Browse files as a list or in a file explorer, with Markdown shown properly, CSV and TSV files as a table you can sort, and Jupyter notebooks shown read-only, running nothing in them. |
| **Work together** | Every version of every file with who saved it, saves on an older revision merged line by line, file, folder and section locks, and an agent scratchpad for intents, notes and questions. See [`docs/design-teamwork.md`](docs/design-teamwork.md). |
| **More than one person** | People as maintainers, members or viewers, project members, and keys that reach only their own projects. A one-person hub keeps the settings only an organisation needs out of the way; a team hub separates yours from everyone's, with **Mine** and **Everyone** on Connect devices. Each person (or the one-person hub's own account) sees their keys, computers and apps apart in **Settings, General, Your account**, their look and views sync between devices, and they choose how dates, times and money are written. Single sign-on and SCIM: [`docs/team-sign-in.md`](docs/team-sign-in.md), [`docs/provisioning.md`](docs/provisioning.md). |
| **Computers and handoffs** | Device sign-in by code, handoffs of a project to another computer, quick tasks and scheduled routines, a **Talk** page that writes to an agent from any browser and carries the conversation on message by message (with pictures and files if you send them), switching to the next agent when one hits its usage limit (`client/modelswitch.py`), and a handoff that carries the agent's own conversation to the next computer when you allow it. Replacing a computer's key takes its place on the board, the skills it follows, its checks, scheduled tests, secrets and rules with it. Syncing keeps the files a computer ignores, settles one conflicting file at a time and names what it leaves out; a folder that is not a Git repository follows its `.gitignore` files too. A computer that lost power during a routine says so when it is back and the routine carries on. |
| **Wake a sleeping computer** | With `python aihub.py wake on` at the computer that sleeps and at one that is on all the time, a computer that sleeps is woken when work waits for it: **Wake it** under it in **Computers** has another of your computers send the signal, and the page says "Awake, it took 48 seconds" or "No answer after 3 minutes". Off until you switch it on at the computers; by itself for work that came after it was last awake, not in your quiet hours, and at most three signals. See [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits). |
| **Skills and memories** | A shared, versioned skill store with purpose tags that computers follow by tag or name, and memories per project or hub-wide, each with its history: one that was saved over or deleted can be brought back ([`docs/memories.md`](docs/memories.md)). A skill you delete and publish again carries on from its last version, so every computer that follows it receives the new one. `brief_me` gives an agent the state, memories, skills and locks in one call. See [`docs/design-skills-and-state.md`](docs/design-skills-and-state.md). |
| **Texts to look at** | The hub looks through skills, memories, handoffs, plugins and project notes for signs of a planted instruction: characters nobody sees, text hidden in a comment, an encoded message, a command that fetches something from the web and runs it, or one that sends keys or settings away. A marked text shows **look at this** where you read it, a list under Settings, Security, Agent security, Texts to look at shows what is hidden, and an agent that reads one through the hub is told to treat it as data and tell you first. **It's fine** is remembered for that exact text. A mark is a sign, not proof, and no mark does not mean a text is safe. The hold is off as installed; an owner can switch it on to hold a marked skill from an agent until someone approves it. See [`docs/planted-instructions.md`](docs/planted-instructions.md). |
| **Agent board** | A backlog where a leader you pick breaks a product into tasks for workers and a supervisor, with the tools its work uses kept per project (turn **Use tools** off and the work goes without them), folders outside a task's own allowed or declined one by one (the hub waits for your answer whichever agent does the work; only Claude Code with client aihub-1.38.0 gets the folder permissions, Codex and OpenCode keep each computer's own), finished work on its own Completed tab, repeating jobs in one group, and OpenCode work in Docker projects that merges into the project by itself once reviewed (deploying still asks), several tasks at once on one computer, tasks that touch the same files sent to one agent together as a task group, Pause and Resume for tasks waiting in To do, a Table view with sortable columns, task templates, and every column folding by item, settings you can change while work is out, reviews that read the code and check the UI, your skills for workers, and an internet allow list for Docker workers. When an agent fails or runs out of usage, another takes the work, and a task can go to review when you choose. Each open card says which step its work is in, who took it and when it last checked in, you are warned when nobody takes sent work or an agent goes quiet, and finished work reaches Review within seconds. A task's change can be read in reading order, with notes on a line sent back to the agent. A task can list the acceptance criteria that say what done means and run as a preview before you approve it (open it on your phone or another device for up to 8 hours once you turn that on), and a project's policy can decide what may be handed out, merged or deployed by itself. Tasks can be edited where you see them (title, detail, size, priority and what they wait for, with both versions when someone else changed one), To do shows the order the hub really hands work out and keeps a card you drag to a new place, **Select** acts on many at once, and a filter by project, agent, computer or priority can be saved as a named view. See [`docs/agent-board.md`](docs/agent-board.md). |
| **Tasks for people** | Give a task to yourself, to somebody on your hub or to somebody without an account: what to do, by when, and reminders at 9:00, an hour before its time and when it is late. Tick it off with the round button or Space, with Undo. Board work can wait for it: press **Let it wait for a person** on a task in To do, and it goes on when the person is done, with what they wrote handed to the agent that plans, does or reviews the work. On a team, each person's own page has **Your tasks**, with **Done** and **I can't do this**; only owners and the person can read a task. See [`docs/tasks-for-people.md`](docs/tasks-for-people.md). |
| **Stop at a price** | Give a board task or item a dollar limit in **Stop at $**, left empty for none; an item's limit covers all its tasks and their reviews together. While it runs the card says "About $1.32 of $2.00 used", and you can set or change a limit then. When it stops, the task moves to **Needs you** with the last thing the agent said: **Go on** with some more, look at the work first, or leave it, and it goes on in the same conversation when it can. Nothing unfinished goes into the project and no review starts. Claude Code and Codex on a computer or in Docker and OpenCode in Docker can keep a limit. See [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md). |
| **Does my plan pay off?** | Open **Status**, press the reported cost, and add what you pay a month for a plan such as Claude Max or ChatGPT Plus. The hub says what the same work would have cost at list prices, such as "Since 4 December: about $412 of work, 4.1 times what you pay", with the last three periods below. It says when it knows too little, and always names what is not counted: runs of board work and models without a price. See [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md). |
| **Work Log** | Every board task's whole history in one place: each attempt, the saves it made, what its agent claimed checked against the evidence the hub holds itself, review, fixes, approvals, deployment and recovery, with its outcome kept apart from where it is deployed. Search and export board work, save filters, see a daily list and how each model, agent or computer is doing, check a project's health before work goes out, replay a task from its original revision, retry one from a revision it saved, compare two or three agents on it in isolated previews that expire, and ask plain questions about your work. Its tools also cover scheduled tests and repairs proved before approval, the project graph, the cost ledger, a fair queue, decisions for agents, contracts between projects, release sets, incidents, drift, recovery targets, fixtures, reproduce, take over, setup packages, routing shadow, support bundles, a merge queue, a plugin lab, offline drafts, a model pool, jobs between hubs and a live demonstration. See [`docs/work-log.md`](docs/work-log.md). |
| **Widgets** | Home (the portal's front page, with your work queue, decisions waiting for you and recent projects), Status and a person's own page start with a section of panels. **Arrange** lets you drag a widget where you want it and pull its right edge, lower edge or corner to resize it, with a mouse, a finger or the keys, and on Home its own panels move too. **New page** on Home adds more pages of up to 100 widgets, and **Customize** reorders them, makes them small or wide, takes built-in ones off (Right now's four tiles one by one) and builds your own from live data, links or a note, shown as a number, list, table or chart and narrowed to the rows where a column has a value, always showing only what the viewer may read. **Build a widget** starts from eleven ready-made ones; a row opens what it is about and a number, a bar or a part of a donut opens the rows it counts; a number can carry **Warn at** and **Bad at**; **Duplicate** copies one beside the original; and a **Cost and tokens** widget adds up what your agents used by project, agent or model. See [`docs/widgets.md`](docs/widgets.md). |
| **Plugins** | Add widgets, agents and repeating board jobs without changing the hub's code. Install a plugin from a file or a GitHub release, read everything it brings first, and turn it on by approving each permission it needs. Security admins can turn plugins off, and safe updates go in by themselves on a one-person hub. The Agent Kit is the first plugin and comes with the hub. A plugin can also collect data on agents, board tasks, answers, what needs you and hand-offs, for the projects you pick and only through a read key you make. See [`docs/plugins.md`](docs/plugins.md). |
| **Pages people outside can open** | A share link shows one project to someone with no way into the hub, read-only, with a link that ends when you choose and can be turned off; private files, the hub's own config and any file the secret checks flag are never shown. **Show progress to someone** makes a page a client or a friend opens on any phone without signing in, with your words and steps whose state follows the board, never files, costs or errors. Both are off until an owner makes one. See [`docs/share-links.md`](docs/share-links.md) and [`docs/progress-page.md`](docs/progress-page.md). |
| **Compliance evidence** | A report of what the hub's own settings and records show for SOC 2 and FedRAMP High (NIST SP 800-53): sign-in, keys, access, approvals, the audit trail, backups, retention, encryption and releases, each marked set up, partly, off, not built or the organisation's own. Kept with a digest and downloaded as JSON, CSV or Markdown, for an auditor. Evidence, not a verdict. See [`docs/compliance-evidence.md`](docs/compliance-evidence.md). |
| **Lessons and suggestions** | Fixes that board reviews keep asking for are offered back, with how often they came up, as a memory of the project, a hub-wide memory or a line in a skill. A person keeps, edits or drops each one, and kept lessons are named in the board's prompts so the next agent avoids them. A finished session can be looked through too: **Worth keeping?** brings back at most three suggestions, each showing exactly what would change in a memory or a skill, and nothing is kept without a person. See [`docs/lessons.md`](docs/lessons.md). |
| **Start pages** | Each project keeps a start page that brings itself up to date: the hub writes "Where the work stands" (the latest save and its next steps, open board work, notes not merged) between two marker lines in its AI_CONTEXT.md once the project goes quiet, so any agent can pick the work up cold. Text outside the markers, and hand edits inside them, stay yours. See [`docs/start-pages.md`](docs/start-pages.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need (such as `OPENAI_API_KEY`); each computer keeps the values in its own keychain (`aihub.py secrets`) and fills them in when it runs the work. The hub never holds a value, and what comes back has each one blanked out. See [`docs/secrets.md`](docs/secrets.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side, and a hub restored from a backup pauses it until you send your newer version or take theirs. Each hub keeps its own rules, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption**: the portal's authenticator-app secret, the push sender key and the hub's copy of the recovery key are encrypted under a data key that your written-down recovery key also opens, so a replaced web token never locks you out. Backups and deploy backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and backup encryption is on. Keys sent over plain HTTP bring a warning, and the hub can optionally turn them away; HSTS and syslog over TLS are opt-in. On by default for new hubs. See [`docs/encryption.md`](docs/encryption.md). |
| **Proposed changes** | An agent proposes edits instead of saving them (`propose_change`), and nothing in the project changes until someone approves. A project can require this of chosen keys, computers, agents, people or groups. Proposals show in Approvals with the diff in reading order, where you can mark files read and write a note on a line for the author, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md) and [`docs/reviewing-changes.md`](docs/reviewing-changes.md). |
| **Setup and routing** | **Settings, General, Setup and routing** shows your computers, the agents and models each reports and, for each kind of work, the route that wins, its fallbacks and whether your data stays on a computer, your network or goes to a cloud service. When you allow it, computers report their GPUs and local model services (Ollama, LM Studio, llama.cpp, vLLM); you can test a found model, get a model into a computer's own Ollama after confirming its size and license, and set limits per computer. **Rules for where work goes**, for the hub or one project, keep data off cloud services, limit computers and cap a day's requests, tokens or spend, with a dry run first. See [`docs/setup-discovery.md`](docs/setup-discovery.md). |
| **Profiles** | Save the board, routing and local AI settings as one file without keys or device ids, check what it would change, load it on another hub all or nothing, and roll it back. Four starters: personal, team, research and offline. A setup package carries one project's files, its setup as a template, its decisions for agents and its automation policy to another hub. See [`docs/profiles.md`](docs/profiles.md). |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with: who uses it, name, sign-in, what new keys and apps may do, the board, updates, backups and alerts, Git link defaults, the Agent Kit and keeping your own copy on GitHub. A team hub adds people, admins and review. Open it from Settings, General; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a saved revision: files that must or must not be there, size limits, text that must or must not appear, files that parse, no keys or passwords, no known security issues in dependencies, or a command such as the tests that a computer you pick runs (`aihub.py checks`). A failed check holds the deploy and alerts you once; a yes in Approvals sends it anyway. Off until you add a check. See [`docs/live-checks.md`](docs/live-checks.md). |
| **Project templates** | Set a project up for a web app, an API, a mobile app, research or infrastructure in one step: its checks before going live, the rules for where its work may run, and its Docker environment with the internet allow list. Preview lists every change, what each setting is now and what it becomes, and marks anything that loosens a limit; Apply makes exactly those changes or puts every setting back, and Roll back puts back the settings from just before an apply, and undoes any change made by hand to them since. Owners only; Apply and Roll back ask you to sign in again. Keep a project's own setup as a template, paste one from another hub or export it as JSON. Templates never hold keys or passwords and never loosen routing. See [`docs/project-templates.md`](docs/project-templates.md). |
| **Clash screen** | When two agents change the same lines, the refused save is kept instead of lost. Open it on the clash screen, see the project's version beside the incoming one, and keep one side, both or your own text, or drop it. Clashes also show in Approvals, and an approved proposed change that no longer fits becomes a clash. Kept for 14 days by default. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's packages and versions, checked against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. See [`docs/dependencies.md`](docs/dependencies.md). |
| **Deploy targets** | Computers whose owner allows it (`aihub.py deploys docker on`) offer their Docker Compose stacks; pick a new stack or one to join for a project in **Settings, Tasks and board, Deploy targets** or under **Deploy to** when adding board work. The computer checks the compose file first, starts only the project's services and puts the old images back if the start fails. See [`docs/deploy-targets.md`](docs/deploy-targets.md). |
| **Git link** | A project linked both ways to a GitHub or GitLab branch: saves become commits, commits come back, pull requests for chosen keys, checks on a branch first and SSH-signed commits. With ask before sending, Git gets nothing beyond the revision you approved, and names that differ only in capital letters stay in Git without stopping the rest. See [`docs/git-link.md`](docs/git-link.md). |
| **README refresh and release notes** | When a version rises, an agent brings the README up to date, writes the version's commit message and its release notes, and the push to Git waits for it. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Automation recipes** | A routine can do a set job on one project: a status, a summary of the changes, a README or release notes proposal (as a diff that waits for a yes in Approvals), a failed-check summary or a look for duplicate board tasks, on a schedule, after a save once the project is quiet, or when checks fail. A recipe can also carry a flow of board tasks that run side by side or one after another, with conditions on changed files, approvals, deploy steps, and recovery steps that start only when a step fails, and start by itself on a schedule, after a save or from a rule once you turn that on. See [`docs/recipes.md`](docs/recipes.md). |
| **Work from GitHub or GitLab** | In a project with a Git link: issues on GitHub or GitLab with a label (or given to an account, or picked by hand), failed checks and comments on the hub's own pull requests become work on the board, and a commit you approved closes the issue. The hub only reads there. Off until you switch it on. See [`docs/git-work.md`](docs/git-work.md). |
| **When this happens, do that** | Rules for a project: when a deploy, a check or a routine fails, board work needs you or finishes, some files change or nothing was saved for a while, add an item to the board, run a routine, start a flow or send an alert. Try one over the past days first, and ask any why it did or did not run. Off until a person makes one, with a pause and a daily most, and never on what a rule made. See [`docs/event-rules.md`](docs/event-rules.md). |
| **Send later, and the week** | A quick task or a saved prompt sent once at a time you pick or when an agent's usage limit resets, board tasks that wait for a time, and seven days of everything that is planned. See [`docs/send-later.md`](docs/send-later.md) and [`docs/week.md`](docs/week.md). |
| **See it in your calendar** | Home, **What runs next**, **See it in your calendar** makes an address your calendar app reads: the next 14 days of routines, flows, scheduled tests, sent-later tasks, automation windows and board tasks with a time, in fixed words such as "Scheduled test" unless you tick **Show the names**. Off until an owner makes one; **New address** stops the old one at once, **Turn off** for good. See [`docs/week.md`](docs/week.md). |
| **Cloud agents** | Hand a board task to Codex Cloud or Claude Code in the cloud on your own plan. Off as shipped, off per project, and the work comes back as a change that waits for your yes. See [`docs/cloud-agents.md`](docs/cloud-agents.md). |
| **What is wrong** | Status opens with what is wrong with the hub, in plain words, with one button that fixes it or the steps only you can do. See [`docs/hub-health.md`](docs/hub-health.md). |
| **Problems that keep coming back** | The same failure in three runs is listed once, with every run, and one press turns it into a board task that is followed until it is fixed. See [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md). |
| **Bring in** | Turn a `CLAUDE.md`, an `AGENTS.md`, your editor's rules or a chat export into memories, one card at a time, and pick what to keep; the files are read in your browser. See [`docs/bring-in.md`](docs/bring-in.md). |
| **Answer a waiting agent** | An agent that stops to ask can be answered from your phone or any browser, off until `aihub.py answers on` is run at that computer. See [`docs/answer-an-agent.md`](docs/answer-an-agent.md). |
| **Ask the hub** | Ask a question in your own words, see the memories, saves, board tasks, skills and files about it, and have an answer written from those sources alone, each number opening its source. See [`docs/ask-the-hub.md`](docs/ask-the-hub.md). |
| **Ready for agents?** | One folded line on a project's Overview says what would help an agent find its way there, such as a start page, a command that tests it or first tests, with one button for each. See [`docs/ready-for-agents.md`](docs/ready-for-agents.md). |
| **Copy a project** | A new project from any revision of another, with its files, checks, decisions and every limit. History, board, deploys, people and secrets start empty. See [`docs/copy-a-project.md`](docs/copy-a-project.md). |
| **Start from outside** | An address of a project that a script, a phone shortcut, an automation or a service calls to start work you wrote beforehand: a task for an agent, a task for a person, or an alert. None exists until an owner makes one. Each task for an agent waits for your yes, and what came stands in it as a quote. See [`docs/start-from-outside.md`](docs/start-from-outside.md). |
| **Issue trackers** | Work started from a Jira or Linear issue, with the result posted back. See [`docs/trackers.md`](docs/trackers.md). |
| **Webhooks and chat** | Signed event webhooks, and approvals, quick tasks and a daily digest from Slack or Teams. See [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md). |
| **Admin API and metrics** | Scoped admin API keys for scripts and a metrics endpoint for Prometheus or OpenTelemetry. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Storage and standby** | SQLite by default, PostgreSQL when you set `AI_DB_URL`, and a standby hub that takes over by itself. See [`docs/postgres-and-standby.md`](docs/postgres-and-standby.md). |
| **Weekly digest** | Once a week the hub tells you what every agent did across your projects, what looks stuck and what needs you: a Status panel, plus a counts-only alert on your phones, desktop apps and chat channels, and a `digest.weekly` webhook. Read-only, and for the hub's owner. See [`docs/weekly-digest.md`](docs/weekly-digest.md). |
| **Agent keys** | Claude Code, Codex, OpenCode and other agents on a computer each sign in with their own key issued under the computer's key, so the audit trail names the agent and you can revoke one agent on one computer. See [`docs/agent-keys.md`](docs/agent-keys.md). |
| **Watch and steer** | Open a board task that is Underway or in Review to watch what its agent prints, send it a note, pause it, move it to review early or take it over on its computer. Anyone who can read the task can watch; only the owner and co-owners steer, and every steer is recorded. See [`docs/agent-board.md`](docs/agent-board.md). |
| **OpenCode workers** | Board work can run in locked-down Docker workers that hold OpenCode, Codex (on your ChatGPT plan) and Claude Code (on your Claude plan), with a fuller toolset, your own OpenCode config (MCP servers, instructions) tested before use, one fallback chain by provider when a model fails (resuming on the model that last worked) and any OpenAI-compatible provider you add, not only the built-in ones, Python 3.12 and 3.13 for uv, and updates that follow each deploy by themselves, as soon as the last task there ends. Codex sign-in for workers is made with a device code, so it no longer breaks when you sign in again on your own computer. See [`docs/opencode-config.md`](docs/opencode-config.md) and [`docs/worker-updates.md`](docs/worker-updates.md). |
| **Impact map** | When a library or an API changes in one project, the hub flags the other projects that use it (found by itself or set by hand), each flag with Checked, Drop and Check on the board; an API contract check names the projects a removed or changed field breaks before you approve it. A project can also keep requirements, decisions, defects and releases there, linked to the files, changes, board tasks and projects behind them, with a trace of what a change reaches and a portfolio across every project. A flag shows only to people and keys who may read both projects. See [`docs/impact-map.md`](docs/impact-map.md). |
| **Detections and flight recorder** | Detection rules open a case to review when an agent does something risky (many deletions, a key used from a new computer, bursts of refused calls). The flight recorder keeps what each agent did, encrypted and chained so a changed or removed entry shows, and exports it as evidence. See [`docs/detections.md`](docs/detections.md) and [`docs/flight-recorder.md`](docs/flight-recorder.md). |
| **Signed provenance** | Every save carries a signed record of which agent, computer, person and model made it and what it changed, checkable offline with `ssh-keygen`; an owner can require signed saves from computers that registered a signing key. See [`docs/provenance.md`](docs/provenance.md). |
| **Policy as code** | Export the hub's rules (access, approvals, guardrails, retention, detections and more) as one file, check it with a dry run, keep it in version control and load it on any hub, whole or not at all, as a numbered version. See [`docs/policy-as-code.md`](docs/policy-as-code.md). |
| **Search by meaning** | An optional small model that runs on the hub itself finds memories, skills and project files about the same thing even when the words differ, with Similar results under every search. Off until an owner turns it on. See [`docs/meaning-search.md`](docs/meaning-search.md). |
| **File editor** | Edit or add a project's files in the portal, with a diff before saving, locks, secret checks and review rules all applying. See [`docs/file-editor.md`](docs/file-editor.md). |
| **Marketplace** | Between hubs, off by default: an owner publishes chosen skills and plugins in a signed feed, and another hub reads what one brings before installing it. A plugin lab checks a plugin against the hub's version and tries it in a test hub of its own, so you see what an update adds before you agree. See [`docs/marketplace.md`](docs/marketplace.md). |
| **Try-it demo hub and hosted mode** | `deploy/demo` runs a hub anyone can try without a key, with sample projects, that resets every night. A hosted mode, off by default, runs a separate hub for each team under one control service. See [`docs/demo-hub.md`](docs/demo-hub.md) and [`docs/hosted-hub.md`](docs/hosted-hub.md). |
| **Operations** | Checked backups that carry a label of what they hold and get a full restore test every week (encrypted once encryption is on, the recovery key is recorded and backup encryption is on), encrypted off-disk copies that one of your computers can fetch and keep by itself (`aihub.py backups auto`; see [`docs/full-backups.md`](docs/full-backups.md)), alerts that wait out an outage and name a place they could not reach, with **Try again**, in the portal, on your phone (ready-made choices, quiet hours, a tap opens the right page), in the desktop app for Windows, macOS and Linux ([`docs/desktop-apps.md`](docs/desktop-apps.md)) or in chat, an audit trail, approvals, client updates from the portal, deploy status for home computers, step by step from saved to live with the failed step shown on Home, server updates that roll themselves back ([`UPDATING.md`](UPDATING.md)), tests that run on a schedule on an always-on computer, recovery targets and rehearsals, support bundles with private details redacted, and incidents and drift gathered in the Work Log. |

Security review starts at [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept and the known gaps.

## The portal

<p align="center">
  <img src="docs/images/portal-animations.webp" alt="A tour of the Animated look: the Projects page rising in, the sidebar marker sliding to Connect devices, a computer approved with a burst, Jump to opening a project, the tab underline sliding across Files and History, and a checkpoint saved with a burst" width="100%">
</p>

The **Animated** look (the default) moves cards, tabs and the sidebar marker, and marks an approved computer, a saved checkpoint or a sent handoff with a short burst; the **Motion** switch or your system's reduced-motion setting stops it, and the **Classic** look at `/classic` loads none of it. **Colours** offers dozens of colour themes and textures, dark, light or automatic.

**Home** has a calmer form to try (and switch back from), with what needs you, where to pick up, **Since you last looked** and **What runs next** in their own panels; **Talk** writes to an agent from any browser, also your phone, keeps the conversation going and answers a waiting agent's question from anywhere, and **Ask the hub** beside it finds what the hub holds about a question and has an answer written from it; the **Board** opens as cards or a list, and on a wide window a task opens beside the board, where you can edit a task, drag it into the order you want, select many at once and save a filter as a named view. **Tools** on a project reaches its tests, changes, graph and automation, and **Find a setting** takes a plain request such as "stop spending" to the right place, while **Jump to** finds settings by the same words. A shorter menu and Settings by area can be tried and switched back, **?** lists every keyboard shortcut, **What's new** in the Settings menu and at the foot of Help opens the notes of the version you run, and the hub explains its own words where you meet them, with its guides readable inside the portal. One banner says when the hub cannot be reached, the tab counts what waits for you, Copy buttons sit beside the things you select by hand, including a computer's id, and a small card shows what changed after an update. A change you meet in Approvals, in a comparison or on a board task opens in a reading order, with files you can mark read and a note you can send on a line.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/portal-project.png" alt="A project's Files tab: a size map of the folders and files, and the file list with Section locked and Locked badges"><br><sub><b>A project:</b> a size map of the files, with badges on locked files.</sub></td>
    <td width="50%" valign="top"><img src="docs/images/portal-teamwork.png" alt="A project's Locks panel with three locks and the agent scratchpad below with a note, a question and its answer, and an open intent"><br><sub><b>Locks and scratchpad:</b> who holds what, and what agents are about to change.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-computers.png" alt="Connect devices: computers with their clients, agents, versions and whose key each one is"><br><sub><b>Connect devices:</b> each computer's clients, agents and owner.</sub></td>
    <td valign="top"><img src="docs/images/portal-tasks.png" alt="Connect devices, Tasks: a form to hand a prompt to a computer or app, the tasks sent and their answers, and the task inbox"><br><sub><b>Quick tasks:</b> hand a prompt to a computer, an app or "auto".</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-skills.png" alt="The Skills page in a light theme: purpose chips, the newest skills as cards, and the skill library"><br><sub><b>Skills:</b> purpose chips, the newest skills and the library.</sub></td>
    <td valign="top"><img src="docs/images/portal-status.png" alt="The Status page: version, uptime, storage, devices, handoffs, backups and off-disk copies"><br><sub><b>Status:</b> version, storage, backups and checks at a glance.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-people.png" alt="Settings, People: three people with the roles viewer, member and maintainer, their keys and projects, and a form to add a person"><br><sub><b>Settings, People:</b> each person's role, keys and projects.</sub></td>
    <td valign="top"><img src="docs/images/portal-themes.webp" alt="The Projects page in twelve colour themes and textures, dark and light"><br><sub><b>Colours:</b> the Projects page in twelve themes and textures.</sub></td>
  </tr>
</table>

<sub>The screenshots show sample data: made-up projects, computers and people.</sub>

## Develop the hub

Read [`AI_CONTEXT.md`](AI_CONTEXT.md) before continuing development; the story of each change is in [`docs/history.md`](docs/history.md) and protocol details are in [`docs/design.md`](docs/design.md).

- `server.py`: the authenticated Starlette app (`/api/rpc`, `/mcp`, the Guard). Its pieces are in `hubweb/` (MCP tools, RPC operation tables, uploads and downloads, ZIP archive, maintenance, sign-in; map in `hubweb/__init__.py`).
- `store.py`: a facade over `hubstore/`, one module per area (map and import order in `hubstore/__init__.py`, tunables in `hubstore/settings.py`), so `import store` callers are unchanged. Each feature keeps its own tables.
- `static/`: the portal. `index.html` (Animated look) and `classic.html` share `static/js/*.js` by area; `static/app.js` loads last and starts it.
- `device_bundle.py`: the per-device ZIP (client, SETUP.md, plugin, KEY.txt), built in memory.
- `client/aihub.py`: the standard-library sync client, MCP stdio bridge and integration installers, with the rest in `client/aihubclient/`. `client/modelswitch.py` switches agents at a usage limit and moves tasks between computers (`send`, `pickup`). `client/opencode-plugin.js` is the OpenCode adapter; [`client/SETUP.md`](client/SETUP.md) is what a receiving agent follows.
- `deploy/`: proxy templates, the home-device deploy action ([`deploy/HOME_DEVICE.md`](deploy/HOME_DEVICE.md)), `restore_backup.py` and `git_mirror.py`. `release/`: the package builder and the template it ships.

### Tests

```sh
pip install -r requirements.txt httpx
python3 -m unittest discover -s . -p test_hub.py
for f in static/app.js static/js/*.js; do node --check "$f"; done
```

`test_hub.py` is the entry point; the cases live in `hub_tests/` by area. It runs them on several worker processes at once, prints a line every 30 seconds saying how far it is, gives the run a budget of its own and stops a test that stops making progress (`AIHUB_TEST_WORKERS=1` runs them one at a time). `AIHUB_SKIP_LAYOUT=1` skips the browser layout check (`portal_tests/layout_check.py`), and `AIHUB_TEST_POSTGRES` also runs the suite on PostgreSQL. Keep `hubstore/__init__.py`, `hubweb/__init__.py` and `hub_tests/__init__.py` free of imports: test discovery imports packages before `test_hub.py` points `AI_DATA` at a temporary folder. Client tests: `python3 -m unittest client/test_modelswitch.py`.

### This installation

Source `/home/eg/server/ai-hub`, data `/mnt/files/.ai-hub/hub.sqlite3`, Compose project `ai-hub` on network `server_default`, behind SWAG; portal https://phpwizard.cc/ai/ and MCP endpoint https://phpwizard.cc/ai/mcp. Browser access uses the SWAG login; devices and MCP use per-device bearer tokens. Saving to this project deploys automatically ([`deploy/HOME_DEVICE.md`](deploy/HOME_DEVICE.md)). Manual deployment of the synchronized home checkout: `python3 /home/eg/server/ai-hub-home-deploy.py` (candidate build, isolated staging, promotion and code/image rollback); reload SWAG only after `docker exec swag nginx -t` passes.

Secrets (web-token, device keys, client config, databases, backups) are never uploaded. The proxy template contains `REPLACE_WITH_WEB_TOKEN`, which must match the private `web-token` file.

For an off-site mirror, point a dedicated bare Git repository with a private origin at the database and run, on a schedule, from a host with Python 3.11+ and Git (keep the remote URL and credentials outside this checkout):

```sh
python3 deploy/git_mirror.py /path/to/hub.sqlite3 PROJECT_ID /path/to/dedicated-bare-repo
```

## What's new

The full notes for each version are in [`docs/releases/`](docs/releases/); the shipped README keeps the longer list.

<details open>
<summary><b>1.261.0</b>: start work you wrote beforehand from an address a script or a service calls, with each task for an agent waiting for your yes (aihub-1.97.0)</summary>

<br>

**A project can now have an address that something outside the hub calls to start work you wrote beforehand.** In the project's **Settings** tab, **Start from outside** makes one for a script, a phone shortcut, Zapier, n8n, a rule in your mail program or GitHub; GitHub, and any service that signs its messages with a secret you give it, can prove each call. You choose what a call makes: a task for an agent, a task for a person, or only an alert. A new address only listens, so send one message, tick what the work may use, read the task it would make and then turn it on; the address, or the signing secret, is shown once. As installed every task for an agent waits for your yes on the board, and what a Docker worker makes of it waits too, and taking that away asks you to sign in again. What arrives chooses nothing: it stands in the task as a quote below your words, never in its title, and names no computer, agent, model, tool or skill, and the task goes out by itself, never in a task group with other work. The same message twice starts once. Past the number a day you set, messages wait for you to start or leave (the newest 50 for each address), and an address turns itself off after 300 calls in an hour or three failed starts. Turn it off, make a new address or remove it whenever you like; a copy of a project gets none, and the hub reads no mailbox and has no form for others to fill in. Nothing to update on your computers. See [`docs/releases/1.261.0.md`](docs/releases/1.261.0.md) and [`docs/start-from-outside.md`](docs/start-from-outside.md).

</details>

<details>
<summary><b>1.260.0</b>: show someone without an account how a project is going, client unchanged (aihub-1.97.0)</summary>

<br>

**A client or a friend can now see how a project is going without signing in.** In the project's **Settings** tab or its **Tools**, **Show progress to someone** makes a page with your title, what it is and the steps you tick from the board, and each step turns from Not started to In progress to Done by itself. Write what people outside read for each step and where it stands; **Look at it** shows exactly what they would get before anything is kept, words that look like a password are refused, and the hub asks when you name a computer, a person or another project. Files, saves, costs, errors and anything of another project never get on it, and a step starts from the board's words, so read them as a stranger would; it ends after 90 days unless you choose 30, 365 or never; **Turn off**, **New address** or **Remove** takes it back, and a security admin's export leaves its words out. In Settings, Security, **Access and API**, the switch that was **Share links** is now **Pages people outside can open**, and it holds both. Nothing to update on your computers. See [`docs/releases/1.260.0.md`](docs/releases/1.260.0.md) and [`docs/progress-page.md`](docs/progress-page.md).

</details>

<details>
<summary><b>1.259.0</b>: give a task to a person, yourself included, and let agent work wait until it is done, client unchanged (aihub-1.97.0)</summary>

<br>

**You can now give a task to a person, yourself included, and agent work can wait for it.** Press **Give someone a task** on the Board, or **New** on the simpler Home, and say what to do, who for (you, somebody on your hub, or somebody without an account, whose name you type) and the day and time; **Tomorrow**, **Friday** and **In a week** fill the day in. Open tasks stand on the Board under **For people**, late ones first, and what is yours and due is also on Home and in the browser tab's count. The round button, or Space, ticks one off, with **Undo** for ten seconds. With **Remind** on, the person hears the day before at 9:00 when the day is more than two days off, on the day at 9:00 or an hour before the time, and again after one, three and seven days late, so a task is not forgotten. To make work wait, open a board task in To do and press **Let it wait for a person**, or pick the work that waits when you give the task (an item can wait too, and then nothing new of it goes out): the card says "Waits for Maya" and the work goes on when her task is done, or when you press **Resume** or cancel it and let it go. What she writes when she finishes, such as "The shelf is 312 cm", is quoted to the agent that plans, does or reviews the work, marked as a person's words and not as instructions. On a hub for more than one person each person has **Your tasks** on their own page, with **Done** and **I can't do this**; that one comes back to whoever gave it, and so do the open tasks of somebody who leaves the hub. The hub never writes to somebody without an account; it reminds you to ask them. Only owners and the person can read a task, reminders ring for that person alone, whoever gave it hears once when it is late, and a security admin's export leaves tasks out. Nothing to update on your computers. See [`docs/releases/1.259.0.md`](docs/releases/1.259.0.md) and [`docs/tasks-for-people.md`](docs/tasks-for-people.md).

</details>

<details>
<summary><b>1.258.0</b>: wake a sleeping computer when work waits for it, with client aihub-1.97.0</summary>

<br>

**A computer that sleeps can now be woken when work waits for it.** On **Computers**, **Wake it** stands under a computer that sleeps: another of your computers on the same network sends it a wake signal, and the page says how it went, "Signal sent from server. Waiting for laptop", then "Awake, it took 48 seconds" or "No answer after 3 minutes". It is off until you switch it on at the computers: run `python aihub.py wake on` in a terminal on the one that sleeps and on one that is on all the time, and neither the hub nor an agent can; `python aihub.py wake off` ends it for the whole computer and the hub forgets its hardware address. When work waits, it wakes the computer by itself only for work that came after the computer was last awake, that its key may take: scheduled tests, actions, the steps of a deploy, and quick tasks from senders whose tasks it runs without asking. Not in your quiet hours, at most three signals five minutes apart and six tries a day, then one line in **What is wrong** says so. While a job from the hub runs there, the client keeps the computer awake and lets go when the job ends. On a hub for more than one person everybody wakes only their own computers. It works best over a cable, needs Wake on LAN on in the BIOS or UEFI and in the network card, and does not work over the internet or a VPN; a virtual machine cannot be woken, though it can wake others. File syncs, client updates and board work wake nothing. Run `python aihub.py update` (client aihub-1.97.0) on both computers, and on Windows sign out and in so the receiver picks it up. See [`docs/releases/1.258.0.md`](docs/releases/1.258.0.md) and [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits).

</details>

<details>
<summary><b>1.257.0</b>: say how much a board task may use, and its agent stops at about that price and waits for you, with client aihub-1.97.0</summary>

<br>

**You can say how much a piece of board work may use.** **Stop at $** stands in **Add to the board** and on every open task and item; empty means no limit, and an item's limit is for all its tasks and their reviews together. While it runs, the card says "About $1.32 of $2.00 used", and you can set or change a limit then. When it reaches the limit the agent stops between two of its answers, so it is about, never at most, and the task moves to **Needs you** with the last thing the agent said: **Go on** with some more, look at the work first or leave it, and it continues in the same conversation when it can. A half-finished change the stopped run had staged is taken back first, nothing unfinished goes into the project by itself, and no review starts; a stopped run does not count as a failure. Counted work shows in **Usage and cost** and counts toward budgets and caps, and **Count all board work** is off as installed. Claude Code and Codex on a computer or in Docker and OpenCode in Docker can keep a limit, and the task says why when the run that is out now can't be counted. Run `python aihub.py update` (client aihub-1.97.0) on the computers that do the work, and set a price once for Codex and other models at **Set a price**. See [`docs/releases/1.257.0.md`](docs/releases/1.257.0.md) and [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md).

</details>

<details>
<summary><b>1.256.0</b>: see what the work your plan did would have cost by use, client unchanged (aihub-1.96.0)</summary>

<br>

**The hub can now say whether a plan pays off.** On **Status**, press the reported cost and, under **Does my plan pay off?**, add a plan: its name, the agent it is for, what you pay a month and the day it renews. It says what the same work would have cost at list prices, such as "Since 4 December: about $412 of work, 4.1 times what you pay", with the last three periods below; a period still running says how far it is, such as "About $31 of work for $100 so far, 19 of 31 days gone", which is no verdict. Leave out a computer signed in with an API key, because that work is paid by use and not by the plan, and give two plans for the same agent their own computers or neither gets a verdict. A plan can be one person's, so only their computers count; owners write plans down, auditors read them, and it stays off a person's own page. It says when it knows too little (a fifth or more of the tokens unpriced, or a long silence) and always names what is not counted: runs of board work, tokens without a price and apps the hub does not hear from, with **Set a price** to the price list. There is no forecast and no advice to cancel. Nothing to do on your computers. See [`docs/releases/1.256.0.md`](docs/releases/1.256.0.md) and [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md).

</details>

<details>
<summary><b>1.255.0</b>: copy a project to try another way, and see what runs next in your own calendar, client unchanged (aihub-1.96.0)</summary>

<br>

**A project can now be copied, and what runs next can go in your own calendar.** **Copy this project** stands beside Edit name and description on the project's page and in its Settings: give the copy a name, pick any revision, say whether its memories come along, read the two short lists and press Copy. The files, description, environment, checks, decisions for agents and every limit come along, and a limit that cannot come along means no copy is made; history, the board, conversations, deploys, the Git link, other hubs, share links, people, secrets and everything that starts by itself start empty or off, and the copy says where it came from. **Undo** takes it away for an hour while nobody has worked on it. On Home, **What runs next**, **See it in your calendar** makes an address to paste into Google Calendar, Apple Calendar or Outlook: the next 14 days of routines, flows, scheduled tests, sent-later tasks, automation windows and board tasks with a time. It is off until you make it, each owner has one of their own, and it says only "Routine", "Scheduled test" or "Sent later" unless you tick **Show the names**, never the words of a quick task; **New address** stops the old one at once and **Turn off** stops it for good. Nothing to update on your computers; nothing to set. See [`docs/releases/1.255.0.md`](docs/releases/1.255.0.md), [`docs/copy-a-project.md`](docs/copy-a-project.md) and [`docs/week.md`](docs/week.md).

</details>

<details>
<summary><b>1.254.0</b>: see what would help an agent find its way in a project, with a button on each line to act on it, client unchanged (aihub-1.96.0)</summary>

<br>

**A project can now say what an agent would miss.** On a project's **Overview**, one folded line, **Ready for agents?**, says how many things would help, such as "2 things would help"; open it to see which and why. It looks for a start page, a command that runs or tests the project, tests, a way for the hub to check a change, rules for agents, folders made by tools, lock files and files too long to read whole, and asks whether the board would hand a small task to an agent now. Each line has one button: **Add it**, **Open the setting**, or **Make a task**, which opens the board's own Add box filled in, and nothing is made until you press **Add**. A line closes by itself when a later save has what was missing, and **Not needed here** takes it away for this project, with Undo. Only what fits is asked: a thesis or coursework is not asked for tests or a lock file. It gives no score and blocks nothing, and it says what was found, not that the tests pass; the hub runs nothing and asks no model for it. Owners act on it, security admins and auditors read it for projects they are a member of, and an agent key reads the list. On PostgreSQL the board's Before dispatch answered with an error, and no longer does. Client unchanged (aihub-1.96.0); nothing needs updating on your computers and nothing needs setting. See [`docs/releases/1.254.0.md`](docs/releases/1.254.0.md) and [`docs/ready-for-agents.md`](docs/ready-for-agents.md).

</details>

<details>
<summary><b>1.253.0</b>: ask a finished session what is worth keeping, and keep, edit or drop each suggestion yourself, with client aihub-1.96.0</summary>

<br>

**A finished session can now say what the next one should know.** **Worth keeping?** stands beside what an agent last did, in **Agents now**, in **Board**'s Agent results, under the last answer in **Talk** and on a finished quick task: the first time you choose who looks, a model on that computer or the agent there on your plan, and a minute later the button says **2 suggestions** or **Nothing worth keeping**, which is a good answer too. The session's words stay on the computer where it ran and only a model or agent there reads them, with secrets taken out, and the hub gets the suggestions themselves, at most three. Each shows exactly what would change, a new memory, the old and new text of a memory you have, or the passage in a skill, and waits on **Board, Lessons and suggestions**, or on your own page on a hub for more than one person; **Keep** it, **Edit** it first or **Drop** it, with Undo for an hour. Nothing is kept by itself: one that looks like planted instructions, or that the hub could not look through, is marked and asks a second time, and in **Approvals** a yes holds only for what you were shown. Looking by itself is off as installed and can be switched on for chosen projects with a limit for each day; an agent can offer one too with `suggest_keep`, which saves nothing, and on a hub for more than one person everybody sees only their own. Run `python aihub.py update` on the computers whose sessions should be looked through (client aihub-1.96.0). See [`docs/releases/1.253.0.md`](docs/releases/1.253.0.md) and [`docs/lessons.md`](docs/lessons.md).

</details>

<details>
<summary><b>1.252.0</b>: ask the hub a question in your own words, see what it holds, and have an answer written from it, with client aihub-1.96.0</summary>

<br>

**Ask the hub a question and see what it holds about it.** At the top of **Talk**, choose **Ask the hub** and write a question such as "Why did we wait with the deploy?"; it shows at once the memories, saves, board tasks, quick tasks, skills and files about it, each with its kind, project and date, and nothing goes to an agent or a model for that and nothing is charged. Choose a model on your computer or an agent there and press **Write an answer**: the writer sees only those sources, has no tools and changes nothing, each number in its answer opens the source it came from, and a sentence that names none is marked. Ask a follow-up, keep the answer as a memory, copy it, take it to Talk, write it again, or **Forget** it; **Stop** ends a writer. A question can also be typed in **Jump to** (Ctrl or Cmd and K), or **Ask this** under Search everything. You find only what you may read, your questions are yours alone, files that look like they hold a secret are left out, and sources from a project whose rules keep its work from cloud services do not go to an agent that uses one. Run `python aihub.py update` on the computers that write answers (client aihub-1.96.0). See [`docs/releases/1.252.0.md`](docs/releases/1.252.0.md) and [`docs/ask-the-hub.md`](docs/ask-the-hub.md).

</details>

<details>
<summary><b>1.251.0</b>: answer a waiting agent from your phone or any browser, with client aihub-1.96.0</summary>

<br>

**An agent that stops to ask can now be answered from anywhere.** Switch it on at a computer with `python aihub.py answers on`, and the question also comes to the hub: an alert says what is asked, such as "Claude on laptop asks: may I run npm install?", and a tap opens the whole command with its project and computer, or the choices, or the plan. **Allow once**, **Don't allow** with words for what to do instead, pick a choice, or **Go ahead** on a plan; the question stays on the computer's screen too and whoever answers first counts. When a turn ends with a question, **Go on with it** sends your answer on in a copy of that session, which works on by itself in the project's folder. Find the questions at the top of **Talk**, on **Home**, in **Agents now** and on each person's own page. Allowing needs a fresh sign-in and holds for that one command, never always; a command too long to show whole, or one that looks like it holds a password, can only be allowed at the computer. Only you answer for your own computers, and no key, agent, app or chat can answer. Works with Claude Code; OpenCode is not yet tried with a real one, and Codex is answered on the computer. Run `python aihub.py update` (client aihub-1.96.0), then `python aihub.py answers on` at each computer you want this for. See [`docs/releases/1.251.0.md`](docs/releases/1.251.0.md) and [`docs/answer-an-agent.md`](docs/answer-an-agent.md).

</details>

<details>
<summary><b>1.250.0</b>: bring in your rule files and chat exports as memories, one card at a time, client unchanged (aihub-1.95.0)</summary>

<br>

**Bring in the rules and chats you already have as memories.** **Bring in**, on Memories and on a person's own page, turns a `CLAUDE.md`, an `AGENTS.md`, the rules of your editor or a chat export into memories, one card each. Choose, drop or paste files, take the rule files of a project on this hub, or open a ChatGPT or Claude export and tick conversations; **Find what I said about how I work** looks through your own messages for sentences with words such as always, never or I prefer, with no model run and English only for now. The clear rules are ticked, and the others say why not: you have it already, it is nearly the same as another, it looks like a password, it looks like planted instructions, or the hub could not look through it. Both texts stand side by side when one would replace a memory, and you can edit, join or leave out any card. Files are read in your browser and never sent to the hub, only what you tick is saved, and one **Undo** takes them back again for an hour, except one that was changed since. On a hub for more than one person everybody has it on their own page for their own projects, and a member's hub-wide memories can wait for a yes. Client unchanged (aihub-1.95.0); nothing needs updating on your computers. See [`docs/releases/1.250.0.md`](docs/releases/1.250.0.md) and [`docs/bring-in.md`](docs/bring-in.md).

</details>

<details>
<summary><b>1.249.0</b>: the same failure in several runs as one line on Status, with a task to end it, client unchanged (aihub-1.95.0)</summary>

<br>

**A failure that keeps coming back is now one line, with a task to end it.** A failure seen in three runs, in different tasks or on different days, shows once on **Status**: the message with secrets taken out, how often and since when. Open it for every run with a link, what usually helps and what was tried before; **Make a task** opens the board's Add box filled in, and nothing is made until you press Add. The line keeps watching: it says **Fixed? Watching** once the task is done, **Fixed** after 14 days, and **Came back** if it is seen again, with the next task told what was tried. **Leave it** hides a line for a day, a week or 30 days, and two lines that are one problem can be **joined**; both can be undone. It looks at board tasks, quick tasks, scheduled tests, deploys, routines, checks at your Git host and failed saves, and on a hub for several people maintainers see their own projects on their own page. Agents can ask whether a failure is known, and an alert you can tick names the project and a count. Client unchanged (aihub-1.95.0); nothing needs updating on your computers. See [`docs/releases/1.249.0.md`](docs/releases/1.249.0.md) and [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md).

</details>

<details>
<summary><b>1.248.0</b>: what is wrong with the hub on Status, in plain words, each line with one button or the steps to fix it, client unchanged (aihub-1.95.0)</summary>

<br>

**Status now opens with what is wrong, and one button or the steps to fix it.** One line for each problem, worst first, says what is wrong, what it means for your work and since when, and gives one button or the steps only you can take: back up now, copy the backups off the disk, test a restore, try a webhook, Git link, link to another hub, issue tracker or alert address again, ask a computer to update, or run a background job that keeps failing. A red square marks what can lose work, and the number beside **Status** counts only those; an amber dot is worth a look. The hub looks again before it says **Fixed**, a fix that did not help says **Still wrong** with the reason, and one cut off by a restart says so and can be pressed again. More is checked than before: older clients, webhooks, issue trackers, Git links and links to other hubs that fail, stored secrets that no longer open, saves that never reached the hub, keys that run out within a week, work waiting a day for a computer that has not checked in, backups that are off, suddenly much smaller or all on the hub's disk, a disk that will fill within two weeks, and an update that failed and is still on offer. **Leave it** hides a line for a day, a week or 30 days, and it comes back sooner if it gets worse or there is more of it; **Checked, and fine** lists every check that found nothing. On a hub for more than one person, owners press the buttons while security admins and auditors read, and everyone else sees **Needs a look on your computers** on their own page, about their own computers and keys. The yellow warnings are gone from Status, and the alerts to your phone, chat and desktop apps are as before. Client unchanged (aihub-1.95.0); nothing needs updating on your computers. See [`docs/releases/1.248.0.md`](docs/releases/1.248.0.md) and [`docs/hub-health.md`](docs/hub-health.md).

</details>

<details>
<summary><b>1.247.0</b>: board tasks on Codex Cloud or Claude Code in the cloud, on your own plan, with client aihub-1.95.0</summary>

<br>

**You can now hand a board task to a cloud agent on your own plan.** Under **Board, Cloud agents**, turn it on, add **Codex Cloud** or **Claude Code in the cloud** to the list, and allow the projects it may work on: each project stays off until you allow it, and the pop-up says what leaves your computer before you decide, including that OpenAI's terms leave it to you whether a program may take a cloud task's output. Your own computer starts a Codex Cloud task with your ChatGPT sign-in (Codex 0.175.0 or newer), while Claude Code in the cloud is handed to you with the task's text and a page already filled in. The card says **In the cloud**, with the provider's page and **Stop**, which ends the hub's waiting; stop the task itself on its page. The work comes back as a change on the task, on the revision it started from, and waits for your yes in Approvals, unless you choose otherwise under **What happens with their work**. The hub never starts a cloud task twice by itself: only you start one there again, and when it fails or the connection breaks the task needs you, with **Bring its result back** to look for the work. A pause, a rule, a limit or a project switch you changed still counts right before the start, a task waits while GitHub is behind the hub, and a group's tasks go out and come back together. Run `python aihub.py update` on the computer that starts the work (client aihub-1.95.0) and sign Codex in with ChatGPT. See [`docs/releases/1.247.0.md`](docs/releases/1.247.0.md) and [`docs/cloud-agents.md`](docs/cloud-agents.md).

</details>

<details>
<summary><b>1.246.0</b>: a running preview opened on your phone or another device, and a deploy that stops at its own save, with client aihub-1.94.0</summary>

<br>

**You can now look at a running preview on your phone or any other device.** **Open on this device** is in a running preview's task pop-up and on the page of a decision about its change: choose 1 to 8 hours and a code brings the page to your phone, where you sign in. One press of **Close everywhere** ends it on all your devices, and it also ends when its time is up or the preview is taken down. A preview is work nobody has reviewed, so its page is kept apart from the hub: it cannot use your sign-in or reach the hub, one that hangs holds up no other, and no port is opened anywhere. It is off until you turn it on in Settings, Projects and on each computer with `python aihub.py deploys previews on`; on a hub for more than one person, owners also choose the projects and the longest time. The page says when the computer is off, the app has stopped or no answer came, and an app that needs cookies, storage or page addresses of its own can be given a name on another domain. A deploy now stops at its own save: a home computer that got to it late used to take the newest save instead, also one still coming in or waiting for your yes. Run `python aihub.py update` on each computer that runs previews or deploys (client aihub-1.94.0). See [`docs/releases/1.246.0.md`](docs/releases/1.246.0.md) and [`docs/open-previews.md`](docs/open-previews.md).

</details>

<details>
<summary><b>1.245.0</b>: issues, failed checks and pull requests on GitHub or GitLab become work for your agents, client unchanged (aihub-1.93.0)</summary>

<br>

**Issues, failed checks and pull requests on GitHub or GitLab can now become work for your agents.** In a project's Settings, **Git link**, switch on what you want; it is off until you do, the hub asks every few minutes and writes no comment, label or status there. It takes the issues with a label, given to an account, or picked by you, and the commit that holds the finished work says "Fixes #12", which closes it. A failed check goes back to the agent whose change it was, with the failed job and the end of its log, and after two tries it waits for you. People's comments and merge conflicts on the hub's own pull requests go back to the agent that opened it, and you can ask for a review of anyone's pull request, the answer showing only in the hub. After five starts of the same item the next waits for your yes, and on a hub for more than one person a project's maintainers can do all this on their own page. The questions before a push and a merge name the issues they close, and a yes to a pull request counts for the version you saw, so if it changed you are asked again. Without the Checks permission the Git link goes by GitHub Actions or says what the token lacks, and a renamed repository is named as the reason when a Git link stops. Client unchanged (aihub-1.93.0); nothing needs updating on your computers. See [`docs/releases/1.245.0.md`](docs/releases/1.245.0.md) and [`docs/git-work.md`](docs/git-work.md).

</details>

<details>
<summary><b>1.244.0</b>: the board as a table, more pages of widgets, and prompts and tasks with blanks to fill in, client unchanged (aihub-1.93.0)</summary>

<br>

**See the board as a table, make more pages of widgets, and keep prompts and tasks with blanks to fill in.** **Table**, beside Board and List, lets you choose the columns, press a heading to sort, drag its edge to resize and group by item, project, agent or state; a view can keep your columns and **Export** saves what is on show for a spreadsheet. **New page** on Home starts from This week, Costs, One project at a glance or an empty one, an owner can share a page, everyone sees only what they may read, and a person can now have up to 100 widgets instead of 40. A project's Overview has a place for widgets too. Write `{{goal}}` in a saved prompt and the hub asks for it when you send, shows the finished text and remembers your answer; a routine that runs by itself needs its blanks filled in first, and a prompt with `{{...}}` you saved before goes out as it did until you edit it and tick that these are blanks. **Task templates** keep board tasks you add often, with what done means and who gets them first: start from one in Add, or press **Save as template** in a task. Client unchanged (aihub-1.93.0); nothing needs updating on your computers. See [`docs/releases/1.244.0.md`](docs/releases/1.244.0.md) and [`docs/prompt-blanks.md`](docs/prompt-blanks.md).

</details>

<details>
<summary><b>1.243.0</b>: changes that read in order, marks and notes on a line, named revisions, and tables and notebooks in the file view, client unchanged (aihub-1.93.0)</summary>

<br>

**A change now reads as a story, and you can answer it line by line.** Wherever you read one, a proposed change, a comparison in History or a board task's work, its files come in an order that puts what the others build on first, then what uses it, then the other small changes, settings, data and pictures, tests and documents, with lock files, generated files, moved files and changes of white space alone folded at the end; each file says in a few words why it stands there, and **By name** gives one plain list. Tick **Read** on a file: the mark is yours, is there on your phone and your computer, and a file that changed afterwards says **Changed since you read it** while the others stay read. Press a line, or select a few, write a note and **Keep note**: drafts stay only yours until you press **Send**, and all notes for one agent go as one message with their file, line and the lines around them. A proposed change's author gets them as **Request changes** and it keeps waiting; a board task's agent gets them as your reply, and on a version that still waits for your yes it starts on them once you decline that version, which the page offers to do; where a save has no agent waiting, the page offers to start a board task from your notes. In the next version a note follows its line and says whether that place stayed the same, changed or is gone, and if you approve or decline with notes still unsent the hub asks first and shows them on the author's next change. In a project's History, **Name** a revision such as "sent to my professor": it shows there and in a comparison, search finds it, and pruning keeps it. CSV and TSV files open as a table you can sort, Jupyter notebooks show their text, code and pictures without running anything, and PDFs are offered as a download. Client unchanged (aihub-1.93.0); nothing needs updating on your computers. See [`docs/releases/1.243.0.md`](docs/releases/1.243.0.md).

</details>

<details>
<summary><b>1.242.0</b>: flows that start by themselves, rules tried over the past, send later and the next seven days, client unchanged (aihub-1.93.0)</summary>

<br>

**Flows can now start by themselves, work can be sent later, and the next seven days are on one page.** Unfold **Start by itself** on a flow to let it run on a schedule, after a save once the project is quiet, or from a rule; it stays off until you turn it on, starts at most 4 times in 24 hours unless you change that, and a save over the limit waits instead of being dropped. A rule can be tried over the past days before you turn it on, and **Why** on any rule says when it ran, what held it back and what did not match. **Later…** sends a quick task or a saved prompt at a time you pick or when an agent's usage limit resets, and a board task or item can wait for a **Not before** time. **What runs next** on Home opens **the next seven days**, day by day, and lists flows, work sent later and tasks waiting for a time; press a line to open it. Client unchanged (aihub-1.93.0); nothing needs updating on your computers. See [`docs/releases/1.242.0.md`](docs/releases/1.242.0.md).

</details>

<details>
<summary><b>1.241.0</b>: talk with an agent from the portal or your phone, and files with a request, with client aihub-1.93.0</summary>

<br>

**You can now talk with an agent, and send pictures and files with a request.** **Talk** writes to an agent on one of your computers from any browser, also your phone: choose a computer and an agent, write, watch it work and read the answer, with **Stop** if you change your mind. Write again and the next message goes on in the same conversation, with the same agent on the same computer. Your conversations are in one place, to search, rename and archive; what you typed but did not send stays with its conversation; and on a hub for more than one person everyone sees only their own. **Reply** in Agents now, **Continue** on a finished quick task and **Jump to** lead to a conversation too, and when one cannot go on the page says why: **Start afresh** gives the agent the earlier messages, and **Go on elsewhere** does the same with another agent or computer. **Add files** puts pictures and files with a message in Talk, a quick task or board work, by button, paste or drop, up to 10 files, 10 MB each and 25 MB together, and board files are not saved into the project. An alert about an answer opens its conversation, and long or unusual text no longer holds up the hub while keys and passwords are taken out of the text. Run `python aihub.py update` on each computer for conversations that go on and for files (client aihub-1.93.0). See [`docs/releases/1.241.0.md`](docs/releases/1.241.0.md).

</details>

<details>
<summary><b>1.240.0</b>: widgets you press to open what is behind them, ready-made ones, limits, copies and cost, client unchanged (aihub-1.92.0)</summary>

<br>

**Widgets now take you to what they show.** A row opens its project, task, approval, computer, memory, skill, file or audit entry; a number, a bar or a part of a donut opens the rows it counts, with a button to the page they belong to; on a chart of days, pressing anywhere opens the nearest day; and the keyboard reaches all of it. **Build a widget** now offers eleven ready-made ones, such as Needs me, Failed calls this week, Cost per day and Board by status, to change and save, or start from Empty. A number can have **Warn at** and **Bad at**, for numbers that should stay low or high, and then shows a color, a mark and a word, while a number the hub did not count to the end says it does not know instead of guessing. **Duplicate** copies one of yours or a shared one beside the original. **Cost and tokens** adds up what your agents used, as a number, bars per day, a table or a chart by project, agent or model, showing only what you could read before. Quick tasks as a number counts the open ones among up to 200, and the Audit trail can be kept to the last days and counts up to 500 entries. Client unchanged (aihub-1.92.0); nothing needs updating on your computers. See [`docs/releases/1.240.0.md`](docs/releases/1.240.0.md).

</details>

<details>
<summary><b>1.239.0</b>: the board by hand: edit a task, order To do, select many and filter, client unchanged (aihub-1.92.0)</summary>

<br>

**The board can be worked by hand where you see it.** Open a task and press **Edit** for its title, detail, size, priority and what it waits for; if someone else changed it meanwhile, nothing is overwritten and you pick between the two versions, an item's priority can go to its waiting tasks, and every edit is in the history. While an agent is working on it, the change reaches the next run, or press **Save and restart**. **To do** shows the order the hub really hands tasks out in, with a Next mark on the first to go: drag a card by its ⠿ with a mouse, finger or pen, or use the keys or its menu, and it keeps that place while the others make room; a group moves as one, **Undo** takes a move back and **Reset** gives the order back to the hub. **Select** adds Set priority, Back to To do, Review again and Cancel, saying first what changes and what is left out, and takes a whole column or a run of cards with Shift. **Search** the board, or show only what needs you or is stuck, by project, agent, computer or priority, and save a filter as a named view with its own link; the hub's search and Jump to find board tasks too. Client unchanged (aihub-1.92.0); nothing needs updating on your computers. See [`docs/releases/1.239.0.md`](docs/releases/1.239.0.md).

</details>

<details>
<summary><b>1.238.0</b>: alerts that wait out an outage and routines that recover from a power cut, with client aihub-1.92.0</summary>

<br>

**An outage or a power cut no longer costs you an alert or a routine.** An alert a phone, computer or chat channel cannot take now waits and goes again by itself, also after the hub restarts; many at once arrive as one summary, and the Alerts page names one that still cannot be delivered. A place is only paused after days of failing or when its address no longer works, and the hub tells you, with **Try again**. A computer that lost power during a routine says so when it is back and the routine goes on; two skips in a row raise an alert, skips in a row show as one line with a count, and an offline computer no longer collects copies. A webhook event your receiver refuses three times is skipped, shown as missed, and the rest go through, and the cost ledger writes less. Run `python aihub.py update` on each computer for the part about power cuts (client aihub-1.92.0); nothing else needs updating. See [`docs/releases/1.238.0.md`](docs/releases/1.238.0.md).

</details>

<details>
<summary><b>1.237.0</b>: linked projects after a restore, replaced keys and the Git link keep what you set up, client unchanged (aihub-1.91.0)</summary>

<br>

**Shared projects, replaced keys and the Git link now keep what you set up and what you approved.** When the other hub of a shared project comes back from a backup, the link pauses instead of taking its older files over your newer ones: the panel lists what differs and you choose **Send our newer version** or **Take their version**, with your version kept in History if you take theirs. Replacing a computer's key carries its place on the board, the skills it follows, its checks, scheduled tests, secrets and rules to the new key, and a key replaced before this version is repaired once by itself after the update. **Ask before sending** to Git sends nothing beyond the revision you approved, so work saved while the hub is sending waits for your next yes, and names that differ only in capital letters stay in Git without stopping the link. A skill you delete and publish again reaches every computer that follows it. Client unchanged (aihub-1.91.0); nothing needs updating on your computers. See [`docs/releases/1.237.0.md`](docs/releases/1.237.0.md).

</details>

<details>
<summary><b>1.236.0</b>: pages you arrange by dragging and resizing their widgets, client unchanged (aihub-1.91.0)</summary>

<br>

**Arrange**, beside **Customize** on Home, Status and your own page, lets you drag a widget where you want it and pull its right edge, lower edge or corner to resize it, with a mouse, a finger or the keys, while the others make room and a dashed box shows where it lands. On Home the page's own panels (the work queue, decisions, recent projects and the rest) move as widgets too, in the Classic and in the Simpler look. Every change is saved at once for you alone; **Undo** takes back one step at a time, and **Put it all back** returns to the page as you found it. A widget with a height of its own scrolls inside and keeps your place when Home refreshes. A page keeps twelve columns, so a small window or a tablet shows halves and a phone one column in the same order, and a page nobody arranged looks and works as before. A widget you built on Home is now read again when Home refreshes instead of only once. On a hub for more than one person, an owner can press **Use the page as I arranged it** under **For everyone**, so people start with that layout, while anyone's own layout still wins. Client unchanged (aihub-1.91.0); nothing needs updating on your computers. See [`docs/releases/1.236.0.md`](docs/releases/1.236.0.md).

</details>

<details>
<summary><b>1.235.0</b>: folders without Git follow `.gitignore`, with client aihub-1.91.0</summary>

<br>

A project folder that is not a Git repository now follows its `.gitignore` files, in that folder and its subfolders, so the files your rules name stay on your computer instead of being shared. As in Git, a file the folder already shares keeps syncing and a file only the hub has is still fetched, so nothing is removed by a rule and a deploy that needs a built file still gets it. `push` names a file the first time it stays behind, `status` lists them all and also the files on the hub although a rule names them, and a line such as `!data/people.csv` in `.aihubignore` sends one anyway. `push --remove-ignored FILE` takes one off the hub while the copies on your computers stay. Run `python aihub.py update` on each computer to get this (client aihub-1.91.0); nothing changes on the hub itself. See [`docs/releases/1.235.0.md`](docs/releases/1.235.0.md).

</details>

<details>
<summary><b>1.234.0</b>: hidden instructions in the texts agents share are marked, and a marked skill can wait for your yes, client unchanged (aihub-1.90.0)</summary>

<br>

The hub now looks through the texts agents share (skills, memories, handoffs, plugins and project notes) for signs of a planted instruction: characters nobody sees, text hidden in a comment, an encoded message, a command that fetches something from the web and runs it, or one that sends keys or settings away. It marks a text where you read it and lists every one in Settings, Security, Agent security, Texts to look at with what is hidden made visible, and an agent that reads one through the hub is told to treat it as data and tell you first. By default nothing is refused or changed. An owner can switch on a hold so that a new skill or version sent by an agent or a computer waits for approval when it is marked or too large to look through, while the version in use stays. When you answer a mark with **It's fine**, the hub remembers it for that exact text. A look takes a quarter of a second at most, and a text too large to look through is named in the list without a mark. See [`docs/releases/1.234.0.md`](docs/releases/1.234.0.md).

</details>

<details>
<summary><b>1.233.0</b>: rules that act when something happens, client unchanged (aihub-1.90.0)</summary>

<br>

A project can now have rules that act when something happens: when a deploy, a check before going live or a routine fails, when board work needs you or finishes, when files you name change, or when nothing was saved for a while, the hub can add an item to the board, run one of your routines or send an alert. Each rule reads as one sentence, **Try it** shows the exact item or alert without starting anything, and the last 10 runs are listed with how they went. A rule runs once for each thing that happens, with a pause between runs and a daily limit, never on work a rule itself made, and turns itself off after three failures in a row and tells you. On a hub for more than one person, maintainers make rules for their projects on their own page and owners can keep rules that start work to themselves; agents can read rules but never make them. A new hub starts with no rules, so nothing changes until you make one. See [`docs/releases/1.233.0.md`](docs/releases/1.233.0.md).

</details>

<details>
<summary><b>1.232.0</b>: setting up and updating every kind of install, and a second computer, with client aihub-1.90.0</summary>

<br>

Setup and updates now work the same on every kind of install. **Add a computer** gives you the whole client as a ZIP, pointed at your hub with no key in it and with the line to type on Windows, macOS and Linux, so a new computer can be set up from the download. `python update.py apply` now also updates a hub with its own domain, one set up from the source and one without Docker, keeping your data and settings, checking that the new version starts and putting the old one back if it does not; a hub set up before this release says once how it runs, with `python update.py configure --kind domain` or `--kind host`. A hub without Docker can keep its settings in `~/.ai-hub/config.json`, so replacing its folder no longer loses them, and on Linux and macOS its data folder, database and backups are readable only by your user. A new guide shows an easy private HTTPS route to another computer; if agents there are refused because they use another name for your hub, you can add that name, and `aihub.py doctor` now says when that is why (run `aihub.py update` on a computer set up earlier to get it, as the client version number stays the same). Setup also reminds you to write down the recovery key. See [`docs/releases/1.232.0.md`](docs/releases/1.232.0.md).

</details>

<details>
<summary><b>1.231.0</b>: the portal keeps your place and says when something could not load, with the whole history and long lists, client unchanged (aihub-1.90.0)</summary>

<br>

The portal keeps your place: **Back** and **Forward** move between the pages, projects and tasks you visited, scrolled to where you left them, instead of leaving the hub, and tabs add no steps. **History** now reaches the first revision with **Show older revisions** and **Open revision**, quick tasks, handoffs, device tasks and a file's history say when they stop with **Show more**, and Projects has a name filter and a sort menu. A panel that could not load says so, keeps what it shows and offers **Retry**; a session that ends shows one "You are signed out" line with a **Sign in** button instead of a sign-in window that keeps returning. The Board leaves unchanged cards, your place and a press under way alone as it refreshes, a slow save no longer pulls you back to the page you left, and a role change asks who and where before it takes effect. See [`docs/releases/1.231.0.md`](docs/releases/1.231.0.md).

</details>

<details>
<summary><b>1.230.0</b>: syncing keeps ignored files, settles one conflict at a time and says when a save failed, with client aihub-1.90.0</summary>

<br>

Syncing on your computers no longer loses work quietly. A file you ignore on a computer is never overwritten or deleted, and adding one to `.aihubignore` stops sharing it without deleting the copies on the hub and your other computers. One conflicting file no longer holds up the rest: everything else is merged and saved, also when an agent finishes, and the file that needs you is settled with `sync --resolved`, `sync --mine` or `sync --theirs`, or on the clash screen. A hub put back from a backup is noticed before anything is touched, with `push --after-restore` and `pull --after-restore` to carry on, and renames now reach your other computers. Push and status name the files that are never synced, and why, so you know what stays on your computer. `aihub.py repair` rebuilds a damaged folder record without touching your files. A save that fails at the end of an agent's turn shows as **Not saved** on **Agents now** until a later save works, and is tried again by itself; finished jobs and answers survive an outage and are never run twice; Deploy again repeats its commands; and a long deploy no longer blocks quick tasks or handoffs. See [`docs/releases/1.230.0.md`](docs/releases/1.230.0.md).

</details>

<details>
<summary><b>1.229.0</b>: memories keep their history, deleted ones can be brought back, and a save in the portal no longer overwrites someone else's change, client unchanged (aihub-1.89.0)</summary>

<br>

A memory that is saved over or deleted can be brought back: open a memory's **History** to see what it said before, who wrote it, who replaced it and when, and what changed, then **Restore** a version, and the text it replaces is kept too. **Recently deleted**, beside Memories, lists what was deleted in the last 30 days, by you or anyone else, with Restore. Saving a memory that changed after you opened it no longer overwrites the other text: nothing you typed is lost, and you pick **Save mine anyway** or **Use theirs**. Project memories also show who saved them last. See [`docs/releases/1.229.0.md`](docs/releases/1.229.0.md).

</details>

<details>
<summary><b>1.228.0</b>: one failure no longer stops the rest, and failing background jobs show on Status, client unchanged (aihub-1.89.0)</summary>

<br>

A bad answer from an agent, a failing background job, a half-written backup or a full disk no longer holds up the rest of the hub. A task the board cannot use goes to **Needs you** with a plain reason while the other tasks keep moving; a leader's work is asked again after a restart; and tasks waiting for a cancelled or deleted task no longer wait for ever. A background job that keeps failing shows on **Status** and sends an alert, which clears when it works again; a full disk now says so instead of "Database busy"; a killed backup no longer leaves its half-written file behind; and a kept clash keeps each file its agent did not save again. See [`docs/releases/1.228.0.md`](docs/releases/1.228.0.md).

</details>

<details>
<summary><b>1.227.0</b>: What's new whenever you want it, settings in Jump to, and fixes from a look at the portal, client unchanged (aihub-1.89.0)</summary>

<br>

**What's new** is now in the Settings menu, just above Help, and at the foot of Help, so the notes of the version you run are always a press away. **Jump to** (Ctrl or Cmd and K) finds Settings panels by the words you would use in **Find a setting** and puts pages, actions and settings above projects and skills when they match as well, so "infra" reaches Infrastructure settings. Each computer's id on **Connect devices, Computers** has a **Copy** button beside it. From a look around the portal in a real browser, the small tips on figure tiles stay clear of the figures they explain, a pressed menu entry or tab drops its tip, **Dates, times and money** stands in even rows, buttons that looked like plain text have an outline, and **Add a provider** steps aside while its form is open. See [`docs/releases/1.227.0.md`](docs/releases/1.227.0.md).

</details>

<details>
<summary><b>1.226.0</b>: every yes or no question is a pop-up that says what it does, client unchanged (aihub-1.89.0)</summary>

<br>

Every yes or no question is now a pop-up of the portal rather than the browser's plain box: a title that says what is about to happen, the explanation under it, and a button named for the act instead of OK. **Cancel this task?** offers **Cancel task** and **Keep it**, and **Remove this task?** offers **Remove task**. Where a yes stops an agent, removes or deletes something, skips a safeguard or cannot be taken back, the button is red and the keyboard starts on the safe answer, so a stray Enter changes nothing. Long reasons from the hub stay readable as the text of the question, and the same questions work in a task's panel beside the board and in the Work Log tools. The page no longer freezes while a question is open, and nothing is sent until you answer. See [`docs/releases/1.226.0.md`](docs/releases/1.226.0.md).

</details>

<details>
<summary><b>1.160.0 to 1.225.0</b>: the Work Log's tools for tests, releases and recovery, a portal you can shape, and quality-of-life work across the whole hub (client aihub-1.81.0 to aihub-1.89.0)</summary>

<br>

Each version has its own notes in [`docs/releases/`](docs/releases/).

- **1.160.0 to 1.162.0, steadier work.** Work holds the disk it needs on a computer, and "1.5 CPUs" is read as 2 rather than 5. The project start page keeps one line per piece of work, notes with an open question stay out of the archive, and a one-press recovery drill shows the board carrying a task through a lost computer.
- **1.163.0 to 1.166.0, what done means and safe moves.** A task lists its acceptance criteria and can be run as a preview before you approve it; evaluations compare agents, models, instructions and skills on finished tasks; a stage computer can try each release first, watch it after it goes live and roll back only to a version known to fit; an installation check says what another computer needs and rehearses it without changing anything.
- **1.167.0 and 1.168.0, scheduled tests and proven repairs.** A project's tests run on a schedule on an always-on computer, also on days without saves; a failure gets a repair proved on that revision before you can approve it.
- **1.169.0 to 1.172.0, finding and following the work.** Similar results sit under every search, a project graph shows what a change reaches with the evidence for each step, a handoff can carry the agent's conversation to the next computer, and a live demonstration catches and repairs a regression from start to finish.
- **1.173.0 to 1.175.0, what work costs and what runs by itself.** A cost ledger keeps estimates, holds and real spend apart; one page per decision gathers risk, evidence and cost, also on a phone; and a per-project policy says what may be handed out, merged and deployed by itself, with a time window, caps and one-press stop.
- **1.176.0 to 1.179.0, order and agreements.** A scheduled test can name the save that broke it; an API change names the projects it breaks before you approve it; a fair queue gives projects turns and keeps room for what you asked for; and decisions for agents carry their evidence, owner and expiry.
- **1.180.0 to 1.184.0, moving and checking work.** A project's whole setup can travel to another hub as one file; proposed routing rules can be replayed before you adopt them; a support bundle gathers one redacted file for a bug report; a merge queue catches changes that pass alone but break together; and a failure can be reproduced on another computer with exactly its inputs.
- **1.185.0 to 1.190.0, taking over and coming back.** Step into an agent's task, fix it and hand it back; give each piece of work its own test data and services; plan and rehearse a release across projects; see an outage across services as one incident; catch where a project or computer has drifted from what you set; and set how fast each project must come back and how much work it may lose.
- **1.191.0 to 1.194.1, more places for the work.** Your GPU computers can share their local models; a partner hub can take one job on approved files; a plugin can be checked and tried in a test hub before you install or update it; a desktop can queue offline drafts and settle them on reconnect; and the Board and Home got their first layout fixes.
- **1.195.0 to 1.210.2, the portal reads at a glance.** The Board opens as cards or a list and puts a task beside it; Home has a simpler form to try; a practice project shows the hub before you set anything up; Tools on a project reach its tests, changes, graph and automation; Settings can be searched in plain words; a review page says what you are deciding before the evidence; Escape, focus, undo and "waiting to confirm" work the way you expect; and a shorter menu and Settings by area are there to try. A quality-of-life pass fixed messages behind pop-ups, contrast, screen readers, phones, printing and lost typing.
- **1.211.0 to 1.215.0, fewer grey boxes.** The portal's own questions replace the browser's text and result boxes, step by step; a one-person hub keeps team settings out of the way and a team hub separates yours from everyone's; a task opens beside the board on a wide window and tablets get a narrower menu; four kinds of delete offer Undo; and Memories can be sorted, renamed, moved, exported and imported a screen at a time.
- **1.216.0 to 1.220.0, your own settings and faster answers.** Docker workers can use any OpenAI-compatible provider you add; each person chooses how dates, times and money are written; a project can be renamed and its description edited; dropping, pasting or uploading files shows the whole list before anything is sent; and "?" lists every keyboard shortcut, with a few new ones.
- **1.221.0 to 1.225.0, a calmer portal.** One banner replaces a pile of connection errors and recovers by itself; the browser tab counts what waits for you and keeps recent messages; Copy buttons and a link to the page are where you need them; a small card shows what changed after an update; and the hub explains its own words in place, with its guides readable inside the portal.

</details>

<details>
<summary><b>1.159.0</b>: deploys that finish on time, step by step on Home, client unchanged (aihub-1.80.0)</summary>

<br>

The tests a saved revision must pass before it goes live now run several at once, so the whole suite finishes in a fraction of the time and a save no longer waits at the edge of the deploy's time limit. **Home** gained a **Deploys** panel: each project that deploys to a home computer shows its latest revision as saved, pulled, tested and live, with the step that failed, so a deploy that stops tells you where. A save that changes only Markdown pages goes live without a rebuild or restart once its links check out, and a run that cannot finish stops with a reason that says what never ran. See [`docs/releases/1.159.0.md`](docs/releases/1.159.0.md).

</details>

<details>
<summary><b>1.158.0</b>: set a project up from a template, preview every change and roll it back, client aihub-1.80.0</summary>

<br>

A project's Settings tab, **Template**, now sets it up for a kind of work in one step: a web app, an API, a mobile app, research or infrastructure. A template brings the checks a save must pass before it goes live, the rules for where its work may run, and its Docker environment with the internet allow list. **Preview** lists every change, what it was and what it becomes, marks anything that loosens a limit, and says what is skipped and why; **Apply** makes exactly those changes and puts every setting back if one fails. Keep a project's own setup as a template, paste one from another hub or export it as JSON, and **Roll back** puts back the settings from just before an apply, and undoes any change made by hand to them since. Only owners can use templates, and Apply and Roll back ask you to sign in again. Templates never hold keys or passwords and can only tighten routing, never loosen it. See [`docs/releases/1.158.0.md`](docs/releases/1.158.0.md).

</details>

<details>
<summary><b>1.153.0 to 1.157.0</b>: deploys into Docker stacks, checked claims, the Work Log with replay and capacity, recipe flows, impact links and a hub assistant (client aihub-1.78.0 to aihub-1.80.0)</summary>

<br>

Each version has its own notes in [`docs/releases/`](docs/releases/).

A board deploy used to need a home computer set up by hand first. Since 1.153.0, a computer whose owner runs `aihub.py deploys docker on` offers its Docker Compose stacks, and **Settings, Tasks and board, Deploy targets** (or **Deploy to** in the board's Add box, with "Request deployment after completion" ticked) picks a new stack of the project's own or an existing one to join. The computer checks the project's compose file before anything starts and refuses privileged containers, the host's namespaces, added capabilities, devices and anything read from outside the project's folder. Setup starts nothing: the next sync runs `docker compose up --build --wait` for the project's own services and puts the previous images back if the start fails. 1.153.1 gives the OpenCode worker image Python 3.12 and 3.13 for uv, so projects that need them sync.

- **1.153.2, a deploy leaves the project ready.** Project files are readable to the images it builds, containers it moves out of an earlier stack are started again, an optional readiness check runs after each start, and the services' last log lines are shown when a start or check fails.
- **1.154.0, claims checked against evidence.** Finished board work lists what its agent said it did (files, tests, revisions, a deploy) beside what the hub itself holds, and a claim that does not match goes to review with the difference. A deploy of a save made in parts waits for the final part; a worker that still checks in but prints nothing gets a warning; and after a failed deploy, putting the earlier version back is checked and reported.
- **1.155.0, the Work Log.** Open a task's whole history: every attempt with its agent, model and computer, each save, the claim checks, review, fixes, approvals, deployment and recovery, with its outcome kept apart from where it is deployed. Search board work, save filters and export it, see a daily list, how each model or computer is doing, a project's health before work goes out, failure causes that stop after a few tries, and route recommendations from past work.
- **1.156.0, replay and capacity.** Replay a task from its original revision with the same instructions, files and checks; retry it from a revision it saved; or compare two or three agents on it, each in an isolated preview that expires and never deploys. Ask for a regression test from a task that went wrong. The board gives work only to a computer with the CPUs, memory, GPU and disk it needs, and keeps small tasks moving when one is busy.
- **1.157.0, flows, links and the hub assistant.** A recipe can carry a visual flow of board tasks with conditions on changed files, approval steps, deploy steps and recovery steps. Keep requirements, decisions, defects and releases in a project's impact map, linked to the files and changes behind them, and see every project's open items at once. Ask the hub plain questions about your work and get answers from its records, with any suggested action shown as a preview until you press it.

Update each computer with `python aihub.py update`. See [`docs/releases/1.153.0.md`](docs/releases/1.153.0.md), [`docs/releases/1.154.0.md`](docs/releases/1.154.0.md), [`docs/releases/1.155.0.md`](docs/releases/1.155.0.md), [`docs/releases/1.156.0.md`](docs/releases/1.156.0.md) and [`docs/releases/1.157.0.md`](docs/releases/1.157.0.md).

</details>

<details>
<summary><b>1.140.0 to 1.152.0</b>: Setup and routing with local AI, rules for where work goes, automation recipes, portable profiles, a board that shows who has the work, and faster, steadier Docker workers (client aihub-1.70.0 to aihub-1.77.0)</summary>

<br>

Each version has its own notes in [`docs/releases/`](docs/releases/).

- **1.140.0 to 1.140.2, worker sign-in and fallbacks.** Board workers get a Codex sign-in of their own, made with a device code (aihub-1.70.0); a provider's rate limit moves them down the fallback chain at once; **Move to review** works while an advisory review runs.
- **1.141.0, who has the work.** Each open card shows its step, who took it and its last check-in; warnings when nobody takes sent work or an agent goes quiet; finished work reaches Review within seconds.
- **1.142.0, Setup and routing.** A read-only screen of your computers, their agents and models, and where each kind of work would go.
- **1.143.0, 1.146.0 and 1.148.0, Docker workers.** They resume on the model that last worked (aihub-1.71.0), pick up a new hub version as soon as their last task ends (aihub-1.74.0), and can time their starts and be given a start budget (aihub-1.76.0).
- **1.144.0, 1.145.0 and 1.147.0, local AI.** Computers report their GPUs and model services when you allow it (aihub-1.72.0); test a found model and see which model sizes suit each computer (aihub-1.73.0); get a model into a computer's own Ollama after you confirm, with limits per computer (aihub-1.75.0).
- **1.149.0, rules for where work goes.** Keep data off cloud services, limit computers and cap a day's use, for the hub or one project, with a dry run.
- **1.150.0, automation recipes.** Routines do set jobs on a project: status, summaries, README and release notes proposals, failed-check summaries, duplicate board tasks.
- **1.151.0, profiles.** Save how your hub is set up as one file, load it on another hub and roll it back.
- **1.152.0, patches that fit.** A worker's patch made from the wrong starting point no longer sends a board task round and round (aihub-1.77.0).

</details>

<details>
<summary><b>1.114.0 to 1.139.0</b>: the weekly digest, a key for each agent, share links, board fail-over, compliance evidence and audit tools, watching and steering board tasks, a file editor, OpenCode, Codex and Claude Code workers, and more (client aihub-1.55.0 to aihub-1.68.0)</summary>

<br>

Each version has its own notes in [`docs/releases/`](docs/releases/).

- **1.114.0, weekly digest.** Status shows the last seven days of agent work, what looks stuck and what needs you, and a counts-only alert goes out weekly (also the `digest.weekly` webhook).
- **1.115.0, a key for each agent.** Agents sign in under their computer's key (client aihub-1.56.0); your account is set up whole at creation; sign-in and passkeys moved into Settings, Your account; long Settings sections open in parts. 1.115.1 reshaped the client into readable parts (aihub-1.57.0).
- **1.116.0, share links.** Read-only links to one project for someone with no way into the hub; off until an owner turns them on.
- **1.117.0, board fail-over.** When the agents meant for a job are out of usage, offline or have tried it, another takes it, and a task waits for the first usage reset instead of needing you.
- **1.118.0, compliance evidence.** A report of what the hub's own records show for SOC 2 and FedRAMP High; evidence, never a claim of compliance.
- **1.119.0, lessons from reviews.** Fixes that reviews keep asking for are offered back as memories or skill lines for you to keep or drop.
- **1.120.0 to 1.122.0, steadier board work you can see.** OpenCode workers fall back to another model when a provider fails (aihub-1.58.0); UI reviews see before and after pictures of the pages a task changed (aihub-1.59.0); **Watch and steer** shows a running task live and lets you send a note, pause or take over (aihub-1.60.0).
- **1.123.0 and 1.124.0, start pages and impact map.** Each project's AI_CONTEXT.md keeps a "Where the work stands" part up to date; a change in one project flags the projects that use it.
- **1.125.0, try-it demo hub.** A hub anyone can open without a key, reset every night.
- **1.126.0 to 1.129.0, evidence and control.** Detection rules open cases to review; a chained, encrypted flight recorder of what agents did; a signed record for every save (aihub-1.61.0); policy as code exports and loads the hub's rules as one checked file.
- **1.130.0 to 1.132.0, OpenCode and search.** A fuller worker image with a safe rebuild (aihub-1.63.0); your own OpenCode config for board workers with key files kept in versions (aihub-1.64.0); optional search by meaning.
- **1.133.0 and 1.134.0, editing and review.** Edit files in the portal with a diff before saving; **Move to review** when you choose, or skip review per task, item or project (aihub-1.65.0).
- **1.135.0, hosted mode.** Off by default: one control service runs a separate hub for each team.
- **1.136.0 and 1.137.0, Docker workers.** They update themselves after a deploy and test an OpenCode config before use (aihub-1.66.0); board tasks can run Codex on your ChatGPT plan or Claude Code on your Claude plan in the same worker (aihub-1.67.0).
- **1.138.0, marketplace.** Between hubs, off by default, signed, read before you install.
- **1.139.0, one fallback chain.** Board workers try the next provider in the order you set, Codex and Claude Code included (aihub-1.68.0).

</details>

<details>
<summary><b>1.113.0</b>: plugins can collect data about the hub's work, each kind approved by you and read with a key that opens nothing else, client unchanged (aihub-1.55.0)</summary>

<br>

A plugin can now ask to **read what happens on the hub**: which agents are working and what each says it is doing, board tasks at each stage with who works on and reviews them, what agents and reviewers answered, what waits on you, and hand-offs. Each kind is its own permission you tick when you turn the plugin on, and its row says in the plugin's own words what it does with the data. In the plugin's **Settings** you pick the projects it may read (none until you do). **Make a read key** gives the collecting program a key that reads only what you approved, only while the plugin is on, and opens nothing else on the hub; making one asks for a fresh sign-in, **Preview data** shows what it would read, and **Remove key** ends it at once. Secret-looking text is removed and long text cut before a plugin reads it. A sample collector that saves what it reads to JSON Lines files is in `docs/plugin-example/collector` ([`docs/plugins.md`](docs/plugins.md)).

</details>

<details>
<summary><b>1.112.0</b>: change a project's settings while board work is out, and every board column folds, client unchanged (aihub-1.55.0)</summary>

<br>

Settings no longer have to wait for the board to go quiet. Change a project's Docker environment, its internet list, the Docker defaults or the board settings that shape prompts (use tools, UI review, skill hints) and work handed out after that gets the new settings, as does work that is retried, resumed or restarted; work offered but not yet taken goes back to To do and is offered again. Work already running keeps what it started with, its card says the settings changed, and its pop-up has **Restart with current settings** (which discards the run so far). Underway, Review and Needs you now fold by item like To do, with a group's tasks in one box ([`docs/agent-board.md`](docs/agent-board.md)). 1.111.1 makes the desktop apps build, and their alerts now work on a hub reached without a proxy in front; 1.111.2 fixes the GitHub job that builds the apps after each release, and apps for an earlier release can be added by hand from the Desktop apps workflow.

</details>

<details>
<summary><b>1.111.0</b>: desktop apps for Windows, macOS and Linux (Flatpak too), with a tray menu and the hub's alerts as the computer's own notifications, client unchanged (aihub-1.55.0)</summary>

<br>

Each release now carries **desktop apps**: a Windows installer, one Mac app for Intel and Apple chips, and for Linux a .deb, an AppImage and a Flatpak that runs on Arch, Debian, Fedora and the rest. The app opens your own hub in a window of its own (you sign in on the hub's page as usual), keeps a tray icon with the Board, Approvals and Alert settings a click away, can start when you sign in, and keeps running in the tray when its window is closed. In the app, Alerts offers **Get alerts in this app**: it gets the same choices and quiet hours as a phone and shows them as the computer's own notifications, fetched with a token only the app holds, which opens nothing else on the hub. With an updater key in the repository's settings the apps update themselves from the release. A new GitHub workflow builds them after each release and adds them to it with checksums ([`docs/desktop-apps.md`](docs/desktop-apps.md)).

</details>

<details>
<summary><b>1.110.0</b>: board reviews read the code and check the UI, workers get your skills, and Docker workers can reach the sites you allow, client aihub-1.55.0</summary>

<br>

The board's reviewer now looks at what a task changed, not only at the agent's answer, and names the file and line in each fix it asks for. When the work looks like UI work, it also checks that the UI looks finished, works at phone and desktop widths, has loading, empty and error states and can be used by keyboard, against the UI skills in your skill store (their core rules go into the review prompt, so a leader without hub tools has them too). Each work prompt names the skills from your store that may fit, and OpenCode workers in Docker get a read-only copy of the whole skill store. Both are board settings, on by default. Docker workers stay offline unless you allow sites: a project's **Settings, Internet for Docker workers** lets its owner choose the sites OpenCode work may reach over HTTPS (npm and PyPI are ticked by default; GitHub, Go, Maven and Rust crates can be added, any removed, and others added by name), the gateway blocks everything else, and a worker's result names any site it was refused. Run `aihub.py update` on computers that run Docker workers, copy the new `deploy/opencode` files and rebuild the worker image, which now also has Python 3 ([`docs/agent-board.md`](docs/agent-board.md), [`deploy/opencode/README.md`](deploy/opencode/README.md)).

</details>

<details>
<summary><b>1.109.0</b>: alerts on your phone are easier to live with: ready-made choices, quiet hours and a tap that opens the right page, client unchanged (aihub-1.54.4)</summary>

<br>

Each phone, computer or chat channel in **Alerts and notifications** has an **Alerts** list (Only what needs me, What needs me and problems, Everything, or Security only) that sets the boxes below it in one step; people get the same list for their own phones on their own page. A phone or computer can have **quiet hours** in its own clock, such as 22:00 to 07:00: alerts then arrive without a sound or buzz, while admin alerts still sound. Tapping an alert opens the place where you act on it (the Board, Approvals, the failed deploy's project, or Status), and an open hub moves there instead of opening a second window. "A task on the agent board needs you" and "An item on the agent board is done" are now separate choices (places that had board alerts keep both), the same alert twice replaces the first, alerts that need you are sent as urgent, and Android shows the hub's shape in the status bar. No separate phone app is needed: the installed portal already gets these alerts on Android and iPhone ([`docs/phone-alerts.md`](docs/phone-alerts.md)).

</details>

<details>
<summary><b>1.108.0</b>: task groups for tasks that belong together, Pause and Resume for To do, and a To do column that folds by item, client unchanged (aihub-1.54.4)</summary>

<br>

Tasks of one item that share a **group** name now go to one agent as one prompt: it does them in order in one copy of the project and saves once at the end, so they never read and write a shared copy or clash with each other. The board's leader names a group when it breaks an item down (for tasks that change the same files, or are steps of one change), and you can set or clear a task's group in its pop-up while it is still in To do and nothing of its group has gone out. The group goes out when everything it waits on outside the group is done, a big task in it sends the whole group to a strong agent, and the other tasks of the item still run side by side. **Pause** in a task's pop-up keeps a To do task from going out until you press **Resume**; pausing an item holds all of its tasks, a group waits while any member is paused, and work already out finishes first. When To do holds more than six cards, tasks of more than one item or any group, it folds by item: each fold says how many tasks it holds and how many wait or are paused, a group's tasks sit in one box and **Show more** opens a long fold. Agents with the hub's tools see `paused` and `group` on each task. Not tried yet with a real leader naming groups, a real OpenCode run of a group or the folds in a real browser.

</details>

<details>
<summary><b>1.107.0</b>: one account for all your keys, and your look and views follow you between devices; steadier board work, client aihub-1.54.4</summary>

<br>

**Settings, General, Your account** lists every key on your account, computers and connected apps apart, with its last use and a **Rename** button; on a hub for more than one person each person has their own list, on their own page. Theme, colours, texture, see-through panels, motion, pinned projects and their order, how files, Markdown and diffs show and the last Settings tab now sync across your devices while the account's sync is on (the default; the newest change wins). A new browser takes the account's look instead of overwriting it; **Use this browser's look everywhere** does the opposite, **Stop syncing** keeps each browser as it is and **Clear and stop syncing** also forgets what the hub kept. Owners of a hub for more than one person choose whether people's choices may sync and how many keys each person may add (no limit by default); past the limit new keys, computer approvals and app connections are refused with a reason. Agents see which account their key belongs to with the `account_mine` tool. 1.106.1 makes board tasks that run side by side in a Docker project dependable: each review reads the project as it was when that task's change was made, a clash on shared notes no longer throws the run away, finished work is kept when OpenCode asks for a permission at the end, and the next try is told why the last one failed (client aihub-1.54.4).

</details>

<details>
<summary><b>1.106.0</b>: a new hub can start from a saved backup of another hub, client unchanged (aihub-1.54.3)</summary>

<br>

A new hub's setup page now asks how you want to start: **Start fresh**, or **Start from a saved backup**. Choose a backup the old hub made (plain or encrypted) and enter its recovery key; the file goes up in 8 MiB parts that survive a dropped connection, the hub runs the full restore test and shows what the backup holds, then restarts with it as its database: projects and history, people and keys, skills, memories, settings and the board. The recovery key wraps the old hub's data key again under the new hub's web token, and opens the carried key to sealed chat and webhook secrets when the old hub's backups carried it. You can keep the old sign-in or make a new one (passkeys only work at the address they were made for). A hub with projects or keys of its own is never replaced, and the replaced empty database is kept in `<data>/start-from/`. `python -m hubstore.start_from stage FILE` does the same from a command line. Not tried yet on a real install or with a large real hub. See [`docs/start-from-backup.md`](docs/start-from-backup.md) and [`docs/releases/1.106.0.md`](docs/releases/1.106.0.md).

</details>

<details>
<summary><b>1.105.0</b>: board work in Docker projects merges by itself after its review, and several OpenCode tasks run at once, client aihub-1.54.3</summary>

<br>

When an OpenCode worker in a Docker project finishes a task and its review has run, the board now lands the change in the project by itself (recorded as decided by the board), the task moves on and the tasks waiting on it start. A change that no longer applies cleanly waits in Approvals or on the clash screen with the reason, and deploying still asks for your yes; turn **Merge each task's work into the project by itself** off in the board's settings to approve each change by hand. A computer that runs the OpenCode stack can take up to three Docker tasks at once, each in its own containers (**OpenCode containers one computer may run at once**, 1 to 10); the board's own limit on tasks out at once still holds, and more at once spends provider requests faster. 1.104.4 to 1.104.10 make that work dependable: workers are told their container has no internet and which files the hub never keeps, and keep to their own task; a task that used up its provider requests for one attempt, or that failed on every agent that could take it, ends in **Needs you** with the reason instead of waiting with nobody. With client aihub-1.54.3 (`python3 aihub.py update`) a run stopped at its time limit says so, a failed run keeps its output in `failed-run/` in the task folder on that computer, and a failed advisory review no longer throws away the worker's finished change. See [`docs/agent-board.md`](docs/agent-board.md) and [`docs/releases/1.105.0.md`](docs/releases/1.105.0.md).

</details>

<details>
<summary><b>1.104.0</b>: full backups you can check, and copies a computer keeps by itself, client aihub-1.54.0</summary>

<br>

Every backup now carries a label: the hub version that made it, when, counts of projects, revisions, stored files, people, keys, skills and memories, whether it is encrypted and the recovery key's id (never the key). **Settings, Data, Off-disk copies** shows it for each kept backup. The hub runs a **full restore test** on its newest backup every 7 days (0 turns it off) and when you press **Test now**: the copy opens on its own, its counts match its label, every file of each project's newest revision is in it and a sample of stored files matches its checksum. A failed test is an alert, and the off-disk restore drill runs the same test. `python3 deploy/verify_backup.py COPY --full` runs it on any computer without a hub. Client aihub-1.54.0 (`python3 aihub.py update`) adds `aihub.py backups auto --dest FOLDER`, which has the computer you picked for off-disk copies fetch each new copy about every 15 minutes, keep the newest 7 and re-hash them every 7 days; `backups status` and `backups check` show and re-check them, and the hub shows how many copies are kept there and alerts if one stops matching. Optional, off by default: **Encrypted backups carry the key to the hub's sealed secrets**, so a new hub started from a backup needs no secrets entered again. On a hub for more than one person only the owner's own computers can hold whole-hub copies, and `AI_BACKUP_COPY_DIRS` offers a folder on another disk or a mounted share. Not tried yet on a real computer fetching by itself, a real network share or a large real hub. See [`docs/full-backups.md`](docs/full-backups.md) and [`docs/releases/1.104.0.md`](docs/releases/1.104.0.md).

The board's leader work also changed in 1.104.1 to 1.104.3 (no client update): a Docker project's item is no longer left waiting when its leader's agent is on no Docker-ready computer, the leader plans and reviews on a computer's own Claude or Codex and only the work goes to Docker, and a leader set to a full model name such as Claude-Opus-5-5 now matches Claude Code's short names, with the board saying why a computer was passed over.

</details>

<details>
<summary><b>1.103.0</b>: a file explorer, Markdown previews, and optional recovery for interrupted board work, client aihub-1.53.0</summary>

<br>

The **Projects** page and each project's **Files** tab have **List** and **Explorer** chips. List keeps what you had. Explorer shows every project as a folder (on the Projects page) or a project's folders first with their file counts and sizes (on the Files tab), with breadcrumbs, an Up row, arrow keys, a filter for the folder you are in and everything under it, sorting by name, size or type, and a preview pane. Home has a **File explorer** button that opens it, and your choice is kept in the browser. **Ask to trim files** sends a request to the board asking the leader to propose which files to merge or remove, for a whole project or the folder you are in; nothing goes until you approve the plan, and the removal guard still applies. `.md` files now preview rendered (headings, lists, tables, code, links, images from the same project) with a **Source** button; raw HTML stays text and only http, https and mailto links open. Home also gained a form to continue a project, and the widgets moved onto it. Client aihub-1.53.0 (`python3 aihub.py update`) adds `push --only` to save chosen files and keep other local edits for later, detects which CLI session an agent runs in (`--agent`), and queues one snapshot while offline and resends it on reconnect. Opt-in, off by default: Docker development environments and OpenCode project workers (see [`deploy/opencode/README.md`](deploy/opencode/README.md)), recovery of interrupted board work through leases, and board-completion approval before a project's sync is deployed. Not tried yet in a real browser or on a live Docker host. See [`docs/releases/1.103.0.md`](docs/releases/1.103.0.md).

</details>

<details>
<summary><b>1.102.0</b>: encryption for stored secrets and backups, warnings and optional blocking for keys sent over plain HTTP, client aihub-1.40.1</summary>

<br>

**Settings, Security, Encryption** shows what the hub keeps encrypted, whether its data folder sits on an encrypted disk, and any computer whose key reached the hub over plain HTTP. One data key, wrapped under the web token and under the recovery key you write down (the off-disk copies' key), encrypts the portal's authenticator secret, the push sender key and the hub's copy of the recovery key, so a replaced web token never locks you out: `python -m hubstore.atrest unlock` wraps it again. Scheduled backups are encrypted with the recovery key (`.sqlite3.aihb`) when encryption is on, the recovery key is recorded as written down and **Encrypt new backups** is on (its default); until the key is recorded they stay plain. Restores and off-disk copies open encrypted backups by themselves; the home deploy script's database backups are encrypted too, and `deploy/encrypt_deploy_backups.py` encrypts older ones. A key sent over plain HTTP brings a warning by default, and the hub can optionally turn such keys away; HSTS and syslog over TLS are opt-in. New hubs start with encryption on; a hub in use before keeps it off until you turn it on, and before going back to an older hub run `python -m hubstore.atrest off`. Computers and connected apps need no change for it. Client aihub-1.40.1 (`python aihub.py update`) has unattended Claude Code runs reach the hub through the computer's own AI Hub MCP server instead of a claude.ai account connector the task's rules do not allow, so board workers are no longer refused. See [`docs/encryption.md`](docs/encryption.md).

</details>

<details>
<summary><b>1.101.0</b>: share a project with another hub</summary>

<br>

Two separate hubs can keep one project in step, both ways. In the project's **Settings** tab, **Share with another hub** makes a key limited to that project (read-only when the other hub may only receive) inside a share code shown once; the other hub pastes the code into one of its projects to link it. The linked hub then compares both sides with what they last agreed on, brings the other hub's changes in as one revision and sends its own as one save there. Changes on different lines merge; the same lines changed on both sides pause the link until the owner keeps one side, unless the link says which side wins. The sharing hub's own rules apply to what comes in, and the linked hub can review incoming changes in **Approvals**, hold deploys for a yes and keep chosen paths from crossing; private files (keys, `.env`, databases, archives, client files) never cross. Sharing, linking and settling need a fresh sign-in. Not tried yet between hubs on different machines. See [`docs/peer-hubs.md`](docs/peer-hubs.md).

</details>

<details>
<summary><b>1.100.0</b>: plugins, with the Agent Kit as the first one, client aihub-1.40.0</summary>

Plugins add widgets, agents and repeating board jobs without changing the hub's code. Find them in **Settings, Plugins**: install one from a `plugin.json`, a ZIP or a GitHub repository's latest release, and **Check** it first to read its agents' and jobs' whole text and the permissions it needs. It installs off. **Turn on** asks you to approve each permission, and it works only with all of them. Its widgets join the widget section, its agents send work to the board, and its jobs run at most once an hour in the projects you pick, skipping a run while the last is still open. Security admins may turn plugins off, and one switch turns every plugin off. Updates come from GitHub releases: on a one-person hub, one that needs nothing new goes in by itself, and anything new waits for you. Your settings and people's layouts are kept. The Agent Kit is now a plugin that comes with the hub: after `python3 aihub.py update` to aihub-1.40.0, a computer gets the kit files from the hub release, checked against their hashes. A hub or computer that already used a kit project keeps it. Plugins from others can't put files on computers or show HTML. A sample is in `docs/plugin-example/plugin.json`. Not tried yet on a real hub. Since 1.113.0 a plugin can also **collect data**: which agents are working, board tasks at each stage with the agents' and reviewers' answers, what needs you, and hand-offs. You tick each kind it reads, pick the projects, and give its program a read key that opens nothing else (`docs/plugin-example/collector` is a sample). See [`docs/plugins.md`](docs/plugins.md).
</details>

<details>
<summary><b>1.99.0</b>: secrets stay on computers, client aihub-1.39.0</summary>

<br>

A project's **Settings** tab, **Secrets on computers**, lists the names of the keys and passwords its runs need (such as `OPENAI_API_KEY`), narrowed if you like to some computers, agents or kinds of run, or marked required. Each computer keeps the values in its own keychain (`python aihub.py secrets set NAME`, or `--from file|env|command|stored`) and fills them in as environment variables for tasks, board work, unattended handoffs, deploys, actions and checks, and for `aihub.py secrets run -- COMMAND`; the hub only learns which computers have each name. What comes back has each value replaced by `[secret NAME]`, and `aihub.py push` refuses a file that holds one. Names for every project are in **Settings, Security**. The hub also seals the secrets it must keep: alert webhook addresses, the audit trail forward header, team sign-in client secrets and S3 bucket secrets. See [`docs/secrets.md`](docs/secrets.md).

</details>

<details>
<summary><b>1.98.0</b>: board work waits for your answer on folders outside its own (applied for Claude Code)</summary>

<br>

Board work runs in its own task folder, and it can now ask for a folder outside it, for example to publish a site into its web root. The hub waits for your decision whichever agent does the work, but only Claude Code with client aihub-1.38.0 gets folder permissions from it; Codex and OpenCode keep the permissions set on each computer. A worker ends its answer with `NEED FOLDER: /absolute/path | read or write | why` (the leader can name folders on a task too); the task goes back to **To do** and waits until you **Allow** or **Decline** each folder, in **Approvals** or on the task's pop-up, then carries on where it stopped; a declined folder does not stop it: the task goes on without that folder and is told not to ask again. **Allow a folder** on a pop-up gives one before anyone asks, and on an item it holds for all its tasks. The root, system folders, a home folder as a whole, folders that hold keys and the client's own folder are never allowed, and reviews and breakdowns get every folder read only. This replaces the wait on tools from 1.87.0: the tools a leader names join the project's list at once, and turning **Use tools** off (Board settings, on by default, with a box in **Add to the board** and a choice on each pop-up) withholds the project's tools from the board, an item or a task, which then works with its own folder, the folders you allowed and the hub's own tools. After `python3 aihub.py update`, Claude Code may read, or read and change, exactly the allowed folders; an allow or a decline here does not change what Codex and OpenCode can reach. Since client aihub-1.37.2 every task's folder also allows the hub's own MCP tools, unless that computer opted out with the Agent Kit's `--no-allow-hub-tools`, so unattended Claude Code workers can read and save their project, and 1.97.1 lets a task addressed to one app on a computer be run by hand from another app there (`aihub.py task run --id`). See [`docs/agent-board.md`](docs/agent-board.md).

</details>

<details>
<summary><b>1.97.0</b>: charts, column filters and Right now's tiles</summary>

<br>

Widgets can now be drawn as **a chart** on Saves, Computers, Agents, Waiting for a yes, Quick tasks, Activity, Board and the Audit trail: bars or a line per day, or bars across or a donut by a column's values, in colours that follow the look and light or dark. **Only rows where** keeps just the rows that meet up to three conditions on a source's columns (contains, is, is not, does not contain), so "Outcome is failed" on the Audit trail keeps only failed entries, unlike a word search for "fail"; tables now head their columns. On Projects, **Customize** takes any of **Right now**'s four tiles off one by one (one always stays), and owners can set that in the layout people start with. See [`docs/widgets.md`](docs/widgets.md).

</details>

<details>
<summary><b>1.96.0</b>: a clash screen for saves that collide</summary>

<br>

When a save made with `merge=true` is refused because another agent changed the same lines, the hub now keeps it as a clash instead of throwing it away. The new clash screen (`static/clashes.html`) lists each file, shows every clashing part as the project's version beside the incoming one (the common base behind a fold), and lets you keep the project's, keep the incoming, take both in either order or write your own text. **Land it** saves one new revision under the saving agent's name; **Drop it** discards the change. A file that is binary or deleted on either side is picked whole, one side or the other. **Settings, Approvals** lists clashes with a link to the screen, and **Settings, Teamwork** has a **Clashes** panel to keep or stop keeping them (expiry 3 to 30 days, 14 by default). An approved proposed change that no longer applies becomes a clash instead of failing. Agents get `clashes_mine` and `clash_withdraw`, and saving the same files again from the same key and session drops the kept clash. On a hub for more than one person, maintainers settle clashes in their projects from their own page when Approvals lets maintainers decide. A clashing save is still refused exactly as before. See [`docs/clashes.md`](docs/clashes.md).

</details>

<details>
<summary><b>1.95.0</b>: checks before going live</summary>

<br>

A project's **Settings** tab has a new panel, **Checks before going live**. A saved revision must pass its checks before a home computer deploys it: files that must or must not be there, size limits, text that must or must not appear, files that must parse (JSON, Python, TOML, YAML), no keys or passwords, no known security issues in its dependencies, or a command such as the tests, run on a computer you pick. **Settings, Projects** holds checks every project must pass. A failed check holds the deploy, alerts once per revision and shows in **Settings, Approvals**, where a yes sends it anyway; a check set to refuse turns away an agent's save at once (the portal's own saves are never turned away). Push offers to Git wait for the checks too. On a computer, `aihub.py checks add NAME "COMMAND"` sets up a command check (client aihub-1.37.0): the hub only names the check, and the computer runs its commands on a temporary copy of the revision. On a hub for more than one person, you choose who may send a failed revision anyway. Nothing changes until you add a check. See [`docs/live-checks.md`](docs/live-checks.md).

</details>

<details>
<summary><b>1.94.0</b>: a setup guide for new hubs</summary>

<br>

**Settings, General, Setup guide** walks the owner through the choices a new hub starts with, one step at a time: who uses the hub, its name and logo, how you sign in (including your own sign-in provider for the one account), what new keys and apps may do (**Open** as installed, or **Careful**), the agent board, updates, backups and alerts, what a new Git link does, the Agent Kit on your computers, and keeping your own copy on GitHub. A hub for a team adds people, hub admins, review of skills and memories, teamwork defaults and records. Every button changes the same setting the Settings pages change, with the same checks, and no default changes. A fresh hub offers the guide in a small panel on Projects; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md).

</details>

<details>
<summary><b>1.93.0</b>: proposed changes that wait for review</summary>

<br>

An agent or computer can **propose a change** to a project instead of saving it (the MCP tools `propose_change`, `proposals_mine` and `proposal_withdraw`). The hub checks the edits against the latest revision, and nothing changes until someone approves. A proposed change shows in **Approvals** as a *Change*, on the Projects page widget, in Settings and, for maintainers, on their own page; **Show changes** gives the diff. A yes lands it as a new revision under the key that proposed it; a no drops it. A project's **Settings** tab has a new panel, **Changes wait for review** (off by default), to make chosen keys, computers, agents, people and groups propose instead of save, with separate defaults for the owner's keys and, on a hub for more than one person, everyone else's. See [`docs/proposed-changes.md`](docs/proposed-changes.md).

</details>

<details>
<summary><b>1.92.0</b>: widgets you arrange and build</summary>

<br>

Projects, Status and a person's own page start with a section of panels, and **Customize** under it arranges the page for whoever presses it: reorder panels (Up and Down), make one small or wide, take a built-in panel off or put it back, add a widget, and reset the page. You can build a widget from **live data** (saves, projects, computers, agents, approvals, memories, skills, project state, a file, deploy status and more, shown as a number, list, bars, table or text), **links** (up to 20 https addresses) or **a note**. A widget only says what to read; the browser reads it with the viewer's own key or role, so nobody sees more than they could already. On a hub for more than one person, owners can share widgets, set the layout people start with for everyone or a group, lock a panel so it stays on everyone's page, and decide who builds and on which sources. See [`docs/widgets.md`](docs/widgets.md).

</details>

<details>
<summary><b>1.91.0</b>: better search results</summary>

<br>

The **Everything** choice of the Projects search now shows one ranked list, best first, instead of six separate groups. A title that matches counts most, then the whole phrase, how often the words appear and how recent the hit is; projects rank a little higher and handoffs a little lower. The line above the list says how many matched, a chip per kind (All, Projects, Files, ...) narrows it, and each row says what it is. **Also search older revisions**, under the search box, adds file versions that are no longer current, each named by the newest revision that still holds it; a click opens that file as of that revision. Only text files within the full-text size limit of the newest 2000 checkpoints are read, at most 5000 versions and 64 MiB per search, and the results say when it stopped early; nothing new is stored. Jump to keeps its "Found in" groups, and agents get the same list from `search_everything` as `ranked`, with `top` and `history` options.

</details>

<details>
<summary><b>1.90.0</b>: a dependency tracker for each project</summary>

<br>

Each project's **Settings** tab has a **Dependencies** panel: the packages the project uses and the versions in use. Add them by hand, read them from the project's own files (requirements*.txt, pyproject.toml, package.json, composer.json, Cargo.toml, go.mod), or press **Find them on the board**, which adds one task to the **Repeating jobs** group for an agent to answer. A check asks the public package registries for each package's newest version and the OSV database for known security issues, and shows what is out of date (major, minor or patch) and which advisories apply, with the version that fixes each; you can mute an issue you have looked at. Choose when it runs: after a save once the project has been quiet for a few minutes, on a schedule, both, or only with **Check now**. It stays off until you turn it on for a project, only package names and versions leave the hub, and `AI_DEP_LOOKUPS=0` turns every lookup off. A new issue sends one alert (tick **Dependency checks** on an alert destination; on a hub for more than one person it goes to the project's maintainers), and agents read a project's list with `project_deps_get`. See [`docs/dependencies.md`](docs/dependencies.md).

</details>

<details>
<summary><b>1.89.0</b>: finished work and repeating jobs</summary>

<br>

The board's columns are **To do**, **Underway**, **Review** and **Needs you**, and each scrolls on its own; done and cancelled work leaves them. A **Completed** row under the columns lists the finished items and tasks, newest first; **Show more** adds a dozen at a time (up to 100) and **Open the Completed tab** has the rest. The **Completed** tab on the Board gathers all of it: **By project**, **Everything**, **Individual tasks** and **Repeating jobs**, with a search over titles; open any card for its whole story. Each project's Overview gains a **Board work** panel. Work that comes back again, such as a README refresh on each new version, waits in one folded **Repeating jobs** group above the columns instead of pushing real tasks down; a run that needs you still counts in the board's summary, and every run still saves to its own project. Agents page through finished work with `board_completed`, add a run with `board_add(..., repeating="<job>")`, and `board_list` reports the repeating group and how much is completed.

</details>

<details>
<summary><b>1.88.0</b>: commit messages, release notes and full README runs</summary>

<br>

A README refresh makes minor edits, and a full README run (pictures, diagram, screenshots and short animated tours) happens only when the refresh judges a big feature came in, when you tick the box for the next refresh, or with **Full README run now**. The refresh also writes the commit message the Git link sends the version with (the revisions it held go as one commit, with the revision list below the message), and the version's release notes (`docs/releases/<version>.md`), which the Build and release workflow puts at the top of the GitHub release. Without a written message, the Git link cuts a long first line at the end of a clause and opens a commit for several revisions with its version and main change. Anything that looks like a secret in a message becomes `[redacted]`. See [`docs/readme-refresh.md`](docs/readme-refresh.md) and [`docs/git-link.md`](docs/git-link.md).

</details>

<details>
<summary><b>1.87.0</b>: board tools approved per project</summary>

<br>

When the board's leader breaks an item into tasks, it also lists the tools the work needs: commands, MCP servers, network hosts and credential names, each with a reason (`hubstore/board_tools.py` cleans the list: shells and wildcards are refused). Anything the project has not been given waits as *Needs your OK on tools*, and none of the item's tasks goes out until you approve, edit or decline the list, in Approvals or in the item's pop-up. Approved tools are kept per project, so later work that needs nothing new does not ask again; a declined list lets the tasks run without the new tools. Approving needs a fresh sign-in and is audited; on a multi-user hub maintainers can decide on their own page, never on their own item. Every work prompt says which tools were approved. With client aihub-1.36.0 (`aihubclient/task_tools.py`), Claude Code gets exactly the approved commands and MCP servers as allow rules in the task's folder; Codex and OpenCode runs are not narrowed. Since 1.98.0 tools no longer wait for an OK (the setting `ask_tools` does nothing); see 1.98.0 above and [`docs/agent-board.md`](docs/agent-board.md).

The Agent Kit installer (run by `aihub.py update`) now also lets unattended Claude Code, Antigravity and Gemini CLI runs use the hub's own MCP tools and nothing else; `--no-allow-hub-tools` turns that off, and `--allow-commands` is an opt-in for named commands.

</details>

<details>
<summary><b>1.86.0</b>: check on a branch first, and signed commits</summary>

<br>

Two Git link choices, both off until you turn them on. *Check on a branch first* (`stage_branch`, such as `hub/next`) sends the hub's changes to that branch as one commit on top of the linked branch and merges them only once every check on that commit passes: by moving the linked branch to the checked commit, or through a pull request (`stage_merge` `request`, the only way on GitLab and the way for a protected branch). Failed checks, no checks, a refused merge or a closed pull request alert you once and merge nothing; a release workflow on the linked branch runs as usual once it moves. *Signed commits* (GitHub) signs every commit the hub makes with an SSH key (`hubstore/git_sign.py`): paste a key without a passphrase, sealed like the token, or point `signing_key_file` at a file such as a Docker secret, then add the public key the panel shows to your GitHub account as a Signing Key. The private key is never shown again or logged. 1.85.1 also keeps the side you picked in a first-look conflict until its commit reaches Git, and says when a GitHub token needs Workflows: read and write to send `.github/workflows` changes. See [`docs/git-link.md`](docs/git-link.md).

</details>

<details>
<summary><b>1.85.0</b>: your own address and path</summary>

<br>

The source names no real installation: the hub defaults to `http://localhost:8080` (set `PUBLIC_ORIGIN` for your domain) and `aihub.py setup --url` to `http://localhost:8080/ai`. The hub points the client files it hands out (device bundle, portal download, `/client/`) at its own address, and `aihub.py update` still matches them. Setup refuses a hub URL that is not HTTPS unless the hub is on this computer; `--allow-http` also allows a hub on the local network, with a warning. `AI_HUB_PATH` (default `/ai`) sets where the hub lives behind the bundled nginx and Caddy gateways, and `AI_TRUSTED_PROXY` says which proxies may pass the client address. `release/build_package.py` no longer rewrites the source; it stops on a private string in the shipped files (`--check-source` runs only that check; extra patterns come from the file named in `AIHUB_PRIVATE_WORDS`). New computers find the Agent Kit by themselves only when its project is protected; otherwise pass `aihub.py update --kit-only --kit-project <ID>`.

</details>

<details>
<summary><b>1.84.0</b>: README refresh on version rises</summary>

<br>

When a save raises a project's version (by default its minor number), an available agent on the board brings the README up to date with what changed, pausing for other agents' saves first, and says whether it needs a full README run, which then goes to the supervisor (or asks you, or waits until you ask). A push to Git waits until the README is saved. Set it up in the project's Settings tab, README refresh; see [`docs/readme-refresh.md`](docs/readme-refresh.md).

</details>

<details>
<summary><b>1.67.0</b>: PostgreSQL and a standby hub</summary>

<br>

SQLite stays the default and needs no setup. A team that outgrows one container can keep the hub's data in PostgreSQL instead (set `AI_DB_URL`), move an existing hub there and back with `python -m hubstore.pg_move`, and run a standby hub on a second machine that takes over by itself when the active one stops (`AI_FAILOVER=1`). Backups stay SQLite files. See [`docs/postgres-and-standby.md`](docs/postgres-and-standby.md) for compose examples.

</details>

<details>
<summary><b>1.66.0</b>: issue trackers</summary>

<br>

Start work from a Jira (Cloud, Server or Data Center) or Linear issue: add a label (`ai-hub`), comment `/aihub`, or start it from the portal. The link's rules make it a quick task, a project handoff or a board task, and when the work ends the hub posts the answer, or only how it ended, back to the issue as a comment and takes the label off. Tokens and webhook secrets are sealed, and every webhook is checked against its signature. A multi-user hub adds more controls: a link can act as one person, and work waits for a yes in the approvals inbox by default. Set it up in Settings, Integrations, Issue trackers; see [`docs/trackers.md`](docs/trackers.md).

</details>

<details>
<summary><b>1.65.0</b>: admin API and metrics</summary>

<br>

IT scripts manage people, keys and projects with admin API keys of their own: each key has scopes (read, projects, keys, people, audit, metrics), and every call it makes is in the audit trail under its name. Prometheus, Grafana Alloy or an OpenTelemetry Collector scrape the hub's metrics with a key that has the metrics scope. A multi-user hub adds more controls: only owners make keys, every key has an end date, and a key never changes an admin. Make keys in Settings, Security, Admin API and metrics; see [`docs/admin-api.md`](docs/admin-api.md).

</details>

<details>
<summary><b>1.61.0</b>: the agent board</summary>

<br>

A backlog board in its own Board section: add tasks, or describe a product that a leader you pick breaks into tasks (Claude Code, Codex, OpenCode or another agent and model your computers report, on your usually-on computer; a small model on the server itself; or any OpenAI-compatible API with your own key), with a fallback leader for when it is not available. Workers on a lesser model take small tasks and review finished work, a supervisor on a stronger model takes big tasks and what keeps failing review, and each task goes to the agent you prefer that can take it, then the one with the most usage left, on a computer that is online enough and has that agent and model. Agents report what they last did, and you can send any result back with a fix. See [`docs/agent-board.md`](docs/agent-board.md).

</details>

<details>
<summary><b>1.60.0</b>: the Git link</summary>

<br>

A project can be linked to a branch on GitHub or GitLab, both ways: each save becomes a commit under the name of who saved it, commits made in Git come back as revisions, changes to the same lines pause the link until you pick a side, and keys, computers or agents you choose open pull requests (approved in Settings, Approvals) instead of committing. Deploys can wait for the checks on their commit. Set it up in the project's Settings tab, Git link; see [`docs/git-link.md`](docs/git-link.md).

</details>

<details>
<summary><b>1.9.0 to 1.13.0</b>: search, memories, file previews and syntax highlighting</summary>

<br>

- **Syntax highlighting (1.13):** file previews and search excerpts are coloured for Python, web files (HTML, XML, SVG source, CSS/SCSS/Less, JavaScript/TypeScript, JSON), PowerShell and Bash/sh/zsh; files without an extension are recognised by their `#!` line. The highlighter is built into `static/app.js` (no library; the CSP allows only the portal's own scripts) and only wraps text in spans, so file content is never run or parsed as HTML. Files over 300,000 characters are shown without colours. Tests: `node portal_tests/syntax_test.js static/app.js` (also run by `test_hub.py` when Node is installed).
- **File previews and storage (1.12):** the Files tab lists each file with its size and previews the selected one (text and code as text, common image formats as pictures up to 10 MiB, text up to 2 MiB; anything else, and files stored in parts, get their size and a Download link). Search results show the matching excerpt and open that file at the matching revision. Status shows file storage. Previews never run a file's content: HTML, XML, Markdown and SVG source are shown as text, SVG images only inside `<img>`, and images use `data:` URLs, never frames or `blob:` URLs.
- **Memories (1.11):** the **Memories** tab lists, filters, adds, edits and deletes memories, hub-wide or per project. Agents call `memory_search` with the project id and get that project's memories plus the hub-wide ones; `memory_save` with `project_id=""` and `hub_wide=true` writes a hub-wide one. Changing hub-wide memories needs the key's publishing permission and is refused to keys limited to their granted projects.
- **Project tools (1.9):** **File contents** search over the latest revision of each project (UTF-8 text files up to 512 KiB), `search_files`, `memory_save` and `memory_search` over MCP, and a ZIP of any revision. Key permissions set read-only access, skill publishing and an optional expiry; projects can opt in to weekly retention.
- **Large files (1.10):** a project with the no-file-size-limit rule sends files over 64 MiB in 32 MiB parts (resumable, no single-request or 1 GB ceiling); see [`docs/design.md`](docs/design.md).

</details>

## Troubleshooting and help

- **Can't sign in after setup?** The sign-in cookie is marked Secure, so use HTTPS or a browser that treats `http://localhost` as secure. A lost passkey and password: `python -m hubweb.recover --reset-factors` on the hub's machine (in Docker: `docker compose exec hub python -m hubweb.recover --reset-factors`) removes every sign-in method and opens setup again.
- **A computer won't connect:** setup needs HTTPS unless the hub is on the same computer (`--allow-http` for one on your local network), and a code lasts 10 minutes and works once. Never approve a code someone sent you.
- **Handoffs don't open:** read `receiver.log` beside the device config, restart the receiver after a client update, and see [`client/DESKTOP_HANDOFF.md`](client/DESKTOP_HANDOFF.md).
- **A save is refused:** a conflict or someone else's lock. Pull the newer work (`aihub.py sync` merges what doesn't overlap, saves the rest and leaves only the file that needs you, to settle with `sync --mine`, `sync --theirs` or `sync --resolved`), or save with `merge=true`; the answer lists each conflicting file.
- **Updates:** `python aihub.py update` updates a client and keeps your own changes; the server follows [`UPDATING.md`](UPDATING.md) and rolls back by itself if the new version doesn't start healthy.
- **Security problems:** report them privately as [`SECURITY.md`](SECURITY.md) describes, never in a public issue.
- **More help:** the **Status** page opens with what is wrong, one line for each problem with a button that fixes it or the steps to take, and shows backups, disk, background jobs, computers, client versions and agent limits; the docs listed under [What it does](#what-it-does) cover each area in depth.

## License

AI Workspace Hub is free and open-source software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only), with a paid commercial license for companies that don't want its conditions. [`NOTICE.md`](NOTICE.md) has a short summary and the contact for a commercial license.
