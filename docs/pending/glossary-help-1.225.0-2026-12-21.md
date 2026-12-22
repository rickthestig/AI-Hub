# Glossary, help on the hub's words and the guides in the portal (hub 1.225.0, 2026-12-21)

Q-26 and Q-27 and feature idea 5 of docs/audits/qol-2026-12-21/usability.md. For people: docs/help-and-glossary.md and
docs/releases/1.225.0.md. No schema change, no client change.

## Files and why

- static/js/glossary-terms.js (new): the table, 35 entries (id, term, short, long, also, match, doc, anchor, skipIn, onlyIn). Meanings were
  written from the feature's code or guide. Words too ordinary to mark are left out of `match` on purpose (worker, task, key).
- static/js/glossary.js (new): marks the words (a walk that decides at each element; state: host, list, panel, view, table), the tip,
  the switch (`aihub-gloss`, 'off' or absent), a MutationObserver that queues only what was added and marks in idle time, 8 ms slices.
  Text is wrapped, never rewritten: the word in `span.gloss-term`, and where the word is only part of a text node the whole node in a
  plain `span.gloss-wrap`. The second span is there because buttons and tick-box labels are flex boxes (`button{display:inline-flex;
  gap:7px}`, `label.inline`): text split into pieces would become separate flex items, losing the spaces between them.
- static/js/help.js (new): the Help pop-up (Glossary, Guides, one guide), its addresses, the Settings menu entry, the Settings, General
  panel. It wraps `routeHash` and `routeGo` (static/js/route.js is not edited): `#help...` opens Help, and Help reports its place while
  open. `helpOpen(to)` is the way in for other scripts (a shortcut sheet, say).
- hubweb/help_docs.py (new): `help_docs_list`, `help_doc_read`. Registered in hubweb/operations.py (ADMIN, UNAUDITED). It adds both names
  to every role of hubstore/admins.py ROLE_OPS and to hubstore/demo.py's visitor reads from its own file, the way hubstore/peer_hubs.py
  adds its reads, so neither of those files is edited.
- static/index.html: three script tags after route.js (glossary-terms.js, glossary.js, help.js).
- static/style.css: one block at the end.
- static/js/markdown.js: a link to another file passes the heading on (`ctx.open(path, anchor)`; file previews ignore the second value).
- static/js/settings-page.js: Find a setting reads a label through `glossOwnText` (it read `label.firstChild.nodeValue`, which a marked
  word cuts short).
- static/js/prefs-sync.js: `SYNCED.add('aihub-gloss')` on a line of its own.
- static/js/views.js, static/ui/command-palette.js: Board and Status headings as the sidebar has them; Jump to gets "Help: glossary and
  guides" and lists Board.
- release/build_package.py: ships docs/help-and-glossary.md.
- docs/security-overview.md: one entry under What guards each request for the two reads (its links must start with `../` and name a
  file a package carries: hub_tests/supply_chain_cases.py checks it).
- hub_tests/glossary_help_cases.py, portal_tests/glossary_help_test.js (new), test_hub.py (the import).

## Checks run

- `node portal_tests/glossary_help_test.js`: passes. The table (whole entries, one owner per word, every guide and heading exists); what is
  marked and what never is; once per panel; nothing changes a character; redraws; off and on; unknown elements; 400 panels with 10,000
  rows marked in about 0.1 s and a 30-panel redraw in about 15 ms on the stand-in page; where the tip goes; the tip with focus, Tab,
  Escape, tap; Help end to end with the real Markdown renderer (addresses, find, guides list, links, headings, a missing guide, a hub
  that cannot list guides).
- `python3 -m unittest test_hub.GlossaryHelpTests`: 8 pass (allow-list, 42 refused paths without touching the disk, a copy with few
  guides, a link out of the folder, the size cap, the portal and a computer's key over HTTP, a demo hub visitor, wiring).
- `node portal_tests/private_names_test.js`, `python3 portal_tests/palette_contrast.py`: pass.
- Whole suite, cloud copy, run twice: the same failures and errors as the baseline (EndToEnd MCP cases, the client suite,
  test_task_wrap), 2317 run. In both runs, under load from other work on the machine, the client suite showed as an error (its time
  limit) instead of a failure; alone it fails as in the baseline. The second run also caught the security overview's link form, fixed.

## Not tried in a real browser (nothing here was)

- The tip: hover timing, the popover (top layer) inside a modal pop-up, the placement on a phone, Escape inside a pop-up (it must close
  only the tip: the handler cancels the keydown in the capture phase), Tab from a word into Learn more and on.
- The underline inside tab buttons and tick-box labels (the reason for `gloss-wrap`): check "Skills and memories" and "Tasks and board"
  in Settings, and "Include the Agent Kit" on Connect devices, for lost spaces or new gaps.
- The layout check. The scripts add nothing visible at load except the panel on Settings, General and the underlines.
- Screen readers: a word has role="term", tabindex 0 and aria-describedby to a hidden element with its meaning.

## Risks

- **Text from people in help-styled elements.** The scripts cannot tell the portal's wording from data when both are a `p.muted` built
  by script. Lists of rows, cards, pop-up titles, previews and about 90 classes are left alone, and so is any element the page ships
  empty. A note shown as `el('p', note, 'muted small-note')` straight in a panel would still get a word underlined. Put
  `data-gloss="off"` on such an element or its box when one is found.
- **More Tab stops.** Each marked word outside a button is a Tab stop, at most one per word per panel. The switch removes them all.
- **Other scripts and the spans.** Code that reads `element.firstChild.nodeValue` of a heading, label or help sentence would get a
  shorter text while a word is marked; one such place existed and now uses `glossOwnText`. `textContent` is unchanged.
- **Names.** Top-level names start with gloss, GLOSS, help and HELP, and one is `GLOSSARY`; another script using a `help` name would clash.
- **Words in a panel after a redraw.** Only what was added is looked at, so when the sentence that carried a word's one mark is redrawn
  without it, another use of that word in the same panel stays unmarked until that part is redrawn too.

## Left out, and why

- The `?` shortcut sheet is another change; Help offers `helpOpen()` for it and does not depend on it.
- Guides the Glossary points at that a package does not ship: docs/cost-ledger.md, docs/proposed-changes.md, docs/provenance.md,
  docs/recipes.md, docs/start-pages.md, docs/work-log.md. Help then shows the word instead of the guide. Adding them to
  release/build_package.py is a packaging decision (docs/work-log.md names the first installation's computers three times).
- Pictures in guides are not loaded (the renderer shows only pictures of the same project).
- Q-26, not changed because each is more than a clearly safe rewording (tests and guides name these buttons, and some mean different
  acts): "Look now" (board.js, git-link.js, lessons.js, trackers.js) and "Check now" (board.js, deps.js, updates.js) ask for work,
  "Look again" (deploy-targets.js, setup-discovery.js) and "Check again" (board-views.js, policy-code.js, profiles.js) read again;
  "Drop" (approvals.js, board.js, lessons.js, trackers.js), "Forget" (deploy-targets.js, setup-discovery.js), "Clear it" (widgets.js),
  "Withdraw" (board.js, prompt-handoffs.js, sso.js, task-inbox.js) and "Take ... off the list" (deps.js) beside Remove and Delete;
  "Done" (app.js, integrations.js, me-chat.js) beside Close; "Apply" (views.js), "Keep" (lessons.js, me-memories.js, memory-tidy.js)
  and "Save settings" (seven files) beside Save; the audit trail's kind label "Agent board" (audit.js). docs/help-and-glossary.md has
  the table of one word per act for new buttons.
