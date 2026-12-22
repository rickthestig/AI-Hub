# Quality-of-life pass, hub 1.210.1 (2026-12-21)

Owner: Claude Duet. Cause: Erek, Dec 21 2026: "let's cook up some QoL improvements to the hub ... how it looks in a browser, the positioning
of items, how to better make it more accessible to users and more generic rather than hyper specific to me". Audit and what is left:
docs/audits/qol-2026-12-21/README.md. Tracking: QOL.

## What changed

- static/js/base.js: toastHost (toasts inside the modal pop-up in use, back to the page on its close), toastMs (reading time by length),
  apiUnreachable (plain words for a request that never left; still a TypeError whose message keeps the word "connection", which
  projects.js projectLost and pending-outcomes.js poLost read), no light dismiss of a wide pop-up once something was typed in it.
- static/js/polish.js (new, after route.js): tab title per view and project (hub-identity.js calls polishTitle with the hub's name),
  drafts of #summary, #prompt, #next-steps, #handoff-note and #handoff-agent kept per project for the visit, aria-label from the
  placeholder for a field with no name, aria-current on .file, .fx-row and .history-item rows with class selected, and Home's problems
  copied to #home-state-said (index.html: #home-state is aria-live off).
- static/js/board.js: boardLoadNote and boardLoadMissing (the read failed: a note with Retry above the board, the board kept),
  boardAddDraft (Add keeps unsent title and detail), boardAgo in days after two days, neutral placeholders and help text.
- static/style.css: --faint (dark #909baa, light #5f6874), dark --danger-strong #cf3438, focus ring for tick boxes and the like,
  .pick-file and .sr-only, 16px fields on coarse pointers, toast close hit area, dialog max-height in dvh, tab bars static on phones and
  in short windows, sidebar scroll in short windows, table.data, a print block. static/settings-menu.css: Settings tab bar and parts bar
  static below the side-menu widths, side menu scrolls. portal_tests/palette_contrast.py: the two --faint values it checks against.
- static/index.html: three file pickers class pick-file in place of hidden, the Home status pair, the polish.js tag, two wordings.
- Wording only: share-links.js, connections.js, task-inbox.js, prompt-handoffs.js, integrations.js, sso.js, login-setup.html,
  hubweb/recover.py, hubstore/computers.py, hubstore/hub_assistant.py. Counts: memories.js, detail.js, history.js (countNoun, new in static/js/helpers.js).

## Checks

- portal_tests/polish_test.js (new; hub_tests/portal_cases.py test_quality_of_life_helpers), every other portal node test, the full suite
  in the cloud copy (same results as the revision before it), then the full suite and the layout check on eg-server's deploy gate.
- Revisions 942 and 943 did not go live: 2309 tests passed, then the layout check stopped on a project's History tab. The three counts
  called plural(), which is private to widgets.js (it wraps itself in a function), so a project with files did not draw. Fixed in the
  next revision with countNoun in helpers.js. portal_tests/private_names_test.js (new, run by the same test) reads every script
  index.html loads and fails when a shared script calls a name that only a wrapped script defines.

## Risks

- Nothing here was seen in a real browser before saving: the cloud session has none, and the layout check does not open pop-ups, use a
  touch pointer or print. To look at first: a toast raised inside the docked task pop-up and inside the phone file editor; the three
  file-pick buttons (look and focus ring); Settings between 761 and 1179 px now that its tab bar scrolls away; 16px fields in dense rows
  on a phone.
- :modal and :has() are used (Chrome 105, Safari 15.6, Firefox 121); an older browser keeps the old behaviour for those two rules.
- The page-wide observer in polish.js runs on every redraw; it does a class check and a few selector matches per change. Watch the board
  on a slow phone.
- The portal's scripts only run together in the layout check: a unit test of one script cannot see a name that another script does not
  share. private_names_test.js covers that one kind of mistake, not every undefined name.
- A message with no word "connection" from apiUnreachable would stop the create form reading a lost answer; polish_test.js pins both.
