# Drop or paste files to upload, with a preview, hub 1.219.0 (2026-12-21)

Cause: the owner asked for every feature idea of the quality-of-life audit to be built; this is idea 6 (finding Q-34,
docs/audits/qol-2026-12-21/usability.md). Slug: drop-upload. No schema change, no client change, no new operation.

## What changed

- static/js/drop-upload.js (new, loaded after file-editor.js). Pure parts: `duPathProblem` (the hub's path rule again, in plain words),
  `duFolder` and `duJoin` (the target folder and where a file lands; `\` read as `/`, no `..`, no leading `/` or drive letter), `duPlan`
  (new, replaces or refused for each file, the totals and what blocks the save), `duSays`, `duSummary`, `duPasteName`, `duFolders`.
  Page parts: `duDropped` and `duWalk` (files and folders of a drop, through `webkitGetAsEntry` where the browser has it; private folders
  are not walked; at most 5,000 files), the pop-up (`duDialog`, `duOpen`, `duDraw`, `duSend`), the drop zone and its polite announcement,
  paste (`duPaste`), a hint line under the Files heading, and a guard so a drop that misses the panel does not navigate away.
- static/js/projects.js: the Upload files handler (one line) now hands the picked files to `duPicked`. The old code that sent them at
  once is removed, not kept as a second path.
- hubstore/projects.py: `get_project` answers `upload_limits` {file, save, files}: the bytes allowed for one file and for one save
  (`MAX_FILE`, `MAX_CHECKPOINT`; null for a project exempt from them) and the files allowed in a project (`MAX_FILES`). They follow the
  install's `AI_MAX_FILE_BYTES` and `AI_MAX_CHECKPOINT_BYTES`, which the portal used to assume were 20 and 50 MiB.
- static/style.css: one block at the end. static/index.html: the script tag.

## How a file travels (unchanged server path)

`PUT /api/blob/<sha256>?project=<id>` for each ticked file, then one `checkpoint` with `hashes` {path: sha256} on the revision the list
was made for. `upload_part` is the MCP path for agents and is not used by the portal. Everything the hub checks at a save still runs:
`clean_path`, the size limits, the secret checks (their warning is shown by `api()` as before; a refusal is shown in the pop-up), locks
and review rules. An upload deletes nothing, so the removal guard has nothing to stop. `?project=` is new on the portal's PUT: it lets a
project exempt from the limits take a file over the default size, as the sync client already does.

## Choices made

- **Always the preview**, also for one new file from the Upload files button. The task allowed skipping it in that one case; it is not
  skipped, because the target folder now belongs to every upload and would otherwise be invisible for exactly the most common case.
- Rows are ordered refused, replaces, new. Only new files are capped in the list (200 shown, the rest counted); every replacement and
  every refusal is always listed.
- A stale save (`Conflict:`) is never retried by itself or with merge: the project is read again, the list is worked out again and the
  person presses Try again. Blobs already sent are not sent twice.
- On success the pop-up closes by itself when everything listed was saved; it stays, with a result on each row and a Close button, when
  something was left out (refused, unticked or identical), so that can be read.
- A file with the same SHA-256 as the one in the project is not sent and not part of the save; if every ticked file is identical no
  revision is made.
- Extra refusals the hub itself does not make, because the result could not be used on a computer: a file where a folder is, a folder
  where a file is, and two picked files on one path.
- In a project with no size limit the browser still refuses one file over 512 MiB, because the file is read whole to hash it.

## Checks

- portal_tests/drop_upload_test.js (new): path rule, folder and join, the plan (states, order, totals, each limit, exempt projects,
  defaults), the lines people read, pasted names, walking entries in batches, the button flow to one save, a failed file and Try again,
  Stop, the hub's refusal, identical contents, a project that changed meanwhile, drag and paste rules, a missed drop, a page without the
  tab. Passes.
- hub_tests/drop_upload_cases.py (new, imported at the end of test_hub.py), 8 cases, pass: `upload_limits` against what the blob
  endpoint and checkpoint enforce (also with other limits and an exempt project); the portal's path rule and `clean_path` give the same
  verdict on a table of 56 paths (node is asked with `--paths`); over the real routes, several files become one revision in nested
  folders, a missing blob leaves no revision, a stale base is a 409 that starts `Conflict:`, refused paths and an oversized PUT are
  refused by the hub too.
- portal_tests/private_names_test.js, `node --check`, portal_tests/palette_contrast.py (no new colours) pass.

## Risks and what was not tried

- Not seen in a real browser: the drop zone's look over the panel, drag enter and leave counting across child elements, folder drops in
  each browser, clipboard files in Safari, the pop-up's height on a phone with a long list, progress on a slow link.
- `fetch` gives no progress within one file, so the bar moves per file: one very large file shows no movement until it is done.
- Files are sent one after another. Thousands of small files work but take a request each.
- The path rule exists twice (Python and the portal). The table test fails if one changes without the other, for the paths it lists.
- `window.renderDetail` is wrapped to show or hide the hint; project-rename.js wraps it too and the two compose.
- Another agent's change to the Upload files line of projects.js would conflict with this one line.
- `get_project` grows by one small key for every caller, agents included.

## Left out on purpose

- No change to the plain List and Explorer views themselves, and no drop on a folder row to target that folder: the folder box does it.
- No resumable or chunked upload from the browser, and no parallel sends.
- Dropping on the Projects page's explorer is not handled; only a project's own Files tab.
