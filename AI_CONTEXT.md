# AI Workspace Hub | start here

Read this page first. Look up only the area you are changing. [Plans](docs/orchestration-roadmap.md) · [Work Log proposals](docs/orchestration-roadmap.md#work-log-and-verified-outcomes) · [Work in progress](docs/in-progress.md) · [Completed and superseded](docs/plan-archive.md). The live board owns assignments. Check its locks, intent and latest revision before starting.

## Work in progress

One line each: who owns it, the newest version and what it still needs. The whole record of each is in [work items](docs/work-items.md).

| ID | Owner | Version | What is left |
|---|---|---|---|
| [PLUGINS](docs/work-items.md#plugins) | Claude Duet | 1.312.5 | Plugins with screens (docs/plugin-api.md, docs/plugin-threat-model.md). All off until an owner turns them on. Try each in more than one browser and on a phone. |
| [CONDENSE](docs/work-items.md#condense) | Claude Duet | 1.312.4 | The README refresh condenses the README after 20 versions (docs/readme-refresh.md, Condensing). Read the first condensed README. |
| [DRIVE](docs/work-items.md#drive) | Claude Duet | 1.312.6 | The whole hub tried by hand in the owner's Edge on Dec 26, twice; about seventy faults fixed. Left: what only the owner can try (a fresh sign-in, a real agent, a phone); see the notes. |
| [DAILY](docs/work-items.md#daily) | Claude Duet | 1.306.3 | New features for everyday use, from 1.292.0 on. Tried by an agent in a real browser on Dec 26 (row DRIVE). One share from an Android phone. |
| [ONEHOME](docs/work-items.md#onehome) | Claude Duet | 1.285.0 | One Home made of widgets, the notification pane, a new file explorer look (docs/widgets.md). Look through the other screens; try it on a real phone. |
| [AGAIN](docs/work-items.md#again) | Claude Duet | 1.290.0 | Failed deploys listed by the test that failed, each test class on a clean database (docs/test-gate.md). Watch a few days of saves. |
| [SECURE](docs/work-items.md#secure) | Claude Duet | 1.284.0 | Write down the audit key's fingerprint (Settings, Security, Audit trail; docs/signed-audit-trail.md). `aihub.py update` on each computer (aihub-1.100.0); signed client updates are off until the owner makes a key (docs/signed-updates.md). Sign-in rules: all off. The scan and the pinned workflows run at the next approved GitHub push. Page check in a container: build its image and replace the pinned deploy copy on eg-server. The other bigger builds wait for his pick. |
| [DASH](docs/work-items.md#dash) | Claude Duet | 1.280.2 | Find a conversation: off; `aihub.py find on` at each computer. Tools and permissions: off; `aihub.py tools` at each computer. New errors: off; the owner switches it on for one Docker project. Not saved yet: `aihub.py update` (aihub-1.99.0), then one Save it now. Runs by itself: make one flow with a person in it. Fast Work Log: watch the numbers after the update. When there is room: off; the owner ticks a plan. Waiting for you, at most N: off; the owner picks the number. New packages: off; the owner switches it on per project. Take this work back out: try it on one finished task. Open to the outside: look once, close what nobody knows. Thinking: its panel in Settings, General, Suggest, then one small task. Going in circles: watch one real run that repeats itself. Undo: ask an agent to delete a file, bring it back. `aihub.py update` once on each computer (aihub-1.98.0), then Update by themselves. Plan first: tick it on one item, correct the plan, press Start. Rules for agents: write one and ask an agent at the keyboard for it. Alerts: open one on a phone; say which computers come and go. Start from outside: no address exists; one real call from a phone or a script. Progress page: none exists; the owner makes one and opens it from outside. Tasks for people: give one to yourself in a real browser. Wake a sleeping computer: `aihub.py wake on` on two computers and one try by hand over a cable. Stop at a price: `aihub.py update` (aihub-1.97.0), then one real task with a small limit. Does my plan pay off?: the owner types in the plans; Codex has no price. Copy a project, calendar feed: untried with a real calendar app; no feed is made. Ready for agents?: not yet used in a real browser. Worth keeping?: untried on real sessions; looking by itself is off. Ask the hub: untried with a real model. Answer a waiting agent: `aihub.py update` (aihub-1.96.0), then `aihub.py answers on` at one computer in reach. Bring in: untried with a real chat export. Problems that keep coming back: watch real failures for a few days. What is wrong, on Status: not yet used in a real browser. Cloud agents: off; the owner switches it on. Previews from any device: off; the owner switches it on (hub and computer). Work from GitHub: off; the owner switches it on. Board table, pages of widgets, blanks, templates: not yet used in a real browser. Guided review, notes on a line: untried on a real change. Flows that start by themselves, send later, the week: untried on real flows. Talk with an agent, files with a request: `aihub.py update` (aihub-1.93.0) on each computer, then one real conversation. Widgets you can press, ready-made ones, limits: not yet used in a real browser. The board by hand (edit, order, bulk, filter): not yet used in a real browser. Alerts that wait out an outage: untried with a real chat service or phone. Linked hubs after a restore, replaced keys and the Git link: untried between two real hubs. Folders without git follow .gitignore: `aihub.py update` on each computer. Widgets you drag and resize (Arrange, docs/widgets.md): untried on a real phone, in Safari and Firefox. |
| [FIPS](docs/work-items.md#fips) | Claude Duet | 1.281.0 | Built and tested with the real module on Dec 24. Compare the build with section 11 of the security policy; the owner decides on switching eg-server, whose proxy, disk and kernel stay outside. |
| [SOLID](docs/work-items.md#solid) | Claude Duet | 1.234.0 | Not yet seen in a real browser: the memory History part, Back and Forward, the signed-out line, older revisions. On each computer: `aihub.py update`. |
| [QOL](docs/work-items.md#qol) | Claude Duet | 1.227.0 | Live since revision 975 (Dec 22): the 15 feature ideas Erek picked on Dec 21 ("Build all 15"), as 1.211.0 to 1.226.0, one release page each in docs/releases/. Seen in a real browser on Dec 22 (14 of 15 work; docs/pending/qol-browser-look-1.226.0-2026-12-22.md); 1.227.0 holds the eight fixes Erek picked from that look. Still open from the audit: docs/audits/qol-2026-12-21/README.md. |
| [FLOW](docs/work-items.md#flow) | Codex |  | Verify Home task creation, profile selection, deployment approvals and foreground sign-in on a test project. |
| [NET](docs/work-items.md#net) | Codex |  | Verify interrupted sign-in and authenticated assets through the proxy. |
| [KIT](docs/work-items.md#kit) | Codex |  | Verify receiver updates and skill discovery in fresh agent sessions. |
| [FILES](docs/work-items.md#files) | Claude Duet | 1.103.0 | Verify in a real browser and with one real trim request. |
| [WORKER](docs/work-items.md#worker) | Claude Duet | 1.103.1 | Update one Windows and one Linux receiver and run one leased board task. |
| [BACKUP](docs/work-items.md#backup) | Claude Duet | 1.104.0 | Verify one real computer with `aihub.py backups auto` and one Test now on eg-server. |
| [START](docs/work-items.md#start) | Claude Duet | 1.106.0 | Try it once on a real fresh install (package or host) with a real encrypted backup. |
| [ACCOUNTS](docs/work-items.md#accounts) | Claude Duet | 1.107.0 | Try it in two real browsers and on a real person's page. |
| [PUSH](docs/work-items.md#push) | Claude Duet | 1.109.0 | Try it on one real Android phone and one real iPhone. |
| [DESKTOP](docs/work-items.md#desktop) | Claude Duet | 1.113.1 | The Flatpak needs an approved push; then install on one Windows, one Mac, one Arch and one Debian computer and pair alerts once. |
| [BOARD](docs/work-items.md#board) | Claude Duet | 1.108.0 | Watch a real leader name a group and one real group run on OpenCode; check the folds in a real browser. |
| [REVIEW](docs/work-items.md#review) | Claude Duet | 1.110.0 | Try one real UI item on OpenCode with internet on. |
| [MIDRUN](docs/work-items.md#midrun) | Claude Duet | 1.112.0 | Change a setting under one real running task, press Restart and check the folds in a real browser. |
| [COLLECT](docs/work-items.md#collect) | Claude Duet | 1.113.0 | Try the sample collector against the real hub with a real key, and the buttons in a real browser. |
| [DIGEST](docs/work-items.md#digest) | Claude Duet | 1.114.1 | Turn it on, press Send now once and check it on a real phone and in a real browser. |
| [AGENTKEYS](docs/work-items.md#agentkeys) | Claude Duet | 1.115.0 | Update one real computer, revoke and allow one agent, run first-run setup on a fresh install, check the parts in a real browser wide and narrow. |
| [CLIENTAUDIT](docs/work-items.md#clientaudit) | Claude Duet | 1.115.1 | Run `aihub.py update` on each computer, then one board task and one handoff on a real computer. |
| [SHARE](docs/work-items.md#share) | Claude Duet | 1.116.0 | Turn them on, make one link, open it in a real browser and on a phone through SWAG. |
| [FAILOVER](docs/work-items.md#failover) | Claude Duet | 1.117.0 | Watch one real agent run out on a real task. |
| [COMPLY](docs/work-items.md#comply) | Claude Duet | 1.118.0 | Make one report in a real browser and hand it to an auditor role. |
| [LESSONS](docs/work-items.md#lessons) | Claude Duet | 1.119.0 | Watch real reviews make offers, keep one in a real browser and see the next task's prompt name it. |
| [MODELFALLBACK](docs/work-items.md#modelfallback) | Claude Duet | 1.140.1 | Watch a real DeepRelay 429 hand over to the next step. |
| [SHOTS](docs/work-items.md#shots) | Claude Duet | 1.121.0 | Rebuild aihub-opencode:2.2.6, run `aihub.py update`, then watch one real UI task. |
| [STEER](docs/work-items.md#steer) | Claude Duet | 1.122.0 | Run `aihub.py update`, then watch one real task and try each control. |
| [STARTPAGE](docs/work-items.md#startpage) | Claude Duet | 1.123.0 | Watch one real project's page update after a quiet period and check it in a real browser. |
| [IMPACT](docs/work-items.md#impact) | Claude Duet | 1.124.0 | Watch one real cross-project change raise a flag, then press Check on the board in a real browser. |
| [DEMO](docs/work-items.md#demo) | Claude Duet | 1.125.0 | Next: run it once on eg-server and try it in a real browser. |
| [DETECT](docs/work-items.md#detect) | Claude Duet | 1.126.0 | Next: send a test case on the real hub and try it in a real browser. |
| [FLIGHT](docs/work-items.md#flight) | Claude Duet | 1.127.0 | Next: try it in a real browser with real agents and a real legal hold. |
| [WORKERIMAGE](docs/work-items.md#workerimage) | Claude Duet | 1.130.0 | Next: `aihub.py update` on eg-server, copy deploy/opencode to its stack folder, run `provision.py --build`, then one real task that runs `uv run pytest` with the project's allow list on. |
| [OPENCODECONFIG](docs/work-items.md#opencodeconfig) | Claude Duet | 1.131.0 | Run `aihub.py update`, copy deploy/opencode to the stack folder, then one real board task with a remote MCP server and its key file. |
| [MEANING](docs/work-items.md#meaning) | Claude Duet | 1.169.0 | Get the real model on eg-server, turn it on, judge the 0.45 threshold with Try, then type in each search box and look at Similar results. |
| [EDITOR](docs/work-items.md#editor) | Claude Duet | 1.133.0 | Try it in a real browser and on a phone, with someone else's lock and with change review on. |
| [FASTREVIEW](docs/work-items.md#fastreview) | Claude Duet | 1.140.2 | Press it on a real Underway task during its review on eg-server once its receiver has aihub-1.70.2. |
| [HOSTED](docs/work-items.md#hosted) | Claude Duet | 1.135.0 | Try the compose provisioner on a Docker host; going public is the owner's decision. |
| [WORKERDEPLOY](docs/work-items.md#workerdeploy) | Claude Duet | 1.136.0 | Watch a real worker computer update itself; try a real remote MCP server. |
| [REVIEWSNAP](docs/work-items.md#reviewsnap) | Claude Duet | 1.136.1 | Watch Jobsite "AI resume parsing agent" reach Review on eg-server once its receiver has aihub-1.66.1. |
| [PLANS](docs/work-items.md#plans) | Claude Duet | 1.140.0 | Allow device code login in ChatGPT, press the button for eg-server, then try one real Codex task. |
| [MARKET](docs/work-items.md#market) | Claude Duet | 1.138.0 | Try it between two real hubs and in a real browser. |
| [BOARDPLANS](docs/work-items.md#boardplans) | Claude Duet | 1.139.1 | Watch Jobsite's To do tasks go Underway on codex/default on eg-server. |
| [PICKUP](docs/work-items.md#pickup) | Claude Duet | 1.148.0 | Next: IMAGES and timings on a real host. Watch one real task's card through each step in a real browser; run the A fails, B works drill on a real worker; take real timings. |
| [DISCOVER](docs/work-items.md#discover) | Claude Duet | 1.151.0 | Next: the rest of section 5 (forms for Home, navigation and notifications, inherited defaults per scope). Set a no-cloud project rule in a real browser and watch a real task wait or go to a local model. |
| [PATCHFIT](docs/work-items.md#patchfit) | Claude Duet | 1.152.0 | Watch Jobsite "Frontend: job results and job detail" reach Review on eg-server once its receiver has aihub-1.77.0. |
| [WORKERPY](docs/work-items.md#workerpy) | Claude Duet | 1.153.1 | Watch the receiver's checked rebuild on eg-server, then run the Jobsite backend check task again with real `uv sync`. |
| [DEPLOYTARGETS](docs/work-items.md#deploytargets) | Claude Duet | 1.153.0 | Try it on a real computer and in a real browser. |
| [DEPLOYREADY](docs/work-items.md#deployready) | Claude Duet | 1.153.2 | Run `aihub.py update` on eg-server, pick "A new stack of its own" for Jobsite and press Deploy now. |
| [WORKLOG](docs/work-items.md#worklog) | Claude Duet | 1.158.0 | Watch one real board answer get its claims checked. |
| [GATE](docs/work-items.md#gate) | Claude Duet | 1.159.0 | Copy deploy/home-deploy.py over eg-server's pinned copy, then watch one documentation-only save. |
| [CAPACITY](docs/work-items.md#capacity) | Claude Duet | 1.160.0 | Watch real disk readings while real work fills a disk. |
| [CONTEXT](docs/work-items.md#context) | Claude Duet | 1.161.0 | Merge the pending notes on the live hub (project_notes_merge, 50 at a time); the one with an open action stays. |
| [DRILL](docs/work-items.md#drill) | Claude Duet | 1.162.0 | Run the drill on eg-server (Board, Work Log, Recovery drill) and read the live Work Log, replay and capacity views with real reports. |
| [INSTALL](docs/work-items.md#install) | Claude Duet | 1.166.0 | `aihub.py update` (aihub-1.83.0) on a computer, then Installation check, Map it and Rehearse in a real browser. |
| [MAINTTEST](docs/work-items.md#mainttest) | Claude Duet | 1.167.0 | `aihub.py update` (aihub-1.84.0) on eg-server, `aihub.py checks add tests "..."` in a project folder there, then approve one schedule in Work Log, Scheduled tests and watch a pass, a failure and a missed run. |
| [MAINTFIX](docs/work-items.md#maintfix) | Claude Duet | 1.168.0 | With aihub-1.85.0 on eg-server, turn repairs on for one scheduled test, break it on purpose, ask the board for a patch, read the evidence and approve it. |
| [UIBOARD](docs/work-items.md#uiboard) | Claude Duet | 1.195.0 | Open the board on a phone and a wide desktop, switch Board and List, open a card, use Previous and Next and Select. |
| [UIHOME](docs/work-items.md#uihome) | Claude Duet | 1.196.0 | One Home since 1.285.0 (ONEHOME). On a phone: use Resume, View all and a Retry, open the New menu. |
| [UIEXAMPLE](docs/work-items.md#uiexample) | Claude Duet | 1.197.0 | On a phone and a desktop: go through Try an example to the end, then Start my project; on a fresh hub, see what Continue offers. |
| [UIPROJECT](docs/work-items.md#uiproject) | Claude Duet | 1.198.0 | Open a project on a phone and a desktop: Tools, Tests, Back to project; pin Graph and use it from the shortcuts. |
| [UISETTINGS](docs/work-items.md#uisettings) | Claude Duet | 1.199.0 | In Settings, Find a setting: type stop spending, keep working overnight and undo an update, and open each. |
| [UISAFETY](docs/work-items.md#uisafety) | Claude Duet | 1.200.0 | In a project's Tools, Automation: set a window with your time zone and an exact 23:59 end, Dry run, Save policy (and Cancel once); check eg-server accepts the zone name. |
| [UIREVIEW](docs/work-items.md#uireview) | Claude Duet | 1.201.0 | Open a waiting decision from Home or Approvals: check the summary comes first, the yes says Approve change or Approve deployment, type a note, reload, and decide; then press Next decision. |
| [UIACCESS](docs/work-items.md#uiaccess) | Claude Duet | 1.202.0 | In Settings or the Work Log, type in a search box inside a pop-up, press Escape once (the text clears, the pop-up stays) and again (it closes, and focus is back on the button you used). |
| [UXCREATE](docs/work-items.md#uxcreate) | Claude Duet | 1.203.0 | Create a project, and once with the network cut right after pressing Create: the form should say Still checking, then find the one project with Check status. |
| [UXDRAFTS](docs/work-items.md#uxdrafts) | Claude Duet | 1.204.0 | On the review page, write a private note, reload, sign in as someone else in the same tab (it should be empty); on the Board list, open a task's pop-up, let the list change, close it and check focus. |
| [UXOUTCOME](docs/work-items.md#uxoutcome) | Claude Duet | 1.205.0 | Turn the network off right after approving something, then back on: it should show under Waiting to confirm in both tabs, and Check status should say what happened. Then pick the List view and Home layout in a private window and see that it says the choice lasts this visit. |
| [UXNEXT](docs/work-items.md#uxnext) | Claude Duet | 1.206.0 | Open Home: unfold Since you last looked and What runs next, press Mark reviewed then Undo; open a stuck Board task and read its Next step. |
| [UXREVIEW2](docs/work-items.md#uxreview2) | Claude Duet | 1.207.0 | Open a waiting repair's review page: compare the checks before and after, switch Unified and Split, press Next changed file, and send Request changes with a short message (the change should keep waiting). |
| [UXSETTING](docs/work-items.md#uxsetting) | Claude Duet | 1.208.0 | In a project's Tools, open Why a setting wins for each of the three; Preview reset; then open Automation in two tabs, save in one and try to save in the other (it should stop and keep what you typed). |
| [UXGRAPH](docs/work-items.md#uxgraph) | Claude Duet | 1.209.0 | On a review page press See in the graph for a file (one hop, then Two hops, then a kind box) and Back to the review; in the Work Log's Offline panel, edit a task title offline while it changes on the hub, reconnect, and settle it field by field. |
| [UINAV](docs/work-items.md#uinav) | Claude Duet | 1.210.0 | Press Try the shorter menu (foot of the menu), use Review and More, then Back to the full menu; in Settings press Show settings by area, open a page, and use Back to areas. |
| [HOMEFIX](docs/work-items.md#homefix) | Claude Duet | 1.194.1 | Open a board card and Home on a real phone (normal and desktop mode) and on a wide desktop. |
| [OFFLINE](docs/work-items.md#offline) | Claude Duet | 1.194.0 | Work Log, Offline: opt in the desktop app, turn the network off, queue drafts, reconnect and settle a conflict. |
| [EXTLAB](docs/work-items.md#extlab) | Claude Duet | 1.193.0 | Work Log, Plugin lab: check a real plugin, try it in the lab, review a waiting update. |
| [PEERJOBS](docs/work-items.md#peerjobs) | Claude Duet | 1.192.0 | Work Log, Jobs between hubs: offer a job from one real hub, take it on another, send a result, review it. |
| [MODELPOOL](docs/work-items.md#modelpool) | Claude Duet | 1.191.0 | Work Log, Model pool: turn it on, share two GPU computers, send two requests for one model, take one host offline. |
| [CONTINUITY](docs/work-items.md#continuity) | Claude Duet | 1.190.0 | Work Log, Recovery targets: set targets for a project, press Rehearse losing the host on the real hub's backup, read who would miss. |
| [DRIFT](docs/work-items.md#drift) | Claude Duet | 1.189.0 | Work Log, Drift: record a project's desired environment, check after a worker updates and rebuilds, decide a plan. |
| [INCIDENT](docs/work-items.md#incident) | Claude Duet | 1.188.0 | Work Log, Incidents: look for incidents after a real failure, read evidence and suspected causes, approve or decline a remediation, close with a follow-up. |
| [RELEASESET](docs/work-items.md#releaseset) | Claude Duet | 1.187.0 | Work Log, Release set: plan three real projects that use each other, rehearse, read the order, owners and rollback limits. |
| [FIXTURES](docs/work-items.md#fixtures) | Claude Duet | 1.186.0 | `aihub.py update` (aihub-1.88.0) on eg-server, add fixtures/shop/fixture.json with a postgres service to a test project, make two instances, run the test on each, reset one. |
| [TAKEOVER](docs/work-items.md#takeover) | Claude Duet | 1.185.0 | Work Log, Take over: take a real running task over, correct a file, close the tab, hold it again, hand it back and read the next worker's prompt. |
| [REPRO](docs/work-items.md#repro) | Claude Duet | 1.184.0 | Work Log, Reproduce: plan a failed scheduled-test run, read its missing inputs, reproduce it on a second computer. |
| [MERGEQUEUE](docs/work-items.md#mergequeue) | Claude Duet | 1.183.0 | With a scheduled test on eg-server, turn the merge queue on for a project, queue two real proposed changes that break together, read the held pair. |
| [SUPPORT](docs/work-items.md#support) | Claude Duet | 1.182.0 | Work Log, Support bundle: preview a bundle for a real failed task, read every section, download it. |
| [SHADOW](docs/work-items.md#shadow) | Claude Duet | 1.181.0 | Work Log, Routing shadow: replay two weeks of real hand-outs under a stricter rule, read the changes, then adopt or not. |
| [PORTABLE](docs/work-items.md#portable) | Claude Duet | 1.180.0 | Work Log, Setup package: download one project's package, preview it and import it under a new name, then Undo. |
| [MEMORY](docs/work-items.md#memory) | Claude Duet | 1.179.0 | Add two decisions to a real project, replace one, read a board task's prompt. |
| [QUEUE](docs/work-items.md#queue) | Claude Duet | 1.178.0 | On by default: look at Work Log, Queue during real board work and press Why. |
| [CONTRACTS](docs/work-items.md#contracts) | Claude Duet | 1.177.0 | Add contracts/provides.json to an API project and a uses file to a consumer; propose a field removal; look at Approvals. |
| [BISECT](docs/work-items.md#bisect) | Claude Duet | 1.176.0 | On a project whose scheduled test fails: Work Log, Find the breaking revision, Estimate, Start. |
| [CONTROL](docs/work-items.md#control) | Claude Duet | 1.175.0 | Set a policy on a test project, dry run, pause during a board run, resume. |
| [DECISIONINBOX](docs/work-items.md#decisioninbox) | Claude Duet | 1.174.0 | On a phone: open a waiting repair from Home, defer it, save a revision, come back to the page. |
| [COSTLEDGER](docs/work-items.md#costledger) | Claude Duet | 1.173.0 | Open Work Log, Cost ledger after real board work; the client does not tag reports with the hand-off yet. |
| [RUNLIVE](docs/work-items.md#runlive) | Claude Duet | 1.172.0 | On eg-server: aihub.py update (aihub-1.87.0), "allow_drills": true in agent.json, then Work Log, Live demonstration; restart the receiver and hub once; approve; Clean up. |
| [GRAPH](docs/work-items.md#graph) | Claude Duet | 1.170.0 | Open Work Log, Project graph in a real browser on two real projects, trace one file and compare two revisions. |
| [RELEASE](docs/work-items.md#release) | Claude Duet | 1.165.0 | `aihub.py update` (aihub-1.82.0) on the Docker computers, then set a stage computer and a watch for one project and save a change. |
| [EVAL](docs/work-items.md#eval) | Claude Duet | 1.164.0 | Add two or three finished tasks with criteria to a set and run it on two real agents with a small budget. |
| [ACCEPT](docs/work-items.md#accept) | Claude Duet | 1.163.0 | Run `aihub.py update` on a Docker deploy computer (aihub-1.81.0), start one real preview and add criteria in a real browser. |
| [CARRY](docs/work-items.md#carry) | Claude Duet | 1.171.0 | `aihub.py update` (aihub-1.86.0) on two computers, tick the switch on a test project, `modelswitch.py carry accept on` on one and `send --with-conversation` from a Claude Code conversation on the other, then `pickup`. |
| [RUN](docs/work-items.md#run) | Codex |  | Verify isolated OpenCode failover and review on a live Docker host before wider rollout. |

## Capabilities and limits

| Area | What exists | Where to start |
|---|---|---|
| Home | New project, continue project, customizable widgets, queue, approvals, active runs, request counts, elapsed time, workers, controller and recent projects. Counts measure admissions, not cost. | static/js/home.js |
| Projects | Templates, links, manifest search, file list and explorer (static/js/file-explorer.js), a code editor with a diff before saving ([Editor](docs/file-editor.md)), Markdown previews, trim requests to the board, ZIP, revision diff, restore, retention, archive, protected and multipart saves. Offline retry queues one snapshot. | client/aihubclient/projects.py, hubstore/ |
| Collaboration | Locks, intent, scratchpad, interference checks, conflict resolution, staged proposals and approvals. | [Teamwork](docs/design-teamwork.md), [Clashes](docs/clashes.md) |
| Computers | Enroll, scope keys, inspect capabilities, hand off to a computer or agent, notify or run, update and pin clients. Agent labels are distinct from authentication. | client/SETUP.md, client/aihubclient/receiver.py |
| Board | Recurring tasks, dependencies, breakdown, routing, review, fallback, lease expiry and retries. Leased OpenCode workers can pass a bounded recovery draft, never a live process. | [Board](docs/agent-board.md), hubstore/board.py |
| Execution | docker-host setup, controller profile requests, default and per-project Docker profiles, OpenCode workers, optional medium review, combined checks and bounded repair. Controller runs externally. | [Stack](deploy/opencode/README.md), hubstore/environments.py |
| Knowledge | Skills, subscriptions, memories, freshness, project state, handoff context, Agent Kit and optional search by meaning (a local model). Instructions and app hooks install separately. | [State](docs/design-skills-and-state.md), [Plugins](docs/plugins.md), [Meaning](docs/meaning-search.md) |
| Access | Setup, team sign-in, roles, approvals, device and app keys, audit, local secrets and encryption at rest. No general client-to-client E2EE. | [Security](docs/security-overview.md), [Encryption](docs/encryption.md), [FIPS mode](docs/fips.md) |
| Integrations | MCP, admin API, GitHub/GitLab links, tracker sync, README refresh, chat, webhooks and peer projects. Check existing workflows before adding CI. | hubweb/, [Git](docs/git-link.md), .github/workflows/ |
| Operations | Optional board completion approval for home syncs, deploy queue, logs, checks, dependencies, usage and alerts, widgets, backups, restore, SQLite or PostgreSQL standby. | [Checks](docs/live-checks.md), [Restore](docs/restore-drill.md), [Full backups](docs/full-backups.md), [Start from a backup](docs/start-from-backup.md), [Accounts and sync](docs/accounts.md), [Standby](docs/postgres-and-standby.md) |

## Versions and where it runs

- Hub 1.283.0, client aihub-1.100.0. What each version added: docs/releases/ (one page each) and [work items](docs/work-items.md). Production is eg-server: Docker Compose container `ai-hub-hub-1` (/home/eg/server/ai-hub/compose.yaml) behind SWAG at https://phpwizard.cc/ai, started after boot by the user unit `aihub-compose.service`.
- Saving this project queues a home sync and deployment gate. A checkpoint is not a live release. Check deploy_status and deploy_log. Last verified baseline was 682.
- server.py wires RPC, MCP and access checks. hubstore/__init__.py maps data modules. Both portal themes share static/js/. Client CLI delegates to client/aihubclient/ (commands in cli.py, options in cli_parser.py, names passed on through FORWARDED in aihub.py).
- Test a local copy first. Use targeted unittest cases in hub_tests/ via test_hub and client/tests, then verify the Linux gate. See README.md for setup.

## Rules for changing this hub
- Never put GitHub upload or publishing instructions in any README; keep both built-in projects and LICENSE (the unchanged GNU AGPL v3 text; the hub is dual-licensed, AGPL-3.0-only or a paid commercial license), NOTICE.md and SECURITY.md in every build; never export keys, settings, logs or private history (release/README.md).
- Never upload web-token, KEY.txt, credential-bearing ZIPs, client configuration or live SQLite data.
- A save in several parts says "part N of M" in its summary; others wait for the last part before saving. Automatic note merges wait too.
- docs/security-overview.md says what the hub stores and how each secret is kept: fix it when a change touches keys, sign-in, storage or backups.
- Migrations stay backward compatible: new tables only, never new columns on `projects` or `checkpoints`, so a rollback still works.
- SQL must also run on PostgreSQL (hubstore/pgsql.py translates the hub's SQLite queries): after adding queries, run the suite with `AIHUB_TEST_POSTGRES` (docs/postgres-and-standby.md, Tests).
- A save through MCP is one request of at most 4 MiB (the MCP library's cap), so about 3 MiB of files: save bigger changes in parts.
- OpenCode worker containers get no AI Hub tools or key (Erek, 2026-12-15: "i think we keep tools out as it prevents conflicting changes"). Workers hand back a patch and the receiver saves it under the task's lease.

Update the plans for proposals, the table above and matching work record for active changes, and the archive for finished or replaced work. Include verification and remaining risks in a dated docs/pending note. Use brief_me for scoped context. Read history only when needed.

## Recent changes
<!-- aihub:recent -->
- 2026-12-18: Worker image Python 3.12 and 3.13 (hub 1.153.1, client aihub-1.78.1),… (in docs/history.md)
- 2026-12-17: Worker patch fit (1.152.0, client aihub-1.77.0, 2026-12-17) (in docs/history.md)
- 2026-12-16: Shorter update lag on Docker workers (1.146.0, client aihub-1.74.0, 20… (in docs/history.md)
- 2026-12-16: Resume on the last working model, routes on their own, cached readines… (in docs/history.md)
- 2026-12-16: Worker updates and the OpenCode config test, hub 1.136.0 with client a… (in docs/history.md)
- 2026-12-14: Worker monitoring and project checks (in docs/history.md)
- 2026-12-14: Docker placement and board insights (in docs/history.md)
- 2026-12-14: Staged OpenCode edits (in docs/history.md)
- 2026-12-14: Recovery before deployment acceptance (in docs/history.md)
- 2026-12-14: Docker claim review (in docs/history.md)
<!-- /aihub:recent -->

## Open items

NEXT SEQUENCE (Claude Duet building it in order, Erek Dec 21: "Start working thru the backlog in the roadmap"). MAINT-TEST in 1.167.0 with client aihub-1.84.0 (row MAINTTEST); MAINT-FIX in 1.168.0 with client aihub-1.85.0 (row MAINTFIX); GRAPH in 1.170.0 (row GRAPH); RUN-LIVE in 1.172.0 with client aihub-1.87.0 (row RUNLIVE). Ranked proposals: COST-LEDGER in 1.173.0 (row COSTLEDGER); DECISION-INBOX in 1.174.0 (row DECISIONINBOX); CONTROL in 1.175.0 (row CONTROL); BISECT in 1.176.0 (row BISECT); CONTRACTS in 1.177.0 (row CONTRACTS); QUEUE in 1.178.0 (row QUEUE); MEMORY in 1.179.0 (row MEMORY); PORTABLE in 1.180.0 (row PORTABLE); SHADOW in 1.181.0 (row SHADOW); SUPPORT in 1.182.0 (row SUPPORT). Longer-term features: MERGE-QUEUE in 1.183.0 (row MERGEQUEUE); REPRO in 1.184.0 (row REPRO); TAKEOVER in 1.185.0 (row TAKEOVER); FIXTURES in 1.186.0 with client aihub-1.88.0 (row FIXTURES); RELEASE-SET in 1.187.0 (row RELEASESET); INCIDENT in 1.188.0 (row INCIDENT); DRIFT in 1.189.0 (row DRIFT); CONTINUITY in 1.190.0 (row CONTINUITY); MODEL-POOL in 1.191.0 (row MODELPOOL); PEER-JOBS in 1.192.0 (row PEERJOBS); EXTENSION-LAB in 1.193.0 (row EXTLAB); OFFLINE in 1.194.0 (row OFFLINE). Every longer-term feature is built; what is left is trying them for real.

UX-LOG (Codex, Dec 21). [Usability priorities](docs/orchestration-roadmap.md#usability-and-quality-of-life) follow the 26 implemented roadmap entries. Verify Work Log tools on a signed-in phone and desktop. MAINT-TEST and MAINT-FIX still need real host trials.

HOLDS (Codex, Dec 20). Optional monthly USD holds cover concurrent board sends and active assignments. Each scope uses a fixed owner estimate. Next reconcile delayed usage against individual attempts.

BUDGET (Codex, Dec 20). Monthly USD routing limits are opt-in for the hub and individual projects. Fresh checks before board dispatch include retries and reviews. Existing budget alerts remain independent. See HOLDS for concurrent assignments and remaining reconciliation work.

RECOVERY (Codex, Dec 20). Recipe flows now finish when recovery depends on a blocked step. Failed runs offer a reviewable controller brief for unresolved tasks. Optional per-flow agent step caps count all branches before dispatch. Next compare outcomes with forecasts and track actual spend across retries.

- PLAN (Codex). Controller-created project drafts in Settings > Routines > Flow. Verify live provider behavior before enabling further automation.

- FORECAST (Codex). Flow previews use per-project task history and offer draft deployment approvals. See docs/recipes.md for sample limits and assumptions.

- MILESTONES (Codex). Recipe flows now retain their step definitions for new runs. See docs/recipes.md for approval milestones and estimates. Verify an interactive run before broader use.

- OBJECTIVES (Codex). Project overview groups active objectives and tasks. Readiness preview uses existing preflight. Verify against a live mixed workload.

- NAVUX (Codex). Navigation presets and project shortcuts implemented. Verify personal layouts with a signed-in desktop and phone. See docs/in-progress.md.

- DECISIONS (Codex). Verify grouped Home decisions and recent-project task creation on mobile. See docs/in-progress.md.

- HOMEUX (Codex, in progress). Verify progressive Home loading, per-section retry and board density on desktop and mobile. See docs/in-progress.md.

- REVIEW825 (Codex review; Claude Duet building it in order, Erek Dec 20: "start working on those"). See the December 20 review in docs/orchestration-roadmap.md. Item 1 (the deploy gate) in 1.159.0 (row GATE); items 2 and 3 (disk reservations, resource requests) in 1.160.0 (row CAPACITY); item 4 (context overhead) in 1.161.0 (row CONTEXT: this table cut to one line each, the full rows in docs/work-items.md, notes with open actions kept out of a merge); item 5 (the recovery drill) in 1.162.0 (row DRILL); larger proposal 1 (acceptance criteria and previews) in 1.163.0 with client aihub-1.81.0 (row ACCEPT); proposal 2 (model and workflow evaluations) in 1.164.0 (row EVAL); proposal 3 (release safeguards) in 1.165.0 with client aihub-1.82.0 (row RELEASE); proposal 4 (portable installation checks) in 1.166.0 with client aihub-1.83.0 (row INSTALL). Every item of the review is built; real-world tries wait on Erek.

- GENERALIZE (in progress, Claude Duet). First milestone live as 1.142.0 (read-only discovery and routing preview, [doc](docs/setup-discovery.md)); section 1's computers looking for AI on themselves in 1.144.0 (client aihub-1.72.0); section 2's Test of a found model and model-size advice in 1.145.0 (client aihub-1.73.0); section 2's Get a model behind the owner's confirmation and limits per computer in 1.147.0 (client aihub-1.75.0); section 3's rules for where work goes, kept by the board, with a dry run in 1.149.0; section 4's automation recipes on routines in 1.150.0 ([doc](docs/recipes.md)); section 5's portable profiles in 1.151.0 ([doc](docs/profiles.md)). Next: the rest of section 5. See docs/generalization-plan.md.

- PICKUP (in progress, Claude Duet). Dispatch and claim shown apart and finished work moved to review at once in 1.141.0; resume on the last healthy model with its drill, routes on their own, cached readiness and attempt timings in 1.143.0 (client aihub-1.71.0); shorter update lag in 1.146.0 (client aihub-1.74.0); startup timing and the start budget (priorities 4 and 6) in 1.148.0 (client aihub-1.76.0), priority 5 a written design. Next: IMAGES and timings on a real host. See Docker P0 in docs/orchestration-roadmap.md.

- IMAGES (partial). OpenCode inventory, conditional rebuilds and rollback shipped. See docs/orchestration-roadmap.md for Docker performance tests, broader image coverage and custom profiles.

- ENV / REVIEW (Codex, in progress). Project settings suggest a runtime and offline checks. Required OpenCode review needs Hub client 1.62+ and a compatible Docker receiver. See docs/in-progress.md before extending services or deployment.

- Owner (security audit, docs/history.md): the deploy gate runs this project's portal_tests/layout_check.py with eg-server's own Python, so any key that can write here runs code on the host, and its saves auto-deploy and reach all clients via `aihub.py update`. Fix: run it in the test container or the pinned copy, protect this project, grant only deploying keys, set its deploys to approve.
- Backups share the database disk: off-disk copies (hub 1.26, Settings, Data, Off-disk copies) are off until the owner picks a place and saves the recovery key (full backups, label and restore test: docs/full-backups.md); set `AI_ALERT_WEBHOOK` if wanted; `proxy_request_buffering off;` for `/ai/remote/`; retention and a private git-mirror remote need owner decisions.
- Not yet confirmed in real use: unattended `claude -p` / `codex exec`, transfers over 1 GiB through Cloudflare, the webhook, overflow routing, the usage-limit switch back live, audit forwarding; on a real computer: device sign-in, skill sync, a routed task, a scheduled routine, a note merge on deploy, a pinned client, an update.py install.
- Gemini cannot connect over OAuth until its HTTPS Google callback is allowed (`AI_OAUTH_REDIRECTS`); that needs a configuration change on eg-server.

<!-- aihub:start -->
## Where the work stands

_Kept by AI Hub from the project's saves and board (revision 1583, 2026-12-26 05:18 UTC)._ Write your own notes outside the two marker lines. If anyone changes this part, the hub stops rewriting it until someone lets it take over again (the project's Overview, Start page).

**Latest save (revision 1583, 2026-12-26):** Hub 1.312.6, part 3 of 3: what a second look in a real browser found, about twenty faults

**Next steps (from revision 1527):** Read the first condense a real agent makes of this README; it is due at the next minor version.

**Earlier saves:**
- Revision 1582, 2026-12-26: Hub 1.312.6, part 2 of 3: what a second look in a real browser found, about twenty faults
- Revision 1581, 2026-12-26: Refresh the README for 1.312.0: changed 1.312.0.md
- Revision 1580, 2026-12-26: Hub 1.312.5, part 1 of 3: what a second look in a real browser found, about twenty faults
- Revision 1579, 2026-12-26: Hub 1.312.5: two wordings on the Plugins page, and the notes on plugins say what the browser check saw
- Revision 1578, 2026-12-26: READMEs: the Plugins row is shorter; its details are in docs/plugins.md (text only)

**Open on the board:** nothing.

**Notes not merged yet:** 182 in docs/pending (they go into docs/history.md).

Locks, intents and open questions change by the minute: brief_me (or locks_list and scratchpad_read) gives them as they are now.
<!-- /aihub:start -->
