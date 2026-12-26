<p align="center">
  <img src="docs/images/hero.svg" alt="AI Workspace Hub: one place where many agents, computers and people share projects, skills and memories" width="100%">
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#connect-a-computer">Connect a computer</a> ·
  <a href="#hand-work-to-another-computer">Handoffs</a> ·
  <a href="#quick-tasks-and-routines">Quick tasks</a> ·
  <a href="#work-together">Work together</a> ·
  <a href="#the-portal">The portal</a> ·
  <a href="#updates-and-backups">Updates and backups</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#whats-new">What's new</a>
</p>

**AI Workspace Hub** is one self-hosted place where many agents, computers and people share projects, skills and memories.

- **Across agents:** Claude Code, Codex, OpenCode and MCP apps such as Claude save to the same projects, pick up where another agent stopped, and follow the same skills and memories. **Agents now** shows what each one is doing, and which are waiting for you.
- **Across computers:** every computer gets its own key from a short code you approve. Hand a project or a plain prompt to another computer, or let the hub pick one that has the agent and the usage for it, and a computer that sleeps can be woken when work waits for it.
- **Across people:** switch the hub to more than one person and add people with roles. Each person's computers reach only the projects they are a member of, and per-file versions, merged saves, locks and an agent scratchpad keep agents from overwriting each other's work.

You run it on your own machine, in Docker or as a plain Python program without it, and manage it from a browser portal, in any of 34 colour themes and 25 textures.

This release holds the Hub 1.306.0 server, the browser portal, the Python clients (aihub-1.100.0), the MCP tools and the Docker setup.

<p align="center">
  <img src="docs/images/portal-projects.png" alt="The Projects page: saves today, computers online, what is waiting for you, the latest save, and Agents now listing Claude, Codex and OpenCode on five computers, two of them other people's, with the locks they hold" width="100%">
</p>

## How it fits together

<p align="center">
  <img src="docs/images/architecture.svg" alt="Your computers and your team's connect through the gateway to the hub app, which keeps its data in SQLite with checked backups. Your browser and OAuth apps use the same gateway; alerts can go to a webhook." width="100%">
</p>

Each computer runs a small Python client (`aihub.py`) with its own key, bound to that computer. On a hub for more than one person, a key belongs to you or to one of your people. The hub is a read-only container behind an nginx gateway on port 8080. It keeps everything in one SQLite database and takes checked backups of it. Agents reach the hub's tools over MCP, and apps that sign in with OAuth become ordinary keys you can restrict or revoke.

## What it does

| | |
|---|---|
| **Projects with history** | Save files, prompts and continuation notes as revisions. Compare and restore revisions, see every version of a single file and who saved it, give a revision a name so search finds it and pruning keeps it, search context, archive projects, and prune old checkpoints. **Jump to** opens any file by part of its name; a search narrows by project, kind of file, exact words and when it changed, can be kept by name, and **Replace** changes a text across a whole project in one save, with **Undo**. Browse files as a list or in a file explorer, with Markdown shown properly (contents, heading links, footnotes, call-outs, formulas, diagrams written as `mermaid` blocks, and the small HTML a README uses, such as centred pictures and parts that open), CSV and TSV files as a table you can sort, Jupyter notebooks shown read-only, running nothing in them, JSON as a tree, logs with their errors marked, and long text in parts; a text file prints or saves as a PDF. Rename, move, copy and remove files and folders, one or several at once, with **Undo** and the history following a move. |
| **Projects in groups** | With many projects, give each a group, one of eight colours and a mark of one emoji or one or two letters, and Projects shows the groups as parts that fold, in the list and the Explorer, with **Other projects** for the rest. **Projects**, **More**, **Sort into groups** takes suggestions worked out from names and links, puts ticked projects in a group you type, lists the projects without a save for 90 days to archive the ones you tick, and offers **Undo** after each step; on a hub with more than twelve projects and no group one line offers it, and **No thanks** puts that line away. The colour and mark follow your theme and stand before the project's name on Projects, Home, the board and in Jump to; with no group made, Projects looks as it did. See [`docs/projects-in-groups.md`](docs/projects-in-groups.md). |
| **Work together** | Saves made on an older revision merge onto the latest one when they don't change the same lines. Agents lock files, folders or sections while they work, post what they are about to change on a scratchpad, and check for collisions before they save. |
| **More than one person** | A one-person hub works as it always has and keeps the settings only an organisation needs out of the way. Switch it to more than one person to add people as maintainers, members or viewers, make them members of projects, and approve their computers with keys of their own; **Mine** and **Everyone** on Connect devices then separate yours from everyone's. Each person chooses how dates, times and money are written for them. |
| **Agents now** | Every agent on every computer, and apps such as Claude, report whether they are working, waiting for you or done, with the task, the person and the locks they hold. |
| **Shared skills** | Browse and publish versioned skills, upload files or paste a SKILL.md, and import public GitHub or GitLab repositories. Read imported instructions and scripts before running them. Computers and apps follow skills by tag or name, pinned to a version if you like, and receive new versions as they're published. A skill you delete and publish again carries on from its last version, so a computer that still holds the old copy receives the new one. |
| **Memories** | Durable facts for one project or for all of them, each with its history: one that was saved over or deleted can be brought back. Agents search them at the start of a task. |
| **Texts to look at** | The hub looks through skills, memories, handoffs, plugins and project notes for signs of a planted instruction: characters nobody sees, text hidden in a comment, an encoded message, a command that fetches something from the web and runs it, or one that sends keys or settings away. A marked text shows **look at this** where you read it, a list under Settings, Security, Agent security, Texts to look at shows what is hidden, and an agent that reads one through the hub is told to treat it as data and tell you first. **It's fine** is remembered for that exact text. A mark is a sign, not proof, and no mark does not mean a text is safe. The hold is off as installed; an owner can switch it on to hold a marked skill from an agent until someone approves it. See [`docs/planted-instructions.md`](docs/planted-instructions.md). |
| **Handoffs** | Send a project to another computer or a particular client. The sender sees whether it was shown, declined, opened or failed, with launch details or the error. A handoff can carry the agent's own conversation to the next computer when you allow it. |
| **Quick tasks and routines** | Send a prompt to another computer or app and get its reply back, no project needed. Save prompts you send often, run them on a schedule, or send one to "auto" and let the hub pick a computer that has the agent and the usage for it. |
| **Quick notes** | Press **q** on any page, or **New** and **Quick note** on Home, to keep a thought, a link or a picture before you know where it belongs; pictures and files go in by paste, drop or **Add files**, and what you typed stays in the browser until you press **Keep**, even if the connection drops. **Sort** turns a note into a board task for an agent, a task for a person, a memory or a line at the end of a project file, with the usual box filled in, and nothing is sent or saved until you press its button; the note then says what it became and waits under **Sorted** for 30 days, where **Put back** makes it an open note again. Only a board task takes the files along; a note with files that you sort into anything else stays open, so its files are not lost. Each account has its own notes and no agent, key or model reads them, **Jump to** keeps words that match little else at once with **Keep as a note**, an installed app on Android, or the hub installed as an app in Chrome or Edge on a computer, can take a page, text or picture from the share sheet, and **Add widget** on Home has **Quick notes** for your newest five. See [`docs/quick-notes.md`](docs/quick-notes.md). |
| **Agent board** | A backlog board in its own Board section: add tasks, or describe a product that a leader you pick breaks into tasks. Workers on lesser models take small tasks and review finished work, a supervisor on a stronger model takes big tasks and what keeps failing review, and each task goes to the agent you prefer that can take it. Work that needs a folder outside its task's own asks for it and waits for your yes or no (after a no it goes on without that folder); the answer becomes folder permissions only for Claude Code with client aihub-1.38.0, while Codex and OpenCode keep each computer's own permissions. A **Use tools** box decides whether it gets the project's tools. Finished work moves to a Completed page you can browse by project, task or repeating job, and repeating jobs such as README refreshes wait in one group instead of crowding the columns. In a Docker project, OpenCode work merges into the project by itself once reviewed (deploying still asks for your yes), and one computer can run several such tasks at once. Tasks that touch the same files can go to one agent together as a task group, a task waiting in To do can be paused and resumed, and To do folds by item when it grows. **Board**, **List** and a **Table** with sortable columns are one switch, more board tools wait under **More**, and task templates keep tasks you add often. When an agent fails or runs out of usage, another takes the work instead of stopping, and a task can go to review when you choose or skip review where you set that. Each open card says which step its work is in, who took it and when it last checked in, you are warned when nobody takes sent work or an agent goes quiet, and finished work reaches Review within seconds. A task's change can be read in reading order, with notes on a line sent back to the agent. The reviewer reads the code and checks the UI against your UI skills, work prompts name the skills that fit, OpenCode workers in Docker get a read-only copy of your skill store, and a project's owner can let them reach chosen sites (npm and PyPI by default) while everything else stays blocked. A task can list the acceptance criteria that say what done means and run as a preview before you approve it (open it on your phone or another device for up to 8 hours once you turn that on), and a project's policy can decide what may be handed out, merged or deployed by itself. Tasks can be edited where you see them (title, detail, size, priority and what they wait for, with both versions when someone else changed one), To do shows the order the hub really hands work out and keeps a card you drag to a new place, **Select** acts on many at once, and a filter by project, agent, computer or priority can be saved as a named view. See [`docs/agent-board.md`](docs/agent-board.md). |
| **Tasks for people** | Give a task to yourself, to somebody on your hub or to somebody without an account, with a day and reminders, and tick it off with the round button or Space, with Undo. Board work can wait for it: press **Let it wait for a person** on a task in To do, and it goes on when the person is done, with what they wrote handed to the agent as a quote and not as instructions. On a team, each person's own page has **Your tasks**, with **Done** and **I can't do this**; only owners and the person can read a task. Their due days also stand in the seven days, in your calendar feed as "A task is due", and as a count in the digest. See [`docs/tasks-for-people.md`](docs/tasks-for-people.md). |
| **Stop at a price** | Give a board task or item a dollar limit in **Stop at $**, left empty for none; an item's limit covers all its tasks and their reviews together. While it runs the card says "About $1.32 of $2.00 used", and you can set or change a limit then. When it stops, the task moves to **Needs you** with the last thing the agent said: **Go on** with some more, look at the work first, or leave it, and it goes on in the same conversation when it can. Nothing unfinished goes into the project and no review starts. Claude Code and Codex on a computer or in Docker and OpenCode in Docker can keep a limit. See [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md). |
| **Does my plan pay off?** | Open **Status**, press the reported cost, and add what you pay a month for a plan such as Claude Max or ChatGPT Plus. The hub says what the same work would have cost at list prices, such as "Since 4 December: about $412 of work, 4.1 times what you pay", with the last three periods below. It says when it knows too little, and always names what is not counted: runs of board work and models without a price. See [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md). |
| **Work Log** | Every board task's whole history in one place: each attempt, the saves it made, what its agent claimed checked against the evidence the hub holds itself, review, fixes, approvals, deployment and recovery, with its outcome kept apart from where it is deployed. Search and export board work, save filters, see a daily list and how each model, agent or computer is doing, check a project's health before work goes out, replay a task from its original revision, retry one from a revision it saved, compare two or three agents on it in isolated previews that expire, and ask plain questions about your work. Its tools also cover scheduled tests and repairs proved before approval, the project graph, the cost ledger, a fair queue, decisions for agents, contracts between projects, release sets, incidents, drift, recovery targets, fixtures, reproduce, take over, setup packages, routing shadow, support bundles, a merge queue, a plugin lab, offline drafts, a model pool, jobs between hubs and a live demonstration. |
| **Widgets** | Home (the portal's front page) is one page of widgets that starts with Needs attention, Continue, In progress, Recent changes and Computers; Status and a person's own page start with a section of panels. **Arrange** lets you drag a widget where you want it and pull its right edge, lower edge or corner to resize it, with a mouse, a finger or the keys, and on Home every widget moves. **Add widget** on Home opens a picker with a card for every widget and a search box, **New page** adds more pages of up to 100 widgets, and **Customize** reorders them, makes them small or wide, takes built-in ones off (Right now's four tiles one by one) and builds your own from live data, links or a note, shown as a number, list, table or chart and narrowed to the rows where a column has a value, always showing only what the viewer may read. **Build a widget** starts from eleven ready-made ones; a row opens what it is about and a number, a bar or a part of a donut opens the rows it counts; a number can carry **Warn at** and **Bad at**; **Duplicate** copies one beside the original; and a **Cost and tokens** widget adds up what your agents used by project, agent or model. See [`docs/widgets.md`](docs/widgets.md). |
| **Day by day** | **Projects**, **Days** shows what happened across all your projects on a day or in a week: a year of small squares, darker for more, one picked day read by project with the tasks that finished, what went live, what was saved and by whom (a save made in parts is one line), sessions of agents that ended, memories and lessons kept and the cost where a price is known, for one day or seven, for all projects, a group or one project, by people or by agents and computers. **Copy as text** gives a short version or everything as Markdown, made in your browser with no model asked; a project's **History**, **Calendar** does the same for one project, and **Add widget** on Home has **Day by day**. Days follow your own time zone and clock changes, and finished deploys show only as far back as your data rules keep them. See [`docs/day-by-day.md`](docs/day-by-day.md). |
| **Plugins** | Add widgets, agents and repeating board jobs without changing the hub's code. Install a plugin from a file or a GitHub release, read everything it brings first, and turn it on by approving each permission it needs. Security admins can turn plugins off, and safe updates go in by themselves on a one-person hub. The Agent Kit is the first plugin and comes with the hub. A plugin can also collect data on agents, board tasks, answers, what needs you and hand-offs, for the projects you pick and only through a read key you make. See [`docs/plugins.md`](docs/plugins.md). |
| **Work from GitHub or GitLab** | In a project with a Git link: issues on GitHub or GitLab with a label (or given to an account, or picked by hand), failed checks and comments on the hub's own pull requests become work on the board, and a commit you approved closes the issue. The hub only reads there. Off until you switch it on. See [`docs/git-work.md`](docs/git-work.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need, such as `OPENAI_API_KEY`. Each computer keeps the values in its own keychain (`python aihub.py secrets set NAME`) and fills them in when it runs the work. The hub never holds a value, and what comes back has each one blanked out. See [`client/SETUP.md`](client/SETUP.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side, and a hub restored from a backup pauses it until you send your newer version or take theirs. Each hub keeps its own rules, can review what comes in, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption** shows what is encrypted. Your sign-in's authenticator-app secret, the phone notification key and the hub's copy of the recovery key are encrypted with a key your written-down recovery key also opens. Backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and backup encryption is on. Keys sent over plain HTTP bring a warning, and the hub can optionally turn them away. On by default for new hubs. A separate image can run the hub's cryptography in a FIPS 140-validated module for rules that ask for one, off unless you switch images; the panel names the module, its certificate and what stops. See [`docs/encryption.md`](docs/encryption.md) and [`docs/fips.md`](docs/fips.md). |
| **Proposed changes** | An agent proposes edits instead of saving them, and nothing in the project changes until someone says yes. A project can require this of chosen keys, computers, agents, people or groups. Proposals show in Approvals with the diff in reading order, where you can mark files read and write a note on a line for the author, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md) and [`docs/reviewing-changes.md`](docs/reviewing-changes.md). |
| **Setup and routing** | **Settings, General, Setup and routing** shows your computers, the agents and models each reports and, for each kind of work, the route that wins, its fallbacks and whether your data stays on a computer, your network or goes to a cloud service. When you allow it, computers report their GPUs and local model services (Ollama, LM Studio, llama.cpp, vLLM); you can test a found model, get a model into a computer's own Ollama after confirming its size and license, and set limits per computer. **Rules for where work goes**, for the hub or one project, keep data off cloud services, limit computers and cap a day's requests, tokens or spend, with a dry run first. |
| **Profiles** | Save the board, routing and local AI settings as one file without keys or device ids, check what it would change, load it on another hub all or nothing, and roll it back. Four starters: personal, team, research and offline. A setup package carries one project's files, its setup as a template, its decisions for agents and its automation policy to another hub. |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with: who uses it, name, sign-in, what new keys and apps may do, the board, updates, backups and alerts, Git link defaults, the Agent Kit and keeping your own copy on GitHub. A team hub adds people, admins and review. Open it from Settings, General; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a saved revision: files that must or must not be there, size limits, text that must or must not appear, files that parse, no keys or passwords, no known security issues in dependencies, or a command such as the tests that a computer you pick runs (`aihub.py checks`). A failed check holds the deploy and alerts you once; a yes in Approvals sends it anyway. Off until you add a check. See [`docs/live-checks.md`](docs/live-checks.md). |
| **Project templates** | Set a project up for a web app, an API, a mobile app, research or infrastructure in one step: its checks before going live, the rules for where its work may run, and its Docker environment with the internet allow list. Preview lists every change, what each setting is now and what it becomes, and marks anything that loosens a limit; Apply makes exactly those changes or puts every setting back, and Roll back puts back the settings from just before an apply, and undoes any change made by hand to them since. Owners only; Apply and Roll back ask you to sign in again. Keep a project's own setup as a template, paste one from another hub or export it as JSON. Templates never hold keys or passwords and never loosen routing. |
| **Clash screen** | When two agents change the same lines, the refused save is kept instead of lost. Open it on the clash screen, see the project's version beside the incoming one, and keep one side, both or your own text, or drop it. Clashes also show in Approvals, and an approved proposed change that no longer fits becomes a clash. Kept for 14 days by default. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's Settings tab lists the packages it uses and their versions, typed in, read from its own files or found by an agent on the board, and checks them against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. Off until you turn it on for a project. See [`docs/dependencies.md`](docs/dependencies.md). |
| **README refresh** | When a project's version rises, an agent on the board brings its README up to date and writes the version's commit message and release notes, and the push to Git waits for it. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Deploy targets** | Computers whose owner allows it (`python aihub.py deploys docker on`) offer their Docker Compose stacks; pick a new stack or one to join for a project in **Settings, Tasks and board, Deploy targets** or under **Deploy to** when adding board work. The computer checks the compose file first, starts only the project's services and puts the old images back if the start fails. |
| **Git link** | Link a project to a branch on GitHub or GitLab, both ways: each save becomes a commit, commits made in Git come back as revisions, and keys, computers or agents you choose open pull requests instead. Deploys can wait for the checks on their commit, the hub's changes can wait on a branch of their own until their checks pass, and its commits can carry an SSH signature that GitHub shows as Verified. Ask before sending puts nothing in Git beyond the revision you approved, and names that differ only in capital letters stay in Git without stopping the rest. The README refresh on a version rise also writes the version's commit message, which the push sends as one commit. See [`docs/git-link.md`](docs/git-link.md). |
| **Automation recipes** | A routine can do a set job on one project: a status, a summary of the changes, a README or release notes proposal (as a diff that waits for a yes in Approvals), a failed-check summary or a look for duplicate board tasks, on a schedule, after a save once the project is quiet, or when checks fail. A recipe can also carry a flow of board tasks that run side by side or one after another, with conditions on changed files, approvals, deploy steps, and recovery steps that start only when a step fails, and start by itself on a schedule, after a save or from a rule once you turn that on. See [`docs/recipes.md`](docs/recipes.md). |
| **When this happens, do that** | Rules for a project: when a deploy, a check or a routine fails, board work needs you or finishes, some files change or nothing was saved for a while, add an item to the board, run a routine, start a flow or send an alert. Try one over the past days first, and ask any why it did or did not run. Off until a person makes one, with a pause and a daily most, and never on what a rule made. See [`docs/event-rules.md`](docs/event-rules.md). |
| **Send later, and the week** | A quick task or a saved prompt sent once at a time you pick or when an agent's usage limit resets, board tasks that wait for a time, and seven days of everything that is planned. See [`docs/send-later.md`](docs/send-later.md) and [`docs/week.md`](docs/week.md). |
| **See it in your calendar** | The bell, **Coming up**, **See it in your calendar** makes an address your calendar app reads: the next 14 days of routines, flows, scheduled tests, sent-later tasks, automation windows and board tasks with a time, in fixed words such as "Scheduled test" unless you tick **Show the names**. Off until an owner makes one; **New address** stops the old one at once, **Turn off** for good. See [`docs/week.md`](docs/week.md). |
| **Cloud agents** | Hand a board task to Codex Cloud or Claude Code in the cloud on your own plan. Off as shipped, off per project, and the work comes back as a change that waits for your yes. See [`docs/cloud-agents.md`](docs/cloud-agents.md). |
| **What is wrong** | Status opens with what is wrong with the hub, in plain words: worst first, each line says what to do, and **Why** opens what it means and since when. A problem that can lose work says so at once, with one button that fixes it or the steps only you can do. See [`docs/hub-health.md`](docs/hub-health.md). |
| **Problems that keep coming back** | The same failure in three runs is listed once on Status, in plain words, with how often and when it was first and last seen. The message as it came and every run are one press away, a failure nobody saw for three days or more is set apart as possibly over, and **Make a task** opens the board's Add box filled in, so nothing is made until you press Add. See [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md). |
| **Bring in** | Turn a rule file such as a `CLAUDE.md` or `AGENTS.md`, your editor's rules, or a ChatGPT or Claude export into memories, one card at a time, and pick what to keep; the files are read in your browser. See [`docs/bring-in.md`](docs/bring-in.md). |
| **Answer a waiting agent** | Answer an agent that stopped to ask, from your phone or any browser: allow one command, refuse it with words, pick a choice or go ahead on a plan. Off until `aihub.py answers on` at that computer. See [`docs/answer-an-agent.md`](docs/answer-an-agent.md). |
| **Ask the hub** | Ask a question in your own words, see the memories, saves, board tasks, skills and files about it, and have an answer written from those sources on request, with each number opening the source it came from. See [`docs/ask-the-hub.md`](docs/ask-the-hub.md). |
| **Write it up** | Turn a project's real history into lines for a CV, a page for a portfolio, a status update, a handover, or answers to the questions somebody would ask, each sentence tied to the facts behind it. **Tools**, **Write it up** gathers the facts by itself without a model (what the project is, named revisions, finished board tasks, what saves say they did, decisions, size and languages, the time it took, and how many saves name an agent); untick what should stay out, and the fact about agents always goes along. A model on your own computer or an agent on your plan writes only when you press **Write**, and the list says for each whether it stays on your computer or uses your plan; **Copy for any chat** and **Download the facts** hand it to a chat of your choice. Every sentence carries the numbers of its facts and one that names none is marked, so you can check it, and **Edit**, **Copy**, **Download** and **Save in the project** leave the numbers out; a saved draft is an ordinary save under `docs/write-ups`, or a change that waits where the project asks for a yes. Secrets, names of computers and people, web and e-mail addresses and home folders are left out, and only the README and the start page are read. Owners only, each with drafts of their own. See [`docs/write-it-up.md`](docs/write-it-up.md). |
| **Ready for agents?** | One folded line on a project's Overview says what would help an agent find its way there, such as a start page, a command that tests it or first tests, with one button for each. See [`docs/ready-for-agents.md`](docs/ready-for-agents.md). |
| **Copy a project** | A new project from any revision of another, with its files, checks, decisions and every limit. History, board, deploys, people and secrets start empty. See [`docs/copy-a-project.md`](docs/copy-a-project.md). |
| **Start from outside** | An address of a project that a script, a phone shortcut, an automation or a service calls to start work you wrote beforehand: a task for an agent, a task for a person, or an alert. None exists until an owner makes one. Each task for an agent waits for your yes, and what came stands in it as a quote. See [`docs/start-from-outside.md`](docs/start-from-outside.md). |
| **Issue trackers** | Start work from a Jira or Linear issue: add a label, comment, or start it from the portal; when the work ends the hub posts the answer back to the issue. See [`docs/trackers.md`](docs/trackers.md). |
| **Admin API and metrics** | IT scripts manage people, keys and projects with scoped admin API keys of their own, and Prometheus, Grafana Alloy or an OpenTelemetry Collector scrape the hub's metrics. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Project state** | Each project keeps a short state page, a history archive and notes from agents that the hub merges in. `brief_me` hands an agent the state, the matching memories, the skills that may fit and who holds which locks, in one call. |
| **Computers and clients** | Every client on one machine is listed under that computer, with the agents found there. New computers sign in with a short code you approve. Replacing a computer's key keeps its place on the board, the skills it follows, its checks, scheduled tests, secrets and rules. A computer can take a new client, the Agent Kit's installer and the Docker workers' files only after you signed them, with an alert when one waits; off until switched on at that computer. An agent that runs with nobody there leaves a project's own agent settings out, and `aihub.py project-settings allow` lets those files in as they are on that computer. See [`docs/signed-updates.md`](docs/signed-updates.md) and [`docs/project-agent-settings.md`](docs/project-agent-settings.md). |
| **Type it once** | Type `/` in a box where you write to an agent or a person to put in a text you keep or a saved prompt, with `{{blanks}}` you fill in each time; **Settings, General, My words** keeps, changes and deletes them, and no agent, key or model reads them. A reply, an edit to a task, a new task with its files, a memory, a routine or saved prompt, a checkpoint or handoff note, a quick task or a request for changes come back after a reload or a closed tab, kept in this browser for 30 days with **Start fresh** beside it. A finished or cancelled task has **Use again**; in Talk **Edit and send again** puts a message back in the box. A new task starts in the project you are in, else the one the Board is filtered by, else the one you used last, and a project opens on the tab you last used there. See [`docs/my-words.md`](docs/my-words.md). |
| **Wake a sleeping computer** | With `python aihub.py wake on` at the computer that sleeps and at one that is on all the time, a computer that sleeps is woken when work waits for it: **Wake it** under it in **Computers** has another of your computers send the signal, and the page says "Awake, it took 48 seconds" or "No answer after 3 minutes". Off until you switch it on at the computers; by itself for work that came after it was last awake, not in your quiet hours, and at most three signals. See [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits). |
| **Access controls** | Protect a project so only granted keys can change it, or limit a key to the projects you grant. Access settings choose what new keys and apps start with, whether saves deploy at once or wait for your approval, and who may send work to each computer. |
| **Pages people outside can open** | A share link shows one project to someone with no way into the hub, read-only, with a link that ends when you choose and can be turned off; private files, the hub's own config and any file the secret checks flag are never shown. **Show progress to someone** makes a page a client or a friend opens on any phone without signing in, with your words and steps whose state follows the board, never files, costs or errors. Both are off until an owner makes one. See [`docs/share-links.md`](docs/share-links.md) and [`docs/progress-page.md`](docs/progress-page.md). |
| **Open to the outside** | **Settings, Security, Open to the outside** lists every way into your hub that somebody opened, among them share links, progress pages, addresses that start work, calendar addresses, open previews, chat apps, issue trackers, other hubs, admin API keys, connected apps and every computer's key, each with what it lets in, who opened it, when it was last used and when it ends, and never the address or the key itself. Rows opened by someone who left, not used for 30 days or with no end date stand first, and each row that can be closed has **Close** (or **Pause** for an issue tracker) that asks first and says what stops; an owner can **Close every link and page** at once. Below it stands what the hub sends to. A figure on **Status** counts what is open. Owners, security admins and auditors see it; no computer or agent can. See [`docs/open-to-the-outside.md`](docs/open-to-the-outside.md). |
| **Compliance evidence** | A report of what the hub's own settings and records show for SOC 2 and FedRAMP High (NIST SP 800-53): sign-in, keys, access, approvals, the audit trail, backups, retention, encryption and releases, each marked set up, partly, off, not built or the organisation's own, and a row that says whether a FIPS module does the cryptography. Kept with a digest and downloaded as JSON, CSV or Markdown, for an auditor. Evidence, not a verdict. |
| **Signed audit trail** | Every new entry of the audit trail carries the hub's signature, made with a key whose private half is sealed with the hub's web token and so is not in the database or a backup, so a change made directly in the database shows. **Check the chain** checks every entry and signature; the panel names the key's fingerprint and since when entries are signed. The hub also checks the whole trail once a day and, before each new entry, checks that the newest ones are still there; what is missing or changed becomes an entry of its own and an alert. Old entries are removed only while they still check out and only as the retention you set in the portal says, and an export, or a copy kept on a syslog server or webhook, can be checked away from the hub. See [`docs/signed-audit-trail.md`](docs/signed-audit-trail.md). |
| **Sign-in rules** | In **Settings, Security, Access and API**, sign-in rules tighten how anyone signs in: a plain-text notice before anyone can sign in, shorter sessions and a cap on browsers signed in at once, passkeys only for the hub account, a check of new passwords against known leaks, and turning off people nobody has seen for a while. A team hub can also ask its identity provider for a passkey, security key or smart card. Every rule is off, or as it always was, until an owner changes it; only a person turned off for want of use loses their keys. See [`docs/signin-rules.md`](docs/signin-rules.md). |
| **Lessons and suggestions** | Fixes that board reviews keep asking for are offered back, with how often they came up, as a memory of the project, a hub-wide memory or a line in a skill. A person keeps, edits or drops each one, and kept lessons are named in the board's prompts so the next agent avoids them. A finished session can be looked through too: **Worth keeping?** brings back at most three suggestions, each showing exactly what would change in a memory or a skill, and nothing is kept without a person. |
| **Start pages** | Each project keeps a start page that brings itself up to date: the hub writes "Where the work stands" (the latest save and its next steps, open board work, notes not merged) between two marker lines in its AI_CONTEXT.md once the project goes quiet, so any agent can pick the work up cold. Text outside the markers, and hand edits inside them, stay yours. |
| **Weekly digest** | Once a week the hub tells you what every agent did across your projects, what looks stuck and what needs you: a Status panel, plus a counts-only alert on your phones, desktop apps and chat channels, and a `digest.weekly` webhook. Read-only, and for the hub's owner. |
| **Agent keys** | Claude Code, Codex, OpenCode and other agents on a computer each sign in with their own key issued under the computer's key, so the audit trail names the agent and you can revoke one agent on one computer. |
| **Watch and steer** | Open a board task that is Underway or in Review to watch what its agent prints, send it a note, pause it, move it to review early or take it over on its computer. Anyone who can read the task can watch; only the owner and co-owners steer, and every steer is recorded. See [`docs/agent-board.md`](docs/agent-board.md). |
| **OpenCode workers** | Board work can run in locked-down Docker workers that hold OpenCode, Codex (on your ChatGPT plan) and Claude Code (on your Claude plan), with a fuller toolset, your own OpenCode config (MCP servers, instructions) tested before use, one fallback chain by provider when a model fails (resuming on the model that last worked) and any OpenAI-compatible provider you add, not only the built-in ones, Python 3.12 and 3.13 for uv, and updates that follow each deploy by themselves, as soon as the last task there ends. Codex sign-in for workers is made with a device code, so it no longer breaks when you sign in again on your own computer. |
| **Impact map** | When a library or an API changes in one project, the hub flags the other projects that use it (found by itself or set by hand), each flag with Checked, Drop and Check on the board; an API contract check names the projects a removed or changed field breaks before you approve it. A project can also keep requirements, decisions, defects and releases there, linked to the files, changes, board tasks and projects behind them, with a trace of what a change reaches and a portfolio across every project. A flag shows only to people and keys who may read both projects. |
| **Detections and flight recorder** | Detection rules open a case to review when an agent does something risky (many deletions, a key used from a new computer, bursts of refused calls). The flight recorder keeps what each agent did, encrypted and chained so a changed or removed entry shows, and exports it as evidence. |
| **Signed provenance** | Every save carries a signed record of which agent, computer, person and model made it and what it changed, checkable offline with `ssh-keygen`; an owner can require signed saves from computers that registered a signing key. |
| **Policy as code** | Export the hub's rules (access, approvals, guardrails, retention, detections and more) as one file, check it with a dry run, keep it in version control and load it on any hub, whole or not at all, as a numbered version. |
| **Search by meaning** | An optional small model that runs on the hub itself finds memories, skills and project files about the same thing even when the words differ, with Similar results under every search. Off until an owner turns it on. |
| **File editor** | Edit or add a project's files in the portal, with a diff before saving, locks, secret checks and review rules all applying. Edit opens at the line you were reading, or at the line you opened in **Who wrote this**; **Find** and **Replace** go through the file with a jump to a line, **Wrap** folds long lines and is remembered, and **Preview** shows Markdown as it will look, with **Format** for bold, italic and links, and lists that go on when you press Enter. A pasted or dropped picture is saved beside the file in the same save, and what you typed comes back after a reload with **Start fresh**. Where you and somebody else changed the same lines, choose **Mine**, **Theirs** or **Both** place by place before the ordinary review. A text file's **Who wrote this** says who last wrote each line and why, with the change, revision and task one press away; a change can be asked for at the lines and gathered into one board task, and boxes in a Markdown list are ticked in place, with Undo. See [`docs/file-editor.md`](docs/file-editor.md) and [`docs/who-wrote-this.md`](docs/who-wrote-this.md). |
| **Canvas** | A project can hold a canvas: cards with words, files, links and tasks joined by arrows and put in groups, as an ordinary `.canvas` file in the open JSON Canvas format, so every save is a revision and other programs open it too. Open **Tools**, **Canvas** to start empty or from a first map of the project made from its README, folders, open tasks and linked projects without a model, then write, join, group and tidy by mouse, finger or keys, with **As a list** for a small screen or a screen reader. What an agent or another person saves comes in while you work, card by card, and both changes stay; what you have not saved waits as a draft. **Make tasks** turns cards into board tasks, an arrow meaning "waits for", and each card then shows how its task stands; **Ask an agent** opens the Add box filled in, and **Add widget** on Home has **Canvas**. See [`docs/canvas.md`](docs/canvas.md). |
| **Marketplace** | Between hubs, off by default: an owner publishes chosen skills and plugins in a signed feed, and another hub reads what one brings before installing it. A plugin lab checks a plugin against the hub's version and tries it in a test hub of its own, so you see what an update adds before you agree. |
| **Try-it demo hub and hosted mode** | A try-it demo hub anyone can open without a key, with sample projects, resets every night. A hosted mode, off by default, runs a separate hub for each team under one control service. See [`docs/hosted-hub.md`](docs/hosted-hub.md). |
| **Operations** | A signed audit trail that shows a change made directly in the database, checked database backups that carry a label of what they hold and get a full restore test every week (encrypted once encryption is on, the recovery key is recorded and backup encryption is on) and encrypted off-disk copies that one of your computers can keep by itself, alerts that wait out an outage and name a place they could not reach, with **Try again**, in the portal, on your phone (ready-made choices, quiet hours, a tap opens the thing itself) and in the desktop app for Windows, macOS and Linux, client updates from the portal, deploy status for home computers, step by step from saved to live with the failed step shown on Home, a guided server update that rolls itself back if it fails, tests that run on a schedule on an always-on computer, recovery targets and rehearsals, support bundles with private details redacted, and incidents and drift gathered in the Work Log. |

Fresh installs include two built-in projects with readable source checkpoints: **AI Workspace Hub** (`builtin-ai-workspace-hub`) and the **AI Hub Agent Kit** (`builtin-ai-hub-agent-kit`), which holds standing rules, agent skills, memory templates and an installer. Restarts and upgrades keep your edits to them, and a built-in project you delete stays deleted.

## Quick start

Install Docker with Docker Compose v2 (`docker compose version`). On Windows or macOS, start Docker Desktop. The server doesn't need Python or Node on the host. No Docker? See [Other ways to run it](#other-ways-to-run-it).

Open a terminal in this folder:

```sh
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
```

Open **http://localhost:8080/ai/**, enter the setup code the second command printed, and create your sign-in: a passkey, or a password with an authenticator app. There is no default login. The setup code stops working once your sign-in exists.

Then write down the recovery key: **Settings, Security, Encryption**, Show the recovery key. Keep it somewhere other than this computer. Without it, encrypted backups and off-disk copies cannot be opened if this computer is lost.

You can also run `sh start.sh` on Linux or macOS, or `powershell -ExecutionPolicy Bypass -File .\start.ps1` on Windows.

<details>
<summary>Ports, your own hostname, and what stays on this machine</summary>

<br>

- The first build downloads dependencies. The setup code and the server's internal key are made locally and kept in Docker named volumes, apart from the application data.
- The gateway listens on loopback only. This package doesn't connect to anyone else's installation.
- **Port 8080 taken?** Copy `.env.example` to `.env` and change both `AI_HUB_PORT` and the port in `AI_HUB_ORIGIN`. The built-in Hub project carries the same template as `env.example`, which you can also copy to `.env`.
- **Another path than /ai?** Set `AI_HUB_PATH` in `.env` (default `/ai`): the bundled gateway serves the hub under it and the hub reads the same value. Restart the stack after a change; computers and connectors set up with the old address need the new one.
- **Your own proxy in front of the gateway:** set `AI_TRUSTED_PROXY` to its address or network, so sign-in lockouts count each person and not the proxy. `AI_OAUTH_REDIRECTS` lists further apps' exact https sign-in callbacks for MCP connectors; Claude's are allowed by default.
- **Other computers:** [`docs/other-computers.md`](docs/other-computers.md) has an easy private route with HTTPS. With your own HTTPS reverse proxy in front, set `AI_HUB_ORIGIN=https://your-hostname`, and recreate the stack. Keep the container port on loopback when the proxy runs on this computer. Other computers must use that HTTPS hostname, because their `localhost` is themselves.

</details>

### Other ways to run it

`python3 setup.py` (Windows: `py setup.py`) asks which one you want and does the setup. It needs Python 3.10 or newer; `--dry-run` shows every command first.

| | Command | Guide |
|---|---|---|
| **Without Docker**, on this computer, as a Python program | `python3 setup.py host` | [`deploy/host/README.md`](deploy/host/README.md) |
| **Docker with your own domain**, with its own HTTPS gateway and certificates | `python3 setup.py domain` | [`deploy/standalone/README.md`](deploy/standalone/README.md) |

## Connect a computer

<p align="center">
  <img src="docs/images/device-signin.svg" alt="On the new computer, aihub.py setup shows a code. You enter it in the portal, check the computer and approve it. The computer receives its own key." width="100%">
</p>

On the new computer, open the portal, go to **Connect devices, Add a computer** and press **Download the client (ZIP)**. It holds no key. Unzip all of it into a folder you keep, outside any project you sync: `aihub.py` needs the `aihubclient` folder beside it. It needs Python 3.11 or newer and no extra packages. In that folder run:

```sh
python3 aihub.py setup      # Windows: py aihub.py setup
```

The client already knows your hub's address. With a copy from anywhere else, add `--url https://your-hub/ai`.

Setup needs HTTPS, except for a hub on the same computer; `--allow-http` also allows plain HTTP to a hub on your local network, with a warning that this computer's key travels unencrypted. It prints a short code and the computer's name. In the portal, open **Connect devices**, enter the code under **Add a computer**, check that the portal shows the computer in front of you, and approve it. The computer receives its own key, already bound to it, and enrolls itself. A code lasts 10 minutes and works once. Never approve a code someone sent you.

<p align="center">
  <img src="docs/images/portal-approve.png" alt="The Add a computer card after a code is checked: the waiting computer's name, system and client version, a key name, permissions, whose key it is, and Approve this computer" width="640">
</p>

<details>
<summary>Other ways to connect, and what to do next</summary>

<br>

- **Device bundle:** in **Connect devices**, create a device client and download its bundle, then follow [`client/SETUP.md`](client/SETUP.md) on that computer. Keep the bundle and its key outside projects you sync. `setup --paste` types a key from the portal instead.
- **Several agents on one computer:** every client set up there is listed under that one computer. `python aihub.py enroll --agent codex` (or `claude`, `opencode`) says which agent a key serves, and `python aihub.py computers` lists computers and their clients.
- **MCP:** the endpoint is `http://localhost:8080/ai/mcp`. The client can install its stdio bridge into supported coding apps. Agents can save part of a file with `patch_files` (and large files in pieces with `upload_part`), check whether a save went live on a home computer with `deploy_status` and `deploy_log`, and get a project's context in one call with `brief_me`. For shared projects they also get `changes_since`, `file_history`, `lock_files`, `scratchpad_post` and `check_interference` (see [Work together](#work-together)).
- **A teammate's computer:** on a hub for more than one person, the approve card asks **Whose key** it is. Pick the person, and that computer's key reaches only their projects.
- **Unattended runs:** the Agent Kit installer lets headless Claude Code, Antigravity and Gemini CLI runs use the hub's own MCP tools and nothing else (`--no-allow-hub-tools` turns it off; `--allow-commands python3,uv` is an opt-in for named commands), so board work and quick tasks are not refused with nobody there to approve.
- **Agent Kit:** the kit step of `aihub.py update` finds the Agent Kit on your hub — the project pinned on this computer, else one already enrolled in a kit folder, else the one project of that name protected in the portal — because its installer runs on your computer, so a name alone is never trusted. Read the installer before you run it. [`client/SETUP.md`](client/SETUP.md) covers installing it and keeping your local changes.

</details>

## Hand work to another computer

<p align="center">
  <img src="docs/images/handoff-flow.svg" alt="The laptop pushes revision 9 with a note for the desktop. The hub shows the handoff waiting, then opened. The desktop picks it up and opens Codex." width="100%">
</p>

To receive handoffs, install the receiver on that computer:

```sh
python aihub.py install agent --handoff-mode notify
```

Use `--handoff-mode auto` only when you want incoming work to open by itself. `python modelswitch.py pickup` takes a handoff by hand. The receiver needs a graphical session for desktop and terminal windows, and the agent apps or terminals it launches must be installed there. Desktop composers still wait for you to press Send. [`client/DESKTOP_HANDOFF.md`](client/DESKTOP_HANDOFF.md) covers receiver and launch setup.

<details>
<summary>Receiver modes, merging, unattended runs and overflow</summary>

<br>

- **Launch modes:** automatic picks an installed desktop app or CLI for each agent. Strict desktop and terminal modes are there too. Windows starts the receiver at login, and Linux runs it as a user service with notify, auto and off modes. Choose the modes in the portal; receivers apply them at their next check-in, every ten minutes.
- **Reminders and expiry:** unanswered prompts get a few reminders, and pending handoffs expire after seven days by default.
- **Merging:** `python aihub.py sync` merges newer hub work with your local edits when they don't overlap and saves all of it, and a conflicting push can merge on its own. `--no-merge` refuses instead. Files changed on both sides wait one at a time, so only the file that needs you stops: keep yours, take the hub's, or mark one you merged yourself (`sync --mine`, `sync --theirs`, `sync --resolved`), and the rest of the folder is already saved. A file you ignore on this computer is never overwritten or deleted, and adding one to `.aihubignore` stops sharing it without removing the copies on the hub and your other computers (`push --remove-ignored` removes them). A folder that is not a Git repository follows its `.gitignore` files too, so a file they name is not newly shared.
- **Unattended runs:** `python aihub.py headless on` lets the receiver run the current project without prompts, and the sender sees running, done or failed. It lets the agent edit files, so check the CLI command on that computer first. `off` turns it off.
- **Overflow:** `modelswitch.py overflow --to COMPUTER` hands work off when every local fallback agent runs out of usage. The receiving computer picks its own models with `modelswitch.py handoff-model`. Nothing in this package turns overflow or unattended runs on for you.

</details>

## Quick tasks and routines

A quick task is just a prompt: no project, skill or memory needed. Send one from **Connect devices, Tasks** to a computer, one client or a connected app, and its reply comes back to you. Send it to **auto** and the hub picks a computer whose client is online, has the agent you asked for, still has usage left and isn't busy. The **Task inbox** there sets the tags, priorities and rules for that choice, and lists the tasks that wait or run so you can assign, reroute or withdraw one. **Talk** turns one into a conversation: write from the portal or your phone, read the answer and write back, and the next message goes on with the same agent, with pictures and files if you send them.

**Routines** keep the prompts you send often. With no schedule, a routine is a saved prompt you send with **Send now**. With a schedule, the hub sends it for you: `every 30m` or `every 6h` (15 minutes to 7 days), or a time of day such as `daily 02:00`, `weekdays 07:30` or `mon,wed,fri 18:00` in your time zone. A routine can also carry an **automation recipe**, a set job on one project (a status, a summary of the changes, a README or release notes proposal you approve, a failed-check summary or a look for duplicate board tasks) that runs on its schedule, after a save once the project is quiet, or when checks fail.

## Work together

Several agents, on your computers or your team's, can work in one project at the same time. Four things keep them out of each other's way, and **Settings, Teamwork** sets how strict each one is.

<p align="center">
  <img src="docs/images/portal-teamwork.png" alt="A project's Locks panel with three locks, on a stylesheet, a tests folder and the Setup section of the README, each with its holder and note, and the agent scratchpad below with a note, a question and its answer, and an open intent" width="760">
</p>

- **Versions of each file:** the hub records every version of every file, with the key, person and agent session that saved it. Agents read only what changed (`changes_since`), part of a file (`read_file` with a line range) or a file's history (`file_history`). Each file's **History** button in the portal lists its versions.
- **Merged saves:** a save made on top of an older revision merges onto the latest one. Files nobody else changed save as usual, and a text file two agents changed merges line by line unless they changed the same lines. Then nothing is saved and the answer lists each conflict. You can turn merging off.
- **Locks:** an agent locks a file, a folder or a section of a text file (a range of lines, or a Markdown heading) with a note on what it is doing. A lock names its holder, ends by itself after 15 minutes unless the agent asks for longer (up to 2 hours), and ends when the agent reports that it stopped. A save that touches someone else's lock gets a warning, or is refused under **Enforce**. Locked files carry a badge in the Files tab, and each project's **Settings** tab lists its locks, where you can break one.
- **Agent scratchpad:** agents post what they are about to change (an intent, with the files or lines), notes and questions, and answer each other. Right before saving, `check_interference` says whether anything changed since their starting revision and whether someone else's lock or intent is in the way. Entries stay for 7 days by default and are never part of the project's files.

### One person or more than one

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/portal-hub-mode.png" alt="Settings, Teamwork: Hub mode set to more than one person, merged saves and the start of the lock settings"><br><sub><b>Settings, Teamwork:</b> the hub mode, merged saves, locks and the scratchpad. Violet Daybreak with Halftone, light.</sub></td>
    <td width="50%" valign="top"><img src="docs/images/portal-people.png" alt="Settings, People: three people with the roles viewer, member and maintainer, their keys and projects, and a form to add a person"><br><sub><b>Settings, People:</b> each person's role, keys and projects. Lilac Tide with Contours.</sub></td>
  </tr>
</table>

A new hub is for **one person**: every key is yours, and it works as it always has, with merged saves allowed and locks that only warn.

Choose **More than one person** under **Settings, Teamwork, Hub mode** to share it:

1. Add people under **Settings, People**, each as a **maintainer**, **member** or **viewer** of the hub.
2. Add them to projects in each project's **Settings** tab, under **Members**. A person's role in a project is the lower of the two roles. A project with no members stays yours alone.
3. Approve their computers under **Connect devices, Add a computer**, and pick them under **Whose key**. Their keys reach only their own projects, and their handoffs and quick tasks go only to their own computers.

Locks default to **Enforce** on a hub for more than one person, and it gets five more controls: whether a save needs a lock, who may break locks, whether another person's saves must come from the agent session that holds the lock, whether viewers can read the scratchpad, and whether a person's save that deploys to a computer that isn't theirs waits for your approval. Disabling a person, removing a member or revoking a key ends their locks and open intents. Going back to one person asks you to confirm and lists the keys that stop working; people and memberships are kept for when you switch back.

<p align="center">
  <img src="docs/images/portal-members.png" alt="A project's Members panel: Casey Nguyen as viewer, Jordan Park as member and Riley Chen as maintainer, each with a role picker and Remove" width="640">
</p>

You sign in to the portal. The people you add work through the agents on their own computers, with the keys you approve for them. With [team sign-in](docs/team-sign-in.md) or an invite they also sign in to a page of their own, and those you make hub admins sign in to the portal, as far as their role goes.

## The portal

<p align="center">
  <img src="docs/images/portal-animations.webp" alt="A tour of the Animated look: the Projects page rising in, the sidebar marker sliding to Connect devices, a computer approved with a burst, Jump to opening a project, the tab underline sliding across Files and History, and a checkpoint saved with a burst" width="100%">
</p>

The portal opens at **http://localhost:8080/ai/**. In the **Animated** look, cards rise in as a page opens, the sidebar marker and tab underlines slide, working agents pulse, and a short burst marks an approved computer, a saved checkpoint or a sent handoff. The **Motion** switch in the Settings menu, or your system's reduced-motion setting, stops the movement and keeps the charts. The **Classic** look, also at `/classic`, loads none of it.

<p align="center">
  <img src="docs/images/portal-themes.webp" alt="The Projects page in twelve colour themes and textures, dark and light: Ember Rain with Voronoi mosaic, Signal Bloom with Flow lines, Satin Dune with Satin folds, Lilac Tide with Contours, Violet Daybreak with Halftone, Star River with Digits, Sakura Pond with Bokeh, Kelp Forest with Waves, Lantern Dusk with Engraving, Fuji Morning with Fluted glass, Aurora Field with LED dots and Snow Country with Pixel sort" width="100%">
</p>

**Colours** offers Default and 33 colour themes: gradients, and four textured gradients (Ember Rain, Signal Bloom, Satin Dune and Lilac Tide). Any of 25 textures, from film grain and halftone to Voronoi mosaic and ASCII, goes behind any theme, **Subtle** or **Bold**, in the dark, light or automatic theme. Your choice is kept in each browser.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/portal-project.png" alt="A project's Files tab: the file list with Section locked and Locked badges"><br><sub><b>A project:</b> the file list, with badges on locked files. Sakura Pond with Bokeh, light.</sub></td>
    <td width="50%" valign="top"><img src="docs/images/portal-computers.png" alt="Connect devices: computers with their clients, agents, versions and whose key each one is"><br><sub><b>Connect devices:</b> each computer's clients, agents and owner. Star River with Digits.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-tasks.png" alt="Connect devices, Tasks: a form to hand a prompt to a computer or app, the tasks sent and their answers, and the task inbox"><br><sub><b>Quick tasks:</b> hand a prompt to a computer, an app or "auto". Lantern Dusk with Engraving.</sub></td>
    <td valign="top"><img src="docs/images/portal-skills.png" alt="The Skills page in a light theme: purpose chips, the newest skills as cards, and the skill library"><br><sub><b>Skills:</b> purpose chips, the newest skills and the library. Satin Dune with Satin folds, light.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-status.png" alt="The Status page: version, uptime, storage, devices, handoffs, backups and off-disk copies"><br><sub><b>Status:</b> version, storage, backups and checks at a glance. Aurora Field with LED dots.</sub></td>
    <td valign="top"><img src="docs/images/portal-colours.png" alt="The Colours dialog: the textured gradients, the Subtle and Bold switch, and the textures"><br><sub><b>Colours:</b> themes, textured gradients and textures. Ember Rain with Voronoi mosaic.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-jump-to.png" alt="The Jump to palette listing a matching project and skill"><br><sub><b>Jump to:</b> Ctrl K or ⌘K finds any page, project, skill or action.</sub></td>
    <td valign="top"></td>
  </tr>
</table>

<sub>The screenshots show sample data: made-up projects, computers and people.</sub>

Some things worth knowing:

- **Jump to:** press Ctrl K (⌘K on a Mac) to reach any page, project, skill, common action or setting; type part of a file's name to open any file you may read, and with nothing typed it starts with what you opened last. A Settings panel is found by the same words as in Find a setting.
- **Main menu:** Home, Projects, Board, Review (the decisions that wait for you) and Talk, with Skills, Memories, Connect devices, Status and the Work Log under **More**; **Edit this menu** puts any page back in sight, and the choice is kept in this browser. On a phone the menu row steps aside while you type.
- **What's new:** the Settings menu has it just above Help, and the Help pop-up has it at its foot; both open the notes of the version this hub runs.
- **Projects:** starts with a section of panels (Status and your own page do too) that **Customize** lets you reorder, resize, remove or add to, and **Arrange** lets you rearrange by dragging a panel where you want it and pulling its edge to resize it. A widget's rows, numbers and bars open what they count, the builder starts from ready-made widgets, a number can be limited with **Warn at** and **Bad at**, and a **Cost and tokens** widget adds up what your agents used. Sort by last updated, name or most saves, and pin projects to the top. Alt+Left and Alt+Right move a pinned card. "Right now" shows today's saves, which computers are online and what is waiting for you, and **Agents now** lists each agent's state, task, person and locks.
- **Inside a project:** a size map of the files, each file's versions, change bars when you compare revisions, a change in reading order with files you can mark read and notes on a line for the agent, a revision you can name, and a preview of what pruning would keep. A text file's **Who wrote this** says who last wrote each line and why, **Tools** reaches the canvas and **Write it up**, a file or canvas you open large has a **Copy link** for its own address, files and folders can be renamed, moved, copied or removed from **More** or several at once with **Select** (F2 and Delete on a keyboard); **Replace** changes a text across the project in one save; **Edit** opens at the line you were on, with **Find** and **Replace**, a jump to a line, **Wrap**, a Markdown **Preview**, pictures pasted in, and what you typed back after a reload; a Markdown file shows its contents, a link to each heading, footnotes, call-outs and formulas, and draws its `mermaid` diagrams, JSON opens as a tree, logs mark their errors, long text opens in parts, and **Print** saves a text as a PDF; and **Days** on Projects shows what happened on a day or in a week. The project's **Settings** tab holds its access, members, locks and scratchpad, as a list of panels that open where they stand.
- **Type it once:** type `/` in a box where you write to an agent or a person to put in a text you keep, with blanks you fill in each time; **Settings, General, My words** keeps them. A reply or form you did not send comes back after a reload with **Start fresh**, and a finished task has **Use again**.
- **Skills and memories:** skills carry purpose tags you can filter by, and memories show whether they are hub-wide or per project.
- **Connect devices:** tabs for Computers, Add a computer, Apps and Tasks, activity per computer, Agents now, and how many clients have an update waiting under **Update all computers**. Each computer's id has a **Copy** button beside it.
- **Settings:** **All settings** shows the pages in one menu, with each page's parts under it: General (the hub's name and sidebar links, theme and colours), Security (Open to the outside first, then sign-in, access settings and the portal audit log), Projects (defaults for every project's state page), Teamwork (hub mode, merged saves, locks and the scratchpad), Updates (what GitHub has, how updates install and their history) and, on a hub for more than one person, People. Each page is a list of panels that open where they stand. On a phone or in a small window the menu folds into a button that says where you are.
- **Sign-in and passkeys:** add a passkey, or change your password and authenticator, on a page of its own linked from the Settings menu.
- **Your hub's name:** give the hub its own name and sidebar links. The name shows in the browser tab, beside the hub's tab icon, in the sidebar and on the sign-in pages.
- **Status:** opens with what is wrong, one line for each problem that says what to do, with **Why** for what it means and since when, and a button that fixes it or the steps only you can do. Six figures stand first (waiting and failing device tasks, the last backup, free disk, devices seen and the month's reported cost), with any other figure that asks for a look and **Show all figures** for the rest. **Checks** lists what is worth a look, with what is fine in one line that opens, and **Weekly digest** is one line with the week in short. **Back up now** stands beside **Refresh**.

## Updates and backups

**Server:** `python update.py check` says whether the hub's GitHub repository has a newer version, as a published release or as new commits pushed to a branch, and `python update.py apply` installs it (host Python 3.8 or newer). Whoever installs the hub picks the repository, the branch and which of the two to follow with `python update.py configure`. Changes you made to the package and files you added are kept: where only you changed a file it stays yours, where you both changed it the two are merged, and where you both changed the same lines the update stops before changing anything until you answer (`python update.py conflicts`, then `resolve`). Every update checks the download, snapshots the files, image and data volumes, and rolls back by itself if the new version doesn't start healthy; `python update.py rollback` returns to the version before the last update. With `python update.py auto` on a timer, **Settings, Updates** in the portal shows what is available and lets you install it, or, on a hub for more than one person, sends it to the approvals inbox for an owner's yes. See [`UPDATING.md`](UPDATING.md).

To upgrade by hand instead, back up the data and secrets volumes, then rebuild with `docker compose up -d --build --wait`. Your built-in project revisions are kept.

**Clients:** `python aihub.py update --check` compares a client with the hub's version, and `python aihub.py update` installs the new client files after hash and syntax checks, keeping the old ones as `.bak`. Changes made to a client's files on that computer are kept the same way: kept when only that computer changed a file, merged when both changed different lines, and stopped before writing anything when both changed the same lines, until `python aihub.py update --keep-mine` or `--take-hub` answers. Modules you added are never touched. Keys and settings stay. On Linux, `client/aihub-update.sh` does the same. Set `"auto_update": true` in a receiving client's `agent.json` and a running Linux receiver updates and restarts itself; Windows receivers still need a manual update. Client updates come from this server's own client source, so protect the Hub project when you turn on access restrictions. The client files it hands out — a device bundle, the portal's download links, an update — carry this hub's own address, so a computer is never pointed at another installation. They never upgrade the server.

**Backups:** the server backs up its SQLite database every 24 hours, keeps seven copies under `/data/backups`, and checks each copy's integrity and contents. Each backup carries a label (hub version, date, counts of projects, revisions, files, people, keys, skills and memories, and whether it is encrypted), and once a week the hub runs a full restore test on its newest backup: it opens on its own, matches its label, holds every file of each project's newest revision and reads back a sample of stored files. **Settings, Data, Off-disk copies** has **Test now**, and a failed test is an alert. `python deploy/verify_backup.py COPY --full` runs the same test on any computer without a hub. **Status** shows when the last backup was made and has **Back up now**. `AI_BACKUP_HOURS=0` turns the schedule off and `AI_BACKUP_KEEP` sets how many copies to keep. Once encryption is on, the recovery key is recorded as written down and **Encrypt new backups** is on (its default; all three in **Settings, Security, Encryption**), each backup is encrypted with that key, and restores open it by themselves ([`docs/encryption.md`](docs/encryption.md)); until then backups stay plain. These copies share the database's disk, so turn on off-disk copies too. To move a hub to another computer, install a new one and choose **Start from a saved backup** on its setup page, with one of these copies and the recovery key ([`docs/start-from-backup.md`](docs/start-from-backup.md)).

**Off-disk copies:** off until you turn them on under **Settings, Data, Off-disk copies**. Pick up to four places: a folder on a second disk mounted into the container (`AI_BACKUP_COPY_DIRS`), an S3-compatible bucket (AWS S3, Cloudflare R2, Backblaze B2, Wasabi or MinIO), or one of your computers, which fetches each copy with `python aihub.py backups pull --dest FOLDER` (`--keep N` sets how many it keeps) or, with `python aihub.py backups auto --dest FOLDER`, by itself about every 15 minutes, keeping the newest 7 and re-checking them every week (`backups status` and `backups check` show them; the hub alerts you if a kept copy stops matching). On a hub for more than one person only the owner's computers can hold whole-hub copies. Encrypted backups can optionally carry the key to the hub's sealed secrets, so a new hub started from one needs no secrets entered again. Every copy is encrypted with AES-256-GCM. Keep the recovery key the portal shows you somewhere safe: `python deploy/restore_backup.py COPY.aihb` opens a copy with it on any computer that has Python 3 and the `cryptography` package. A restore drill reads the newest copy back from each place and checks that it decrypts and that the database inside is whole.

**Alerts:** low disk space, failed or overdue backups, failed device tasks and silent home clients show in the portal, and receivers show hub-down and back notices. Set `AI_ALERT_WEBHOOK` to an HTTPS address to get them there too.

**Phone and chat notifications:** the **Alerts** page (Settings menu, Alerts) sends a notice to a phone or computer through its browser, or to a Discord or Slack webhook, when a handoff or quick task you sent is done or failed, an agent waits for your answer, a deploy fails, or a hub alert appears or clears. It's off until you turn it on, and messages carry only names and states, never prompts, replies, files or keys. The same page installs the portal as an app with its own icon; on an iPhone or iPad, alerts work only in the installed app (Share, then Add to Home Screen). Browsers allow these alerts only on `localhost` or HTTPS. Each destination has an **Alerts** list of ready-made choices (Only what needs me, What needs me and problems, Everything, Security only) and optional **quiet hours** in its own clock, when alerts arrive without a sound or buzz; tapping an alert opens the Board, Approvals, the failed deploy's project or Status.

**Desktop apps:** each GitHub release of the hub also carries an AI Hub app for Windows, macOS (Intel and Apple chips) and Linux (.deb, AppImage and a Flatpak for Arch, Debian, Fedora and the rest). It opens your hub in a window of its own, keeps a tray menu with the Board, Approvals and Alert settings, can start when you sign in, and with **Get alerts in this app** on the Alerts page shows the same alerts, with the same choices and quiet hours, as the computer's own notifications, also with its window closed. See [`docs/desktop-apps.md`](docs/desktop-apps.md).

**Webhooks and chat actions:** **Settings, Integrations** sends signed event webhooks to your own systems, and lets linked people act from Slack or Teams: see what waits, approve or decline, send a quick task and get a daily digest. Each person links their own chat account with a one-time code from the portal, and every action is checked against their hub role and recorded in the audit trail. See [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md).

After big changes, save a checkpoint, keep `AI_CONTEXT.md` accurate, and check the checkpoint before you end or hand off a session. Native chat history and hidden reasoning aren't synced.

## Troubleshooting

```sh
docker compose stop
docker compose up -d --wait
docker compose logs --tail 100 hub gateway
docker compose run --rm init python deploy/init.py --show-login
```

<details>
<summary>Setup code, lost sign-in and deleting data</summary>

<br>

- `--show-login` prints the setup code again, and `--new-code` replaces it before you use it.
- **Lost your passkey and password?** Run `docker compose exec hub python -m hubweb.recover --reset-factors`. It removes every sign-in method and opens setup again.
- The sign-in cookie is marked Secure, so use a browser that treats `http://localhost` as a secure address.
- `docker compose down` keeps the named volumes. **`docker compose down -v` permanently deletes this instance's database and credentials.**

</details>

<details>
<summary>Receiver problems</summary>

<br>

- Read `receiver.log` beside the device config.
- A save that did not go through shows as **Not saved** on Agents now with the reason until a later one works, and the receiver tries it again by itself, once the hub is back ([`client/SETUP.md`](client/SETUP.md)).
- Restart a receiver after updating its client files.
- On Linux, check the graphical session, notification support, the URL handler and the terminal settings.
- Keep keys, logs and private handoff transcripts out of shared source folders.

</details>

## Tests and limits

Run the server tests against temporary test data:

```sh
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest discover -s . -p test_hub.py
docker compose run --rm --no-deps --entrypoint python hub -B -m unittest test_builtin_seed
```

The Linux server suite also runs the client tests, and GitHub Actions runs the server, seed and client checks. `deploy/smoke.py` exercises a running instance, including its built-in projects and the Agent Kit install. It needs host Python, creates test records in that instance, and runs only before you create your sign-in.

- **Limits:** 20 MiB per file, 50 MiB per client snapshot and 5,000 files per project.
- **Keys:** unrestricted keys have broad access until you protect projects, restrict keys or tighten **Access settings**. By default, any key allowed to publish can publish shared skills.
- **Teamwork:** versions, merged saves, locks, the scratchpad and people (1.29.0 to 1.32.1) passed a two-person trial in 1.58.0: a test person and the owner on two computers, each with a real client and its end-of-turn hook, locks on **Enforce**, merged and conflicting saves, intents, project members and access limits, and a held deploy approved by its home computer. A team's own setup (real people, their computers and the portal in a browser) is still untried.
- **People:** only the owner signs in to the portal. The people you add work through the keys you approve for them.
- **Client sync:** `aihub.py pull`, `push` and `sync` move only the changed blocks of a file of 256 KiB or more when the other side already holds an earlier version; a smaller file, too big a change or any failure moves the whole file. A file a computer ignores stays as it is there, and a file that cannot be read is left out and named instead of holding up the rest. `aihub.py repair` rebuilds a damaged folder record without touching your files. Agents that use the MCP tools can read and save parts of files.
- **Not included:** a Git server and quota enforcement. Text that doesn't overlap merges; a file changed on both sides waits for you to keep one side, and the other files in the folder are already saved.
- **Desktop behaviour** needs checking on each receiving computer.

## What's new

<details open>
<summary><b>1.306.0</b>: the HTML a README uses is drawn, a save made in parts is one line, and saves that land during a deploy wait for one next deploy, with client aihub-1.100.0</summary>

<br>

**Markdown now draws the small bits of HTML that READMEs and other files use, a save made in parts shows as one line, and saves that land while a project is going live become one next deploy.** A centred picture or heading, a picture with a width, a part that opens (`<details>`), a simple table, `<br>`, `<kbd>` and the like are drawn as they were meant to be read instead of standing as code, while anything else stays the text it is, comments are not shown, and no style, script or outside picture gets in; a table's columns are never narrower than their longest word, so a column is no longer one letter wide. In **History**, a project's **Calendar** and **Day by day**, a save made in parts is one line, such as "4 parts", and pressing it shows each part; **Current state** on a project's Overview folds a long list of waiting note names into one line that opens. Saves that land while a project is going live join one next deploy, with the newest of them, instead of each being tested and deployed in turn, so a busy project no longer waits through a deploy for every save. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.306.0.md`](docs/releases/1.306.0.md), [`docs/easier-to-read.md`](docs/easier-to-read.md) and [`docs/day-by-day.md`](docs/day-by-day.md).

</details>

<details>
<summary><b>1.305.0</b>: texts you use often go in with `/`, what you did not send comes back, and a finished task is used again, with client aihub-1.100.0</summary>

<br>

**The texts you use often go in with `/`, a reply or form you had not sent comes back after a reload, and a finished task can be used again for the next one.** In a box where you write to an agent or a person, type `/` to pick a text you keep or one of your saved prompts, with blanks such as `{{goal}}` you fill in each time; **Settings, General, My words** keeps, changes and deletes them, and only you see them, on every device you sign in on, with no agent, key or model reading them. A reply, an edit to a task, a new task with its files, a memory, a routine or saved prompt, a checkpoint or handoff note, a quick task and a request for changes come back after a reload or a closed tab, with **Start fresh** beside them, kept in this browser for your account for 30 days. A finished or cancelled task has **Use again**, which fills in Add with its title, detail, project, priority and the files that are still here; a quick task has it under **More** with **Keep as a saved prompt**, and in Talk **Edit and send again** puts a message back in the box. Add starts in the project you are in, else the one the Board is filtered by, else the one you used last, and says which beside the button; a project opens on the tab you last used there, with a dot on **Overview** when something there needs a look. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.305.0.md`](docs/releases/1.305.0.md) and [`docs/my-words.md`](docs/my-words.md).

</details>

<details>
<summary><b>1.304.0</b>: the editor opens where you were reading, finds and replaces, shows Markdown as you write it, and keeps what you typed, with client aihub-1.100.0</summary>

<br>

**The editor opens at the line you were reading, finds and replaces, wraps long lines, shows Markdown as you write it, and keeps what you typed until you save.** **Edit** opens at the search hit you came for, the line at the top of the preview, or the line whose card you opened in **Who wrote this**; **Find** (Ctrl+F) and **Replace** go through the file, **Aa** and **Word** narrow a match, **Go to line** is there too, and Ctrl+Z takes a replacement back. **Wrap** folds long lines on the screen and never in the file, by default for Markdown and plain text and for every file on a narrow screen, and what you choose is remembered. **Preview** shows Markdown beside the text, **Format** and the keys do bold, italic and links, lists go on when you press Enter, and a picture you paste or drop is saved beside the file in the same save, never before you press Save. What you typed comes back after a reload with **Start fresh**, kept in this browser for 30 days. Where you and somebody else changed the same lines, choose **Mine**, **Theirs** or **Both** place by place, then the ordinary review; a file deleted meanwhile can be made again with your text. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.304.0.md`](docs/releases/1.304.0.md) and [`docs/file-editor.md#a-better-editor-hub-13040`](docs/file-editor.md#a-better-editor-hub-13040).

</details>

<details>
<summary><b>1.303.0</b>: diagrams an agent writes in Markdown are drawn instead of shown as code, with client aihub-1.100.0</summary>

<br>

**A diagram an agent writes in Markdown is now drawn instead of shown as code, so a plan, a flow or a sequence can be read at a glance.** A `mermaid` block becomes a picture in files, a task's review, Talk, canvas cards, a project's state page and the guides; flowcharts, sequences, states, classes, tables, pies, plans with dates, mind maps and timelines are drawn, and in a task, a skill or a memory the drawing stands under the text. It follows your light or dark theme and colours, a diagram you open **Large** moves and zooms by mouse, fingers or keys, **Show the text** goes back to what was written, and **More** has **Copy as text**, **Save as SVG** and **Save as PNG**. A diagram the hub cannot read stays as text with a sentence naming the line, never half a picture; a screen reader hears what is joined to what, and connected agents are told the hub draws diagrams. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.303.0.md`](docs/releases/1.303.0.md) and [`docs/diagrams.md`](docs/diagrams.md).

</details>

<details>
<summary><b>1.302.0</b>: long documents, logs, JSON files and changed pictures are easier to read, with client aihub-1.100.0</summary>

<br>

**A Markdown file now lists its contents and links each heading, shows footnotes, call-outs and formulas, JSON opens as a tree, logs mark their errors, long text opens in parts, and a text prints or saves as a PDF, so a long document, result or log is easier to work through.** From four headings on, a Markdown file lists its contents beside the text, or above it on a phone, and marks where you are; point at a heading and press **#** for a link that opens the file there, after a sign-in too. `[^1]` footnotes go to their note and back, a quote that starts `> [!WARNING]` (or note, tip, important or caution) becomes a named box, and `$x^2$` or `$$` formulas are drawn in the usual TeX, while prices stay prices and a formula the hub does not know stays as you wrote it; every block of code has **Copy**. JSON opens tidy, with each part opening and closing, **Find a name or a value**, **Copy path** and **Copy value**, while YAML and TOML get folds; a log shows line numbers, marks **Error** and **Warn**, keeps only the lines with a word or only errors and warnings, and jumps to the start or end. Text from 2 MB to 50 MB opens in parts in the same way (it used to stop at 2 MB), and **More**, **Print** gives a sheet with the file's name, project, revision and date, which the browser saves as a PDF. A picture that changed shows before and after, **Side by side** or with a slider, in a change's review and compare. Footnotes, call-outs, formulas and Copy also work in answers, memories and guides. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.302.0.md`](docs/releases/1.302.0.md) and [`docs/easier-to-read.md`](docs/easier-to-read.md).

</details>

<details>
<summary><b>1.301.0</b>: go through everything that waits for you, one after another, with client aihub-1.100.0</summary>

<br>

**When two or more things wait for you, Home's Needs attention now has Go through them, so you can settle one after another without going back to the list; tasks and approvals come in one order, and a task opens over the page you are on.** Press **Go through them** (Jump to finds it too): the first opens with the buttons it already had — Mark done, Send back, Approve, Decline, Start — and **Next that needs you** says how many are left. **Skip for now** leaves one for later, the end shows what you settled and what you skipped, and nothing moves on by itself. On a keyboard **n** goes on, and while a change has files you have not read it takes you to those first; what somebody else settles meanwhile drops out, new work joins at the end, and Back or Close returns Home as you left it. A task opened from Home, the bell, a project or the search now opens over that page, and closing it brings the page back as you left it. The window that shows a change has **Mark done** or **Approve**, and **Send back**, at its foot, with notes on lines or a few words; your answer counts for the version you read, so if the work changed meanwhile nothing is decided and the window shows the newer version. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.301.0.md`](docs/releases/1.301.0.md) and [`docs/one-after-another.md`](docs/one-after-another.md).

</details>

<details>
<summary><b>1.300.0</b>: any file opens by its name, a search narrows and is kept, and a text can be replaced across a project, with client aihub-1.100.0</summary>

<br>

**Any file opens by its name from anywhere, a search can be narrowed and kept, and a text can be replaced across a whole project in one save.** In **Jump to** (Ctrl+K, or Cmd+K on a Mac), type part of a file's name and press Enter; words in any order, or letters in order from three on, find it, files of the open project come first, and `board.js:120` opens the file at line 120. With nothing typed, **Recently opened** lists the last eight files, tasks, projects, conversations, canvases and pages you opened in this browser, with **Clear this list**. On **Projects**, **More filters** narrows a search to one project, one kind of file, the exact words with punctuation, and what changed since yesterday, 7 days, 30 days or a year; the search stays in the page's address through a reload and Back, **Keep this search** gives it a name, and the last five searches wait there. A project's **Files** box looks inside files line by line, with **Match case** and **Whole words**, and pressing a line opens the file there. **Replace** shows every line as it will be, lets you untick a place, a file or all of them, and saves in one ordinary save with **Undo**; locked files and the part of the start page the hub writes are left out and named, and where changes wait for review it sends one change to Approvals. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.300.0.md`](docs/releases/1.300.0.md) and [`docs/find-and-replace.md`](docs/find-and-replace.md).

</details>

<details>
<summary><b>1.299.0</b>: rename, move, copy and remove files and folders like on your own computer, with client aihub-1.100.0</summary>

<br>

**Files and folders in a project can now be renamed, moved, copied and removed like files on your own computer, one at a time or several at once, without losing anyone's work.** Each file and folder in a project's **Files** (List and Explorer) and in the Projects page's Explorer has **More** with **Rename**, **Move to**, **Make a copy** and **Remove**, and an open file has the same; a folder also has **Download as ZIP**, and on a keyboard F2 renames and Delete removes the file or folder you are on. **Select**, in the bar above the files, ticks several (going through folders as you like) to move, remove or download them as one ZIP. Before anything happens a question says what goes where, how many files that is, who else holds or is changing them, and which files name them, so you can open those and change the link. Each action is one ordinary save with **Undo** for ten seconds; when somebody changed one of these files meanwhile nothing is saved and the hub says which, while your change still goes through when somebody changed a different file, and a removed file stays in the older revisions. **History** and **Who wrote this** say where a moved file came from, with the old path opening its older versions, also when an agent or a computer moved the file without changing it. The explorer comes back to the folder you were in and, where there is room beside the list, the file you had open, in this browser. **Previous** and **Next** go through a folder's files in the large pop-up (the arrow keys too), pressing a picture shows it at its real size, and a file dropped anywhere on a project's page opens the upload list, whichever tab shows; elsewhere a dropped file no longer replaces the hub, and a line says where files go. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.299.0.md`](docs/releases/1.299.0.md) and [`docs/file-editor.md#rename-move-copy-and-remove`](docs/file-editor.md#rename-move-copy-and-remove).

</details>

<details>
<summary><b>1.298.0</b>: a link to one file or canvas, to open on any device, with client aihub-1.100.0</summary>

<br>

**A file you open large, or a canvas, now has a link of its own, so you can open it on your phone or hand it to somebody with access.** Open a file large (press it on a phone, or **Enlarge** beside the preview) and press **Copy link**; on a canvas, **Copy link** stands at the top while you look at it and under **More** while you change it. Opening the link shows the file or canvas over its project on any device, after a sign-in, and **Back** closes it and leaves the project where it was, so the folder and the scroll stay; a reload keeps it open, and **Forward** opens it again. A canvas opens to look at first and **Edit** brings back a draft, while a canvas with changes you have not saved stays open when you press Back or open another link, with a word saying why. The link gives no access by itself: whoever opens it signs in and sees only what they are allowed to see, and it shows the file as it is now, never an older revision. When the file was moved, renamed or deleted, or you have no access to its project, the hub says so in a sentence and shows the project or the list of projects, never an empty page. An older revision, a file opened from inside another pop-up and a file you open in the editor have no address. In **Day by day** a week's title now follows the order your language writes dates in, and in Projects sorted into groups a project you pin moves to the Pinned part at once. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.298.0.md`](docs/releases/1.298.0.md) and [`docs/file-editor.md#a-link-to-one-file`](docs/file-editor.md#a-link-to-one-file).

</details>

<details>
<summary><b>1.297.0</b>: a project's real history written up for a CV, a portfolio page, a status update or a handover, every sentence tied to a fact, with client aihub-1.100.0</summary>

<br>

**A project's real history can now become a write-up for a CV, a portfolio page, a status update, a handover, or answers to the questions somebody would ask about it.** Open a project, **Tools**, **Write it up**, and choose what the text is for, who reads it, how long it should be and from when; the hub gathers the facts by itself, without a model: what the project is, revisions somebody named, finished board tasks, what saves say they did, decisions, size and languages, the time it took and how many saves name an AI agent. Untick what should stay out; the fact about agents always goes along, so the text can be honest about their part. A model on your own computer or an agent on your plan writes only when you press **Write**, and the list says for each whether it stays on your computer or uses your plan; **Copy for any chat** gives you the facts and rules to paste into a chat of your choice, and **Download the facts** gives them alone. Every sentence carries the numbers of the facts behind it and pressing one shows the fact, while a sentence that names none is marked, so a claim the history does not support is easy to spot; **Edit** changes the words, **Copy**, **Download** and **Save in the project** leave the numbers out, and saving keeps the text under `docs/write-ups` as an ordinary save, or sends it for a yes where the project asks for one. Texts that look like secrets are left out, and names of computers and people, web and e-mail addresses and home folders are taken out of the facts; only the README and the start page are read, and the project's rules on where work may go hold for the writer too. Only the hub's owners can use it, each with drafts of their own. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.297.0.md`](docs/releases/1.297.0.md) and [`docs/write-it-up.md`](docs/write-it-up.md).

</details>

<details>
<summary><b>1.296.0</b>: see what happened across all your projects on any day or in any week, and copy it as text, with client aihub-1.100.0</summary>

<br>

**See what happened across all your projects on any day or in any week, and copy it as text for a stand-up, a timesheet or a lab journal.** On **Projects**, **Days**, beside List and Explorer, a year of small squares shows where the work was, darker for more; pick one and read, by project, which tasks finished, what went live, what was saved and by whom, which sessions of agents ended, memories and lessons kept, and the cost where a price is known, for one day or seven, for all projects, a group or one project, by people or by agents and computers. A finished task opens its page in the Work Log and a save opens that revision; repeating jobs and the hub's own saves are one line of numbers. **Copy as text** gives a short version or everything as Markdown, made in your browser with no model asked and nothing sent; a project's **History**, **Calendar** does the same for one project, and **Add widget** on Home has **Day by day**. Days follow your own time zone, each clock change apart, and finished deploys show only as far back as your data rules keep them. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.296.0.md`](docs/releases/1.296.0.md) and [`docs/day-by-day.md`](docs/day-by-day.md).

</details>

<details>
<summary><b>1.295.0</b>: sort a long list of projects into groups, each with its own colour and mark, with client aihub-1.100.0</summary>

<br>

**A long list of projects can now be sorted into groups, each project with its own colour and mark, so you find the right one at a glance.** Projects shows each group as a part that folds, in the list and in the Explorer, in the order you like, and what has no group stands under **Other projects**. **Projects**, **More**, **Sort into groups** offers groups worked out from the projects' names and the links between them, puts ticked projects into a group you type, and lists the projects without a save for 90 days so you can archive the ones you tick, with **Undo** after each step; on a hub with more than twelve projects and no group, one line offers this and **No thanks** puts that line away for good. Give a project one of eight colours and a mark of one emoji or one or two letters in **Edit name and description**; they stand before its name on Projects, Home, the board and in Jump to, and follow your theme. With no group made, Projects looks as it did. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.295.0.md`](docs/releases/1.295.0.md) and [`docs/projects-in-groups.md`](docs/projects-in-groups.md).

</details>

<details>
<summary><b>1.294.0</b>: a project can have a canvas of cards, files and tasks joined by arrows, saved as an ordinary file, with client aihub-1.100.0</summary>

<br>

**A project can now have a canvas: a board of cards, files and tasks joined by arrows, which you and your agents both read and change.** Open a project, **Tools**, **Canvas**, and start empty or from a first map of the project made from its README, folders, open tasks and linked projects without a model; or make one with **New file** and a name ending in `.canvas`. Write cards, pull arrows between them, group and colour them, and tidy them into layers that follow the arrows, by mouse, finger or keys, with **As a list** for a small screen or a screen reader. The canvas is an ordinary `.canvas` file in the open JSON Canvas format, so every save is a revision and other programs open it too; what an agent or another person saves comes in while you work, card by card, and both your changes stay, while what you have not saved waits as a draft. **Make tasks** turns cards into tasks on the board, an arrow meaning "waits for", and each card then shows how its task stands; **Ask an agent** opens the Add box with the canvas and its format filled in, and **Add widget** on Home has **Canvas**. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.294.0.md`](docs/releases/1.294.0.md) and [`docs/canvas.md`](docs/canvas.md).

</details>

<details>
<summary><b>1.293.0</b>: who last wrote each line of a file and why, a change asked for at the lines, and boxes ticked in Markdown lists, with client aihub-1.100.0</summary>

<br>

**Every line of a text file now says who last wrote it and why, a change can be asked for at the lines themselves, and boxes in a Markdown list can be ticked.** Open a text file in a project's **Files**, in the file explorer on Projects or from a search, and press **Who wrote this** above it: a margin shows, for each run of lines, who saved it and how long ago, and pressing a line says what was asked, what the save did, who saved it with which agent and model and the revision's name, and opens that change, the revision or the task. It goes back 200 versions or about three seconds, older lines are marked **Older**, spaces at the end of a line count as a change and a different line ending does not. Select lines and press **Ask for a change** to write what should change; notes on several files gather above the file, stay in your browser, and **Make a task** fills the board's Add box with the project, files, line numbers and the quoted lines, so nothing goes out before you press **Add**. In a Markdown preview, a box such as `- [ ] Buy milk` can be pressed when you look at the latest revision and your saves go straight in; a few presses are one save, with Undo, and if somebody else changed the line meanwhile nothing is saved. Agents get `line_history`, which says why a part of a file is there before they change it. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.293.0.md`](docs/releases/1.293.0.md) and [`docs/who-wrote-this.md`](docs/who-wrote-this.md).

</details>

<details>
<summary><b>1.292.0</b>: Quick notes keep a thought, a link or a picture in two seconds and sort it later, and only you can read them, with client aihub-1.100.0</summary>

<br>

**Quick notes keep a thought, a link or a picture in two seconds and sort it later into a board task, a task for a person, a memory or a project file, and only you can read them.** Press **q** on any page, or **New** and **Quick note** on Home, write or paste and press **Keep**, and what you typed stays in this browser until it is kept, even if you close the pop-up or lose the connection. Your notes stand under the box, pinned first and then the newest, with **Edit**, **Pin** and **Delete** under **More** and **Undo** for a delete. **Sort** fills in the box of what a note becomes — the board's Add box with the words, the project and the files, the form for a task for a person, the form for a memory, or a question for the project and file whose words go at the end of `notes/quick-notes.md` or of a file you name — and nothing is sent or saved until you press the button in that box; the note then says what it became, with a link, and waits under **Sorted** for 30 days, where **Put back** makes it an open note again. Only a board task takes the files along; a note with files that you sort into anything else stays open, so its files are not lost. Only you see them: each account on the hub has its own, an owner cannot open another person's, no agent, key or model reads them, and Ask the hub, digests and alerts leave them out; a search finds your own notes in a list of their own. **Jump to** puts **Keep as a note** last when a few words match little else, and the share sheet of an installed app on Android, or of the hub installed as an app in Chrome or Edge on a computer where the system offers it, sends a page, text or a picture to the note form, where it waits through a sign-in. **Add widget** on Home has **Quick notes** for your newest five. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.292.0.md`](docs/releases/1.292.0.md) and [`docs/quick-notes.md`](docs/quick-notes.md).

</details>

<details>
<summary><b>1.291.0</b>: Skills, Memories, the board's agents and Connect devices show what you need first, with the rest one press away, with client aihub-1.100.0</summary>

<br>

**Skills, Memories, the board's sub agents, Connect devices and a few forms now show what you use most and keep the rest one press away, so each page is quicker to read and nothing is taken away.** On **Projects**, **List** or **Explorer**, the filter, the order and **Removal guard** stand in one row instead of three. On **Skills**, six purposes come first and **more** brings the rest, the **Newest skills** row shows the three newest instead of six, and the families of similar names wait under **By the first word of the name**. On **Memories**, one sentence with the counts replaces the four tiles, and **Export**, **Import** and **Bring in** are under **More**. **Add to the board** asks for the title, the detail, the project and the priority, and puts the choices you change less often under **More choices**, whose line names what you changed. On the board's **Sub agents**, each agent keeps **Edit** and puts **Move up**, **Move down** and **Remove** under **More**, **Agents on your computers** is one line that opens with the ones listening now first, and **Type in a level** opens the form for usage left. On **Connect devices**, **Revoke** stands at the end of a computer's **Details** with a line on what it does, an app's **Key permissions**, **Networks**, **Limit to granted projects** and **Disconnect** are under its **More**, and the task inbox and the routines say in one line that they are empty, with **How the hub picks** opening the rest. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.291.0.md`](docs/releases/1.291.0.md) and [`docs/ui-redesign.md`](docs/ui-redesign.md).

</details>

<details>
<summary><b>1.290.0</b>: Keeps coming back names the test that failed and lets go of what is over, with client aihub-1.100.0</summary>

<br>

**On Status, Keeps coming back now names the test that failed and lets go of a failure that is over, so the list shows what is worth fixing.** Every deploy that ended with "Tests failed" used to be one line, whatever had failed; now each failing test is a line of its own, with what it said, and a deploy with two failing tests counts for both. The hub reads the last 14 days again once, without an alert. A failure nobody made a task for counts as fixed after eight days without it, or once the same computer has put five later revisions live, and if it comes back it stands at the top as **Came back**. A provider that wants credit (HTTP 402) is left out, like any other agent out of usage. The hub's own tests each start from a clean database, so what one test leaves behind no longer stops a deploy; this concerns only people who change the hub's code. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.290.0.md`](docs/releases/1.290.0.md) and [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md).

</details>

<details>
<summary><b>1.289.0</b>: Settings and project pages as short lists of panels that open where they stand, with client aihub-1.100.0</summary>

<br>

**Settings pages and a project's pages are now short lists of panels, each one press away, so a page reads at a glance and nothing is lost.** On every Settings page except **Updates** and **Your account**, on a project's **Settings** tab and on its **Overview**, a panel is one line with its name and what it is for: press the line to open the panel where it stands, and the browser keeps what you opened; a page or part that holds one panel shows it open, **Waiting for your yes** is open at first, and a form you typed in and closed says **Unsaved changes**. A project's **Overview** gives **Continue this project** the whole width, keeps **Save a checkpoint** closed until you need it, and shows **Board work** and the **Impact map** as one line while there is nothing in them; **Find a setting**, **Jump to** and every link still arrive at what they name and open it. On **Status**, **Why** and **Message and runs** now open as plain lines instead of on a grey bar, and the rows of a failure that has gone quiet stand under each other again. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.289.0.md`](docs/releases/1.289.0.md) and [`docs/ui-redesign.md`](docs/ui-redesign.md).

</details>

<details>
<summary><b>1.287.0</b>: a calmer Status page, with what you need first and the rest one press away, with client aihub-1.100.0</summary>

<br>

**The Status page now follows the hub's page rules: what needs you comes first, each line says one thing, and the rest waits one press away, so the page is easier to scan.** **What is wrong** is shorter: each line says what to do, and **Why** opens what it means and since when, while a problem that can lose work still says so at once. **Keeps coming back** says what failed in plain words, how often, and when it was first and last seen; the message as it came and every run are under **Message and runs**, the small bars say where the 14 days begin and end, and a failure nobody saw for three days or more is set apart under **Quiet for three days or more**. Six figures stand first (waiting and failing device tasks, the last backup, free disk, devices seen and the month's reported cost), with any other figure that asks for a look, and **Show all figures** brings the rest; **Back up now** stands beside **Refresh**. **Checks** lists what is worth a look, with what is fine in one line that opens, and **Weekly digest** is one line with the week in short that opens to the whole digest, its settings and the ones before it. With a see-through theme, the Board's **More** menu no longer opens off the screen on a phone. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.287.0.md`](docs/releases/1.287.0.md) and [`docs/ui-redesign.md`](docs/ui-redesign.md).

</details>

<details>
<summary><b>1.286.0</b>: one main menu, one Settings menu, a calmer board and project header, with client aihub-1.100.0</summary>

<br>

**Four screens now show only what you need most of the time, with the rest one press further in and nothing taken away.** A project keeps **Pin** and its revision in sight, and **Edit name and description**, **Copy this project**, **Archive** and **Delete project** wait under **More**, where Archive and Delete ask first as before. The main menu is one menu: Home, Projects, Board, **Review** for the decisions that wait for you, and Talk, with Skills, Memories, Connect devices, Status and the Work Log under **More**, and **Edit this menu** puts any page back in sight; the full menu and **Try the shorter menu** are gone, and pages you had picked yourself are kept. On the board, **Board**, **List** and **Table** are one switch with **Select** and **Add** beside it, and **Look now**, the **Work Log**, **Templates**, **Cloud agents** and the card detail choice are under **More**. Settings is one menu too, with each page's parts under it, and on a phone or in a small window it folds into a button that says where you are; **Show settings by area** is gone, and every link to a setting works as before. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.286.0.md`](docs/releases/1.286.0.md).

</details>

<details>
<summary><b>1.285.0</b>: one Home made of widgets, one place for notifications and a new look for the file explorer, with client aihub-1.100.0</summary>

<br>

**Home is now one page of widgets, notifications are in one place, and the file explorer has a new look.** Home starts with five widgets (Needs attention, Continue, In progress, Recent changes and Computers) that you can move, resize or take off, and **Add widget** opens a picker with a card for every widget, the built-in ones, yours, shared ones and ready-made ones, with a search box. The simpler Home, the Classic one and the switch between them are gone, and what only the Classic one had is in **Add widget**. If you had arranged Home yourself, you see the new one with the widgets you built still on it and a line that offers your own back, kept until you choose. The bell opens one pane with **Since you last looked**, **Coming up**, **Messages** and what is new after an update, none of which stands on Home any more. The file explorer has an icon for each kind of file, columns for type and size that sort when pressed and a preview beside the list, which shows what the folder holds and its README while no file is picked; the map of file sizes opens with **Size map** instead of standing above every file list. **Mark reviewed** is called **Mark as read**, card titles in the skill, memory and project lists fit their place, and a long project description shows three lines with **Show all**. A page left open from before the update asks for a refresh before it saves a Home layout. Nothing to do on your computers; client unchanged (aihub-1.100.0). See [`docs/releases/1.285.0.md`](docs/releases/1.285.0.md) and [`docs/widgets.md`](docs/widgets.md).

</details>

<details>
<summary><b>1.284.0</b>: a signed audit trail that shows a change made directly in the database, with client aihub-1.100.0</summary>

<br>

**Every new entry of the audit trail is now signed, so a change made directly in the database shows.** The key's private half is sealed with the hub's web token, which is not in the database or a backup, so somebody who can write to the database but does not have the token cannot change, remove or invent entries without it showing. In **Settings, Security, Audit trail**, **Check the chain** checks every entry and signature, and the panel names the key's fingerprint and since when entries are signed; the hub also walks the whole trail once a day by itself and, before each new entry, checks that the newest ones are still there. What is missing or changed becomes an entry of its own and an alert under **What is wrong**, and old entries are removed only while they still check out and only as the retention you set in the portal says. An export carries each entry's signature and the public keys, so a copy kept on a syslog server or webhook can be checked away from the hub, and compliance evidence says since when entries are signed and what the last check found. It is on by itself, nothing needs setting, and computers, agents and connected apps notice nothing. Write the key's fingerprint down somewhere else: after a new web token, a move from another hub or a restored backup, the hub says which entries it cannot vouch for. Somebody who also has the web token can still sign, and the copy sent off the hub is the record they cannot reach. Client unchanged (aihub-1.100.0). See [`docs/releases/1.284.0.md`](docs/releases/1.284.0.md) and [`docs/signed-audit-trail.md`](docs/signed-audit-trail.md).

</details>

<details>
<summary><b>1.283.0</b>: client updates that wait for your signature, and agents that run with nobody there leaving a project's own settings out, with client aihub-1.100.0</summary>

<br>

**A computer can now take a new client only after you signed it, and an agent that runs with nobody there leaves a project's own settings out.** On a computer where you switch it on, a new client, the Agent Kit's installer and the Docker workers' files are taken only with a signature made by a key you hold, so taking over the hub is not enough to put another program on your computers; `python aihub.py signed-updates` shows what changed before you sign, and the hub never has the key. **Computers** says which computers wait for your signature, an alert names the client that waits, and they keep working and syncing with the client they have until you sign, after which computers that update by themselves follow, one first. On a hub for more than one person, each person has keys and signatures of their own. Signed updates are off until switched on, on each computer by itself. An agent that runs with nobody there — an unattended hand-off, a session continued with your answer from the hub, or a Docker worker — now leaves out the hooks, tool servers, plugins and permissions a project carries for Claude Code, Codex or OpenCode, closing a way for anyone who can save to a project to start a program on the computer that works on it alone. Your own settings on the computer, the hub's tools and your sign-ins stay, and a project without such files runs as before; `python aihub.py project-settings allow` lets those files in, as they are on that computer, and `project-settings` shows what a project carries. Antigravity, Gemini, Qwen and agents you added yourself run as before. Compliance evidence says how many computers ask for a signature. See [`docs/releases/1.283.0.md`](docs/releases/1.283.0.md), [`docs/signed-updates.md`](docs/signed-updates.md) and [`docs/project-agent-settings.md`](docs/project-agent-settings.md).

</details>

<details>
<summary><b>1.282.0</b>: stricter sign-in rules of your own, a stronger sign-in at your provider, and the hub's code scanned for known faults, with client aihub-1.99.0</summary>

<br>

**Signing in can now be made stricter, for a workplace's rules or your own, and the hub's code is scanned for known faults on GitHub.** In **Settings, Security, Access and API**, the **Sign-in rules** panel offers a plain-text notice before anyone can sign in, shorter sessions and a cap on browsers signed in at once, passkeys only for the hub account, a check of new passwords against known leaks, and turning off people nobody has seen for a while; a team hub can also ask its identity provider (Okta, Entra ID, Login.gov, Keycloak) for a passkey, security key or smart card, and turn away a sign-in that does not carry it. Every rule is off, or as it always was, until an owner turns it on, and only a person turned off for want of use loses their keys. From this version a **new** password is refused when it is little more than a well-known word, a pattern such as `123456789012`, or the hub's own name, while passwords in use keep working. A new GitHub workflow looks through the code, the Python packages and the image on each push to main and every Monday, lists what it finds in the repository's Security tab or the log of the run and never holds up a release; every outside Action is now named by commit, so a moved tag cannot change what builds the hub. Compliance evidence now reports the rules as they are set, and the deploy page check can run in a container with no internet, so the new version's code does not run as a program on the computer that deploys it. See [`docs/releases/1.282.0.md`](docs/releases/1.282.0.md) and [`docs/signin-rules.md`](docs/signin-rules.md).

</details>

<details>
<summary><b>1.281.0</b>: the hub's cryptography can run in a FIPS 140-validated module for rules that ask for one, with client aihub-1.99.0</summary>

<br>

**A hub can now run its cryptography in a FIPS 140-validated module, for people whose rules ask for one.** A second image runs the hub and its HTTPS gateway on the OpenSSL FIPS Provider that NIST lists on certificate #5586, and the hub refuses to start there when any of its own cryptography is not using that module. On the ordinary image nothing changes: the same encryption, sign-in, computers and apps. In **Settings, Security, Encryption**, a **FIPS mode** panel names the module, its version and certificate, says what to do before you switch and says what stops afterwards; **Get ready** moves your password to PBKDF2 at your next sign-in, which a FIPS module requires, and from then on a hub older than 1.281.0 no longer takes that password. In FIPS mode, alerts to phones and browsers (Web Push) and carrying a conversation to another computer are refused in words, because neither has an approved form; chat, webhook and desktop alerts go on. Compliance evidence now reads the module the hub really runs on: it stays a gap on the ordinary image and is never more than partly covered on the FIPS image. Do not go back below 1.281.0 after a switch, and if you have no passkey, press **Get ready** and sign in once before you switch. See [`docs/releases/1.281.0.md`](docs/releases/1.281.0.md) and [`docs/fips.md`](docs/fips.md).

</details>

<details>
<summary><b>1.280.0</b>: an old conversation with an agent found on any of your computers and picked up again, with client aihub-1.99.0</summary>

<br>

**An old conversation with an agent can now be found on whichever of your computers it happened, and picked up again.** Write a few words in **Find a conversation**, in Talk, under Connect devices or in Jump to, or in the last row of Everything search, **Look in conversations on your computers**; each computer you switched on with `aihub.py find on` looks through what you and Claude Code, Codex or OpenCode said there, and the best matches come back, usually within ten seconds. A conversation Talk knows opens there; for any other, the page gives the command to type on its computer, and on a computer itself, `aihub.py find nginx redirect` searches that computer and `aihub.py find open <mark>` goes on with a result; both work at once and send nothing. The hub gets the agent, the folder's name, the title, the time and one line about each result, with secrets taken out, keeps them in memory for ten minutes at most and never writes them down. Only owners search, and only their own computers; no agent or key can. A computer that is off, not switched on or has an older client is listed with the reason. Run `aihub.py update` on your computers (client aihub-1.99.0). See [`docs/releases/1.280.0.md`](docs/releases/1.280.0.md) and [`docs/find-a-conversation.md`](docs/find-a-conversation.md).

</details>

<details>
<summary><b>1.279.0</b>: one list of tool servers and permissions for the agents on every computer, applied there after your yes, with client aihub-1.99.0</summary>

<br>

**Your agents can now keep the same tool servers and permissions on every computer.** In **Settings, Infrastructure, Tools and permissions** you list the tool servers (MCP) your agents may use and the commands and tools they may use without asking, after asking or never; each computer shows every line that would change in Claude Code, Codex, Gemini CLI and OpenCode, and `aihub.py tools apply` asks there before writing it, with `aihub.py tools undo` to put the files back as they were. A key is named, never held: each computer keeps its value and fills it in when a server starts. After `aihub.py tools report on`, a table shows which server is on which computer and where it is alone, and `aihub.py tools check` says when a server's tools are new, gone or worded anew since you allowed them. Off until you use it; entries of your own stay, an agent that cannot keep a "never" says so, and a rule matches how a command begins. Run `aihub.py update` on your computers (client aihub-1.99.0). See [`docs/releases/1.279.0.md`](docs/releases/1.279.0.md) and [`docs/tools-and-permissions.md`](docs/tools-and-permissions.md).

</details>

<details>
<summary><b>1.278.0</b>: the errors an app's log has since a deploy that were not there before, ready to give to an agent, with client aihub-1.99.0</summary>

<br>

**A project that a computer deploys into Docker now says which errors its log has since a revision that were not there before.** A project's **Tools, New errors** says "KeyError: 'total', since revision 42, 18 times", with each error's state: new, handed to an agent, fixed after a day without it, or ignored. **Give it to an agent** opens the board's Add box filled in with the error and the files that changed in that deploy, those in its stack first; nothing is made until you press Add. There is one alert for a deploy, with the number and never the words, and none when the release safeguards already named them. The computer takes out passwords, keys, addresses, ids and numbers before anything leaves it, and never the log itself. Off until an owner turns it on; the first hour only learns what is usual. Run `aihub.py update` on your computers (client aihub-1.99.0). See [`docs/releases/1.278.0.md`](docs/releases/1.278.0.md) and [`docs/new-errors-after-a-deploy.md`](docs/new-errors-after-a-deploy.md).

</details>

<details>
<summary><b>1.277.0</b>: see what is not saved yet on which computer, and save it from the portal, with client aihub-1.99.0</summary>

<br>

**Each project now says how much work on its computers the hub does not have, and one press saves it.** The top of Overview says "Laptop: 6 changed files not saved since yesterday 18:20, at revision 40 (3 behind)", for every computer that holds the project's folder, with how many files are changed, new or deleted; **Save it now** asks that computer to do the save it makes at the end of an agent's turn, fetching and merging newer work first and writing nothing over, with the usual checks and deploy, and the answer stands on the page. While an agent works there it asks first, a computer that is off does it when it is back, and Home has one quiet line only when something has waited for more than a day. An agent's text on another computer says where unsaved work sits. The hub hears counts and times, and a folder's name, but no file names unless a save fails. Turned off for a computer in its Details or with `aihub.py unsaved off`. Run `aihub.py update` on your computers (client aihub-1.99.0). See [`docs/releases/1.277.0.md`](docs/releases/1.277.0.md) and [`docs/not-saved-yet.md`](docs/not-saved-yet.md).

</details>

<details>
<summary><b>1.276.0</b>: everything that runs by itself on one page, and a person as a step in a flow, client unchanged (aihub-1.98.0)</summary>

<br>

**Everything that runs by itself is now on one page, and a person can be a step in a flow.** In a project's **Tools**, **Runs by itself** (it was called Automation) lists flows, routines, rules, addresses from outside, tests, checks and repeating work, with what starts each, how its last run ended, when it runs next and a switch for each; for the whole hub the same page comes first in **Settings, Tasks and board**; what holds everything back stands at the top with the reason. **New** makes a flow from its name and its first step, without a routine first. A flow's step can be a person: it gives them a task and waits, what they write goes on to the next agent as a quote, and if they are late or cannot the flow stops and tells you or goes on if you said so. A rule can give a person a task too, and can start when a person's task is done or late. Pins to Automation still work, and only owners make flows and rules that give people tasks. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.276.0.md`](docs/releases/1.276.0.md) and [`docs/runs-by-itself.md`](docs/runs-by-itself.md).

</details>

<details>
<summary><b>1.275.0</b>: a Work Log, board and Home that stay fast with thousands of finished tasks, client unchanged (aihub-1.98.0)</summary>

<br>

**The Work Log, the board and Home stay fast with thousands of finished tasks.** With 6,000 finished tasks a search took half a second in our measurements; it now takes about 16 to 50 thousandths of a second, and how work went is about 15 times faster. The board asks the database about 60 questions instead of 1,200 each time it is shown, which matters most with PostgreSQL. How work went also left out the newest tasks when a period had more than 3,000; it now counts the newest 3,000, so its numbers can change on a busy hub. Nothing changes on screen and there is nothing to switch on; after the update the hub prepares its history in the background, a few minutes for 6,000 tasks, and until then a filtered search is as slow as before and right all the same. What it keeps for this holds no words of your tasks and goes with the task. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.275.0.md`](docs/releases/1.275.0.md) and [`docs/work-log.md`](docs/work-log.md).

</details>

<details>
<summary><b>1.274.0</b>: let work wait for room in a plan and use up what the reset would lose, client unchanged (aihub-1.98.0)</summary>

<br>

**Work you are not in a hurry for can wait for room in a plan and use up what the plan would lose at its reset.** Tick **When there is room** on tasks, items and routines that can wait: they go out shortly before a plan resets, only while enough of it is left. You set how much must be left, how long before the reset, at which hours, how many a day, and what stays for you; they go one at a time, the next waiting for the last to end and for a newer reading, or set a day after which it goes out in any case. A task says why it waits, and so do the seven days. Off until you tick a plan in **Settings, Tasks and board**; until then marked work waits. Only Claude Code says by itself what it has left, when it is used in a terminal with the AI Hub client, and without a reading from the last 6 hours marked work waits. Plans paid by use never count. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.274.0.md`](docs/releases/1.274.0.md) and [`docs/when-there-is-room.md`](docs/when-there-is-room.md).

</details>

<details>
<summary><b>1.273.0</b>: say how much may wait for you, and agents stop adding more, client unchanged (aihub-1.98.0)</summary>

<br>

**You can say how much may wait for you, and agents stop adding more.** While as many things in a project as you allow wait for your look, agents start nothing new there and finish or repair what is open, and each thing you decide frees one place. A waiting task, the top of the board and Home say "5 things in this project wait for you", and **Show them** lists each with a link. **Send it now** lets one task go all the same, and tasks you add with the priority First go out too. Set it for the hub in **Settings, Tasks and board**, or for one project in its **Tools, Runs by itself**; maintainers set it for their projects on their own page. Off until you pick a number. What you paused or put off does not count, and neither do reviews that agents do. You get one alert when the number is reached, not one for each task. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.273.0.md`](docs/releases/1.273.0.md) and [`docs/waiting-for-you.md`](docs/waiting-for-you.md).

</details>

<details>
<summary><b>1.272.0</b>: new packages are looked at before they come in, client unchanged (aihub-1.98.0)</summary>

<br>

**A new package is looked at before it comes in.** When a change adds an npm or Python package, the hub says if it does not exist, is days old, has a name one letter from a well-known one, runs a script on install, or comes from another place. The change, the board's own merge and the deploy can wait for your yes, or it is only shown. It is off until you switch it on in a project's **Settings, Dependencies, New packages**; one button does it for every project with dependency checks, and names are then asked from npm, PyPI, deps.dev and OSV. You set how old a package must be, 3 days at first, and a version that repairs a known issue goes through. A yes is remembered and can be taken back, with two lists for each project: always fine and never asked about. What a project already has counts as known; Rust, Go and PHP packages are named but not looked at; and what could not be asked is said and tried again. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.272.0.md`](docs/releases/1.272.0.md) and [`docs/new-packages.md`](docs/new-packages.md).

</details>

<details>
<summary><b>1.271.0</b>: take one piece of finished work back out and keep everything saved after it, client unchanged (aihub-1.98.0)</summary>

<br>

**Take one piece of finished work back out, and keep everything saved after it.** On a finished board task, a whole item, or one revision in a project's History, **Take this work back out** shows what it changed, what stays, which later tasks changed the same files and which other projects use them. Where later work stands on the same lines, you see both texts and who changed them, and for each file you leave it, take the old lines back or ask an agent to do it. The result is a proposed change, not a save: it waits for your yes and passes the project's checks, and the task then says "Taken back out in revision 57." **Put it back** does the opposite on top of what came later. What is already deployed, data in databases and sent messages are not taken back. A file without a last line break no longer gets two lines joined on the clash screen. Client unchanged (aihub-1.98.0); nothing needs updating on your computers. See [`docs/releases/1.271.0.md`](docs/releases/1.271.0.md) and [`docs/take-work-back-out.md`](docs/take-work-back-out.md).

</details>

<details>
<summary><b>1.270.0</b>: one page for everything open to the outside, with its last use and Close, client unchanged (aihub-1.98.0)</summary>

<br>

**Every way into the hub that somebody opened is now on one page.** **Settings, Security, Open to the outside** (the first page there) lists every way in, among them share links, progress pages, addresses that start work, calendar addresses, open previews, chat apps, issue trackers, other hubs, admin API keys, connected apps and every computer's key, with what each lets in, who opened it, when it was last used and when it ends, and never the address or the key itself. Rows opened by someone who has left, not used for 30 days or with no end date stand first, and each row that can be closed has **Close** (or **Pause** for an issue tracker), which asks first and says what stops; an owner can also **Close every link and page** at once, and a figure on **Status** counts what is open. Below the list stands what the hub sends to: webhooks, issue trackers, Git links and other hubs. Owners, security admins and auditors see the page, and auditors close nothing; no computer or agent can read it. No link, page, address or key was opened or closed by this update, and nothing needs setting. See [`docs/releases/1.270.0.md`](docs/releases/1.270.0.md) and [`docs/open-to-the-outside.md`](docs/open-to-the-outside.md).

</details>

<details>
<summary><b>1.269.0</b>: a shorter What's new card, Thinking in a panel of its own, a project's Tools in groups, and words that say what a choice does, client unchanged (aihub-1.98.0)</summary>

<br>

**The portal now says more in fewer words.** After an update the **What's new** card names up to four changes in a line or two, with **See all changes** for the rest, instead of a short list of what each change does. **Thinking** has a panel of its own in **Settings, General**, right after Setup and routing, and **Find a setting** takes you there. A project's **Tools** stand in four groups — Test and check, Rules, Look and share, Release and undo — the menu stays inside the window and scrolls, and Home and End go to its first and last tool. Approvals says in a sentence or two everything that can wait for your yes, by kind, and under **When an agent goes in circles**, in Settings, Tasks and board, a line says what your choice does, so you know what will wait and what will change before you pick. Nothing to update on your computers. See [`docs/releases/1.269.0.md`](docs/releases/1.269.0.md) and [`docs/how-hard-agents-think.md`](docs/how-hard-agents-think.md).

</details>

<details>
<summary><b>1.268.0</b>: how hard each agent thinks for each kind of work, a step higher after a failed try, and what each step cost, with client aihub-1.98.0</summary>

<br>

**Small tasks can now think little and hard ones much.** In **Settings, General, Setup and routing**, **Thinking** gives each kind of work — planning, small and big tasks, fixes, reviews, README refreshes and routines — a step of low, medium, high, highest or as set on the computer, and **Suggest** fills in a start that you change and save. One step higher after a failed try is a tick, off as installed, and a single agent on the board, a whole new item in **Add to the board** and one task already there can each be set too, the most exact choice winning. The card says "Thinking: high", a task's pop-up says which step its last run used and by which rule, and **How work went** and the cost ledger show each step's runs, how many passed at first look and about what they cost where that is known; an evaluation can run one model at both steps to compare them. As installed nothing changes, and only owners choose: nothing an agent writes changes a step. It works for Claude Code and Codex everywhere they run, and OpenCode on a computer; OpenCode in Docker, cloud agents and other agents run as before, and an agent that doesn't know the option starts its run once more without it. Run `aihub.py update` on the computers that do the work (client aihub-1.98.0). See [`docs/releases/1.268.0.md`](docs/releases/1.268.0.md) and [`docs/how-hard-agents-think.md`](docs/how-hard-agents-think.md).

</details>

<details>
<summary><b>1.267.0</b>: a board run that repeats the same step is paused and you are asked what to do, client unchanged (aihub-1.98.0)</summary>

<br>

**An agent that goes in circles is now paused and you are asked.** While an agent on a board task repeats the same step without getting anywhere — the same command and answer 6 times, the same error 6 times in 20 steps, or the same 2 to 4 steps 5 times round, each only while no file changed in between — the card first says so and nothing stops. When it goes on, the agent is paused, the task moves to **Needs you** with one alert that says what repeats, how often and since when, and you press **Go on**, **Send a note**, **Move to review** or **Stop**; with no answer for 2 hours it is stopped, and nothing unfinished goes into the project or starts a review. A test run again after an edit, a long build, waiting for a job, or a key pressed again in a browser is not a circle, and when unsure nothing happens. Board settings, **When an agent goes in circles**, can only tell you, or do nothing. It works for Claude Code, Codex and OpenCode; for OpenCode only the commands it runs count, and one line leaves the computer with secrets taken out. Client aihub-1.98.0 is needed on the computers that do the work. See [`docs/releases/1.267.0.md`](docs/releases/1.267.0.md) and [`docs/going-in-circles.md`](docs/going-in-circles.md).

</details>

<details>
<summary><b>1.266.0</b>: bring files back as they were before an agent worked in a folder, client unchanged (aihub-1.98.0)</summary>

<br>

**Files an agent wiped before they were saved can now be brought back.** Before an agent works in a project folder, the computer keeps a copy of that moment; in the project, **Tools**, **Undo on a computer** picks the computer and the time and brings the files back into a new folder beside the project's, or in place after the computer says how many files would change and you say yes. An undo can be undone, since the folder is kept as it is before anything comes back, and `aihub.py undo` does the same from a terminal. It is on from the start, keeps up to 2 GB for 7 days on each computer, and is turned off in **Computers, Details** or with `aihub.py undo off`; the copies stay on the computer, `.env` files too, and the hub hears times and counts and no file names. The next save from that folder sends the files you brought back to the hub, and it brings back files, not databases. Run `aihub.py update` on the computers (client aihub-1.98.0). See [`docs/releases/1.266.0.md`](docs/releases/1.266.0.md) and [`docs/undo-on-a-computer.md`](docs/undo-on-a-computer.md).

</details>

<details>
<summary><b>1.265.0</b>: your computers follow a hub release by themselves, one first and then the others, with client aihub-1.98.0</summary>

<br>

**Your computers can now follow a hub release by themselves, one first and then the others.** A switch in **Computers**, **Update by themselves**, off until you set it, sends a newer client to one computer first; once it has run 10 good minutes there, the others follow one at a time, each when nothing runs on it, and one that is off follows when it is back. A new client that does not start, keeps failing or cannot reach the hub gives way to the version before, a cut-off update is put right at the next start, the round stops, and one alert says so with **Try again** and **Leave it**. The page says how each computer stands: done, next, off, pinned, or why it is left alone. On a hub for several people each person has the switch for their own computers. Run `aihub.py update` once more on each computer for client aihub-1.98.0; from then on it can go by itself. See [`docs/releases/1.265.0.md`](docs/releases/1.265.0.md) and [`docs/updates-by-themselves.md`](docs/updates-by-themselves.md).

</details>

<details>
<summary><b>1.264.0</b>: look at the leader's plan before work goes out, and see what each agent took for granted, client unchanged (aihub-1.97.0)</summary>

<br>

**You can now look at the leader's plan before any of its work goes out, and see what an agent took for granted afterwards.** Tick **Look at the plan first** in **Add**, or set it for big items or always in the board's settings: **Needs you** and Approvals then show "Plan ready" and nothing of the plan is on the board before you change a task, drop one, move them, join two or add one and press **Start**, or write a note and ask for a new plan. A finished task lists what its agent assumed; **Right** is a mark, and **Wrong** with what it should be sends the task back with your sentence; **Keep as a rule** turns one into a rule for the tasks after. As installed no plan waits, and asking for a new plan is one more planning run that the hub names before you press. Work that already got your yes does not ask for a second one, and an agent may leave out something it assumed. Nothing to update on your computers. See [`docs/releases/1.264.0.md`](docs/releases/1.264.0.md) and [`docs/agent-board.md`](docs/agent-board.md).

</details>

<details>
<summary><b>1.263.0</b>: what you decide once reaches every agent, and small decisions take one press, client unchanged (aihub-1.97.0)</summary>

<br>

**What you decide once now reaches every agent, and small decisions take one press.** The project decisions, now called **Rules for agents**, also reach agents you run by hand when they ask the hub at the start, and quick tasks, conversations and routines about a project, and a rule can hold for every project. What you ask for in a review — "always name the unit" in Request changes or in a note on a line — is offered as a rule by itself, while "Typo here" is not offered, and an agent's review must ask for the same thing twice before it waits for you, with what it asked once under **Seen once**. Lessons, suggestions and memory changes can be ticked several at a time in Approvals or on Home, then kept or dropped together, with one **Undo** for what you dropped. The hub cannot tell whether an agent follows a rule, and rules are never written into a project's files. Nothing to update on your computers. See [`docs/releases/1.263.0.md`](docs/releases/1.263.0.md) and [`docs/project-decisions.md`](docs/project-decisions.md).

</details>

<details>
<summary><b>1.262.0</b>: alerts that open the thing they are about, one alert for one fault, and computers that come and go, client unchanged (aihub-1.97.0)</summary>

<br>

**Alerts now open the very thing they are about, and a fault is told once.** Tap an alert on a phone, in the desktop app or in chat, where Slack, Teams and Discord get an **Open it** link, and you stand in that board task, that decision, that conversation, that routine, that task for a person or that line on Status; if it was settled meanwhile, its list opens and says "That is already settled." In **Computers, Details** you say whether a computer is **Always on** or **Comes and goes**, so a laptop that sleeps is no fault and you hear once, with what waits, when work has waited an hour for it. A deploy, a check before going live or a check at the Git host that fails the same way again says nothing until the 5th and 25th time, a different failure is told at once, and "Works again" comes once; a failure that says nothing to go by ("exit status 1") is always told. The days that tasks for people are due stand in the seven days, as "A task is due" in your calendar feed, and as a number in the daily and weekly digest and the chat command `waiting`. The line about failed work on Home and Status counts only what still fails and names it. Nothing to update on your computers. See [`docs/releases/1.262.0.md`](docs/releases/1.262.0.md), [`docs/phone-alerts.md`](docs/phone-alerts.md) and [`docs/other-computers.md`](docs/other-computers.md#always-on-or-comes-and-goes).

</details>

<details>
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

Each release now carries **desktop apps**: a Windows installer, one Mac app for Intel and Apple chips, and for Linux a .deb, an AppImage and a Flatpak that runs on Arch, Debian, Fedora and the rest. The app opens your own hub in a window of its own (you sign in on the hub's page as usual), keeps a tray icon with the Board, Approvals and Alert settings a click away, can start when you sign in, and keeps running in the tray when its window is closed. In the app, Alerts offers **Get alerts in this app**: it gets the same choices and quiet hours as a phone and shows them as the computer's own notifications, fetched with a token only the app holds, which opens nothing else on the hub. With an updater key in the repository's settings the apps update themselves from the release. A new GitHub workflow builds them after each release and adds them to it with checksums.

</details>

<details>
<summary><b>1.110.0</b>: board reviews read the code and check the UI, workers get your skills, and Docker workers can reach the sites you allow, client aihub-1.55.0</summary>

<br>

The board's reviewer now looks at what a task changed, not only at the agent's answer, and names the file and line in each fix it asks for. When the work looks like UI work, it also checks that the UI looks finished, works at phone and desktop widths, has loading, empty and error states and can be used by keyboard, against the UI skills in your skill store (their core rules go into the review prompt, so a leader without hub tools has them too). Each work prompt names the skills from your store that may fit, and OpenCode workers in Docker get a read-only copy of the whole skill store. Both are board settings, on by default. Docker workers stay offline unless you allow sites: a project's **Settings, Internet for Docker workers** lets its owner choose the sites OpenCode work may reach over HTTPS (npm and PyPI are ticked by default; GitHub, Go, Maven and Rust crates can be added, any removed, and others added by name), the gateway blocks everything else, and a worker's result names any site it was refused. Run `aihub.py update` on computers that run Docker workers, copy the new `deploy/opencode` files and rebuild the worker image, which now also has Python 3 ([`docs/agent-board.md`](docs/agent-board.md)).

</details>

<details>
<summary><b>1.109.0</b>: alerts on your phone are easier to live with: ready-made choices, quiet hours and a tap that opens the right page, client unchanged (aihub-1.54.4)</summary>

<br>

Each phone, computer or chat channel in **Alerts and notifications** has an **Alerts** list (Only what needs me, What needs me and problems, Everything, or Security only) that sets the boxes below it in one step; people get the same list for their own phones on their own page. A phone or computer can have **quiet hours** in its own clock, such as 22:00 to 07:00: alerts then arrive without a sound or buzz, while admin alerts still sound. Tapping an alert opens the place where you act on it (the Board, Approvals, the failed deploy's project, or Status), and an open hub moves there instead of opening a second window. "A task on the agent board needs you" and "An item on the agent board is done" are now separate choices (places that had board alerts keep both), the same alert twice replaces the first, alerts that need you are sent as urgent, and Android shows the hub's shape in the status bar. No separate phone app is needed: the installed portal already gets these alerts on Android and iPhone.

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

A new hub's setup page now asks how you want to start: **Start fresh**, or **Start from a saved backup**. Choose a backup the old hub made (plain or encrypted) and enter its recovery key; the file goes up in 8 MiB parts that survive a dropped connection, the hub runs the full restore test and shows what the backup holds, then restarts with it as its database: projects and history, people and keys, skills, memories, settings and the board. The recovery key wraps the old hub's data key again under the new hub's web token, and opens the carried key to sealed chat and webhook secrets when the old hub's backups carried it. You can keep the old sign-in or make a new one (passkeys only work at the address they were made for). A hub with projects or keys of its own is never replaced, and the new hub's own empty database is kept aside in case you want to go back. `python -m hubstore.start_from stage FILE` does the same from a command line. Not tried yet on a real install or with a large real hub.

</details>

<details>
<summary><b>1.105.0</b>: board work in Docker projects merges by itself after its review, and several OpenCode tasks run at once, client aihub-1.54.3</summary>

<br>

When an OpenCode worker in a Docker project finishes a task and its review has run, the board now lands the change in the project by itself, the task moves on and the tasks waiting on it start. A change that no longer applies cleanly waits for you in Approvals or on the clash screen with the reason, and deploying still asks for your yes; turn **Merge each task's work into the project by itself** off in the board's settings to approve each change by hand. A computer that runs the OpenCode stack can take up to three Docker tasks at once, each in its own containers (1 to 10 in the board's settings); more at once spends your model provider's allowance faster. 1.104.4 to 1.104.10 make that work dependable: workers are told their container has no internet and which files the hub never keeps, and keep to their own task; a task that used up its provider requests for one attempt, or failed on every agent that could take it, ends in **Needs you** with the reason. With client aihub-1.54.3 (`python3 aihub.py update`) a run stopped at its time limit says so, a failed run keeps its output on that computer so the cause can be found, and a failed review no longer throws away finished work.

</details>

<details>
<summary><b>1.104.0</b>: full backups you can check, and copies a computer keeps by itself, client aihub-1.54.0</summary>

<br>

Every backup now carries a label: the hub version that made it, when, how many projects, revisions, files, people, keys, skills and memories it holds, whether it is encrypted and which recovery key. **Settings, Data, Off-disk copies** shows it for each kept backup. The hub runs a **full restore test** on its newest backup every week and when you press **Test now**: the copy opens on its own, matches its label, holds every file of each project's newest revision and a sample of stored files still matches its checksum. A failed test is an alert, and the off-disk restore drill runs the same test. Client aihub-1.54.0 (`python3 aihub.py update`) lets the computer you picked for off-disk copies fetch each new copy about every 15 minutes (`aihub.py backups auto --dest FOLDER`), keep the newest 7 and re-check them every week, and the hub alerts you if one stops matching. Optional, off by default: encrypted backups can carry the key to the hub's sealed secrets. Not tried yet on a real computer fetching by itself, a real network share or a large real hub. 1.104.1 to 1.104.3 fix the board's leader for Docker projects and let it be set to a full model name such as Claude-Opus-5-5.

</details>

<details>
<summary><b>1.103.0</b>: a file explorer, Markdown previews, and optional recovery for interrupted board work, client aihub-1.53.0</summary>

<br>

The **Projects** page and each project's **Files** tab have **List** and **Explorer** chips. List keeps what you had. Explorer shows every project as a folder (on the Projects page) or a project's folders first with their file counts and sizes (on the Files tab), with breadcrumbs, an Up row, arrow keys, a filter for the folder you are in and everything under it, sorting by name, size or type, and a preview pane. Home has a **File explorer** button that opens it, and your choice is kept in the browser. **Ask to trim files** sends a request to the board asking the leader to propose which files to merge or remove, for a whole project or the folder you are in; nothing goes until you approve the plan, and the removal guard still applies. `.md` files now preview rendered (headings, lists, tables, code, links, images from the same project) with a **Source** button; raw HTML stays text and only http, https and mailto links open. Home also gained a form to continue a project, and the widgets moved onto it. Client aihub-1.53.0 (`python3 aihub.py update`) adds `push --only` to save chosen files and keep other local edits for later, detects which CLI session an agent runs in (`--agent`), and queues one snapshot while offline and resends it on reconnect. Opt-in, off by default: Docker development environments and OpenCode project workers, recovery of interrupted board work through leases, and board-completion approval before a project's sync is deployed. Not tried yet in a real browser or on a live Docker host.

</details>

<details>
<summary><b>1.102.0</b>: encryption for stored secrets and backups, warnings and optional blocking for keys sent over plain HTTP, client aihub-1.40.1</summary>

<br>

**Settings, Security, Encryption** shows what the hub keeps encrypted, whether its data folder sits on an encrypted disk, and any computer whose key reached the hub over plain HTTP. Write the recovery key down there (the same key off-disk copies use), then turn encryption on. Your authenticator-app secret, the phone notification key and the hub's copy of the recovery key are then encrypted with a key that the recovery key also opens, so a replaced web token never locks you out of your own sign-in; [`docs/encryption.md`](docs/encryption.md) has the one command that lets you back in. Scheduled backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and **Encrypt new backups** is on (its default); until the key is recorded they stay plain. Restores and off-disk copies open encrypted backups by themselves. A key sent over plain HTTP brings a warning by default, and the hub can optionally turn such keys away; HSTS and syslog over TLS are there when you want them. New hubs start with encryption on; a hub in use before keeps it off until you turn it on, and the guide says what to run before going back to an older hub. Computers and connected apps keep working as before. Client aihub-1.40.1 (`python aihub.py update`) lets unattended Claude Code runs on the board reach the hub through the computer's own AI Hub connection instead of being refused when the Claude account also has the AI Hub connector.

</details>

<details>
<summary><b>1.101.0</b>: share a project with another hub</summary>

<br>

Two separate hubs can keep one project in step, both ways: yours and a colleague's, a home hub and a work hub, or a hub and its test copy. In the project's **Settings** tab, **Share with another hub** shows a share code once; the person who runs the other hub pastes it into one of their projects to link it. From then on the linked hub brings the other hub's changes in as one revision and sends its own as one save there. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side, unless the link says which side wins. Each hub keeps its own rules: the linked hub can review incoming changes in **Approvals**, hold deploys for a yes and keep chosen files from crossing, and private files such as keys, `.env` files and databases never cross. Not tried yet between hubs on different machines. See [`docs/peer-hubs.md`](docs/peer-hubs.md).

</details>

<details>
<summary><b>1.100.0</b>: plugins, with the Agent Kit as the first one, client aihub-1.40.0</summary>

Plugins add widgets, agents and repeating board jobs without changing the hub's code. Find them in **Settings, Plugins**: install one from a `plugin.json`, a ZIP or a GitHub repository's latest release, and **Check** it first to read its agents' and jobs' whole text and the permissions it needs. It installs off. **Turn on** asks you to approve each permission, and it works only with all of them. Its widgets join the widget section, its agents send work to the board, and its jobs run at most once an hour in the projects you pick, skipping a run while the last is still open. Security admins may turn plugins off, and one switch turns every plugin off. Updates come from GitHub releases: on a one-person hub, one that needs nothing new goes in by itself, and anything new waits for you. Your settings and people's layouts are kept. The Agent Kit is now a plugin that comes with the hub: after `python3 aihub.py update` to aihub-1.40.0, a computer gets the kit files from the hub release, checked against their hashes. A hub or computer that already used a kit project keeps it. Plugins from others can't put files on computers or show HTML. A sample is in `docs/plugin-example/plugin.json`. Not tried yet on a real hub. Since 1.113.0 a plugin can also **collect data**: which agents are working, board tasks at each stage with the agents' and reviewers' answers, what needs you, and hand-offs. You tick each kind it reads, pick the projects, and give its program a read key that opens nothing else (`docs/plugin-example/collector` is a sample). See [`docs/plugins.md`](docs/plugins.md).
</details>

<details>
<summary><b>1.99.0</b>: secrets stay on computers, client aihub-1.39.0</summary>

<br>

A project's **Settings** tab, **Secrets on computers**, lists the names of the keys and passwords its agents, deploys and checks need, such as `OPENAI_API_KEY`, and can narrow each to some computers, agents or kinds of run, or mark it required. On each computer that runs the work, `python aihub.py secrets set NAME` keeps the value in that computer's keychain, and runs get it as an environment variable; `python aihub.py secrets run -- npm test` does the same for a command of your own. The hub only learns which computers have each name, so the tab shows where one is missing. What a run sends back has each value replaced by `[secret NAME]`, and a push refuses a file that holds one. Names for every project are in **Settings, Security**. The hub also seals the secrets it must keep itself, such as alert webhook addresses and S3 bucket secrets. See [`client/SETUP.md`](client/SETUP.md).

</details>

<details>
<summary><b>1.98.0</b>: board work waits for your answer on folders outside its own (applied for Claude Code), client aihub-1.38.0</summary>

<br>

Board work runs in its own task folder, and it can now ask for a folder outside it, for example to publish a site into its web root. The hub waits for your decision whichever agent does the work, but only Claude Code with client aihub-1.38.0 gets folder permissions from it; Codex and OpenCode keep the permissions set on each computer. The agent names each folder, whether it needs to read or change it, and why; the task goes back to **To do** and waits until you **Allow** or **Decline** each folder, in **Approvals** or on the task's pop-up, then carries on where it stopped; a declined folder does not stop it: the task goes on without that folder and is told not to ask again. **Allow a folder** on a pop-up gives one before anyone asks, and on an item it holds for all its tasks. The root, system folders, a home folder as a whole, folders that hold keys and the client's own folder are never allowed, and reviews and breakdowns get every folder read only. This replaces the wait on tools from 1.87.0: the tools a leader names join the project's list at once, and turning **Use tools** off (Board settings, on by default, with a box in **Add to the board** and a choice on each pop-up) withholds the project's tools from the board, an item or a task, which then works with its own folder, the folders you allowed and the hub's own tools. Update each computer's client (`python3 aihub.py update`) to aihub-1.38.0, and Claude Code may then read, or read and change, exactly the allowed folders; an allow or a decline here does not change what Codex and OpenCode can reach. Every task's folder also allows the hub's own tools now, unless that computer opted out with the Agent Kit (`install_kit.py --no-allow-hub-tools`), so unattended Claude Code workers can read and save their project, and a task addressed to one app on a computer can be run by hand from another app there. Not tried yet on real tasks. See [`docs/agent-board.md`](docs/agent-board.md).

</details>

<details>
<summary><b>1.97.0</b>: charts, column filters and Right now's tiles</summary>

<br>

Widgets can now be drawn as **a chart** on Saves, Computers, Agents, Waiting for a yes, Quick tasks, Activity, Board and the Audit trail: bars or a line per day, or bars across or a donut by a column's values, in colours that follow the look and light or dark. **Only rows where** keeps just the rows that meet up to three conditions on a source's columns (contains, is, is not, does not contain), so "Outcome is failed" on the Audit trail keeps only failed entries, unlike a word search for "fail"; tables now head their columns. On Projects, **Customize** takes any of **Right now**'s four tiles off one by one (one always stays), and owners can set that in the layout people start with. See [`docs/widgets.md`](docs/widgets.md).

</details>

<details>
<summary><b>1.96.0</b>: a clash screen for saves that collide</summary>

<br>

When a save made with `merge=true` is refused because another agent changed the same lines, the hub now keeps it as a clash instead of throwing it away. The new clash screen lists each file, shows every clashing part as the project's version beside the incoming one (the common base behind a fold), and lets you keep the project's, keep the incoming, take both in either order or write your own text. **Land it** saves one new revision under the saving agent's name; **Drop it** discards the change. A file that is binary or deleted on either side is picked whole, one side or the other. **Settings, Approvals** lists clashes with a link to the screen, and **Settings, Teamwork** has a **Clashes** panel to keep or stop keeping them (expiry 3 to 30 days, 14 by default). An approved proposed change that no longer applies becomes a clash instead of failing. Agents get `clashes_mine` and `clash_withdraw`, and saving the same files again from the same key and session drops the kept clash. On a hub for more than one person, maintainers settle clashes in their projects from their own page when Approvals lets maintainers decide. A clashing save is still refused exactly as before.

</details>

<details>
<summary><b>1.95.0</b>: checks before going live</summary>

<br>

A project's **Settings** tab has a new panel, **Checks before going live**. A saved revision must pass its checks before a home computer deploys it: files that must or must not be there, size limits, text that must or must not appear, files that must parse (JSON, Python, TOML, YAML), no keys or passwords, no known security issues in its dependencies, or a command such as the tests, run on a computer you pick. **Settings, Projects** holds checks every project must pass. A failed check holds the deploy, alerts once per revision and shows in **Settings, Approvals**, where a yes sends it anyway; a check set to refuse turns away an agent's save at once (the portal's own saves are never turned away). Push offers to Git wait for the checks too. On a computer, `aihub.py checks add NAME "COMMAND"` sets up a command check (client aihub-1.37.0): the hub only names the check, and the computer runs its commands on a temporary copy of the revision. On a hub for more than one person, you choose who may send a failed revision anyway. Nothing changes until you add a check.

</details>

<details>
<summary><b>1.94.0</b>: a setup guide for new hubs</summary>

<br>

**Settings, General, Setup guide** walks the owner through the choices a new hub starts with, one step at a time: who uses the hub, its name and logo, how you sign in (including your own sign-in provider for the one account), what new keys and apps may do (**Open** as installed, or **Careful**), the agent board, updates, backups and alerts, what a new Git link does, the Agent Kit on your computers, and keeping your own copy on GitHub. A hub for a team adds people, hub admins, review of skills and memories, teamwork defaults and records. Every button changes the same setting the Settings pages change, with the same checks, and no default changes. A fresh hub offers the guide in a small panel on Projects; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md).

</details>

<details>
<summary><b>1.93.0</b>: proposed changes that wait for review</summary>

<br>

An agent or computer can **propose a change** to a project instead of saving it (the MCP tools `propose_change`, `proposals_mine` and `proposal_withdraw`). The hub checks the edits against the latest revision, and nothing changes until someone approves. A proposed change shows in **Approvals** as a *Change*, on the Projects page widget, in Settings and, for maintainers, on their own page; **Show changes** gives the diff. A yes lands it as a new revision under the key that proposed it; a no drops it. A project's **Settings** tab has a new panel, **Changes wait for review** (off by default), to make chosen keys, computers, agents, people and groups propose instead of save, with separate defaults for the owner's keys and, on a hub for more than one person, everyone else's.

</details>

<details>
<summary><b>1.92.0</b>: widgets you arrange and build</summary>

<br>

Projects, Status and a person's own page start with a section of panels, and **Customize** under it arranges the page for whoever presses it: reorder panels (Up and Down), make one small or wide, take a built-in panel off or put it back, add a widget, and reset the page. You can build a widget from **live data** (saves, projects, computers, agents, approvals, memories, skills, project state, a file, deploy status and more, shown as a number, list, bars, table or text), **links** (up to 20 https addresses) or **a note**. A widget only says what to read; the browser reads it with the viewer's own key or role, so nobody sees more than they could already. On a hub for more than one person, owners can share widgets, set the layout people start with for everyone or a group, lock a panel so it stays on everyone's page, and decide who builds and on which sources.

</details>

<details>
<summary><b>1.91.0</b>: better search results, with one ranked list and older revisions of files on request</summary>

<br>

The **Everything** choice of the Projects search now shows one ranked list, best first, instead of six separate groups. A title that matches counts most, then the whole phrase, how often the words appear and how recent the hit is; projects rank a little higher and handoffs a little lower. The line above the list says how many matched, a chip per kind (All, Projects, Files, ...) narrows it, and each row says what it is. **Also search older revisions**, under the search box, adds file versions that are no longer current, each named by the newest revision that still holds it; a click opens that file as of that revision. Only text files within the full-text size limit of the newest 2000 checkpoints are read, at most 5000 versions and 64 MiB per search, and the results say when it stopped early; nothing new is stored. Jump to keeps its "Found in" groups.

</details>

<details>
<summary><b>1.90.0</b>: a dependency tracker for each project, checked for newer versions and known security issues</summary>

<br>

Each project's **Settings** tab gains a **Dependencies** panel: the packages the project uses and the versions in use, typed in by hand, read from its own files (requirements and pyproject for Python, package.json, Cargo.toml, go.mod and composer.json) or found by an agent with **Find them on the board**, which adds one task to the board's **Repeating jobs** group. You choose when the list is checked: after a save (once the project has been quiet for a few minutes), on a schedule, both, or only when you press **Check now**. A check asks the public registries for each package's newest version and the OSV database for known security issues, and shows what is out of date (major, minor or patch) and which advisories apply, with the version that fixes each one; you can mute an issue you have looked at. A new issue sends one alert (tick **Dependency checks** on an alert destination), and on a hub for more than one person it goes to the project's maintainers. Nothing is looked up until a project's checks are turned on, only package names and versions leave the hub, and `AI_DEP_LOOKUPS=0` keeps every lookup off. Agents read a project's list with `project_deps_get`. See [`docs/dependencies.md`](docs/dependencies.md).

</details>

<details>
<summary><b>1.89.0</b>: a tidier board: finished work has its own place, and repeating jobs wait in one group</summary>

<br>

The board's columns are **To do**, **Underway**, **Review** and **Needs you**, each scrolling on its own; done and cancelled work leaves them for a **Completed** row below (newest first, with **Show more**) and a **Completed** tab on the Board: work grouped **By project**, all of it under **Everything**, every finished task on its own under **Individual tasks**, or by **Repeating jobs**, with a search over titles. Open any card for its whole story. Each project's Overview also gains a **Board work** panel with its open board work and its latest finished tasks. Work that comes back, such as README refreshes, waits in one folded **Repeating jobs** group above the columns instead of crowding them, showing each job's open runs, how many need you and its last finished run; a run that needs you still counts in the board's summary, and every run still saves to its own project. Agents can page through finished work and add a run of a repeating job through the hub's tools.

</details>

<details>
<summary><b>1.88.0</b>: clearer commit messages, release notes for each version, and full README runs only when they are needed</summary>

<br>

When a version rises, the README refresh now makes minor edits by default. A **full README run** (pictures, a diagram, screenshots and short animated tours) happens only when the refresh judges that a big feature came in, when you tick the box for the next refresh, or when you press **Full README run now**; **Only when I ask** keeps it from ever starting on its own. The refresh also writes the commit message the Git link sends the version with, and the version's release notes in `docs/releases/<version>.md`. The Git link sends the revisions it held as one commit with that message; without one, a long first line is cut at the end of a clause and a commit for several revisions opens with its version and main change. Anything that looks like a secret in a message is replaced. The Build and release workflow puts the release notes at the top of the GitHub release. See [`docs/readme-refresh.md`](docs/readme-refresh.md) and [`docs/git-link.md`](docs/git-link.md). Not tried yet with a real full run, a real push with a refresh-written message, or a real GitHub release.

</details>

<details>
<summary><b>1.87.0</b>: approve the tools board work needs, per project, client aihub-1.36.0</summary>

<br>

When the board's leader breaks an item into tasks, it also lists the tools the work needs (commands, MCP servers, network hosts and credential names), each with a reason. Anything the project hasn't been given waits as **Needs your OK on tools**, and none of the item's tasks goes out until you approve, edit or decline it, in Approvals or on the item itself. Approved tools stay with the project, so later work that needs nothing new doesn't ask again. Approving needs a fresh sign-in and is audited; on a team hub, maintainers can approve on their own page, but never for their own item. With client aihub-1.36.0, Claude Code gets exactly the approved commands and MCP servers as allow rules in each task's folder; Codex and OpenCode aren't narrowed per project, and the approval view says so. Since 1.98.0 tools no longer wait for an OK; see 1.98.0 above.

</details>

<details>
<summary><b>1.86.0</b>: check on a branch first, and signed commits</summary>

<br>

Two Git link choices, both off until you turn them on in the project's Settings tab, Git link. **Check on a branch first** sends the hub's changes to a branch of their own (such as `hub/next`) as one commit on top of the linked branch, and merges them only once every check on that commit passes: the linked branch moves to the very commit that was checked, or a pull request is merged (the only way on GitLab, and the way for a protected branch). Failed checks, no checks, a refused merge or a closed pull request alert you once and merge nothing, and a workflow that builds releases from the linked branch runs as usual once it moves. **Signed commits** (GitHub) signs every commit the hub makes with an SSH key, so GitHub shows it as Verified: paste a key made without a passphrase (it is sealed and never shown again) or give the path of a key file on the hub's computer, then add the public key the panel shows to your GitHub account as a Signing Key. 1.85.1 also keeps the side you picked in a first-look conflict until its commit reaches Git, and says when a GitHub token needs Workflows: read and write to send `.github/workflows` changes.

</details>

<details>
<summary><b>1.85.0</b>: a neutral source and your own path, client aihub-1.35.0</summary>

<br>

The source names no real installation. The hub's default address is a hub on this computer (`http://localhost:8080`; set `AI_HUB_ORIGIN` in `.env` for your own hostname), and `aihub.py setup` defaults to `http://localhost:8080/ai`, requires HTTPS except for a hub on the same computer — or on your local network with `--allow-http`, which warns that the key travels unencrypted — and refuses a user name or password in the URL. Every client file the hub hands out (a device bundle, the portal's download links, `aihub.py update`) names this hub's own address. `AI_HUB_PATH` in `.env` (default `/ai`) sets the path the hub answers under behind the bundled gateway, and `AI_TRUSTED_PROXY` names a proxy in front of it whose forwarded client address the gateway takes, so sign-in lockouts count each person. The Agent Kit is found at run time — the project pinned on the computer, one already enrolled, or the one project of that name protected in the portal — because its installer runs on your computer and a name alone is never trusted.

</details>

<details>
<summary><b>1.60.0 to 1.84.0</b>: the Git link, the agent board, the admin API, trackers and PostgreSQL</summary>

<br>

Link a project to a GitHub or GitLab branch, both ways: saves become commits, commits come back as revisions, and keys you choose open pull requests instead ([`docs/git-link.md`](docs/git-link.md)). A backlog board where a leader you pick breaks a product into tasks, workers on lesser models take the small ones and review, and a supervisor takes what keeps failing ([`docs/agent-board.md`](docs/agent-board.md)). Scoped admin API keys and a metrics endpoint for Prometheus or an OpenTelemetry Collector ([`docs/admin-api.md`](docs/admin-api.md)); issue-tracker links for Jira and Linear ([`docs/trackers.md`](docs/trackers.md)); PostgreSQL storage and a standby hub that takes over by itself ([`docs/postgres-and-standby.md`](docs/postgres-and-standby.md)). Also: per-file restore from the restore preview, locks and the scratchpad from the terminal, which conversation a pickup carries on, usage alerts, an Allow link from a removal alert, the removal guard for several projects, see-through panels, releases published on push, the weekly memory check, approvals on the Projects page, audit entries that say why a refusal or failure happened, and a README refresh that holds a project's push to Git until its README matches the code.

</details>

<details>
<summary><b>1.59.0</b>: event webhooks and actions from Slack or Teams</summary>

<br>

**Settings, Integrations** sends signed webhooks (the Standard Webhooks format) when work is saved, handed off, approved, locked or signed in to, with retries, a pause after repeated failures and a secret you can rotate. A Slack slash command or a Teams outgoing webhook lets people linked to a hub account list what waits, approve or decline a deploy, skill or memory, send a quick task and get a daily digest, each with the rights their hub role gives and each recorded in the audit trail. Setup is in [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md). Not tried yet with a real Slack or Teams workspace.

</details>

<details>
<summary><b>1.58.0</b>: teamwork tried by two people, and client aihub-1.25.0</summary>

<br>

A two-person trial ran the teamwork parts end to end on two computers and fixed what it found. With client aihub-1.25.0, a save the hub refuses as a whole (newer work to merge, or someone else's lock) no longer leaves a stuck checkpoint behind that stopped `push`, `sync` and `pull` once anyone else saved, and the end-of-turn hook merges newer hub work into the folder before it saves, so a turn's work is kept when someone else saved during it. A held deploy now names everyone whose saves it would send, the approval message says where to approve it (Settings, Approvals), and a refusal says when a person's hub-wide role caps their project role. Update each computer's client to get the fixes.

</details>

<details>
<summary><b>1.33.0 to 1.57.0</b>: features for companies, faster pushes, signed releases and a new license</summary>

<br>

Search across everything, usage by day, side-by-side diffs with restore previews, removals that need your yes and a memory tidy-up queue (1.33.0 to 1.38.0), then a security audit's fixes (1.38.1). Computers push and pull only the changed parts of large files (1.39.0). For companies: a hash-chained audit trail, secret checks on saves, guardrails and a stop switch, an approvals inbox, single sign-on for a team or just the owner, hub admins with a break-glass code, groups and SCIM provisioning, an alerts panel, your own logo and tab icon, key hygiene, review of skills and memories before they sync, usage, cost and budgets, retention, legal holds and export, and restoring one project or person from a backup (1.40.0 to 1.56.0). Most of these still wait for a real team's setup to try them. Installs update themselves from this repository's releases and keep your own changes (1.48.0, [`UPDATING.md`](UPDATING.md)). 1.57.0 adds [`docs/security-overview.md`](docs/security-overview.md), and each release now publishes container images signed with cosign, with SPDX and CycloneDX SBOMs. The license is now the AGPL v3, with a commercial license for companies (see [License](#license)).

</details>

<details>
<summary><b>1.32.0 and 1.32.1</b>: more than one person</summary>

<br>

**Settings, Teamwork, Hub mode** switches between one person and more than one. People get a hub role (maintainer, member or viewer), projects get members, and a computer's key can belong to one of your people, so it reaches only their projects and sends work only to their own computers. A hub for more than one person enforces locks by default and adds five controls: locks to save, who breaks locks, sessions on saves, who reads the scratchpad, and approval for a person's deploys to a computer that isn't theirs. 1.32.1 checks the four teamwork parts together: a key that loses access ends its locks and intents, the portal says what a switch back to one person ends, and the Locks and Scratchpad panels refresh after a member change.

</details>

<details>
<summary><b>1.31.0</b>: the agent scratchpad</summary>

<br>

Agents sharing a project post intents (the files or lines they are about to change), notes, questions and answers, and call `check_interference` right before saving to learn whether anything changed since their base revision or someone else's lock or intent is in the way. A save that changes what another agent said it is changing gets a warning. Each project's Settings tab lists the scratchpad.

</details>

<details>
<summary><b>1.30.0</b>: file, folder and section locks</summary>

<br>

`lock_files` claims a file, a folder or a section of a text file (lines, or a Markdown heading) with a note, and `unlock_files` releases it. Sections follow their text as others save. Locks expire, end when the agent reports it stopped, show as badges in the Files tab, and can be broken from the project's Settings tab. Off, Warn or Enforce under **Settings, Teamwork**.

</details>

<details>
<summary><b>1.29.0</b>: versions of each file, and merged saves</summary>

<br>

The hub records each version of each file with who saved it. `file_history`, `file_versions` and `changes_since` read them, `read_file` takes a line range, and saves can name the agent session. `patch_files` and `checkpoint` take `merge=true`, so a save made on an older revision merges onto the latest one line by line, or saves nothing and lists the conflicts.

</details>

<details>
<summary><b>1.28.0</b>: alerts on your phone, and the portal as an app</summary>

<br>

The new **Alerts** page sends notices to a phone or computer through its browser, or to Discord or Slack: finished or failed handoffs and quick tasks, agents waiting for your answer, failed deploys and hub alerts. It's off until you turn it on. The portal can also be installed as an app with its own icon. Client aihub-1.18.2 keeps what a cut-off download already has, resumes it, and keeps going while each try gets further.

</details>

<details>
<summary><b>1.27.0</b>: a Settings page, and tabs for crowded pages</summary>

<br>

**All settings** in the Settings menu opens General, Security and Projects. Every project has a Settings tab, and Connect devices and Skills are split into tabs.

</details>

<details>
<summary><b>1.19.0 to 1.26.0</b>: quick tasks, routines, project state, skill sync and off-disk copies</summary>

<br>

Quick tasks send a prompt to another computer or app, or to "auto" for the hub to choose, with a task inbox and routing rules. Routines save prompts and send them on a schedule. Access settings, partial saves (`patch_files`, `upload_part`), deploy status for home computers and `brief_me` arrived, along with each project's living state page and skill sync by tag or name. Encrypted off-disk copies go to a folder, an S3-compatible bucket or one of your computers. The hub can have its own name, sidebar links and tab icon. The client is split into modules and retries passing network errors.

</details>

<details>
<summary><b>1.18.0</b>: approve a new computer instead of copying a key</summary>

<br>

Run `python aihub.py setup` on the new computer. It shows a short code and its own name. Enter the code in the portal under **Connect devices**, check the name, and approve. The computer receives its own key, already tied to it. Codes last 10 minutes and work once. The portal also gained Jump to, project sorting and pins, skill families, the client version line and colour themes.

</details>

<details>
<summary><b>1.17.0</b>: your own sign-in from the first step</summary>

<br>

There is no default login or password. The first page asks for a one-time setup code that only the computer running the hub can show, then has you create a passkey, or a password with an authenticator app. From then on the portal needs that sign-in.

</details>

<details>
<summary><b>1.7.0</b>: checked backups, alerts, portal client modes, merging, unattended handoffs and overflow</summary>

<br>

Scheduled SQLite backups with integrity checks, alerts in the portal and by webhook, receiver modes chosen in the portal, conflict merging for `sync` and `push`, opt-in unattended handoffs, and overflow routing to another computer. Expired handoffs keep their expired status when replaced, and sent history shows timestamps and receiver feedback.

</details>

## Security

Please report a security problem privately, not in a public issue: on the repository's **Security** tab, choose **Report a vulnerability**. [`SECURITY.md`](SECURITY.md) says what to include and what happens next.

For a security review, start with [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept, the known gaps, and how to verify that a release image was signed by this repository's release workflow.

## License

AI Workspace Hub is free and open-source software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only). Anyone may use, change and share it. If you share a copy, or let people use a changed copy over a network, you must offer them its source code under the same license.

Companies that want to use the hub without those conditions, for example to keep their changes private or to build it into a product of their own, can buy a commercial license: email Erek Gilbertson at erekg13@gmail.com.

[`LICENSE`](LICENSE) has the exact terms and [`NOTICE.md`](NOTICE.md) a short summary. Third-party dependencies keep their own licenses.
