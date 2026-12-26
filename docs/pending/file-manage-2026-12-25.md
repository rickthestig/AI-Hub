# Files, like on your own computer - 2026-12-25 (Claude Duet)

Hub 1.299.0. Friction findings 3, 13, 18 and 21, feature 1. Guide: [file-editor.md](../file-editor.md). No table, no setting, no client change.

- **Rename, move, copy, remove** (`static/js/file-manage.js`, new): More on each row and in an open file, Select for several. One `patch_files` save with hash and delete edits on exactly the latest revision, no
  merge, so no clash is left behind; a newer revision is read again, and it goes on only when none of the chosen files changed. One event id for a lost answer. Undo is a save. `propose_change` with text where changes wait.
- **What moved** (`hubstore/file_moves.py`, new): worked out from `file_versions` when asked, for every way of saving. `file_history` gives `moved_from` and `moved_to`, `file_lines` gives `moved_from`.
- **Which files name it**: `file_mentions`, whole names in the text files of the latest revision, 3 seconds or 48 MB at most, and it says when it did not get through.
- **ZIP of a choice** (`hubweb/manage_ops.py`, new; `hubweb/archive.py`): `zip_pick` keeps paths in memory for ten minutes, the ordinary download address takes `?pick=`. The pick gives no access.
- **Folder and file remembered** per project in this browser (`aihub.files.at`), Previous and Next in the file pop-up (the address is replaced, so Back closes it), a picture at its real size.
- **Drops** (`static/js/drop-upload.js`): on a project's page the upload list opens, whichever tab shows. Elsewhere the page stays and a line says where files go.
- Shared files, a few lines each: `file-explorer.js`, `files.js`, `file-link.js`, `detail.js`, `who-wrote.js`, `index.html`, `style.css` (one block), `access.py`, `demo.py`, `file_versions.py`, `file_lines.py`, `operations.py`, `store.py`.

## Checks

The real explorer, pop-up, address and upload scripts on a stand-in page, alone and against a real local hub: every refusal, somebody else's save before, between and after, a lost answer, locks, waiting for a yes, Undo,
Select, a gone folder, the arrows, names with markup. Moves by a whole save, alike and empty files, a pick used by somebody without access.

## Not tried

A real browser and a phone (`files_pass` in the layout check is the first), PostgreSQL, a project of thousands of files on a phone.

## Risks

- A file that a setting names (the start page, the state page, a build) can be renamed like any other. The question lists files that name it, not settings.
- A move and an edit in one save by an agent is not seen as a move: the contents differ.
- `file_mentions` finds names, not a module imported without its ending.
