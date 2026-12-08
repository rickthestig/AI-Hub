# README refresh on version rises

Hub 1.84.0. When a save raises a project's version, an agent on the board brings the project's README up to date with what changed, and
says whether it needs a more substantial rebuild. While that runs, the project's push to Git waits, so what reaches GitHub or GitLab has a
README that matches the code. It works for any project on the hub, whoever owns it. Set it up in the project's Settings tab, README refresh.

Since hub 1.88.0 a refresh makes minor edits by default, and a **full README run** (pictures, diagram, screenshots and short animated tours)
happens only when the refresh judges that a big feature came in or when you ask for one. The refresh, or the full run, also writes the
**commit message** for the version's push and the version's **release notes** (see [Depth, commit messages and release notes](#depth-commit-messages-and-release-notes)).

## When it runs

- **On or off.** By default it is on for every project linked to Git and off for the rest. You can turn it on for a project with no Git
  link (then the refresh runs but nothing waits), or off for a linked one.
- **The version.** The hub reads an x.y.z version from the file you name, or else from the first of `VERSION`, `version.txt`,
  `package.json`, `pyproject.toml`, `Cargo.toml`, `setup.cfg`, `setup.py`, `server.py`, `version.py`, `_version.py`, `__init__.py`, `app.py`
  or `main.py` that states one (in Python files, a `VERSION = '...'` or `__version__ = '...'` line). Files over 64 KB are not read.
- **The trigger.** *Minor* (the default) runs when 1.4.x becomes 1.5.0 or 2.0.0; *patch* runs on every rise; *major* only when the first
  number rises. A version that goes down never runs it. The first time the hub reads a version it only notes it: the README counts as
  current for that version.
- **Refresh now** runs it whatever the version, with what changed since the last refresh. **Full README run now** does the same as a full
  run (hub 1.88.0).

## What the agent is asked to do

The hub adds a small task to the agent board (created by *README refresh*), so it goes to an available worker as any board task does: by
your preference, then by usage left, on a computer that is online. The task tells the agent:

1. what changed: the revisions since the README was last brought up to date (it reads them with `changes_since`, and the project's state
   page and notes), the README files to keep current, and your guidance, if you wrote any;
2. to look at what else is being saved first and, if another agent is in the middle of changes the README should describe, to pause until
   those saves land, then to lock the README files while it edits them;
3. to make minor edits in the README's own voice and layout: add what is new, change what changed, take out what is gone, update version
   numbers, and leave sections that are still right alone;
4. to judge whether a full README run is needed: this version brings a big feature (a new main area, a new way of working, something the
   README's opening and pictures should show), the structure no longer fits, or most sections are out of date. Small additions, fixes and
   version numbers are not reasons;
5. to write the release notes and the commit message (below);
6. to save with `patch_files` (merge=true), touching only README files and the release notes file, and to end its answer with
   `README: refreshed` or `README: full run needed - <why>` (`README: rewrite needed` from older tasks still counts).

When the answer says a full run is needed, the hub either puts a big task on the board for the supervisor-tier agent (*Put the full run on
the board*, the default), asks you first (*Ask me first*: an alert, and **Do a full run** or **Leave it as refreshed** in the panel), or,
with *Only when I ask*, does neither: the refresh ends there, and you ask for a full run yourself. The push waits for a full run too.

## Depth, commit messages and release notes

Hub 1.88.0.

- **Minor edits by default.** Most versions only need the README kept current, so that is all a refresh does.
- **A full README run** brings the README back to the standard of its fullest, best-made earlier version (the agent looks back with
  `file_history` and `file_versions`, and at any copy the project ships): a picture at the top and links to the main sections, who the
  project is for and a quick start, how it works as a small diagram (an animated SVG where the README had one), what it does as a table or
  short sections linking to the docs, screenshots of the main screens and short animated tours (animated WebP or GIF), then what's new and
  troubleshooting. It goes to a supervisor-tier agent. It happens when the refresh says a big feature came in (unless you chose *Only when I
  ask*), when you tick **Make the next refresh a full README run** (the box clears once that run is on the board), or when you press
  **Full README run now**.
- **Screenshots and tours.** The agent uses the project's own screenshot or layout-check script when it has one, or a browser it can drive
  (such as Playwright with Chromium) on a throwaway copy of the project filled with made-up sample data only; animated tours can be built
  from a few screenshots (for example with Pillow). Pictures go up with `upload_part` and are saved by hash. This needs an agent on a computer
  that can run a browser: an agent that cannot keeps the pictures the README has and says which ones are out of date. Nothing about your own
  computers is assumed; say in the guidance where the project's screenshot script is, if it has one.
- **The commit message.** The refresh (and a full run, whose message then wins) writes the commit message for the version's push between
  `BEGIN COMMIT MESSAGE` and `END COMMIT MESSAGE` in its answer: a subject of at most 72 characters that names the version and its main change,
  then a short body. The hub removes any co-author, sign-off or `Hub-` line, cuts the subject at a word, and throws the message away if
  anything in it looks like a secret. The Git link then sends the revisions the refresh held as **one commit** with that message, followed
  by the list of hub revisions it covers and the usual `Hub-Revision` lines. Turn it off with **The refresh writes the commit message**
  (`commit_message`). Without a written message the Git link makes its own (see [the Git link](git-link.md)).
- **Release notes.** The refresh writes the version's release notes to `docs/releases/{version}.md` (change it, or empty it for none, with
  **Release notes file**, `release_notes`): one plain sentence on what the version brings, then short *New*, *Changed* and *Fixed* lists that say
  what people can now do and why it matters, with no file lists, revision numbers or private details. The *Build and release* workflow that
  the hub ships (`.github/workflows/build-and-release.yml`) puts `docs/releases/<tag>.md` at the top of the GitHub release when it is there,
  with the commit subjects folded away below; a project with its own workflow can do the same. The README's own *What's new* is left as the
  README keeps it.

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

`readme_refresh_get(project_id)`, `readme_refresh_set(project_id, settings)` (on, trigger, version_file, readmes, hold_push, rewrite
(agent, ask or never), guidance, full_next, commit_message, release_notes), `readme_refresh_now(project_id, full)`, `readme_refresh_release(project_id)` and `readme_refresh_rewrite(project_id, run_id, rebuild)`.
Auditors can read it. The hub looks every board tick (about every 10 seconds) and, for linked projects, again right before it would push.

## Not tried yet

- A real board worker doing a refresh on eg-server, and how long it takes to be picked up.
- A real full README run with screenshots and animated tours (needs an agent on a computer that can run a browser), a real push with a
  commit message a refresh wrote, and a real GitHub release that opens with the release notes (hub 1.88.0 was tested against the emulated
  GitHub and a local run of the workflow's notes step).
- The first push of the hub to GitHub (its Git link is paused with files in conflict); that push will now also wait for a README refresh
  when the version's minor number rose since the hub first read it.
