# AI Workspace Hub — UI Usability & Scaling Evaluation (rev 320)

**Target:** `ai-workspace-hub-6e1994` at **rev 320** (`/tmp/ai-hub-audit`, read-only evaluation)  
**Scope:** Static & interactive UI audit across Classic (`/classic`) and Animated (`/`) modes, secondary pages (`login-setup.html`, `alerts.html`, `me.html`, `hubweb/oauth_page.py`), live headless Chromium CDP inspection (`1440×900`, `768×1024`, `390×844`; dark & light; 5 palettes), and a 10×–50× live scaling stress test.  
**Status:** Read-only assessment — **zero codebase modifications made**.

---

## Executive Summary

Following the rev 320 portal performance release (which cut static asset requests from `73 → 6`, cold static transfer from `812.8 → 226.4 KiB`, and 30-project time-to-settled from `7,639 ms → 234 ms` cold / `67 ms` warm), AI Workspace Hub has a solid, dependency-free frontend foundation. Across both a multi-viewport usability sweep and a 10×–50× stress dataset, the portal exhibited **zero JavaScript console errors**, **zero horizontal page overflow**, strict CSP compliance, and fast SQLite/FTS5 backend search.

However, live browser testing exposes **clear usability ceilings and architectural scaling bottlenecks** that emerge once a hub grows beyond ~40 projects, ~200 files per project, ~100 skills/memories, or ~20 users:

### Top Usability & Accessibility Bottlenecks
- **Broken browser history (`High`):** Every view/project transition calls `history.replaceState` (`static/js/route.js:28`), producing a `history.length` delta of `0`; pressing Back from a project exits the hub.
- **Mobile dead-ends & sticky chrome bloat (`High` / `Medium`):** At `<=760px`, `.aside-bottom` is hidden (`static/style.css:450`), making `Jump to…` (`Ctrl+K`) and `Alerts and notifications` effectively unreachable (despite `static/alerts.html:18` telling iOS users to return via Settings). Sticky headers consume **25%–31% (`213–262px`)** of a `390×844` screen, while `768px` tablet clips 4 of 9 Settings tabs with hidden scrollbars.
- **Heavy above-the-fold pushdown (`High`):** In Animated mode, the first project card starts at **`y = 1,066px`** on `1440×900` (completely below the fold) and **`y = 1,945px`** on `390×844`; filtered Skills sit at `y = 806px` beneath an unhidden `#newest-skills` showcase; Memories start at `y = 1,375px`.
- **Workflow coupling & native dialog friction (`High`):** Switching to Classic look strips functional productivity tools (`Ctrl+K`, project pinning/sorting, skill families, memory scope filters, client update summary). Across `static/**/*.js`, **73 `confirm()`** and **15 `prompt()`** calls (14 in main portal scripts) include chained multi-field `prompt()` editors with magic strings, while `#memory-dialog` silently drops unsaved edits on backdrop click (`static/js/base.js:105`).
- **Accessibility gaps (`High`):** `Motion · Off` fails to disable core CSS/JS animations (`static/js/base.js:7`, `static/style.css:486-491`); `--faint` text (`3.54–4.45:1`) and light-mode `.scope-seg` bars (`3.48–4.45:1`) fail WCAG 2.2 AA `4.5:1` contrast; `computer-strip` project cells are `<span onclick>` inside `aria-hidden="true"` (`static/ui/computer-strip.js:128-137`).

### Top Scaling Bottlenecks (10×–50× Stress Dataset)
- **Connect Devices N+1 `get_project` storm (`Critical`):** Opening Connect Devices with 110 recently updated projects fires **111 individual `get_project(history_limit: 200)` RPCs** (`125` total RPCs, **`1,515.5 ms`** on local loopback, **`3–10+ s`** on a 50 ms WAN link) via `static/ui/computer-strip.js:35`.
- **Monotonic DOM accumulation across views (`Critical`):** Hidden views (`display:none`) are never torn down (`static/js/views.js:24`). Walking through the portal once grew live DOM from **`3,498 → 50,625` nodes** (`JS heap 2.05 → 9.92 MiB`), and a 30 s timer sweeps `time[data-t]` across all hidden nodes (`views.js:67`).
- **Mega-project eager fan-out & flat file list (`High`):** Opening a 1,500-file / 200-rev project fires **15 RPCs (`1,074.9 ms`)** including a `201.9 ms` `project_stats` manifest scan (`hubstore/status.py:27-28`) and builds **`12,016` DOM nodes** in a flat, unsearchable `#files` list. Previewing a 5.4k-line file blocks the main thread for **`484.3 ms`** (`25,650` `<span>`s), and opening a multi-file diff fires **11 RPCs** (`606.4 ms` unified / `341.2 ms` SBS).
- **Un-debounced full-DOM rebuilds & `O(G × (U + P))` pickers (`High`):** Typing in `#memory-filter` stalls **`46.1–56.6 ms`/keystroke** (`320 KiB` full-body payload; `81` uncapped scope segments); `#skill-filter` clear/sort takes **`74–81 ms`**; `Settings > People & Groups` (55 users × 12 groups × 120 active projects) creates **`2,124 <option>` nodes** (`1,434.1 ms` load).
- **Observer leaks, race conditions & asset weight (`Medium–High`):** `whenVisible()` spawns **1 `IntersectionObserver` per card (`271` observers)** (`static/ui/core.js:120-125`); `settingsMirror` leaks **4 `MutationObserver`s per visit** (`static/js/settings-page.js:351`); `api()` has **0 `AbortController`s** (`static/js/base.js:66`); `palettes.css` (`111.9 KiB` raw) accounts for **66.6%** of core CSS; 6 independent `20 s` pollers stampede across multi-tab sessions.

---

## Current UI Architecture Snapshot

AI Workspace Hub serves a zero-framework vanilla HTML/CSS/JS Single-Page Application from `server.py` with two visual layers and four pre-gzipped, content-hashed static bundles (`server.py:146-215`):

| Layer / Asset | Composition (`server.py:146-215`) | Raw / Gzip Size (rev 320) | Role & Caching |
|---|---|---:|---|
| **`bundle-style.css`** | `style.css` + `palettes.css` (`111.9 KiB`) + `settings-menu.css` | `168.0 KiB` / `38.1 KiB` | Core layout, 33 palettes + 25 textures (24 SVG data URIs); `immutable` (`1 yr`) |
| **`bundle-core.js`** | 46 concatenated core scripts (`static/js/*.js` + `static/app.js` across Wave 1–3) | `489.1 KiB` / `144.6 KiB` | All portal views, RPC client, settings/admin modules; `immutable` (`1 yr`) |
| **`bundle-ui.css`** | `ui/ui.css` + `ui/extras.css` | `~21 KiB` / `~5 KiB` | Animated/Modern visual overlay styles; loaded conditionally by `js/look.js` |
| **`bundle-ui.js`** | 19 overlay modules (`static/ui/*.js`: `core`, `spark-cards`, `file-map`, `change-bars`, `computer-strip`, `storage-chart`, `glance`, `checks`, `newest-skills`, `handoff-target`, `save-facts`, `memory-scopes`, `prune-preview`, `bursts`, `command-palette`, `project-order`, `skill-groups`, `client-versions`, `start`) | `106.8 KiB` / `32.5 KiB` | Data visualizations, animations, and productivity widgets (`Ctrl+K`, pinning, chip filters); loaded by `js/look.js` |
| **Standalone entry scripts** | `js/theme-boot.js` (blocking theme init) + `js/look.js` (look loader) | `~29 KiB` total w/ HTML | Total cold Animated load: **6 static requests**, **`813.8 KiB` raw / `229.6 KiB` gz** (`0 B` static transfer on warm reload) |
| **Secondary pages** | `static/login-setup.html`, `static/alerts.html`, `static/me.html` (+ `me*.js`), `hubweb/oauth_page.py`, `static/sw.js` | Separate routes | Onboarding, web push alerts, personal view, OAuth consent, push-only SW (no fetch caching) |

### Rev 320 Baseline (30-Project Reference Benchmark)
- **Static requests:** `73 → 6` (`gzip` + `Cache-Control: public, max-age=31536000, immutable`)
- **Time to project cards:** `3,453 ms → 220 ms` cold / `59 ms` warm (`58.5×` faster)
- **Time to settled:** `7,639 ms → 234 ms` cold / `67 ms` warm (`114×` faster)
- **Projects grid N+1 elimination:** `30 × get_project → 1 × project_activity_summary({days: 30})` (`0.51 ms` at 30 projects; `6.0 ms` at 150 projects)
- **`hub_status` fast path:** `hub_status({include_storage: false})` in `0.66 ms` (`2.4 ms` at 150 projects)

### What Already Works Well
- **Stability & CSP hygiene:** Zero JS console/page errors and zero horizontal overflow (`overflowX <= 0`) across 12 views × 5 viewport/theme configs and the full stress walkthrough; strict CSP (`script-src 'self'; style-src 'self'`, `server.py:141`) with zero inline scripts/styles.
- **Automated primary contrast & theme infrastructure:** `portal_tests/palette_contrast.py` enforces `7:1` body and `4.5:1` muted/accent contrast across 33 palettes (`1,258` passing checks for covered tokens); `sw.js` stays push-only so versioned `?v=` immutable assets never suffer stale-SW mismatches.
- **Core backend search & list speed:** SQLite FTS5 `search_files` (`21.1 ms` across 150 projects), `list_projects` (`6.5 ms`), `audit_trail_list(50)` (`2.7 ms`), and `project_activity_summary` (`6.0 ms`) scale cleanly on the server.
- **Foundational UX touches:** Clean skeleton loading states, keyboard arrow-key navigation across tablists, and visibility-aware (`!document.hidden`) pausing on all 6 network polling loops.

---

## Part 1 — Usability, IA, Visual Design & Accessibility Findings

Findings are grouped by severity and deduplicated with Part 2 (cross-referencing scaling impacts where an issue spans both UX and performance).

### High Severity

#### U1. Browser Back/Forward Navigation Is Broken Across the Entire SPA
- **Location:** `static/js/route.js:24-35` (specifically `:28`)
- **User Friction:** Every top-level view, project open, and tab switch calls `history.replaceState(...)` instead of `pushState`. Live CDP navigation (`Projects → Project → Files → Skills`) recorded `history.length` delta = **`0`** (`7 → 7`). Pressing browser Back from a project or Settings page exits the hub entirely.
- **Fix:** Use `history.pushState` for top-level view and project transitions (retaining `replaceState` for initial URL canonicalization and minor filter/sub-tab tweaks) and wire a `popstate` listener to restore the view/project without re-writing history.

#### U2. `Alerts and notifications` & `Jump to` (`Ctrl+K`) Are Unreachable on Mobile (`<=760px`)
- **Location:** `static/style.css:450`, `static/index.html:14`, `static/ui/command-palette.js:200-209`, `static/alerts.html:18`, `static/js/approvals.js:200`
- **User Friction:** At `max-width: 760px`, `.aside-bottom { display: none }` hides both `#cmdk-open` (`Jump to…`) and `#settings-menu` (which contains `#alerts-link`). Tapping mobile `Settings` opens `Settings > General`, which has **no link** to `static/alerts.html` (`alertsInSettingsGeneral: []`, `alertsInSettingsSecurity: []` live). The sole link inside Settings is a buried sentence at the bottom of `Settings > Approvals` (`approvals.js:200`)—directly contradicting `static/alerts.html:18`, which tells iPhone/iPad users to *"come back to this page from Settings"*.
- **Fix:** Add an explicit `Alerts & notifications` card/button in `Settings > General` (or `Settings > Integrations`) and register it in `command-palette.js`; render a compact search/`Jump to` icon button inside the mobile `aside` header bar (`<=760px`).

#### U3. Core Productivity Workflows Are Coupled to the Hub-Wide "Animated" Look Toggle
- **Location:** `static/js/look.js:18-35`, `hubweb/portal_look.py:17-30`, `static/app.js:98`, `server.py:149`
- **User Friction:** Live `/classic` comparison confirmed that Classic mode disables **functional productivity features**, not just visual animations: `Ctrl+K` Command Palette (`command-palette.js`), project sorting & pinning (`project-order.js`), skill family chips (`skill-groups.js`), memory scope filter bar (`memory-scopes.js`), client version update summary (`client-versions.js`), and file treemap (`file-map.js`). Furthermore, `#look-toggle` mutates a **hub-wide** setting (`portal_look_set`) and triggers a full page reload, yet sits side-by-side with per-browser `localStorage` toggles (`Theme`, `Colours`, `Motion`) inside `#settings-menu`.
- **Fix:** Promote functional tools (`command-palette.js`, `project-order.js`, `skill-groups.js`, `client-versions.js`) into core portal scripts available in both looks. Visually separate hub-wide admin settings (`Look`, `Name, logo and links`) from per-browser preferences (`Theme`, `Colours`, `Motion`) in `#settings-menu`.

#### U4. Project `Settings` Tab Is Overloaded and Buries Active Collaboration Tools
- **Location:** `static/index.html:45`, `static/js/locks.js:14`, `static/js/scratchpad.js:15`, `static/js/people.js:114`
- **User Friction:** `#pane-settings` stacks up to **8 unrelated panels** (`Access & limits`, `Members`, `Removals`, `Secret checks`, `State page`, `Locks`, `Agent scratchpad`, `Archive/Delete`), stretching to **`2,954px`** tall on desktop and **`4,188px`** on mobile. Operational collaboration controls needed during active multi-agent sessions (`Locks` to break stuck locks; `Agent scratchpad` for live intents/questions) have no dedicated tab or status count badge.
- **Fix:** Promote `Locks` and `Agent scratchpad` into a dedicated `Teamwork` project tab with a live count badge (`#count-teamwork`) showing active locks + open scratchpad intents/questions.

#### U5. Severe Above-the-Fold Pushdown on Primary Views (Projects, Skills, Memories)
- **Location:** `static/ui/glance.js:106-116`, `static/js/agents-now.js:104`, `static/ui/newest-skills.js:25`, `static/ui/skill-groups.js:24`, `static/js/skills.js:32`, `static/index.html:55`
- **User Friction:**
  - **Projects:** First project card starts at **`y = 1,066px`** on `1440×900` (below the fold; vs `655px` in Classic), **`1,415px`** on `768×1024`, and **`1,945px`** on `390×844` (>2.3 screens down), pushed down by Search + 4-tile `Right now` + `Agents now` + Sort bar.
  - **Skills:** Typing `web-` into `#skill-filter` keeps `#newest-skills` (`335px` tall) expanded above `#skill-list`, pushing filtered matches to **`y = 806px`** (`90%` down a `900px` screen—making filtering look broken). Two separate chip rows (`#skill-tags` Purpose vs `#skill-groups` Families) also clash: family chips overwrite `#skill-filter` (`skill-groups.js:24`) and run a substring description search (`skills.js:32`) rather than prefix matching, so chip counts disagree with `#skill-count`.
  - **Memories:** First memory card starts at **`y = 1,375px`** on `1440×900` below At-a-Glance, the inline `Add a memory` form, and the tidy-up queue. *(See also Part 2 on `memory-scopes.js` rendering 81 uncapped legend items at scale.)*
- **Fix:** Collapse `Right now` into a compact 1-row summary strip (expandable on click) so project cards appear above the fold; hide `#newest-skills` whenever `#skill-filter` or a Purpose tag is active and align family chip filtering to exact prefix matching; move `Add a memory` into a collapsible drawer or `+ New memory` modal matching `+ New project`.

#### U6. Unsaved-Edit Data Loss on `#memory-dialog` Backdrop Click
- **Location:** `static/js/base.js:105-109`, `static/index.html:62`
- **User Friction:** `base.js:105` attaches light-dismiss backdrop clicks (`d.classList.contains('wide')`) intended *"for read-only dialogs"*, inadvertently matching `#memory-dialog`, which wraps an editable `<form id="memory-edit">`. Live CDP testing typed unsaved text and clicked the backdrop at `(5, 5)` → `dialogClosedWithoutWarning: true`.
- **Fix:** Replace the `.wide` heuristic with an explicit opt-in attribute (`data-dismiss="backdrop"`) on read-only dialogs only, or guard close events when form fields are dirty.

#### U7. Heavy Reliance on Native `confirm()` (73) & `prompt()` (15) Dialogs and Hazardous Delete Placement
- **Location:** `static/js/usage-cost.js:89-90, 108-109`, `static/js/connections.js:16-19`, `static/js/actions.js:31`, `static/js/data-rules.js:203`, `static/index.html:29, 45`
- **User Friction:** Across `static/**/*.js` there are **73 native `confirm()`** and **15 native `prompt()`** calls (65 / 14 in main portal scripts). Editing a monthly budget (`usage-cost.js:89-90`), storage quota (`usage-cost.js:108-109`), or device key policy (`connections.js:16-19`) chains **two sequential browser `prompt()` popups** requiring exact magic strings (`"read-only"`, `"warn"`, `"YYYY-MM-DD"`) with zero inline validation. Deleting a project demands typing the opaque `project_id` in an uncopyable `prompt()` (`actions.js:31`), whereas `Settings > Data` (`data-rules.js:203`) asks for the human project name. Meanwhile, a red `Delete project` button sits permanently in the top project header (`index.html:29`) right beside `Archive` and `Pin to top`, duplicating `Project > Settings > Archive or delete` (`index.html:45`).
- **Fix:** Build a reusable styled `<dialog>` confirm/input helper (supporting copyable target identifiers, inline validation, and focus restoration); replace chained `prompt()` editors with inline forms/modals; remove `Delete project` from the main project header (keep in `Project > Settings` or an overflow `…` menu).

#### U8. `Motion · Off` Toggle Fails to Disable Core Portal Animations (WCAG 2.3.3)
- **Location:** `static/ui/core.js:30`, `static/js/base.js:7`, `static/style.css:486-491, 633, 682`, `static/ui/ui.css:236-237`
- **User Friction:** Clicking `Motion · Off` sets `html[data-motion="off"]`, which is checked by `AIHubUI.play()` and only 3 selectors in `ui.css`. Live CDP verification showed `motionOK()` in `base.js:7` still returns `true` and `.card` transitions remain `0.32s, 0.2s, 0.2s`: view fades, dialog springs, card staggers, count-ups, toast springs, shimmers, and the pulsing `.now-dot` ripple all continue animating.
- **Fix:** Update `motionOK()` in `base.js:7` to also check `document.documentElement.dataset.motion !== 'off'`, and duplicate the `@media (prefers-reduced-motion: reduce)` rule block (`style.css:486-491`) under `html[data-motion="off"]`.

#### U9. WCAG 2.2 AA Contrast Failures (`< 4.5:1`) on `--faint` Text and Light-Mode `.scope-seg` Bars
- **Location:** `static/style.css:8, 39, 52, 213, 309`, `static/ui/ui.css:9`, `static/ui/extras.css:37, 45`, `portal_tests/palette_contrast.py`
- **User Friction:** `palette_contrast.py` validates `--text`, `--muted`, and `--accent-ink`, but **omits `--faint`** (`#7c8796` dark / `#6b7480` light), which styles readable metadata (`.card-foot`, `.history-item small`, `.order-hint`, `.chip-n`, `.stat-sub`, `.spark-peak`, diff line numbers). Measured contrast ratios fail AA `4.5:1`:
  - Selected history timestamp: **`3.54:1`** (dark), **`4.19:1`** (light)
  - `--faint` on dark `--surface-3`: **`3.91:1`**; `--surface-2`: **`4.38:1`**; `sakura-dark` `--surface`: **`4.45:1`**
  - `--faint` on light `--bg`: **`4.38:1`**; `--sunken`: **`4.30:1`**; `violet-light` `--bg`: **`4.08:1`**
  - Light-mode `.scope-seg` (`ui.css:9`, `color-mix(in srgb, var(--seg) 78%, var(--surface))` with `#fff` text) fails `4.5:1` on **all 6 tones**: `--accent` **`3.48:1`**, `--neutral` **`3.67:1`**, `--success` **`3.79:1`**, `--warn` **`3.84:1`**, `--info` **`3.97:1`**, `--danger` **`4.45:1`**.
- **Fix:** Adjust `--faint` tokens (`<= #596370` light, `>= #8c98a8` dark) and enforce `--faint` across all palettes in `palette_contrast.py`; use `100% var(--seg)` (or mix toward black instead of `--surface` in light mode) on `.scope-seg`.

#### U10. Keyboard-Inaccessible Interactive Chart Cells & Missing ARIA Semantics
- **Location:** `static/ui/computer-strip.js:128-137`, `static/js/connections.js:184`, `static/js/settings-page.js:12-16`, `static/js/agents-now.js:19, 80`
- **User Friction:**
  - `computer-strip.js:128-137` binds `onclick` to `<span class="cs-cell">` inside an `aria-hidden="true"` container, making project-open actions completely unreachable via keyboard or assistive tech.
  - `connections.js:184` (`Who may send work`) renders `<select class="sm">` with no `<label>` or `aria-label` (2 unlabeled selects observed live on `Settings > Security`).
  - `viewTabs()` (`settings-page.js:12-16`) omits `aria-controls` on all 7 `[role="tab"]` buttons across `Connect devices` (4) and `Skills` (3).
  - `agents-now.js:19, 80` inserts bare `<div class="now-computer">` headers directly inside `role="list"` without `role="listitem"`.
- **Fix:** Replace clickable `<span class="cs-cell">` elements with focusable `<button>` elements (removing `aria-hidden`) or provide an accessible list view; add `aria-label={'Who may send work to ' + name}` in `connections.js:184`; wire `aria-controls` in `viewTabs()`; wrap computer groups in `role="group"` or nested lists.

---

### Medium Severity

#### U11. Historical Revision Banner Lacks a "Return to Latest" Action
- **Location:** `static/js/actions.js:10-12`, `static/index.html:29-30`
- **User Friction:** Viewing rev 1 of 4 displays `#historical-banner` disabling Save/Upload *"until you return to the latest"*, yet live DOM showed `bannerBtns: []` and `.project-actions` only offers `Compare with latest` and `Restore this revision`—no one-click `Return to latest` button.
- **Fix:** Add a primary `Return to latest (rev N)` button directly inside `#historical-banner` (and `.project-actions`).

#### U12. Project Files Tab Lacks Search/Filter, Folder Tree, and Treemap Coupling *(cross-ref Part 2: S2)*
- **Location:** `static/js/detail.js:75-86`, `static/ui/file-map.js:140, 203-210`, `static/ui/core.js:133`
- **User Friction:** `#pane-files` renders an unsearchable flat list (`hasFileSearch: false`)—which becomes unusable at 1,500 files (`12,016` DOM nodes; see Part 2). Clicking a folder in `#file-map` zooms the treemap (`All files/docs`) but leaves `#files` completely unfiltered (`11 → 11` files). Additionally, `file-map.js:140` renders `"+N smaller"` as a non-interactive `<div>`, and `core.js:133` (`onWidth` skipping the first measurement when a tab starts hidden) prevents treemap reflow when switching from Overview → Files until a window resize.
- **Fix:** Replace the flat list with an instant path filter + collapsible folder tree; synchronize `#file-map` drill-down with `#files` filtering; fix `onWidth` to trigger layout when `stageBox` transitions from `0` to visible width.

#### U13. Command Palette (`Ctrl+K`) & Backfill Discoverability Gaps
- **Location:** `static/ui/command-palette.js:22-48`, `static/js/usage-cost.js:35-45`
- **User Friction:** Live `Ctrl+K` inspection confirmed missing entries for `Alerts and notifications`, `Backfill past tokens`, and 4 of 9 Settings sub-tabs (`Teamwork`, `People`, `Integrations`, `Updates`). `#usage-cost-backfill` is only reachable inside `Status > Usage and cost`, with no discoverability from `Connect devices` or `Ctrl+K`.
- **Fix:** Register all visible Settings sub-tabs, `Alerts and notifications`, and `Backfill past tokens` in `command-palette.js`, and link token backfill from `Connect devices`.

#### U14. Mobile Sticky Chrome Bloat & Silent Off-Screen Tab Clipping (Mobile `390px` & Tablet `768px`)
- **Location:** `static/style.css:268-269, 448-452`, `static/settings-menu.css:25`
- **User Friction:** At `390×844`, sticky `aside` (`119px`) + 3-row wrapped Settings subnav (`143px`) permanently consume **`262px` (31% of viewport)**; Project detail sticky chrome consumes **`213px` (25%)**. `.nav-list` hides scrollbars (`scrollbar-width: none`) while `Memories`, `Status`, and `Settings` sit off-screen (`x = 349..647px`) with zero scroll cues. At `768×1024` portrait (above the `760px` wrap breakpoint in `settings-menu.css:25`), 4 of 9 Settings tabs (`People`, `Data`, `Integrations`, `Updates`, `x = 723..1059px`) and Project `Settings` (`x = 756..839px`) clip silently off-screen.
- **Fix:** Add edge gradient fades / scroll-chevron indicators on horizontally scrollable `.nav-list` and `.subnav`; raise the wrap breakpoint to `>= 900px` or replace the 9-tab Settings bar with a compact `<select>`/drawer switcher on mobile to keep sticky headers `<= 110px`.

#### U15. Redundant File List & Duplicate Diff Fetches in Compare Dialog (Animated Mode) *(cross-ref Part 2: S4)*
- **Location:** `static/ui/change-bars.js:36, 107-114`, `static/js/history.js:65-74`
- **User Friction:** Animated mode renders `#diff-bars` (clickable file list with `+adds/-dels`) directly above `#diff-paths` (an identical clickable list of the same files), wasting modal vertical space and firing a duplicate `diff_revisions` RPC for files `change-bars.js` already fetched (10 upfront diff RPCs; see Part 2).
- **Fix:** Merge `+adds/-dels` bars directly into `#diff-paths` rows using server-provided diff stats (or cache fetched diffs) and remove the duplicate `#diff-bars` list.

#### U16. Heading Hierarchy Skips & Missing `<h1>` on Project Detail View
- **Location:** `static/style.css:116`, `static/index.html:29, 53-56`, `static/ui/glance.js:11`
- **User Friction:** On `detail-view`, `body[data-view=detail] #page-header { display: none }` leaves **0 visible `<h1>` elements** (`#project-name` is `<h2>`). `Projects` skips `<h1> → <h4>` (`glance.js:11` uses `<h4>`); `Skills`, `Memories`, `Status`, and `Settings` skip `<h1> → <h3>`.
- **Fix:** Render `#project-name` as `<h1>` (or update `#page-header h1`), change `glance.js` tiles to `<h2>`/`<h3>`, and normalize top-level section headings to `<h2>`.

#### U17. Undersized Touch Targets (`< 44×44px` and `< 24×24px` WCAG 2.2 AA)
- **Location:** `static/style.css:135, 152-153, 162`, `static/settings-menu.css:11`
- **User Friction:** Live CDP measurement at `390×844` found **56%–89%** of visible interactive controls below `44×44px` (Projects `25/28 = 89%`, Connections `23/27 = 85%`, Memories `20/25 = 80%`, `login-setup.html` `77%`; default buttons are `36px`, `.sm`/`.chip` are `30px`). Controls failing WCAG 2.2 AA `24×24px` minimum target size include `16×16px` checkboxes (`style.css:162`; up to 15 in `detail_settings`, 11 in `settings_security`), `21px`-tall `.link-button`s (`settings-menu.css:11`), and `22×51px` `.fm-tile` buttons on mobile.
- **Fix:** Under `@media (pointer: coarse)` / `max-width: 760px`, enforce `min-height: 44px` on buttons, tabs, and chips; wrap checkboxes in `min-height: 36–44px` full-row `<label>` hit targets with `20×20px` boxes; increase `.link-button` vertical padding so height is `>= 24px`.

---

### Low Severity

#### U18. Secondary Page Accessibility & Dynamic Dialog Consistency Gaps
- **Location:** `static/login-setup.html:3`, `static/alerts.html:3`, `static/me.html:4`, `hubweb/oauth_page.py:16`, `static/js/search-all.js:62`, `static/app.js:59`, `static/ui/command-palette.js:139`
- **User Friction:** `login-setup.html`, `alerts.html`, and `me.html` omit the `.skip-link` present on `index.html:3`. `hubweb/oauth_page.py:16` defines `:focus-visible` for `input` and `button` but omits `a` / `a.sso`. Dynamically created `<dialog>` elements (`#found-task-dialog`, `#palette-dialog`, `#cmdk`) bypass `base.js:103-109`'s shared close/animation wiring (`#found-task-dialog` lacks backdrop close & cancel animation; `#palette-dialog` skips `shut()`).
- **Fix:** Add `.skip-link` to secondary pages, add `a:focus-visible` to `oauth_page.py:16`, and route dynamic dialogs through a shared `wireDialog(d, { lightDismiss })` helper in `base.js`.

---

## Part 2 — Scaling Evaluation & Stress-Test Results

### Stress-Test Harness & 10×–50× Dataset
Measured live on a disposable local `127.0.0.1` hub (loopback RTT `< 1 ms`) via HTTP/RPC timing and headless Chromium CDP (`1440×900`), seeded with a **`45.3 MiB` SQLite DB** (`0.7 s` seed):
- **Projects:** **150** (120 active, 30 archived, 25 protected; 110 updated within 7 days)
- **Flagship monorepo:** **1,500 files** (20 packages × 5 modules), **200 revisions**, a 10,000-line `big_engine_10k.py` (`566 KiB`), a 5,400-line `med_engine_5k.py` (`254 KiB`), and a rev `199 → 200` diff touching 25 modified + 5 added + 3 removed files
- **Catalogs & Fleet:** **400 skills** (all purpose tags, 12 prefix families), **250 memories** (50 hub-wide + 200 across 80 projects), **25 computers** (35 keys + 5 OAuth apps + 14 live `agent_status` rows), **100 handoffs** (50 project + 50 quick) + **80 tasks**
- **Telemetry & Enterprise:** **60 days** of `usage_tokens` (`3,000` rows) and hash-chained `audit_trail` (`6,000` rows), multi-user mode with **55 people**, **12 groups**, **15 waiting / 30 decided approvals**, **5 legal holds** (3 open, 2 ended)

### Measured Stress-Test Benchmark Table

| View / Operation | RPC Latency (gz) | Payload Raw / Gzip | Live CDP Time | DOM Nodes (View / Total Doc) | Key Bottleneck |
|---|---:|---:|---:|---:|---|
| **Static cold load (Animated)** | — | `813.8 / 229.6 KiB` | `1,498.6 ms` | `3,498` (visible `2,548`) | `bundle-core.js` `489.1 KiB` raw (`144.6 KiB` gz); `palettes.css` = **66.6%** of `bundle-style.css` (`168.0 KiB`) |
| **Projects grid (150 proj)** | `list_projects` `6.5 ms`; `project_activity_summary` `6.0 ms` | `50.5 / 4.1 KiB`; `25.4 / 5.7 KiB` | Toggle archived `47.3 ms`; Sort `48.4 ms` | `150` cards; **`271` IO instances** | `whenVisible()` (`core.js:120-125`) allocates **1 `IntersectionObserver` per card** (`120 + 150 + 1 = 271`) |
| **Global Search (150 proj)** | `search_everything` `41.5 ms`; `search_files` `21.1 ms` | `7.2 / 1.3 KiB`; `12.1 / 0.7 KiB` | `81.6 ms` (24 hits); `52.8 ms` (50 hits) | Bounded (`<= 50` hits) | FTS5 is fast; `search_everything` caps groups at `6/50` (`hubstore/search_all.py:78`) |
| **Mega Project Open (1,500 files, 200 revs)** | `get_project` `14.5 ms`; `file_sizes` `9.8 ms`; `project_stats` **`201.9 ms`** | `208.8 / 70.6 KiB`; `71.0 / 5.4 KiB` | **`1,074.9 ms`** (**15 RPCs**) | **`24,388`** doc (`#files` = **`12,016`**) | Eagerly fetches all 6 tabs on open (`detail.js:63`, `handoffs.js:99-104`); `project_stats` parses all `200 × 1,500` JSON manifests (`hubstore/status.py:27-28`) |
| **Files tab & Previews (1,500 files)** | `read_file` 5.4k `6.6 ms`; 10k `12.9 ms` | `257.2 / 16.2 KiB`; `578.0 / 38.5 KiB` | Tab `137.2 ms`; 5.4k highlight **`484.3 ms`**; 10k plain `236.9 ms` | `1,502` flat buttons; 5.4k = **`25,650 <span>`s** | Flat list (`detail.js:75-86`); sync regex `synInto()` (`HIGHLIGHT_MAX = 300k`, `files.js:8,15`, `highlight.js:8-19`); ignores server `read_file(start_line, line_count)` (`hubstore/projects.py:53-77`) |
| **History (200 revs) & Multi-File Diff** | `diff_revisions` summary `4.3 ms`; file diff **`178.4 ms`** | `1.5 / 0.3 KiB`; `95.7 / 7.3 KiB` | Expand 200 revs `66.4 ms`; Unified **`606.4 ms`**; SBS **`341.2 ms`** | `#history` `1,401`; Diff `1,957` / **`6,297`** (SBS) | Opening diff fires **11 RPCs** (`change-bars.js:107-114` auto-diffs top 10 files); non-virtualized SBS creates 4 `<span>`s + `<mark>`s/line (`history.js:116-165`) |
| **Skills tab (400 skills)** | `skill_catalog` `10.2 ms` | `112.1 / 11.0 KiB` | Load `901.1 ms`; Keystroke `15.2–19.3 ms`; Clear **`81.1 ms`**; Sort **`74.0 ms`** | `#skill-list` `4,400` (`28,957` doc) | Un-debounced `oninput` (`skills.js:141`) rebuilds all 400 cards via `replaceChildren()`; ignores server-paginated `skill_search` (`hubstore/skills.py:135-137`) |
| **Memories tab (250 / 80 proj)** | `memory_catalog` `11.0 ms` | **`320.0`** / `7.5 KiB` | Load `785.8 ms`; Keystroke **`46.1–56.6 ms`** | `#memory-list` `2,895`; **`81` segs + `81` legend items** (`34,179` doc) | Ships full bodies for all 250 memories (`hubstore/memory.py:134-142`); un-debounced `oninput` (`memories.js:96`) stalls >3× 60fps budget; uncapped `memory-scopes.js:34-60` |
| **Connect Devices (25 PCs, 35 keys)** | `computers_list` `4.6 ms`; `tokens_list` `3.7 ms` | `12.2 / 1.6 KiB`; `19.7 / 2.3 KiB` | Panel `109.8 ms`; Network idle **`1,515.5 ms`** | `35` keys, `722` strip cells (`37,777` doc) | **SEVERE N+1 STORM:** `computer-strip.js:35` calls `savesSince()` (`core.js:202-206`), firing **111 `get_project(history_limit: 200)` RPCs** (`125` total, `210.4 KiB` gz, multi-MiB raw) |
| **Status & Usage/Cost (60 d, 3k rows)** | `hub_status` `4.2 ms` (fast `2.4 ms`); `usage_cost` `8.0 ms` | `1.1 / 0.5 KiB`; `11.7 / 1.4 KiB` | Load `984.2 ms` (**11 RPCs**) | `310` bar spans (10 proj), `88` tasks (`41,800` doc) | Builds all rows × 31 day-bar `<span>`s before `fold()` hides them (`usage-cost.js:67-72, 233`) → `4,650` spans at 150 active projects |
| **Settings: Security & Audit (6k rows)** | `audit_trail_list(50)` `2.7 ms`; `verify` `99.4 ms`; `export(csv)` **`242.5 ms`** | List `18.7 / 3.3 KiB`; Export **`1,903.9 / 416.0 KiB`** | Load `842.7 ms` (`9` RPCs) | `50` entries (`45,479` doc) | `audit_trail_export` (`hubstore/audit_trail.py:291-315`) buffers CSV/JSON in RAM inside a JSON RPC string (~16 MiB at 50k cap); `auditTrailOlder()` (`audit.js:165-172`) appends without DOM cap |
| **Settings: People & Groups (55 / 12)** | `people_list` `21.6 ms`; `groups_list` `3.9 ms` | `68.7 / 3.8 KiB`; `15.0 / 1.8 KiB` | **`1,434.1 ms`** (`7` RPCs; dup `people_list`) | **`2,124 <option>` nodes** (`50,211` doc) | `groups.js:31-49` renders 3 `<select>`s per group containing all users + all active projects (`O(G × (U + P))` explosion) |
| **Settings: Approvals & Data** | `approvals_inbox` `5.4 ms`; `data_settings` `5.3 ms` | `10.0 / 1.3 KiB`; `18.9 / 2.4 KiB` | Approvals `830.2 ms`; Data `833.9 ms` | `55` user rows; **`50,625` total doc nodes**, `9.92 MiB` heap | `approvals.js:155-164` renders all users unpaginated; Data/Approvals/Security duplicate full 150-project `<select>` lists (`120–151` options each) |

### Scaling Breaking Points (Where UX Degrades >100 ms INP / >10k DOM / >2 s Load)

| Dimension | Comfortable | Degrades (Jank / >100 ms INP) | Breaks (>2 s stall / OOM risk) | Primary Root Cause |
|---|---:|---:|---:|---|
| **Active projects (updated <7 d)** | `< 40` | `80–150` (Connections `1.5 s` local / `3–5 s` WAN) | `300+` (`>10 s` Connections storm; `600+` IO instances) | `computer-strip.js` N+1 `get_project`; per-card `IntersectionObserver`; unbounded `list_projects` |
| **Files in 1 project** | `< 200` | `500–1,500` (`12k` DOM nodes, flat unsearchable list) | `3,000–5,000` (`MAX_FILES`; `40k` DOM, `>500 ms` render) | Flat `#files` list (`detail.js:75-86`), no folder tree or virtualization |
| **Single file preview** | `< 80 KiB` (~1.5k lines) | `150–300 KiB` (`484 ms` block, `25.6k` spans) | `> 1 MiB` (slow plain render; `>2 MiB` refused) | Sync `synInto()` (`HIGHLIGHT_MAX = 300k`) + unused `read_file` line slicing |
| **Multi-file diff** | `< 300` lines / `< 5` files | `1,000+` lines (`341–606 ms`, `6.3k` SBS spans, 11 RPCs) | `3,000+` lines (`>1.5 s` main-thread freeze, `>20k` spans) | `change-bars.js` 10 auto-diff RPCs + non-virtualized `diffSideRows()` |
| **Skills library** | `< 100` | `250–400` (`74–81 ms` clear/sort; un-debounced typing) | `1,000+` (`>250 ms`/keystroke, `>11k` DOM nodes) | Un-debounced `#skill-filter` + client-only full rebuild of `skill_catalog` |
| **Memories library** | `< 60` | `150–250` (`46–57 ms`/keystroke; `320 KiB` raw; `81` bars) | `600+` (`>150 ms`/keystroke, `>1 MiB` payload) | Full bodies in `memory_catalog` + un-debounced filter + uncapped `memory-scopes.js` |
| **Users × Groups × Projects** | `< 20 U / < 5 G` | `50 U × 12 G × 120 P` (`2,124 <option>`s, `1.43 s` load) | `100 U × 30 G × 200 P` (`>9,000 <option>`s, `>3 s` freeze) | Per-group `<select>` cloning all users & projects (`groups.js:31-49`) |
| **Audit trail rows** | `< 20k` (list paginated) | `50k` (`export` ~16 MiB JSON string; `verify` ~0.8 s) | `250k+` (`verify` `>4 s` block; export truncates/OOMs) | Buffered JSON-wrapped CSV export (`audit_trail.py:291`) & sync full-chain verify |

### Runtime & Architecture Scaling Analysis

1. **S1 — Monotonic DOM Retention Across Hidden Views (`static/js/views.js:24, 67`):** Switching views only toggles `hidden = true` (`display: none`) and never releases heavy subtrees (`#files`, `#file-pane-body`, `#diff-file`, `#skill-list`, `#memory-list`, `#groups-list`). Live document DOM grew monotonically from **`3,498 → 50,625` nodes** in one session. Every 30 s, `views.js:67` queries `document.querySelectorAll('time[data-t]')` across the entire document, repainting hundreds of invisible nodes.
2. **S2 — Connect Devices N+1 `get_project` Storm (`static/ui/computer-strip.js:35`, `static/ui/core.js:175-206`):** Unlike `spark-cards.js` and `glance.js` (which moved to `project_activity_summary` in rev 320), `computer-strip.js:35` still invokes `savesSince()`, firing `get_project(history_limit: 200)` (full manifest + 200 history rows) for every project updated in the last 7 days (`111` RPCs in our test). Over a 50 ms WAN link at 3 concurrent lanes (`core.js:175`), 111–300 projects stalls for **2–10+ seconds**.
3. **S3 — Full-DOM Rebuilds, Un-debounced Inputs & `fold()` Anti-Pattern (`skills.js:141`, `memories.js:96`, `command-palette.js:160`, `helpers.js:55-73`, `files.js:83`, `file-map.js:115`):**
   - `#skill-filter` and `#memory-filter` rebuild hundreds of cards via `replaceChildren()` on every `input` event; `command-palette.js:160` scores all projects + skills synchronously per keystroke.
   - `fold()` (`helpers.js:55-73`) hides rows *after* constructing and appending 100% of DOM nodes (`history.js:49`, `status.js:114`, `usage-cost.js:233`, `people.js:105`, `groups.js:92`, `approvals.js:100`), delivering zero DOM/memory savings.
   - `files.js:83` (`querySelectorAll('.file')`) and `file-map.js:115` scan all 1,500+ file buttons on every click instead of tracking the active element / `Map(path → btn)`.
4. **S4 — Eager Multi-Tab Project Open & Diff Auto-Fetch Fan-Out (`detail.js:63`, `handoffs.js:99-104`, `change-bars.js:107-114`, `hubstore/status.py:27-28`):** Opening a project immediately fetches data for all 6 tabs (**15 RPCs**, `1,074.9 ms`), including `project_stats` (`201.9 ms` deserializing every checkpoint manifest in Python). Opening a diff fires **11 RPCs** because `change-bars.js` proactively diffs the top 10 files.
5. **S5 — Background Polling Stampede & SSE Opportunity (`agents-now.js:109`, `task-inbox.js:135`, `prompt-handoffs.js:116`, `routines.js:153`, `offsite.js:210`, `audit.js:192`, `computer-strip.js:222`, `server.py:363`):** Six independent network timers (five `20 s` `setInterval`s + one `3 s` live `audit` `setTimeout`) plus three UI timers (`views.js:67` `30 s`, `save-facts.js:48` `60 s`, `computer-strip.js:222` `5 min` — missing `!document.hidden`) run independently. While network pollers pause when `document.hidden`, **there is no cross-tab coordination**: 5 open tabs on `Connect devices` fire **20 RPCs every 20 s**, and returning focus triggers all 4 Connections pollers simultaneously via `visibilitychange` + `MutationObserver`. Zero `EventSource`/SSE usage exists today, even though `server.py:363` already supports non-gzipped streaming for `/mcp`.
6. **S6 — Missing `AbortController` & Async Race Conditions (`base.js:66`, `views.js:91`, `skills.js:53`, `memories.js:65`, `connections.js:28`, `status.js:3`, `approvals.js:204`, `data-rules.js:222`, `history.js:140-144`):** `api()` accepts no `AbortSignal` (`0` `AbortController` occurrences in `static/`), so aborted navigations continue consuming browser connections and SQLite worker threads. While `openProject`, `runSearch`, `renderPreview`, `auditTrailRefresh`, `peopleLoad`, and `glance` carry sequence counters, **8 async loaders lack sequence guards**—notably `loadFileDiff()` (`history.js:140-144`), where rapid clicks between two diff files allow a slower response to overwrite the newer selection.
7. **S7 — Unbounded In-Memory Caches & Observer Leaks (`core.js:63, 120-125, 169`, `spark-cards.js:5`, `settings-page.js:351, 358`, `helpers.js:22`):** `recent`, `saveCache`, `drawnOnce`, and `shownStats` grow without eviction for the session lifetime. `whenVisible()` spawns 1 `IntersectionObserver` per card (`271` observers in a single toggle). `settingsMirror` (`settings-page.js:351, 358`) attaches **4 new `MutationObserver`s** on permanent sidebar buttons on every visit to `Settings > General` without disconnecting prior ones, leaking detached DOM nodes.
8. **S8 — Bundle Monolith, CSS Weight & Cache Busting (`server.py:146-215`, `static/palettes.css`, `static/sw.js`):**
   - `palettes.css` (`111.9 KiB` raw / `26.2 KiB` gz) ships all 33 palettes + 25 textures + 24 inline SVG data URIs (`55.9 KiB`) inside `bundle-style.css` (**66.6%** of core CSS) for every user.
   - `bundle-core.js` (`489.1 KiB` raw / `144.6 KiB` gz) eagerly ships `~200 KiB` of admin-only Settings modules (`settings-page.js`, `usage-cost.js`, `integrations.js`, `audit.js`, `approvals.js`, `data-rules.js`, `offsite.js`, `sso.js`) before first paint of Projects.
   - A single global `asset_hash` (`server.py:188-196`) covers all CSS, Core JS, UI JS, and HTML, so editing one UI file invalidates immutable browser caches for all four bundles.
9. **S9 — RPC Pagination & Buffered Export Gaps (`hubstore/projects.py:7, 53-77`, `hubstore/skills.py:135-137`, `hubstore/memory.py:134`, `hubstore/users.py:194`, `hubstore/audit_trail.py:291-315`, `hubstore/usage_cost.py:329`):** The server already supports `read_file(start_line, line_count)` and `skill_search(limit, offset, sort)`, yet the UI ignores both. `list_projects`, `memory_catalog` (full bodies), `computers_list`, `tokens_list`, `people_list`, `groups_list`, `approvals_inbox`, and `data_settings` are unbounded end-to-end. `audit_trail_export` and `usage_cost_export` assemble up to 50,000 rows in memory inside a JSON RPC string (~16 MiB) instead of streaming HTTP downloads.

---

## Part 3 — Prioritized Improvement Roadmap

*All effort estimates are engineering implementation estimates; **no code changes were made** during this evaluation.*

### Phase 1 — Quick Wins / High-ROI UX & Scaling Fixes (Days 1–3)

| # | Improvement | Impact | Est. Effort | Touched Files |
|---|---|---|---|---|
| **1.1** | **Eliminate Connect Devices N+1 `get_project` storm:** Add/extend `computer_activity_summary(days=7)` (1 SQL query returning `project_id, created, auth, device`) and replace `savesSince()` in `computer-strip.js` (`125 → 2` RPCs, `1,515 ms → <30 ms`). Also convert clickable `<span class="cs-cell">` to keyboard-accessible `<button>`s and add `!document.hidden` to the 5-min timer. | **Critical Scaling + High A11y** | 3–4 hrs | `hubstore/projects.py`, `hubweb/operations.py`, `static/ui/computer-strip.js`, `static/ui/core.js` |
| **1.2** | **Lazy-load non-active Project Detail tabs:** Defer `project_stats`, `handoffs_list`, `access_list`, `locks_list`, `scratchpad_read`, `project_members`, `secret_check_project_get`, and `removal_guard_get` until Storage / Handoffs / Settings tabs open (`15 → 2` RPCs, `1,075 ms → <150 ms`). | **High Scaling** | 3–4 hrs | `static/js/detail.js`, `static/js/handoffs.js` |
| **1.3** | **Fix browser Back/Forward history (`pushState` + `popstate`):** Use `pushState` on top-level view & project transitions and restore state on `popstate`. | **High UX** | 2–3 hrs | `static/js/route.js` |
| **1.4** | **Fix `Motion · Off`, `--faint` & `.scope-seg` contrast, and `#memory-dialog` data-loss:** Honor `data-motion="off"` in `base.js` & `style.css`; darken/lighten `--faint` + add to `palette_contrast.py`; fix light `.scope-seg` mix; require explicit `data-dismiss="backdrop"` on read-only dialogs only. | **High A11y + High UX** | 3–4 hrs | `static/js/base.js`, `static/style.css`, `static/palettes.css`, `static/ui/ui.css`, `static/index.html`, `portal_tests/palette_contrast.py` |
| **1.5** | **Single shared `IntersectionObserver`, `settingsMirror` leak fix, filter debouncing & `memory-scopes` cap:** Share 1 `WeakMap`-backed IO (`271 → 1`); disconnect prior `MutationObserver`s; debounce `#skill-filter` & `#memory-filter` (`150 ms`); hide `#newest-skills` when filtering; cap `memory-scopes.js` to Top 8 + "Other". | **High Scaling + High UX** | 3–4 hrs | `static/ui/core.js`, `static/js/settings-page.js`, `static/js/skills.js`, `static/js/memories.js`, `static/ui/newest-skills.js`, `static/ui/memory-scopes.js` |
| **1.6** | **Add `AbortController` + sequence guards to `api()` and unguarded loaders:** Cancel stale RPCs on tab/project/diff switches (`loadFileDiff`, `skills`, `memories`, `connections`, `statusPage`, `approvalsLoad`, `dataRulesLoad`, `refresh`). | **High Reliability** | 3–4 hrs | `static/js/base.js`, `static/js/views.js`, `static/js/history.js`, `static/js/skills.js`, `static/js/memories.js`, `static/js/connections.js`, `static/js/status.js`, `static/js/approvals.js`, `static/js/data-rules.js` |
| **1.7** | **Mobile reachability, `Ctrl+K` completeness & historical CTA:** Add `Alerts & notifications` card in `Settings > General`, mobile `Jump to` trigger in `aside`, missing Settings tabs + `Backfill past tokens` in `Ctrl+K`, and `Return to latest (rev N)` button in `#historical-banner`. | **High UX** | 2–3 hrs | `static/index.html`, `static/style.css`, `static/js/settings-page.js`, `static/js/actions.js`, `static/ui/command-palette.js` |

### Phase 2 — Structural Scaling & Workflow Architecture (1–2 Weeks)

| # | Improvement | Impact | Est. Effort | Touched Files |
|---|---|---|---|---|
| **2.1** | **Collapsible Folder Tree + Path Filter + File-Map Coupling:** Replace flat 1,500-button `#files` list with an expandable directory tree + instant path filter; track active file via `Map(path → btn)` instead of `querySelectorAll('.file')`; sync `#file-map` drill-down with `#files` and fix `onWidth` hidden-to-visible reflow. | **Critical Scaling + High UX** | 2–3 days | `static/js/detail.js`, `static/js/files.js`, `static/ui/file-map.js`, `static/ui/core.js` |
| **2.2** | **Chunked File Preview & Progressive Diff/Syntax Rendering:** Wire `files.js` to existing server `read_file(start_line, line_count)` (500-line pages + "Load more"); lower sync `HIGHLIGHT_MAX` from `300k → 80k` (or chunk `synInto` via `requestIdleCallback`/Worker); add server `diff_stats` to `diff_revisions` summary, merge `#diff-bars` into `#diff-paths`, and window diffs `>400` lines. | **High Scaling + Medium UX** | 2–3 days | `static/js/files.js`, `static/js/highlight.js`, `static/js/history.js`, `static/ui/change-bars.js`, `hubstore/projects.py` |
| **2.3** | **Paginated Skills/Memories, Excerpt-Only `memory_catalog` & Offscreen DOM Teardown:** Switch `skills.js` to server-paginated `skill_search` (50/page); return 240-char excerpts in `memory_catalog` + fetch full body on open (`~6×` smaller payload); tear down heavy views on navigation (`50.6k → <4k` nodes), bound `recent`/`saveCache`/`auditTrailOlder`, and scope `views.js:67` `<time>` sweep to visible view. | **High Scaling** | 2–3 days | `static/js/skills.js`, `static/js/memories.js`, `static/js/views.js`, `static/js/audit.js`, `static/ui/core.js`, `hubstore/memory.py` |
| **2.4** | **Decouple Functional Tools from Look Toggle & Promote `Teamwork` Tab:** Move `command-palette.js`, `project-order.js`, `skill-groups.js` (with exact prefix filter), and `client-versions.js` into core scripts; separate hub-wide vs per-browser preferences; promote `Locks` + `Agent scratchpad` into a `Teamwork` project tab with live badge; compact `Right now` & `Add a memory` above-the-fold layout. | **High UX + IA** | 2–3 days | `server.py`, `static/index.html`, `static/js/look.js`, `static/js/locks.js`, `static/js/scratchpad.js`, `static/ui/glance.js`, `static/ui/skill-groups.js` |
| **2.5** | **Fix `O(G × (U + P))` Groups/Approvals Pickers & Replace Native `confirm`/`prompt` Chains:** Replace per-group inline `<select>` clones (`2,124` options) with a single shared searchable popover/modal picker; add a reusable styled `<dialog>` confirm/input helper in `base.js`, replace `usage-cost.js` & `connections.js` chained `prompt()`s, unify delete confirmation, and move `Delete project` out of the top project header. | **High Scaling + High UX** | 2–3 days | `static/js/base.js`, `static/js/groups.js`, `static/js/approvals.js`, `static/js/usage-cost.js`, `static/js/connections.js`, `static/js/actions.js`, `static/js/data-rules.js`, `static/index.html` |
| **2.6** | **Lazy `palettes.css`, Lazy `bundle-settings.js` & Per-Bundle Content Hashing:** Load active palette CSS inline/minimal and fetch palette picker + 25 SVG textures on demand (`-66%` initial CSS); split `~200 KiB` of Settings/Admin scripts into a lazy `bundle-settings.js`; hash each bundle independently in `server.py`. | **Medium–High Scaling** | 1–2 days | `server.py`, `static/palettes.css`, `static/js/theme-boot.js`, `static/js/settings-page.js`, `static/app.js` |
| **2.7** | **Unified SSE (`/api/events`) or Cross-Tab Poller Coordinator & Streaming Exports:** Replace the 6 `20 s` pollers with a single SSE stream (or `BroadcastChannel` leader-elected poller) to eliminate multi-tab stampedes; move `audit_trail_export` and `usage_cost_export` to authenticated `GET` `StreamingResponse` endpoints. | **High Fleet Scaling** | 2–3 days | `server.py`, `hubweb/audit_web.py`, `hubweb/mcp_usage.py`, `static/js/{agents-now,task-inbox,prompt-handoffs,routines,offsite,audit}.js` |

### Phase 3 — Polish, Mobile Ergonomics & WCAG 2.2 AA Hardening (3–5 Days)

| # | Improvement | Impact | Est. Effort | Touched Files |
|---|---|---|---|---|
| **3.1** | **Mobile & Tablet Responsive Navigation Polish:** Add horizontal scroll-fade/chevron indicators on `.nav-list` and `.subnav`; raise subnav wrap breakpoint (`>=900px`) or render a compact `<select>`/drawer switcher for Settings' 9 tabs on mobile so sticky chrome stays `<=110px`. | **Medium UX** | 1 day | `static/style.css`, `static/settings-menu.css`, `static/js/settings-page.js` |
| **3.2** | **Touch Targets (`>=44px` Coarse Pointer / `>=24px` WCAG 2.2 AA):** Enforce `min-height: 44px` on mobile/coarse-pointer buttons, tabs, and chips; wrap checkboxes in `36–44px` clickable `<label>` rows with `20×20px` boxes; pad `.link-button` to `>=24px`. | **Medium A11y** | 1 day | `static/style.css`, `static/settings-menu.css`, `static/ui/ui.css` |
| **3.3** | **Complete ARIA, Heading Hierarchy & Secondary-Page Consistency:** Add `aria-label` to `connections.js:184`, `aria-controls` to `viewTabs()`, proper list semantics in `agents-now.js:19,80`; restore visible `<h1>` on `detail-view` and fix `h1 → h3/h4` skips; add `.skip-link` to `login-setup.html`, `alerts.html`, `me.html`, `a:focus-visible` to `oauth_page.py:16`, and shared `wireDialog()` for dynamic dialogs. | **Medium A11y** | 1 day | `static/index.html`, `static/js/{base,connections,settings-page,agents-now,search-all}.js`, `static/ui/{glance,command-palette}.js`, `static/{login-setup,alerts,me}.html`, `hubweb/oauth_page.py` |

---

## Verification Note

- **Evaluated snapshot:** `ai-workspace-hub-6e1994`, **rev 320** (`/tmp/ai-hub-audit`).
- **Read-only integrity verified:** All **510 / 510** tracked files in `/tmp/ai-hub-audit/.aihub/state.json` verified unmodified by SHA-256 checksum (`0` modified, `0` deleted); no files in `/tmp/ai-hub-audit`, `/home/eg/Projects/ai-hub-latest`, or production were altered.
- **Test hygiene:** All live browser usability and 10×–50× stress tests executed exclusively against disposable `127.0.0.1` server instances with temporary `AI_DATA` directories that were shut down and removed upon completion.
- **Line-citation audit:** Key `file:line` references, CSS selectors, `confirm()`/`prompt()` counts (`73` / `15` across `static/**/*.js`), bundle definitions (`server.py:146-215`), and live CDP benchmark numbers were independently spot-checked against the rev 320 source tree before finalizing this report.
