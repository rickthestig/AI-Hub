# Copy a project (hub 1.255.0)

Try another way without touching what you have, start next year's course from this year's, or give a client their own version. **Copy this project** stands
beside *Edit name and description* on the project's page and in its **Settings** tab.

## Make one

1. Press **Copy this project**. Give the copy a name, or keep "Thesis (copy)".
2. Pick the revision. The latest is chosen, or the one you are looking at. A revision that was pruned has no files left and can't be copied.
3. *Its memories* is ticked when there are some. Take the tick away to leave them out.
4. Read the two short lists: what comes along, and what starts empty or off. Press **Copy**.

The copy opens. Under its title stands where it is from: "A copy of Thesis, revision 41. Changes here do not go back by themselves." **Undo** in the message
takes it away again. That works for an hour, as long as the copy is as it was made. A save, a memory an agent kept, a decision, a task, a lock, another name or
a limit you changed there is work, and Undo then leaves the copy where it is.

**Cancel** while the copy is being made closes the box and leaves you where you are. If the copy was made all the same, a message says so, with Undo.

## What comes along

- The files of that revision and the description. The hub stores no file a second time, so a copy takes almost no space.
- How work is done there: the Docker environment, the list of sites it may reach, checks before going live, how board work is checked, the settings of the
  start page and the notes, and its decisions for agents.
- **Every limit.** No cloud services, the computers it may use, caps, budgets and quotas, what may happen by itself (a project that is paused stays paused in
  the copy), changes that wait for review, removals that need your yes, protection, and rules for deploys and secrets that are as strict as the hub's or stricter. So they hold
  in the copy too when the hub's own are loosened later. When one of them can't come along, no copy is made. Caps count for each project, so the copy gets its own, with the same amounts.
- On a hub that protects new projects (Settings, Security, Access settings) the copy is protected, also when the first project is not.
- Its memories, when you ticked them.

## What starts empty or off

- History, the board, conversations, what waits for a yes.
- Computers that hold it, deploys, release safeguards, the Git link, other hubs, share links, progress pages, webhooks.
- Routines, scheduled tests, event rules and everything else that starts by itself.
- What somebody **gave** to that project: tools, folders, approvals, cloud agents, previews on other devices, no file size limit. The copy asks again.
- People and secrets. On a hub for more than one person the copy has no members until you add some. Whoever you add can read what came along, memories too.

A legal hold on the first project does not cover the copy. The audit log names both.

## What it is not

Nothing goes back from the copy, and nothing merges. To bring one change over, open the file in both, or have an agent do it. To carry a project's setup to
another hub, use a [setup package](setup-packages.md). To go back to an older state of the same project, use **Restore this revision** in its History.

## Who may

The hub's owners. A maintainer can't copy a project in this version. Security admins and auditors see where a copy is from when they are a member of both projects.

## For builders

`hubstore/project_copy.py`, `hubweb/copy_ops.py`, `static/js/project-copy.js`. Operations: `project_copy_plan`, `project_copy`, `project_copy_of`. Table:
`project_copies`. A feature that adds a table with a column for a project names it in `PC_COPIED` (the copy gets the row) or in `PC_LEFT` (with the reason).
`hub_tests/project_copy_cases.py` walks the database and fails until it does. The rule: what makes a project stricter goes along, what was given does not.
A table in `PC_LEFT` whose rows the hub writes by itself also goes in `_PC_LOOKED`, or Undo takes such a row for somebody's work.
