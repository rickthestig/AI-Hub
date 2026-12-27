# Plugins

Hub 1.100.0. A plugin adds widgets, agents, repeating board jobs and, since hub 1.310.0, screens of its own to a hub without changing the hub's own code. Owners install,
turn on, set up and update plugins in **Settings, Plugins**. The code is `hubstore/plugins.py` and the page is `static/js/plugins.js`.
To write one, start with [plugin-api.md](plugin-api.md); what protects the hub is in [plugin-threat-model.md](plugin-threat-model.md).
A sample plugin is in [`docs/plugin-example/plugin.json`](plugin-example/plugin.json). Since hub 1.113.0 a plugin may also collect
data about what happens on the hub (see [Data collectors](#data-collectors)); the sample is
[`docs/plugin-example/collector`](plugin-example/collector/).

## What a plugin may bring

| Part | What it does | Permission an owner approves |
| --- | --- | --- |
| **Widgets** | Panels for Projects, Status and people's own pages: live data from a read the hub already offers, links or a note. They use the widget builder's format (see [`widgets.md`](widgets.md)). A data widget reads with the viewer's own rights, so it never shows anyone more than they could already see. | `widgets` |
| **Agents** | Named agent profiles: instructions an owner can send board work with. The instructions go first in the item's detail; the board's leader and workers do the work as usual. | `agents` |
| **Board jobs** | Repeating work for the board: a title, a detail, a schedule (at most once an hour), a size, and whether it runs in each project an owner picks or in no project. A run is skipped while the last one is still open. | `board` |
| **Files for computers** | Only plugins that come with the hub may do this. The Agent Kit is the first one. | `computers` |
| **Data it collects** (1.113.0) | Read-only access to what happens on the hub: agents working, board tasks at each stage, agent and reviewer answers, what needs you, hand-offs. Each is its own permission. See [Data collectors](#data-collectors). | `read_agents`, `read_board`, `read_responses`, `read_needs_you`, `read_handoffs` |
| **Screens** (1.310.0) | Pages of its own, on a project's page or for the whole hub. Their code runs in the browser of whoever opens one, in a locked frame. Each thing they may do is its own permission. See [Plugins with screens](#plugins-with-screens). | `screens`, `files_read[…]`, `files_write[…]`, `data`, `agent_data`, `ask_board`, `previews`, `site[…]`, `parts[…]` |

A plugin never runs code on the hub. Plugins that someone uploads or installs from GitHub can't put files on computers. Their widgets can
only be the widget builder's kinds, with no HTML or scripts. Only screens bring code, and that runs in the browser, locked away from the hub.

## plugin.json

```json
{
  "format": 1,
  "id": "release-helper",
  "name": "Release helper",
  "version": "1.0.0",
  "description": "What it does, in a sentence.",
  "author": "Who made it",
  "homepage": "https://example.com/release-helper",
  "hub": ">=1.100.0",
  "source": {"github": "owner/repository"},
  "widgets": [{"key": "release-links", "spec": {"kind": "links", "title": "Release links", "links": [{"label": "Semantic Versioning", "url": "https://semver.org/"}]}}],
  "agents": [{"key": "notes-writer", "name": "Release notes writer", "description": "One line.", "instructions": "What it should do and how."}],
  "jobs": [{"key": "weekly-check", "title": "Weekly release check", "detail": "What each run does.", "schedule": "mon 09:00",
            "kind": "task", "size": "small", "agent": "notes-writer", "project": "each", "use_tools": true}]
}
```

- `id`: 2 to 32 lowercase letters, digits and dashes. Keys of widgets, agents and jobs are up to 24 of the same.
- `version`: `major.minor.patch`. `hub`: the oldest hub version it works with (`>=1.100.0`).
- `source.github`: where updates come from. A plugin installed from GitHub gets it by itself.
- Jobs: `schedule` takes the routines' forms (`daily 02:00`, `mon 09:00`, `every 6h`; empty means by hand only). `kind` is `item` (the
  leader breaks it into tasks) or `task`. `project` is `each` (in each project an owner picks) or `none`. `agent` names one of the
  plugin's agents, whose instructions go first.
- Up to 10 widgets, 10 agents and 10 jobs. A manifest is at most 256 KiB, and a ZIP at most 8 MiB.
- `app`: screens of its own. Every setting is in [plugin-api.md](plugin-api.md).

## Installing

In **Settings, Plugins, Add a plugin**, pick a `plugin.json`, a ZIP that holds one (at its root or in one folder), or name a GitHub
repository. From GitHub the hub reads the latest release and takes its `plugin.zip`, `<id>.zip`, `<id>-plugin.zip` or `plugin.json`
asset, and it fetches from GitHub's own hosts only.

**Check** shows everything first: each agent's and job's whole text, the widgets and the permissions it needs. **Install** keeps it off.
**Turn on** asks you to tick each permission it needs; it works only with all of them. **Turn off** stops it and keeps its settings.
Board tasks it already added stay on the board. **Remove** takes its widgets off every layout (plugins that come with the hub are
turned off instead).

**Settings** on a plugin's row:
- the projects its jobs run in (none at first, so a new job runs nowhere until you pick);
- each job's schedule, or Off, and the time zone its times follow;
- on a hub for more than one person, who may place its widgets: everyone, or the groups you pick (owners always may);
- for a plugin that puts files on computers, which computers get them and, for the Agent Kit, where they come from.

**Use** sends one run of a job now, or sends work to the board as one of its agents.

## Plugins with screens

Hub 1.310.0. A plugin can bring pages of its own, such as a library for the papers of a project. The [Research library](research-library.md) comes with the hub and is off until you turn it on.

**What a screen can and cannot do.** Its code runs in the browser of whoever opens it, in a locked frame. It cannot use their sign-in, see other pages of the hub or reach the internet. It can ask the hub for things, and the hub looks at
every request: is it approved, is the project picked, and may this person do that by hand. So a plugin never does more than the person in front of it could.

**Installing.** Pick the ZIP or name the GitHub repository, then press **Check** and read what it says: the screens, which project files it reads and saves, what it keeps, whether it prepares work for agents, and which sites it talks to.
Ask yourself whether each of them fits what the plugin is for. **Install** keeps it off.

**Turning on.** Tick each permission. In the same step you choose:
- **Where its screens work**: every project, now and later, or the ones you pick.
- **Who may open them**, on a hub for more than one person: everyone, or some groups. They see it only in projects they are a member of. Owners always may.
- **Sites it may talk to.** While a site is ticked, the screen can send there what it can read here. A site the plugin cannot do without is one of its permissions. The others are off until you tick them.

**Files of others.** Some plugins need a large library somebody else wrote. After you turn such a plugin on, the hub downloads it from registry.npmjs.org or GitHub and keeps it only when it is exactly the file the plugin names. For a hub
without internet, **Settings** on the plugin's row has **Add the file by hand**. Until every file is there, the screens say that they wait.

**Where you find them.** A project's page has a tab for each screen that works there, or one tab **Plugins** when there are more than two. Screens for the whole hub open from the plugin's row. Jump to finds both. Some plugins add a button above the
preview of a file they can open. People of a team hub find their screens on their own page.

**Work for agents.** When a plugin asks for it, the hub shows you the whole request. Read it as you would read your own. Nothing goes out before you press **Send**.

**Room.** A plugin may keep up to 50 MB in each project. **Settings** shows how much it uses in all and lets you set 1 to 500 MB.

**Updates.** A version whose files changed always waits for your yes, on every hub, and new permissions are ticked one by one. The version in use goes on until then. **Update from a file** takes a newer ZIP by hand.

**Turning off** closes open screens at once and keeps the settings and what the plugin kept.

**Removing deletes what it kept**, in every project. Press **Download what it kept** in its Settings first if you may need it. Files it saved in projects stay, and so do board tasks. When a project is deleted, what plugins kept in it goes with it; a legal hold keeps a copy.

**If something looks wrong**, turn the plugin off. Owners and security admins can also turn every plugin off at once. The audit trail names the plugin and the call for each change a screen made.

## Hub-wide switches

**Plugins on this hub** has the switches for the whole hub:
- **Plugins work on this hub**: off stops every plugin at once.
- **Installing from a file** and **from GitHub**: each can be turned off.
- **Updates**: Safe, or Ask. Safe means a newer version that needs no new permission and changes no agent or job text, no link and no
  note goes in by itself. A version of a plugin with screens whose files changed never does. Ask means you put each update in. A hub for more than one person always asks.
- **How often GitHub is checked**: every 24 hours at first, and 0 means never.

## Who does what

| | Owners | Security admins | Auditors | People admins and members |
| --- | --- | --- | --- | --- |
| See Settings, Plugins | yes | yes | yes | no |
| Install, turn on, set up, update, remove | yes | no | no | no |
| Turn a plugin off, or every plugin | yes | yes | no | no |
| Make a data collector's read key, preview its data | yes | no | no | no |
| Remove a data collector's read key | yes | yes | no | no |

Every change goes to the plugin's own log on its row and to the audit trail.

## Updates and your changes

An update replaces the plugin's manifest and the files of its screens. Your settings, the projects you picked and the layouts people made stay as they were. A
widget the new version no longer has leaves the layouts. An update that needs a new permission waits on its row until you approve it.
Plugins that come with the hub update with the hub. Any new permission they need waits for your OK the same way.

## The Agent Kit

The Agent Kit (the rules, workflow skill and memories that coding agents get from `aihub.py update`) is the first plugin that comes with
the hub. Its files are in `builtin/agent-kit`, and its manifest is `builtin/plugins/agent-kit/plugin.json`.

- A new hub has it on. Computers with client aihub-1.40.0 or newer get its files from the hub, check each one against its SHA-256, keep
  them in `plugins/agent-kit` beside the client's config and run its `install_kit.py`. An unchanged kit is left alone.
- A hub that already used a protected project named "AI Hub Agent Kit" keeps using it. The plugin points at that project, so computers
  pull it as before.
- A computer that already uses its own kit project (pinned in `agent.json`, given with `update --kit-project`, or enrolled in a kit
  folder) keeps it.
- In the plugin's Settings, owners pick which computers get it, or point it at another project. Turning it off makes
  `aihub.py update` skip the kit with the reason.
- Older clients and older hubs work as before.

It became a plugin and not part of the code so that the files come with the hub release, unchanged and hash-checked. Nobody can replace
it with a look-alike project, and owners still control it the way they control any plugin.

## Data collectors

Hub 1.113.0. A data collector is a plugin that reads what happens on the hub, so that something outside the hub can keep it, report on it or
show it. The code is `hubstore/plugin_data.py` (what it reads) and `hubweb/plugin_data_web.py` (the address it reads from).

It asks in its `plugin.json`:

```json
"collect": {
  "reads": ["agents", "board", "responses", "needs_you", "handoffs"],
  "why": "What it does with them, in a sentence or two. Owners read this before they approve."
}
```

| `reads` | What it gets | Permission |
| --- | --- | --- |
| `agents` | Every agent that reports to the hub: its name, the computer, the project, its state (working, asking or stopped), what it says it is doing, when it last reported, and on a hub for more than one person whose it is. Never the folder on the computer or the key it uses. | `read_agents` |
| `board` | Board items and tasks: title, status (to do, underway, review, needs you, done, cancelled), stage, size, the item a task belongs to, which agent works on it and which reviews it, and when it was made, changed and finished. | `read_board` |
| `responses` | What agents answered on board tasks (result), what reviewers said (review) and what a reviewer asked to fix, plus what each agent reported when it finished its last work. Each is cut to 4,000 characters with secrets removed. | `read_responses` |
| `needs_you` | What waits on people: board tasks in Needs you with the reason, agents asking a question, and approvals waiting (deploys, removals and the rest of the Approvals inbox), with who asked. | `read_needs_you` |
| `handoffs` | Hand-offs between computers (project hand-offs) and quick tasks sent to agents: from whom, to whom, the agent, the state, the first 500 characters of the note or prompt, and, when it may also read `responses`, the reply. | `read_handoffs` |

No plugin code runs on the hub for this either. The plugin reads through a **read key**:

1. Install the plugin and **Turn on**, ticking each `read_…` permission. Its row shows what it reads and why.
2. In its **Settings**, pick **Projects it reads**: some projects, or **Every project**, which also covers projects made later and what
   belongs to no project (agents and quick tasks with no project). With none picked it reads nothing that belongs to a project.
3. **Preview data** shows what it would read now, before or after you approve.
4. **Make a read key**. The key (`apd_…`) is shown once; the hub keeps only its SHA-256. Give it to the program that collects the data,
   which is the plugin author's program or your own.

That program reads with:

```
GET https://<your hub>/remote/plugin-data?kinds=agents,board&since=<now from the last answer>&limit=100
Authorization: Bearer apd_...
```

- `kinds`: some of the kinds above. Leave it out for everything the plugin may read. A kind that wasn't approved is refused (403).
- `since`: the `now` of the last answer. `board`, `responses` and `handoffs` then hold only what changed after it. `agents` and `needs_you`
  are always the whole current list.
- `limit`: rows per list, 1 to 500, 100 by default.
- The answer is JSON: `plugin`, `now`, `since`, `kinds`, `projects`, and one entry per kind. `note` says when no project is picked yet.
- 401: not a read key on this hub (made up, replaced or removed). 403: plugins are off on the hub, the plugin is off, or a kind isn't
  approved; `error` says which. 400: a bad argument.

The key only reads. It doesn't open the portal, the MCP tools, files, settings or anything else, and the portal's own token, a person's
session and a computer's key don't open this address. `/remote/plugin-data` is the path computers already use, so the proxies the hub
ships need no change; a hub with no proxy in front answers at the same path (and at `/api/plugin-data`).

**Turn off** stops the key at once, and **Turn on** brings it back. **New read key** replaces it (the old one stops working). **Remove key**
ends it; owners and security admins may remove a key. **Remove** on the plugin ends its key too. The row shows when the key was made, when
it last read and how many times. Making and removing a key go in the plugin's log and the audit trail; reads are counted, not logged one by
one. Making a key asks for a fresh sign-in, like other keys.

An update that reads more, or says something new in `why`, is never put in by itself: it waits for your OK.

The sample, [`docs/plugin-example/collector`](plugin-example/collector/), is a `plugin.json` that asks for every kind and `collect.py`,
which reads with the key every minute and appends what it reads to JSON Lines files (`agents.jsonl`, `board.jsonl`, `responses.jsonl`,
`needs_you.jsonl`, `handoffs.jsonl`) in a folder, keeping its place in `state.json`. It needs only Python 3:

```
AIHUB_URL=https://your-hub.example.com/ai AIHUB_PLUGIN_KEY=apd_... python3 collect.py --out activity --every 60
```

## Sharing plugins between hubs

Hub 1.138.0 adds a marketplace, off by default: a hub publishes skills and plugins it picks, and other hubs browse, read, install and
update them, with signatures and reviews. A plugin from another hub's marketplace is installed off, like an uploaded one. See
[marketplace.md](marketplace.md).

## When a screen does not start

Hub 1.336.1 says so in place of the screen, with **Try again** and the reason it found:

- **Its scripts were changed on the way.** Cloudflare's Rocket Loader does this. The hub asks it to leave these pages alone. If the message still comes, turn Rocket Loader off for the hub's address (a Configuration Rule can do it for that address alone).
- **Its page came with more or other rules.** The web server in front adds a `Content-Security-Policy` of its own. Leave it off for `/oauth/plugin/` under the hub's address. The files in `deploy/` do.
- **Another answer came back.** Something in front holds the address back, such as a login page or a check for robots. Let `/oauth/plugin/` pass as it is: its addresses are secret, end after a day or two and open no data.
- **Its code did not run.** Look for a content blocker, or try another browser.

## Not done yet

- HTML or script widgets in a sandbox. Screens can do this since 1.310.0; widgets cannot.
- Plugins with screens in the marketplace between hubs.
- Plugins from others that put files on computers.
- A waiting update shown in Approvals.
- A plugin's agents offered in the board's Add box and over MCP. For now they're used from the plugin's row.
- Data collectors that get changes pushed to them (through webhooks) instead of reading. For now they read every so often.
- A per-person read key on a hub for more than one person. For now only owners make keys, and a key reads the picked projects for everyone.
