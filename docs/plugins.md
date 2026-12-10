# Plugins

Hub 1.100.0. A plugin adds widgets, agents and repeating board jobs to a hub without changing the hub's own code. Owners install,
turn on, set up and update plugins in **Settings, Plugins**. The code is `hubstore/plugins.py` and the page is `static/js/plugins.js`.
A sample plugin is in [`docs/plugin-example/plugin.json`](plugin-example/plugin.json).

## What a plugin may bring

| Part | What it does | Permission an owner approves |
| --- | --- | --- |
| **Widgets** | Panels for Projects, Status and people's own pages: live data from a read the hub already offers, links or a note. They use the widget builder's format (see [`widgets.md`](widgets.md)). A data widget reads with the viewer's own rights, so it never shows anyone more than they could already see. | `widgets` |
| **Agents** | Named agent profiles: instructions an owner can send board work with. The instructions go first in the item's detail; the board's leader and workers do the work as usual. | `agents` |
| **Board jobs** | Repeating work for the board: a title, a detail, a schedule (at most once an hour), a size, and whether it runs in each project an owner picks or in no project. A run is skipped while the last one is still open. | `board` |
| **Files for computers** | Only plugins that come with the hub may do this. The Agent Kit is the first one. | `computers` |

A plugin never runs code on the hub. Plugins that someone uploads or installs from GitHub can't put files on computers. Their widgets can
only be the widget builder's kinds, with no HTML or scripts.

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
- Up to 10 widgets, 10 agents and 10 jobs. A manifest is at most 256 KiB, and a ZIP at most 4 MiB.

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

## Hub-wide switches

**Plugins on this hub** has the switches for the whole hub:
- **Plugins work on this hub**: off stops every plugin at once.
- **Installing from a file** and **from GitHub**: each can be turned off.
- **Updates**: Safe, or Ask. Safe means a newer version that needs no new permission and changes no agent or job text, no link and no
  note goes in by itself. Ask means you put each update in. A hub for more than one person always asks.
- **How often GitHub is checked**: every 24 hours at first, and 0 means never.

## Who does what

| | Owners | Security admins | Auditors | People admins and members |
| --- | --- | --- | --- | --- |
| See Settings, Plugins | yes | yes | yes | no |
| Install, turn on, set up, update, remove | yes | no | no | no |
| Turn a plugin off, or every plugin | yes | yes | no | no |

Every change goes to the plugin's own log on its row and to the audit trail.

## Updates and your changes

An update replaces the plugin's manifest only. Your settings, the projects you picked and the layouts people made stay as they were. A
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

## Not done yet

- HTML or script widgets in a sandbox.
- Plugins from others that put files on computers.
- A waiting update shown in Approvals.
- A plugin's agents offered in the board's Add box and over MCP. For now they're used from the plugin's row.
