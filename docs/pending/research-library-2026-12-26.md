# Research library, 2026-12-26 (Claude Duet)

Hub 1.311.0, no client change. Guide: docs/research-library.md. It builds on plugins with screens (hub 1.310.0, docs/plugin-api.md).

Cause: Erek, Dec 26: "add 4 as a plugin". 4 is a library for papers: PDFs, notes, citations, and agents that work with them.

## What changed

- builtin/plugins/research-library/: the plugin, off until an owner turns it on. No code of the hub itself changed for it.
- PDF.js 6.5.438 is a part: the hub downloads it from registry.npmjs.org when an owner presses for it and checks its SHA-256. It is not copied into this project.
- Tests: hub_tests/research_library_cases.py, portal_tests/research_library_test.js and research_library_page_test.js.

## Choices

- Papers, notes and highlights belong to the project and everybody in it sees them. Only the page and the zoom are a person's own.
- What an agent answers becomes a note that says an agent wrote it. The words of a paper go to agents marked as data, not instructions.

## Checks

- Its tests with a stand-in for the hub and for PDF.js, opening a real PDF with PDF.js in Node, the whole suite.

- In Chromium on the deploy gate (own_plugins_pass in portal_tests/layout_check.py, since 1.312.1), wide and at phone width: a PDF opens, is drawn, and a sentence is highlighted. That look found that PDFs did not open at all in 1.312.0; repaired in 1.312.3.

## Untried and risks

- A person at work with a big library, very large scans, Firefox and Safari, a phone, a screen reader.
- Titles and authors read from a PDF are careful guesses. The styles APA, IEEE and ACM cover the common kinds of sources, not each rule.
