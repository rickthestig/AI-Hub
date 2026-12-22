# AI Hub portal: accessibility audit (WCAG 2.1 AA)

Read-only audit of `the repository` on 2026-12-21. Nothing under `the repository` was changed and no browser was used: every finding
comes from reading the source, so anything that depends on browser behaviour is marked "confirm in a browser".

Scope read: `static/index.html`, `static/style.css`, `static/settings-menu.css`, `static/ui/ui.css`, `static/ui/extras.css`,
`static/app.js`, `static/js/base.js`, `views.js`, `route.js`, `access-keys.js`, `detail.js`, `home.js`, `home-calm.js`, `projects.js`,
`board.js` (sampled, plus a scripted scan), `board-views.js`, `settings-page.js`, `connections.js`, `status.js`, `widgets.js`,
`file-explorer.js`, `agents-now.js`, `static/ui/command-palette.js`, `computer-strip.js`, `project-order.js`, the five other pages
(`login-setup.html`, `me.html`, `alerts.html`, `clashes.html`, `setup-guide.html`) and the server-rendered sign-in page
(`hubweb/oauth_page.py`; `portal_login.py` and `oauth_web.py` hold no form HTML of their own). The other 90 or so files in
`static/js` were covered by scripted pattern scans only (unlabelled controls, click handlers on non-controls, dialogs without a name,
icon-only buttons, drag handlers), with the hits checked by hand where they are cited below.

How to read "Safe to apply mechanically": **yes** means a small, local edit that cannot change behaviour for other users; **no**
means it needs a design choice or a test in a browser first.

---

## Part 1. Ranked findings

### 1. Errors raised while a pop-up is open land behind the dimmed backdrop, inert and unannounced

**Why it matters.** Every error in the portal is a toast in `#notice`. When a modal `<dialog>` is open, the rest of the page is inert:
the toast is drawn under the 62% dark backdrop (on a phone it can sit under the pop-up itself), its Dismiss button cannot be clicked
or focused, and screen readers do not announce it because inert content is out of the accessibility tree. A person who submits
"Start a shared project", edits a memory, or adds a board task and gets an error may see or hear nothing. This affects everyone, and
screen-reader users most. (WCAG 4.1.3, 3.3.1.) Confirm in a browser; it follows from how `showModal()` works.

**Evidence.**
- `static/index.html:20`: `<div id="notice" class="toasts" role="region" aria-label="Notifications" aria-live="polite"></div>` sits inside `<main>`, outside every dialog.
- `static/js/base.js:42`: `const box=$('notice');` and `:61` `box.append(t);` always append there; nothing moves it.
- `static/js/base.js:105`: `d.showModal();` and `static/style.css:402`: `dialog::backdrop{background:rgb(4 6 9/.62)}`.
- Dialog forms that report errors this way: `static/js/projects.js:38` (`$('create-form').onsubmit=busyHandler(...)`), `static/js/memories.js:122` (`$('memory-edit').onsubmit=run(...)`), and `run()` itself at `base.js:100` (`catch(err){notice(err.message,true)}`).

**Minimal fix.** In `notice()`, pick the host before appending: the top-most open modal dialog if there is one, else where it lives now.
```js
const host=[...document.querySelectorAll('dialog[open]')].filter(d=>d.matches(':modal')).pop();
if(host&&box.parentNode!==host)host.append(box);
else if(!host&&box.parentNode!==$('main'))$('main').insertBefore(box,$('main').children[1]||null);
```
and move it back in the document-level `close` listener that `access-keys.js:61` already has.

**Safe mechanically?** No. `.toasts` is `position:fixed`, and a dialog with a transform (during the open animation) or `overflow` changes
where a fixed child is drawn; check the placement in the wide dialogs and the full-screen editor on a phone.

---

### 2. Checkboxes, radios, sliders and file pickers have almost no visible keyboard focus

**Why it matters.** Settings are mostly tick boxes. A keyboard user tabbing through them cannot see which one has focus. (WCAG 2.4.7, 1.4.11.)

**Evidence.**
- `static/style.css:77`: `:focus-visible{outline:2px solid var(--accent);outline-offset:2px}` (specificity 0,1,0).
- `static/style.css:161`: `input:focus,textarea:focus,select:focus{outline:none;border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}` (0,1,1: it wins for every `input`, tick boxes included).
- A native tick box (`style.css:162`, `accent-color`) does not draw `border-color`, so all that is left is the 3px `--accent-soft` ring (12% / 9% accent). Computed contrast of that ring against the panel: **1.34:1 dark, 1.13:1 light** (3:1 needed).
- No later rule restores it: the only other focus rules are `style.css:208, 278, 417, 1107, 1151, 1298, 1330`, `settings-menu.css:55`, `ui/ui.css:40`, `ui/extras.css:20`.

**Minimal fix.** Add one line after `style.css:161`:
```css
input:is([type=checkbox],[type=radio],[type=range],[type=file],[type=color]):focus-visible{outline:2px solid var(--accent);outline-offset:2px;box-shadow:none}
```

**Safe mechanically?** Yes. It only adds the ring the rest of the portal already uses.

---

### 3. "Upload files", "Choose folder" and "Choose files" cannot be reached with the keyboard

**Why it matters.** The three upload controls are `<label>`s styled as buttons around a file input that carries the `hidden` attribute.
A label is not focusable and a `display:none` input is not either, so Tab skips them: a keyboard-only or switch user cannot upload a
file to a project or add a skill from files. (WCAG 2.1.1.)

**Evidence.**
- `static/index.html:47`: `<label class="button" for="upload">…Upload files<input id="upload" type="file" multiple hidden></label>`
- `static/index.html:60`: `<label class="button" for="skill-folder">Choose folder<input id="skill-folder" type="file" webkitdirectory hidden></label>` and `<label class="button" for="skill-files">Choose files<input id="skill-files" type="file" multiple hidden></label>`
- `static/style.css:74`: `[hidden]{display:none!important}`.
- Done correctly elsewhere: `static/js/hub-identity.js:126` uses a real `<button>` that opens a hidden input.

**Minimal fix.** Drop `hidden` from the three inputs and hide them visually instead, then show focus on the label:
```css
.file-input-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
label.button:focus-within{outline:2px solid var(--accent);outline-offset:2px}
```
`<input id="upload" class="file-input-sr" type="file" multiple>` (same for the two skill inputs). The labels then name the inputs.

**Safe mechanically?** Yes. `detail.js:318` only sets `$('upload').disabled`, and `style.css:155` (`label.button:has(input:disabled)`) keeps working.

---

### 4. Changing view moves neither focus nor the page title; opening a project drops focus

**Why it matters.** A screen-reader user who presses "Skills" hears nothing: the title stays the hub's name and focus stays on the
sidebar button. Opening a project from its card is worse: the card is inside the view that gets hidden, so focus falls to the top of the
document. Browser history and tab lists also show the same title for every place. (WCAG 2.4.2, 2.4.3, 4.1.3.)

**Evidence.**
- `static/js/views.js:24-45` (`function view(name)`): sets `$('title').textContent=h[1]` (line 37) and `window.scrollTo(0,0)` (line 40); no `.focus()` and no `document.title`.
- `static/js/hub-identity.js:75`: `document.title=s.name;` is the only title write in the portal (the other hits are `me.js`, `alerts.js`, `setup-guide.js`, `login-setup.js`).
- `static/js/detail.js:49-55` (`openProject`): `view('detail');detailSkeleton();` at `:53` with no focus move; the project cards are `static/js/projects.js:103` (`el('button',undefined,'card…')`) inside `#projects-view`, hidden by `views.js:26`.
- `static/js/route.js:35`: `history.replaceState(...)`, so the browser's Back button leaves the hub rather than going to the previous view (not a WCAG failure, but people feel it).

**Minimal fix.** At the end of `view()`:
```js
document.title=(h?h[1]+' · ':'')+(window.hubBaseTitle||'AI Hub');
if(prev!==name&&routeReady&&name!=='detail'){const t=$('title');t.tabIndex=-1;t.focus({preventScroll:true})}
```
Have `hub-identity.js:75` store the name in `window.hubBaseTitle` and call the same line. In `openProject`, after `renderDetail()`, set
`document.title=current.name+' · '+base` and focus `#project-name` (`tabIndex=-1`) when the view changed. `main:focus{outline:none}`
(`style.css:80`) shows the pattern for not drawing a ring on these.

**Safe mechanically?** No. `view('home')` also runs on load and from `routeRun`, and Home refreshes itself; guard on `prev!==name` and
`routeReady` and test that nothing steals focus from a field.

---

### 5. Home announces "Updating Home… Updated 10:02:15" to screen readers every 15 seconds

**Why it matters.** `#home-state` is a live region and both Homes rewrite it on every timed refresh. A screen-reader user on Home is
interrupted four times a minute, and (when focus is not inside Home) the whole overview is swapped, so their reading position is lost.
(WCAG 2.2.2, 4.1.3 misuse.)

**Evidence.**
- `static/index.html:23`: `<p class="muted" id="home-state" role="status">Loading your workspace…</p>`
- `static/js/home.js:62`: `state.textContent='Updating Home...';` and `:265`: `state.textContent=pending?'Updating Home...':…'Updated '+new Date().toLocaleTimeString()…`
- `static/js/home.js:285`: `setInterval(()=>{if(currentView==='home'&&!document.hidden)homeRefresh()},15000);` and `:263` `box.replaceChildren(content);`
- `static/js/home-calm.js:217`: `state.textContent='Updating Home…';` and `:221`: `…'Updated '+new Date().toLocaleTimeString();`
- Already good: `home.js:253-261` pauses the swap while focus is inside Home ("Updates paused while using Home controls.").

**Minimal fix.** Keep `role="status"` for the messages that matter (errors, "paused") and write the routine "Updating/Updated" text to a
sibling without a live role, e.g. `<span id="home-updated" class="muted"></span>` beside it; in the four lines above write to
`$('home-updated')` when the text is "Updating…" or "Updated …" and clear `#home-state`. Optionally add a "Pause updates" toggle.

**Safe mechanically?** Yes for the split (text only). The pause toggle is a feature.

---

### 6. Many inputs have only a placeholder (or nothing) as their name

**Why it matters.** A placeholder vanishes once you type, is not a reliable accessible name, and in the light theme is below 4.5:1
(see item 8). Screen-reader users hear "edit text" with no purpose; people with memory or attention difficulties lose the prompt as soon
as they type. (WCAG 1.3.1, 3.3.2, 4.1.2.)

**Evidence (each read by hand).**
- Board, Work Log tools in `static/js/board.js`, built as bare `el('input')` and appended straight into the panel:
  - `:1629` `const id=el('input');id.placeholder='change:… id';a.append(id,bButton('Attach the patch'…`
  - `:1702` `const paths=el('input');paths.placeholder='Changed files or folders/, comma separated';`
  - `:1841` `const num=ph=>{const i=el('input');i.type='number';i.min='1';i.placeholder=ph;return i};`
  - `:1882-1885` decision text, evidence, owner, days, "Replaces" select; `:1896` appends `el('label','Expires after days (0: never)'),days` (a sibling label with no `for`, so not associated).
  - `:1891` `task.placeholder='A task, to see the packet an agent would get'`
  - `:1908-1911` setup package text, file, name, host map; `:1971-1972`, `:1991`, `:2006`, `:2011`, `:2027`, `:2031-2032`, `:2056`, `:2069`, `:2097`, `:2103-2104`, `:2122`
  - `:2141-2144` partner job form; `:2158` appends `projSel,' ',partner,' ',files,instr,fields,' ',el('label','Hours'),hours` (again an unassociated label)
  - `:2150`, `:2153`, `:2155`, `:2167`, `:2179`, `:2224`, `:2529` (the "Ask the hub" box), `:271` (acceptance criteria textarea)
  - `:1463` `by=bSelect([['model','By model'],…` and `:1700-1701` filter/compare selects: no label, the first option stands in for one.
  - A scripted scan flags about 70 such controls in `board.js`; roughly 40 were read and are listed here, the rest follow the same pattern in lines 1629-2250.
- Settings and project panels:
  - `static/js/connections.js:237` `names.placeholder='Names or ids, comma separated'` and `:241` `choiceSelect(...)` appended with no label (`choiceSelect` at `:180-185` sets none; its other use at `:202` is wrapped in a label).
  - `static/js/change-review.js:63` and `static/js/git-link.js:164` `agent.placeholder='or an agent\'s name'`; `git-link.js:165` `gitSelect('git-rule-action',…)` has no name (the sibling `who` select does: `:158`).
  - `static/js/opencode-config.js:135-139` (config textarea, file input, note), `:157-159` (services textarea, computer select), `:169-173` (key name, value, file, note).
  - `static/js/policy-code.js:121-126` and `:128` `from.append(file,proj,path,rev)`.
  - `static/js/profiles.js:60` and `:118-119`; `static/js/meaning.js:99`; `static/js/task-inbox.js:61` (`new Option('Assign to…','')` as the only name).
- Done correctly in most other places: the per-file `…Field(label,input)` helpers (for example `settings-page.js:253`, `board.js:53`), `aria-label` on filters (`file-explorer.js:64`, `board.js:1088-1089`), `widgets.js:581, 613-614`.

**Minimal fix.** Two steps.
1. A safety net in `static/js/access-keys.js` (it already owns cross-portal keyboard behaviour): on insert, give any `input`, `select` or `textarea` that has no label, `aria-label` or `aria-labelledby` an `aria-label` from its placeholder (or, for a select, its first option's text). About ten lines with one `MutationObserver`; it fixes the accessible name everywhere at once.
2. Then, where the control matters, wrap it properly: `bField('Evidence (optional)',ev)` instead of a bare `ev`, and `l.htmlFor=days.id` for the two sibling labels.

**Safe mechanically?** Step 1 yes (adds an attribute only where none exists). Step 2 no: it changes layout in dense one-line forms and needs a look.

---

### 7. Form field outlines are far below 3:1

**Why it matters.** Text boxes and selects are a `--sunken` fill with a `--line-2` border on a panel. Both differ from the panel by
well under 3:1, so a person with low vision cannot see where a field is until it has text or focus. (WCAG 1.4.11.)

**Evidence.**
- `static/style.css:158`: `input,textarea,select{…background:var(--sunken);border:1px solid var(--line-2);…}`
- Tokens at `style.css:5-6` (dark) and `:37-38` (light).
- Computed: border on field fill **1.80:1 dark, 1.37:1 light**; border on panel **1.60:1 dark, 1.51:1 light**; even `--line-3` (hover) is 2.22:1 / 1.94:1.

**Minimal fix.** Add a token for control borders and use it in `style.css:158`:
`--field-line:#66707f` (dark: 3.88 on the fill, 3.45 on the panel, 3.19 on `--surface-2`) and `--field-line:#808894` (light: 3.25 / 3.58 / 3.31).

**Safe mechanically?** No. It is a visible design change (stronger field borders) and the 33 colour themes in `palettes.css` tint `--line-2`; `portal_tests/palette_contrast.py` should gain the new token and a 3:1 check.

---

### 8. `--faint` text is below 4.5:1 in several places

**Why it matters.** `--faint` is used for placeholders, file sizes, timestamps in history, card footers and hints, all at 11-12.5px.
(WCAG 1.4.3.)

**Evidence.** Tokens: `static/style.css:8` (`--faint:#7c8796`) and `:39` / `:52` (`--faint:#6b7480`). Uses and computed ratios:
- Placeholder, `style.css:159` `input::placeholder,textarea::placeholder{color:var(--faint)}` on `--sunken`: **4.30:1 light** (5.34 dark, passes).
- `style.css:109` `.aside-bottom small{…color:var(--faint)}` on the sidebar: **4.11:1 light**.
- `style.css:345` `.results-note`, `ui/extras.css:37` `.order-hint`, `style.css:132` `footer` on the page background: **4.38:1 light**.
- `style.css:290-294` file icon, folder part and size on a hovered row (`--surface-2`): **4.38:1 dark, 4.37:1 light**.
- `style.css:313` `.history-item small{color:var(--faint)}` on a selected item (`--accent-soft`): **3.53:1 dark, 4.19:1 light**.
- `style.css:364` `.stat-sub` on `--sunken`: 4.30:1 light. On `--surface-3`: 3.91 dark, 4.03 light.
- `palettes.css` never overrides `--faint` (0 occurrences), so every colour theme inherits these.

**Minimal fix.** Light `--faint:#5f6874` (4.80 to 5.65 on every surface, 5.00 on the selected tint) and dark `--faint:#909baa`
(5.05 to 6.91, 4.57 on the selected tint). Change the three declarations (`style.css:8, 39, 52`) and the copies in
`portal_tests/palette_contrast.py:329`.

**Safe mechanically?** Yes for the two values; rerun the palette test because tinted surfaces differ slightly per theme.

---

### 9. Hovered "Delete" buttons are white on `#e5484d` in the dark theme: 3.91:1

**Why it matters.** The moment someone points at a destructive button its 13px label drops below 4.5:1. (WCAG 1.4.3.)

**Evidence.** `static/style.css:14` `--danger-strong:#e5484d;` and `:149` `.danger:hover{background:var(--danger-strong);border-color:var(--danger-strong);color:#fff}`. Light uses `#c62a2f` (5.57:1, passes).

**Minimal fix.** Dark `--danger-strong:#cf3438` (5.00:1 with white), or reuse the light value.

**Safe mechanically?** Yes.

---

### 10. Phone touch targets below 44px

**Why it matters.** On a phone the main navigation, most buttons and every small button are 22 to 36px tall. People with tremor or
large fingers mis-tap. (WCAG 2.5.5 is AAA, but this is the size the task asks for and what Apple and Google recommend.)

**Evidence.**
- Phone navigation: `static/style.css:468` `.nav{…padding:7px 12px;font-size:13.5px…}`: 13.5px × 1.6 line height + 14px = about 35.6px.
- `style.css:135` `button,.button{…min-height:36px…}`; `:152` `.sm{min-height:30px…}`; `:153` `.chip{…min-height:30px…}`; `:753` `.audit-chip{min-height:28px…}`.
- `style.css:396` `.toast-close{min-height:0;padding:3px;…}` around a 16px icon: about 22px, and error toasts stay until dismissed.
- `style.css:308` `.rev-link{…padding:2px 4px;…min-height:0…}`; `:162` tick boxes 16×16 (most sit in a label, which helps).
- Only the board is sized for touch: `style.css:1278` `@media (pointer:coarse){.board-card,.bv-switch .chip,.bv-select,.board-select{min-height:44px}}`, plus `:1208` and `:1217` for the Work Log.
- Fine already: text fields (about 44px), `select{…min-height:44px}` (`style.css:164`), project tabs on a phone (about 44.6px).

**Minimal fix.** Extend the rule at `style.css:1278`:
```css
@media (pointer:coarse){
  button,.button,.nav,.chip,.sm,label.inline{min-height:44px}
  .toast-close{min-width:44px;min-height:44px}
  button.link-button,.md-body .md-link,.now-project,.fx-crumb{min-height:0}   /* inline links stay inline */
}
```

**Safe mechanically?** No. Dense rows (row actions, chips rows, the Work Log) will grow; look at a phone before shipping.

---

### 11. The sidebar is fixed with no scrolling, so its bottom is cut off in short windows

**Why it matters.** At browser zoom of 125-150% on a laptop (or a short window), the Jump to and Settings buttons at the bottom of the
sidebar fall below the viewport and cannot be scrolled to with a mouse. (WCAG 1.4.10, 1.4.4.)

**Evidence.** `static/style.css:84`: `aside{position:fixed;inset:0 auto 0 0;width:248px;…display:flex;flex-direction:column;z-index:20}` with no `overflow`. The content needs roughly 580px (30+22 padding, 32 brand, 36 gap, seven items of about 43px, More and Navigation at 30px each, Jump to and Settings). The phone layout only starts at 760px wide (`style.css:461`), so a 1024×480 CSS-pixel viewport gets the clipped desktop sidebar.

**Minimal fix.** `aside{overflow-y:auto;overscroll-behavior:contain}` in `style.css:84`.

**Safe mechanically?** Yes; check once that the Settings menu, which opens upward (`#settings-menu{…bottom:calc(100% + 6px)…}`), is still fully visible.

---

### 12. Two sticky bars eat a short or heavily zoomed screen

**Why it matters.** On a phone layout the header is sticky and the project tab bar is sticky under it, and the tab bar wraps to two or
three rows. At 400% zoom (a 320×256 CSS-pixel viewport) or a phone in landscape, they cover most of the screen and the content scrolls
in a sliver. (WCAG 1.4.10.)

**Evidence.** `static/style.css:462` `aside{inset:auto;position:sticky;top:0;…}`; `:271` `.subnav-wrap{position:sticky;top:0;…}`; `:485` `.subnav-wrap{top:var(--topbar,0px);…}`; `static/settings-menu.css:25` `@media (max-width:760px){.subnav{flex-wrap:wrap}…}`.

**Minimal fix.** `@media (max-height:480px){aside,.subnav-wrap{position:static}}`.

**Safe mechanically?** Yes.

---

### 13. Scrolling text boxes cannot be scrolled with the keyboard in Safari

**Why it matters.** The resume prompt, diffs, file previews and the skill pop-up scroll inside a box that holds nothing focusable.
Chrome and Firefox make such boxes focusable by themselves; Safari does not, so a keyboard user there cannot read past the first screen.
(WCAG 2.1.1.)

**Evidence.** `static/style.css:282` `pre{…max-height:420px;overflow:auto…}`; `:283` `.resume{max-height:520px}`; `:427` `.diff{…max-height:52vh…}`; `:410` `.dialog-body{…overflow:auto…}`; `:536` `.file-pane-body{…max-height:70vh;overflow:auto}`. Markup: `static/index.html:45` `<pre id="resume" class="resume">`, `:68` `<div class="dialog-body"><pre id="skill-md">`, `:70` `<pre id="diff-file" class="diff" hidden>`. Only two elements in the portal get `tabIndex=0` (`settings-page.js:1095`, `board_live.js:10`).

**Minimal fix.** Add `tabindex="0"` to `#resume`, `#diff-file`, `#file-pane-body`, `#file-dialog-body` and the skill dialog's `.dialog-body` (with `role="region"` and an `aria-label` such as "Resume prompt").

**Safe mechanically?** Yes.

---

### 14. A project page has no h1, and two views skip a heading level

**Why it matters.** Screen-reader users move by headings. On a project the page header (the only h1) is hidden, so the page starts at
h2; Status and Skills jump from h1 to h3. (WCAG 1.3.1, 2.4.6.)

**Evidence.** `static/style.css:116` `body[data-view=detail] #page-header{display:none}`; `static/index.html:35` `<h2 id="project-name"></h2>`; `:63` `<section id="status-view"…><div class="panel-heading section-title"><h3>Overview</h3>`; `:60` Skills: `<h3>Import from a git repository</h3>` directly under the h1. (Connect devices uses h2 correctly at `:54`.)

**Minimal fix.** Make `#project-name` an `<h1>` (the style at `style.css:259` targets `.project-heading h2`: change it to `.project-heading :is(h1,h2)`), and change the h3 of top-level panels in Status, Skills and Memories to h2 with a class that keeps the size (`style.css:69` sets the h3 size).

**Safe mechanically?** Mostly: `ui/project-order.js:113` and others look the element up by id (`'project-name'`), not by tag, but grep for `.project-heading h2` and `h3` selectors first.

---

### 15. "Selected" file and revision rows are marked by colour only

**Why it matters.** The chosen file in a list, diff or skill is shown with a tinted background and nothing else; a screen reader gets no
"current" state. (WCAG 1.3.1, 4.1.2.)

**Evidence.** `static/js/files.js:85` `x.classList.toggle('selected',x===button)`; `static/js/history.js:88`; `static/js/approvals.js:113`; `static/js/skills.js:152`; `static/js/file-explorer.js:133` and `:139`; style `static/style.css:289` `.file.selected{background:var(--accent-soft);border-color:var(--accent-line)}`.

**Minimal fix.** Beside each `classList.toggle('selected',on)` set `aria-current`: `x.toggleAttribute('aria-current',on)` (or `setAttribute('aria-current','true')` / `removeAttribute`).

**Safe mechanically?** Yes.

---

### 16. Project, skill and memory cards are one big button with the heading inside

**Why it matters.** A button flattens its contents, so the card's `<h2>` is not a heading to assistive tech, and the button's name is
the whole card read in one breath (title, description, latest checkpoint, dates, badges). (WCAG 1.3.1, 2.4.6.)

**Evidence.** `static/js/projects.js:103` `const card=el('button',undefined,'card'+…)`; `static/js/skills.js:51`; `static/js/memories.js:36`; `static/style.css:209` `.card h2{…}`.

**Minimal fix.** Keep the markup and give each card a short name and description: `card.setAttribute('aria-label',p.name)` plus `aria-describedby` pointing at the description element (as `board-views.js:93` already does for board cards with `b.setAttribute('aria-label',[t.title,who,s.text]…)`). The fuller fix is an `<article>` with the heading holding the link or button.

**Safe mechanically?** The `aria-label` yes. The restructure no (`ui/project-order.js` and `removal-guard-bulk.js` reach into the cards).

---

### 17. The "/" shortcut cannot be turned off

**Why it matters.** A single-character shortcut fires for speech-input users whenever a dictated word contains it and focus is not in a
field. WCAG 2.1.4 asks for a way to turn it off or remap it.

**Evidence.** `static/js/projects.js:196-203`: `document.addEventListener('keydown',e=>{ if(e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey)return; … field.focus();field.select() })`. Advertised with `aria-keyshortcuts="/"` at `static/index.html:27, 60, 62`.

**Minimal fix.** Read a preference (for example `localStorage['aihub-keys']!=='off'`) at the top of that handler and add a "Keyboard shortcuts" switch beside Motion in the Settings menu; hide the `<kbd>/</kbd>` hints when off.

**Safe mechanically?** The guard yes; the switch is a small feature.

---

### 18. Toasts: nested live regions, short timing, tiny close button

**Why it matters.** The container is itself a polite live region and each toast inside has `role="status"` or `role="alert"`, which
some screen readers read twice. Informational toasts disappear after 5.2 seconds with no way to bring them back, which is short for
magnifier users (hover and focus do pause them).

**Evidence.** `static/index.html:20` (`aria-live="polite"` on `#notice`); `static/js/base.js:53` `t.setAttribute('role',error?'alert':'status');`; `base.js:33` `const TOAST_MS=5200;`; close button `base.js:54` with `style.css:396` (about 22px, see item 10).

**Minimal fix.** Remove `aria-live="polite"` from `#notice` (keep `role="region"` and the label); raise `TOAST_MS` to about 8000 or scale it with the text length.

**Safe mechanically?** Yes.

---

### 19. Data tables have no header scope or caption, and some have no `<thead>`

**Why it matters.** Screen readers announce column headers per cell only when the table is marked up as one. (WCAG 1.3.1.)

**Evidence.** `static/js/status.js:178-181` (`el('th',h)` without `scope`, no caption); `static/js/board.js:1471-1472` (`hr.append(el('th',h))` straight into the table, no `<thead>`), `:1569`, `:1766`, `:1864`; `static/js/markdown.js:202`. No `scope` or `<caption>` anywhere in `static/`.

**Minimal fix.** `const th=el('th',h);th.scope='col'` in those five places, and `table.setAttribute('aria-labelledby',…)` pointing at the heading above (or a visually hidden `<caption>`).

**Safe mechanically?** Yes.

---

### 20. Form errors are not tied to their fields

**Why it matters.** A validation error appears as a toast ("Pick who the rule is for.") while focus stays on the button; nothing marks
which field is wrong. With item 1 fixed the message is at least announced, but the field is not identified in code. (WCAG 3.3.1 is met
by the text; this is the 3.3.3 / 4.1.2 polish.)

**Evidence.** No `aria-invalid` anywhere in `static/` and `aria-describedby` only in `file-editor.js` and `signin-settings.js`. Examples: `static/js/change-review.js:68` `if(!subject)throw Error('Pick who the rule is for.');`, `static/js/file-editor.js:407` `notice('Give the new file a name, like notes/todo.md.',true);return`, `static/js/impact.js:110` `if(!pick.value){notice('Pick a project.');return}`.

**Minimal fix.** A helper in `base.js`, `fieldError(input,text)`: sets `aria-invalid="true"`, focuses the input, calls `notice(text,true)` and clears the flag on the next `input` event. Use it in new code and convert the most used forms first.

**Safe mechanically?** No (call sites differ).

---

### 21. Text fields are 14px, so iPhones zoom the page on focus

**Why it matters.** iOS Safari zooms in whenever a focused field's text is under 16px and does not zoom back; on a phone every tap into
a field shifts the layout. Not a WCAG failure, but people feel it. The editor already avoids it.

**Evidence.** `static/style.css:158` `input,textarea,select{…font-size:14px…}`; the editor's own fix at `style.css:1123` `.ed-code{font-size:16px}   /* 16px keeps phones from zooming in when the text gets focus */`.

**Minimal fix.** `@media (pointer:coarse){input,textarea,select{font-size:16px}}`.

**Safe mechanically?** Yes.

---

### 22. Truncated text is only available as a mouse tooltip

**Why it matters.** Agent task lines and card descriptions are clamped to one to three lines; the full text is in a `title`, which
keyboard and touch users cannot open.

**Evidence.** `static/js/agents-now.js:45-46` `task.textContent=r.task||…;task.title=r.task||'';` and `done.title=r.result||''` with `static/style.css:638-639` (`-webkit-line-clamp:2` / `1`); `static/style.css:210` `.card p{…-webkit-line-clamp:3…}`; `static/ui/project-order.js:51` `latest.title = latest.textContent`.

**Minimal fix.** For Agents now, a "Show more" toggle (or let the row expand on click/Enter) when the text is clamped. Cards are fine as they open the full project.

**Safe mechanically?** No.

---

### 23. A few mouse-only or shortcut-clashing interactions

**Why it matters.** Small gaps for keyboard users.

**Evidence.**
- `static/ui/computer-strip.js:130-136`: `const cell = el('span', 'cs-cell'); … cell.onclick = () => { openProject(last.project)… }` inside a track marked `aria-hidden` (`:129`). The counts are in text beside it, but opening the project from an hour cell is mouse-only.
- `static/ui/project-order.js:119-131`: Alt+ArrowLeft / Alt+ArrowRight reorder a pinned card and call `e.preventDefault()`: on Windows and Linux that is the browser's Back and Forward.
- `static/js/board.js:1235-1240` (`boardShotView`): a `div` with `role="dialog"`, no `aria-modal`, and Tab can leave it into the pop-up behind.

**Minimal fix.** Leave the heatmap as decoration (it has a text summary) or add a visually hidden list of links; change the pin shortcut to Shift+Alt+Arrow or add "Move left/right" buttons; add `aria-modal="true"` and keep Tab on the Close button in `boardShotView` (there is only one control).

**Safe mechanically?** `aria-modal` yes; the others no.

---

### 24. Very small text

**Why it matters.** Several labels are 10.5-11px, uppercase and letter-spaced. They pass contrast, but they are hard to read and do not
grow unless the whole page is zoomed.

**Evidence.** `static/style.css:73` `kbd{font:11px/1…}`; `:81` `.eyebrow,.caption{font-size:11px;…text-transform:uppercase}`; `:95` `.caption{…font-size:10.5px}`; `:196` `.count{…font-size:11px…}`; `:418` `.diff-kind{font:600 10.5px/1…}`; `static/ui/extras.css:13` `.cmdk-open kbd{font-size:10.5px}`, `:22` `.cmdk-group{…font-size:11px…}`, `:45` `.chip-n{font-size:11px…}`.

**Minimal fix.** Floor these at `var(--fs-xs)` (12px).

**Safe mechanically?** Yes.

---

### 25. Focus is not visible in the Jump to box and the file editor

**Why it matters.** Both remove the field's focus style. Each is the only field in its pop-up and shows a caret, so the impact is small.

**Evidence.** `static/ui/extras.css:20` `.cmdk-input:focus{box-shadow:none;border-color:var(--line)}`; `static/style.css:1107` `.ed-ta:focus{border:0;box-shadow:inset 0 0 0 2px var(--accent-soft)}` (the same 1.3:1 tint as item 2).

**Minimal fix.** `.cmdk-input:focus-visible{border-bottom-color:var(--accent)}` and `.ed-ta:focus-visible{box-shadow:inset 0 0 0 2px var(--accent)}`.

**Safe mechanically?** Yes.

---

### 26. Sign-in page: all buttons are disabled while checking and fields are emptied on failure

**Why it matters.** After a wrong code, the password and code are cleared and the message appears in a polite status line; focus is not
put back in the password field, and a button that had focus was disabled meanwhile. Minor, but it is the first page anyone meets.

**Evidence.** `hubweb/oauth_page.py:29` `const busy=on=>document.querySelectorAll('button').forEach(b=>b.disabled=on);` and `:30` `…catch(x){say(x.message,true);$('password').value='';$('code').value='';busy(false)}`. The rest is right: labels (`:71` `<label for="password">`), `autocomplete="current-password"` and `one-time-code`, `inputmode="numeric"`, `<main>`, `lang`, `role="status"` (`:73`), focus ring (`:16`).

**Minimal fix.** In the catch: `$('password').focus()`, and set `aria-invalid="true"` on both fields until the next input.

**Safe mechanically?** Yes.

---

### 27. Loading states are silent

**Why it matters.** Skeleton placeholders are hidden from screen readers and `aria-busy` is set, but nothing says "loading" or "loaded"
for the project list or a project. Low impact because loads are short.

**Evidence.** `static/js/base.js:22` (`skel` sets `aria-hidden`), `static/index.html:30` `<div id="project-list" class="grid" aria-busy="true">`, `static/js/detail.js:55` `$('detail-view').setAttribute('aria-busy','true')`. Home and the Work Log do it properly (`index.html:23`, `board.js:1376`).

**Minimal fix.** One visually hidden `role="status"` line per view written by `refresh()` and `openProject()` ("Loading projects…", "12 projects").

**Safe mechanically?** Yes.

---

## Part 2. Contrast numbers computed

Colours from `static/style.css:5-14` (dark) and `:37-42` (light). Ratio needed: 4.5:1 for text, 3:1 for control outlines and focus rings.

| Pair | Dark | Light | Result |
|---|---|---|---|
| `--text` on `--bg` | 16.32 | 16.47 | pass |
| `--text` on `--surface` | 14.81 | 17.81 | pass |
| `--text-2` on `--surface` | 10.65 | 11.50 | pass |
| `--muted` on `--bg` | 7.53 | 5.99 | pass |
| `--muted` on `--bg-side` | 7.24 | 5.62 | pass |
| `--muted` on `--surface` | 6.83 | 6.48 | pass |
| `--muted` on `--surface-2` | 6.32 | 5.99 | pass |
| `--muted` on `--surface-3` | 5.63 | 5.51 | pass |
| `--muted` on `--sunken` | 7.69 | 5.88 | pass |
| `--faint` on `--bg` | 5.23 | **4.38** | light fails |
| `--faint` on `--bg-side` | 5.02 | **4.11** | light fails |
| `--faint` on `--surface` | 4.74 | 4.74 | pass (just) |
| `--faint` on `--surface-2` | **4.38** | **4.37** | both fail |
| `--faint` on `--surface-3` | **3.91** | **4.03** | both fail |
| `--faint` on `--sunken` (placeholder) | 5.34 | **4.30** | light fails |
| `--faint` on selected tint (`--accent-soft` over `--surface`) | **3.53** | **4.19** | both fail |
| `--accent-ink` on `--surface` | 12.32 | 6.80 | pass |
| `--accent-ink` on `--accent-soft` over `--surface` | 9.18 | 6.02 | pass |
| `--accent-ink` on active nav item (tint over `--bg-side`) | 9.96 | 5.24 | pass |
| `--on-accent` on `--accent` (primary button) | 10.94 | 5.33 | pass |
| `--success` / `--warn` / `--danger` / `--info` / `--neutral` on `--surface` | 10.93 / 10.73 / 8.57 / 9.30 / 8.15 | 5.97 / 6.16 / 6.57 / 6.36 / 6.00 | pass |
| Pills (colour on its own 13% tint): success / warn / danger / info / neutral | 8.12 / 8.08 / 6.69 / 7.09 / 6.36 | 4.97 / 5.10 / 5.27 / 5.24 / 5.03 | pass |
| `.danger` button label on its fill | 6.81 | 5.33 | pass |
| White on `--danger-strong` (hovered Delete) | **3.91** | 5.57 | dark fails |
| Field border `--line-2` on field fill `--sunken` | **1.80** | **1.37** | both fail 3:1 |
| Field border `--line-2` on `--surface` | **1.60** | **1.51** | both fail 3:1 |
| `--line-3` (hover border) on `--surface` | **2.22** | **1.94** | both fail 3:1 |
| Focus ring `--accent` on `--bg` / `--surface` | 13.58 / 12.32 | 4.92 / 5.33 | pass |
| Tick-box focus ring (3px `--accent-soft`) on `--surface` | **1.34** | **1.13** | both fail 3:1 |
| Disabled button label (50% opacity) | 4.44 | 3.24 | exempt (disabled) |
| Syntax colours on `--sunken`, lowest (comment, punctuation) | 6.33 | 5.80 | pass |
| Diff added / removed text on its tint | 12.32 / 10.62 | 6.66 / 7.02 | pass |

Proposed replacements, with their ratios:

| Token | Now | Proposed | Ratios with the proposal |
|---|---|---|---|
| Light `--faint` | `#6b7480` | `#5f6874` | 5.22 bg, 4.90 side, 5.65 surface, 5.22 surface-2, 4.80 surface-3, 5.12 sunken, 5.00 selected tint |
| Dark `--faint` | `#7c8796` | `#909baa` | 6.76 bg, 6.50 side, 6.13 surface, 5.67 surface-2, 5.05 surface-3, 6.91 sunken, 4.57 selected tint |
| Dark `--danger-strong` | `#e5484d` | `#cf3438` | 5.00 with white |
| New dark `--field-line` | (`--line-2` `#363e4a`) | `#66707f` | 3.88 on sunken, 3.45 on surface, 3.19 on surface-2 |
| New light `--field-line` | (`--line-2` `#cdd3dc`) | `#808894` | 3.25 on sunken, 3.58 on surface, 3.31 on surface-2 |

The 33 colour themes in `static/palettes.css` were not recomputed (generated file, skipped as asked). Its header says
`portal_tests/palette_contrast.py` holds accent and muted text to 4.5:1 and body text to 7:1; that script does not check `--faint`
beyond listing it (`:329`), nor field borders.

---

## Part 3. Already handled well (do not redo)

- **Document basics.** `<html lang="en">` on all six pages and the sign-in shell; viewport is `width=device-width,initial-scale=1` everywhere with no `user-scalable=no` or `maximum-scale`; `color-scheme` meta.
- **Skip link and landmarks.** `index.html:3` skip link to `#main`, `index.html:18` `<main id="main" tabindex="-1">`, `index.html:6` `<nav class="nav-list" aria-label="Sections">`, `aria-current="page"` kept in step by `views.js:31-32`.
- **Focus ring.** A global `:focus-visible` ring (`style.css:77`) at 13.6:1 dark and 4.9:1 light; text fields replace it with an accent border (7.7:1 / 3.5:1 change against the resting border).
- **Tabs.** Project tabs (`index.html:37-44`, `detail.js:10-32`) and every bar from `tabBar()` (`settings-page.js:9-52`) have `role="tablist"`/`tab`, `aria-selected`, roving `tabindex`, Arrow/Home/End, and `aria-controls` with `role="tabpanel"` (`settings-page.js:204, 445-446`).
- **Pop-ups.** All are native `<dialog>` opened with `showModal()` (focus trap and Escape from the browser), every one has `aria-labelledby` or `aria-label` (scripted check: none missing), Escape animates (`base.js:115-116`), and `access-keys.js` returns focus to the opener (or its stand-in after a redraw) and makes Escape clear a search box before closing.
- **Menus.** The Home "New" menu and project tools menu (`home-calm.js:38-59`, `project-tools.js:52-75`) use `aria-haspopup`, `aria-expanded`, `role="menu"`/`menuitem`, Arrow keys and Escape with focus return; the Settings menu closes on Escape and focus-out (`app.js:140-141`).
- **Jump to.** A proper combobox with `aria-activedescendant`, `role="listbox"`/`option`, `aria-selected` (`ui/command-palette.js:118-152`).
- **No drag and drop anywhere.** No `draggable`, `dragstart`, `pointerdown` or `mousedown` handlers in `static/`. Reordering is by labelled Up/Down buttons (`widgets.js:492-493, 713-714`), a sort select and pin shortcuts; board cards move with buttons.
- **Board cards.** `board.js:173` creates `<button role="listitem">`, but `board-views.js:249` wraps `boardCard` so every card goes through `bvCard`, which moves the role to a wrapper and gives the button an `aria-label` (`board-views.js:93-98`). Only the `catch` fallback would leave the bad role.
- **Status is never colour alone on the board.** `board-views.js:72-78`: a mark plus words; pills (`views.js:75`) always carry text; charts are `role="img"` with a text label (`widgets.js:369, 406, 424`); the computer strip has a text summary beside the hidden heatmap.
- **Toasts.** `role="status"`/`alert`, a labelled Dismiss button, timers pause on hover and focus, errors stay until dismissed (`base.js:41-67`).
- **Reduced motion.** `style.css:500-505` cuts every animation and transition; `base.js:10-13` (`anim`) and `ui/core.js:11-21` skip scripted motion; smooth scrolling is guarded (`approvals.js:132`, `markdown.js:257`); there is a Motion switch. The other pages load `style.css`, so they inherit it. `ui/ui.css:239` and `settings-menu.css:135` add their own.
- **Transparency and contrast preferences.** `app.js:36` honours `prefers-reduced-transparency`, `prefers-contrast: more` and `forced-colors` for see-through panels.
- **Home refresh.** Pauses the redraw while focus is inside Home (`home.js:253-261`).
- **Sign-in and account pages.** Visible labels, `autocomplete="current-password"`, `new-password`, `one-time-code`, `inputmode="numeric"`, `role="status"` notes (`hubweb/oauth_page.py:71-73`, `login-setup.html:18, 26, 35`, `me.html:12, 21`). The logo has `alt` (`oauth_page.py:63`).
- **Busy buttons.** `helpers.js:17-18` sets `disabled` and `aria-busy`.
- **Icons.** Every inline SVG icon is `aria-hidden="true"`; the scripted scan found no icon-only button without a name (the toast close button has `aria-label`, `base.js:54`).
- **Touch on the board and Work Log.** `style.css:1278`, `:1208`, `:1217` already give 44px.
