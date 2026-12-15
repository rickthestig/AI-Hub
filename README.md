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
- **Across computers:** each computer gets its own key from a short code you approve. Hand a project or a plain prompt to another computer, or let the hub pick one that has the agent and the usage for it.
- **Across people:** switch the hub to more than one person and add people with roles. Per-file versions, merged saves, locks and an agent scratchpad keep agents from overwriting each other's work.
- **Around the work:** an agent board, a two-way Git link, issue trackers, README refreshes with release notes on each version, a dependency tracker for each project, one ranked search across all of it, widgets (panels on your pages that you arrange, build yourself and show as charts), proposed changes (an agent proposes an edit and it lands only after someone says yes), a setup guide that walks you through the choices a new hub starts with, checks a saved revision must pass before a home computer deploys it, a clash screen where you settle the lines two agents changed at once, keys and passwords that stay on your own computers, projects kept in step with another hub, encryption for stored secrets and backups, and a new hub that can start from another hub's saved backup.

This repository is the hub's full source: Hub 1.111.0 and client aihub-1.55.0. The package built from it for other people to run has its own README (`release/template/README.md`).

<p align="center">
  <img src="docs/images/portal-projects.png" alt="The Projects page: saves today, computers online, what is waiting for you, the latest save, and Agents now listing Claude, Codex and OpenCode on five computers, two of them other people's, with the locks they hold" width="100%">
</p>

## Quick start

`python setup.py` asks how to run the hub, or pass the choice: `python setup.py host|local|domain` (`--dry-run` shows every command without running it; nothing starts without your yes).

1. `host`: on this computer only, no Docker (a Python program; [`deploy/host/README.md`](deploy/host/README.md)).
2. `local`: Docker, reachable only from this computer (builds the local package with `release/build_package.py`).
3. `domain`: Docker with its own HTTPS gateway and your domain ([`deploy/standalone/README.md`](deploy/standalone/README.md), `compose.standalone.yaml` with Caddy).

All three start with first-run setup: there is no default login. You create a passkey, or a password with an authenticator app, using a one-time setup code only someone on the machine can read.

Then connect a computer. Download `aihub.py` from the portal (**Connect devices, Add a computer**) and run:

```sh
python aihub.py setup --url https://your-hub/ai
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
| **Projects with history** | Files, prompts and continuation notes saved as revisions. Compare, restore (a whole revision or one file), prune, archive, download a revision as ZIP, and search everything at once: one ranked list of projects, files, notes, memories, skills and handoffs, with older revisions of files on request. Large files go up in resumable parts. Browse files as a list or in a file explorer, with Markdown shown properly. |
| **Work together** | Every version of every file with who saved it, saves on an older revision merged line by line, file, folder and section locks, and an agent scratchpad for intents, notes and questions. See [`docs/design-teamwork.md`](docs/design-teamwork.md). |
| **More than one person** | People as maintainers, members or viewers, project members, and keys that reach only their own projects. Each person (or the one-person hub's own account) sees their keys, computers and apps apart in **Settings, General, Your account**, and their look and views sync between devices. Single sign-on and SCIM: [`docs/team-sign-in.md`](docs/team-sign-in.md), [`docs/provisioning.md`](docs/provisioning.md). |
| **Computers and handoffs** | Device sign-in by code, handoffs of a project to another computer, quick tasks and scheduled routines, and switching to the next agent when one hits its usage limit (`client/modelswitch.py`). |
| **Skills and memories** | A shared, versioned skill store with purpose tags that computers follow by tag or name, and memories per project or hub-wide. `brief_me` gives an agent the state, memories, skills and locks in one call. See [`docs/design-skills-and-state.md`](docs/design-skills-and-state.md). |
| **Agent board** | A backlog where a leader you pick breaks a product into tasks for workers and a supervisor, with the tools its work uses kept per project (turn **Use tools** off and the work goes without them), folders outside a task's own allowed or declined one by one (the hub waits for your answer whichever agent does the work; only Claude Code with client aihub-1.38.0 gets the folder permissions, Codex and OpenCode keep each computer's own), finished work on its own Completed tab, repeating jobs in one group, and OpenCode work in Docker projects that merges into the project by itself once reviewed (deploying still asks), several tasks at once on one computer, tasks that touch the same files sent to one agent together as a task group, Pause and Resume for tasks waiting in To do, and a To do column that folds by item, reviews that read the code and check the UI, your skills for workers, and an internet allow list for Docker workers. See [`docs/agent-board.md`](docs/agent-board.md). |
| **Widgets** | Home (the portal's front page, with your work queue, decisions waiting for you and recent projects), Status and a person's own page start with a section of panels. **Customize** reorders them, makes them small or wide, takes built-in ones off (Right now's four tiles one by one) and builds your own from live data, links or a note, shown as a number, list, table or chart and narrowed to the rows where a column has a value, always showing only what the viewer may read. See [`docs/widgets.md`](docs/widgets.md). |
| **Plugins** | Add widgets, agents and repeating board jobs without changing the hub's code. Install a plugin from a file or a GitHub release, read everything it brings first, and turn it on by approving each permission it needs. Security admins can turn plugins off, and safe updates go in by themselves on a one-person hub. The Agent Kit is the first plugin and comes with the hub. See [`docs/plugins.md`](docs/plugins.md). |
| **Secrets on computers** | A project lists the names of the keys and passwords its runs need (such as `OPENAI_API_KEY`); each computer keeps the values in its own keychain (`aihub.py secrets`) and fills them in when it runs the work. The hub never holds a value, and what comes back has each one blanked out. See [`docs/secrets.md`](docs/secrets.md). |
| **Sharing with another hub** | Keep one project in step with a project on another AI Workspace Hub, both ways, linked with a share code shown once. Changes on different lines merge; the same lines changed on both sides pause the link until you keep one side. Each hub keeps its own rules, and private files never cross. See [`docs/peer-hubs.md`](docs/peer-hubs.md). |
| **Encryption** | **Settings, Security, Encryption**: the portal's authenticator-app secret, the push sender key and the hub's copy of the recovery key are encrypted under a data key that your written-down recovery key also opens, so a replaced web token never locks you out. Backups and deploy backups are encrypted with the recovery key once encryption is on, the recovery key is recorded as written down and backup encryption is on. Keys sent over plain HTTP bring a warning, and the hub can optionally turn them away; HSTS and syslog over TLS are opt-in. On by default for new hubs. See [`docs/encryption.md`](docs/encryption.md). |
| **Proposed changes** | An agent proposes edits instead of saving them (`propose_change`), and nothing in the project changes until someone approves. A project can require this of chosen keys, computers, agents, people or groups. Proposals show in Approvals with the diff, and a yes lands them as a new revision. See [`docs/proposed-changes.md`](docs/proposed-changes.md). |
| **Setup guide** | A new hub offers a step-by-step guide to the choices it starts with: who uses it, name, sign-in, what new keys and apps may do, the board, updates, backups and alerts, Git link defaults, the Agent Kit and keeping your own copy on GitHub. A team hub adds people, admins and review. Open it from Settings, General; a hub already in use is never pushed into it. See [`docs/setup-guide.md`](docs/setup-guide.md). |
| **Checks before going live** | Each project can require checks to pass before a home computer deploys a saved revision: files that must or must not be there, size limits, text that must or must not appear, files that parse, no keys or passwords, no known security issues in dependencies, or a command such as the tests that a computer you pick runs (`aihub.py checks`). A failed check holds the deploy and alerts you once; a yes in Approvals sends it anyway. Off until you add a check. See [`docs/live-checks.md`](docs/live-checks.md). |
| **Clash screen** | When two agents change the same lines, the refused save is kept instead of lost. Open it on the clash screen, see the project's version beside the incoming one, and keep one side, both or your own text, or drop it. Clashes also show in Approvals, and an approved proposed change that no longer fits becomes a clash. Kept for 14 days by default. See [`docs/clashes.md`](docs/clashes.md). |
| **Dependency tracker** | Each project's packages and versions, checked against the public registries and the OSV database for newer versions and known security issues, after a save or on a schedule. See [`docs/dependencies.md`](docs/dependencies.md). |
| **Git link** | A project linked both ways to a GitHub or GitLab branch: saves become commits, commits come back, pull requests for chosen keys, checks on a branch first and SSH-signed commits. See [`docs/git-link.md`](docs/git-link.md). |
| **README refresh and release notes** | When a version rises, an agent brings the README up to date, writes the version's commit message and its release notes, and the push to Git waits for it. See [`docs/readme-refresh.md`](docs/readme-refresh.md). |
| **Issue trackers** | Work started from a Jira or Linear issue, with the result posted back. See [`docs/trackers.md`](docs/trackers.md). |
| **Webhooks and chat** | Signed event webhooks, and approvals, quick tasks and a daily digest from Slack or Teams. See [`docs/chat-and-webhooks.md`](docs/chat-and-webhooks.md). |
| **Admin API and metrics** | Scoped admin API keys for scripts and a metrics endpoint for Prometheus or OpenTelemetry. See [`docs/admin-api.md`](docs/admin-api.md). |
| **Storage and standby** | SQLite by default, PostgreSQL when you set `AI_DB_URL`, and a standby hub that takes over by itself. See [`docs/postgres-and-standby.md`](docs/postgres-and-standby.md). |
| **Operations** | Checked backups that carry a label of what they hold and get a full restore test every week (encrypted once encryption is on, the recovery key is recorded and backup encryption is on), encrypted off-disk copies that one of your computers can fetch and keep by itself (`aihub.py backups auto`; see [`docs/full-backups.md`](docs/full-backups.md)), alerts in the portal, on your phone (ready-made choices, quiet hours, a tap opens the right page), in the desktop app for Windows, macOS and Linux ([`docs/desktop-apps.md`](docs/desktop-apps.md)) or in chat, an audit trail, approvals, client updates from the portal, deploy status for home computers, and server updates that roll themselves back ([`UPDATING.md`](UPDATING.md)). |

Security review starts at [`docs/security-overview.md`](docs/security-overview.md): what the hub stores, how each secret is kept and the known gaps.

## The portal

<p align="center">
  <img src="docs/images/portal-animations.webp" alt="A tour of the Animated look: the Projects page rising in, the sidebar marker sliding to Connect devices, a computer approved with a burst, Jump to opening a project, the tab underline sliding across Files and History, and a checkpoint saved with a burst" width="100%">
</p>

The **Animated** look (the default) moves cards, tabs and the sidebar marker, and marks an approved computer, a saved checkpoint or a sent handoff with a short burst; the **Motion** switch or your system's reduced-motion setting stops it, and the **Classic** look at `/classic` loads none of it. **Colours** offers dozens of colour themes and textures, dark, light or automatic.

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

`test_hub.py` is the entry point; the cases live in `hub_tests/` by area. `AIHUB_SKIP_LAYOUT=1` skips the browser layout check (`portal_tests/layout_check.py`), and `AIHUB_TEST_POSTGRES` also runs the suite on PostgreSQL. Keep `hubstore/__init__.py`, `hubweb/__init__.py` and `hub_tests/__init__.py` free of imports: test discovery imports packages before `test_hub.py` points `AI_DATA` at a temporary folder. Client tests: `python3 -m unittest client/test_modelswitch.py`.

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

Plugins add widgets, agents and repeating board jobs without changing the hub's code. Find them in **Settings, Plugins**: install one from a `plugin.json`, a ZIP or a GitHub repository's latest release, and **Check** it first to read its agents' and jobs' whole text and the permissions it needs. It installs off. **Turn on** asks you to approve each permission, and it works only with all of them. Its widgets join the widget section, its agents send work to the board, and its jobs run at most once an hour in the projects you pick, skipping a run while the last is still open. Security admins may turn plugins off, and one switch turns every plugin off. Updates come from GitHub releases: on a one-person hub, one that needs nothing new goes in by itself, and anything new waits for you. Your settings and people's layouts are kept. The Agent Kit is now a plugin that comes with the hub: after `python3 aihub.py update` to aihub-1.40.0, a computer gets the kit files from the hub release, checked against their hashes. A hub or computer that already used a kit project keeps it. Plugins from others can't put files on computers or show HTML. A sample is in `docs/plugin-example/plugin.json`. Not tried yet on a real hub. See [`docs/plugins.md`](docs/plugins.md).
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
- **A save is refused:** a conflict or someone else's lock. Pull the newer work (`aihub.py sync` merges what doesn't overlap), or save with `merge=true`; the answer lists each conflicting file.
- **Updates:** `python aihub.py update` updates a client and keeps your own changes; the server follows [`UPDATING.md`](UPDATING.md) and rolls back by itself if the new version doesn't start healthy.
- **Security problems:** report them privately as [`SECURITY.md`](SECURITY.md) describes, never in a public issue.
- **More help:** the **Status** page shows what needs attention (backups, disk, computers, client versions, agent limits), and the docs listed under [What it does](#what-it-does) cover each area in depth.

## License

AI Workspace Hub is free and open-source software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only), with a paid commercial license for companies that don't want its conditions. [`NOTICE.md`](NOTICE.md) has a short summary and the contact for a commercial license.
