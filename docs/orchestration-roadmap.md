# Hub plans

## Current UI priorities after revision 931

Codex review, 2026-12-21. **Start with safe project creation after a lost response.** Then make review and navigation dependable across refreshes, small screens and shared computers. This section updates the order of work in the [original onboarding plan](#next-steps-for-an-intuitive-hub) and the [redesign](#major-ui-redesign-and-simplification). It is a planning update. The checks below are acceptance criteria, not reported test results.

### What changed since the previous plan

Revision 931 was live when reviewed. The following eight releases are documented in [UI implementation notes](ui-redesign.md). Preserve these paths and test the gaps before introducing replacement screens.

| Delivered by Claude Duet | Keep | Remaining work |
|---|---|---|
| 1.195.0 Board | Board and List, task summaries, previous and next, low-risk selection | Keep a user's reading position and selection when the queue changes. Verify touch and keyboard on real devices |
| 1.196.0 Home (one Home since 1.285.0, Erek's choice) | Optional simpler Home, grouped attention, separate loading and retries | Test whether people notice decisions and understand which work continued. Keep Classic and existing widget layouts available |
| 1.197.0 Example | In-memory link repair, starter retry and an initial lost-response check | Replace name and timestamp inference with a server-confirmed creation receipt. Measure unaided completion |
| 1.198.0 Project tools | Scoped shortcuts, pins and protection against late results | Carry context into other screens and recover gracefully when browser storage is unavailable |
| 1.199.0 Settings | Search by intent, with permission-aware destinations | Show scope, effective values, inheritance and reset consequences before reorganizing categories |
| 1.200.0 Automation and Work Log | Exact end times, time zones, upcoming windows and isolated panel retry | Verify real clock changes. Make a schedule's recent and next activity understandable together |
| 1.201.0 Review | Decision summary, distinct outcomes, stale-evidence guard and tab-local notes | Compare evidence side by side and distinguish private notes from a request sent to the author |
| 1.202.0 Access | Escape clears search and dialog focus returns to its origin | Handle repeated button labels, removed rows, rapid key presses, zoom and assistive technology |

### First change to implement

**UX-12 · Confirm creation exactly once · P0 · completes START-06.** In `static/js/projects.js`, the current recovery path searches for the first same-name project updated since five seconds before submission. A matching name cannot prove which request created a project. A failed lookup also cannot prove nothing was saved. This is a code-review finding. No production failure was induced.

1. Generate one request ID per intentional submission. Keep the same ID through retries. A separate deliberate creation gets a different ID even with an identical name. Do not use a project title or browser time as identity.
2. Extend the existing create operation. Bind the receipt to the authenticated caller, Hub, operation and normalized input. Commit project creation and its receipt together. Return the original project ID on an identical replay. Reject a changed payload for the same ID. Check current access before returning any project details.
3. Represent three results in the form. **Created** opens the confirmed project. **Not created** offers a corrected submission after a definitive rejection. **Still checking** keeps the form and offers a read-only status check. If the server is older or a receipt expired, show recent activity for manual reconciliation. Never silently select a name match.
4. Treat starter files as a second, independently verified step. Read the confirmed project's manifest first. If the intended files already match, finish. If a later edit exists, show a comparison. If the response was lost, do not write again until the prior outcome is known.
5. Test two tabs, two users with identical names for their projects, delayed visibility, clock differences, cancellation, logout, a restart after commit, permission loss and a lost starter response. Assert one project per intent, no wrong-project file writes and no cross-account receipt disclosure. Test both supported database paths and an older client.

**First demonstration.** Interrupt the connection just after the server creates a project. Create a second project with the same name from another browser. Reconnect the first browser and finish the starter files. Show both project IDs in the test evidence and prove only the intended one received the files.

### Keep work intact through interruptions

| Priority and ID | Proposed improvement | Acceptance test |
|---|---|---|
| P0 UX-13 | **Protect review drafts.** The review surface stores notes by decision key in session storage and ignores storage failures. Scope drafts by account, Hub and decision. Attach the evidence version, label private notes clearly and show when storage is unavailable. Offer an explicit discard action. | Deny storage, refresh evidence, reauthenticate and switch accounts in one tab. Preserve permitted text during redraw, warn before losing an in-memory draft, never show another user's text and never submit a private note implicitly |
| P0 UX-14 | **Return to the right control.** Resolve focus by stable task, project and action identity before matching a label. Exclude controls hidden by an ancestor. If the row disappeared, focus the list heading or next relevant item and announce why. | Open the second of three identically labeled Review buttons, reorder the list, remove the source and close. Test both with and without removal. Two quick Escape presses clear the query and then dismiss only the intended dialog |
| P0 UX-15 | **Explain interrupted actions consistently.** Reuse UX-12's receipt behavior where the server supports it. Give retries, approvals, pairings and deployments an explicit pending-outcome view with a read-only Check status action. | Disconnect after each write, open a second tab and reconnect. One server result is reflected in both views. Unsupported operations stay visibly uncertain. No second paid task or deployment starts automatically |
| P1 UX-16 | **Make preferences honest.** Project pins and Home layout currently depend on browser storage. Keep an in-memory preference if persistence fails. Explain whether a choice lasts for this visit, this browser or the account. Keep shared-device preferences isolated. | Block storage, pin a tool, reopen Tools and switch Home layouts. Both choices work for the visit. Reload explains any reset. Revoking a grant removes the tool from visible shortcuts |

### Make the next decision obvious

| Priority and ID | Experience to build | Acceptance test |
|---|---|---|
| P1 UX-17 | **Catch up since my last visit.** Add one expandable Home summary for completed work, new blockers, changed spending and decisions made since the user's last acknowledged point. Link to existing incidents and Work Log filters. | A user returning after two days sees one incident for repeated failures. Opening a second tab or receiving a partial response does not mark unseen events read. The user can choose Mark reviewed or Undo |
| P1 UX-18 | **Explain what will run next.** Show a chronological preview of scheduled checks, maintenance and deployment windows beside active work. Explain skipped occurrences, time zone, host, capacity and policy conflicts. | Two schedules overlap on one eligible machine during a clock change. The preview identifies the conflict, shows times in both zones and labels estimates. Viewing it sends nothing |
| P1 UX-19 | **Make a stalled task actionable.** Use one blocker explanation across Home, Board and task detail. Show evidence age, who can resolve it, one safe next action and whether the task can continue if this device goes offline. | Compare a healthy quiet worker, stopped receiver, budget hold, pending approval and missing local mount. Give a different next action for each. Unknown host evidence must not imply the desktop can be turned off |
| P1 UX-20 | **Review a repair in context.** Pair base and candidate results by check identity, revision, environment and age. Add Request changes with a separately composed message and a preview of the recipient. Explain rollback limits before approval. | Change a test definition and rerun only part of the suite. Label incomparable and missing evidence. The reviewer can send feedback without sharing their private note, accepting the patch or deploying it |
| P1 UX-21 | **Show why a setting wins.** Add an effective-value panel to budget, network and automation settings first. List contributing policies, permitted override, affected jobs and reset result. Use the same evaluator as execution. | A member finds a locked setting through intent search and sees the authorized request path. An owner previews a reset, a concurrent change arrives and the stale save is stopped without losing edits |
| P2 UX-22 | **Compare a task across views.** Let a person open a changed file, its one-hop graph, related test evidence and review, then return to the same file and selection. Keep graph and list filters synchronized. | Use keyboard only, a 320 px viewport and an account missing one linked project. Both representations agree without leaking hidden names or totals. Old revisions remain labeled throughout |
| P2 UX-23 | **Reconcile offline edits visually.** Show the saved base, local draft and current server value for each changed field. Separate harmless non-overlap from genuine conflict. Allow copying the permitted draft before discarding it. | Edit one title offline while another member edits the same title and an unrelated field. Reconnect twice. Resolve only the conflict, preserve the unrelated change and never replay a decision or expose revoked data |

### Delivery order and release evidence

1. **Protect work first.** Complete UX-12 through UX-15. Reuse the project creation, review, access-key and interrupted-request tests. Keep a compatibility path for older servers. Release each change independently.
2. **Make progress legible.** Pilot UX-16 through UX-19 on simpler Home and the Board list. Keep existing layouts intact. Validate the same task across a phone, a desktop and a receiver on another machine.
3. **Finish decisions and settings.** Deliver UX-20 and UX-21 before removing old menus or adding new navigation defaults. Carry forward UX-GRAPH and UX-OFFLINE under UX-22 and UX-23. Retain old routes until each role has a verified replacement.
4. **Run the deferred START-08 study.** Compare Classic and simpler Home in alternating order using equivalent synthetic projects. Ask participants to resume a job, explain an interruption, request a change, find a setting and recover a draft. Record assistance, wrong turns, time and whether the person correctly predicted the effect. Measure a fresh account separately from an upgraded one.

For each increment capture the revision, role, browser, host, dataset, failure injected, expected result, observed result and fallback. Include phone normal and desktop-site mode, 320 CSS pixels, 200% zoom, keyboard-only navigation and one screen reader. Automated layout checks and manual results are separate evidence. Stop rollout on a duplicate write, wrong-project action, unintended information disclosure, false assurance of completion or silent loss of a draft. Keep the [existing targets](#usability-research-and-measurement) until real measurements justify changing them.

## Next steps for an intuitive Hub

Planning proposal by Codex, 2026-12-21. Baseline is revision 914 with HOMEFIX at 915 included in the regression plan. **Start with a useful result on Home.** A new user should be able to explore a sample, see a change, understand why it is safe and leave with no cleanup. Someone returning should immediately see what changed, what needs a decision and where to resume. The complexity belongs in the Hub's checks and recovery paths.

**Status.** Original design and acceptance criteria. See [current implementation and remaining work](#current-ui-priorities-after-revision-931) before claiming a ticket. Targets remain proposed until measured. Existing role checks, budgets, approvals and deployment rules remain authoritative. This section orders the [eleven usability items](#usability-and-quality-of-life) and adds the missing work from installation to sustained use. Keep implementation evidence in the existing tracking system. Do not count a shipped control as a successful user journey until someone has completed it.

| If you are working on | Start here |
|---|---|
| Major UI fixes and simplification | [Redesign plan](#major-ui-redesign-and-simplification) and [rollout order](#ui-delivery-and-evidence) |
| The first implementation | [First vertical slice](#first-vertical-slice) and [delivery sequence](#delivery-sequence-and-handoffs) |
| A clean install or migration | [Entry paths](#entry-paths) and [installation and account setup](#installation-and-account-setup) |
| Home, Projects, navigation or Settings | [Screen contracts](#screen-contracts) and [settings and terminology](#settings-and-terminology) |
| Pairing, agents, Docker or approvals | [Readiness](#readiness-for-the-selected-action) and [first real task](#first-real-task-and-review) |
| State, client compatibility or failure handling | [State model](#state-and-recovery-contract) and [failure matrix](#failure-and-recovery-matrix) |
| UX verification and launch | [Inclusive design](#inclusive-interaction-and-visual-design), [research](#usability-research-and-measurement) and [release gates](#release-gates-and-rollback) |

### First vertical slice

**Demonstration to build first.** On a clean account, a person who has never used an agent chooses **Try an example**, corrects a broken documentation link in a simulated project, compares before and after, sees the local check pass, and chooses **Start my project** or **Finish**. Repeat on a phone, with no computer paired, no Git account, no Docker, no provider key and no AI requests. Closing halfway must be harmless.

1. On Home show one welcome card. Title **What would you like to do?** Primary action **Try an example**. Also offer **Start a project** and **Open existing work** where authorized. A quiet **Skip for now** leads to the usual Home. No forced tour or carousel.
2. Use a bundled, read-only fixture inspired by the [demo Hub](demo-hub.md). Keep the example in browser memory with a persistent **Practice project** label. Never switch a real Hub into public demo mode. Do not fetch a repository or register the sample as a real project.
3. Show a one-sentence task, “The Getting started link points to a page that doesn't exist.” Display the sample file list and one highlighted line. **See proposed fix** reveals a one-line diff. Explain a revision as a saved version. Show what would happen on a real project.
4. **Check the change** runs a deterministic check over fixture data only. Verify that the new target exists. A deliberately wrong fixture must fail the same check. Identify this as a sample check, with no claim about a live agent or production health.
5. **Accept in example** updates the in-memory view. **Undo** restores the previous link. Distinguish accepting a change from deploying it. Finish with “You reviewed a change and checked the result. Nothing was published.”
6. **Start my project** opens the existing creation form with an empty name. **Finish** discards the fixture. **Try again** resets it. Reloading the example starts over with an explanation. Never copy practice files into a real project implicitly.
7. Instrument the test harness to fail on any mutating RPC, worker dispatch, connector grant, provider request, deploy or persistent storage of example content. A separate, explicit dismissal preference may be saved when the user chooses it. Run with the ordinary device and billing endpoints unavailable.

**Why this slice comes first.** It exercises Home, project context, the review vocabulary, back navigation, keyboard access, narrow layouts and recovery without making a provider or infrastructure decision a prerequisite. Keep the reusable components when replacing the sample with real evidence.

### Entry paths

Evaluate the requested destination first, then identity and access, then existing work and readiness. A missing permission, a filtered empty list and a genuinely empty Hub have different meanings.

| Arrival | First useful action | What stays out of the way | Completion evidence |
|---|---|---|---|
| Curious visitor | Try the isolated public demo if one is explicitly hosted, or read a walkthrough | Real project names, device pairing and owner controls | Can describe a task, review and deployment as separate steps |
| First owner, laptop only | Choose a local install, secure the account and try the example | Domain, agents, GPUs, billing and team invitations | Sample passes with no external dependencies |
| First owner, server install | Select the host, confirm intended access and verify how to return | Production deployment, provider selection and automatic updates | Owner can reconnect to the correct Hub after closing setup |
| Invited contributor | Open the shared project or assigned task directly | Owner tutorial and global setup warnings | Can identify permitted actions and request missing access |
| Reviewer or read-only member | Open the supplied change, evidence or report | Editing and setup actions outside the role | Cannot infer hidden projects, jobs or secrets from counts or search |
| Returning user | Resume the last permitted project or review the most urgent decision | Completed setup steps and repeated tips | Returns to the same revision, filter and task where still valid |
| Existing Hub after upgrade | Preserve navigation, widgets, dismissed prompts and saved routes | Forced onboarding and changes to permission defaults | Upgrade and rollback preserve the prior working path |
| Restoring or migrating | Choose [restore](start-from-backup.md) or [import a setup package](setup-packages.md) with a clear scope comparison | Sample creation and automatic resumption of old jobs | Sees which settings, hosts and credentials still need attention |
| Offline or reconnecting | Review allowed cached summaries and pending drafts | Actions requiring live authority | Drafts and conflicts are visible. Approvals never queue offline |
| Experienced operator | Jump directly to a project, host, CLI instructions or Settings | Mandatory beginner questions | Existing bookmarks and automation still work |

### Installation and account setup

**Use the same choices in the README, installer, first-run screen and help.** Present the intended outcome before the implementation. Keep exact commands available behind **Show commands**. Preserve existing command-line operation and dry runs.

| User choice | Existing mechanism | Check before proceeding | Recovery path |
|---|---|---|---|
| Only on this computer | `python setup.py host` | Supported runtime, writable data location, free port | Offer another port or location. Show the local address and restart instructions |
| Local Docker installation | `python setup.py local` | Docker engine reachable, Compose usable, required disk space | Distinguish missing CLI, stopped engine, permissions and unavailable virtualization. Offer host mode without changing firmware or OS settings |
| My own server and domain | `python setup.py domain` | Domain, intended exposure, ports, persistent storage and reachable HTTPS endpoint | Identify the failing check. Keep remote publishing closed until confirmed. Preserve any existing proxy configuration |
| Join an existing Hub | Existing portal address and invitation or pairing flow | Correct Hub identity, account and URL including any base path | Return to address entry without starting a second installation |
| Restore an existing Hub | Existing backup restore workflow | Backup identity, destination, compatibility and overwrite risk | Offer an isolated rehearsal and a route back to the current install |

- Before changing anything, display **Where it runs**, **Who can reach it**, **Where files live**, **What starts automatically** and **How to undo this**. Keep paths copyable. Validate paths containing spaces and non-ASCII characters.
- After installation give one verified URL, including any path prefix. Offer **Open Hub**, **Copy address** and **Troubleshoot connection**. Distinguish the address on the server from one usable on another device. Do not assume localhost refers to the remote host.
- Preserve one-time setup codes, passkeys and existing password plus authenticator paths. Explain which machine holds the code, how expiry works and how to recover. Keep codes and credentials out of URLs, logs, analytics, screenshots and support exports.
- Let the owner verify a recovery method before relying on unattended operation. Make recovery, backups and update policy discoverable later. Never block the unbilled example on an unrelated admin decision.
- Reconcile the [setup guide](setup-guide.md) with Home. The current offer targets Projects and the full guide includes ten owner topics plus team choices. Reuse its eligibility, skip and completion records. Offer the next relevant topic in context, with **All setup options** for the full guide.
- Show a plain-language comparison of the installed access policy and more restrictive choices before granting real access. A mode change must list affected people, devices, keys and automation. Existing installations keep current behavior. Changing product defaults requires a separate reviewed decision.

### Screen contracts

Each surface answers one question. Keep the primary action stable while background panels load. Every secondary action must have a predictable return path. The labels below are proposed UI copy.

| Surface | Question | Always visible | Reveal on demand |
|---|---|---|---|
| Home | What should I do next? | Resume work, new project or task, decisions that block progress, connection status | Optional widgets, activity history and dismissed guidance |
| Projects | Where is my work? | Search, recent or pinned projects, last meaningful change and status | Archived work, bulk actions, templates, imports and sharing |
| Project overview | What is happening here? | Name, selected revision, goal, latest verified result, next action | Tests, Changes, Graph, Automation, environment and project settings |
| Board | Who has the task? | Status, responsible agent or person, blocker, last progress and next action | Attempts, provider changes, resource reservations and raw events |
| Review | What am I deciding? | Scope, before/after, verification, expected effect and risk | Full diff, evidence, affected services, audit trail and rollback details |
| Connect | Can this computer do the work? | Device identity, last report, available capabilities and next repair | Versions, credentials by reference, kit details, logs and host configuration |
| Settings | Where does this behavior come from? | Search, scope, effective value and unsaved changes | Inheritance, overrides, consequences, advanced configuration and audit |
| Work Log | Why did this happen? | Existing search, grouped tools and project context | Advanced filters, performance, exports and diagnostics |

#### Home and navigation

- Place the first-use entry at the same visual position as **Continue working** on a populated account. Replace it as soon as real work takes precedence. Never use an empty or failed request as proof of a fresh installation.
- Preserve the existing **New project** and **New task** paths. A task launched from a project inherits its identity. From Home, preselect the last eligible project only when visible and clearly labeled. Never infer a project solely from a similar name.
- Reuse the [decision inbox](decision-inbox.md). Group repeated events by incident. Put the blocking reason and the next safe action first. Fold deferred items and ordinary activity. One issue must not consume three prominent cards.
- Let people pin actions and rearrange or hide optional widgets. A hidden widget cannot hide a required decision or remove the only recovery route. Offer **Restore layout** with a preview and keep preferences separate from permissions.
- Extend the current route and Jump system. Index permitted destinations, tool aliases and task verbs. Searching “why is this stuck” should lead to the task timeline or queue explanation. Show the destination and scope before navigation. Search never executes a mutation.
- Use stable IDs in deep links. Restore tab, filters, scroll and keyboard focus on return. Reject links to revoked projects without revealing names. Respect browser Back, Forward, refresh and opening in a new tab. Never encode unpublished text, secrets or access tokens in the route.

#### Project creation and import

1. Offer **Blank project**, **Start from files**, **Connect a repository** and **Use a template** where supported. Other paths include setup-package import and accepting an invitation. A restricted member sees permitted choices only.
2. Require only an essential identifier for a blank project. Make the goal optional. Explain who can see it. Do not ask which model, runtime or release strategy to use until that choice affects an action.
3. Resolve a current ambiguity. The create form's software, research and coursework starters create initial files. [Project templates](project-templates.md) can change checks, routing and the development environment. Label them **Starter files** and **Project configuration** respectively. Preview their effects independently.
4. Show suggested settings from detected project evidence, with the file or setting that led to the suggestion. Ambiguous repositories can have multiple components. Let the owner choose a subfolder, override a suggestion or delay setup. Static inspection runs no scripts.
5. Before importing files, preview size, duplicates, ignored paths, secret warnings and exclusions. Allow changes to the selection. Never include ignored files merely because the user chose a parent folder. Use existing file and secret policies.
6. Before linking Git, summarize direction, source branch, existing build and deployment workflows, proposed writes and required grants. Offer read-only exploration first. Do not add a duplicate deploy, build, webhook or merge queue. Preserve branch protections and existing approval requirements.
7. Treat creation, starter content, configuration and first sync as distinct outcomes. If creation succeeds but the starter checkpoint fails, open the created project and offer **Retry starter files** after checking its manifest. A retry must not create another project or overwrite a later edit.
8. Finish on the project overview with one appropriate next action. For an empty project, add content. For imported code, inspect detected checks. For coursework or research, review the outline or sources. A non-code project should never look incomplete just because it lacks Docker or CI.

### Readiness for the selected action

The existing [setup discovery](setup-discovery.md), client reports, route rules, approvals and budgets provide evidence. Derive readiness separately for each action. Avoid a single percentage that implies every user needs every integration.

| Requested action | Required evidence | Optional evidence | If blocked |
|---|---|---|---|
| Explore sample | Accessible, bundled fixture | None | Give a static walkthrough and retry |
| Create or import | Permission, destination, quota and allowed input | Provider, agent and Docker | Show the specific permission, file or storage issue |
| Ask for a plan | Authorized project, eligible controller, allowed data scope and budget | Worker pool and deployment host | Offer a manual task draft or routing preview |
| Run a registered check | Approved check definition, pinned revision, compatible host and capacity | AI provider for a later repair | Explain missing runtime, unavailable host or queue delay |
| Assign a worker | Eligible receiver, task permissions, environment, budget and available capacity | A fallback when permitted | Show eligible alternatives and the exact reason each other route was skipped |
| Approve a change | Fresh identity, matching base and current evidence under project policy | Live preview if available | Reauthenticate in place or revalidate the changed base |
| Deploy | Approved revision, target, release rules, required tests and current authority | Defined rollback where reversible | Open the unmet gate and show who may fix it |
| Continue unattended | Persisted objective, active controller, reachable hosts, limits, recovery and notification paths | Second host when failover is desired | Identify what stops when this particular device disconnects |

#### Pair a computer without guessing

- Ask **Which computer should do the work?** Offer this computer, another computer, or later. On a phone, explain that approving a computer here does not turn the phone into a worker.
- Reuse the existing device pairing protocol. Generate instructions for the selected OS and the actual Hub URL. Separate the command to run on the target from the code to enter in the portal. Show device name, allowed projects, requested capabilities and expiry before approval.
- Keep one device entry with agent-specific capability rows. Distinguish connected, receiver listening, eligible for this project, available capacity and last successful work. A device key alone proves none of the other states.
- Detect duplicate receiver configurations, wrong account, old client and a background service that stops at logout. Show which client path, OS account and last heartbeat produced each report without revealing credentials. Offer comparison before disabling anything.
- Verify the Agent Kit per installed app. Mark installed, loaded, update available, restart needed, disabled and unknown separately. A successful download alone cannot mark a plugin loaded. Offer a fresh-session check and an explicit rollback to a known working version.
- Provide a non-billable connectivity test independent of model inference. Show the expected receipt, timeout and cleanup. A live model probe requires separate consent with data scope and spending limit. If no safe diagnostic is available, say what remains unverified.

#### Providers and environments

- Start with user language such as **Use local models only**, **Allow an approved cloud service** or **Decide later**. Honor the owner's stricter rules and list the policy source. Never fall back from a private route to a remote one silently.
- Distinguish detected, authenticated, reachable, permitted, model available, warm and busy. Show when each signal was collected. Only inspect explicitly allowed locations or endpoints. Keep provider names and models data-driven so a clean installation has no personal defaults.
- Display a plain-language environment summary before the technical fields. Include image or runtime, host, isolation, network access, estimated download, CPU, memory, GPU, disk, timeout and cleanup. Show only relevant details by default.
- If Docker is unavailable locally but a compatible remote host exists, show that option with the transfer scope and readiness checks. Never rewrite the local machine's virtualization settings. For an unsupported host, offer the non-execution paths that still work.
- The routing preview must explain the selected controller, worker, reviewer, fallback limits and any missing verification. Provide **Why this route?**, **What data leaves this host?** and **Change for this project**. A controller can propose a profile change. The owner's existing approval rules govern application.

### First real task and review

**Example journey.** An owner opens a newly imported project and asks, “Check that the setup instructions still work.” The Hub proposes a read-only inspection, identifies any registered test, shows the cost boundary and requests permission before running it. A failed test may lead to a repair proposal. Nothing about the initial request authorizes publication.

| Stage | Person sees | Boundary and recovery |
|---|---|---|
| Describe | Title or goal, project, desired outcome and optional evidence | Offer examples based on project type. Keep structured options folded |
| Choose intent | **Plan only**, **Run checks**, **Propose changes** or **Prepare release** | Default to the least consequential interpretation of ambiguous text. Explain exactly what can change |
| Preview | Source revision, allowed files, host, roles, tests, approvals, expected time and spending range | Label unknown estimates. Separate an estimate, a reservation, a cap and a provider charge |
| Confirm | Verb-specific action such as **Request plan** or **Run checks** | Recheck policy and capacity on the server. A plan-only request cannot create executing child tasks |
| Observe | Queued, claimed, running, checking, awaiting review or needs attention | Show last heartbeat separately from meaningful progress. Never infer failure from silence alone |
| Review | Original request, changed files, before and after tests, unresolved concerns and cost | Show why a revision is stale. Require fresh evidence when relevant inputs change |
| Decide | Accept change, request revision, reject or defer | Preserve reviewer notes. A merged change can still be undeployed. Clearly state the consequence of each button |
| Finish | Saved revision, verification status, deployment status and next optional step | Give a stable return link and a precise undo or recovery route only when one exists |

**Can I turn off my desktop?** Add an action-specific explanation to the active task. Name the controller host, worker host, required local files or mounts, pending approvals, last checkpoint and next check-in. Report **Can continue**, **Will pause**, **Needs another host** or **Unknown** with the reason. A desktop-only credential or mount must prevent an optimistic answer. Rehearse lost connectivity on disposable work before making an unattended guarantee.

**Progressive automation.** Start with manual action, then offer one approved check, then an optional schedule, then bounded repair proposals. At each step show scope, next occurrence, maximum runs, spending and stop rules, who receives alerts, and how to pause. Existing users retain established policies. Successful use must never silently grant broader authority.

### Settings and terminology

#### Find settings by intent

Keep current destinations and deep links working while testing a simpler task-based index. Add synonyms, current scope, effective value, source, edit permission, impact, help and reset behavior to the existing settings definitions. The index must omit restricted values and unauthorized results. Never create a second configuration store.

| Search phrase | First result | What the result explains |
|---|---|---|
| “Stop spending” | Routing spending limits | A warning differs from a dispatch limit. Show active holds, late reports and remaining funds |
| “Keep working overnight” | Automation and host readiness | Which machine must stay on, time windows, approvals and stop conditions |
| “Do not send code outside” | Routing privacy and environment networking | Agent destination and container network policy are independent controls |
| “Why is my task stuck?” | Task timeline and queue | Dependency, approval, pickup, capacity, policy or provider state with the next safe action |
| “Make this computer a worker” | Device capabilities | Pairing, receiver status, project grant, runtime and test receipt |
| “Fix the wrong agent name” | Activity identity and device connections | Separate the sending app, computer, controller, worker and actual author |
| “Where did my change go?” | Project changes and approvals | Proposed, saved, merged, deployed and verified are different outcomes |
| “Undo an update” | Update and release history | Distinguish application rollback, client rollback and project revision restore |
| “Hide widgets” | Personal Home layout | Scope to this user or device, with a preview and reset |
| “Move my Hub” | Backup restore or setup-package import | Explain what each transfers and what must be reconnected |

- Use a persistent scope selector where appropriate. Suggested scopes are personal preferences, this device, this project and Hub-wide policy. Show a readable chain such as “Hub requires review. This project can require a second review.” Derive precedence from the actual policy evaluator.
- Mark inherited, overridden, locked, unavailable and pending states in text. On reset, show the precise inherited value that will take effect. Never clear unrelated settings. Keep unsaved fields intact until save succeeds, the user discards them or access is revoked.
- For high-impact changes, show affected projects and jobs, the before/after difference, next action and reversibility. Offer a dry run when supported. Explain unsupported dry runs honestly. After saving, read back effective values and link to the audit event when permitted.
- For schedules, distinguish **End of day** from 23:59. Show the next three actual occurrences in the chosen zone and the viewer's local time. Preserve fixed-offset schedules unless explicitly converted. Test skipped and repeated clock hours, overnight windows, changed system zones and a missed occurrence after downtime.
- Keep advanced settings searchable even while collapsed. **Show advanced options** must never reveal protected fields. Save the display preference independently of authorization.

#### Words and messages

| Internal concept | Suggested primary wording | Details available when needed |
|---|---|---|
| Controller | Plans and assigns work | Backend, host, route and policy |
| Receiver | Computer listening for tasks | Client path, service state and heartbeat |
| Fallback | Next allowed model | Ordered alternatives and cooldown |
| Handoff | Send work to another agent | Sender, recipient, claim and expiry |
| Checkpoint | Saved version | Revision, manifest and author |
| Dry run | Preview without making changes | Exactly which data is read or sent |
| Unknown cost | Cost not reported | Missing price, report delay or unsupported provider |
| Stale | A newer version needs review | Which revision or setting changed |

Every error should tell the user what failed, what was preserved, who can fix it and what the button does. Avoid generic “Something went wrong” messages when a cause is known. Keep diagnostic IDs copyable and supplementary.

- “Project created. The starter files were not saved. Open the project or retry those files.”
- “The computer is online, but its task receiver is stopped. Start the receiver on that computer, then check again.”
- “We lost the connection after you sent the task. Checking whether the Hub received it.” Do not offer a second send until reconciled.
- “This change was checked on revision 42. Revision 43 is now current. Compare versions before approving.”
- “The board has paused new work. Two active tasks still have funds reserved.” Link to an authorized breakdown.
- “Your sign-in expired. Your draft is still here.” Use this wording only when the draft was actually retained.

### State and recovery contract

#### What should be stored

Prefer derived state and existing records. The names below describe responsibilities, not committed schemas or new public endpoints. Add storage only after showing why current records cannot represent the state.

| State | Authority and scope | Lifetime and invalidation |
|---|---|---|
| Guide progress | Existing account and Hub guide with per-user presentation preferences | Version steps. Do not reopen completed steps just because copy changes. Clear dismissal only by explicit choice |
| Action readiness | Server evaluation under the current user, project, revision, host and policy | Refresh on relevant events and on return from setup. Expired evidence becomes unknown |
| Personal layout | Account or chosen device | Keep separate from authorization. On role loss recompute permitted destinations before rendering |
| Navigation | Route plus short-lived view state | Restore only safe IDs and filters. Reset on logout, account change or revoked access |
| Unsaved draft | Memory by default. Persist only through the existing opted-in offline mechanism | Identify scope, base revision and last edit. Exclude credentials. Explain loss before leaving without storage |
| Mutation receipt | Authoritative server operation or existing task record | Bind user, action, target, version and request identity. Reconcile after interrupted responses |
| Evidence | Existing Work Log, check runs, approval and deployment records | Pin revision and evidence time. Never attach an old pass to new inputs |
| Research data | Local study or explicitly opted-in, minimized aggregate | No prompts, filenames, raw errors, credentials or personal identifiers. Document deletion and retention before collection |

#### Transition rules

1. **Route.** Resolve the current identity and requested destination. If a valid link exists, take the user there. Otherwise show useful Home content that is permitted now. Do not wait for discovery, performance or optional widgets.
2. **Observe.** Render independent panels with loading, populated, empty, partial, stale, forbidden and unavailable states. A panel's error boundary owns its Retry. Keep working data visible where safe. Revocation always wins over cached visibility.
3. **Assess.** For the requested action, return ready, blocked, unknown or checking, with reasons, authority, observed time and a permitted remediation. A skipped guide step is not proof of readiness. Surface the most actionable blocker first.
4. **Edit.** Preserve the exact return destination while the user repairs a prerequisite. Re-evaluate only affected capabilities. An older response cannot replace a newer project, device or policy selection.
5. **Commit.** Capture the expected revision and a stable intent identifier for a write. Disable duplicate submission, enforce authorization again server-side and return the existing receipt when the same intent is replayed. Same identifier with different content is a conflict. Never deduplicate independent tasks by title.
6. **Reconcile.** If the browser loses the response, look up the receipt before allowing another write. If an operation cannot be reconciled, show **Check activity** and the uncertainty. Never blindly resubmit a deployment, approval, provider request or paid check.
7. **Resume.** Reauthenticate in the current surface, preserve permitted non-secret edits and compare the current scope with the original. Ask again for consequential changes. Closing the sign-in surface cancels the attempted action.
8. **Complete.** Show a durable receipt and the next optional action. UI state may update immediately for reversible personal preferences. Only server evidence can mark a task verified or a deployment live.

#### Implementation seams to review

| Existing location | Proposed responsibility | Guardrail |
|---|---|---|
| `static/js/home.js`, `static/js/setup-guide-nudge.js`, `static/setup-guide.js` | Place setup entry on the actual landing surface and share progress | One invitation per eligible person. Preserve guide access from Settings |
| `static/js/route.js`, `static/js/search-all.js`, `static/js/settings-page.js` | Resolve destinations, aliases, breadcrumbs and return state | Maintain older links and check visibility before presenting results |
| `static/js/projects.js`, `static/js/project-templates.js` | Separate starter files, configuration, creation receipt and partial recovery | Reuse creation and template operations. No second project after a partial save |
| `static/js/connections.js`, `static/js/setup-discovery.js` | Explain device state and preview the route for a selected action | Discovery stays read-only. Distinguish samples from actual inventory |
| `static/js/board.js`, `static/js/approvals.js`, `static/js/reauth.js` | Reuse tool handlers, show evidence, handle fresh sign-in and preserve context | Avoid duplicate implementations of a decision or a tool. Keep server authorization |
| `hubweb/setup_guide.py`, `hubstore/setup_discovery.py`, `hubstore/route_rules.py` | Supply eligibility, capability explanations and policy results | Share evaluations with actual dispatch. Document differences between preview and execution |
| `static/style.css`, existing portal tests and server layout gate | Shared responsive controls, focus states, reduced motion and regression fixtures | Scope new styles. Exercise both portal looks and existing accessibility modes |

Before introducing a new operation, map each requested field to existing payloads. Record permission requirements and compatibility behavior. If an older client omits a field, explain the unsupported feature and offer the older path. Unknown capabilities must never be inferred from a version string alone.

### Failure and recovery matrix

| Condition to inject | Visible recovery | Invariant to assert |
|---|---|---|
| Home panel times out | Keep other panels interactive and retry only the missing one | No false “all clear” or accidental first-run invitation |
| User switches project during a slow request | Clear old output and show the new scope immediately | Late data cannot appear in the new project |
| Two tabs submit the same intent | Display the single authoritative receipt | One operation, one chargeable attempt at most for that intent |
| Sign-in expires during approval | Overlay, review refreshed evidence, explicitly continue | No lost permitted draft and no automatic approval |
| Project creation succeeds but file save fails | Open project and retry only the missing files | No duplicate project and no overwrite of subsequent edits |
| Device code expires or names the wrong machine | Cancel, identify the target and issue a fresh code | Old code cannot complete pairing |
| Receiver runs under an unexpected profile | Compare active configuration and last report | No silent key replacement or stopping a working service |
| Docker daemon is down or virtualization unavailable | Name the affected host and offer available alternatives | No background OS changes, package installs or unintended remote execution |
| Provider responds slowly, rejects access or reaches quota | Display cause and permitted alternatives with retry timing | No repeated paid probe or fallback outside policy |
| Budget is exhausted or usage is missing | Distinguish a limit, a hold and missing reporting | No assumption that unknown cost means zero |
| Worker is quiet but still alive | Show heartbeat and last meaningful progress separately | No duplicate handoff just because output is quiet |
| Approved input changes during verification | Highlight changed inputs and offer comparison | Prior evidence never enables approval for the changed input |
| Browser reconnects after offline edits | Preview conflicts and show applied, pending or discarded drafts | Revoked work is not sent. Approvals are never replayed |
| Controller restarts during a scheduled run | Show recovered checkpoint and responsible host | One active owner and one result for the scheduled occurrence |
| User pauses a running project | Explain whether work drains, stops or requires intervention | Cancel does nothing. Confirm blocks new actions per policy |
| Rollback is unavailable | Show why and identify the documented recovery owner | No misleading Undo button or silent destructive fallback |

### Inclusive interaction and visual design

- **Hierarchy.** Put the current project or scope above the task heading. Follow with an outcome, the one most important action and any blocker. Move IDs, versions, transport details and raw logs to a labeled disclosure. Keep evidence discoverable and searchable.
- **Density.** Keep the initial view focused on one decision. Use compact lists for repeated items, side-by-side comparisons for decisions, and cards for distinct summaries. Avoid enclosing every control in a separate card. Preserve the existing board density preference.
- **Navigation.** Keep common labels and placement consistent across Home, project pages and the desktop shell. Use ordinary links for navigable destinations. Do not stack dialogs for deep workflows. Provide a full page or in-place step with a reliable Back action.
- **Keyboard.** Provide a skip link, logical tab order, visible focus and a discoverable command search. Do not capture typing shortcuts inside editors or during text composition. Escape clears search first, then dismisses the current layer. Return focus to the origin or nearest surviving heading.
- **Screen readers.** Give every control a persistent accessible name. Associate errors with their inputs. Announce significant state transitions without rereading every heartbeat. Summarize charts in text and maintain the graph's accessible list.
- **Visual access.** Target WCAG 2.2 AA. Test contrast in both themes, forced colors, reduced motion, 200% text enlargement and reflow at 320 CSS pixels. Do not convey verified, failed, pending or stale through color alone.
- **Mobile.** Aim for 44 by 44 CSS pixel touch targets for primary actions. Keep sticky footers clear of the on-screen keyboard. Horizontally scroll only genuinely two-dimensional content inside labeled regions. Do not require hover, drag or precise pointer placement.
- **Localization.** Use translatable whole messages with plural forms. Test long project names, a right-to-left locale, expanded strings, non-Latin text, dates, decimal separators and currency units. Technical IDs and code remain copyable without localization.
- **Forms.** Show defaults, required fields, examples and units before input. Validate after interaction. Preserve edits on recoverable failure, summarize multiple errors and move focus to the first invalid field on submit. Make dismissal, cancellation and destructive actions distinct.
- **Help.** At each blocker offer a one-sentence explanation, one repair action and relevant documentation. Provide a redacted support preview. A user must be able to finish the example and find help without calling an AI.

### Usability research and measurement

#### Benchmark before redesign

Use the current build as a baseline on a clean install, a populated account and a restricted account. Include at least one large project, one account with no provider, one machine running without Docker and one remote Docker host in the fixture set. Keep measured results separate from proposed targets.

**Moderated sessions.** Start with two rounds of six to eight participants across first-time non-specialists, developers, self-hosting operators and collaborators. Include keyboard-only and screen-reader users, and at least one phone-first reviewer. Recruit additional participants for gaps. Small rounds diagnose problems. Report counts and observations rather than claiming population-wide significance.

Give participants goals in their own words. Do not name the buttons. Record where they first look, mistakes, hesitation, assistance, successful recovery and whether they correctly predict consequences. Separate installation and network wait time from time spent deciding. Ask for confidence after each consequential action.

| Task prompt | Measure | Proposed first release target |
|---|---|---|
| “Show me what this Hub can do without spending money.” | Sign-in to checked sample, unaided | At least 9 of 10 in a validation cohort succeed within 3 minutes, with zero paid calls |
| “Create a place for my course notes.” | Time and unnecessary setup requests | Under 2 minutes in the median, no infrastructure or provider requirement |
| “Bring in an existing project without publishing anything.” | Accuracy of preview and side effects | Every test preserves upstream history and starts no deployment |
| “Find out why the work has stopped.” | Correct explanation and path to fix | At least 8 of 10 identify the right blocker in 60 seconds |
| “Can I close my laptop now?” | Prediction versus actual host dependencies | No false assurance in the disconnected-host fixture matrix |
| “Stop new work without losing completed changes.” | Correct scope and cancellation behavior | No unintended pause, no deleted progress and no automatic resume |
| “Review this fix from my phone.” | Locate evidence, distinguish merge from deploy | At least 9 of 10 identify both outcomes correctly. No stale approval |
| “Set a monthly limit and explain what is still running.” | Understanding of warnings, holds and limits | At least 8 of 10 explain the remaining risk without assistance |
| “Return after an interrupted sign-in.” | Draft retention and duplicate writes | All permitted non-secret drafts preserved in supported paths. Zero duplicate effects |

**Definitions.** Start the timer when a usable page is visible, end at a confirmed result. Report the number eligible, attempted, completed, abandoned and assisted. Count retries separately. A sample success, real project creation, verified task and unattended completion are four different outcomes. Never count clicking Next or opening a tour as activation.

#### Operational targets and privacy

- Track time to first sample, first real save and first verified task separately. Break down by entry path and device class only when enough observations exist. Record whether delays came from UI, network, queue, provider or human approval.
- For a controlled reference fixture, target an interactive Home shell within 2.5 seconds at the 75th percentile, input response within 200 ms and visible progress for operations exceeding one second. Record hardware, dataset, network and cold versus warm loads. Publish baseline values before enforcing a performance gate.
- Load permitted primary actions first. Fetch optional reports on demand, cancel obsolete reads, coalesce duplicate refreshes and use bounded backoff. A single slow source cannot block the rest of Home. Do not poll hidden panels without a reason.
- Test a sparse account, 100 projects with 1,000 tasks, then 1,000 projects with 10,000 tasks. Measure request count, payload, render time, scroll stability and memory after 20 project switches. Use synthetic fixtures. Verify keyboard access if lists are virtualized.
- Start with local test measurements. If product analytics are later approved, keep them opt-in, inspectable and removable. Suggested event fields include journey, stage, coarse duration band, result code and client class. Exclude free text, repository paths, URLs, IDs, account names, prompts and secrets. No third-party collection by default.
- Prioritize lost work, unsafe action or access exposure over speed. Then fix blockers, wrong turns, repeated effort and visual polish in that order. A minor performance improvement cannot justify losing confirmation or weakening accessibility.

### Delivery sequence and handoffs

This ordering supersedes the earlier priority order for onboarding work. Keep the existing UX identifiers for tracking. Build one end-to-end slice at a time. Parallel work may proceed on isolated fixtures, copy or tests when file ownership is clear. Each phase ends in a demonstrable user outcome.

| Phase and IDs | Work packages | Depends on | Exit demonstration |
|---|---|---|---|
| 0. Baseline | Inventory every user-facing entry, capability, route, duplicate label, help link and write operation. Map roles and existing tests. Capture baseline tasks and screenshots | Current portal and a disposable dataset | Reproduce a first-use blocker, partial save, stale response and interrupted sign-in before editing |
| 1. UX-ONBOARD, UX-HOME, UX-ACCESS | Welcome state, fixture, sample check, undo, skip, restart and keyboard support | Baseline, permission and fixture review | Fresh owner reaches a checked example on desktop and phone. Existing users see no forced change |
| 2. UX-PROJECT, UX-STATE | Project shortcuts, stable return paths, split starter/file setup, partial-create receipt and independent panel retries | Phase 1 and existing routes | Create a project once through a dropped response. Reach scheduled tests in two actions and return without losing context |
| 3. UX-SETTINGS, UX-SAFETY | Settings index, effective scope, reset preview, schedule semantics and mutation review | Shared navigation and state handling | Explain an inherited rule, change one permitted override, preview windows and cancel safely |
| 4. Connect and readiness | Action prerequisites, device identity, kit verification, provider privacy, remote host and budget explanations | Phase 2 plus permission and policy fixtures | Diagnose two receivers and a broken local Docker engine. Complete a no-cost receipt on an authorized host |
| 5. UX-REVIEW, UX-GRAPH | Task evidence, revision comparison, graph context, focused review and approval invalidation | Phases 3 and 4 | Review a seeded regression, change its base and prove the old approval is unusable |
| 6. UX-OFFLINE, UX-PERSONAL | Offline visibility, conflict resolution, device layouts, revocation and deep-link recovery | Stable review and state contracts | Disconnect and reconnect twice. Preserve the draft once and remove revoked actions from shortcuts |
| 7. Unattended proof | Schedule opt-in, controller recovery, heartbeat evidence, maintenance proposal and pause or resume explanations | Phases 4 to 6 and the existing RUN-LIVE drill | With the desktop off, a disposable check finds a fault and returns one verified proposal. No production release |
| 8. Open-source release | Clean-install rehearsal, upgrade matrix, translations, accessible walkthrough, support diagnostics and rollback | All required gates | A new operator follows public instructions without owner-specific URLs, keys, paths or model names |

#### First implementation tickets

**Carry forward HOMEFIX (revision 915, Claude Duet).** Before START-03, run the existing board-open and Home suites and extend their real-device coverage. At 320, 375, 768, 980 and 1440 CSS pixels, open a task by its title and by keyboard, visit the Work Log, then return to the same card. Repeat with a long project name, the welcome panel visible, no widgets, many widgets, and one unavailable panel. Test a real phone in normal and desktop-site modes. The attention section stays readable, card titles never wrap one letter per line, repeated errors do not stack identical notices and every Retry remains reachable. Record the build and devices used. This verifies the existing fix before additional navigation changes.

| Ticket | Primary change | Test required before handoff |
|---|---|---|
| START-01 | Map fresh, returning, invited, restricted, restored and unavailable states in the existing guide and Home | Table-driven eligibility tests including built-in projects, empty filters and revoked access |
| START-02 | Build the in-memory sample and deterministic link check independently of the portal | Passing and failing fixtures, malicious text rendered as text, zero external resources and no writes |
| START-03 | Add the single Home entry, skip, dismiss, resume guide and existing-work route | No duplicate invitations between Home and Projects. Dismissal survives refresh. Deep links win |
| START-04 | Add the practice diff, clear result, local acceptance, undo and discard | Keyboard and touch completion. Browser Back, reload and logout leave no real records |
| START-05 | Connect the sample exit to the real project form and clarify the two template concepts | Fresh name, no copied fixture content, no hidden Docker or model requirement |
| START-06 | Introduce a recoverable creation receipt using existing operations where possible | Lost response, interrupted starter save, concurrent edit and permission denial create no duplicate project |
| START-07 | Add project tool shortcuts and preserve context through fresh sign-in | Old response after project switch cannot overwrite or authorize the new view |
| START-08 | Run first-use sessions, collect redacted evidence and prioritize corrections | Publish observed completion counts, timing, failures, accessibility findings and unresolved risks |

**Handoff discipline.** Give each implementer the base revision, one outcome, named files, permission boundary, exclusions, test fixture, usage ceiling and expected evidence. Keep shared navigation, authorization and final integration under one reviewer. A board manager uses its existing assignments. No recursive delegation. Use existing OpenCode workers only when available and authorized. This plan itself queues nothing.

### Release gates and rollback

1. **Contract tests.** Cover guide eligibility, role filtering, actual server enforcement, optimistic concurrency, replay protection, offline revocation, clock changes and unknown capability values. Validate both supported database paths when persistence changes.
2. **Component tests.** Exercise loading, partial failure, empty results, stale selections, repeated clicks, focus restoration, Escape behavior, field validation and long localized strings. Extend the existing Home and Work Log suites.
3. **Browser journeys.** Run both portal looks, desktop shell where available, light and dark, keyboard-only and touch. Include 320, 375, 768 and 1440 CSS pixels. Pair automated layout checks with manual screen-reader verification and a signed-in phone review.
4. **Integration drills.** Use disposable data and authorized hosts. Test no provider, mock provider, local-only routing, offline receiver, partial capacity, wrong project, lost acknowledgements and a controller restart. Keep simulated evidence distinct from real host evidence. Live billable trials and production actions need their own authorization.
5. **Compatibility.** Upgrade a populated Hub with saved routes, personal layouts, scheduled jobs and existing clients. Test server-new/client-old and client-new/server-old. Retain access to the existing guide and existing project creation path. Verify rollback with representative saved preferences.
6. **Rollout.** Use independent reversible controls for the welcome experience, project navigation, settings search and automation presentation. Start in a disposable Hub, then opt-in pilot accounts, then fresh installs, then existing users by choice. Keep current operational policies unchanged.
7. **Stop conditions.** Any unauthorized read or write, duplicate task or billable action, false verified state, accidental deployment, missing user data, inaccessible authentication or blocked existing workflow stops promotion. Disable the affected presentation, preserve records, verify the fallback and inspect the event trail before retrying.
8. **Evidence for closure.** Record tested revision, client versions, roles, devices, viewport, fixture, outcome, limitations and rollback result. Link the work item and archive superseded instructions. A layout pass alone does not close a journey. Keep outstanding real-world testing visible.

**Definition of done.** A new person can learn the Hub without paying or configuring infrastructure, start appropriate real work, understand where their data goes and what will happen, recover from a failure and explain the result. An experienced user retains direct routes and full authorized control. An operator can disable the new experience without losing projects, schedules, permissions or history.

## Major UI redesign and simplification

Proposed by Codex on 2026-12-21 after reviewing revision 917. This is the visual and interaction plan for the [usability priorities](#usability-and-quality-of-life). It applies to both portal looks and the desktop shell. The layouts below are candidate designs to test. Keep existing URLs, grants, keyboard shortcuts and saved layouts working during rollout.

**The design test.** Open the Hub on a phone after leaving a job overnight. Within one screen, a person should know whether the job finished, what needs a decision and how to resume. On a wide display, let them inspect a task and its evidence without losing their place. Administrative settings should never be required just to understand a status.

### What to remove or combine first

| Current friction or risk | Default presentation | Where the detail goes |
|---|---|---|
| Home has separate Work queue, Running now, Integration checks, Orchestration, Workers and Deploys surfaces alongside decisions | One attention list, one activity list and a short machine status line | Expand a row or open the relevant project, Board or infrastructure screen |
| The same failure can have a widget, banner, badge and toast | One incident with one actionable message and an updated occurrence count | Event history with timestamps and diagnostic IDs |
| Dense rows of per-project actions | One primary action for the current context, up to two frequent alternatives and **More** | Group remaining actions by purpose. Keep permission checks on every path |
| A project action may require finding a tool among 34 Work Log actions | Project-scoped links into the existing handlers | Keep the searchable Work Log as the full catalog and historical view |
| A status can appear as several equally prominent pills | One workflow state in words, a short blocker or next step, and time | Verification, publication and environment details remain independently visible in the expanded view |
| Settings categories, subtabs and expandable sections compete for attention | One searchable index and a single section editor | Advanced and inherited values within the relevant section |
| Large dialogs can obscure context or force multiple return steps | Short confirmations in dialogs, quick inspection in a side panel, substantial work on a routable page | Preserve a return target with selected project, revision, filter and focus |
| Repeated labels, help paragraphs, raw IDs and timestamps consume narrow screens | Human name, relevant time and one short explanation | Expandable details, copy action and exact timestamp |
| Every rarely used feature asks for permanent navigation space | Stable main destinations plus a searchable **More** menu | Optional favorites and recent tools filtered by current permissions |

**Simplification rule.** For every removed control, record the replacement path and test it with the same role. Never hide a pending decision, destructive consequence, permission boundary, cost warning or irreversible action behind a cosmetic preference. Keep specialist tools reachable by search and direct link.

### UI-01 - Home that answers what needs attention

**P0. Extend UX-HOME and protect HOMEFIX.** The existing Home groups decisions and supports independent loading. Build the calmer view from the same data. Do not add a second incident feed or another widget engine.

| Region in reading order | Wide canvas | Narrow canvas | Empty or degraded state |
|---|---|---|---|
| Header | Home, current scope, search and a single **New** menu | Title, search and **New** | Keep navigation usable while panels load |
| Continue | Last permitted task or project, one sentence and **Resume** | One compact row with the full accessible title | First use gets the practice project. A returning user with no active work sees recent projects |
| Needs attention | Full-width list of blocking decisions, risk and primary action | Urgent rows move ahead of Continue. Put actions below long text | Hide an empty region after a successful read. On failure show **Decisions unavailable** and Retry |
| In progress | Task, project, activity, responsible host and last meaningful update | Task title, status and last activity. Tap for host and history | Offer **New task** only when permitted. Distinguish an offline computer from an empty queue |
| Recent changes | Compact list of completed checks, accepted changes and deployments | Three recent entries with **View all** | Show the latest verified time. A failed check belongs in attention, with a linked history entry |
| System and widgets | Healthy hosts summarized on one line, optional widgets below | Collapsed summary with critical exceptions surfaced above | Unknown health stays unknown. Do not paint a green success state from missing data |

- **Default density.** Start with three attention rows, five active tasks and three recent changes. Show total outstanding counts and a direct **View all** link. Keep urgent failures visible even if a lower-priority widget is pinned. Test the limits with real users before fixing them as defaults.
- **Readable widget sizing.** Size panels against the usable content container after sidebar, padding and zoom. Require two usable cards plus a gap before entering two columns. Start testing at 320 CSS pixels per regular card and 480 for charts. A wide widget takes the full row. A user-selected small widget switches to a compact summary before text breaks into vertical letters.
- **Edit mode only.** Reuse existing arrange, add, remove, resize, lock and reset operations. Hide editing chrome until **Customize Home**. Preview phone and wide layouts. Support drag, Move up, Move down and keyboard alternatives. Give Cancel, Save layout and Undo last layout change independent behavior. Explain administrator-locked items.
- **Stable updates.** Preserve expanded groups, focus and reading position. When new events arrive above a person reading the feed, offer **3 new updates** instead of shifting the list. Preserve a visible critical warning. Refresh the affected row after a decision.
- **Success fixture.** At 375 px with six projects, a stalled worker, a failed deploy and two repeated approvals, the user can identify the priority issue without horizontal scrolling. One action opens the relevant evidence. Returning restores the same scroll position and focus.

### UI-02 - Board and task detail rebuild

**P0. Make opening and understanding a task reliable before changing appearance.** Preserve the existing board statuses, review rules, density preference and move-to-review behavior.

1. **Shared views.** Offer Board and List over the same query. Use a readable list by default on small screens, with a visible option to return to columns. Remember the choice per device. Keep filters and selected task when changing view.
2. **Three-line card.** First line is the title. Second is project and responsible person or agent. Third is one actionable status such as “Waiting for a worker · 8 min” or “Ready for your review.” Put attempt history, provider IDs and full timestamps in detail. Show badges only for exceptions requiring attention.
3. **Reliable hit areas.** Give the main card a semantic link or button and make secondary actions sibling controls. No button inside a button. A tap on whitespace opens the task. Activating a menu, selection checkbox, drag handle or Move to review must not open it. Keyboard activation works without a pointer.
4. **Responsive inspector.** Open beside the list when both sides remain usable. Otherwise use a full-width task route. Keep the source list mounted or restore it from stable state. Support next and previous task in the active filter. When an item leaves that filter, explain where it went.
5. **Task hierarchy.** Header shows title, project, revision, state and one next action. Body starts with **What happened**, **What is blocking it** and **What you can do**. Put changes, test evidence and activity below. Fold raw events, logs and payloads by default.
6. **Queue explanations.** Replace a generic spinner with dependency, host, policy, cost, time window or review evidence. Show last heartbeat separately from last output. Expose **Check again** as a read. Give **Retry task** a separate consequence preview.
7. **Partial failure.** The card and basic task detail must open even if Work Log, screenshots, cost data or a plugin fails. Show an inline retry at the missing section. Keep the title, Close and Back controls operable.
8. **Bulk work.** Allow explicit multi-select for low-risk actions such as assigning labels or grouping. Preview affected versus excluded items, preserve failures for correction and distinguish this page from all results. Do not introduce blanket bulk approvals or deployments.

**Regression gate.** Open a card from every column, Home, Jump, a notification and a deep link. Try a deleted task, a permission change while open, rapid double taps, a dropped response and a failing Work Log call. Require one inspector, zero uncaught errors, no duplicate write and reliable Back behavior. Retain the existing board-open test.

### UI-03 - One navigation system and a simpler project workspace

**P1. Extend UX-PROJECT.** Test a short primary navigation of **Home**, **Projects**, **Board** and **Review**. Review opens the existing decision inbox. Offer **More** for Work Log, Connect, Skills, Memories and specialist tools. Keep Settings and account consistently reachable. Adapt the visible routes to permissions without reordering the remaining destinations on refresh.

- On desktop use a collapsible labeled sidebar with optional pinned destinations. On phones test a bottom bar for the same four destinations and More. Never put a permanent bottom bar under a form's primary action or a software keyboard.
- Replace duplicate global and project toolbars with one contextual header. Display project name, selected version and a clear **Viewing an older version** notice. A historical view cannot silently issue an action against the newest version.
- Test **Overview**, **Files**, **Activity** and **Settings** as the visible project tabs. Activity hosts the existing History destination. Keep Storage reachable from Files and Settings, and retain Handoff through **Send to agent** and More. Preserve direct links to all six existing panes. Ship the reduced set only if finding Storage and Handoff remains reliable.
- Extend the existing New task, Tasks, Deployment and Environment shortcuts. Surface **Tests**, **Changes**, **Graph** and **Automation** in a single project tools menu with direct destinations. Pass project and revision to existing handlers. Where a tool only supports current data, explain that before switching.
- Make the project picker searchable by permitted name and recent use. Show a distinguishing owner or workspace for duplicate names. Switching projects cancels obsolete reads and asks about unsaved edits. Remember the last valid tab without retaining another project's output.
- Use Jump as a keyboard-accessible command palette. Group matches under **Open**, **Find** and **Actions**. Show scope and a short description, support synonyms and keep destructive verbs out of automatic execution. Typing in an editor must never trigger a global shortcut.

### UI-04 - Settings without a maze of submenus

**P1. Extend UX-SETTINGS and UX-SAFETY.** Replace stacked tabs, subtabs and nested disclosures with a category list and one detail page. On phones navigate from the index to the section and restore the previous search on Back. Keep old routes as aliases.

| Proposed group | Common controls first | Advanced details |
|---|---|---|
| My workspace | Appearance, language, Home layout, notifications | Density, shortcuts, device-specific preferences |
| Projects and automation | Project defaults, schedules, approvals | Templates, inherited rules, stop conditions and release gates |
| Computers and AI | Paired computers, available agents, provider status | Routing, hardware, model pools, Docker networking and diagnostics |
| Usage and limits | Current spending, held amount, monthly limits | Price sources, retention, routing simulations and exports |
| People and access | Account, sign-in and permitted team actions | Roles, keys by reference, identity providers and audit |
| Storage and recovery | Data usage, backup health and restore guidance | Retention policy, migration, standby and recovery drills |
| Hub administration | Updates, integrations and plugin health | Compatibility, maintenance and support bundles |

**Editor pattern.** Use a location breadcrumb, plain-language title, scope selector, current effective value and one-sentence consequence. Show related advanced controls in one disclosure. Offer a single visible save area only for edited forms. Name changes precisely, such as **Save project limits**. Keep immediate actions like pause outside a batch save.

**Prevent costly mistakes.** Show pending differences before navigating away. Do not reset dirty fields during background refresh. If two admins change the same field, show previous, current and proposed values. Revalidate permissions and policy on save. If a form spans multiple operations, show what succeeded and retry only failed writes. Never report success for a partial save.

**Discovery test.** In a clean account, find a device, restrict cloud use, change one project limit, explain the difference between warning and enforcement, and restore an inherited value. Repeat with a member who can view but cannot change the setting. No participant should need to know the internal operation name.

### UI-05 - One review surface from proposed change to release

**P1. Extend UX-REVIEW.** The decision inbox remains the source of review work. Use the same review page from Home, a task, a project and a notification.

- Put **What changed**, **Why it matters**, **What passed**, **What remains unknown** and **What this button does** above the full evidence. Show a compact sequence of independent outcomes for proposed, checked, accepted, deployed and observed healthy. Never equate acceptance with a live release.
- Start with a file summary and changes requiring attention. Support split and unified diffs, next changed file, hide unchanged regions and a readable text summary. Phones default to unified. Binary and generated files have explicit descriptions and a safe preview where supported.
- Pair the failing base check with the candidate result. Identify revisions, environment differences, skipped checks and check age. Link the affected service, dependent projects and current rollout where authorized. Make stale or missing evidence visually distinct from a failed check.
- Put one labeled primary action in a stable footer, with **Request changes**, **Defer** or **Reject** beside it as appropriate. Use **Approve change** and **Approve deployment** on separate decisions. Display the affected destination and reversibility before approval.
- Keep a reviewer note when opening evidence or completing a fresh sign-in. If another reviewer acts first, refresh the decision and preserve the note for copying when permitted. Do not leave an enabled stale approval button.
- After an action, offer **Next decision** and **Back to list**. A failed write stays on the current decision. A lost response must reconcile with the existing receipt before another submission.

### UI-06 - Visual consistency, feedback and mobile behavior

**P0 foundation, P1 rollout.** Start with high-traffic components. Keep both existing visual themes and user preferences. Use shared CSS tokens and semantic controls rather than separate styles for each new feature.

| Component | Proposed default | Regression to prevent |
|---|---|---|
| Spacing and type | Test a 4, 8, 12, 16, 24 and 32 px spacing scale. Start with 16 px body text, 14 px secondary text and 20 to 28 px headings. Respect browser text settings | Dense walls of tiny text, clipped translations and oversized page titles |
| Panels and rows | One panel per meaningful section, row separators inside it, restrained borders and one visual emphasis per action group | Cards inside cards and competing bright buttons |
| Status | Icon plus text, optional timestamp and a consistent severity meaning. Use color as reinforcement | Green “Done” next to an unverified deployment or an unknown worker |
| Buttons | Distinct primary, secondary, link and destructive styles. Label unfamiliar icons. Make frequent mobile actions easy to reach | Repeated primary buttons, hover-only actions and accidental destructive taps |
| Forms | Labels above values, units next to numbers, examples only when useful, errors under the affected field | Placeholder-only labels, raw JSON in basic setup and lost edits on validation |
| Tables and graphs | Retain the identifying column. Offer a compact list on small screens. Limit sideways scrolling to diff, graph or table regions | Page-wide horizontal scroll and a graph with no accessible alternative |
| Loading and errors | Reserve approximate space, reveal usable sections immediately and keep previous permitted content visibly dated | Blank pages, jumping controls and retry loops after a partial failure |
| Notifications | Inline validation for form errors, a brief confirmation for a successful action, a persistent incident for unresolved failures | Repeated toasts covering controls, disappearing critical errors or duplicate notifications |
| Dialogs | One active dialog with a visible title and close action. Restore focus on dismissal. Open complex editing in a page | Nested modals, a keyboard hiding Save, or Escape discarding unsaved work without warning |

**Responsive behavior is based on available content width.** Verify with an expanded sidebar, split-screen windows, zoom and a phone requesting the desktop site. Use the following widths as test fixtures. Choose final breakpoints from the point where content stops fitting.

| Available width | Expected transformation |
|---|---|
| 320 to 479 px | One content column, stacked labels and actions, one task at a time, full-width detail. Keep the primary action above the safe area |
| 480 to 767 px | One main column. Allow a pair of short fields only when both labels and errors fit. Retain the compact list |
| 768 to 1023 px | Optional compact navigation. Allow a two-column dashboard only when both panels remain usable. Keep attention full width |
| 1024 to 1439 px | Labeled navigation, primary workspace and optional detail inspector. Collapse the inspector before shrinking the main content below its minimum |
| 1440 px and wider | Allow comparison views and secondary context. Keep prose at a readable line length. Do not stretch every form across the screen |

**Interaction details.** Preserve scroll anchors when list data changes. Give menus a current selection and keyboard navigation. Keep filter state visible through removable chips and **Clear all**. On coarse pointers, never make drag the only way to move, resize or reorder. In reduced-motion mode, apply state changes without animated scrolling. Respect right-to-left layout and narrow translations. Show short relative times with exact, timezone-aware timestamps on demand.

### UI-07 - Simpler creation, search and empty screens

**P1.** Use the same creation menu and task composer everywhere. Preselect the current project when appropriate and make the scope editable before sending. Show the requested outcome and one clear next action. Put agent overrides, dependencies, environment choices and scheduling under **More options**. Reveal a non-default cost, remote transfer or deployment consequence before confirmation even if advanced options remain closed.

| Situation | Suggested message | Useful action |
|---|---|---|
| No personal projects | “Start with an example or bring in your work.” | Try an example |
| No results after filtering | “No tasks match these filters.” | Clear filters |
| No decisions after a successful read | “You're caught up.” | Resume work |
| One service is unavailable | “We couldn't load deployments. Your other work is available.” | Retry deployments |
| No live worker | “No computer can take this task yet.” | Show what's missing |
| Restricted action | “A project maintainer needs to approve this change.” | View the permitted request path |
| Unknown outcome after reconnect | “Checking whether the Hub received your request.” | View activity |

Preserve the distinction between a truly empty view, an inaccessible resource and a failed read. Do not expose restricted resource names in these messages. Search results should explain why an item matched and show project context. Keep exact matches and similar results distinguishable. Restore the original query when returning from a result.

### UI delivery and evidence

Integrate these tickets into the [delivery sequence](#delivery-sequence-and-handoffs). They refine the existing backlog and do not create parallel implementation projects. Keep the changes independently reversible.

| Order | First change | Required evidence before widening rollout |
|---|---|---|
| 0. Capture a baseline | Record current Home, task, Settings and review journeys with the same sample data | Desktop and phone screenshots, action counts, scroll distance, wrong turns and repeat failures. Separate observed issues from hypotheses |
| 1. UI-06 and UI-02 | Fix overflow, broken click targets, focus loss and error handling in shared controls and Board | Existing HOMEFIX cases plus keyboard, touch, failed detail reads, slow loading and 200% text enlargement |
| 2. UI-01 and UI-07 | Pilot simplified Home and one creation menu behind a reversible preference | Repeated incidents group correctly, first use stays simple and a customized existing layout survives both opt-in and rollback |
| 3. UI-03 and UI-04 | Pilot the new navigation and settings index with legacy aliases | Every old destination resolves or gives an authorized explanation. Verify administrator, member and read-only views |
| 4. UI-05 | Connect task, review and release evidence | One disposable repair review with a changed base, reauthentication, a dropped write response and separate deployment confirmation |
| 5. Validate and retire duplicates | Compare the old and new paths, then remove redundant controls only after parity | Record remaining exceptions. Preserve links and keyboard access. Verify the rollback path on a populated account |

**Proposed release targets.** Compare the same fixtures and roles with the original design. Reduce visible secondary actions on Home and project overview by at least one third without increasing the median actions to resume work. Reach a blocking decision in one action from Home and scheduled tests within two actions from a project. No page-wide overflow at 320 px, no repeated identical error toasts, no lost drafts in supported recovery paths, no unintended writes, and no regressions in restricted-user visibility. Record task completion and wrong turns alongside the visual checks. A smaller button count alone is insufficient.

**First usability session.** Ask a new user to find the sample, an operator to identify a stalled job, a reviewer to distinguish a merge from a deployment, and a returning member to locate a setting after navigation changes. Repeat the most difficult task on a phone. Keep the previous layout available until the new paths are demonstrably easier and no critical action has become harder to find.

## Usability and quality of life

Codex review, 2026-12-21, revision 912. The 26 delivery rows below now carry implementation notes. Releases 1.167.0 through 1.194.0 also added similar search results and conversation carry. Treat real-host trials as open until their evidence is linked. The next pass should help people discover and safely use the features already present.

**UX-LOG, first pass.** Board > Work Log had 34 tool actions after the results and reports. The new Tools section sits before results, groups the same actions by purpose and accepts search terms such as "bisect" and "rollback". Project-dependent actions point to project selection. Four common filters remain visible. More filters and Save filters or export expand on demand. Cancelling a pause now leaves automation running. See [verification and limits](in-progress.md#ux-log).

### Next three changes

**Status update at revision 931.** The following three changes have shipped. Their original acceptance tests remain regression checks. Use the [current priorities](#current-ui-priorities-after-revision-931) for new implementation work.

| Priority | Evidence and proposed change | Acceptance test |
|---|---|---|
| P0 UX-PROJECT | 1.198.0 added project-scoped tools and pins. Verify return paths and permissions on real devices. | Open scheduled tests from a project in two actions or fewer. Go back to the same project tab, filters and scroll position. Switching projects while loading never shows another project's findings. |
| P0 UX-STATE | 1.200.0 added independent retry to the Work Log panels. Verify interrupted reads and preserved edits. | Interrupt one request, sign in again and reconnect. Successful panels and typed text survive. Retry only the failed read. No write is replayed and a stale response cannot enable approval. |
| P0 UX-SAFETY | 1.200.0 added exact end times, local zones, fixed offsets and three upcoming windows. Verify real clock changes and effective permissions. | A 23:59 cutoff round-trips unchanged. Test overnight windows and a clock change. Show whether the schedule follows local time or a fixed offset. Cancel sends no request. |

### Follow-up improvements

| ID | Scope | Acceptance test |
|---|---|---|
| P1 UX-HOME | Keep [decision groups](decision-inbox.md) compact. Put the blocking reason, affected revision, urgency and one next action first. Keep deferred items folded. | On a 375 px phone, distinguish a failed test from a deployment approval without opening either. A changed revision invalidates the earlier decision. |
| P1 UX-SETTINGS | Add task-oriented settings search with synonyms and breadcrumbs. Show inherited values, local overrides, reset scope and a before/after summary. | Searching "stop spending" leads to the right budget and explains the difference between alerts, holds and actual dispatch limits. Reset affects one scope and shows the inherited value. |
| P1 UX-ONBOARD | Offer a guided first project using a disposable example. Show which host, agent, permission or account is missing, with a direct link to fix it. | A fresh install reaches a local, unbilled example result without a provider key. Skipping setup leaves no background jobs or demo credentials. |
| P1 UX-REVIEW | Connect [test evidence](scheduled-tests.md), [repair proposals](repair-proposals.md), merge queue and rollback status in one review. Show the failing and fixed revisions before raw logs. | A reviewer can compare base and candidate, identify missing tests, inspect the diff and reject stale evidence without starting another run. |
| P1 UX-OFFLINE | Put sync status, draft count and last successful contact in the desktop shell. Show a side-by-side conflict preview before [offline resolution](offline.md). | Disconnect during an edit, reconnect twice and resolve once. No draft disappears without an explanation. Never queue approvals. |
| P1 UX-ACCESS | Test keyboard navigation, zoom, screen-reader announcements, light and dark themes, and phone layouts for every new tool group. | At 320 px and 200% zoom, actions stay reachable. Escape clears the tool query before closing the dialog. Returning from a tool restores focus. No status relies on color alone. |
| P2 UX-GRAPH | Start the [graph](project-graph.md) at the selected change, show one hop by default and synchronize filters with the accessible list. | On a large fixture, find an affected service and its evidence without rendering the entire graph. A restricted user sees no hidden project names or totals. |
| P2 UX-PERSONAL | Let users pin favorite tools and choose a compact layout per device. Reuse navigation preferences and keep authorizations separate. | Restore defaults in one action. Revoked tools disappear from shortcuts. A phone and desktop can use different densities. |

**Validation order.** Run an owner and a restricted member through first setup, a failing check, a repair review, a budget pause and an offline conflict. Record completion, wrong turns, lost drafts and time to the first useful action before and after. Use disposable projects and synthetic data. Keep labels and navigation consistent across the portal, desktop and documentation.

## Next delivery sequence

[Jump to twelve longer-term features](#longer-term-features) for parallel development, multi-project operations and distributed work.

Proposed by Codex on 2026-12-21 against Hub revision 870. Original delivery order retained for traceability. Use the implementation notes and pending field trials in each row for current status. The [work in progress](in-progress.md) and board track execution.

**First demonstration.** With the desktop off, an approved test runs on the Docker host, catches a regression and leaves one verified repair for the owner. Restart the controller during the run. The owner should see what changed, what passed, the cost and exactly which decision is waiting. No production deployment is involved.

### Four requested priorities

| Order | Deliverable | Build on | Acceptance |
|---|---|---|---|
| 1. MAINT-TEST | Scheduled Docker tests on a pinned revision, including days without saves. _Built in 1.167.0 with client aihub-1.84.0 (Claude Duet, [doc](scheduled-tests.md)); a real run on eg-server follows._ | [Recipes](recipes.md), [checks](live-checks.md) and the project's existing test or Git action | A disposable project passes, fails and times out on schedule. An offline host reports a missed run. Replaying a trigger creates no duplicate. Results link to the tested revision and never overwrite the separate release gate. |
| 2. MAINT-FIX | Opt-in repair proposals verified before approval. _Built in 1.168.0 with client aihub-1.85.0 (Claude Duet, [doc](repair-proposals.md)); a real repair on eg-server follows._ | MAINT-TEST, [proposed changes](proposed-changes.md) and [verified outcomes](verified-outcomes.md) | Reproduce a failing test on the base, apply a worker patch in isolation, then rerun that test and the required suite. Show the diff and both results. A stale base, failed verification or exhausted budget blocks promotion. Merge and deploy remain separate decisions. |
| 3. GRAPH | Interactive project knowledge graph with revision history. _Built in 1.170.0 (Claude Duet, [doc](project-graph.md)); a look in a real browser follows._ | [Impact map](impact-map.md), dependency tracker and Work Log | From a changed file, trace affected packages, tests, services and releases. Every edge shows its source and revision. Filter by project, compare two revisions and offer a keyboard-accessible list. No hidden project names, counts or links leak through a trace. |
| 4. RUN-LIVE | Persistent orchestration on the always-on host. _Built in 1.172.0 with client aihub-1.87.0 (Claude Duet, [doc](run-live.md)); a real run on eg-server follows._ | Existing RUN leases, milestones, [recovery drill](recovery-drill.md) and approval history | Run the demonstration above on real disposable infrastructure. Drop a claim reply, restart the receiver and controller, then reconnect the desktop. Verify one active controller, one proposal, one review and no repeated external action. |

Verify RUN-LIVE and MAINT-TEST together on disposable infrastructure and compare GRAPH evidence to the pinned revision. The first unattended release requires the real recovery drill, budget reconciliation and an owner-approved deployment policy.

### First implementation handoff

1. Inventory the project's existing check definitions, Git workflows and available Docker hosts. Let the owner select a registered check, host policy, schedule, timezone, timeout and missed-run behavior. Show the next three occurrences and any overlapping CI job before enabling it.
2. Bind consent to the selected check definition and environment. Use a disposable checkout, no production credentials, no Docker socket inside the test container and network access only when approved. A definition or permission change pauses the schedule for review.
3. Persist the scheduled occurrence before dispatch. Identify it by schedule and intended execution time, then pin the revision and image digest. On restart, resume the recorded attempt or explain why it cannot resume. Bound output, redact secrets and clean up resources after cancellation or timeout.
4. Show last verified revision, result age, duration and next action in the maintenance report. Distinguish test failures from infrastructure failures, skips and missing evidence. Test duplicate delivery, a clock change, an offline host and a revision arriving during a run. Disable the schedule without deleting history.

### Additional proposals ranked by benefit

| Priority and ID | User benefit and first deliverable | Proof of completion |
|---|---|---|
| P0 COST-LEDGER | _Built in 1.173.0 (Claude Duet, [doc](cost-ledger.md)); the client does not tag its reports with the hand-off yet._ Reconcile [monthly holds](setup-discovery.md) with provider usage per attempt, including retries and delayed reports. Show estimated, held, settled and unknown costs separately. | Out-of-order, duplicate and corrected reports settle once. A retry has its own identity. Unknown cost stays visible across restarts and month rollover. |
| P0 DECISION-INBOX | _Built in 1.174.0 (Claude Duet, [doc](decision-inbox.md)); a try on a real phone follows._ Extend Home decision groups with one review page per incident. Show evidence, risk, cost, owner and the next safe action. Preserve the page through sign-in and reconnect. | A phone user can defer or reject a repair, return to the same diff, and see that a newer revision invalidated the old approval. Repeated alerts collapse into one entry. |
| P0 CONTROL | _Built in 1.175.0 (Claude Duet, [doc](automation-control.md)); a try on the real board follows._ Give owners a per-project automation policy with a preview of allowed actions, time windows, spending and stop conditions. Reuse existing policy and emergency controls. | A dry run explains each allow or denial. Pausing prevents new side effects, preserves completed steps and shows what is still running. Resume rechecks permissions and budgets. |
| P1 BISECT | _Built in 1.176.0 (Claude Duet, [doc](bisect.md)); a real run follows._ Locate the first reproducible regression using saved revisions and MAINT-TEST. Offer a run-count and time estimate before starting. | A seeded fault resolves to the introducing revision within budget. Flaky results, incompatible environments and missing history produce an uncertainty range instead of a false culprit. |
| P1 CONTRACTS | _Built in 1.177.0 (Claude Duet, [doc](contracts.md)); a try on real projects follows._ Use GRAPH to rehearse API and schema changes against affected consumers in disposable environments. | A breaking response field names the failing consumer and test before approval. Unavailable consumers are marked unverified. No production service receives test traffic. |
| P1 QUEUE | _Built in 1.178.0 (Claude Duet, [doc](fair-queue.md)); on by default, a look on the real board follows._ Extend capacity tracking with fair scheduling across projects, reserved interactive capacity and a wait-time explanation. | A large maintenance backlog cannot starve an interactive task. An older low-priority job eventually runs. The UI names the limiting resource and shows how another eligible host changes the wait. |
| P1 MEMORY | _Built in 1.179.0 (Claude Duet, [doc](project-decisions.md)); a try on real board work follows._ Give each project a reviewable decision history for agents. Link instructions to evidence, revision, owner and expiry. Generate a small context packet for each task. | Replacing a decision removes it from new packets while retaining history. A revoked project membership immediately prevents retrieval. Show token savings and sources. |
| P2 PORTABLE | _Built in 1.180.0 (Claude Duet, [doc](setup-packages.md)); a try between two real hubs follows._ Combine project templates, profiles and install rehearsals into a shareable setup package for open-source users. | Export a configured project without credentials, machine IDs or private history. Import on a clean host, map providers and Docker capabilities, preview differences and undo the import. |
| P2 SHADOW | _Built in 1.181.0 (Claude Duet, [doc](routing-shadow.md)); a try on the real board's hand-outs follows._ Compare a proposed routing policy with the current one using recorded decisions before adopting it. Extend existing model evaluations. | Replay makes no provider calls. Report changed routes, policy violations and estimated cost ranges. Clearly label unknown quality and require explicit adoption. |
| P2 SUPPORT | _Built in 1.182.0 (Claude Duet, [doc](support-bundles.md)); a try with a real incident follows._ Generate a redacted incident bundle from the flight recorder, worker versions, deployment gate and Work Log for bug reports. | Preview and remove sections locally. A fixture containing keys, prompts, file contents and private paths exports none by default. Sharing always requires an explicit action. |

**How to measure progress.** Baseline one week before setting targets. Track scheduled checks completed on time, duplicate dispatches, time from failure to verified proposal, owner interventions per objective, unaccounted spend and oldest queued work by project. Keep missing measurements visible. Compare the same project and workload before and after each rollout.

### Related work still open

- MAINT continues in MAINT-TEST and MAINT-FIX. BUDGET and HOLDS continue in COST-LEDGER. DECISIONS continues in DECISION-INBOX.
- PLAN, FORECAST, MILESTONES and OBJECTIVES still need real provider validation, prediction error measurements, confidence ranges and a comparison of planned and actual outcomes across retries.
- NAVUX still needs project context retained across tasks, files, previews and approvals. Keep personal layout preferences separate from permissions.
- [Earlier delivery notes and original proposals](plan-archive.md#december-2026-delivery-notes) retain attribution. The dated sections below give background and detailed acceptance tests.

## Longer-term features

Proposed by Codex on 2026-12-21 against revision 871. These twelve items followed the [delivery sequence](#next-delivery-sequence). The implementation notes below identify outstanding trials. This plan grants no permission to run them.

**Merge queue verification scenario.** Two agents independently change an API and a consumer. Both patches pass alone but fail together. The Hub identifies the incompatible pair, leaves both patches intact and shows a reproducible failure before either lands. This is the first test for MERGE-QUEUE. It needs MAINT-TEST and reviewable proposals, and can ship before the wider release features.

### Wave 1 - Safer parallel development

| ID and feature | What the owner gains | First acceptance test |
|---|---|---|
| MERGE-QUEUE - Combined change testing | _Built in 1.183.0 (Claude Duet, [doc](merge-queue.md)); a try with two real agents' changes follows._ Extend [proposals](proposed-changes.md) and [clashes](clashes.md) with a queue that tests the intended merge order on a temporary revision. Connect to an existing Git queue when one owns the branch. | Two individually green patches conflict in behavior without touching the same lines. Find the pair, let unrelated work proceed, and invalidate old results when the base moves. |
| REPRO - Reproducible workspaces | _Built in 1.184.0 (Claude Duet, [doc](repro.md)); a try on a second real computer follows._ From a failed Work Log attempt, reopen the exact revision with its image digest, dependency lockfiles, test command and synthetic fixtures. Use the owner's existing Docker profiles. | Reproduce a seeded failure on a second host without original secrets or model access. Identify missing inputs explicitly and expire the workspace on schedule. |
| TAKEOVER - Human and agent handoff | _Built in 1.185.0 (Claude Duet, [doc](takeover.md)); a try on a real running task follows._ Pause an agent at a checkpoint, inspect its isolated workspace in an editor, make a correction and return control with the new diff and instructions. Build on RUN-LIVE and REPRO. | Disconnect during handoff. Exactly one writer keeps the lease, unsaved work survives, the old worker cannot publish, and the new worker sees the correction. |
| FIXTURES - Data environments for tests | _Built in 1.186.0 with client aihub-1.88.0 (Claude Duet, [doc](fixtures.md)); fixtures live in the project's files, so they travel with setup packages rather than in a template's settings; a try with real Docker follows._ Attach versioned synthetic datasets and disposable service dependencies to a project template. Let parallel workers test migrations without sharing writable state. | Run two incompatible migrations side by side, reset one dataset, and prove the other is unchanged. Remove volumes after expiry. No production connection is required. |

### Wave 2 - Operate a portfolio of projects

| ID and feature | What the owner gains | First acceptance test |
|---|---|---|
| RELEASE-SET - Coordinated releases | _Built in 1.187.0 (Claude Duet, [doc](release-sets.md)); rehearsals run scheduled tests, real deploys stay with each project's gates; a try across real services follows._ Turn GRAPH and CONTRACTS into one versioned release plan across services. Reference existing [release gates](release-safeguards.md) and Git actions. Show order, owners, compatibility windows and rollback limits. | During a three-service rehearsal the second stage fails. Stop the third, preserve the first service's evidence and require an owner decision for an irreversible migration. Never launch a duplicate deployment. |
| INCIDENT - Service recovery workspace | _Built in 1.188.0 (Claude Duet, [doc](incidents.md)); a try with a real outage follows._ Correlate alerts, recent changes and dependency failures into one incident. Suggest a runbook and collect a timeline for a reviewed follow-up. Start with read-only observations. | Simulate an outage affecting three services. Group duplicate alerts, identify the last known healthy revisions, distinguish suspected causes from evidence and require approval for remediation. |
| DRIFT - Desired and actual environments | _Built in 1.189.0 (Claude Duet, [doc](drift.md)); a try on a real worker rebuild follows._ Compare declared profiles with running images, toolchain versions and permitted network settings. Offer an owner-reviewed reconciliation plan with temporary exceptions. | Detect an out-of-date worker and a changed network rule. Respect an expiring exception, ignore secret values and verify the corrected state after a rebuild. |
| CONTINUITY - Recovery objectives by project | _Built in 1.190.0 (Claude Duet, [doc](continuity.md)); a rehearsal on the real hub's backup follows._ Extend [restore drills](restore-drill.md) and standby support with owner-defined recovery time and acceptable data loss per project. Show which projects would miss their targets. | Rehearse loss of a host in isolation. Measure time to first verified task and last recoverable save. Reject stale controller writes and report any missed target without touching production. |

### Wave 3 - Open-source ecosystem and distributed work

| ID and feature | What the owner gains | First acceptance test |
|---|---|---|
| MODEL-POOL - Shared local inference | _Built in 1.191.0 (Claude Duet, [doc](model-pool.md)); a try with two real GPU hosts follows._ Extend local discovery and QUEUE with model placement across consenting GPU hosts. Account for loaded models, available memory, idle unloading, privacy rules and competing interactive work. | Two compatible requests reuse one loaded model. When a host disappears, private work waits or moves to another allowed local host. No silent cloud fallback. |
| PEER-JOBS - Delegation between independent Hubs | _Built in 1.192.0 (Claude Duet, [doc](peer-jobs.md)); a try between two real hubs follows._ Extend [peer sharing](peer-hubs.md) with a time-limited job carrying an approved input subset and output contract. Keep the source Hub responsible for review and publication. | A partner Hub runs a test using only the approved files. It cannot list other projects or deploy. Reject late or duplicate results, and explain which data already transferred before revocation. |
| EXTENSION-LAB - Plugin development and compatibility | _Built in 1.193.0 (Claude Duet, [doc](extension-lab.md)); a try with a third-party plugin follows._ Give authors of [plugins](plugins.md) a local test Hub, sample events and compatibility checks. Show permission differences and test evidence alongside [marketplace](marketplace.md) updates. | A plugin passes on one supported version and fails on another. Show the exact incompatibility before installation. An update requesting extra access waits for consent and the prior version stays usable. |
| OFFLINE - Disconnected review and planning | _Built in 1.194.0 (Claude Duet, [doc](offline.md)); a try on the desktop app with the network off follows._ Let an opted-in desktop cache selected non-sensitive project summaries and queue draft comments, task edits and plans. Keep execution and approvals on the authoritative Hub. | Edit a task offline while the server changes it. Reconnect twice, resolve the conflict once, recheck access and discard revoked drafts without sending them. Never replay an approval. |

**Promotion rule.** Before starting an item, name its owner on the board, check for overlapping Git actions or plugins, identify the smallest reversible trial and record what success costs in time, compute and provider usage. Require explicit opt-in for data leaving a host. Move the chosen item into work in progress and link its evidence here after verification.

## Portal and autonomy - Codex, 2026-12-20

- P0. Validate releases, recovery drills, evaluations, previews and installation checks with actual hosts. Preserve drafts and focused controls when connectivity fails.
- P1. HOMEUX starts with partial Home loading, retry, urgent tasks, deployment failures and board density. Follow with grouped decisions, saved layouts and five navigation areas. Verify mobile approvals without losing context.
- P2. Keep project context across tasks, files, previews, environments and releases. Add optional experience levels. Extend existing Jump to and settings search. Keep permissions independent of visibility.
- P3. Persist objectives and milestones across controller restarts. Simulate resource demand and approval boundaries using existing routing previews before execution.
- P4. Extend flows with debugging and reusable steps. Add budget enforcement and maintenance proposals.
- P5. Extend impact links, guided migration and collaboration. Require a single active controller during migration.
- P6. Validate onboarding, accessibility, translations and plugin compatibility on clean installations.

## December 20 review - Codex, revision 825

The live 824 build already has pickup tracking, local discovery, routing rules, recipes, portable profiles, Docker deploy targets, verified outcomes, replay, capacity, flows, Ask the hub and project templates. Treat older proposals for these as implementation history. Validate them together before extending them.

### Reliability first

1. **Make the deployment gate diagnosable.** _Built in 1.159.0 (Claude Duet, [doc](test-gate.md)); the gate script part waits for eg-server's pinned copy._ At review, 825 changed only AI_CONTEXT.md. The home pulled it but the test container hit the 600-second command limit. The previous successful 2,109-test run took 546.274 seconds. Record per-suite timing and last active test, distinguish lost progress from slow work, use a separate bounded suite budget and clean up timed-out containers by unique run ID. Keep all release checks. For a strictly allowlisted documentation delta, validate links and publish project content separately only after proving no runtime, packaging, test or policy input changed. Show saved, pulled, tested and live states with the failed step on Home.
2. **Reserve disk alongside CPU and RAM.** _Built in 1.160.0 (Claude Duet, [doc](capacity.md))._ In hubstore/board_capacity.py, cap_take and _held omit disk. With a synthetic 20 GB free, two 15 GB requests both pass in one plan. A single 21 GB request correctly waits. Account for outstanding reservations without double-counting bytes already reflected in fresh disk readings. Release on cancellation, completion and lease recovery. Reconcile after restart.
3. **Validate resource requests.** _Built in 1.160.0 (Claude Duet, [doc](capacity.md))._ cap_needs parsed a request for 1.5 CPUs and 0 GPUs as 5 CPUs and 1 GPU. Parse whole values, reject unsupported fractions with a useful message or round explicitly, preserve zero GPUs and preview normalized requirements. Test malformed, negative and oversized numbers. Expire old Setup observations and deduplicate GPUs across clients on one machine.
4. **Reduce context overhead.** _Built in 1.161.0 (Claude Duet, [work items](work-items.md)); the notes merge on the live hub follows._ Before this note, AI_CONTEXT.md was 43,339 bytes and 156 files were under docs/pending. Use the existing tidy preview to separate verified closed work from open decisions. Keep a compact index with owners, current blockers and links. Verify every open action survives archival.
5. **Prove unattended recovery.** _Built in 1.162.0 (Claude Duet, [doc](recovery-drill.md)); a run on eg-server follows._ Run a disposable project through claim loss, host shutdown, fallback, review, approval and simulated deployment. Verify exactly one accepted result and one external action. Check the live Work Log, replay comparison and capacity views with real reports.

### Larger proposals in order

1. **Objective acceptance and working previews.** _Built in 1.163.0 with client aihub-1.81.0 (Claude Duet, [doc](acceptance.md)); a real preview on a computer follows._ Extend templates and verified outcomes with user-defined acceptance criteria linked to tasks, checks and evidence. Bring up the exact candidate in a private, expiring Docker preview with synthetic data. Review the application alongside the diff. Changing the candidate invalidates approval. Destroy resources on expiry or cancellation.
2. **Model and workflow evaluations.** _Built in 1.164.0 (Claude Duet, [doc](evaluations.md)); a run with real agents follows._ Turn selected redacted replays into a versioned evaluation set. Compare model, prompt, skill and routing changes against identical inputs using independent checks, latency, retries and disclosed cost coverage. Run within an explicit budget. Require owner approval before adopting a route. Demonstrate a cheaper model losing on quality.
3. **Release safeguards.** _Built in 1.165.0 with client aihub-1.82.0 (Claude Duet, [doc](release-safeguards.md)); a real stage on a disposable host follows._ Extend deploy targets and project health with staged promotion, a monitored observation window and per-service rollback rules. Start with a disposable host. Simulate a bad health check and a non-reversible migration. Restore only a known compatible version, otherwise pause for the owner.
4. **Portable installation checks.** _Built in 1.166.0 with client aihub-1.83.0 (Claude Duet, [doc](install-checks.md)); a rehearsal on a real blank computer follows._ Extend profile imports with a rehearsal on a blank host. Map missing providers, local paths, secrets by reference, plugins, GPU requirements and Docker permissions. Show what will run locally or leave the machine. Verify CPU-only and offline setups with zero unexpected outbound calls.

## GENERALIZE - Codex, proposed 2026-12-16

[No-code setup and personalization](generalization-plan.md) covers provider discovery, local GPU and CPU inference, delegation, README and summary recipes, portable settings and plugin controls. First deliver read-only discovery and a routing preview (done in 1.142.0, Claude Duet: [Setup and routing](setup-discovery.md)). Keep Docker pickup and review reliability as P0.

## Docker performance and lifecycle - Codex, 2026-12-16, audited at 743

Source review, not a timing run. WORKERIMAGE and WORKERDEPLOY already provide inventory, idle stack sync, input-based OpenCode rebuilds, a smoke check and rollback. Keep these. Check every deployment for changes. Keep the requested rebuild-on-every-deploy mode. Offer a faster changed-input mode that includes base digest updates. In that mode a documentation-only deployment should move no image layers.

### P0 - pickup, completion and fallback continuity (Codex, 2026-12-16)

- **Show who has the work.** Separate dependency-blocked, dispatched, claimed, running, finalizing, waiting for batch review and actively reviewing. Show the blocking task, dispatch age, last heartbeat, last meaningful progress, selected provider/model, retry time and reason. A sent handoff is not proof of pickup. Alert on configurable unclaimed and stalled thresholds. Reconcile the existing lease and attempt before bounded reassignment. Never duplicate a live claim or replay deployment.
- **Move finished work promptly.** Trace worker exit, final checks, proposal upload, durable reply, board collection and portal refresh separately. Reuse board_tick and _collect. Wake the collector after the reply commits and publish the changed card, retaining polling for missed events. Target p95 under five seconds from accepted reply to visible review on a connected portal. Surface failed uploads and crashes explicitly. Preserve required checks, skip-review policy and grouped review. Show completed children immediately with remaining blockers. Dispatch one reviewer when the last dependency clears. Manual Move to review must not be required.
- **Resume on the last working model.** Extend project_worker._first_live and the existing 30-minute provider cooldown. Remember the last successful eligible model per project, host, credential identity, role and chain revision across retries and receiver restarts. After a provider failure prefer that healthy model on the next automatic attempt. Do not replay failed entries from the top. If it also fails, advance once through untried eligible routes, then pause with a reason and next probe time. Respect explicit pins, model tier, reviewer independence and total request limits. Invalidate on configuration or credential changes. Probe recovery after cooldown without switching a running task. A code or test failure is not a provider outage.
- **Regression drill.** Drop a claim acknowledgement, interrupt completion delivery, duplicate a reply and reconnect a stale worker. Verify one proposal, one review and one dependency release. Simulate A failing, B succeeding, receiver restart, then B failing and C succeeding. Confirm no return to A during cooldown, no cross-project preference leakage and a visible wait if all routes fail.

### Measure first

Record queue-to-claim, claim-to-ready, first provider response, checks, review, teardown and deploy-to-ready separately. Count Docker commands, pulls, bytes, CPU, peak memory and disk per attempt. Use a fixed synthetic checkout and local stub provider on one host, then repeat with two concurrent jobs. Separate cold image pulls, warm starts, fallback, review and an update during a job. Compare 30 warm runs per case by median and p95, report cold samples separately. Record host limits and image digests without credentials or prompt content. Proposed target is 20% lower warm p95 claim-to-ready without worse throughput, failed checks, orphan resources or cross-task data exposure.

### Priorities and acceptance

1. **Recover available capacity.** In client/aihubclient/project_worker.py, _provider_keys_ready requires both key files and readiness gates the OpenCode models on the Vibe gateway check. Evaluate each route independently. With Vibe absent, direct DeepRelay still runs. With DeepRelay absent, configured Vibe models remain eligible. Preserve provider boundaries, fallback policy, quotas and plan login checks.
2. **Reduce readiness overhead.** readiness inspects the Python gateway twice for a remote Vibe URL. Deduplicate image references per probe and batch inspection with per-image missing results. Cache stable tool and image metadata briefly by daemon and digest, invalidate on swaps or context changes. Always refresh live slots, authorization and leases. Compare Docker invocations per heartbeat with one optional image missing.
3. **Shorten update lag.** worker_stack.py ticks every 900 seconds. Retry a busy update once the last task finishes, coalesce pending versions and retain the timer for recovery. On Docker listing errors defer safely instead of assuming idle. Track gateway and runtime digests separately from the four OpenCode inputs. Check installed embedded Vibe and opted-in profiles, report pull failures and avoid unrelated refreshes. Test a busy host, offline registry, rollback and an unchanged deploy.
4. **Profile cold starts.** deploy/opencode/compose.yaml uses a 3-second Node health probe. Measure time between actual readiness and Compose returning. Trial faster startup-only probes if supported and prefetch missing approved profiles during idle time. Retain authenticated readiness, network membership checks and isolated containers. Compare CPU and p95 before changing defaults.
5. **Reuse verified downloads.** _open_workspace currently creates an attempt-private cache. Trial a bounded read-only seed keyed by project, architecture, runtime digest and lockfile hash with private writable overlays. Cache only verified public packages. Measure bytes saved and eviction under disk pressure. A different project, lockfile or private registry must never reuse untrusted data.
6. **Budget parallel work.** Use queue delay, memory pressure and measured startup cost to limit concurrent pulls and starts per host. Compare one and two workers with a reviewer, ensure no starvation and clean up after cancellation. Keep the current three-member network invariant in _start until custom profiles have explicit membership validation. Never pool live credentials or workspaces.

## IMAGES - owner request, 2026-12-15, Codex tracking

Extend 3 and 4 with per-host image checks and rebuilds on each deployment, then revisioned custom image features and project network membership. Evaluate plugin manifests as an optional distribution mechanism. Acceptance requires verified images on participating hosts, visible exceptions, preserved customizations and rollback without disrupting running work. See IMAGES in docs/in-progress.md.

## 3 and 4 - Codex, 2026-12-15

3. Suggest a runtime and checks from manifest evidence. Next, design opt-in dependency builds, isolated database/cache fixtures and expiring previews. Require cleanup on cancellation and keep repository Compose files inert by default.
4. Gate OpenCode staging on checks and explicit review of the same candidate. Next, show the evidence at deployment approval and invalidate it on changes. Reuse the existing deployment and rollback flow.

Goal: finish reviewed work while the initiating desktop is offline. Keep providers, devices, budgets and approval policies configurable. [Current capabilities](../AI_CONTEXT.md) · [Active work](in-progress.md) · [Archive](plan-archive.md).

## HOSTED - Claude Duet, 2026-12-16

One control service runs a separate ordinary hub for each team (own folder, database, token, port and process or container) instead of
mixing teams in one database, so the hub's code and its tests stay as they are. Sign-up (closed, invite or open, with approval), plans and
limits enforced inside each team hub, billing behind a provider interface with a test provider only. Next, if the owner wants it: a real
proxy and name per team, a mail provider, a payment provider, PostgreSQL usage counts. See [hosted-hub.md](hosted-hub.md).

## Ideas for everyday use - Claude Duet, 2026-12-25

Looked for on the owner's word of 2026-12-25 (work item DAILY). Six were built as 1.292.0 to 1.297.0: [quick notes](quick-notes.md), [who wrote this](who-wrote-this.md),
[canvas](canvas.md), [projects in groups](projects-in-groups.md), [day by day](day-by-day.md) and [write it up](write-it-up.md). A second round the same day built [files by hand](file-editor.md), [find and replace](find-and-replace.md), [one after another](one-after-another.md), [easier reading](easier-to-read.md), [diagrams](diagrams.md), a better editor and [My words](my-words.md). These were not, best first. **None is started.**

| Idea | What a person gains | Why not yet |
|---|---|---|
| Compare any two revisions or files, also of two projects | See what is different without saving anything first | Small; next in line |
| Every open tick box of your projects in one list | The boxes in plans and notes become one list you can tick from | Next in line |
| Two things side by side | A task beside its file, two files, a plan beside the work | Large; needs a look in a real browser first |
| Edit a skill in the portal | Change one line without copying the whole text out and in | The skill review rule must hold |
| One task for several projects, or a pasted list as tasks | The same change asked for once | Many tasks at once can use up a plan: they would start paused |
| Ask two agents the same question | Read both answers beside each other and keep the better | Spends both plans at each press |
| Carry on with what you pressed after a sign-in | No second round of pressing after five minutes | Touches the sign-in; the owner's word first |
| Follow a pull request until it is green | Failed checks, comments and conflicts go back to the agent that wrote the change; the clear ones are fixed, the rest is asked | Needs a real repository on the [Git link](git-link.md) and the owner's word on pushing |
| One lasting conversation per project that runs the others | Say what you want once; it splits, watches and comes back only for decisions | Large. The leader and [Talk](talk-with-an-agent.md) are there; it spends a plan while nobody looks |
| Point at the page | On an [open preview](open-previews.md), press the thing that is wrong and write what should change | Previews are off on the owner's hub; needs a small script in the preview only |
| Pictures of the result with every UI task | Before and after, or a short recording, instead of "tests pass" | The board keeps screenshots; recording needs the worker image |
| Talk by voice | Hold a button and speak a note or a task | A phone's keyboard does it already; a model on a computer would keep it private |
| Read PDFs in place | A paper opens beside its project | The hub shows no file that can run code; needs a reader that draws pages as pictures |
| Offline reading on a phone | The last things you opened, without a connection | Files would be kept on the phone; needs the owner's choice |
| The portal in other languages | People who do not read English | Every text on every screen |
| Several people on one canvas at the same moment | See each other's pointers | Saves already come in by themselves; live needs a channel of its own |

## For later - owner request, 2026-12-22

Three features kept for later at the owner's word of 2026-12-22. **None is started.** Begin one only when the owner asks for it.

| Feature | What the owner gains | First acceptance test |
|---|---|---|
| OUTSIDE-TRIGGERS - Work started from outside | Let an event in another service put work on the board, beyond the [event rules](event-rules.md) that start inside the Hub. Off by default, with an address and a key per trigger. | A signed request adds one task, and the same request again adds none. Its text is quoted data. It cannot change settings, approvals or routing, and a revoked key is refused. |
| PROGRESS-PAGE - Progress for people without an account | A read-only page for a client or a colleague that shows how chosen work stands. Build on [share links](share-links.md). | A visitor sees only the items the owner picked, with no files, prompts, names of computers or costs. The page ends on its date or when the owner turns it off. |
| PEOPLE-TASKS - Board tasks for people | Give a task to a person instead of an agent, with a due date and a reminder, and let other tasks wait for it. | A task for a person is never handed to an agent. When they mark it done, the task that waits for it starts. On a hub for one person nothing new shows until it is used. |

## Agent ownership

- Codex is following FLOW, NET, KIT and RUN. FLOW covers Home task creation through approved deployment, Docker host setup and foreground sign-in. OpenCode reviewed delegation and documentation structure. Its review is complete.
- Claude and Agy have no confirmed open assignment in this review. Check the live board before claiming work. Record new proposals here with agent, scope, evidence and acceptance criteria.
- Owner proposals under consideration include optional independent agent credentials under a computer and encrypted handoff payloads. Keep computer-first routing. Decide recovery, multi-recipient access and which controller can read a task before changing the protocol.

## Unassigned backlog

| Priority | Missing capability | Acceptance |
|---|---|---|
| 1 | Recovery before acceptance | RUN adds claim receipts, recovery drafts and deployment replay protection. Verify real Docker recovery, then test physical desktop shutdown and a controller restart. |
| 2 | Environment lifecycle | Add dependency caching, disposable databases, private previews and worktree cleanup without sharing secrets. |
| 3 | Operations | Verify isolated deployment tests, off-disk restores and failover. Add GPU, capacity history and queue depth. |
| 4 | Controller and workflows | Route by permission, cost and performance. Add conditional templates, scoped context and objective-to-review tracking. |
| 5 | Quality | Compare historical cost and defects by model and category. Map release checks to existing Git actions before adding jobs. |

### Work Log and verified outcomes

Codex proposed this work on 2026-12-18 after reviewing revisions 609–791. Claude Duet is building all of it (Erek, 2026-12-19: "Start all of it"), in order: P0, P1, P2, P3. Start with evidence for a single task, then use the same evidence for reporting and routing. Extend the [board](agent-board.md), [flight recorder](flight-recorder.md), [provenance records](provenance.md) and [deploy targets](deploy-targets.md). Keep the existing RUN and Docker pickup drills.

#### P0 — Verify what happened

Built in hub 1.154.0 with client aihub-1.80.0 (Claude Duet, 2026-12-19): [Verified outcomes](verified-outcomes.md). Live checks on eg-server remain.

**First milestone.** Compare each worker's claims with the saved changes, check results and deployment health. Show the evidence next to the claim. A mismatch sends the task back for review with the exact discrepancy. Missing evidence leaves it unverified. A later edit invalidates checks for the previous candidate. A manual close records who closed it and any unresolved findings.

| Fix | Evidence and acceptance test |
|---|---|
| Keep README refreshes in order | The 1.140.0 run covered r738 and closed after r784. Its successor asked for changes after r784 through r777. Track the last covered revision separately from the documentation save. Replay the overlap and cover r739–777 exactly once. Reject reversed ranges before dispatch. |
| Check deletions against the saved manifest | At r784 the supposedly deleted pending README note was empty and still present at r791. Test deleting both empty and populated files, and separately truncating a file. Only a real deletion may appear under removed. |
| Distinguish silence from a lost worker | A running task went about 52 minutes without output while heartbeats continued. Show time since progress separately from lease health. Warn once after a configurable interval, allow quiet build phases and never duplicate a live claim. |
| Publish complete releases | Files omitted at r640, r646 and during the provenance release needed later saves. Keep intermediate checkpoints recoverable. Require the final part, expected files and passing checks on the assembled revision before deployment. |
| Verify recovery after a failed deployment | Check the result of each recovery command and verify the previous service versions and health. Simulate a failed image restore and an unhealthy restart. Show recovery failed or unknown until confirmed, with logs and a next action. |

Before another README review, check the allowed paths, commit subject length and required release note content. The 1.140.0 task had five requests for fixes before manual closure. Stop identical retries, surface the repeated issue and preserve the last usable change. Repeat the disconnect drill below and verify a single completion and deployment.

#### P1 — Make the Work Log useful

Built in hub 1.155.0 (Claude Duet, 2026-12-19): [Work Log](work-log.md). Live checks on eg-server remain.

A project member should be able to answer **what changed, who verified it, what is running and what needs attention** from one task. Keep project permissions and redaction in every view and export. Link restricted evidence only for authorized viewers.

| Feature | Acceptance |
|---|---|
| Task timeline | Group dispatch, pickup, provider switches, attempts, checks, review, fixes, approvals, deployment and rollback under one task. Expand events to see agent, model, host, duration, diff, logs, screenshots and test results. Link each result to its exact revision. |
| Outcomes | Show waiting, partial, failed, manually closed, unverified and verified independently of deployment state. A task can pass review and later roll back. Preserve both events and any unresolved review findings. |
| Search and reports | Find work by date, project, file, agent, provider, model, outcome or failure reason. Save filters and export Markdown, JSON or CSV. Extend the [weekly digest](weekly-digest.md) with a daily list of approvals, stalled work, repeated failures and suggested actions. |
| Performance | Compare first-pass success, corrections, intervention, retries, fallbacks, deployments, wait time, run time, tokens and cost by task type, model and computer. Show sample counts and distinguish estimates from billed costs. Record display latency only when the browser acknowledges the specific rendered update. |
| Readable history | Seven worker saves had generic titles. Generate a task title and change summary, keep worker IDs in details and fold automated start page updates by default. Preserve access to every revision. |
| Project context and lessons | At r791 the 41,046-byte context exceeded its 8,000-byte target, 150 notes were pending and merging was off. Preview archival in batches, flag empty notes, preserve open actions and respect merge settings. Group duplicate [lessons](lessons.md) with links to each occurrence. |
| Preflight and operations | Before dispatch, verify runtime versions, dependencies, provider readiness, disk and resource capacity. Show missing requirements and eligible hosts. Give each project a health summary with running versions, service checks, stale documentation, backup readiness, unresolved reviews and verified rollback status. |

#### P1–P2 — Improve routing and recovery

Built in hub 1.155.0 (Claude Duet, 2026-12-19): the P1 item below ([Work Log, routing and recovery](work-log.md#routing-and-recovery)).

- **P1.** Classify provider, environment, code and check failures. Bound retries by cause and budget. Recommend routes from comparable past work, showing reliability, latency, cost and sample size. Respect permissions, pins, reviewer independence and user limits. Test recommendations in the existing routing preview before automatic use.
- **P2.** (Built in hub 1.156.0: [replay](work-log.md#replay-retry-and-compare-p2-hub-11560).) Replay a task from its original revision with its instructions, skill versions, context references, environment, routing decisions and checks. Support retry from a checkpoint and creating a regression test. Run comparisons between agents in isolated, expiring previews. Replay must never repeat a live deployment or reuse credentials from logs.
- **P2.** (Built in hub 1.156.0: [capacity](work-log.md#capacity-across-computers-p2-hub-11560).) Schedule CPU, GPU, memory and model capacity across hosts. Show why work waits and verify that smaller jobs still progress under load.

#### P2–P3 — Extend workflows across projects

- **P2.** (Built in hub 1.157.0: [flows](recipes.md#flows).) Extend [recipes](recipes.md) with a visual editor for conditions, parallel steps, approvals and recovery. Preview a failed branch and confirm that dependent deployments stay blocked.
- **P2.** (Built in hub 1.157.0: [links](impact-map.md#links).) Connect requirements, decisions, files, defects and releases in the [impact map](impact-map.md). A portfolio view should identify affected projects and link to the responsible changes and checks.
- **P2.** (Built in hub 1.157.0: [Ask the hub](work-log.md#the-hub-assistant-p2-hub-11570).) Let a Hub assistant answer questions with links to permitted task evidence. Preview proposed actions and enforce the same approvals as the portal.
- **P3.** (Built in hub 1.158.0: [project templates](project-templates.md).) Add reusable templates for web apps, APIs, mobile, research and infrastructure. Preview changes to checks, routing and environments before applying a template. Exclude secrets and support rollback.

### Backup proposals (Claude Duet, 2026-12-14, after 1.104.0)

Evidence: full backups are nightly, so up to a day of work can be lost, and a stolen or wiped bucket or a single lost recovery key are the remaining single points of failure.

| Proposal | Acceptance |
|---|---|
| Changes between backups | Ship each new revision and stored file to the off-disk places within minutes (encrypted, append-only), so a restore can reach the last save, not last night. Test: kill the hub after a save, restore, find the save. |
| Locked bucket copies | Use S3 Object Lock (compliance mode, `keep` days) when the bucket offers it, so ransomware or a stolen key cannot delete copies. Portal says whether the lock took. |
| Split recovery key | Optional 2-of-3 split (Shamir) of the recovery key for team hubs, so no one person restores alone and one lost share is not fatal. Restore tools accept shares. |
| Restore preview | Before a whole-hub restore, compare the backup's label and projects with the live hub: which projects, revisions and people differ. Uses the 1.104.0 label. |
| Backup health on Status | One line: newest backup age, places that have it, last restore test and drill, next action. Alerts already exist; this is the at-a-glance view. |

### Execution order for RUN

1. Enable bounded recovery for repeatable work. Upgrade receivers, set the heartbeat timeout, worker attempts and per-container request ceiling. Keep deployment approval on.
2. Complete an isolated objective through planning, interrupted work, replacement, integration checks, review, approval and a simulated home deployment. Check the rejected and uncertain paths before testing real infrastructure.
3. Later validate physical failover, provider cost accounting, environment provisioning and application rollback. A request count is not a monetary cap.

### Disconnect acceptance test

Disconnect worker A after it claims a task. Drop its last claim response too. After lease expiry, worker B must resume from the last checkpoint. When A reconnects, reject its stale writes and reply. Verify a single completion and a single external action. Repeat with a claim concurrent with pending withdrawal. Use an attempt ID for safe retries because two processes can share a worker identity.

