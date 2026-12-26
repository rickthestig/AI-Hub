# Take one task's work back out

*Hub 1.271.0. Nothing to update on the computers.*

A finished task turns out to be wrong, but good work was saved after it. Restoring a revision would take that away too. **Take this work back out** removes only what the one task changed.

## Where

- **A finished task:** open it on the Board, or in Done and in Review once it saved something, and press **Take this work back out**. The Work Log's page of the task has the same button.
- **A whole item:** open the item. It takes the work of all its tasks out.
- **A save without a task:** in the project's History press **Changes** on that revision, then **Take this revision back out**.

An owner of the hub can do this. No agent can.

## What you see first

- **What goes:** each file with its lines. A file the task added is removed, one it deleted comes back, one it renamed gets its old name back.
- **What stays:** everything saved after it, also in the same files.
- **Later tasks that changed the same files.** They may need what goes, so read the change with them in mind.
- **What other projects use** of these files, when the hub knows it ([impact map](impact-map.md)).

## When later work stands on the same lines

The hub shows both texts, how it is now and how it was before, and who changed it later. Choose for each file:

- **Leave this file as it is.** The rest is still taken out.
- **Take the old lines back all the same.** What came later on those lines goes too. Other places in the file stay.
- **Let an agent do this file.** It becomes a task on the board, with both texts in it. It waits its turn and is reviewed like any other task.

Lines that somebody only moved go from where they stand now, and a file that somebody renamed is found under its new name.
What was deleted later stays deleted. A file that was moved and changed so much that it can't be recognized is left alone, and the window says so.

## Then you get a change, not a save

**Make the change** makes a proposed change called "Take back out: ...". It waits in Approvals, opens at once, and the project's checks hold for it. Nothing in the project is different until you say yes.
If the project moved on since you looked and it looks different now, nothing is made and you see the new look.

After your yes the task shows **Taken back out in revision 57**. It stays in Done, and its history says so too.

**Put it back** on the task brings the work back the same way, on top of everything saved since.

## What it can't do

- What is deployed already, data in a database and messages that were sent are not taken back. After your yes the project deploys as after any other save.
- It can only take out saves it knows. A task whose agent saved by itself, outside its run, may have none: open the revision in History instead. For an item, tasks without a known save are named.
- When the revision before a save was thinned out, the hub no longer knows what that save changed.
- At most 500 files at once.
- Files keep their content, not whether they may be run as a program: the hub does not store that.
- What the hub writes itself, its part of the start page and a README it refreshes, is left alone.
