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
- **Around the work:** hand a goal to the agent board and it is planned, done, reviewed and checked, with a price limit you set. The hub keeps the history of every task, links projects to Git, watches deploys and tells you when something needs you. It runs on your own computers, with your keys kept there. [What it does](#what-it-does) lists every feature.

This repository is the hub's full source: Hub 1.337.0 and client aihub-1.107.0. The package built from it for other people to run has its own README (`release/template/README.md`).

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

Then connect a computer. In the portal, open **Connect devices, Add a computer**, press **Download the client (ZIP)** and unzip all of it into a folder you keep. On a hub for more than one person, each person does this on their own page, under **Your computers and apps**. In that folder run:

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
| **Projects with history** | Every save is a revision you can compare, name, download and restore, whole or file by file, and the portal shows, edits, moves and removes files with **Undo**. One search covers projects, files, notes, memories, skills and handoffs, and **Replace** changes a text across a whole project in one save. Guides: [diagrams in Markdown](docs/diagrams.md), [find anything, replace everywhere](docs/find-and-replace.md). |
| **Word, Excel and PowerPoint** | Press a `.docx`, `.xlsx` or `.pptx` file in a project and read it in the hub: headings, tables, pictures, comments and tracked changes; one sheet at a time with dates and the sums the file saved; slides with their speaker notes. Your browser takes the file apart, so macros never run, nothing outside it is loaded and the file is not changed. See [`docs/office-files.md`](docs/office-files.md). |
| **Projects in groups** | Give projects a group, a colour and a mark, and Projects folds them into groups, with **Other projects** for the rest. **Sort into groups** suggests groups and archives projects without a save for 90 days, with **Undo** after each step. See also [`docs/projects-in-groups.md`](docs/projects-in-groups.md). |
| **Say what you want to make** | Four plain questions, then a short plan you correct, and a project with its first work on the board under one price limit; a model on your computer, an agent on your plan or no AI writes the plan, and nothing is made before you say so. See [`docs/say-what-you-want.md`](docs/say-what-you-want.md). |
| **Work together** | Every version of every file with who saved it, saves on an older revision merged line by line, file, folder and section locks, and an agent scratchpad for intents, notes and questions. See [`docs/design-teamwork.md`](docs/design-teamwork.md). |
| **More than one person** | Add people as maintainers, members or viewers, with keys that reach only their own projects, while a one-person hub keeps team settings out of the way. Each person sees their own keys, computers and apps, downloads the client on their own page, and chooses how dates, times and money are written. Somebody can join with an invite link and a passkey of their own, without a company sign-in, once an owner turns it on. Single sign-on and SCIM: [`docs/team-sign-in.md`](docs/team-sign-in.md), [`docs/provisioning.md`](docs/provisioning.md); invite links: [`docs/invite-links.md`](docs/invite-links.md). |
| **Computers and handoffs** | Computers sign in with a code you approve; hand a project or a prompt to another computer, run it on a schedule or write to an agent from **Talk**, and when an agent hits its usage limit the next one goes on (`client/modelswitch.py`). Syncing merges and settles one conflicting file at a time. Guides: [not saved yet](docs/not-saved-yet.md), [undo on a computer](docs/undo-on-a-computer.md), [computers that update by themselves](docs/updates-by-themselves.md), [client updates that you sign](docs/signed-updates.md). |
| **Conversations at a computer** | Every ongoing conversation with Claude Code, Codex, OpenCode or a connected app appears in **Talk**, short or long. Read both sides where the computer allows it, open the files each turn saved, reply in the same conversation where it can go on or start a new one with what was said quoted, and **Close** one without stopping it. It needs client aihub-1.107.0 and `aihub.py talks on` at that computer. See [`docs/talk-with-an-agent.md`](docs/talk-with-an-agent.md). |
| **Quick notes** | Press **q** on any page to keep a thought, a link or a picture before you know where it belongs; it stays in the browser even if the connection drops. **Sort** turns it into a board task, a task for a person, a memory or a line in a project file. See also [`docs/quick-notes.md`](docs/quick-notes.md). |
| **Bring your work over** | A Notion or Trello export, a spreadsheet or CSV, a file of text or a pasted list becomes quick notes and paused tasks, picked one by one, and one press takes the whole import out again later. See [`docs/bring-your-work.md`](docs/bring-your-work.md). |
| **Type it once** | Type `/` where you write to an agent or a person to put in a text you keep or a saved prompt with `{{blanks}}`, kept in **Settings, General, My words** where no agent or model reads them. What you were writing comes back after a reload or a closed tab. See also [`docs/my-words.md`](docs/my-words.md). Guides: [prompts with blanks and task templates](docs/prompt-blanks.md). |
| **Wake a sleeping computer** | With `python aihub.py wake on` at a computer that sleeps and at one that is always on, the sleeping one is woken when work waits for it, or when you press **Wake it** in **Computers**. Off until you switch it on, and never in your quiet hours. See [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits). |
| **Skills and memories** | A shared, versioned skill store that computers follow by tag or name, and memories per project or hub-wide, each with a history that brings back one saved over or deleted ([`docs/memories.md`](docs/memories.md)). `brief_me` gives an agent the state, memories, skills and locks in one call. See [`docs/design-skills-and-state.md`](docs/design-skills-and-state.md). |
| **Texts to look at** | The hub looks through skills, memories, handoffs, plugins and notes for signs of a planted instruction, such as hidden characters, encoded messages or a command that fetches and runs something. A marked text shows **look at this** where you read it, and an agent that reads one is told to treat it as data and tell you first. See also [`docs/planted-instructions.md`](docs/planted-instructions.md). |
| **Agent board** | A leader you pick breaks a goal into tasks, workers do them several at once, and each is reviewed before it goes in; when an agent fails or runs out of usage, another takes over. You can look at the plan first, choose a task's tools and folders, and pause or change tasks while they run. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [one after another](docs/one-after-another.md), [what waits for you](docs/waiting-for-you.md). |
| **Project lead** | One lasting chat per project: say what you want in its **Lead** tab, and it puts the work on the board, looks first when a task gets stuck and asks you only what is yours to decide. Off until an owner switches it on, with a dollar limit, and it cannot deploy, approve or change a setting. See [`docs/project-lead.md`](docs/project-lead.md). |
| **App tester** | An agent uses a project's app the way a person would, in a private copy without your secrets, and puts each fault on the board as a paused task with a picture and what went wrong. Off until an owner turns it on in **Tools**, **App tester**; it runs on demand or at set times within a dollar limit, and needs Docker and client aihub-1.101.0. See [`docs/app-tester.md`](docs/app-tester.md). |
| **Experiments** | Run one question across models, settings or agents several times, and the hub shows the spread and calls a difference one only when chance is unlikely, with tables, a figure and the raw data for a paper. Nothing runs until an owner starts one in **Tools**, **Experiments**, and it stops at your limit in dollars or hours. See [`docs/experiments.md`](docs/experiments.md). |
| **Break-in test** | An agent looks for ways into a throwaway copy of a project's own app, in a sealed Docker box on one of your computers, and lists only the holes the computer itself could prove, each with the line of code and the fix. **Give it to an agent** puts the fix on the board, and the hub tries the hole again once that is done; off until an owner turns it on, and it needs Docker deploys and client aihub-1.104.0. See [`docs/break-in-test.md`](docs/break-in-test.md). |
| **Tasks for people** | Give a task with a day and reminders to yourself, to someone on your hub or to someone without an account, and tick it off with Undo. Board work can wait for it with **Let it wait for a person**, and goes on with what the person wrote once they are done. See [`docs/tasks-for-people.md`](docs/tasks-for-people.md). |
| **Stop at a price** | Give a board task or item a dollar limit in **Stop at $**, and its card shows what it has used so far. When it stops, the task waits in **Needs you** with nothing unfinished saved, and **Go on** continues in the same conversation. See [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md). |
| **Does my plan pay off?** | Add what you pay a month for a plan such as Claude Max or ChatGPT Plus, and **Status** says what the same work would have cost at list prices, and what it could not count. See [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md). Guides: [work for when there is room](docs/when-there-is-room.md). |
| **Work Log** | Every board task's whole history in one place, with what its agent claimed checked against the evidence the hub holds itself. Search and export it, replay or retry a task, compare agents on it in previews, and ask plain questions about your work. See also [`docs/work-log.md`](docs/work-log.md). Guides: [take one task's work back out](docs/take-work-back-out.md). |
| **Widgets** | Home is one page of widgets, and Status and a person's own page start with a section of panels. **Arrange** moves and resizes them with a mouse, a finger or the keys. See also [`docs/widgets.md`](docs/widgets.md). Guides: [the UI redesign](docs/ui-redesign.md). |
| **Day by day** | **Projects**, **Days** shows what happened across your projects on a day or in a week (tasks finished, what went live, saves, memories kept and costs), for all projects, a group or one. **Copy as text** turns it into Markdown without asking a model. See also [`docs/day-by-day.md`](docs/day-by-day.md). |
| **Plugins** | Add widgets, agents, repeating board jobs and screens of their own without changing the hub's code, after reading what a plugin brings and approving each permission. A plugin can describe its items, so agents can add and change them; the **Research library** uses that for papers. The Agent Kit, the **Research library** and **Point and fix** come with the hub, the last two off until an owner turns them on. See [`docs/plugins.md`](docs/plugins.md). |
| **Pages people outside can open** | A share link shows one project read-only to someone with no way into the hub, and **Show progress to someone** makes a page anyone opens on a phone, with steps that follow the board and never files, costs or errors. Both are off until an owner makes one. **Put it online** gives a web page an agent made an address anyone can open, on a domain apart from the hub's, once an owner sets one up; it stays as you put it there until you press **Update**, and one press takes it down. See [`docs/share-links.md`](docs/share-links.md), [`docs/progress-page.md`](docs/progress-page.md) and [`docs/put-it-online.md`](docs/put-it-online.md). |
| **Open to the outside** | **Settings, Security, Open to the outside** lists every way into your hub that somebody opened, from share links and pages online to computer keys, with who opened it and when it was last used. Each can be closed there, and an owner can **Close every link and page** at once. See also [`docs/open-to-the-outside.md`](docs/open-to-the-outside.md). |
| **Compliance evidence** | A report of what the hub's own settings and records show for SOC 2 and FedRAMP High (NIST SP 800-53), each control marked set up, partly, off or not built, to download as JSON, CSV or Markdown for an auditor. Evidence, not a verdict. See [`docs/compliance-evidence.md`](docs/compliance-evidence.md). |
| **Signed audit trail** | Every new entry of the audit trail carries the hub's signature, from a key kept out of the database and its backups, so a change made directly in the database shows; **Check the chain** checks them all. See also [`docs/signed-audit-trail.md`](docs/signed-audit-trail.md). |
| **Sign-in rules** | Rules in **Settings, Security, Access and API** tighten how anyone signs in: a notice first, shorter sessions, passkeys only, a check of new passwords against known leaks, and turning off people nobody has seen for a while. Each is off until an owner changes it. See [`docs/signin-rules.md`](docs/signin-rules.md). |
| **Lessons and suggestions** | Fixes that board reviews keep asking for are offered back as a memory or a line in a skill, and **Worth keeping?** suggests up to three from a finished session. Nothing is kept without a person, and kept lessons are named in the board's prompts. See [`docs/lessons.md`](docs/lessons.md). |
| **Start pages** | Once a project goes quiet, the hub writes "Where the work stands" between two marker lines in its AI_CONTEXT.md, so any agent can pick the work up cold, and **Continue this project** goes on from the newest real work. Text outside the markers stays yours. See [`docs/start-pages.md`](docs/start-pages.md). Guides: [rules for agents](docs/project-decisions.md), [agent settings a project carries](docs/project-agent-settings.md). |
| **Docs that tidy themselves** | Off until you choose it in a project's **Settings**: once the project is quiet, finished notes and work sections become one line each in the history, and what they leave open goes onto one list. Old release pages and a long history shrink too, and the revision before each tidying keeps a name, so nothing is lost. See [`docs/tidy-docs.md`](docs/tidy-docs.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need (such as `OPENAI_API_KEY`), and each computer keeps the values in its own keychain (`aihub.py secrets`) and fills them in when it runs the work. The hub never holds a value. See [`docs/secrets.md`](docs/secrets.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge, a clash pauses the link until you keep one side, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption**: sign-in secrets and the hub's copy of the recovery key are encrypted under a key your written-down recovery key also opens, so a replaced web token never locks you out, and backups are encrypted with the recovery key once encryption is on. See also [`docs/encryption.md`](docs/encryption.md), [`docs/fips.md`](docs/fips.md). |
| **Proposed changes** | An agent proposes edits instead of saving them (`propose_change`), and a project can require this of chosen keys, computers, agents or people. Proposals wait in Approvals with the diff in reading order and notes on lines, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md) and [`docs/reviewing-changes.md`](docs/reviewing-changes.md). |
| **Setup and routing** | **Settings, General, Setup and routing** shows your computers, their agents, models and local model services, and for each kind of work the route that wins and where your data goes. **Rules for where work goes** keep data off cloud services, limit computers and cap a day's spend, with a dry run first. See [`docs/setup-discovery.md`](docs/setup-discovery.md). Guides: [how hard agents think](docs/how-hard-agents-think.md). |
| **Profiles** | Save the board, routing and local AI settings as one file without keys, check what it would change and load it on another hub all or nothing, starting from one of four starters. A setup package carries one project's files and setup to another hub. See [`docs/profiles.md`](docs/profiles.md). |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with, from who uses it and sign-in to backups, alerts and the Agent Kit; open it any time from Settings, General. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a revision, from required files and secret scans to a command such as its tests (`aihub.py checks`). A failed check holds the deploy and alerts you once, and a yes in Approvals sends it anyway. See [`docs/live-checks.md`](docs/live-checks.md). Guides: [new errors after a deploy](docs/new-errors-after-a-deploy.md). |
| **Project templates** | Set a project up for a web app, an API, a mobile app, research or infrastructure in one step: its checks before going live, where its work may run and its Docker environment. Preview shows every change and marks what loosens a limit, and Roll back puts the settings back. See also [`docs/project-templates.md`](docs/project-templates.md). |
| **Clash screen** | When two agents change the same lines, the refused save is kept, and the clash screen shows both versions so you keep one side, both or your own text. Clashes also show in Approvals. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's packages and versions, checked against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. See [`docs/dependencies.md`](docs/dependencies.md). Guides: [new packages](docs/new-packages.md). |
| **Deploy targets** | Computers whose owner allows it (`aihub.py deploys docker on`) offer their Docker Compose stacks for a project to deploy to. The computer checks the compose file and every file it opens, all from the project itself, starts only the project's services and puts the old images back if the start fails. See [`docs/deploy-targets.md`](docs/deploy-targets.md). Guides: [previews on other devices](docs/open-previews.md). |
| **Git link** | A project linked both ways to a GitHub, GitLab or Azure DevOps branch: saves become commits, commits come back, pull requests for chosen keys, checks on a branch first and SSH-signed commits (GitHub). With ask before sending, Git gets nothing beyond the revision you approved, and names that differ only in capital letters stay in Git without stopping the rest. See [`docs/git-link.md`](docs/git-link.md). |
| **README refresh and release notes** | When a version rises, an agent brings the README up to date and writes the version's commit message and release notes, and the push to Git waits for it. A README that has grown is shortened every 20 versions, with what stands nowhere else moved to an archive page. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Automation recipes** | A routine can do a set job on one project, such as a status, a summary of changes or a README proposal, on a schedule, after a save or when checks fail. A recipe can also carry a flow of board tasks, side by side or one after another, with conditions and recovery steps. See [`docs/recipes.md`](docs/recipes.md). Guides: [everything that runs by itself](docs/runs-by-itself.md). |
| **Work from GitHub, GitLab or Azure DevOps** | In a project with a Git link, labelled issues (work items at Azure DevOps), failed checks and comments on the hub's pull requests become work on the board, and a commit you approved closes the issue. Off until you switch it on. See [`docs/git-work.md`](docs/git-work.md). |
| **When this happens, do that** | Rules for a project: when a deploy, a check or a routine fails, board work needs you, files change or nothing was saved for a while, add a board item, run a routine, start a flow or send an alert. Try a rule on the past days first; none exists until a person makes one. See [`docs/event-rules.md`](docs/event-rules.md). |
| **Send later, and the week** | A quick task or a saved prompt sent once at a time you pick or when an agent's usage limit resets, board tasks that wait for a time, and seven days of everything that is planned. See [`docs/send-later.md`](docs/send-later.md) and [`docs/week.md`](docs/week.md). |
| **See it in your calendar** | The bell, **Coming up**, **See it in your calendar** makes an address your calendar app reads, with the next 14 days of planned work in fixed words unless you tick **Show the names**. Off until an owner makes one. See [`docs/week.md`](docs/week.md). |
| **Cloud agents** | Hand a board task to Codex Cloud or Claude Code in the cloud on your own plan. Off as shipped, off per project, and the work comes back as a change that waits for your yes. See [`docs/cloud-agents.md`](docs/cloud-agents.md). |
| **What is wrong** | Status opens with what is wrong with the hub in plain words, each line with what to do and **Why**; a problem that can lose work says so at once, with a button that fixes it or the steps to take. See [`docs/hub-health.md`](docs/hub-health.md). |
| **Problems that keep coming back** | The same failure in three runs is listed once, in plain words, with how often and when it was first and last seen, and **Make a task** opens the board's Add box filled in. See [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md). |
| **Bring in** | Turn a `CLAUDE.md`, an `AGENTS.md`, your editor's rules or a chat export into memories, one card at a time, and pick what to keep; the files are read in your browser. See [`docs/bring-in.md`](docs/bring-in.md). |
| **Answer a waiting agent** | An agent that stops to ask can be answered from your phone or any browser, off until `aihub.py answers on` is run at that computer. See [`docs/answer-an-agent.md`](docs/answer-an-agent.md). Guides: [alerts on your phone](docs/phone-alerts.md). |
| **Ask the hub** | Ask a question in your own words, see the memories, saves, board tasks, skills and files about it, and have an answer written from those sources alone, each number opening its source. See [`docs/ask-the-hub.md`](docs/ask-the-hub.md). Guides: [find a conversation](docs/find-a-conversation.md). |
| **Write it up** | Turn a project's real history into lines for a CV, a portfolio page, a status update or a handover, each sentence tied to the facts behind it. **Tools**, **Write it up** gathers the facts without a model, and you untick what should stay out. See also [`docs/write-it-up.md`](docs/write-it-up.md). |
| **Ready for agents?** | One folded line on a project's Overview says what would help an agent find its way there, such as a start page, a command that tests it or first tests, with one button for each. See [`docs/ready-for-agents.md`](docs/ready-for-agents.md). |
| **Copy a project** | A new project from any revision of another, with its files, checks, decisions and every limit. History, board, deploys, people and secrets start empty. See [`docs/copy-a-project.md`](docs/copy-a-project.md). |
| **The bin** | A deleted project waits in **Projects**, **More**, **Bin** for 30 days, with its files and history, memories, board, settings and members, and **Bring back** returns it, paused if it was gone more than an hour. **Remove for good** removes it at once, and a legal hold keeps a project there past 30 days. See [`docs/project-bin.md`](docs/project-bin.md). |
| **Start from outside** | An address that a script, a phone shortcut or a service calls to start work you wrote beforehand: a task for an agent or a person, or an alert. None exists until an owner makes one, and each task for an agent waits for your yes. See [`docs/start-from-outside.md`](docs/start-from-outside.md). |
| **Issue trackers** | Work started from a Jira or Linear issue or an Azure Boards work item, with the result posted back. See [`docs/trackers.md`](docs/trackers.md). |
| **Webhooks and chat** | Signed event webhooks, and approvals, quick tasks and a daily digest from Slack or Teams. See [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md). |
| **Admin API and metrics** | Scoped admin API keys for scripts and a metrics endpoint for Prometheus or OpenTelemetry. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Storage and standby** | SQLite by default, PostgreSQL when you set `AI_DB_URL`, and a standby hub that takes over by itself. See [`docs/postgres-and-standby.md`](docs/postgres-and-standby.md). |
| **Weekly digest** | Once a week the hub tells its owner what every agent did, what looks stuck and what needs you, on Status, as a counts-only alert and as a `digest.weekly` webhook. See [`docs/weekly-digest.md`](docs/weekly-digest.md). |
| **Agent keys** | Claude Code, Codex, OpenCode and other agents on a computer each sign in with their own key issued under the computer's key, so the audit trail names the agent and you can revoke one agent on one computer. See [`docs/agent-keys.md`](docs/agent-keys.md). Guides: [tools and permissions](docs/tools-and-permissions.md). |
| **Watch and steer** | Open a board task that is Underway or in Review to watch what its agent prints, send it a note, pause it or take it over. Only the owner and co-owners steer, and every steer is recorded. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [stop a run that goes in circles](docs/going-in-circles.md). |
| **OpenCode workers** | Board work can run in locked-down Docker workers with OpenCode, Codex and Claude Code on your own plans, your own OpenCode config tested before use, a fallback chain when a model fails and any OpenAI-compatible provider you add. The workers update by themselves after each deploy. See [`docs/opencode-config.md`](docs/opencode-config.md) and [`docs/worker-updates.md`](docs/worker-updates.md). Guide: [project OpenCode workers](deploy/opencode/README.md). |
| **Impact map** | When a library or an API changes in one project, the hub flags the other projects that use it, and an API contract check names what a change breaks before you approve it. A project can also keep requirements, decisions, defects and releases there, linked to the work behind them. See [`docs/impact-map.md`](docs/impact-map.md). |
| **Detections and flight recorder** | Detection rules open a case when an agent does something risky, such as many deletions or a key used from a new computer. The flight recorder keeps what each agent did, encrypted and chained, to export as evidence. See [`docs/detections.md`](docs/detections.md) and [`docs/flight-recorder.md`](docs/flight-recorder.md). |
| **Signed provenance** | Every save carries a signed record of which agent, computer, person and model made it and what it changed, checkable offline with `ssh-keygen`; an owner can require signed saves from computers that registered a signing key. See [`docs/provenance.md`](docs/provenance.md). |
| **Policy as code** | Export the hub's rules (access, approvals, guardrails, retention, detections and more) as one file, check it with a dry run, keep it in version control and load it on any hub, whole or not at all, as a numbered version. See [`docs/policy-as-code.md`](docs/policy-as-code.md). |
| **Search by meaning** | An optional small model that runs on the hub itself finds memories, skills and project files about the same thing even when the words differ, with Similar results under every search. Off until an owner turns it on. See [`docs/meaning-search.md`](docs/meaning-search.md). |
| **File editor** | Edit or add a project's files in the portal with a diff before saving, and locks, secret checks and review rules all apply. Edit opens at the line you were reading, with **Find**, **Replace**, **Wrap** and a Markdown **Preview**. See also [`docs/file-editor.md`](docs/file-editor.md), [`docs/who-wrote-this.md`](docs/who-wrote-this.md). |
| **Canvas** | A project can hold a canvas of cards with words, files, links and tasks joined by arrows, saved as an ordinary `.canvas` file in the open JSON Canvas format. Start it empty or from a first map of the project in **Tools**, **Canvas**, with **As a list** for a small screen or a screen reader. See also [`docs/canvas.md`](docs/canvas.md). |
| **Two things side by side** | Keep a file, a task or a conversation at the right while the whole hub goes on at the left, so a plan stays next to its code; **Swap** changes the halves and Escape closes it. It needs a window of 1180 px or more. See also [`docs/beside.md`](docs/beside.md). |
| **Marketplace** | Between hubs, off by default: an owner publishes chosen skills and plugins in a signed feed, and a plugin lab tries one in a test hub of its own before you install or update it. See [`docs/marketplace.md`](docs/marketplace.md). |
| **Try-it demo hub and hosted mode** | `deploy/demo` runs a hub anyone can try without a key, with sample projects, that resets every night. A hosted mode, off by default, runs a separate hub for each team under one control service. See [`docs/demo-hub.md`](docs/demo-hub.md) and [`docs/hosted-hub.md`](docs/hosted-hub.md). |
| **Operations** | Checked backups with a weekly restore test and encrypted copies on one of your computers ([`docs/full-backups.md`](docs/full-backups.md)), alerts in the portal, on your phone, in chat and in the desktop apps ([`docs/desktop-apps.md`](docs/desktop-apps.md)), and server updates that roll themselves back ([`UPDATING.md`](UPDATING.md)). Guides: [start a new hub from a backup](docs/start-from-backup.md). |

Security review starts at [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept and the known gaps.

## The portal

<p align="center">
  <img src="docs/images/portal-animations.webp" alt="A tour of the Animated look: the Projects page rising in, the sidebar marker sliding to Connect devices, a computer approved with a burst, Jump to opening a project, the tab underline sliding across Files and History, and a checkpoint saved with a burst" width="100%">
</p>

The **Animated** look (the default) moves cards, tabs and the sidebar marker, and marks an approved computer, a saved checkpoint or a sent handoff with a short burst; the **Motion** switch or your system's reduced-motion setting stops it, and the **Classic** look at `/classic` loads none of it. **Colours** offers dozens of colour themes and textures, dark, light or automatic.

**Home** is one page of widgets that starts with what needs you, and **Go through them** settles those one after another. The main menu keeps Home, Projects, Board, Review and Talk; the other pages are under **More**.

- **Talk** writes to an agent from any browser, also your phone, and answers one that waits; every conversation at your computers is listed there too, with both sides, the files each turn saved and a reply that goes on where it can. **Close** takes one out without stopping it; **Find a conversation** opens an earlier one again, and **Ask the hub** answers a question from what the hub holds.
- **Board** shows tasks as cards, a list or a table. A task opens beside it, and a filter can be kept as a named view.
- **Files** in a project can be renamed, moved, copied, removed and edited, with find and replace, a Markdown preview and diagrams.
- **Changes** open in a reading order, with files you can mark read and notes you can send on a line.
- **Status** shows what is wrong and what needs you. **Days** on Projects shows what happened on a day or in a week.
- **Settings** is one menu. **Find a setting** takes a plain request such as "stop spending", and **Open to the outside** lists every way into the hub.
- **Help** is where you are: **?** lists the keyboard shortcuts, **Jump to** finds pages, files and settings, and **What's new** opens the notes of the version you run.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/portal-project.png" alt="A project's Files tab: the file list with Section locked and Locked badges"><br><sub><b>A project:</b> the file list, with badges on locked files.</sub></td>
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

The newest five versions are below; the full notes for each version are in [`docs/releases/`](docs/releases/), and texts for older versions that have no release notes are in [`docs/readme-archive.md`](docs/readme-archive.md).

<details open>
<summary><b>1.337.0</b>: every conversation at your computers is in Talk to read, with the files each turn saved, and to answer, client aihub-1.107.0</summary>

<br>

**Every conversation you have with an agent at one of your computers now stands in Talk, where you can find it, read it, see the files it saved and answer it.** See [`docs/releases/1.337.0.md`](docs/releases/1.337.0.md).

</details>

<details>
<summary><b>1.336.1</b>: plugin screens open behind Cloudflare's Rocket Loader, and say why when they cannot start, client unchanged (aihub-1.106.0)</summary>

<br>

**Plugin screens, such as the Research library and Point and fix, now open behind Cloudflare's Rocket Loader, and show a message with the reason and Try again when they cannot start.** See [`docs/releases/1.336.1.md`](docs/releases/1.336.1.md).

</details>

<details>
<summary><b>1.336.0</b>: agents add papers to the Research library and work with them as you do, client unchanged (aihub-1.106.0)</summary>

<br>

**Agents can now add papers to the Research library and work with them much as you do: fill in details, tag them, set what is read, highlight exact words and write notes, while what you made stays yours.** See [`docs/releases/1.336.0.md`](docs/releases/1.336.0.md).

</details>

<details>
<summary><b>1.335.0</b>: people on a hub for a team download the client on their own page, without a key, client unchanged (aihub-1.106.0)</summary>

<br>

**Everybody who signs in to a hub for a team can now download the client on their own page, so they connect a computer without asking an owner, and the download holds no key.** See [`docs/releases/1.335.0.md`](docs/releases/1.335.0.md).

</details>

<details>
<summary><b>1.334.0</b>: Word, Excel and PowerPoint files in a project open in the hub to read, and nothing in them runs, client unchanged (aihub-1.106.0)</summary>

<br>

**Word, Excel and PowerPoint files in a project now open in the hub to read: headings, tables, pictures, comments and tracked changes; one sheet at a time with dates and the sums the file saved; slides with their speaker notes.** See [`docs/releases/1.334.0.md`](docs/releases/1.334.0.md).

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
