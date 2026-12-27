# Work from GitHub, GitLab and Azure DevOps

A project with a [Git link](git-link.md) can take work from its repository (hub 1.245.0): issues, checks that failed, and comments on pull requests
the hub opened become work on the [agent board](agent-board.md). It is off until you switch it on, part by part.

Open the project, then **Settings**, **Git link**, **Work from GitHub** (or GitLab, or Azure DevOps since hub 1.330.0).

In Azure DevOps an issue is a **work item** of the repository's project and a label is its **tag**; the panel uses those words. Failed checks are the
builds of Azure Pipelines. The rest of this page says GitHub and holds for all three; [what differs at Azure DevOps](#at-azure-devops) is below.

## What switching it on does

- The hub asks GitHub every few minutes (5 at first) with the link's own token. Nothing on the internet can call the hub for this.
- It **only reads** there. It writes no comment, label or status.
- What it finds starts ordinary board work. That can use paid agents. The project's automation policy, pause, budgets, routing rules and review hold it like any
  other work, and **Wait for a yes before each one starts** makes every item wait for you.
- Without that choice the work of one issue, branch or pull request starts at most 5 times by itself, however often it is opened again, commented on or fails
  again. The next time waits for your yes, and your yes starts the count again.
- A fix goes to GitHub the way every other save does. With *Ask me after it passes* on the link, that is only after your yes.

**Try it** lists what would become work with the choices as they stand in the form, and adds nothing.

## Issues

Pick which ones: with a label (`agent` at first), given to an account, or only the ones you pick yourself from the list below the switches.

- Each issue becomes one item on the board, once. Its text and the comments of people who belong to the repository go with it as a quote.
- Edit the issue before the work starts and the item gets the new words. Where work waits for a yes, it waits for one again, also for an issue you picked
  yourself. After the work started, the task's history says that the issue changed.
- Close the issue, or take the label off, and work that has not started leaves the board. Work that has begun goes on, and its task says so.
- Open it again and it goes back to the task that did it. If that work still goes on, or waits for you, it keeps its task: no second one is added.
- When the work is done, the next commit the hub sends that holds it says `Fixes #12`, and GitHub closes the issue. The question in Approvals names the issues
  it closes. GitHub does this only for commits on the repository's default branch.
- When each save goes to Git at once, the line comes with the first commit after the work is done, never with a save made halfway. If no further commit
  follows, close the issue yourself.
- Work that ends without a change closes nothing. With issues switched off, only issues you picked yourself are closed by a commit.
- Only that line closes issues. If a title says "Crash (fixes #7)", or an agent writes such words in a save or a pull request, the hub sends them as
  "fixes no. 7". What you write in the portal yourself stays as it is, and the question in Approvals names every issue your yes closes.

At most 10 issues are at work at once (you can change that); the others wait their turn, oldest first.

## Failed checks

When the checks on the linked branch, on the staging branch or on a pull request the hub opened fail, one task gets the name of the failed job and the end of
its log, with anything that looks like a secret blanked.

- It goes back to the board task whose change broke it, when the hub can tell which one that was. Otherwise it is a new task, offered first to the agent on
  the computer that saved the change.
- If that agent is still at work on the change, the hub waits until it is done.
- When the fix reached GitHub and the checks fail again, it goes back once more. After the number of tries you set (2 at first) it waits for you in Needs you.
  Each try waits for a yes if you chose that.
- When the checks pass by themselves, the work is taken off the board again.

## Pull requests

- **The hub's own:** new comments, a review that asks for changes and a merge conflict go back to the agent that opened the request. It updates the same request
  (`git_propose` with `update`), and your yes in Approvals is still what merges it. The yes counts for the version you saw: if the request changed since,
  nothing is merged and the list shows the new version. The same happens once for a request an older hub opened, which did not keep that. On a team hub, whoever opened or changed a request does not decide it.
  An agent without the AI Hub tools cannot do that and says so.
- **Anyone's, when you ask:** under *Pick one yourself*, show the open pull requests and press **Ask for a review**. The answer shows in the hub only.

## What the token needs

The Git link's token, with these besides what the link itself needs. Switching a part on checks them and says which is missing.

| Part | GitHub (fine-grained token) | GitLab | Azure DevOps (personal access token) |
|---|---|---|---|
| Issues | Issues: read | `api` scope | Work Items: Read |
| Failed checks | Actions: read, Commit statuses: read | `api` scope | Build: Read |
| Comments and conflicts | Pull requests: read | `api` scope | Code: Read (the link has it) |

*Checks: read* helps where GitHub offers it for your kind of token. Without it the hub reads the jobs of GitHub Actions and does not see checks of other apps.

## On a hub for more than one person

An owner switches it on here, or a maintainer of the project on their own page (**Work from your repositories**). A maintainer's switch goes off when they no
longer are one, or when only the owner may add tasks to the board. While the board's rule *people's tasks wait for a yes* is on, items wait for a yes here too; one
that an owner or maintainer picked by hand does not, until the issue is edited. Members see it for their own projects and change nothing.

Everyone who can read the project here, viewers too, sees the titles of the issues taken, as they see its tasks on the board. If the repository is private
and some of them may not see its issues, do not switch issues on, or take those people out of the project.

## When something is in the way

- **The token expired or lost a permission:** that part stops, the panel says what is missing and you get one alert. The rest goes on.
- **GitHub says there were too many requests:** the hub waits until GitHub answers again.
- **The repository was renamed:** the panel names the new name. Enter it on the Git link.
- **The link points at another repository:** all parts go off, so that nothing starts from a place you did not choose.
- **Two projects of one repository:** the first one that takes an issue has it.
- **The Git link is paused or the project is archived:** nothing is looked at.
- **The task is in a provider's cloud** ([cloud-agents.md](cloud-agents.md)), or you stopped it there: it is not started a second time. What is new waits and is
  told once the result is back or you sent the task on. The next round then goes to an agent on your computers, or needs you when the list has only cloud agents.

## How it treats what people wrote there

Anyone may write an issue on a public repository. So the text reaches an agent only as a quoted block marked as data, without the characters nobody sees, and with a note above it when it has signs of
[planted instructions](planted-instructions.md). The title is in that block too: a task's own line only says "Issue #12", while you see the real title on
the board. It cannot change a setting, an approval, a tool or where work goes. Comments of people who do not belong to
the repository are left out, and so are those of bots. A label or an assignee is something only people of the repository can set; with
*Wait for a yes* you read each one first, and an
issue that is edited before it starts asks again.

## At Azure DevOps

- A work item is open until its state is in the category Resolved, Completed or Removed, whatever your project calls its states.
- *Given to an account* takes the email the account signs in with. The text an agent gets is the description, the steps to reproduce and the acceptance criteria.
- The hub's commit says `Fixes #12`, which Azure DevOps acts on when *Commit mention work item resolution* is on for the repository (it is at first). It
  also takes a state's name before a number in a pull request ("Done: #12"), so in what an agent writes every `#12` becomes "no. 12".
- Work items belong to the project, not to one repository. When two hub projects are linked to two repositories of one Azure project with the same tag, the first
  that sees an item takes it: give each its own tag.
- In a public project comments are left out, since Azure does not say who of their writers belongs to it. Comments of build services are left out everywhere.
- A renamed project or repository is answered as missing: enter the new name on the Git link.

## Not tried yet

Tested against an emulated GitHub and GitLab, not a real one: real tokens and their permissions, real job logs, a real renamed repository, GitHub
Enterprise and a GitLab of your own, and the panel in a browser. Azure DevOps was tested only against a stand-in written from Microsoft's documentation.

## For developers

`hubstore/git_work.py` (what becomes work), `hubstore/git_work_remote.py` and `hubstore/azure_remote.py` (what is read), `static/js/git-work.js`, `static/js/me-git-work.js`; tests:
`hub_tests/git_work_cases.py`, `hub_tests/azure_cases.py`, `portal_tests/git_work_test.js`. Tables `git_work` and `git_work_items`; ended rows go after 90 days.
