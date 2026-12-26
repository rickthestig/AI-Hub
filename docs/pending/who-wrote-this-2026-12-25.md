# Why is this line here (hub 1.293.0)

Who last wrote each line of a text file and why; notes on lines of any file that become one board task; boxes in Markdown that can be pressed. No new table, no client change.

## Files

- New: `hubstore/file_lines.py`, `static/js/who-wrote.js`, `file-notes.js`, `md-ticks.js`, `hub_tests/file_lines_cases.py`, `portal_tests/who_wrote_test.js`, `who_wrote_live.js`,
  `docs/who-wrote-this.md`.
- A line or two each: `store.py`, `hubstore/access.py` (READ_OPS), `demo.py`, `__init__.py`, `hubweb/operations.py` (OPS: the rights of read_file), `hubweb/mcp_versions.py`
  (`line_history`), `test_hub.py`, `static/index.html`, `files.js` (tells wwText what a box shows), `markdown.js` (hook for the boxes), `guided-review.js` (keep, reach, quiet: its
  note box is used for files too), `style.css` (one block at the end), `portal_tests/layout_check.py` (`lines_pass`).

## Decided here

- Worked out when asked: 5,000 lines with 200 versions take about 1.2 seconds here, so nothing is cached.
- A change of line endings alone does not count as writing the line.
- Notes stay in the browser. They go through the board's Add box, so nothing is sent without that press. A note to the agent at work was left out: guided review
  answers only a change that waits.
- Ticks only where saves go straight in: not for a viewer, not where changes wait for review, not in an older revision.
- Undo of a tick after somebody else's save puts back only the ticked lines.

## Checks

The walk against random edits with known answers, repeated lines, CRLF, pruned and missing versions, budget, refusals, rights of a viewer and of a person
outside the project; the page on a stand-in document; both once against a real local server.

## Not tried

A real browser, a phone, PostgreSQL.

## Risks

- Each tick is a revision and, in a project that deploys by itself, a deploy.
- A line that repeats often (a bare brace) may be given to a neighbour's revision, as in any tool of this kind.
