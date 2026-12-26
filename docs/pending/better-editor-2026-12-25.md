# A better editor (hub 1.304.0)

The portal's code editor opens where you were reading, finds and replaces, wraps, previews Markdown, takes pictures, keeps what you typed, and lets you choose where two
people changed the same lines. No new table, no client change.

## Files

- New: `static/js/editor-tools.js`, `hubweb/edit_ops.py` (`file_edit_regions`), `portal_tests/editor_tools_test.js`, `hub_tests/editor_tools_cases.py`.
- A few lines each: `static/js/file-editor.js` (calls into the new file), `who-wrote.js` (Edit from here), `shortcuts.js` (the sheet of keys), `static/index.html`, `static/style.css` (one block at the
  end), `hubweb/operations.py`, `hubstore/access.py` (a read), `portal_tests/layout_check.py` (`editor_tools_pass`), `test_hub.py`.

## Decided here

- Colours and line numbers step aside while Wrap is on. On a narrow screen Wrap is on for code too until somebody turns it off, so a phone shows code without colours first.
- A picture is sent only when Save is pressed, as part of the same `patch_files`. When that save is refused, its bytes stay unused on the hub until the usual clean-up.
- A draft is kept only when the hub said who is signed in. It holds the names of pasted pictures, not the pictures.
- `propose_change` takes no file by hash, so where changes wait for review a picture is refused with a word on what to do.
- Replace all over more than 200,000 characters sets the text at once, and Ctrl+Z is answered by the editor for that one step; redo is not there for it.

## Checks

The text helpers; the real editor scripts on a stand-in page (opening at a line, the bar and its keys, replace, Undo, wrap, lists, preview, paste and drop, pictures left out and given up, drafts by
account and hub and age and revision, a full browser, a lost answer, a save in between, the choice, a deleted file); the same page against a real local hub (a picture and its words in one
revision, Windows line ends, two people on one line, a file made again); who may call the new read.

## Not tried

A real browser, a phone and a screen reader: `editor_tools_pass` in the layout check is the first browser. It also times typing in a file of 20,000 lines.

## Risks

- A match is drawn in a layer under the text. Should a browser break wrapped lines of a text box otherwise than of a page, the mark stands beside its word; the text itself is right.
- In drawn Markdown the line is found by its words, so a passage that comes many times may open at a neighbour.
- What was typed stays in the browser of a shared computer for up to 30 days unless it is saved or discarded.
