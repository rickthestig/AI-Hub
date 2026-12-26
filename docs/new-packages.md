# New packages

Hub 1.272.0. When a change adds a package, the hub looks it up before it comes in: does it exist, since when, is its name one letter from a well known one, does it run a script when it
is installed, does it come from somewhere else than the public list? What is found can wait for your yes, or only be shown. It is off until you switch it on.

## Switching it on

- One project: its Settings tab, Dependencies, New packages. It is a check before going live like the others ([live-checks.md](live-checks.md)), so it can be set there too.
- Every project whose dependency checks are on: the button beside it. Each can be switched off again by itself.
- Every project, new ones included: Settings, Projects, Checks before going live, the kind New packages. Where both are set, the stricter one counts.

**What is found**: waits for a yes, or is only shown. **How old** a package must be: 3 days unless you say otherwise, 1 to 90. What the project has at the moment you switch it on counts as
known. A project made later, where it is on for every project, starts from nothing: all its packages are looked at once.

Switching it on sends the names and versions of new packages to npm, PyPI, deps.dev and OSV. Never code, never the project's name.

## What it says

| It says | When |
| --- | --- |
| does not exist on the public list | npm or PyPI has no such package, or not that version |
| was first published 2 days ago | the package, or a raised version, is younger than your number of days |
| is one letter from `requests` | also two letters swapped, another dash or dot, or an npm scope that is almost a known one; compared with a list of well known names that comes with the hub, and with the project's own |
| runs a script when it is installed | npm install scripts; for Python a package with no ready-made file, whose own code runs to build it |
| was withdrawn, was taken off the list | by its authors or by the list |
| comes from another place | a git address, a URL, another list, or a lock file that fetches a different package under this name |
| could not be asked about | the list did not answer. That is neither good nor bad: the hub tries again by itself, and until then it waits like the others |

Only shown, never held: a package its authors no longer look after, an install script of a well known package, and a look-alike name further down in a lock file that has been there over a year.

A new version of a package you have is looked at for its age only. One that repairs a known issue goes through whatever its age.
When the hub can't find out whether it repairs one, it waits and is asked about again within minutes.

## Where it shows

- **A proposed change**, in Approvals and on its page: one line for each package. Approving the change is the yes to them. While they are looked up, a yes is refused for a moment ("being
  looked at"), at most ten minutes.
- **A board task**, on its page. The board does not merge such a change by itself. Yes, they are fine lets it go on. The reviewer is told what was found.
- **A saved revision**: its deploy waits, as for every check before going live, and goes on by itself when all is well. The yes is in Dependencies, New packages. A later save does not
  bring a package past the look: it is compared with the last packages that were found well.
- **Dependencies**: what was found lately, and every yes that is kept, to take back.

A held change is looked at again once a day, so one that only waits for its age ends by itself. A hub restart loses nothing.

## What a yes covers

The package and the versions it came with, or that one address, for this project. A package you took back is looked at when it is new again.

## Two lists for every project

- **Always fine**: your own packages, or ones you trust. They are not looked at.
- **Do not ask about**: names that must not leave the hub. No public list is asked about them.

One a line; `@yours/*` and other patterns with `*` work.

## What is never asked

- Anything, while lookups are off (`AI_DEP_LOOKUPS=0`), or where the project's rules keep its work from cloud services and its dependency checks are off. Look-alike names and other places
  are still said, because that needs nobody.
- Names on the list Do not ask about, the project's own names and npm scope, scopes with a list of their own, and names in a project that uses another list in place of the public one,
  unless the lock file says the package came from the public one. They are said as not asked about. A scope that a change only now calls the project's own waits for a yes.

## What is read

`package.json`, `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock`, `pnpm-lock.yaml`, `.npmrc`, `.yarnrc`, `.yarnrc.yml`; `requirements*.txt`, `*requirements.txt`, `constraints*.txt`,
text files in a folder `requirements`, `pyproject.toml`, `Pipfile`, `Pipfile.lock`, `poetry.lock`, `uv.lock`, `uv.toml`, `pdm.lock`, `pip.conf`. Also what those point at: `-r other.txt`, and
the workspaces of a `package.json`. Folders such as `node_modules`, `vendor` and `build` are left out otherwise. New Rust, Go and PHP packages, and changed files of other kinds, are named
as not looked at. A lock file written in another way than its tool writes it counts as one that can't be read, and waits.

Not seen: an install command in a Dockerfile, a script or a workflow, such as `pip install something`. Read those in the change itself.

One look asks about 600 packages, the project's own choices first. New ones beyond that wait for your yes; raised ones beyond it are only counted. Files over 8 MB are not read, which is
said and waits too. Answers are kept for a day, and for an hour when something does not exist.

## Good to know

- Without a lock file the version is the one that the list would give now, as far as the hub reads the rule. What a computer installs later can be a newer one: keep a lock file.
- A package that passes is not proven good. It is old enough, real and what it says it is.
- A save made straight to a project is not refused. Its deploy waits. To have changes wait before they are saved, switch on Changes wait for review.

Operations (portal): `new_packages_get`, `new_packages_set`, `new_packages_yes`, `new_packages_forget`; owners: `new_packages_everywhere`, `new_packages_names_set`. None for a key: an agent never
says yes to a package.
