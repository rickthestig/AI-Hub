# Reviewing changes

Hub 1.243.0. Wherever you read a change, the hub puts its files in an order that reads as a story, remembers what you have read, and takes notes
on a line to the agent that made it. Rules decide the order: file names, imports and the size of a change. No model is used.

You meet it in these places:

- the page of a decision (Home, Needs your attention) and **Show changes** in Settings, Approvals;
- **Changes** in a project's History, and Compare with the latest;
- a board task: **Read what it changed, and write notes on lines**;
- on a hub for more than one person, a maintainer's own page, for the changes that wait for their yes (to read and mark, without notes).

## The order

| Part | What stands there |
| --- | --- |
| Start here | What the other changed files use, and the largest changes |
| What builds on it | Files that import a changed file, nearest first |
| Also changed | Small changes that nothing else here uses |
| Settings, data and pictures | Configuration, data and media |
| Tests | After the files they test |
| Documents | Texts and guides |
| Folded | Lock files, generated files, files that only moved, and changes of white space alone |

Each file says in a few words why it stands there, such as "uses core.py". Imports are read in Python, JavaScript and TypeScript.

- **Folded files open like any other.** They are not counted as read or unread. A file is taken for a lock file or a generated file by its name
  alone, never by what it says about itself. In languages where indentation means something, a changed indentation is not white space alone.
- **By name** goes back to one plain list. The choice follows your account.
- A moved file stands once, under its new place, compared with its old one.
- In a very large change the hub looks into files for about two seconds. The rest are placed by name, and the page says how many.

## Read and unread

Tick **Read** on a file. The mark is yours alone and is there on your phone and your computer. When a newer version of that file arrives it says
**Changed since you read it**; files that stayed the same stay read. A board task, a repair, or the change an author sends after your notes counts
as the same change.

Keys: `n` next unread file, `p` previous unread file, `r` mark the open file as read and go on. They can be turned off with the other single keys
(Settings menu, Keyboard shortcuts).

## Notes on a line

1. Press a line, or select a few. With the keyboard: arrow keys, then Enter. **One line more above** and **below** widen it.
2. Write the note and press **Keep note**. It is a draft that only you see. It is still there tomorrow, and on your other devices.
3. Press **Send**. All notes for one agent go as one message, each with its file, its line and the lines around it.

Who gets them:

- A proposed change that waits for a yes: its author, as [Request changes](decision-inbox.md). The change keeps waiting.
- The work of a board task: its agent, as your reply on the task. While that version still waits for a yes or no, the agent starts on your notes
  only once it is declined. The hub says so and asks whether to decline it now; it never does so by itself.
- A save by a person, or by a computer outside the board: nobody waits for an answer. The page says so and offers to start a board task from the
  notes, which follows the board's own rules.

In a newer version a draft stays with its line when the line moved. If the line is gone, the note says so and keeps the lines it was written on.
A note you sent shows what became of its place after the agent's next version: the same as before, changed (with what it reads now), or gone.

If you approve or decline a change while you have notes on it that you did not send, the hub asks first, so you can go back and send them. If you go
on, your notes are not lost: they show on the next change the same author proposes in that project, with the name of the change you wrote them on.
You can send, change or delete them there.

A message holds 4,000 characters. When your notes are longer, the hub offers to send the first ones that fit. A note is up to 2,000 characters on
up to 40 lines.

Marks are kept for 90 days, sent notes for 90 days after they went, and drafts for a year after you last changed them. They go with the project or
the person, are in their exports, and a legal hold keeps the notes.

## Name a revision

In a project's History, press **Name** beside a revision and give it a short label, such as "sent to my professor". The name shows in History and in
the title of a comparison, search finds it, and pruning never removes that revision, by hand or weekly. An empty name takes it away. Two revisions
of a project cannot have the same name.

## Take one revision back out

**Changes** of a single revision has **Take this revision back out**: only what that save changed goes, as a change you say yes to, and later saves stay
([Take one task's work back out](take-work-back-out.md), hub 1.271.0).

A change that adds packages can have each one looked up first, with one line in plain words beside the change ([New packages](new-packages.md), hub 1.272.0; off until switched on).

## Look at more than text

In a project's Files tab, the file explorer and search results:

- **CSV and TSV** show as a table. Press a heading to sort, once more for the other way, a third time for the order of the file. **Raw text** is one
  press away. A file over 2 MB shows its first 1,000 lines at once and reads more when asked; sorting then covers what was read, and says so. The
  limit is 25 MB.
- **Jupyter notebooks** (up to 10 MB) show their text, code, pictures and text results, to read only. Nothing in them runs. Results that are web
  pages, scripts or interactive parts are named and left out.
- **Word, Excel and PowerPoint files** open to read: [the guide](office-files.md).
- **PDFs** are offered as a download. The hub does not open them in its pages: a PDF from a project can hold scripts and forms, and browsers do not
  show one inside the locked frame that would keep it apart from the hub.

## Operations

Portal: `review_guide`, `review_file`, `review_mark`, `review_note_save`, `review_note_delete`, `review_drafts`, `review_notes_send`,
`revision_name_set`. Auditors and security admins read, mark and keep notes of their own, in projects they may read, and in any change that still
waits in Approvals; security admins may also send notes to the author of a proposed change, as
with Request changes. Notes to a board task and names of revisions are the owners'. On a person's own page: `me_review_guide`, `me_review_file` and
`me_review_mark`, for what waits for their yes. Code: `hubstore/review_guide.py`, `hubstore/review_notes.py`, `hubstore/revision_names.py`,
`static/js/guided-review.js`, `static/js/file-views.js`; tests: `hub_tests/guided_review_cases.py`.
