# Show progress to someone

Hub 1.260.0. A progress page tells someone without an account how work stands: a client, a colleague, a friend. They open a link on any phone, with no sign-in,
and read what you wrote and which steps are done.

**It shows only what you write and which steps are done.** The hub never puts a word of its own on the page. No page exists until an owner makes one, and the
hub sends its address to nobody: that is up to you.

## Make one

1. An owner turns on Settings, Security, Access and API, **Pages people outside can open**. This is the same switch as for [share links](share-links.md).
   It is off on a new hub. Turning it on asks you to sign in again and says how many links and pages open again.
2. Open the project, then its **Settings** tab, **Show progress to someone**. Or take it from the project's **Tools**. Press **Make a page**.
3. Fill in the form:
   - **Title** and **What it is**.
   - **Steps**: tick items and tasks of the board, and write what people outside should read for each. The field starts with the board's words, so read
     them once as a stranger would. You can also add a step of your own, whose state you set by hand, and an open task for a person: choose whether the page says
     "Waits for you" or "Waits for somebody else".
   - Move steps with Up and Down, or drag them.
   - **Where it stands**: a few sentences.
   - **Who it is for**: only the owners of this hub see this.
   - **Ends**: after 30, 90 (first choice) or 365 days, or never.
4. **Look at it** shows exactly what they would get. Nothing is kept yet.
5. **Make the page** asks you to sign in again and gives you the address. **Copy link** gives it again later.

If your words name one of your computers, somebody on this hub or another project, the hub asks: "It says 'server-2', one of your computers." With many of them the last line names the rest. You decide. Words that
look like a password or a key are refused, with the place.

## What they see

- The title, what it is, and the day it last changed.
- **Where it stands**: your newest note with its day. Earlier notes are in a fold under it.
- **5 of 8 steps done**, a bar, and the steps in your order, each with a mark and a word:

| The page says | When |
|---|---|
| Not started | Nobody has begun |
| In progress | An agent was given it, or one of an item's tasks |
| Waits for you, or for somebody else | A task for a person is open, with its date if it has one |
| Done | It is done, with the day |

Work that fails, is in review or needs you is still **In progress** there. Once a step has shown as started, it does not go back to Not started. A step that is cancelled,
removed or moved to another project leaves the page and the count, and your list says so.

**Updated** is the day you last changed something, or the day a step's work went out or was done. Everything is days, never hours. The page is worked out at most once a minute, but a change you make shows at once.

## Keep it up to date

States follow the board by themselves. Words don't: a new title on the board, a new item or an agent's note never gets on the page. In the project's Settings tab you can:

- **Write a note**, change an earlier one or take it away. What you began to write stays while you press other buttons there.
- **Change** the words, the steps and their order. If the board has new items since, a line there offers to add some.
- See how often the page was opened and when last. The hub keeps no address and no browser. A visit while the hub is busy saving is counted with the next one.
- See when the page has not changed for 30 days.

## Stop it

- **Turn off** stops it at once. **Turn on** brings it back.
- **New address** stops the old address for good and gives you another.
- **Remove** deletes the page with its steps and notes.
- It stops by itself on its end date, when the project is deleted, and while Pages people outside can open is off. The project being archived does not stop it: finished
  work is worth showing, and your list says so.

## Who may

| | Owners | Security admins | Auditors |
|---|---|---|---|
| Make, change, write a note, new address, copy the address | yes | no | no |
| Turn off, remove | yes | yes | no |
| See that there is a page: its title, until when and how often it was opened | yes | yes | yes |
| See who it is for, and its words in an export of the project | yes | no | no |

It is the same on a hub for one person and for a team. No key and no agent can read or change a page. The hub asks you to sign in again when you make a page, take a new address,
turn a page on, add a step, set another end, or turn on Pages people outside can open: that opens every page again that was not turned off by itself and has not ended.

## What is never on it

Files, saves and their summaries; titles, details, notes and results from the board; the words of a task for a person; agents, models, computers and people, or how many; costs; errors
and failed checks; memories, decisions, secrets, share links and previews; the project's name unless you write it, and anything of another project.

## Worth knowing

- **Anyone who has the address can read the page,** and a link gets passed on. The hub can't tell who opened it. That is why it ends after 90 days unless you choose otherwise.
- Behind your proxy the address looks like `https://<your hub>/ai/remote/progress/prg_…`. A hub that only your own network reaches can't be opened from outside.
- The proxies this hub ships need no change. One that writes a request log writes the address down there too, as it does a share link's.
- The page has no script, loads nothing and takes nothing in. An address you write in a note stays text.
- At most 10 pages for a project and 50 on a hub, 40 steps and 50 notes on a page.
- A copy of the project has no pages. An owner's export of the project holds their words, never their addresses. One that a security admin makes leaves the words out and says how many there are.
