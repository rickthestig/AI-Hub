# Code editor in the portal (hub 1.133.0)

People can change a project's text files right in the portal: in a project's file list and in the hub's file explorer, a file has an
**Edit** button next to Download, and the folder you are in has **New file**. The editor shows line numbers and colours the code where
the portal's highlighter knows the language. Before anything is saved it shows a diff against the newest revision. Saves follow the same
rules as an agent's save. Code: [`static/js/file-editor.js`](../static/js/file-editor.js), [`hubstore/file_edit.py`](../hubstore/file_edit.py);
tests: [`hub_tests/file_edit_cases.py`](../hub_tests/file_edit_cases.py), [`portal_tests/file_editor_test.js`](../portal_tests/file_editor_test.js).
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

## Saving

1. **Lock.** On the first change, when the hub's locks are on, the editor locks the file for 30 minutes and renews the lock every 10
   minutes while it stays open. The lock is released when you save or close.
2. **Review changes** checks two things at once: `check_interference` and a dry run of `patch_files` (merge on) on the revision you
   opened. It shows what is in the way (someone else's lock or intent, saves since you opened it) and the diff against the newest
   revision, side by side on a wide screen and in one column on a phone. Nothing is saved yet.
3. **Save** sends `patch_files` with merge on, so a save made on an older revision lands on the newest one when nobody changed the same
   lines. If someone did, saving is blocked: **Copy my text**, then reopen the file and add your change again. When the hub's lock mode is
   enforce and someone else holds a lock on the file, saving is blocked until they finish. In warn mode you can **Save anyway**.
4. **Send for review.** When the project's change review makes your changes wait, the button reads Send for review and the change goes to
   Approvals (`propose_change`) instead of saving.

After a save the file list shows the new revision. When the project deploys to a computer, the portal also says if the deploy waits for
approval or is still on its way.

## What the editor does not do

No delete, rename or move (the file explorer's trim request covers those), no several files at once, no images.
