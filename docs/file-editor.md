# Code editor in the portal (hub 1.133.0)

People can change a project's text files right in the portal: in a project's file list and in the hub's file explorer, a file has an
**Edit** button next to Download, and the folder you are in has **New file**. The editor shows line numbers and colours the code where
the portal's highlighter knows the language. Before anything is saved it shows a diff against the newest revision. Saves follow the same
rules as an agent's save. Code: [`static/js/file-editor.js`](../static/js/file-editor.js), [`hubstore/file_edit.py`](../hubstore/file_edit.py);
tests: [`hub_tests/file_edit_cases.py`](../hub_tests/file_edit_cases.py), `portal_tests/file_editor_test.js`.
No new package; it works in a phone's browser.

## Who sees Edit

The portal asks the hub first (`file_edit_access`, a read that changes nothing). Edit and New file show only when a save from you would
be allowed: the portal owner always; on a hub for more than one person, a project member or maintainer, never a viewer; a read-only key
never. If access changes while the editor is open, the text turns read-only and the editor says why. Archived projects open read-only.
Every rule is checked again by the save itself: guard, roles, removal and secret checks, checks before going live, and audit.

Not edited here: images, files stored in parts, binary files and files over 1 MiB. Change those from a computer.

## Editing

- **Highlighting** for files up to 100,000 characters in the languages `highlight.js` knows. Past 20,000 characters the colours catch up
  a quarter of a second after you stop typing. Longer files open as plain text.
- **Tab** and **Shift+Tab** indent and outdent the line or the selected lines, with the file's own indentation (a tab, or 2, 3, 4 or 8
  spaces, worked out from the file). **Enter** keeps the line's indentation. **Esc** once lets Tab move to the next button (for keyboard
  users); a second Esc closes. **Ctrl+S** (Cmd+S on a Mac) opens the review.
- **Line endings** are kept. A Windows file is saved with Windows line endings. A file that mixes them is saved with the most common one,
  and the editor says so first.
- Undo and redo are the browser's own (Ctrl+Z, Ctrl+Y).

## A better editor (hub 1.304.0)

- **Edit opens where you were.** The search hit you came for, the line at the top of the preview, or, in **Who wrote this**, the line whose card you opened
  (**Edit from here**). In drawn Markdown the line is found by its words. A preview that was not scrolled opens at the first line.
- **Find** (Ctrl+F, Cmd+F on a Mac) opens a bar: Enter goes to the next match and Shift+Enter to the one before, **Aa** matches capital letters, **Word** finds whole
  words only. **Replace** changes this match or all of them, and Ctrl+Z takes it back. **Go to line** is there too (Ctrl+G). Esc closes the bar, not the editor.
- **Wrap** breaks long lines on the screen, never in the file. It is on for Markdown and plain text, and for every file on a narrow screen; what you choose is
  remembered, for text and for code apart. While it is on, line numbers and colours step aside; the line you are on still shows at the bottom.
- **Markdown.** **Preview** shows the page as it will look, beside the text when there is room and in its place when there is not. **Format** has bold, italic, link,
  picture, indent and outdent; the keys are Ctrl+B, Ctrl+I and Ctrl+K. Enter goes on with a list or a quote and an empty item ends it. Tab moves an item in, Shift+Tab out.
- **Pictures.** Paste or drop one into a Markdown file, or press **Format**, **Picture**. Its link goes into the text, and the picture is saved beside the file in the same
  save. Nothing is sent before you press Save, and a picture whose link you took out again is left out. Up to 10 MB each. Where your changes wait for review a picture
  cannot go along: upload it under Files first.
- **What you typed is kept** in this browser, for your account, this hub and this file, for 30 days. After a reload or a closed tab, Edit brings it back with **Start
  fresh** beside it. A new file you never saved is under **Go on with** in Jump to, and New file offers its name. The copy goes after a save and when you discard your
  changes. Pictures are not part of it. On a computer you share, discard what you do not want to leave there.
- **You and somebody else changed the same lines.** Both texts stand side by side, place by place: **Mine**, **Theirs** or **Both** (theirs first). What only one of you
  changed is settled already. Then comes the ordinary review. A file that was deleted meanwhile can be made again with your text.

Code: [`static/js/editor-tools.js`](../static/js/editor-tools.js), called from `file-editor.js`, and [`hubweb/edit_ops.py`](../hubweb/edit_ops.py) (`file_edit_regions`, a
read with the rights of `read_file`, which cuts a file into the places to choose with the same code as the clash screen). Tests: `hub_tests/editor_tools_cases.py`,
`portal_tests/editor_tools_test.js`.

## A link to one file

A file that is open large (press it on a phone, or **Enlarge** beside the preview) has an address of its own, `#file/<project>/<path>`. **Copy link** at the bottom of
the pop-up copies it. Opening it, on any device and after a sign-in, shows the file over its project, and Back closes it. It always shows the file as it is now. The link gives
no access by itself: whoever opens it has to sign in and be allowed to see the project. When the file was moved or deleted, the hub says so and shows the project. An older
revision, a file opened from inside another pop-up and the editor itself have no address. Code: [`static/js/file-link.js`](../static/js/file-link.js) and `route.js`.

## Saving

1. **Lock.** On the first change, when the hub's locks are on, the editor locks the file for 30 minutes and renews the lock every 10
   minutes while it stays open. The lock is released when you save or close.
2. **Review changes** checks two things at once: `check_interference` and a dry run of `patch_files` (merge on) on the revision you
   opened. It shows what is in the way (someone else's lock or intent, saves since you opened it) and the diff against the newest
   revision, side by side on a wide screen and in one column on a phone. Nothing is saved yet.
3. **Save** sends `patch_files` with merge on, so a save made on an older revision lands on the newest one when nobody changed the same
   lines. If someone did, you choose place by place what stays (see above). When the hub's lock mode is
   enforce and someone else holds a lock on the file, saving is blocked until they finish or the lock is broken (the project's Settings, Locks). The hub's owner is only warned, as with every save from the
   portal, and can **Save anyway**; so can everybody in warn mode.
4. **Send for review.** When the project's change review makes your changes wait, the button reads Send for review and the change goes to
   Approvals (`propose_change`) instead of saving.

After a save the file list shows the new revision. When the project deploys to a computer, the portal also says if the deploy waits for
approval or is still on its way.

## Rename, move, copy and remove

Each file and folder in a project's **Files** (List and Explorer) and in the Projects page's Explorer has a **More** button (three dots) with **Rename**, **Move to**, **Make a
copy** and **Remove**; a folder also has **Download as ZIP**. An open file has the same under **More**. On a keyboard, F2 renames and Delete removes the file or folder you are on. The
buttons show only where your saves go in and the latest revision is open.

**Select**, in the bar above the files, takes several: tick files and folders, go through folders as you like, then **Move to**, **Download as ZIP** or **Remove**.

- **Before anything happens** a question says what goes where, how many files that is, who else holds or is changing them, and which files name them. Those files are not changed
  by themselves: open them and edit the link. It also says so when the project goes live by itself.
- **One save each time**, with **Undo** in the message for ten seconds. Undo is a save too, so the history keeps both. A removed file stays in the older revisions. What you typed in the editor and did not save goes along when a file gets another name.
- **Somebody saved meanwhile:** if it was another file, your change goes on top. If it was one of these files, nothing is changed and the hub says which.
- **Refused in plain words:** a name that is there already, a name that differs from another only in capital letters (Windows and Mac computers cannot keep both), a folder inside
  itself, a path the hub keeps out, more than 250 files in a move (500 in a removal or a copy), and more than one save holds.
- **Where changes wait for a yes,** the button reads **Send for review**. That works for text files, up to 100 at a time.
- **History follows a move.** A moved file's **History** and the card of **Who wrote this** say "Moved from" with the old path; press it for the older versions. The old path's
  history says where the file went. It works for moves by agents and computers as well, when the file went as it was. Of several files with the same contents the hub names only
  those it can tell apart.

## Finding your place again

The explorer comes back to the folder you were in and, where there is room beside the list, to the file you had open: for each project, in this browser. If the folder is gone, you get the
nearest one above it. In the large pop-up **Previous** and **Next** go through the files in the order of the list; the left and right arrow keys do the same, unless what you are
in uses them (a table, a field, a canvas). Press a picture to see it at its real size, and changing of again to fit it in.

A file dropped anywhere on a project's page opens the upload list. On other pages the hub says where files go, and what you typed stays.

Code: [`static/js/file-manage.js`](../static/js/file-manage.js), [`hubstore/file_moves.py`](../hubstore/file_moves.py), [`hubweb/manage_ops.py`](../hubweb/manage_ops.py) (the ZIP of a choice);
tests: [`hub_tests/file_manage_cases.py`](../hub_tests/file_manage_cases.py), `portal_tests/file_manage_test.js`.

## What it does not do

It does not change links in other files after a move, and images are not edited here.
