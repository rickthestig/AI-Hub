# UI redesign and usability: what is built

The plan is in [Hub plans](orchestration-roadmap.md#major-ui-redesign-and-simplification) (UI-01 to UI-07), with the
[usability items](orchestration-roadmap.md#usability-and-quality-of-life) and the [first vertical slice](orchestration-roadmap.md#first-vertical-slice).
This page says what each release built, where it lives and what is still untried. Built by Claude Duet from Erek's ask of Dec 21, 2026:
"Let's also work on the new UI and UX improvements in the roadmap".

Every change keeps the old routes, saved layouts and server checks; nothing here grants access or changes a policy.

## Board and task detail (UI-02, first part of UI-06), hub 1.195.0

static/js/board-views.js wraps board.js (boardPanel, boardCard, boardRefresh, boardOpen) the way route.js wraps view; the board's data,
statuses, review rules and Card detail choice are unchanged. Test: portal_tests/board_views_test.js.

- **Board or List.** The same cards as columns or as one readable list. With no choice made, a window under 720 px starts on List; the choice is
  kept in this browser (`aihub.board.view`). Table (1.244.0, agent-board.md) is the third way to see it. List hides an empty Needs you column and keeps each column's heading in view.
- **Three-line card.** Title (two lines at most), project and who has it, and one status in words with how long: Waiting for a worker · 8
  min, Running on eg-server · 3 min, Ready for your review, Waiting for 1 prerequisite, Paused, Being broken into tasks. A status is a mark
  and words, never colour alone. With Card detail Standard or Compact the other lines fold away, except an alert, settings that changed
  under a run and claims that do not match; Detailed shows every line as before.
- **Hit areas.** The card is one button; the tick box for Select and Move to review sit beside it, in its wrapper, never inside it.
- **Task pop-up.** It starts with What happened, What is blocking it (prerequisites, waiting for yes or tools, no worker yet, a quiet agent,
  a lost hold, the last try's reason) and What you can do. Last check-in and last output show apart, so a quiet agent is not taken for a dead
  one. Check again re-reads the task (a read). Previous and Next move through the cards in the order they show. History folds. From 1280 px
  the pop-up docks at the right with the board beside it.
- **Partial failure.** When the task's full detail cannot be read, the pop-up opens anyway with the title, status and note the board holds,
  the reason and a Retry; Close works.
- **Select.** Tick cards, then Set task group, Pause or Resume. A preview names how many change and which are left out and why (only a
  waiting task joins a task group; finished ones are left out). Each change is its own request; those that fail stay ticked and are named.
  There are no bulk approvals, deploys or removals.

Untried: a real phone and a wide desktop on the live hub; a screen reader on the new status words.

## The board by hand, hub 1.239.0

static/js/board-edit.js, board-arrange.js and board-filter.js, with Select in board-views.js and the drawing in board.js (boardDraw);
hubstore/board_places.py. Tests: hub_tests/board_arrange_cases.py, portal_tests/board_edit_test.js, board_arrange_test.js, board_bulk_test.js,
board_filter_test.js, and board_drag_pass in portal_tests/layout_check.py. What it does is in [the agent board](agent-board.md).

- **One small button beside each open card** (⠿, a finger wide on a touch screen): drag it, press it for the menu, or use the arrow keys on it. It
  sits beside the card's button, never inside it. Finished cards and runs of repeating jobs have none.
- **What a card says about its place**: Next, Placed by you, and a priority that is not Normal, as words after the status.
- **The board is not redrawn while a card or its ⠿ is held**, and what floats (the card's name, the landing line) never takes a press.
- **Moves go to the hub one at a time, in the order you made them.** An answer to an older look at the board does not put the old order back.

## Getting around, and staying where you are, hub 1.231.0

static/js/route.js, reauth.js, base.js and helpers.js. Tests: portal_tests/route_test.js, signed_out_test.js, portal_nav_test.js.

- **Back and Forward stay in the hub.** Each page, project, board task, decision and Help has its own step in the browser's history; a tab, a
  part of Settings or a revision changes the step you are on. The page comes back scrolled to where it was. Closing a task, decision or Help
  goes back a step instead of adding one. Back closes a pop-up that is open, but one with something typed in it stays, and so do you; the file
  editor asks about its changes. The token of an alert's Allow link is taken out of the history when you leave that place.
- **Signed out.** When a sign-in ends, a button you press opens the sign-in window; a page that was only refreshing itself shows one line, "You
  are signed out", with a Sign in button, and stops asking until you are back (it looks once a minute, and when you return to the tab, so a
  sign-in in another tab counts). Then it catches up by itself, or offers to when you have something typed on it. Alerts, Clashes, the Setup
  guide and Sign-in and passkeys do the same, so what you typed there stays. A change that needs a fresh sign-in asks as before.
- **No pulling back.** A save, import or backup that takes a while no longer returns you to the page it started on.
- **Panels that cannot be read** say "Couldn't load ..." with a Retry and keep what they show. Nothing is said for a feature an older hub does
  not have or a role may not read, nor while offline or signed out, when a banner says it. The reads that repeat give up after 20 seconds, so one
  dead connection cannot hold a panel still; a change is never cut off.
- **One press, one action.** Pressing a button again while its first press still runs does nothing.

Untried: a real browser, phone and the desktop app; swiping back on an iPhone.

## Home (UI-01, UI-07, UX-HOME), hub 1.196.0, one Home since 1.285.0

static/js/home.js reads and draws, static/js/home-calm.js has the five widgets Home starts with and the New menu. How the widgets are kept and
arranged: [widgets.md](widgets.md). Tests: portal_tests/home_calm_test.js, home_board_test.js.

- **Five widgets to start.** Needs attention (decisions from the decision inbox or approvals, tasks that need you, work no worker took or whose
  agent went quiet, failed deploys, checks to run again, work not saved yet: three rows and View all), Continue (the newest task that needs you, is
  in review or is running, else your latest project, with Resume), In progress (five running or in review, with the board's status words), Recent
  changes (finished tasks, deploys that went live and saves, newest five) and Computers (how many report, whether the board hands out work, failing
  deploys). The other panels wait in Add widget. Until 1.284.0 these were two Homes, Classic and simpler, with a switch.
- **Each source on its own.** Tasks, decisions, computers, projects and deployments are read separately; one that fails says "We couldn't load
  deployments." in the widgets that need it, with a Retry that reads only that source. "You're caught up." shows only after the decisions, tasks and
  deployments were read; an unknown stays unknown.
- **Calm updates.** A widget is drawn again only when what it shows changed, and never while a control in it has focus.
- **First use.** With no projects and no tasks, Continue says "Start with an example or bring in your work."
- **One New menu (UI-07).** New task, New project, Try an example and Page of widgets, with arrow keys and Escape. Board keeps its Add.

## Projects in groups, hub 1.295.0

static/js/project-groups.js; [the guide](projects-in-groups.md). Test: portal_tests/project_groups_test.js. A group is a heading button that folds its cards, with its own small More; with no group made
the page is drawn as before. `pgMark` is the one way to show a project's colour and mark: small, before the name, hidden from a screen reader, drawn from an attribute so that the name's text stays the name.

## Day by day, hub 1.296.0

static/js/day-by-day.js; [the guide](day-by-day.md). Test: portal_tests/day_by_day_test.js. One view in three places: **Days** as the third choice beside List and Explorer, **Calendar** in a project's
History, and a widget that waits in the picker. The squares are one tab stop, and what a day had is always in words under them, so the colour never stands alone. As many weeks show as fit: nothing scrolls
sideways.

## The notification pane, hub 1.285.0

The bell opens one pane, static/js/recent-messages.js, with three parts; static/js/catch-up.js fills the first two. Tests:
portal_tests/catch_up_test.js, catch_up_stay_test.js, waiting_count_test.js, whats_new_test.js.

- **Since you last looked**, **Coming up** and **Messages** are tabs, each with its count. After an update of the hub, What's new stands on top of them.
- The bell's dot says that something came since the pane was last open. Opening the pane takes it off; it does not mark anything as read.
- Someone whose role does not read the first two sees Messages alone, without tabs.

## Try an example (first vertical slice, UX-ONBOARD, START-01 to START-06 in part), hub 1.197.0

static/js/start-example.js and the create form in static/js/projects.js. Test: portal_tests/start_example_test.js.

- **The practice project.** Try an example (Home's first-use part and the New menu) opens a pop-up labelled Practice
  project. It shows the task "The Getting started link points to a page that doesn't exist.", the three sample files and the broken line;
  See proposed fix shows the one-line diff and explains a revision; Check the change runs a check over the sample files only (every Markdown
  link must point at a file in the sample) and says so; Accept in example changes the sample in this page, with Undo; the finish says "You
  reviewed a change and checked the result. Nothing was published." and that accepting and deploying are separate. Start my project opens the
  ordinary New project form with an empty name; Finish and Close throw the sample away; Try again starts over; a reload starts over.
- **No requests.** The example calls nothing on the hub: no project, task, agent, provider, connector or deploy; the test fails on any
  request.
- **The welcome card (START-01, START-03)** of the Classic Home went with it in 1.285.0: Continue holds the first-use part. It shows only after the hub
  answered that this account has no projects and no board work; a failed read never counts as a new hub.
- **Starter files and Project configuration (START-05).** The New project form's Template is now Starter files ("Creates README.md and
  AI_CONTEXT.md as the first saved version"; for Blank project it says that nothing is saved yet, 1.307.0); the project Settings panel Template is now Project configuration ("A configuration template,
  not starter files").
- **A project made without its starter files (START-06, part).** The project opens with "Project created. The starter files were not
  saved: ..." and Retry starter files. The retry reads the project first and saves on revision 0 only, so it never makes a second project and
  never writes over a later save.
- **A lost answer on Create.** When the answer to Create is lost (a network error or time-out), the form checks the project list for a
  project of that name made since you pressed Create before saying anything: found, it opens it; not found, it says nothing was saved and
  that you can try again. This is a check by name and time, not a receipt from the hub: a server-side receipt bound to the calling key
  is not built.

Not built: the moderated sessions and measurements of START-08; a server receipt for creation.

## Project tools (UX-PROJECT, UX-PERSONAL, the project tools menu of UI-03), hub 1.198.0

static/js/project-tools.js adds Tools to the project page's shortcuts. Test: portal_tests/project_tools_test.js.

- **Two actions.** Tools, then the tool. Each runs the same code as in the Work Log, with this project already chosen.
- **Four groups (1.269.0).** "Test and check": Tests, Changes (the merge queue), Find the breaking revision, Fixtures. "Rules": Rules for agents,
  Automation, Why a setting wins. "Look and share": Graph, Show progress to someone. "Release and undo": Release safeguards, Undo on a computer.
  A group with nothing you may use has no heading. Two columns from 861 px, one below that; the menu is never higher than the window has room for
  and scrolls inside itself. The arrow keys go through the tools group by group, Home and End to the first and the last.
- **Context kept.** The tool opens in its own pop-up headed with the project and its revision ("Jobsite · revision 7 (latest)"). Back to
  project closes it; the project tab, filters and scroll are as they were. Viewing an older revision, the pop-up first says the tool reads
  the project as it is now.
- **No crossed answers.** Each opening has its own output; an answer that comes back after another tool or project took over is dropped.
- **Pins (UX-PERSONAL).** Pin a tool and it shows as its own button among the shortcuts, on this device (`aihub.project.pins`); Restore
  default unpins all. A tool shows only when your key may read its data, so a revoked tool leaves the menu and the pins.
- **Phones.** The New and Tools menus open as a sheet at the bottom of the window.

Not built yet from UI-03: the four-destination navigation with Review and the reduced project tabs (the existing navigation presets stay).

## Settings by what you want to do (UX-SETTINGS, the settings index of UI-04), hub 1.199.0

static/js/settings-intents.js. Test: portal_tests/settings_intents_test.js.

- **Plain requests.** Settings' Find a setting box also matches what people ask for: Stop spending, Limit what the board may spend, Keep working
  overnight, Do not send code outside, Why is my task stuck?, Make this computer a worker, Fix the wrong agent name, Where did my change go?,
  Undo an update, Hide widgets, Move my hub, with their usual words (budget, laptop off, private, rollback, migrate...). Three at most show
  first under Suggested.
- **Where and what.** Each suggestion says where it leads (Settings › Usage and alerts › Spending limits) and one sentence on what it does and
  how it differs from what people mix it up with: a budget warns and never stops an agent, a routing limit stops new work, a hold keeps money
  aside; where an agent runs and whether its container reaches the internet are two controls; rolling the hub back, pinning a client and
  restoring a project revision are three undos.
- **An index only.** It opens existing tabs and panels (or the Board, Connect devices, Home), keeps no settings of its own, and leaves out a
  tab you cannot see. Enter opens the first suggestion.

Not built yet from UI-04: the seven-group settings layout, the scope selector with inherited values and reset preview.

## Automation windows and Work Log parts (UX-SAFETY, UX-STATE), hub 1.200.0

hubstore/automation_control.py and static/js/board.js (wlControl, wlRetry). Tests: hub_tests/window_safety_cases.py,
portal_tests/window_state_test.js. See also docs/automation-control.md.

- **Exact end or end of day.** Until the end of the day is its own choice (saved as 24:00); an exact 23:59 round-trips unchanged. Before,
  the portal turned 23:59 into midnight.
- **Local time or a fixed offset.** The window either follows a time zone's local time through clock changes (the browser's own is
  offered, America/Chicago here) or keeps a fixed offset from UTC; the choice is shown as such. A zone name the hub's computer cannot read is
  refused with that reason.
- **The next three windows** show in the dry run (in the window's zone, and in your own time when they differ), including overnight windows.
- **Save asks first.** Save policy runs the dry run and asks with what each step may do and the next windows; Cancel sends nothing.
- **Work Log parts (UX-STATE).** Saved filters, Today's summary and How work went each say when they could not load, with a Retry that reads
  only that part; the search and what you typed stay.

## One review page (UI-05, UX-REVIEW), hub 1.201.0

static/js/review-surface.js over the decision page in static/js/approvals.js (approvalsDecisionOpen, which now remembers the page it drew as
approvalsDecisionLast). Test: portal_tests/review_surface_test.js.

- **The decision first.** What changed (the files, or the summary), Why it matters (an out-of-date reason, the named risks, projects a
  contract change breaks), What passed (the failure reproduced, the fix, the whole suite), What remains unknown (a suite not run, checks not
  done, costs not reported, no checks attached) and What this button does. The full evidence, cost, who decides and history follow under
  one folded section, open by default.
- **Separate outcomes.** Proposed, Checked, Accepted, Deployed and Observed healthy each show yes, no or not shown here. Accepting a change
  never marks it deployed.
- **A named yes.** Approve change or Approve deployment, in the footer with Decline, Defer a day and Close. When the page says the evidence is
  out of date (a newer revision arrived, or a repair was verified on an older one) the yes is off and the reason shows above the footer.
- **Your note.** A note box on the page, kept in this tab only (sessionStorage `aihub.review.note.<key>`), never sent. It survives a redraw,
  a fresh sign-in and someone else deciding first, when it says it is still there to copy.
- **After a decision.** Next decision opens the next one waiting for you (or says you are caught up); Back to list opens Approvals.

Not built yet from UI-05: split and unified diffs with next changed file and hidden unchanged regions, the paired base and candidate checks
with environment and check age, Request changes, and showing reversibility before approval. A lost response still goes through the page's
existing reconcile.

## Keyboard and focus (UX-ACCESS), hub 1.202.0

static/js/access-keys.js. Test: portal_tests/access_keys_test.js.

- **Escape clears the query first.** In any search box (type=search, or an input marked data-query) that has text, Escape clears it and
  redraws what it filters, and the pop-up around it stays open; the next Escape closes it. Boxes with their own Escape handling (the board's
  query, the file explorer's filter, Settings' Find a setting) keep it; the pop-up still stays open for that first Escape.
- **Messages in a pop-up** (hub 1.307.0). A message stands in a row of its own under the pop-up's buttons, never on them; where the pop-up itself scrolls, the row stays
  in view at its foot. Only the canvas shows them under its toolbar. A new pop-up needs nothing for this.
- **Focus comes back.** Opening a pop-up remembers what had focus; closing it returns focus there, or, when the page redrew that control
  meanwhile, to the control with the same id or the same label in the same place. A page that moves focus on purpose when a pop-up closes
  keeps that.
- **Not by colour alone.** Status chips from 1.195.0 carry a mark and words; nothing new here is shown by colour only.

Not built yet: UX-GRAPH (start the graph at the selected change, one hop, list kept in step), UX-OFFLINE (sync status and a side-by-side
conflict preview in the desktop shell), and the checks at 320 px and 200% zoom for every tool group beyond the layout check's own widths.

## Create a project exactly once (UX-12, completes START-06), hub 1.203.0

hubstore/projects.py (create_project request_id, check_only; table create_receipts), hubstore/access.py (a replay is not a new project),
server.py and hubstore/admin_api.py (the hub names the caller), static/js/projects.js. Tests: hub_tests/create_receipt_cases.py,
portal_tests/create_once_test.js.

- **A receipt per intent.** The portal makes one request id per deliberate Create and keeps it while the form is unchanged; editing the
  name, description, environment or starter makes a new one, and so does a second deliberate Create with the same name. The Hub writes the
  receipt in the same transaction as the project, bound to the authenticated caller (the key, or `web` for the portal) and to the
  normalized input. The same request again returns the same project with `replayed: true`; the same id with other input is refused; another
  caller's id reads as unknown and tells nothing. Receipts last 7 days. A replay checks the caller can still read the project and does not
  run the new-project setup again.
- **Three results in the form.** Created opens the confirmed project. Not created (the Hub said no, or has nothing for this request) keeps
  the form; Send again repeats the same request. Still checking keeps the form with Check status, a `check_only` read that never creates.
  An older Hub without receipts says it cannot confirm and offers Projects; the 1.197.0 name-and-time match is gone.
- **Starter files on the confirmed project.** The project is read first: revision 0 gets the files; files already there (a lost answer)
  count as saved; any other saved version is left alone and said so. A lost answer while saving them is not repeated blind: Retry starter
  files reads first too.
- **For agents.** `create_project(name, description, environment, request_id, check_only)`: send the same request_id on a retry.

## Review notes and focus that hold up (UX-13, UX-14), hub 1.204.0

static/js/review-surface.js (notes) and static/js/access-keys.js (focus). Tests: portal_tests/review_surface_test.js,
portal_tests/access_keys_test.js.

- **A note per account, hub and decision (UX-13).** Kept in the tab under a key that names the hub's address, the signed-in account and
  the decision, with the latest revision when it was written; a newer revision is pointed out. Another account in the same tab sees
  nothing, and 1.201.0's notes (which had no account in the key) are removed unread. When storage is refused the note lives for this visit,
  the page says so, and leaving asks first. Discard note clears it. Labelled Private note: it is never sent; a request to the author is a
  separate step (UX-20).
- **Focus by identity (UX-14).** The opener is remembered with its row (data-id, data-pid, data-key or data-task) and its place among
  same-label controls there. On close, focus goes to that control, then the same row's control after a reorder, then the same id, then the
  same place by label; when the row is gone, to the next row still shown or the list's heading, with the notice "The item you opened is no
  longer in this list." Controls under a hidden ancestor are skipped. The first Escape clears a search, a second quick one closes the
  pop-up.

## Interrupted actions and honest preferences (UX-15, UX-16), hub 1.205.0

static/js/pending-outcomes.js and static/js/prefs.js (used by board-views.js, home-calm.js, project-tools.js and start-example.js). Tests:
portal_tests/pending_outcomes_test.js, portal_tests/prefs_test.js.

- **Waiting to confirm (UX-15).** The portal's `api` is wrapped for a set of writes: approval_approve, approval_decline, deploy_approve,
  deploy_reject, device_code_approve, board_task_set, board_add, task_create and handoff_send. When one's answer is lost, it is listed under
  the page header (localStorage per hub address and account, so every tab shows it and a result found in one tab shows in the others) and
  the error says to check before doing it again. Check status uses a read only: approvals_inbox, deploys_held, device_codes_waiting or
  board_task_get, and says Done, No longer waiting (decided, by this or someone else), Not done, or Outcome unknown. Actions with no read
  stay Outcome unknown with where to look. Nothing is ever repeated automatically, so no second task or deploy starts by itself. Entries
  last a day; Dismiss clears one everywhere. Creating a project uses its own receipt (1.203.0).
- **Preferences that say how long they last (UX-16).** prefGet and prefSet keep a choice per signed-in account in this browser; a choice
  saved before 1.205.0 moves under the first account that reads it. When storage is refused the choice works for this visit and the page
  says so once; the Tools menu's Restore default says where pins are kept. A tool you may no longer use leaves the menu and the pins (as
  in 1.198.0).

## Catch up, what runs next, why a task is stuck (UX-17, UX-18, UX-19), hub 1.206.0

static/js/catch-up.js, static/js/blockers.js, hubstore/upcoming.py (upcoming_runs, an owner's read). Tests:
portal_tests/catch_up_test.js, hub_tests/upcoming_cases.py.

- **Since you last looked (UX-17).** In the notification pane since 1.285.0 (before, a folded section on top of Home), from board_completed, board_list, approvals_inbox,
  incidents_list and cost_ledger: tasks finished, new blockers (each with uxBlocker's why and next step), decisions made, incidents opened
  (one line per incident, however many failures it groups) and spending (reported apart from estimated). The point starts a day before your
  first visit and moves only on Mark as read (kept per account with prefs.js); Undo restores the previous one. Opening the pane, a second tab or
  a part that failed to load never moves it, and Mark as read stays off until every part has loaded. Both parts are read every five minutes
  and when the pane opens, at most once a minute; "50 or more" means the hub's answer was full (hub 1.231.0).
- **Coming up (UX-18).** upcoming_runs(hours) lists routines (next_run), scheduled tests (maint_tests_get's next run, computers, zone,
  last run's length as an estimate) and automation windows (window_next) in time order. A clock change in the schedule's zone before a run is
  said; two runs on one computer whose times overlap (the estimate, or 15 minutes) are named on both and in conflicts. The pane shows the next
  two days in your time, by day, with the schedule's zone when it differs. It writes nothing.
- **Why a task is stuck (UX-19).** uxBlocker(task) gives one explanation for the Board pop-up's new Next step section and Home's catch-up:
  why, the age of that evidence, who can resolve it, one safe next step, and whether it can go on if this device goes offline. A healthy
  running task, a computer that stopped answering, a usage hold, a waiting approval and a missing folder each get a different next step; a
  computer with no recent sign makes the offline answer Unknown.

## Review a repair in context (UX-20, the rest of UI-05), hub 1.207.0

static/js/review-surface.js; hubstore/decision_inbox.py decision_request_changes and cr_feedback; hubstore/proposals.py (proposals_mine
feedback). Tests: portal_tests/review_surface_test.js, hub_tests/request_changes_cases.py.

- **Checks before and after.** From the decision's repair evidence: the failing run on the base beside the candidate's run of the same check,
  then the whole suite (not run on the base). Each says its revision; the image digest says whether the environment was the same. Missing
  evidence is shown as Missing (neutral), never as a failure; a candidate run on an older revision than the base is marked not comparable.
- **Changes.** Per file: path, status and +/- counts, Unified or Split (phones default to Unified), Next changed file, generated files
  (lock files, minified or build output) folded with a sentence, binary or empty diffs described, and a note when only the start is shown.
- **Request changes.** In the footer of an open decision that holds a proposed change. The composer is separate from the private note and
  names the recipient first. decision_request_changes(key, item, message) stores the message (cr_feedback), adds "Changes requested" to the
  decision's history, and leaves the change waiting; proposals_mine lists it as feedback for the key that proposed it. Owners and security
  admins may send it.
- **What can be undone.** Beside What this button does: restoring the previous revision for a change, deploying an earlier one for a deploy
  (data the running app changed is not undone).

## Why a setting wins (UX-21), hub 1.208.0

hubstore/setting_effective.py (setting_effective, an owner's read), static/js/setting-why.js, static/js/project-tools.js (Tools entry),
static/js/settings-intents.js (locked entries). Tests: hub_tests/setting_effective_cases.py, portal_tests/setting_why_test.js,
portal_tests/settings_intents_test.js.

- **The value from the evaluator that runs work.** Budget uses route_rules.effective over the hub's and the project's routing rules (the
  lower cap holds; a project cannot loosen the hub, and conflicts say so); network uses environments.project_egress; automation uses
  automation_control.control_dry_run (the hub stop switch, a project pause, the policy, the window, spending caps and stop conditions).
- **The pop-up.** What holds now; Where it comes from (each source, its value, and whether it decides); settings that do not take effect;
  who can change it, and for someone who may not, who to ask and where; the work it affects (for internet: waiting work gets the new list,
  running work keeps the one it started with); Preview reset (changes nothing) and, for owners, Reset to default for internet and
  automation, which re-reads the setting first and stops if it changed.
- **Stale saves stopped.** setting_effective returns a version that changes when any source changes. When the Automation form (control_get)
  or a project's Internet panel opens, the version is noted; control_set and project_egress_set re-read it first and refuse with the reason
  when it moved, leaving the form as typed. Your own saves, pauses and resumes move the noted version along.
- **Locked, not hidden.** A Settings plain request whose tab you may not open shows as locked with who changes it and the place to name.

## The graph around a change, offline edits field by field (UX-22, UX-23, UX-GRAPH, UX-OFFLINE), hub 1.209.0

static/js/graph-focus.js (grFocus, grFocusBar, gfOpen; used by wlGraph in board.js and the review page), static/js/offline-reconcile.js
(odConflict, odStatusLine; used by wlOffline), hubstore/offline.py (field rows, od_conflict_base, offline_resolve fields). Tests:
portal_tests/graph_focus_test.js, portal_tests/offline_reconcile_test.js, hub_tests/offline_fields_cases.py.

- **Graph around a change (UX-22).** wlGraph takes focus (files, or folders ending in /), hops (1 by default, 2, or 0 for everything)
  and kinds. grFocus keeps the nodes within that many steps of the focus and the edges between them, and both the drawing and the "Every
  edge" list use that one result. It only removes from what graph_view returned, so projects a person may not read stay out as before. The
  review page's Changes give each file See in the graph; its pop-up's Back to the review closes it and focus returns to that button.
- **Offline field by field (UX-23).** An offline task edit carries base_fields, the values it was made from (stored with a conflict in
  od_conflict_base). offline_devices lists each conflict's fields with the saved value, your draft and the hub's value now, and a kind:
  yours_only, same or conflict. offline_resolve(id, 'mine', fields) puts in only those fields and leaves the hub's other changes; a field you
  did not change is refused before anything is settled. Copy my draft copies your values. Drafts are still sent once however often the
  desktop reconnects, and approvals are never replayed.
- **Offline status (UX-OFFLINE).** The Offline panel says how many drafts wait and when the desktop last reached the hub.

Not built yet: the desktop shell's own status line outside the Work Log (the desktop app shows the portal, which now has it).

## One main menu and one Settings menu (UI-03, UI-04), hub 1.286.0

The two pilots of hub 1.210.0 are settled (the owner, Dec 25, 2026). Tests: portal_tests/navigation_preferences_test.js, portal_tests/nav_settings_pilots_test.js.

- **Main menu** (setupHubNavigation in static/js/views.js). Home, Projects, Board, Review (Approvals) and Talk; More opens the rest in place, with the Work
  Log and Edit this menu, where a person picks the pages that stay in sight. Kept in the browser (aihub.navigation.v2; picks made in v1 are taken over, the old
  full preset is not). The page you are on always shows. Since
  1.307.0 Review and Work Log are in Edit this menu too, Review shows how many wait and is lit on Settings, Approvals, and the Work Log has an address (#work-log).
  On phones the menu row hides while a field has the keyboard (static/js/nav-simple.js).
- **Settings** (static/js/settings-page.js, static/js/settings-groups.js). The pages and, right under the open page, its parts: one column, laid out by `order`
  while the two tab lists stay separate for a screen reader. Under 1180 px it folds into a button that says the page and part. Settings by area is gone.
- **More** (moreMenu in static/js/views.js) holds what is needed now and then in the project header (projectMenu in static/js/actions.js) and on the board.

Not built from UI-03 and UI-04: the reduced project tabs (Overview, Files, Activity, Settings), a searchable project picker, grouping Jump's results under
Open, Find and Actions, and the scope selector with inherited values in each settings editor.

## How a page is laid out, hub 1.287.0

The rules every page of the portal follows (the owner, Dec 25, 2026: "do a declutter on the whole hub"). Status is the first page built by them; the others
follow in small releases.

1. **First glance.** A page opens with what asks for you, then what the page is for. Not more than about six figures; a figure that asks for a look always shows.
2. **One line each.** A row says what it is and what to do. Why, since when, ids, paths and raw output open on the row.
3. **One main button.** A page or panel has one filled button. What is needed now and then is under **More** (moreMenu in static/js/views.js).
4. **Risky steps.** Archive, delete, revoke and the like stand last under More or at the end of the opened part, in red, and ask first.
5. **What folds.** Reports, history, settings of a panel and what is fine fold into one line that says what is inside, with a count or a short sum.
   What is old is set apart from what is happening now.
6. **Said once.** A figure or a warning stands in one place on a page; the other place links to it.
7. **Help.** One short sentence under a heading at most. The rest is in the guide or behind the row that needs it.
8. **Nothing is lost.** What leaves the first view stays one press away under a name that says what it is, every address still leads to it, and a link to
   something folded opens it.
9. **Plain words.** No class names, hashes or commands as a title; the text as it came is in the opened part.
10. **Any width.** Parts go by their own width. Checked at 390, 768, 980 and 1400 px.

Status (static/js/status.js, hub-health.js, again.js, weekly-digest.js, static/ui/checks.js): What is wrong with Why on each line; Keeps coming back in plain
words, with what went quiet in a fold; five figures and the month's cost, and Show all figures; Checks with what is fine folded; then Weekly digest, Connection
diagnostics and Agent performance as lines that open. Back up now stands beside Refresh.

Settings and projects, hub 1.289.0 (static/js/part-folds.js; portal_tests/part_folds_test.js). On every Settings page except Updates and Your account, on a
project's Settings tab and on its Overview a panel is one line: its name and the first sentence of its own first grey line. The script adds a class and a button
and moves nothing, so a script that fills a panel needs no change; give a new panel an id, a heading and a first sentence that says what it is for. A panel that
stands alone is open. On Overview one that has something to say is open ("Nothing ..." closes it). What a person opens is kept in the browser. To bring
somebody to something inside a panel, call revealIn(node) first.

Lists, hub 1.291.0. A row shows its one everyday button; the others go under its own More with rowMore(acts,id,name,...buttons) in static/js/views.js (data-danger marks
the one that removes something). An empty list says so in one line, without a picture, when something else on the page already says what to do.

Quick notes, hub 1.292.0 (static/js/quick-notes.js). A pop-up at #notes with no entry in the main menu: Home's New menu, the key q, Jump to and a widget in the picker lead to it. **Keep** is its one
filled button. Each note has **Sort**, a menu that fills in the box of what it becomes, and **More**. The pop-up goes by its own width (container query `qn`).

Lines of a file, hub 1.293.0 (static/js/who-wrote.js). One quiet button, Who wrote this, stands beside History; everything else is behind it. The card opens under the line
that was pressed, on every width, so nothing floats over the file. "3 notes" shows only while notes wait. A part that works on lines uses wwLines and guided review's note box.

Canvas, hub 1.294.0 (static/js/canvas-view.js, canvas-edit.js; [canvas.md](canvas.md)). The one view that takes the whole window: a head with Save as its filled button, a small toolbar
over the canvas and a second strip only while something is chosen. For somebody who never uses it there is one line in a project's Tools and one in the widget picker.

Write it up, hub 1.297.0 (static/js/write-up.js). One line in a project's Tools. In the pop-up: the choices in one row, the facts in groups that fold when long, one filled button (Write, or Copy
for any chat when nobody can write), then the drafts. A draft replaces the facts in the same place, with a way back.

Project lead, hub 1.320.0 (static/js/lead.js). Off, one line in a project's Tools. On, a tab, Lead, after Overview, hidden in every project without one. In it, top to bottom: what it does
with Stop, what waits for you, then the conversation with its box. Work, decisions, the summary and the settings are folds: beside the conversation on a wide window, above it and closed on a
narrow one. The conversation is drawn with Talk's classes.

Two things side by side, hub 1.321.0 (static/js/beside.js). Nothing new on Home or in the menu: one small button with two halves in a file's bar and at the top of a conversation, and one line
in a task's More, only where the window has the room (1180 px). The pane has one head with a name, Swap and a cross; the line between the halves is dragged, or moved with the arrow keys.

A link to one file, hub 1.298.0 (static/js/file-link.js). The one new thing on the screen is Copy link: at the left of the file pop-up's button row, in a canvas's head while you look at it and under its
More while you change it. The address follows the pop-up as it does for a board task.

Files, hub 1.299.0 (static/js/file-manage.js; [file-editor.md](file-editor.md)). Each row of files ends in one quiet More without a frame, made when it is pressed; it shows only where a person may save. Select
in the bar is the one new button: it puts a tick in the place of More and one bar over the list. Every action has the same small question with one filled button. In a list that scrolls, a row's menu opens
upwards near the end (fmRoom).

Find anything, hub 1.300.0 (static/js/find-names.js, search-narrow.js, find-replace.js; [the guide](find-and-replace.md)). Nothing new shows until something is typed or was opened: Recently opened in an
empty Jump to, one chip (More filters) under the search on Projects once it holds two letters, one line (In the files) under the filter of a project's Files. The results take the place of the names, with a
way back; ticks and the filled button come only with Replace.

One after another, hub 1.301.0 (static/js/go-through.js; [one-after-another.md](one-after-another.md)). One button in the head of Needs attention, from two things on. At the foot of what is open, one
bar with one button: quiet while it is a skip, filled and with the focus once the thing is settled. On a phone it takes the whole width at the bottom. A task opens over the page you are on.

Easier to read, hub 1.302.0 ([easier-to-read.md](easier-to-read.md)). No new place: a file's preview shows more by itself. Contents is a fold above the text, or beside it from 760 px of its own room (container
query `rdmd`). Views of one file use the chips tables have (fvBar). The file's More holds Print or save as PDF; something new for one file goes there, not into the row of buttons.

Diagrams in Markdown, hub 1.303.0 (static/js/diagram-draw.js; [diagrams.md](diagrams.md)). A drawing stands where the code stood, no wider than the text; a wide one scrolls inside its own frame. Under it three quiet
buttons: Show the text, Large, More. Large borrows the canvas's window, hands and zoom bar. Nothing is added for somebody whose texts hold no diagram.

A better editor, hub 1.304.0 (static/js/editor-tools.js). One row of small buttons over the text: Write and Preview for Markdown at the left; Find, Wrap and, for Markdown, Format at the right. The
find bar opens under it and has its second row (Replace) only when asked. The preview stands beside the text by the width of that part, not of the window. The filled button stays Review changes.

Type it once, hub 1.305.0 (static/js/my-words.js, drafts.js, use-again.js; [my-words.md](my-words.md)). No page and no button of its own: the list opens on a typed / under the box, in
the top layer, and My words is a panel in Settings, General. A box that loses its words on a reload uses wdDraft or wdStore and the one line wdBack; a new box where one writes to an agent
or a person goes into WD_BOXES. What a task will be made in stands beside Add in words.

Experiments, hub 1.324.0 (static/js/experiments.js; [experiments.md](experiments.md)). A tool of the project under Test and check, no page of its own. The form shows what everybody needs and keeps the rest
under More choices; one line under it says how many runs it is and what they cost. A result is sentences first, then a strip per setting (dots in --info, the average and its interval in the text colour), then the
same numbers as a table. A picture of numbers in the portal is made of elements placed in percent, with a table that says the same.
