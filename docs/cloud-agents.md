# Cloud agents

Hub 1.247.0, AI Hub client aihub-1.95.0. Hand a board task to Codex Cloud or to Claude Code in the cloud, on your own plan. **Off as shipped.** The work
comes back as a change on the task and goes through the same review, checks and approvals as any other work. Nothing is merged or pushed by itself.

| | Codex Cloud | Claude Code in the cloud |
| --- | --- | --- |
| Who starts it | Your computer, with Codex's own command | You, on Claude's page. The hub writes the text and opens the page with it filled in |
| Who picks it | The board, once you added it and the project allows it, or you | Only you |
| How the result comes back | By itself, from the branch it pushed. Otherwise paste its pull request | Paste its pull request, or let your computer look for the branch |
| Stop | The hub stops waiting. Stop the task itself on its page | The same |
| Needs | Codex 0.175.0 or newer, signed in with ChatGPT; git | A Claude plan with cloud sessions; git |

## What leaves your computer

You read this before you turn it on, and it stays on the pop-up:

- The provider reads the project's repository **on GitHub**, the whole of it, through the GitHub connection you made with that provider.
- The task's words go along: title, detail, what done means, the item it is part of, and what to fix after a review. Hub notes, skills, memories and
  secrets do not. A task whose words look like they hold a secret is held back, and so is one that came with files.
- It uses your plan's allowance with that provider.
- The cloud agent puts its work on a new branch in that repository. The hub never pushes for it and never merges that branch on GitHub.

The hub keeps no sign-in of a provider and never talks to one.

## Turn it on

1. **Connect GitHub at the provider**, once: for Codex at [chatgpt.com/codex](https://chatgpt.com/codex), for Claude at
   [claude.ai/code](https://claude.ai/code). Give it only the repositories you want it to read.
2. **Link the project to GitHub** in its Settings, under Git link ([git-link.md](git-link.md)).
3. **Update the computer** that starts the work to client aihub-1.95.0, sign in to Codex there with `codex login` (choose ChatGPT), and have git
   installed. Git needs to be able to read the repository over https without asking.
4. **Board, Cloud agents:** read what leaves, press **Turn on**. What OpenAI's terms leave open is said there too, with the link: whether you use
   Codex Cloud this way is your decision. Under Your computers you see what each can start, or what is missing. Press **Check again**
   after an update or a sign-in.
5. **Add a cloud agent** to the board's list: which one, which computer starts it, how many tasks at once.
6. **Allow the project.** Each project is off until you do.

Turn it off in the same place. Work that is in the cloud goes on there, and its result can still come back.

## Give it a task

- **Codex Cloud** takes tasks by itself as a worker, in the order on Sub agents. To pick it for one task, open the task and press **Give it**.
- **Claude Code in the cloud** takes only what you give it. Open the task, press **Give it** and follow the steps there: open the page (repository and text are
  filled in), start it, paste the session's address if you like, and paste the pull request when it is done.

The card then says **In the cloud**, with a link to the provider's page and **Stop**.

The same rules hold as for every agent: routing rules (work that may not go to a cloud never does), limits, pauses, budgets, the limit on tasks at once,
and usage left where your computer reports it. A cloud agent is never the leader, never a reviewer, and never taken for "any agent".

**Task groups.** The tasks of a group go out together, in one text, and are done together. Each of them has to pass the same checks: its words, its files
and whose task it is. Give the group's first task; the others say which one that is.

**Any agent again.** While cloud agents are off, a task you gave to one goes to any agent on the list. The same happens when you press **Back to To do**.

**Work from GitHub.** An issue or a failed check can go to a cloud agent: its text goes along as a quote. A follow-up on a pull request the hub opened, and a
review of a pull request, stay with the agents on your computers.

**When GitHub is behind.** The provider reads GitHub, so a task waits until GitHub has the hub's latest revision. The task says how far behind it is. Push
first, or press **Start from what GitHub has**. The hub never pushes for this.

## What comes back

Your computer reads the branch with its own git, runs nothing from it, and turns what changed into a change on the revision the cloud agent started from.
It then waits in Approvals. A change from the cloud **always waits for your yes**, also where the board lands reviewed work by itself, unless you
choose otherwise under What happens with their work.

- Files outside the project's own folder of the repository are left out, and the answer says how many.
- Binary files, and text that holds the value of one of this computer's secrets, cannot come back this way: the task says so.
- **The hub does not start a cloud task twice by itself.** Your computer asks the hub right before it starts one, and starts nothing without the answer. A
  task the provider may have had before is started there again only when you ask for it: Back to To do, a fix, a reply or Give it, once each time. It does
  not matter what else put the task back, such as a review, its item or news from GitHub.
- **The answer also looks at what you changed meanwhile.** When you paused the task, stopped the board, turned the agent or the project off, or a rule or the
  Git link says no by then, nothing is started and the task waits in To do.
- **Only a clear no** from the provider before it took the task sends it to another agent. In every other case it needs you: the provider says that it failed, the
  computer was off or silent for 30 minutes, the connection broke, it took more than four hours, or no computer came to fetch the result. Look at its page,
  then press **Bring its result back**.
- **When a review asks for a fix** of what came back, another agent on the list may do that round. With only cloud agents on the list the task needs you, and Back
  to To do sends it out again.
- **Review again** waits for the result too: the answer the task has is an older one.
- **It cannot ask for a folder.** It works on no computer of yours, so a line that asks for one is only noted on the task.
- **Back to To do starts the work over**, so it asks first while the cloud task may still be going on. A reply you send meanwhile waits and goes with the
  result. After you stopped the task, or it failed, the reply waits until you send the task back to work. Mark the task done and the reply is not sent.
- **News from GitHub waits too.** Failed checks and comments about a task that is in the cloud are told once its result is back ([git-work.md](git-work.md)).
  When the checks pass meanwhile, the task stays until its result comes or you cancel it.
- **The rest of a task group** went along with its first task. If you cancel that one, or take a task out of the group, the others need you instead of
  starting again. When nothing was started yet, each goes out with its own words. A reply on one of them waits for the result of the first.
- **A task you took over and handed back** with a correction goes to an agent on your computers: a cloud agent would not get the correction.

## Say no on one computer

In `agent.json`: `"tasks": {"cloud": "off"}`. That computer then starts and fetches nothing, whatever the hub says.

## On a hub for more than one person

A plan runs only the tasks of the person whose computer it is on. An owner can allow more under What happens with their work. Check the plan's terms
first: both providers write their plans for one person's own use.

As with all board work, the board hands tasks only to the owner's own computers. Members cannot yet have the board use their own plan.

## What each provider allows today

Read on 2026-12-22, from the providers' own pages. Commands change between versions, so your computer asks the program itself (`--version`, `--help`) each
time and uses an option only when its help names it.

### Codex

- **Starting one from a script** came with Codex 0.175.0 on 2026-12-09: "Run Cloud tasks from scripts with `codex exec --cloud`, resume existing Cloud threads,
  and stream results as JSON" ([release](https://github.com/openai/codex/releases/tag/rust-v0.175.0), [changelog](https://learn.chatgpt.com/docs/changelog),
  [the change](https://github.com/openai/codex/pull/65586)). Without an environment it finds the project by the folder's GitHub origin.
- **The same release removed** `codex cloud` (start, status, diff, list) and `codex apply`. No command reads a cloud task's changes back, so the hub asks for a
  branch and reads that.
- **No command stops one.** It is an [open request](https://github.com/openai/codex/issues/24777).
- **Sign-in:** the command reuses the saved sign-in. The docs call an API key the usual choice for automation and a ChatGPT sign-in an advanced one, for
  runners you trust ([non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)). An API key has no cloud features
  ([pricing](https://learn.chatgpt.com/docs/pricing)), so here it has to be the ChatGPT sign-in.
- **Usage** comes from the plan's shared allowance ([pricing](https://learn.chatgpt.com/docs/pricing)).
- **Environments** are optional ([cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environments)). The hub can name one per project.
- **Not documented:** whether it pushes a branch at all. The [Codex Cloud page](https://learn.chatgpt.com/docs/cloud) says you review the work, then
  commit it or open a pull request. So a branch may not come by itself; then paste the pull request.
- **Not documented:** whether ending the command here ends the cloud task. The hub takes it that the task goes on, so stop it on its page.
- **Terms, not settled:** the [terms of use](https://openai.com/policies/row-terms-of-use/) do not allow "automatically or programmatically" extracting data or
  output, while the documentation offers this command for scripts. We found nothing that says which of the two counts for work like this. The
  hub uses only the documented command and git. **Read the terms; whether you turn it on is your decision.** They also bar sharing an account and
  getting round limits.

### Claude Code

- **Cloud sessions** come with Pro, Max, Ultra, Team and Enterprise seats and count toward the plan's limits
  ([Claude Code on the web](https://code.claude.com/docs/en/claude-code-on-the-web)).
- **On Anthropic's own machines, a program may not start one.** `claude --cloud "task"` is for a person at a terminal: with `-p`, Claude Code "rejects `--cloud`
  with a task description" ([headless](https://code.claude.com/docs/en/headless)). The hub does not pretend to be a person at a terminal, so this one is
  handed over by hand.
- **On machines of your own it may.** `claude -p "task" --environment <pool>` starts a session on a self-hosted environment. The hub does not use this: it
  needs such an environment set up first.
- **The filled-in link** is documented for that: `claude.ai/code?prompt=…&repositories=owner/repo` ([web quickstart](https://code.claude.com/docs/en/web-quickstart)).
- **No command for a program** reads a session's state or result, or stops it. `claude --teleport` loads a session and its branch into a terminal, with a person
  there. The session pushes a branch, and you create the pull request on its page.
- **Terms:** plan limits "assume ordinary, individual usage", and others may not hold or pass on a Claude sign-in
  ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)).
- **Another way, not built:** a [routine](https://code.claude.com/docs/en/routines.md) can be started over an API with a token of its own. It is a research preview
  and needs one saved routine per repository.

## For scripts and developers

Portal: `cloud_agents_get`, `cloud_agents_set`, `cloud_project_set`, `cloud_look_again`, `cloud_give`, `cloud_result`, `cloud_stop`. Computers:
`cloud_agents_report`, `cloud_report`. Code: `hubstore/cloud_agents.py`, `client/aihubclient/cloud_agents.py`, `static/js/cloud-agents.js`. Tests:
`hub_tests/cloud_agents_cases.py`, `client/tests/test_cloud_agents.py`, `portal_tests/cloud_agents_test.js`, all with stand-ins.
