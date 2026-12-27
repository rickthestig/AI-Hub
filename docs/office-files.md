# Word, Excel and PowerPoint files (hub 1.334.0)

A `.docx`, `.xlsx` or `.pptx` file in a project opens in the hub, to read. Press it like any other file: in a project's **Files**, in the explorer, in a search result, beside something else.

## What you see

- **Word:** headings, text, lists with their numbers, tables, pictures, footnotes, comments, and tracked changes with who made them. A document with four headings or more has **Contents** beside it.
- **Excel:** one sheet at a time, with its letters and row numbers. Dates, amounts and percentages read as in Excel. A sum shows the result that was saved with the file, and its formula when you hold the pointer over it. Rows come 200 at a time.
- **PowerPoint:** slide by slide: the title, text, tables, pictures and the speaker notes.

It is the content, not the page: fonts, colours, columns, headers and the place of things on a slide are left out. Charts, drawings and films are named and show only in Office. **Download** has the file as it is.

Files with macros (`.docm`, `.xlsm`, `.pptm`), templates and slide shows (`.dotx`, `.xltx`, `.potx`, `.ppsx`) open the same way.

## When a file does not open

- **Protected with a password:** only Office can open it.
- **An older format** (`.doc`, `.xls`, `.ppt`, `.xlsb`): save it as `.docx`, `.xlsx` or `.pptx`.
- **Larger than 20 MB**, or stored in parts: download it.
- **Damaged:** the hub says so. When only the end is damaged, you see what comes before it.

## A file from somebody else

Nothing in the file runs, and opening it tells nobody.

- Your browser takes the file apart, not the hub, and only the parts that hold text, tables and pictures. Macros are never read; the hub only says that there are some.
- Nothing outside the file is loaded. A picture or a part that stands at another address is named instead. A link is one you press yourself, and only a web or mail address becomes one.
- Text is shown as text. Pictures show only in formats that hold no scripts.
- There are limits on how much a file may unpack to, so a small file made to fill a computer's memory stops with a message.
- The file is never changed.

## Good to know

- The hub's search looks at names of these files, not at what stands in them.
- Agents get the file as it is and read it with their own tools.
- It needs a browser from 2023 or later.

The code is static/js/office-read.js (takes the file apart) and static/js/office-files.js (draws it), with no package added; tests in hub_tests/office_files_cases.py and portal_tests/office_files_test.js.
