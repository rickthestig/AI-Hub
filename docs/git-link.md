# The Git link

Hub 1.60.0 can keep a project and one branch on GitHub, GitLab or Azure DevOps (Azure Repos, since hub 1.330.0) in step, both ways. It is off until you link a project.

- **Saves become commits.** Each revision saved in the hub becomes one commit on the branch, under the name of whoever saved it: a person's
  name on a hub for more than one person, or the name and email you set on the link. The message says which revision it was
  (`Hub-Revision: N`, `Hub-Project: id`). There is never a co-author line. Revisions saved while the branch moved on, or more than 20 behind,
  become one commit that names each. Since hub 1.88.0 the message is clearer: when a [README refresh](readme-refresh.md) wrote the commit
  message for a version, the revisions it held go as one commit with that message; otherwise a long first line is cut at the end of a
  clause (the whole line stays in the body), and a commit for several revisions opens with the version it brings and its main change
  ("Version 1.88.0: ... (+3 more)") instead of a bare revision range. Anything in a message that looks like a secret becomes `[redacted]`.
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
  maintainers, on each maintainer's own page; nobody decides their own). Approve merges it at the Git service; decline closes it and deletes
  its branch. You can also decide it there; the hub notices.
- **Checks.** With *a pull request merges only after its checks pass* (on by default for a hub for more than one person), Approve is refused
  until its checks pass. With *deploys wait for the checks on their commit*, a save that would go to the project's home computers waits until the
  checks on its commit pass. Failed checks keep it waiting and alert you; you can still send it from Approvals. When no checks report within
  the minutes you set, it is sent anyway, or kept waiting for you if you choose that.
- **Ask before sending (hub 1.63.0).** Set *Send the hub's saves to Git* to *Ask me after it passes*, and
  saves stop going to Git on their own. See below.
- **Check on a branch first, and signed commits (hub 1.86.0).** The hub's changes can wait on a branch of their own until their checks
  pass, then merge; and its commits can carry an SSH signature so GitHub shows them as Verified. Both are off until you turn them on. See below.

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
   A yes covers that revision and nothing after it: work saved while the hub is sending stays in the hub until you are asked about it
   (since hub 1.237.0 also when the hub is far ahead and sends everything as one commit).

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

## Check on a branch first (hub 1.86.0)

Set *Check on a branch first* (`stage_branch`, such as `hub/next`) and the hub never commits straight to the linked branch:

1. The hub's changes go to the staging branch as one commit on top of the linked branch. The hub makes that branch itself and resets it
   each time.
2. GitHub, GitLab or Azure Pipelines runs your checks on it. Your CI must run on that branch: in a GitHub workflow, add it under
   `on: push: branches`; in an Azure pipeline, under `trigger: branches: include`; or run the checks on pull requests and pick the pull request way below.
3. When every check passes, the hub merges it: *Move the branch to the checked commit* (`stage_merge` `fast_forward`, the default on
   GitHub and Azure DevOps) makes the linked branch point at the very commit that was checked; *Through a pull request* (`request`, the only way on GitLab)
   opens a pull request from the staging branch and merges it. Then the staging branch is deleted. A workflow that builds releases when the
   linked branch moves (hub 1.78.0's release on push) runs as usual.
4. When a check fails, nothing merges and you get one alert. The commit stays on the staging branch; the next save that fixes it is staged
   and checked again. When no checks report within the minutes set for *When no checks report*, it waits and alerts you once.
5. When someone commits to the linked branch meanwhile, the hub brings that in as usual and stages its changes again on top of it.
   When GitHub or Azure DevOps refuses to move a protected branch, the link says so and alerts you: pick *Through a pull request*, or allow it.

With *Ask me after it passes*, your yes stages the commit, and it merges when its checks pass. Commits made in Git still come in on their
own. Turning it off drops a staged commit that has not merged (its branch is deleted and its pull request closed) and sends the hub's
changes straight to the linked branch again.

## Signed commits (hub 1.86.0, GitHub)

Tick *Sign the hub's commits with an SSH key* and every commit the hub makes (saves, staged commits and pull requests) carries an SSH
signature, so GitHub shows it as **Verified**:

1. Make a key just for the hub, without a passphrase: `ssh-keygen -t ed25519 -N "" -C "AI Hub" -f hub_signing`. RSA and ECDSA keys work
   too. The hub cannot use a key that has a passphrase.
2. Give the hub the private key: paste `hub_signing` in the panel (it is sealed in the hub's database like the token, and never shown
   again), or put the file where the hub can read it, such as a Docker secret at `/run/secrets/git_signing_key`, and give its path. A key
   file wins over a pasted key.
3. Add `hub_signing.pub` (the panel shows it too) to your GitHub account as a **Signing Key**: Settings, SSH and GPG keys, New SSH key,
   Key type *Signing Key*.
4. Set the commit author email on the link to an email verified on that account.

The panel shows what GitHub made of the newest signed commit. When GitHub shows it as Unverified, you get one alert that says why (no
account has the key, the author email is not verified there, and so on); the commits are still made. GitLab's API takes no commit
signature and Azure DevOps makes the commit itself, so signing is for GitHub links only. The private key never goes into the hub's files, memories or audit trail.

## Link a project

1. Make sure the branch exists and has at least one commit (a README is enough). The hub never creates repositories or branches, except the
   `hub/...` branches of its own pull requests and the staging branch of *Check on a branch first*.
2. Make a token:
   - **GitHub:** Settings, Developer settings, Fine-grained tokens. Give it access to this one repository with **Contents: read and write**,
     **Pull requests: read and write**, **Commit statuses: read** and **Checks: read**. If the project holds `.github/workflows` files, add
     **Workflows: read and write**: GitHub takes changes to those only with it, and without it the link stops at that commit and says so.
   - **GitLab:** a project access token (or a personal access token) with the **api** scope, from someone with the **Developer** role or
     higher on the project.
   - **Azure DevOps:** User settings, **Personal access tokens**, New token. Choose the one organization (not all of them: Microsoft is retiring tokens
     for every organization) and **Code: Read & write**. Add **Build: Read** so the hub sees Azure Pipelines' builds, and **Work Items: Read** if work
     items should become work. The account needs *Contribute* and *Contribute to pull requests* on the repository, and *Force push* on `hub/` branches
     (whoever made a branch has it there).
3. In the portal, open the project, then **Settings**, **Git link**. Pick GitHub, GitLab or Azure DevOps, type the repository (`owner/name` on GitHub; the
   project's path such as `group/name`, or its id, on GitLab; the repository's address as your browser shows it, or `organization/project/repository`, on
   Azure DevOps), the branch and the token. To link only one folder of the repository, name it.
   For GitHub Enterprise, a GitLab or an Azure DevOps Server (2020 or newer) of your own, open *Your own server* and type its API address
   (`https://host/api/v3`, `https://host/api/v4`, or `https://host` with its `/tfs` if it has one; the collection is then the repository's first part); tick *on my own network* when that server has a private address.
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

**Names that differ only in capital letters (hub 1.237.0).** Git can hold `README.md` and `readme.md` side by side; Windows and macOS keep
only one of them, so the hub cannot take both. A file from Git whose name differs from another only that way stays in Git: the hub's file goes
on as before and its new twin is left out, and of two new ones neither comes in. The link's panel names them, everything else keeps crossing
both ways, and the hub never writes over what it left there without asking. Rename or remove one of them in Git and the other comes in at the
next look. The same goes for a file with the name of a folder (`Tool` and `tool/run.py`).

## Agents

- `git_link_status` tells an agent whether the project is linked, how far the hub is ahead of Git, what its key may do and why, and its own
  recent pull requests.
- `git_propose` takes the same edits as `patch_files` with a title (and an optional description) and opens a pull request from the latest
  revision. It refuses edits that change nothing.
- Agent rules use the name an agent gives `agent_status` for its session. Any agent can choose that name, so a rule that must hold should name
  the key or the computer, which the hub can prove.

- Since hub 1.245.0, `git_propose` with `update` (the id of an open request of the agent's own, or of one the board gave it to follow up) replaces what
  that request holds: the whole change once more, on top of the linked branch as it is now, which also settles a conflict. `git_link_status` with
  `request` shows what it changes now.
- Since hub 1.245.0 a yes merges the version of the request that Approvals showed. If it changed since, nothing is merged and the list shows the new one.
- With a GitHub token that lacks **Checks: read** (hub 1.245.0) the hub goes by GitHub Actions and commit statuses, for which the token needs
  **Actions: read**. It does not see the checks of other apps then, so make those required in GitHub's branch protection if you use branch mode.
  When it can read neither, the panel and one alert name the missing permission.

## Azure DevOps (hub 1.330.0)

Azure Repos works like the other two: saves become commits, commits come back, pull requests wait for your yes, and branch mode works both ways. What is
different there:

- **A commit is one push.** A very large change becomes several commits, made on a branch of the hub's own (`hub/tmp-...`) first, so the linked branch gets
  them all at once. A replaced staging branch goes the same way. If your pipelines run on every branch, leave these out: `trigger: branches: exclude: hub/tmp-*`.
- **Branch policies.** A branch that only takes pull requests refuses the hub's commits: turn on *Check on a branch first* with *Through a pull request*.
  The hub never asks to bypass a policy. When one still holds a merge you said yes to, the hub says so and looks again.
- **Checks** are Azure Pipelines' builds of the commit (a partly succeeded one passes, a cancelled one does not) and the commit statuses other services
  post. Builds are looked for among the repository's newest 600. Without **Build: Read** the hub goes by the statuses only, and says so.
- **Work items** linked to a pull request stay as they are when the hub completes it. Only `Fixes #12` in a commit's message closes one.
- **Not there:** signed commits, signing in with Microsoft Entra ID in place of a token, and Azure's Team Foundation Version Control.

## Work from GitHub, GitLab or Azure DevOps

Issues, failed checks and comments on the hub's own pull requests can become work on the agent board (hub 1.245.0). It is off until you switch it on,
in this panel under *Work from GitHub* (or the service you use). See [git-work.md](git-work.md).

## Limits and timing

The hub looks at each linked branch every 60 seconds by default (30 seconds to 1 hour), and at once after a save. A link that fails waits
longer each time (30 seconds up to an hour) and alerts you after three failures in a row, or at once when the token stops working. A pull
request holds up to 200 files.

## Not tried yet

These were tested against an emulated GitHub and GitLab, not a real one: a real repository and token, real CI checks, GitHub Enterprise or a
self-managed GitLab, and the portal panel in a browser. Push offers were tested with emulated home computers, not a real deploy.
Branch mode and signed commits (hub 1.86.0) were tested against the emulated GitHub and GitLab, which checks the SSH signatures itself;
GitHub's own Verified badge and real checks on a staging branch were not tried. Azure DevOps (hub 1.330.0) was tested only against a stand-in written
from Microsoft's documentation: no real organization, token, pipeline or Azure DevOps Server was reached.
