# Work items: what each one did and what it still needs

The full record of each row of the Work in progress table in AI_CONTEXT.md, as it stood on 2026-12-20 (revision 831) before the table
was cut to one line each (December 20 review, item 4). Newer detail is in docs/in-progress.md and each item's note in docs/pending/ or
docs/history.md. Keep an item here until what it still needs is done; then move it to docs/plan-archive.md.

## PLUGINS

Owner: Claude Duet. Latest version: 1.312.0.

Plugins that bring screens of their own, and two that come with the hub (Erek, Dec 26: "add 4 as a plugin, extending plugin functionality to be able to create
that, also adding a plugin API or reference so that others can more easily add to it, also make 3 a plugin").

- 1.310.0: Plugins with screens of their own, a reference for people who write them, and a starter (releases/1.310.0.md, pending/plugins-with-screens-2026-12-26.md, plugin-api.md).
- 1.311.0: The Research library, a plugin that comes with the hub (releases/1.311.0.md, pending/research-library-2026-12-26.md, research-library.md).
- 1.312.0: Point and fix, a plugin that comes with the hub; a preview of a project as it is now (releases/1.312.0.md, pending/point-and-fix-2026-12-26.md, point-and-fix.md).

What it still needs: a person's look in Firefox and Safari and on a phone; PostgreSQL; a plugin written by somebody else.

## CONDENSE

Owner: Claude Duet. Latest version: 1.312.4.

A condense step for the README refresh (Erek, Dec 26: "if it is longer than x versions without a condense it will trim parts down like feature lists, per version updates, etc"): releases/1.306.4.md, pending/readme-condense-2026-12-26.md, readme-refresh.md.

- Still needs: a person reads the condensed README (revision 1529 and after).

## DRIVE

Owner: Claude Duet. Latest version: 1.312.6.

A test drive of the whole hub in a real browser (Erek, Dec 26: "lets start with 2", the full test drive).

- 1.307.0: about fifty faults in files, the board, reviews, search, Status and Settings (releases/1.307.0.md, pending/test-drive-files-2026-12-26.md, pending/test-drive-board-2026-12-26.md, pending/test-drive-around-2026-12-26.md).
- 1.312.6: what the second look found (releases/1.312.6.md, pending/test-drive-two-r2board-2026-12-26.md, pending/test-drive-two-r2settings-2026-12-26.md).

What it still needs: a look at each fix on the live hub; what needs a fresh sign-in, a real agent, a phone or a second person.

## DAILY

Owner: Claude Duet. Latest version: 1.306.3.

New features for everyday use, the layout kept clean (Erek, Dec 25: "look for and start adding new features ... good features that improve the user experience and some really big features as well").

- 1.292.0: Quick notes (releases/1.292.0.md, pending/quick-notes-2026-12-25.md, quick-notes.md).
- 1.293.0: Who wrote each line of a file and why, a change asked for at the lines, boxes ticked in a Markdown preview (releases/1.293.0.md, pending/who-wrote-this-2026-12-25.md, who-wrote-this.md).
- 1.294.0: Canvas: a board of cards, files and tasks in a project, as an ordinary .canvas file (releases/1.294.0.md, pending/canvas-2026-12-25.md, canvas.md).
- 1.295.0: Projects in groups, with a colour and a mark (releases/1.295.0.md, pending/projects-in-groups-2026-12-25.md, projects-in-groups.md).
- 1.296.0: Day by day: what happened across the projects on a day or in a week (releases/1.296.0.md, pending/day-by-day-2026-12-25.md, day-by-day.md).
- 1.297.0: Write it up: a project's history as a CV line, a portfolio page, a status update, a handover or answers (releases/1.297.0.md, pending/write-it-up-2026-12-25.md, write-it-up.md).
- 1.298.0: A link to one file or canvas; a pin shows in the groups at once (releases/1.298.0.md, pending/file-links-2026-12-25.md, file-editor.md).
- 1.299.0: Files like on your own computer: rename, move, copy, remove, select several (releases/1.299.0.md, pending/file-manage-2026-12-25.md, file-editor.md).
- 1.300.0: Any file by its name, a search that narrows and is kept, replace in a whole project (releases/1.300.0.md, pending/find-and-replace-2026-12-25.md, find-and-replace.md).
- 1.301.0: Going through what waits, one after another; a task opens over the page you are on (releases/1.301.0.md, pending/one-after-another-2026-12-25.md, one-after-another.md).
- 1.302.0: Easier to read: contents, notes and formulas in Markdown, JSON and logs in parts, print, pictures before and after (releases/1.302.0.md, pending/easier-to-read-2026-12-25.md, easier-to-read.md).
- 1.303.0: Diagrams in Markdown, drawn by the hub itself (releases/1.303.0.md, pending/diagrams-2026-12-25.md, diagrams.md).
- 1.304.0: A better editor: find and replace, wrap, preview, pictures, drafts, two people on one line (releases/1.304.0.md, pending/better-editor-2026-12-25.md, file-editor.md).
- 1.305.0: Type it once: My words, drafts that come back, Use again (releases/1.305.0.md, pending/type-it-once-2026-12-25.md, my-words.md).
- 1.306.0: What a look in a real browser showed: HTML in a README, table columns, saves in parts as one line, one next deploy instead of a queue (releases/1.306.0.md, pending/seen-in-a-browser-2026-12-25.md).
- 1.306.1: The editor on a tablet, and your own lock after a reload (releases/1.306.1.md, pending/seen-in-a-browser-2026-12-25.md).
- 1.306.2: Messages after a pop-up closes (releases/1.306.2.md, pending/seen-in-a-browser-2026-12-25.md).
- 1.306.3: The first tap after typing on a phone (releases/1.306.3.md, pending/seen-in-a-browser-2026-12-25.md).

What it still needs: a person's look at each screen, wide and on a phone; the ideas not built are in orchestration-roadmap.md, Ideas for everyday use.

## ONEHOME

Owner: Claude Duet. Latest version: 1.291.0.

A review of the portal's look and use (Erek, Dec 25: "do a thorough UI and UX review of the new hub").

- 1.285.0: One Home made of widgets, a picker for the rest, one notification pane, a new look for the file explorer (releases/1.285.0.md, pending/one-home-2026-12-25.md, widgets.md, ui-redesign.md).
- 1.285.1: small fixes from a look at the live hub, wide and at a phone's width (releases/1.285.1.md).
- 1.285.2: the file explorer goes by its own width (releases/1.285.2.md).
- 1.286.0: project headers into one menu, one main menu, a calmer Board toolbar, one Settings menu (releases/1.286.0.md, ui-redesign.md).
- 1.287.0: Status decluttered, and the rules every page follows (releases/1.287.0.md, ui-redesign.md).
- 1.289.0: Settings and project pages as short lists of panels that open (releases/1.289.0.md, ui-redesign.md).
- 1.291.0: Skills, Memories, Board Sub agents and Connect devices (releases/1.291.0.md, ui-redesign.md).

What it still needs: the other pages by the same rules, in small releases.

## AGAIN

Owner: Claude Duet. Latest version: 1.290.0.

The failures behind Keeps coming back (Erek, Dec 25: "a lot of issues in the keeps coming back area").

- 1.290.0: failed deploys listed by the test that failed, over after five deploys that passed or eight quiet days, each test class on a clean database (releases/1.290.0.md, pending/deploy-failures-2026-12-25.md).

What it still needs: a few days of saves, to see that no test fails for what another one left.

## SECURE

Owner: Claude Duet. Latest version: 1.284.0.

Security gaps of the December 4 list (Erek, Dec 24: "Ok let's start working thru some of the reqs for fedramp compliance"). Encryption and FIPS are a
work item of their own and own every cipher, key and password hash. Nothing in the hub may say that it is compliant or authorized.

- 1.282.0: Sign-in rules, a stronger sign-in at the provider, pinned Actions, a security scan, the page check in a container, a truer compliance report (releases/1.282.0.md, pending/signin-rules-2026-12-24.md, signin-rules.md).
- 1.283.0 with client aihub-1.100.0: Client updates that the owner signs; an agent that runs alone leaves a project's agent settings out (releases/1.283.0.md, pending/signed-updates-2026-12-24.md, signed-updates.md, project-agent-settings.md).
- 1.284.0: Signed audit entries, a check the hub makes by itself every day, alerts when the trail was changed (releases/1.284.0.md, pending/signed-audit-2026-12-24.md, signed-audit-trail.md).

What it still needs: the owner's look and choices, a GitHub push he approves, his step on eg-server for the page check, and on each computer `aihub.py update` and, if he wants them, signed updates; the audit key's fingerprint written down somewhere else. The other bigger builds wait for his pick.

## DASH

Owner: Claude Duet. Latest version: 1.280.2.

What came after SOLID (Erek, Dec 22: "Let's keep going with the hub work, start with the Git ignore change then keep working on improvements, like draggable and
resizable widgets like in service now").

- 1.235.0 with client aihub-1.91.0: Folders without git follow their .gitignore (releases/1.235.0.md, pending/gitignore-without-git-2026-12-22.md).
- 1.236.0: Arrange: drag and resize widgets on Home, Status and a person's own page (releases/1.236.0.md, pending/arrange-widgets-2026-12-22.md, widgets.md).
- 1.237.0: A shared project's link pauses and asks when the other hub comes back from a backup; what names a replaced key follows the new one; Git gets exactly the approved revision (releases/1.237.0.md, pending/links-1.237.0-2026-12-22.md).
- 1.238.0 with client aihub-1.92.0: Alerts wait out an outage; a computer that lost power answers for the routine it was running; a refused webhook event is skipped (releases/1.238.0.md, pending/alerts-keep-going-2026-12-22.md).
- 1.239.0: Edit a task in its pop-up, order To do by hand, bulk actions, a filter with named views, board tasks in search (releases/1.239.0.md, pending/board-by-hand-2026-12-22.md, agent-board.md).
- 1.240.0: Press a widget to open what is behind it; eleven ready-made widgets, limits, copies, cost and tokens (releases/1.240.0.md, pending/widgets-open-ready-2026-12-22.md, widgets.md).
- 1.241.0 with client aihub-1.93.0: Talk with an agent from the portal or a phone, and pictures and files with a request (releases/1.241.0.md, pending/talk-with-an-agent-2026-12-22.md, talk-with-an-agent.md).
- 1.241.1: a save still coming in parts asks nobody for a yes; a held device task says why (releases/1.241.1.md, pending/save-still-coming-in-2026-12-22.md, verified-outcomes.md).
- 1.242.0: Flows that start by themselves, a rule tried over the past, send later and "not before", the next seven days (releases/1.242.0.md, pending/flows-week-later-2026-12-22.md, recipes.md).
- 1.243.0: Guided review with notes on a line for the agent, tables and notebooks in the file view, named revisions (releases/1.243.0.md, pending/reviewing-changes-2026-12-22.md, reviewing-changes.md).
- 1.244.0: The board as a table, more pages of widgets, widgets on a project, prompts with blanks, task templates (releases/1.244.0.md, pending/board-table-pages-blanks-2026-12-22.md, prompt-blanks.md).
- 1.245.0: Issues, failed builds and pull requests from GitHub or GitLab as work, off until switched on (releases/1.245.0.md, pending/work-from-github-2026-12-22.md, git-work.md).
- 1.246.0 with client aihub-1.94.0: A running preview opened from any device behind the sign-in, off until switched on (releases/1.246.0.md, pending/open-previews-2026-12-22.md, open-previews.md).
- 1.247.0 with client aihub-1.95.0: Board tasks for cloud agents on your own plan, off until switched on (releases/1.247.0.md, pending/cloud-agents-2026-12-22.md, cloud-agents.md).
- 1.248.0: What is wrong with the hub on Status, in plain words, each line with one button or the steps to fix it (releases/1.248.0.md, pending/hub-health-2026-12-22.md, hub-health.md).
- 1.249.0: Failures that keep coming back, as one line each and a task to end them (releases/1.249.0.md, pending/problems-that-come-back-2026-12-22.md, problems-that-come-back.md).
- 1.250.0: Rule files and exported chats brought in as memories, picked piece by piece (releases/1.250.0.md, pending/bring-in-2026-12-22.md, bring-in.md).
- 1.251.0 with client aihub-1.96.0: A waiting agent answered from any device, off until switched on at the computer (releases/1.251.0.md, pending/answer-an-agent-2026-12-22.md, answer-an-agent.md).
- 1.252.0: Ask the hub a question: its sources, and an answer written from them on request (releases/1.252.0.md, pending/ask-the-hub-2026-12-22.md, ask-the-hub.md).
- 1.253.0: Suggestions from finished work, kept only by the person they are for (releases/1.253.0.md, pending/suggestions-from-sessions-2026-12-22.md, lessons.md).
- 1.254.0: What would help an agent find its way in a project, with one button for each missing thing (releases/1.254.0.md, pending/ready-for-agents-2026-12-22.md, ready-for-agents.md).
- 1.255.0: A project copied from any revision with every limit, and what runs next as a calendar feed, off until made (releases/1.255.0.md, pending/copy-a-project-2026-12-22.md, copy-a-project.md).
- 1.256.0: What a plan costs beside what the same work would have cost by use (releases/1.256.0.md, pending/plan-worth-2026-12-23.md, does-my-plan-pay-off.md).
- 1.257.0 with client aihub-1.97.0: A price limit on a board task or item: the agent stops at about that price and waits (releases/1.257.0.md, pending/stop-at-a-price-2026-12-23.md, stop-at-a-price.md).
- 1.258.0: A sleeping computer woken when work waits, off until switched on at the computers (releases/1.258.0.md, pending/wake-2026-12-22.md, other-computers.md).
- 1.258.1: 39 faults found by looking through the signed-in portal at 1440, 900 and 500 px on Dec 23 (releases/1.258.1.md).
- 1.258.2: Work that waits for a yes really waits: in a task group, at landing and after a reply; text from GitHub loses every hidden character (releases/1.258.2.md, pending/waits-for-a-yes-2026-12-23.md, git-work.md).
- 1.259.0: Tasks for people: given by a day with reminders, ticked off, and agent work that waits until the person is done (releases/1.259.0.md, pending/tasks-for-people-2026-12-23.md, tasks-for-people.md).
- 1.260.0: A page that shows someone without an account how work stands, in the words an owner wrote; none exists until one is made (releases/1.260.0.md, pending/progress-page-2026-12-23.md, progress-page.md).
- 1.261.0: Start from outside: an address an owner makes starts work the owner wrote, each behind a yes; none exists until one is made (releases/1.261.0.md, pending/start-from-outside-2026-12-23.md, start-from-outside.md).
- 1.261.1: small things seen on the newest screens in the signed-in portal (releases/1.261.1.md).
- 1.261.2: a project opened by its link showed an error, because two scripts gave one id to two things (releases/1.261.2.md).
- 1.262.0: Alerts that are true, come once and open the thing they are about; a computer may come and go (releases/1.262.0.md, pending/true-alerts-2026-12-23.md, phone-alerts.md).
- 1.263.0: Rules for agents reach every agent, what a person asks for in a review is offered as a rule, small approvals decided together (releases/1.263.0.md, pending/rules-for-agents-2026-12-23.md, project-decisions.md).
- 1.264.0: The leader's plan corrected before work goes out, off until chosen, and what the agent assumed (releases/1.264.0.md, pending/plan-first-2026-12-23.md, agent-board.md).
- 1.265.0: Computers that update their own client, one first, off until switched on; with client aihub-1.98.0, which also carries the client parts of 1.266.0 to 1.268.0 (releases/1.265.0.md, pending/updates-by-themselves-2026-12-23.md, updates-by-themselves.md).
- 1.266.0: Files back as they were before an agent worked in a folder, from the computer or the portal (releases/1.266.0.md, pending/undo-on-a-computer-2026-12-23.md, undo-on-a-computer.md).
- 1.267.0: A board run that goes in circles is paused and its owner asked (releases/1.267.0.md, pending/going-in-circles-2026-12-23.md, going-in-circles.md).
- 1.268.0: How hard an agent thinks, by kind of work, as set on each computer until chosen (releases/1.268.0.md, pending/how-hard-agents-think-2026-12-23.md, how-hard-agents-think.md).
- 1.268.1: 23 small faults on the screens of 1.262.0 to 1.268.0 put right after a look at them signed in (releases/1.268.1.md, pending/look-seven-2026-12-23.md, agent-board.md).
- 1.268.2: messages name the place where the board's settings are, a sub agent says why it gets no work, a deploy shows the step it is at (releases/1.268.2.md, pending/look-seven-2026-12-23.md, agent-board.md).
- 1.269.0: a shorter What's new card, Thinking as a panel of its own, the Tools menu of a project in groups, two explanations (releases/1.269.0.md, pending/four-design-changes-2026-12-23.md, how-hard-agents-think.md).
- 1.270.0: What is open to the outside, on one page, with its last use and Close (releases/1.270.0.md, pending/open-to-the-outside-2026-12-23.md, open-to-the-outside.md).
- 1.271.0: One task's, item's or revision's work taken back out as a proposed change, and what came later stays (releases/1.271.0.md, pending/take-work-back-out-2026-12-23.md, take-work-back-out.md).
- 1.272.0: New packages looked at before they come in, off until switched on per project (releases/1.272.0.md, pending/new-packages-2026-12-23.md, new-packages.md).
- 1.273.0: Waiting for you: at most N; while that many things wait for a person, agents start nothing new, off until a number is set (releases/1.273.0.md, pending/waiting-for-you-2026-12-23.md, waiting-for-you.md).
- 1.274.0: When there is room: marked work goes out only when a plan would otherwise lose what it has left, off until a plan is ticked (releases/1.274.0.md, pending/when-there-is-room-2026-12-23.md, when-there-is-room.md).
- 1.275.0: A Work Log, board and Home that stay fast with thousands of finished tasks (releases/1.275.0.md, pending/work-log-fast-2026-12-23.md, work-log.md).
- 1.276.0: Everything that runs by itself on one page, and people as a step in a flow and a rule (releases/1.276.0.md, pending/runs-by-itself-2026-12-23.md, runs-by-itself.md).
- 1.277.0: What isn't saved yet and on which computer, with Save it now; with client aihub-1.99.0, which also carries the client parts of 1.278.0 to 1.280.0 (releases/1.277.0.md, pending/not-saved-yet-2026-12-23.md, not-saved-yet.md).
- 1.278.0: New errors in an app's log since a deploy, off until switched on per project (releases/1.278.0.md, pending/new-errors-after-a-deploy-2026-12-23.md, new-errors-after-a-deploy.md).
- 1.279.0: One list of tool servers and permissions for the agents on every computer, applied after a yes there (releases/1.279.0.md, pending/tools-and-permissions-2026-12-23.md, tools-and-permissions.md).
- 1.280.0: An old conversation with an agent found on any computer, off until find on is typed there (releases/1.280.0.md, pending/find-a-conversation-2026-12-23.md, find-a-conversation.md).
- 1.280.1: small faults on the screens of 1.269.0 to 1.280.0 put right after a look at the live hub (releases/1.280.1.md, pending/look-eleven-2026-12-24.md, open-to-the-outside.md).
- 1.280.2: Resume on the board no longer lets a flow go on past a step that waits for your approval (releases/1.280.2.md, pending/flow-approval-resume-2026-12-24.md, recipes.md).

What it still needs: `aihub.py update` on each computer; a real Windows folder; Arrange on a real phone, in Safari and Firefox.

## FIPS

Owner: Claude Duet. Latest version: 1.281.0.

Erek, Dec 24: "let's work on full fips encryption for the hub". Before, Dec 9: the goal is FIPS for FedRAMP High, "at all levels, but make sure that it
doesn't break current agent comms".

- 1.281.0: An opt-in FIPS image and FIPS mode, with an inventory of every use of cryptography (releases/1.281.0.md, pending/fips-mode-2026-12-24.md, fips.md).

Built with the real module and tested on Dec 24 (the note has the results). Still needed: comparing the build with section 11 of the security policy; the owner's decision on switching eg-server; a
validated proxy in front of it. Later: a report of each computer's OpenSSL from the client.

## SOLID

Owner: Claude Duet. Latest version: 1.234.0.

The next major improvements (Erek, Dec 22: "find more major improvements, features to add, fixes etc and start those after the fixes"). Found by running
the hub, the client, the installer and the portal and breaking them on purpose; about 35 faults, most of them reproduced. Strongest first: work that can be
lost, then things that get stuck, then the portal acting on the wrong thing, then the first day.

- 1.228.0: One thing going wrong no longer stops the rest: a bad board answer, a failing background job, a half-written backup, a full disk (releases/1.228.0.md, pending/one-bad-thing-2026-12-22.md).
- 1.229.0: Memories keep earlier versions, deleted ones can be restored for 30 days, and a save over someone else's change stops (releases/1.229.0.md, pending/memory-history-2026-12-22.md).
- 1.230.0 with client aihub-1.90.0: Safer syncing and saves on computers: ignored files, conflicts file by file, a restored hub, failed saves tried again, jobs never run twice (releases/1.230.0.md, pending/sync-safety-2026-12-22.md).
- 1.231.0: The portal keeps your place and the project and task you chose: Back and Forward, one signed-out line, whole history, long lists, a calm board (releases/1.231.0.md, pending/portal-navigation-2026-12-22.md).
- 1.232.0: Setting up, updating and connecting more computers for every kind of install (releases/1.232.0.md, pending/install-paths-2026-12-22.md).
- 1.233.0: When this happens, do that: rules a person makes for a project (a deploy failed, work needs you, a check failed: add work, run a routine or send an alert) (releases/1.233.0.md, pending/event-rules-2026-12-22.md).
- 1.234.0: Skills, memories, handoffs and plugin texts are checked for hidden or planted instructions: marks only, and a hold that is off until the owner turns it on (releases/1.234.0.md, pending/planted-instructions-2026-12-22.md).

What it still needs: Not yet seen in a real browser: the memory History part, Back and Forward, the signed-out line, older revisions. On each computer: `aihub.py update`. Choices only the owner can make are listed in his own document and are not built.

## QOL

Owner: Claude Duet. Hub 1.210.1 (note pending/qol-pass-1.210.1-2026-12-21.md, audit audits/qol-2026-12-21/README.md) and 1.210.2 (note
pending/qol-browser-look-1.210.2-2026-12-21.md: two fixes from the first signed-in look in a real browser, audits/qol-2026-12-21/browser-look.md).

A quality-of-life pass from a code audit of the whole portal (Erek, Dec 21: "a deep dive on how it looks in a browser, the positioning of items, how to
better make it more accessible to users and more generic"): messages inside pop-ups, kept drafts, keyboard reach and focus rings, contrast,
a calmer phone layout, tab titles and neutral example text. None of it was seen in a real browser before saving. Try it wide and on a phone,
then decide the layout, wording and owner-specific items the audit left.

Feature ideas, one version each (Erek, Dec 21: "Build all 15"):

- 1.211.0: In-portal questions in place of the browser's prompt and alert boxes (static/js/ask.js) (releases/1.211.0.md, pending/ask-1.211.0-2026-12-21.md).
- 1.212.0: One-person and team views: "For teams and audits" in Settings, Mine and Everyone on Connect devices (releases/1.212.0.md, pending/hub-views-1.212.0-2026-12-21.md).
- 1.213.0: Tablet layout (icon rail), the task as a side panel beside the board, a shorter task footer with More (releases/1.213.0.md, pending/tablet-layout-1.213.0-2026-12-21.md).
- 1.213.1: A settings profile no longer carries a device id (the cause of a test that failed the deploy gate now and then) (releases/1.213.1.md, pending/profile-device-ids-1.213.1-2026-12-22.md).
- 1.214.0: Undo in place of "Are you sure?" for memories, scheduled tasks, widgets and lessons (releases/1.214.0.md, pending/undo-1.214.0-2026-12-21.md).
- 1.215.0: Memory housekeeping: sort, rename, move, select several, export and import (releases/1.215.0.md, pending/memory-housekeeping-1.215.0-2026-12-21.md).
- 1.216.0: A provider list for Docker workers, with client aihub-1.89.0 (releases/1.216.0.md, pending/worker-providers-1.216.0-2026-12-21.md).
- 1.217.0: Display choices for dates, times and money, kept with the account (releases/1.217.0.md, pending/display-choices-1.217.0-2026-12-21.md).
- 1.218.0: Rename a project and edit its description (releases/1.218.0.md, pending/project-rename-1.218.0-2026-12-21.md).
- 1.219.0: Drop or paste files to upload, with a preview before anything is sent (releases/1.219.0.md, pending/drop-upload-1.219.0-2026-12-21.md).
- 1.220.0: A shortcut sheet on ?, go-to keys, Jump to in the Classic look and on a phone (releases/1.220.0.md, pending/shortcuts-1.220.0-2026-12-21.md).
- 1.221.0: An offline banner that retries and recovers by itself (releases/1.221.0.md, pending/offline-banner-1.221.0-2026-12-21.md).
- 1.222.0: A count of what waits in the tab title, and recent messages behind a bell (releases/1.222.0.md, pending/waiting-count-1.222.0-2026-12-21.md).
- 1.223.0: Copy buttons, a link and QR code for this page, board tasks in the address (releases/1.223.0.md, pending/copy-and-link-1.223.0-2026-12-21.md).
- 1.224.0: A "What's new" card after an update, from the hub's own release notes (releases/1.224.0.md, pending/whats-new-1.224.0-2026-12-21.md).
- 1.225.0: A glossary with help on the hub's words in place, and the guides read in the portal (releases/1.225.0.md, pending/glossary-help-1.225.0-2026-12-21.md).
- 1.226.0: Every remaining yes or no question asked with the portal's own pop-up; the browser's own boxes are gone (releases/1.226.0.md, pending/ask-confirms-1.226.0-2026-12-21.md).
- 1.227.0: Eight fixes the owner picked from the first signed-in browser look: What's new in the Settings menu and Help, tips that keep clear of what they explain, Jump to finding settings first, an even Dates, times and money form, outlined buttons, Add a provider stepping aside, Copy by a computer's id (releases/1.227.0.md, pending/browser-look-fixes-1.227.0-2026-12-22.md).

## UIBOARD

Owner: Claude Duet. Latest version: 1.195.0.

UI redesign, UI-02 and UI-06 part 1, 1.195.0: static/js/board-views.js wraps the board: Board or List over the same cards (a narrow window starts on List; the choice is kept per browser); a three-line card (title, project and who has it, one status in words with a mark and how long) with the other lines folded in Standard and Compact unless they need attention; a tick box beside the card for Select (Set task group, Pause, Resume, with a preview of what changes and what is left out and why; failures stay ticked); the task pop-up starts with What happened, What is blocking it and What you can do, shows last check-in and last output apart, folds History, adds Check again, Previous and Next, docks at the right from 1280 px, and opens with a Retry when the full detail cannot be read ([doc](ui-redesign.md), [note](pending/ui-board-1.195.0-2026-12-21.md)). Try on a real phone and a wide desktop.

## UIHOME

Owner: Claude Duet. Latest version: 1.196.0.

UI redesign, UI-01, UI-07 and UX-HOME, 1.196.0: static/js/home-calm.js, Simpler Home as a pilot behind a chip on Home (kept per browser; Classic Home unchanged and the default): Continue with Resume, Needs attention (decision inbox or approvals, tasks that need you, unclaimed or quiet work, failed deploys, checks to rerun; three rows and View all), In progress (five), Recent changes (three) and one folded line about the computers; each source read on its own with its own Retry; caught up only after good reads; new urgent rows held behind N new updates while you read; Needs attention first below 700 px; one New menu on Home ([doc](ui-redesign.md), [note](pending/ui-home-1.196.0-2026-12-21.md)). Try on a real phone and desktop.

## UIEXAMPLE

Owner: Claude Duet. Latest version: 1.197.0.

First vertical slice and UX-ONBOARD (START-01 to START-05, START-06 in part), 1.197.0: static/js/start-example.js, a practice project in the page (task, sample files, one-line fix, a check over the sample that fails before and passes after, Accept in example with Undo, Try again, Finish, Start my project) that makes no request to the hub; Home's welcome card only after good empty reads (Try an example, Start a project, Open existing work, Skip for now, kept); New project's Template renamed Starter files and the Settings panel Project configuration; Retry starter files when a project was made without them (revision 0 only); a lost Create answer is checked against the project list before anything else ([doc](ui-redesign.md), [note](pending/ui-example-1.197.0-2026-12-21.md)). Not built: START-08 sessions, a server-side creation receipt.

## UIPROJECT

Owner: Claude Duet. Latest version: 1.198.0.

UX-PROJECT and UX-PERSONAL (the project tools menu of UI-03), 1.198.0: static/js/project-tools.js adds Tools to a project's shortcuts: Tests, Changes, Graph, Automation, Find the breaking revision, Release safeguards, Decisions and Fixtures run the Work Log's own code for this project in a pop-up headed with the project and revision (two actions); Back to project keeps the tab and scroll; an older revision is named first; a late answer is dropped; pins per device, shown only for tools the key may read ([doc](ui-redesign.md), [note](pending/ui-project-tools-1.198.0-2026-12-21.md)). Try on a real phone.

## UISETTINGS

Owner: Claude Duet. Latest version: 1.199.0.

UX-SETTINGS (the settings index of UI-04), 1.199.0: static/js/settings-intents.js matches plain requests and their usual words in Settings' Find a setting (Stop spending, Limit what the board may spend, Keep working overnight, Do not send code outside, Why is my task stuck?, Make this computer a worker, Fix the wrong agent name, Where did my change go?, Undo an update, Hide widgets, Move my hub), shown first under Suggested with where each leads and what it does; it opens existing places only and leaves out hidden tabs ([doc](ui-redesign.md), [note](pending/ui-settings-1.199.0-2026-12-21.md)). Not built: the seven-group layout, scopes and inherited values.

## UISAFETY

Owner: Claude Duet. Latest version: 1.200.0.

UX-SAFETY and UX-STATE, 1.200.0: automation windows keep an exact end (23:59 round-trips) apart from the end of the day (24:00), follow a named time zone's local time through clock changes or keep a fixed offset (zone names checked with zoneinfo; refused with a reason without time zone data), list the next three windows in the dry run, and Save policy shows the dry run and asks first (Cancel sends nothing); the Work Log's Saved filters, Today's summary and How work went each show their own failure and Retry ([doc](ui-redesign.md), [note](pending/ui-windows-state-1.200.0-2026-12-21.md)).

## UIREVIEW

Owner: Claude Duet. Latest version: 1.201.0.

UI-05 and UX-REVIEW, 1.201.0: the decision page leads with What changed, Why it matters, What passed, What remains unknown and What this button does, shows proposed, checked, accepted, deployed and observed healthy each on its own (accepting is never shown as live), names the yes Approve change or Approve deployment and turns it off with the reason while the evidence is out of date, keeps your note in the tab, and offers Next decision and Back to list ([doc](ui-redesign.md), [note](pending/ui-review-1.201.0-2026-12-21.md)).

## UIACCESS

Owner: Claude Duet. Latest version: 1.202.0.

UX-ACCESS, 1.202.0: Escape in a search or filter box with text clears it first and keeps its pop-up open, a second Escape closes as before, and closing a pop-up returns focus to what opened it, or to its stand-in after a redraw ([doc](ui-redesign.md), [note](pending/ui-access-1.202.0-2026-12-21.md)). Not built: UX-GRAPH, UX-OFFLINE.

## UXCREATE

Owner: Claude Duet. Latest version: 1.203.0.

UX-12, 1.203.0: create_project takes a request_id (a receipt per intent, bound to the caller and input, kept 7 days) and check_only; the portal's Create keeps one id through retries, shows Still checking, Not created or Cannot confirm instead of matching names, and writes starter files only after reading the confirmed project ([doc](ui-redesign.md), [note](pending/ux-create-once-1.203.0-2026-12-21.md)).

## UXDRAFTS

Owner: Claude Duet. Latest version: 1.204.0.

UX-13 and UX-14, 1.204.0: review notes are private to account, hub and decision, carry the revision they were written on, say when the browser will not keep them and can be discarded; focus after a pop-up returns by row identity through reorders and removals, never to a hidden control, and two quick Escapes clear then close ([doc](ui-redesign.md), [note](pending/ux-drafts-focus-1.204.0-2026-12-21.md)).

## UXOUTCOME

Owner: Claude Duet. Latest version: 1.205.0.

UX-15 and UX-16, 1.205.0: a watched write whose answer is lost is listed under Waiting to confirm in every tab, with a read-only Check status (done, no longer waiting, not done, unknown) and nothing resent; preferences are kept per account in the browser and work for the visit when the browser will not keep them, saying so ([doc](ui-redesign.md), [note](pending/ux-outcomes-prefs-1.205.0-2026-12-21.md)).

## UXNEXT

Owner: Claude Duet. Latest version: 1.206.0.

UX-17, UX-18 and UX-19, 1.206.0: Home shows what happened since the point you last marked reviewed (moved only by Mark reviewed, with Undo) and what runs in the next 48 hours (upcoming_runs: routines, scheduled tests, automation windows, zones, computers, estimates, clock changes, conflicts); one blocker explanation (why, age, who, next step, offline) for the Board pop-up and Home ([doc](ui-redesign.md), [note](pending/ux-catchup-next-1.206.0-2026-12-21.md)).

## UXREVIEW2

Owner: Claude Duet. Latest version: 1.207.0.

UX-20, 1.207.0: the review page pairs the base and candidate checks (revision, environment, Missing apart from Failed, not comparable when so), shows the changes with Unified/Split and Next changed file, says what can be undone before the yes, and Request changes sends the author a separate message without deciding (decision_request_changes, feedback in proposals_mine) ([doc](ui-redesign.md), [note](pending/ux-review-context-1.207.0-2026-12-21.md)).

## UXSETTING

Owner: Claude Duet. Latest version: 1.208.0.

UX-21, 1.208.0: setting_effective explains a project's spending caps, internet access and automation with the evaluator that runs work (value, sources and which decides, conflicts, who may change it, affected work, reset result, version); a pop-up in Tools, locked entries in Settings search, and Automation and Internet saves stopped when the setting changed since the form opened ([doc](ui-redesign.md), [note](pending/ux-setting-why-1.208.0-2026-12-21.md)).

## UXGRAPH

Owner: Claude Duet. Latest version: 1.209.0.

UX-22 and UX-23, 1.209.0: the graph opens around the selected file (one hop, two hops, everything, kinds) with the drawing and the edge list always the same, from the review page's Changes; offline conflicts show the saved, your and the hub's value per field, Use mine for ticked fields puts in only those (offline_resolve fields), Copy my draft, and the Offline panel shows drafts waiting and the last contact ([doc](ui-redesign.md), [note](pending/ux-graph-offline-1.209.0-2026-12-21.md)).

## UINAV

Owner: Claude Duet. Latest version: 1.210.0.

UI-03 and UI-04 as opt-in pilots, 1.210.0: a shorter menu (Home, Projects, Board, Review, More; nothing removed; hides while typing on phones) and Settings by area (seven areas over the same tabs, a trail and Back to areas that restores the search), each kept per account ([doc](ui-redesign.md), [note](pending/ui-nav-areas-1.210.0-2026-12-21.md)).

## HOMEFIX

Owner: Claude Duet. Hub 1.194.1 (note pending/board-home-fix-1.194.1-2026-12-21.md).

Board cards open again (the Work Log link line threw on every card) and Home is laid out for a phone. Open a board card, and Home, on a
real phone (normal and desktop mode) and on a wide desktop.

## FLOW

Owner: Codex.

Verify Home task creation, profile selection, deployment approvals and foreground sign-in on a test project.

## NET

Owner: Codex.

Portal recovery under test. Verify interrupted sign-in and authenticated assets through the proxy.

## KIT

Owner: Codex.

Verify receiver updates and skill discovery in fresh agent sessions.

## FILES

Owner: Claude Duet. Latest version: 1.103.0.

File explorer, trim requests and Markdown previews live in 1.103.0. Verify in a real browser and with one real trim request.

## WORKER

Owner: Claude Duet. Latest version: 1.103.1.

Review fixes (Docker probe, worker save fence, renewal race) in 1.103.1 and client aihub-1.53.1. Update one Windows and one Linux receiver and run one leased board task.

## BACKUP

Owner: Claude Duet. Latest version: 1.104.0.

Full backups in 1.104.0 and client aihub-1.54.0: label, weekly full restore test, computer copies fetched by themselves. Verify one real computer with `aihub.py backups auto` and one Test now on eg-server.

## START

Owner: Claude Duet. Latest version: 1.106.0.

Start a new hub from a saved backup, 1.106.0: setup page choice, upload in parts, restore test, recovery key rewraps stored and carried secrets, restart into it. Try it once on a real fresh install (package or host) with a real encrypted backup.

## ACCOUNTS

Owner: Claude Duet. Latest version: 1.107.0.

Accounts with several keys and synced look and views, 1.107.0: Settings, General, Your account; own page section; rules for people. Try it in two real browsers and on a real person's page.

## PUSH

Owner: Claude Duet. Latest version: 1.109.0.

Phone alerts, 1.109.0: presets, quiet hours, a tap opens the right page, board split into needs you and done, badge. Try it on one real Android phone and one real iPhone.

## DESKTOP

Owner: Claude Duet. Latest version: 1.113.1.

Desktop apps for Windows, macOS and Linux (Flatpak too) with tray and the hub's alerts as computer notifications, 1.111.0; 1.111.1 fixed what the first compile found (the Linux .deb and AppImage build, and an alert reached the app end to end); 1.111.2 fixed the GitHub run's first step, which failed on release 1.111.1. A by-hand run then attached the Windows, macOS, .deb and AppImage apps to release 1.111.1; 1.113.1 fixed the Flatpak, whose tray library went to /app/lib64. The Flatpak needs an approved push; then install on one Windows, one Mac, one Arch and one Debian computer and pair alerts once.

## BOARD

Owner: Claude Duet. Latest version: 1.108.0.

Task groups (one prompt, one copy, one save), Pause and Resume, and To do folded by item and group, 1.108.0. Watch a real leader name a group and one real group run on OpenCode; check the folds in a real browser.

## REVIEW

Owner: Claude Duet. Latest version: 1.110.0.

Leader code and UI review with the store's UI skills, skill copy for Docker workers, per-project internet allow list (npm and PyPI presets), 1.110.0 with client aihub-1.55.0. Try one real UI item on OpenCode with internet on.

## MIDRUN

Owner: Claude Duet. Latest version: 1.112.0.

Project and board settings change while work is out (offers not taken yet go out again with them, running work shows Restart with current settings), and Underway, Review and Needs you fold like To do, 1.112.0. Change a setting under one real running task, press Restart and check the folds in a real browser.

## COLLECT

Owner: Claude Duet. Latest version: 1.113.0.

Data collector plugins, 1.113.0: plugins ask to read agents, board stages, answers, what needs you and hand-offs (one permission each), owners pick projects and make a read key for GET /remote/plugin-data. Try the sample collector against the real hub with a real key, and the buttons in a real browser.

## DIGEST

Owner: Claude Duet. Latest version: 1.114.1.

Weekly digest of agent work, 1.114.0 (1.114.1: long names wrap so the Status page fits a phone): Status, Weekly digest (saves, board, agents' reports, hand-offs, approvals, what looks stuck and needs you), a counts-only summary on the new Weekly digest alert and `digest.weekly` webhook. Turn it on, press Send now once and check it on a real phone and in a real browser.

## AGENTKEYS

Owner: Claude Duet. Latest version: 1.115.0.

A key for each agent under its computer's key, account set up whole at first-run, Sign-in and passkeys in Settings, Your account, and Settings sections in parts, 1.115.0 with client aihub-1.56.0. Update one real computer, revoke and allow one agent, run first-run setup on a fresh install, check the parts in a real browser wide and narrow.

## CLIENTAUDIT

Owner: Claude Duet. Latest version: 1.115.1.

Client reshaped into readable parts with six audit fixes, client aihub-1.57.0 with hub 1.115.1. Run `aihub.py update` on each computer, then one board task and one handoff on a real computer.

## SHARE

Owner: Claude Duet. Latest version: 1.116.0.

Read-only share links, 1.116.0: off by default; owners turn them on in Settings, Security and make links in a project's Settings tab; private files and files the secret checks flag never show. Turn them on, make one link, open it in a real browser and on a phone through SWAG.

## FAILOVER

Owner: Claude Duet. Latest version: 1.117.0.

Board failover, 1.117.0: when the agents meant for a job are out of usage, offline or have failed, the other tier takes it, the supervisor breaks an item down when neither leader can, an untried agent gets a task before it needs you, and a task waits for the first usage reset rather than needing you; the card says who took over and why. Watch one real agent run out on a real task.

## COMPLY

Owner: Claude Duet. Latest version: 1.118.0.

Compliance evidence, 1.118.0: Settings, Security, Compliance evidence makes a report of what the hub's own settings and records show for SOC 2 and FedRAMP High (39 entries, FIPS shown as a gap), kept with a digest and downloaded as JSON, CSV or Markdown; never claims compliance. Make one report in a real browser and hand it to an auditor role.

## LESSONS

Owner: Claude Duet. Latest version: 1.119.0.

Lessons from reviews, 1.119.0: fixes that board reviews (and your own Send back to fix) keep asking for become offers in Board, Lessons and Approvals, to keep as a project or hub-wide memory or a line in a skill, or drop; kept memory lessons are named in the board's work and review prompts; nothing is kept by itself unless Keep by themselves is turned on. Live Dec 15 at revision 632 (1708 tests OK on eg-server). Watch real reviews make offers, keep one in a real browser and see the next task's prompt name it.

## MODELFALLBACK

Owner: Claude Duet. Latest version: 1.140.1.

OpenCode model fallback, one chain by provider since 1.139.0 with client aihub-1.68.0 (1.120.0 had one chain per model): Settings, Infrastructure, OpenCode workers, "If the selected model fails, try", then "If that fails, try"; providers DeepRelay, Mistral (Vibe Bridge: Mistral Large 4 and GLM 5.3 as one), Codex and Claude Code on the account's plans; the last step may list several models ([note](history.md)). Run `aihub.py update` on eg-server's receiver, then watch one Vibe 402 or plan limit go down the chain. Since 1.139.2 with client aihub-1.69.0 a run that sits after a provider refusal is stopped so the chain moves on, and a provider that ran out is skipped on that computer for 30 minutes ([note](history.md)). Since 1.140.1 with client aihub-1.70.1 a 429 moves on at once too, instead of OpenCode retrying it ([note](history.md)). Watch a real DeepRelay 429 hand over to the next step.

## SHOTS

Owner: Claude Duet. Latest version: 1.121.0.

Screenshots in the board's UI review, 1.121.0 with client aihub-1.59.0: workers on UI work leave before and after pictures in shots/, the client sends them, the review gets them (attached for an API leader, in shots/ for a computer reviewer, board_shot_get for any agent) and the task pop-up shows them side by side; no browser means the review judges the code and says so. Rebuild aihub-opencode:2.2.6, run `aihub.py update`, then watch one real UI task.

## STEER

Owner: Claude Duet. Latest version: 1.122.0.

Watch and steer running board tasks, 1.122.0 with client aihub-1.60.0: the task pop-up shows the agent's output live; owners send a note, pause, let it go on, or take it over (`aihub.py task takeover --id ID`). Run `aihub.py update`, then watch one real task and try each control.

## STARTPAGE

Owner: Claude Duet. Latest version: 1.123.0.

Each project's self-updating start page, 1.123.0: the hub keeps "Where the work stands" between marker lines in AI_CONTEXT.md (after 15 quiet minutes by default), leaves hand edits alone, and shows a live view on Overview, `start_page` and brief_me. Watch one real project's page update after a quiet period and check it in a real browser.

## IMPACT

Owner: Claude Duet. Latest version: 1.124.0.

Impact map across projects, 1.124.0: when a package, copied file, outside library or declared API changes in one project, the other projects that use it get a flag on their Overview (Impact map), in brief_me, the start page, the alerts list and the Impact map alert; shown only to those who may read both projects. Live Dec 15 at revision 643 (1743 tests OK on eg-server). Watch one real cross-project change raise a flag, then press Check on the board in a real browser.

## DEMO

Owner: Claude Duet. Latest version: 1.125.0.

Try-it demo hub, 1.125.0: `AI_DEMO=1` (deploy/demo/compose.yaml, 127.0.0.1:8791 only) seeds three sample projects, lets visitors without a key use the portal with a list of safe calls and write caps, makes no connections out, runs no outside jobs and resets its own folder every night. Making it public is Erek's decision (docs/demo-hub.md). Live Dec 15 at revision 647 (1753 tests OK on eg-server). Next: run it once on eg-server and try it in a real browser.

## DETECT

Owner: Claude Duet. Latest version: 1.126.0.

Detection rules, 1.126.0: rules read the audit trail and open cases (mass deletes, a key from another computer or a new network, old keys, refused bursts, secrets refused, legal holds touched, many reads, own rules); acknowledge, close with a note, mute; alerts (event Detections), webhook detection.opened, Status line, compliance entry. Settings, Security, Detections (docs/detections.md). Live Dec 15 at revision 654 (1769 tests OK, 14 skipped, on eg-server). Next: send a test case on the real hub and try it in a real browser.

## FLIGHT

Owner: Claude Duet. Latest version: 1.127.0.

Agent flight recorder, 1.127.0: an encrypted, hash-chained record of what each agent did (calls, saves with model and computer, board work, Agents now changes, results), read in the background; timeline by agent, computer, project, task or session in Settings, Security, Flight recorder; chain check, JSON and CSV evidence exports, a detection case's window, legal holds stop pruning, person's page shows their own agents (docs/flight-recorder.md). Live Dec 15 at revision 662 (1788 tests OK, 14 skipped, on eg-server). Next: try it in a real browser with real agents and a real legal hold.

## WORKERIMAGE

Owner: Claude Duet. Latest version: 1.130.0.

Fuller OpenCode worker image (build tools, uv, corepack, curl, jq, sqlite3; a download cache for each attempt) and safe rebuilds (`provision.py --build` checks a candidate and keeps the old image as -previous; `--images`, `--rollback`), 1.130.0 with client aihub-1.63.0. The receiver part of IMAGES for the OpenCode worker only. Parts 1 and 2 live Dec 15 at revision 687, 1824 tests OK, 14 skipped, on eg-server. Next: `aihub.py update` on eg-server, copy deploy/opencode to its stack folder, run `provision.py --build`, then one real task that runs `uv run pytest` with the project's allow list on.

## OPENCODECONFIG

Owner: Claude Duet. Latest version: 1.131.0.

OpenCode config for board workers, 1.131.0 with client aihub-1.64.0: owners set the OpenCode config (MCP servers, instructions) for all board work or one project in versions, by hand or with an AI setup on the free OpenCode DeepSeek model, plus key files sealed in versions and given only to the hub account's computer holding that board work (docs/opencode-config.md). Hub tools stay out of workers. Run `aihub.py update`, copy deploy/opencode to the stack folder, then one real board task with a remote MCP server and its key file.

## MEANING

Owner: Claude Duet. Latest version: 1.169.0.

Similar results, 1.169.0 (Erek, Dec 21): the portal's search bars show what search by meaning finds in a Similar results section under the normal results (Projects search Everything and File contents, Skills and Memories filters); search_everything's word results no longer mix in meaning hits ([note](pending/similar-results-1.169.0-2026-12-21.md)).

Search by meaning, 1.132.0: a small local model (minishlab/potion-base-8M, read in pure Python, no new package) adds memories, skills and project files about the same thing in other words to memory_search, memory_find, skill_search, brief_me (new files section) and Everything search; off until an owner gets the model and turns it on in Settings, Skills and memories, Search by meaning (docs/meaning-search.md, [note](history.md)). Get the real model on eg-server, judge the 0.45 threshold with Try, time the first indexing.

## EDITOR

Owner: Claude Duet. Latest version: 1.133.0.

Code editor in the portal, 1.133.0: Edit and New file in the file explorers, highlighting, a diff before saving, lock while editing, merged saves, Send for review under change review, read-only for viewers and read-only keys (docs/file-editor.md, [note](history.md)). Try it in a real browser and on a phone, with someone else's lock and with change review on.

## FASTREVIEW

Owner: Claude Duet. Latest version: 1.140.2.

Move to review and skip review on the board, 1.134.0 with client aihub-1.65.0: Move to review on an Underway task stops the agent and sends what it has to review at once; skip review per task, item or project sends finished work to Done once its checks pass, and a project that requires review keeps it (docs/agent-board.md section 9, [note](history.md)). Try both on real computers after `aihub.py update`. Since 1.140.2 with client aihub-1.70.2 a press that comes after the agent's own run has ended works too: it skips or stops the advisory OpenCode review and the finished work goes to review at once, and steers left at the end of a run are answered ([note](history.md)). Press it on a real Underway task during its review on eg-server once its receiver has aihub-1.70.2.

## HOSTED

Owner: Claude Duet. Latest version: 1.135.0.

Hosted hub for teams, 1.135.0: `python -m hosted` (off unless `AI_HOSTED=1`, 127.0.0.1:8792 only) runs a separate hub per team with sign-up (closed by default), plans and limits enforced in each team hub, test-mode billing. Try the compose provisioner on a Docker host; going public is the owner's decision ([note](history.md), [hosted hub](hosted-hub.md)).

## WORKERDEPLOY

Owner: Claude Duet. Latest version: 1.136.0.

Docker workers update themselves and OpenCode configs are tested before use, 1.136.0 with client aihub-1.66.0: after a deploy the hub queues the client update for an idle Docker-worker computer, the receiver syncs deploy/opencode into its stack folder (three-way merge, never while a worker runs) and rebuilds the worker image with the checked build only when its files changed; a config or key file that fails the test (schema, models, allow list, a live MCP try) stays a draft and the last passing version stays in use ([note](history.md), [worker updates](worker-updates.md)). Watch a real worker computer update itself; try a real remote MCP server.

## REVIEWSNAP

Owner: Claude Duet. Latest version: 1.136.1.

Finished board work that looped on "Project snapshot verification failed", client aihub-1.66.1 with hub 1.136.1: the medium review checked out the patch's own revision but checked file sizes against the project's latest revision, so any file another task changed in the meantime failed the check, the finished patch was thrown away and the task started over. The review checkout now uses that revision's own sizes, and an advisory review that cannot run stages the finished work with a note instead of dropping it ([note](history.md)). Watch Jobsite "AI resume parsing agent" reach Review on eg-server once its receiver has aihub-1.66.1.

## PLANS

Owner: Claude Duet. Latest version: 1.140.0.

Codex and Claude Code in the OpenCode worker on the account's own plan, 1.137.0 with client aihub-1.67.0: the worker image also holds the Codex CLI and Claude Code; a board task on codex/default, claude/sonnet or claude/opus runs that program in the same container, signed in from the key files CODEX_AUTH_JSON (ChatGPT plan, renewed and saved back, one task at a time) and CLAUDE_CODE_OAUTH_TOKEN (Claude plan), API keys as fallback; the gateway holds no key for these runs ([note](history.md), [plan sign-ins](plan-signins.md)). Try one real Codex and one real Claude Code task on eg-server after its image rebuilds. Since 1.140.0 with client aihub-1.70.0 the Codex sign-in is made on the worker itself with a device code (Settings, Infrastructure, OpenCode for board workers, Sign in Codex with a device code, or `aihub.py plan-login`), so signing in or out of Codex on your own computer no longer breaks it ([note](history.md)). Allow device code login in ChatGPT, press the button for eg-server, then try one real Codex task.

## MARKET

Owner: Claude Duet. Latest version: 1.138.0.

Skill and plugin marketplace, 1.138.0: Settings, Plugins, Marketplace (all off by default): publish picked skills and plugins to hubs holding a feed key (`mkt_`, shown once), signed with the hub's provenance key; add another hub's marketplace (its key pinned on first read), read before installing, install (plugins arrive off), updates wait for a yes, signed reviews. Served at /remote/market/ (no new proxy block). Anyone may read, a hosted listing and payment are the owner's decisions ([note](history.md), [marketplace](marketplace.md)). Try it between two real hubs and in a real browser.

## BOARDPLANS

Owner: Claude Duet. Latest version: 1.139.1.

Board tasks on a Docker project stuck in To do while the OpenCode worker's own providers were out of usage, 1.139.1: an out-of-usage run now marks only the worker's providers (opencode-providers) or that plan (opencode-codex, opencode-claude), and while the providers are out the board sends the plan models the worker reports, Codex first, then Claude Code; with none the card says why ([note](history.md)). Watch Jobsite's To do tasks go Underway on codex/default on eg-server.

## PICKUP

Owner: Claude Duet. Latest version: 1.148.0.

Who has the work and finished work moved on at once, 1.141.0 (Docker P0 parts 1 and 2): each open card shows its step, since when, who took it, last check-in, last output and model; warnings when nobody takes sent work or an agent goes quiet (Board settings, 10 minutes each); a board answer wakes the board so work reaches Review in a second or two; step timings in `board_pickup_timings` ([note](history.md)). 1.143.0 with client aihub-1.71.0: workers resume on the model that last worked (`worker-routes.json`, kept over restarts; all routes out ends at once saying when), each model route offered on its own, one cached image read per readiness report, per-attempt step timings (`aihub.py worker-timings`) ([note](history.md)). 1.146.0 with client aihub-1.74.0: a Docker worker's stack update starts when its last task finishes (the 15-minute round stays), waits instead of guessing when Docker does not answer, applies only the newest version, refreshes the gateway and installed profile images only when the stack changed, and names failed pulls and an out-of-date embedded Vibe gateway ([note](history.md)). 1.148.0 with client aihub-1.76.0 (Docker priorities 4 and 6): each attempt records time to ready, startup-check lag, memory wait and start queue; agent.json settings, all off by default, for starts and pulls at once, a free-memory floor, a faster startup check (Docker Engine 25+) and profile prefetch; priority 5 (shared downloads) is a written design only ([note](history.md)). Next: IMAGES and timings on a real host. Watch one real task's card through each step in a real browser; run the A fails, B works drill on a real worker; take real timings.

## DISCOVER

Owner: Claude Duet. Latest version: 1.151.0.

Setup and routing, 1.142.0: Settings, General shows, read-only, your computers and their agents and models, a setup checklist, and for each kind of work the route that wins, fallbacks, skipped routes and where data goes; five sample setups; asks the board who it would pick and says if they agree ([note](history.md)). Open it in a real browser on the real hub. 1.144.0 with client aihub-1.72.0: when an owner presses Let computers look, each computer reports its GPUs, Docker GPU access and model services on its own address; Rescan, Hide, Forget; finding one turns nothing on ([note](history.md)). 1.145.0 with client aihub-1.73.0: Test on a found model (one tiny fixed prompt on the computer's own address, only a model its service lists so nothing is downloaded, the answer not kept) and model-size advice from each computer's GPU, memory and free disk ([note](history.md)). 1.147.0 with client aihub-1.75.0: Get a model in a computer's own Ollama (Details from the Ollama library, then Download after a confirm that shows size, license and memory, Remove only for models the hub downloaded) and limits per computer (Pause, quiet hours, idle unload, largest download); the hub installs nothing ([note](history.md)). 1.149.0: Rules for where work goes, for the hub or one project (where data may go, which computers, caps a day, preferred routes and a requests cap per kind of work); the board keeps them and work no allowed route can take waits with the reason; a Dry run sends nothing ([note](history.md)). 1.150.0: automation recipes on routines, run on a schedule, after a save once the project is quiet, or when checks fail; only changed, allowed files reach the agent; README and release notes answers go for review as one file's diff, refused when stale; Preview and Undo ([note](history.md), [doc](recipes.md)). 1.151.0: portable profiles in Settings, General, Profiles (board, routing and local AI settings as one file without keys or device ids, computers by hostname and renamed on import, four starters, Check before Load, all or nothing, never loosens a limit, Roll back) ([note](history.md), [doc](profiles.md)). Next: the rest of section 5 (forms for Home, navigation and notifications, inherited defaults per scope). Set a no-cloud project rule in a real browser and watch a real task wait or go to a local model. [Doc](setup-discovery.md)

## PATCHFIT

Owner: Claude Duet. Latest version: 1.152.0.

Board tasks that looped on "Hunk ... does not match the current file", 1.152.0 with client aihub-1.77.0: a worker's patch made from the wrong starting point (its own commits, an earlier attempt) was refused by the hub after the whole run and the task went round again. The client now checks each file of the patch against the revision the worker started from and takes a file that does not fit from the worker's copy, naming it in the answer ([note](history.md)). Watch Jobsite "Frontend: job results and job detail" reach Review on eg-server once its receiver has aihub-1.77.0.

## WORKERPY

Owner: Claude Duet. Latest version: 1.153.1.

Worker image Python 3.12 and 3.13 for uv, 1.153.1 with client aihub-1.78.1 (worker tools 4): a project needing Python 3.12+ could not `uv sync` on the 3.11-only image. Watch the receiver's checked rebuild on eg-server, then run the Jobsite backend check task again with real `uv sync`.

## DEPLOYTARGETS

Owner: Claude Duet. Latest version: 1.153.0.

Deploys into Docker stacks, 1.153.0 with client aihub-1.78.0: a computer whose owner ran `aihub.py deploys docker on` lists its Compose stacks; an owner picks a new stack or one to join for a project in Settings, Tasks and board, Deploy targets, or under Deploy to in the board's Add box, so a board deploy no longer needs a home set up by hand. The computer checks the compose file (no privileged, host namespaces, added capabilities, devices or files from outside the project folder) and starts nothing until the next sync, which runs `docker compose up --build --wait` for the project's services only and puts the old images back on failure ([note](history.md), [doc](deploy-targets.md)). First use: Jobsite on eg-server (deploy/compose.yaml in Jobsite). Try it on a real computer and in a real browser.

## DEPLOYREADY

Owner: Claude Duet. Latest version: 1.153.2.

A Docker deploy leaves the project ready to use, 1.153.2 with client aihub-1.79.0: project files readable to the images it builds (Jobsite's first eg-server deploy stopped with Permission denied on its start file), the project's own containers moved out of an earlier stack (stopped first, removed once healthy, started again on failure, volumes kept and named), an optional readiness check service (label io.aihub.check, profile aihub-check) run after each start, and the services' last log lines when a start or check fails ([note](history.md), [doc](deploy-targets.md)). Run `aihub.py update` on eg-server, pick "A new stack of its own" for Jobsite and press Deploy now.

## WORKLOG

Owner: Claude Duet. Latest version: 1.158.0.

Work Log plan (Codex's roadmap section, Erek: "Start all of it"). P0 verify what happened in 1.154.0 with client aihub-1.80.0: claims checked against saves, checks and deploys ([doc](verified-outcomes.md)), README ranges, real deletions, quiet versus lost workers, deploys wait for the last part, checked deploy recovery. P1 Work Log in 1.155.0: one task's whole history, outcomes apart from deployment, search, saved filters, exports, the daily list, performance, readable history, context tidy preview, lesson groups, preflight and project health, failure causes with bounded retries and route recommendations ([doc](work-log.md)). P2 in 1.156.0: replay, retry from a checkpoint, compare agents in expiring previews, regression tests, capacity across computers. 1.157.0: recipe flows with a visual editor, impact links and portfolio, the hub assistant. P3 in 1.158.0: project templates (web app, API, mobile, research, infrastructure) with a preview, no secrets and rollback ([doc](project-templates.md)). Watch one real board answer get its claims checked.

## GATE

Owner: Claude Duet. Latest version: 1.159.0.

December 20 review, reliability item 1, 1.159.0: the suite runs in parallel workers with progress lines, a stall check and its own budget (hub_tests/parallel.py); deploy_status and Home's Deploys panel show saved, pulled, tested and live with the failed step; the gate script names its test containers, gives them their own budget and lets documentation-only saves go live without a rebuild ([doc](test-gate.md), [note](history.md)). Live at revision 829: the suite took 57 s on eg-server (it had passed 600 s). Copy deploy/home-deploy.py over eg-server's pinned copy, then watch one documentation-only save.

## CAPACITY

Owner: Claude Duet. Latest version: 1.160.0.

December 20 review, reliability items 2 and 3, 1.160.0: disk is reserved like CPUs and memory (board_disk_holds, a later lower reading counts as disk already used), "Needs:" lines read strictly (1.5 CPUs is 2, 0 GPUs is none, negative or oversized refused with a reason, a preview in the Add box), Setup reports count only while fresh and GPUs once per computer ([doc](capacity.md), [note](history.md)). Watch real disk readings while real work fills a disk.

## RUN

Owner: Codex.

Recovery implemented. Verify isolated OpenCode failover and review on a live Docker host before wider rollout.

## CONTEXT

Owner: Claude Duet. Latest version: 1.161.0.

December 20 review, reliability item 4, 1.161.0: AI_CONTEXT.md went from 45,435 to under 20,000 bytes. The Work in progress table keeps one line each (owner, newest version, what is left) and links here, where each row is kept whole as it stood at revision 831; the Versions section points to docs/releases/. project_notes_merge now leaves a note that still holds an open action (an unticked box, or a TODO, Blockers, Next or Open line, the same lines project_context_tidy lists) in docs/pending (include_open=true merges it too), and "Blockers: none" no longer counts as open. The untried checks and owner steps the notes named are copied below before the merge ([note](history.md)). Merge the pending notes on the live hub (project_notes_merge, 50 at a time); the one with an open action stays.

## DRILL

Owner: Claude Duet. Latest version: 1.162.0.

December 20 review, reliability item 5, 1.162.0: an unattended recovery drill (hubstore/recovery_drill.py) runs a disposable project through a lost claim, a computer shutting down, fallback to a second computer that resumes from the first one's draft, the first computer refused when it comes back, review, approval and a simulated deployment, and checks exactly one accepted result and one deploy; then it reads the task through the Work Log, the replay plan and the capacity view. It runs in a separate process with a data folder of its own; Board, Work Log, Recovery drill, or recovery_drill_run ([doc](recovery-drill.md), [note](history.md)). Run the drill on eg-server (Board, Work Log, Recovery drill) and read the live Work Log, replay and capacity views with real reports.

## OFFLINE

Owner: Claude Duet. Latest version: 1.194.0.

Longer-term features, OFFLINE, 1.194.0: an owner opts a desktop in with chosen projects; the offline pack holds summaries only (names, latest revision and its summary, open board tasks with versions; no files, secrets, keys, memories or agent answers, text redacted); drafts (comments, task edits of title, detail, size or priority, plans) queue in the desktop's own storage and sync when it is back; each draft id is taken once, so a second reconnect changes nothing; access is rechecked and revoked or removed projects discard drafts unsent; an edit on a changed task becomes one conflict resolved once; plans wait on the hub until someone adds them to the board; approvals and anything else are never replayed ([doc](offline.md), [note](pending/offline-1.194.0-2026-12-21.md)). Try on the desktop app with the network off.

## EXTLAB

Owner: Claude Duet. Latest version: 1.193.0.

Longer-term features, EXTENSION-LAB, 1.193.0: ext_check reads a plugin.json without installing it (accepted here or why not, permissions in words, compatibility per supported hub version naming the exact problem, lab evidence for that manifest, what changes from the installed version); ext_lab_run tries it in a separate process and data folder (install, turn on, widgets offered, jobs and agents add board work, a collector reads sample events and an unasked kind is refused), keeping evidence by manifest SHA-256 and hub version; ext_update_review shows a waiting update (GitHub or marketplace) next to the version in use; an update asking for more access waits for consent and the old version keeps running ([doc](extension-lab.md), [note](pending/extension-lab-1.193.0-2026-12-21.md)). Try with a third-party plugin.

## PEERJOBS

Owner: Claude Duet. Latest version: 1.192.0.

Longer-term features, PEER-JOBS, 1.192.0: the source hub's owner offers one time-limited job (1 to 72 hours) on approved files of the current revision, with instructions and an output contract; its key is restricted with no project, so it can only fetch the job and send one result (it lists no project, reads no other file, saves nothing, deploys nothing); fetches are recorded so a revoke says what already left; late, revoked, duplicate or off-contract results are refused and recorded; the result waits for the owner's review, and accepting can publish it as a file saved by the source hub; the partner takes the job into a project of its own holding only the approved files ([doc](peer-jobs.md), [note](pending/peer-jobs-1.192.0-2026-12-21.md)). Try between two real hubs.

## MODELPOOL

Owner: Claude Duet. Latest version: 1.191.0.

Longer-term features, MODEL-POOL, 1.191.0: off until turned on; only computers an owner consents for (their own on a multi-user hub); hosts online while their discovery report is fresh, none while paused; a request goes to a host where the model is loaded (two compatible requests share one), else one whose Ollama lists it and has room (GPU memory, or half the memory, minus loaded models; sizes from downloads and details); idle unload from the host's limits (5 minutes by default); the project's routing rules pick allowed computers; maintenance does not take a host busy with interactive work; a lost or paused host's work moves to another allowed host or waits with the reason; never a cloud fallback; the board's route order prefers a computer where the pool knows the model is loaded ([doc](model-pool.md), [note](pending/model-pool-1.191.0-2026-12-21.md)). Try with two real GPU hosts.

## CONTINUITY

Owner: Claude Duet. Latest version: 1.190.0.

Longer-term features, CONTINUITY, 1.190.0: recovery time (RTO) and acceptable data loss (RPO) per project; the last recoverable save is the newest revision at or before the newest backup, and saves since are work at risk; a target shorter than the backup schedule is flagged; a standby hub on PostgreSQL loses no saves; continuity_rehearse opens the newest backup (decrypted when encrypted) in a folder of its own in a separate process, measures the time to a checked restore and to the first verified task, and checks that a save built on a revision the restored hub never got is refused; projects that would miss, or cannot tell yet, are listed ([doc](continuity.md), [note](pending/continuity-1.190.0-2026-12-21.md)). Rehearse on the real hub's backup.

## DRIFT

Owner: Claude Duet. Latest version: 1.189.0.

Longer-term features, DRIFT, 1.189.0: an owner records a project's desired environment (Docker profile, internet allow list); the hub's own client, worker stack and worker image versions are the desired state for computers; drift_check keeps findings, verified fixed only when the computer reported after the finding; temporary exceptions (1 to 30 days, with a reason) are shown, not counted, and count again once expired; a reconciliation plan (restore, accept as desired, queue the computer's update, or leave) runs only when the owner approves it with a fresh sign-in; secret values and free text from computers are never read or shown ([doc](drift.md), [note](pending/drift-1.189.0-2026-12-21.md)). Try it on a real worker rebuild.

## INCIDENT

Owner: Claude Duet. Latest version: 1.188.0.

Longer-term features, INCIDENT, 1.188.0: failed scheduled tests, failed deploys, paused releases and alerts sent in are signals (repeats counted once); signals of projects that use one another become one incident; per project the last healthy revision and changes since; evidence kept apart from suspected causes; a suggested runbook; remediation (pause automation, or bring back the healthy revision when compatible) proposed and carried out only on an owner's approval with a fresh sign-in; closing takes a follow-up note ([doc](incidents.md), [note](pending/incidents-1.188.0-2026-12-21.md)). Try it with a real outage.

## RELEASESET

Owner: Claude Duet. Latest version: 1.187.0.

Longer-term features, RELEASE-SET, 1.187.0: one versioned release plan across projects, ordered providers first from the graph and contract files, each step with its revision, owners, contract users' compatibility, rollback limit (deploy/release.json) and the gates and Git actions that apply; a rehearsal runs each project's scheduled test in order, stops the later steps when one fails and keeps the earlier evidence, never sends a step twice, and waits for an owner's go or stop before an irreversible migration ([doc](release-sets.md), [note](pending/release-sets-1.187.0-2026-12-21.md)). Try it across real services.

## FIXTURES

Owner: Claude Duet. Latest version: 1.186.0 (client aihub-1.88.0).

Longer-term features, FIXTURES, 1.186.0 with client aihub-1.88.0: fixtures/<name>/fixture.json declares a fixture's version, synthetic dataset and disposable services (image, plain settings, data folder; no ports, host paths, privileges or real secrets); each instance is a private copy with its own dataset changes and its own volumes; a scheduled test runs with an instance (services on an internal network, no way out); resetting one instance removes only its volumes; expiry removes them too ([doc](fixtures.md), [note](pending/fixtures-1.186.0-2026-12-21.md)). Try it with real Docker on eg-server.

## TAKEOVER

Owner: Claude Duet. Latest version: 1.185.0.

Longer-term features, TAKEOVER, 1.185.0: a person takes a board task over: the worker's lease is revoked in the same transaction (its saves and reports are refused), its computer is told to stop, its recovery draft and staged change come along, the task is paused; one writer at a time holds the takeover with a token and a lease, every edit is kept on the hub, a lapsed hold can be claimed again with the draft intact and the old token refused; handing it back puts the correction (a diff) and instructions in the next worker's prompt, with nothing saved to the project ([doc](takeover.md), [note](pending/takeover-1.185.0-2026-12-21.md)). Try it on a real running task.

## REPRO

Owner: Claude Duet. Latest version: 1.184.0.

Longer-term features, REPRO, 1.184.0: from a failed scheduled-test run or a board task's last attempt, repro_plan names the revision, the image by recorded digest, the lockfiles, the test command and fixtures, and every missing input (no lockfile, image only by name or local id, secrets not sent, pruned revision); repro_start runs it on a chosen computer with no secrets, agents or models, as a run that stays out of the schedule's report, answers reproduced or not, and expires on schedule ([doc](repro.md), [note](pending/repro-1.184.0-2026-12-21.md)). Try it on a second real computer.

## MERGEQUEUE

Owner: Claude Duet. Latest version: 1.183.0.

Longer-term features, MERGE-QUEUE, 1.183.0: a project's merge queue tests waiting changes alone and then together in their intended order, each on a temporary revision (the latest revision with the changes' edits laid over it, run by one of the project's scheduled tests); a change that makes the combination fail is tested with each earlier change to find the incompatible pair, both are held and left intact with the failing test as evidence, unrelated changes go on, results go stale when the project moves on, and landing stays an approval ([doc](merge-queue.md), [note](pending/merge-queue-1.183.0-2026-12-21.md)). Try it with two real changes.

## SUPPORT

Owner: Claude Duet. Latest version: 1.182.0.

Ranked proposals, P2 SUPPORT, 1.182.0: a support bundle gathers the hub's version, worker versions, the flight recorder, the deployment gate and a board task's Work Log, redacted (secrets, private paths, emails, addresses and this hub's names replaced), previewed section by section on the hub; sections that can hold prompts, file contents or log text are off by default; export is a download, and the hub never sends it ([doc](support-bundles.md), [note](pending/support-bundles-1.182.0-2026-12-21.md)). Try it on a real failed task.

## SHADOW

Owner: Claude Duet. Latest version: 1.181.0.

Ranked proposals, P2 SHADOW, 1.181.0: a routing shadow run replays the board's recorded hand-outs under the current and a proposed routing policy with no provider call, and reports changed routes, policy violations, a known-cost range (unknown never counted as zero) and each changed route's quality from model evaluations, labelled unknown when none ran it, with the changed tasks suggested as an evaluation set; adopting is an explicit step that also needs accepting unknown quality and is refused when the rules changed since ([doc](routing-shadow.md), [note](pending/routing-shadow-1.181.0-2026-12-21.md)). Try it on the real board's hand-outs.

## PORTABLE

Owner: Claude Duet. Latest version: 1.180.0.

Ranked proposals, P2 PORTABLE, 1.180.0: setup packages carry one configured project to another hub (files at the latest revision, its setup as a project template, active decisions, automation policy, optionally the hub's profile, and what it needs from a computer), with no credentials, machine ids or history; preview, import under a new name, and undo ([doc](setup-packages.md), [note](pending/setup-packages-1.180.0-2026-12-21.md)). Try it between two real hubs.

## MEMORY

Owner: Claude Duet. Latest version: 1.179.0.

Ranked proposals, P1 MEMORY, 1.179.0: project decisions for agents with evidence, revision, owner and expiry; replaced and withdrawn ones kept in history and left out of new packets; a packet per board task with sources and token savings; access checked on each read ([doc](project-decisions.md), [note](pending/project-decisions-1.179.0-2026-12-21.md)). Add decisions to a real project and read a board prompt.

## QUEUE

Owner: Claude Duet. Latest version: 1.178.0.

Ranked proposals, P1 QUEUE, 1.178.0: the board's waiting tasks in a fair order (aged first, a person's work before maintenance, priority, projects in turns), slots kept for a person's work and a maintenance share, and Why on a waiting task with its limiting resource, estimate and what another computer changes ([doc](fair-queue.md), [note](pending/fair-queue-1.178.0-2026-12-21.md)). Look at Work Log, Queue during real board work.

## CONTRACTS

Owner: Claude Duet. Latest version: 1.177.0.

Ranked proposals, P1 CONTRACTS, 1.177.0: a provider's contracts/provides.json against consumers' contracts/uses files; Approvals names the consumer and test a change breaks and marks unchecked consumers unverified; rehearsals run a consumer's scheduled test with the candidate in a disposable container ([doc](contracts.md), [note](pending/contracts-1.177.0-2026-12-21.md)). Try it with one API project and one consumer.

## BISECT

Owner: Claude Duet. Latest version: 1.176.0.

Ranked proposals, P1 BISECT, 1.176.0: a scheduled test run on the saved revisions between a pass and a failure, halving the range, after an estimate of runs and time; a revision named only when both neighbours were run twice; a range with why for flaky, untestable or pruned revisions or a spent budget ([doc](bisect.md), [note](pending/bisect-1.176.0-2026-12-21.md)). Try it on a project whose scheduled test fails.

## CONTROL

Owner: Claude Duet. Latest version: 1.175.0.

Ranked proposals, P0 CONTROL, 1.175.0: a per-project automation policy for hand-outs, merges and deploys by themselves, a time window, spend caps (the project's routing caps) and stop conditions; a dry run explains each allow and denial; pause stops new side effects and lists what runs; resume checks again ([doc](automation-control.md), [note](pending/automation-control-1.175.0-2026-12-21.md)). Try it on a test project during a board run.

## DECISIONINBOX

Owner: Claude Duet. Latest version: 1.174.0.

Ranked proposals, P0 DECISION-INBOX, 1.174.0: Home shows one entry per incident with its repeats; each opens a review page (#decision/<key>) with the next safe action, risk, evidence, cost, who decides and history; defer, decline, approve; a newer revision voids an earlier look ([doc](decision-inbox.md), [note](pending/decision-inbox-1.174.0-2026-12-21.md)). Try it on a phone with a waiting repair.

## COSTLEDGER

Owner: Claude Duet. Latest version: 1.173.0.

Ranked proposals, P0 COST-LEDGER, 1.173.0: each board attempt's estimate, hold and reported cost reconciled once; duplicate, late and corrected reports; a retry its own attempt; unknown cost carried across restarts and months; Work Log, Cost ledger ([doc](cost-ledger.md), [note](pending/cost-ledger-1.173.0-2026-12-21.md)). Open it on the real hub after board work.

## RUNLIVE

Owner: Claude Duet. Latest version: 1.172.0.

Next delivery sequence, priority 4 (RUN-LIVE), 1.172.0 with client aihub-1.87.0: the roadmap's first demonstration on one always-on Docker computer: a disposable project with a regression, an approved scheduled test that catches it, a repair reproduced and verified on the host, a dropped reply and restarts that change nothing, one controller, one proposal and one decision in Approvals, no deploy and no provider call; Clean up deletes what it made ([doc](run-live.md), [note](pending/run-live-1.172.0-2026-12-21.md)). Run it on eg-server with client aihub-1.87.0 and "allow_drills": true, restart the receiver and the hub once during it, approve, Clean up.

## GRAPH

Owner: Claude Duet. Latest version: 1.170.0.

Next delivery sequence, priority 3 (GRAPH), 1.170.0: one revision's packages, tests, services, checks, releases and linked items, every edge with the file and revision or hub record behind it; a trace from changed files to packages, using projects, tests, services, checks and releases; two revisions compared; a project the caller may not read left out entirely; a drawing with focusable nodes and the same edges as a list ([doc](project-graph.md), [note](pending/project-graph-1.170.0-2026-12-21.md)). Open Work Log, Project graph in a real browser on two real projects, trace one file and compare two revisions.

## MAINTFIX

Owner: Claude Duet. Latest version: 1.168.0.

Next delivery sequence, priority 2 (MAINT-FIX), 1.168.0 with client aihub-1.85.0: opt-in per scheduled test; a failure reproduced on its revision (flaky ends it); a patch as a proposed change (board task with the output as data, auto-attached by repair id, or attached by hand); verified on the testing computer only by laying the patched files over the latest revision and running the failing check and the suite; Approvals lands it only while verified on the latest revision, a failed patch never, a spent budget blocks; landing and deploying stay separate ([doc](repair-proposals.md), [note](pending/repair-proposals-1.168.0-2026-12-21.md)). With aihub-1.85.0 on eg-server, turn repairs on for one scheduled test, break it on purpose, ask the board for a patch and approve it after reading the evidence.

## MAINTTEST

Owner: Claude Duet. Latest version: 1.167.0.

Next delivery sequence, priority 1 (MAINT-TEST), 1.167.0 with client aihub-1.84.0: a project's computer check run on a schedule (also on days without saves) on the first online of up to three computers, in a container of an image pinned to its digest with no network unless allowed, no Docker socket and no secrets; preview of the next three runs and overlapping CI before approval; each time recorded once before it is sent (no duplicate on replay, missed times recorded, the newest missed one run once); test failures kept apart from infrastructure failures, time-outs, skips and missed runs; results name the tested revision and never touch the checks before going live; commands bound at the first run, a change pauses the schedule ([doc](scheduled-tests.md), [note](pending/scheduled-tests-1.167.0-2026-12-21.md)). `aihub.py update` (aihub-1.84.0) on eg-server, add a check in a project folder there, approve one schedule and watch a pass, a failure and a missed run.

## INSTALL

Owner: Claude Duet. Latest version: 1.166.0.

December 20 review, larger proposal 4, 1.166.0 with client aihub-1.83.0: for one computer, what this hub's setup, a starter or a profile file needs (providers, local folders, secret names, plugins, GPU, Docker), each found or missing, and per role whether work runs on the computer, in its own network or leaves for a cloud service; a rehearsal on that computer in a blank folder that changes nothing and refuses and lists every connection that tries to leave, Ready only with nothing missing and nothing leaving, CPU-only as a note ([doc](install-checks.md), [note](pending/install-checks-1.166.0-2026-12-20.md)). `aihub.py update` (aihub-1.83.0) on a computer, then Installation check, Map it and Rehearse in a real browser.

## RELEASE

Owner: Claude Duet. Latest version: 1.165.0.

December 20 review, larger proposal 3, 1.165.0 with client aihub-1.82.0: per project, a stage computer where each revision runs first as a private stage before the homes get it; a watch of 1 to 120 minutes after a home went live; rules per service (rollback, pause, ignore); a rollback only to a revision that passed its watch with the same compose file and data schema (deploy/release.json), otherwise releases pause for the owner until resumed ([doc](release-safeguards.md), [note](pending/release-safeguards-1.165.0-2026-12-20.md)). `aihub.py update` (aihub-1.82.0) on the Docker computers, then set a stage computer and a watch for one project and save a change.

## EVAL

Owner: Claude Duet. Latest version: 1.164.0.

December 20 review, larger proposal 2, 1.164.0: versioned evaluation sets from finished board tasks (redacted replay records with the criteria the hub can check itself), run once per variant (roster entry, extra instructions, skills) in replay previews within a budget of runs, known spend and hours; a comparison of criteria met, run time, retries and known cost with its coverage, where a cheaper variant that meets fewer criteria loses on quality; adopting a variant's route into Setup and routing only after the owner confirms ([doc](evaluations.md), [note](pending/evaluations-1.164.0-2026-12-20.md)). Add two or three finished tasks with criteria to a set and run it on two real agents with a small budget.

## ACCEPT

Owner: Claude Duet. Latest version: 1.163.0.

December 20 review, larger proposal 1, 1.163.0 with client aihub-1.81.0: acceptance criteria per board task or item (file, text, check, claims, or marked by hand for one candidate only), read against the exact candidate and shown in the pop-up, the Work Log, Approvals and the worker's prompt; previews that run the candidate on a computer that allows Docker deploys, only on 127.0.0.1 with sample-data flags, taken down with their volumes when they expire, are stopped, their task ends or the candidate moves on ([doc](acceptance.md), [note](pending/acceptance-previews-1.163.0-2026-12-20.md)). Run `aihub.py update` on a Docker deploy computer (aihub-1.81.0), start one real preview and add criteria in a real browser.

## CARRY

Owner: Claude Duet. Latest version: 1.171.0.

Round-two big feature 8, 1.171.0 with client aihub-1.86.0: a handoff can take the sending computer's agent conversation along (Claude Code and Codex session files, OpenCode export and import, agents.<name>.carry for others), off by default: the project's owner ticks it, the receiving computer runs `modelswitch.py carry accept on`, the sender uses `send --with-conversation`. Cleaned of secrets and sealed for the receiving computer (X25519, HKDF-SHA256, SHAKE256 with HMAC-SHA256); the hub keeps what it cannot read, gives it once and deletes it; one person's keys only. Still to try: two real computers with real agents ([doc](conversation-carry.md)).

## Versions before 1.159.0

The start page's old Versions paragraph (hub 1.150.0 back to 1.138.0, one note each) is in AI_CONTEXT.md at revision 832 and in docs/releases/.

## Still to try, from the notes merged into docs/history.md

Each line is an untried check or a step for the owner that a pending note named, copied before the notes were merged (2026-12-20).
A note that still had an unticked box, a TODO, Blockers, Next or Open line stayed in docs/pending.

- **Allow from the alert - 2026-12-07 (Claude Duet)** (note allow-from-alert-1.72.0.md): Not tried: a real phone's push alert with its Allow button (Android and desktop Chrome show buttons; iPhone opens the page on tap); real Slack, Teams and Discord links; signing in from the link on a phone after the session ended; a real maintainer on their own page; PostgreSQL. The removal guard stays off on the real hub until the owner turns it on, so no real alert has carried the button yet.
- **Every board item broken into tasks first, and model lists for every agent - 2026-12-07 (Claude Duet)** (note board-breakdown-1.73.0.md): Untried: real agents' help and settings on Erek's computers (only fakes here), a real leader breaking a real item, the supervisor breakdown on a real computer.
- **Task groups, Pause and To do folds (hub 1.108.0), 2026-12-15** (note board-groups-pause-1.108.0.md): Untried: a real leader naming groups, a real OpenCode run of a group, the folds in a real browser at narrow widths.
- **Board reliability pass on a real item, 2026-12-14** (note board-reliability-pass-2026-12-14.md): Untried: the leader's combined review of a whole item, a change that no longer applies after a side-by-side task saves over its lines, and any computer other than eg-server running OpenCode tasks.
- **Code and UI review, skills for workers, internet allow list (hub 1.110.0, client aihub-1.55.0), 2026-12-15** (note board-review-skills-egress-1.110.0.md): Untried: a real OpenCode run with internet on, pip and npm through the proxy, OpenCode finding skills in the linked folder, a real leader's UI review.
- **Board: the tools the work needs, approved per project - 2026-12-08 (Claude Duet)** (note board-tools-1.87.0.md): Untried: a real leader listing tools, a real Claude Code run with the allow rules, a maintainer on a real multi-user hub, PostgreSQL.
- **Capacity, hub 1.160.0 (2026-12-20, Claude Duet)** (note capacity-1.160.0-2026-12-20.md): Not tried: real computers reporting free disk while real work fills it; the Add box hint in a real browser.
- **Compliance evidence, hub 1.118.0 (2026-12-15)** (note compliance-evidence-1.118.0-2026-12-15.md): Untried: a real browser at each width, a real auditor on a multi-user hub, PostgreSQL, a long real audit trail.
- **Which conversation comes back on each computer - 2026-12-07 (Claude Duet)** (note conversation-per-computer-1.70.0.md): Not tried: a real computer reporting to eg-server, the Start fresh click in a browser, Codex and OpenCode transcripts (they report no title of their own, so the first prompt's line is used).
- **Lessons loop, hub 1.119.0 (2026-12-15)** (note lessons-loop-1.119.0-2026-12-15.md): Untried: real reviews by real agents, a real browser at each width, PostgreSQL, a real alert on a phone, a real multi-user hub.
- **Phone alerts (hub 1.109.0), 2026-12-15** (note phone-alerts-1.109.0.md): Untried: a real Android phone and a real iPhone getting, tapping and silencing alerts.
- **Portable profiles, hub 1.151.0 (2026-12-16, Claude Duet, base 766)** (note profiles-1.151.0-2026-12-16.md): Not tried: a real browser, a profile moved between two real hubs, a rollback on the real hub.
- **Commit messages, release notes and full README runs - 2026-12-08 (Claude Duet)** (note readme-commit-release-notes-1.88.0.md): Untried: a real full run with screenshots (needs an agent on a computer with a browser such as Playwright with Chromium; Pillow for animated WebP), a real push with a refresh-written message, a real GitHub release opening with the notes. The hub's own GitHub push still waits for Erek's approval.
- **Automation recipes on routines, hub 1.150.0 (2026-12-16, Claude Duet, base 762)** (note recipes-1.150.0-2026-12-16.md): Not tried: a real browser, a real agent answering, a real proposal landing.
- **Roles and routing without code, first part: rules for where work goes, hub 1.149.0, client unchanged (2026-12-16)** (note route-rules-1.149.0-2026-12-16.md): Untried: a person setting rules in a real browser, real routing with real agents and computers, a spend cap with real prices, PostgreSQL.
- **Locks and the scratchpad from a terminal - 2026-12-07 (Claude Duet)** (note terminal-locks-scratchpad-1.69.0.md): Not tried: a person typing these on a real computer against eg-server, and Windows paths with drive letters inside a project folder.
- **Test gate, hub 1.159.0 (2026-12-20, Claude Duet)** (note test-gate-1.159.0-2026-12-20.md): Not tried: the parallel run inside eg-server's test container (its CPU count and memory decide the worker count), the gate script's new paths on eg-server (they need the pinned copy updated by hand), the Deploys panel in a real browser. (The parallel run has since passed on eg-server: 2,117 tests in 57 s at revision 829.)
- **Usage alerts and a person filter - 2026-12-07 (Claude Duet)** (note usage-alerts-1.71.0.md): Not tried: alerts reaching a real phone, Slack, Teams or Discord from eg-server; a real computer's usage-left report crossing a line; a real second person setting their own alerts; PostgreSQL.
- **Weekly memory check - 2026-12-07 (Claude Duet)** (note weekly-memory-check-1.80.0.md): Not tried: a real alert reaching a phone, Slack, Teams or Discord from eg-server; the weekly time passing on eg-server; a real second person getting their own check; PostgreSQL.
