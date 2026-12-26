# Easier to read

*Hub 1.302.0. No new client needed.*

Long documents, results, logs and pictures, wherever the hub shows a project's file. Nothing here changes a file.

## Markdown

- **Contents** shows from four headings on: beside the text where there is room, as a line that opens above it elsewhere. It marks the part that stands at the top. The hub remembers in this browser when you close it.
- **A link to a heading.** Point at a heading (on a touch screen it always shows) and press **#**. The link opens the file at that heading, after a sign-in too.
- **Footnotes.** Write `[^1]` in the text and `[^1]: the note` anywhere. The number goes to the note, **Back** returns.
- **Call-outs.** A quote that starts with `[!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]` or `[!CAUTION]` is a named box. Words behind it become its title.
- **Formulas.** `$x^2$` in a line, or `$$` before and after for one of its own, in the usual TeX: fractions, roots, powers and indexes, Greek, sums, integrals, limits, matrices, cases,
  aligned lines, text. What the hub does not know stays as you wrote it. Amounts like $5 and $6 stay amounts.
- **Copy** on every block of code.
- **The HTML a README uses** (1.306.0): a centred paragraph or heading, a picture with a width, a part that opens (`<details>`), a simple `<table>`, `<br>`, `<kbd>`, `<sub>` and the like. Comments are not shown. Anything else stays the text it is, and no style, script or outside picture gets in.
- **Tables**: a column is never narrower than its longest word. A wide table scrolls sideways by itself.

Footnotes, call-outs, formulas and Copy also work in answers, memories and guides.

## JSON, YAML and TOML

JSON opens as **Tidy**: press a line to open or close it. The line you chose has **Copy path** and **Copy value**. **Find a name or a value** lists every place with its path. Numbers, names given twice
and their order are exactly those of the file. **Raw text** is one press away. A file that is not valid says where, and shows as it is. JSON lines work the same, one entry a line.

With the keyboard: Up and Down move, Right opens, Left closes or goes one up, Home and End go to the ends.

YAML and TOML look as before, with a small arrow at each part that can be closed.

## Logs and long text

A log shows its lines with numbers, and says **Error** or **Warn** beside the lines that read as one. **Only lines with** keeps the lines that hold what you type, **Errors and warnings** only those.
Press a line's number to see it in its place. **Start** and **End** go there.

Text from 2 MB to 50 MB opens in parts in the same way. Searching a very long file takes a while; it says how far it is, and **Stop** ends it. The first 2,000 lines that fit are shown.

## Print, or save as PDF

In a text file's **More**. The sheet has the file's name, project, revision and date, light colours, pictures, and addresses written out behind their links. The browser's print dialog saves a PDF. Jump to has it too.

## Pictures in a change

A picture that was changed shows before and after, **Side by side** or with a slider (**Slide**), in guided review and in a project's compare. A new or removed one shows alone. Up to 10 MB each.
On the page for people who are not hub admins a changed picture is still only named.

## Where the code is

`static/js/math-lite.js` (TeX to MathML), `read-view.js`, `file-tree-view.js`, `long-text.js`, `print-one.js`, `picture-pair.js`; the parser is in `markdown.js` and `md-html.js`; `hubstore/review_guide.py` names a change's
pictures. Tests: `hub_tests/easier_to_read_cases.py`, `portal_tests/easier_to_read_test.js`.
