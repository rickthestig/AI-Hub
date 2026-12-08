# The Git link

Hub 1.60.0 can keep a project and one branch on GitHub or GitLab in step, both ways. It is off until you link a project.

- **Saves become commits.** Each revision saved in the hub becomes one commit on the branch, under the name of whoever saved it: a person's
  name on a hub for more than one person, or the name and email you set on the link. The message says which revision it was
  (`Hub-Revision: N`, `Hub-Project: id`). There is never a co-author line. Revisions saved while the branch moved on, or more than 20 behind,
  become one commit that names each.
- **Commits come back.** When someone pushes to the branch, the files it changed are saved in the hub as one revision ("From Git: ...").
- **Both sides changed a file.** Changes to different lines merge. When the same lines changed on both sides, the link pauses and lists the
  files; you keep the hub's version or take Git's in the project's Settings tab. You can also set it so one side always wins. Your choice holds until that version has crossed, so a push that fails or waits for your yes
  does not ask again (hub 1.85.1).
- **Who may change the code.** For each key, computer or agent (and, on a hub for more than one person, each person or group) you choose
  *Save on the hub* (its saves land on the hub as usual and the link sends them to Git as commits), *Pull request only* (its saves
  are turned away and never land on the hub; it opens a pull request with `git_propose` instead, and the change reaches the hub only
  once someone merges that pull request) or *No saves at all* (its saves to this project are refused). A pull request here is not a
  check that lets good saves through: nothing from that key is saved until the pull request is merged. The strictest rule that matches wins. Without a rule, your keys use the
  default for your keys and other people's keys the default for people. The portal is never stopped.
- **Pull requests wait for a yes.** They show in Settings, Approvals (and, on a hub for more than one person whose approvals are decided by
  maintainers, on each maintainer's own page; nobody decides their own). Approve merges it at GitHub or GitLab; decline closes it and deletes
  its branch. You can also decide it at GitHub or GitLab; the hub notices.
- **Checks.** With *a pull request merges only after its checks pass* (on by default for a hub for more than one person), Approve is refused
  until its checks pass. With *deploys wait for the checks on their commit*, a save that would go to the project's home computers waits until the
  checks on its commit pass. Failed checks keep it waiting and alert you; you can still send it from Approvals. When no checks report within
  the minutes you set, it is sent anyway, or kept waiting for you if you choose that.
- **Ask before sending (hub 1.63.0).** Set *Send the hub's saves to Git* to *Ask me after it passes*, and
  saves stop going to Git on their own. See below.

## Ask before sending

With this setting, the hub sends its changes to Git only after you say yes:

1. A revision *passes* when it went live on every home computer of the project, which means their after-pull steps (such as tests and a
   deploy) succeeded. A project with no home computer has nothing to pass, so its revisions count as passed when they are saved.
2. Once the newest revision has passed, the hub waits the minutes you set (5 by default; 0 to 1440). If another revision is saved in that
   time, it does not ask about the older one: the newer one is asked about once it passes and the minutes go by again.
3. Then Settings, Approvals asks *Send version V to owner/name@branch?* (or *Send revision N*, see below) and you get the approvals alert. On a hub for more than one person
   whose approvals are decided by maintainers, a maintainer can decide it too, unless it holds their own saves.
4. **Approve** sends every revision up to N within seconds, as commits under each saver's name as usual. **Decline** keeps them in the hub;
   the next revision that passes asks again. A revision saved after the offer replaces it, and nothing is sent until that one is asked about.

**Once for each version** (the default since hub 1.81.0) asks only when the newest revision names a version that Git does not have yet, so
one offer covers a whole version: *Send version 1.4.0 to owner/name@branch (revisions 52 to 58)?* Revisions that keep the version Git
already has wait, and go to Git with the next version. The hub reads the version from the file you name under *File that names the version*,
or else from the first of `VERSION`, `version.txt`, `package.json`, `pyproject.toml`, `Cargo.toml`, `setup.cfg`, `setup.py` and the `.py`
files in the project's top folder (a `VERSION = '1.4.0'` or `__version__` line) that names one. A project where it finds none is asked about
for each revision. **After each revision** asks about every revision that passes, as before 1.81.0.

Commits made in Git still come into the hub on their own, and files changed on both sides still merge or pause the link as above. The
panel says where the next offer stands, including when the newest revisions keep the version Git already has. This setting cannot be on together with *deploys wait for the checks on their commit*: that waits for
the commit before it deploys, and this waits for the deploy before it commits.

**README refresh (hub 1.84.0).** When a save raises the project's version (by default its minor number), the push also waits for a README
refresh on the agent board, with either push setting: no offer is made and nothing is sent until the refresh is saved. See
docs/readme-refresh.md.

## Link a project

1. Make sure the branch exists and has at least one commit (a README is enough). The hub never creates repositories or branches, except the
   `hub/...` branches of its own pull requests.
2. Make a token:
   - **GitHub:** Settings, Developer settings, Fine-grained tokens. Give it access to this one repository with **Contents: read and write**,
     **Pull requests: read and write**, **Commit statuses: read** and **Checks: read**. If the project holds `.github/workflows` files, add
     **Workflows: read and write**: GitHub takes changes to those only with it, and without it the link stops at that commit and says so.
   - **GitLab:** a project access token (or a personal access token) with the **api** scope, from someone with the **Developer** role or
     higher on the project.
3. In the portal, open the project, then **Settings**, **Git link**. Pick GitHub or GitLab, type the repository (`owner/name` on GitHub; the
   project's path such as `group/name`, or its id, on GitLab), the branch and the token. To link only one folder of the repository, name it.
   For GitHub Enterprise or a GitLab of your own, open *Your own server* and type its API address (`https://host/api/v3` or
   `https://host/api/v4`); tick *on my own network* when that server has a private address.
4. Press **Link to Git**. Linking and changing the token or the rules need a sign-in from the last few minutes.

The hub checks that the token can push and that the branch has a commit, then compares both sides: files only one side has are copied to the
other, and files both have that differ are handled as changes on both sides.

The token is sealed in the hub's database and never shown again. If the hub's web token changes, paste the Git token again (the panel says
so). Unlinking deletes it and changes nothing in Git or in the hub's files.

## What never crosses

Whatever the rules say, these stay on their own side: paths the hub refuses to store (`.git`, `.env` files, private keys, credential files,
`node_modules`), the AI Hub client's own files (`.aihub`, `web-token`, `KEY.txt`, `client-config.json`, `config.json`, `backups`), archives
(`.zip`), keys and certificates (`.key`, `.pem`, `.p12`, `.pfx`) and databases (`.db`, `.sqlite`). Add your own patterns under *Files that
never cross* (`build/`, `*.log`). Files larger than the hub's file size limit stay in Git only; the panel lists them.

## Agents

- `git_link_status` tells an agent whether the project is linked, how far the hub is ahead of Git, what its key may do and why, and its own
  recent pull requests.
- `git_propose` takes the same edits as `patch_files` with a title (and an optional description) and opens a pull request from the latest
  revision. It refuses edits that change nothing.
- Agent rules use the name an agent gives `agent_status` for its session. Any agent can choose that name, so a rule that must hold should name
  the key or the computer, which the hub can prove.

## Limits and timing

The hub looks at each linked branch every 60 seconds by default (30 seconds to 1 hour), and at once after a save. A link that fails waits
longer each time (30 seconds up to an hour) and alerts you after three failures in a row, or at once when the token stops working. A pull
request holds up to 200 files.

## Not tried yet

These were tested against an emulated GitHub and GitLab, not a real one: a real repository and token, real CI checks, GitHub Enterprise or a
self-managed GitLab, and the portal panel in a browser. Push offers were tested with emulated home computers, not a real deploy.
