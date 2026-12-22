# In-portal questions, hub 1.211.0 (2026-12-21)

Step 1 of 2 for Q-05 and Q-10 of docs/audits/qol-2026-12-21/usability.md: shared promise helpers, and every native `prompt(` and `alert(`
of the portal replaced. Step 2 (another change, on top of this one) converts the remaining standalone `confirm(` calls file by file.

## What changed

- static/js/ask.js (new; in index.html right after base.js, and in alerts.html, clashes.html, setup-guide.html, login-setup.html and
  me.html before their own scripts): `askYesNo`, `askText`, `askChoice`, `askForm`, `askTyped`, `tell`. Plain top-level functions (the
  script does not wrap itself, so every later script can call them); every other name starts with `ask` or `ASK_`. It needs nothing from
  base.js at load and uses `openDialog`, `shut` and `toastHost` when they exist, so the separate pages can load it as it is. One
  `<dialog class="ask-dialog">` is built per question and removed when it closes; questions queue (askState.chain).
- static/style.css: one block at the end, `/* ---- In-portal questions (hub 1.211.0) ---- */`. Theme variables only.
- Converted call sites (25 prompts, 21 alerts, and the 8 confirms that shared a handler with one of them):
  connections.js (key permissions: askForm with a choice and a date with `none:'No expiry'`), usage-cost.js (budget and quota: askForm),
  actions.js and data-rules.js (deleting a project or a person: askTyped on the name; the project's id is still accepted through
  `accept`), groups.js, scratchpad.js, locks.js, detections.js, key-hygiene.js (askText, and askYesNo for the hub's warning),
  file-editor.js (the new file's name, checked in the pop-up), board-views.js (task group, then askYesNo for the bulk act),
  offline-reconcile.js (the copy fallback is a tell), board.js (acceptance notes, evaluation set, pause reason, the offline task title,
  drift exception as askForm; lab run, rehearsal, drift plan and job revoke results as tell; 13 `catch(e){alert(e.message)}` and four
  plain alerts are `notice(text,true)`).
- Tests: portal_tests/ask_test.js (new), hub_tests/ask_cases.py (new, imported at the end of test_hub.py). Stand-ins renamed in
  worklog_tools_test.js, window_state_test.js, board_views_test.js and offline_reconcile_test.js (`prompt` became `askText`, `askYesNo` or
  `tell`). hub_tests/clashes_cases.py: clashes.html now has three script tags.

## Converting a confirm (step 2)

`if(!confirm(x))return` becomes `if(!await askYesNo({text:x,yes:'Revoke key',danger:true}))return`; `askYesNo(x)` with a plain string
also works. The handler must be `async`. ask_test.js fails when a question is not awaited (`if(!askYesNo(...))` is always "yes") and when
a script no longer parses (an `await` outside an async function). Keep a native call only where the answer is needed before the function
returns (a `beforeunload` handler, an `onclick` that returns false); none of the calls converted here was of that kind.
Pass `title` for a short heading and keep the long explanation in `text`; without a title the text itself names the pop-up.

## Focus after a question

A button made with `busyHandler` or `bButton` is disabled while its handler runs, so when the question closes the browser cannot put focus
back on it. `askRefocus` tries again for about four seconds, only while focus is nowhere. For that reason ask.js removes its dialog from
access-keys.js's `accOpeners`: that script would act at once, find the opener disabled, move focus to the next row's button and say "The
item you opened is no longer in this list." When the opener was drawn again meanwhile, askRefocus asks `accBackTarget` for the same
control (without that message).

## Checks

- `node portal_tests/ask_test.js`: each helper's answer for its button, Cancel, Escape and a close from outside; required, number, date,
  length and the caller's own check shown in the pop-up; Enter and Ctrl+Enter; focus on the field, or on Cancel for a risky question;
  focus back (also to a button that was disabled, and never taken from where the person moved it); one at a time; a question over an open
  modal pop-up; with base.js's helpers and without them; key permissions, the two deletes and a key's networks run with stand-in answers.
  Guards: no `prompt(` or `alert(` call in any script under static/, static/js/ and static/ui/ except highlight.js (strings, comments and
  another object's own `.prompt()` are not calls; `confirm` is allowed for now), every question awaited, each page's scripts fit together
  as one program, ask.js declares no name another script declares.
- `python3 -B -m unittest test_hub.AskQuestionsTests` (3 tests), every wired portal node test, `node portal_tests/private_names_test.js`,
  `python3 portal_tests/palette_contrast.py`, the full suite in the cloud copy.

## Risks and what was not tried

- No real browser here. The stand-in page models events, modal stacking and focus, not layout or a browser's own dialog rules. Not seen:
  the look at 390 px and in the light theme, the date box and its No expiry button in Safari and Firefox, a long `tell` list scrolling,
  a question over the docked task pop-up and the full-screen file editor on a phone, a toast raised while a question is open.
- The portal's "access-keys" focus layer and ask.js both restore focus; the hand-over between them (above) is tested only with stand-ins.
- A question waits about 150 ms (the closing animation) before its answer reaches the handler. A handler that asked and then read a
  value from the page reads it a moment later than it did with the browser's blocking box.
- Left native on purpose: `installer.prompt()` in static/alerts.js is the browser's install offer for the app, not a text box.
- Still native: every standalone `confirm(` (step 2).
