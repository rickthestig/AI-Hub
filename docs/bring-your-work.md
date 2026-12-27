# Bring your work over (hub 1.331.0)

A Notion or Trello export, a spreadsheet or a pasted list becomes [quick notes](quick-notes.md) and paused [tasks](agent-board.md). You pick what comes in, and one press takes all of
it out again.

## Where it is

**New** on Home, then **Bring your work over**. Jump to finds it too, for example with "import", "notion" or "trello". To bring in the rules and chats your agents
should know, use [Bring in](bring-in.md) on Memories.

## 1. Choose

Choose a file, drop it on the pop-up, or paste.

| From | How to get it | What comes in |
|---|---|---|
| **Notion** | Export, **Markdown & CSV**, with subpages. Choose the `.zip` as it is | Pages as notes. The rows of a database as tasks, with their page |
| **Trello** | The board's menu, **Print, export and share**, **Export as JSON** | Cards as tasks, list by list, with description, due date, labels, checklists, comments and links |
| **Excel, Google Sheets, Numbers** | Save as or download **CSV**, or copy the cells and paste them | A task for each row. The other columns stand in its text |
| **A list** | Paste it, or choose a `.txt` file | A task for each line. Lines set in under one belong to it |
| **A text or a `.md` file** | Choose it, or paste it | One note |

## 2. Pick

Everything stands there with its words, in the groups it had. For each group you choose **Paused tasks** or **Quick notes**. For a table you can choose which column is the
title, and say whether its first row holds the names of the columns. **Which project is it for?** holds for all of it and may stay open.

All is ticked but for what says why not:

| It says | What to do |
|---|---|
| Done there, Archived there | Nothing, unless you want it anyway |
| You brought this in on ... | It is here already. Ticked, it comes in once more |
| You brought this in on ..., with other words | It was changed there since. Ticked, the new one comes in beside the old one |
| Read it well, it may hold planted instructions | Somebody may have hidden orders for an agent in it ([why](planted-instructions.md)) |
| Too long for a task | Bring it in as a note: a long text becomes several, up to ten |

The button says exactly what it makes. Nothing is made before you press it.

## 3. Brought in

Each task is **paused**. No agent starts on one or is even shown it, and it uses nothing of your plan, until you open it on the board and press **Resume**. On a hub for
several people only the owners see it until then. Notes wait under Quick notes until
you sort them.

**Undo all of it** takes the whole import out again. Later you find it under **Brought in before**, with no time limit. What you changed, sorted or resumed since stays, and you are
told which.

Lost the connection halfway? **Go on** makes the rest. Nothing is made twice, also when you bring the same file in again next month.

## What leaves your browser

- The file is read in your browser and is never sent.
- The things on the page go to the hub to be compared with what you brought in before. Nothing of that is kept.
- Only what you tick is made. What looks like a password or a key is replaced by `[redacted]` before anything goes to the hub, and you see that on the page.
- What was in the file may have been written by others. An agent that gets such a task is told so.

## Limits

- One import makes up to 500 things. For more, bring the file in again: what is there already is left out. You can have 2,000 quick notes.
- A file may have 50 MB and unpack to 200 MB. Pictures and other attachments stay where they are; it says how many.
- Trello puts the newest 1,000 events in an export, so older comments may be missing.
- A Notion export as HTML or PDF, and `.xlsx` files, are not read.
- Only the hub's owners can use it, each with notes of their own.

## Where the code is

`static/js/bring-work-read.js` (reads the files), `static/js/bring-work.js` (the pop-up), `hubstore/bring_work.py` (tables `brought` and `brought_rows`), `hubweb/bring_work_ops.py`. Tests:
`hub_tests/bring_work_cases.py`, `portal_tests/bring_work_test.js`.
