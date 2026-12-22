# Eight fixes from the browser look (hub 1.227.0), 2026-12-22

Tracking id QOL. The owner picked eight of the items in docs/pending/qol-browser-look-1.226.0-2026-12-22.md ("Fix those eight"): items
1 to 7 and 9 of its "Found, not changed" list. Item 8 (no More on a finished task's footer) works as planned; item 11 (the stray
heading at the foot of the page) is not in the hub's files. Portal only: no operation, schema or client change.

## What changed and where

- What's new entry (item 1): static/js/whats-new.js (`whatsNewPlaces`, `whatsNewAgain({from,before})`, id `whats-new-open` in the
  Settings menu), static/js/help.js (`helpWhatsNew`, id `help-whats-new`). Shown only where `portalMay('release_notes')`. If Help was
  opened over another pop-up, What's new shows a message instead of opening.
- Tips on tiles (item 2): static/js/glossary.js `glossTile` and the thresholds in `GLOSS_TILE`. The rule is by position, not by class:
  a short caption (48 characters or fewer) directly under something at least as tall as the word, in a box at most 240 px high and
  560 px wide; the whole box is kept clear.
- Tips on pressed entries (item 9): glossary.js `glossPress`, `glossHeld`, `glossLeft`, `glossEntryOf`. A press anywhere else also
  closes a label-only tip.
- Jump to (item 3): static/js/settings-page.js (`settingsFindEach` is the one walk Find a setting and Jump to both read;
  `settingsFindList`, `settingsJump` pushed onto `window.jumpToExtras`), static/ui/command-palette.js (`rank`, section order in
  `results`, extras may carry `words` and `at`). Grades: 4 the name is what was typed; 3 a page, action or setting has a word that
  starts with it, or a project or skill name starts with it; 2 elsewhere in the name or in a setting's search words; 1 letters in
  order. Sections are ordered by their best grade; ties go pages, actions and settings, projects, skills. At most 8 settings found by
  their words per query.
- Dates, times and money (item 4): static/js/display-settings.js and its CSS block, rewritten in place. Three rows of two, each a
  labelled group; the form is capped at 50rem.
- Outlined buttons (item 5): class `sm` in place of `ghost sm` (`.ghost` itself untouched) in static/js/project-rename.js,
  file-explorer.js, detail.js, project-templates.js, share-links.js and static/index.html (`home-task`, `home-refresh`).
- Add a provider (item 6): static/js/worker-providers.js. The button is hidden while any form is open in that box (Add, Change or
  Rename, Remove). After a Rename or Change is saved, focus goes to Add a provider (redraw first, then close).
- Copy by a computer's id (item 7): static/js/connections.js `connComputerHead`. The heading reads name, id, Copy, then the count.

## Checks

- Node: jump_settings_test.js, browser_look_fixes_test.js (both new), glossary_help_test.js, whats_new_test.js, shortcuts_test.js,
  frontend_fixes_test.js, display_choices_test.js, worker_providers_test.js, private_names_test.js. palette_contrast.py: 0 below target.
- Python: hub_tests/jump_settings_cases.py, hub_tests/browser_look_fixes_cases.py (new; the classes that run node skip where node is
  missing), glossary_help_cases.py, smalls_cases.py, display_choices_cases.py.
- Whole suite in the cloud copy after merging the three branches: see docs/in-progress.md.

## Risks and what no test shows

- The Settings menu's order relies on the order the scripts add their entries (expected: Keyboard shortcuts, All settings, Appearance,
  Name logo and links, line, Sign-in and passkeys, Alerts and notifications, What's new, Help).
- The tile rule works from real box positions; the test gives them by hand.
- A panel that the hub hides only after its tab has loaded can be offered by Jump to once; choosing it lands on the tab.
- Left alone: "Comes back next" on a computer heading, the per-project New task rows on Home and pop-up Cancel buttons are still
  borderless; on Status tiles that are buttons, a press on the underlined word opens the tile's pop-up and the tip together.
