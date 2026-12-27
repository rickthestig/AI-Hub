# The bin for deleted projects (hub 1.328.0)

A project you delete goes to the bin and stays there for 30 days. Until then you can bring it back with everything it had.

## Delete, and take it back

1. Open the project, **Settings**, **Delete project**, and type its name.
2. The message has **Undo**. Within an hour the project comes back exactly as it was.
3. Later: **Projects**, **More**, **Bin**. Each project says when and by whom it was deleted, how many days are left and what it holds. Press **Bring back**.

The hub's owners see the bin. On a hub for more than one person, nobody else can open it, bring a project back or remove one.

## While it is in the bin

- The project is gone everywhere else: from the lists, search, the board, Home, and for every agent and computer. A computer that still has its folder is told "Project not found". Nothing on that computer is deleted.
- Nothing runs for it. Work that waited is taken back; an agent that is in the middle of something finishes, and its save is refused.
- Share links, progress pages, pages online, addresses for work from outside and the Git link do not work. A [page online](put-it-online.md) comes back taken down, and an owner puts it back.
- Its files still take their room on the hub's disk. The bin shows how much.

## What comes back

Files with the whole history, the description, memories, the board, decisions, notes, settings, limits, rules, members, the computers that hold it, share links and the Git link.
Two things depend on how long it was gone:

- **After more than an hour it comes back paused**, so that nothing starts on its own weeks later. The message names what is off: board work, merges and deploys, routines, scheduled tests, event rules, the project lead. Look under [Runs by itself](runs-by-itself.md) and switch on what you still want.
- **What is gone meanwhile stays out**: a computer whose key was removed, a person who left, a deploy nobody waits for any more.

If another project has the name by now, "(restored)" is put behind it.

## Gone for good

- **By itself** after 30 days.
- **Remove for good** in the bin, one project or all of them. The hub asks once, and asks you to sign in again when your sign-in is not fresh.
- **Settings**, **Data**, **Delete project** still deletes at once, bin or not. Use it when somebody asked for their data to be deleted. It shows projects in the bin too.

The stored files that nothing else uses go in the same moment. The audit log keeps that a project was deleted, brought back or removed, and by whom.

## Legal hold, retention and backups

- A project under a [legal hold](security-overview.md) can't be deleted. One that is already in the bin can be put under a hold: it then stays there past the 30 days, and nobody can remove it. You can still bring it back.
- Deleting a person's data also takes what is theirs out of the projects in the bin.
- [Full backups](full-backups.md) hold the bin. A backup made before the project was removed still has it, for as long as you keep that backup.
- To get back a project that has left the bin, restore it from a backup.

## For agents and scripts

`project_delete` takes `bin=true`; without it the project is deleted at once. `project_bin_list`, `project_bin_back` and `project_bin_remove` are for the hub's owners in the portal. Agents have none of them.

The code is hubstore/project_bin.py and static/js/project-bin.js; tests in hub_tests/project_bin_cases.py and portal_tests/project_bin_test.js. A test there goes
through every table that names a project, so a new feature's rows are kept too, or the test says which table needs a word.
