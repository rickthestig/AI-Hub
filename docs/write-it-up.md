# Write it up (hub 1.297.0)

Turn a project's real history into words you can use elsewhere: **Lines for a CV**, **A page for a portfolio**, **A status update**, **A handover**, or **Talk
about it**, the questions somebody would ask with answers you can stand behind.

## How to use it

1. Open the project, then **Tools**, **Write it up**. Jump to finds it too, for example with "cv" or "handover".
2. Choose what it should be, for whom (if you like), how long, and from when. A status update starts with the last 30 days.
3. Look at **The facts**. The hub finds them without a model: what the project is, revisions somebody named, finished board tasks, what saves say they did,
   decisions, size and languages, the time it took, and how many saves name an AI agent. Untick what should stay out. The fact about agents always goes along,
   so that the text can be honest about their part.
4. Choose who writes and press **Write**. The list says for each writer whether it stays on your computer or uses your plan. Nothing is written before that press.

**Copy for any chat** gives the facts and the rules as one text, to paste into a chat of your choice. **Download the facts** gives them alone.

## The draft

Each sentence has the numbers of its facts; press one to see the fact. A sentence that names no fact is marked, so check it. **Edit** changes the words.
**Copy**, **Download** and **Save in the project** leave the numbers out. Saving puts it in `docs/write-ups/`, as an ordinary save that whoever reads the
project can read, and that deploys if the project deploys by itself.

Your last ten drafts for a project are listed under the facts. They are yours alone and go with the hub's retention times, so save the ones you want to keep.

## What stays in the hub

- A text that looks like it holds a secret is left out, and the page says how many.
- Names of computers and people, web addresses, e-mail addresses and home folders are taken out of the facts. A name that is an ordinary word, such as "laptop" or "will",
  stays, so read the facts before you send them.
- A save that was undone (Undo in the portal, a restore of the whole project, Take this back out) does not count as built.
- Of the files, only the README and the start page are read. The others are counted, without private ones.
- The project's rules on where work may go hold for writers too.

A project with a long history: for a CV, a portfolio page and the questions, thirty saves are picked from all over its time; for a status update and a
handover, the newest thirty.

Only the hub's owners can use it, each with drafts of their own.

## Where the code is

`hubstore/write_ups.py`, `hubstore/write_ups_store.py` (table `write_ups`), `hubweb/write_ops.py`, `static/js/write-up.js`. The writer is a text run, as in
[Ask the hub](ask-the-hub.md). Tests: `hub_tests/write_ups_cases.py`, `portal_tests/write_up_test.js`, `write_up_live.js`.
