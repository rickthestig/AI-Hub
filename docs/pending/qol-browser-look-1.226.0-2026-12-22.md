# Browser look at the 15 feature ideas (hub 1.226.0), 2026-12-22

Tracking id QOL. Owner asked for it ("Take a look"). He signed in himself in the agent's cloud browser; the agent and two helper agents
then looked, pressing nothing that changes the hub except: the theme (Auto, Dark, Light, back to Auto), one test memory saved by
connector, deleted in the portal, brought back with Undo and deleted for good by connector, and one Copy button.

## Seen working

Light and dark, 1440 px unless said:

- 1.211.0 and 1.226.0 questions: the memory card, Help, the shortcut list, the task panel, "Edit name and description" and What's new
  are all drawn by the portal; keyboard focus starts inside each; Escape closes them. No browser box appeared anywhere.
- 1.212.0: "For teams and audits" fold shows on a one-person hub (seen on Settings, Plugins).
- 1.213.0: at 900 px the menu is a strip of icons, each with a label on hover, and a "Keep the menu open" button; at 1440 px a board
  task opens beside the board and the board is not dimmed. At 500 px the top bar fits (search, theme, bell, link).
- 1.214.0 Undo: deleting a memory asks nothing, shows Deleted "..." with Undo at the bottom right, and Undo brings it back first in the
  list.
- 1.215.0: Memories has Sort by, Select all shown, Export as Markdown or JSON, Import.
- 1.216.0: Settings, Infrastructure lists the four built-in providers with Rename, Turn off and Remove, and "Add a provider" opens a
  form under the button (Kind, Name). Cancel leaves four.
- 1.217.0: Settings, General has "Dates, times and money": six drop-downs, one tick box, "Use the defaults".
- 1.218.0: "Edit name and description" on a project opens a pop-up with Name, Description, a note that the id is kept.
- 1.219.0: a project's Files tab says "To upload, drop files or folders here, paste a file, or use Upload files."
- 1.220.0: "?" opens the list; g then a key goes to the page when the two keys come within 1.5 seconds.
- 1.222.0: the tab title carries the count ("(2) AI Hub"); the bell lists this tab's messages.
- 1.223.0: Copy beside `python aihub.py setup` turns to "Copied"; "Link to this page" shows the address, Copy link and a QR code.
- 1.224.0: "What's new in this hub" (from Jump to) opens the notes of the running version.
- 1.225.0: Help opens with Glossary and Guides; "hub-wide" on Memories has a tip.

## Fixed in this save (hub 1.226.0 fix, no version change)

- The shortcut list had two scroll bars side by side (both themes; 1440 by 813, 1440 by 992, 500 by 900). Cause: the tables'
  screen-reader-only headings are position:absolute and their nearest positioned box was the pop-up itself. `.shortcuts-dialog
  .dialog-body{position:relative}`.
- Settings, Plugins: the three tick boxes ("Plugins work on this hub", "Owners may install plugins from a file", ...) ran together on
  one line with no gap. One to a line now (`#plugins-hub-body>label.inline`). Older than the 15 features.
- Test: `SmallsStyleTests` in hub_tests/smalls_cases.py (reads the stylesheet; needs no node).

## Found, not changed (the owner's call)

1. What's new can only be reopened from Jump to. Neither the Settings menu nor Help has an entry, and someone who has never seen a
   version gets no card until the next update.
2. A glossary tip opens above its word. On Memories, "hub-wide" sits under the figure it explains, so the tip covers that figure.
3. Jump to ranks skills above actions: "infra" lists seven skills before any Settings entry, and "dates" does not find "Dates, times
   and money" at all (Find a setting does).
4. "Dates, times and money": the two-column grid is uneven (three controls sit alone in their row, the tick box shares a row with a
   drop-down), and "Use the defaults" looks like plain text.
5. "Edit name and description" and several other buttons are borderless small text (same finding as browser-look.md item 3).
6. "Add a provider" stays visible above the open form of the same name.
7. Connect devices, Computers: ids are plain text with no Copy button.
8. The task panel's footer shows no More for a Done task ("Back to To do", "Remove", "Close"). That is the plan as built: More appears
   only when a task offers more buttons than fit.
9. After a click on Board in the menu, its description tip stays open over Skills and Memories until the pointer moves.
10. "g then a key" allows 1.5 seconds between the keys. Fine for a person, too short for an agent's browser tool (two calls).
11. Still there from Dec 21: one more "php is my passion" heading at the foot of the page after each page change (about 23 after
    this look). Nothing in the hub's files holds those words; it comes from the web server in front of the hub.

## Not seen

- The offline banner (cannot be made to show without cutting the connection).
- Selecting several memories and deleting or moving them; a question opened from inside another pop-up; where focus lands after
  Escape in each pop-up.
- The provider form after a kind is chosen; a real worker run on an added provider.
- Projects and Settings at 500 px; Settings tabs other than Plugins in the dark theme; a real phone or touch screen.
- Dropping real files.

## Checks

- hub_tests.smalls_cases: 15 pass. portal_tests/shortcuts_test.js passes.
- Whole suite in the cloud copy on six workers: see docs/in-progress.md.
