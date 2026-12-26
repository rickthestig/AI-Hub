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
  run (hub 1.88.0), and **Condense now** has the refresh shorten the README as well (hub 1.306.4).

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

## Condensing

Hub 1.306.4. A README that is refreshed on every version only grows: each version adds a text of its own and each feature a longer row. So once a
set number of versions has passed, the next refresh condenses the README too.

- **When.** *Condense the README after this many versions* (`condense_after`), 20 unless you change it; 0 means only when you press
  **Condense now**. Versions count the way *Refresh when the version rises by* counts them (minor versions by default), and versions that were
  saved together count one by one. The count is kept with the project, so a restart changes nothing, and it starts again only when a condense
  ends well: after a cancelled one the next refresh tries again. On a project whose refreshes began before hub 1.306.4 it starts from the
  oldest refresh the hub still knows. A README shorter than 20 KB is left alone until it has grown. The panel says when the next one comes.
- **Why 20.** The hub's own README grew by about 1.8 KB with each minor version, from 98 KB at 1.226 to 241 KB at 1.306, and three quarters of
  it were texts on single versions. Twenty versions are about 35 KB: enough to be worth an agent's time, and still a page people can
  scroll. A project with few releases a year may want 5.
- **What gets shorter.** The texts for each version (the newest five stay, at a sentence or two; the rest is one link to the release notes) and
  feature lists (each feature keeps its name, its link and a sentence or two).
- **Long paragraphs** (hub 1.312.4), in the opening too: a paragraph or list item that has grown into a list of features becomes a few main points, and the
  feature table keeps the rest. The hub names every paragraph, list item or table row still longer than 900 characters, install steps, the
  changelog and kept text aside. An ordinary refresh is asked to give a new feature its own row or section, and the hub names a long paragraph
  that a refresh made longer.
- **What stays.** Every main section and its heading, the pictures and animations, what the opening says in short, install and setup steps, commands, license,
  security contact, and links. Text between `<!-- readme:keep -->` and `<!-- /readme:keep -->` is never touched. A text that stands nowhere
  else, such as a version with no release notes, moves word for word to `docs/readme-archive.md`, which the README links. A guide that only an
  old version's text linked gets its link in the feature's row or in one line of further guides (hub 1.306.5).
- **How it is checked.** The run is a board task like any refresh, with the same review, and the push to Git waits for it. It goes to a
  supervisor-tier agent when there is one, because what may go is a judgement. Before the review the hub compares each README before and
  after and names every section, command, picture, link, feature name, kept text or version that is in neither the README, the archive nor the
  release notes, and sections such as Install or License that lost more than a quarter of their words. The reviewer reads that list. The
  earlier README also stays in the project's history.
- A full README run that comes while a condense is due does both.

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
(agent, ask or never), guidance, full_next, commit_message, release_notes, condense_after), `readme_refresh_now(project_id, full, condense)`, `readme_refresh_release(project_id)` and `readme_refresh_rewrite(project_id, run_id, rebuild)`.
Auditors can read it. The hub looks every board tick (about every 10 seconds) and, for linked projects, again right before it would push.

The first real condense, on Dec 26 with this hub's own README: 241 KB became 58 KB, and 65 KB of text that stood nowhere else went to the archive page. Its
review found 24 guides that nothing linked any more; since hub 1.306.5 the comparison names those.

## Not tried yet

- A real board worker doing a refresh on eg-server, and how long it takes to be picked up.
- A real full README run with screenshots and animated tours (needs an agent on a computer that can run a browser), a real push with a
  commit message a refresh wrote, and a real GitHub release that opens with the release notes (hub 1.88.0 was tested against the emulated
  GitHub and a local run of the workflow's notes step).
- The first push of the hub to GitHub (its Git link is paused with files in conflict); that push will now also wait for a README refresh
  when the version's minor number rose since the hub first read it.
