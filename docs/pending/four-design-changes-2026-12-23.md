# Four design changes, 2026-12-23

Hub 1.269.0, client unchanged (aihub-1.98.0). The owner chose all four.

## What changed

- **What's new** (whats-new.js, style.css): the card has the version, the names of up to four things in one run of text, See all changes and Dismiss. A name is a line's bold lead, or its first seven
  words, at most 54 letters. When nothing in these versions is new, "Changed:" or "Fixed:" stands before them. "You last saw version Y" is the heading's tooltip. What settles the card is as before.
- **Thinking** (thinking.js, setup-discovery.js, settings-page.js, settings-intents.js, glossary-terms.js, evals.py, thinking.py, guides): a panel of its own in Settings, General, right after Setup and
  routing. It is read again each time General opens, never over a choice that is not saved. Someone who may not read it has no such panel. A link to a panel of General lands on it again once Setup and
  routing above has filled in, unless you scrolled or pressed something meanwhile.
- **Tools of a project** (project-tools.js, shortcuts.js, style.css): four groups with small headings, two columns from 861 px. The menu is as high as the window has room for below its button and
  scrolls inside itself. The arrow keys, Home and End go through the tools in reading order.
- **Two explanations** (approvals.js, circles.js, board.js): what can wait for a yes, by kind, and a line under "When an agent goes in circles" that follows the choice.

## Checks

- portal_tests/four_changes_test.js and hub_tests/four_changes_cases.py (new): a new kind of approval fails until it has a word there; the names from every release note there is; where Thinking is said to be.
- whats_new, look_five, project_tools, settings_intents and circles tests extended.
- Sizes worked out from the style sheet with the widths of Inter, not seen in a browser. The card: 71 px at 1440 and 130 at 500, with four names of 54 letters 90 and 169. The menu: 398 px at 1440 and
  412 at 900, with every tool pinned 431 and 482; the room below the button is about 620 and 545.

## Risks

- A font wider than Inter can add a line to the card (20 px).
- A long project description, or many pinned tools in rows of their own, takes room from the menu: it then scrolls.
