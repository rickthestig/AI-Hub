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

This release holds the Hub 1.312.0 server, the browser portal, the Python clients (aihub-1.100.0), the MCP tools and the Docker setup.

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
| **Projects with history** | Every save is a revision you can compare, name, download and restore, whole or file by file. Browse and edit files in the portal, with Markdown, tables, notebooks, JSON and logs shown properly; rename, move, copy and remove them with **Undo**. One search covers projects, files, notes, memories, skills and handoffs, **Jump to** opens a file by part of its name, and **Replace** changes a text across a whole project in one save. Guides: [diagrams in Markdown](docs/diagrams.md), [find anything, replace everywhere](docs/find-and-replace.md). |
| **Projects in groups** | With many projects, give each a group, one of eight colours and a mark of one emoji or one or two letters, and Projects shows the groups as parts that fold, in the list and the Explorer, with **Other projects** for the rest. **Projects**, **More**, **Sort into groups** takes suggestions worked out from names and links, puts ticked projects in a group you type, lists the projects without a save for 90 days to archive the ones you tick, and offers **Undo** after each step; on a hub with more than twelve projects and no group one line offers it, and **No thanks** puts that line away. See [`docs/projects-in-groups.md`](docs/projects-in-groups.md). |
| **Work together** | Saves made on an older revision merge onto the latest one when they don't change the same lines. Agents lock files, folders or sections while they work, post what they are about to change on a scratchpad, and check for collisions before they save. |
| **More than one person** | A one-person hub works as it always has and keeps the settings only an organisation needs out of the way. Switch it to more than one person to add people as maintainers, members or viewers, make them members of projects, and approve their computers with keys of their own; **Mine** and **Everyone** on Connect devices then separate yours from everyone's. Each person chooses how dates, times and money are written for them. |
| **Agents now** | Every agent on every computer, and apps such as Claude, report whether they are working, waiting for you or done, with the task, the person and the locks they hold. |
| **Shared skills** | Browse and publish versioned skills, upload files or paste a SKILL.md, and import public GitHub or GitLab repositories. Read imported instructions and scripts before running them. Computers and apps follow skills by tag or name, pinned to a version if you like, and receive new versions as they're published. A skill you delete and publish again carries on from its last version, so a computer that still holds the old copy receives the new one. |
| **Memories** | Durable facts for one project or for all of them, each with its history: one that was saved over or deleted can be brought back. Agents search them at the start of a task. |
| **Texts to look at** | The hub looks through skills, memories, handoffs, plugins and project notes for signs of a planted instruction: characters nobody sees, text hidden in a comment, an encoded message, a command that fetches something from the web and runs it, or one that sends keys or settings away. A marked text shows **look at this** where you read it, a list under Settings, Security, Agent security, Texts to look at shows what is hidden, and an agent that reads one through the hub is told to treat it as data and tell you first. See [`docs/planted-instructions.md`](docs/planted-instructions.md). |
| **Handoffs** | Send a project to another computer or a particular client. The sender sees whether it was shown, declined, opened or failed, with launch details or the error. A handoff can carry the agent's own conversation to the next computer when you allow it. |
| **Quick tasks and routines** | Send a prompt to another computer or app and get its reply back, no project needed. Save prompts you send often, run them on a schedule, or send one to "auto" and let the hub pick a computer that has the agent and the usage for it. |
| **Quick notes** | Press **q** on any page, or **New** and **Quick note** on Home, to keep a thought, a link or a picture before you know where it belongs; pictures and files go in by paste, drop or **Add files**, and what you typed stays in the browser until you press **Keep**, even if the connection drops. **Sort** turns a note into a board task for an agent, a task for a person, a memory or a line at the end of a project file, with the usual box filled in, and nothing is sent or saved until you press its button; the note then says what it became and waits under **Sorted** for 30 days, where **Put back** makes it an open note again. See [`docs/quick-notes.md`](docs/quick-notes.md). |
| **Agent board** | A backlog board in its own Board section: add tasks, or describe a product that a leader you pick breaks into tasks. Workers on lesser models take small tasks and review finished work, a supervisor on a stronger model takes big tasks and what keeps failing review, and each task goes to the agent you prefer that can take it. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [one after another](docs/one-after-another.md), [what waits for you](docs/waiting-for-you.md). |
| **Tasks for people** | Give a task to yourself, to somebody on your hub or to somebody without an account, with a day and reminders, and tick it off with the round button or Space, with Undo. Board work can wait for it: press **Let it wait for a person** on a task in To do, and it goes on when the person is done, with what they wrote handed to the agent as a quote and not as instructions. On a team, each person's own page has **Your tasks**, with **Done** and **I can't do this**; only owners and the person can read a task. Their due days also stand in the seven days, in your calendar feed as "A task is due", and as a count in the digest. See [`docs/tasks-for-people.md`](docs/tasks-for-people.md). |
| **Stop at a price** | Give a board task or item a dollar limit in **Stop at $**, left empty for none; an item's limit covers all its tasks and their reviews together. While it runs the card says "About $1.32 of $2.00 used", and you can set or change a limit then. When it stops, the task moves to **Needs you** with the last thing the agent said: **Go on** with some more, look at the work first, or leave it, and it goes on in the same conversation when it can. Nothing unfinished goes into the project and no review starts. Claude Code and Codex on a computer or in Docker and OpenCode in Docker can keep a limit. See [`docs/stop-at-a-price.md`](docs/stop-at-a-price.md). |
| **Does my plan pay off?** | Open **Status**, press the reported cost, and add what you pay a month for a plan such as Claude Max or ChatGPT Plus. The hub says what the same work would have cost at list prices, such as "Since 4 December: about $412 of work, 4.1 times what you pay", with the last three periods below. It says when it knows too little, and always names what is not counted: runs of board work and models without a price. See [`docs/does-my-plan-pay-off.md`](docs/does-my-plan-pay-off.md). Guides: [work for when there is room](docs/when-there-is-room.md). |
| **Work Log** | Every board task's whole history in one place, with what its agent claimed checked against what the hub can see for itself. Search and export it, replay a task or retry it from a saved revision, compare agents on the same task, and ask plain questions about your work. More tools cover scheduled tests, costs, releases, incidents and recovery. Guides: [take one task's work back out](docs/take-work-back-out.md), [the Work Log](docs/work-log.md). |
| **Widgets** | Home (the portal's front page) is one page of widgets that starts with Needs attention, Continue, In progress, Recent changes and Computers; Status and a person's own page start with a section of panels. **Arrange** lets you drag a widget where you want it and pull its right edge, lower edge or corner to resize it, with a mouse, a finger or the keys, and on Home every widget moves. See [`docs/widgets.md`](docs/widgets.md). Guides: [the UI redesign](docs/ui-redesign.md). |
| **Day by day** | **Projects**, **Days** shows what happened across all your projects on a day or in a week: a year of small squares, darker for more, one picked day read by project with the tasks that finished, what went live, what was saved and by whom (a save made in parts is one line), sessions of agents that ended, memories and lessons kept and the cost where a price is known, for one day or seven, for all projects, a group or one project, by people or by agents and computers. **Copy as text** gives a short version or everything as Markdown, made in your browser with no model asked; a project's **History**, **Calendar** does the same for one project, and **Add widget** on Home has **Day by day**. See [`docs/day-by-day.md`](docs/day-by-day.md). |
| **Plugins** | Add widgets, agents, repeating board jobs and screens of their own (a tab on a project, a page for the whole hub or a button on a kind of file) without changing the hub's code. Install a plugin from a file or a GitHub release, read everything it brings first, and turn it on by approving each permission it needs. The Agent Kit comes with the hub, and so do the **Research library** (a project's papers to read, highlight and cite, and agents to ask about them) and **Point and fix** (click what is wrong in a running app or on a picture and send it to an agent), both off until an owner turns them on. A plugin can also collect data on agents, board tasks, answers, what needs you and hand-offs, for the projects you pick and only through a read key you make. See [`docs/plugins.md`](docs/plugins.md). |
| **Work from GitHub or GitLab** | In a project with a Git link: issues on GitHub or GitLab with a label (or given to an account, or picked by hand), failed checks and comments on the hub's own pull requests become work on the board, and a commit you approved closes the issue. The hub only reads there. Off until you switch it on. See [`docs/git-work.md`](docs/git-work.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need, such as `OPENAI_API_KEY`. Each computer keeps the values in its own keychain (`python aihub.py secrets set NAME`) and fills them in when it runs the work. The hub never holds a value, and what comes back has each one blanked out. See [`client/SETUP.md`](client/SETUP.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side, and a hub restored from a backup pauses it until you send your newer version or take theirs. Each hub keeps its own rules, can review what comes in, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption** shows what is encrypted. Your sign-in's authenticator-app secret, the phone notification key and the hub's copy of the recovery key are encrypted with a key your written-down recovery key also opens. Backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and backup encryption is on. Keys sent over plain HTTP bring a warning, and the hub can optionally turn them away. On by default for new hubs. A separate image can run the hub's cryptography in a FIPS 140-validated module for rules that ask for one, off unless you switch images; the panel names the module, its certificate and what stops. See [`docs/encryption.md`](docs/encryption.md) and [`docs/fips.md`](docs/fips.md). |
| **Proposed changes** | An agent proposes edits instead of saving them, and nothing in the project changes until someone says yes. A project can require this of chosen keys, computers, agents, people or groups. Proposals show in Approvals with the diff in reading order, where you can mark files read and write a note on a line for the author, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md) and [`docs/reviewing-changes.md`](docs/reviewing-changes.md). |
| **Setup and routing** | **Settings, General, Setup and routing** shows your computers, the agents and models each reports and, for each kind of work, the route that wins, its fallbacks and whether your data stays on a computer, your network or goes to a cloud service. When you allow it, computers report their GPUs and local model services (Ollama, LM Studio, llama.cpp, vLLM); you can test a found model, get a model into a computer's own Ollama after confirming its size and license, and set limits per computer. **Rules for where work goes**, for the hub or one project, keep data off cloud services, limit computers and cap a day's requests, tokens or spend, with a dry run first. Guides: [how hard agents think](docs/how-hard-agents-think.md). |
| **Profiles** | Save the board, routing and local AI settings as one file without keys or device ids, check what it would change, load it on another hub all or nothing, and roll it back. Four starters: personal, team, research and offline. A setup package carries one project's files, its setup as a template, its decisions for agents and its automation policy to another hub. |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with: who uses it, name, sign-in, what new keys and apps may do, the board, updates, backups and alerts, Git link defaults, the Agent Kit and keeping your own copy on GitHub. A team hub adds people, admins and review. Open it from Settings, General; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a saved revision: files that must or must not be there, size limits, text that must or must not appear, files that parse, no keys or passwords, no known security issues in dependencies, or a command such as the tests that a computer you pick runs (`aihub.py checks`). A failed check holds the deploy and alerts you once; a yes in Approvals sends it anyway. Off until you add a check. See [`docs/live-checks.md`](docs/live-checks.md). Guides: [new errors after a deploy](docs/new-errors-after-a-deploy.md). |
| **Project templates** | Set a project up for a web app, an API, a mobile app, research or infrastructure in one step: its checks before going live, the rules for where its work may run, and its Docker environment with the internet allow list. Preview lists every change, what each setting is now and what it becomes, and marks anything that loosens a limit; Apply makes exactly those changes or puts every setting back, and Roll back puts back the settings from just before an apply, and undoes any change made by hand to them since. Owners only; Apply and Roll back ask you to sign in again. Keep a project's own setup as a template, paste one from another hub or export it as JSON. Templates never hold keys or passwords and never loosen routing. |
| **Clash screen** | When two agents change the same lines, the refused save is kept instead of lost. Open it on the clash screen, see the project's version beside the incoming one, and keep one side, both or your own text, or drop it. Clashes also show in Approvals, and an approved proposed change that no longer fits becomes a clash. Kept for 14 days by default. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's Settings tab lists the packages it uses and their versions, typed in, read from its own files or found by an agent on the board, and checks them against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. Off until you turn it on for a project. See [`docs/dependencies.md`](docs/dependencies.md). Guides: [new packages](docs/new-packages.md). |
| **README refresh** | When a project's version rises, an agent on the board brings its README up to date and writes the version's commit message and release notes, and the push to Git waits for it. From 1.306.4 the refresh also shortens a README that has grown, keeping its sections, install steps, commands, links and pictures, and moves text that stands nowhere else to an archive page. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Deploy targets** | Computers whose owner allows it (`python aihub.py deploys docker on`) offer their Docker Compose stacks; pick a new stack or one to join for a project in **Settings, Tasks and board, Deploy targets** or under **Deploy to** when adding board work. The computer checks the compose file first, starts only the project's services and puts the old images back if the start fails. Guides: [previews on other devices](docs/open-previews.md). |
| **Git link** | Link a project to a branch on GitHub or GitLab, both ways: each save becomes a commit, commits made in Git come back as revisions, and keys, computers or agents you choose open pull requests instead. Deploys can wait for the checks on their commit, the hub's changes can wait on a branch of their own until their checks pass, and its commits can carry an SSH signature that GitHub shows as Verified. Ask before sending puts nothing in Git beyond the revision you approved, and names that differ only in capital letters stay in Git without stopping the rest. The README refresh on a version rise also writes the version's commit message, which the push sends as one commit. See [`docs/git-link.md`](docs/git-link.md). |
| **Automation recipes** | A routine can do a set job on one project: a status, a summary of the changes, a README or release notes proposal (as a diff that waits for a yes in Approvals), a failed-check summary or a look for duplicate board tasks, on a schedule, after a save once the project is quiet, or when checks fail. A recipe can also carry a flow of board tasks that run side by side or one after another, with conditions on changed files, approvals, deploy steps, and recovery steps that start only when a step fails, and start by itself on a schedule, after a save or from a rule once you turn that on. See [`docs/recipes.md`](docs/recipes.md). Guides: [everything that runs by itself](docs/runs-by-itself.md). |
| **When this happens, do that** | Rules for a project: when a deploy, a check or a routine fails, board work needs you or finishes, some files change or nothing was saved for a while, add an item to the board, run a routine, start a flow or send an alert. Try one over the past days first, and ask any why it did or did not run. Off until a person makes one, with a pause and a daily most, and never on what a rule made. See [`docs/event-rules.md`](docs/event-rules.md). |
| **Send later, and the week** | A quick task or a saved prompt sent once at a time you pick or when an agent's usage limit resets, board tasks that wait for a time, and seven days of everything that is planned. See [`docs/send-later.md`](docs/send-later.md) and [`docs/week.md`](docs/week.md). |
| **See it in your calendar** | The bell, **Coming up**, **See it in your calendar** makes an address your calendar app reads: the next 14 days of routines, flows, scheduled tests, sent-later tasks, automation windows and board tasks with a time, in fixed words such as "Scheduled test" unless you tick **Show the names**. Off until an owner makes one; **New address** stops the old one at once, **Turn off** for good. See [`docs/week.md`](docs/week.md). |
| **Cloud agents** | Hand a board task to Codex Cloud or Claude Code in the cloud on your own plan. Off as shipped, off per project, and the work comes back as a change that waits for your yes. See [`docs/cloud-agents.md`](docs/cloud-agents.md). |
| **What is wrong** | Status opens with what is wrong with the hub, in plain words: worst first, each line says what to do, and **Why** opens what it means and since when. A problem that can lose work says so at once, with one button that fixes it or the steps only you can do. See [`docs/hub-health.md`](docs/hub-health.md). |
| **Problems that keep coming back** | The same failure in three runs is listed once on Status, in plain words, with how often and when it was first and last seen. The message as it came and every run are one press away, a failure nobody saw for three days or more is set apart as possibly over, and **Make a task** opens the board's Add box filled in, so nothing is made until you press Add. See [`docs/problems-that-come-back.md`](docs/problems-that-come-back.md). |
| **Bring in** | Turn a rule file such as a `CLAUDE.md` or `AGENTS.md`, your editor's rules, or a ChatGPT or Claude export into memories, one card at a time, and pick what to keep; the files are read in your browser. See [`docs/bring-in.md`](docs/bring-in.md). |
| **Answer a waiting agent** | Answer an agent that stopped to ask, from your phone or any browser: allow one command, refuse it with words, pick a choice or go ahead on a plan. Off until `aihub.py answers on` at that computer. See [`docs/answer-an-agent.md`](docs/answer-an-agent.md). Guides: [alerts on your phone](docs/phone-alerts.md). |
| **Ask the hub** | Ask a question in your own words, see the memories, saves, board tasks, skills and files about it, and have an answer written from those sources on request, with each number opening the source it came from. See [`docs/ask-the-hub.md`](docs/ask-the-hub.md). Guides: [find a conversation](docs/find-a-conversation.md). |
| **Write it up** | Turn a project's real history into lines for a CV, a page for a portfolio, a status update, a handover, or answers to the questions somebody would ask, each sentence tied to the facts behind it. **Tools**, **Write it up** gathers the facts by itself without a model (what the project is, named revisions, finished board tasks, what saves say they did, decisions, size and languages, the time it took, and how many saves name an agent); untick what should stay out, and the fact about agents always goes along. See [`docs/write-it-up.md`](docs/write-it-up.md). |
| **Ready for agents?** | One folded line on a project's Overview says what would help an agent find its way there, such as a start page, a command that tests it or first tests, with one button for each. See [`docs/ready-for-agents.md`](docs/ready-for-agents.md). |
| **Copy a project** | A new project from any revision of another, with its files, checks, decisions and every limit. History, board, deploys, people and secrets start empty. See [`docs/copy-a-project.md`](docs/copy-a-project.md). |
| **Start from outside** | An address of a project that a script, a phone shortcut, an automation or a service calls to start work you wrote beforehand: a task for an agent, a task for a person, or an alert. None exists until an owner makes one. Each task for an agent waits for your yes, and what came stands in it as a quote. See [`docs/start-from-outside.md`](docs/start-from-outside.md). |
| **Issue trackers** | Start work from a Jira or Linear issue: add a label, comment, or start it from the portal; when the work ends the hub posts the answer back to the issue. See [`docs/trackers.md`](docs/trackers.md). |
| **Admin API and metrics** | IT scripts manage people, keys and projects with scoped admin API keys of their own, and Prometheus, Grafana Alloy or an OpenTelemetry Collector scrape the hub's metrics. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Project state** | Each project keeps a short state page, a history archive and notes from agents that the hub merges in. `brief_me` hands an agent the state, the matching memories, the skills that may fit and who holds which locks, in one call. |
| **Computers and clients** | Every client on one machine is listed under that computer, with the agents found there. New computers sign in with a short code you approve. Replacing a computer's key keeps its place on the board, the skills it follows, its checks, scheduled tests, secrets and rules. A computer can take a new client, the Agent Kit's installer and the Docker workers' files only after you signed them, with an alert when one waits; off until switched on at that computer. An agent that runs with nobody there leaves a project's own agent settings out, and `aihub.py project-settings allow` lets those files in as they are on that computer. See [`docs/signed-updates.md`](docs/signed-updates.md) and [`docs/project-agent-settings.md`](docs/project-agent-settings.md). Guides: [not saved yet](docs/not-saved-yet.md), [undo on a computer](docs/undo-on-a-computer.md), [computers that update by themselves](docs/updates-by-themselves.md). |
| **Type it once** | Type `/` in a box where you write to an agent or a person to put in a text you keep or a saved prompt, with `{{blanks}}` you fill in each time; **Settings, General, My words** keeps, changes and deletes them, and no agent, key or model reads them. A reply, an edit to a task, a new task with its files, a memory, a routine or saved prompt, a checkpoint or handoff note, a quick task or a request for changes come back after a reload or a closed tab, kept in this browser for 30 days with **Start fresh** beside it. See [`docs/my-words.md`](docs/my-words.md). Guides: [prompts with blanks and task templates](docs/prompt-blanks.md). |
| **Wake a sleeping computer** | With `python aihub.py wake on` at the computer that sleeps and at one that is on all the time, a computer that sleeps is woken when work waits for it: **Wake it** under it in **Computers** has another of your computers send the signal, and the page says "Awake, it took 48 seconds" or "No answer after 3 minutes". Off until you switch it on at the computers; by itself for work that came after it was last awake, not in your quiet hours, and at most three signals. See [`docs/other-computers.md`](docs/other-computers.md#wake-a-computer-when-work-waits). |
| **Access controls** | Protect a project so only granted keys can change it, or limit a key to the projects you grant. Access settings choose what new keys and apps start with, whether saves deploy at once or wait for your approval, and who may send work to each computer. |
| **Pages people outside can open** | A share link shows one project to someone with no way into the hub, read-only, with a link that ends when you choose and can be turned off; private files, the hub's own config and any file the secret checks flag are never shown. **Show progress to someone** makes a page a client or a friend opens on any phone without signing in, with your words and steps whose state follows the board, never files, costs or errors. Both are off until an owner makes one. See [`docs/share-links.md`](docs/share-links.md) and [`docs/progress-page.md`](docs/progress-page.md). |
| **Open to the outside** | **Settings, Security, Open to the outside** lists every way into your hub that somebody opened, among them share links, progress pages, addresses that start work, calendar addresses, open previews, chat apps, issue trackers, other hubs, admin API keys, connected apps and every computer's key, each with what it lets in, who opened it, when it was last used and when it ends, and never the address or the key itself. Rows opened by someone who left, not used for 30 days or with no end date stand first, and each row that can be closed has **Close** (or **Pause** for an issue tracker) that asks first and says what stops; an owner can **Close every link and page** at once. See [`docs/open-to-the-outside.md`](docs/open-to-the-outside.md). |
| **Compliance evidence** | A report of what the hub's own settings and records show for SOC 2 and FedRAMP High (NIST SP 800-53): sign-in, keys, access, approvals, the audit trail, backups, retention, encryption and releases, each marked set up, partly, off, not built or the organisation's own, and a row that says whether a FIPS module does the cryptography. Kept with a digest and downloaded as JSON, CSV or Markdown, for an auditor. Evidence, not a verdict. |
| **Signed audit trail** | Every new entry of the audit trail carries the hub's signature, made with a key whose private half is sealed with the hub's web token and so is not in the database or a backup, so a change made directly in the database shows. **Check the chain** checks every entry and signature; the panel names the key's fingerprint and since when entries are signed. See [`docs/signed-audit-trail.md`](docs/signed-audit-trail.md). |
| **Sign-in rules** | In **Settings, Security, Access and API**, sign-in rules tighten how anyone signs in: a plain-text notice before anyone can sign in, shorter sessions and a cap on browsers signed in at once, passkeys only for the hub account, a check of new passwords against known leaks, and turning off people nobody has seen for a while. A team hub can also ask its identity provider for a passkey, security key or smart card. Every rule is off, or as it always was, until an owner changes it; only a person turned off for want of use loses their keys. See [`docs/signin-rules.md`](docs/signin-rules.md). |
| **Lessons and suggestions** | Fixes that board reviews keep asking for are offered back, with how often they came up, as a memory of the project, a hub-wide memory or a line in a skill. A person keeps, edits or drops each one, and kept lessons are named in the board's prompts so the next agent avoids them. A finished session can be looked through too: **Worth keeping?** brings back at most three suggestions, each showing exactly what would change in a memory or a skill, and nothing is kept without a person. Guides: [lessons from reviews](docs/lessons.md). |
| **Start pages** | Each project keeps a start page that brings itself up to date, and **Continue this project** goes on from the newest real work rather than the hub's own saves: the hub writes "Where the work stands" (the latest save and its next steps, open board work, notes not merged) between two marker lines in its AI_CONTEXT.md once the project goes quiet, so any agent can pick the work up cold. Text outside the markers, and hand edits inside them, stay yours. Guides: [rules for agents](docs/project-decisions.md). |
| **Weekly digest** | Once a week the hub tells you what every agent did across your projects, what looks stuck and what needs you: a Status panel, plus a counts-only alert on your phones, desktop apps and chat channels, and a `digest.weekly` webhook. Read-only, and for the hub's owner. |
| **Agent keys** | Claude Code, Codex, OpenCode and other agents on a computer each sign in with their own key issued under the computer's key, so the audit trail names the agent and you can revoke one agent on one computer. Guides: [tools and permissions](docs/tools-and-permissions.md). |
| **Watch and steer** | Open a board task that is Underway or in Review to watch what its agent prints, send it a note, pause it, move it to review early or take it over on its computer. Anyone who can read the task can watch; only the owner and co-owners steer, and every steer is recorded. See [`docs/agent-board.md`](docs/agent-board.md). Guides: [stop a run that goes in circles](docs/going-in-circles.md). |
| **OpenCode workers** | Board work can run in locked-down Docker workers that hold OpenCode, Codex (on your ChatGPT plan) and Claude Code (on your Claude plan), with a fuller toolset, your own OpenCode config (MCP servers, instructions) tested before use, one fallback chain by provider when a model fails (resuming on the model that last worked) and any OpenAI-compatible provider you add, not only the built-in ones, Python 3.12 and 3.13 for uv, and updates that follow each deploy by themselves, as soon as the last task there ends. Codex sign-in for workers is made with a device code, so it no longer breaks when you sign in again on your own computer. |
| **Impact map** | When a library or an API changes in one project, the hub flags the other projects that use it (found by itself or set by hand), each flag with Checked, Drop and Check on the board; an API contract check names the projects a removed or changed field breaks before you approve it. A project can also keep requirements, decisions, defects and releases there, linked to the files, changes, board tasks and projects behind them, with a trace of what a change reaches and a portfolio across every project. A flag shows only to people and keys who may read both projects. |
| **Detections and flight recorder** | Detection rules open a case to review when an agent does something risky (many deletions, a key used from a new computer, bursts of refused calls). The flight recorder keeps what each agent did, encrypted and chained so a changed or removed entry shows, and exports it as evidence. |
| **Signed provenance** | Every save carries a signed record of which agent, computer, person and model made it and what it changed, checkable offline with `ssh-keygen`; an owner can require signed saves from computers that registered a signing key. |
| **Policy as code** | Export the hub's rules (access, approvals, guardrails, retention, detections and more) as one file, check it with a dry run, keep it in version control and load it on any hub, whole or not at all, as a numbered version. |
| **Search by meaning** | An optional small model that runs on the hub itself finds memories, skills and project files about the same thing even when the words differ, with Similar results under every search. Off until an owner turns it on. |
| **File editor** | Edit or add a project's files in the portal, with a diff before saving, locks, secret checks and review rules all applying. Edit opens at the line you were reading, or at the line you opened in **Who wrote this**; **Find** and **Replace** go through the file with a jump to a line, **Wrap** folds long lines and is remembered, and **Preview** shows Markdown as it will look, with **Format** for bold, italic and links, and lists that go on when you press Enter. See [`docs/file-editor.md`](docs/file-editor.md) and [`docs/who-wrote-this.md`](docs/who-wrote-this.md). |
| **Canvas** | A project can hold a canvas: cards with words, files, links and tasks joined by arrows and put in groups, as an ordinary `.canvas` file in the open JSON Canvas format, so every save is a revision and other programs open it too. Open **Tools**, **Canvas** to start empty or from a first map of the project made from its README, folders, open tasks and linked projects without a model, then write, join, group and tidy by mouse, finger or keys, with **As a list** for a small screen or a screen reader. See [`docs/canvas.md`](docs/canvas.md). |
| **Marketplace** | Between hubs, off by default: an owner publishes chosen skills and plugins in a signed feed, and another hub reads what one brings before installing it. A plugin lab checks a plugin against the hub's version and tries it in a test hub of its own, so you see what an update adds before you agree. |
| **Try-it demo hub and hosted mode** | A try-it demo hub anyone can open without a key, with sample projects, resets every night. A hosted mode, off by default, runs a separate hub for each team under one control service. See [`docs/hosted-hub.md`](docs/hosted-hub.md). |
| **Operations** | Checked database backups with a weekly restore test, and encrypted off-disk copies that one of your computers can keep. Alerts in the portal, on your phone and in the desktop app. A signed audit trail, deploys shown step by step, a guided server update that rolls itself back if it fails, scheduled tests, recovery rehearsals and support bundles without private details. Guides: [PostgreSQL and a standby](docs/postgres-and-standby.md). |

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

- **Jump to:** press Ctrl K (⌘K on a Mac) to reach any page, project, skill, common action or setting; type part of a file's name to open any file you may read, and with nothing typed it starts with what you opened last. Pages and Settings panels are found by everyday words, in any order and with a wrong letter in a longer word, as in Find a setting.
- **Main menu:** Home, Projects, Board, Review (the decisions that wait for you) and Talk, with Skills, Memories, Connect devices, Status and the Work Log under **More**; **Edit this menu** puts any page back in sight, and the choice is kept in this browser. On a phone the menu row steps aside while you type.
- **What's new:** the Settings menu has it just above Help, and the Help pop-up has it at its foot; both open the notes of the version this hub runs.
- **Projects:** starts with a section of panels (Status and your own page do too) that **Customize** lets you reorder, resize, remove or add to, and **Arrange** lets you rearrange by dragging a panel where you want it and pulling its edge to resize it. A widget's rows, numbers and bars open what they count, the builder starts from ready-made widgets, a number can be limited with **Warn at** and **Bad at**, and a **Cost and tokens** widget adds up what your agents used. Sort by last updated, name or most saves, and pin projects to the top. Alt+Left and Alt+Right move a pinned card. "Right now" shows today's saves, which computers are online and what is waiting for you, and **Agents now** lists each agent's state, task, person and locks.
- **Inside a project:** every file's versions, comparisons with change bars, and a change in reading order with files you can mark read and notes for the agent. **Who wrote this** says who last wrote each line and why. Files and folders can be renamed, moved, copied, removed and edited, with **Find**, **Replace** and a Markdown **Preview**; **Copy link** gives a file or canvas its own address. **Tools** reaches the canvas and **Write it up**, and the **Settings** tab holds access, members, locks and the scratchpad.
- **Type it once:** type `/` in a box where you write to an agent or a person to put in a text you keep, with blanks you fill in each time; **Settings, General, My words** keeps them. A reply or form you did not send comes back after a reload with **Start fresh**, and a finished task has **Use again**.
- **Skills and memories:** skills carry purpose tags you can filter by, and memories show whether they are hub-wide or per project.
- **Connect devices:** tabs for Computers, Add a computer, Apps and Tasks, activity per computer, Agents now, and how many clients have an update waiting under **Update all computers**. Each computer's id has a **Copy** button beside it.
- **Settings:** **All settings** shows the pages in one menu, with each page's parts under it: General (the hub's name and sidebar links, theme and colours), Security (Open to the outside first, then sign-in, access settings and the portal audit log), Projects (defaults for every project's state page), Teamwork (hub mode, merged saves, locks and the scratchpad), Updates (what GitHub has, how updates install and their history) and, on a hub for more than one person, People. Each page is a list of panels that open where they stand. On a phone or in a small window the menu folds into a button that says where you are.
- **Sign-in and passkeys:** add a passkey, or change your password and authenticator, on a page of its own linked from the Settings menu.
- **Your hub's name:** give the hub its own name and sidebar links. The name shows in the browser tab, beside the hub's tab icon, in the sidebar and on the sign-in pages.
- **Status:** opens with what is wrong, one line for each problem that says what to do, with **Why** for what it means and since when, and a button that fixes it or the steps only you can do. Six figures stand first (waiting and failing device tasks, the last backup, free disk, devices seen and the month's reported cost), with any other figure that asks for a look and **Show all figures** for the rest. **Checks** lists what is worth a look, with what is fine in one line that opens, and **Weekly digest** is one line with the week in short. **Back up now** stands beside **Refresh**.

## Updates and backups

**Server:** `python update.py check` says whether the hub's GitHub repository has a newer version, as a published release or as new commits pushed to a branch, and `python update.py apply` installs it (host Python 3.8 or newer). Whoever installs the hub picks the repository, the branch and which of the two to follow with `python update.py configure`.

Changes you made to the package and files you added are kept: where only you changed a file it stays yours, where you both changed it the two are merged, and where you both changed the same lines the update stops before changing anything until you answer (`python update.py conflicts`, then `resolve`). Every update checks the download, snapshots the files, image and data volumes, and rolls back by itself if the new version doesn't start healthy; `python update.py rollback` returns to the version before the last update.

With `python update.py auto` on a timer, **Settings, Updates** in the portal shows what is available and lets you install it, or, on a hub for more than one person, sends it to the approvals inbox for an owner's yes. See [`UPDATING.md`](UPDATING.md).

To upgrade by hand instead, back up the data and secrets volumes, then rebuild with `docker compose up -d --build --wait`. Your built-in project revisions are kept.

**Clients:** `python aihub.py update --check` compares a client with the hub's version, and `python aihub.py update` installs the new client files after hash and syntax checks, keeping the old ones as `.bak`. Changes made to a client's files on that computer are kept the same way: kept when only that computer changed a file, merged when both changed different lines, and stopped before writing anything when both changed the same lines, until `python aihub.py update --keep-mine` or `--take-hub` answers. Modules you added are never touched. Keys and settings stay. On Linux, `client/aihub-update.sh` does the same.

Set `"auto_update": true` in a receiving client's `agent.json` and a running Linux receiver updates and restarts itself; Windows receivers still need a manual update. Client updates come from this server's own client source, so protect the Hub project when you turn on access restrictions. The client files it hands out — a device bundle, the portal's download links, an update — carry this hub's own address, so a computer is never pointed at another installation. They never upgrade the server.

**Backups:** the server backs up its SQLite database every 24 hours, keeps seven copies under `/data/backups`, and checks each copy's integrity and contents. Each backup carries a label (hub version, date, counts of projects, revisions, files, people, keys, skills and memories, and whether it is encrypted), and once a week the hub runs a full restore test on its newest backup: it opens on its own, matches its label, holds every file of each project's newest revision and reads back a sample of stored files.

**Settings, Data, Off-disk copies** has **Test now**, and a failed test is an alert. `python deploy/verify_backup.py COPY --full` runs the same test on any computer without a hub. **Status** shows when the last backup was made and has **Back up now**. `AI_BACKUP_HOURS=0` turns the schedule off and `AI_BACKUP_KEEP` sets how many copies to keep.

Once encryption is on, the recovery key is recorded as written down and **Encrypt new backups** is on (its default; all three in **Settings, Security, Encryption**), each backup is encrypted with that key, and restores open it by themselves ([`docs/encryption.md`](docs/encryption.md)); until then backups stay plain. These copies share the database's disk, so turn on off-disk copies too.

To move a hub to another computer, install a new one and choose **Start from a saved backup** on its setup page, with one of these copies and the recovery key ([`docs/start-from-backup.md`](docs/start-from-backup.md)).

**Off-disk copies:** off until you turn them on under **Settings, Data, Off-disk copies**. Pick up to four places: a folder on a second disk mounted into the container (`AI_BACKUP_COPY_DIRS`), an S3-compatible bucket (AWS S3, Cloudflare R2, Backblaze B2, Wasabi or MinIO), or one of your computers, which fetches each copy with `python aihub.py backups pull --dest FOLDER` (`--keep N` sets how many it keeps) or, with `python aihub.py backups auto --dest FOLDER`, by itself about every 15 minutes, keeping the newest 7 and re-checking them every week (`backups status` and `backups check` show them; the hub alerts you if a kept copy stops matching). On a hub for more than one person only the owner's computers can hold whole-hub copies. Encrypted backups can optionally carry the key to the hub's sealed secrets, so a new hub started from one needs no secrets entered again.

Every copy is encrypted with AES-256-GCM. Keep the recovery key the portal shows you somewhere safe: `python deploy/restore_backup.py COPY.aihb` opens a copy with it on any computer that has Python 3 and the `cryptography` package. A restore drill reads the newest copy back from each place and checks that it decrypts and that the database inside is whole.

**Alerts:** low disk space, failed or overdue backups, failed device tasks and silent home clients show in the portal, and receivers show hub-down and back notices. Set `AI_ALERT_WEBHOOK` to an HTTPS address to get them there too.

**Phone and chat notifications:** the **Alerts** page (Settings menu, Alerts) sends a notice to a phone or computer through its browser, or to a Discord or Slack webhook, when a handoff or quick task you sent is done or failed, an agent waits for your answer, a deploy fails, or a hub alert appears or clears. It's off until you turn it on, and messages carry only names and states, never prompts, replies, files or keys. The same page installs the portal as an app with its own icon; on an iPhone or iPad, alerts work only in the installed app (Share, then Add to Home Screen). Browsers allow these alerts only on `localhost` or HTTPS.

Each destination has an **Alerts** list of ready-made choices (Only what needs me, What needs me and problems, Everything, Security only) and optional **quiet hours** in its own clock, when alerts arrive without a sound or buzz; tapping an alert opens the Board, Approvals, the failed deploy's project or Status.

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

## Security

Please report a security problem privately, not in a public issue: on the repository's **Security** tab, choose **Report a vulnerability**. [`SECURITY.md`](SECURITY.md) says what to include and what happens next.

For a security review, start with [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept, the known gaps, and how to verify that a release image was signed by this repository's release workflow.

## License

AI Workspace Hub is free and open-source software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only). Anyone may use, change and share it. If you share a copy, or let people use a changed copy over a network, you must offer them its source code under the same license.

Companies that want to use the hub without those conditions, for example to keep their changes private or to build it into a product of their own, can buy a commercial license: email Erek Gilbertson at erekg13@gmail.com.

[`LICENSE`](LICENSE) has the exact terms and [`NOTICE.md`](NOTICE.md) a short summary. Third-party dependencies keep their own licenses.
