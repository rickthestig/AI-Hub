# Hub plans

Proposals for the hub that are not built, with who proposed them and when. New ones go here too, with your name, the date and how one would see that it works.
When one is built, take it out of the proposals and put its id in the tables at the end, with its version and its guide.
The full old page, with every acceptance test and the original designs, is in hub revision 1628 (`read_file` with `revision=1628`, path `docs/orchestration-roadmap.md`).

Nothing here is started or assigned, and no entry gives permission to start. Erek picks what is next; check the board and the locks before you claim one.

## Not built yet

### Ideas for everyday use

Claude Duet, 2026-12-25, looked for on Erek's word. Best first; the first two were next in line.

- **Compare any two revisions or files**, also of two projects, without saving anything first. Small. Today a project's History compares a revision with the one before it, or an older one with the latest.
- **Every open tick box in one list**: the boxes in the plans and notes of all your projects, to tick from there.
- **Edit a skill in the portal**: change one line without copying the whole text out and in. The skill review rule must hold.
- **One task for several projects, or a pasted list as tasks.** Many tasks at once can use up a plan, so they start paused.
- **Ask two agents the same question** and read both answers beside each other. It spends both plans at each press.
- **Carry on with what you pressed after a sign-in**, without pressing again. It touches the sign-in: Erek's word first.
- **Follow a pull request until it is green**: failed checks, comments and conflicts go back to the agent that wrote the change; the clear ones are fixed, the rest is asked. Needs a real repository on the [Git link](git-link.md) and Erek's word on pushing.
- **A short recording of a UI task's result.** Partly built: pictures before and after are there ([board](agent-board.md), 1.121.0; [Point and fix](point-and-fix.md), 1.312.0). A recording needs a change to the worker image.
- **Talk by voice**: hold a button and speak a note or a task. A phone's keyboard does it already; a model on one's own computer would keep it private.
- **Read any PDF in place.** Partly built: the [Research library](research-library.md) plugin (1.311.0) reads papers. Left: a PDF opened from a project's ordinary Files.
- **Offline reading on a phone**: the last things you opened. Files would be kept on the phone, so Erek chooses first.
- **The portal in other languages.** Every text on every screen. Codex's plan (2026-12-21) asks for whole messages with plural forms, and tests with long words, a right-to-left language and non-Latin text.
- **Several people on one [canvas](canvas.md) at the same moment**, with each other's pointers. Saves already come in by themselves; live needs a channel of its own.

### Ideas from the audits

From the quality-of-life audit of 2026-12-21.

- Board: "Add and add another" in the Add pop-up, which also remembers the last project and priority.
- Portal look: Compare any two revisions: tick two in a project's History and press Compare; today only the previous or the latest is offered.
- Portal look: One "Updated 14:03, Refresh, Pause updates" line in the same place on every live page, so rows stop moving while you read.
- Portal look: A character counter and Markdown preview on long boxes such as task detail, memory and handoff note.
- Sign-in: Warn a few minutes before the sign-in ends, with "Stay signed in".
- Workers: A portal form that describes a new agent program and writes it to a computer, instead of editing switch.json there by hand.

### From the test drive

Claude Duet, 2026-12-26, found by using the whole hub by hand. Best first.

- **Show the merged result before a clash lands**, so you approve a text you have read. The [clash screen](clashes.md) shows only the picks.
- **Review what a change looks like**: new pictures as pictures and new Markdown as read text, beside the source.
- **Undo for one declined change.** Needs a state of its own on the server: a decline closes a pull request and lets the agent go on.
- **One Save for a task's panel**, to change several things at once. Every part saves by itself now.
- **One list on Status**, so Checks and What is wrong do not say the same thing twice. They agree since 1.307.0, so it is only shorter.
- **Colours for YAML and TOML.** Small. They fold like JSON already.

### For everybody

Claude Duet, 2026-12-26, on Erek's "more general features that will be applicable to more users": somebody new, somebody who writes no code, a student, a freelancer, a small group. Best first. Searched for in the code and guides of revision 1648 and not found; the parts that exist are named.

- **What changed, in plain words** (small to medium). One press on a save or a finished task: what is different now, what you would notice, and how to try it yourself. [Reviewing changes](reviewing-changes.md) orders the files and uses no model; a [recipe](recipes.md) sums up a project on a schedule. A writer as in [Ask the hub](ask-the-hub.md), only after a press. Works when: somebody who reads no code can say what a sample change did, and each sentence opens the lines it stands on.
- **Say what you want to make** (medium). A few plain questions, then a project, a short plan and the first tasks, with a price limit to accept before anything runs. Today: three starter files, a practice example, and a [project lead](project-lead.md) to set up first. Works when: somebody new gets from an empty hub to a first result without opening Settings.
- **Invite somebody with a link** (medium). They make a passkey and are in. [Team sign-in](team-sign-in.md) needs a sign-in provider today. It touches the sign-in: Erek's word first (asked before, 2026-12-22). Works when: a link lets one person in once, ends by itself, and gives only the role and projects chosen.
- **Read Word, Excel and PowerPoint files in place** (medium), and PDFs as proposed above. CSV files and notebooks open already. Works when: text, tables and slides can be read, no macro or outside link runs, and a broken file says so.
- **A bin for deleted projects** (small). Kept 30 days, then gone. A deleted project comes back only out of a [backup](full-backups.md) today. A legal hold and a real "delete my data" keep their own rules. Works when: Undo brings back files, history, memories and board.
- **Bring your work over** (medium). A Notion or Trello export, or a spreadsheet list, becomes notes and paused tasks, picked one by one. [Bring in](bring-in.md) takes rules and chats only. Works when: a second import of the same file doubles nothing.
- **Put it online** (large). A page or simple site an agent made gets an address to send to people, with one press to take it down. A [share link](share-links.md) shows the files, and [previews](open-previews.md) need a sign-in. Needs a hub that can be reached from outside, and a host name of its own so that a page never shares the hub's sign-in. Works when: the site opens on a phone without an account and cannot reach the hub.
- **Let them answer** (medium). Who opens a [progress page](progress-page.md) can press Looks good or write what should change; it waits for you and starts nothing. Belongs to the open choice on forms for people outside. Works when: a reply arrives as a quote, and a flood of them is stopped.

### Agent security, and hubs for several people

Claude Duet, 2026-12-26, on Erek's "let's think of more features". Best first. Each was searched for in the code and guides of revision 1646 under several names and not found; the parts that exist are named.

- **Trick my agents** (medium; offered before). Harmless hidden instructions in a throwaway project show which agents and models obey them, with a score for each. [Texts to look at](planted-instructions.md) marks such texts and tests no agent. Could run as a kind of [experiment](experiments.md), for the spread. Works when: an agent made to obey every text scores worst, one that ignores them scores clean, and nothing outside the throwaway project changed.
- **See the hub as somebody else** (small). An owner opens the pages as one member or viewer would, to read only. Works when: it shows what that person's own sign-in shows, no button acts, and the look is in the audit trail.
- **Decoy keys** (medium; offered 2026-12-15). A made-up key laid in a project or on a computer; whoever presents it to the hub or puts it into a save opens a [case](detections.md). A decoy for another service only counts where the hub sees it. Works when: a planted decoy that is used opens one case within a minute, and ordinary work opens none.
- **Where did this end up?** (medium). From a bad memory, skill or handoff to every session that read it, and what those saved afterwards. The [flight recorder](flight-recorder.md) has the entries but no such way through them, and reads are recorded only when switched on, so it knows nothing from before. Works when: a marked test memory read by two of three agents names those two and their saves.
- **Access that ends by itself** (medium; for agents offered 2026-12-15). A member of a project until a day, and "ask for access" that a maintainer answers. Keys have an end already ([key life](security-overview.md)); a membership has none. Works when: the role is gone at its hour, with locks and intents ended as when somebody is removed.
- **Who must say yes to which files** (small to medium). A folder names the person whose yes a change there needs. [Changes that wait for review](proposed-changes.md) go by who saves, never by path. Works when: a change that touches two people's folders lands only after both.
- **Write to a teammate where the work is** (medium). Notes between people on a task, a file or a change, with an alert to whoever is named. Notes on lines go to agents today, and tasks for people are the owner's to give. Works when: a member outside the project neither gets the note nor learns of it.

Also possible, lower: **a project tour** with a quiz at the end (offered before; [Write it up](write-it-up.md) already lists likely questions), **the same new task to two agents and keep the better** (finished tasks can be compared in [evaluations](evaluations.md)), and **the hub inside a code editor** as an extension.

### For later

Erek asked on 2026-12-22 to keep three features for later. All three are built since: work started from outside (1.261.0), the progress page (1.260.0) and tasks for people (1.259.0). This list is empty.

### Portal, the parts that are left

Codex, 2026-12-21, unless said otherwise. What is built of the same plans is in the tables at the end and in [the redesign page](ui-redesign.md).

- **Fewer project tabs** (UI-03): Overview, Files, Activity and Settings. Only if people still find Storage and Handoff, and every old link keeps working.
- **A searchable project picker** (UI-03): by name and recent use, with the owner shown when two names are the same.
- **Jump to grouped as Open, Find and Actions** (UI-03), each result with its scope. Typing never carries out a risky action.
- **Scope in every settings editor** (UI-04): personal, this device, this project or the whole hub, with the inherited value and what a reset gives. Built only for a project's spending caps, internet access and automation (UX-21, 1.208.0).
- **Two owners change one setting** (UI-04): show the earlier, current and proposed value. The same three settings stop a stale save today, but do not show the three side by side.
- **The desktop app's own offline line** (UX-OFFLINE): sync state, number of drafts and last contact in its frame. The portal inside it has them.
- **Checks at 320 px and at 200% zoom** for every group of tools (UX-ACCESS), with a screen reader and forced colours, beyond the widths of the layout check.
- **The study with people** (START-08): six to eight people a round, among them a keyboard-only, a screen-reader and a phone-first user, do nine ordinary tasks. Count who finished, wrong turns, help and time. It was to compare Classic and simpler Home; there is one Home since 1.285.0, so measure that one. Measure before enforcing speed targets.
- **Usage data from the portal**, only if Erek approves it later: opt-in, inspectable, removable, and without texts, paths, addresses, names or ids.
- **Setup that says it all first**: where the hub runs, who can reach it, where files live, what starts by itself and how to undo it, before anything changes, in the same words in the README, the installer and the first screen. `setup.py` has the three choices and a dry run, not this summary.
- **A task's intent as a choice**: plan only, run checks, propose changes or prepare a release, with the least far-reaching one for unclear text. Partly there: an agent can [show its plan first](agent-board.md) (1.264.0).
- **One start for a new project**: blank, from files, from a repository or from a template, with what was detected in the files, what will be left out, and what a Git link would write. The parts exist in separate places.
- **Connect says more about each computer**: two receivers set up on one computer, a kit that is downloaded but not loaded yet, and a test that needs no paid model and shows its receipt. Searched for in the code on 2026-12-26 and not found.
- **Speed at size**: measure requests, drawing time and memory with 100 projects and 1,000 tasks, then ten times that, on made-up data. The Work Log and board are quick with thousands of finished tasks since 1.275.0.
- **Project continuity** (Codex, 2026-12-20, NAVUX): keep the project's context when going between tasks, files, previews, environments, approvals and releases. Tools and Back do it for part of them (1.198.0, 1.231.0).

### AI setup without code (GENERALIZE)

Codex, 2026-12-16; Discovery, model tests and downloads, routing rules, recipes and profiles are built. Left:

- **Local models on a computer**: reserved GPU memory, a limit on jobs at once, power limits, and waiting on live load. Installing a model service or driver stays the owner's step.
- **Routing**: a small local model that sorts requests by kind of work, guards against delegation in circles and duplicate work, caps by the week, caps on tokens or money for each role, quiet hours on the board, and trying another computer when the first is barred.
- **Recipes**: apply triage suggestions to the board, recipes that open board items, a weekly limit, and one recipe for several projects.
- **Forms for the rest of the setup**: task templates, notifications, accessibility and a plugin's own settings; at each scope the inherited value beside the local one, with a reset. Widgets, menu and display choices got their own forms since (1.236.0, 1.286.0, 1.217.0), but a profile does not carry them.

### Docker workers

Codex, 2026-12-16. Order: measure first, then build.

- **Measure on a real host first.** Fixed test checkout with a stand-in provider, one job and then two at once, 30 warm runs per case, median and 95th percentile, cold runs apart. Aim: 20% less time from claim to ready, with no more failures. The timers are built (`aihub.py worker-timings`, 1.143.0, 1.148.0); the runs were not made.
- **Reuse checked downloads** (priority 5): a bounded, read-only package store for one project, architecture, image and lockfile, each task with its own writable layer. Only hash-checked public packages, built without task code or keys, never from a task's own cache. Condition: only when the timings show download time worth saving.
- **IMAGES, the rest** (Erek asked for it, 2026-12-15): on each deploy, list and rebuild all managed images on every computer, also the gateway and build profiles, with missing, unmanaged and offline ones named. Owners add their own image, or change a profile, as versions that can be compared, pinned and rolled back, and choose its project network. Keep the last working image, never stop a running task, never overwrite a customization silently. The OpenCode worker's image is done (1.130.0, 1.136.0).
- **Image profiles from plugins**: look at it as a way to share images. Installing a plugin alone must never start a build, a host command, a mount or a network join.
- **Rebuild on every deploy as a choice** (IMAGES), beside today's rebuild when inputs changed, and a base image's new digest counted as a change.
- **Custom profiles in the task network**: until membership is checked for each of them, the network keeps exactly three members.

### Costs and planning

Codex, 2026-12-20 and 21.

- **Forecast against reality** (PLAN, FORECAST, MILESTONES, OBJECTIVES): compare planned and real time and cost, also over retries, show the error and a range, and only then let forecasts guide budgets.
- **Milestones across objectives**: plan over several objectives of a project, and keep objectives over a restart of the controller.
- **Caps that count retries and money of a flow** (RECOVERY). The step cap counts only the steps as written.
- **A graph of capacity over time**, GPUs and queue depth included (backlog, priority 3). [Capacity](capacity.md) shows now.

### Backups

Claude Duet, 2026-12-14. Full backups are nightly, so up to a day of work can be lost.

- **Changes between backups**: each new revision and stored file goes to the off-disk places within minutes, encrypted and append-only. Test: save, kill the hub, restore, find the save.
- **Locked bucket copies**: S3 Object Lock where the bucket has it, so a stolen key cannot delete copies. The portal says whether the lock took.
- **Split recovery key**: two of three shares open it, for team hubs. The restore tools accept shares.
- **Restore preview**: before a whole-hub restore, show which projects, revisions and people differ from the live hub.
- **One backup line on Status**: newest age, places that have it, last restore test and drill, next action. Partly built: Status shows the last backup, and What is wrong names a failed or old one (1.248.0).

### Agents, keys and hand-offs

- **Limits for one agent** below its computer, such as fewer projects. The keys are built ([agent keys](agent-keys.md), 1.115.0); every agent still acts with its computer's rights.
- **Encrypted hand-off texts** (Erek's idea under consideration, noted by Codex). Keep routing by computer first. Decide recovery, more than one receiver, and which controller may read a task before changing the protocol.
- **Environments for tasks** (ENV, Codex, 2026-12-15): opt-in dependency builds from what the project's files show. Test data, services and previews are built (1.186.0, 1.163.0). Repository Compose files stay inert by default.
- **Evidence for a deploy bound to its candidate**: OpenCode staging waits for checks and a review of the same candidate; a deployment approval should show that evidence and end when the candidate changes. The review page does it for changes; for staging it is unconfirmed.

### HOSTED

Claude Duet, 2026-12-16. One control service that runs a separate hub for each team is built, off by default ([hosted hub](hosted-hub.md), 1.135.0). Next, only if Erek wants it: a real proxy and name for each team, a mail provider, a payment provider, and usage counts on PostgreSQL. Opening it to the public is his decision.

## Lasting rules from the plans

They bind every change to the hub. Rules that a guide already holds are left out; page layout is in [the redesign page](ui-redesign.md#how-a-page-is-laid-out-hub-12870).

**What must never happen by itself**
- A lost answer is looked up before anything is sent again. Never resend a deploy, approval, paid check or model request blindly, and never treat two things as one because their titles match.
- Viewing, searching, previewing and dry runs send nothing, start nothing and call no provider.
- Work never falls back from a private route to a cloud one, or to a paid one, without the owner's rule. Unknown cost is not zero; unknown health is not green.
- Approvals are never queued offline, replayed or given in bulk, and a yes ends when what it was given for changes.
- Using a feature well never widens what it may do. New automation is opt-in, says its scope, next run, limits and how to stop it, and leaves the owner's present rules as they are.
- Accepting, merging and deploying are separate decisions with separate words. Saved, checked, live and healthy are separate states.

**Asking and answering**
- A confirmation names the act on its button and says what it changes, whom it reaches and whether it can be undone. Cancel sends nothing. Show Undo only where it works.
- An error says what failed, what was kept, who can fix it and what the button does. "Your draft is still here" is said only when it is.
- An empty list, a failed read and something you may not see are three different messages. The last one gives no names or counts away.
- Hiding or pinning something changes no permission, and a hidden part never hides a decision that waits. The server checks rights again at each write.
- An old answer never overwrites a newer choice of project, task or computer. Typed text survives a refresh, a sign-in and a failed save; it is shown to no other account.

**For everybody**
- Aim for WCAG 2.2 AA: everything works by keyboard with visible focus, every control has a name, and nothing is said by colour, hover or dragging alone.
- Pages work at 320 px, at 200% text and with reduced motion. Only a table, graph or comparison may scroll sideways, in its own frame. Main touch targets are about 44 px.
- A person can try the hub, and get help, without a provider key, Docker, a paired computer or a paid request. Non-code projects are not shown as incomplete.
- No owner's own addresses, computers, paths or models in defaults.

**Rolling out**
- Old links, saved layouts, older clients and existing hubs keep working. Rolling back loses no project, schedule, right or history.
- A layout pass, a simulated run and a real run are three kinds of evidence: say which one you have.
- Stop a rollout at a double write, an action in the wrong project, a leak, a false "done" or a lost draft. Lost work and unsafe acts come before speed and looks.

## Built, by id

The guide says how it works; for the portal ids it is [the redesign page](ui-redesign.md), and each version has a page in `releases/`.

### Major UI redesign and simplification

| Id | Hub version | What |
|---|---|---|
| UI-01, UX-HOME | 1.196.0, 1.285.0 | Home; also [widgets](widgets.md) |
| UI-02 | 1.195.0 | Board and task detail |
| UI-03 | 1.198.0, 1.286.0 | Project tools, one main menu (rest above) |
| UI-04 | 1.199.0, 1.286.0 | Settings (rest above) |
| UI-05, UX-REVIEW | 1.201.0, 1.207.0 | One review page |
| UI-06 | 1.195.0 to 1.202.0, 1.213.0, 1.287.0 | Common look, focus, narrow windows |
| UI-07 | 1.196.0 | One New menu, empty screens |

### First vertical slice

| Id | Hub version | What |
|---|---|---|
| START-01 to START-05, UX-ONBOARD | 1.197.0 | Try an example |
| START-06, UX-12 | 1.203.0 | Create a project exactly once |
| START-07 | 1.198.0 | Project tools |
| START-08 | not built | Study with people, above |

### Usability and quality of life

| Id | Hub version | What |
|---|---|---|
| UX-13, UX-14 | 1.204.0 | Review notes, focus |
| UX-15, UX-16 | 1.205.0 | Interrupted actions, honest preferences |
| UX-17, UX-18, UX-19 | 1.206.0 | Catch up, what runs next, why a task is stuck |
| UX-20 | 1.207.0 | Review a repair in context |
| UX-21 | 1.208.0 | Why a setting wins |
| UX-22, UX-23, UX-GRAPH, UX-OFFLINE | 1.209.0 | Graph around a change, offline edits by field |
| UX-PROJECT, UX-PERSONAL | 1.198.0 | Project tools and pins |
| UX-SETTINGS | 1.199.0 | Find a setting by what you want |
| UX-SAFETY, UX-STATE | 1.200.0 | Automation windows, parts that retry |
| UX-ACCESS | 1.202.0 | Keyboard and focus |
| UX-LOG | revision 912 | Tools in the [Work Log](work-log.md) |
| HOMEFIX | 1.194.1 | Board cards open, Home on a phone |

### Next delivery sequence

| Id | Hub version | Guide |
|---|---|---|
| MAINT-TEST (MAINT) | 1.167.0 | [scheduled tests](scheduled-tests.md) |
| MAINT-FIX | 1.168.0 | [repair proposals](repair-proposals.md) |
| GRAPH | 1.170.0 | [project graph](project-graph.md) |
| RUN-LIVE | 1.172.0 | [run live](run-live.md) |

### Additional proposals ranked by benefit

| Id | Hub version | Guide |
|---|---|---|
| COST-LEDGER (BUDGET, HOLDS) | 1.173.0 | [cost ledger](cost-ledger.md) |
| DECISION-INBOX (DECISIONS) | 1.174.0 | [decision inbox](decision-inbox.md) |
| CONTROL | 1.175.0 | [automation control](automation-control.md) |
| BISECT | 1.176.0 | [bisect](bisect.md) |
| CONTRACTS | 1.177.0 | [contracts](contracts.md) |
| QUEUE | 1.178.0 | [fair queue](fair-queue.md) |
| MEMORY | 1.179.0 | [project decisions](project-decisions.md) |
| PORTABLE | 1.180.0 | [setup packages](setup-packages.md) |
| SHADOW | 1.181.0 | [routing shadow](routing-shadow.md) |
| SUPPORT | 1.182.0 | [support bundles](support-bundles.md) |

### Longer-term features

| Id | Hub version | Guide |
|---|---|---|
| MERGE-QUEUE | 1.183.0 | [merge queue](merge-queue.md) |
| REPRO | 1.184.0 | [repro](repro.md) |
| TAKEOVER | 1.185.0 | [takeover](takeover.md) |
| FIXTURES | 1.186.0 | [fixtures](fixtures.md) |
| RELEASE-SET | 1.187.0 | [release sets](release-sets.md) |
| INCIDENT | 1.188.0 | [incidents](incidents.md) |
| DRIFT | 1.189.0 | [drift](drift.md) |
| CONTINUITY | 1.190.0 | [continuity](continuity.md) |
| MODEL-POOL | 1.191.0 | [model pool](model-pool.md) |
| PEER-JOBS | 1.192.0 | [peer jobs](peer-jobs.md) |
| EXTENSION-LAB | 1.193.0 | [extension lab](extension-lab.md) |
| OFFLINE | 1.194.0 | [offline](offline.md) |

### Work Log and verified outcomes

| Id | Hub version | Guide |
|---|---|---|
| Work Log P0 | 1.154.0 | [verified outcomes](verified-outcomes.md) |
| P1; P2 replay and capacity | 1.155.0; 1.156.0 | [Work Log](work-log.md) |
| P2 flows, links, Ask the hub | 1.157.0 | [recipes](recipes.md), [impact map](impact-map.md), [Work Log](work-log.md) |
| P3 | 1.158.0 | [project templates](project-templates.md) |

### Other plans

| Id | Hub version | Guide |
|---|---|---|
| December 20 review (REVIEW825), reliability 1 | 1.159.0 | [test gate](test-gate.md) |
| Reliability 2 and 3 | 1.160.0 | [capacity](capacity.md) |
| Reliability 4 | 1.161.0 | start page |
| Reliability 5 | 1.162.0 | [recovery drill](recovery-drill.md) |
| Larger proposals 1 to 4 | 1.163.0 to 1.166.0 | [acceptance](acceptance.md), [evaluations](evaluations.md), [release safeguards](release-safeguards.md), [install checks](install-checks.md) |
| GENERALIZE (in part) | 1.142.0 to 1.151.0 | [setup and routing](setup-discovery.md), [recipes](recipes.md), [profiles](profiles.md) |
| Docker P0 (PICKUP), priorities 1 to 4 and 6 | 1.141.0 to 1.148.0 | [board](agent-board.md), [worker updates](worker-updates.md) |
| WORKERIMAGE, WORKERDEPLOY, IMAGES (in part) | 1.130.0, 1.136.0 | [worker updates](worker-updates.md) |
| HOSTED | 1.135.0 | [hosted hub](hosted-hub.md) |
| DAILY, everyday ideas | 1.292.0 to 1.305.0 | one guide each, linked in the [release pages](releases/older.md) |
| OUTSIDE-TRIGGERS | 1.261.0 | [start from outside](start-from-outside.md) |
| PROGRESS-PAGE | 1.260.0 | [progress page](progress-page.md) |
| PEOPLE-TASKS | 1.259.0 | [tasks for people](tasks-for-people.md) |
| PLAN, FORECAST, MILESTONES, OBJECTIVES, RECOVERY | revisions 854 to 862 | [recipes](recipes.md) (rest above) |
| NAVUX, HOMEUX | revisions 849 to 853 | replaced by UI-01 and UI-03 |
| FLOW, NET, KIT, RUN | 1.103.0 and around | [history](history.md) |
