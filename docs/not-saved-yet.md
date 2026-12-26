# Not saved yet

*Hub 1.277.0 and client aihub-1.99.0. On from the start: update the computers, nothing else to install.*

What an agent saves at the end of its turn is on the hub. What you changed by hand, or what a save that didn't work left behind, is only on that computer. Each project now shows it, also on your phone, before you go on elsewhere:

> Laptop: 6 changed files not saved since yesterday 18:20, at revision 40 (3 behind)
> Desktop: in step

## Where you see it

- **In a project:** the line **Not saved yet** at the top of Overview. Open it for every computer that has the project's folder.
- **In Computers:** a computer's **Details** list its project folders. There you turn it off or on for that computer.
- **On Home:** one quiet line, only when something has waited for more than a day. Choose another time, or never, under **Not saved yet** in a project.
- **An agent hears it too.** When a task, a handoff or a conversation about the project starts on another of your computers, its text says in one line where unsaved work sits. So does `brief_me`.
- **On a hub for several people** each person sees their own computers on their own page. Owners see every computer. An agent hears only of computers of the person whose computer it runs on.

A computer that is off shows how it was when it was last heard of. A computer with an older client says nothing, and the page says that it needs an update.

## Save it now

Press **Save it now** beside a folder. The hub asks that computer to save, and it does what it does at the end of an agent's turn:

- It fetches what others saved meanwhile, puts both together, and saves as "Saved from the portal". A file changed on both sides waits for a choice on that computer. Nothing is written over.
- The usual checks run: kept secrets, locks, and the checks before a deploy. If the project deploys after a save, it deploys.
- While an agent is in the middle of a turn there, nothing is saved. The page asks whether to save anyway.
- When the computer is off, the request waits until it's back, for 7 days. You can take it back.

The answer stands on the page: saved as revision N, or why not. That reason may name a file, as it does for a save at the end of a turn. There is no button that throws changes away.

Only a signed-in owner can press it, or the person whose computer it is. No agent and no key can.

## What counts

What a save would send. Files that `.gitignore` or `.aihubignore` leaves out don't count, nor do `.env`, keys, `node_modules` and the like. A computer looks when an agent's turn ends, after a save or a pull, and every 30 minutes. It reads only files whose size or time changed, for two seconds at most (a slow git gets five). **Not all looked at** means that the folder is very large: it goes on the next time.

It looks at folders where an agent's hook ran, those in `agent.json`, and those [Undo](undo-on-a-computer.md) keeps moments of. The receiver has to run there (`aihub.py install agent`).

## What the hub hears

For each folder: the project, the revision it stands at, how many files are changed, new and deleted, since when, how many wait for a choice, whether an agent is at work there, and the folder's own name without its path. **No file names.** A computer says nothing of a project its key may not read.

## Turn it off

In the portal under a computer's Details, or on the computer: `aihub.py unsaved off` (`agent.json`: `"report_unsaved": false`). `"remote_save": false` there makes that computer refuse **Save it now**. `aihub.py unsaved` shows what the hub hears.

For scripts: `unsaved_list`, `unsaved_save`, `unsaved_cancel`, `unsaved_switch`, `unsaved_hours_set` (portal, owners) and the first four as `me_unsaved`, `me_unsaved_save`, `me_unsaved_cancel`, `me_unsaved_switch` for a person's own computers. Code: `hubstore/unsaved.py`, `client/aihubclient/unsaved.py`; tests: `hub_tests/unsaved_cases.py`, `client/tests/test_unsaved.py`.
