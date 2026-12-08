# README refresh on version rises

Hub 1.84.0. When a save raises a project's version, an agent on the board brings the project's README up to date with what changed, and
says whether it needs a more substantial rebuild. While that runs, the project's push to Git waits, so what reaches GitHub or GitLab has a
README that matches the code. It works for any project on the hub, whoever owns it. Set it up in the project's Settings tab, README refresh.

## When it runs

- **On or off.** By default it is on for every project linked to Git and off for the rest. You can turn it on for a project with no Git
  link (then the refresh runs but nothing waits), or off for a linked one.
- **The version.** The hub reads an x.y.z version from the file you name, or else from the first of `VERSION`, `version.txt`,
  `package.json`, `pyproject.toml`, `Cargo.toml`, `setup.cfg`, `setup.py`, `server.py`, `version.py`, `_version.py`, `__init__.py`, `app.py`
  or `main.py` that states one (in Python files, a `VERSION = '...'` or `__version__ = '...'` line). Files over 64 KB are not read.
- **The trigger.** *Minor* (the default) runs when 1.4.x becomes 1.5.0 or 2.0.0; *patch* runs on every rise; *major* only when the first
  number rises. A version that goes down never runs it. The first time the hub reads a version it only notes it: the README counts as
  current for that version.
- **Refresh now** runs it whatever the version, with what changed since the last refresh.

## What the agent is asked to do

The hub adds a small task to the agent board (created by *README refresh*), so it goes to an available worker as any board task does: by
your preference, then by usage left, on a computer that is online. The task tells the agent:

1. what changed: the revisions since the README was last brought up to date (it reads them with `changes_since`, and the project's state
   page and notes), the README files to keep current, and your guidance, if you wrote any;
2. to look at what else is being saved first and, if another agent is in the middle of changes the README should describe, to pause until
   those saves land, then to lock the README files while it edits them;
3. to refresh the README in its own voice and layout: add what is new, change what changed, take out what is gone, update version numbers;
4. to judge whether a bigger rebuild is needed (the structure no longer fits, most sections are out of date, or how the project describes
   itself has changed);
5. to save with `patch_files` (merge=true), touching only README files, and to end its answer with `README: refreshed` or
   `README: rewrite needed - <why>`.

When the answer says a rebuild is needed, the hub either puts a big task on the board for the supervisor-tier agent (*Put the rebuild on the
board*, the default) or asks you first (*Ask me first*: an alert, and **Rebuild it** or **Leave it as refreshed** in the panel). The push
waits for the rebuild too.

If the version rises again while a refresh is out, one more refresh waits behind it for what came after. A rise before the task reaches an
agent just moves that task's target to the newer version.

## What waits

With a Git link and *The push to Git waits until the README is saved* (on by default):

- *Ask me after it passes*: no revision is offered in Approvals while the refresh is open. Once it is done, the newest revision that passed
  is offered as usual, README included.
- *Each save, at once*: nothing is sent to Git while the refresh is open; once it is done, everything goes in one push.
- Commits made in Git still come into the hub, and conflicts still pause the link as before.
- The Git link panel, `git_link_status` and Approvals' offer state say when the push waits for the README.

The push goes again when the task is done, when its board task is cancelled or removed, when you turn the refresh off, or when you press
**Send without waiting** (the task goes on; what it saves goes with the next push). If no agent takes the task within an hour, you get one
board alert.

## Admin operations

`readme_refresh_get(project_id)`, `readme_refresh_set(project_id, settings)` (on, trigger, version_file, readmes, hold_push, rewrite,
guidance), `readme_refresh_now(project_id)`, `readme_refresh_release(project_id)` and `readme_refresh_rewrite(project_id, run_id, rebuild)`.
Auditors can read it. The hub looks every board tick (about every 10 seconds) and, for linked projects, again right before it would push.

## Not tried yet

- A real board worker doing a refresh on eg-server, and how long it takes to be picked up.
- The first push of the hub to GitHub (its Git link is paused with files in conflict); that push will now also wait for a README refresh
  when the version's minor number rose since the hub first read it.
