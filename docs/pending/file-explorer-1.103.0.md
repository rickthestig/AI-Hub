# File explorer and Markdown previews (hub 1.103.0)

2026-12-14 · Claude Duet (session_01QAzhixgeDGe2ZdqghALByJ) · base revision 520 · tracking ID FILES

## What Erek asked for (Dec 14)

- "A file explorer like view for the ai hub and one for each project would be good for file sorting, also a request to trim files down request per project that sends a task to the board, as the hub is sitting at 790 files now"
- "have it sit on the projects page with a button on the homepage"
- "It should have the current list mode it has as well as the explorer-like mode with a toggle to swap between them, also functionality should be added to let .md files show properly"

## What was built

- `static/js/file-explorer.js` (new):
  - Projects page: List / Explorer chips at the start of the toggle row. List keeps the project cards. Explorer shows every project as a folder, then its folders and files, with a preview pane (Open in project, Enlarge, Download).
  - A project's Files tab: List / Explorer chips in the heading. List keeps the flat list that detail.js builds (file-map.js still clicks its rows, so they stay in the page, hidden). Explorer shows folders first, each with its file count and size.
  - Both: breadcrumbs, an Up row, Backspace to go up, arrow keys between rows, a filter that searches the folder you are in and everything under it (first 500 matches), and sorting by name, size or type. The choice is kept in this browser (localStorage `aihub.projects.mode`, `aihub.files.mode`).
  - Home: a File explorer button beside Refresh opens the Projects page in Explorer mode (`fileExplorerOpen(projectId)`).
  - Ask to trim files (Files tab heading, and the hub explorer inside a project): a dialog with an optional note and a "whole project" box sends `board_task_add` (kind item, the project's id). The detail lists the file count and size, the folders with the most files and the largest files, and asks the leader to propose merges and removals with reasons and wait for the person's OK, keep LICENSE, NOTICE.md, SECURITY.md and anything a build, deploy, test or docs index reads, respect the removal guard and save in parts. Shown only where `portalMay('board_task_add')`.
- `static/js/markdown.js` (new): `.md`, `.markdown`, `.mdown` and `.mkd` previews show Rendered by default with a Source button (choice kept as `aihub.md.view`). Headings, paragraphs, emphasis, inline code, fenced and indented code (highlighted through `codeInto`), quotes, nested and task lists, tables with alignment, rules, front matter, links and images.
  - Safety: the parser builds plain objects and the DOM is made with createElement and text nodes only, so raw HTML stays text. Links open only for http, https and mailto (new tab, noopener, no referrer). Relative links to a file of the same revision open that file in the hub; #anchors scroll to the heading (no element ids are added, so nothing can clash with the portal's own ids). Images show only from the same project (read_file, as data: URLs from the IMAGE_TYPES allowlist, size checked first) or from a data: PNG, JPEG, GIF or WebP; anything else becomes a link. Files over 400,000 characters show as source; paragraphs over 20,000 characters skip inline parsing.
- `static/js/files.js`: renderPreview hands Markdown to `mdPreview`; loadFileSizes tells the explorer when sizes arrive. `static/js/detail.js`: renderDetail draws the explorer. `static/index.html`: the two new scripts, before home.js (bundled into bundle-core.js by server.py's script list). `static/style.css`: explorer and Markdown styles at the end.
- Tests: `portal_tests/markdown_test.js` (blocks, inline, link targets including `javascript:`, `data:text/html`, `//host` and climbing out of the project, and speed on hostile input), run by `hub_tests/portal_cases.py` when node is installed.

## Checked

- `node portal_tests/markdown_test.js static/js/markdown.js`: ALL OK in the cloud copy (worst hostile inline case about 250 ms).
- The explorer's tree, sorting, filter and trim text, and the Markdown DOM builder, run through a small stand-in DOM in the cloud copy. `node --check` on both new scripts.
- The full suite and the layout check run on eg-server's deploy check.

## Not tried yet

- A real browser: the toggles, the hub explorer, Home's button, the trim dialog, Markdown on real READMEs and docs, narrow screens (previews open in the file dialog there).
- A real trim request through the board leader.
- Large projects in the hub explorer: each project opened loads its manifest and sizes once (12 kept in memory).

## Risks

- The flat list and the explorer are both in the page; the explorer is hidden by a class, not removed. file-map.js still works because it clicks the list's rows.
- A trim request only asks; the leader's plan still needs the person's OK, and removals go through the removal guard where it is on.
