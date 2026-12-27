# Undo on a computer

*Hub 1.266.0 and client aihub-1.98.0. On from the start: update the computers, nothing else to install.*

The hub keeps what was saved. Work between two saves is only on the computer, and an agent can wipe it. So before an agent works in a hub folder, the
computer keeps a copy of that moment. If something goes missing, pick the time and get the files back.

## In the portal

- **In a project:** press **Tools**, then **Undo on a computer**. Pick the computer and how it was.
  - **Bring back into a folder beside it** makes a new folder next to the project's own, with `-undo-` and the time in its name. Nothing there is changed.
  - **Bring back in place** asks the computer first how many files would change. You see the numbers and say yes or no. If files change in between, nothing happens and you look again.
- **In Computers:** a computer's **Details** say how many moments it keeps, how large they are and since when. There you turn it off or on, and delete its moments.
- **On a hub for several people** each person has the same for their own computers on their own page. Owners see every computer.

A new moment is in the list within about a minute (client aihub-1.106.0; before that up to ten minutes).

The receiver has to run on that computer (`aihub.py install agent`). When the computer is off, the page says that the request waits. You can take it back. After 7 days it is dropped; a count, or a yes to bring files back in place, after an hour.

## On the computer

In the project's folder:

```
aihub.py undo                  the moments, and what changed since each
aihub.py undo show 14          which files differ from moment 14
aihub.py undo 14               bring them back here, after a question
aihub.py undo 14 notes.md      only this file or folder
aihub.py undo 14 --beside      into a new folder beside this one
aihub.py undo 14 --exact       also remove files made since
```

If the whole folder is gone: `aihub.py undo 14 --folder PATH`, then connect it to its project again with `aihub.py init PROJECT_ID` and `aihub.py sync`.

## What you can count on

- The folder is kept as it is before anything is brought back. So an undo can be undone: it is one more moment in the list.
- Only files that differ are written. Files made since stay, unless you say `--exact`. That needs a complete moment.
- **The next save from that folder sends the files you brought back to the hub**, also over work that others saved and that was fetched since then. The hub keeps its revisions, so that work can be had back too.
- Nothing is written through a link or outside the folder. What could not be kept a moment ago is never written over: it stays, and the answer says so.

## When a moment is kept

- When you send Claude Code or OpenCode a prompt. For Codex after each turn, and with the Agent Kit also before it.
- During a long turn, at most every two minutes.
- Before a pull, a sync, an action, a handoff that runs by itself, or an answer that goes on in a session there.

Nothing changed since the last one: no new moment, the last one says until when it still held. An agent waits two seconds at most. The rest of a very large folder is copied beside it. A file the agent changed before its turn came can't be kept as it was, and the moment then says **not complete**. Such a file is not brought back from that moment: look at the one before. A file the agent deleted before its turn does come back, in the last version that was kept, and the answer says so.

## What is kept, and where

- Every file in the folder, also those `.gitignore` leaves out, and `.env`. A link is kept as a link.
- Not `.git`, `.aihub`, `.ssh`, `.aws`, `.gnupg`, `node_modules`, virtual environments, caches, nor `dist`, `build`, `target`, `bin` and `obj` where a build file beside them says that a tool writes them.
- A file over 20 MB is only named.
- The copies are on that computer alone, in the folder `undo` beside the client's configuration (`~/.config/ai-hub/undo`), readable by its user only. They are never sent to the hub and never part of a save. **The hub hears the project, the times, how many files and how large.** It gets no name of a file or folder, and nothing of a project that computer's key may not read.
- 7 days and 2 GB for the whole computer. The oldest moments go first, each project's newest last. With less than 5 GB or 5 percent of the disk free nothing is kept, and the portal says so. On a large disk 20 GB free is always enough. The 7 days also hold while undo is off or the disk is nearly full: the receiver looks once an hour.

## Turn it off, or change it

In the portal as above, or on the computer: `aihub.py undo off`, `aihub.py undo on --days 3 --gb 1`, `aihub.py undo clear`. In its `agent.json`: `"undo": false`, or `"undo": {"days": 3, "gb": 1}`.

`"undo_remote": false` there makes that computer refuse every undo request from the hub. No agent and no key can make such a request, only a signed-in person.

## What it does not do

It brings files back, not a database, a container or something that was pushed. It keeps folders that belong to a hub project, and no others. A program that writes a file while it is copied may leave a torn copy: `undo show` says so.

For scripts: `local_undo`, `local_undo_ask`, `local_undo_cancel` (portal, owners) and the same with `me_` for a person's own computers. Code: `hubstore/local_undo.py`,
`client/aihubclient/undo.py` and `undo_back.py`; tests: `hub_tests/local_undo_cases.py`, `client/tests/test_undo.py`.
