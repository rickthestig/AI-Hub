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

This repository is the hub's full source: Hub 1.312.0 and client aihub-1.100.0. The package built from it for other people to run has its own README (`release/template/README.md`).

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
| **Projects with history** | Every save is a revision you can compare, name, download and restore, whole or file by file. Browse and edit files in the portal, with Markdown, tables, notebooks, JSON and logs shown properly; rename, move, copy and remove them with **Undo**. One search covers projects, files, notes, memories, skills and handoffs, **Jump to** opens a file by part of its name, and **Replace** changes a text across a whole project in one save. Guides: [diagrams in Markdown](docs/diagrams.md), [find anything, replace everywhere](docs/find-and-replace.md). |
| **Projects in groups** | With many projects, give each a group, one of eight colours and a mark of one emoji or one or two letters, and Projects shows the groups as parts that fold, in the list and the Explorer, with **Other projects** for the rest. **Projects**, **More**, **Sort into groups** takes suggestions worked out from names and links, puts ticked projects in a group you type, lists the projects without a save for 90 days to archive the ones you tick, and offers **Undo** after each step; on a hub with more than twelve projects and no group one line offers it, and **No thanks** puts that line away. See also [`docs/projects-in-groups.md`](docs/projects-in-groups.md). |
| **Work together** | Every version of every file with who saved it, saves on an older revision merged line by line, file, folder and section locks, and an agent scratchpad for intents, notes and questions. See [`docs/design-teamwork.md`](docs/design-teamwork.md). |
| **More than one person** | People as maintainers, members or viewers, project members, and keys that reach only their own projects. A one-person hub keeps the settings only an organisation needs out of the way; a team hub separates yours from everyone's, with **Mine** and **Everyone** on Connect devices. Each person (or the one-person hub's own account) sees their keys, computers and apps apart in **Settings, General, Your account**, their look and views sync between devices, and they choose how dates, times and money are written. Single sign-on and SCIM: [`docs/team-sign-in.md`](docs/team-sign-in.md), [`docs/provisioning.md`](docs/provisioning.md). |
| **Computers and handoffs** | Computers sign in with a code you approve. Hand a project or a prompt to another computer, run it on a schedule, or write to an agent from the **Talk** page; when an agent hits its usage limit the next one goes on (`client/modelswitch.py`), and its conversation can go along. Syncing merges, settles one conflicting file at a time and keeps the files a computer ignores. Guides: [not saved yet](docs/not-saved-yet.md), [undo on a computer](docs/undo-on-a-computer.md), [computers that update by themselves](docs/updates-by-themselves.md), [client updates that you sign](docs/signed-updates.md). |
| **Quick notes** | Press **q** on any page, or **New** and **Quick note** on Home, to keep a thought, a link or a picture before you know where it belongs; pictures and files go in by paste, drop or **Add files**, and what you typed stays in the browser until you press **Keep**, even if the connection drops. **Sort** turns a note into a board task for an agent, a task for a person, a memory or a line at the end of a project file, with the usual box filled in, and nothing is sent or saved until you press its button; the note then says what it became and waits under **Sorted** for 30 days, where **Put back** makes it an open note again. See also [`docs/quick-notes.md`](docs/quick-notes.md). |
| **Type it once** | Type `/` in a box where you write to an agent or a person to put in a text you keep or a saved prompt, with `{{blanks}}` you fill in each time; **Settings, General, My words** keeps, changes and deletes them, and no agent, key or model reads them. A reply, an edit to a task, a new task with its files, a memory, a routine or saved prompt, a checkpoint or handoff note, a quick task or a request for changes come back after a reload or a closed tab, kept in this browser for 30 days with **Start fresh** beside it. See also [`docs/my-words.md`](docs/my-words.md). Guides: [prompts with blanks and task templates](docs/prompt-blanks.md). |
| **Wake a sleeping computer** | With `python aihub.py wake on` at the computer that sleeps and at one that is on all the time, a computer that sleeps is woken when work waits for it: **Wake it** under it in **Computers** has another of your computers send the signal, and the page says "Awake, it took 48 seconds" or "No answer after 3 minutes". Off until you switch it on at the computers; by itself for work that came after it was last awake, not in your quiet hours, and at most three signals. See [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits). |
| **Skills and memories** | A shared, versioned skill store with purpose tags that computers follow by tag or name, and memories per project or hub-wide, each with its history: one that was saved over or deleted can be brought back ([`docs/memories.md`](docs/memories.md)). A skill you delete and publish again carries on from its last version, so every computer that follows it receives the new one. `brief_me` gives an agent the state, memories, skills and locks in one call. See [`docs/design-skills-and-state.md`](docs/design-skills-and-state.md). |
| **Texts to look at** | The hub looks through skills, memories, handoffs, plugins and project notes for signs of a planted instruction: characters nobody sees, text hidden in a comment, an encoded message, a command that fetches something from the web and runs it, or one that sends keys or settings away. A marked text shows **look at this** where you read it, a list under Settings, Security, Agent security, Texts to look at shows what is hidden, and an agent that reads one through the hub is told to treat it as data and tell you first. See also [`docs/planted-instructions.md`](docs/planted-instructions.md). |
| **Agent board** | A leader you pick breaks a goal into tasks, workers do them, several at once, and each is reviewed before it goes in. Look at the plan before work goes out, choose the tools and folders a task may use and how hard agents think, and pause or change tasks while they run. When an agent fails or runs out of usage, another takes over. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [one after another](docs/one-after-another.md), [what waits for you](docs/waiting-for-you.md). |
| **Tasks for people** | Give a task to yourself, to somebody on your hub or to somebody without an account: what to do, by when, and reminders at 9:00, an hour before its time and when it is late. Tick it off with the round button or Space, with Undo. Board work can wait for it: press **Let it wait for a person** on a task in To do, and it goes on when the person is done, with what they wrote handed to the agent that plans, does or reviews the work. On a team, each person's own page has **Your tasks**, with **Done** and **I can't do this**; only owners and the person can read a task. Their due days also stand in the seven days, in your calendar feed as "A task is due", and as a count in the digest. See [`docs/tasks-for-people.md`](docs/tasks-for-people.md). |
| **Stop at a price** | Give a board task or item a dollar limit in **Stop at $**, left empty for none; an item's limit covers all its tasks and their reviews together. While it runs the card says "About $1.32 of $2.00 used", and you can set or change a limit then. When it stops, the task moves to **Needs you** with the last thing the agent said: **Go on** with some more, look at the work first, or leave it, and it goes on in the same conversation when it can. Nothing unfinished goes into the project and no review starts. Claude Code and Codex on a computer or in Docker and OpenCode in Docker can keep a limit. See [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md). |
| **Does my plan pay off?** | Open **Status**, press the reported cost, and add what you pay a month for a plan such as Claude Max or ChatGPT Plus. The hub says what the same work would have cost at list prices, such as "Since 4 December: about $412 of work, 4.1 times what you pay", with the last three periods below. It says when it knows too little, and always names what is not counted: runs of board work and models without a price. See [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md). Guides: [work for when there is room](docs/when-there-is-room.md). |
| **Work Log** | Every board task's whole history in one place: each attempt, the saves it made, what its agent claimed checked against the evidence the hub holds itself, review, fixes, approvals, deployment and recovery, with its outcome kept apart from where it is deployed. Search and export board work, save filters, see a daily list and how each model, agent or computer is doing, check a project's health before work goes out, replay a task from its original revision, retry one from a revision it saved, compare two or three agents on it in isolated previews that expire, and ask plain questions about your work. See also [`docs/work-log.md`](docs/work-log.md). Guides: [take one task's work back out](docs/take-work-back-out.md). |
| **Widgets** | Home (the portal's front page) is one page of widgets that starts with Needs attention, Continue, In progress, Recent changes and Computers; Status and a person's own page start with a section of panels. **Arrange** lets you drag a widget where you want it and pull its right edge, lower edge or corner to resize it, with a mouse, a finger or the keys, and on Home every widget moves. See also [`docs/widgets.md`](docs/widgets.md). Guides: [the UI redesign](docs/ui-redesign.md). |
| **Day by day** | **Projects**, **Days** shows what happened across all your projects on a day or in a week: a year of small squares, darker for more, one picked day read by project with the tasks that finished, what went live, what was saved and by whom (a save made in parts is one line), sessions of agents that ended, memories and lessons kept and the cost where a price is known, for one day or seven, for all projects, a group or one project, by people or by agents and computers. **Copy as text** gives a short version or everything as Markdown, made in your browser with no model asked; a project's **History**, **Calendar** does the same for one project, and **Add widget** on Home has **Day by day**. See also [`docs/day-by-day.md`](docs/day-by-day.md). |
| **Plugins** | Add widgets, agents, repeating board jobs and screens of their own (a tab on a project, a page for the whole hub or a button on a kind of file) without changing the hub's code. Install a plugin from a file or a GitHub release, read everything it brings first, and turn it on by approving each permission it needs. The Agent Kit comes with the hub, and so do the **Research library** (a project's papers to read, highlight and cite, and agents to ask about them) and **Point and fix** (click what is wrong in a running app or on a picture and send it to an agent), both off until an owner turns them on. A plugin can also collect data on agents, board tasks, answers, what needs you and hand-offs, for the projects you pick and only through a read key you make. See [`docs/plugins.md`](docs/plugins.md). |
| **Pages people outside can open** | A share link shows one project to someone with no way into the hub, read-only, with a link that ends when you choose and can be turned off; private files, the hub's own config and any file the secret checks flag are never shown. **Show progress to someone** makes a page a client or a friend opens on any phone without signing in, with your words and steps whose state follows the board, never files, costs or errors. Both are off until an owner makes one. See [`docs/share-links.md`](docs/share-links.md) and [`docs/progress-page.md`](docs/progress-page.md). |
| **Open to the outside** | **Settings, Security, Open to the outside** lists every way into your hub that somebody opened, among them share links, progress pages, addresses that start work, calendar addresses, open previews, chat apps, issue trackers, other hubs, admin API keys, connected apps and every computer's key, each with what it lets in, who opened it, when it was last used and when it ends, and never the address or the key itself. Rows opened by someone who left, not used for 30 days or with no end date stand first, and each row that can be closed has **Close** (or **Pause** for an issue tracker) that asks first and says what stops; an owner can **Close every link and page** at once. See also [`docs/open-to-the-outside.md`](docs/open-to-the-outside.md). |
| **Compliance evidence** | A report of what the hub's own settings and records show for SOC 2 and FedRAMP High (NIST SP 800-53): sign-in, keys, access, approvals, the audit trail, backups, retention, encryption and releases, each marked set up, partly, off, not built or the organisation's own, and a row that says whether a FIPS module does the cryptography. Kept with a digest and downloaded as JSON, CSV or Markdown, for an auditor. Evidence, not a verdict. See [`docs/compliance-evidence.md`](docs/compliance-evidence.md). |
| **Signed audit trail** | Every new entry of the audit trail carries the hub's signature, made with a key whose private half is sealed with the hub's web token and so is not in the database or a backup, so a change made directly in the database shows. **Check the chain** checks every entry and signature; the panel names the key's fingerprint and since when entries are signed. See also [`docs/signed-audit-trail.md`](docs/signed-audit-trail.md). |
| **Sign-in rules** | In **Settings, Security, Access and API**, sign-in rules tighten how anyone signs in: a plain-text notice before anyone can sign in, shorter sessions and a cap on browsers signed in at once, passkeys only for the hub account, a check of new passwords against known leaks, and turning off people nobody has seen for a while. A team hub can also ask its identity provider for a passkey, security key or smart card. Every rule is off, or as it always was, until an owner changes it; only a person turned off for want of use loses their keys. See [`docs/signin-rules.md`](docs/signin-rules.md). |
| **Lessons and suggestions** | Fixes that board reviews keep asking for are offered back, with how often they came up, as a memory of the project, a hub-wide memory or a line in a skill. A person keeps, edits or drops each one, and kept lessons are named in the board's prompts so the next agent avoids them. A finished session can be looked through too: **Worth keeping?** brings back at most three suggestions, each showing exactly what would change in a memory or a skill, and nothing is kept without a person. See [`docs/lessons.md`](docs/lessons.md). |
| **Start pages** | Each project keeps a start page that brings itself up to date, and **Continue this project** goes on from the newest real work rather than the hub's own saves: the hub writes "Where the work stands" (the latest save and its next steps, open board work, notes not merged) between two marker lines in its AI_CONTEXT.md once the project goes quiet, so any agent can pick the work up cold. Text outside the markers, and hand edits inside them, stay yours. See [`docs/start-pages.md`](docs/start-pages.md). Guides: [rules for agents](docs/project-decisions.md), [agent settings a project carries](docs/project-agent-settings.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need (such as `OPENAI_API_KEY`); each computer keeps the values in its own keychain (`aihub.py secrets`) and fills them in when it runs the work. The hub never holds a value, and what comes back has each one blanked out. See [`docs/secrets.md`](docs/secrets.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side, and a hub restored from a backup pauses it until you send your newer version or take theirs. Each hub keeps its own rules, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption**: the portal's authenticator-app secret, the push sender key and the hub's copy of the recovery key are encrypted under a data key that your written-down recovery key also opens, so a replaced web token never locks you out. Backups and deploy backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and backup encryption is on. See also [`docs/encryption.md`](docs/encryption.md), [`docs/fips.md`](docs/fips.md). |
| **Proposed changes** | An agent proposes edits instead of saving them (`propose_change`), and nothing in the project changes until someone approves. A project can require this of chosen keys, computers, agents, people or groups. Proposals show in Approvals with the diff in reading order, where you can mark files read and write a note on a line for the author, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md) and [`docs/reviewing-changes.md`](docs/reviewing-changes.md). |
| **Setup and routing** | **Settings, General, Setup and routing** shows your computers, the agents and models each reports and, for each kind of work, the route that wins, its fallbacks and whether your data stays on a computer, your network or goes to a cloud service. When you allow it, computers report their GPUs and local model services (Ollama, LM Studio, llama.cpp, vLLM); you can test a found model, get a model into a computer's own Ollama after confirming its size and license, and set limits per computer. **Rules for where work goes**, for the hub or one project, keep data off cloud services, limit computers and cap a day's requests, tokens or spend, with a dry run first. See [`docs/setup-discovery.md`](docs/setup-discovery.md). Guides: [how hard agents think](docs/how-hard-agents-think.md). |
| **Profiles** | Save the board, routing and local AI settings as one file without keys or device ids, check what it would change, load it on another hub all or nothing, and roll it back. Four starters: personal, team, research and offline. A setup package carries one project's files, its setup as a template, its decisions for agents and its automation policy to another hub. See [`docs/profiles.md`](docs/profiles.md). |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with: who uses it, name, sign-in, what new keys and apps may do, the board, updates, backups and alerts, Git link defaults, the Agent Kit and keeping your own copy on GitHub. A team hub adds people, admins and review. Open it from Settings, General; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a saved revision: files that must or must not be there, size limits, text that must or must not appear, files that parse, no keys or passwords, no known security issues in dependencies, or a command such as the tests that a computer you pick runs (`aihub.py checks`). A failed check holds the deploy and alerts you once; a yes in Approvals sends it anyway. Off until you add a check. See [`docs/live-checks.md`](docs/live-checks.md). Guides: [new errors after a deploy](docs/new-errors-after-a-deploy.md). |
| **Project templates** | Set a project up for a web app, an API, a mobile app, research or infrastructure in one step: its checks before going live, the rules for where its work may run, and its Docker environment with the internet allow list. Preview lists every change, what each setting is now and what it becomes, and marks anything that loosens a limit; Apply makes exactly those changes or puts every setting back, and Roll back puts back the settings from just before an apply, and undoes any change made by hand to them since. See also [`docs/project-templates.md`](docs/project-templates.md). |
| **Clash screen** | When two agents change the same lines, the refused save is kept instead of lost. Open it on the clash screen, see the project's version beside the incoming one, and keep one side, both or your own text, or drop it. Clashes also show in Approvals, and an approved proposed change that no longer fits becomes a clash. Kept for 14 days by default. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's packages and versions, checked against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. See [`docs/dependencies.md`](docs/dependencies.md). Guides: [new packages](docs/new-packages.md). |
| **Deploy targets** | Computers whose owner allows it (`aihub.py deploys docker on`) offer their Docker Compose stacks; pick a new stack or one to join for a project in **Settings, Tasks and board, Deploy targets** or under **Deploy to** when adding board work. The computer checks the compose file first, starts only the project's services and puts the old images back if the start fails. See [`docs/deploy-targets.md`](docs/deploy-targets.md). Guides: [previews on other devices](docs/open-previews.md). |
| **Git link** | A project linked both ways to a GitHub or GitLab branch: saves become commits, commits come back, pull requests for chosen keys, checks on a branch first and SSH-signed commits. With ask before sending, Git gets nothing beyond the revision you approved, and names that differ only in capital letters stay in Git without stopping the rest. See [`docs/git-link.md`](docs/git-link.md). |
| **README refresh and release notes** | When a version rises, an agent brings the README up to date, writes the version's commit message and its release notes, and the push to Git waits for it. From 1.306.4 the refresh also shortens a README that has grown, keeping its sections, install steps, commands, links and pictures, and moves text that stands nowhere else to an archive page. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Automation recipes** | A routine can do a set job on one project: a status, a summary of the changes, a README or release notes proposal (as a diff that waits for a yes in Approvals), a failed-check summary or a look for duplicate board tasks, on a schedule, after a save once the project is quiet, or when checks fail. A recipe can also carry a flow of board tasks that run side by side or one after another, with conditions on changed files, approvals, deploy steps, and recovery steps that start only when a step fails, and start by itself on a schedule, after a save or from a rule once you turn that on. See [`docs/recipes.md`](docs/recipes.md). Guides: [everything that runs by itself](docs/runs-by-itself.md). |
| **Work from GitHub or GitLab** | In a project with a Git link: issues on GitHub or GitLab with a label (or given to an account, or picked by hand), failed checks and comments on the hub's own pull requests become work on the board, and a commit you approved closes the issue. The hub only reads there. Off until you switch it on. See [`docs/git-work.md`](docs/git-work.md). |
| **When this happens, do that** | Rules for a project: when a deploy, a check or a routine fails, board work needs you or finishes, some files change or nothing was saved for a while, add an item to the board, run a routine, start a flow or send an alert. Try one over the past days first, and ask any why it did or did not run. Off until a person makes one, with a pause and a daily most, and never on what a rule made. See [`docs/event-rules.md`](docs/event-rules.md). |
| **Send later, and the week** | A quick task or a saved prompt sent once at a time you pick or when an agent's usage limit resets, board tasks that wait for a time, and seven days of everything that is planned. See [`docs/send-later.md`](docs/send-later.md) and [`docs/week.md`](docs/week.md). |
| **See it in your calendar** | The bell, **Coming up**, **See it in your calendar** makes an address your calendar app reads: the next 14 days of routines, flows, scheduled tests, sent-later tasks, automation windows and board tasks with a time, in fixed words such as "Scheduled test" unless you tick **Show the names**. Off until an owner makes one; **New address** stops the old one at once, **Turn off** for good. See [`docs/week.md`](docs/week.md). |
| **Cloud agents** | Hand a board task to Codex Cloud or Claude Code in the cloud on your own plan. Off as shipped, off per project, and the work comes back as a change that waits for your yes. See [`docs/cloud-agents.md`](docs/cloud-agents.md). |
| **What is wrong** | Status opens with what is wrong with the hub, in plain words. Each line says what to do, and **Why** opens what it means and since when; a problem that can lose work says so at once, with one button that fixes it or the steps only you can do. See [`docs/hub-health.md`](docs/hub-health.md). |
| **Problems that keep coming back** | The same failure in three runs is listed once, in plain words, with how often and when it was first and last seen. The message as it came and every run are one press away, a failure nobody saw for three days or more is set apart as possibly over, and **Make a task** opens the board's Add box filled in, so nothing is made until you press Add. See [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md). |
| **Bring in** | Turn a `CLAUDE.md`, an `AGENTS.md`, your editor's rules or a chat export into memories, one card at a time, and pick what to keep; the files are read in your browser. See [`docs/bring-in.md`](docs/bring-in.md). |
| **Answer a waiting agent** | An agent that stops to ask can be answered from your phone or any browser, off until `aihub.py answers on` is run at that computer. See [`docs/answer-an-agent.md`](docs/answer-an-agent.md). Guides: [alerts on your phone](docs/phone-alerts.md). |
| **Ask the hub** | Ask a question in your own words, see the memories, saves, board tasks, skills and files about it, and have an answer written from those sources alone, each number opening its source. See [`docs/ask-the-hub.md`](docs/ask-the-hub.md). Guides: [find a conversation](docs/find-a-conversation.md). |
| **Write it up** | Turn a project's real history into lines for a CV, a page for a portfolio, a status update, a handover, or answers to the questions somebody would ask, each sentence tied to the facts behind it. **Tools**, **Write it up** gathers the facts by itself without a model (what the project is, named revisions, finished board tasks, what saves say they did, decisions, size and languages, the time it took, and how many saves name an agent); untick what should stay out, and the fact about agents always goes along. See also [`docs/write-it-up.md`](docs/write-it-up.md). |
| **Ready for agents?** | One folded line on a project's Overview says what would help an agent find its way there, such as a start page, a command that tests it or first tests, with one button for each. See [`docs/ready-for-agents.md`](docs/ready-for-agents.md). |
| **Copy a project** | A new project from any revision of another, with its files, checks, decisions and every limit. History, board, deploys, people and secrets start empty. See [`docs/copy-a-project.md`](docs/copy-a-project.md). |
| **Start from outside** | An address of a project that a script, a phone shortcut, an automation or a service calls to start work you wrote beforehand: a task for an agent, a task for a person, or an alert. None exists until an owner makes one. Each task for an agent waits for your yes, and what came stands in it as a quote. See [`docs/start-from-outside.md`](docs/start-from-outside.md). |
| **Issue trackers** | Work started from a Jira or Linear issue, with the result posted back. See [`docs/trackers.md`](docs/trackers.md). |
| **Webhooks and chat** | Signed event webhooks, and approvals, quick tasks and a daily digest from Slack or Teams. See [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md). |
| **Admin API and metrics** | Scoped admin API keys for scripts and a metrics endpoint for Prometheus or OpenTelemetry. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Storage and standby** | SQLite by default, PostgreSQL when you set `AI_DB_URL`, and a standby hub that takes over by itself. See [`docs/postgres-and-standby.md`](docs/postgres-and-standby.md). |
| **Weekly digest** | Once a week the hub tells you what every agent did across your projects, what looks stuck and what needs you: a Status panel, plus a counts-only alert on your phones, desktop apps and chat channels, and a `digest.weekly` webhook. Read-only, and for the hub's owner. See [`docs/weekly-digest.md`](docs/weekly-digest.md). |
| **Agent keys** | Claude Code, Codex, OpenCode and other agents on a computer each sign in with their own key issued under the computer's key, so the audit trail names the agent and you can revoke one agent on one computer. See [`docs/agent-keys.md`](docs/agent-keys.md). Guides: [tools and permissions](docs/tools-and-permissions.md). |
| **Watch and steer** | Open a board task that is Underway or in Review to watch what its agent prints, send it a note, pause it, move it to review early or take it over on its computer. Anyone who can read the task can watch; only the owner and co-owners steer, and every steer is recorded. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [stop a run that goes in circles](docs/going-in-circles.md). |
| **OpenCode workers** | Board work can run in locked-down Docker workers that hold OpenCode, Codex (on your ChatGPT plan) and Claude Code (on your Claude plan), with a fuller toolset, your own OpenCode config (MCP servers, instructions) tested before use, one fallback chain by provider when a model fails (resuming on the model that last worked) and any OpenAI-compatible provider you add, not only the built-in ones, Python 3.12 and 3.13 for uv, and updates that follow each deploy by themselves, as soon as the last task there ends. Codex sign-in for workers is made with a device code, so it no longer breaks when you sign in again on your own computer. See [`docs/opencode-config.md`](docs/opencode-config.md) and [`docs/worker-updates.md`](docs/worker-updates.md). Guide: [project OpenCode workers](deploy/opencode/README.md). |
| **Impact map** | When a library or an API changes in one project, the hub flags the other projects that use it (found by itself or set by hand), each flag with Checked, Drop and Check on the board; an API contract check names the projects a removed or changed field breaks before you approve it. A project can also keep requirements, decisions, defects and releases there, linked to the files, changes, board tasks and projects behind them, with a trace of what a change reaches and a portfolio across every project. A flag shows only to people and keys who may read both projects. See [`docs/impact-map.md`](docs/impact-map.md). |
| **Detections and flight recorder** | Detection rules open a case to review when an agent does something risky (many deletions, a key used from a new computer, bursts of refused calls). The flight recorder keeps what each agent did, encrypted and chained so a changed or removed entry shows, and exports it as evidence. See [`docs/detections.md`](docs/detections.md) and [`docs/flight-recorder.md`](docs/flight-recorder.md). |
| **Signed provenance** | Every save carries a signed record of which agent, computer, person and model made it and what it changed, checkable offline with `ssh-keygen`; an owner can require signed saves from computers that registered a signing key. See [`docs/provenance.md`](docs/provenance.md). |
| **Policy as code** | Export the hub's rules (access, approvals, guardrails, retention, detections and more) as one file, check it with a dry run, keep it in version control and load it on any hub, whole or not at all, as a numbered version. See [`docs/policy-as-code.md`](docs/policy-as-code.md). |
| **Search by meaning** | An optional small model that runs on the hub itself finds memories, skills and project files about the same thing even when the words differ, with Similar results under every search. Off until an owner turns it on. See [`docs/meaning-search.md`](docs/meaning-search.md). |
| **File editor** | Edit or add a project's files in the portal, with a diff before saving, locks, secret checks and review rules all applying. Edit opens at the line you were reading, or at the line you opened in **Who wrote this**; **Find** and **Replace** go through the file with a jump to a line, **Wrap** folds long lines and is remembered, and **Preview** shows Markdown as it will look, with **Format** for bold, italic and links, and lists that go on when you press Enter. See also [`docs/file-editor.md`](docs/file-editor.md), [`docs/who-wrote-this.md`](docs/who-wrote-this.md). |
| **Canvas** | A project can hold a canvas: cards with words, files, links and tasks joined by arrows and put in groups, as an ordinary `.canvas` file in the open JSON Canvas format, so every save is a revision and other programs open it too. Open **Tools**, **Canvas** to start empty or from a first map of the project made from its README, folders, open tasks and linked projects without a model, then write, join, group and tidy by mouse, finger or keys, with **As a list** for a small screen or a screen reader. See also [`docs/canvas.md`](docs/canvas.md). |
| **Marketplace** | Between hubs, off by default: an owner publishes chosen skills and plugins in a signed feed, and another hub reads what one brings before installing it. A plugin lab checks a plugin against the hub's version and tries it in a test hub of its own, so you see what an update adds before you agree. See [`docs/marketplace.md`](docs/marketplace.md). |
| **Try-it demo hub and hosted mode** | `deploy/demo` runs a hub anyone can try without a key, with sample projects, that resets every night. A hosted mode, off by default, runs a separate hub for each team under one control service. See [`docs/demo-hub.md`](docs/demo-hub.md) and [`docs/hosted-hub.md`](docs/hosted-hub.md). |
| **Operations** | Checked backups with a weekly restore test, and encrypted copies that one of your computers can keep ([`docs/full-backups.md`](docs/full-backups.md)). Alerts in the portal, on your phone, in chat and in the desktop apps ([`docs/desktop-apps.md`](docs/desktop-apps.md)). Deploys shown step by step, server updates that roll themselves back ([`UPDATING.md`](UPDATING.md)), scheduled tests, recovery rehearsals and support bundles without private details. Guides: [start a new hub from a backup](docs/start-from-backup.md). |

Security review starts at [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept and the known gaps.

## The portal

<p align="center">
  <img src="docs/images/portal-animations.webp" alt="A tour of the Animated look: the Projects page rising in, the sidebar marker sliding to Connect devices, a computer approved with a burst, Jump to opening a project, the tab underline sliding across Files and History, and a checkpoint saved with a burst" width="100%">
</p>

The **Animated** look (the default) moves cards, tabs and the sidebar marker, and marks an approved computer, a saved checkpoint or a sent handoff with a short burst; the **Motion** switch or your system's reduced-motion setting stops it, and the **Classic** look at `/classic` loads none of it. **Colours** offers dozens of colour themes and textures, dark, light or automatic.

**Home** is one page of widgets that starts with what needs you, and **Go through them** settles those one after another. The main menu keeps Home, Projects, Board, Review and Talk; the other pages are under **More**.

- **Talk** writes to an agent from any browser, also your phone, and answers one that waits. **Find a conversation** opens an earlier one again, and **Ask the hub** answers a question from what the hub holds.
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
<summary><b>1.312.0</b>: click what is wrong in a running app or on a picture and have an agent fix it, with before and after, client unchanged (aihub-1.100.0)</summary>

<br>

**Point and fix, a plugin that comes with the hub, lets you click what is wrong in a running preview of a project or mark it on a screenshot, say what should change, and send it to an agent as one request or one each, then see before and after.** See [`docs/releases/1.312.0.md`](docs/releases/1.312.0.md).

</details>

<details>
<summary><b>1.311.0</b>: a research library keeps a project's papers in one place to read, mark, cite and ask agents about, client unchanged (aihub-1.100.0)</summary>

<br>

**The Research library, a plugin that comes with the hub, keeps every paper of a project in one place to read with highlights and notes, add papers from files, BibTeX or a DOI, cite in APA, IEEE or ACM style, and ask agents about, with each answer kept as a note beside the paper.** See [`docs/releases/1.311.0.md`](docs/releases/1.311.0.md).

</details>

<details>
<summary><b>1.310.0</b>: plugins can bring screens of their own, with a reference and a working starter for anyone who writes one, client unchanged (aihub-1.100.0)</summary>

<br>

**A plugin can bring a tab on a project, a page for the whole hub or a button on a kind of file, locked away from your sign-in and turned on one permission at a time, and a reference, a working starter and a tool that tries one on your computer help anybody write one.** See [`docs/releases/1.310.0.md`](docs/releases/1.310.0.md).

</details>

<details>
<summary><b>1.307.0</b>: about fifty small faults fixed after a hands-on pass through the hub, with search by everyday words, client unchanged (aihub-1.100.0)</summary>

<br>

**A hands-on pass through the hub in a real browser fixed about fifty small faults across files, the board, reviews, search and Status, and pages and settings are now easier to find by everyday words.** See [`docs/releases/1.307.0.md`](docs/releases/1.307.0.md).

</details>

<details>
<summary><b>1.306.5</b>: a condensed README keeps its links to every guide, client unchanged (aihub-1.100.0)</summary>

<br>

**When a README is condensed, links that only an older version had stay within reach, and the README refresh panel says while a condense is under way.** See [`docs/releases/1.306.5.md`](docs/releases/1.306.5.md).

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
