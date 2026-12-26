# Easier to read (hub 1.302.0)

Markdown with contents, heading links, footnotes, call-outs and formulas; JSON as a tree; folds for YAML and TOML; logs and long text in parts; a print sheet; pictures before and after in a change. No client change.

## Files

- New: `static/js/math-lite.js`, `read-view.js`, `file-tree-view.js`, `long-text.js`, `print-one.js`, `picture-pair.js`, `hub_tests/easier_to_read_cases.py`, `portal_tests/easier_to_read_test.js`,
  `docs/easier-to-read.md`.
- `markdown.js`: the parser gives footnotes, call-outs and formulas; what draws them is in `read-view.js`. Without that script the text stays as written.
- Few lines each: `files.js`, `file-views.js`, `file-link.js` (`#file/<project>/<path>/~<heading>`), `guided-review.js`, `history.js`, `hubstore/review_guide.py` (`pic`: the two hashes of a stored
  picture), `index.html`, `me.html`, `style.css` (one block at the end), `test_hub.py`, `layout_check.py`.

## Decided here

- Nothing is stored on the hub; no new operation. A changed picture comes from `/api/blob/<hash>`, the address Download uses, with the same rights.
- A proposed SVG written as text is not stored before it is saved, so it shows its words only.
- `/me` has no file downloads, so changed pictures are not shown there.
- A formula: no space inside the dollar signs, no letter or digit right outside them, no joining word between them. Unknown TeX stays as written.
- JSON opens tidy, for everybody. The choice Raw text is kept for JSON apart from the one for tables.
- Checkboxes in a footnote cannot be ticked: they are not where the text says they are.
- Print joins a More that stands beside Download already, while that one shows; else it has a More of its own (`rdPlaceSync` in `print-one.js`).

## Checks

The formula reader on 40 known and 20 unknown or hostile texts; 13 sentences with prices and shell names; footnotes, boxes, hostile sizes with a time limit; the tree on long numbers, doubled names, 30,000
items, broken files; folds that leave the text as it was; logs, a late answer, binary files; the print sheet; pictures that are gone. Once against a real local server: a log over 2 MB, a binary file,
the hashes of a changed picture and their bytes.

## Not tried

A real browser (`read_pass` in `layout_check.py` is the first): how formulas look, sticky Contents, the print dialog, phones that print late.

## Risks

- Browsers older than 2023 draw no MathML: formulas stay as written there.
- `read_file` reads the whole stored file for each part, so a filter over 50 MB costs the hub some seconds of work.
- An error in a log is told by words: a line can be marked wrongly or missed.
