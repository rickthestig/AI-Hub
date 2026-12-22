# AI Hub portal: layout, positioning and responsive audit (from source)

Date: 2026-12-21. Read-only audit of `static` (no browser was available). Nothing under `the repository` was changed.

Files read: `static/index.html`, `static/style.css` (1,339 lines), `static/settings-menu.css`, `static/ui/ui.css`, `static/ui/extras.css`, the non-palette tail of `static/palettes.css` (lines 300-367), `static/app.js`, `static/js/{base,views,helpers,home,home-calm,widgets,board,board-views,settings-page,detail,project-tools,approvals,file-editor,file-explorer}.js`, `static/ui/command-palette.js`, and `portal_tests/layout_check.py`.

How to read this: every item says what a user sees, the evidence (file:line and a quote), a minimal fix, and the risk of the fix. "Inferred" means the claim follows from the CSS and DOM code by arithmetic or by the CSS rules, and was not seen in a browser. Pixel figures for text (tab widths, rows of wrapped buttons) are estimates and are marked as such.

## What the automated layout check does not cover

`portal_tests/layout_check.py` opens the views at 2560, 1400 and 390 px (Home also at 980), 900 px tall, and fails on page-level sideways scroll, form controls narrower than 40 px or outside the window, a control wider than its wrapper, and overlapping controls inside eight row classes (`ROWS`, line 20).

It cannot see any of the following, which is where the findings below come from:

- Widths between 391 and 1399 px (other than Home at 980), and any height other than 900 px.
- Anything in a pop-up that sticks out or scrolls sideways: the probe looks at `main input, main select, ... main button` (line 32) and at `document.documentElement.scrollWidth` (line 31); pop-ups are appended to `<body>` and sit in the top layer.
- Pop-ups it never opens: the board's task pop-up, Add to the board, the Work Log, the command palette, the decision page, the file editor, the file and skill and memory pop-ups, New project, Customize navigation, the widgets Customize pop-up.
- Text: squeezed text columns (only Home's row titles are measured, line 241), clipped or truncated text, line length.
- Sticky and fixed elements covering each other or covering content; z-order; toasts.
- Loading, empty and error states (the seed gives every view data).
- Touch target size, the iOS focus zoom, printing.

---

## Findings, ranked by user impact

### 1. Error and success toasts are hidden behind any open pop-up (high)

What the user sees: an action inside a pop-up fails (for example pressing "Send to the agent" with an empty reply, which throws "Write your reply first.") and nothing seems to happen. The toast is drawn bottom right of the page, under the pop-up's backdrop. With the task pop-up docked at the right (1280 px and wider) the toast is completely covered by it. On a phone a tall pop-up covers it too; with a short pop-up it shows dimmed behind the 62% backdrop.

Evidence:
- `static/style.css:390` `.toasts{position:fixed;right:20px;bottom:20px;z-index:60;...width:min(420px,calc(100vw - 32px));pointer-events:none}`
- `static/index.html:20` the toast region `<div id="notice" class="toasts" ...>` is inside `<main>`.
- `static/js/base.js:105` `d.showModal();` (every pop-up goes through `openDialog`; 24 `openDialog(` calls and 6 direct `showModal()` calls, 0 non-modal `.show()`). A modal `<dialog>` is in the browser's top layer, above every `z-index`.
- `static/js/base.js:100` `function run(fn){return async e=>{...try{await fn(e)}catch(err){notice(err.message,true)}}}` and `static/js/board.js:525` `if(!msg.value.trim())throw Error('Write your reply first.');`
- `static/style.css:1274` `#board-task-dialog.bv-inspector[open]{margin:0 0 0 auto;width:min(640px,44vw);height:100dvh;...}`: the docked panel fills the right 563 to 640 px from top to bottom; the toast is 420 px wide at `right:20px`.

Minimal fix: in `notice()` (base.js:41) put the toast region inside the pop-up that is open: `const host=[...document.querySelectorAll('dialog[open]')].pop()||$('main');if(box.parentNode!==host)host.append(box);` before the toast is added (the next toast after the pop-up closes moves it back to `main`). A `position:fixed` child of a modal pop-up is drawn in the top layer with it. The alternative, `popover="manual"` on `#notice` with `showPopover()`, also puts it on top, but the page outside a modal pop-up is inert, so the toast's close button could not be pressed.

Risk: low to medium (with see-through panels on, the pop-up is the containing block, so the toast sits at the pop-up's bottom right instead of the window's; check the live region is still announced after it moves).

### 2. On iPhones every text field zooms the page when it gets focus (high on phones)

What the user sees: tapping a search box, filter, select or form field on iOS Safari zooms the whole page in; the sticky top bar and tab bar then no longer fit and the page has to be pinched back.

Evidence:
- `static/style.css:158` `input,textarea,select{...font:inherit;font-size:14px;...}` (iOS zooms on focus when the control's font size is under 16 px).
- Smaller still: `static/style.css:334` `.mode-select{...font-size:12.5px...}`, `static/style.css:1038` `.fx-tools input[type=search]{...font-size:13px...}`, `static/ui/extras.css:36` `.order-select{...font-size:13px}`.
- The code already knows the rule but applies it in two places only: `static/style.css:1123` `.ed-code{font-size:16px}   /* 16px keeps phones from zooming in when the text gets focus */` and `static/ui/extras.css:19` `.cmdk-input{...font-size:16px...}`.
- `static/index.html:1` `<meta name="viewport" content="width=device-width,initial-scale=1">` (zoom is, rightly, not disabled).

Minimal fix: `@media (max-width:760px){input:not([type=checkbox]):not([type=radio]),textarea,select,.mode-select,.order-select,.fx-tools input[type=search]{font-size:16px}}` at the end of style.css.

Risk: low (controls grow by about 3 px in height on phones only; rerun the layout check at 390 px).

### 3. Sticky tab bars wrap onto several rows and stay stuck; on Settings two sticky bars sit on the same line (high on phones and tablets)

What the user sees:
- Phone, Settings: the top bar (logo and nav strip), then the "Find a setting" box, then 14 or 15 tabs wrapped onto about 4 or 5 rows, all stuck to the top while the page scrolls. Estimated about 90 px + 58 px + 230 px, roughly 40 to 45% of an 844 px tall phone and over half of a 667 px one (inferred; the row count depends on the font).
- Phone, project page: six tabs wrap to two rows (about 96 px) under the 90 px top bar.
- Settings between 761 and 1179 px wide: the 15 tabs wrap to about three rows and stick; a tab with parts (Security, Data, People, Teamwork, Integrations, Your account) adds a second sticky bar with the same `top` and the same `z-index`, which slides up over the search box and first row of the main tabs.
- Between 761 and 1439 px the row of parts starts 20 to 58 px to the right of the panels under it (it keeps the tab bar's side padding but loses the matching negative margin).

Evidence:
- `static/style.css:271` `.subnav-wrap{position:sticky;top:0;z-index:10;margin:0 calc(-1 * clamp(20px,4vw,64px)) var(--s5);padding:0 clamp(20px,4vw,64px);...}`
- `static/settings-menu.css:83` `.subnav-wrap .subnav{flex-wrap:wrap;padding:6px 0;gap:4px}` (not inside a media query: every tab bar wraps at every width).
- `static/style.css:485` `.subnav-wrap{top:var(--topbar,0px);margin:0 -16px var(--s4);padding:0 8px}` (phones).
- `static/js/settings-page.js:146` `const SETTINGS_TABS=[['general','General'],['account','Your account'],... ['plugins','Plugins']];` (15 tabs).
- `static/js/settings-page.js:923` `settingsTabs.wrap.prepend(search,results);` (the search box and its results are inside the sticky bar).
- `static/js/settings-page.js:10` `const wrap=el('div',undefined,'subnav-wrap view-tabs')` and `:203` `t.wrap.classList.add('settings-subnav')` (the parts bar is a second `.subnav-wrap`).
- `static/settings-menu.css:123` `.pane.has-subs>.settings-subnav{margin:0 0 var(--s4)}` (margin reset, padding and stickiness kept until the 1440 px rule at line 129).

Minimal fix:
1. `@media (max-width:1179px){#settings-view.settings-page>.subnav-wrap{position:static}}` and `@media (max-width:1439px){.pane.has-subs>.settings-subnav{position:static;padding:0;background:none;-webkit-backdrop-filter:none;backdrop-filter:none;border-bottom:0}}`.
2. `@media (max-width:760px){.subnav-wrap{position:static}}` for the other bars, or keep one row: `.subnav{flex-wrap:nowrap;overflow-x:auto}` with an edge fade.

Risk: low for 1 (CSS only); medium for the single-row variant (the phone rule at `settings-menu.css:25` was added because a scrolling row hid the last tabs).

### 4. Between 761 and about 1100 px there is neither the phone nor the desktop layout (high on tablets and narrow windows)

What the user sees: widening a window from 760 to 761 px makes the content narrower, from 728 px to 488 px, because the 212 px sidebar appears. From 761 to about 1100 px the page uses desktop row layouts inside a 490 to 700 px column: rows that keep their buttons beside the text, a project heading that gives the name 45% of the width, two-column field pairs, a file list beside a preview from 901 px. An iPad in portrait (768 or 820 px) gets a 495 or 542 px content column.

Evidence:
- `static/style.css:460` `@media (max-width:1000px){aside{width:212px;padding:24px 12px}main{margin-left:212px}}`
- `static/style.css:113` `main{margin-left:248px;padding:44px clamp(20px,4vw,64px) 40px;...}` and `:471` `main{margin:0;padding:24px 16px 32px}` (760 and under). At 761: 761 - 212 - 2 x 30.4 = 488 px. At 760: 760 - 32 = 728 px.
- The stacked treatments exist only at 760 and under: `static/style.css:493-495` `.token-row{flex-wrap:wrap}` `.row-ico{display:none}` `.row-actions{width:100%}`; `:481` `.project-heading{flex-direction:column;...}`; `:477` `.field-pair{grid-template-columns:1fr}`.
- Still on above 760: `static/style.css:333` `.row-actions{...flex:none;...max-width:60%}`, `:264` `.ph-side{...flex:none;max-width:55%;...}`, `:529` `.files-split{display:grid;grid-template-columns:minmax(220px,1fr) minmax(0,1.5fr);...}` (one column only at 900 and under, by window width, line 547).
- `portal_tests/layout_check.py:16` `WIDTHS = (2560, 1400, 390)`.

Minimal fix: move the sidebar-to-top-bar switch and the stacked row rules from 760 to 900 px (one find-and-replace of `max-width:760px` to `max-width:900px` across style.css, settings-menu.css, extras.css `min-width:761px` to `901px`, clashes.css, and `history.js:73`), or keep 760 and add an icon-only sidebar (64 px) from 761 to 1100. Add 820 and 1100 to `WIDTHS` in the layout check either way.

Risk: medium (the breakpoint is used in 20 places; an icon rail is new markup-free CSS but needs the nav labels hidden accessibly).

### 5. The "docked" task pop-up is a modal that covers the right side of the board, including the columns people open cards from (medium to high)

What the user sees: at 1280 px and wider, opening a card puts a panel over the right 563 to 640 px. The board behind it is dimmed and cannot be clicked. At 1280 px only the first column and most of the second stay uncovered; at 1920 px about two and a half of four. Cards in Review and Needs you (the third and fourth columns) are always under the panel, so the card just opened is not visible beside its detail.

Evidence:
- `static/style.css:1273-1277` `@media (min-width:1280px){#board-task-dialog.bv-inspector[open]{margin:0 0 0 auto;width:min(640px,44vw);height:100dvh;max-height:100dvh;...}#board-task-dialog.bv-inspector::backdrop{background:rgb(4 6 9/.28)}...}`
- `static/js/board.js:572` `openDialog(d);` and `static/js/base.js:105` `d.showModal();` (modal, so the rest of the page is inert).
- `static/js/board-views.js:10` (comment) "on a wide screen it sits at the side, with the board left in view".
- Geometry at 1280 (inferred): sidebar 248, main padding 51, panel padding 24, four columns of 211 px starting at x = 323; the panel starts at x = 717.

Minimal fix: dock only where three columns stay clear, and make the panel narrower: change the query to `@media (min-width:1600px)` and the width to `min(560px,34vw)`. Fuller fix: open it with `d.show()` (non-modal) at those widths and add `body:has(#board-task-dialog.bv-inspector[open]) main{margin-right:min(560px,34vw)}` so the board reflows beside it.

Risk: low for the breakpoint change; high for the non-modal version (focus handling, Esc, the backdrop click and the board's own width rules all change).

### 6. The task pop-up's footer can hold a dozen buttons with several primaries, wraps to many rows and never scrolls (medium to high)

What the user sees: a footer with, depending on the task, Check again, Approve, Approve tools, Edit tools, Decline tools, Add as one task, Move to review, Restart with current settings, Pause, Ask before it runs, Don't use tools, Review again, Back to To do, Mark done, Cancel task, Remove, Previous, Next, Close. In the 563 to 640 px docked panel that is three or four rows; in a 358 px phone pop-up five or more rows (about 200 px, inferred), which is taken from the scrolling body. Up to four buttons are green primaries at once (Approve, Approve tools, Move to review, Review again), plus "Send to the agent" in the body.

Evidence:
- `static/js/board.js:535-571`, for example `:535` `if(t.needs_yes)acts.append(bButton('Approve','sm primary',...` `:538` `acts.append(bButton('Approve tools','sm primary',...` `:549` `if(boardCanMove(t))acts.append(bButton('Move to review','sm primary',...` `:560` `if(again)acts.append(bButton('Review again','sm primary',...` `:571` `const close=el('button','Close','sm');...acts.append(close);`
- `static/js/board-views.js:221-226` adds Check again, Previous and Next.
- `static/style.css:129` `.actions{display:flex;justify-content:flex-end;align-items:center;gap:var(--s2);flex-wrap:wrap}` and `:411` `dialog.wide>.actions{padding:var(--s3) var(--s6);border-top:1px solid var(--line);margin:0;...}` (a flex sibling of the scrolling `.dialog-body`, so it does not scroll).

Minimal fix: keep at most one primary and Close in the footer and move the rest into a "More" menu (the `.hc-menu` pattern already exists), or as a stopgap give the footer `max-height:30vh;overflow:auto` and order the buttons: navigation (Previous, Next) left with `margin-right:auto`, the one primary last before Close.

Risk: medium (button order is behaviour people know; the menu needs keyboard handling, which `.hc-menu` already has).

### 7. The Board is a blank page while it loads, and stays blank with no message if the read fails (medium to high)

What the user sees: after choosing Board, only the title and the tab bar until the hub answers; if the request fails, the Tasks panel never appears and no error is shown.

Evidence:
- `static/js/board.js:86` `box=el('article',undefined,'panel');box.id='board-panel';box.hidden=true;   // shown once the hub answers (an older hub has no board)`
- `static/js/board.js:323-325` `const b=await api('board_list',{done:30}).catch(()=>null);` `const box=boardPanel();` `if(!b){box.hidden=true;return}`
- `static/index.html:59` `<section id="board-view" class="view" hidden></section>` (no placeholder).

Minimal fix: show the panel at once with skeleton rows in each column (`skelRows(3)` from base.js:23) and `aria-busy`, and on failure keep the panel and put the existing `.home-retry` row in it ("Tasks could not load" with Retry). Keep hiding only when `portalMay('board_list')` is false.

Risk: low.

### 8. No maximum line length or field width: text runs about 150 characters at 1400 px and about 300 at 2560 px; Settings fields are up to 1,640 px wide (medium)

What the user sees: on a full-width panel the small grey notes, history summaries and row text run edge to edge. Text inputs and selects in Settings span the whole panel (768 px at 1400, 1,644 to 1,864 px at 2560), including number fields that hold three digits.

Evidence:
- `static/style.css:113` `main{...max-width:1720px;...}` never applies: below 1800 px the main area is at most 1552 px wide, and `:591-592` `@media (min-width:1800px){ main{max-width:none}` removes it from 1800 px up.
- `static/style.css:70` `p{color:var(--muted);margin:var(--s2) 0 var(--s4)}` (no width limit). Limits exist only at `:115` `header p{...max-width:60ch}`, `:260` `.project-heading p{...max-width:70ch}`, `static/settings-menu.css:90` `:is(#settings-view,#pane-settings) .panel>.small-note{max-width:75ch;line-height:1.55}` and `static/style.css:1059` `.md-body{...max-width:860px}`.
- `static/style.css:158` `input,textarea,select{display:block;width:100%;...}`
- Widths (inferred): at 1400, 1400 - 248 - 112 = 1040 px of content, 992 px inside a panel; at 2560 (`:599-603` sidebar 280, padding 72) 2136 px of content, 2088 px inside a panel. Settings at 2560: 2136 - 224 = 1912 px, or 1692 px beside a parts menu.

Minimal fix: `.panel>p,.panel .small-note,.history-item p,.row-info small,.row-info .note{max-width:80ch}`; `:is(#settings-view,#pane-settings,dialog) :is(input:not([type=checkbox]):not([type=radio]),select,textarea){max-width:44rem}`; `input[type=number]{max-width:12rem}`. Delete the dead `max-width:1720px`.

Risk: low to medium (a few rows that rely on a full-width input, such as the search rows, are outside those selectors; check the Settings tabs at 1400 and 2560).

### 9. Things that stick or scroll to "the top" ignore the sticky tab bar and slide under it (medium)

What the user sees:
- Project, Files tab on a wide window: scrolling a long file list makes the preview pane stick 16 px from the top, under the 53 px tab bar, so the file name and the Enlarge and Download buttons are half covered (inferred).
- Board in List view: the "To do", "Underway" headings are meant to stay in view but stick behind the board's own tab bar on desktop and behind the wrapped tab bar on phones (inferred).
- Project shortcuts (Tasks, Deployment, Environment) and Markdown heading links scroll the target to 16 or 18 px from the top, under the tab bar.

Evidence:
- `static/style.css:531` `.file-pane{position:sticky;top:16px;...}` against `:271` `.subnav-wrap{position:sticky;top:0;z-index:10;...}`.
- `static/style.css:1264` `#board-panel.board-as-list .board-col-head{position:sticky;top:var(--topbar,0);background:var(--bg);z-index:1;padding:6px 4px}`; the board has a tab bar: `static/js/settings-page.js:127` `viewTabs('board','Board sections',[['tasks','Tasks'],['completed','Completed'],...`.
- `static/style.css:1191` `#project-release-status,#project-environment,#board-work-panel{scroll-margin-top:calc(var(--topbar,0px) + 18px)}`, `:1061` `.md-body .md-h{...scroll-margin-top:16px}`, and `static/js/detail.js:274` `section.scrollIntoView({block:'start'});`
- `static/js/views.js:15` sets `--topbar` to the phone top bar's height only: `...setProperty('--topbar',(getComputedStyle(side).position==='sticky'?side.offsetHeight:0)+'px')`.

Minimal fix: in `moveNavIndicator()` also set `--sticky-top` to `--topbar` plus the height of the visible view's `.subnav-wrap` when its computed position is sticky, and use `var(--sticky-top)` for `.file-pane{top:calc(var(--sticky-top,0px) + 16px)}`, the list headings, `.hc-updates` and the three `scroll-margin-top` rules.

Risk: low.

### 10. Panel titles come in three sizes; on Home, Board and Connect devices they are as large as the page title (medium)

What the user sees: on Home every panel heading ("Work queue", "Recent projects", "Needs your attention") is 22 to 28 px, the same as the page's "Home". The same on Board ("Tasks", "Sub agents") and Connect devices ("Your computers", "Add a computer", "Apps"). On Skills, Memories, Status, Settings and a project the panel headings are 17 px. Widget, Agents now and Approvals cards use 12 px capitals.

Evidence:
- `static/style.css:68` `h2{font-size:var(--fs-xl);...}` with `:26` `--fs-xl:clamp(22px,1.6vw + 12px,28px)` and `:526` `#page-header h1{font-size:var(--fs-xl);letter-spacing:-.02em;margin:0}`.
- `static/js/home.js:18` `head.append(el('h2',title));`, `static/js/home-calm.js:104` `const t=el('h2',title);`, `static/js/board.js:88` `t.append(el('h2','Tasks'),...`, `static/index.html:54` `<h2>Your computers</h2>`.
- `static/js/settings-page.js:249` `p.append(el('h3',title));`, `static/index.html:45` `<h3>Continue this project</h3>`, with `static/style.css:69` `h3{font-size:var(--fs-md);...}`.
- `static/style.css:642`, `:664`, `:921` `...h2{margin:0;font-size:var(--fs-xs);font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}`.

Minimal fix: `.panel>h2,.panel>.panel-heading h2{font-size:var(--fs-md);letter-spacing:-.01em;line-height:1.35}` placed before the three small-caps rules (which are more specific and keep winning).

Risk: low.

### 11. `h4` (144 uses) and `h5` (56 uses) have no base style (medium)

What the user sees: sub-headings inside panels and the Work Log come out at the browser's defaults: `h4` bold at the body size (15 px) with about 20 px above and below, `h5` bold at about 12.5 px with about 21 px above and below. Where a scoped rule exists the same level is 13 px with 16 px above, so the same kind of sub-heading differs from panel to panel.

Evidence:
- `static/style.css:66` `h1,h2,h3{color:var(--text);margin:0}` (no h4, h5 or h6).
- Scoped only: `static/style.css:695` `#usage-cost h4{margin:var(--s5) 0 var(--s2)}`, `:747` `#audit-trail-settings h4{margin:var(--s4) 0 0;font-size:var(--fs-sm);font-weight:600;color:var(--text)}`, `:758`, `:780`, `:858`, `:867` and `static/settings-menu.css:172`.
- Counts: `el('h4'` 144 times in `static/js/*.js` (46 in board.js), `el('h5'` 56 times, all in board.js; no CSS rule names `h5`.

Minimal fix: `h4{font-size:var(--fs-sm);font-weight:600;line-height:1.4;color:var(--text);margin:var(--s4) 0 var(--s2)}` and `h5{font-size:var(--fs-xs);font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);margin:var(--s3) 0 var(--s1)}` next to line 69; the scoped rules keep winning where they exist.

Risk: low (the scoped rules have higher specificity; look once at the Work Log and Status).

### 12. The main action is in a different place, size and style on each view (medium)

What the user sees: New project is top right in the page header on Home and Projects only. The Board's Add is a small green button inside the panel, fourth in a row of chips. Skills, Memories and Settings put the green button at the bottom left of a form. "Add a task" is called New task (grey, normal size) on Home, New task (green, small) on a project, New task (grey, small) on Home's project rows, and Add (green, small) on the Board. Refresh has four forms. Two nav items do not match their page titles.

Header and top-of-view actions as built, in order:

| View | Page title | Where | Actions, in DOM order (style) |
|---|---|---|---|
| Home | Home | page header, right | New task (`ghost`), New project (`primary`, icon). Simpler Home: New (`primary`, menu) |
| Home | | row under the header | status text, Try the simpler Home (`chip`), Refresh (`ghost sm`, no icon) |
| Projects | Projects | page header, right | New project (`primary`, icon) |
| Projects | | search row | search box, kind select, Search (default), Refresh (`ghost`, icon and word) |
| Project | none (header hidden) | heading, right | revision badge; Archived pill, Compare with latest, Restore this revision (`primary`), Archive, Delete project (`danger`) |
| Project | | shortcuts row, right | New task (`primary sm`), Tasks, Deployment, Environment, pinned tools, Tools (`ghost sm`) |
| Board | Agent board (nav: Board) | Tasks panel heading, right | Board, List (`chip`), Select (`chip`), Add (`sm primary`), Look now (`sm ghost`), Work Log (`sm ghost`), Card detail select |
| Connect devices | Connect devices | panel, top left | Update all computers (default), Include the Agent Kit tick |
| Skills | Skills | forms, bottom left | Scan repository (`primary`); Add pasted skill (default) |
| Memories | Memories | At a glance panel, bottom left | Add a memory (`primary sm`), Memories to check (`sm`); form: Save memory (`primary`) |
| Status | Hub status (nav: Status) | Overview heading, right | Refresh (`ghost`, icon and word) |
| Settings | Settings | each panel, bottom left | Save in four styles: `primary` 27, `primary sm` 10, default 8, `sm` 6 |
| Pop-ups | | footer, right | Cancel then the primary (New project, Add to the board, Customize navigation); the restore preview has Restore (`primary`) before Close |

Evidence: `static/index.html:19` (header), `:27` (search row), `:35` (project actions), `:63` (Status); `static/js/views.js:7` `board:['','Agent board','']`, `:10` `status:['','Hub status','']`, `:34` `$('new-project').hidden=['connections','board','skills','memories','status','settings'].includes(name);`; `static/js/board.js:105-108` `acts.append(bButton('Add','sm primary',()=>boardAdd()), bButton('Look now','sm ghost',...), bButton('Work Log','sm ghost',...)); acts.append(selector);`; `static/js/board-views.js:125` `if(acts)acts.prepend(sw,sel);`; `static/js/detail.js:277` `action('New task',...).className='primary sm';`; `static/js/home.js:220` `const start=el('button','New task','ghost sm');`; `static/js/settings-page.js:1137` `el('button','Add a memory','primary sm')`; `static/index.html:70` `<button id="diff-restore" class="primary" ...>Restore</button><button id="close-diff" ...>Close</button>`.

Minimal fix: give every view its main action in `#page-header .actions` through one helper (`headerActions(view, [...])` called from `view()`): Board: Add task; Skills: Add skill (opens the Add tab); Memories: Add a memory; Connect devices: Add a computer; Status: Refresh. One label for the task action ("New task") and one style for Save (`primary`). Rename the titles in `HEAD` to match the nav ("Board", "Status").

Risk: medium (touches every view's header; tests such as `portal_tests/board_views_test.js` name some buttons).

### 13. Delete project sits permanently in the top right corner of a project, larger than the project's own main action (medium)

What the user sees: on every tab of a project the top right holds Archive and a red-tinted Delete project at full size; below them the green New task is a small button. On Home and Projects the same corner holds New project. The two buttons are repeated in the project's Settings tab under "Archive or delete".

Evidence: `static/index.html:35` `<div class="actions project-actions">...<button id="archive-project" type="button">Archive</button><button id="delete-project" class="danger" type="button">Delete project</button></div>`; `static/index.html:51` `<article class="panel" id="project-danger"><h3>Archive or delete</h3>...<button id="settings-archive" ...>Archive</button><button id="settings-delete" class="danger" ...>Delete project</button>`; `static/js/settings-page.js:1050` `if(archive)archive.onclick=()=>$('archive-project').click();`.

Minimal fix: hide the two heading buttons with CSS (`#archive-project,#delete-project{display:none}`; the Settings tab's buttons click them, so they must stay in the DOM) and move New task and the shortcuts up into `.ph-side`.

Risk: low (deletion still asks for the project id; the Jump to palette and tests that click `#delete-project` directly need a look).

### 14. The Settings side menu is taller than a small laptop screen, and from 1440 px three menus take 45% of the window (medium)

What the user sees:
- On a 1366 x 768 or 1280 x 720 screen (window 1180 px and wider), the Settings side menu (search box and 14 or 15 tabs, about 700 px tall, inferred) is pinned while the page scrolls and its last tabs (Integrations, Plugins) are cut off at the bottom until the page is scrolled to its end.
- At 1440 px a tab with parts shows the sidebar (248), the Settings menu (200) and the parts menu (200): 648 px of 1440. The content column drops from about 852 px at 1439 to about 633 px at 1440.

Evidence: `static/settings-menu.css:33-34` `#settings-view.settings-page{display:grid;grid-template-columns:200px minmax(0,1fr);column-gap:var(--s6);align-items:start}` `#settings-view.settings-page>.subnav-wrap{grid-column:1;grid-row:1;position:sticky;top:var(--s4);...}` (no `max-height`, no `overflow`); `:36` `#settings-tabs{flex-direction:column;gap:2px;overflow:visible}`; `:127` `#settings-view .pane.has-subs{display:grid;grid-template-columns:200px minmax(0,1fr);column-gap:var(--s5);align-items:start}`.

Minimal fix: add `max-height:calc(100dvh - 2*var(--s4));overflow-y:auto` to the rule at line 34, and raise the parts menu's query at line 126 (and `settingsSubWide` in settings-page.js:174) from 1440 to 1680 px.

Risk: low.

### 15. Board columns wrap instead of scrolling: Needs you drops to a second row below 1187 px; each column is its own scroll box (medium)

What the user sees: four columns side by side only from about 1187 px. From 929 to 1186 px Needs you sits alone on a second row, below columns that can be 560 px tall; from 761 to 928 px the board is two by two. Each column scrolls on its own (at most 62% of the window height or 560 px, even on a 1440 px tall screen), and on touch screens the page does not scroll on when a column reaches its end. The List view is the default only under 720 px, although the phone layout starts at 760.

Evidence: `static/style.css:816` `.board-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:var(--s3);...}`; `:851` `.board-col .board-list,.board-scroll{max-height:min(62vh,560px);overflow-y:auto;overscroll-behavior:contain;padding-right:2px}`; `static/js/board.js:16-17` `BOARD_COLS=[['todo','To do'],['underway','Underway'],['review','Review'],['needs_you','Needs you'],...` `BOARD_OPEN_COLS=BOARD_COLS.slice(0,4);`; `static/js/board-views.js:20` `return (typeof innerWidth==='number'&&innerWidth<720)?'list':'board';`. Arithmetic (inferred): four columns need 4 x 190 + 3 x 12 = 796 px inside a panel with 48 px of padding; content is 0.92 x window - 248 above 1000 px.

Minimal fix: default to List under 1187 px when no choice is saved (`innerWidth<1187` in `bvMode()`), or keep four columns in one row with `grid-auto-flow:column;grid-auto-columns:minmax(220px,1fr);overflow-x:auto`. `@media (max-width:760px),(pointer:coarse){.board-col .board-list{max-height:none;overflow:visible}}`.

Risk: low for the default and the touch rule; medium for the scrolling row (keyboard scrolling and the layout check's sideways-scroll rule).

### 16. Pop-ups on phones are narrow cards, sized with `100vh`; plain pop-ups scroll as a whole so their buttons leave the screen (medium)

What the user sees: at 390 px every pop-up except the file editor is a 358 px wide card with 16 px of page showing each side, and 310 to 326 px of content. Its height limit uses `100vh`, which on mobile Safari and Chrome is taller than the visible area while the address bar shows, so the footer of a tall pop-up can sit under the browser bar (inferred). Pop-ups without the `wide` class (New project, Add to the board, Customize navigation) scroll as one block, so on a long form Cancel and Add are below the fold. The restore preview nests three scrolling areas.

Evidence: `static/style.css:400` `dialog{...width:min(560px,calc(100vw - 32px));max-height:calc(100vh - 48px);padding:var(--s6);...}`; `:406` `dialog.wide{width:min(1040px,calc(100vw - 32px));padding:0}`; `:410` `.dialog-body{padding:var(--s4) var(--s6);overflow:auto;min-height:0;flex:1}` (only `wide` pop-ups have a scrolling body and a fixed footer); `:1119-1120` `@media (max-width:640px){ dialog.ed-dialog{width:100vw;max-width:100vw;height:100dvh;max-height:100dvh;margin:0;border-radius:0;border:0}` (the only full-screen rule); `static/js/board.js:683` `d=el('dialog');d.id='board-add-dialog'` with the form at `:684-730`; `static/style.css:416` `#diff-paths{max-height:26vh;overflow:auto;padding:3px}` and `:427` `.diff{...max-height:52vh;...}` inside `.dialog-body`.

Minimal fix: `dialog{max-height:calc(100dvh - 48px)}` after the `100vh` line as a fallback pair; `@media (max-width:640px){dialog.wide{width:100vw;max-width:100vw;height:100dvh;max-height:100dvh;margin:0;border-radius:0;border:0}}`; for plain pop-ups `dialog>form{display:flex;flex-direction:column;min-height:0;overflow:auto}` and `dialog>form>.actions{position:sticky;bottom:calc(-1*var(--s6));background:var(--surface);padding:var(--s3) 0 var(--s6);margin-bottom:calc(-1*var(--s6))}`.

Risk: low for `dvh` and full-screen `wide`; medium for the sticky footer (see-through panels change the pop-up's background).

### 17. Home redraws once per data source on first load and has no placeholder; the layout chip floats mid-row (medium to low)

What the user sees: on first load Home starts as the line "Loading your workspace..." and then rebuilds itself up to six times as each read returns: the totals strip appears, then panels, then "Needs your attention" is inserted above them and pushes everything down. In the row under the header, "Try the simpler Home" sits in the middle between the status text and Refresh (about 1,000 px from either at 2560).

Evidence: `static/js/home.js:56-60` (six sources), `:63` `const first=!box.childElementCount;`, `:70` `if(first||!pending)paint();`, `:212` `if(attention){attention.classList.add('home-wide');grid.append(attention)}`; `static/index.html:23` `<div class="panel-heading"><p class="muted" id="home-state" role="status">Loading your workspace…</p><button class="ghost sm" id="home-refresh" type="button">Refresh</button></div>`; `static/js/home-calm.js:25` `head.insertBefore(b,$('home-refresh'))`; `static/style.css:124` `.panel-heading{display:flex;justify-content:space-between;...}` (three children).

Minimal fix: paint once when all reads have returned or after 600 ms, whichever is first, then once more at the end; before that show four `skelStats` tiles and two `.skel-card` panels. `#home-layout{margin-left:auto}`.

Risk: low.

### 18. Work Log tables: three have no styles at all, one has ten columns and no scrolling wrapper (medium to low)

What the user sees: in the Work Log, the replay variants, the cost ledger and the queue tables are browser-default tables (centred bold headers, no cell padding, no lines). "How work went" has ten columns at full width; in a phone pop-up (about 326 px of content) the cells wrap word by word or the whole pop-up body scrolls sideways (inferred).

Evidence: `static/js/board.js:1569` `const tbl=el('table',undefined,'data');...for(const h of ['Variant','Passed','Criteria met','Median run','Retries','Known cost','Cost known for'])`, `:1766`, `:1864`; no rule for `.data` or `table.data` in any stylesheet; `static/js/board.js:1471-1472` `const tbl=el('table',undefined,'wl-perf')...['Group','Tasks','First pass','Fixes','Needed you','Retries','Fallbacks','Wait','Run','Cost']`; `static/style.css:1152` `.wl-perf{width:100%;border-collapse:collapse;font-size:.82rem;margin:.3rem 0}`. The one wrapped table is Status: `static/style.css:377-378` `.table-wrap{overflow-x:auto;...}` `.tasks{...min-width:640px}`.

Minimal fix: give the three tables `className='tasks'` and wrap all four in `el('div',undefined,'table-wrap')`.

Risk: low.

### 19. Selects carry a 7 px top margin and a 44 px minimum height into button rows (low to medium)

What the user sees: on the Board, "Card detail" is a 44 px tall select beside 30 px chips and buttons, sitting 3 to 4 px lower than them. The same in other rows that hold a select without a reset (usage panels, approvals rules, row actions).

Evidence: `static/style.css:164` `select{margin-top:7px;min-height:44px}`; `:1164-1165` `.board-density{display:flex;align-items:center;gap:8px;font-size:.875rem;white-space:nowrap}` `.board-density select{width:auto;max-width:100%}`; `:152` `.sm{min-height:30px;padding:5px 10px;font-size:12.5px}`. Resets exist only at `:181` (`.search-row>select`), `:694` (`#usage-cost .actions select`), `:993` and `static/ui/extras.css:36`. 160 selects are created in the scripts.

Minimal fix: move the margin to where it is needed: `select{min-height:44px}` and `label>select{margin-top:7px}`; `:is(.actions,.row-actions,.panel-heading,.update-row) select{min-height:36px;padding:6px 10px}`; `.board-density select{min-height:30px;padding:4px 8px;font-size:12.5px}`.

Risk: low to medium (selects that are siblings of a label's text, not children, lose the gap: check `bField`, which nests them, and index.html, where they are nested too).

### 20. Touch targets: small buttons and chips are 30 px; the toast's close button is 22 px (medium on phones)

What the user sees: on a touch screen most row actions (`sm`), chips, "Show all", crumbs and the toast's X are small and close together; only the board's cards and switches were raised to 44 px.

Evidence: `static/style.css:152` `.sm{min-height:30px;...}`, `:153` `.chip{...min-height:30px;...}`, `:396` `.toast-close{min-height:0;padding:3px;...}` (16 px icon: 22 px), `:1033` `.fx-crumb{...min-height:0;padding:3px 6px;...}`, `:1278` `@media (pointer:coarse){.board-card,.bv-switch .chip,.bv-select,.board-select{min-height:44px}}`.

Minimal fix: `@media (pointer:coarse){button,.button{min-height:44px}.sm,.chip,.fx-crumb{min-height:40px}.toast-close{padding:10px}button.link-button{min-height:0}}`.

Risk: medium (rows with several small buttons get taller; run the 390 px check).

### 21. Phone shell: a nav strip with a hidden scrollbar, no Jump to, and every view scrolls by the height of the top bar (medium to low)

What the user sees: the sections are one row of pills at the top that scrolls sideways with no scrollbar and no fade; about three and a half of eight or more items fit in 390 px (inferred), and "More" and "Navigation" are at the far end. The Jump to button, Theme, Colours and Motion are in the part of the sidebar that phones hide, so there is no search or jump control on a phone outside the Projects page. Even an empty view scrolls by about 90 px. Nothing reserves room for an iPhone's home indicator under the bottom sheet or the toasts in the installed app (not verified).

Evidence: `static/style.css:462` `aside{inset:auto;position:sticky;top:0;width:auto;...}`, `:464` `.caption,.aside-bottom{display:none}`, `:465-466` `.nav-list{flex-direction:row;overflow-x:auto;scrollbar-width:none;...}` `.nav-list::-webkit-scrollbar{display:none}`; `static/ui/command-palette.js:201-209` `const side = document.querySelector('.aside-bottom'); ... side.prepend(b);`; `static/style.css:113` `main{...min-height:100vh}` not reset in the phone block (`:471` `main{margin:0;padding:24px 16px 32px}`); no `env(safe-area-inset-*)` and no `viewport-fit` anywhere; `server.py:302` `display='standalone'`; `static/style.css:1324` `.hc-menu{position:fixed;left:12px;right:12px;top:auto;bottom:12px;...}`.

Minimal fix: `@media (max-width:760px){main{min-height:calc(100dvh - var(--topbar,0px))}.nav-list{-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 28px),transparent)}}`; put a search icon button that opens the palette next to the logo on phones; add `viewport-fit=cover` with `padding-bottom:max(32px,env(safe-area-inset-bottom))` on `main` and `bottom:max(16px,env(safe-area-inset-bottom))` on `.toasts` and the phone `.hc-menu`.

Risk: low for the first two; medium for `viewport-fit=cover` (the top bar then needs `padding-top:env(safe-area-inset-top)` too).

### 22. There is no print style sheet (low to medium)

What the user sees when printing a project, a Markdown file or the Status page (inferred): the fixed sidebar is repeated on every sheet, the content keeps its 248 px left margin, boxes with their own scrollbars are cut off, and in the dark theme the text keeps its near-white colour on white paper.

Evidence: the only `print` rules are `static/palettes.css:310` `@media (prefers-contrast:more),(forced-colors:active),print{.hub-texture{display:none!important}}` and `:355` (see-through off). `static/style.css:84` `aside{position:fixed;inset:0 auto 0 0;width:248px;...}`, `:282` `pre{...max-height:420px;overflow:auto;...}`, `:8` `--text:#e9eef4`.

Minimal fix: one block at the end of style.css: `@media print{aside,.toasts,.subnav-wrap,.skip-link,#page-header .actions,.project-actions,.project-shortcuts{display:none!important}main{margin:0!important;padding:0!important;max-width:none}pre,.fx-list,.board-col .board-list,.file-pane-body,.dialog-body{max-height:none!important;overflow:visible!important}.panel{box-shadow:none;break-inside:avoid}:root{--bg:#fff!important;--surface:#fff!important;--surface-2:#fff!important;--sunken:#fff!important;--text:#000!important;--text-2:#222!important;--muted:#444!important;--line:#bbb!important;--accent-ink:#0b5a34!important}}`.

Risk: low (print only); the colour overrides need `!important` to beat the palette rules.

### 23. Rows squeeze their text beside buttons in half-width panels (medium to low)

What the user sees: between about 1101 and 1300 px the two-column areas (Status, a project's Handoff tab, Connect devices, Apps) give each panel about 290 to 360 px inside. A row's buttons may take 60% of that, leaving the name and details 60 to 100 px, where they break in the middle of words (inferred).

Evidence: `static/style.css:118` `.columns{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:var(--s5);...}` (one column only at 1100 and under, `:459`); `:324` `.token-row{display:flex;align-items:flex-start;gap:var(--s3);...}` (no wrap above 760); `:328` `.row-info{flex:1;min-width:0;...}`; `:330` `.row-title strong{...overflow-wrap:anywhere}`; `:333` `.row-actions{display:flex;gap:6px;flex:none;flex-wrap:wrap;justify-content:flex-end;max-width:60%}`. At 1101: 1101 - 248 - 88 = 765 px, columns 406 and 339, 291 px inside the narrower panel. The layout check measures text width only on Home (`layout_check.py:241`, 96 px).

Minimal fix: `.token-row{flex-wrap:wrap}.row-info{flex:1 1 14rem}.row-actions{max-width:100%;margin-left:auto}` and change `overflow-wrap:anywhere` to `overflow-wrap:break-word` on `.row-title strong`. Better: make `.columns` a container (`container-type:inline-size` on `.panel`) and switch rows by panel width.

Risk: medium (rows used on every page; rerun the layout check).

### 24. Cut-off text has no tooltip (low)

What the user sees: names ending in "..." (computer, project, file, skill author, chart labels, Jump to results) and titles clamped to two lines (board cards, Home rows, project cards) cannot be read in full without opening the item.

Evidence (ellipsis, no `title` set where they are built): `static/style.css:622` `.now-computer span`, `:636` `.now-project` (the non-button form, `static/js/agents-now.js:42`), `:966` `.widget-hbar-label` (`static/js/widgets.js:399`), `:976` `.widget-legend-name` (`widgets.js:414`), `static/ui/extras.css:25` `.cmdk-label` (`static/ui/command-palette.js:116`), `static/ui/ui.css:41` `.fm-tile>span`, `:74` `.db-path`, `:95` `.cs-name`, `:166` `.glance-name`, `:210` `.newest-by`. Clamps: `static/style.css:1250` `.board-card .board-title{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}` (`static/js/board.js:174` sets no `title`), `:1235` `.home-grid .home-row small{...-webkit-line-clamp:2}`, `:210` `.card p{...-webkit-line-clamp:3...}`.

Minimal fix: in `el()` users for these ten classes and the board title set `node.title=text` (one line each), or a single helper `clip(node)` that sets `title` when `scrollWidth>clientWidth`.

Risk: low.

### 25. Field pairs: inputs do not line up when labels wrap, and stay side by side in 290 px panels (low to medium)

What the user sees: in Skills, "Branch, tag or commit (optional)" and "Folder inside the repository (optional)" wrap onto different numbers of lines in a narrow panel, so the two inputs start at different heights. Between 1101 and about 1300 px the pair's inputs are about 140 to 190 px wide ("Hub-wide (every project)" is cut in the Memories scope select). In Add to the board the pair holds one field (Priority), which takes half the width.

Evidence: `static/style.css:167` `.field-pair{display:grid;grid-template-columns:1fr 1fr;gap:var(--s3)}` (one column only at 760 and under, `:477`); `:165-166` `label{display:block;...}` `label input,label textarea{margin-top:7px}`; `static/index.html:60` and `:62` (the pairs); `static/js/board.js:707` `const pair=el('div',undefined,'field-pair');pair.append(bField('Priority',prio));form.append(pair);`.

Minimal fix: `.field-pair{grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));align-items:end}` (drops the need for the 760 px override and puts a lone field on a full row).

Risk: low.

### 26. Form errors appear as a toast in the far corner, not at the field (low to medium)

What the user sees: apart from the browser's own "fill in this field" bubbles, a failed save or a rule such as "Write your reply first." is reported bottom right of the window, up to 2,000 px from a left-aligned form on a wide screen, and hidden when a pop-up is open (finding 1).

Evidence: `static/js/base.js:100` (`run` sends every thrown error to `notice(err.message,true)`); inline message elements exist in only a few places (`.result` at `static/style.css:185-186`, `#ls-note` at `static/settings-menu.css:152`).

Minimal fix: in `run()`, when the event's target is inside a `form` or `.actions`, also write the message into a `p.form-error[role=alert]` placed just above that actions row (created on demand, cleared on the next submit).

Risk: low to medium.

### 27. A project's Settings tab is one long column of up to 16 panels with no way to jump (low to medium)

What the user sees: Access and limits, Removals, Changes wait for review, Git link, Share with another hub, Share links, README refresh, Dependencies, Checks before going live, Project configuration, Secrets on computers, Secret checks, State page and notes, Archive or delete, plus Environment and internet access, one under another. Four of them fold; the hub's own Settings has tabs, parts and a search, the project's has none.

Evidence: `static/index.html:51` (14 `article.panel` elements in `#pane-settings`); `static/js/detail.js:253-254` adds the environment and egress panels; `static/js/settings-page.js:1030-1031` folds only `'removal-guard-panel'`, `'secret-checks-panel','project-state-settings','project-danger'` of the project's panels.

Minimal fix: add the other project panels to the `foldSetting` list (closed by default, state kept per panel as now), or reuse `settingsSubs` to give `#pane-settings` four parts (Access, Changes and Git, Checks and deploys, Danger).

Risk: low for folding; medium for parts.

### 28. Type sizes: 22 distinct hard-coded sizes beside the 7 tokens, 119 of 226 declarations hard-coded, 16 below 12 px, and the wide-screen scale-up skips the hard-coded ones (low to medium)

What the user sees: near-identical sizes side by side (12, 12.48, 12.5, 12.96, 13, 13.12, 13.5 px), badges and table headers at 11.5 px, captions and keyboard hints at 10.5 to 11 px. At 2300 px and wider the token sizes grow (13 to 14 px, 15 to 16 px) but small buttons, card details and row details stay at 12.5 px.

Evidence: table "Font sizes" below; `static/style.css:26` (tokens), `:599-600` `@media (min-width:2300px){ :root{--fs-xs:13px;--fs-sm:14px;--fs-base:16px;--fs-md:18px;--fs-lg:22px}`, `:152` `.sm{...font-size:12.5px}`.

Minimal fix: map in one pass: 10.5, 11, 11.5 px to a new `--fs-2xs:11.5px` (and nothing below it); 12, 12.5, .78rem, .81rem, .82rem to `var(--fs-xs)`; 13, 13.5, .875rem to `var(--fs-sm)`; 14, 14.5, .9rem to a new `--fs-ui:14px`.

Risk: medium (wide but mechanical; half-pixel changes in many places, so rerun the layout check and look at badges).

### 29. Spacing and radius: more raw values than tokens (low)

What the user sees: slightly uneven gaps between like things (6, 7, 8, 9 and 10 px gaps; radii of 5, 6, 8, 9, 10, 11, 12 and 14 px).

Evidence (counts of `gap`, `padding`, `margin` declarations in style.css, settings-menu.css, ui.css, extras.css and the tail of palettes.css): 454 use only raw lengths, 300 use only `var(--s*)`, 5 mix both, 196 are `0`/`auto`/other. 40 distinct raw values; the most used are 6px (102), 8px (87), 4px (80), 10px (75), 2px (61), 12px (59), 14px (33), 16px (21), 3px (17). 6, 10 and 14 px are not on the 4 px scale at `static/style.css:16`. Radius: 85 token uses against 37 raw (6px 10, 3px 8, 2px 5, 9px 3, 5px 3, 10px 2, 8px 2, 14px 2, 12px 1, 4px 1, 999px 1).

Minimal fix: add `--s15:6px;--s25:10px` to the scale and replace raw 4, 8, 12, 16 px with the existing tokens; replace 8px with `var(--r-sm)`, 14px with `var(--r-lg)`, 999px with `var(--r-pill)`, 5px with `var(--r-xs)`.

Risk: low (no visual change where values are equal).

### 30. Breakpoints: twelve different widths, a script that uses 720 where the CSS uses 760, and window-width rules where the panel's width matters (low)

Evidence: table "Breakpoints" below. `static/js/board-views.js:20` `innerWidth<720`; `static/style.css:1017` `@media(max-width:900px){.home-grid{grid-template-columns:1fr}...}` duplicates `:1232` `@container (max-width:900px){.home-grid{grid-template-columns:minmax(0,1fr)}}`; 560, 600 and 640 are three phone-ish cut-offs for small pieces; `:486` `.subnav [role=tab]{padding:12px 10px 11px;font-size:13.5px}` is overridden by `static/settings-menu.css:85` and `:88` and never applies.

Minimal fix: settle on 600 (small phone pieces), 760 or 900 (shell, see finding 4), 1180 (Settings menu), 1440 or 1680 (parts menu), 1800 and 2300 (wide); change 560 and 640 to 600 and the script's 720 to the shell value; write them once in a comment at the top of style.css.

Risk: low.

### 31. Stacking order has no scale; one sticky rule can never work (low)

Evidence: table "z-index" below. `static/style.css:379` `.tasks th{position:sticky;top:0;...}` sits inside `:377` `.table-wrap{overflow-x:auto;...}`, which becomes the scroll container, so the header row does not stay in view when the page scrolls.

Minimal fix: tokens `--z-sticky:10;--z-nav:20;--z-menu:30;--z-overlay:50;--z-toast:60;--z-skip:100`; remove the dead sticky rule or give `.table-wrap` a `max-height` so it scrolls inside itself.

Risk: low.

### 32. Colours outside the theme tokens (low; this area is in good shape)

What the user sees: on a phone the browser bar and the installed app's title bar are always the default light-theme green, whatever theme or palette is chosen. Folder tiles in the file map lose their hatch in the light theme. Three pop-up backdrops differ.

Evidence, complete list for style.css after the token blocks (line 60): `:100` `rgb(127 140 160/.08)` (nav hover), `:149` `color:#fff` (danger hover), `:402` `dialog::backdrop{background:rgb(4 6 9/.62)}`, `:891` `background:rgba(0,0,0,.8)`, `:1019` `#hub-reauth::backdrop{background:rgba(13,19,36,.48);backdrop-filter:blur(7px)}`, `:1275` `rgb(4 6 9/.28)`. Elsewhere: `static/ui/ui.css:53` `rgb(255 255 255/.05)`, `static/palettes.css:315` and `:328` `rgb(127 127 127/.25)`, `static/me.css:26` `var(--line-2,#8888)` (a fallback only), `static/index.html:1` `<meta name="theme-color" content="#1e7a4c">` (no script updates it), `static/js/hub-identity.js:67` `'#fff'` (icon canvas). Inline styles set from scripts: 0 colours; 38 layout assignments in 20 files (for example `static/js/encryption.js:47` `keyLine.style.flexWrap='wrap'`, `static/js/detections.js:10` `i.style.width='6em'`, `static/js/routines.js:97` `pre.style.maxHeight='18em'`), none of which the layout rules can reach by class.

Minimal fix: `--scrim:rgb(4 6 9/.62)` used by the three backdrops; in `scheme()`/`apply()` in app.js set the meta tag from `getComputedStyle(root).getPropertyValue('--bg-side')`; `.fm-dir:before` hatch in `color-mix(in srgb,var(--text) 6%,transparent)`; move the repeated inline styles to two utility classes (`.wrap-row{flex-wrap:wrap}`, `.w-6{width:6em}`).

Risk: low.

### 33. With see-through panels on, the full-size screenshot view is confined to the pop-up (low)

What the user sees (inferred): with See-through set to Light, Medium or Strong and blur on, pressing a screenshot in a task opens it "full size" only within the pop-up's own box (563 to 640 px wide when docked).

Evidence: `static/style.css:891` `.board-shot-overlay{position:fixed;inset:0;z-index:50;...}`; `static/js/board.js:1240` `(from?.closest('dialog')||document.body).append(back)`; `static/palettes.css:353` `:root:is([data-glass=light],[data-glass=medium],[data-glass=strong]) dialog{...backdrop-filter:var(--glass-blur)}` (a `backdrop-filter` other than `none` makes the element the containing block of its fixed descendants).

Minimal fix: open the picture in its own modal `<dialog class="board-shot-overlay">` (top layer) instead of a fixed div.

Risk: low.

### 34. Loading placeholders are shorter than what replaces them (low)

What the user sees: project and skill cards load as 190 px placeholders and are replaced by cards of roughly 230 to 300 px (inferred: icon row, title, up to three lines of description, a two-line latest note, a footer, and in the Animated look a 48 px activity line), so what is below the grid jumps. Seven places show the word "Loading" instead of a placeholder; the Board shows nothing (finding 7). In the Animated look the extra style sheets and panels (Right now tiles, newest skills, checks, the Jump to button) are added only after the hub answers `portal_look`, so they arrive after the first paint and push the page down.

Evidence: `static/style.css:249` `.skel-card{pointer-events:none;min-height:190px}`; `:210` `.card p{...min-height:44px;...-webkit-line-clamp:3...}`; `static/ui/ui.css:15` `.card .spark{...min-height:48px}`; counts: `skelRows(` 16 uses, `skelStats(` 3, `skelCards(` 4, `'Loading...'` strings 7; `static/js/look.js:14` `for(const sheet of ['ui','extras']){const css=document.createElement('link');...}` runs inside `start(look,...)` after `api('portal_look')` resolves (`look.js:28-29`).

Minimal fix: `.skel-card{min-height:250px}` in style.css and `.skel-card{min-height:300px}` in ui/ui.css (loaded only for the Animated look); remember the last look in `localStorage` and add the two style sheets at once on the next load, correcting after `portal_look` answers.

Risk: low.

### 35. Empty states: three patterns, all left-aligned (low)

What the user sees: an illustrated dashed box (26 `emptyState(` calls, 18 of them compact), a bare grey sentence (113 `el('p','No ...','muted')`-style lines) and "Nothing here yet." under tabs. The illustrated box spans the whole row with its content at the left edge, 2,136 px wide at 2560.

Evidence: `static/style.css:229` `.empty{grid-column:1/-1;display:flex;align-items:center;gap:var(--s6);border:1px dashed var(--line-2);...}`; `static/js/base.js:25` (`emptyState`); `static/js/settings-page.js:61` `el('p','Nothing here yet.','muted small-note tab-empty')` (no rule for `.tab-empty`).

Minimal fix: `.empty{max-width:720px}` and use `emptyState(...,true)` for panel-level "No ..." lines over time.

Risk: low.

### 36. Smaller items

- The generic `header{...margin-bottom:var(--s8)}` rule (`static/style.css:114`) also hits `<header>` elements on other pages: `static/clashes.js:72` `el('header')` inside `.cl-side` gets a 32 px gap under each side's heading, and on phones `flex-direction:column` (`style.css:472`); `static/me.html:5` too. Fix: scope both rules to `#page-header`. Risk: low.
- Sidebar extras: "More (n)" and "Navigation" are `ghost sm` buttons (12.5 px, 10 px side padding) under 14.5 px nav items whose labels start at 42 px, so they do not line up (`static/js/views.js:118` `button('More','ghost sm nav-extra')`, `static/style.css:1185`). Fix: build them with class `nav` and an icon. Risk: low.
- The project name gets 45% of the row when Compare and Restore show (`static/style.css:264` `.ph-side{...max-width:55%...}`, `:259` name at `--fs-2xl`, `overflow-wrap:anywhere`). Fix: `.ph-side{max-width:40%}` or stack from 1100 px down. Risk: low.
- Simpler Home moves "Needs attention" above "Continue" with `order:-1` on a narrow Home (`static/style.css:1286`), so keyboard and screen-reader order differ from what is shown. Fix: append the attention section first when `box.clientWidth<700`. Risk: low.
- 201 native browser boxes: `confirm(` 156, `prompt(` 24, `alert(` 21 (for example `static/js/connections.js:31` `prompt('Enter read-only, write, or publish ...')`). They ignore the theme, cannot be styled for phones and stack over pop-ups. Fix: a small `ask()` pop-up for the typed ones first. Risk: medium.
- Alerts, the clash screen, the setup guide and Sign-in and passkeys are separate pages without the sidebar ("Back to the portal"), reached from inside the shell (`static/index.html:16` `href="static/alerts.html"`). Risk of fixing: medium; note only.
- Standalone pages and very small widths: no element visible on phones has a `min-width` above 320 px. `.tasks{min-width:640px}` (`style.css:378`) and `.rf-lane{min-width:230px}` (`:1156`) are inside scrolling wrappers. The nearest risks at 320 px are no-wrap buttons of about 210 to 230 px ("Allow a new app for 10 minutes", "Create device & download ZIP") in containers 222 to 256 px wide (inferred).

---

## Tables

### Breakpoints (every width query in style.css, settings-menu.css, ui/ui.css, ui/extras.css; palettes.css has none)

| Width | Kind | Where | What changes |
|---|---|---|---|
| 480 | max | style.css:1181 | Home project rows wrap |
| 560 | max | style.css:654, 893; ui.css:87 | Agents now rows; screenshot pairs; change-bar rows |
| 600 | max | style.css:1208, 1217, 1324; ui.css:59, 114 | Work Log tools; New and Tools menus become a bottom sheet; file map and computer strip |
| 360 to 600 | range | style.css:1219 | Work Log search grid, two columns |
| 640 | max | style.css:1119 | file editor full screen |
| 700 | container (Home) | style.css:1286 | Simpler Home: attention first |
| 720 | script | board-views.js:20 | board defaults to List |
| 760 | max | style.css:461, 527, 585, 677, 791, 799, 805, 959, 999; settings-menu.css:22, 25, 87, 138; extras.css:31; clashes.css:10; history.js:73 | phone shell: sidebar becomes a top bar; rows stack; single columns |
| 761 | min | extras.css:6 | sidebar bottom area as a wrapping row |
| 900 | max | style.css:547, 1017, 1056; ui.css:229; files.js:82 | file preview pane off; Home one column; checks one column |
| 900 | container (Home) | style.css:1232 | Home one column |
| 1000 | max | style.css:460 | sidebar 212 px |
| 1100 | max | style.css:459 | `.columns` one column |
| 1180 | min | settings-menu.css:32; settings-page.js:231 | Settings tabs become a side menu |
| 1280 | min | style.css:1273 | task pop-up docks right |
| 1440 | min | settings-menu.css:126; settings-page.js:174 | Settings parts become a second side menu |
| 1800 | min | style.css:591, 685, 686 | no max width; search results grid; cards 320 px |
| 2300 | min | style.css:599 | type scale up; sidebar 280 px; cards 360 px |
| 3200 | min | style.css:606 | type scale up; sidebar 300 px; cards 400 px |
| coarse pointer | | style.css:1278 | board cards and switches 44 px |

Flags: 560/600/640 and 720/760 are near-duplicates; 761 to 1100 has no layout of its own (finding 4); 900 is used by window width for things that depend on their panel's width; the script's 720 does not match the CSS 760.

### z-index and fixed or sticky elements

| Value | Selector | File:line | Position | Note |
|---|---|---|---|---|
| top layer | every `<dialog>` opened with `showModal()` | base.js:105 | | above everything below |
| 100 | `.skip-link` | style.css:78 | fixed | |
| 60 | `.toasts` | style.css:390 | fixed, bottom right | below any open pop-up (finding 1) |
| 60 | `.ui-burst` | ui.css:232 | fixed | same value as toasts; also hidden under pop-ups |
| 50 | `.board-shot-overlay` | style.css:891 | fixed, inside the pop-up | confined with see-through on (finding 33) |
| 30 | `.hc-menu` (New and Tools menus) | style.css:1295 | absolute; fixed bottom sheet at 600 px and under (1324) | |
| 30 | `#settings-menu` | palettes.css:363 | absolute, inside `aside` | effective level is the sidebar's 20 |
| 20 | `aside` | style.css:84 | fixed; sticky top bar at 760 and under (462) | |
| 10 | `.subnav-wrap` (every tab bar, and the Settings parts bar) | style.css:271 | sticky `top:0`, or `--topbar` on phones | two bars share top and z-index on Settings (finding 3) |
| 2 | `.hc-updates` | style.css:1293 | sticky `--topbar + 8px` | |
| 1 | `#board-panel.board-as-list .board-col-head` | style.css:1264 | sticky `--topbar` | under the board's tab bar (finding 9) |
| 1 | `.diff-head` | style.css:429 | sticky in the diff box | |
| 1 | `.nav`, `.fm-tile:focus-visible`, `.sc-ghost` | style.css:99; ui.css:40, 125 | relative | local |
| auto | `.file-pane` | style.css:531 | sticky `top:16px` | under the tab bar (finding 9) |
| auto | `.tasks th` | style.css:379 | sticky `top:0` | never sticks (finding 31) |
| auto | Settings side menu, parts menu | settings-menu.css:34, 129 | sticky `top:var(--s4)` | no max height (finding 14) |
| auto | `.decision-dialog .rv-footer` | style.css:1338 | sticky `bottom:0` | already outside the scrolling body |
| -1 | `.hub-texture` | palettes.css:303 | fixed | |

### Font sizes (style.css, settings-menu.css, ui.css, extras.css, tail of palettes.css; 226 declarations including `font:` shorthands)

| Size | Count | Examples |
|---|---|---|
| 10.5px | 3 | style.css:95 `.caption`, :418 `.diff-kind`; extras.css:13 `.cmdk-open kbd` |
| 11px | 8 | style.css:73 `kbd`, :81 `.eyebrow`, :196 `.count`, :1145 `.gr-svg`, :1242 `.status-mark`; ui.css:206; extras.css:22, 45 |
| 11.5px | 5 | style.css:189 `.badge`, :193 `.pill`, :379 `.tasks th`, :433, :444 (diff line numbers) |
| 12px | 13 | style.css:132, 294, 313, 364, 546, 681 ... |
| .78rem (12.48px) | 3 | style.css:1128, 1139, 1144 |
| 12.5px | 24 | style.css:72 `code`, :107, :152 `.sm`, :153 `.chip`, :215, :263, :282 `pre` ... |
| .81rem (12.96px) | 1 | style.css:1013 |
| 13px | 16 | style.css:342, 378, 453, 683, 1032, 1033, 1098 ... |
| .82rem (13.12px) | 2 | style.css:1140, 1152 |
| 13.5px | 6 | style.css:286, 312, 391, 468, 486, 1042 |
| 14px, .875rem | 14 + 2 | style.css:158 (inputs), 210, 233, 274, 330, 348; :1164, :1176 |
| .9rem (14.4px), 14.5px | 1 + 2 | style.css:1291; :99 `.nav`, :308 `.rev-link` |
| 15px | 2 | style.css:341, 363 |
| 16px, 1rem | 2 + 1 | style.css:1123; extras.css:19; style.css:1306 |
| 1.05rem, 17px, 19px | 1 each | style.css:771, 463, 85 |
| 22px, 24px, 26px, 1.85rem | 2, 1, 2, 1 | style.css:361, 496; 604; 366, 482; 1009 |
| em sizes in Markdown (.88, 1, 1.12, 1.3, 1.6em) | 5 | style.css:1062-1075 |
| `var(--fs-xs)` 12px | 32 | |
| `var(--fs-sm)` 13px | 62 | |
| `var(--fs-base)` 15px | 2 | |
| `var(--fs-md)` 17px | 3 | |
| `var(--fs-lg)` 20px | 2 | |
| `var(--fs-xl)` 22 to 28px | 4 | |
| `var(--fs-2xl)` 28 to 42px | 2 | |

Token-based: 107. Hard-coded: 119. Below 12 px: 16 declarations (10.5, 11, 11.5 px). Line height: body 1.6 (`style.css:65`), `h1` 1.12, `h2` 1.25, `h3` 1.35, `code` 1.5, `pre` 1.7; buttons inherit 1.6.

### Button sizes

| Kind | Min height | Padding | Font | Rule |
|---|---|---|---|---|
| default, `.primary`, `.ghost`, `.danger` | 36px | 8px 14px | 13px | style.css:135 |
| `.sm` | 30px | 5px 10px | 12.5px | style.css:152 |
| `.chip` | 30px | 4px 14px | 12.5px | style.css:153 |
| `.audit-chip` | 28px | 2px 10px | 13px | style.css:753 |
| tab in a tab bar | none | 9px 12px (10px 8px on phones) | 14px (13px) | settings-menu.css:85, 88 |
| search row button and select | 42px | | | style.css:180-181 |
| select | 44px | 10px 12px | 14px | style.css:158, 164 |
| `.order-select` | 34px | 4px 10px | 13px | extras.css:36 |
| board card, board switches on touch | 44px | | | style.css:1278 |

### Form conventions found

- Labels are above their field everywhere (`label{display:block}` wrapping the control, style.css:165-166); tick boxes are inline (`label.inline`, :550).
- In-page forms put Save at the bottom left (133 `'actions start'` rows, or a bare button after the fields); pop-ups put it bottom right after Cancel (37 plain `'actions'` rows). This is consistent apart from the restore preview (primary before Close) and the four Save styles (finding 12).
- Fields are full width with no cap (finding 8); `textarea{min-height:92px;resize:vertical}` (:163).
- Validation: the browser's own required-field bubbles, otherwise a toast (finding 26).
