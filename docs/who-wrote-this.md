# Who wrote this line, and why (hub 1.293.0)

Several agents and people write the same files. Every save keeps what was asked and what it did, so the hub can say for each line of a text file which save
last wrote it.

## Who wrote this

Open a text file in a project's **Files**, in the file explorer on Projects, or from a search. Press **Who wrote this** above it. A margin shows, for each
run of lines, who saved it and how long ago. Press a line and a card says:

- what was asked, and what the save says it did;
- who saved it, with which agent and model, when, and the name of the revision if it has one;
- **See the change**: what that revision did to this file; **Open revision**; **Open the task**, when the work came from the board.

With the keyboard: Up and Down go through the lines, Enter opens the card, Escape closes it. Press the button again for the ordinary view.
Markdown and tables show their source here.

A few things worth knowing:

- The hub goes back 200 versions of a file, or about three seconds. Lines older than that are marked **Older**.
- Spaces at the end of a line count as a change. How a line ends (LF or CRLF) does not.
- A file that was deleted and made again starts anew.
- Where old versions were thinned out, the card names the revisions a line may also have come with.
- Files over 1 MB, files stored in parts and files that are not text are left out.

## Ask for a change here

Select a few lines in a text file and press **Ask for a change** in the small bar, or press it in Who wrote this and then press the first line and the last.
Write what should change and press **Keep note**. Notes on several files gather under **3 notes** above the file and stay in your browser until you send them.
**Make a task** fills in the board's Add box with the project, the files, the lines and what stands there now. Nothing goes out before you press **Add**.
Notes on two projects become two tasks.

## A file that was moved

Lines that came with a move count from the move. The card then says "The file was moved here" and names the old path: press it for the versions before.

## Tick a box

In the rendered view of a Markdown file, a box such as `- [ ] Buy milk` can be pressed when you look at the latest revision and your saves go straight in. A few
presses in a row are one save, "Ticked in the portal: Buy milk". It is a save like any other: it is in the history, and a project that deploys by itself
deploys it. **Undo** in the message puts the boxes back with another save. If somebody else changed the same line meanwhile, nothing is saved and the box
goes back.

## For agents

`line_history(project_id, path, start_line, line_count, revision)` answers in a few lines which revision wrote which lines and what was asked. It is worth a
call before changing lines whose reason is not clear.

## Who may see it

Whoever may read the file. The words of prompts and summaries are those the project's history shows, with passwords and keys masked.

## Where the code is

`hubstore/file_lines.py` (`file_lines`, `line_history`; it stores nothing), `static/js/who-wrote.js`, `static/js/file-notes.js`, `static/js/md-ticks.js`. Tests:
`hub_tests/file_lines_cases.py`, `portal_tests/who_wrote_test.js`, `who_wrote_live.js`.
