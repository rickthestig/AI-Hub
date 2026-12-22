# AI Hub portal: usability ("quality of life") audit

Read-only review of the portal's front-end source in `static` on 2026-12-21. Nothing under `the repository` was changed, no
browser was used and no code was run against a hub, so every finding below is a reading of the code, not an observed failure. Line numbers
are those of the local copy. `index.html` has very long lines; where a line is quoted the element id is given too.

**How roadmap coverage is marked.** Each item ends with one of:

- **Covered: <id>** the roadmap (`docs/orchestration-roadmap.md`) plans this, or `docs/ui-redesign.md` says it was built in 1.195 to 1.202.
- **Partly: <id>** the roadmap states the principle but not this case, or the built part does not reach this screen.
- **Not covered** nothing in the roadmap or in the 1.195 to 1.202 notes names it.

Roadmap sections without an id are cited by heading, for example "Next steps > Home and navigation".

Risk is the risk of making the proposed fix (low, medium, high), not the severity of the problem.

## Contents

1. Findings, ranked by user impact (Q-01 to Q-37; Q-37 groups nine smaller ones)
2. Native alert / confirm / prompt calls (all 213)
3. Preferences: what is kept in the browser and what is synced
4. Refresh loops and their periods
5. Jargon: the top 20 terms
6. Feature ideas (20)
7. What was not checked

---

## 1. Findings, ranked by user impact

### Q-01 The Board's "Add" pop-up throws away everything typed on Escape or Cancel

- **What the user experiences.** They write a title and up to 8,000 characters of detail for a new item, press Escape (or Cancel, or the
  phone's back gesture), and the text is gone. Opening Add again shows an empty form. There is no warning and no draft.
- **Evidence.** `static/js/board.js:683` `d.addEventListener('cancel',e=>{e.preventDefault();shut(d)})`; `board.js:729`
  `cancel.onclick=()=>shut(d)`; `board.js:739` `d.replaceChildren(form);openDialog(d);title.focus();` (a new empty form on every open);
  the detail box is `bArea('',...,8000)` at `board.js:685`.
- **Minimal fix.** Keep the last unsent `{title, detail, project, priority}` in a module variable when the pop-up closes without a send, and
  fill the new form from it (clear it after `board_task_add` succeeds). Ask "Discard this item?" on Escape only when title or detail has text.
- **Risk.** Low.
- **Roadmap.** Partly: UI-06 (Dialogs row: "Escape discarding unsaved work without warning" is listed as a regression to prevent). No
  ticket names this pop-up.

### Q-02 Text typed in "Save a checkpoint" or the Handoff note follows you into another project

- **What the user experiences.** They start a checkpoint summary in project A, open project B to check something, come back to Overview and
  press Save checkpoint: the summary written for A is saved into B. The same holds for the Handoff note and agent box. Nothing warns that
  the text was written for another project.
- **Evidence.** The form is one static element (`index.html:46`, `#checkpoint-form`, `#summary`, `#prompt`, `#next-steps`) and is only
  reset after a successful save: `static/js/projects.js:87` `await api('checkpoint',{project_id:current.id,...summary:$('summary').value...});$('checkpoint-form').reset()`.
  `openProject` and `renderDetail` (`static/js/detail.js:49-65`, `:286-319`) never clear it; the only touch is
  `detail.js:318` `$('checkpoint-form').querySelector('button').disabled=...`. The handoff note is cleared only after a send
  (`static/js/handoffs.js:111-112`).
- **Minimal fix.** In `openProject`, when `current.id` changes: if any of the four boxes has text, keep it per project id in a `Map` and
  restore it when that project is opened again; otherwise clear. Show "Draft for <project>" above the form when a draft is restored.
- **Risk.** Low.
- **Roadmap.** Partly: UI-03 ("Switching projects cancels obsolete reads and asks about unsaved edits"). The cross-project save is not named.

### Q-03 Editing a memory: a click outside the pop-up, Escape or Close discards the edit; Save can be pressed twice

- **What the user experiences.** They rewrite a memory (up to 12,000 characters), click the dimmed area beside the pop-up by accident, and
  the pop-up closes. Opening the memory again shows the old text. Save has no busy state, so a double click sends two saves.
- **Evidence.** `index.html:69` `<dialog id="memory-dialog" class="wide" ...>`; `static/js/base.js:117-121` closes every `.wide` dialog on
  an outside click (`if(e.clientX<r.left||...)shut(d)`) and `base.js:116` closes on Escape with no check; `static/js/memories.js:108`
  `$('memory-body').value=m.body` overwrites the box on every open; `memories.js:121` `$('close-memory').onclick=()=>shut(...)`;
  `memories.js:122` `$('memory-edit').onsubmit=run(async()=>{...})` uses `run`, not `busyHandler`.
- **Minimal fix.** In `showMemory` remember `m.body`; before `shut` (outside click, Escape, Close) compare and ask "Discard your changes
  to <name>?"; skip the outside-click close for any dialog that holds a changed `textarea`. Use `busyHandler` with the Save button.
- **Risk.** Low.
- **Roadmap.** Partly: UI-06 (Dialogs row). The double submit is covered in principle by "Next steps > Transition rules" step 5 ("Disable
  duplicate submission").

### Q-04 After the session ends, the sign-in pop-up comes back seconds after Cancel; the separate pages lose typed text

- **What the user experiences.** (a) On the Board or Home with an expired session, "Confirm your identity" opens by itself, on top of
  whatever they were doing. If they press Cancel to finish reading or to copy their text, it opens again within 3 seconds on the Board
  (15 to 30 seconds elsewhere), every time. (b) On the Alerts, Clashes, Setup guide and Sign-in pages an expired session sends the whole
  page to the sign-in page, so anything typed there (a webhook address, a hand-written clash resolution) is lost.
- **Evidence.** (a) `static/js/base.js:69` `if(r.status===401&&d.error==='Authentication required'){stepUp('','oauth/portal?next='+stepUpBack());throw ...}`
  runs for every call, including background reads; `static/js/reauth.js:12` only checks `if($('hub-reauth'))return`, and `reauth.js:19`
  removes the dialog on close; the Board asks the hub every 3 seconds (`static/js/board.js:1201-1209`, `api('board_stamp',{})`), Home every
  15 (`static/js/home.js:285`). (b) `static/alerts.js:35`, `static/clashes.js:32`, `static/setup-guide.js:25`, `static/login-setup.js:27`:
  `location.assign(signinUrl(false));throw Error('Signing in again...')`.
- **Minimal fix.** (a) Give `api` an optional `background` flag used by the timers; a background 401 sets a thin banner "You are signed
  out. Sign in" instead of opening the dialog, and a dismissed dialog is not reopened by a background call for that page visit. (b) On the
  four pages, show the same in-place sign-in window as `reauth.js` instead of leaving the page.
- **Risk.** Medium (touches every request path; needs the reauth tests).
- **Roadmap.** Partly: "Next steps > Transition rules" step 7 ("Reauthenticate in the current surface, preserve permitted non-secret
  edits") and the failure matrix row "Sign-in expires during approval"; UX-15. The reopen loop and the four separate pages are not named.

### Q-05 213 native browser dialogs (168 confirm, 24 prompt, 21 alert), some asking the user to type a keyword

- **What the user experiences.** Yes/no questions, text entry and even results arrive as the browser's own grey boxes: no hub styling, no
  title, no named buttons (always OK/Cancel), no dark theme, they block the page, and a browser can offer "don't show more dialogs", which
  then silently turns every later confirm into a "no". The worst are prompts that expect an exact word:
  - Key permissions: `static/js/connections.js:31` `prompt('Enter read-only, write, or publish (...)')` then `:33`
    `if(!['read-only','write','publish'].includes(mode))throw Error('Unknown permission')`, then `:34`
    `prompt('Expiry in UTC (YYYY-MM-DD), or blank for no expiry',...)`. No success message afterwards (`:38-39`).
  - Budgets: `static/js/usage-cost.js:101-102` two prompts ("budget in dollars", "Alert first at this share (1 to 99 %)").
  - Storage quota: `usage-cost.js:120-121` a number in MB, then `prompt('warn (...) or block (...)')` typed by hand.
  - Results shown with `alert`: `static/js/board.js:2133`, `:2185`, `:2202` (a multi-line list of step results), and `alert(e.message)`
    in 14 places in the Work Log tools (`board.js:2099` to `:2221`) instead of the portal's toast.
- **Evidence.** The full list is in section 2 (213 calls in 67 files; `board.js` alone has 63). There is no shared ask/confirm helper in
  `static/js/base.js` (it has `openDialog`, `shut`, `notice` only).
- **Minimal fix.** Add three small promise helpers to `base.js` built on `<dialog>` and `openDialog`/`shut`: `askYesNo({title, text, yes,
  no, danger})`, `askText({title, label, value, hint, required})`, `askChoice({title, options})`. Replace in this order: the 24 prompts
  (the typed keywords become a `<select>`, the date a date box), the 21 alerts (errors to `notice(...,true)`, results into the panel),
  then the destructive confirms with a button that names the act ("Delete memory", "Revoke key").
- **Risk.** Medium (many call sites; each replacement is mechanical; `confirm` is synchronous and the helpers are not, so each handler
  needs `await`).
- **Roadmap.** Not covered. UI-06 (Dialogs row) and the "What to remove" row "Short confirmations in dialogs" are the nearest; neither
  mentions the browser's own dialogs.

### Q-06 The browser's Back button leaves the hub instead of going back one screen

- **What the user experiences.** Home, open a project, Files tab, press Back: the browser goes to whatever site was open before the hub
  (or does nothing in a new tab). Back never closes a pop-up either. Reload does return to the same view and tab.
- **Evidence.** `static/js/route.js:35` `history.replaceState(history.state,'',location.pathname+location.search+h)`; the file's own header
  (`route.js:2`) says "history.replaceState, so moving around adds no history entries". No `pushState` and no `popstate` listener exist
  anywhere in `static/` (only `hashchange` at `route.js:89`).
- **Minimal fix.** In `routeWrite`, use `pushState` when the *view* or the *open project* changes and keep `replaceState` for tab changes
  inside a view; the existing `hashchange` handler already opens the place the address names. Close an open `<dialog>` on `popstate`
  before navigating.
- **Risk.** Medium (back/forward loops must be tested with `routeBusy`).
- **Roadmap.** Covered (planned, not built): "Next steps > Home and navigation" ("Respect browser Back, Forward, refresh and opening in a
  new tab"); UI-02 regression gate ("reliable Back behavior").

### Q-07 The Board is an empty page while it loads and stays empty, with no message, when the read fails

- **What the user experiences.** Clicking Board shows a blank area until the hub answers. If the request fails (network, an error on the
  hub) the area stays blank: no error, no Retry. The same silent pattern hides other panels (Agents now, Task inbox, Routines, Quick tasks,
  Off-disk copies, Approvals on Home) whenever their read fails.
- **Evidence.** `static/js/board.js:323-325` `const b=await api('board_list',{done:30}).catch(()=>null);const box=boardPanel();if(!b){box.hidden=true;return}`;
  the panel is created hidden (`board.js:86` `box.hidden=true;   // shown once the hub answers`). Silent catches:
  `static/js/agents-now.js:108`, `task-inbox.js:154`, `routines.js:270`, `prompt-handoffs.js:113`, `offsite.js:252`,
  `approvals-widget.js:74` (all "an older hub ...: show nothing"). A pattern search finds 135 empty or null-returning catches in
  `static/js`, `static/ui` and the page scripts.
- **Minimal fix.** Show `skelRows` in the Board view at once (as Projects, Memories and Connect devices already do); on failure show
  "We couldn't load the board." with Retry. In the silent catches, tell "the hub has no such operation" (keep hiding) from any other
  error (show a one-line "Couldn't load <panel>. Retry").
- **Risk.** Low to medium (must not show errors on an older hub that lacks the operation).
- **Roadmap.** Partly: UI-06 (Loading and errors row: "Blank pages" to prevent), UI-02 item 7, "Next steps > Transition rules" step 2.
  Built for Simpler Home (1.196.0) and three Work Log parts (1.200.0) only.

### Q-08 Clash screen: text typed under "Write my own" is lost when any other choice is made

- **What the user experiences.** Settling a clash with several regions, they type their own merged text for region 2 (not yet pressing
  "Keep my text"), then pick a side for region 1. The whole file list is redrawn and the typed text is gone; every opened "What it was
  before either change" closes too.
- **Evidence.** `static/clashes.js:84` `async function pickAndShow(id,args){const d=await api(OP.pick,...);paint(id,d)}`; `clashes.js:138`
  `$('cl-files').replaceChildren(...d.files.map(f=>fileBox(id,f)))`; the box is filled from the server only (`clashes.js:97`
  `area.value=p&&typeof p==='object'?p.text:reg.project`).
- **Minimal fix.** Before `paint`, collect `{path, region, value, open}` of every `.cl-own textarea` whose value differs from what it was
  filled with, and put them back after the redraw (keep the `<details>` open state the same way).
- **Risk.** Low.
- **Roadmap.** Not covered (UX-23 is about offline drafts, not this screen).

### Q-09 Lessons: keeping one lesson wipes the edits typed in the others; edits also vanish 30 seconds after focus leaves the list

- **What the user experiences.** On Board, Lessons, they reword two offered lessons and press Keep on the first. The list is rebuilt and
  the second lesson's rewording is gone. The same happens if they click outside the list to read something and the 30-second refresh runs.
- **Evidence.** `static/js/lessons.js:52` (Keep) `await lessonsRefresh(true)`; `lessons.js:90` the only guard is
  `if(!force&&list.contains(document.activeElement))return;   // a lesson being edited stays as it is`; `lessons.js:96`
  `list.replaceChildren(...got.lessons.map(o=>lessonsRow(o,...)))`; timer `lessons.js:108` `setInterval(()=>lessonsRefresh(),30000)`.
  Drop has no confirm and no undo: `lessons.js:53` `lessonsButton('Drop','danger-ghost',async()=>{await api('board_lesson_decline',{id:o.id});notice('Dropped. Fixes like it stay dropped.')...`.
- **Minimal fix.** Reuse the pattern `routines.js:260` already has ("a routine being edited keeps its form"): keep rows whose name, text
  or target differ from the server's by id across a redraw. Ask before Drop, or offer Undo in the toast.
- **Risk.** Low.
- **Roadmap.** Not covered.

### Q-10 Deleting a project asks the user to type a random id that is shown inside a native prompt

- **What the user experiences.** After the confirm, a browser prompt says "Type the project id to confirm deletion:" followed by the id.
  Text in a native prompt cannot be selected or copied in most browsers, so the user retypes the id by hand or cancels, finds it in the
  page header and starts again. The other delete path (Settings, Data) asks for the project's *name* instead.
- **Evidence.** `static/js/actions.js:30-33` `confirm(...)`, then `prompt(\`Type the project id to confirm deletion:\n${id}\`)`,
  `if(typed.trim()!==id)throw Error('The typed id did not match; nothing was deleted.')`. Compare `static/js/data-rules.js:206-208`
  `prompt(\`Type the project's name to delete it:\n${p.name}\`)` which accepts the name or the id.
- **Minimal fix.** One in-portal dialog for both paths: the project's name, what goes with it (revision count, memories), a box "Type the
  project's name", and a red "Delete project" button enabled only on a match.
- **Risk.** Low.
- **Roadmap.** Not covered.

### Q-11 Errors are shown as raw exception text; there is no "you are offline" state

- **What the user experiences.** When the network drops, a red toast shows the browser's own wording ("Failed to fetch", "NetworkError when
  attempting to fetch resource.", "Load failed") and it never goes away by itself. A bug in the page shows text such as "Cannot read
  properties of null". Nothing says the hub is unreachable or offers Retry.
- **Evidence.** `static/js/base.js:100` `function run(fn){return async e=>{...try{await fn(e)}catch(err){notice(err.message,true)}}}` and
  `base.js:69` (`fetch` is not wrapped, so its `TypeError` reaches `run`); error toasts are never timed out (`base.js:64`
  `if(!error)scheduleToast(t)`). Only one panel words it itself: `static/js/status.js:32` `!navigator.onLine?'Browser is offline.':...`.
  The Work Log tools show `alert(e.message)` (`board.js:2099` and 13 more).
- **Minimal fix.** In `api`, catch the `fetch` rejection and throw `Error("Can't reach the hub. Check your connection and try again.")`
  (keep `AbortError` as is); in `run`, show a `TypeError`/`ReferenceError` as "Something went wrong in this page. Reload and try again."
  with the raw text in the toast's `title`. Add an `offline`/`online` listener that shows one banner and pauses the timers.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Words and messages" ("Every error should tell the user what failed, what was preserved, who can fix
  it"). No ticket for the shared `run`/`api` wording or an offline banner in the portal (UX-OFFLINE is the desktop shell).

### Q-12 The browser tab's title never changes

- **What the user experiences.** Every tab, bookmark and history entry of the hub is called the hub's name ("AI Hub"). With a project in
  one tab and the Board in another they cannot tell the tabs apart, and browser history is a list of identical titles.
- **Evidence.** The only write in the portal is `static/js/hub-identity.js:75` `document.title=s.name;`. `view()` (`static/js/views.js:24-45`)
  sets the page heading from `HEAD` but not the title; `openProject` does not either. (The separate pages do set one, for example
  `static/alerts.js:220`.)
- **Minimal fix.** In `routeWrite` (it already runs after every move) set `document.title = [project name or view title, tab, hub
  name].filter(Boolean).join(' · ')`.
- **Risk.** Low.
- **Roadmap.** Not covered.

### Q-13 An open task, a filter, a search and "Show archived" are not in the address, so a reload or a shared link loses them

- **What the user experiences.** A task pop-up on the Board cannot be linked to or reloaded (the address stays `#board`). The Memories
  filter and scope, the Skills filter, tag and sort, the Projects search text and the archived toggle all reset on reload.
- **Evidence.** `static/js/route.js:10-30` writes only the view, the project id, its tab and revision, and the tabs of four views;
  `route.js:59-79` reads the same. `boardOpen(id)` (`static/js/board.js:453`) writes nothing. `let showArchived=false`
  (`static/js/projects.js:91`) and `skillTag=''` (`static/js/skills.js:5`) are plain variables; the skill sort is a bare `<select>`
  (`skills.js:65-67`).
- **Minimal fix.** Add `#board/task/<id>` (write in `boardOpen`, clear on close, open in `routeGo`); add an optional `?q=` part to
  `#memories`, `#skills` and `#projects`; keep `showArchived` and the skill sort in `localStorage` beside the other view choices.
- **Risk.** Medium for the task route (the pop-up has several ways to open and close), low for the rest.
- **Roadmap.** Covered (planned, not built): "Next steps > Home and navigation" ("Use stable IDs in deep links. Restore tab, filters,
  scroll and keyboard focus on return"); UI-02 item 4 ("full-width task route") and its regression gate ("a deep link"); UI-07 ("Restore
  the original query when returning from a result").

### Q-14 Role and access changes apply the moment a menu is changed, with no question and often no message

- **What the user experiences.** Picking another value in a person's Role menu changes their role on the hub at once; a slip of the mouse
  wheel over the menu is enough. On Connect devices, changing "Handoffs: ..." or "Agents: ..." or pressing "Limit to granted projects"
  redraws the list with no confirmation that anything was saved; Decline on a waiting deploy has no confirm and no message.
- **Evidence.** `static/js/people.js:69` `role.onchange=run(async()=>{await api('person_set',{id:u.id,role:role.value});notice(...)`;
  `people.js:146` (project member role), `static/js/groups.js:108` (group role). `static/js/connections.js:84`
  `restrict.onclick=run(async()=>{await api('device_restrict',...);await connections()})`; `connections.js:89` (`device_mode_set` on
  `onchange`); `connections.js:225` `no.onclick=run(async()=>{await api('deploy_reject',{id:d.id});await accessSettings()})`.
  By contrast making someone a co-owner does ask (`static/js/admins.js:143`).
- **Minimal fix.** For role menus: ask when the new role is higher or removes access ("Make Ana a maintainer of this project?"), and put
  the menu back on Cancel. For the silent ones: `notice('Saved: <what changed>.')` after the call, and `busyHandler` so the control is
  off while it runs.
- **Risk.** Low.
- **Roadmap.** Not covered.

### Q-15 Buttons that can be pressed twice while the request runs, or that say nothing when done

- **What the user experiences.** "Back up now" can be clicked twice and starts two database copies, with no "Backup started" message.
  Saving or adding a memory, adding a pasted skill, revoking a key and several others have no busy state.
- **Evidence.** `static/js/status.js:118` `now.onclick=run(async()=>{await api('backup_now');await statusPage()})` (no `busyHandler`, no
  `notice`). `static/js/memories.js:122` and `:127` (`run`, not `busyHandler`); `static/js/skills.js:186` (paste form);
  `static/js/connections.js:68` (Revoke), `:81` (Unbind), `:106` (Wake), `:157`, `:159`, `:166-167`; `static/alerts.js:130`, `:132`,
  `:177-180`, `:207`. Across `static/js` and the page scripts 208 handlers use plain `run(` and 322 use `busyHandler(`.
- **Minimal fix.** Change `run(` to `busyHandler(button,` at the listed write handlers and add a one-line `notice`. A lint-style test in
  `portal_tests` could fail on `onclick=run(async()=>{...await api('` without `withBusy`.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Transition rules" step 5 ("Disable duplicate submission"); UX-15 is about interrupted writes, not
  these buttons.

### Q-16 Times are formatted in a dozen different ways; many show no exact time on hover; none says the time zone

- **What the user experiences.** "5 min ago", "5 minutes ago", "5 min", "3 h ago", "170 h ago", "21/12/2026, 14:03:22", "Dec 21, 2:03 PM",
  "14:03" and "Mon 2 PM" all appear, depending on the screen. Hovering a relative time sometimes shows the exact time and often does
  not. No screen says which time zone the times are in, and there is no 12/24-hour choice (the browser's locale decides).
- **Evidence.** Four separate "ago" functions with different rules: `static/js/views.js:50-58` (absolute after 7 days, "just now" under
  60 s), `static/js/widgets.js:45-48` and `static/ui/core.js:111-117` ("N d ago" for ever; "just now" under 90 s in core),
  `static/js/setup-discovery.js:50-53` ("minutes ago", "hours ago"); plus `static/js/board.js:200-204` `boardAgo`, which has no day
  branch (`m<60?m+' min ago':Math.round(m/60)+' h ago'`, so a week is "168 h ago") and `static/js/board-views.js:22-26` `bvMins`.
  Only `timeEl` (`views.js:60-67`) sets `title=date(t)`; plain `ago(...)` text has no hover, for example `static/js/memories.js:59`,
  `:106`, `static/js/connections.js:76`, `static/clashes.js:63`, `:131`. About twenty files define their own "when" as
  `new Date(t*1000).toLocaleString()` with seconds (`usage-alerts.js:11`, `trackers.js:10`, `scim.js:13`, `restores.js:11`,
  `provenance.js:12`, `profiles.js:11`, `policy-code.js:13`, `plugins.js:18`, `opencode-config.js:13`, `meaning.js:9`,
  `marketplace.js:13`, `integrations.js:11`, `flight-recorder.js:11`, `detections.js:9`); others differ again (`deps.js:10`,
  `me.js:8`, `scratchpad.js:12`, `locks.js:11`, `alerts.js:14`, `groups.js:8` date only). A key's expiry is typed as "Expiry in UTC
  (YYYY-MM-DD)" (`connections.js:34`) while everything else is shown in local time.
- **Minimal fix.** One `when(t,{style})` in `views.js` that always returns a `<time>` with the exact local time and zone abbreviation in
  `title`; make the private helpers call it; delete `boardAgo`/`bvMins` in favour of it (add a days branch). Show the zone once per page
  footer ("Times are in Central Time").
- **Risk.** Low (text only; the layout tests that read times need updating).
- **Roadmap.** Covered in principle: UI-06 interaction details ("Show short relative times with exact, timezone-aware timestamps on
  demand"); "Next steps > Inclusive interaction > Localization" (dates). No ticket for unifying the helpers.

### Q-17 File and storage sizes use three unit systems, one of them mislabelled

- **What the user experiences.** The same number of bytes reads "1.5 MiB" on one screen, "1.6 MB" on another and "1.5 MB" on a third.
- **Evidence.** `static/js/helpers.js:3-9` `fmtBytes` (1024, "KiB/MiB"); `static/js/usage-cost.js:14` and `static/js/me-usage.js:10`
  (1000, "KB/MB"); `static/js/meaning.js:10` divides by 1048576 but prints "MB"; `static/js/setup-discovery.js:196` divides by
  1073741824 and prints "GB"; `static/js/restores.js:12` and `static/js/skills.js:6` are two more private formatters; the quota prompt
  asks for "MB" as `bytes/1e6` (`usage-cost.js:120`).
- **Minimal fix.** Use `fmtBytes` everywhere and pick one system (binary with "MiB", or decimal with "MB") for labels and inputs.
- **Risk.** Low.
- **Roadmap.** Not covered.

### Q-18 Wrong plurals: "1 memories", "1 skills", and about thirty "(s)" strings

- **What the user experiences.** A new hub with one memory shows the badge "1 memories"; one skill shows "1 skills"; search says
  "1 match(es)"; the Files tab says "1 file(s) in revision 3"; History says "1 revision(s) kept".
- **Evidence.** `static/js/memories.js:20` `memoryList.length+' memories'`; `static/js/skills.js:35` `skillList.length+' skills'`;
  `static/js/projects.js:175`; `static/js/detail.js:313`; `static/js/history.js:19`; `static/js/actions.js:70`, `:79`, `:82`;
  `static/js/status.js:94`, `:210`, `:216`, `:220`; `static/js/skills.js:172`, `:178`, `:182`; `static/js/connections.js:79`, `:144`;
  `static/js/board.js:1606`, `:1771`, `:1817`, `:1845`, `:1904`, `:1949`, `:1956`, `:2055`. Three different `plural` helpers exist
  (`static/js/widgets.js:49` private to that file, `static/ui/core.js:103`, `static/clashes.js:15`); the main scripts have none.
- **Minimal fix.** Move `plural(n,one,many)` into `helpers.js` and use it at the listed lines.
- **Risk.** Low.
- **Roadmap.** Covered in principle: "Next steps > Inclusive interaction > Localization" ("translatable whole messages with plural forms").

### Q-19 Long lists: Memories draws every card and has no sort; Projects has no filter by name; History stops at 200 with no way further

- **What the user experiences.** With a few hundred memories the page is one long wall of cards, newest and oldest mixed in the hub's
  order, redrawn in full on every keystroke of the filter. The Projects page has a hub-wide search but no "narrow this list" box and (in
  the Classic look) no sort. A project with more than 200 revisions says "showing the newest 200" and offers no "older" button.
- **Evidence.** `static/js/memories.js:17-24` (no sort, `list.append(...cards)` for all) and `:119` `oninput=()=>renderMemories(false)`;
  `static/js/projects.js:92-127` (cards for every project; the only controls are the archived chip); sort and pins exist only in the
  optional layer `static/ui/project-order.js:6`. `static/js/detail.js:57` `history_limit:200`; `static/js/history.js:19`
  `· showing the newest ${current.history.length}` with no control to load more. Skills does have sort and tags (`skills.js:33-34`);
  the audit trail has search, filters, paging and export (`static/js/audit.js:124-131`, `:179`).
- **Minimal fix.** Memories: a sort menu (Newest, Name, Not touched lately) and render the first 60 with "Show more" (the `fold` helper,
  `helpers.js:55`, already does this for rows). Projects: reuse the `/` box to narrow cards as you type before the hub-wide search runs.
  History: "Show older revisions" that asks `get_project` with a larger `history_limit`.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Operational targets" asks to *measure* 100 and 1,000 projects and to verify keyboard access "if
  lists are virtualized"; UI-03 plans a searchable project picker. Memories and History are not named.

### Q-20 Empty states say what is missing but offer no button; the Work Log tools just say "None."

- **What the user experiences.** "No memories match. Try a shorter word, another scope, or clear the filter." has no Clear button. "Your
  next session starts here. Create a project, connect a device..." has no Create button in the panel. Board columns show "—". Twenty Work
  Log lists say only "None." or "None yet." with no word on what would appear there.
- **Evidence.** `static/js/base.js:25-31` `emptyState(ill,title,text,compact)` has no action argument, so none of its uses (24 lines call it) has one:
  for example `static/js/memories.js:24`, `static/js/skills.js:39`, `static/js/projects.js:124-125`, `static/js/connections.js:112`,
  `:163`. `static/js/board.js:337` `'Nothing waiting.'`/`'—'`; `board.js:1932`, `:1967`, `:2002`, `:2022`, `:2063`, `:2077`, `:2079`,
  `:2112`, `:2113`, `:2135`, `:2136`, `:2159`, `:2160`, `:2173`, `:2208`, `:2212`, `:2233` (`'None.'`/`'None yet.'`).
- **Minimal fix.** Add an optional fifth argument `{label, run}` to `emptyState` and pass "Clear filter", "New project", "Add a
  computer", "Add a memory". Replace the bare "None." with one sentence per list.
- **Risk.** Low.
- **Roadmap.** Partly: UI-07 (the message and action table; "No results after filtering ... Clear filters"). Built for Simpler Home in
  1.196.0; the shared helper and the other views are not done.

### Q-21 Things people need to copy have no Copy button

- **What the user experiences.** The project id, the address an app must be given to connect, the setup commands and the handoff pickup
  command must be selected by hand. The pickup command appears only in a toast that disappears after 5 seconds.
- **Evidence.** `index.html:35` `<code id="project-id"></code>`; `index.html:57` `<p><code id="connector-url"></code></p>` filled at
  `static/js/connections.js:146`; `index.html:54-57` `<pre>python aihub.py setup</pre>` and the "Commands after setup" block;
  `static/js/handoffs.js:114` `notice(sent.warning||'Handoff sent. On the receiving computer run: python modelswitch.py pickup')`.
  Copy buttons do exist for 13 other things (`navigator.clipboard` in `files.js:155-156`, `share-links.js:26`, `peer-hubs.js:60`, ...).
- **Minimal fix.** A `copyable(node)` helper that puts a small "Copy" button after a `<code>`/`<pre>` and says "Copied"; apply to the four
  places; keep the pickup command on the Handoff pane under the Send button, not only in the toast.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Installation" ("Keep paths copyable"), "Words and messages" ("Keep diagnostic IDs copyable").

### Q-22 Success messages share one slot and vanish after 5.2 seconds however long they are

- **What the user experiences.** A 30-word message such as "Environment saved. Board tasks not started yet get it, and so do tasks you
  restart; tasks running now show Restart on the board." is on screen for 5.2 seconds; the next message replaces it; there is nowhere to
  read it again.
- **Evidence.** `static/js/base.js:33` `const TOAST_MS=5200;`; `base.js:45-46` one slot for non-error toasts
  (`box.querySelector('.toast:not(.error):not(.leaving)')`), reused at `:47-50`. Long messages: `static/js/detail.js:202`, `:249`,
  `static/js/connections.js:26`.
- **Minimal fix.** Scale the time with length (for example 4 s + 60 ms per character, capped at 15 s) and keep the last 20 notices in a
  small "Recent messages" list opened from the toast corner.
- **Risk.** Low.
- **Roadmap.** Not covered (UI-06 Notifications row is about duplicate and disappearing *error* toasts).

### Q-23 "Look" sits beside personal Theme and Colours but changes the look for everyone, at once, and reloads the page

- **What the user experiences.** In Settings, Appearance, an owner tries the "Look · Animated" button as they would Theme. One click
  switches the whole hub for every person and reloads the page, dropping anything typed. There is no question first.
- **Evidence.** `static/js/look.js:22-23` `btn.setAttribute('aria-label','Portal look: ... Activate to switch it for everyone who uses
  this hub; the page reloads.');btn.onclick=run(async()=>{...await api('portal_look_set',{look:...});location.reload()...})`. The button
  is grouped with the personal ones in `static/app.js:133` (`['theme-toggle','palette-toggle','look-toggle','motion-toggle']`).
  The Animated look is also where Jump to (Ctrl+K), project sort and pins live (`look.js:16`), so choosing Classic removes them for all.
- **Minimal fix.** Either make the look a per-person choice kept like the theme (`aihub-look`, synced), with the hub setting as the
  default; or keep it hub-wide but move it to Settings, General under "For everyone" with a confirm that names the reload.
- **Risk.** Medium for per-person (the server decides which bundle to serve), low for move-and-confirm.
- **Roadmap.** Not covered.

### Q-24 Several view choices stay in one browser although similar ones follow the account

- **What the user experiences.** Theme, colours, the Settings tab and the file view follow them to another device; the navigation layout
  they customised, Simpler Home, the Board's Board/List choice and card detail, pinned project tools and "Skip for now" on the welcome
  card do not. Nothing on those controls says so (only the navigation dialog does).
- **Evidence.** Synced set: `static/js/prefs-sync.js:13-15`. Not in it: `aihub.navigation.v1` (`static/js/views.js:110`),
  `aihub.home.layout` (`static/js/home-calm.js:12`), `aihub.board.view` (`static/js/board-views.js:15`), `aihub.board.density`
  (`static/js/board.js:95`), `aihub.project.pins` (`static/js/project-tools.js:10`), `aihub.example.skip`
  (`static/js/start-example.js:11`). Full table in section 3.
- **Minimal fix.** Add `aihub.navigation.v1`, `aihub.home.layout` and `aihub.example.skip` to `SYNCED` (they are not device-shaped).
  Leave Board view, density and pins per device, as UX-PERSONAL intends, and say "On this device" beside them.
- **Risk.** Low (the server stores opaque strings; check its size limit for the navigation JSON).
- **Roadmap.** Partly: UX-16 ("Explain whether a choice lasts for this visit, this browser or the account"); UX-PERSONAL wants density
  per device. Syncing the three named keys is not planned.

### Q-25 Keyboard: no list of shortcuts, Jump to exists only in the Animated look, no Ctrl+Enter to send

- **What the user experiences.** The only hints are a `/` badge in three search boxes and "Ctrl K" on the Jump to button. There is no `?`
  sheet. On a hub set to Classic there is no Jump to at all. In every multi-line form (new item, checkpoint, memory, quick task) the
  keyboard cannot send without tabbing to the button. Jump to cannot go to Home or start a new task.
- **Evidence.** Shortcuts in code: `/` (`static/js/projects.js:196-203`), Ctrl/Cmd+K (`static/ui/command-palette.js:193-200`, loaded only
  by `static/js/look.js:16` when the look is animated), Ctrl/Cmd+S in the file editor (`static/js/file-editor.js:177`), Alt+arrows on
  pinned cards (`static/ui/project-order.js:49`). A search for "Enter" with `ctrlKey`/`metaKey` finds no submit handler. The palette's
  list `VIEWS` has no Home (`command-palette.js:8`) and its actions have "New project" but no "New task" (`command-palette.js:25`).
- **Minimal fix.** A `?` handler (outside inputs) opening one dialog that lists the shortcuts; a shared `keydown` on `textarea` inside a
  `form` that submits on Ctrl/Cmd+Enter; load `command-palette.js` in both looks; add Home and New task to it.
- **Risk.** Low.
- **Roadmap.** Partly: UI-03 ("Use Jump as a keyboard-accessible command palette"), "Inclusive interaction > Keyboard" ("a discoverable
  command search"). The help sheet and Ctrl+Enter are not covered.

### Q-26 The same thing has different names in different places

- **What the user experiences.** The sidebar says "Board", the page heading and Jump to say "Agent board"; the sidebar says "Status", the
  heading "Hub status". Removing something is "Remove" (35 buttons), "Delete", "Drop", "Forget", "Take off", "Clear it" or "Withdraw";
  re-reading is "Refresh", "Look now", "Look again", "Check now" or "Check again"; closing is "Close", "Done" or "Cancel"; saving is
  "Save", "Save settings", "Apply" or "Keep".
- **Evidence.** `index.html:10` `<span>Board</span>` vs `static/js/views.js:7` `board:['','Agent board','']` and
  `static/ui/command-palette.js:8`; `index.html:13` `Status` vs `views.js:10` `'Hub status'`. Labels: `static/js/views.js:155`
  `button('Apply','primary sm')`; `static/app.js:99` `el('button','Done','primary')`; `static/js/board.js:106` `'Look now'`;
  `static/js/widgets.js:727` `'Clear it'`; `static/clashes.js:156` Drop; `static/js/deploy-targets.js:66` Forget;
  `static/js/deps.js:116` "Take ... off the list". A tally of button labels in the scripts: Save 36, Remove 35, Cancel 22, Close 14.
- **Minimal fix.** Pick one word per act and write it down in `docs/` (Delete = gone for good; Remove = taken off a list, the thing
  stays; Revoke = keys; Refresh = read again). Rename the two headings to match the sidebar.
- **Risk.** Low (tests that find buttons by label need the new words).
- **Roadmap.** Partly: "Next steps > Words and messages" (eight terms), validation order ("Keep labels and navigation consistent across
  the portal, desktop and documentation").

### Q-27 Product words a newcomer will not know, with no glossary and no hover help

- **What the user experiences.** Checkpoint, revision, handoff, home computer, receiver, leader, fallback, sub agents, item (versus
  task), scratchpad, intent, lock, lease, clash, removal guard, guardrails, enrolled / bound / fingerprint, Agent Kit, prune, hub-wide,
  break-glass, provenance, start page / state page, hand-out. None is explained where it first appears. Section 5 lists where each is.
- **Evidence.** No glossary or help-tip code exists (a search for "glossary", "help-tip", "tooltip" finds only a comment in
  `static/js/locks.js:2`); 101 `.title=` hovers exist but they describe buttons, not terms. The portal links to no documentation except
  `client/SETUP.md` (`index.html:54`).
- **Minimal fix.** A small `term(word)` helper that wraps a word in `<abbr>` with a one-sentence definition from one table, used at the
  first mention on each page; a Glossary link in the Settings menu.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Words and messages" renames eight concepts (Controller, Receiver, Fallback, Handoff, Checkpoint,
  Dry run, Unknown cost, Stale) but plans no glossary or hover help.

### Q-28 Many independent refresh timers on one page

- **What the user experiences.** On Connect devices five lists redraw on their own clocks; on Home four. Rows can jump at slightly
  different moments, and each timer is its own request.
- **Evidence.** Connect devices: `static/js/agents-now.js:111` (20 s), `task-inbox.js:157` (20 s), `routines.js:273` (20 s),
  `prompt-handoffs.js:116` (20 s), `static/ui/computer-strip.js:222` (5 min). Home: `home.js:285` (15 s), `agents-now.js:111` (20 s),
  `approvals-widget.js:83` (30 s), `widgets.js:440` (15 s tick). Board: `board.js:1199` (20 s) and `:1201` (3 s). Full table in
  section 4. The loops do stop when the tab is hidden and do keep open rows and forms being edited (`routines.js:259-260`,
  `prompt-handoffs.js:108`, `offsite.js:245`), which is good.
- **Minimal fix.** One page-level ticker per view that calls the panels' refreshers together, with a single "Updated 14:03 · Refresh"
  line; back off after a failed read.
- **Risk.** Medium (ordering between panels).
- **Roadmap.** Covered in principle: "Next steps > Operational targets" ("cancel obsolete reads, coalesce duplicate refreshes and use
  bounded backoff ... Do not poll hidden panels without a reason").

### Q-29 Sidebar entries, project cards and task cards are buttons, so they cannot be opened in a new tab

- **What the user experiences.** Middle-click or Ctrl+click on Projects, on a project card or on a task does nothing special; "Open in new
  tab" is not in the right-click menu.
- **Evidence.** `index.html:7-14` the sidebar is `<button id="home-tab" class="nav" ...>`; `static/js/projects.js:103`
  `el('button',undefined,'card'...)`; `static/js/memories.js:36` and `static/js/skills.js:51` the same. The addresses already exist
  (`#project/<id>`, `#board`).
- **Minimal fix.** Render these as `<a href="#project/<id>">` (keep the click handler, let modified clicks through).
- **Risk.** Low to medium (CSS selectors on `button.card`, tests).
- **Roadmap.** Covered in principle: "Next steps > Inclusive interaction > Navigation" ("Use ordinary links for navigable
  destinations"); UI-02 item 3.

### Q-30 Changing view always jumps to the top; coming back does not restore the place

- **Evidence.** `static/js/views.js:39-40` `if(prev!==name){window.scrollTo(0,0);...`. No scroll position is stored anywhere (a search
  for `scrollY`/`scrollTop` finds only the editor, the live output and Simpler Home's "reading lower down" check).
- **Minimal fix.** Keep `scrollY` per view key in a `Map` on leave and restore it on return (not on a first visit).
- **Risk.** Low.
- **Roadmap.** Covered: UX-PROJECT acceptance ("Go back to the same project tab, filters and scroll position"), UI-01 success fixture.
  Built for project tools only (1.198.0).

### Q-31 Deletes that cannot be undone get one browser confirm, or none

- **What the user experiences.** A skill with all its versions, a memory, a routine and a widget each go on one OK. A lesson is dropped
  for good with no question (Q-09). Only a project asks twice. There is no Undo and no trash.
- **Evidence.** `static/js/skills.js:162` `confirm('Delete skill '+openSkill.name+' and all its versions? Agents on every site lose it.')`;
  `static/js/memories.js:124`; `static/js/memory-tidy.js:58`; `static/js/routines.js:250`; `static/js/widgets.js:653`;
  `static/js/lessons.js:53` (no confirm). The confirms do name what is affected, which is good.
- **Minimal fix.** Short term: the in-portal confirm of Q-05 with a red, named button. Better: delete after a 10-second "Deleted <name>.
  Undo" toast for memories, routines and widgets (send the delete when the toast times out).
- **Risk.** Low (confirm), medium (delayed delete: must also fire on page hide).
- **Roadmap.** Not covered.

### Q-32 The project heading always shows a red "Delete project" beside Archive

- **What the user experiences.** The most destructive action in the product sits in the top-right corner of every project page, and again
  in the project's Settings tab.
- **Evidence.** `index.html:35` `<button id="archive-project" ...>Archive</button><button id="delete-project" class="danger" ...>Delete
  project</button>` in `.project-actions`; the Settings copy clicks the same buttons (`static/js/settings-page.js:1049-1052`).
- **Minimal fix.** Keep both only in the Settings tab's "Archive or delete" panel (`index.html:51`, `#project-danger`).
- **Risk.** Low.
- **Roadmap.** Partly: "Major UI redesign > What to remove or combine first" ("Dense rows of per-project actions ... One primary action
  ... and More").

### Q-33 A project cannot be renamed and its description cannot be edited

- **What the user experiences.** A typo in a project's name is permanent; so is the description typed at creation.
- **Evidence.** `static/js/detail.js:292` only displays them (`$('project-name').textContent=current.name`). The portal calls no rename or
  update operation (the `project_*` operations it uses are archive, delete, export, limit, link, member, protect, restore, rule, state,
  template, environment, egress and secrets), and a search of `hubstore`, `hubweb`, `server.py` and `store.py` finds no statement that
  updates a project's name or description.
- **Minimal fix.** Needs a small hub operation (`project_update {name, description}`) and an "Edit" pencil beside the heading.
- **Risk.** Medium (server change; clients and Git links show the name).
- **Roadmap.** Not covered.

### Q-34 Uploading files replaces same-named files without saying so, always at the top folder; no drag and drop

- **Evidence.** `static/js/projects.js:89` builds `hashes[f.name]=h` (the bare file name, so the top folder) and saves at once with
  `summary:'Uploaded '+...`; there is no check against `current.manifest`. No `drop`/`dragover` handler exists in `static/`.
  (The Explorer view has its own send form, `static/js/file-explorer.js:188`.)
- **Minimal fix.** Before saving, list which names already exist ("Replaces README.md; adds notes.txt") in an in-portal confirm; accept a
  drop on the Files pane.
- **Risk.** Low.
- **Roadmap.** Partly: "Next steps > Project creation and import" item 5 (preview before importing files) is about import, not this
  upload.

### Q-35 Wording that fits the first owner more than a general user

- **Evidence.** `index.html:51` (Share links) "for someone with no access to this hub, like a recruiter"; `index.html:57` and
  `static/js/connections.js:163` name one app ("Claude Duet and other apps ...", "Add the address above in Claude Duet"); `index.html:50`
  the Agent box's example is `placeholder="codex"`; money is always US dollars (`static/js/usage-cost.js:12` `'$'+x.toLocaleString(...)`,
  `:101` "budget in dollars", `static/js/board.js:1560` "(USD)"); `static/js/key-hygiene.js:50` offers the keyword "anthropic" for
  allowed networks; the Docker profiles are a fixed list (`static/js/projects.js:3-6`).
- **Minimal fix.** "like a client or a reviewer"; "an app that connects with OAuth (for example Claude)"; placeholder "agent name";
  a currency setting or the neutral "units".
- **Risk.** Low.
- **Roadmap.** Partly: GENERALIZE (`docs/generalization-plan.md` section 5, "locale"), "Next steps > Providers and environments" ("Keep
  provider names and models data-driven so a clean installation has no personal defaults"). The copy itself is not listed.

### Q-36 Button order differs between in-page forms and pop-ups, and between pop-ups

- **Evidence.** Primary first: `static/js/offsite.js:77`, `:98`, `:219`, `restores.js:130`, `:157`, `updates.js:97`, `approvals.js:95`,
  `trackers.js:207`, `sso.js:59`, `integrations.js:101`, `routines.js:174`, `live-checks.js:112`, `connections.js:226`. Cancel first:
  `board.js:730`, `views.js:162`, `hub-identity.js:163`, `reauth.js:37`, `file-explorer.js:183`, `deploy-targets.js:86`, `index.html:67`.
- **Minimal fix.** One rule (for example: pop-ups end with the primary on the right; in-page forms start with it on the left) and one
  helper that builds the actions row.
- **Risk.** Low.
- **Roadmap.** Partly: UI-06 (Buttons row).

### Q-37 Smaller items

| # | What | Evidence | Fix | Risk | Roadmap |
|---|---|---|---|---|---|
| a | Colours has no "Back to default" (three separate choices to undo); the navigation dialog has presets but no reset | `static/app.js:75-101`; `static/js/views.js:138-166` | A "Use the defaults" button in each | Low | Partly: UX-PERSONAL ("Restore defaults in one action") |
| b | The skill sort and "Show archived" are forgotten on every visit | `static/js/skills.js:65-67`; `static/js/projects.js:91` | Keep both in `localStorage` | Low | Not covered |
| c | Uptime under a minute reads "0 min" | `static/js/helpers.js:11`, used at `static/js/status.js:89` | "under a minute" | Low | Not covered |
| d | The Alerts page formats times its own way | `static/alerts.js:14` | Share the helper of Q-16 | Low | See Q-16 |
| e | Offline desktop state is written to `localStorage` with no `try` | `static/js/board.js:2085` | Wrap like the others | Low | Partly: UX-16 |
| f | "Updated 14:03:22" on Home is a bare clock time with seconds | `static/js/home.js:265`, `static/js/home-calm.js:216`, `:221` | "Updated just now" via the shared helper | Low | See Q-16 |
| g | No character counter on boxes that have a limit (8,000, 12,000 and 4,000 characters) | `static/js/board.js:685`; `index.html:62` `maxlength="12000"`; `index.html:50` `maxlength="4000"` | Show "7,650 of 8,000" near the end | Low | Not covered |
| h | The memory pop-up cannot rename a memory or move it to another scope | `index.html:69`; `static/js/memories.js:122` sends only `body` | See feature idea 8 | Medium | Not covered |
| i | The standalone pages (Alerts, Clashes, Setup guide) open in the same tab and come back only with Back | `static/js/settings-page.js:460`, `:626`; `static/js/approvals.js:77`, `:249` | Add a "Back to the hub" link at their top (Clashes has one for a person's page only, `static/clashes.js:163`) | Low | Partly: UI-03 |

### Things that are already done well (so they are not reported as problems)

- The file editor asks before discarding, warns on page leave and saves with Ctrl+S (`static/js/file-editor.js:146`, `:177-181`, `:435`).
- Settings keeps unsaved edits across refreshes on three tabs and warns on leave (`static/js/settings-page.js:700-737`).
- Search boxes wait before asking the hub (300 ms `projects.js:190`, 350 ms `search-all.js:98`, 400 ms `board.js:697-704`).
- Repeated identical error toasts are merged (`static/js/base.js:43-50`).
- Polling stops in a hidden tab and several lists keep open rows and forms across a redraw (see Q-28).
- Escape clears a search first and focus returns to the opener (1.202.0, `static/js/access-keys.js`).
- The main portal re-signs in a separate window and keeps the page (`static/js/reauth.js:15`).

---

## 2. Native alert / confirm / prompt calls

213 calls in 67 files: 168 `confirm`, 24 `prompt`, 21 `alert`. Built with a pattern search over `static/**/*.js` and `*.html`
(`highlight.js` left out). The third column is the first argument as written in the code, cut at 150 characters; `¦` stands for `|`.

| Where | Kind | What it asks or says |
|---|---|---|
| `static/alerts.js:135` | confirm | 'Stop sending alerts to "'+t.name+'"?' |
| `static/clashes.js:149` | confirm | 'Land the result as a new revision? It is saved under the name of the agent that made the clash, and the project\'s deploy rules apply.' |
| `static/clashes.js:156` | confirm | 'Drop this clash? The incoming change is not saved, and the agent sees it was dropped.' |
| `static/js/actions.js:23` | confirm | `Archive "${current.name}"? It is hidden from the default list but everything is kept and it still syncs.` |
| `static/js/actions.js:30` | confirm | `Permanently delete "${current.name}" with its whole history? This cannot be undone.` |
| `static/js/actions.js:31` | prompt | `Type the project id to confirm deletion:\n${id}` |
| `static/js/actions.js:79` | confirm | `Prune ${prunePreview.revisions} old revision(s)? Pruned revisions keep only a one-line summary and can no longer be opened, compared or restored. ... |
| `static/js/admin-api.js:44` | confirm | `Revoke the admin API key ${k.label}? Scripts and scrapers using it are turned away at once; what they did stays in the audit trail.` |
| `static/js/admins.js:68` | confirm | 'Acknowledge the break-glass use? Do this after checking the audit trail. Then seal a new code (Settings, People, Break-glass).' |
| `static/js/admins.js:89` | confirm | e.message.replace(/ Send confirm true to go ahead\.?$/,'')+'. Go ahead?' |
| `static/js/admins.js:143` | confirm | `Make ${u.name} a co-owner? They can do almost everything you can here, including changing admins.` |
| `static/js/admins.js:164` | confirm | 'Acknowledge the break-glass use? Do this after checking the audit trail.' |
| `static/js/admins.js:171` | confirm | 'Seal a new code? The code sealed now stops working.' |
| `static/js/admins.js:178` | confirm | 'Void the break-glass code? Until you seal a new one there is no way in if every owner is locked out.' |
| `static/js/agent-keys.js:51` | confirm | `Revoke ${k.agent}'s key on ${g.label}? ${k.agent} is turned away there at once and stays blocked until you allow it again. The computer and its ot... |
| `static/js/allow-link.js:63` | confirm | v.for_everyone?`Allow removals in ${v.project_name} for everyone for ${span}?`:`Let ${v.asked_by} remove files and restore revisions in ${v.project... |
| `static/js/approvals.js:79` | confirm | `Drop it? The incoming change from ${item.asked_by} is not saved, and the agent sees it was dropped.` |
| `static/js/approvals.js:90` | confirm | ask |
| `static/js/board-views.js:155` | prompt | 'Task group name for '+plan.change.length+' task'+(plan.change.length===1?'':'s')+' (empty takes them out of their group):','' |
| `static/js/board-views.js:157` | confirm | ask(plan.change.length,group)+left |
| `static/js/board.js:263` | prompt | 'What did you look at?','' |
| `static/js/board.js:264` | prompt | 'What is missing?','' |
| `static/js/board.js:309` | confirm | 'Move it to review now? Its agent stops and hands back what it has done so far, and that is reviewed as it is (it may be unfinished).' |
| `static/js/board.js:539` | confirm | `Let board work in this project use ${names}? Claude Code gets them as allow rules in each task's folder; later items that need only these do not a... |
| `static/js/board.js:543` | confirm | `Decline ${names}? Its tasks go ahead without them, and the agent is told they were not approved. Cancel the item instead to stop the work.` |
| `static/js/board.js:547` | confirm | 'Put it on the board as one task, as you wrote it, without the leader breaking it down?' |
| `static/js/board.js:551` | confirm | "Stop the work out now and send it again? The next agent gets a fresh prompt with the project's settings as they are now (Docker environment, inter... |
| `static/js/board.js:561` | confirm | again===1?'Send its task in Needs you back for review?':`Send its ${again} tasks in Needs you back for review, together?` |
| `static/js/board.js:565` | confirm | 'Accept this task as it is?' |
| `static/js/board.js:566` | confirm | out?'Cancel it and withdraw the work out now?':item?'Cancel this item and its open tasks?':'Cancel this task?' |
| `static/js/board.js:569` | confirm | item?'Remove this item, its tasks and their history?':'Remove this task and its history?' |
| `static/js/board.js:593` | confirm | `Let this task ${x.access==='read'?'read':'read and change'} ${x.path}?`+(x.access==='write'?' It may also delete files there.':'') |
| `static/js/board.js:597` | confirm | `Take ${x.path} off? Work handed out from now on no longer gets it.` |
| `static/js/board.js:791` | confirm | 'Take this agent off the board? Work it holds now finishes.' |
| `static/js/board.js:933` | confirm | 'This sends one short question to the API with your key, which may cost a few tokens. Save first if you changed anything. Go ahead?' |
| `static/js/board.js:1330` | prompt | 'Evaluation set name (lower case letters, digits and dashes). A new version is saved with this task added.','' |
| `static/js/board.js:1581` | confirm | `Make ${plan.label} the first preferred route for ${role.selectedOptions[0].text}${scope.value?' in that project':' on the hub'}?`+(plan.not_adopte... |
| `static/js/board.js:1605` | confirm | 'Resume releases? Deploys that waited go now.' |
| `static/js/board.js:1606` | confirm | 'Send the waiting deploys to the homes without a stage?' |
| `static/js/board.js:1636` | confirm | 'Close this repair?' |
| `static/js/board.js:1655` | confirm | s.reason+'\n\nTurn it on again?' |
| `static/js/board.js:1656` | confirm | 'Turn this scheduled test off? Its results stay.' |
| `static/js/board.js:1680` | confirm | p.approves+'\n\nApprove this scheduled test?' |
| `static/js/board.js:1751` | confirm | 'Delete the demonstration\'s project, its key and its waiting change?' |
| `static/js/board.js:1780` | prompt | 'Why pause? (optional)' |
| `static/js/board.js:1823` | confirm | 'Save this policy?\n\n'+lines.join('\n') |
| `static/js/board.js:1826` | confirm | 'Not resumed: '+x.why.join(' ')+' Resume anyway past the window and spending checks?' |
| `static/js/board.js:1901` | alert | 'Pick a project first' |
| `static/js/board.js:1932` | confirm | e.message+'\n\nDelete it anyway?' |
| `static/js/board.js:1942` | alert | 'The rules are not JSON' |
| `static/js/board.js:1953` | alert | plan.blocked |
| `static/js/board.js:1954` | confirm | `Set these routing rules? ${plan.changed} hand-out(s) would have gone elsewhere; ${plan.cost}` |
| `static/js/board.js:2045` | confirm | 'Stop its agent now and take it over? The agent can no longer save.' |
| `static/js/board.js:2075` | confirm | 'This step cannot be rolled back. Rehearse it anyway?' |
| `static/js/board.js:2099` | alert | e.message |
| `static/js/board.js:2105` | prompt | 'Title',t.title |
| `static/js/board.js:2115` | alert | e.message |
| `static/js/board.js:2116` | confirm | 'Drafts that were not sent are lost. Forget anyway?' |
| `static/js/board.js:2123` | alert | 'That is not JSON: '+e.message |
| `static/js/board.js:2133` | alert | (r.ok?'Passed':'Failed')+': '+r.steps.map(s=>`${s.step} ${s.ok?'ok':'failed'} (${s.detail})`).join('; ') |
| `static/js/board.js:2133` | alert | e.message |
| `static/js/board.js:2134` | alert | e.message |
| `static/js/board.js:2147` | alert | e.message |
| `static/js/board.js:2152` | confirm | 'End this job now?' |
| `static/js/board.js:2152` | alert | r.explain |
| `static/js/board.js:2156` | alert | e.message |
| `static/js/board.js:2160` | alert | e.message |
| `static/js/board.js:2172` | alert | e.message |
| `static/js/board.js:2184` | alert | e.message |
| `static/js/board.js:2185` | confirm | 'Open a copy of the newest backup in an isolated folder and measure the recovery?' |
| `static/js/board.js:2185` | alert | r.ok?`Recovered: first verified task after ${r.first_task_seconds} s`:'The rehearsal failed: '+r.steps.filter(s=>!s.ok).map(s=>s.detail).join('; ') |
| `static/js/board.js:2185` | alert | e.message |
| `static/js/board.js:2194` | prompt | 'Why accept this for now?' |
| `static/js/board.js:2194` | prompt | 'For how many days (1 to 30)?','7' |
| `static/js/board.js:2195` | alert | e.message |
| `static/js/board.js:2201` | confirm | 'Carry out these steps now?' |
| `static/js/board.js:2202` | alert | r.steps.map(s=>`${s.name¦¦s.subject}: ${s.result}`).join('\n') |
| `static/js/board.js:2206` | alert | e.message |
| `static/js/board.js:2221` | alert | e.message |
| `static/js/board.js:2223` | confirm | 'Carry out this remediation now?' |
| `static/js/board.js:2375` | confirm | 'Send this goal to the board controller? Planning may use provider credits. No proposed steps will run.' |
| `static/js/board.js:2387` | confirm | 'Replace the goal you are editing with this recovery draft?' |
| `static/js/board.js:2480` | confirm | 'Replace the steps in this editor? Unsaved edits will be lost. The saved flow stays unchanged until you save.' |
| `static/js/board_live.js:16` | confirm | 'Take this task over? The agent stops now and its folder stays on that computer. The task moves to Needs you, and its note says how to carry on by ... |
| `static/js/connections.js:23` | confirm | 'Ask every enrolled computer to install the client this hub carries'+(kit?' and update the Agent Kit':'')+'?' |
| `static/js/connections.js:31` | prompt | 'Enter read-only, write, or publish (write, publish skills and change hub-wide memories)',t.read_only?'read-only':t.can_publish?'publish':'write' |
| `static/js/connections.js:34` | prompt | 'Expiry in UTC (YYYY-MM-DD), or blank for no expiry',t.expires?new Date(t.expires*1000).toISOString().slice(0,10):'' |
| `static/js/connections.js:68` | confirm | 'Revoke access for '+t.label+'?' |
| `static/js/connections.js:81` | confirm | 'Unbind '+t.label+'? The next computer to use its key becomes its device.' |
| `static/js/connections.js:131` | confirm | `Start fresh on ${name}? The next ${r.agent} session there on ${r.project_name¦¦r.project} starts a new conversation. The old one stays in ${r.agen... |
| `static/js/connections.js:157` | confirm | 'Disconnect '+a.name+'? It must be approved again to reconnect.' |
| `static/js/connections.js:224` | confirm | `Let ${d.target_label} ${d.kind==='run'?'run '+d.name+' on':'pull'} revision ${d.revision} of ${d.project_name}? Its own after-pull steps run there.` |
| `static/js/data-rules.js:59` | confirm | `Keep ${shorter.map(k=>k.label.toLowerCase()+' for '+dataRulesDays(changed[k.kind]¦¦k.builtin)).join('; ')}? Older records go within the hour, exce... |
| `static/js/data-rules.js:150` | confirm | `Delete the ${c.clearable.toLocaleString()} ${c.clearable===1?'copy':'copies'} kept for legal holds that have ended? Copies an open hold covers sta... |
| `static/js/data-rules.js:192` | prompt | `End the legal hold on ${h.name}? What it covered follows the retention times again, so older records may go within the hour.\n\nWhy is it ending (... |
| `static/js/data-rules.js:205` | confirm | `Permanently delete "${p.name}" and everything the hub keeps about it: ${dataRulesCounts(p.counts)}? Its ${p.audit_kept.toLocaleString()} audit tra... |
| `static/js/data-rules.js:206` | prompt | `Type the project's name to delete it:\n${p.name}` |
| `static/js/data-rules.js:218` | confirm | `Permanently delete ${p.name} and their personal records: ${dataRulesCounts(p.counts)}? What they made in projects stays, and their ${p.audit_kept.... |
| `static/js/data-rules.js:219` | prompt | `Type their name to delete them:\n${p.name}` |
| `static/js/deploy-targets.js:40` | confirm | `Deploy the latest revision of ${t.project_name} into the stack ${t.stack} on ${t.name¦¦t.computer}? It runs there at its next check-in.` |
| `static/js/deploy-targets.js:44` | confirm | `Stop deploying ${t.project_name} to ${t.name¦¦t.computer}? What already runs there keeps running; nothing more is sent.` |
| `static/js/deploy-targets.js:66` | confirm | `Forget what ${c.name} reported? It reports again at a later check-in.` |
| `static/js/deps.js:116` | confirm | `Take ${e.name} off the list?`+(e.source==='file'?' It comes back at the next check while its file still lists it.':'') |
| `static/js/detections.js:54` | prompt | 'Why is the hold placed? (a matter, request or ticket)',`Detection case ${c.id}` |
| `static/js/encryption.js:71` | confirm | 'Turn encryption off? Every stored secret is written back as plain text, and new backups are plain.' |
| `static/js/file-editor.js:130` | confirm | `This shows revision ${file.revision}, and ${file.path} has changed since. Edit the latest version (revision ${latest}) instead?` |
| `static/js/file-editor.js:146` | confirm | `Discard your changes to ${ed.file.path}?` |
| `static/js/file-editor.js:404` | prompt | `New file in ${g.name}${g.dir?' / '+g.dir:''}: its name (folders with /)`,g.dir¦¦'' |
| `static/js/git-link.js:80` | confirm | 'Unlink this project from Git? Nothing changes in Git or in the hub\'s files; open pull requests stay open there, and deploys that waited only for ... |
| `static/js/git-link.js:90` | confirm | 'Send the hub\'s version of these files to Git, replacing what Git has?' |
| `static/js/git-link.js:91` | confirm | 'Bring Git\'s version of these files into the hub as a new revision? The hub\'s version stays in its history.' |
| `static/js/git-link.js:279` | confirm | 'Delete the signing key saved on the hub? Signing stops until you add one again.' |
| `static/js/groups.js:38` | confirm | `Take ${m.name} out of ${g.name}? They lose what the group gave them in its projects; their own memberships stay.` |
| `static/js/groups.js:53` | confirm | `Take ${g.name} off ${p.name}? Its members lose what the group gave them there.` |
| `static/js/groups.js:59` | prompt | 'New name for '+g.name,g.name |
| `static/js/groups.js:61` | confirm | `Remove the group ${g.name}? Its members lose what it gave them (their own memberships stay). A sign-in rule naming it stops adding people.` |
| `static/js/groups.js:110` | confirm | `Take ${g.name} off this project? Its members lose what the group gave them here.` |
| `static/js/groups.js:142` | confirm | groupsPlanText(u.name,pv) |
| `static/js/guardrails.js:52` | confirm | pause?`Pause all ${s.keys.length} key${s.keys.length===1?'':'s'}? Every agent and computer is turned away until you let them run again here.`:'Make... |
| `static/js/guardrails.js:130` | confirm | 'Pause '+k.label+'? It is turned away until you let it work again.' |
| `static/js/handoffs.js:30` | confirm | 'Cancel this pending handoff?' |
| `static/js/history.js:114` | confirm | `Remove ${path}? Revision ${from} did not have it. It stays in the history, so it can be brought back.` |
| `static/js/integrations.js:77` | confirm | `Make a new signing secret for ${h.name}? Put the new one in the receiver; the old one ${keep.value==='0'?'stops signing at once':'keeps signing to... |
| `static/js/integrations.js:83` | confirm | `Remove the webhook ${h.name}? Nothing more is sent to it.` |
| `static/js/integrations.js:147` | confirm | `Remove the ${label} secret? ${label} is turned off and its requests are turned away.` |
| `static/js/integrations.js:215` | confirm | `Unlink ${l.chat_name¦¦'this chat account'}? It can do nothing more until linked again.` |
| `static/js/key-hygiene.js:28` | confirm | `Let ${k.label} replace its own key at its next check-in (within about ten minutes)? Nobody sees the new key.\n\nCancel to make the new key here in... |
| `static/js/key-hygiene.js:31` | confirm | `Make a new key for ${k.label} now? It keeps the same name, permissions, projects and settings. Put it on that computer (aihub.py setup --paste); t... |
| `static/js/key-hygiene.js:50` | prompt | `Where may ${name} be used from? Addresses or ranges (203.0.113.0/24), "local" for your own network, "anthropic" for Claude's connectors. Separate ... |
| `static/js/key-hygiene.js:54` | confirm | r.warning |
| `static/js/key-hygiene.js:62` | confirm | `Revoke every key and app of ${user?name:'the hub account'}? ${p.count} in all:\n${list}${p.warnings.length?'\n\n'+p.warnings.join('\n'):''}\n\nThe... |
| `static/js/lessons.js:68` | confirm | 'Lessons will become memories'+(auto.value==='memories_and_skills'?' and skill changes':'')+' with no one checking them first. Turn that on?' |
| `static/js/locks.js:42` | prompt | `Break the lock on ${l.path} (${locksWhere(l)}) held by ${locksWho(l)}? Its holder is told on their next call.\n\nReason (optional):`,'' |
| `static/js/marketplace.js:65` | confirm | 'Let anyone who knows this hub\'s address read every listed skill and plugin, with no key? Only do this for things you mean to share publicly.' |
| `static/js/marketplace.js:127` | confirm | `Remove the feed key "${k.label}"? The hub holding it reads nothing more from here.` |
| `static/js/marketplace.js:185` | confirm | `Trust ${s.new_key} for ${s.name¦¦s.url}? Only say yes once its owner told you the key changed.` |
| `static/js/marketplace.js:186` | confirm | `Remove ${s.name¦¦s.url}? What you installed from it stays, but gets no more updates from it.` |
| `static/js/me-alerts.js:89` | confirm | 'Stop sending your alerts to "'+t.name+'"?' |
| `static/js/me-allow.js:40` | confirm | v.for_everyone?`Allow removals in ${v.project_name} for everyone for ${span(m)}?`:`Let ${v.asked_by} remove files and restore revisions in ${v.proj... |
| `static/js/me-chat.js:21` | confirm | 'Unlink this '+(APPS[l.app]¦¦l.app)+' account? It can do nothing more as you until linked again.' |
| `static/js/me-conversations.js:20` | confirm | `Start fresh on ${where}? The next ${r.agent} session there on ${name} starts a new conversation. The old one stays in ${r.agent}; it just isn't pi... |
| `static/js/me-usage.js:79` | confirm | `Remove your usage alert "${x.name}"?` |
| `static/js/me.js:78` | confirm | `Make a new key for ${k.label}? It keeps the same name and settings. Put it on that computer (aihub.py setup --paste); the old key stops ten minute... |
| `static/js/me.js:80` | confirm | `Revoke ${k.label}? It stops working at once.` |
| `static/js/me.js:85` | confirm | `Revoke all ${p.count} of your keys and apps at once (a lost laptop, a leaked key)?${p.warnings.length?'\n\n'+p.warnings.join('\n'):''}\n\nThey sto... |
| `static/js/me.js:120` | confirm | `Approve ${c.name¦¦'this computer'} as yours?` |
| `static/js/meaning.js:75` | confirm | `Download ${s.default_model} (about 30 MB) from huggingface.co into ${s.folder}? Only its three files are fetched, and their SHA-256 is kept and ch... |
| `static/js/meaning.js:93` | confirm | 'Drop every vector? They are worked out again in the background while search by meaning is on.' |
| `static/js/memories.js:124` | confirm | `Delete memory "${openMemory.name}"${openMemory.hub_wide?'? Agents on every project lose it.':'?'}` |
| `static/js/memories.js:129` | confirm | `A memory named "${name}" already exists there. Replace its text?` |
| `static/js/memory-tidy.js:58` | confirm | `Delete memory "${i.name}"${i.hub_wide?'? Agents on every project lose it.':'?'}` |
| `static/js/offsite.js:147` | confirm | `Stop copying to ${t.label}? Copies already there stay there.` |
| `static/js/offsite.js:168` | confirm | 'Turn off-disk copies off? Copies already made stay where they are.' |
| `static/js/opencode-config.js:73` | confirm | v?`Remove version ${v} of ${k.name}? Workers then get the newest version left.`:`Remove ${k.name} and every version of it? Configs that read it get... |
| `static/js/opencode-config.js:154` | confirm | OPENCODE_STATE.project?'Stop using a config of this project\'s own? Its tasks then use the hub\'s config.':'Stop using a config? Workers then run O... |
| `static/js/peer-hubs.js:42` | confirm | `Stop sharing with ${s.name}? Its key is revoked, so nothing crosses any more. The copy on that hub stays there.` |
| `static/js/peer-hubs.js:103` | confirm | `Send this hub's version of these files to ${g.name}, replacing what it has? Its version stays in its history.` |
| `static/js/peer-hubs.js:104` | confirm | `Bring ${g.name}'s version of these files in as a new revision? This hub's version stays in its history.` |
| `static/js/peer-hubs.js:116` | confirm | `Unlink this project from ${g.name}? Both hubs keep their copy as it is, and nothing crosses any more.` |
| `static/js/people.js:72` | confirm | `Disable ${u.name}? Their ${u.keys.length} key${u.keys.length===1?'':'s'} stop working at once, and their locks and intents end. Their projects and... |
| `static/js/people.js:85` | confirm | `Revoke ${u.name}'s key ${k.label}? It stops working at once, its locks and intents end, and it cannot be turned back on.` |
| `static/js/people.js:148` | confirm | `Remove ${m.name} from this project? Their keys stop reaching it at once, and their locks and intents here end.` |
| `static/js/plugins.js:59` | confirm | 'Turn every plugin off? Their widgets leave the pages and their agents and jobs stop until plugins are on again.' |
| `static/js/plugins.js:143` | confirm | `Turn ${p.name} off? Its widgets leave the pages and its agents and jobs stop. Its settings are kept.` |
| `static/js/plugins.js:148` | confirm | `Remove ${p.name}'s read key? Whatever collects with it stops reading at once.` |
| `static/js/plugins.js:151` | confirm | `Remove ${p.name}? Its widgets leave every page. Board tasks it added stay.` |
| `static/js/plugins.js:249` | confirm | `Make a new read key for ${p.name}? The key it has now stops working.` |
| `static/js/policy-code.js:70` | confirm | `Load this policy file? ${k.changes.length} ${k.changes.length===1?'setting changes':'settings change'} at once; if one fails, every rule is put ba... |
| `static/js/profiles.js:63` | confirm | `Load this profile? ${k.changes.length} ${k.changes.length===1?'setting changes':'settings change'} at once; if one fails, nothing changes. You can... |
| `static/js/profiles.js:83` | confirm | `Put the board, routing and local AI settings back as they were just before ${x.kind==='rollback'?'rollback':'version'} ${x.version}? Needs a recen... |
| `static/js/prompt-handoffs.js:95` | confirm | 'Withdraw this task?' |
| `static/js/provenance.js:120` | confirm | 'Make a new hub signing key? Records signed by the old key still check; new records use the new key.' |
| `static/js/provenance.js:133` | confirm | `Retire this signing key of ${x.computer}${x.agent?' ('+x.agent+')':''}? Its saves then show an unknown key until that computer registers a new one... |
| `static/js/readme-refresh.js:54` | confirm | 'Let the push to Git go without waiting for the README? The board task goes on; what it saves goes to Git with the next push.' |
| `static/js/removal-guard-bulk.js:105` | confirm | `Stop asking before removals in ${ids.length===1?'this project':'these '+ids.length+' projects'}? Agents and computers can then delete files and re... |
| `static/js/restores.js:168` | confirm | ask |
| `static/js/routines.js:86` | confirm | detail+'\n\nRequest a plan from the board controller? This may use provider credits. No proposed steps will run.' |
| `static/js/routines.js:250` | confirm | `Delete the routine "${r.name}"? Tasks it already sent stay in the quick tasks list.` |
| `static/js/scim.js:44` | confirm | `Revoke the provisioning token ${t.label}? The provider using it is turned away at once; the people and groups it made stay.` |
| `static/js/scratchpad.js:42` | prompt | `Close this ${kind.toLowerCase()} by ${scratchWho(e)}? Its author is told on their next call.\n\nReason (optional):`,'' |
| `static/js/settings-page.js:550` | confirm | `Make this a one-person hub? These keys of other people stop working until you switch back:\n\n${keys}\n\nTheir locks and open intents end. People,... |
| `static/js/setup-discovery.js:133` | confirm | 'Stop computers looking for AI on themselves? What they found is forgotten.' |
| `static/js/setup-discovery.js:225` | confirm | text |
| `static/js/setup-discovery.js:240` | confirm | `Remove ${x.model} from Ollama on ${m.label}? Anything set up to use it there stops working until it is downloaded again.` |
| `static/js/setup-discovery.js:390` | confirm | scope?"Remove this project's rules? The hub's rules still hold.":"Remove the hub's rules? Projects keep their own." |
| `static/js/share-links.js:52` | confirm | `Remove the link${l.label?' for '+l.label:''}? It stops working for good, and its record of views goes too.` |
| `static/js/share-links.js:140` | confirm | 'Turn share links off? Every link stops at once. Each keeps its settings and works again when they are turned back on.' |
| `static/js/skills.js:162` | confirm | 'Delete skill '+openSkill.name+' and all its versions? Agents on every site lose it.' |
| `static/js/sso.js:94` | confirm | `Remove ${p.name}? People who signed in through it stay on the hub with their keys and projects, but cannot sign in through it, and their sessions ... |
| `static/js/sso.js:125` | confirm | `Unlink ${i.name} from ${byId[i.provider]¦¦i.provider}? Their next sign-in there is a new person (or refused), and their sessions from it end now. ... |
| `static/js/start-page.js:17` | confirm | 'The hub replaces what is between the two marker lines of the start page with its own part again. Go ahead?' |
| `static/js/status.js:216` | confirm | `Permanently delete ${gcPreview.orphans} unreferenced stored file(s) (${fmtBytes(gcPreview.bytes)})? No checkpoint uses them.` |
| `static/js/task-inbox.js:69` | confirm | 'Withdraw this task?' |
| `static/js/trackers.js:85` | confirm | `Remove the link ${l.name}? Its token and record of issues go; work already started goes on, and nothing more is posted to ${l.kind_name}.` |
| `static/js/updates.js:53` | confirm | `Install ${what} on this hub? The updater installs it at its next pass, keeps the changes made on the hub's computer and rolls back by itself if th... |
| `static/js/usage-alerts.js:47` | confirm | `Remove the usage alert "${r.name}"`+(r.owner?` (${r.owner.name}'s own)?`:'?') |
| `static/js/usage-cost.js:101` | prompt | `Monthly ${b.metric==='cost'?'budget in dollars':'budget in tokens'} for ${b.name}:`,String(b.amount) |
| `static/js/usage-cost.js:102` | prompt | 'Alert first at this share (1 to 99 %):',String(b.warn_at) |
| `static/js/usage-cost.js:105` | confirm | `Remove the budget for ${b.name}?` |
| `static/js/usage-cost.js:120` | prompt | `Storage quota for ${q.name} in MB:`,String(Math.round(q.bytes/1e6)) |
| `static/js/usage-cost.js:121` | prompt | 'warn (an alert and a warning on the save) or block (saves that add more past it are refused):',q.mode |
| `static/js/usage-cost.js:124` | confirm | `Remove the storage quota for ${q.name}?` |
| `static/js/usage-cost.js:213` | confirm | `Remove the price of ${p.model}? Its tokens then count as unpriced.` |
| `static/js/widgets.js:653` | confirm | 'Delete '+w.spec.title+'? It leaves every page it is on'+(w.shared?', including everyone\'s':'')+'.' |
| `static/login-setup.js:82` | confirm | removeText('the passkey "'+k.label+'"',lastWayAfter(k.id,false)) |
| `static/login-setup.js:149` | confirm | 'Connect a different authenticator app?\n\nPassword sign-in stops working until you confirm a code from the new app. Passkeys keep working.' |
| `static/login-setup.js:170` | confirm | removeText('the password and the authenticator app',lastWayAfter(null,true)) |
| `static/login-setup.js:182` | confirm | 'Stop asking for this sign-in to open the portal?\n\nEvery browser is signed out, and only your web server or proxy login protects the portal.' |
| `static/login-setup.js:211` | confirm | 'Link again? The account you sign in with at '+p.name+' replaces the one linked now.' |
| `static/login-setup.js:225` | confirm | 'Unlink your account at '+p.name+'? It stops signing you in. Your passkey or password keep working, and browsers already signed in stay signed in.' |
| `static/login-setup.js:229` | confirm | 'Remove '+p.name+'?'+(l?' Your account there is unlinked with it.':'') |
| `static/setup-guide.js:45` | confirm | r.confirm.replace(/: switch again with confirm=true$/,'.')+' Switch anyway?' |
| `static/setup-guide.js:53` | confirm | ch.confirm |

**Prompts that should become a form control first** (they ask for an exact word, a date or a number):
`js/connections.js:31` and `:34` (key permission word, expiry date in UTC), `js/usage-cost.js:101`, `:102`, `:120`, `:121` (budget, share,
quota in MB, the word warn or block), `js/board.js:2194` (reason, then days 1 to 30), `js/key-hygiene.js:50` (networks, with keywords),
`js/actions.js:31`, `js/data-rules.js:206`, `:219` (type-to-confirm deletes), `js/groups.js:59` (rename), `js/file-editor.js:404` (new
file name), `js/board.js:263`, `:264`, `:1330`, `:1780`, `:2105`, `js/board-views.js:155`, `js/detections.js:54`, `js/data-rules.js:192`,
`js/locks.js:42`, `js/scratchpad.js:42` (free text, some optional).

Whether the desktop app (`desktop/`, a Tauri shell) shows `prompt()` at all was not checked; a system webview may not.

---

## 3. Preferences: kept in this browser versus synced to the account

`static/js/prefs-sync.js:13-15` lists what is copied to the account (`account_prefs_set`), when syncing is on. Everything else stays in
the one browser. Widget layouts are different: they are saved on the hub (`static/js/widgets.js:22-23`, `widget_layout_set`).

| Key | What it holds | Read / written at | Synced? | Should it follow the person? | Reset to default? |
|---|---|---|---|---|---|
| `aihub-theme` | Auto, Dark or Light | `static/app.js:6`, `:16`, `:19`; `static/js/theme-boot.js:11` | Yes | - | Cycle back to Auto |
| `aihub-palette` | Colour theme | `static/app.js:42`, `:82` | Yes | - | No single reset (pick "Default") |
| `aihub-texture`, `aihub-texture-strength` | Page texture and its strength | `static/app.js:42`, `:94`, `:98` | Yes | - | No single reset (pick "None") |
| `aihub-glass`, `aihub-glass-blur` | See-through panels, blur | `static/app.js:42`, `:86`, `:87` | Yes | - | No single reset (pick "Off") |
| `aihub-motion` | Animations on or off | `static/ui/core.js:14`, `:18`, `:34` | Yes | - | Toggle |
| `aihub-strip-range` | Range of the computers strip | `static/ui/computer-strip.js:13`, `:188` | Yes | - | - |
| `aihub-pins`, `aihub-project-sort` | Pinned projects, project order (Animated look) | `static/ui/project-order.js:6`, `:8`, `:9` | Yes | - | - |
| `aihub-diff-side` | Side-by-side diff | `static/js/history.js:72`, `:195` | Yes | - | Toggle |
| `aihub.md.view` | Markdown shown rendered or as source | `static/js/markdown.js:260`, `:292`, `:294` | Yes | - | Toggle |
| `aihub.files.mode`, `aihub.projects.mode` | List or Explorer for files and for projects | `static/js/file-explorer.js:9-11` | Yes | - | Toggle |
| `hub.settings.tab` | Last Settings tab | `static/js/settings-page.js:438`, `:980` | Yes | - | - |
| `hub.settings.sub.<tab>` | Last part of each Settings tab | `static/js/settings-page.js:200`, `:214` | Yes (prefix) | - | - |
| `hub.settings.open.<id>` | Which Settings sections are open | `static/js/settings-page.js:1018-1024` | Yes (prefix) | - | - |
| `aihub.navigation.v1` | Sidebar preset and which links stay visible | `static/js/views.js:110`, `:112`, `:159` | **No** | **Yes**: a person who chose "Simple" expects it on their phone too | Presets only, no reset button |
| `aihub.home.layout` | Simpler Home or Classic Home | `static/js/home-calm.js:12`, `:14`, `:16` | **No** | **Yes** | Chip toggles back |
| `aihub.example.skip` | "Skip for now" on the welcome card | `static/js/start-example.js:11`, `:106`, `:123` | **No** | **Yes**: otherwise the card returns on each new device until there is real work | No way to bring the card back |
| `aihub.board.view` | Board or List | `static/js/board-views.js:15`, `:18`, `:112` | No | No (a phone starts on List on purpose) | Switch |
| `aihub.board.density` | Card detail: Standard, Compact, Detailed | `static/js/board.js:95`, `:101` | No | Arguable; UX-PERSONAL wants it per device | Menu |
| `aihub.project.pins` | Pinned project tools | `static/js/project-tools.js:10`, `:21`, `:22` | No | Arguable ("on this device" by design) | "Restore default" exists |
| `aihub_offline` | Offline desktop: device id, queue of drafts, cached pack | `static/js/board.js:2083-2085` | No | No (device data) | "Forget on this desktop" |
| `aihub-prefs-state` | Sync bookkeeping (account, sequence) | `static/js/prefs-sync.js:17`, `:25`, `:27` | n/a | n/a | n/a |
| `aihub.review.note.<key>` (sessionStorage) | Private note on a review page, this tab only | `static/js/review-surface.js:13-15` | No | No (UX-13 plans its scoping) | Cleared with the tab |

Not kept anywhere, so lost on reload: "Show archived" (`static/js/projects.js:91`), the skill sort and tag (`static/js/skills.js:5`,
`:65-67`), the Memories filter and scope, the Board's Completed query, which folds are open (`static/js/helpers.js:54`, "kept per list
while the page is open"), and "Include the Agent Kit" (`index.html:54`).

---

## 4. Refresh loops and their periods

| Where | Period | What it does | Runs only when |
|---|---|---|---|
| `static/js/board.js:1201` | 3 s | `board_stamp`; redraws the Board when the stamp changes | Board shows, tab visible |
| `static/js/board.js:1199` | 20 s | `boardRefresh` (`board_list` and more) | Board shows, tab visible |
| `static/js/board_live.js:53` | 2 s | Live output of one running task | Its panel is open |
| `static/js/home.js:285` | 15 s | `homeRefresh` (several reads) | Home shows, tab visible |
| `static/js/home.js:282` | 1 s | Repaints running timers (no request) | Home shows |
| `static/js/widgets.js:440` | 15 s tick | Refreshes data widgets by their own refresh time | Their page shows |
| `static/js/agents-now.js:111` | 20 s | `agent_status_list` | Home/Projects or Connect devices |
| `static/js/task-inbox.js:157` | 20 s | `task_inbox_list` | Connect devices, or Settings routing |
| `static/js/routines.js:273` | 20 s | `routines_list` | Connect devices |
| `static/js/prompt-handoffs.js:116` | 20 s | `prompt_handoffs_list` | Connect devices |
| `static/js/offsite.js:255` (and 3 s at `:251` while a copy runs) | 20 s | `offsite_get`, `backup_full_get` | Its Settings pane shows |
| `static/js/lessons.js:108` | 30 s | `board_lessons` | Board shows |
| `static/js/approvals-widget.js:83` | 30 s | `approvals_inbox` | Home/Projects |
| `static/js/detail.js:138` (timeout) | 15 s | `deploy_status` while a deploy waits | Project's Deployment section is open |
| `static/js/prefs-sync.js:91` | 60 s | `account_prefs_get` | Tab visible, syncing on |
| `static/js/views.js:72` | 30 s | Repaints relative times (no request) | Tab visible |
| `static/ui/save-facts.js:48` | 60 s | Redraws the save facts box | Box shows |
| `static/ui/computer-strip.js:222` | 5 min | Redraws the computers strip | Connect devices |
| `static/js/file-editor.js:257` | 10 min | Renews the editor's file lock | Editor open with a lock |
| `static/js/board.js:2048` | 60 s | Takeover heartbeat | A takeover is held |
| `static/login-setup.js:191` | 30 s | `portal_status` | The app window is open |
| `static/js/reauth.js:28` | 0.4 s | Watches the sign-in window | Sign-in window open |

Full redraws that can reset focus or scroll: the Board replaces every card on each refresh (`static/js/board.js:330`, `:337`; the
roadmap's revision 931 table already lists "Keep a user's reading position and selection when the queue changes" for 1.195.0);
Connect devices rebuilds every computer row after any action (`static/js/connections.js:48`); the clash screen and Lessons (Q-08, Q-09).
No request is sent on every keystroke: all searches wait 300 to 400 ms; the Memories and Skills filters redraw locally on each key
(`static/js/memories.js:119`, `static/js/skills.js:160`).

---

## 5. Jargon: the top 20 terms and where a newcomer meets them

There is no glossary and no hover definition for any of them (Q-27).

| Term | First place it shows | Plain meaning |
|---|---|---|
| Checkpoint | `index.html:46` "Save a checkpoint"; `index.html:27` "Checkpoint notes" | A saved version with a note on what changed |
| Revision | `index.html:35` "Restore this revision"; `static/js/projects.js:107` "Revision N" | The number of a saved version |
| Handoff | `index.html:42` tab "Handoff" | Send this work to another computer or agent |
| Home computer | `index.html:51` "how saves reach home computers" | A computer that pulls and runs each new version |
| Receiver | `static/js/detail.js:159` "Receiver policy" | The computer listening for tasks |
| Leader, fallback, supervisor | `static/js/board.js:126` "Leader and settings" | The agent that plans work, and its stand-ins |
| Sub agents | `static/js/board.js:125` | The agents that do the tasks |
| Item (versus task) | `static/js/board.js:734` "the leader breaks it into tasks" | What you ask for; it becomes one or more tasks |
| Scratchpad | `index.html:51` "scratchpad post" | Notes agents leave each other in a project |
| Intent | `static/js/agents-now.js:40` "1 open intent" | An agent's note of what it is about to change |
| Lock | `static/js/people.js:72` "their locks and intents end" | A claim on a file so others wait |
| Lease | `static/js/home.js:165` "15 min lease", "Lease recovery off" | How long an agent may hold a task before it is taken back |
| Clash | `static/js/settings-page.js:626` "Open the clash screen" | Two saves changed the same lines |
| Removal guard | `index.html:29` chip "Removal guard" | Deletes need your yes |
| Guardrails | `static/ui/command-palette.js:33` | Limits on what agents may do |
| Enrolled, bound, fingerprint | `static/js/connections.js:70`, `:79` | Whether a key is tied to one known computer |
| Agent Kit | `index.html:54` "Include the Agent Kit" | The hub's add-on for agent apps |
| Prune | `index.html:49` "Pruned revisions keep only a one-line summary" | Thin out old versions |
| Hub-wide | `index.html:62` "Hub-wide (every project)" | Applies to every project |
| Break-glass, provenance, hand-out, state page, start page | `static/js/admins.js:46`; `static/js/history.js:43`; `static/js/board.js:1949`; `index.html:51`; `static/js/history.js:62` | Emergency way in; who made a save; one assignment of a task; a project's summary pages |

---

## 6. Feature ideas

Each was checked against `docs/orchestration-roadmap.md` (pattern search for the words in brackets) and against `static/js`, `static/ui`
and the page scripts. None is in the roadmap or built, except where a note says what is near it.

| # | Idea | Benefit to the user | Size | Checked for |
|---|---|---|---|---|
| 1 | **Shortcut sheet on `?`**, plus go-to keys (g then p for Projects, g then b for Board) | People find the keyboard paths that exist and get a few more | Small | "cheat sheet", "help sheet", "shortcut list": none. UI-04 lists "shortcuts" as a settings entry only |
| 2 | **Undo instead of "Are you sure?"** for memories, routines, widgets and lessons: a 10-second "Deleted. Undo" toast, or a Trash kept 30 days | A slip costs one click to repair; fewer blocking questions | Medium | "trash", "recycle", "soft delete": none |
| 3 | **Tab title and tab icon badge**: "(2) Board · My hub" when two things wait for you | The hub tab says when it needs you without being opened | Small | "favicon", "tab title": none |
| 4 | **Recent messages**: the last 20 notices behind a small bell | A message that vanished can be read again | Small | "notification centre", "toast history": none |
| 5 | **Glossary and help drawer**: hover a term for one sentence; "Learn more" opens the matching page of `docs/` drawn in the portal (`static/js/markdown.js` already renders Markdown) | Newcomers learn the words in place, without leaving for GitHub | Medium | "glossary", "help drawer", "learn more": none. "Words and messages" renames eight terms |
| 6 | **Drop and paste to upload**, with a target folder and a "replaces / adds" preview | Faster uploads; no silent overwrite (Q-34) | Small to medium | "drag" appears only for widgets and cards; nothing for files |
| 7 | **Date and time choices**: 12 or 24 hour, time zone, relative or exact, first day of the week; synced | Times read the way the person expects on every device | Small to medium | "12-hour", "24-hour", "time format": none. `docs/generalization-plan.md` section 5 names "locale" in general |
| 8 | **Memory housekeeping**: rename, move between hub-wide and a project, select many (delete, mark still true, move), export and import as Markdown or JSON | Hundreds of memories stay manageable; a wrong name can be fixed | Medium | "rename/move memory", "bulk memory": none |
| 9 | **Rename a project and edit its description** | Fix a typo without recreating the project (Q-33) | Medium (needs a hub operation) | "rename": none |
| 10 | **Project colour or emoji, and tags** to group and filter projects | Tell projects apart at a glance; split work from study | Medium | "emoji", "project colour", "project icon": none. UI-03 only plans an owner label for duplicate names |
| 11 | **Recent and saved searches** under the hub search box | Repeat a search in one click | Small | "recent search", "search history": none (saved filters exist for the Work Log only) |
| 12 | **Copy link, and a QR code, for the current view, task or file** | Hand a screen to another person or to your phone (`static/qr-code.js` is already there) | Small | "copy link": only share links. Depends on the deep links of Q-13 |
| 13 | **What's new** after the hub updates: three lines from the release notes, once | People learn about new screens and moved buttons | Small | "what's new", "release notes": none |
| 14 | **Sign-in about to end**: a quiet banner a few minutes before, with "Stay signed in" | No surprise sign-in in the middle of typing (Q-04) | Small to medium (needs the expiry time from the hub) | "about to expire", "expires soon": none |
| 15 | **Add and add another, and remember the last project and priority** in the Board's Add pop-up; optional task templates | Entering several items is quicker | Small | "add another": none in the roadmap |
| 16 | **Markdown preview and a character counter** on long boxes (task detail, memory, handoff note) | See how it will read and how much room is left | Small | "markdown preview", "character count": none |
| 17 | **"Updated 14:03 · Refresh · Pause updates"** in the same place on every live view | One clear answer to "is this current?" and a way to stop rows moving while reading | Small | No such shared control; Home has a status line only |
| 18 | **Compare any two revisions** from History (tick two, Compare) | Today only "against the previous" and "against the latest" are offered (`static/js/history.js:40`, `static/js/actions.js:20`) | Small | UI-05 plans split diffs for reviews, not this picker |
| 19 | **Offline and reconnecting banner in the portal** with automatic retry of reads | The person knows why nothing updates, and it recovers by itself | Small | UX-OFFLINE covers the desktop shell's drafts, not a banner in the browser |
| 20 | **Per-person look** (Animated or Classic as a personal choice, the hub's as the default) | One person's taste no longer changes the hub for everyone (Q-23) | Medium | "look" appears only as "both portal looks" |

---

## 7. What was not checked

- Nothing was run: no browser, no hub, no tests. Layout, contrast, focus order and real timing were not looked at.
- `static/style.css` and the other style sheets were not read, so hover-only controls and touch target sizes are not covered.
- `static/js/board.js` (2,551 lines) and `static/js/settings-page.js` (1,143 lines) were read in the parts cited, not line by line; the
  person's own page (`static/me.html` and `static/js/me-*.js`) and the plugin, marketplace, SSO and SCIM panels were only searched.
- Whether the desktop app shows the browser's `prompt()` was not checked.
- Counts come from pattern searches (213 native dialogs, 135 silent catches, 208 `run(` handlers); a few matches may be read-only handlers.
