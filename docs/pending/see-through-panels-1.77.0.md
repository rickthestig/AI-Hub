# See-through panels - 2026-12-07 (Claude Duet)

Hub 1.77.0 (client unchanged). Erek asked for optional transparency for the tiles, the sidebar and the like. Portal only: no new ops,
tables or settings on the hub; the choice is kept in each browser, like Theme, Colours and the texture.

- Colours dialog (static/app.js; sidebar Settings, Colours, or Jump to "See-through panels"): a new "See-through panels" group with
  See-through Off (the default), Light, Medium or Strong, and Blur behind On (default) or Off, shown once See-through is on. Kept as
  `aihub-glass` (off|light|medium|strong) and `aihub-glass-blur` (on|off); static/js/theme-boot.js sets html[data-glass] and
  html[data-glass-blur] before the page is drawn, so every page that loads palettes.css and theme-boot.js follows it (the portal, /classic,
  a person's own page, Alerts, Sign-in and passkeys).
- What goes see-through: the sidebar, panels, project cards, the glance tiles, the newest-skill cards, the big Status figures (not one marked
  bad) and the file pane; pop-ups (every dialog, the Jump to box) and their footers. Inputs, buttons, the boxes inside a panel, the Settings
  menu, archived cards and the panels inside a pop-up (which have no background of their own) stay as they were;
  a newest-skill card keeps its solid hover tint.
- Readable whatever is behind: portal_tests/palette_contrast.py works out, for every colour theme (Default included) in dark and light, how
  much each level may let through (`--glass-light|medium|strong` for page panels, `--glass-pop-*` for pop-ups, as the surface's solid share).
  It assumes the worst background with no blur at all: for page panels the page background with the theme's washes and a Bold texture in its
  brightest or darkest colour; for pop-ups anything on the page (text, the accent, surfaces) under the dialog backdrop. Body text keeps 7:1,
  and second-level, muted, accent and status text 4.5:1 (or what they had on the solid surface, if less). Levels are 15%, 30% and 45% at
  most; a theme that can't take that much gets less (Strong may equal Medium there). 7786 checks, all pass.
- A system that asks for less transparency (prefers-reduced-transparency) or more contrast, forced colours and print get solid panels
  whatever the choice, and the dialog says so then.
- Tests: hub_tests/glass_cases.py (palettes.css is the generator's output, levels per theme, the rules, theme-boot defaults, the dialog and
  Jump to). The layout check has a see-through round at each width and scheme (Violet Daybreak, Halftone Bold, Strong): projects, Settings
  and the Colours dialog, that the sidebar is see-through then, and solid again with more contrast asked for.
- The generator now caches its colour maths (it checks six times as many pairs and still runs in about two seconds).
- Not tried by hand: how it looks and how smooth it scrolls in a real browser, above all with a texture and many project cards (the blur is a
  backdrop-filter on each card), Safari and Firefox, and a real reduced-transparency setting.
