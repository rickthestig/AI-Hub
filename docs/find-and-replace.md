# Find anything, replace everywhere

Hub 1.300.0.

## Open a file by its name

Press Ctrl and K (Cmd and K on a Mac), or **Jump to**, and type part of the name. Every project you may read is looked through, pictures and other files that are no text too.

- Words in any order work: `layo che` finds `layout_check.py`. So do letters in order, from three on: `lyck`.
- The files of the project you have open come first.
- `board.js:120` opens the file at line 120.

Pages, actions and settings are found by everyday words as well, in any order ("dark mode", "log out", "add computer"), and with one wrong letter in a word of five or more when nothing else fits (since 1.307.0). They stand above files, unless you typed a file's or a project's exact name. **Find a setting** looks the same way.

With nothing typed, Jump to starts with **Recently opened**: the last eight files, tasks, projects, conversations, canvases and pages you opened in this browser. **Clear this list** at its end empties it. The list stays in the browser, for your account. What is gone, or no longer yours to read, drops out.

## Narrow a search

On **Projects**, type in the search box and press **More filters**:

- **Project**: only what belongs to it. Skills and hub-wide memories belong to none.
- **Exact words**: the text as you typed it, with punctuation, also inside longer words. A file found this way opens at the line.
- **Kind of file**: code, web pages and styles, documents, or data and settings. Only files are searched then.
- **Changed since**: yesterday, 7 days, 30 days or a year.

The search is part of the page's address, so a reload and Back keep it. **Keep this search** gives it a name; kept searches wait under the empty box and in Jump to, with your account when its choices are synced. The last five searches are there as well, with **Clear**.

A search that reads the files themselves stops after six seconds and says how far it came. Pick a project to see the rest.

## Look inside one project's files

Open a project, **Files**, and type in the box over the folders. It filters names, as before. Press **In the files**, or Enter, to look for the same text inside them.

- You see each line that has it, by file. Press a line and the file opens there.
- **Match case** and **Whole words** narrow it. In a folder, only that folder is searched.
- Files that are no text, private ones (keys, databases) and those over 1 MB are not looked at. The line above the results says how many.
- At most 1,000 lines are listed. Type more of the text, or open a folder first, to see the rest.

## Replace

1. Press **Replace** above the results and type the new text. Each line shows how it will be. An empty box takes the text out, after one question.
2. Take the tick off a place, a file or all of them to leave it as it is.
3. The filled button says how many places in how many files. Press it once: it is one save.

Nothing is saved when somebody saved the project meanwhile. Press **Look again** and see the places as they are. **Undo** is a save too, and keeps what others saved after yours. Where changes to the project wait for review, the button sends one change to Approvals instead.

Files that somebody has locked are listed and left out, and so is the part of the start page the hub writes itself. It is always exact text: there are no patterns.

## Where the code is

- `hubstore/find_files.py`: names, exact text, the edits of a replacement, the search with filters, what was opened last. It only reads and keeps nothing. `hubweb/find_file_ops.py`: who may ask.
- `static/js/find-names.js`, `static/js/search-narrow.js`, `static/js/find-replace.js`; `static/ui/command-palette.js` draws Jump to. `static/js/word-match.js` matches words for it and for Find a setting; its list WM_SAID holds what people call each place.
- A replacement is saved by `patch_files` or `propose_change`, so locks, secret checks, review and deploys work as for any save.
- Tests: `hub_tests/find_files_cases.py`, `portal_tests/find_test.js`, `find_pass` in `portal_tests/layout_check.py`.
