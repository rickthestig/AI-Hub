<p align="center">
  <img src="docs/images/hero.svg" alt="AI Workspace Hub: one place for your AI agents' projects, skills and memories, shared between your computers" width="100%">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#connect-a-computer">Connect a computer</a> ·
  <a href="#hand-work-to-another-computer">Handoffs</a> ·
  <a href="#quick-tasks-and-routines">Quick tasks</a> ·
  <a href="#the-portal">The portal</a> ·
  <a href="#updates-and-backups">Updates and backups</a> ·
  <a href="#troubleshooting">Troubleshooting</a>
</p>

**AI Workspace Hub** is a self-hosted workspace for Codex, Claude Code and OpenCode. Agents on any of your computers save their project files to it, pick work up where another agent left off, and share skills and memories. You run it on your own machine in Docker, and you watch and manage it from a browser portal.

This release holds the Hub 1.28.0 server, the browser portal, the Python clients (aihub-1.18.2), the MCP tools and the Docker setup.

## How it fits together

<p align="center">
  <img src="docs/images/architecture.svg" alt="Your computers connect through the gateway to the hub app, which keeps its data in SQLite with checked backups. Your browser and OAuth apps use the same gateway; alerts can go to a webhook." width="100%">
</p>

Each computer runs a small Python client (`aihub.py`) with its own key, bound to that computer. The hub is a read-only container behind an nginx gateway on port 8080. It keeps everything in one SQLite database and takes checked backups of it. Agents reach the hub's tools over MCP, and apps that sign in with OAuth become ordinary keys you can restrict or revoke.

## What it does

| | |
|---|---|
| **Projects with history** | Save files, prompts and continuation notes as revisions. Compare and restore revisions, search context, archive projects, and prune old checkpoints. |
| **Shared skills** | Browse and publish versioned skills, upload files or paste a SKILL.md, and import public GitHub or GitLab repositories. Read imported instructions and scripts before running them. Computers and apps follow skills by tag or name, pinned to a version if you like, and receive new versions as they're published. |
| **Memories** | Durable facts for one project or for all of them. Agents search them at the start of a task. |
| **Handoffs** | Send a project to another computer or a particular client. The sender sees whether it was shown, declined, opened or failed, with launch details or the error. |
| **Quick tasks and routines** | Send a prompt to another computer or app and get its reply back, no project needed. Save prompts you send often, run them on a schedule, or send one to "auto" and let the hub pick a computer that has the agent and the usage for it. |
| **Project state** | Each project keeps a short state page, a history archive and notes from agents that the hub merges in. `brief_me` hands an agent the state, the matching memories and the skills that may fit, in one call. |
| **Computers and clients** | Every client on one machine is listed under that computer, with the agents found there. New computers sign in with a short code you approve. |
| **Access controls** | Protect a project so only granted keys can change it, or limit a key to the projects you grant. Access settings choose what new keys and apps start with, whether saves deploy at once or wait for your approval, and who may send work to each computer. |
| **Operations** | Checked database backups and encrypted off-disk copies, alerts in the portal and on your phone, client updates from the portal, deploy status for home computers, and a guided server update that rolls itself back if it fails. |

Fresh installs include two built-in projects with readable source checkpoints: **AI Workspace Hub** (`builtin-ai-workspace-hub`) and the **AI Hub Agent Kit** (`builtin-ai-hub-agent-kit`), which holds standing rules, agent skills, memory templates and an installer. Restarts and upgrades keep your edits to them, and a built-in project you delete stays deleted.

## Quick start

Install Docker with Docker Compose v2 (`docker compose version`). On Windows or macOS, start Docker Desktop. The server doesn't need Python or Node on the host.

Open a terminal in this folder:

```sh
docker compose up -d --build --wait
docker compose run --rm init python deploy/init.py --show-login
```

Open **http://localhost:8080/ai/**, enter the setup code the second command printed, and create your sign-in: a passkey, or a password with an authenticator app. There is no default login. The setup code stops working once your sign-in exists.

You can also run `sh start.sh` on Linux or macOS, or `powershell -ExecutionPolicy Bypass -File .\start.ps1` on Windows.

<details>
<summary>Ports, your own hostname, and what stays on this machine</summary>

<br>

- The first build downloads dependencies. The setup code and the server's internal key are made locally and kept in Docker named volumes, apart from the application data.
- The gateway listens on loopback only. This package doesn't connect to anyone else's installation.
- **Port 8080 taken?** Copy `.env.example` to `.env` and change both `AI_HUB_PORT` and the port in `AI_HUB_ORIGIN`. The built-in Hub project carries the same template as `env.example`, which you can also copy to `.env`.
- **LAN or internet access:** put your own HTTPS reverse proxy in front, set `AI_HUB_ORIGIN=https://your-hostname`, and recreate the stack. Keep the container port on loopback when the proxy runs on this computer. TLS setup isn't included. Other computers must use that HTTPS hostname, because their `localhost` is themselves.

</details>

## Connect a computer

<p align="center">
  <img src="docs/images/device-signin.svg" alt="On the new computer, aihub.py setup shows a code. You enter it in the portal, check the computer and approve it. The computer receives its own key." width="100%">
</p>

Get the client onto the new computer: press **Download aihub.py** under **Connect devices, Add a computer**, or copy `client/aihub.py`, `client/modelswitch.py` and the `client/aihubclient/` folder from this repository. Keep them in a tools folder outside any project you sync; a lone `aihub.py` fetches the rest from the hub after setup. They need Python 3.11 or newer and no extra packages. Then run:

```sh
python aihub.py setup --url https://your-hub/ai
```

It prints a short code and the computer's name. In the portal, open **Connect devices**, enter the code under **Add a computer**, check that the portal shows the computer in front of you, and approve it. The computer receives its own key, already bound to it, and enrolls itself. A code lasts 10 minutes and works once. Never approve a code someone sent you.

<p align="center">
  <img src="docs/images/portal-approve.png" alt="The Add a computer card after a code is checked: the waiting computer's name, system and client version, a key name, permissions, and Approve this computer" width="440">
</p>

<details>
<summary>Other ways to connect, and what to do next</summary>

<br>

- **Device bundle:** in **Connect devices**, create a device client and download its bundle, then follow [`client/SETUP.md`](client/SETUP.md) on that computer. Keep the bundle and its key outside projects you sync. `setup --paste` types a key from the portal instead.
- **Several agents on one computer:** every client set up there is listed under that one computer. `python aihub.py enroll --agent codex` (or `claude`, `opencode`) says which agent a key serves, and `python aihub.py computers` lists computers and their clients.
- **MCP:** the endpoint is `http://localhost:8080/ai/mcp`. The client can install its stdio bridge into supported coding apps. Agents can save part of a file with `patch_files` (and large files in pieces with `upload_part`), check whether a save went live on a home computer with `deploy_status` and `deploy_log`, and get a project's context in one call with `brief_me`.
- **Agent Kit:** pull `builtin-ai-hub-agent-kit` from your hub and read its installer before you run it. [`client/SETUP.md`](client/SETUP.md) covers installing it and keeping your local changes.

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
- **Merging:** `python aihub.py sync` merges newer hub work with your local edits when they don't overlap, and a conflicting push can merge on its own. `--no-merge` refuses instead. Overlapping, binary and deletion conflicts stop for you to resolve before any file changes.
- **Unattended runs:** `python aihub.py headless on` lets the receiver run the current project without prompts, and the sender sees running, done or failed. It lets the agent edit files, so check the CLI command on that computer first. `off` turns it off.
- **Overflow:** `modelswitch.py overflow --to COMPUTER` hands work off when every local fallback agent runs out of usage. The receiving computer picks its own models with `modelswitch.py handoff-model`. Nothing in this package turns overflow or unattended runs on for you.

</details>

## Quick tasks and routines

A quick task is just a prompt: no project, skill or memory needed. Send one from **Connect devices, Tasks** to a computer, one client or a connected app, and its reply comes back to you. Send it to **auto** and the hub picks a computer whose client is online, has the agent you asked for, still has usage left and isn't busy. The **Task inbox** there sets the tags, priorities and rules for that choice, and lists the tasks that wait or run so you can assign, reroute or withdraw one.

**Routines** keep the prompts you send often. With no schedule, a routine is a saved prompt you send with **Send now**. With a schedule, the hub sends it for you: `every 30m` or `every 6h` (15 minutes to 7 days), or a time of day such as `daily 02:00`, `weekdays 07:30` or `mon,wed,fri 18:00` in your time zone.

## The portal

<p align="center">
  <img src="docs/images/portal-themes.webp" alt="The Projects page shown in six colour themes, three dark and three light" width="100%">
</p>

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/portal-project.png" alt="A project's Overview tab: the resume prompt for the next agent and the form to save a checkpoint"><br><sub><b>A project:</b> the prompt the next agent resumes from, and a checkpoint form. Orchid Twilight.</sub></td>
    <td width="50%" valign="top"><img src="docs/images/portal-skills.png" alt="The Skills page: the newest skills as cards, family chips for frontend, docker and python, and the skill library"><br><sub><b>Skills:</b> the newest skills, and the library with family chips. Lagoon Morning.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-computers.png" alt="Connect devices: four computers with their clients, agents and versions, and a chart of when each saved or handed off work"><br><sub><b>Connect devices:</b> each computer's clients and agents, and when each one saved or handed off work. Star River.</sub></td>
    <td valign="top"><img src="docs/images/portal-status.png" alt="The Status page in a light theme: version, uptime, storage, backups, checks and saves per day"><br><sub><b>Status:</b> version, storage, backups and checks at a glance. Peach Sunrise, light.</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/portal-jump-to.png" alt="The Jump to palette listing matching projects and skills"><br><sub><b>Jump to:</b> Ctrl K or ⌘K finds any page, project, skill or action.</sub></td>
    <td valign="top"><img src="docs/images/portal-colours.png" alt="The Colours picker with Default and nine named themes"><br><sub><b>Colours:</b> Default and nine themes, each in dark and light.</sub></td>
  </tr>
</table>

<sub>The screenshots show sample data.</sub>

The portal opens at **http://localhost:8080/ai/**. Some things worth knowing:

- **Jump to:** press Ctrl K (⌘K on a Mac) to reach any page, project, skill or common action.
- **Projects:** sort by last updated, name or most saves, and pin projects to the top. Alt+Left and Alt+Right move a pinned card. "Right now" shows today's saves, which computers are online and what is waiting for you.
- **Inside a project:** a size map of the files, change bars when you compare revisions, and a preview of what pruning would keep.
- **Skills and memories:** skill families appear as chips, and memories show whether they are hub-wide or per project.
- **Connect devices:** tabs for Computers, Add a computer, Apps and Tasks, activity per computer, and how many clients have an update waiting under **Update all computers**.
- **Settings:** the **Settings** menu at the bottom of the sidebar opens **All settings**: General (the hub's name and sidebar links, theme and colours), Security (sign-in, access settings and the portal audit log) and Projects (defaults for every project's state page). Each project also has a **Settings** tab for its access, limits, deploys and state page, and to archive or delete it.
- **Sign-in and passkeys:** add a passkey, or change your password and authenticator, on a page of its own linked from the Settings menu.
- **Your hub's name:** give the hub its own name and sidebar links. The name shows in the browser tab, beside the hub's tab icon, in the sidebar and on the sign-in pages.
- **Status:** checks for backups, disk, computers, client versions, device tasks, handoffs and agent limits, plus a storage chart.
- **Looks and colours:** switch between the Animated and Classic looks (Classic is also at `/classic`), pick one of nine colour themes with **Colours**, and use the Motion switch or your system's reduced-motion setting to stop the movement.

## Updates and backups

**Server:** run `python update.py check`, then `python update.py apply` (host Python 3.8 or newer). It checks the download, snapshots the files, image and data volumes, and rolls back by itself if the new version doesn't start healthy. `python update.py rollback` returns to the version before the last update. See [`UPDATING.md`](UPDATING.md).

To upgrade by hand instead, back up the data and secrets volumes, then rebuild with `docker compose up -d --build --wait`. Your built-in project revisions are kept.

**Clients:** `python aihub.py update --check` compares a client with the hub's version, and `python aihub.py update` installs the new client files after hash and syntax checks, keeping the old ones as `.bak`. Keys and settings stay. On Linux, `client/aihub-update.sh` does the same. Set `"auto_update": true` in a receiving client's `agent.json` and a running Linux receiver updates and restarts itself; Windows receivers still need a manual update. Client updates come from this server's own client source, so protect the Hub project when you turn on access restrictions. They never upgrade the server.

**Backups:** the server backs up its SQLite database every 24 hours, keeps seven copies under `/data/backups`, and checks each copy's integrity and contents. **Status** shows the latest one and has **Back up now**. `AI_BACKUP_HOURS=0` turns the schedule off and `AI_BACKUP_KEEP` sets how many copies to keep. These copies share the database's disk, so turn on off-disk copies too.

**Off-disk copies:** off until you turn them on under **Status, Off-disk copies**. Pick up to four places: a folder on a second disk mounted into the container (`AI_BACKUP_COPY_DIRS`), an S3-compatible bucket (AWS S3, Cloudflare R2, Backblaze B2, Wasabi or MinIO), or one of your computers, which fetches each copy with `python aihub.py backups pull --dest FOLDER` (`--keep N` sets how many it keeps). Every copy is encrypted with AES-256-GCM. Keep the recovery key the portal shows you somewhere safe: `python deploy/restore_backup.py COPY.aihb` opens a copy with it on any computer that has Python 3 and the `cryptography` package. A restore drill reads the newest copy back from each place and checks that it decrypts and that the database inside is whole.

**Alerts:** low disk space, failed or overdue backups, failed device tasks and silent home clients show in the portal, and receivers show hub-down and back notices. Set `AI_ALERT_WEBHOOK` to an HTTPS address to get them there too.

**Phone and chat notifications:** the **Alerts** page (Settings menu, Alerts) sends a notice to a phone or computer through its browser, or to a Discord or Slack webhook, when a handoff or quick task you sent is done or failed, an agent waits for your answer, a deploy fails, or a hub alert appears or clears. It's off until you turn it on, and messages carry only names and states, never prompts, replies, files or keys. The same page installs the portal as an app with its own icon; on an iPhone or iPad, alerts work only in the installed app (Share, then Add to Home Screen). Browsers allow these alerts only on `localhost` or HTTPS.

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
- **Not included:** a Git server and quota enforcement. Text that doesn't overlap merges; other conflicts need manual edits.
- **Desktop behaviour** needs checking on each receiving computer.

## What's new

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

## License

No open-source license is granted yet; see [`NOTICE.md`](NOTICE.md). Third-party dependencies keep their own licenses.
