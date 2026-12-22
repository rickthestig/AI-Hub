# Worker image Python 3.12 and 3.13 (hub 1.153.1, client aihub-1.78.1), 2026-12-18

Why: a Jobsite board task (item "Check functionality and deploy to server", backend task) could not `uv sync`: the worker image's only
Python was Debian's 3.11.2, ENV set UV_PYTHON_DOWNLOADS=never and UV_PYTHON_PREFERENCE=only-system, and Jobsite needs >=3.12. The worker
fell back to a 3.11 venv (404 tests passed), so the project was never checked on the Python it asks for.

Change:
- deploy/opencode/Dockerfile: worker tools 4; `uv python install 3.12 3.13` at build time into /opt/uv-python (world-readable),
  python3.12/python3.13 in /usr/local/bin; ENV UV_PYTHON_PREFERENCE=system, UV_PYTHON_INSTALL_DIR=/opt/uv-python, downloads still never.
- client/aihubclient/worker_images.py: SMOKE_PYTHONS added to the smoke check from tools 4.
- hubstore/environments.py: the OpenCode tools text names the new Pythons.
- Tests: client/tests/test_worker_images.py (real Dockerfile is tools 4; smoke script asks for the Pythons only from tools 4).

Checks:
- Client tests in the cloud copy (see in-progress entry for the count).
- Checked locally with uv 0.11.32: a managed 3.12 installed to a separate folder, then read-only as user nobody with downloads off and
  no network, `uv run python` in a requires-python >=3.12 project used it.
- Not checked: a real `docker build` of the image (no Docker in the cloud), the receiver's automatic rebuild on eg-server, the Jobsite
  backend task run again with uv sync.

Risks:
- The build downloads the Pythons from uv's release site at image build time, so a build without internet fails at that step (the old
  image stays, since the checked build keeps -previous).
- The image grows by roughly 100 MB.
- UV_PYTHON_PREFERENCE=system (was only-system) lets uv pick a managed Python when the system one doesn't fit; with downloads off, only
  the two installed at build time can be found.

---

# Worker patch fit (1.152.0, client aihub-1.77.0, 2026-12-17)

Why: Jobsite board task bt_a87d33d8b688 "Frontend: job results and job detail" looped on eg-server. Each OpenCode run took one to two hours, then the hub refused its hub-changes.patch with "Hunk ... does not match the current file" and "not in this revision; add it with content". Jobsite revision 28 was the latest through every failing run, so the base was not stale: the worker's own patch did not fit its own checkout (made from its own commits or an earlier patch). The board then sent the same work round again.

What changed:
- client/aihubclient/worker_patch_fit.py (new): fit() splits the worker's patch, checks each diff against the starting revision's file with the hub's placement rules (exact at the header line, nearest exact match, then ignoring trailing spaces), and rebuilds a misfit file from the worker's copy (/task/source) as a whole-file diff, a new file or a delete. Refuses links, binary or over-size files, and files missing or unchanged in the copy, with a clear error and nothing staged. A patch that cannot be split falls back to worker_wrap.checkout_patch of the whole copy.
- client/aihubclient/project_worker.py: _result calls fit() for every worker patch outside review runs, while the workspace still exists; the note goes on the task's answer. The worker prompt asks for a patch made against /task/source at the starting revision.
- client/tests/test_worker_patch_fit.py (new, 8 tests), including a check that the fit rules agree with hubstore/textpatch.apply_diff when the hub's code is beside the client.
- client/aihub.py CLIENT aihub-1.77.0; server.py VERSION 1.152.0; docs/releases/1.152.0.md.

Checks: 8 new tests OK in the cloud copy; the full client suite and the hub suite run on eg-server's deploy check.

Risks:
- A misfit file is taken whole from the worker's copy, so any other change the worker made to that same file comes along too (the review still sees it).
- When the worker's copy is gone or does not have the file, the run fails with a named error instead of looping; nothing is staged.
- Not yet tried on a real worker. Watch bt_a87d33d8b688's next run on eg-server after its receiver has aihub-1.77.0.

---

# Shorter update lag on Docker workers (1.146.0, client aihub-1.74.0, 2026-12-16)

Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and a new generalization plan, start work on the items in both".
This is priority 3 "Shorten update lag" from Docker performance and lifecycle in [the roadmap](../orchestration-roadmap.md) (Codex,
revision 745), on top of hub 1.145.0.

## Change

- client/aihubclient/worker_stack.py:
  - A stack update that finds worker containers running saves state busy with `pending`, `waiting_since` (when the wait began, kept
    while it waits) and `waiting_for` (the hub version it last saw). A newer version arriving meanwhile replaces `waiting_for`; the note
    says only that one will be applied. `report()` still sends the hub only state, version, at, note and image.
  - `after_task(hub, stack)`: called by project_worker._run when an attempt's containers are down. With a pending update, no fresh run or
    build lock and no worker container left, it spawns `aihub.py worker-stack update --auto` like tick(). It never raises.
  - `.aihub-stack-run` (RUN_LOCK) is held for a whole sync; a second start returns `joined` and saves nothing; tick() and after_task skip
    while it is fresh. It is one of the module's own names, never accepted from the hub.
  - Docker listing errors (`docker ps` failing) defer: state busy, pending, the reason in the note, nothing written or built. Before, the
    error was taken as no containers. The other LOCK holder path is now pending too.
  - The pulls moved out of the rebuild into `_runtime`: when the hub's stack version differs from `refreshed` or the worker image was
    rebuilt, it pulls the Python gateway (always) and each build profile image already present (dev.IMAGES, the ones this computer opted
    into); the base profile is no longer pulled when absent. Image ids go in state `runtime` ({ref: id}), apart from `built` (the four
    OpenCode inputs' digest). Failed pulls go in `pull_failed` with `pull_failed_at`, are named in every note until they succeed, and only
    they are tried again after PULL_RETRY (3600 s). An unchanged deploy makes no pull and no build.
  - Embedded Vibe: when Vibe.Dockerfile is in the stack folder and `aihub-vibe-gateway:1` is present, `vibe` keeps {id, inputs}. A new
    image id (rebuilt by hand) takes the current Vibe.Dockerfile as its inputs; the same id with a changed file adds a note to run
    `provision.py --build-bridge`. It is never pulled or built here.
  - `aihub.py worker-stack status` prints when a wait began and the runtime image ids.
- client/aihubclient/project_worker.py: `_run` calls worker_stack.after_task after `down()` (3 lines).
- client/aihub.py CLIENT aihub-1.74.0; docs/worker-updates.md new section "Shorter wait after a deploy"; docs/releases/1.146.0.md.
- Hub unchanged apart from VERSION: the states and image values sent are the ones hubstore/worker_status.py already accepts.
- Paths: client/aihubclient/worker_stack.py, client/aihubclient/project_worker.py, client/aihub.py, client/tests/test_worker_stack.py,
  docs/worker-updates.md, docs/releases/1.146.0.md, server.py, AI_CONTEXT.md, docs/in-progress.md.

## Checks

- client/tests/test_worker_stack.py, 9 new cases (20 in all): a busy host waits, coalesces two versions (wait start kept, newest applied
  once) and starts after the last task (not while another runs, not twice); Docker listing errors defer for files and for a rebuild; an
  unchanged deploy pulls and builds nothing three times running, and a new version without image changes refreshes the gateway once; only
  present profiles are pulled and tracked apart from the worker image; an offline registry is reported, not retried before PULL_RETRY,
  then cleared; going back to older hub files rebuilds, keeps the replaced image as -previous and `rollback` puts it back; the Vibe
  gateway note appears when its Dockerfile changed and goes when the image is rebuilt; one update at a time.
- Client suite 579 OK (1 skipped) in the cloud copy.

## Risks and not tried

- Not tried with a real Docker engine or a real receiver: the cloud copy has no daemon.
- after_task runs in the attempt's own process. A receiver that runs tasks in another way never calls it, and then the 15-minute round
  picks the update up as before.
- An image-check container (aihub.role=image-check) from a build counts as a running worker, so an update can wait for a build's check to
  end. That is the safe side.
- The first sync after a computer moves to aihub-1.74.0 has no `refreshed` record, so it pulls the gateway and present profiles once.
- A docker pull of a large profile image can take minutes; it runs in the update's own process, not the receiver's.
- docs/security-overview.md is unchanged: no key, sign-in or storage change.

---

# Resume on the last working model, routes on their own, cached readiness and timings (1.143.0, client aihub-1.71.0, 2026-12-16)

Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and a new generalization plan, start work on the items in both".
This is P0 "Resume on the last working model", the client half of the P0 regression drill, priorities 1 (recover capacity) and 2 (reduce
readiness overhead) and the client part of "Measure first", from Docker performance and lifecycle in [the roadmap](../orchestration-roadmap.md)
(Codex, revision 745). P0 parts 1 and 2 went out as hub 1.141.0.

## Change

- client/aihubclient/project_worker.py: `route_key` names the work (project, host name, the VIBE and DEEPRELAY key files' path, size and
  time, role work or review, tier, medium model, fallback mode, steps and providers) as a 24-character SHA-256 prefix. `_remember` keeps the
  model that finished it for 7 days (200 at most); `_first_live(task, model, providers, prefer)` starts on the selected model unless its
  provider is out, else on the remembered model when it is in the chain and live, else on the chain's first live model, else raises
  RoutesOut ("Every model this task may use is out of usage on <host> for now (...). The next try here is after HH:MM UTC.").
- After a failure the fallback puts the remembered model first and skips every provider still cooling down (`providers_out`), not only
  those that failed in this attempt.
- `worker-routes.json` beside the client config (hub.CONFIG): out providers and remembered models, written atomically with mode 600,
  read once per process, bad entries ignored. Only when CONFIG is a real path (tests and old setups keep memory only).
- Priority 1: readiness checks each route on its own (`_key_ready`): the DeepRelay key file alone offers DeepSeek Flash; the Vibe key file,
  a Vibe Bridge address and its gateway image offer Mistral Large 4 and GLM 5.3; plan models as before. `_provider_keys_ready` is kept for
  callers. Running a model still checks only its own provider's key file (`_plan`), as before.
- Priority 2: `development.inspect_images` reads several images in one `docker image inspect`, keeping the ones found when others are
  missing. `worker_images.images_seen` keeps the facts for SEEN_FOR 300 s (MISSING_FOR 30 s while the worker or Python gateway image is
  missing), per engine (DOCKER_CONTEXT, DOCKER_HOST); `forget()` runs after a rebuild, a rollback, the stack update's pulls and a failed
  `compose up`. `docker compose version` is cached the same way. `docker ps` (live slots) runs on every probe. The worker image's tools
  version and the plan engines come from the same read (`state_from`, the aihub.worker.plans label). Per probe: about 7 Docker commands
  before, 1 within the cache time, 3 when it looks again.
- Measure first (client part): new client/aihubclient/worker_timings.py times each Docker attempt (prepare, workspace, start, work, stop,
  result) and counts its Docker commands (development.docker, inspect_images and the attempt's Compose runs, per thread); one JSON line
  per attempt in worker-timings.jsonl beside the config (2000 kept, mode 600): time, role, model, outcome, step seconds, total, Docker
  count, worker image id, cold (first use of that image id here). No prompt, answer, path, key or sign-in. `aihub.py worker-timings`
  prints median and p95 per step, warm and cold apart (`--json`, `--clear`). Queue-to-claim is on the board card from 1.141.0.
- client/aihub.py CLIENT aihub-1.71.0; cli.py and cli_parser.py the worker-timings verb; deploy/opencode/README.md fallback paragraph,
  routes on their own, and a new "Readiness checks and timings" section.
- tests/test_worker_stack.py stopped its two patches of the same module in order, which left its fake docker in place for later tests;
  it now stops them in reverse.
- Paths: client/aihubclient/{project_worker,worker_images,worker_stack,development,worker_timings,cli,cli_parser}.py, client/aihub.py,
  client/tests/{test_worker_fallback,test_worker_routes,test_worker_readiness,test_worker_timings,test_project_worker,test_worker_plans,
  test_worker_stack,test_client_reshape}.py, deploy/opencode/README.md, server.py, docs/releases/1.143.0.md, AI_CONTEXT.md,
  docs/in-progress.md.

## Checks

- client/tests/test_worker_routes.py, 7 cases, the roadmap's drill: A fails, B works, restart, B fails, C works, and A is never asked while
  it cools down; a flaky 503 is not replayed from the top; after the cooldown the selected model is tried again; no leak to another project,
  a review or a changed chain; a code failure is not an outage; with every route out nothing runs and the error says out of usage and when,
  also after a restart; a broken routes file is ignored.
- test_worker_fallback.py: the old "every provider out, try the selected model anyway" case now expects RoutesOut.
- client/tests/test_worker_readiness.py, 13 cases: DeepSeek without Vibe, Vibe without DeepSeek, a Vibe key without the bridge or its
  gateway image, no route, no worker image, the Docker commands per probe (compose, one inspect, ps; then ps alone; again after forget),
  a missing image seen again after 30 s, tools and plan engines from the one read, one cache per engine, inspect keeping found images,
  engine down or access denied raising, docker.io spellings.
- client/tests/test_worker_timings.py, 6 cases: steps, Docker count, cold then warm, failed attempts written and left out of the figures,
  median and p95, the command, the line cap.
- Client suite 570 OK (1 skipped) in the cloud copy.

## Risks and not tried

- Not tried on a real worker or a real receiver restart. A remembered model whose provider has since lost its key file is skipped only by
  the key-file part of the route key (a new key file makes a new key).
- RoutesOut reaches the hub as a failed reply saying out of usage, which the board's OUT_OF_USAGE pattern counts as that agent being out
  for an hour (board._empty); an hour can be longer than the client's 30 minutes.
- The readiness cache can report an image for up to 5 minutes after someone removes it by hand; the attempt then fails to start, which
  forgets the cache. An image rebuilt by hand with provision.py while the old one is still there shows its new tools version within 5
  minutes. A computer offering only DeepSeek Flash now gets board work it did not get before.
- The Docker count covers commands this client runs, not the containers' own work; CPU, memory, bytes pulled and disk per attempt are not
  measured yet (they need the engine's stats on a real host).
- None of this was tried with a real Docker engine: the cloud copy has no daemon. Erek's hosts give the first real numbers.
- worker-routes.json and worker-timings.jsonl hold no secret (hashes, model names, provider names, times); docs/security-overview.md is unchanged.

---

# Worker updates and the OpenCode config test, hub 1.136.0 with client aihub-1.66.0 (2026-12-16)

Claude Duet (session_01QAzhiuVvDAaH43E2xb1fEF), WORKERDEPLOY. Erek, 2026-12-16: "The auto deploy should be working or implemented if it is
not, and the custom opencode should be tested by a script before being implemented".

## What changed

- Hub: hubstore/worker_deploy.py (new: worker_stack_files for a computer's own key, worker_after_checkin queues the client update for an
  idle Docker-worker computer, worker_updates_get/set; tables worker_autodeploy, meta worker_updates). hubstore/worker_status.py accepts a
  `stack` part in the worker report. server.py calls worker_after_checkin after device_register; worker_stack_files is a computer-only,
  read op (access.py READ_OPS, audit_web.py CHECKINS, operations.py DEVICE).
- Hub: hubstore/opencode_config_test.py (new: schema, models, internet allow list, a live MCP initialize with key files; tables
  opencode_config_tests and opencode_key_tests). hubstore/opencode_setup.py tests every save (a failing "Save and use" becomes a draft),
  refuses Use on a failing version, tests AI setup drafts, tries new key file versions and gives workers the newest passing one; new op
  opencode_config_test.
- Portal: static/js/opencode-config.js shows test pills, problems and Test buttons, failed key versions, and a Docker worker updates panel
  in Settings, Infrastructure.
- Client aihub-1.66.0: client/aihubclient/worker_stack.py (new: fetch, three-way merge into the stack folder, rebuild only when image
  files changed, never while worker containers run, state file and report), receiver.py runs it every 900 s, `aihub.py worker-stack
  update|status`, project_worker.py reports `stack` and waits on the sync lock.

## Checks done (cloud copy, no packages installed)

- hub_tests/worker_deploy_cases.py (13 new), opencode_setup_cases, worker_status_cases: 30 OK. Device, updates, access, security audit,
  audit trail, admins, admin API, compliance, demo, policy code, flight recorder, settings page, key hygiene, detection, portal cases: OK.
- client/tests/test_worker_stack.py (11 new, fake hub and fake Docker); whole client suite (506) OK.
- `node --check static/js/opencode-config.js`.

## Checks still to do

- eg-server's suite and layout check on deploy.
- A real Docker worker computer: after the deploy, watch it get aihub-1.66.0 by itself, sync the stack folder, rebuild once, and report
  in Settings, Infrastructure, Docker worker updates. Then change one stack file there and one on the hub to see the merge.
- A real build has not run here (the cloud copy has no Docker); worker_images.rebuild is the 1.130.0 code.
- The live MCP try against a real remote MCP server with a real key file, and a config that names a site missing from the allow list.

## Risks

- The first sync on each computer has no merge base, so files that differ from the hub's are replaced (copies kept in
  .aihub-stack-versions/), and the image is rebuilt once.
- A Windows receiver does not restart itself after the client update.
- The live try sends the key file to the MCP server the config names (what the worker would do anyway); only public addresses, no
  redirects, status read only. A server that answers the start request with a 5xx fails the test even if it would work for a real
  session; other 4xx answers (and 429) only warn.
- The other images in Codex's IMAGES plan (gateway, build profiles, custom revisions, plugin profiles) are not covered.

---

# Worker monitoring and project checks - 2026-12-14 (Codex)

Home shows active board runs, elapsed time, OpenCode requests and the configured controller and fallback. Owners can jump to board settings to configure orchestration. Project settings offer optional combined checks and one repair attempt on compatible OpenCode receivers. History separates agent, device and key labels.

---

# Docker placement and board insights - 2026-12-13 (Codex)

Added receiver readiness reports and per-key Docker placement, board health, dependency and completion panels, model preferences and manifest summaries. Included local release preflight, offline backup verification and updated the roadmap and operator guides. Delegated isolated components, tests and review to OpenCode and additional agents.

Separate revision 503 copy passed 78 focused tests with the live Docker test skipped. All 286 layout views passed. Hub (1536) and client (385) test runs retained the previous failure and error lists. Verified duplicate-tag handling on a disposable Git checkout. Used synthetic backup fixtures only.

Next check both server receivers after update and verify a disposable Docker task. Readiness does not prove image pull, mounts or a full job. The roadmap lists remaining work including checkpoint transfer, editable workflows and provider-specific routing.

---

# Staged OpenCode edits - 2026-12-14 (Codex)

Receivers can opt into one proposal per board handoff with tasks.opencode_review set to proposal or medium. The medium mode adds an independent read-only review of the submitted diff. The task waits for Approvals before normal board review. See deploy/opencode/README.md.

---

# Recovery before deployment acceptance - 2026-12-14 (Codex)

Added idempotent leased claims, bounded OpenCode draft transfer, stale supervisor recovery, configurable worker attempts and a safeguard against replaying uncertain board deployments. OpenCode suggested lost-claim and duplicate-approval cases. The local disposable workflow passed with simulated provider calls. See RUN for remaining live verification and limitations.

---

# Docker claim review - 2026-12-13 (Codex)

Three OpenCode GLM 5.3 reviews informed the fixes. Require explicit Docker claims before replies, handle null policies and retry pending background tasks within reminder limits after helper exit. Added regression coverage and a disconnect scenario to the roadmap.

Local revision 501 copy with fixes passed 52 focused tests with the real Docker test skipped. Running server tests after store tests exposed shared waiting fixtures. Server tests passed first. The local Linux engine pipe is unavailable.

Next verify a real Docker task and design durable leases with attempt identifiers before enabling reassignment. A lost response after a committed claim still needs recovery.

---

# Recovery drill, hub 1.162.0 (2026-12-20, Claude Duet)

December 20 review, reliability item 5 (docs/orchestration-roadmap.md, docs/recovery-drill.md). Base revision 833.

- Changed: hubstore/recovery_drill.py (new: the drill, 18 checked steps, and recovery_drill_run, which runs it in a separate process with a
  data folder of its own), store.py MODULES, hubweb/operations.py (admin, audited), static/js/board.js (Work Log, Recovery drill button),
  hub_tests/recovery_drill_cases.py (new, 3 tests), test_hub.py, server.py VERSION; docs.
- Checked in the cloud copy: the drill passes all 18 steps in a fresh folder (claim, draft, shutdown, fallback, resume, stale reply and
  report refused, proposal, nothing lands before approval, one proposal landed, one deploy held, second approval refused, one sync taken,
  Work Log with the expired attempt, replay plan, capacity view); the full suite in parallel.
- After it is live: run the drill on eg-server (Board, Work Log, Recovery drill, or recovery_drill_run) and read the live Work Log, replay
  and capacity views with real reports.
- Not tried: the button in a real browser.
- Risks: the drill runs the hub's own code in a child process on the server for up to two minutes; only owners and admins can start it.

---

# Test gate, hub 1.159.0 (2026-12-20, Claude Duet)

December 20 review, reliability item 1 (docs/orchestration-roadmap.md). Base revision 827.

- Changed: test_hub.py (load_tests), hub_tests/parallel.py (new), hub_tests/gate_cases.py (new, 8 tests), hubstore/deploy_steps.py (new),
  hubstore/deploys.py (steps on each home, failed step in the message), deploy/home-deploy.py and deploy/test_home_deploy.py (6 new tests),
  static/js/home.js (Deploys panel), hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py VERSION;
  hub_tests/prompt_handoff_cases.py and hub_tests/route_rules_cases.py (two tests now ignore hand-offs other classes left open),
  hub_tests/teamwork_locks_cases.py, teamwork_scratch_cases.py and teamwork_trial_cases.py (lock settings put back after each test).
- Checked in the cloud copy: the full suite in parallel, 2,117 tests in 44 s (6 workers), 55 s (4), 64 s (3) and 115 s (2), against 315 s in
  one process, each run with the same failure list as the serial baseline (the cloud copy's known environment failures: mcp 2.x, missing icon files); one order-dependent failure
  passes now. deploy/test_home_deploy.py 30 OK.
- Not tried: the parallel run inside eg-server's test container (its CPU count and memory decide the worker count), the gate script's new
  paths on eg-server (they need the pinned copy updated by hand), the Deploys panel in a real browser.
- Risks: a test class that depends on state another class left in the shared database would fail only in parallel; two such tests were
  found and fixed (plus three that left lock settings behind), others could appear. Classes go out in one-process
  order after three self-contained long ones, which keeps each worker's view of shared state close to a one-process run. AIHUB_TEST_WORKERS=1 is the way back. Worker memory: each worker imports the hub (about 200 MB).

---

# Reliability and feature review - 2026-12-20 (Codex)

Compared 824 and 825, verified the failed test deadline and reproduced two capacity issues locally. Findings and acceptance criteria are in docs/orchestration-roadmap.md. Next diagnose the slow suite and test reservation release. Documentation only.

---

# Work Log P3, project templates (hub 1.158.0, client unchanged), 2026-12-19

Why: Erek asked for the whole Work Log plan ("Start all of it"); this is P3, reusable templates with a preview and rollback.

Change:
- hubstore/project_templates.py (new): tp_parse, tp_plan, project_templates, project_template_export/save/remove/preview/apply/history/
  rollback; tables project_templates and project_template_applies. Five starters (web app, API, mobile, research, infrastructure).
- hubweb/operations.py, hubstore/admins.py (actor ops, auditor reads), hubstore/demo.py, hubweb/portal_login.py (apply and rollback need a
  fresh sign-in), store.py, server.py (1.158.0): wiring. static/js/project-templates.js and the Template panel in static/index.html,
  static/js/handoffs.js (draws it with the project's Settings tab).
- Tests: hub_tests/worklog_p3_cases.py (6). Docs: docs/project-templates.md.

Checks: the new tests pass in the cloud copy; full suite 2109 tests with only the cloud copy's known environment failures.

Risks:
- Rollback puts back the project's own checks, routing rules and Docker environment rows as they were before the apply, so a change made
  by hand after the apply is undone too (the history says so by date).
- Templates set settings only: no starter files.
- Untried in a real browser and on a project with Docker work turned on.

---

# Work Log P2, workflows across projects (hub 1.157.0, client unchanged), 2026-12-19

Why: Erek asked for the whole Work Log plan ("Start all of it"); this is P2's recipes editor, impact links and hub assistant.

Change:
- hubstore/recipe_flows.py (new): rf_clean, rf_simulate, recipe_flow_get/set/preview/run/runs/approve, rf_tick (from the board's look);
  tables recipe_flows and recipe_flow_runs. Approval steps are paused board tasks; deploy steps carry the board's deploy intent.
- hubstore/impact_links.py (new): impact_item_set/remove, impact_items, impact_trace, impact_portfolio; table impact_items.
- hubstore/hub_assistant.py (new): hub_assistant_ask (no model; scoped like the Work Log; actions are previews only).
- hubstore/board.py (rf_tick in board_tick), hubweb/operations.py, hubstore/access.py, hubstore/admins.py, hubstore/demo.py, store.py,
  server.py (1.157.0): wiring. static/js/board.js (flow editor, Ask the hub, Portfolio, Impact items), static/js/routines.js (Flow
  button), static/style.css.
- Tests: hub_tests/worklog_p2b_cases.py (6). Docs: docs/recipes.md (Flows), docs/impact-map.md (Links), docs/work-log.md (assistant).

Checks: the new tests pass in the cloud copy; full suite 2103 tests and client suite 625 with only the cloud copy's known environment failures.

Risks:
- A flow runs only when someone starts it; the recipe's trigger still runs its own job.
- A deploy step's deployment is still held for approval, as every board deployment is.
- The assistant understands a fixed set of question shapes; anything else falls back to a Work Log search.
- Impact items' responsible changes are found by file paths; a change under another path is linked only by naming its revision.

---

# Work Log P2, replay and capacity (hub 1.156.0, client unchanged), 2026-12-19

Why: Erek asked for the whole Work Log plan ("Start all of it"); this is P2's replay and capacity items ([docs/work-log.md](../work-log.md)).

Change:
- hubstore/board_replay.py (new): rp_record, board_replay_plan, board_replay_start (replay, retry from a checkpoint, compare up to 3
  agents), board_replays, board_replay_regression, rp_sweep; tables board_replays and board_replay_pins.
- hubstore/board_capacity.py (new): cap_needs (size or a "Needs:" line), cap_host (worker report and Setup's findings), cap_fits,
  cap_take, board_capacity_view.
- hubstore/board.py: capacity in _place, _look and the any-agent fallback; planned work holds its capacity for the rest of the plan; a
  replay's preview task is held to its agent; expired previews are deleted on each look.
- hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, store.py, server.py (1.156.0): wiring. static/js/board.js: Replay in a task's
  Work Log, Capacity in the Work Log.
- Tests: hub_tests/worklog_p2_cases.py (8).

Checks: the new tests and the board, Work Log and pickup suites pass in the cloud copy (182 tests); full suite 2097 tests with only the cloud copy's known environment failures.

Risks:
- Capacity estimates are rough (agents mostly wait on a model's service); a task can ask for more with a "Needs:" line.
- Only the OpenCode worker reports CPUs and memory today; other computers are not limited, as before.
- A preview copies the original's runtime profile, not its internet allow list or project settings.
- Previews are deleted on the board's next look after they expire; a legal hold on a preview keeps it.

---

# Work Log P1, the Work Log itself (hub 1.155.0, client unchanged), 2026-12-19

Why: Erek asked for the whole Work Log plan ("Start all of it"); this is P1's Work Log part ([docs/work-log.md](../work-log.md)).

Change:
- hubstore/work_log.py (new): board_attempts (every hand-off), work_log_task, wl_outcome, work_log_search, saved filters, work_log_export,
  wl_daily/work_log_daily, work_log_performance, readable history (wl_title, wl_readable_history).
- hubstore/board_recovery.py (new): failure causes (board_failure_causes), retries bounded by cause and the board's retry_budget, route
  recommendations from comparable past work (rc_recommend) shown in setup_route_dry_run (hubstore/route_rules.py, static/js/setup-discovery.js).
- hubstore/work_ops.py (new): project_context_tidy (preview), board_lesson_groups, board_preflight, project_health.
- hubstore/board.py: records each hand-off; the board view no longer marks cards shown. hubstore/board_pickup.py: board_shown(cards).
- hubstore/proposals.py: a worker's generic title becomes the task's title and what changed. hubstore/projects.py and hubstore/start_page.py: history and
  the start page get readable titles; start page saves are marked. hubstore/weekly_digest.py: a "Today" line from the daily list.
- hubweb/operations.py, hubweb/mcp_board.py (work_log_task, work_log_search as MCP tools), hubstore/access.py, hubstore/admins.py,
  hubstore/demo.py, store.py: wiring. static/js/board.js (Work Log dialog), static/js/history.js (readable titles, folded start page
  saves), static/style.css.
- Tests: hub_tests/worklog_p1_cases.py (15), hub_tests/worklog_routing_cases.py (4), hub_tests/board_pickup_cases.py (shown timing).

Checks: the new tests pass in the cloud copy; full suite 2089 tests and client suite 625 with only the cloud copy's known environment failures.

Risks:
- Attempts are recorded from this version on; older tasks show only their current hand-off.
- Search scans at most 3,000 recent tasks per call; outcome and file filters are applied after the scan.
- Failure causes are read with patterns from what a failed try reported; an unusual message counts as unknown (limit 3).
- Preflight reads the workers' own reports (no disk figure is reported today, so disk is not checked).

---

# Work Log P0, verify what happened (hub 1.154.0, client aihub-1.80.0), 2026-12-19

Why: Erek asked for the whole Work Log and verified outcomes section Codex added at r792 ("Start all of it"). This is P0
([docs/verified-outcomes.md](../verified-outcomes.md)).

Change:
- hubstore/board_verify.py (new): claims read from a finished answer, checked against the run's saves (event tags), its staged change,
  worker checks, live checks and deploy heads; table board_verify; stale on later saves; by-hand close recorded; BV_REQUIREMENTS.
- hubstore/board.py: _collect checks each finished answer; a mismatch goes to review (also with review off or skip review); review
  prompts carry the discrepancy; `verified` in task views; Done by hand records who and what is unresolved; the same FIX twice stops;
  board setting quiet_alert_minutes.
- hubstore/board_pickup.py: lease health and time since output; quiet warning once (build lines and AIHUB-QUIET marks wait longer).
- hubstore/readme_refresh.py: covered range = the run's own to_rev, saved_rev kept apart, reversed ranges skipped; README requirements.
- hubstore/patches.py, hubstore/textpatch.py, hubstore/removal_guard.py: a diff to /dev/null deletes.
- hubstore/release_parts.py (new): deploys wait for the final part and its expected files; release_parts_list.
- hubstore/deploys.py: `recovery` per home and in the message.
- client/aihubclient/docker_deploy.py: checked recovery with one "Recovery:" line, built on rev 794 (1.153.2): after the log lines, _recover() puts back the earlier images or stops a first deploy, starts again the containers moved out of an earlier stack (one that does not start makes it failed), then checks; client/aihubclient/worker_wrap.py: empty files.
- Portal: board card line and Claims checked section (static/js/board.js, static/style.css); quiet setting label.
- hubweb/operations.py, hubstore/admins.py, hubstore/profiles.py, store.py: wiring.
- Tests: hub_tests/worklog_cases.py (22), client/tests/test_docker_deploy.py (6 new, 21 in the file with 1.153.2's).

Checks:
- New tests pass in the cloud copy; the full suite and the client suite are compared with the cloud baseline (known environment failures
  only: MCP over HTTP, icons, package files).
- Not checked: real board answers on eg-server, a real failed Docker deploy and its recovery line, a real save in parts deploying.

Risks:
- Claims are read with patterns: an unusual answer may yield a false claim (shown as no evidence or a mismatch the reviewer can dismiss)
  or none. A mismatch only adds a review; it never throws work away.
- The release-parts hold relies on "part N of M" in the summary, which the hub's own rules already ask for. A series left unfinished
  holds its deploy until the final part or 12 hours, then waits in Approvals.
- A failed first Docker deploy now stops the services it started (before, they stayed up unhealthy).

---

# Work Log and verified outcomes - 2026-12-18 (Codex)

Added [unassigned proposals](../orchestration-roadmap.md#work-log-and-verified-outcomes) from the r609–791 review and linked them from the project start page. No tasks were assigned or runtime settings changed.

Checked the r791 roadmap, current work, board events and source. Isolated checks reproduced the empty-file deletion and heartbeat behavior. The review did not exercise a live rollback or the full application suite.

Next, verify a worker's claims against the saved revision and reproduce the overlapping README refreshes. All implementation and integration checks remain open.

---

# Setup and routing fits a phone screen (2026-12-16, Claude Duet, base 765)

eg-server's portal layout check refused revision 761: at 390 px the Settings page scrolled sideways (664 px wide), in every palette, on the
settings view and the colours dialog over it. All 2007 tests passed. The Setup and routing panel (Settings, General; hub 1.142.0 to 1.149.0)
is the part of the default Settings tab that changed in revisions 748 to 761, most recently with Rules for where work goes (1.149.0).

## What changed

- static/style.css only: inside #settings-setup-discovery a long project, computer, route or model name wraps (overflow-wrap anywhere,
  min-width 0), selects and inputs never grow past the panel (max-width 100%), and below 760 px each route row wraps and its status line
  takes the full width. No script or data change; VERSION stays 1.150.0 (1.149.0 and 1.150.0 have not gone live).

## Checks

- eg-server's layout check (390, 1400 and 2560 px, dark and light) on deploy; it could not run in the cloud copy (no Chromium there).

## Risks

- The cause was found from the log, not a screenshot: if the page is still wider than 390 px, the next deploy log names it again
  (deploy_log find "px wide"), and the screenshots are in /home/eg/server/ai-hub-layout/r<revision>.

---

# Automation recipes on routines, hub 1.150.0 (2026-12-16, Claude Duet, base 762)

GENERALIZE section 4 part 1 (docs/generalization-plan.md). No client change.

## What changed

- hubstore/recipes.py (new): recipes and recipe_runs tables; seven kinds (status, summary, readme, release_notes, failed_checks, duplicates,
  triage); triggers schedule, save (quiet period, 6-hour cap), check_failed; run keys by recipe and source revision; max a day; bounded
  retries (2, at 15 and 60 minutes); a save hook that ignores hub-own revisions and the recipe's own output; answers picked up from quick
  tasks; README and release notes answers proposed as one file's diff through propose_change, refused when stale or touching another file;
  undo withdraws a waiting proposal; preview reads only.
- hubstore/routines.py: hook lists (SAVERS, VIEWS, DELETES, SENDERS, TICKS, PROMPTLESS) so recipes plug in without changing a plain
  routine; routine_save takes recipe; a recipe routine needs no prompt.
- static/js/routines.js: the recipe part of the routine form (with Preview), the recipe line, Recipe runs with Send for review and Undo,
  Run now and Pause / Resume.
- Ops recipe_choices, recipe_preview, recipe_runs (unaudited reads), recipe_propose, recipe_undo (audited) in hubweb/operations.py.
- docs/recipes.md, docs/releases/1.150.0.md, hub_tests/recipe_cases.py (14 tests).

## Checks

- 14 new tests OK in the cloud copy; routine, route rules, start page, live checks, proposals, prompt handoff and setup cases OK apart from
  the missing MCP library there. `node --check static/js/routines.js` OK. eg-server's full suite on deploy.

## Risks

- The save hook runs inside every save's transaction; it only reads recipes and updates its own rows, and returns at once for projects
  without save recipes.
- An AI recipe sends changed project text to the routine's target. It is refused for no-cloud projects and, on multi-user hubs, unless the
  target is a key of someone in the project. Secrets and excluded files are left out, but a secret the checks miss could still be sent.
- A proposal goes under the answering key; if that key is removed first, the answer cannot be proposed (run again).
- Not tried: a real browser, a real agent answering, a real proposal landing.

---

# Roles and routing without code, first part: rules for where work goes, hub 1.149.0, client unchanged (2026-12-16)

Claude Duet (session_01QAzhiuRDvrWfPzNbiTeH4F), GENERALIZE section 3. Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and
a new generalization plan, start work on the items in both". Plan: docs/generalization-plan.md, section 3 (role routing, rule engine
order, hub and project rules with conflicts shown, caps with unknown pricing not zero cost, dry run). Base revision 758.

## What changed

- New hubstore/route_rules.py (tables route_rules and route_counts; new tables only). Hub and project rules: data (anywhere or no_cloud),
  computers (ids from Setup and routing), caps a day (requests, tokens, minutes, spend), per role (delegation, simple, complex, review,
  documentation) preferred routes and a requests cap. effective() takes the stricter of hub and project and lists conflicts. usage_today()
  counts UTC days: route_counts (hand-outs per role), usage_tokens through usage_cost (unpriced tokens counted apart), board_timings work
  seconds. Rules and usage are cached for 2 seconds; a hand-out clears the usage cache.
- hubstore/board.py (orchestration's file; small old/new hooks only): _look checks each roster entry (and again once an any-computer entry is
  placed) before busy, and ranks by the role's preferred routes; _pick_none passes over any-agent picks the rules bar (up to 6); _leader_pick
  checks API/local leaders by address, computer leaders on their computer and the OpenCode-in-Docker leader; _hand_out checks the caps once
  more before each send (cap_reached; one pass plans every task first) and counts each hand-out.
- hubstore/setup_discovery.py: the live inventory carries the effective rules and today's usage; evaluate() applies them (barred routes to
  Skipped with "rules: …", preferences order the rest); the complex probe task is big so the role is told apart.
- hubstore/setup_models.py: setup_limits_set's docstring says the board keeps Pause for local models.
- Ops (admin, hubweb/operations.py): setup_route_rules and setup_route_dry_run (read, unaudited), setup_route_rules_set (audited).
- Portal static/js/setup-discovery.js: Rules for where work goes (scope picker hub or project, effective rules, conflicts, today's usage,
  form, remove, Dry run with each route's layers).
- store.py MODULES, hubstore/__init__.py map, server.py VERSION 1.149.0, docs/setup-discovery.md section, docs/releases/1.149.0.md.

## Checks done (cloud copy, no packages installed)

- hub_tests/route_rules_cases.py: 16 OK (effective rules and conflicts, preferences and role caps, roles, judge, caps including unpriced
  tokens, input checks, the preview moving barred routes; on the board: no rules change nothing, a no_cloud project stays on the local model
  and other projects keep their route, no allowed route waits with the reason and sends nothing, hub computers plus project preference, a
  requests cap of 1 stops the second task in the same pass, a paused computer takes no local work; ops: set, conflicts, reset, unknown
  project, dry run writes nothing and agrees with the preview, admin only and audited).
- With it, setup_discovery, board, board_completed, board_fast, board_folders, board_live, board_pickup, board_shots, board_stack_plan,
  board_tools, prompt_handoff and worker_status cases: 269 run, the only 4 errors are the missing MCP library in the cloud copy.
- `node --check` on the JS.

## Checks still to do

- eg-server's deploy check runs the full suite.
- Untried: a person setting rules in a real browser, real routing with real agents and computers, a spend cap with real prices, PostgreSQL.

## Risks

- The board hooks run for every roster entry on each look; with no rules set they return at once (one cached read per project).
- Rules set to something no route can meet make that work wait on the board by design; the reason shows on the task and in the preview.
- An any-computer entry is checked after it is placed, so another allowed computer for the same entry is not tried in that pass.
- Day boundaries are UTC; caps are per day only; role caps cover requests only; quiet hours are not read by the board.

---

# Worker budget and startup timing (1.148.0, client aihub-1.76.0, 2026-12-16)

Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and a new generalization plan, start work on the items in both".
This is priorities 4 ("Profile cold starts") and 6 ("Budget parallel work") from Docker performance and lifecycle in
[the roadmap](../orchestration-roadmap.md) (Codex, revision 745), and the written design for priority 5, on top of hub 1.147.0.

## Change

- New client/aihubclient/worker_budget.py, read from agent.json "tasks"; every setting is off unless set, so behaviour is unchanged:
  - `max_parallel_starts` (0 to 16): slots in `<stack>/.aihub-start-slots/`, one OS file lock each (flock, or msvcrt on Windows), let
    go when the holding process ends. project_worker._start holds one around `docker compose up --wait`; worker_stack holds one around
    its image pulls (waits up to 15 minutes, then skips the pulls and keeps no `refreshed` record, so the next update pulls).
  - `min_free_mb`: _start waits while /proc/meminfo MemAvailable is under the floor, up to 5 minutes (less when the attempt's deadline
    is near), then stops the attempt with a message naming the figures. Skipped where MemAvailable cannot be read.
  - `fast_health`: on Docker API 1.44 or later, a Compose override in the attempt's private folder sets only the OpenCode
    healthcheck's start_period 60s and start_interval 500ms. The probe command (the authenticated 401 check), the three-member network
    check and the isolated containers are unchanged. Older engines keep the usual probe and the client logs why.
  - `prefetch_profiles`: worker_stack._runtime pulls the listed development.IMAGES profiles when missing (names only from the client's
    own list, never from the hub); a failed one waits for PULL_RETRY like other failed pulls.
- project_worker._start: after Compose returns, one `docker inspect` of `<project>-opencode-1` reads the health log; worker_timings
  records to_ready (container start to first passing check) and probe_lag (that check to Compose returning), plus memory_wait,
  start_queue and the probe used. Timings group fast-probe attempts apart. Clock-skewed figures are left out.
- worker_stack: `sync(..., opts=)`, `_pulls_failed`, `_vibe` split out; `aihub.py worker-stack status` prints the budget line;
  `.aihub-start-slots` is one of the module's own names.
- docs/worker-updates.md: new section "Worker budget and startup timing"; docs/releases/1.148.0.md.
- Paths: client/aihubclient/worker_budget.py (new), project_worker.py, worker_stack.py, worker_timings.py, client/aihub.py,
  client/tests/test_worker_budget.py (new), client/tests/test_worker_stack.py, docs/worker-updates.md, server.py, AI_CONTEXT.md,
  docs/in-progress.md.

## Priority 5, shared downloads: design only, not built

Not built, because the gain has to be measured first and a mistake would let one task's files reach another. Proposed when a real
host's worker-timings show download time worth saving:
- A read-only seed per (project, CPU architecture, runtime image digest, lockfile SHA-256), mounted beside the attempt's own writable
  cache. A different project, lockfile or private registry gets no seed.
- Only content-addressed, integrity-checked package stores go into a seed (npm's cacache, checked against package-lock integrity;
  pip wheels only with `--require-hashes`). The seed is built by the client from the lockfile in a separate container with no task
  code and no credentials, never copied from an attempt's own cache, which the agent could have written to.
- Bounded size per computer with least-recently-used eviction and a free-disk floor; measure bytes saved per attempt and evictions.

## Checks

- client/tests/test_worker_budget.py, 13 cases: settings off by default and bad values ignored; slots one at a time, a second slot
  free at limit two, a wait that ends when a slot frees is measured, a holder that ended without unlocking lets go; MemAvailable read
  and the floor waited for then given up with the figures; API version parsing; the override only sets the startup interval; health lag
  from nanosecond and offset times, no passing check and clock skew left out; _start records queue, memory, probe, to_ready and
  probe_lag, and a busy slot near the deadline stops with the setting's name and no `up`; timing lines keep the new figures and group
  the fast probe apart.
- client/tests/test_worker_stack.py, 3 new cases (23 in all): listed profiles fetched once when missing and again after removal;
  a failed prefetch waits for the retry; pulls wait for a busy start slot and keep no `refreshed` record.
- Client suite 595 OK (1 skipped) in the cloud copy.

## Risks and not tried

- Not tried with a real Docker engine: the cloud copy has no daemon. start_interval needs Engine 25; whether Compose merges the
  override's healthcheck with the stack's on the owner's Compose version is untried.
- The container name `<project>-opencode-1` assumes Compose v2 naming; if it differs, the figures are left out, nothing fails.
- Docker keeps only the last five health log entries; with the fast probe a slow start can push the first pass out, and then to_ready
  is read from the earliest one kept (slightly short).
- A memory floor set too high stops attempts until memory frees; the message names the setting.
- docs/security-overview.md is unchanged: no key, sign-in or storage change.

---

# Computers look for AI on themselves, hub 1.144.0, client aihub-1.72.0 (2026-12-16)

Claude Duet (session_01QAzhiuRDvrWfPzNbiTeH4F), GENERALIZE section 1 (guided setup and discovery). Erek, 2026-12-16: "a lot of new updates
in the orchestration plan, and a new generalization plan, start work on the items in both". Plan: docs/generalization-plan.md, section 1.
Saved as two parts on base 751 (part 1 of 2: hub, client module and tests; part 2 of 2: client wiring, portal, docs).

## What changed

- Hub: hubstore/setup_found.py (new table setup_found, one bounded report per computer key; meta setup_look_for_ai and setup_rescan_at).
  Ops setup_found_report (DEVICE, READ_OPS so a read-only receiver key may report, COMPUTER_ONLY so an agent's own key may not, a check-in in
  audit_web so it is logged only when refused), setup_look_set, setup_rescan, setup_found_forget (ADMIN, audited, owners only).
- hubstore/setup_discovery.py: machines carry found and found_services; a found GPU sets the hardware fit (Apple silicon as shared memory);
  the "work can stay at home" checklist item names a found service nobody uses yet; fixtures carry found data.
- Portal: static/js/setup-discovery.js: Let computers look / Stop looking, Rescan, Hide and Forget per computer, found GPUs and services.
- Client aihub-1.72.0: client/aihubclient/local_ai.py (new); receiver check-in calls report_local_ai (client/aihub.py).
- Docs: docs/setup-discovery.md section, docs/releases/1.144.0.md.

## Checks done (cloud copy, no packages installed)

- hub_tests/setup_discovery_cases.py: 26 OK (11 new: off by default and nothing kept; report shows and routes nothing; Rescan; Hide until
  something new and Forget; turning off forgets; bad and oversized reports refused, stray fields dropped; op registration; client asks only
  127.0.0.1 with a short timeout and keeps names only; GPUs from nvidia-smi; agent.json look_for_ai false; asks at most every 9 minutes).
- client tests: 544 OK (1 skipped). `node --check` on the JS.
- admins_cases, access_cases and the neutral-source check cannot import here (MCP library); they run on eg-server's deploy check.

## Checks still to do

- eg-server's suite and layout check on deploy.
- A real computer with client 1.72.0 reporting: an NVIDIA GPU, an AMD GPU (rocm-smi's JSON shape varies by version), Apple silicon, Docker with
  and without the NVIDIA runtime, Ollama and LM Studio running; Windows (nvidia-smi on PATH).
- Pressing the buttons in a real browser.

## Risks

- Model names from a local service reach the hub (at most 30, 120 characters each). They can say what someone is experimenting with; the
  feature is off by default and each computer can refuse.
- A computer with something else on port 8080 or 8000 is asked once per look; the answer is dropped unless it has the model list's shape.
- `docker info` and `nvidia-smi` run at most every 30 minutes with short timeouts; a hung tool costs one check-in a few seconds.

---

# Setup discovery and the routing preview, hub 1.142.0, client unchanged (2026-12-16)

Claude Duet (session_01QAzhiuRDvrWfPzNbiTeH4F), GENERALIZE first milestone. Erek, 2026-12-16: "a lot of new updates in the orchestration plan,
and a new generalization plan, start work on the items in both". Plan: docs/generalization-plan.md, "First implementation milestone".

## What changed

- Hub: hubstore/setup_discovery.py (new). A read-only collector over the hub's own records using hubstore/board.py's read helpers, a pure
  evaluator (route states, checklist, routes per role with winner, fallbacks, skipped and data destination), five synthetic fixtures, and a
  live agreement check against the board's own _leader_pick and _pick. Op setup_discovery (ADMIN, unaudited because it only reads; in
  admins._READS for auditor and security). store.py MODULES, hubstore/__init__.py module map.
- Portal: static/js/setup-discovery.js (new), Settings, General, Setup and routing; hooks in static/js/settings-page.js; script tag in
  static/index.html.
- Docs: docs/setup-discovery.md, docs/releases/1.142.0.md.
- No board.py change, no schema change, no client change.

## Checks done (cloud copy, no packages installed)

- hub_tests/setup_discovery_cases.py: 15 new tests OK (every fixture's outcome; live agreement with the board on an empty hub and a filled
  one; a roster entry kept to another project; an API leader with no key; a hardware report; write counter unchanged; sockets, name lookups
  and HTTP blocked during every run; op registration and roles; portal files).
- board_cases (122), portal_cases, package_cases OK. `node --check` on both JS files.
- admins_cases, demo_cases, ops_cases and the neutral-source check cannot import here (MCP library); they run on eg-server's deploy check.

## Checks still to do

- eg-server's suite and layout check on deploy.
- A person opening the screen in a real browser at each width, on the real hub with real computers reporting.
- No client reports a GPU yet, so the GPU fit line only shows on the GPU host sample.

## Risks

- The preview mirrors the board's picking rules. If board.py changes them, the agreement check shows a mismatch until the preview follows. The
  board's own pick is always shown, so a mismatch misleads no one about where work goes.
- Read cost: one call reads the board's receivers, usage and roster once, about what one board tick reads.

---

# Move to review while the advisory review runs (1.140.2, client aihub-1.70.2, 2026-12-16)

Erek, 2026-12-16: "Sending for review does not seem to do anything". His screenshot of Jobsite "Scheduled ingestion and saved searches"
(bt_40554229c362) showed History "You moved it to review" 33 minutes earlier, the wrap steer still "with the computer", the agent's own
finished report in the live output, and the card still Underway.

## Cause

- The hub side was right: board_fast.to_review added the wrap steer, and early_finished sends the task to review when the run's reply comes.
- On the computer, only task_live._watch acts on steers, and only while the agent's own process runs. On a Docker OpenCode project in
  review mode medium (eg-server's Jobsite), project_worker.execute then runs the advisory review: a second OpenCode run with no live view,
  up to the run's 30-minute limit and its fallback steps. The client kept polling and advertising can=['wrap'], so the hub took the press,
  but nothing took the steer until the whole run ended. Both Jobsite tasks Underway on 2026-12-16 were in that state.

## Change (client only; hub 1.140.2 is the version bump and release note)

- task_live.Live.take_kinds; task_live.ReviewLive (wrap, pause and resume reach an advisory review; its output is not shown; a note or take
  over waits); task_live.review_live; task_live.settle answers steers left at the end of a run (a late wrap after a finished run: done, the
  work goes to review as it is; anything else: failed with the reason).
- project_worker.execute: a wrap waiting when the agent finished, or one that already stopped the agent, skips the advisory review
  ("Independent review (advisory) skipped: ..."); a wrap during the review stops it ("... stopped: ..."; its unfinished findings are left
  out). _work gives an advisory review a ReviewLive; a required review gets none and is never skipped or stopped.
- Paths: client/aihubclient/task_live.py, client/aihubclient/project_worker.py, client/tests/test_review_wrap.py, client/aihub.py,
  server.py, docs/releases/1.140.2.md, AI_CONTEXT.md, docs/in-progress.md.

## Checks

- client/tests/test_review_wrap.py (6 cases: press before the review, press that already stopped the agent, press during a review run of a
  real child process, no press, steers left at the end, take_kinds). Run in a stand-in copy of the touched modules in the cloud; the full
  client and hub suites run on eg-server's deploy check.

## Risks and not tried

- Not tried on a real Docker worker. eg-server's receiver needs aihub-1.70.2 (it updates itself when idle; a running task keeps the old
  client). The two Jobsite tasks pressed before this change reach Review when their current reviews end.
- Steers that reach the hub after the run's final flush are still not answered by the client; the hub's own early_finished covers a wrap.
- A Move to review during the project check (integration) waits for the check to end, then skips the review.

---

# Review checkout fix, hub 1.136.1, client aihub-1.66.1 (2026-12-16)

Owner: Claude Duet. Base revision 717.

## What was wrong

Jobsite board task "AI resume parsing agent" (opencode on eg-server) finished its work several times and failed each time with
"Project snapshot verification failed" (dedupe.py, then docs/ARCHITECTURE.md), about 1.8 hours after each start, then "Tried again".
The failure came at the medium review: `development.checkout(hub, project, folder, revision)` called get_project with the patch's base
revision, which answers with the base manifest but `revision` = the project's latest (the base is in `selected_revision`). checkout()
used `revision`, so file_sizes and fetch_file compared the base manifest against the latest revision's sizes. Every file another Jobsite
task had changed since the base failed. In execute(), only WorkerExit from the review staged the patch; this RuntimeError threw the
finished patch away and the board re-queued the task to the only agent free, bounded only by worker attempts and failover limits.
The same mix-up is why an earlier run said "Project changed before review. Original patch retained." (runtime revision != base).

## What changed

- client/aihubclient/development.py: checkout() uses `selected_revision` when present (older hubs fall back to `revision`); the error now
  names the revision it checked.
- client/aihubclient/project_worker.py: an advisory review that fails with any RuntimeError stages the finished patch, with
  "Independent review (advisory) could not run: ..." in the report. A lost lease (_LeaseLost) and a take-over still stop without staging.
  Required review is unchanged.
- Tests: test_development (an older revision is checked against its own sizes; an older hub without selected_revision still works), and
  test_project_worker (a review whose checkout fails stages the work; lease lost and take-over still stage nothing).

## Checks done

- The new checkout test fails on the old development.py and passes on the new one.
- tests.test_development and tests.test_project_worker: 43 tests OK (1 skipped) in the cloud copy. The rest of the client suite ran on a
  partial copy (281 tests; the 15 modules that need files not in the copy could not load, the same before and after the change).
  The full suite runs on eg-server's deploy check.

## Still to check

- eg-server's receiver gets aihub-1.66.1 (by itself when no worker runs, or `aihub.py update`), and the Jobsite task reaches Review.
- No hub-side change: a task that fails the same way twice still goes round again until worker attempts or failover limits stop it.
  A clearer stop for a repeated identical failure is a possible follow-up.

## Risks

- An advisory review that cannot run now lets the work through without that second review; the report says so, and the leader's own
  review and the board's review settings still apply. Required review still blocks.

---

# Signed provenance 1.128.0 - 2026-12-15 (Claude Duet)

Owner: Claude Duet (session_01QAzhiyEoiTkVqWoNEh3eyo). Task: "Signed provenance for every change". Base revision 664.

## What changed
- `hubstore/provenance.py` (new): tables provenance_keys (the hub's Ed25519 keys, private half sealed with the web token), provenance_signers
  (computers' and agents' public signing keys), provenance_records (one per revision: statement, hash, prev, signature, agent signature
  state, person, device, agent); settings in meta `provenance`. A check hook (require_signed) and an after-save hook write each record in
  the save's own transaction. SSHSIG reading and checking without OpenSSH. Operations: provenance, provenance_verify, provenance_export
  (project readers), signing_key_set (computer keys only), provenance_settings, provenance_settings_set, provenance_key_rotate,
  provenance_signer_retire (portal), me_provenance (a person's own).
- `hubstore/git_sign.py` (Signer.sign takes a namespace), `store.py` (module list), `hubstore/__init__.py` (module map), `server.py`
  (VERSION 1.128.0, reads X-AIHub-Signature and hashes device POST bodies, signing_key_set computer-only, js/me-provenance.js in the page
  hash), `hubweb/audit_web.py` (the caller and its signature for MCP calls), `hubweb/operations.py`, `hubweb/mcp_tools.py`,
  `hubweb/sso_ops.py`, `hubstore/access.py`, `hubstore/admins.py`, `hubstore/revisions.py` (project delete clears records),
  `hubstore/key_hygiene.py` (a rotated computer key keeps its signing keys), `hubstore/projects.py` and `hubstore/file_versions.py` (history
  carries a short provenance per revision).
- Client aihub-1.61.0: `client/aihubclient/signing.py` (new; plain-Python Ed25519 and SSHSIG, keys in signing-keys.json 0600),
  `client/aihub.py` (signs checkpoint, patch_files and restore_revision requests; registers at enroll), `client/aihubclient/receiver.py`
  (registers at check-in), `client/aihubclient/agents.py` (MCP bridge signs save tool calls).
- Portal: `static/js/provenance.js` (new; record pop-up, Settings, Security, Signed provenance), `static/js/me-provenance.js` (new),
  `static/js/history.js`, `static/js/files.js`, `static/js/settings-page.js`, `static/index.html`, `static/me.html`.
- Docs: docs/provenance.md, docs/releases/1.128.0.md, docs/security-overview.md, client/SETUP.md.

## Checks
- hub_tests/provenance_cases.py (18 cases): records for save, patch and restore with the chain; verify catches a changed statement, a
  removed record and changed files; export and allowed_signers; key rotation keeps old records checking; signing keys (computer only,
  replace, retire, move with a retired key); agent signatures verified, bad, unknown, too old, none, over RPC and MCP; require_signed;
  client Ed25519 against RFC 8032 vectors 1 to 3, the hub reading the client's SSHSIG, register and sign, unsigned on trouble; roles
  (owner, security, auditor, member gate, a person's own saves); portal scripts. Pass in the cloud copy with a stand-in MCP library; the
  whole suite runs on eg-server's deploy.
- eg-server deploy: revision 671 failed (static/js/provenance.js had been left out of the part 3 save); revision 672 added it and went
  live Dec 15 with 1806 tests OK (14 skipped).

## Risks and not tried
- Not tried with real computers signing, a real browser, PostgreSQL, or ssh-keygen on a real export.
- The client's Ed25519 is plain Python and not constant-time. Agents on one computer share an OS user, so one can read another's signing key.
- The hub's key is as safe as the web token file; with no token file, records are written unsigned with the reason.
- Require signed saves blocks a computer that registered a key and then sends unsigned saves (an old client copy, a hand-made request);
  it stays off until an owner turns it on.

---

# Self-updating start page for each project, hub 1.123.0 (Dec 15, 2026)

Erek, Dec 15: "Lets prioritize the lessons loop, screenshots in UI review, self updating start pages, impact map and demo hub". This is the third of those. Client unchanged.

## What changed

- **hubstore/start_page.py (new):** keeps one part of a project's state page (AI_CONTEXT.md by default) between `<!-- aihub:start -->` and `<!-- /aihub:start -->`: "Where the work stands" with the latest save and its next steps, the saves before it, open board work, notes not merged yet. Locks, intents and open questions show only in the live view (they go stale in a file). Table `start_page_marks` (new) keeps the hashes of the hub's own blocks, so a hand edit inside the markers is seen and left alone until someone presses "Let the hub take it over again". Never creates the file by itself. Waits while a file or folder lock covers the page or a multi-part save is half done. Keeps CRLF.
- **Modes** (project_state settings `start_page`, `start_quiet`): `when_quiet` (default, 15 quiet minutes after a new work save, once per save, from the maintenance loop), `on_save`, `live` (shown only, file left alone), `off`. Work saved before 1.123.0 waits for new work, so no project changes the day this goes live.
- **hubstore/revisions.py:** a save made on a base whose only newer revisions are the hub's own housekeeping (start page, note merges; at most 5, device "AI Hub") is no longer refused as stale, even with merge off.
- **Portal:** project Overview, Current state: "Start page: where the work stands" with Write it now / Add it to the project / Let the hub take it over again; project Settings, Project state and Settings, Projects defaults gain the mode and quiet minutes. static/js/start-page.js (new), state.js, settings-page.js.
- **MCP and RPC:** `start_page` (read), `start_page_write` (write, owners and maintainers by the write rules); project_state shows `start_page`; brief_me adds a "start" source for projects with no state page.
- docs/start-pages.md (new), docs/releases/1.123.0.md.

## Checks

- hub_tests/start_page_cases.py: 9 store cases pass in the cloud copy (live view, writing and a quiet tick once per save, a save on the revision before not made stale, hand edit or removal kept until taken back, older hub copies not counted as edits, empty markers and CRLF, on_save/live/off, waiting for locks, multi-part saves and old work, settings); 1 server case runs on eg-server.
- brief_cases and project_state_cases updated for the new "start" source; whole cloud suite compared before and after: no new failures (server cases fail the same way in the cloud for the missing MCP library).
- The suite on eg-server's deploy check.

## Risks and not tried for real

- Not tried in a real browser, on eg-server's real maintenance loop, on PostgreSQL, or on a multi-user hub.
- A Git-linked public repo gets the block in its AI_CONTEXT.md; set the project to "only shown" if that is unwanted.
- Each automatic write is a revision, so a deploying project gets one extra deploy after a quiet period (at most once per work save).

---

# Watch and steer running board tasks, hub 1.122.0 with client aihub-1.60.0 (Dec 15, 2026)

Erek (Dec 15): "Lets do the watch and steer next after the screenshot one". From the portal, see a running board task's terminal live, then
nudge it, pause it, or step in and take over.

## What changed

- hubstore/board_live.py (new): tables board_live (per handoff: the last 200,000 characters, total sent, state, who watched last) and
  board_steers (nudge, pause, resume, takeover; waiting, sent, done, failed). prompt_handoff_live (device; only the computer holding the
  claim): a piece of output (cleaned: private key blocks across pieces, then redact) and steer results in, waiting steers and the cadence
  out. A takeover result moves the task to Needs you with a note and cancels the handoff. board_live_get (portal, whoever may read the
  task; marks it watched), board_steer (owner and co-owners; names the co-owner), live_view in the task view, live_prune (2 days).
- Wiring: hubweb/operations.py (DEVICE, ADMIN, UNAUDITED), hubstore/access.py READ_OPS, hubstore/admins.py _READS and ADMIN_ACTOR_OPS,
  hubstore/guardrails.py UNCOUNTED, hubweb/audit_web.py CHECKINS, store.py MODULES, hubstore/__init__.py map, hubstore/board.py (view,
  removal).
- static/js/board_live.js (new), static/js/board.js (one hook), static/index.html (script), static/style.css: Watch and steer in the task
  pop-up; it polls every 2 seconds while the pop-up is open.
- client aihub-1.60.0: aihubclient/task_live.py (new): Live (output and results to the hub, steers back; off on an older hub), watch()
  around each claimed board task, run() in place of run_agent for host runs (process group; SIGSTOP and SIGCONT, Windows
  NtSuspendProcess), nudge through the agent's --continue or a fresh run, TakenOver (a _LeaseLost: no reply, no fallback model).
  tasks.py and project_worker.py (Docker: compose pause and unpause, no nudge) use it. task_cli.py: `aihub.py task takeover --id ID`.

## Checks

- hub_tests/board_live_cases.py, 8 cases; client/tests/test_task_live.py, 8 cases with a real child process (pause, resume, nudge, take
  over, Docker refusing a nudge, an older hub, partial lines, continue command shapes).
- In the cloud copy: the client suite (480) passes, the hub suite shows only the cloud copy's usual icon, package and MCP-library failures.
  The full suite on eg-server's deploy.

## Risks and what is untried

- Untried on a real computer, with a real agent, in a real browser, and on Windows.
- Windows pause suspends only the agent's own process; programs it started keep going.
- A Docker worker's own time limit still runs while it is paused.
- A secret split across two pieces is caught on the hub only for private key blocks; the computer holds pieces at line ends, and the
  project's own secret values are taken out on the computer.
- A nudge restarts the agent; work it had not written to the folder yet is lost for agents that cannot carry a conversation on.
- After a takeover the claim is cancelled, so a later `aihub.py task save` goes through the normal save path, not the board's.

---

# Screenshots in the board's UI review, hub 1.121.0 with client aihub-1.59.0 (Dec 15, 2026)

Erek (Dec 15): "Lets prioritize the lessons loop, screenshots in UI review, self updating start pages, impact map and demo hub". This is the second of those.

## What changed

- hubstore/board_shots.py (new): table board_shots (task, handoff, side, page, mime, data, size, created; unique task+side+page), board_shot_put (device: only the computer holding the claim on that work, its lease not run out, a work or fix stage; a new try drops the older try's pictures; at most 8; names before-/after-<page>.png|jpg|jpeg|webp; magic bytes checked; 600 KB), board_shot_read (portal, readable projects only), board_shots_for_review (device: the claimed review's pictures, task-<n>- names for an item's tasks), prompt lines for work and review, shots_api_images (6 pictures, 3 MB), shots_prune (30 days after done or cancelled).
- hubstore/board.py: setting ui_shots (default on); work prompt lines when the task touches a UI; review lines for a task and an item; API leader requests carry image blocks (Anthropic and OpenAI shapes) and on HTTP 400 ask once more without them; task view `shots`; removal deletes them.
- hubweb: ops board_shot_put and board_shots_for_review (DEVICE), board_shot_read (ADMIN); MCP tool board_shot_get returns the picture as an image; access READ_OPS and admins _READS.
- static/js/board.js and static/style.css: Screenshots in the task pop-up, a larger view, the setting.
- client aihub-1.59.0: aihubclient/worker_shots.py (send, fetch, keep); tasks.py sends after a board task's work and fetches before a board review; project_worker.py copies a Docker worker's /task/out/shots into the task folder.
- deploy/opencode: Chromium, fonts and aihub-shot in the image.

## Checks

- hub_tests/board_shots_cases.py, 8 cases (prompts, the setting, put and its limits, a new try, review fetch and a FIX that still makes a lesson offer, no pictures, API leader images and the 400 retry, Anthropic blocks, an item's review, removal and wiring).
- client/tests/test_worker_shots.py, 6 cases (names, links and sizes, the cap, an old hub, keep, fetch, the shared marker).
- In the cloud copy: these pass, the client suite (462) passes, and the hub suite shows only the cloud copy's usual icon and MCP-library failures. The full suite on eg-server's deploy.

## Risks and what is untried

- Untried with a real browser on a real computer, a real Docker worker after the image rebuild, a real API leader reading pictures, and the pop-up in a real browser.
- Whether a worker takes pictures is up to the agent following the prompt; the hub only asks.
- A Docker OpenCode reviewer does not get the pictures in its folder (only host runs fetch them); it is told to say it could not see them.
- Pictures live in the hub's database (up to 8 x 600 KB per task, for 30 days after the task ends), so busy UI boards make the database and its backups bigger.
- A picture can show what was on the page; the prompt asks workers to keep secrets and other people's data off pages they take pictures of, and the hub does not check images for secrets.
- An API model that answers 400 for some other reason is asked once more without pictures.

---

# Read-only share links, 1.116.0 (2026-12-15)

Owner: Claude Duet (session e442aa50-4641-56b5-bb7f-070f7f5b5ebb). Base revision 618. Client unchanged (aihub-1.57.0).

## What changed

- hubstore/share_links.py (new): tables share_links and share_visits (new tables only), meta share_links_on (off by default), the portal's
  nine operations and share_view for the public page. Tokens stored as SHA-256 plus a sealed copy (purpose share-link:<id>).
- hubweb/share_web.py (new): GET /api/share/{token} and /remote/share/{token}, server-rendered HTML with no script, own markdown renderer.
- server.py: route, Guard branch (public like plugin-data), VERSION 1.116.0. store.py, hubstore/__init__.py: module.
- hubweb/operations.py (ADMIN, UNAUDITED reads), hubstore/admins.py (roles), hubweb/portal_login.py (STEPUP for create and set).
- static/js/share-links.js (new), static/index.html (panel, script), static/js/handoffs.js (project Settings), static/js/settings-page.js
  (Settings, Security, Access and API, Share links).
- hub_tests/share_links_cases.py (new), test_hub.py. docs/share-links.md, docs/security-overview.md, docs/releases/1.116.0.md, README.md.

## Checks

- Cloud copy: store and markdown cases (10) pass; the public page driven directly (folders, files, README, picture, held and private files
  404, bad token 404, headers). Server and role cases need the full test client, so they run on eg-server's deploy only.
- Suite and layout check on eg-server's deploy.

## Risks

- The secret checks can miss a secret written in an unusual form; the strict scan and the private list are the only guard on what a link
  shows. Preview before sharing.
- A visitor's browser keeps the link in its history; anyone with the link can read until it ends or is turned off.
- Untried in a real browser, on a phone and through SWAG and Cloudflare.

---

# Weekly digest of agent work, hub 1.114.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhiutsaJBZ4x4dvTiewC). Base revision 592. Task: "Weekly digest of agent work across projects". Erek: "Start the digest".

## What changed

- New hubstore/weekly_digest.py: settings in meta `weekly_digest` (on, weekday, hour, minute, tz, utc_offset, send_empty, last), new table `weekly_digest_log`, the build (saves from checkpoints, board tasks and failures, agent_results, prompt_handoffs and handoffs, approval_decisions, stuck and needs-you read now), the tick, send now, preview, log and get. Once-only meta row `notify_weekly` adds the event to the owner's alert destinations made before it.
- hubstore/notify.py: event `weekly` (not opt-in, owner only); hubstore/notify_send.py: a tapped alert opens `#status`; hubstore/webhooks.py: category `weekly`, type `digest.weekly` (counts only).
- hubweb/operations.py: six owner-only ADMIN ops (reads unaudited); hubweb/maintenance.py: `store.weekly_digest_tick()` beside the memory check; store.py and hubstore/__init__.py: the module.
- static/js/weekly-digest.js (new) and a hook in static/js/status.js; static/index.html loads it before status.js; two rules in static/style.css; portal_tests/layout_check.py opens the Past digests pop-up.
- hub_tests/weekly_digest_cases.py (14 tests), test_hub.py import; docs/weekly-digest.md, docs/releases/1.114.0.md; server.py VERSION 1.114.0.

## Checks

- Cloud copy: the 14 new tests pass; full suite 1657 tests with only the known cloud-only failures (icons and package files the copy lacks, and the EndToEnd MCP-over-HTTP cases under the test shim for the newer MCP library). `node --check` on the new script; its view rendered against a stand-in DOM from a real build.
- eg-server's deploy runs the full suite and the layout check.

- Rev 593 (1.114.0): eg-server's full suite passed (1657) but the layout check failed with 14 problems: at 390px, dark and light, the Status page and every Status pop-up scrolled sideways (803px wide). Cause: the seed's long unbroken names (board titles, projects, key labels) in the digest's rows had no break points. 1.114.1 adds `#weekly-digest,#weekly-digest-log{overflow-wrap:anywhere}` and a `minmax(0,1fr)` column for the digest view, as the usage pop-up does; the panel test now checks both rules. Not checkable in the cloud copy (no browser); eg-server's layout check is the proof.

## Risks and limits

- Read-only, owner only; the alert and webhook carry counts only. Board titles and reasons appear only on the portal, after redact() and a cut.
- Reads at most 5000 rows per table for a week; a busier week shows `capped` on saves.
- agent_results keeps one row per agent session and the newest 200 are read, so an agent's earlier report in the week that a newer report from the same session replaced is not counted.
- No per-person digest on a hub for more than one person.

## Untried for real

- A real alert to a phone, the desktop app or a chat channel; the panel in a real browser at each width; a real week's numbers on eg-server.

---

# Start a new hub from a saved backup - 2026-12-14 (Claude Duet)

Hub 1.106.0, client unchanged (aihub-1.54.3). Task "New hubs can start from a saved backup" (Erek, Dec 9: "new hubs have the option to
migrate to a saved backup of an existing hub"). User guide: [start-from-backup.md](../start-from-backup.md).

## Built

- `hubstore/start_from.py`: a staging folder `<data>/start-from/`; `begin` (new hub only, disk about 2.2 times the file), `put_part`
  (offset must be at or before what arrived; a part sent again cuts what followed), `open_backup` (decrypt `.aihb` with the recovery key,
  `backup_check.deep_check`, label summary, `_prepare`), `use` (optional sign-in reset, `ready.json`), `apply_at_start` (server.py, before
  `import store`: re-checks the live database is new, keeps it in `replaced-<time>/`, moves the copy in, writes `applied.json`), `status`,
  `cancel`, and `python -m hubstore.start_from stage|status|cancel`. Importing it opens no database.
- `_prepare`: when the backup has a data key (encryption at rest), the recovery key opens its `recovery` slot and the `token` slot is
  written again under this hub's web token (what `atrest unlock` does). When the backup carries the sealed-secrets key, it is kept in meta
  `sealed_carried`, wrapped under this hub's own seal key, together with any keys the old hub itself carried; the `backup_carry` row goes.
- `hubstore/sealed.py`: `unseal` tries the carried keys when this hub's key fails (still bound to each value's purpose).
- Setup: after the code, "How do you want to start?" (only when the hub is new and on SQLite); steps `backup_begin`, `backup_open`,
  `backup_use` (then `restart_soon`: exit code 3 after 1.5 s, so Docker's `unless-stopped` and systemd's `on-failure` both restart),
  `backup_cancel`; `check` returns the start-from status. Parts go to `POST /oauth/setup/part/{offset}` with `X-Setup-Code`, Origin
  checked, body at most 8 MiB, every part checks the code (same lockout). The page polls after the restart: 403 means the backup's sign-in
  closed setup (to sign in), otherwise it shows the result and the sign-in steps when the old sign-in was left behind.
- `deploy/init.py --show-login` and `deploy/host/host.py show` print a hint line. No new table, no new column.

## Checks

- Cloud copy: `hub_tests/start_from_cases.py` 6 of 7 pass (the setup-page case imports server.py, which needs the MCP library this copy
  lacks; it runs on eg-server). backup_full, atrest and project_secrets cases fail only the same three server-import cases before and after.
- Throwaway hubs (separate data folders and web tokens): hub A with a project, an encrypted-at-rest value, a sealed value and carried
  secrets made a plain and an encrypted backup. Hub B started from the encrypted one by command line, and hub D through the real setup
  routes (served alone with uvicorn) in 700 KB parts with a resent part, a refused gap, wrong code and bad Origin refused, then exit code 3
  and a restart: projects, files, the encrypted-at-rest value, the sealed value (through the carried key) and the recovery key all there.
  Hub C started from the plain backup with `--reset-sign-in`: stored secrets opened, sealed value correctly asked to be entered again.
  Refused as expected: hub already in use, encrypted backup without a key, a wrong key (encrypted and plain), a non-key.

## Risks and untried

- Untried on a real install: the page in a real browser, a real Docker restart (the package's `unless-stopped`) and the host service,
  a backup of many GiB (upload time, disk space check, the restore test's time), a passkey sign-in carried to the same address.
- The page's 6-minute wait after **Start from this backup** may be short for a very large backup on a slow disk; the page then says to
  reload.
- A backup from a hub older than 1.104.0 has no label; it still works, with counts from the restore test only.
- On PostgreSQL hubs this is refused (pg_move is the way).

---

# Commit messages, release notes and full README runs - 2026-12-08 (Claude Duet)

Erek asked (Dec 8) for more descriptive commit messages from the hub's Git link, written by the README generator along with the README; for
README depth to follow the change (minor edits normally, a full run like the earlier Claude-made README with animations and screenshots only
for a big feature, which the agent judges, or when a box is ticked); and for good release notes.

- hubstore/readme_refresh.py: settings full_next (the box for the next refresh), commit_message (on by default) and release_notes
  (docs/releases/{version}.md by default, empty for none); rewrite gains never (a full run only when the owner asks). readme_runs gains
  commit_msg and full. The refresh task asks for minor edits, the release notes file and a commit message block (BEGIN/END COMMIT MESSAGE);
  "README: full run needed" sends it to a supervisor-tier full run (old "rewrite needed" still counts). The full-run task sets the standard
  (the README's fullest earlier version: hero picture, diagram, feature table, screenshots and animated tours from a throwaway copy with
  made-up data). The hub cleans the message (no co-author, sign-off or Hub- lines; subject at most 72; dropped if secret_checks finds
  anything). readme_refresh_now(full=true) is Full README run now. commit_message_for, message_waits and version_at are for the Git link.
- hubstore/git_link.py: _gl_message leads with the refresh's message when a version rise is among the revisions; otherwise a clause-cut
  subject, and for several revisions "Version X: <main change> (+N more)" with the revision list below; secrets become [redacted].
  _gl_push sends the held revisions as one commit (reconcile, squash) when a refresh message waits for them.
- .github/workflows/build-and-release.yml and the release template copy: the Notes step leads with docs/releases/<tag>.md when it exists.
- static/js/readme-refresh.js: Full README run now, the box, the commit message checkbox, the release notes path, Only when I ask; runs show
  full run and the commit subject.
- docs/readme-refresh.md (Depth, commit messages and release notes), docs/git-link.md, README.md, AI_CONTEXT.md, docs/releases/1.88.0.md.

Untried: a real full run with screenshots (needs an agent on a computer with a browser such as Playwright with Chromium; Pillow for animated
WebP), a real push with a refresh-written message, a real GitHub release opening with the notes. The hub's own GitHub push still waits for
Erek's approval.

---

# README refresh on version rises - 2026-12-08 (Claude Duet)

Hub 1.84.0. Asked for by Erek: "An available agent should rebuild the readme with newest changes on minor revisions, pausing if necessary,
and evaluate if a more substantial rebuild of the readme is needed and pause the push until finished." Also: "the push should go once I
approve it and all git changes are on the hub fully". Owner's guide: docs/readme-refresh.md.

## What changed

- hubstore/readme_refresh.py (new): tables readme_refresh (per-project settings, the version seen and the last refresh) and readme_runs.
  Settings: on (null = on while linked to Git), trigger (minor default, patch, major), version_file, readmes, hold_push (default on),
  rewrite (agent default, ask), guidance. Versions read from the named file or the usual candidates (VERSION, package.json,
  pyproject.toml, Cargo.toml, setup.py, server.py's VERSION, __version__ ...). The first look only notes the version.
- A rise past the trigger opens a run; readme_refresh_tick (in hubweb/maintenance._board, after board_tick) puts a small board task
  (created by "README refresh") whose detail says what changed (changes_since from the last refresh), to pause for other agents' saves,
  lock the README files, refresh in the README's own voice, judge a rebuild and end with "README: refreshed" or "README: rewrite needed -
  why". A rebuild becomes a big task (supervisor) or waits for the owner (rewrite ask, alert, panel buttons). A cancelled or removed task,
  turning it off, or Send without waiting lets the push go. One board alert when no agent takes it within an hour. A rise while one is out
  queues one more run behind it.
- hubstore/git_link.py: _gl_readme (push_hold, evaluated in the link's own transaction so a version bump holds the push before the link can
  send it). Each save mode sends nothing while held (commits from Git still come in); offer mode makes no offer while held; the offer view
  has status 'readme'; git_link_get and git_link_status return readme.
- Admin ops readme_refresh_get/set/now/release/rewrite (get unaudited and in the auditor's reads). Board: created_by label "README refresh".
- Portal: project Settings tab, README refresh panel (static/js/readme-refresh.js); the Git link panel notes when the push waits for it.
- Docs: docs/readme-refresh.md, docs/git-link.md (Ask before sending), docs/agent-board.md, README.md, AI_CONTEXT.md.
- Tests: hub_tests/readme_refresh_cases.py (18).

## Not tried until it runs on eg-server

- A real worker picking up the refresh, and the hub's own push to GitHub (its Git link is still paused with files in conflict). On deploy
  the hub notes the version it is at as current; Refresh now in the panel brings the README up to date for it.

---

# Removal guard for several projects at once - 2026-12-07 (Claude Duet)

Hub 1.75.0 (client unchanged, aihub-1.32.0), the seventh of the small round-two features: the removal guard ("Removals need your yes",
hub 1.36.0) can be turned on or off for many projects in one go, from the Projects page.

- Projects page: a Removal guard button beside Show archived ("Removal guard (on for 3)") opens a pop-up with one row per project: a box to
  pick it, whether the guard is on, an open allow window and how many asks wait. Pick all, Pick none and Pick the ones that are off; archived
  projects stay out of the list until Show archived. Turn on for N and Turn off for N act on the picked ones; turning off asks first and says
  how many waiting asks it forgets. Each guarded project's card shows a small "Asks before removals" mark. Nothing else moved onto the page,
  per the 1.74.0 rule: key information on the page, the details in a pop-up.
- Settings, Projects: a Removal guard panel says how many projects have it on and opens the same pop-up (SETTINGS_SLOTS removal-bulk-panel).
  One project's allow windows and asks stay on that project's Settings tab and in Settings, Approvals.
- Store (hubstore/removal_guard.py): removal_guard_list() and removal_guard_set_many(project_ids, on). All or nothing: an id that is not a
  project changes nothing. Up to 500 at once; repeats count once. Turning it off forgets the asks, as for one project. Answers changed and
  unchanged.
- Rights: the same as removal_guard_set. One-person hub: the hub's own account. Multi-user hub: owners (the hub account, co-owners) and
  security admins change it; auditors see the list and the marks, the pop-up shows them read-only; people admins see neither. Both
  operations are portal only (ADMIN): agents, computers and other people's keys cannot call them (400 Unknown operation). Turning it on or
  off for several needs a fresh sign-in on a signed-in browser (portal_login.STEPUP), as for one. The pop-up's note on who may change it
  shows only on a multi-user hub.
- Audit: one line per project that changed (operation removal_guard_set_many, target the project), plus the audit trail's record of the call.
- Not turned on for any real project: the guard stays the owner's choice.
- Tests: hub_tests/removal_guard_bulk_cases.py; settings_page_cases counts the new slot; the layout check opens the pop-up from Projects.
- Untried by a person: the pop-up in the real portal at each width, a security admin and an auditor on a real multi-user hub, a fresh sign-in
  prompt on a signed-in browser.

---

# Restore one file from the restore preview - 2026-12-07 (Claude Duet)

Hub 1.68.0 adds the first of the small round-two features: the restore preview (a past revision's Restore this revision) has a Restore
button on each file, so one file can come back from that revision without restoring the whole revision.

- Server (hubstore/revisions.py): `restore_revision` takes optional `paths` (RPC op and MCP tool). Each named file comes back as it was in
  that revision; one the revision did not have is removed; every other file stays as in the latest. It saves a new revision on top of the
  latest (base_revision must be current), never rewrites history. Summary defaults to "Restored <path> from revision N" (or "Restored N
  files ..."); the latest revision's prompt and next steps are kept; metadata adds `restored_files` and `restored_paths` (first 50).
- Same rules as a whole restore: the removal guard asks the owner for a yes (the ask names the file), approvals and person rules apply,
  multi-user hubs need the member role (viewers are refused), locks and secret checks run in `_commit`, and the audit trail and webhooks
  record the paths. A path in neither revision is refused before any ask is made; a file that already matches saves nothing.
- Portal (static/js/history.js): in the restore preview each row has Restore, or Remove (with a confirm) for a file that revision did not
  have. After it, the preview stays open on what is left and the project stays on the revision being restored from. History shows
  "restored 1 file from N".

---

# Fixes from the review of other agents' Dec 4 changes - 2026-12-07 (Claude Duet)

Hub 1.60.1, client aihub-1.26.1. Three bugs found when the revisions other agents saved from Dec 4 (314 to 322) were reviewed.

- **Big uploads held the write lock**: `blob_finish` (hubstore/parts.py) copied every part of a file into `big_parts` in one
  `BEGIN IMMEDIATE` transaction, so a file of many gigabytes held the database's write lock for the whole copy (other writers gave up after
  30 s) and grew the WAL by its whole size. Now the hash is checked in a read snapshot, the finish is claimed in the new table
  `big_finishing` (with an incomplete `big_blobs` row, so `gc_blobs` still collects an abandoned one), and parts move one per short
  transaction with a heartbeat. A part sent again, or another call taking over, stops it with "retry blob_finish"; the retry carries on from
  the parts already moved. Another device's finish of the same file waits until the first has been idle 15 minutes (`FINISH_STALE`).
  Large deletes of parts go in chunks. `PRAGMA journal_size_limit` (64 MiB) lets the WAL file shrink again after a checkpoint.
- **Deleting a project wiped legal-hold copies and usage totals**: `_PROJECT_MAYBE` (hubstore/revisions.py) included `usage_tokens` and
  `hold_copies`. A plain project delete now keeps both; `project_data_delete` and `person_data_delete` (hubstore/data_rules.py) keep the
  copies another open hold still covers (a person's hold, or a project's).
- **Windows hand-offs were cut and could run text**: client aihub-1.26.0 started an npm shim (`claude.cmd`, `codex.cmd`) with the whole
  hand-off as an argument. cmd.exe re-reads a .cmd program's command line, so the prompt stopped at its first newline and `&`, `|`, `%` or
  quotes in it could start other commands. Client aihub-1.26.1 (client/aihubclient/switch_launch.py) gives such a program only arguments
  cmd.exe cannot misread: one line pointing at the hand-off file, or no prompt (the clipboard and the file) when even that line is unsafe; a
  model name or session id it could misread stops the start. The same holds for a desktop launcher that is a .cmd and for Windows Terminal,
  where `;` starts another tab.

Tests: hub_tests/review_fixes_cases.py (10) and client/tests/test_windows_handoff_prompt.py (9). Not tried: a real upload of several
gigabytes, and a real Windows computer. Left as they were (minor, from the same review): Entra's recent-sign-in check for the step-up, and
token backfill counting twice when two clients report the same transcripts.

---

# Revision 497 conflict review - 2026-12-12 (Codex)

Prepared five resolutions against the downloaded 307 and 497 files. Kept 497's sidebar, pop-ups, security controls and default setup URL, added expandable settings and selective pushes. An isolated sync reproduced all five planned outputs. Seven client tests passed with the merged client and Node parsed the settings script.

The live sync was blocked by DNS in the agent shell. Next run .aihub/finish-review.py from the connected project terminal, verify the resulting local revision, test the combined portal and review the remaining changes before a selective push.

---

# Secrets stay on computers (hub 1.99.0, client aihub-1.39.0) - 2026-12-09 (Claude Duet)

Asked by Erek (Dec 9), one of three for the 2.0 release: "lets add those 3 for the 2.0 release". From the round-two list: a project lists the
secret names it needs; each computer fills them from its own store when an agent runs; the hub never holds a value.

## Changed
- hubstore/project_secrets.py (new; tables secret_names, secret_presence): names per project or hub-wide (scope ''), with note, computers,
  agents, uses (tasks, board, handoffs, deploys, checks, actions, terminal) and required. project_secrets_get/set, hub_secrets_get/set (admin;
  set: owners and security admins), secret_names_for and secret_presence_report (computer keys only, never 'web', ps_ or oc_), and
  plain_secrets_seal, called from maintenance: after 15 minutes of uptime it seals values older hubs kept plain.
- Sealed with hubstore/sealed.py: alert webhook addresses (notify.py `_nt_open`, `alert-hook:<id>`), the audit trail forward header
  (audit_trail.py), the team sign-in client secret (sso.py, `sso-client:<id>`) and S3 bucket secrets (offsite_targets.py, `offsite-bucket:<id>`).
- secret_checks.find(names=...) flags NAME=value for listed names; the save check and secret_gate pass the project's names.
- Portal: static/js/project-secrets.js (project Settings panel; hub-wide panel on Settings, Security). MCP tool project_secrets_get.
- Client aihub-1.39.0: aihubclient/secrets_local.py (`aihub.py secrets`), env filled and output scrubbed in tasks.py, receiver.run_commands
  (deploys, actions, checks) and switch_handoffs.run_headless; push and a task's hub-changes.patch refuse files holding a kept value
  (HMAC fingerprints); presence report at check-in.
- Tests: hub_tests/project_secrets_cases.py, client/tests/test_secrets_local.py; alerts_people_cases writes the web token its subprocess hub
  needs; settings_page_cases counts the new slot.

## Not done / untried
- Real keychains (Windows Credential Manager, macOS keychain, secret-tool) untried; the tests use the stored and env stores.
- Codex and OpenCode get the variables like any program; nothing narrows them further.
- An interactive handoff pickup (a person opening it) gets no secrets: only unattended runs, tasks, commands and `aihub.py secrets run`.

---

# Security audit fixes (hub 1.38.1) - 2026-12-03 (Claude Duet, for Erek)

A security audit of the hub's code, settings and the live site from outside (nothing changed, no load). The full write-up, ranked by severity,
is the Claude Doc linked from Erek's task. This note covers what was saved here.

## Changed
- Sign-in redirects (hubweb/oauth_store.py): a connector's loopback redirect must really be 127.0.0.1, localhost or [::1]. Addresses with a user
  part or a backslash (`http://localhost@evil.example/`, `http://evil.example\@localhost/`), bad ports and fragments are refused, so a registered
  client can no longer send the sign-in code to another host.
- Sign-in requests (oauth_store.py): `state` is limited to 1,000 characters and at most 2,000 requests are kept (expired and oldest go first),
  so opening the public sign-in page in a loop cannot grow the database without end.
- Password sign-in (hubweb/login_creds.py): at most two password checks run at once (each takes 32 MiB of scrypt memory in a 512 MiB container),
  and the lockout check runs inside that slot, so parallel guesses can no longer all pass it before a failure is counted. A busy attempt waits
  up to 10 seconds, then gets the usual "try again" answer.
- Paths (hubstore/formats.py): Windows 8.3 short names (GIT~1, AIHUB~1, SSH~1, NODE_M~1, ENV~1, ...) and names with trailing dots or spaces
  (`.git.`, `.env `) are refused like the names they stand for, and the credential-name checks ignore case.
- Edits that grow a file (hubstore/textpatch.py, patches.py): every replacement of one save shares a budget (MAX_GROWTH, the checkpoint
  limit), so `"all": true` over a one-character `old` cannot build a huge text in memory.
- Slow diffs (textpatch.py, locks.py, revisions.py, file_versions.py, patches.py): an exact line diff of repetitive text took 86 seconds for
  2,000 identical lines, under the write lock. `line_opcodes` now matches the common start and end first, uses difflib's heuristic past 150,000
  equal line pairs and gives up past 500,000 (about two seconds): a merge then reports the file as one conflict, a lock counts as touched, and
  diff views, changes_since and dry runs show one whole-file hunk (`unified_lines`).
- Uploads (hubstore/blobs.py): `put_blob_file` (the big-file endpoint) recorded a restricted key as the uploader of a stored file before checking
  the bytes, so a key that only knew a file's hash could claim it and then read it. It now checks the bytes first.
- check_interference (hubstore/access.py, hubweb/mcp_scratch.py): a restricted key's `edits` with a `hash` must name a file it uploaded or can
  read, on RPC and MCP alike, so a dry run cannot test whether a hash is stored.
- Handoffs (access.py): `handoff_create` into a protected project needs a key granted to it, like a save.
- Skills (hubstore/policy.py): with the default "anyone" setting, a restricted key may add skills but not publish new versions of someone else's.
- Agent Kit (hubstore/projects.py): a second active project named "AI Hub Agent Kit" cannot be created, since computers install the kit found
  by that name.
- MCP `computers_list` (hubweb/mcp_tools.py) goes through the access checks like the RPC op.
- server.py VERSION 1.38.1. Tests: hub_tests/security_audit_cases.py (11 store-level tests), registered in test_hub.py.

## How it was checked
Store-level tests run here (all pass, plus patch, history, handoff, diff view and store cases); the web-server tests run in the deploy gate.
Fuzzed line_opcodes against random edits (3,000 cases) and timed the worst repetitive inputs found.

## Open, for the owner (details in the Claude Doc)
- CRITICAL: the deploy gate runs this project's portal_tests/layout_check.py with eg-server's own Python (AIHUB_PORTAL_CHECK_PYTHON), so any
  key that can write this project runs code on the host before the tests finish. Run it in the test container or from the pinned copy; until
  then, unset that setting or make the layout check optional in the systemd unit.
- CRITICAL: this project is not protected and deploys automatically: protect it, grant only the deploying keys, set its deploys to approve.
- Headless pickups run project config files (.claude/settings.json hooks, .mcp.json, opencode.json) from shared projects.
- The portal shares its origin with the other sites on the same domain: a subdomain of its own would separate them.
- Portal sessions survive a password or authenticator change; client-side checks (manifest hashes, safe_name aliases) wait for the client work
  in progress.

## Next
A later GitHub push should include these fixes and drop the leftover machine-name stem in release/template/deploy/smoke.py (the build check
only catches the full domain).
Done for the 1.58.0 push (Dec 4): smoke.py now checks that the bundle's SETUP.md names the hub it runs against, and the build's private-reference
scan in release/build_package.py refuses the domain's name on its own, not only the full domain.

---

# Security overview, SBOMs and signed release images (hub 1.57.0) - 2026-12-04 (Claude Duet, for Erek)

From the ranked business-features list: the page a company's security review starts from, and releases that publish an SBOM and signed
container images. Nothing was pushed to GitHub and no workflow ran there: the next GitHub push waits on Erek's word.

## Changed
- docs/security-overview.md (new, shipped by release/build_package.py FILES): what runs where, where data lives, a table of every secret and
  how it is kept (hashed, scrypt, HMAC, public key only, or stored as is), what guards each request, eight known gaps (the 1.38.1 audit's
  open items among them, described in general terms and marked as waiting on the owner), and how to verify a release image with cosign.
  Every claim was read from the code it links. The template README's Security section links it.
- release/template/.github/workflows/release.yml (new): on a published release, runs tests.yml (which gains `workflow_call`), builds the
  image for linux/amd64 and linux/arm64 (QEMU), pushes it to ghcr.io/<owner>/<repo> lower case (semver tags, the tag itself, and latest
  unless a prerelease), with BuildKit provenance (mode=max) and per-platform SBOM attestations. Then cosign keyless signing by digest
  (GitHub OIDC, Fulcio, Rekor), Syft SPDX and CycloneDX SBOMs of the amd64 image, a signed SPDX attestation on the image, a Sigstore
  bundle for each SBOM file, and all four files added to the release with `gh release upload`. Top-level permissions are read-only; only
  the image job gets contents, packages and id-token write. Shell scripts take values from env:, never from expressions.
- hub_tests/supply_chain_cases.py (10 tests, registered in test_hub.py): the overview's links resolve in the source and in a package, it
  links LICENSE, NOTICE.md, SECURITY.md and the workflow, README links it, the build ships it; the workflow runs for published releases
  only, tests first, writes only in the image job, signs by digest, uses actions only from actions/, docker/, sigstore/ and anchore/ at a
  version, and keeps expressions out of run: scripts.
- AI_CONTEXT.md: a rule to keep the overview true when keys, sign-in, storage or backups change. server.py VERSION 1.57.0.

## What GitHub needs (Erek's, before the first release that uses it)
- Actions must be allowed to use docker/*, sigstore/* and anchore/* actions (Settings, Actions, General, Actions permissions).
- Publish a release by hand with a semver tag (v1.57.0): releases made by a workflow's own token start no workflow. Drafts don't run it.
- The first push creates the ghcr.io package, private like the repository. To let others pull it, change the package's visibility to public.
  If a package of that name already exists, give the repository write access under its Manage Actions access.
- Keyless signing writes the repository's owner and name, the workflow path and the tag to Sigstore's public transparency log, even while
  the repository is private.
- Private repositories spend Actions minutes, and the arm64 build under QEMU is slow.
- GitHub's own artifact attestations (actions/attest-build-provenance) were left out: private repositories need GitHub Enterprise Cloud for them.

## Not tried for real
The workflow never ran on GitHub, no image was built or signed, and the cosign verify commands in the overview were not run. YAML parsed
locally and a package built with placeholder images passed the build's private-reference scan and these tests. Actions are pinned to major
versions, not commit hashes.

---

# See-through panels - 2026-12-07 (Claude Duet)

Hub 1.77.0 (client unchanged). Erek asked for optional transparency for the tiles, the sidebar and the like. Portal only: no new ops,
tables or settings on the hub; the choice is kept in each browser, like Theme, Colours and the texture.

- Colours dialog (static/app.js; sidebar Settings, Colours, or Jump to "See-through panels"): a new "See-through panels" group with
  See-through Off (the default), Light, Medium or Strong, and Blur behind On (default) or Off, shown once See-through is on. Kept as
  `aihub-glass` (off|light|medium|strong) and `aihub-glass-blur` (on|off); static/js/theme-boot.js sets html[data-glass] and
  html[data-glass-blur] before the page is drawn, so every page that loads palettes.css and theme-boot.js follows it (the portal, /classic,
  a person's own page, Alerts, Sign-in and passkeys).
- What goes see-through: the sidebar, panels, project cards, the glance tiles, the newest-skill cards, the big Status figures (not one marked
  bad) and the file pane; pop-ups (every dialog, the Jump to box) and their footers. Inputs, buttons, the boxes inside a panel, the Settings
  menu, archived cards and the panels inside a pop-up (which have no background of their own) stay as they were;
  a newest-skill card keeps its solid hover tint.
- Readable whatever is behind: portal_tests/palette_contrast.py works out, for every colour theme (Default included) in dark and light, how
  much each level may let through (`--glass-light|medium|strong` for page panels, `--glass-pop-*` for pop-ups, as the surface's solid share).
  It assumes the worst background with no blur at all: for page panels the page background with the theme's washes and a Bold texture in its
  brightest or darkest colour; for pop-ups anything on the page (text, the accent, surfaces) under the dialog backdrop. Body text keeps 7:1,
  and second-level, muted, accent and status text 4.5:1 (or what they had on the solid surface, if less). Levels are 15%, 30% and 45% at
  most; a theme that can't take that much gets less (Strong may equal Medium there). 7786 checks, all pass.
- A system that asks for less transparency (prefers-reduced-transparency) or more contrast, forced colours and print get solid panels
  whatever the choice, and the dialog says so then.
- Tests: hub_tests/glass_cases.py (palettes.css is the generator's output, levels per theme, the rules, theme-boot defaults, the dialog and
  Jump to). The layout check has a see-through round at each width and scheme (Violet Daybreak, Halftone Bold, Strong): projects, Settings
  and the Colours dialog, that the sidebar is see-through then, and solid again with more contrast asked for.
- The generator now caches its colour maths (it checks six times as many pairs and still runs in about two seconds).
- Not tried by hand: how it looks and how smooth it scrolls in a real browser, above all with a texture and many project cards (the blur is a
  backdrop-filter on each card), Safari and Firefox, and a real reduced-transparency setting.

---

# Selective client push - 2026-12-12 (Codex)

Added push --only for existing project-relative files. Keeps other local edits and deletions for later and stops on conflicts. Fixed a Windows newline mismatch in a client test fixture. Checked selection, missing paths, unchanged files, subsequent full push and client module loading locally. Next verify a live selective checkpoint and compare server and local revisions.

---

# Settings and submenu cleanup - 2026-12-12 (Codex)

Grouped appearance shortcuts, highlighted selected tabs across rows, shortened General and Teamwork descriptions and made secondary hub and project settings expandable. Kept audit loading from replacing the heading button.

Five settings tests passed. Chrome with isolated test data at 1400 and 390 px showed no horizontal page overflow in General, Security, Teamwork or Data. Checked the desktop appearance menu, audit expansion and draft retention in lock settings.

Hub DNS failed during the first status check. Next, verify the synced revision and check both looks on the deployed hub.

---

# Settings off the pages, breakdowns in pop-ups - 2026-12-07 (Claude Duet)

Hub 1.74.0 (client unchanged, aihub-1.32.0). Erek asked for the settings panels to move to the Settings menu and for the pages to keep what
matters at a glance, with the breakdown a press away in a pop-up. Portal only: no new ops, tables or settings; every panel is still built and
filled by its own script, so a page without the new places (an older cached page) keeps them where they were.

- Settings page (static/js/settings-page.js): twelve tabs in four groups: the hub (General, Updates, Data), access (Security, Approvals,
  People), work (Projects, Teamwork, Tasks and board, Skills and memories) and usage (Usage and alerts, Integrations). On a window 1180px or
  wider the tabs are a side menu (settings-menu.css) with a gap above each group; narrower, they stay a row that wraps. Arrow up and down move
  through the side menu. SETTINGS_SLOTS gives each moved panel a place on its tab (settingsSlot(id)); settingsMoved(key) loads a tab's moved
  panels when it opens, only those this session may read, and says "Nothing to set here on this hub." when none shows.
- What moved where:
  - Settings, Data: off-disk copies (offsite.js) and Clean up unreferenced files with its stored-content bar (from Status).
  - Settings, Tasks and board: task routing (receivers, options, rules; task-inbox.js, from Connect devices, Tasks) and the board's leader,
    fallback and settings (board.js, from Board, Agents).
  - Settings, Skills and memories: who gets which skills (skills.js, from the Skills "Who gets which" tab, now gone) and how long before a
    memory counts as not touched lately (memories.js, from Memories).
  - Settings, Usage and alerts: usage alerts (usage-alerts.js), budgets, quotas and prices (usage-cost.js) and when usage is flagged
    (usage-days.js), all from Status.
  - Each page says in one line where its settings went, with a link to the tab.
- Pop-ups (settings-page.js popupMake, popupOpen, popupTile; a wide dialog in both looks, Escape, Close or a press outside closes it and
  focus returns to what opened it):
  - Status: the figures open their breakdown: pending and failed tasks (Recent device tasks), pending handoffs (Recent handoffs), a new
    "agent limits reported" figure (Reported agent limits), a new "saves, last N days" figure (Usage by day) and "reported cost" figure
    (Usage and cost, the report, its person filter and exports). "Off-disk copies" and a new "usage alerts crossed" figure open Settings.
    The checks' Show buttons (ui/checks.js) open the same pop-ups.
  - Memories: At a glance and the library stay; Add a memory and Memories to check (with its count) open from two buttons under the summary.
  - Connect devices, Computers: each computer's row keeps its name, state and one short line with Revoke and Details. Details opens its
    full line, settings (unbind, permissions, handoffs, how agents open, project limits), conversations and key care. A computer heading's
    "Comes back next (n)" button opens that list. A key-care step closes the pop-up before its own dialog opens.
- Admin roles (admins.js): security admins and auditors also see Settings, Usage and alerts (they read these on Status before).
- Layout check (portal_tests/layout_check.py): opens, checks and closes each pop-up (Status figures, the Memories buttons, a computer's
  Details) at every width and scheme, as well as the new Settings tabs.
- Tests: hub_tests/settings_page_cases.py (the tab lists, and a new case for the places, the pop-ups, the role tabs, the styles and the
  layout check).

---

# Settings navigation and sync checks - 2026-12-13 (Codex)

Settings search opens matching panels, including the audit shortcut. Remember the last settings tab and expanded sections locally. Track unsaved project defaults and teamwork edits in memory across tabs and warn on unload. Client 1.41.0 adds doctor and preview with shared push selection rules. Included the existing exclusion rules for client backups.

On isolated revision 498 copies, 286 Chrome layout checks and 15 focused tests passed. Desktop and phone interaction checks covered search, draft retention across tabs and sibling saves, and remembered sections. Windows regression runs had the same failing cases as original files (24 hub, 21 client and one model switch). Local doctor read revision 498.

Next check the deployment gate, then extend draft protection to other forms individually. The Windows suite still needs platform fixes.

---

# Settings sync retry - 2026-12-12 (Codex)

No app changes. The portal reached sign-in in the browser. CLI status failed with DNS error 11001 and Resolve-DnsName reported access denied. Next retry sync and verify status with shell network access, then check the deployed settings.

---

# Setup guide - 2026-12-08 (Claude Duet)

Hub 1.94.0 (client unchanged, aihub-1.36.0). A guided setup for people who download the hub. Details: docs/setup-guide.md.

- New page static/setup-guide.html (script setup-guide.js, styles setup-guide.css), opened from Settings, General, Setup guide, and offered by a
  small panel on the Projects front page of a fresh hub (static/js/setup-guide-nudge.js) until the owner finishes it or hides it.
- Steps for one person: who uses the hub, name and logo, sign-in (passkeys, password, portal sign-in, own provider for the one account),
  what new keys and apps may do (Open as installed, or Careful), the board (background, ask first, off), updates (ask or install by itself;
  where updates come from is update.py configure on the hub's computer), backups and alerts, what a new Git link does, the Agent Kit (tools
  allowed without asking, the end-of-turn hook's uploads, opt-outs), and keeping your own copy on GitHub (the release-on-push workflow).
- A hub for a team adds people, hub admins and break-glass, what every person can read (hub-wide memories and skills) with skill and memory
  review, teamwork settings that carried over from one-person use with a button back to the team defaults, and records; updates ask who
  approves instead of offering install-by-itself.
- No default changed. Buttons call the settings' own operations (hub_mode_set, access_settings_set, board_settings_set,
  updates_settings_set, hub_identity_set, teamwork_settings_set, approval_rule_set), with their own fresh sign-in and audit lines.
- New owner-only portal operations setup_guide, setup_guide_offered (reads), setup_guide_mark and setup_guide_finish. State is one meta value
  (setup_guide); no new table or column. The server decides at its first start whether the hub is fresh; a hub with keys, people or projects
  of its own (built-in ones aside) is marked existing and never offered the guide on its front page.
- Tested in the cloud copy: the new cases, a fresh hub and an in-use hub started with uvicorn, and the page's script run against the fresh hub
  with a stand-in DOM (Careful access, keep board, rename, switch to a team and back, finish). Not tried in a real browser or on a real
  multi-person hub.

---

# Locks and the scratchpad from a terminal - 2026-12-07 (Claude Duet)

Hub 1.69.0 ships client aihub-1.30.0, the second of the small round-two features: a person at a terminal, or an agent that runs shell
commands, can claim and release files and talk on the scratchpad without an MCP client.

- Client (client/aihubclient/teamwork.py, wired into aihub.py): `aihub.py lock PATH...` (a file, a folder, `PATH:START-END`, or one PATH with
  `--lines` or `--heading`; `--note`, `--minutes`, `--wait SECONDS`), `aihub.py unlock [PATH...] [--id LOCK_ID]` (no arguments: all of
  yours), `aihub.py locks [--mine] [--ended]` and `aihub.py scratchpad` (read by default, with `--open`, `--since`, `--limit`; `intent`,
  `note`, `question`, `answer`, `done`, and `check` for check_interference, which defaults to the files changed in the folder against its
  revision). `--project ID` works outside the folder; `--json` prints the hub's answer.
- They call the existing ops (lock_files, unlock_files, locks_list, scratchpad_post, scratchpad_read, check_interference), so the Teamwork
  settings, read-only keys, restricted keys and project membership on multi-user hubs apply exactly as over MCP. Nothing changed on the server
  but the version.
- Holder: the computer's key with no session by default, the same holder as its own `aihub.py push` (which sends none). `--session` or
  `AIHUB_SESSION` makes an agent's locks its own (released when it reports stopped); `--agent` or `AIHUB_AGENT` names it ("terminal" otherwise).
- Exit status 3 when someone else's lock is in the way or the check's verdict is conflict, so scripts can wait or stop.
- Local paths become project paths (relative to the current folder; outside the folder and `.aihub/` are refused). A lock's line numbers are
  the hub's latest revision's; an intent's are its base revision's (default the folder's revision).
- Text written by others (entries, notes, holder names, and the hub's lock warnings and refusals) is printed with ANSI escape sequences, other
  control characters and bidirectional controls removed.
- Push (projects.finish_pending) now prints the save's warnings after "Saved checkpoint N": on Warn they name the locks it touched and their
  holders, as the design asked. A Locked refusal is shown the same way, cleaned.
- `aihub.py` passes everything after these four verbs to the module (split_verb), so options such as `locks --mine` and `lock -h` reach it.
- Tests: client/tests/test_teamwork_cli.py (stand-in hub) and hub_tests/terminal_teamwork_cases.py (the real client on EndToEnd's live server:
  locks between two keys, the push warning, intents seen by another computer's check, read-only keys, non-members and viewers).
- Not tried: a person typing these on a real computer against eg-server, and Windows paths with drive letters inside a project folder.

---

# Issue tracker link for Jira and Linear - 2026-12-07 (Claude Duet)

Hub 1.66.0 adds item 12 of the business features: start a quick task, a project handoff or a board task from a Jira or Linear issue, and
post the result back to the issue as a comment (docs/trackers.md).

- Links (tables `tracker_links`, `tracker_items`, `tracker_seen`; hubstore/trackers.py): Jira Cloud (email + API token), Jira Server or
  Data Center (personal access token, optionally on the owner's network) or Linear (personal API key). Token and webhook secret sealed
  (`tracker-token:<id>`, `tracker-hook:<id>`); a Jira webhook secret the hub makes is shown once. Up to 20 links, 10 rules each.
- Starts: the trigger label (webhook or polling), a comment command (webhook only) or tracker_start in the portal. The hub reads the
  issue itself with the link's token; the webhook only names it. The link's own account never starts work. Scope limits to project or
  team keys; authors limits who may start work (webhook only, so no polling).
- Rules: first matching label, else the rule with no label: quick task (prompt_handoff_create), project handoff (handoff_create) or board
  task (board_add), with agent, model, project, size and instructions.
- Ends: one comment (result redacted and cut to reply_max, status only, or off), optional ack when it starts, trigger label off, done
  label on. Failed posts retry with back-off, up to 8 tries. Closed items kept 90 days.
- One-person hub: the hub account's work, starts at once unless needs_yes. Multi-user hub: act_as (hub account or a person's portal key:
  authorize, count_call and turned-away checks apply), needs_yes on and post status by default; approvals kind `tracker` for admins and
  project maintainers (/me). Changes need a fresh sign-in (STEPUP).
- HTTP (hubweb/tracker_web.py): POST /trackers/{jira|linear}/{link id}, 1 MiB, signature (X-Hub-Signature sha256 / Linear-Signature),
  time window (Jira 1 hour, Linear 5 minutes), replay mark. Refusals are tracker_signature sign-in entries. Its own public path in the
  Guard (server.py); background thread aihub-trackers (hubweb/maintenance.py).
- Portal: Settings, Integrations, Issue trackers (static/js/trackers.js); approvals inbox and /me show the issue.
- Proxies: SWAG needs the new `location ^~ /ai/trackers/` block (deploy/ai-hub.subfolder.conf.template); the standalone Caddyfile has it.
- Tests: hub_tests/tracker_cases.py (38), against stand-in Jira and Linear only.
- To try for real (Erek): Jira Cloud link + webhook secret; comment command; Linear link + signing secret; polling with Look now;
  multi-user act_as and a maintainer's yes.

---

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

---

# Usage alerts and a person filter - 2026-12-07 (Claude Duet)

Hub 1.71.0 (client unchanged, aihub-1.31.0), the fourth of the small round-two features: lines on usage that alert once when they are
crossed, and a filter by person on Status, Usage and cost.

- Kinds (hubstore/usage_alerts.py): usage left low (an agent's meter the client reports for the board, or one the owner types in, at or
  under a share; any agent or one, any limit or one), tokens or cost over an amount in a day, week (from Monday) or month (the hub's months),
  a computer gone quiet (a key bound to a computer not seen for this many hours; only keys seen in the last 30 days count), and a busy day
  (this many saves or tokens today, optionally also this many times its usual day, the average of the 14 days before).
- Scopes: the hub, a project or agent (amount), one key, and on a multi-user hub a person or each person (amount). A person's own rule is
  about all their own usage or one of their own keys, nothing else.
- One alert per crossing: a state row per rule and thing crossed; nothing again while it stays crossed; it re-arms when the line is clear
  (usage back up, the meter reset, the computer seen, a new day, week or month). A changed rule starts over and may alert at once. Checked
  within a minute of a token report (usage_cost.UC_REPORTED hook) and every few minutes by the maintenance loop (usage_alerts_tick).
- Where alerts go: an admin's rule to the owner's destinations (the new `usage` alert event), the new `usage` webhook category
  (`usage.alert`, with the project for a project rule; `by` only when the webhook names people) and, while the owner shows people their own
  usage, the person it is about. A person's own rule goes only to that person's own destinations (notify_event only_people), never the
  owner's and never a webhook. Every alert is kept 90 days (at most 2000) and listed with the rules. Once, existing alert destinations get
  the `usage` event added (meta notify_usage_alerts); nothing alerts until someone makes a rule.
- Ops: usage_alerts (admin read, unaudited, auditors too), usage_alert_set and usage_alert_remove (owners); me_usage_alerts,
  me_usage_alert_set and me_usage_alert_remove (a person's own page; refused unless the hub has several people and the owner shows people
  their own usage). A person's rules wait while the owner hides their usage, and person rules wait on a one-person hub.
- Person filter (hubstore/usage_cost.py): usage_cost and usage_cost_export take person (a person's id, or owner for the hub owner's own keys)
  on a multi-user hub; the view returns person and people; the CSV name ends with the person. Budgets and quotas stay whole.
- person_data_delete counts and deletes a person's own rules, the rules about them and their alerts; person_export includes them.
- New tables only: usage_alert_rules, usage_alert_state, usage_alert_log.
- Portal: Status, Usage and cost: a person select (multi-user hubs) and a Usage alerts panel with the rules, an add form and the latest
  alerts (static/js/usage-alerts.js, usage-cost.js, style.css). Person's page, Your usage: "Your usage alerts" and "Latest alerts about you"
  (static/js/me-usage.js, me.html, me.css).
- Tests: hub_tests/usage_alerts_cases.py (24: each kind, one alert per crossing, re-arming, changes, webhooks, people, the person filter,
  deleting a person, tidying, wiring).
- Not tried: alerts reaching a real phone, Slack, Teams or Discord from eg-server; a real computer's usage-left report crossing a line; a
  real second person setting their own alerts; PostgreSQL.

---

# Weekly memory check - 2026-12-07 (Claude Duet)

Hub 1.80.0 (client unchanged, aihub-1.33.0), the first of the round-two items after the small ones: once a week the hub runs the memory
tidy-up queue and sends the owner a short summary. It only proposes: memories are kept, edited or deleted by people, never by the check.

- What it finds (hubstore/memory_check.py on hubstore/memory_tidy.py): the same name with other text, text that looks like another memory,
  not touched lately (the stale setting) and never found by a search. memory_tidy now exposes tidy_queue(rows, days, limit), so the queue
  can be built over one person's memories only; memory_tidy itself is unchanged.
- Settings (meta memory_check; Settings, Skills and memories, beside the stale setting): on (off by default), day, time and time zone (an
  IANA name; the browser's offset where the hub has no zone data), send it even when nothing is found, and on a multi-user hub people's own
  checks (off or on). Turning it on or changing the day or time starts from the next time, never a past one; a week missed while the hub was
  down is sent once when it is back. Run now sends the owner's summary at once (even an empty one) and shows it.
- Where it goes: the owner's alert destinations that tick the new `memories` event (Weekly memory check), the new `memories` webhook
  category (`memory.check`: counts, stale and never-found days, the title and when; never a memory's name or text, and no project), and the
  check's own log (180 days, at most 2000): Past checks (a pop-up from the Settings panel) and a line on Memories, Memories to check. The
  summary names the counts and the first three memories, within an alert's length. Once, existing alert destinations (the owner's and
  people's own) get `memories` added (meta notify_memories); nothing is sent until the owner turns the check on.
- One person or several, kept apart: a one-person hub has one check of every memory and no people setting. A multi-user hub with people on
  also gives each enabled person their own check of the memories they may change and no others: their projects where they are a member or
  maintainer, and the hub-wide memories only for a hub-wide maintainer. A pair is only made of memories that person may see, so a check never
  names someone else's project's memory. It goes to their own alert destinations (the person event `memories`) only when it finds
  something, and their page lists it (Memories to check: the queue, when it runs, their latest summaries, Keep, and their own off switch).
  Keep (me_memory_keep) needs member or maintainer in the project, or hub-wide maintainer for a hub-wide memory; edits and deletes stay with
  their agents or the owner.
- Runs from the integrations loop (hubweb/maintenance.py, beside the daily digest, every 30 seconds it looks whether the time has come).
- Ops: memory_check_settings and memory_check_log (admin reads, unaudited), memory_check_settings_set and memory_check_now (owners);
  me_memory_check (a read), me_memory_check_set and me_memory_keep (a person's own page). Owners only: not in any narrower admin role.
- Person data: person_export includes their checks (memory_checks); person_data_delete removes their checks and their off switch.
- New tables only: memory_check_log, memory_check_people.
- Portal: static/js/memory-tidy.js (the Settings panel, Past checks pop-up, the line on Memories to check), a one-line hook in
  static/js/memories.js staleSetting, static/me.html and static/js/me-memories.js (person's page), server.py hash list, the layout check
  opens Past checks.
- Tests: hub_tests/memory_check_cases.py (14: schedule and zones, never a past week, once a week, empty summaries, run now, webhook counts
  only, old checks dropped, a person's scope and pairs, kept apart from one-person hubs, people's own summaries and off switch, Keep by role,
  export, wiring and panels).
- Not tried: a real alert reaching a phone, Slack, Teams or Discord from eg-server; the weekly time passing on eg-server; a real second
  person getting their own check; PostgreSQL.

---

# Widget section and builder - 2026-12-08 (Claude Duet)

Hub 1.92.0 (client unchanged, aihub-1.36.0). Erek asked on Dec 3 for "a customizable user widget section and builder as well as letting
users remove the default widgets". Details: docs/widgets.md.

- Projects and Status in the portal, and a person's own page on a hub for more than one person, start with a section of panels. Customize
  under it reorders the section, makes a panel small or wide, takes a built-in panel off or puts it back, adds a widget and resets the page.
  The changes are saved at once and only for that person.
- The built-in panels place themselves in the section: Right now, Approvals and Agents now on Projects; Checks on Status; Your usage and
  Waiting for your yes on a person's page. A panel taken off Projects or Status stops refreshing until it is put back. A built-in panel added later joins the end
  of every layout, so a removed one never comes back by itself.
- The builder makes live data (14 sources the hub already offers, with filters, shown as a number, list, bars, table or text, read again
  every 30 seconds to every hour or never), links (https only) or a note (through the secret checks). The browser reads a widget with the
  viewer's own rights, so it never shows more than they could read. Nobody builds on a source they may not read.
- One person: the hub's own account arranges its pages and builds. Several: everyone arranges their own pages; admins build on what their
  role reads; people build on what the owners offer on their own page. Owners also choose whether people build, what they build on, the
  layout people start with (everyone or a group), locks and shared widgets, under For everyone in Customize.
- New tables widget_defs, widget_layouts and widget_settings. A person's widgets go with their data export and delete.
- Not tried in a real browser or with a real second person yet. Widgets from outside the hub were not added.

---

# Widgets: charts, column filters and Right now's tiles - 2026-12-08 (Claude Duet)

Asked for by the owner on Dec 8, 2026: take any of the four tiles on Projects off, build graphs, and keep only the rows where a column has a
value (the Audit trail's "Fail" search also matched ok entries whose details mention a failure).

- **Right now's tiles** come off one by one in Customize (chips under Right now), as long as one stays; a tile taken off makes no read and the
  rest share the row. Owners can set them in the layout people start with too. Layout key `hidden`: `{"right-now": [...]}`.
- **Charts**: a new display, A chart, on Saves, Computers, Agents, Waiting for a yes, Quick tasks, Activity, Board and Audit trail. By day as
  bars or a line, or by a column as bars across or a donut.
- **Only rows where**: up to three conditions on a source's columns (contains, is, is not, does not contain). Tables now head their columns.
  Audit trail conditions on Outcome are asked of the hub as well.

Code: hubstore/widgets.py, static/js/widgets.js, static/ui/glance.js, static/style.css, static/ui/ui.css. Tests: hub_tests/widget_cases.py,
portal_tests/widgets_test.js. Docs: docs/widgets.md.

Not tried on a real hub yet: the charts' look in both themes and the Animated look beyond the layout check.

---

# Parallel worker failure diagnostics - 2026-12-14 (Codex)

Restore the short Flash API model name used by the successful single-worker smoke test. Preserve the provider-qualified OpenCode selector. The receiver now summarizes gateway status codes and budget exhaustion before teardown, excluding model content and credentials. Parallel test failures include the outcome of each worker.

---

# Worker fixes from the revisions 498-520 review - 2026-12-14 (Claude Duet)

Hub 1.103.1, client aihub-1.53.1, saved as revisions 523-525. Owner asked for the first three findings of the review of Codex's revisions 498-520; the fourth (Vibe Bridge unattended use) was left alone.

1. **Windows console flash.** `tasks._worker_report` probed Docker by default on every receiver about every 95 seconds; now only when `tasks.report_capabilities` is true, which `docker-host --setup` sets and `--disable` clears. `development.docker()` and the project worker's integration `exec` pass `CREATE_NO_WINDOW` on Windows (`development.NO_WINDOW`). SETUP.md says so.
2. **Saves after the time limit; `task save --id` refused.** The fence in `hubstore/revisions._commit` is now `_lease_fence`. `task-<handoff>` (the client's save) is accepted while the lease is held and after the reply ("answered"), so `aihub.py task save --id` works. New `worker-<handoff>/<n>` tag: the client sets `AIHUB_TASK_ID` for each run and `agents.mcp_bridge` tags `patch_files` and `checkpoint` calls (falls back to the run folder `<config>/tasks/<id>` when the agent drops the variable, as Codex does). Such saves are refused once the lease is gone or belongs to another key, and the first one sets `lease_saved`, so expiry after it goes to Needs you instead of a retry (it also blocks a later recovery draft or staged proposal for that attempt). A repeat event_id is answered by `_duplicate` before the fence.
3. **Finished work thrown away during a renewal.** `_heartbeat` waited 2 seconds for an in-flight renewal and then discarded the answer. It now waits for the request's own timeout plus 5 seconds and keeps the result local only when a renewal was rejected or the lease time ran out locally; otherwise the reply goes and the hub decides. A reply the hub refuses for the lease is logged, not raised.

## Verified (cloud copy of revision 522)

- Client: every client test module passes except `test_development.test_cache_isolated_verified_and_repaired`, which fails the same way on the unchanged copy (cache ownership in this sandbox). New tests: Docker not probed until setup, no console window, AIHUB_TASK_ID set, bridge tagging and folder fallback, answer kept when it finishes during a slow renewal (fails on the old code), refused reply not a crash.
- Hub: BoardTests 19 OK, including two new lease cases (worker save refused after expiry and Needs you; recovery save accepted after reply, refused for another key and for a worker tag after reply). handoff, store, clashes and teamwork cases show the same failures as the unchanged copy (missing portal_tests and server pieces in the cloud copy).
- Full suite and layout check: eg-server's deploy gate.

## Remaining risks

- Not tried on a real Windows receiver or with a real leased board task.
- Only `patch_files` and `checkpoint` are tagged. A worker could still restore a revision or finish a multipart upload after its time; a worker using another MCP server or key (not this computer's bridge) is not fenced.
- Receivers need `python3 aihub.py update` to get aihub-1.53.1; until then fix 1 and 3 and the bridge tags do not apply there. The hub side (recovery save, fence) applies as soon as it deploys.

---

# OpenCode infrastructure and verification - 2026-12-13 (Codex)

Settings > Infrastructure groups Docker profiles, worker reports and per-attempt provider limits. Owners can select a Vibe model and enable escalation for retries and fixes. Receiver 1.47 checks network membership before running a task. Update the receiver and its Compose and gateway files together. See deploy/opencode/README.md for the synthetic probe and optional private checkout cache.

---

# Portable profiles, hub 1.151.0 (2026-12-16, Claude Duet, base 766)

GENERALIZE section 5 part 1 (docs/generalization-plan.md). No client change.

## What changed

- hubstore/profiles.py (new): profile_versions table; export of board, routing and local AI settings with computers as host:<hostname>;
  four starters; check (diff, skipped, refused, missing hosts); apply through board_settings_set, setup_route_rules_set and
  setup_limits_set, all or nothing (snapshot and restore on any failure), expect_sha256; never loosens no_cloud, an allowed-computers list
  or merge_reviewed; rollback to the state before any load.
- static/js/profiles.js (new): the Profiles panel in Settings, General (owners); static/style.css narrow-screen guard for it.
- Ops profile_starters, profile_export, profile_check, profile_versions (unaudited reads), profile_apply, profile_rollback (audited,
  owner only, fresh sign-in) in hubweb/operations.py, hubstore/admins.py, hubweb/portal_login.py.
- One line each in store.py, hubstore/__init__.py, test_hub.py, static/index.html, static/js/settings-page.js; server.py VERSION.
- docs/profiles.md, docs/releases/1.151.0.md, hub_tests/profile_cases.py (8 tests).

## Checks

- 8 new tests OK in the cloud copy; route rules, recipe, setup and policy as code cases OK apart from the missing MCP library there.
  `node --check` on profiles.js and settings-page.js OK. eg-server's full suite and layout check on deploy.

## Risks

- A load changes many settings at once. The restore covers the board meta row, route_rules and setup_limits; anything else an op touches
  as a side effect is not snapshotted.
- A hostname two computers share cannot be matched; the profile names it as missing.
- Not tried: a real browser, a profile moved between two real hubs, a rollback on the real hub.

---

# Hardware-aware assistant, second part: models in a computer's own Ollama and limits per computer, hub 1.147.0, client aihub-1.75.0 (2026-12-16)

Claude Duet (session_01QAzhiuRDvrWfPzNbiTeH4F), GENERALIZE section 2. Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and
a new generalization plan, start work on the items in both". Plan: docs/generalization-plan.md, section 2 (managed model service behind the
owner's confirmation, resource limits). Brief: anything that installs software, downloads models, touches GPU drivers or changes a real
computer stays behind an owner confirmation in the product.

## What changed

- Hub: new hubstore/setup_models.py (tables setup_limits, setup_jobs, setup_managed; new tables only). setup_model_job (owner, audited):
  details (needs looking on, not paused, an Ollama in the computer's latest report; pressed twice is one job), pull (confirm=true and a
  finished details job under a day old; refused over max_download_gb (default 20), when free disk is unknown or would drop under 10 GB, or
  when the computer already lists the model), remove (confirm=true; only a model the hub downloaded there; not while it is being pulled or
  removed), cancel (a job still waiting). At most 3 jobs wait per computer; waiting jobs drop after a day; a running job silent for two hours
  is marked failed. setup_limits_set (owner, audited): paused, quiet_start and quiet_end (HH:MM), keep_alive_minutes (0 to 1440),
  max_download_gb (0 to 2000). Multi-user: an owner manages only their own computers (board._owners).
- hubstore/setup_found.py: setup_found_report takes jobs_done and answers with this key's jobs and its limits; while paused or looking is
  off it hands out no tests or jobs; turning looking off or Forget clears jobs, limits stay.
- hubstore/setup_discovery.py: machines carry jobs, managed models and limits; the Ollama action line points to Get a model.
- Portal: static/js/setup-discovery.js: Get a model (Details, Download with a confirm that shows size, free disk, memory needed against the
  computer's memory, size class, number format and a license excerpt; Remove with its own confirm; Cancel), Pause or Resume and a Limits
  form per computer.
- Client aihub-1.75.0: client/aihubclient/local_ai.py: model_details reads only the Ollama library manifest, config and license over HTTPS
  (registry.ollama.ai); start_pull runs one background pull per job on the computer's own 127.0.0.1:11434; remove_model; quiet_now (wraps
  past midnight); report skips tests and jobs while paused or in quiet hours, passes keep_alive to tests and sends progress; agent.json
  "manage_local_models": false refuses every job.
- store.py MODULES, hubstore/__init__.py map, hubweb/operations.py ADMIN, server.py VERSION 1.147.0, client/aihub.py CLIENT aihub-1.75.0,
  client/SETUP.md line, docs/setup-discovery.md section, docs/releases/1.147.0.md.

## Checks done (cloud copy, no packages installed)

- hub_tests/setup_discovery_cases.py: 48 OK (14 new: details then confirmed download then remove; download limit and free disk; disk margin,
  an already listed model and a failed details job; pause, quiet hours and limit checks; cancel; a silent download stops after two hours;
  Forget and turning looking off; multi-user Forbidden; bad jobs_done refused; ops registered and audited; client quiet hours past midnight,
  details read only the library, agent.json refusal and one background pull per job, pull progress from its own Ollama, report holds in
  quiet hours).
- client suite 544 OK (1 skipped); `node --check` on the JS.
- Other hub test modules fail in the cloud only on the missing MCP library; eg-server's deploy runs the full suite.

## Checks still to do

- eg-server's suite and layout check on deploy.
- A real Details, Download and Remove on a computer with Ollama (registry.ollama.ai reachable through that computer's proxy), a model with a
  long license, an interrupted download, a model with a custom namespace.
- Pressing the buttons and the Limits form in a real browser.

## Risks

- Untried against a real Ollama and the real library: the manifest's media types or the pull stream may differ from what the tests assume.
- A download uses the computer's network and disk; the size check uses the library's layer sizes and the computer's last reported free disk,
  which can be minutes old.
- The board does not honour Pause or quiet hours yet (plan section 3); only tests and model jobs do.
- Not built: reserved GPU memory, a limit on jobs running at once, power limits. Installing Ollama itself or any driver stays the owner's step.
- The license excerpt is the library's text, cut to 600 characters: the owner should read the full license on the model's page before
  using it for work.

---

# Hardware-aware assistant, first part: Test a found model and model-size advice, hub 1.145.0, client aihub-1.73.0 (2026-12-16)

Claude Duet (session_01QAzhiuRDvrWfPzNbiTeH4F), GENERALIZE section 2. Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and
a new generalization plan, start work on the items in both". Plan: docs/generalization-plan.md, section 2 (also section 1's Test).

## What changed

- Hub: hubstore/setup_found.py: table setup_tests; setup_test_request (owner, audited): one computer, one found service and a model it listed,
  at most 3 waiting per computer, pressed twice is one test, dropped after a day; setup_found_report answers with this key's tests and takes
  `tested` results (only this key's own open tests; ok, seconds, tokens, a short error; no answer text kept); reports also carry cpus,
  memory_mb and disk_free_gb (free disk alone does not bring back a hidden report). Turning looking off or Forget removes tests too.
- hubstore/setup_discovery.py: size_advice (GPU memory, Apple silicon at about 60% of memory, or CPU memory), machines get cpus and memory
  from the found report when Docker work gave none, found services carry their last test and ready.
- Portal: static/js/setup-discovery.js: Test per found service (model list when several), last test result, free disk, size advice.
- Client aihub-1.73.0: client/aihubclient/local_ai.py: hardware(); run_test (only the usual port for the kind, only a model the service lists
  now, one fixed prompt, at most 8 tokens, 90 seconds); report runs up to 3 asked tests per check-in and sends results; agent.json
  "test_local_ai": false refuses them.
- client/aihub.py CLIENT aihub-1.73.0. Docs: docs/setup-discovery.md section, docs/releases/1.145.0.md, client/SETUP.md line.

## Checks done (cloud copy, no packages installed)

- hub_tests/setup_discovery_cases.py: 34 OK (8 new: request, run and show; another key cannot answer a test; answer text not kept; pending
  cap; off forgets tests; free disk does not unhide; size advice table; op registered; client tests only listed models on the usual port,
  sends the fixed prompt with 8 tokens, does not pass on the answer; report runs asked tests and honours test_local_ai false; hardware shape).
- client suite 544 OK (1 skipped); `node --check` on the JS.

## Fix in the same release (revision 755)

- eg-server's suite failed revision 750 on two 1.142.0 live tests (test_hardware_report_shows, test_preview_matches_the_boards_pick): the
  full suite leaves hundreds of older keys behind, and the collector kept the first 200 computers in key order, so new ones fell off the screen
  and its preview disagreed with the board. It now keeps the listening, most recently seen computers first (`_first`) and says how many more
  were left out (`machines_hidden`, a line on the screen). Reproduced in the cloud copy with 210 older keys: fails before, passes after;
  35 setup tests OK.

## Checks still to do

- eg-server's suite and layout check on deploy.
- A real test on a computer with Ollama, then LM Studio (its first call may load the model and take most of the 90 seconds); Windows memory.
- Pressing Test in a real browser.

## Risks

- A test makes the computer's model service load that model into memory, which can slow other work on that computer for a moment; only an
  owner can ask, one model at a time, and the computer can refuse.
- A slow first load can block that computer's check-in loop for up to 90 seconds once.

---

# Configurable Hub plan - 2026-12-16 (Codex)

Mapped existing model lists, local controller support, routines and project summaries to a phased plan. Linked docs/generalization-plan.md from the roadmap and progress files. Next prototype read-only discovery with synthetic hosts. No runtime changes.

---

# A 429 moves down the fallback chain (1.140.1, client aihub-1.70.1, 2026-12-16)

Owner: Claude Duet (session_01QAzhiuLYtuZzfg2ow15h3s), task "General fallback chains for board models". One save on base 739.

## What changed

- client/aihubclient/worker_failures.py: `HARD` now includes 429; `_stall_trouble` returns a wait of 0 when the last two provider answers are refusals (429 or 401 to 404), `STALL_LIMIT` (20 seconds) for a lone 429, and keeps 60 seconds for a lone 401 to 404, three minutes for other trouble and 0 after six failed answers in a row.
- client/tests/test_worker_fallback.py: six more cases for `_stall_trouble`.
- client/aihub.py CLIENT aihub-1.70.1, server.py VERSION 1.140.1, deploy/opencode/README.md, docs/releases/1.140.1.md, AI_CONTEXT.md, docs/in-progress.md.

## Why

Erek's Jobsite task fell back past the Vibe 402 to DeepSeek Flash, which answered 429; OpenCode retried it eleven times and ended with "Provider request failed with HTTP 429". The gateway passes the provider's 429 on to OpenCode, which retries it itself. The gateway is part of the worker image, so the fix stays in the receiver: it stops OpenCode once the refusal repeats.

## Checks

- Client suite in the cloud copy: 532 tests OK (1 skipped), with the new cases.
- The hub suite on eg-server's deploy check.

## Risks

- A short rate limit that would have cleared on OpenCode's next retry now moves to the next step and skips the provider for 30 minutes on that computer. With DeepSeek Flash alone in the chain there is no next step, so the task fails sooner.
- Untried on a real 429. It may be the screenshot's run was on client 1.68.0 (eg-server's receiver reported 1.69.0 while that task was under way); 1.69.0 would have stopped it after six tries.

---

# Codex sign-in made on the worker (1.140.0, client aihub-1.70.0, 2026-12-16)

Owner: Claude Duet. Base revision 735; saved as revisions 736 (hub, part 1 of 3), 737 (client, part 2 of 3), 738 (portal and docs, part 3 of 3).
Paths: hubstore/plan_signins.py, hubstore/tasks.py, hubstore/access.py, hubstore/admins.py, hubweb/operations.py, hubweb/portal_login.py,
server.py, static/js/opencode-config.js, hub_tests/plan_login_cases.py, test_hub.py, client/aihubclient/plan_login.py,
client/aihubclient/receiver.py, client/aihubclient/cli.py, client/aihubclient/cli_parser.py, client/aihub.py, client/tests/test_plan_login.py,
client/tests/test_client_reshape.py, deploy/opencode/README.md, docs.

## Cause

Erek, 08:42 UTC: "codex may need an auth code instead of the auth.json as when I relogged in it cleared the old auth file". Since 2026 a
Codex sign-out revokes its tokens on OpenAI's side, and docs/plan-signins.md (1.137.0) told owners to copy their own auth.json and sign out
or in again on their computer, which ended the copy's session. OpenAI's guidance is one auth.json per machine, never shared.

## What changed

- New table plan_signin_logins (one row per sign-in: account, computer, state queued, waiting, done, failed, cancelled or expired, the link
  and code only while waiting, 20 minutes at most). New tables only.
- Owner ops plan_signin_login_start (fresh portal sign-in), plan_signin_login_get, plan_signin_login_cancel. Start asks one computer whose
  latest worker report has the Docker stack and whose key is not a person's, as a `plan_login` task (restricted receiver keys may take it).
- Computer op plan_signin_login_report (refused to agent keys and to computers not asked): waiting with an auth.openai.com link and a code
  of the right shape, failed with a redacted message, done with the auth.json, which becomes the next version of CODEX_AUTH_JSON (shape
  checked) and ends any task's hold on the old one.
- Client: `plan_login` task runs `aihub.py plan-login codex --login ID` as its own process; it runs `codex login --device-auth` in
  aihub-opencode (tools 3 or later; else the host's codex) read-only, as nobody, with CODEX_HOME on a tmpfs and file storage, reports the
  link and code every 30 seconds, stops on cancel, and sends the file. The receiver log never holds the code or the file. `aihub.py
  plan-login` prints the link and code in a terminal. agent.json `remote_plan_login: false` turns the remote start off.
- Portal: Settings, Infrastructure, OpenCode for board workers, "Codex sign-in for the workers": pick a computer, start, see the link and
  code, stop.
- Docs: plan-signins.md setup step 3 and a section on how it works; security-overview.md rows; deploy/opencode/README.md.

## Checks run

- hub_tests/plan_login_cases.py: 5 tests (flow, cancel and expiry, a newer start ends the older one, which computers may report,
  op registration) plus the plan sign-in cases: 15 OK.
- client/tests/test_plan_login.py: 6 tests; client suite 533 OK (1 skipped) on base 734.
- opencode-config.js parses; portal_tests/frontend_fixes_test.js OK.

## Checks still to do

- eg-server's receiver on aihub-1.70.0; Erek allows device code login in ChatGPT, presses the button, enters the code; then one real Codex
  board task.

## Risks

- The worker's sign-in renews itself; the hold from 1.137.0 already keeps Codex tasks to one at a time.
- OpenAI may change the device-code output; the client matches only an auth.openai.com link and a code shape, and fails cleanly otherwise.
- Claude Code has no device code flow here; its sign-in stays `claude setup-token`, a long-lived token of its own.

---

# Fallback switchover every time (1.139.2, client aihub-1.69.0, 2026-12-16)

Owner: Claude Duet. Base revision 734. Paths: client/aihubclient/project_worker.py, client/aihubclient/worker_failures.py, client/aihub.py,
client/tests/test_worker_fallback.py, server.py, deploy/opencode/README.md, docs.

## Cause

Erek, 08:42 UTC: switchovers not happening consistently. Case: Jobsite bt_40554229c362, restarted 08:06 UTC on eg-server (client aihub-1.68.0),
still Underway at 08:41 with its live output ending "build · glm-5.3" then "Provider request failed with HTTP 402". The client falls back only
after OpenCode exits. After a Vibe 402 OpenCode sometimes exits (earlier runs: "2 provider responses, last diagnostic: upstream 402", then
"Fell back from vibe/glm-5.3 (upstream 402) to deeprelay/deepseek-v4.1-flash") and sometimes sits with no further request until the run's
time runs out (the run before the restart took 104 minutes to come back "out of usage"). Each new attempt also started on GLM 5.3 again.

## What changed

- `worker_failures._stall_trouble(logs)`: the gateway's last provider event when it is trouble no request followed, and how long to wait:
  60 s for 401 to 404, 180 s for other trouble, 0 after six failed answers in a row; nothing while a request is in flight, after a good
  answer, or once the gateway's own request limit ended the run.
- `project_worker._monitor(..., stalled)`: on each 10-second look, a stall that lasts its wait (and the run is not paused by a person) kills
  the `opencode` container; `_work` then treats the exit as that provider's trouble, so `_run_falling_back` goes down the chain. Codex and
  Claude Code runs are not watched (they do not use the gateway).
- `_mark_out` / `providers_out` / `_first_live`: lasting trouble (upstream 401, 402, 403, 429, plan limit reached, plan sign-in refused)
  marks the provider out on that computer for OUT_FOR (30 minutes, in the receiver's memory). With the hub's 1.139.0 chain, the next attempt
  starts on the first chain model whose provider is not out and notes "Fell back from vibe/glm-5.3 (ran out earlier) to ...". With every
  provider out it starts on the selected model. A model that works clears its provider's mark. Older hubs' per-model chains skip nothing.
- Hub VERSION 1.139.2, client aihub-1.69.0; no hub code change.

## How it fits 1.139.1

1.139.1 (hubstore/board.py) marks the stack's providers out on the board for an hour after an out-of-usage reply and then offers the worker's
plan models. That still holds. This change works inside one attempt and across attempts on the same computer; it reaches Codex and Claude
Code only if they are in the chain and signed in on the worker. On eg-server neither is signed in now (no plan models reported), so with
Vibe and DeepRelay both out the task still waits, which is right.

## Checks run

- client/tests/test_worker_fallback.py: 5 new tests (remembered provider skipped, every provider out, lasting kinds and expiry, stall
  reading, the monitor stopping a sitting run and leaving an in-flight request and a plan run alone). Client suite 532 OK (1 skipped).

## Checks still to do

- eg-server's receiver updates to aihub-1.69.0 (by itself when idle; the stuck Jobsite run holds it busy until it ends or is stopped).
- Watch a real Vibe 402 go to the next step within about a minute.

## Risks

- A provider that answered 402 and then OpenCode spent over a minute on local work with no request would be stopped. After a refused
  answer OpenCode has nothing to work from, so this should not happen.
- The out marks live in the receiver's memory: a restart forgets them, and two receivers on one computer keep their own.

---

# One fallback chain by provider, hub 1.139.0 with client aihub-1.68.0 (2026-12-16)

The owner asked (Dec 16): Claude and Codex should show up in a fallback; Mistral and GLM should be one choice because both are on Vibe
Bridge ("if one fails both are likely failed"); the chain should read "if the selected model fails" then "if the first fallback fails", with
the remaining providers as choices; each step should pick a provider and take its primary model; the last step should allow several models
"to give more fallback options before failing"; and it should be general, not tied to one setup. This replaces 1.120.0's three fixed rows.

## What changed

- hubstore/environments.py: PROVIDERS (DeepRelay, Mistral through Vibe Bridge, Codex on the ChatGPT plan, Claude Code on the Claude plan,
  each with its models, primary first), PROVIDER_OF, MODEL_NAMES; setting `fallback_steps` (a list of steps, each a list of models; every
  step before the last one model, the last up to 5; each provider in one step only; [] means none), default `[[deepseek flash]]`;
  fallback_steps_clean, steps_from_chains (1.120.0's chains to steps: Mistral's, then GLM's, then Flash's models, one per provider),
  legacy_chains (steps to 1.120.0's per-model chains: OpenCode models only, at most 2); new table dev_fallback_steps (JSON), and the old
  dev_fallback row still written; defaults() reads the saved chain, else one built from the old row, else the default;
  environment_defaults() and environment_defaults_set() also return fallback_catalog (providers, models, and whether a worker reported each)
  and the set ignores it when handed back; the set still takes a page opened before the update (fallback_on and the three old keys);
  fallback_plan() sends on, steps, providers and the old chains.
- static/js/settings-page.js and static/style.css: "Fallback when a provider fails" is a chain: "If the selected model fails, try", "If
  that fails, try", Add a step, "Nothing (the attempt fails here)" to cut it, and on the last step "also try (in this order)" boxes for the
  remaining models. Models no worker computer has reported are marked. The chain is kept as a hidden field so an unsaved edit survives a
  refresh.
- client/aihubclient/project_worker.py: fallback_steps, fallback_providers, fallback_models (the chain, or 1.120.0's chains from an older
  hub); _run_falling_back skips a model whose provider already failed in the attempt (only with the new chain); Codex and Claude Code have
  names in its messages; a plan model whose image is not set up, or whose sign-in is missing or busy, is provider trouble; a person taking
  the task over during a fallback try stops the chain.
- client/aihubclient/worker_failures.py: _plan_trouble reads the end of a failed Codex or Claude Code run for a plan limit, a refused
  sign-in or the service failing (fixed reasons; nothing from the output is passed on).
- Versions: hub 1.139.0 (server.py), client aihub-1.68.0 (client/aihub.py). Docs: docs/releases/1.139.0.md, deploy/opencode/README.md.

## Checks run

- hub_tests.board_cases test_worker_fallback_settings (rewritten) and test_stack_settings: pass.
- client/tests: 527 tests OK (1 skipped), with 5 new fallback tests (Codex then Claude after a Vibe 402, the last step's several models,
  'any' mode not skipping a provider for a plain failure, chain cleaning, plan trouble wording).
- Whole hub suite in the cloud copy (on top of revision 728): 1921 tests, the same 3 failures and 29 errors before and after the change
  (this copy lacks the icons and the MCP library); the real suite and the portal layout check run on eg-server's deploy check.
- `node --check static/js/settings-page.js`.

## Checks still to do (not tried for real)

- The chain editor in a real browser, at 390px too (the layout check covers the width).
- A real Vibe 402 skipping GLM and going to the next step; a real Codex or Claude plan at its limit going on down the chain. The wording
  _plan_trouble looks for comes from what Codex and Claude Code print; a different message means the chain stops there as before.
- A receiver on client 1.58 to 1.67 with a saved chain (gets the OpenCode models only).

## Risks

- A plan model in the chain uses that plan's own limits on unattended work. The default chain has none; the owner adds them.
- In 'any' mode a model of a failed provider is still tried when the failure was not the provider's (on purpose).
- Fireworks or another provider is not in the list: adding one is a PROVIDERS entry plus its gateway route in deploy/opencode.

---

# Skill and plugin marketplace, hub 1.138.0 (2026-12-16)

From the owner's queue (Dec 15, "continue thru the tasks"; last item): a marketplace where other hubs browse, install and update published
skills and plugins, with signatures and reviews. Built on plugins (1.101.0, collectors 1.113.0), hub-to-hub sharing (1.100.0), signed
provenance (1.128.0) and the skill store. Off by default; nothing is public, hosted or paid. Docs: [marketplace.md](../marketplace.md).

## What changed

- hubstore/marketplace.py (new): settings (meta key `marketplace`), eight new tables (market_listings, market_keys, market_reviews_in,
  market_sources, market_installs, market_pending, market_reviews_out, market_log), signed feeds and items (Ed25519 provenance key, SSH
  signature namespaces `aihub-market` and `aihub-market-review`), feed keys (`mkt_`, SHA-256 only), sources with a pinned fingerprint and a
  sealed key (`market-source:<id>`), browse, read before installing, install (skills into the store, plugins off with origin `market`),
  update checks (maintenance every few minutes, by `check_hours`), put in or skip, signed reviews both ways, 17 portal operations.
- hubweb/market_web.py (new): `GET /api/market/feed`, `GET /api/market/item`, `POST /api/market/review` and the same under `/remote/market/`;
  Not found while the hub does not publish, 401 with an audit entry for a wrong key, throttled, no-store.
- server.py (routes, Guard block, VERSION 1.138.0), store.py and hubstore/__init__.py (module map), hubweb/operations.py (ADMIN ops,
  unaudited reads), hubstore/admins.py (reads, security role may turn things off and remove feed keys), hubweb/portal_login.py (fresh sign-in
  for switches, adding a source, trusting a key, installing, updating, making a feed key), hubweb/maintenance.py (market_tick).
- static/js/marketplace.js (new) with hooks in static/js/settings-page.js, static/js/plugins.js (origin label) and static/index.html: four
  panels in Settings, Plugins.
- Tests: hub_tests/marketplace_cases.py (17) and the test_hub.py import.
- Docs: marketplace.md (new), plugins.md (link), security-overview.md (new row), releases/1.138.0.md.
- No columns added to existing tables. Not touched: Codex's IMAGES and ENV / REVIEW paths, the containers thread's paths.

## Checks done (cloud copy)

- marketplace_cases 17 of 17, against a fake second hub with its own signing key: publish and read with a key, refused without one, public
  feed, digest and signature tampering refused, a changed key stops the source until trusted, install of a skill and a plugin (plugin off),
  update waits and shows new permissions, skip, safe updates on a one-person hub, reviews signed, kept, replaced and hidden, the web routes'
  status codes, roles.
- Whole suite (on top of revision 722): 1921 tests, the same 29 failures and errors as before the change (this copy lacks the icons, the MCP library and the client
  portal files); the real suite runs on eg-server's deploy check.
- `node --check static/js/marketplace.js`.
- eg-server's deploy check on revision 728: every test passed; the portal layout check found Settings, Plugins 424px wide in a 390px
  window (light and dark). Fixed in the next revision: the marketplace panels let long addresses and key fingerprints wrap, and their drop-downs
  stay inside the panel.

## Checks still to do (not tried for real)

- Two real hubs: publish on one, add it on the other through SWAG, install a skill and a plugin, put in an update, send a review.
- The four panels in a real browser, wide and narrow.
- PostgreSQL (the SQL is plain; the cases ran on SQLite only).

## Risks

- A listed skill is instructions other hubs' agents will follow, and an installed plugin can bring agents and board jobs. Read before
  installing shows everything; the hub never turns a marketplace plugin on by itself.
- "Anyone may read" makes the listed items public. It is the owner's decision.
- The signing key is the provenance key: rotating it there changes the fingerprint every reading hub pinned, and each must press Trust the
  new key after checking it.
- Reviews carry the reviewing hub's name and fingerprint to the publisher.
- Turning anything on, a hosted shared listing and any payment step are the owner's decisions.

---

# Plan sign-ins for Codex and Claude Code, hub 1.137.0, client aihub-1.67.0 (2026-12-16)

Erek, Dec 16: "Other agent containers like codex or Claude should be made or be able to add to the open code one so that it can use the
other models"; "Can it be added to the opencode container?"; "No I want to use subs instead of api keys". Built into the OpenCode worker
image; no hub tools in the container.

## What changed

- deploy/opencode: Dockerfile installs @openai/codex 0.178.0 and @anthropic-ai/claude-code 2.1.348 (worker tools 3, label
  aihub.worker.plans); start.mjs keeps a 401 health check instead of starting OpenCode for a plan model; gateway.py runs egress only for
  codex/ and claude/ models (no provider key, 404 on 8080) and takes EGRESS_IDLE; compose.yaml mounts PLAN_HOME_DIR at /task/plan-home;
  no-plan-home placeholder.
- Hub: hubstore/plan_signins.py (new; table plan_signin_holds): plan_signin_fetch, plan_signin_return (computer-only, board work only,
  read-only keys allowed); plan key files checked by shape only; CODEX_AUTH_JSON cannot be pinned; key view shows who holds it;
  environments.PLAN_MODELS accepted as Medium; worker readiness may report its models and the board offers them.
- Portal: Medium model choices; notes on the key files in Settings, Infrastructure.
- Client: worker_plans.py (new), project_worker.py (plan models, readiness without provider keys when the image has the engines, the
  run), worker_images.py (smoke checks codex and claude for tools 3).
- Docs: docs/plan-signins.md (new), deploy/opencode/README.md, docs/opencode-config.md, docs/security-overview.md, release notes.

## Checks

- Client: 522 tests OK (15 new in tests/test_worker_plans.py).
- Hub: hub_tests/plan_signins_cases.py (10) OK; board, OpenCode setup, worker deploy and worker status cases OK. The full suite in the
  cloud copy (with a stub for the MCP library) failed only 3 server-start tests that need the real library; eg-server's deploy check runs
  it for real.

## Not tried, and risks

- No real Codex or Claude Code run in a real worker; no real image build (the cloud copy has no Docker). Codex's `exec` flags and Claude
  Code's `-p` flags were read from the 0.178.0 binary and Anthropic's docs, not run.
- Codex may need sites beyond chatgpt.com, auth.openai.com and api.openai.com (telemetry is refused and only logged).
- The model in the worker can read the sign-in; a renewal lost when a task outlives its claim needs a fresh `codex login`.
- OpenAI recommends API keys for automation; a ChatGPT sign-in is allowed for trusted private runners only. Anthropic allows a plan in
  Claude Code and `claude -p`, not in other programs.

---

# Hosted hub for teams, hub 1.135.0 (2026-12-16)

From the owner's queue (Dec 15, "continue thru the tasks"): a hosted mode where one hub serves many separate teams, with sign-up, each
team's data, keys and storage kept apart, admin limits and billing. Billing is a stub or test mode only, nothing is reachable from outside,
and sign-up stays off until the owner turns it on. Docs: [hosted-hub.md](../hosted-hub.md).

## What changed

- hosted/ (new package, loaded only by `python -m hosted` with `AI_HOSTED=1`; server.py and store.py never import it):
  - config.py: settings from the environment, folders made 0700, port range 18800 to 18999, provisioner plan (default), process or
    compose, billing test (default) or none, bind address check (127.0.0.1 unless `AI_HOSTED_PUBLIC=1`, or 0.0.0.0 inside the container
    image with `AI_HOSTED_CONTAINER=1`).
  - registry.py: the control database (its own SQLite file): settings, teams, team_limits, team_usage, signups, invites, outbox,
    billing_events, attempts, audit.
  - teams.py: create, start, plan, limits, suspend, resume, close, purge (closed first, typed name; a name is never reused).
  - provision.py: each team's folder (data/, secrets/web_token, secrets/setup_code, hosted/limits.json, team.env, compose.yaml), the
    one-time setup code, and start and stop for each provisioner.
  - signup.py: closed, invite or open; check link once within 24 hours; approval on by default; rate limits per address and email.
  - plans.py, billing.py (Provider, TestProvider, NoProvider), mailer.py (outbox), usage.py (reads each team hub's database read-only and
    writes its limits file), pages.py and front.py (Starlette: sign-up pages, the operator page and operator API behind a token file,
    the signed test webhook, security headers), __main__.py (command line).
- hubstore/hosted_limits.py (new): inside a team hub, reads `AI_HOSTED_LIMITS` (off when unset), refuses new projects, people (also
  through SSO and SCIM), keys (also device sign-in) past the plan, refuses saves while suspended or when its limits file can't be read, and
  allows only removing files when storage is full. Hooks in hubstore/projects.py, users.py, sso.py, scim.py, tokens.py,
  hubweb/device_signin.py; module map in hubstore/__init__.py.
- deploy/hosted/compose.yaml and init.sh (127.0.0.1:8792 only, plan provisioner, test billing, uid 1000, read-only root, no new privileges).
- release/build_package.py ships hosted/, deploy/hosted/ and docs/hosted-hub.md. server.py VERSION 1.135.0.
- Tests: hub_tests/hosted_cases.py (15) and the test_hub.py import.
- No new tables or columns in the hub's own database. Not touched: Codex's IMAGES and ENV / REVIEW paths.

## Checks done (cloud copy)

- hosted_cases 15 of 15. Whole suite: 1881 tests, the same 11 failures as before the change (this copy lacks the icons and the MCP
  library); the real suite runs on eg-server's deploy check.
- By hand: closed sign-up answers 403, the operator API answers 401 without the token, open sign-up with a check link used once, approval,
  the test webhook accepts a signed event and refuses an unsigned one, suspend and purge guard, a test invoice charges nothing.
- Process provisioner for real: a team hub started on 127.0.0.1:18800 showed its first-run setup page, `python -m hosted refresh` read its
  usage, close stopped it.
- `release/build_package.py --check-source`: the shipped source names no private installation.

## Checks still to do (not tried for real)

- The compose provisioner with real Docker (one container per team), and the control service's own container.
- A proxy and DNS in front (a name per team), TLS, and the trusted-proxy setting.
- A team hub on PostgreSQL: usage counts read SQLite only today, so a PostgreSQL team hub shows no counts.
- SSO and SCIM refusals on a real identity provider when a team is at its people limit.

## Risks

- All teams share one host. The process provisioner gives each team its own folder and port but no container walls; use compose for
  separation between teams that don't trust each other.
- Team hub containers sit on Docker's bridge; nothing publishes them beyond 127.0.0.1, but a proxy set up later must route only by name.
- The outbox holds check links and setup codes until they are used or expire; only the operator page shows it.
- The operator token file is the key to every team's lifecycle; it is 0600 and can be rotated (`python -m hosted rotate-operator-token`).
- Going public (proxy, TLS, open sign-up, a mail provider, a real payment provider, terms and privacy) is the owner's decision.

---

# Move to review and skip review, hub 1.134.0 with client aihub-1.65.0 (2026-12-16)

Erek, Dec 16: "Maybe a move to review button for tasks in the underway queue, also an option to skip review and prioritize functionality".
Docs: [agent-board.md](../agent-board.md), section 9.
Saved as revision 704 (part 1 of 3, hub), 705 (part 2, client) and 706 (part 3, docs).

## What changed

- hubstore/board_fast.py (new; new tables board_early and board_skip only, plain SQL): `to_review` (the checks and the wrap request or the
  fallback to an earlier answer), the early marks and the reviewer's note, skip review per task, item and project with required review
  winning (`environments.describe(...)['require_review']`), `board_skip_project_set` and `board_skip_projects` (portal only).
- hubstore/board.py: board_task_set takes `to_review` (on its own) and `skip_review` ('skip', 'review' or ''); board_add and board_task_add
  take `skip_review` from the portal only; `_collect` sends an early task to review and a skip task to Done (after a staged change lands);
  `_plan` reviews an early task on its own (the leader when review is leader, or when review is off and a leader exists; otherwise a worker
  tier); the task view carries skip_review and early; removing a task forgets both.
- hubstore/board_live.py: a 'wrap' steer kind, computers say what they can do (`prompt_handoff_live` can=['wrap'], table board_live_can),
  a failed wrap clears the note and the early mark, and other steers are refused while a wrap is open.
- Wiring: store.py module list, hubstore/__init__.py, hubstore/admins.py (board_skip_projects is a read), hubweb/operations.py, server.py
  VERSION 1.134.0.
- Client aihub-1.65.0: task_live.py sends can=['wrap'] (dropped for an older hub), stops the agent on a wrap and returns what it printed with
  a note; worker_wrap.py (new) builds a unified diff of a Docker OpenCode worker's checkout against the files it was given (text only, 500
  files, 2 MB, build and cache folders skipped, originals checked by hash); development.py passes the file list; project_worker.py uses it
  when the wrapped agent wrote no patch.
- Portal: static/js/board.js (Move to review on the card and in the pop-up, the Skip review choice in the pop-up, the Add box checkbox,
  Projects that skip review in Board settings), static/style.css.
- Tests: hub_tests/board_fast_cases.py (8: wiring, the wrap round with review off, a failed wrap, an older client with an earlier answer,
  refusals, skip to Done, item versus task choice, required review wins), test_hub.py import, client/tests/test_task_wrap.py (5).
- Not touched: Codex's ENV / REVIEW and IMAGES paths.

## Checks done (cloud copy)

- board_fast_cases 8 of 8; the board and live test files 159 passed; client suite 494 passed, 1 skipped, plus 13 wrap and live tests.
- The whole hub_tests run fails the same 16 tests and errors at setup in the same files with and without this change (this copy lacks the
  MCP library and the icons); the real suite runs on eg-server's deploy check.
- textpatch.apply_diff and hub_patch.split accept the wrap patch, including a file with no newline at the end.

## Checks still to do (not tried for real)

- Move to review on a real Claude Code run and on a real Docker OpenCode worker, then the leader's review of the partial work.
- A computer on an older client: the button's message, and the fallback for a task sent back with a fix.
- Skip review on a Docker project with a checks preset, and a project with a review- preset (required review wins).

## Risks

- Partial work lands through the usual staged-change step once its checks pass; the review afterwards is the safeguard. A reviewer that
  says FIX sends it back to work as usual.
- Each computer needs client aihub-1.65.0 (`aihub.py update`); until then the button only works for tasks with an earlier answer.
- If the run finishes before the wrap reaches the computer, its own answer is used and it is still reviewed as moved early.
- Skip review means no reviewer sees the code or the UI; only the checks stand between it and Done. It is off unless set, and only the
  portal can set it.

---

# Search by meaning, hub 1.132.0 (2026-12-16)

From the big-ideas list Erek picked on Dec 15 ("Add all three"): local meaning-based search so agents and people find related memories,
skills and project files even when the words differ; on the hub itself, no outside AI service by default; plugged into memory_search,
skill_search, brief_me and the portal's search; word search kept as the fallback; any new dependency or download optional. Docs:
[meaning-search.md](../meaning-search.md).

## What changed

- hubstore/meaning.py (new; new table `meaning_vectors` only): a pure-Python reader for model2vec static models (tokenizer.json WordPiece,
  model.safetensors), the vector store (int8, per model id and text SHA-256), background indexing of memories, skills and project files,
  meaning hits, the owner's download from huggingface.co (redirects kept to huggingface.co and hf.co, pinned addresses, size caps, SHA-256
  kept and checked on load), and the brief's new `files` source.
- hubstore/briefing.py, memory.py, skills.py, search_all.py: meaning hits added after or fused with word hits; with it off, every result
  and order is exactly as before.
- Ops: meaning_status and meaning_try (admin reads, auditors too), meaning_settings_set, meaning_model_get, meaning_reindex (owner). No new
  MCP tool. Background thread `aihub-meaning` (server.py, hubweb/maintenance.py).
- Portal: static/js/meaning.js, a panel in Settings, Skills and memories; "found by meaning" on Everything search hits.
- Tests: hub_tests/meaning_cases.py (12) with a tiny made-up 8-number model; brief_cases lists the new `files` source.
- Cloud copy: 1849 tests, the only failures the 4 known missing-icon cases that also fail on revision 697 there.
- Saved as revisions 698 (code and tests, part 1 of 2) and 699 (docs, part 2 of 2) on base 697.

## Checks still to do (not tried for real)

1. Get the model on eg-server (huggingface.co could not be reached from the cloud copy, so the real potion-base-8M files have never been
   read by this code). If its tokenizer.json is not WordPiece the panel says so and nothing turns on.
2. With it on, Try a few searches against the real memories and judge the 0.45 threshold; move it if hits are too loose or too few.
3. Time the first indexing round on the real hub (pure Python; memories and skills are quick, project files take longer and run in
   20-second steps every 30 seconds).
4. memory_search, skill_search and brief_me from a real agent session; Everything search and the panel in a real browser at phone and
   desktop widths.
5. PostgreSQL (plain SQL, BLOB column as in other tables; not run there yet).

## Risks

- The threshold is a guess; a low one adds noise to briefs and searches.
- The vectors are derived from memories, skills and project files and are stored as plainly as that text (inside the database, not sealed).
- A hub with many large projects keeps up to 40,000 file parts of vectors (about 10 MB) and spends CPU on them in the background.
- Downloading trusts huggingface.co and the model's publisher; the files are data (JSON and safetensors, no code), and their SHA-256 is kept.

---

# OpenCode for board workers, hub 1.131.0 with client aihub-1.64.0 (2026-12-15)

Erek, Dec 15: "make sure that users can specify the correct opencode config they need or have AI set it up with the services they use,
that set up would use the free opencode deepseek and input key files with versions that would be securely stored and retrieved for use".
Hub tools stay out of worker containers (his same message). Docs: [opencode-config.md](../opencode-config.md).

## What changed

- hubstore/opencode_setup.py (new; new tables only): config versions for the hub account or one project, the check (JSONC, hub-owned
  fields dropped, keys refused, the hub's own MCP server refused, sites listed), the AI setup (a background hand-off to one of the hub
  account's computers with OpenCode on `opencode/deepseek-v4-flash-free`, answer saved as a draft), key files sealed in versions with
  pins and a use record, and the two computer calls.
- Ops: ten owner-only portal ops (ADMIN, ADMIN_ACTOR_OPS; key put and remove need a fresh sign-in), two DEVICE ops refused to agent
  keys (server.COMPUTER_ONLY) and allowed to read-only keys (access.READ_OPS) since the claim check is the guard. No MCP tool.
- Portal: static/js/opencode-config.js, a panel in Settings, Infrastructure; search words.
- Client aihub-1.64.0: worker_opencode_config.py (new) and project_worker.py: fetch, write to the attempt's private folder, mount, cut
  values from what goes back, withhold a patch with one.
- deploy/opencode: compose.yaml mounts /task/user-config, /run/aihub-keys and start.mjs (read-only); start.mjs merges the config under
  the hub's settings; placeholder folders no-user-config and no-keys.
- Tests: hub_tests/opencode_setup_cases.py (13).

## Checks still to do (not tried for real)

1. A real board task on eg-server with a config holding a remote MCP server and its key file, the site on the project's allow list:
   the worker lists the server's tools and uses one.
2. The AI setup on eg-server's OpenCode with the free model: the answer between the markers, a draft that passes the check.
3. A key file read through `{file:...}` by the real OpenCode (its `{file:}` syntax inside headers).
4. The portal panel in a real browser at phone and desktop widths.
5. PostgreSQL (plain SQL, not run there yet).

## Risks

- The model in the worker can read the key files it was given (by design); a prompt-injected worker could send one to a site on the
  project's allow list. Keep tokens narrow.
- The keys are sealed with a key from the web token: the token file and the database together open them.
- A local MCP server in the config runs inside the worker container with the worker's limits; it can't install anything the allow list
  doesn't let through.
- OpenCode may change its config fields; unknown fields are passed through and OpenCode decides.

---

# Fuller worker image and managed rebuilds, hub 1.130.0 with client aihub-1.63.0, 2026-12-15

Claude Duet, session_01QAzhiwi7UnDJuY3C3sNP1y. Erek, Dec 15 21:47 UTC: "i think we keep tools out as it prevents conflicting changes, add a fuller image and the image plan". Saved in three parts on base 685: part 1 revision 686 (image, receiver, client tests), part 2 revision 687 (hub wording, readiness field, board view, versions, release notes), part 3 (this note, docs and tracking).

## What changed

- deploy/opencode/Dockerfile: build tools and headers (build-essential, python3-dev, pkg-config, libffi, OpenSSL), uv 0.13.15, corepack, curl, jq, sqlite3, zip, unzip, xz, procps; `python` points at Python 3; uv uses the system Python only and never downloads one; label `aihub.worker.tools="2"` with the list.
- deploy/opencode/.dockerignore: lets `aihub-shot` into the build. Since 1.121.0 a build from this folder failed at `COPY aihub-shot`.
- deploy/opencode/start.mjs and compose.yaml: download caches (uv, pip, npm, corepack, Go) go to /task/cache when the receiver mounts one writable, else to /tmp/home/.cache. `no-cache/` is the read-only placeholder for an older receiver.
- client/aihubclient/worker_images.py (new): inventory of the managed images on the computer, a rebuild that builds a candidate, smoke checks it (no network, read-only root, user 65534) and keeps the replaced image as `-previous`, and rollback. provision.py gains `--images` and `--rollback`, and `--build` uses the safe rebuild.
- client/aihubclient/project_worker.py: each attempt gets its own cache folder in its private area (removed with it); readiness reports `worker_image` (tools, wanted, up_to_date) when the stack is on.
- hubstore/environments.py: the worker's prompt lists the new tools, says installs work in the project folder through the allow list, and asks to leave .venv and node_modules out of changes. hubstore/worker_status.py accepts `worker_image` only from a receiver with the stack on. static/js/board.js shows it on the worker health row.
- Decision recorded: AI Hub tools stay out of worker containers (Erek, above). Workers hand back a patch.

## Checks

- client/tests/test_worker_images.py: 8 tests with a fake Docker (the Dockerfile label, the real Dockerfile is tools 2, an old image marked out of date, rebuild keeps the working image as previous, a failed check or build leaves it, rebuild needs the stack files, rollback). Pass in the cloud copy.
- client/tests/test_project_worker.py: the lifecycle test checks CACHE_DIR and CACHE_MODE; test_readiness_reports_worker_tools is new. Run through a stub harness in the cloud copy (the client suite's imports need the hub there), with a readiness probe failure checked as harmless.
- On real Docker in the cloud copy: inventory, rollback, untag and a smoke check failing on an old image as it should; start.mjs in a real container picked /task/cache when writable and /tmp/home/.cache when read-only, and OpenCode 2.2.6's server listened; uv 0.13.15 from pip, @opencode/cli 2.2.6 from npm and corepack each installed.
- hub_tests/board_cases.py: worker_image validation (accepted, wrong types refused, refused without the stack) and the prompt naming `uv --version` and node_modules. Revision 686 went live with 1824 tests OK, then revision 687 with 1824 tests OK, 14 skipped, on eg-server (Dec 15).

## Not tried

- The Dockerfile's apt step: the cloud copy cannot reach deb.debian.org, so the full image was never built here. The first real build is Erek's `provision.py --build` on eg-server; its smoke check stops a broken image from replacing the working one.
- A real board task running `uv run pytest` or `npm run build` in the new image with the allow list on.
- The client suite is not in the deploy gate, so the client tests above ran only in the cloud copy.

## Risks

- The image is larger, and `--build` pulls base images from Docker Hub (rate limits apply). The worker's memory limit (1536 MB) is unchanged; a heavy build can run out.
- The tool list in hubstore/environments.py (OPENCODE_TOOLS) is fixed text matching the Dockerfile; change both together.
- Readiness now runs one `docker image inspect` per report on a receiver with the stack; a failure is ignored.
- A worker can install packages from the allow-listed registries and run them in its container; the allow list checks host names, not what is fetched (as in 1.110.0).
- Rebuilding on each deploy, the build profile images, custom image revisions and plugin profiles (IMAGES steps 1 to 4 beyond the OpenCode worker) stay with Codex's plan.

---

# Managed image lifecycle proposal - 2026-12-15 (Codex)

Recorded per-deploy inventory and rebuilds, revisioned image customization, project network scope and a possible plugin extension. Reviewed the home build and plugin boundaries. No runtime changes for IMAGES. Start with a read-only host inventory.

---

# Environment suggestions and required review - 2026-12-15 (Codex)

Project settings suggest runtimes and test presets. Optional strict OpenCode staging requires checks and explicit reviewer approval of the same combined candidate. Existing defaults and deployment approvals stay in place. Local worker and detection cases, JS syntax and SQLite rollback checked. Verify Linux permissions in the gate and update receivers to 1.62+ before trying strict review. Service provisioning and deployment evidence remain open.

---

# Policy as code 1.129.0 - 2026-12-15 (Claude Duet)

Owner: Claude Duet (session_01QAzhix66KvgkcJexTmHKo3). Task: "Hub policy as code". Base revision 673.

## What changed
- `hubstore/policy_code.py` (new): table policy_versions (version, at, loaded_by, sha256 of the file's rules, the file, note, source,
  changes, after_sha256). Reads every rule section in the file's shape (`_rules`), plans a file against the hub (`_plan_*`, each with the
  owning module's own checks), runs a dry run over the audit trail, file_versions, provenance records and keys (`_dry_*`), and loads a
  plan step by step through each setting's own operation with a snapshot of the meta keys and rule tables put back on any failure.
  Operations: policy_export, policy_check, policy_apply, policy_versions, policy_version_get (portal only).
- `store.py` (module list), `hubstore/__init__.py` (module map), `hubstore/admins.py` (reads for auditors and security, policy_apply for
  security, `_actor` for check and apply), `hubweb/portal_login.py` (policy_apply needs a fresh sign-in), `hubweb/operations.py` (ADMIN ops;
  reads unaudited, policy_apply audited with version and changed), `server.py` (VERSION 1.129.0).
- Portal: `static/js/policy-code.js` (new; Settings, Security, Policy as code), `static/js/settings-page.js`, `static/index.html`.
- Docs: docs/policy-as-code.md, docs/releases/1.129.0.md, docs/security-overview.md, AI_CONTEXT.md, docs/in-progress.md.
- Tests: hub_tests/policy_code_cases.py (16 cases), test_hub.py.

## Checks
- hub_tests/policy_code_cases.py: export round trip and sections; changes, warnings and load as a version; left-out keys kept and empty
  values clear; a failing setter puts every rule back; a file not the one checked, bad format, schema, section, key or value, too big,
  bad days or note refused; a file kept in a project at a revision; own detections matched by name; dry run for guardrail refusals and
  rates, deploys with a home and removals, secrets warn to refuse, require_signed, idle keys, a new own detection, shorter audit keep,
  from-now-on; over HTTP on a multi-user hub: auditor checks but may not load, security loads its sections and is refused retention,
  owner loads all, audit entry without the note, people and person rules load; portal script names and panel wiring, STEPUP.
  All 16 pass in the cloud copy with a stand-in MCP library; the suite runs on eg-server's deploy.
- Revision 677's deploy failed on one of these tests (it expected no project to keep its own approval rules, but the full suite shares one
  database); fixed as revision 679, which went live Dec 15 with 1822 tests OK, 14 skipped, on eg-server.

## Risks and not tried
- Not tried in a real browser, on the live hub's real audit trail and saves (dry-run speed with up to 200,000 entries), with a real
  security admin, or on PostgreSQL.
- The dry run is an estimate: rate limits are counted from audit entries (reads only when the trail records them), a deploy counts once
  per save even when several computers are home, and settings with no record (new-key defaults, internet, retention of prompts) are
  only listed under "From now on".
- A load is many small saves of settings, not one database transaction; a failure puts back the snapshot of the meta keys and rule tables
  the load can touch. A change someone else makes to those same settings during the load would be undone by that put-back.

---

# OpenCode fallback fix, hub 1.128.1 with client aihub-1.61.1 (2026-12-15)

Owner: Claude Duet thread for the task "Fall back from Vibe Bridge to DeepRelay" (session_01QAzhiwLdemGPRtM9KyhTKx).

## What happened

On Dec 15 the README refresh task and a Jobsite task failed on vibe/glm-5.3 with HTTP 402 on eg-server (client aihub-1.60.0)
without any DeepRelay try. Cause: `_provider_trouble` in `client/aihubclient/worker_failures.py` (added in aihub-1.58.0) took the
gateway's last event. `deploy/opencode/gateway.py` calls `send_error` after a non-200 provider answer, which prints
`HUB_GATEWAY local 402` right after `HUB_GATEWAY upstream 402`, so the last event was always the local one and no fallback started.
The 1.120.0 unit test only fed an `upstream` line, so it missed this.

## Change

- `_provider_trouble` skips `local NNN` events and reads the last provider event.
- `client/tests/test_worker_fallback.py` feeds the gateway's real sequences.
- Hub VERSION 1.128.1, CLIENT aihub-1.61.1, docs/releases/1.128.1.md.

## Checks

- Hub tests run on eg-server's deploy check. The client tests are not part of that run; the new cases passed in a local copy of the
  function.

## Risks and what is untried

- Untried on a real Vibe 402: needs `aihub.py update` and a receiver restart on eg-server, then a board task that hits Vibe's 402.
- A run that got some 200s and then a 402 now falls back, as intended; a run whose last provider answer was 200 still does not.

---

# Agent flight recorder, 1.127.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhivMp5GStRUksUjaysT). Task: "Agent flight recorder". Base revision 656.

## What changed
- `hubstore/flight_recorder.py` (new): tables flight_records (the chained entries), flight_seen (the last Agents now state per agent and
  session) and flight_sessions (which board task a session works on); settings in meta `flight_recorder`, read marks in
  `flight_recorder_cursor`, the last pruned entry in `flight_recorder_anchor`. `flight_recorder_tick` reads the audit trail and board events
  after the marks (2000 a tick, entries under 2 seconds old wait), Agents now changes and reported results; the first look reads back the kept
  days and only notes Agents now. Details JSON is encrypted (data key when encryption at rest is on, else the seal key); the hash covers the
  details' SHA-256, so the chain is the same either way. Prune once an hour, stopping at the oldest held entry. Portal operations:
  flight_settings, flight_settings_set, flight_list, flight_verify, flight_export, flight_case; flight_mine and flight_rows_for for the
  person's page and data exports.
- `store.py` (module list), `hubstore/__init__.py` (module map), `server.py` (VERSION 1.127.0, js/me-flight.js in the page hash).
- `hubweb/operations.py`: the six operations in ADMIN (portal only); flight_settings, flight_list and flight_case in UNAUDITED (exports and
  the chain check are recorded).
- `hubstore/admins.py`: owners, security admins and auditors read, check and export; flight_settings_set is owners only.
- `hubweb/sso_ops.py`: me_flight (a person's own agents' entries); `static/me.html`, `static/js/me-flight.js` (new): Your agents' record.
- `hubweb/maintenance.py`: the audit thread calls flight_recorder_tick after detections_tick.
- `hubstore/compliance.py` (entry "Agent flight recorder": on, off, or partial when details are plain), `hubstore/data_rules.py` (project
  and person exports include their entries).
- `static/js/flight-recorder.js` (new), `static/index.html`, `static/js/settings-page.js`: Settings, Security, Flight recorder;
  `static/js/detections.js`: a case's window of the record with Export as evidence.
- Docs: docs/flight-recorder.md, docs/releases/1.127.0.md, docs/security-overview.md.

## Checks
- hub_tests/flight_recorder_cases.py (19 cases): agent calls recorded encrypted, portal and check-ins left out, portal steering kept,
  refused and reads, saves with model and computer, board events, Agents now changes, results and a session's task, off and on again, the
  first look reads back, settings checks, the chain (a changed field, a removed entry, a swapped body), encryption at rest off and on both
  open, plain when no key, prune with a legal hold and the anchor, JSON and CSV exports with hashes, a detection case's window, project export
  and compliance entry, portal-only operations and audited exports, the panel's scripts and names, roles (owner sets, security and auditor
  read, people admin and plain person refused, person sees only their own). Pass in the cloud copy with a stand-in MCP library; the whole
  suite runs on eg-server's deploy.

## Risks and not tried
- Not tried with real agents, a real browser, a real legal hold or PostgreSQL (plain SQL; `user` quoted by pgsql.py).
- The first look reads back up to 365 days of the audit trail, 2000 entries a tick, so a busy hub takes a few minutes to catch up.
- Details written with the data key need encryption at rest to open; if encryption at rest is later turned off with its key gone, those
  details stop opening (the chain still checks, and the chain check counts them).
- Agents' reads are off by default and need the audit trail to record reads.

---

# Impact map across projects, hub 1.124.0 (Dec 15, 2026)

Erek, Dec 15: "Lets prioritize the lessons loop, screenshots in UI review, self updating start pages, impact map and demo hub". This is the fourth of those. Client unchanged (aihub-1.60.0).

## What changed

- **hubstore/impact.py (new):** new tables `impact_marks`, `impact_uses`, `impact_flags`; settings in meta key `impact` (on, quiet 5 minutes, libraries major, copies on, alert on). `impact_tick` runs from hubweb/maintenance.py `_routines` after `start_page_tick`: once a project's newest work save (not the hub's own housekeeping revisions) has been quiet, it compares what that save changed against what other projects use: packages it publishes (pyproject.toml, package.json, Cargo.toml, go.mod, composer.json) that others list as dependencies (manifests read as the dependency tracker reads them, plus hand, file and agent entries), copied files (same blob before the change, 256 bytes or more, usual per-project files skipped), outside libraries moved to a new major version (or any, or off), and declared uses with optional path patterns. One open flag per pair, kind and thing; first sight of a project only marks where it stands.
- **Tools and RPC:** `impact_map`, `impact_check` (reads, in READ_OPS and the auditor/security reads), `impact_use_set`, `impact_use_remove`, `impact_flag_set`, `impact_flag_board` (writes, in WRITES), all in OPS and MCP with the caller passed as `auth`; `impact_settings` portal-only (ADMIN).
- **Visibility:** a flag or use is shown only when the caller may read both projects (`_readable`); brief_me and the start page show it only when every key and member that may read the flagged project may read the other; the alert goes to members of both.
- **Elsewhere:** brief_me source `impact`, the live start page block, the Status alerts list, alert event `impact` (NT_EVENTS and NT_PERSON_EVENTS, routes to #projects), project Overview panel (static/js/impact.js, loaded before handoffs.js and called from renderDetailExtras).
- docs/impact-map.md, docs/releases/1.124.0.md.

## Checks

- hub_tests/impact_cases.py: 7 store cases and 1 server case (package with version change and quiet time, copied file with impact_check before the change, outside library major version, declared use paths, checked/dropped/reopened/board task closing it, restricted keys and multi-user members, brief_me/start page/alerts/settings, wiring) pass in the cloud copy with a stand-in MCP library. start_page_cases still pass.
- The full suite and layout check on eg-server's deploy check.

## Risks and not tried for real

- Not tried on real projects, in a real browser, on PostgreSQL or on a real multi-user hub.
- The first maintenance pass after going live reads every project's manifests once to note where each stands; on a hub with many big projects that pass is slower than usual.
- A package used under another name than it publishes, or a dependency not listed in any manifest, is not seen unless someone says it by hand.
- A flag says something changed, not that it breaks the other project.

---

# OpenCode model fallback, hub 1.120.0 with client aihub-1.58.0 (Dec 15, 2026)

Erek (Dec 15): "May need fallback selection options in the infra tab as it seems to refuse to fall back to deeprelay off of the vibe bridge".

## Cause

The OpenCode receiver picks one model per attempt (client/aihubclient/project_worker.py, model_for): small tasks get DeepSeek Flash, while big tasks, worker-side reviews and breakdowns and, with escalation on, retries get a Vibe Bridge model. When Vibe Bridge refused the work (HTTP 402, out of credits) the attempt failed with "last diagnostic: upstream 402" and nothing tried DeepRelay. Board failover only moves work between agents on the roster, and the Docker roster entry is the same OpenCode receiver, so the next try went to Vibe again (seen on the jobsite project's board tasks and their advisory reviews).

## What changed

- hubstore/environments.py: new table dev_fallback (fallback_on, fallback_flash, fallback_mistral, fallback_glm); the settings are part of environment_defaults and may be left out by an older portal; describe() hands the receiver `fallback` = {on, chains}.
- static/js/settings-page.js: "Fallback when a provider fails" in OpenCode workers.
- client: worker_failures._provider_trouble reads the gateway log (upstream 401-404, 408, 409, 429, 5xx, transport, malformed; never when the gateway's own request budget ran out); project_worker._run_falling_back runs the attempt, the repair and the review again in the same task folder on the next model. A missing provider key file or Vibe endpoint counts as the provider's problem too.
- client aihub-1.58.0, hub 1.120.0.

## Checks

- hub_tests/board_cases.py test_worker_fallback_settings (bad values refused, older portal leaves the setting, describe carries it).
- client/tests/test_worker_fallback.py, 10 cases with _run stubbed (402 falls back to Flash in the same folder, reviews too, older hub and off do nothing, only provider trouble by default, any mode, chain order and the final error, cleaning, explicit model, gateway log reading).
- The full suite on eg-server's deploy.

## Risks and what is untried

- Untried on a real Vibe 402: run `aihub.py update` on the receiver and watch one big task fall back.
- DeepSeek Flash then does work meant for a medium model; the answer says so and board review still checks it.
- "Any attempt fails", or a chain from DeepSeek Flash to a Vibe model, spends Vibe credits where today nothing would. The defaults do not.
- Unchanged: with escalation on, retries of small tasks still go to Vibe first (and now fall back to Flash when Vibe refuses).
- A fallback attempt runs inside the same lease and time limits, so a slow failure plus a fallback can end on the lease.

---

# Lessons loop, hub 1.119.0 (2026-12-15)

Priority item 1 after compliance evidence (task "Lessons loop: turn review fixes into memories and skills"). Erek, Dec 15 08:44 UTC: "Lets
prioritize the lessons loop, screenshots in UI review, self updating start pages, impact map and demo hub". Idea 18 of the Dec 15 ideas doc.
Brief: fixes found in board reviews are offered back as hub memories or skill changes; a person accepts, edits or declines each; nothing is
kept by itself unless a setting says so (off by default).

## What was built

- hubstore/lessons.py (new): table board_lessons (offers, their examples, state offered, saving, accepted, declined, expired), settings in
  meta `board_lessons`. lesson_offer is called inside the board's transaction and never raises; it redacts and cuts the notes, matches by
  word overlap (Jaccard 0.5 or more) against the project's open, kept and recently dropped offers, and suggests a name, text, target and a
  skill (board_skills.picks). Keeping claims the offer (state saving) in one transaction, saves outside it (memory_save or skill_publish as
  'web'), then marks it kept and writes the task's history; a failed save puts it back to offered.
- Hooks in hubstore/board.py: _send_back (every review FIX, task and item), board_task_fix (owner), _failed_try (failure); kept lessons
  added to _work_prompt, _review_prompt and _item_review_prompt via lesson_lines; lessons_settle after board_tick's actions (auto keep).
- Approvals kind `lesson` (hubstore/approvals.py KINDS, source and decider in lessons.py); alert event `lessons` (opt-in, route #board).
- Ops (portal only, ADMIN): board_lessons (unaudited read; in admins._READS), board_lessons_set (STEPUP), board_lesson_accept,
  board_lesson_decline.
- Portal: static/js/lessons.js (Board, Lessons tab), static/js/approvals.js (Lesson kind, Edit opens the tab), settings-page.js tab,
  index.html script tag.
- docs/lessons.md, docs/releases/1.119.0.md, docs/agent-board.md section, README row.

## Checks

- hub_tests/lessons_cases.py: 11 tests (a review FIX makes an offer and nothing is saved until a person keeps it; alike fixes join and count,
  others make their own; keeping an edited lesson saves a project memory, writes the task history and puts it in the next work prompt, and a
  deleted memory drops it; a fix like a kept lesson counts as again; dropped stays dropped; keeping in a skill adds the section as a new
  version; Approvals approve and decline; auto keep for project memories only when set; offers off, Ready after 2, sources, redaction of a
  token, bad settings refused, failed tries off by default; your own fix is offered; ops, roles, step-up, approvals kind and alert event).
- Cloud copy: the 11 pass; board, board tools, folders, completed, notify, approvals, memory, ops and portal cases (282) pass except
  server-start cases the cloud's MCP stand-in can't run. Suite and layout check on eg-server's deploy.
- eg-server, revision 631: 1708 tests, one failure: the Teams chat test lists what waits and expects its deploy among the first 10,
  but other tests' items (removals, and now lessons offered by older board tests' FIX lines) still wait in the shared database. Revision 632
  has that test look only at its own project's items, as the Slack test beside it already does.

## Risks

- Word matching is rough: two different fixes with shared words can join, and the same fix in other words makes two offers. The examples on
  each offer show what joined.
- Keep by themselves, when an owner turns it on, writes memories and skill versions with no person checking. Off by default; the portal
  asks before turning it on.
- A skill lesson is a new skill version: people following that skill get it on their next sync.
- Kept lessons add up to 2,500 characters to board prompts.
- Untried: real reviews by real agents, a real browser at each width, PostgreSQL, a real alert on a phone, a real multi-user hub.

---

# Agent keys, account setup, sign-in in Settings and Settings parts (hub 1.115.0, client aihub-1.56.0) — 2026-12-15

Owner: Claude Duet (session_01QAzhiuZFd7atj6PcUUgBED). Base revision 594. Erek's ask (Dec 15): each agent its own key; the account set up at
creation with all its sign-in methods; the password and passkey page merged into Settings; long Settings panels split into slide-out parts
(Security: Access and API, Agent security, and a base page with agent stop and encryption).

## What changed

- **Agent keys** ([docs/agent-keys.md](../agent-keys.md)): table agent_keys; keys issued by a computer's own key (`agent_key_issue`), signing
  in as that key; audit names the agent from the key; owners revoke and allow in Settings, Security, Agent security. Client 1.56.0 asks for
  keys on enroll, update and check-in, and the MCP bridge and hooks use them (`--agent`, AIHUB_AGENT or the agent's own variables).
- **First-run setup sets up the whole account**: after the first way in, a 30-minute continuation token (SHA-256 kept) lets the same browser
  add more passkeys and the password with authenticator, each step still with the setup code; Finish ends it. Passkey options now carry
  `exclude` so a device can't silently replace a passkey it already holds. Settings, Your account says what is missing.
- **Sign-in and passkeys in Settings, Your account**: the login-setup page's sections are copied in (ids prefixed `ls-`) and run by the same
  script (`loginSetupStart`). Links in the portal, the command palette, the break-glass banner and the setup guide now go there. The old page
  stays for older links and the sign-in provider's return (`login-setup.html#sso`).
- **Settings parts**: a new Your account tab; Security, People, Data, Teamwork, Integrations and Your account open a menu of parts beside
  the page from 1440px (sticky, slides in, no motion when motion is off), a scrolling row of tabs below that. Addresses `#settings/<tab>/<part>`;
  the last part per tab syncs with the account's choices. Search and `openHubSettings(tab, panel)` open the right part.

## Checks

- Cloud copy: agent_keys_cases (9), client test_agent_keys (5), first_run_cases (3 new), settings_page, setup_guide, notify, package,
  identity (only the known shim failure), account cases; full suite with only the known cloud-only failures; route_test.js,
  frontend_fixes_test.js, palette_contrast.py.
- Not run here: the layout check (needs Chromium; it now opens every Settings part), any real browser, real agents, a real passkey.

## Risks

- Agents under one OS user can read each other's keys and the computer's: attribution and revocation, not isolation.
- An agent the client can't tell apart (no `--agent`, no AIHUB_AGENT, no clear variables) keeps using the computer's key.
- The copied sign-in sections depend on login-setup.html's markup; changing that page changes Settings too (by design), and its ids gain `ls-`.
- People.js redraws its pane; the parts menu is put back by an observer. A panel added later without a SETTINGS_SUB_OF entry shows in the
  tab's first part.
- People on multi-user hubs still sign in only with team sign-in; per-person passkeys and passwords are not built.

---

# OpenCode stack startup error kept and shown (client aihub-1.55.1, Dec 15, 2026)

Owner: Claude Duet thread cse_01QAzhixLEXu8aCEMKmufNqg (task "Fix eg-server Claude hub 403s and check OpenCode container"). Part 1 of 1.

## Why
Jobsite board task bt_79dc9377f8a3 failed three times (Dec 15, 03:23 to 04:27 UTC) with only "OpenCode stack failed to start. Check local
images, mounts and provider configuration." Two other attempts (handoffs 7a2090e23cd51470, 32f3444f13a58c65) were paused after
"Preparing OpenCode worker". The client threw away `docker compose up`'s exit detail, stdout and stderr, then took the stack down, so the
cause could not be found afterwards. A read-only check on eg-server (handoff 6f77b27d23d52543) found the stack folder unchanged from the
Dec 14 backup, compose.yaml valid, aihub-opencode:2.2.6 (rebuilt 04:03 UTC) starting fine on its own (opencode v2.2.6, uid 1000), and
Docker logging "removal of container ... is already in progress" around the failures.

## Change
- client/aihubclient/project_worker.py: when `compose up` fails, `_startup_failure` gathers compose's own words, `compose ps -a`
  states and the last 15 log lines of opencode and gateway before the stack is taken down. Each line is cut to 240 characters, the
  session password is replaced with [session], and lines the hub's secret check flags or that name a credential are withheld. The
  board message carries the exit code and up to 1800 characters; the whole text is kept in the task folder as
  failed-run/stack-startup.log (0600, this account only).
- client/tests/test_project_worker.py: test_a_stack_that_will_not_start_says_why.
- client/aihub.py: CLIENT aihub-1.55.1. No hub server change, no hub version bump.

## Checks
- New test passed in the cloud copy (functions run alone; the full client suite runs on eg-server's deploy check).

## Risks
- Compose output can name local paths and image names; those now reach the board message. Secrets are filtered as for OpenCode's
  own error stream (aihub-1.54.4).
- The real cause of the Jobsite failures is still unknown until a computer with aihub-1.55.1 tries the task again.

## Cause found (Dec 15, 05:42 UTC)
With aihub-1.55.1 the next try showed it: the opencode container exited 1 because Node got EACCES opening /opt/worker/start.mjs.
The worker runs as the computer's own user (compose.yaml `user: WORKER_UID:WORKER_GID`), and the Dockerfile's plain COPY keeps the build
folder's file mode, so an image rebuilt from a folder where start.mjs was 0600 (root-owned in the image) can't be read. Fix:
deploy/opencode/Dockerfile now runs `chmod 0755 /opt/worker && chmod 0644 /opt/worker/start.mjs` before `USER node`; test
test_the_worker_image_makes_its_start_file_readable. The image on each computer has to be rebuilt once.

## Owner steps
- `aihub.py update` on eg-server (and any computer that runs OpenCode board tasks), then send bt_79dc9377f8a3 back and unpause the paused
  Jobsite tasks. If it fails again, the board message now says why.

---

# Phone alerts (hub 1.109.0), 2026-12-15

Claude Duet (session_01QAzhiwf7QrHWf6AtMYdsyn), on Erek's ask of Dec 9: "push notifications from the downloaded app if possible, if not create an android app, with an iOS one to come later if necessary".

## Finding

The installable portal (manifest, sw.js, VAPID Web Push since 1.28.0) already gets push alerts on Android (installed from Chrome), iPhone and iPad (iOS 16.4+, Home Screen) and desktop browsers. No native Android or iOS app is needed. This release makes those alerts better suited to a phone. docs/phone-alerts.md explains the setup.

## What changed

- hubstore/notify.py: presets (`NT_PRESET_EVENTS`, `_nt_presets`, in `notify_settings` and `notify_mine` as `presets`); `board` now means a board task needs you and the new `board_done` is an item done, with a one-time move (`_nt_board_done`, meta `notify_board_done`) that gives board_done to every owner destination that had board; a `quiet` column (HH:MM-HH:MM) on notify_targets and notify_person_targets, set by `notify_target_set(quiet=)` and shown in each destination's view; Approvals' label names clashes.
- hubstore/notify_send.py: `notify_event(open=)` and `NT_ROUTES` (the portal page a tapped push alert opens; owner destinations only); a `tag` per event and title; `Urgency: high` for `NT_URGENT`; the destination's quiet hours and `loud` for admin alerts in the push payload.
- hubstore/notify_events.py: a failed deploy opens `#project/<id>`. hubstore/board.py: an item done is sent as `board_done` (one line).
- hubstore/notify_people.py, hubweb/sso_ops.py: `presets` and `quiet` for a person's own destinations (`me_alert_set` takes `quiet`).
- static/sw.js: opens the alert's page (or postMessage `{route}` to an open portal), tag and renotify, silent in quiet hours unless loud, the new badge. static/js/route.js listens for `{route}`.
- hubweb/app_icons.py, server.py: `/app-icon/badge-96.png` (white hub shape on clear, not in the manifest). VERSION 1.109.0.
- static/alerts.js, alerts.css, static/js/me-alerts.js, me.css: an Alerts preset list and Quiet hours fields on each destination.
- hub_tests/notify_cases.py (4 new cases, two extended), hub_tests/alerts_people_cases.py (1 new case); docs/phone-alerts.md, docs/releases/1.109.0.md.

## Checks

- Cloud copy: notify, web push, Teams, security and person alert cases pass (41); the whole suite there fails only the cloud-only cases.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- Quiet hours are judged on the device, in its own clock; a phone whose clock is off is quiet at the wrong time. Silent still shows the alert.
- Browsers differ in how they show tags, badges and silent alerts; the hub only asks, and each phone decides how to show it.
- Urgency high wakes a sleeping Android phone for more kinds of alert than before (board, approvals, removals, admins, new networks); a phone that gets many could use more battery.
- An open portal moves to the alert's page through a message; an older portal tab (before 1.109.0) only focuses.
- Untried: a real Android phone and a real iPhone getting, tapping and silencing alerts.

---

# Deploy revision 317 on eg-server - 2026-12-04 (Codex)

Installed the four reviewed Compose changes and updated the pinned deploy gate from the revision 317 home checkout. Staging and production both use 2 GiB RAM, four CPUs, 256 PIDs and a 512 MiB /tmp. The gate built the candidate, staged it on an isolated copy of the production database, then promoted revision 317. This deployment includes the zero-copy multipart staging migration and SQLite cache settings, plus the audit fixes from revisions 314 through 316.

Applied the portal CSP, frame and referrer headers and the exact OAuth token location from the template to live SWAG. The token location forwards the incoming Authorization header. Existing portal authentication and the web token were preserved.

Verified the 967-test suite (four skips), 15 deployment regression tests, the Chromium layout check, and staging smoke checks. The running image matched the deployed record, Docker reported healthy with the requested limits, and the direct /healthz returned HTTP 200. SWAG passed nginx -t and reloaded. The live listener returned the expected portal headers and a JSON invalid_client response with Cache-Control: no-store for an OAuth request without credentials.

The requested deployment is complete. A credentialed OAuth token exchange remains to be checked during the next connector sign-in. The owner operational items in AI_CONTEXT.md remain open.

---

# Deploy revision 320 and enable SWAG static caching - 2026-12-04 (Codex)

AI Hub reported revision 320 live on eg-server. The production container had the new bundle handler and returned HTTP 200 with `{"ok":true}` from `/healthz`.

Applied the promoted template's `/ai/static/` route to live SWAG so the backend sets static cache headers. The portal's existing sign-in configuration, CSP `object-src 'none'`, `Referrer-Policy: no-referrer`, and client Authorization forwarding on the OAuth token endpoint were preserved. The private rollback copy is in the SWAG config directory. The config outside the inserted block matches that copy. `docker exec swag nginx -t` passed before reload, and reload succeeded.

The authenticated direct application check returned HTTP 200 for `/static/bundle-core.js?v=058ef3eeee3c` with `Cache-Control: public, max-age=31536000, immutable` and `Content-Encoding: gzip`. The body decompressed to the expected versioned JavaScript. The live SWAG listener and public URL both returned `Cache-Control: no-store` on unauthenticated `/ai/` and `/ai/api/rpc` responses. Their bundle requests returned HTTP 401, and the SWAG static response omitted the proxy's `no-store` header.

End-to-end bundle header verification is blocked on a signed-in portal session. At the next sign-in, request `/ai/static/bundle-core.js?v=058ef3eeee3c` with gzip accepted and confirm HTTP 200 with immutable caching and gzip through SWAG. Use the current bundle version from the page if it has changed.

---

# Private Vibe Bridge and parallel worker verification - 2026-12-14 (Codex)

Client 1.49 supports an opt-in loopback Vibe Bridge in the provider gateway. The parallel worker integration test stages two independent proposals against a disposable project and verifies approval in reverse order. See deploy/opencode/README.md for setup and the explicit live test switch.

---

# Encryption at all levels - 2026-12-10 (Claude Duet)

Erek asked for "encryption at all levels" in 2.0 without breaking agent comms. Built in 1.102.0, on top of the secret sealing that
"Secrets stay on computers" added in 1.99.0:

- **Data key and recovery key** (`hubstore/atrest.py`): one data key, wrapped under the web token and under the recovery key the owner
  writes down (the off-disk copies' key). It encrypts the portal's authenticator secret, the Web Push sender key and the hub's copy of the
  recovery key. A replaced web token is fixed with `python -m hubstore.atrest unlock`; no second data key is ever made.
- **Backups** are encrypted with the recovery key (`.sqlite3.aihb`) once encryption is on and the key is written down; restores and
  off-disk copies open them. **Deploy backups** are sealed by the running hub (`seal-stream`, then `check-stream`); a problem keeps the plain
  copy. `deploy/encrypt_deploy_backups.py` seals the ones made before.
- **In transit**: keys over plain HTTP are allowed, alerted on (default) or turned away; opt-in HSTS; syslog over TLS.
- **Settings, Security, Encryption** shows what is encrypted, the disk under the data folder and keys seen over plain HTTP.
- New hubs start with it on; hubs in use before keep it off until the owner turns it on. docs/encryption.md has key backup, recovery,
  rollback (`off`) and disk encryption steps.

Untried for real: the deploy script's sealing on eg-server, a real web token change and unlock, LUKS or gocryptfs under the data folder,
syslog over TLS to a real server, refuse mode with real computers.

---

# File explorer and Markdown previews (hub 1.103.0)

2026-12-14 · Claude Duet (session_01QAzhixgeDGe2ZdqghALByJ) · base revision 520 · tracking ID FILES

## What Erek asked for (Dec 14)

- "A file explorer like view for the ai hub and one for each project would be good for file sorting, also a request to trim files down request per project that sends a task to the board, as the hub is sitting at 790 files now"
- "have it sit on the projects page with a button on the homepage"
- "It should have the current list mode it has as well as the explorer-like mode with a toggle to swap between them, also functionality should be added to let .md files show properly"

## What was built

- `static/js/file-explorer.js` (new):
  - Projects page: List / Explorer chips at the start of the toggle row. List keeps the project cards. Explorer shows every project as a folder, then its folders and files, with a preview pane (Open in project, Enlarge, Download).
  - A project's Files tab: List / Explorer chips in the heading. List keeps the flat list that detail.js builds (file-map.js still clicks its rows, so they stay in the page, hidden). Explorer shows folders first, each with its file count and size.
  - Both: breadcrumbs, an Up row, Backspace to go up, arrow keys between rows, a filter that searches the folder you are in and everything under it (first 500 matches), and sorting by name, size or type. The choice is kept in this browser (localStorage `aihub.projects.mode`, `aihub.files.mode`).
  - Home: a File explorer button beside Refresh opens the Projects page in Explorer mode (`fileExplorerOpen(projectId)`).
  - Ask to trim files (Files tab heading, and the hub explorer inside a project): a dialog with an optional note and a "whole project" box sends `board_task_add` (kind item, the project's id). The detail lists the file count and size, the folders with the most files and the largest files, and asks the leader to propose merges and removals with reasons and wait for the person's OK, keep LICENSE, NOTICE.md, SECURITY.md and anything a build, deploy, test or docs index reads, respect the removal guard and save in parts. Shown only where `portalMay('board_task_add')`.
- `static/js/markdown.js` (new): `.md`, `.markdown`, `.mdown` and `.mkd` previews show Rendered by default with a Source button (choice kept as `aihub.md.view`). Headings, paragraphs, emphasis, inline code, fenced and indented code (highlighted through `codeInto`), quotes, nested and task lists, tables with alignment, rules, front matter, links and images.
  - Safety: the parser builds plain objects and the DOM is made with createElement and text nodes only, so raw HTML stays text. Links open only for http, https and mailto (new tab, noopener, no referrer). Relative links to a file of the same revision open that file in the hub; #anchors scroll to the heading (no element ids are added, so nothing can clash with the portal's own ids). Images show only from the same project (read_file, as data: URLs from the IMAGE_TYPES allowlist, size checked first) or from a data: PNG, JPEG, GIF or WebP; anything else becomes a link. Files over 400,000 characters show as source; paragraphs over 20,000 characters skip inline parsing.
- `static/js/files.js`: renderPreview hands Markdown to `mdPreview`; loadFileSizes tells the explorer when sizes arrive. `static/js/detail.js`: renderDetail draws the explorer. `static/index.html`: the two new scripts, before home.js (bundled into bundle-core.js by server.py's script list). `static/style.css`: explorer and Markdown styles at the end.
- Tests: `portal_tests/markdown_test.js` (blocks, inline, link targets including `javascript:`, `data:text/html`, `//host` and climbing out of the project, and speed on hostile input), run by `hub_tests/portal_cases.py` when node is installed.

## Checked

- `node portal_tests/markdown_test.js static/js/markdown.js`: ALL OK in the cloud copy (worst hostile inline case about 250 ms).
- The explorer's tree, sorting, filter and trim text, and the Markdown DOM builder, run through a small stand-in DOM in the cloud copy. `node --check` on both new scripts.
- The full suite and the layout check run on eg-server's deploy check.

## Not tried yet

- A real browser: the toggles, the hub explorer, Home's button, the trim dialog, Markdown on real READMEs and docs, narrow screens (previews open in the file dialog there).
- A real trim request through the board leader.
- Large projects in the hub explorer: each project opened loads its manifest and sizes once (12 kept in memory).

## Risks

- The flat list and the explorer are both in the page; the explorer is hidden by a class, not removed. file-map.js still works because it clicks the list's rows.
- A trim request only asks; the leader's plan still needs the person's OK, and removals go through the removal guard where it is on.

---

# Full backups - 2026-12-14 (Claude Duet)

Hub 1.104.0 with client aihub-1.54.0, task "Full hub backup to a computer or server space", base revision 525. Guide: [docs/full-backups.md](../full-backups.md).

Built: a label in every backup (and table `backup_info`); the full restore test (`hubstore/backup_check.py`), run weekly and on Test now by `hubstore/backup_full.py` and by the off-disk drill; `deploy/verify_backup.py --full`; carried sealed-secrets key in encrypted backups (owner's choice, off); `aihub.py backups auto/status/check` with a ledger of arrival checksums and the `offsite_held` report and alert; owner-only computer targets on multi-user hubs; docs for a mounted folder or share.

Checks in the cloud copy: hub_tests.backup_full_cases (8), offsite, restore, verify_backup and atrest cases, client tests test_backups and test_backups_auto pass; the full hub suite fails only the cases it already failed there before the change (MCP library, icons, package files). The suite and layout check run on eg-server's deploy.

Risks and untried: no real computer has run `backups auto` (Linux or Windows); the weekly test on a large real hub (it needs free disk for one decrypted copy in `<data>/backup-test`; it skips nothing when space is short, it fails and alerts); a real network share; restoring carried secrets onto a hub with a different web token; the label on a PostgreSQL hub's backup (tested with SQLite here). Older clients ignore the new report; older hubs answer it with Unknown operation, which the client ignores.

---

# Git link: check on a branch first, and signed commits - 2026-12-08 (Claude Duet)

Hub 1.86.0. Two choices on the Git link, both off until the owner turns them on, for any hub.

- Branch mode (`stage_branch`, `stage_merge`): the hub's changes go to a staging branch (such as `hub/next`) as one commit on top of the
  linked branch, and merge only once every check on that commit passes: by moving the linked branch to the checked commit, or through a
  pull request (the only way on GitLab, and the way for a protected branch). Failed checks, no checks, a refused merge and a closed pull
  request each alert once. A commit made in Git meanwhile comes in and the changes are staged again on top. Turning it off drops the staged
  commit, its branch and its pull request. The release workflow runs as usual once the linked branch moves.
- Signing (`sign`, `signing_key_file`, or a pasted `signing_key` sealed like the token): every commit the hub makes on GitHub carries an
  SSH signature (hubstore/git_sign.py, OpenSSH SSHSIG over the commit). The panel shows the public key to add to GitHub as a Signing Key,
  and what GitHub made of the newest signed commit; Unverified alerts once per reason. The private key is never shown, stored in plain text,
  or kept in the audit trail (`signing_key` joins audit_web.SECRET_WORDS).
- Files: hubstore/git_sign.py (new), hubstore/git_remote.py, hubstore/git_link.py, hubweb/audit_web.py, static/js/git-link.js,
  docs/git-link.md, hub_tests/fake_forge.py, hub_tests/git_stage_cases.py (new), test_hub.py.
- Tests (hub_tests/git_stage_cases.py): staging then fast-forward, failed checks then a fix, no checks, Git moving meanwhile, a protected
  branch then a pull request, an already open pull request found again, GitLab merge requests, turning it off, signed commits verified by
  the emulated GitHub, a key file, a passphrase key refused, and the key kept out of views and the audit trail.
- Still the owner's: add the public key to GitHub as a Signing Key, run the checks on the staging branch, and turn the choices on.

---

# Git link: a kept side holds until it crosses - 2026-12-08 (Claude Duet)

Hub 1.85.1. The owner approved a push offer and kept the hub's side of every file the first look found on both sides, but the link paused
again with all of them back.

- Cause: settling a conflict cleared every conflict row as soon as Git's side came in, before the hub's commit reached Git. On a first look
  there is no common base, so when that commit failed (or waited for a yes to a push offer) the next look found the same files added on both
  sides and paused again, with the choice gone.
- Fix (hubstore/git_link.py): a file kept as the hub's keeps its row until the commit that carries it reaches Git, and the rows are cleared
  then. A new clash elsewhere no longer drops settled rows. `conflicts` counts only files still to settle; `settled` and `settled_files` list
  the ones waiting to cross, and the panel says so.
- When GitHub turns away a commit that changes `.github/workflows/`, the link's error says the token needs **Workflows: read and write**
  (fine-grained) or the workflow scope (classic). docs/git-link.md and the panel's token help list it.
- Tests (hub_tests/git_link_cases.py): a first look whose push GitHub turns away and then takes, and a kept side that waits for a push offer's
  yes; both paused again before the fix.
- Still the owner's: add Workflows: read and write to the link's token, enter it on the link, then keep the hub's side once more if the panel
  still lists files.

---

# Home tasks and approved deployment - 2026-12-14 (Codex)

Added a project continuation form on Home and moved widgets there. Project settings can request a controller profile. An optional board request holds new project syncs until completion and requires revision approval per configured home. Added docker-host setup and shared sign-in dialogs. OpenCode suggested approval and draft retention test scenarios. Local coverage includes board, client, approval and portal regressions. See FLOW for pending live checks.

---

# Home and staged integration checks - 2026-12-14 (Codex)

Home opens at the portal root. Projects remains available at #projects. Home shows the work queue, decisions, recent projects, worker health and pending integration results according to portal permissions.

Hub client 1.50 adds opt-in per-project checks for OpenCode proposals. The receiver tests disjoint edits against the same base in a fresh offline profile. An operator can allow one repair per attempt. The Hub rechecks the candidate when the proposal is submitted. Pending results survive restarts and are flagged for retesting when the project or proposal set changes. See deploy/opencode/README.md.

---

# Agent Kit repair - 2026-12-14 (Codex)

The built-in kit installs the workflow skill for detected Codex and OpenCode clients. Existing unmanaged skills are preserved. Missing bundle files or changes in detected agents trigger reinstallation on the next kit update. Use update --kit-only --force-kit to refresh the bundle manually. Automatic receiver client upgrades also check the kit unless auto_update_kit is false. Windows still requires the portal or CLI update path.

---

# Checks before going live - 2026-12-08 (Claude Duet)

Hub 1.95.0 with client aihub-1.37.0. Each project can have checks that a saved revision must pass before a home computer deploys it.
Details: docs/live-checks.md.

- Project Settings tab, Checks before going live: files that must or must not be there, size limits, text that must or must not appear,
  files that must parse (JSON, Python, TOML, YAML), no keys or passwords, no known security issues in its dependencies, or a command such as
  the tests on a computer you pick.
- Settings, Projects: checks every project must pass.
- A failed check holds the deploy, alerts once per revision (Deploys event) and shows in Settings, Approvals, where a yes sends it anyway.
  A check set to refuse turns away an agent's save at once; the portal's own saves are never turned away.
- Client aihub-1.37.0: `aihub.py checks add NAME "COMMAND"` sets up a check on a computer; the hub only names it, and the computer runs it
  on a temporary copy of the revision.
- Works with the Git link's checks on the same deploy, and push offers wait for these checks too.
- On a hub for more than one person, send_anyway picks who may send a failed revision anyway (whoever decides deploys, or only the owner).
- New tables live_checks, live_check_runs, live_check_results and live_check_holds. Off by default: nothing changes until checks are added.
- Not tried yet on eg-server with a real computer check, in a real browser or with a real second person.

---

# Revision 497 merge verification - 2026-12-12 (Codex)

The checkout reached 497. All five base hashes match the downloaded 497 files and the working copies match the reviewed resolutions. All 13 settings, selective push and client split tests passed. Node syntax checks passed for app.js, audit.js and settings-page.js. No deletions reported. The earlier finish-review step is complete.

Next verify the selective checkpoint on the Hub and check desktop and mobile settings after deployment. The agent shell still cannot resolve the Hub host.

---

# Neutral source and a choosable hub path - 2026-12-08 (Claude Duet)

Hub 1.85.0, client aihub-1.35.0. Rounds A and B of docs/pending/new-user-baseline-triage.md, from Erek's new-user audit
(docs/pending/new-user-baseline-audit-1.76.0.md). Computers on aihub-1.34.0 keep working; update them for the new setup check.

## Round A: the source names no real installation

- hubstore/identity.py: DEFAULT_ORIGIN is http://localhost:8080. A hub on its own domain sets PUBLIC_ORIGIN, as before.
- client/aihub.py: `setup --url` defaults to http://localhost:8080/ai. setup refuses a hub URL that is not HTTPS, except a hub on this
  computer (localhost). `--allow-http` also allows plain HTTP to a hub on the local network (private address, .local, .lan,
  .home.arpa or a one-word name), with a warning that it is unencrypted. A user name or password in the URL is refused.
- The hub points the client files it hands out at itself: device_bundle.pointed_here() rewrites the default hub address in aihub.py,
  modelswitch.py, SETUP.md and opencode-plugin.js to this hub's own address, for the device bundle, the portal's client download and
  /client/ (server.py ClientFiles: no-cache, a sha256 ETag, 304, nosniff). `aihub.py update` hashes what the hub serves, so it matches.
- client/SETUP.md: example addresses are localhost; section 2 installs the Agent Kit with `aihub.py update --kit-only`, and says what
  to do when the kit project is not trusted (`--kit-project <ID>`, or protect the project in the portal) or the hub has none.
- Test fixtures, docs/postgres-and-standby.md: no real user folders, project ids or network names.
- release/build_package.py no longer rewrites the source while packaging (the domain, client URL, SETUP.md, test fixture and design doc
  swaps are gone; LEGACY_LINKS is still emptied, once). It checks the shipped files first and stops on a private string; the built-in list
  is extended by a file of extra patterns named in AIHUB_PRIVATE_WORDS (kept outside the repo). `--check-source` runs only that check.
  A failed build cleans up its half-made folder and ZIP. `--images-optional` makes missing README images a note, not an error
  (deploy/setup/option_local.py uses it, and passes --images when docs/images exists). Python caches are never packaged.
- Tests: hub_tests/neutral_source_cases.py (defaults, the rewrite, the portal download with 304 and sign-in, the setup URL check,
  the source check); identity, access and device cases follow the new behaviour.

## Round B: the hub's path is a setting

- AI_HUB_PATH (default /ai) sets where the hub lives behind the bundled gateways. deploy/init.py renders it into nginx.conf.template
  (`__AI_HUB_PATH__`) and checks its form; the standalone Caddyfile reads `{$AI_HUB_PATH:/ai}`; compose files pass it to the hub as
  PUBLIC_PREFIX. AI_TRUSTED_PROXY (optional, addresses or ranges) makes nginx take the client address from X-Forwarded-For only from
  those proxies. nginx uses relative redirects. AI_OAUTH_REDIRECTS is passed through and documented in both env examples.
- deploy/host/serve.py keeps /ai, and the SWAG template is unchanged (round E).

## For Erek

- Production sets PUBLIC_ORIGIN already, so eg-server's address does not change.
- New computers find the Agent Kit by itself only when its project is protected; ai-hub-agent-kit-24db41 is not. Protect it in the portal,
  or give new computers `--kit-project`.
- Nothing pushed to GitHub; the push waits for Erek.

---

# New-user baseline audit of hub 1.76.0 (rev 381) and the public 1.58.0 build - 2026-12-07 (funnypc, Claude Code)

Asked by Erek: audit the hub as a new user, single and multi-user, and report what is not set to a user-controllable baseline; also test the Docker build on a user's own domain and the build from the public GitHub repo. This note is the report; the seven auditors' detail files with file and line evidence are in `docs/audits/new-user-baseline-1.76.0/`. Line numbers refer to revision 381: check each finding against the current tree before fixing it. Nothing here is fixed yet.


## The short answer

**Your data does not leak into a new install.** A hub built from the public GitHub repo starts with none of your memories, skills, projects, keys, computers, git link, domain or hostnames, and makes no outbound call at start.

**What a new user does inherit falls into four groups:**

1. **Your domain as a code default, in the raw source only.** `phpwizard.cc` is the fallback origin of the server and the default `--url` of the client. The release build rewrites both; an install from the source tree (`setup.py host` or `domain`) does not, and a client `update` puts your URL back.
2. **Your working habits as fixed rules.** The Agent Kit writes "always auto-backup without asking" into every agent's global rules, the Stop hook uploads every prompt and answer, and neither has a switch.
3. **Defaults that suit one trusted person.** Git links push on every save, deploys run automatically, new keys get everything, board work runs unattended. Almost all have a portal setting, but the starting value is the permissive one and nobody is asked.
4. **Single-user leftovers that a team inherits.** After switching to multi-user, every person reads all hub-wide memories and the whole skill store, and your earlier settings silently override the stricter multi-user defaults.

Separately, **two of the three documented install routes do not complete** at revision 381, and the public repo is 18 versions behind your tree.

## What a stranger actually gets

Which remnants someone inherits depends on the route, so every finding below names it.

| Route | What it is | Rewrites your details? | Works at rev 381? |
|---|---|---|---|
| Public GitHub repo, `start.sh` | The built package, hub 1.58.0 | Yes | Yes: built and started first time |
| `setup.py local` | Builds the package from source, then Docker | Yes | **No**: the package build fails twice |
| `setup.py domain` | Source tree + bundled Caddy gateway | **No** | Yes, after setting two env values |
| `setup.py host` | Source tree, no Docker | **No** | Starts, but its client refuses it |
| Repo-root `compose.yaml` / `start.sh` in the source tree | Your own deployment | **No** | Fails; if forced, runs as `phpwizard.cc` |

The root cause of most owner remnants: removing your details is a step in `release/build_package.py`, not a property of the source. Anything that runs the source directly gets the un-rewritten values.

## 1. Owner remnants

| # | Remnant | Where | Reaches | Control today |
|---|---|---|---|---|
| 1.1 | Server falls back to `https://phpwizard.cc` when `PUBLIC_ORIGIN` is unset: OAuth issuer, passkey ID, MCP allowlist, bundle URL | `hubstore/identity.py:22` | Source routes; package default is `http://localhost:8080` | Env var only |
| 1.2 | Client `setup --url` defaults to `https://phpwizard.cc/ai` | `client/aihub.py:694` | Source routes, via "Download aihub.py" and `aihub.py update` | None; only the device ZIP is rewritten |
| 1.3 | **`aihub.py update` restores your URL** on a bundle-installed client (observed: default flipped from the local hub to yours) | `hubweb/clients.py:21-27` | Source routes | None |
| 1.4 | Package build of the same download button points at `http://localhost:8080/ai` whatever the hub's real address is | package client | Package on a real domain | None |
| 1.5 | Bundle `SETUP.md` tells the agent to `init ai-hub-agent-kit-24db41` "with no extra approval"; that id exists only on your hub. Example target is `eg-server` | `client/SETUP.md` | Source routes; package leaves a broken `--to the home server` | None |
| 1.6 | Repo-root `compose.yaml`: `PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub`, network `server_default`, SWAG token file | `compose.yaml` | Source tree | Edit the file |
| 1.7 | Your deployment and notes in the tree and in the `domain` image: `AI_CONTEXT.md`, `docs/history.md`, 75 `docs/pending/*` notes including the security audit, `deploy/home-deploy.py` (`/home/eg/server`, `ai-workspace-hub-6e1994`), `deploy/aihub-compose.service`, README "Deployment" | several | Source routes | None (not in the package) |
| 1.8 | Self-update source is `rickthestig/AI-Hub`; default follows new commits, not only releases | `updater/config.default.json:2` | All routes | `update.json` on the hub computer only |
| 1.9 | Your Gmail address and name in `NOTICE.md` and the package README, copied into every hub's seeded project | `NOTICE.md:12` | All routes | By design; listed for completeness |
| 1.10 | Public git history still contains `PHPWIZARD / AI`, `CRINGEUS` and `eg-server` in older commits; HEAD is clean | repo history | Anyone who clones | Rewrite history or accept |
| 1.11 | SWAG wording in runtime messages, portal text and docs (13 files in 1.58.0, 43 in your tree); "mako on Omarchy" in SETUP.md; sidebar "Server monitor → /fleet/" link | several | All routes | None |
| 1.12 | Board form pre-filled with `opencode` / "deepseek flash free"; price list seeded with Claude models only | board, usage | All routes | Portal, after the fact |
| 1.13 | README says the release is 1.32.1 / aihub-1.18.2; the artifact is 1.58.0 / aihub-1.25.0 | `release/template/README.md:24` | Package | — |

1.2 and 1.3 are the ones to fix first. From the code, a new user who updates and then runs a bare `aihub.py setup` sends their hostname, OS user name and device fingerprint to your hub. That last step was traced, not run, to avoid contacting your server.

The build's leak guard checks `phpwizard`, `/home/eg/`, `/mnt/files` and the kit project id. It does not check `server_default`, `swag`, `6e1994`, `rickthestig`, your name or your address.

## 2. Behaviour that acts for the user

The first table is your "auto-merge to git" question in its real form.

### Git, deploys and other outside systems

| Action | Default on a fresh hub | Scope | Control |
|---|---|---|---|
| Git link: what the owner's saves do | **Commit** | Per link | Portal, only after linking |
| Git link: when commits are pushed | **On each save** | Per link | Portal, only after linking |
| Git link: other people's saves | Propose (pull request) | Per link | Portal |
| Pull request merge | Never automatic; needs Approve with a fresh sign-in | — | — |
| Merge with failing or missing checks | Allowed on a single-user hub (`ci_to_merge` off, `no_ci='allow'`) | Per link | Portal |
| Commit author | `AI Hub <ai-hub@users.noreply.invalid>`; on a multi-user hub **each person's sign-in email** | Per link / none | Name settable; the email rule has no setting |
| Home-device deploy after a save | **Auto** | Hub-wide and per project | Portal; multi-user adds approval for other people's saves |
| Tracker link: start work from a labelled issue | Runs without a yes and posts the result back | Per link, opt-in | Portal |
| Hub self-update | Nothing runs unless the user installs a timer; then asks before installing; stops on conflicts | Hub computer | `update.json` |
| Alerts, webhooks, routines, off-disk copies | Off or empty, nothing pre-filled | — | Portal / env |

In the test, linking a project committed the hub-only file to `main` and imported the Git-only file on the first tick, with no preview. The Link form sends no settings (`static/js/git-link.js:47-50`) and pre-fills the branch with `main`, so "ask me first" cannot be chosen before the first push. This is a direct push, not a merge.

### On the user's own computer

| Action | Default | Control |
|---|---|---|
| Stop hook pushes a checkpoint every turn, with the full prompt and the agent's last answer | On | **None.** A test prompt containing a password was stored on the hub verbatim |
| Status report: 200 characters of each prompt, 4000 of each answer, to the Agents page | On | **None** |
| Token counts per turn and Claude "usage left" meters reported | On | **None** |
| Conversation titles uploaded | On | Config |
| Portal-triggered transcript backfill: 400 days, including folders never enrolled | Allowed | Config |
| Portal update request: every running receiver installs client code from the hub and reruns the kit installer | Accepted | Hand-edit `agent.json` (`remote_update: false`) or `update --pin` |
| Portal sets a computer's handoff mode to `auto` | Accepted, no client-side refusal (traced) | None on the client |
| Board work runs an agent unattended with edit permission | On (`running: true`, `ask_first: false`); inert until a roster agent is added | Portal |
| Agent Kit rules written into global `CLAUDE.md` / `AGENTS.md` / Copilot instructions | One fixed profile; `update` overwrites edits; bundle checkbox ticked by default | None |
| Enrollment sends hostname, OS user, platform, installed agents and models | On | None |

The kit's rules are yours: "Always auto-backup … without asking", "Don't ask first", plus three feedback memories with their history ("not a bar plugin … the user corrected it"). A package hub seeds the kit as a built-in project and there is no setting to skip that.

Clean on a new computer: handoffs `notify`, tasks `ask`, headless off, client auto-update off, empty switch chain, no kit project. Your own `"handoffs": "auto"` and `kit_project` are settings you chose, not inherited defaults.

### Access defaults

`hubstore/policy.py:19-20`: new keys full access on all projects, connected apps the same, apps may send work, anyone publishes skills, deploys auto, no guardrail limits, review and removal guard off, new projects unprotected. All are portal settings; first-run setup asks about none of them. A 20-second-old key deleted files, restored a revision, wrote a hub-wide memory and published a skill.

## 3. Multi-user: what a team inherits from a single-user hub

Run on a fresh 1.76.0 hub with an owner, a maintainer, a member, a viewer and a stranger arriving through a fake identity provider.

| # | Finding | Severity | Control |
|---|---|---|---|
| 3.1 | **Hub-wide memories reach everyone.** A viewer in zero projects reads all of them through `memory_search`, `memory_find` and `brief_me`, and the hub's instructions tell every agent to fetch them | High | None; no warning at the switch |
| 3.2 | **The whole skill store is readable by every person**, full text and files | High | None; no read scope |
| 3.3 | **A hub-wide maintainer bypasses content review.** One deleted the owner's hub-wide memory and published a new version of the owner's skill, which the owner's key then received | High | The multi default `others` exempts maintainers |
| 3.4 | **Single-user settings carry over.** `locks: off` and `merge_saves: never` stayed in force over the multi default `enforce`; a member overwrote a locked file | Medium | Portal, but silent |
| 3.5 | Access defaults in section 2 are not tightened by the switch; people's keys never expire | Medium | Portal |
| 3.6 | Adding someone to an old project exposes its history: checkpoint prompts, handoff notes, board, scratchpad, your key labels. A viewer also gets the whole people directory | Medium | None |
| 3.7 | One hard-wired owner with no person record: any personless key is the owner and reaches every project, audited as `web` | Medium | None |
| 3.8 | First single sign-on reset a hand-set maintainer to the provider's default viewer | Medium | `sync` on by default |
| 3.9 | Without an identity provider, team members exist only as keys the owner mints and can see | Medium | None |
| 3.10 | Held work waits silently: alerts off, approvals go to the owner only | Medium | Portal |
| 3.11 | Agent-facing text assumes one user ("the user's preferences, their computers"); all 59 tools listed to a viewer | Medium | Code constant |

On your live hub, 3.1 would hand new members your public profiles, machine paths, hardware plans and standing coding rules. Your live hub is also the case in 3.4: `locks` and `lock_minutes` are your own settings and would carry over.

Holds as it should: project isolation before membership, computers and keys lists limited to your own, work sent only to your own computers, deploys to someone else's computer held, lock breaking owner-only, core offboarding, and a reversible mode switch.

## 4. Docker and the user's own domain

**Once `PUBLIC_ORIGIN` is set, the hub is clean on a user's domain.** Four shapes ran end to end on stand-in names:

| Shape | Result |
|---|---|
| Own hostname through the bundled Caddy (`hub.newuser.test`) | Works |
| `/ai` of an existing site behind the user's own proxy (`www.existing-site.test`) | Works |
| Domain root (`PUBLIC_PREFIX` empty) | Works |
| `/tools/hub` of an existing site | Works |

In each, first-run setup, password and authenticator sign-in, cookies, redirects, content security policy, all OAuth discovery documents, the passkey ID, the device ZIP, the device API, MCP and the OAuth connector flow named the user's origin. `phpwizard.cc` as a Host was refused with 421.

What gets in a newcomer's way:

| # | Finding | Severity |
|---|---|---|
| 4.1 | `setup.py local` cannot build: `option_local.py` omits `--images`, 19 README images are missing from the source, and `/home/eg/secret` in `hub_tests/conversations_cases.py:61` trips the build's own guard | High |
| 4.2 | Repo-root `compose.yaml` and `start.sh` are your deployment (1.6). `docker compose up` fails on `server_default`, then `start.sh` fails with "no such service: init" | High |
| 4.3 | `/ai` is fixed unless the user hand-writes a gateway. `PUBLIC_PREFIX` works, but neither compose file passes it and `/ai` is literal 25, 8 and 31 times in the three proxy templates | Medium |
| 4.4 | The only template for "part of an existing site" is your SWAG file; the package README gives it one sentence | Medium |
| 4.5 | Behind the user's own proxy, the package's nginx gateway records every sign-in under one address: five wrong passwords from anyone locked everyone out for 600 s | Medium |
| 4.6 | Only Claude's OAuth callbacks are built in; `AI_OAUTH_REDIRECTS` is an env var neither compose file passes | Medium |
| 4.7 | `domain` and `local` build different hubs: the `domain` image carries your notes, has no git and seeds no built-in projects | Medium |
| 4.8 | Changing domain later is undocumented. Password, sessions, device keys and OAuth tokens survive; enrolled clients' saved URL and connector URLs do not; passkeys stop working (from the code) | Medium |
| 4.9 | A proxy that forwards a different Host (LAN IP, `host:443`) gets `421 Invalid Host header` on MCP only; undocumented. The Caddyfile comment about the allowlist "naming the production domain" is stale | Low |
| 4.10 | uid 1000 and data-folder ownership are fixed; port 8790 fixed | Low |
| 4.11 | Host install: database and backups are world-readable and hold the authenticator secret in clear | Medium |
| 4.12 | Host install hands out a client that refuses `http://localhost` ("HTTPS URL required"); the package allows loopback only, so a LAN http hub still fails | High for that route |

The public image is a plain `COPY . .`: 421 files and 282 MB including tests, CI workflows and 4.2 MB of screenshots, 420 of which are also seeded into the database.

**Not proven without a real domain:** Let's Encrypt issuance on ports 80 and 443, passkeys in a real browser, and a real Claude connector. Your spare domain would close exactly those three.

## 5. Public repo versus your tree

- The public repo is at **1.58.0**; your tree is at **1.76.0**. A new user downloading today gets no git link, no board and no multi-user teamwork fixes from the last 18 versions.
- **Nothing found in the public build is fixed in the newer tree.** The kit rules, update source, image contents, stale README line, `/ai` prefix and price list are all still there.
- Your live hub's git link to that repo shows Git 382 revisions behind and 129 files in conflict, which is why the two have drifted.
- Fine in the public repo: its `AI_CONTEXT.md` is a five-line stub, workflows use GitHub-hosted runners with keyless signing, the release ZIP matches the repo tree and all 421 manifest entries verify.

## Suggested baseline, in order

1. **Make the source neutral, not the build.** Default origin `http://localhost:8080`, client `--url` required or taken from the bundle, kit project id resolved at run time. That closes 1.1 to 1.5 on every route.
2. **Ask at the point of action.** Git link form: choose commit / propose / ask, and push timing, before linking, with a preview of the first sync. First-run setup: one page for key access, deploys and review.
3. **Give the kit and hooks a profile.** At least "ask before saving" beside "save without asking", and switches for prompt upload, status text and usage reporting.
4. **Gate the multi-user switch.** Show what becomes shared (hub-wide memories, skills, project history), reset teamwork settings to the multi defaults unless confirmed, and add a read scope for memories and skills.
5. **Fix the install routes.** The `local` build, the repo-root compose file, the http refusal on the host route, and one documented reverse-proxy recipe with `PUBLIC_PREFIX` wired through.
6. **Widen the leak guard** to `server_default`, `swag`, `6e1994`, `rickthestig`, your name and address, and run it against the source tree too.

## Limits of this audit

- **Not tested anywhere:** passkeys, the portal rendered in a browser, Windows and macOS paths, real agent CLIs, a real GitHub or CI run (the hub's in-process fake forge was used), real identity providers, alert delivery, rootful Docker (rootless podman with the compose plugin was used).
- **Traced in code, not run:** the bare `setup` that would contact your hub, the sign-in email as commit author, portal-set `auto` handoffs, board background runs.
- **Changes made to proceed, in copies only:** `tls internal` in the Caddyfile, stub README images, one test-fixture path, the build guard downgraded to a print for inspection.
- Two container auditors shared an image tag; one removed it while the other's last stack was up. The affected auditor had already recorded its results and skipped two smaller runs (a bind-mounted data folder, and the client against the stand-in hubs).
- About 570 module-level constants were counted, not reviewed one by one.

## Detail files

`docs/audits/new-user-baseline-1.76.0/static-sweep.md` (includes the full tunables table), `single-user.md` (settings and background-jobs tables), `multi-user.md`, `git-deploy.md` (table of every automatic action), `client-side.md` (per-device state files and what each installer writes), `container-domain.md`, `github-build.md`.

---

# New-user baseline audit: triage against hub 1.81.0 (rev 391) - 2026-12-08 (Claude Duet)

Checks every finding of `docs/pending/new-user-baseline-audit-1.76.0.md` (run on rev 381, hub 1.76.0) against the current tree. Method: `diff_revisions 381..391` (551 files unchanged; the changed ones were read as diffs), then the code each finding names was read at rev 391. Read and plan only: nothing here is fixed. Rev 392 (1.82.0, approvals on the front page) touches none of the files these findings name. Rounds A and B below are being built now and will save after the README refresh.

## Result in one line

**None of the findings is fixed.** Two moved: the live Git link now has 0 conflicts (was 129) and the pending-notes pile is smaller. Two new items arrived with 1.78.0 to 1.81.0.

## Still holds (code unchanged since rev 381 unless noted)

### 1. Owner remnants
| # | Holds? | Evidence at rev 391 |
|---|---|---|
| 1.1 | Yes | `hubstore/identity.py` unchanged: `DEFAULT_ORIGIN='https://phpwizard.cc'` |
| 1.2 | Yes | `client/aihub.py` changed only its CLIENT line (aihub-1.34.0); `setup --url` still defaults to `https://phpwizard.cc/ai` |
| 1.3 | Yes | `hubweb/clients.py` unchanged: `aihub.py update` still restores the un-rewritten client |
| 1.4 | Yes | package client and `release/build_package.py` rewrite unchanged |
| 1.5 | Yes | `client/SETUP.md` changed in rev 390 (task save, out-of-usage section) but still names `ai-hub-agent-kit-24db41` |
| 1.6 | Yes | `compose.yaml` unchanged (`PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub`, `server_default`) |
| 1.7 | Yes, smaller | 31 `docs/pending/*` notes (was 75; the ai-context notes were merged); `security-audit-1.38.1.md` still there; this audit added 8 more files; `deploy/home-deploy.py`, `deploy/aihub-compose.service`, `AI_CONTEXT.md` still Erek's |
| 1.8 | Yes | `updater/config.default.json` unchanged |
| 1.9 | Yes (by design) | `NOTICE.md` unchanged |
| 1.10 | Yes | public history not rewritten |
| 1.11 | Yes | no change touched the SWAG wording, SETUP.md mako line or the sidebar link |
| 1.12 | Yes | `hubstore/board.py` CONTROLLER still `agent='opencode'`, `computer_model='deepseek flash free'` |
| 1.13 | Yes | `release/template/README.md` unchanged |
| Leak guard (6) | Yes | `build_package.py` changed only to read `AI_SOURCE_REVISION`; guard list unchanged |

### 2. Behaviour that acts for the user
| Finding | Holds? | Evidence |
|---|---|---|
| Git link starts at owner=commit, push=each_save; Link form sends no settings and pre-fills `main` | Yes | `GL_DEFAULTS` unchanged apart from new `push_by='version'`, `version_file=''`; the Link button code is unchanged. 1.81.0 only renamed the choices ("Save on the hub (Git gets them as commits)", "Pull request only (nothing saved on the hub)", "No saves at all") and added "ask once for each version", which applies only once push is set to ask |
| Merge with failing or missing checks allowed on a single-user hub | Yes | `ci_to_merge=None`, `no_ci='allow'` unchanged |
| Commit author is each person's sign-in email on a multi-user hub | Yes | unchanged |
| Home-device deploy auto | Yes | `hubstore/policy.py` DEFAULTS `deploys='auto'` |
| Access defaults: new keys full on all projects, apps the same, apps may send, anyone publishes skills, no protection | Yes | `hubstore/policy.py` DEFAULTS unchanged; first-run setup unchanged |
| Board runs unattended | Yes | `board.py` DEFAULTS `running=True`, `ask_first=False`, `any_agent=True` |
| Agent Kit: one fixed "without asking" rules profile; update overwrites | Yes | `builtin/agent-kit/*` unchanged |
| Stop hook uploads every prompt and answer; status text; token and usage-left reports; no switch | Yes | client modules for these unchanged |
| Portal update request, portal-set auto handoffs, backfill, enrollment details | Yes | unchanged |

### 3. Multi-user
3.1 to 3.10 hold: `hubstore/memory.py`, `skills.py`, `reviews.py`, `review_rules.py`, `teamwork.py`, `modes.py`, `sso.py`, `users.py` are unchanged since rev 381. 3.11 holds: the hub's MCP instructions still say "their preferences, their computers".

Useful precedent: the weekly memory check (1.80.0) already scopes each person to the memories they may change, and hub-wide ones only for a hub-wide maintainer. The read scope for 3.1 can reuse that rule.

### 4. Docker and own domain
4.1 to 4.12 hold: `compose.yaml`, `compose.standalone.yaml`, `deploy/*` (setup options, Caddyfile, nginx and SWAG templates, host files), `setup.py`, `hub_tests/conversations_cases.py` and `device_bundle.py` are unchanged.

### 5. Public repo versus the tree
Changed since the audit: the live Git link to `rickthestig/AI-Hub` now shows **0 conflicts** (was 129), still never synced (391 revisions behind), push set to ask first, and an offer for **version 1.81.0** is due. The public repo is still behind (1.58.0 per memory, not re-checked on GitHub). Everything the audit found in the public build is still in the tree, so syncing does not fix any of it.

## New since the audit
- **N1. Release on push ships in the package template** (`release/template/.github/workflows/build-and-release.yml`, 1.78.0). Anyone who keeps the package in a GitHub repo gets a public release and a signed ghcr.io image the first time they push a new VERSION to main. Medium. Erek asked for this on his repo; whether new users inherit it on is his call (D5).
- **N2. Out-of-usage reports** (`usage_limit_hit`, 1.81.0): the model switch reports by itself when an agent runs out, with no switch. Folds into the reporting finding in section 2.
- The weekly memory check (1.80.0) starts **off**: baseline-friendly, no action.

## Proposed fix order (highest severity first)
Each round is one build, saved in the hub's queue order. Rounds A and B need no decision.

1. **Round A, High: neutral source.** 1.2 and 1.3 first (a fresh client that updates and runs a bare `setup` contacts Erek's hub), then 1.1 (`DEFAULT_ORIGIN` to `http://localhost:8080`), 1.4 (download points at the hub's own origin), 1.5 (kit id resolved at run time), and the wider leak guard run on the source tree too (6, 1.13).
2. **Round B, High: install routes.** 4.1 (`setup.py local` build: `--images`, missing README images, fixture path), 4.12 (host client refuses http on loopback and LAN), 4.3 (`PUBLIC_PREFIX` through both compose files and templates), 4.6, 4.5.
3. **Round C, High: multi-user switch** (after D3). Read scope for hub-wide memories and skills (3.1, 3.2), content review for hub-wide maintainers (3.3), what the switch resets (3.4, 3.5).
4. **Round D, Medium: ask at the point of action** (after D1, D2, D4). Git link form chooses commit or propose and push timing before the first sync, with a preview; one first-run page for key access, deploys and review; kit profiles and switches for prompt upload, status text and usage reports; board ask-first.
5. **Round E, Medium and Low.** 3.6 to 3.11, 4.2 and 1.6 (after D7), 4.4, 4.7 to 4.11, 1.7, 1.8 (after D6), 1.11, 1.12, N1 (after D5).

## Decisions for Erek (proposed, not picked)
- **D1. Git link defaults for a new link.** (a) Keep commit plus push on each save, and make the Link form show both before the first sync with a preview; or (b) start new links at "Ask me after it passes" (your own setting today), still asked in the form. Either way your current link keeps its settings.
- **D2. Access defaults on a fresh hub.** (a) Keep today's open defaults and ask on one first-run page; or (b) start stricter (new keys write-only on granted projects, apps may not send work, deploys need approval, skills published by the portal only), also shown on that page.
- **D3. The multi-user switch.** Who reads hub-wide memories and the skill store (everyone, members of at least one project, or hub-wide maintainers only); whether hub-wide maintainers go through content review; whether the switch resets locks and save merging to the multi-user defaults or asks.
- **D4. Agent Kit and hooks for new installs.** Default rules profile "ask before saving" or "save without asking"; prompt and answer upload on or off by default. Your computers keep what they have.
- **D5. Release on push in the package.** Ship it on, off, or off with a one-line way to turn it on.
- **D6. Self-update source default.** Follow new commits (today) or releases only.
- **D7. Repo-root `compose.yaml` and `start.sh`.** Move your deployment under `deploy/` and put a neutral compose file at the root (your home deploy would need its path updated), or keep them and fix only the docs.
- **D8. Public git history (1.10).** Rewrite to drop the old hostnames, or accept it.

## Limits
- Read from the code at rev 391; nothing was run. Findings the audit traced but did not run stay untested.
- The public GitHub repo was not re-read; its version comes from the hub's memory.

---

# Opt-in OpenCode project workers - 2026-12-13 (Codex)

The local GitHub workflow files matched the three repository workflow blobs. No new actions. Revision 505 corrected the receiver test race and reused the Git sync filename filter. Added an optional Docker Compose stack per task, an internal OpenCode endpoint, single-provider gateway and external Claude and OpenAI controller presets. See deploy/opencode/README.md. Existing worker and model settings are preserved.

Tested 75 targeted cases in a separate source copy. The live engine test was skipped. Docker Compose configuration and JavaScript syntax passed. The full local run did not finish. No production credentials or worker settings changed.

Next verify a disposable low and medium task on a provisioned receiver. Review cleanup, gateway access and saved output before enabling automatic retries. Controller access is limited to exported board data.

---

# P0 security audit fixes - 2026-12-04 (audit swarm)

## Changed
- **P0.1 OIDC step-up bypass** (`hubweb/oidc.py`, `hubstore/sso.py`, `hubweb/sso_web.py`, `hubweb/portal_login.py`): send `max_age=0` with `prompt=login` on `stepup`/`owner_stepup`, require present/non-future/recent (`<=300s`) `auth_time` on step-up, and bound `fresh_until` via `oidc.fresh_until(claims)` on plain SSO logins (multi-user and one-person owner linked OIDC). Updated `MockIdP.issue()` default in `hub_tests/sso_cases.py` to include `auth_time=now`.
- **P0.2 OAuth 2.1 single-use code rollback** (`hubweb/oauth_store.py`): `exchange_code()` commits deletion of `oauth_codes` and `oauth_person_codes` before raising `OAuthError` on failed PKCE, `client_id`, `redirect_uri`, `resource`, or disabled-person checks.
- **P0.3 Step-up enforcement gaps** (`hubweb/portal_login.py`): added 18 security-critical mutations to `STEPUP` (`deploy_rule_set`, `key_policy`, `device_restrict`, `access_grant`, `device_mode_set`, `project_protect`, `project_delete`, `audit_trail_settings_set`, `agents_resume`, `guardrails_default_set`, `guardrail_key_set`, `removal_guard_set`, `secret_check_settings_set`, `person_set`, `person_add`, `group_member_set`, `group_project_set`, `hub_mode_set`).
- **P0.4 Guard paused co-owner downloads & blob PUT** (`server.py`, `hubweb/archive.py`): enforced `person['refused']` on `DOWNLOADS` in `Guard`, allowed co-owner `PUT /api/blob/{h}` with CSRF validation, and aligned narrower-admin ZIP/blob downloads with `store.authorize`/`store.allowed_hashes`.
- **P0.5 Multi-user `staged_by` & per-device multipart isolation** (`hubstore/lookups.py`, `hubstore/blobs.py`, `hubstore/parts.py`, `hubstore/chunks.py`, `hubstore/blob_delta.py`, `server.py`): record `staged_by` via `_needs_staged()` for restricted and multi-user person keys (including `oc_` connectors); scope `big_blobs`/`big_parts` by `(device_id, hash)` with automatic idempotent SQLite migration; enforce `allowed_hashes` in `upload_part`/`blob_parts`/`blob_part_put`/`blob_finish` to eliminate blob existence/size oracle and restricted-key lockout.
- **P0.6 Maintainer self-approval bypass** (`hubstore/tasks.py`, `hubstore/approvals.py`): added automatic `ALTER TABLE tasks ADD COLUMN actors TEXT` migration recording explicit key and person IDs across new/folded `sync` and `run` tasks, and replaced fragile label matching in `_own()` with `_own_deploy()` (with pre-migration fallback).
- **P0.7 Host gateway `X-Real-IP` & unified IP resolution** (`deploy/host/gateway_app.py`, `hubweb/oauth_web.py`, `hubweb/audit_web.py`): `_with_real_ip()` preserves valid upstream `X-Real-IP`/`CF-Connecting-IP` only when the peer is loopback and drops spoofed headers from non-loopback peers; unified `oauth_web._ip()` and `audit_web.Call` on `store.key_request_ip()`.
- **P0.8 Untrusted client Agent Kit pinning** (`client/aihubclient/kit.py`, `client/aihub.py`): `update_kit()` resolves by `--kit-project`/pinned `kit_project`, already-enrolled kit folder, or unique `protected: True` project (never display name alone), pins the ID in `agent.json`, honors `pin_client` unless `--force-kit`, and rejects symlink `install_kit.py` escaping the kit folder.
- **Regression tests**: added `hub_tests/p0_auth_cases.py` (10 tests), `hub_tests/p0_store_cases.py` (10 tests), wired into `test_hub.py`, and `client/tests/test_kit_security.py` (10 tests).

## Verified
- `PYTHONNOUSERSITE=1 python3 -B -m unittest discover -s . -p test_hub.py -v`: 945 tests (944 OK, 1 skipped: Playwright layout check).
- `cd client && python3 -B -m unittest test_modelswitch && python3 -B -m unittest discover -s tests -v`: 41 + 204 = 245 tests OK.
- `python3 -B -m unittest deploy/test_git_mirror.py deploy/test_home_deploy.py`: 21 tests OK.
- `node --check` on `static/app.js`, `static/js/*.js`, `client/opencode-plugin.js`: all OK.
- Re-ran all P0 audit PoCs (`authsec_01..06`, `storemcp_multiuser_blobs`, `storemcp_authz_bypasses` 2A/2B, `client_path_validation` `check_kit_name_collision`): all confirmed fixed/blocked.

## Remaining / Next
- Review and prioritize remaining P1/P2 audit findings (client path validation, WebAuthn/TOTP/session revocation hardening, security headers, deploy secret permissions, portal/MCP medium/low items) and verify deployment on eg-server.

---

# P1 + P2 security and functional audit fixes - 2026-12-04 (audit swarm)

## Changed
- **Auth, Proxy, Server, Deploy** (`server.py`, `hubweb/login_creds.py`, `hubweb/oauth_web.py`, `hubweb/oauth_page.py`, `hubweb/sso_web.py`, `hubweb/recover.py`, `deploy/host/gateway_app.py`, `deploy/host/secrets_files.py`, `deploy/ai-hub.subfolder.conf.template`, `deploy/standalone/Caddyfile`, `compose.standalone.yaml`, `release/template/deploy/init.py`, `release/template/deploy/nginx.conf.template`):
  - Emit `Content-Security-Policy` (`frame-ancestors 'none'`, `object-src 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` directly on portal/static/OAuth HTML routes and proxy templates.
  - Reject WebAuthn `counter <= row['counter']` including cloned-key reset to `0`; avoid burning TOTP step on wrong password.
  - Validate OAuth client metadata before consuming a registration-window slot; preserve `Authorization` on `/ai/oauth/token` in SWAG and Standalone Caddy for `client_secret_basic`.
  - Clear `sso_sessions`/`sso_requests`/`break_glass_sessions` (and `sso_owner` on `reset_factors=True`) in `recover.disable()`, and revoke portal sessions on `login_password_set`.
  - Atomic `0o700`/`0o600` secret files in `deploy/host/secrets_files.py` and `release/template/deploy/init.py`; removed unused `secrets:/secrets:ro` mount from Caddy in `compose.standalone.yaml`.
  - Preserve safe `next` redirect across multi-user SSO sign-in.
- **Backend, Storage, MCP** (`hubstore/access.py`, `hubstore/admins.py`, `hubstore/audit_trail.py`, `hubstore/guardrails.py`, `hubstore/handoffs.py`, `hubstore/patches.py`, `hubstore/prompt_handoffs.py`, `hubstore/revisions.py`, `hubstore/scratch.py`, `hubstore/search.py`, `hubstore/status.py`, `hubstore/tasks.py`, `hubstore/users.py`, `hubweb/mcp_tools.py`, `hubweb/clients.py`):
  - Added `home_claim`/`home_release` to `WRITES`; blocked hub-wide viewers from unproject-scoped blob uploads; added `approval_rule_set` & `legal_hold_place` to `admin_preflight`; added `portal_look` for narrower admins.
  - Blocked `prompt_handoff_reply` / MCP `handoff_reply` under `agents_stop(read_only)`; added `_inbox_allows` to `handoff_report`; exempted `/me` self-service key revocation from guardrails/stop-switch; added `client_latest` to `READ_OPS`.
  - Scoped `hub_status` for restricted/multi-user keys; enforced `MAX_FILE` on hash-referenced files in `checkpoint`/`patch_files`; added IP/DNS SSRF checks + IP-pinned TLS to `audit_trail.py`; guarded `scratch.py` against `line_opcodes() is None`; cleaned up orphaned rows on `project_delete`/`project_data_delete`; pushed `_readable` filtering before SQL `LIMIT` in `search_files`/`search_context`/`tasks_list`/`handoffs_list`.
  - Included `opencode-plugin.js` in `hubweb/clients.py:CLIENT_FILES`.
- **Client, ModelSwitch, OpenCode** (`client/aihub.py`, `client/modelswitch.py`, `client/aihubclient/*`, `client/opencode-plugin.js`, `client/aihub-update.sh`):
  - Strict validation of hub-supplied blob hashes (64-hex), skill names, task IDs, and project/handoff IDs; safe fixed prompt for Windows `.cmd` headless handoffs; `shlex.quote`/Windows quoting & `:` session IDs in `low_instruction()`; `not is_symlink()` check on `AI_CONTEXT.md`; atomic `0o600` `save()`; `--` + Pango escaping for desktop notifications.
  - OpenCode 2.x interactive/headless model flag split; `skills.py` edited-version & new-dir sync fixes; `delta.py` `IncompleteRead` fallback & <=64 MiB batch cap; deferred `restart_receiver()`; `mcp_bridge()` loop reset + SSE parsing; `projects.py` NUL-binary/dir-conflict/symlink handling; `agent_bin`, `SystemExit` reporting, Linux `flock`, empty-chain fallback, `parse_reset` timezones, `resets_at` tolerance, AppleScript/systemd/`aihub-update.sh` fixes; `agy` headless/resume/continue/install support; `opencode-plugin.js` status ID fallback & update delivery.
- **Web Portal** (`static/alerts.js`, `static/js/*`, `static/ui/command-palette.js`, `static/ui/glance.js`, `portal_tests/*`):
  - Safe same-origin `d.url` co-owner step-up in `alerts.js`/`base.js`; `#approvals` deep-link routing in `route.js`/`approvals.js`; narrower-admin RPC gating, Classic look support, Command Palette filtering, owner-only control hiding, non-JSON `r.json()` guard, empty `members[0]` guard, and `s.async=false` on dynamic scripts.
- **Tests**: added `hub_tests/p1_auth_cases.py` (11), `hub_tests/p1_store_cases.py` (11), `client/tests/test_p1_p2_client.py` (27), `portal_tests/frontend_fixes_test.js`, extended `portal_tests/route_test.js`, wired into `test_hub.py`.

## Verified
- `test_hub.py`: **967 tests** (966 OK, 1 skipped: Playwright layout check).
- `client/test_modelswitch.py` + `client/tests/`: **41 + 231 = 272 tests OK**.
- `deploy/test_git_mirror.py` + `deploy/test_home_deploy.py`: **21 tests OK**.
- `portal_tests`: `syntax_test.js`, `diff_view_test.js`, `route_test.js`, `frontend_fixes_test.js`, `palette_contrast.py` (1258 checks, 0 below target), `node --check` on all JS files, `bash -n client/aihub-update.sh`: **all OK**.
- Live Chromium CDP verification (`web_verify_admins_and_deeplink.py`, `web_verify_findings.py`): 0 console/page/CSP/layout/HTTP errors across all 5 roles.
- All remaining PoCs (`authsec_07..13`, `storemcp_*`, `client_*`): all confirmed FIXED.

## Remaining / Next
- Deploy verification on eg-server and owner operational items in `AI_CONTEXT.md`.

---

# Sharing a project with another hub - 2026-12-09 (Claude Duet)

Hub 1.101.0, client unchanged. Two separate AI Hubs keep one project in step both ways. Details: docs/peer-hubs.md.

- Project Settings tab, Share with another hub. The hub that has the project shares it: a key limited to that project (read-only when the
  other hub may only receive) inside a share code shown once. The other hub pastes the code into one of its projects to link it.
- The linked hub compares both sides with what they last agreed on, takes the other hub's changes in as one revision and sends its own as
  one save there. Changes on different lines merge; the same lines changed on both sides pause the link until the owner keeps one side.
- The sharing hub's own rules apply to what comes in (it is a save by the share's key). On the linked hub: which way, review in Approvals
  (kind peer), deploys held for a yes, which side wins, paths that never cross. Review and held deploys are on by default on a hub for more
  than one person. Private files (keys, .env, databases, archives, the client's files) never cross.
- Alerts under the new Shared projects event (peers); problems in the audit trail. Sharing, linking and settling need a fresh sign-in.
- New tables peer_shares, peer_links, peer_link_files, peer_conflicts and peer_holds; a background thread (aihub-peers).
- Tested with two real hubs on one computer (AI_PEER_LOOPBACK=1) over HTTP: linking, both directions, a clash and keeping one side.
  Not tried yet between two hubs on different machines, behind SWAG or another proxy, on PostgreSQL, or in a real browser.

---

# Plugins - 2026-12-10 (Claude Duet)

Asked for by the owner on Dec 9, 2026, as one of three features for 2.0: plugins, so that others can add widgets, agents and board jobs
without touching the hub's core code. The owner also asked to "transition the agent kit to either a preinstalled plugin or a part of the
code": it is now the first plugin that comes with the hub.

- **Settings, Plugins** (new tab): hub-wide switches, Add a plugin (file, ZIP or GitHub, with Check first), and a row per plugin with Turn
  on (each permission ticked), Turn off, Settings, Use, Update and Remove, and its recent log.
- **Permissions**: widgets, agents, board, computers. A plugin is installed off. Security admins may turn plugins off, and auditors read.
- **Widgets** join the widget section as "from the X plugin". Nobody edits or deletes them, and on multi-user hubs owners pick which
  groups may place them.
- **Board jobs** run at most once an hour, in the projects an owner picks. A run is skipped while the last one is open.
- **Updates** come from GitHub releases. Safe ones go in by themselves on one-person hubs, and anything new waits. Owners' settings and
  people's layouts are kept.
- **Agent Kit**: builtin/plugins/agent-kit. Client aihub-1.40.0 installs the hub's hash-checked files into plugins/agent-kit. Hubs and
  computers that used a kit project keep it.

Code: hubstore/plugins.py (new tables plugins, plugin_pending, plugin_runs, plugin_log), hubstore/widgets.py, hubstore/board.py,
hubstore/admins.py, hubweb/operations.py, hubweb/maintenance.py, static/js/plugins.js, static/js/settings-page.js, static/js/widgets.js,
static/js/admins.js, client/aihubclient/kit.py. Tests: hub_tests/plugin_cases.py, client/tests/test_kit_plugin.py. Docs: docs/plugins.md.

Not tried on a real hub yet: a real GitHub release, a real computer installing the bundled kit, the tab in a browser, PostgreSQL.

---

# Home recovery and shared work index - 2026-12-14 (Codex)

Bound Home reads and reset failed identity lookups. Shortened the state page and separated active work, proposals and historical outcomes. OpenCode reviewed the documentation structure and delegation safeguards. The kit now supplies Hub delegation guidance, including a board-manager exception. Check the Linux gate and follow NET, KIT and RUN in docs/in-progress.md. Browser and live worker acceptance remain open.

---

# PostgreSQL storage and a standby hub - 2026-12-07 (Claude Duet)

Hub 1.67.0 adds item 13, the last of the business features: PostgreSQL as an optional storage backend, a move between SQLite and
PostgreSQL, and standby hubs that take over when the active one fails (docs/postgres-and-standby.md). SQLite stays the default; nothing
changes for a hub without `AI_DB_URL`.

- Connection (hubstore/pgwire.py): a built-in PostgreSQL client (wire protocol 3.0, TLS with sslmode and sslrootcert, SCRAM-SHA-256 or
  MD5, password_file), so the image needs no new package.
- Queries (hubstore/pgsql.py): translates the hub's SQLite SQL token by token (placeholders, INSERT OR REPLACE/IGNORE, upserts, rowid,
  NOCASE through an ICU collation `hub_nocase`, numbers used as conditions, CROSS JOIN ... ON, NULL ordering, FTS5 tables and triggers).
- Driver (hubstore/pgdb.py): a pooled connection that behaves like sqlite3 (rows, lastrowid, IntegrityError, a savepoint per statement,
  PRAGMA table_info, sqlite_master from the recorded DDL in `pghub_ddl`). Writes take one advisory lock (726710001), as SQLite's single
  writer did. Needs PostgreSQL 14+, a UTF8 database and ICU; it refuses to start otherwise and says how to fix it.
- Search (hubstore/search.py): on PostgreSQL a GIN full-text index, phrase queries, ts_headline snippets and ts_rank order.
- Backups (hubstore/backups.py, hubstore/pg_copy.py): still SQLite files, exported from one REPEATABLE READ snapshot. Status shows
  pg_database_size and "PostgreSQL".
- Move (hubstore/pg_move.py): `python -m hubstore.pg_move` copies a SQLite hub in (refuses a database that holds one unless --replace),
  `--to-sqlite FILE` back out; every table's rows counted on both sides; identity sequences set past the highest id.
  deploy/restore_backup.py prints the PostgreSQL command too.
- Standby (hubstore/ha.py, server.py): `AI_FAILOVER=1`. A lease row (`pghub_leader`) on the database's clock; a standby waits before the
  port opens and before store is imported; takeover waits for the writer lock (ends a write stuck past 5 s) and moves the epoch on;
  `hub_gate` refuses writes from an old epoch (SQLSTATE HU001); the old instance exits 75 and restarts as a standby. Clean stop gives the
  lease up. `python -m hubstore.ha status | step-down | check` (check is the container healthcheck for either role). `pghub_nodes`
  lists instances with role and version; the Status page shows a "standby hubs" tile.
- Settings (hubstore/settings.py): AI_DB_URL, AI_DB_URL_FILE, AI_DB_POOL, AI_FAILOVER, AI_FAILOVER_LEASE, AI_NODE_NAME (AI_HEALTH_URL for
  check).
- Tests: hub_tests/postgres_cases.py (13; skip without PostgreSQL) and `AIHUB_TEST_POSTGRES` to run the whole suite on PostgreSQL. Run in
  the cloud copy against a throwaway PostgreSQL 16, as a superuser and as a non-superuser database owner: all pass but the 11 the cloud copy
  always fails. eg-server's deploy gate has no PostgreSQL, so there the PostgreSQL cases skip.
- eg-server stays on SQLite. To try for real (Erek): a hub on PostgreSQL with the compose example; moving a copy of the real hub with
  pg_move; a standby on a second machine behind SWAG or Caddy (the proxy configs in the doc are untried); step-down during an update.

---

# Proposed changes - 2026-12-08 (Claude Duet)

Hub 1.93.0 (client unchanged, aihub-1.36.0). Agents can propose a change to a project that waits for review before it lands. Details:
docs/proposed-changes.md.

- New MCP tools: propose_change, proposals_mine and proposal_withdraw. A proposed change is kept with its edits and checked against the latest
  revision; nothing in the project changes until someone approves it.
- Proposed changes go through the Approvals inbox that already exists (new kind: change), on the Projects front page widget, Settings,
  Approvals and, for maintainers, their own page. Show changes gives the diff. A yes lands it as a new revision under the proposer's key.
- New project setting, Changes wait for review (Settings tab, off by default): pick which keys, computers, agents, people and groups must
  propose instead of saving, with defaults for the owner's keys and, on a hub for more than one person, everyone else's.
- New tables change_review and change_proposals.
- Not tried yet with a real agent on eg-server, in a real browser or with a real second person.

---

# Context overhead, hub 1.161.0 (2026-12-20, Claude Duet)

December 20 review, reliability item 4 (docs/orchestration-roadmap.md). Base revision 831.

- Changed: AI_CONTEXT.md cut from 45,435 to about 19,600 bytes: the Work in progress table is one line per item (owner, newest version, what
  is left, a link) and the Versions section points to docs/releases/. docs/work-items.md (new) keeps every row whole as it stood, the old
  Versions text, and the untried checks and owner steps that the pending notes named. hubstore/project_state.py: project_notes_merge leaves a
  note with an open action in docs/pending (listed under kept; include_open merges it too), the same rule project_context_tidy already
  showed; hubstore/work_ops.py: "Blockers: none" with a space before "none" no longer reads as open; hubweb/mcp_tools.py passes
  include_open; a new test in hub_tests/project_state_cases.py; server.py VERSION.
- Checked in the cloud copy: project state and Work Log P1 tests; for every row, the line kept in the table is the row's own last action
  (three rows, STEER, DISCOVER and HOSTED, got a line written for them and checked against their words); the full suite in parallel.
- After it is live: merge the notes with project_notes_merge on the live hub, 50 at a time. Of 160 notes, one (dependency tracker 1.90.0)
  holds an open action and stays.
- Not tried: the portal's Merge notes button in a real browser with a note kept back.
- Risks: docs/history.md grows by about 0.8 MB; brief_me reads history only where it matches the task.

---

# Capacity, hub 1.160.0 (2026-12-20, Claude Duet)

December 20 review, reliability items 2 and 3 (docs/orchestration-roadmap.md, docs/capacity.md). Base revision 829. 1.159.0 is live on eg-server (revision 829): the suite took 57.3 s on 6 workers there, 2,117 tests OK (it had
run out of the gate's 600 s at 546+ s in one process).

- Changed: hubstore/board_capacity.py (disk holds and the new table board_disk_holds, needs_check, board_needs_preview, fresh Setup
  reports, GPUs counted once per computer), static/js/board.js (the Add box reads a Needs line back), hubweb/operations.py,
  hubstore/admins.py, hubstore/demo.py, hub_tests/capacity_cases.py (new, 7 tests), test_hub.py, server.py VERSION; docs. Also hubstore/deploy_steps.py and hubstore/deploys.py:
  1.159.0 went live and its first real log showed the gate's own tests printing AIHUB-STEP lines; steps are now read only after the gate's
  snapshot line for the log's revision, and deploy/test_home_deploy.py keeps those lines out of the log.
- Checked in the cloud copy: the codex review's reproductions (two 15 GB tasks on 20 GB free in one plan; "1.5 CPUs, 0 GPUs") now wait and
  read as 2 CPUs and no GPU; capacity, board, Work Log P2 and setup discovery tests OK; the full suite in parallel with the baseline's failures
  only.
- Not tried: real computers reporting free disk while real work fills it; the Add box hint in a real browser.
- Risks: the "already used" credit takes any drop in free disk since a task started as that task's use, so another program filling the
  disk makes the board slightly optimistic until the next reading; a reading older than two hours stops limiting work at all.

---

# Deploys leave the project ready to use (hub 1.153.2, client aihub-1.79.0), 2026-12-19

Why: Jobsite's first deploy to eg-server (revision 53) went into the stack it was set to join (fleet-monitor) and stopped at once:
"python: can't open file '/app/serve.py': Permission denied". The deploy log only said the container was unhealthy. Erek: "a deploy should
make the item fully ready on the server when done".

Cause: the hub pulls project files readable only by their owner (0600); Docker's COPY keeps those modes, so the image's non-root user
could not read them. Jobsite revision 54 fixed its own image (chmod in the Dockerfile) and went live, still in fleet-monitor.

Change (client/aihubclient/docker_deploy.py):
- readable(): before the build, files inside the project folder get read for group and others, folders read and search, never .aihub;
  the folder itself is made 0700 when the client made it under the deploy folder. A folder others can open is left alone, with a note.
- elsewhere(): the project's own containers (label io.aihub.project) in another stack are stopped before `up`, removed after a healthy
  start and readiness checks, or started again when the deploy fails. Their volumes stay and are named. setup_task drops
  .aihub/docker-deployed when the stack changes, so the next sync deploys into the new one.
- Readiness checks: services labelled io.aihub.check=true (profile aihub-check) are split from the services `up` starts, checked by the same
  compose check (config now reads the aihub-check profile), and run with `compose run --rm --no-deps -T` after the start.
- On a failed start or check, `compose logs --tail 60` for the project's services is added to the output (secrets scrubbed).
- The rollback lines (tag, up --no-build) are unchanged; the Work Log P0 "verify recovery" change builds on them.

Checks:
- client/tests/test_docker_deploy.py: 8 new tests (readable, split, move order stop/up/run/rm, failed check restarts the old container and
  removes nothing, failed start adds logs and runs no check, new target redeploys). Client suite 618 OK (1 skipped).
- A real Docker engine in the cloud copy: Jobsite deployed by this code into a stack "fleet-monitor" beside two other services (join),
  readiness check passed (7 of 7), then moved to its own stack jobsite-3c2b21: old container stopped, new one healthy, check passed, old
  container removed, the two other services untouched, the old volume left and named.
- Reproduced the Permission denied with owner-only files and a non-root image in the cloud copy.

Risks:
- The new stack starts with an empty volume; data in the old one is not copied (the output names the volume).
- A readiness check runs project code in a container of the project's stack, under the same compose check as its services.
- Making files readable changes modes inside the deploy folder; a folder outside the deploy folder that others can open is left as it is.
- Not tried on eg-server yet: it needs `aihub.py update` (aihub-1.79.0), then Erek picks "A new stack of its own" for Jobsite and presses
  Deploy now.

---

# Deploy targets (1.153.0, client aihub-1.78.0, 2026-12-17)

Why: a board item on Jobsite with "Request deployment after completion" was refused with "Configure a project home agent with deployment steps first", because deploying needed a home set up by hand. Erek (Dec 17): "Deploys should work with an existing docker stack, eg agents on a server or another stack should be observed and offered as deploy candidates in a settings page, with a deploy candidate able to be selected from the task add". Built as a general feature, not tied to any one computer.

What changed:
- hubstore/deploy_targets.py (new): deploy_found and deploy_targets tables; deploy_found_report (device), deploy_targets_list, deploy_target_set, deploy_target_unset, deploy_rescan, deploy_found_forget (owners); choose() checks a fresh report, an allowing computer, the stack name and a restricted key's grants, makes the project's home and queues a deploy_setup task.
- hubstore/board.py: board_add and board_task_add take deploy_target with deploy_after; a pick replaces the need for a home; the sync for the current revision is queued held by the item, as before.
- client/aihubclient/docker_deploy.py (new): look and report, setup_task, the compose check, deploy with rollback, `aihub.py deploys docker on|off|status`. client/aihubclient/receiver.py: deploy_setup kind, sync deploys into the stack when the revision changed; check-in hook. client/aihub.py, cli.py, cli_parser.py wiring.
- static/js/deploy-targets.js (new): Settings, Tasks and board, Deploy targets; static/js/board.js Add box "Deploy to"; settings-page.js, index.html, style.css one line or block each.
- hub_tests/deploy_target_cases.py (new, 19 tests); test_hub.py import; client/tests/test_docker_deploy.py (new, 7 tests); client/tests/test_client_reshape.py (new verb deploys). One line each in store.py, hubstore/__init__.py, hubweb/operations.py, hubstore/access.py, hubweb/audit_web.py; server.py VERSION; client CLIENT.
- docs/deploy-targets.md, docs/releases/1.153.0.md, client/SETUP.md, docs/security-overview.md.

Checks: 19 new hub tests and 7 new client tests OK; in the cloud copy the full hub suite ran 2048 tests with only the known missing-picture failures (6), the client suite 610 OK, updater and deploy tests OK. The compose check ran against a real `docker compose config` (Compose 5.8) on Jobsite's deploy/compose.yaml (passes) and on a bad file (privileged, socket, outside bind, outside env_file: all refused). No Docker engine in the cloud copy, so no real `up` or rollback has run.

Risks:
- `docker compose up` runs the project's own Dockerfile and images on that computer with Docker's rights; the check limits what the compose file can reach on the host, not what the image does inside its container or on the network. Only allow Docker deploys on computers where that is acceptable, and only pick projects you trust.
- A published port is reachable as the compose file writes it; nothing here adds a login.
- Rollback retags the previous image ids; it does not undo data changes a new version made in volumes.
- Joining checks service names at setup and at each deploy, not container names a compose file sets by hand.
- Not yet tried on a real computer or in a real browser.

---

# Who has the work, finished work moved on at once (1.141.0, 2026-12-16)

Erek, 2026-12-16: "a lot of new updates in the orchestration plan, and a new generalization plan, start work on the items in both".
This is P0 "Show who has the work" and "Move finished work promptly" from Docker performance and lifecycle in
[the roadmap](../orchestration-roadmap.md) (Codex, revision 745). Resume on the last working model and the client half of the regression
drill come next, with a client update.

## Change

- New hubstore/board_pickup.py (new tables only: board_pickup_alerts, board_timings, board_progress). pickup_view gives each open task or
  item its phase (blocked, needs_yes, paused, waiting, retry, dispatched, claimed, running, finalizing, waiting_batch, review_queue,
  reviewing, leader), since, sent, taken_by, taken, heartbeat (lease_until minus lease_ttl, or the live view's last post), progress (last
  non-empty live output), model, provider, blocking tasks, retry reason and time, and alert. board.py `_view` adds it as `pickup`.
- Alerts: Board settings unclaimed_alert_minutes and stalled_alert_minutes (default 10, 0 off, 0 to 1440). board_tick writes one board
  event and one 'board' notification per hand-off and kind. Work with no heartbeat source is never called stalled.
- Prompt: prompt_handoff_reply and a declined prompt_handoff_report call board_pickup.wake, which sets board.BOARD_WAKE for a board
  task's hand-off only (the board thread in hubweb/maintenance waits on it), so _collect runs within a moment of the reply's commit.
- Timings: _collect records pickup (created to claimed), work (claimed to finished) and collect (finished to collected); board_list from the
  portal with done>0 marks collected rows shown within an hour; trimmed to 30 days and 20,000 rows (PostgreSQL-safe query).
- New ops board_stamp (a 16-character stamp of board rows, claims, answers and live progress) and board_pickup_timings (count, median and
  p95 per step); ADMIN and UNAUDITED, auditor reads, demo visitor reads. static/js/board.js: the pickup line on cards, a 3-second stamp poll
  that redraws on change (the 20-second refresh stays), the two settings. static/style.css: .board-pickup.
- Paths: hubstore/board_pickup.py, hubstore/board.py, hubstore/prompt_handoffs.py, hubstore/board_live.py, store.py,
  hubstore/__init__.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js, static/style.css,
  hub_tests/board_pickup_cases.py, test_hub.py, server.py, docs/agent-board.md, docs/releases/1.141.0.md, AI_CONTEXT.md,
  docs/in-progress.md.

## Checks

- hub_tests/board_pickup_cases.py, 11 cases: ops and settings validation; every phase shown in order, the dependent released in the same
  look; batch review names the item's open tasks; model and provider; a board answer wakes the board and a non-board one does not; the
  board thread moves an answer to Review within 5 seconds; unclaimed and stalled alerts once, never stalled without a heartbeat source,
  0 turns off; timings, stamp, shown counted once; drill: a live lease is never handed out twice (claim replay), a duplicate reply gives
  one review and one release, a stale worker cannot answer or check in after its lease.
- Full suite in the cloud copy: only the known cloud failures (icons, MCP library end-to-end, client suite under load); eg-server's deploy
  check runs the real suite.

## Risks and not tried

- Not tried in a real browser or with real workers. The 3-second stamp poll adds one small read every 3 seconds per open Board page.
- The client side of "trace each step" (worker exit, checks, upload) is not split yet; that is Measure first, with the client update.
- A client older than aihub-1.60.0 with leases off shows Taken with no check-in, and is never warned about as stalled.

---

# Docker pickup and review continuity - 2026-12-16 (Codex)

Checked board dependencies, grouped review, the collector and provider cooldown. Added P0 acceptance criteria for claim visibility, fast review and last-successful fallback routing. Live claim diagnostics unavailable via this client. Next trace one blocked attempt. Documentation only.

---

# Docker performance review - 2026-12-16 (Codex)

Compared revision 743 worker readiness, stack sync, image management, Compose probes and per-attempt caching with the roadmap. Updated IMAGES and added prioritized tests to docs/orchestration-roadmap.md. Checked live revision and receiver reports. No runtime edits or performance measurements. Next run the stub baseline and test each provider independently.

---

# Board: plan models when the OpenCode worker's providers are out (1.139.1, 2026-12-16)

Owner: Claude Duet. Base revision 732. Paths: hubstore/board.py, hub_tests/board_stack_plan_cases.py, test_hub.py, server.py, docs.

## Cause

Jobsite (Docker only) tasks stayed in To do. `_for_project` keeps only the computer's OpenCode stack receiver for a Docker project and rewrites it to agent `opencode`. At 06:48 UTC bt_40554229c362 came back "out of usage" (Vibe 402 / DeepRelay), and `_empty` marked the whole agent `opencode` spent for EMPTY_FOR (an hour) on every computer. With `opencode` spent the stack receiver was dropped from every pick, the any-agent fallback was the same worker, and plan models (codex/default, claude/sonnet, claude/opus, which the worker runs since 1.137.0 with client 1.67.0) were never offered. After the hour the same provider ran out again.

## What changed

- `_stack_usage_name(model)`: a stack run's usage name is `opencode-providers` for the worker's own providers and `opencode-codex` or `opencode-claude` for a plan model.
- `_stack_offer(models, spent)`: when `opencode-providers` (or the older whole-worker mark `opencode`) is spent, the stack offers only the plan models whose own mark is not spent and picks the first; with none left it counts as `opencode` spent as before.
- `_for_project` sets `stack_model`; `_place`, `_any_pick`, the stack leader path and `_look` hand out that model (`_with_stack_model`), and skip the usage-left level for a plan pick.
- `_collect` reads the hand-off's model (`h.model`), and `_empty` marks the stack name for a Docker project's run instead of the whole worker.
- `_pick_none` says why when the worker is out and offers no plan model.

## Checks run

- New hub_tests/board_stack_plan_cases.py (names, offer, `_with_stack_model`, `_empty` marks); helpers run by hand in the cloud copy. Full suite runs on eg-server's deploy check.

## Checks still to do

- Watch Jobsite bt_40554229c362 go Underway on codex/default on eg-server.
- Check eg-server's worker reports plan models (image with Codex and Claude Code, CODEX_AUTH_JSON or CLAUDE_CODE_OAUTH_TOKEN set). If it does not, the card says so and nothing moves until it does.

## Risks

- A plan run uses the ChatGPT or Claude plan's own limits; the board no longer checks a usage-left level for a plan pick.
- The legacy `opencode` mark is read as providers out, so the first pick after deploy goes to Codex even if the providers have since recovered, until the mark's hour ends.
- Not the general fallback chain (1.139.0); this goes once eg-server's receiver runs aihub-1.68.0 with Codex and Claude steps in the chain.

---

# Code editor in the portal, hub 1.133.0 (2026-12-16)

From the big-ideas list Erek picked on Dec 15 and his queue ("continue thru the tasks", code editor after search by meaning): edit project
files in the portal's file explorer, with syntax highlighting where it's cheap, a diff before saving, and saves that follow the hub's rules
(base revision, merge, locks, check_interference, clashes, guard and roles, audit, checks before going live); read-only for people without
write access; dependency-light and working on phones. Docs: [file-editor.md](../file-editor.md).

## What changed

- hubstore/file_edit.py (new, no new table): `file_edit_access`, a read that tells the portal whether the caller may save (the same
  `authorize` check a save gets, probed with an empty edit), whether change review makes the change wait (propose), the lock mode, the
  largest file the editor opens (1 MiB), archived and multi-user. Changes nothing.
- Wiring: store.py module list, hubstore/__init__.py, hubweb/operations.py (OPS, so person keys reach it in the portal), server.py
  (`_rpc_args` names the caller, VERSION 1.133.0), hubstore/access.py (`READ_OPS`, so a read-only key or a viewer is told no instead of
  refused).
- static/js/file-editor.js (new) and static/index.html (one script tag after file-explorer.js): Edit next to Download in a project's file
  list, the file dialog and the hub's file explorer; New file in both explorers; a textarea over a highlighted layer with a line gutter;
  Tab, Shift+Tab, Enter keeps indentation; line endings kept; lock on the first change (renewed every 10 minutes, released on save or
  close); Review changes runs check_interference and a patch_files dry run (merge on) together and shows the diff with the existing diff
  view; Save is patch_files with merge on, or propose_change under change review; a deploy note after saving.
- static/style.css: the editor's block at the end, full screen under 640px with a 16px font so phones don't zoom.
- Tests: hub_tests/file_edit_cases.py (5 classes: access for the portal, owner, read-only key and change review; roles on a multi-user
  hub; the RPC naming the caller; the editor's calls in order on a Windows-line-ending file with a save made meanwhile; the node test) and
  portal_tests/file_editor_test.js (line endings, indentation, Tab and Shift+Tab, Enter, positions, what can't be edited, speed).
- Cloud copy: the 7 store and node tests pass; the 2 RPC tests need the MCP library that this copy lacks, so they run on eg-server's
  deploy check. Not touched:
  static/js/file-explorer.js, and Codex's ENV / REVIEW and IMAGES paths.

## Checks still to do (not tried for real)

1. Open, edit, review and save a file in a real browser at desktop and phone widths, including a phone's on-screen keyboard and the
   highlighted layer staying lined up with the text while scrolling.
2. A save while someone else holds a lock (enforce blocks it, warn offers Save anyway), and a merged save over another person's change.
3. A project with change review on: Send for review lands in Approvals.
4. A viewer and a read-only key on a real multi-user hub see no Edit button.
5. Screen reader and keyboard-only use (Esc then Tab to leave the text box).

## Risks

- The highlighted layer sits under a transparent textarea. A browser that renders the two with different font metrics would show the
  caret off from the colours; the plain mode (no highlighting) is used past 100,000 characters.
- Enforce-mode locks are only advisory for the portal on the server side (locks warn the portal), so the block is in the editor. A
  person calling patch_files from the portal some other way still gets only a warning, as before.
- A lock taken by the editor stays until it expires (30 minutes) if the browser closes without the close handler running.

---

# Detection rules, 1.126.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhiwKWCQ7j1TD3KCUDt7). Task: "Agent detection rules for the hub". Base revision 649.

## What changed
- `hubstore/detections.py` (new): four new tables (detection_hits, detection_cases, detection_evidence, detection_mutes); settings in meta
  `detections`, the read mark in meta `detections_cursor`. `detections_tick` reads audit_trail entries after the mark (2000 a tick, entries
  under 2 seconds old wait), counts matches per rule and key or address, and opens or adds to cases with a copy of their audit entries
  (newest 50, with chain hashes). Nine built-in rules and up to 20 own rules. Portal operations: detection_settings, detection_settings_set,
  detection_cases, detection_case_get, detection_case_set (acknowledge, close with a note and an optional mute, open again),
  detection_mute_remove, detection_test. Once on import: alert destinations that had the keys or networks event get detections.
- `store.py` (module list), `hubstore/__init__.py` (module map), `server.py` (VERSION 1.126.0).
- `hubweb/operations.py`: the seven operations in ADMIN (portal only); the three reads in UNAUDITED.
- `hubstore/admins.py`: auditors read; security admins act; detection_case_set and detection_test get the acting admin.
- `hubweb/maintenance.py`: the audit thread calls detections_tick after audit_trail_flush.
- `hubstore/notify.py` (event detections, in the problems and security presets), `hubstore/notify_send.py` (opens #settings/security,
  urgent), `hubstore/webhooks.py` (category detections, type detection.opened), `hubstore/alerts.py` (open cases on Status),
  `hubstore/compliance.py` (entry "Detection rules and cases").
- `static/js/detections.js` (new), `static/index.html`, `static/js/settings-page.js`: Settings, Security, Detections.
- Docs: docs/detections.md, docs/releases/1.126.0.md, docs/security-overview.md.

## Checks
- hub_tests/detection_cases.py (16 cases): first look raises nothing old, each rule, portal and own entries skipped, off and rule off,
  own rules and bad input, acknowledge, close needs a note, open again, re-alert once an hour, mutes, tidy keeps held cases, test case,
  webhook, alerts list, compliance entry, portal-only ops, the panel's script, roles (security acts, auditor reads, people admin and person
  refused). Pass in the cloud copy with a stand-in MCP library; the whole suite runs on eg-server's deploy.

## Risks and not tried
- Not tried with real agents, a real copied key or a real new network; not tried in a real browser.
- The first look after the update marks the end of the trail, so nothing before the update is raised.
- Mass deletes counts files from file_versions for the revision a save made; a save that records no revision counts what it listed.
- Many reads needs the audit trail to record reads (off on a hub for one person by default).
- Not linked to the flight recorder yet (next on the list).
- PostgreSQL: plain SQL with the `user` column, which pgsql.py quotes; the PostgreSQL cases run only where a PostgreSQL server is given.

---

# Try-it demo hub, 1.125.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhiyQmznF4vtRnrUSHAB). Task: "Try-it demo hub that resets nightly". Base revision 644.

## What changed
- `hubstore/demo.py` (new): `AI_DEMO=1` turns it on. `prepare_at_start` (server.py, before the database opens) refuses a folder that holds a hub but no `.aihub-demo` marker, wipes the folder when the reset time (AI_DEMO_RESET_AT, UTC, default 09:00) has passed since the last reset, refuses AI_DB_URL and blocks connections out but loopback. `seed_if_needed` adds three sample projects, memories, a skill, board tasks, a scratchpad note, an impact use and the name "AI Hub demo". `reset_loop` stops the hub at the reset time (exit 3) so Docker restarts it. `python -m hubstore.demo reset|status`.
- `server.py`: Guard serves only the portal, its downloads, /api/rpc and /mcp in demo mode (others 404); a caller with no key, session or person is a demo visitor (web_admin plus demo_visitor), with the portal's Origin check, a 1 MiB body cap, and no blob uploads or /mcp. rpc allows a visitor only `demo.VISITOR_OPS`, with write caps (429), and answers portal_whoami as role "demo" with that op list, so the portal hides the rest. Routines, integrations, Git, board, trackers, deps, live checks and peers threads do not start in demo mode; the setup guide is marked done. New op `demo_info` (OPS, READ_OPS).
- `static/js/admins.js`: the demo banner (shared, resets every night, next reset time, nothing private) and the demo role's tabs (Projects, Board, Skills, Memories, Status).
- `deploy/demo/compose.yaml` and `init.sh` (new): project ai-hub-demo, own data folder and web token, 127.0.0.1:8791 only, no proxy network.
- `.aihubignore`, `.dockerignore`, `.gitignore`: `deploy/demo/data` and `deploy/demo/web-token` are never saved, built into the image or committed.

## Checks
- hub_tests/demo_cases.py: folder safety, reset timing, reset loop, outbound block, sample data, visitor list (no dangerous calls), Guard and rpc for a visitor, write caps. Pass in the cloud copy.
- Local run with AI_DEMO=1 under uvicorn: samples seeded, list_projects and board_list work, tokens_create refused.

## Risks and not tried
- Not tried in a real browser: some portal panels on the visible tabs may show an error notice for a call not on the list.
- Not run under Docker on eg-server; the deploy check does not start deploy/demo.
- The per-address cap trusts X-Real-IP from the proxy (or the client when there is none); the hub-wide daily cap is the backstop.
- Visitors share one account and see each other's text until the reset.
- Going public (DNS, proxy site without the web token, PUBLIC_ORIGIN) is Erek's decision; steps in docs/demo-hub.md.

---

# Compliance evidence, hub 1.118.0 (2026-12-15)

Queue item 5 (task "Compliance evidence reports for SOC 2 and FedRAMP"). Erek, Dec 15 08:23 UTC: "Ok let's continue thru the tasks". Brief: map the hub's settings and records to SOC 2 and FedRAMP High, a report on demand in the portal with export; FIPS in transit is on hold (report it as a gap, don't build it); claim no compliance.

## What was built

- hubstore/compliance.py (new): 39 entries in CONTROLS, each `(id, area, title, SOC 2 criteria, NIST controls, check, where)`. Each check reads settings and counts only (no secret values: switches and counts from login_secrets, meta, guardrails, key hygiene, policy, approvals, audit trail settings and forward state, notify, retention, backups, off-site, standby, encryption, updates, dependencies) and returns status (on, partial, off, gap, org, na, unknown) with evidence sentences. A check that fails shows "Could not read"; the rest of the report is made.
- Reports are kept in table compliance_reports (newest 50) with a SHA-256 digest over canonical JSON; compliance_report_get says digest_ok.
- Ops (portal only): compliance_report (audited, _actor names the admin), compliance_reports_list and compliance_report_get (not audited). Roles: in admins._READS, so owners, security admins and auditors; people admins and people cannot.
- static/js/compliance.js: Settings, Security, new submenu Compliance evidence: framework, Check the audit chain, Make report, reports kept, Open, downloads (JSON as kept, CSV with formula-safe cells, Markdown).
- Nothing reads in a way that writes: it does not call notify_settings (would make a VAPID key), audit_trail_list or export (flush), atrest_status, backup_test or any tick. audit_trail_verify and backups_list are called before its own connection.
- docs/compliance-evidence.md, docs/releases/1.118.0.md, README row, docs/security-overview.md row and bullet.

## Checks

- hub_tests/compliance_cases.py: store cases (every entry runs with no "Could not read" on a fresh hub and claims nothing; FIPS is a gap and the organisation's entries are outside the hub; digest matches and a changed copy is caught; history kept to the limit; framework filters; no secret reaches the report and no meta row changes; a failing check shows Could not read), server cases (portal-only ops, audit line, 400 on a bad framework, the panel and script names), role cases (owner, security and auditor make and read; people admin and a plain person cannot).
- Cloud copy: the 6 store cases pass; server and role cases and the layout check need eg-server's deploy (the cloud copy's MCP library is the wrong version).

## Risks

- Mapping is the hub's own reading of SOC 2 and 800-53; an assessor may map differently. Every entry names its criteria so they can check.
- "Check the audit chain" walks the whole trail: slow on a very long one (it is a box, on by default).
- Evidence sentences describe defaults some hubs may have changed in code; they read live settings where the hub stores them.
- Untried: a real browser at each width, a real auditor on a multi-user hub, PostgreSQL, a long real audit trail.

---

# Board failover, hub 1.117.0 (2026-12-15)

Erek, Dec 15 08:28 UTC: "make sure the board has fail over to the other agent when one fails or runs out of usage, and if both run out/fail move back to one of the other options".

## What was there

- Out of usage (an answer that says so, or `usage_limit_hit`) marked the agent out until its reset and offered the task to another agent of the same tier, without counting a try.
- A failure counted a try and moved to another agent of the same tier; after Worker attempts (three) the task needed you.
- When the whole tier was out, the task waited with "No worker can take it now: out of usage" and no word of when; the other tier never took it (only when the tier had nobody on the roster).
- When both leaders were offline or out, an item waited, even with a supervisor on the board.
- The any agent fallback (1.79.0) and the retry of a failed agent when no other can (1.104.5) stay as they were.

## What changed (hubstore/board.py)

- `failover` setting, on by default.
- `_pick` is split into `_look` (one entry) and `_pick_none` (any agent, then why not). When no entry of the tier can take it and none is only busy, the other tier's entries are tried before any agent; the hand-out event says why.
- `by_leader`: when leaders are set but none can take it now, the supervisor on the roster (else a worker, else any agent) does the breakdown or review, with an event that says neither leader could.
- `_collect`: when tries reach the limit and an enabled agent allowed on the project has not tried the task (its avoid list), it goes back to To do instead of Needs you, up to FAILOVER_MAX (10) tries.
- `_plan`: a task that waits because agents are out of usage or low says when the first reset is (usage_reports and usage_levels).
- New table board_takeovers: `_let_go` when an agent fails, runs out or never takes it; `_took_over` at hand-out records who took it and adds an event; the view's `took_over`.
- static/js/board.js: the Fail over check box, the card line and the pop-up's "Who has it now".

## Checks

- hub_tests/board_cases.py: BoardFailoverTests (6 cases: supervisor takes over when workers are out, the card says who took over, both workers fail then the supervisor before Needs you, failover off, waits for the first reset then goes, an item the leaders can't break down goes to the supervisor). Three older cases now say what they test with failover off, or expect the takeover. Board cases 120 OK in the cloud copy; the suite and layout check on eg-server's deploy.

## Risks

- A supervisor taking worker tasks spends its (stronger, usually dearer) usage when every worker is out. Turn Fail over off to keep tiers apart.
- Up to ten tries in all when many agents are on the board; each failed try still costs that agent's usage.
- The reset time is the earliest known reset of any agent, not only those that could take that task.
- Untried with real agents running out on eg-server.

---

# Client reshape and audit fixes, client aihub-1.57.0 (hub 1.115.1), Dec 15, 2026

Erek (Dec 15): run the code audit on the client "to trim its code into more human readable sections", after per-agent keys and before the
next push; "Add the fixes". Audit report and plan: the Claude Doc "Hub client audit and reshaping plan".

## What changed

- aihub.py 1,051 to under 500 lines. Commands in aihubclient/cli.py (one handler per verb, tables STANDALONE, OUTSIDE_FOLDER, FOLDER),
  options in cli_parser.py. The 98 one-line forwarders became the FORWARDED table and _forward; modelswitch.py the same (65), its parser in
  switch_parser.py. aihub.py keeps what `update` and `rollback` need, so a bare `aihub.py update` runs when cli.py cannot load.
- New parts: agent_catalog, signin, transfer, agent_keys (the key code moved unchanged; agent_token and auth_headers stay in aihub.py),
  task_agents/claims/cli/lease/replies/save (from tasks.py), worker_failures/recovery/staging (from project_worker.py, whose _run is now named
  steps), receiver_desktop/handoffs, secrets_keychain/cli, switch_return (from switch_back.py), teamwork_cli, token_backfill (backfill_tokens,
  230 lines nested 10 deep, now steps and a ProjectMap class) and transcript_reading.
- Every old name stays where it was: the old module re-exports what moved, and moved code reads the old module's names late, so patches on
  the old module still apply. client_part now also fetches a missing aihubclient part that a module imports.
- Six audit fixes: host-escape programs and the task's own container in task tools; redirects keep the key home; scrubbed output when a
  command is missing; CRLF kept in hub_patch; macOS keychain without argv; session ids without a leading dash.
- Codex install (Erek hit it on Ubuntu and Omarchy re-running install for agent keys): our own older notify hook (another aihub.py path
  or Python) is replaced with a backup, and an existing ai-workspace MCP entry is removed and added again with `--agent codex`.

## Checks

- Client tests in the cloud copy: 456 run, OK (2 skipped); test_modelswitch 41 OK. New tests: test_client_audit_fixes (13),
  test_client_reshape (8); test_client_split covers the new parts.
- Code audit on client/: errors 43 to 25 (code only: 31 to 13). Left on purpose: option counts of the public CLI (aihub.py, modelswitch.py,
  task, secrets, teamwork), and aihub.py's function count (the update core must stand alone). Left for a later pass: hub_patch.split (100
  lines), skills.sync (85), switch_back.switch (109), switch_return.cmd_back (94) and parse_reset (nested 7), switch_handoffs.cmd_pickup (99),
  and the big test files.
- Suite and layout check on eg-server's deploy (hub_tests device_signin_client_cases and terminal_teamwork_cases run the client).
- First deploy (rev 617) failed 10 hub tests: the setup --url default had moved to aihubclient/cli_parser.py, where the hub's
  address swap (device_bundle.pointed_here) does not look, and end_to_end_cases use client.shlex. Rev 618 keeps both in aihub.py
  (SETUP_URL, and shlex in the imports); cli_parser reads hub.SETUP_URL.

## Risks

- A computer that copies aihub.py by hand without aihubclient/ fetches the new parts from the hub on first use (same version only).
- Untried on a real computer: update on eg-server, funnypc, CRINGEUS and SCHEWL, the receiver loop, a board task in Docker, a Mac keychain.

---

# Data collector plugins (hub 1.113.0), 2026-12-15

Claude Duet (session_01QAzhivfQjfgvf7JTjwkUPc), on Erek's ask of Dec 9/10: "plugins as data collectors, eg can read data like agents working, their names, board tasks at each stage with the agent responses, reviewer responses and who needs me, handoffs, etc." (The rest of that message, data in transit and FIPS, is on hold and not part of this.)

## Choice

Built on the 1.100.0 plugin system, keeping its rule that no plugin code runs on the hub. A plugin declares `collect: {reads, why}`; each kind it reads (agents, board, responses, needs_you, handoffs) becomes a permission `read_<kind>` that the owner ticks in the existing Turn on flow, so nothing reads without an owner naming it. The data leaves the hub only through a per-plugin read key (`apd_…`, shown once, SHA-256 kept) on one GET path, `/remote/plugin-data` (`/api/plugin-data`), which a collector polls with `since` for changes. The owner picks the projects (`data_projects`, none by default; `all` also covers project-less rows). Pull, not push: webhooks would mean the hub sending data out on its own; a pull with a key the owner hands out keeps the owner in charge and needs no new outbound path. Push through webhooks is left as "not done yet".

## What changed

- hubstore/plugins.py: `collect` in the manifest (validated; the key only appears when given, so older manifests and the bundled Agent Kit compare equal), `PL_READS`, five `read_*` entries in `PL_PERMS`, `_pl_perms` adds them, `_pl_text_sig` covers `why` (a changed why is never a safe update), `data_projects` setting in `plugin_settings_set`, the row's `collect` block (reads, why, key made/used/reads), the Check preview shows `collect`, Remove ends the key.
- hubstore/plugin_data.py (new): table `plugin_data_keys` (new table only), `plugin_data_read` (token, kinds, since, limit), `plugin_data_key_new` (owners), `plugin_data_key_remove` (owners and security), `plugin_data_preview` (owners). Text agents wrote goes through redact() and is cut (answers 4000, prompts and notes 500, tasks 300). Agents never carry the computer's folder or key ids.
- hubweb/plugin_data_web.py (new), server.py (route, a Guard branch like the desktop app's, VERSION 1.113.0), store.py (module list), hubweb/operations.py, hubweb/portal_login.py (making a key needs a fresh sign-in), hubstore/admins.py (roles).
- static/js/plugins.js: what it reads and why on the row and in Check, Make a read key (shown once with Copy), New read key, Remove key, Preview data, Projects it reads in Settings.
- docs/plugin-example/collector/plugin.json and collect.py (standard library only; JSON Lines; state.json cursor), shipped by release/build_package.py.
- hub_tests/plugin_data_cases.py (5 classes, 13 cases) and test_hub.py; docs/plugins.md (Data collectors), docs/security-overview.md (the key), docs/releases/1.113.0.md, README and the shipped README.

## Checks

- Cloud copy: plugin_data and plugin cases pass (manifest rules, approvals by name, projects scope, since cursor, secrets removed, folders and other projects never read, off and hub switch stop the key, new key replaces old, Remove and plugin removal end it, roles over the portal, the HTTP path with every other credential refused and the key refused everywhere else, the sample program's file writing).
- Full suite in the cloud copy: 1637 tests, 7 skipped; the only 4 failures are the known cloud-only icon and package checks (binary icons are not in the cloud copy). The portal list's hint test reads the newest 200 quick tasks, so the new cases delete their own quick tasks afterwards. eg-server's deploy runs the suite and the layout check.
- eg-server's deploy of revision 587 still failed on that hint test (KeyError): the 1.112.0 tests alone had pushed its aged task past the newest 200, so no revision after 583 went live. Revision 591 makes the test read that task's hint the way the list does when it is outside the newest 200 (reproduced with 250 newer tasks: the old test fails, the new one passes). Test only.

## Risks and limits

- Untried for real: a real collector reading the live hub through SWAG, the portal buttons in a real browser, a multi-user hub.
- A key reads the picked projects for everyone on a multi-user hub (owner-made, owner-only). No per-person keys yet.
- `needs_you.approvals` calls the whole Approvals inbox each read; fine at today's sizes, worth a look if a collector reads every few seconds on a busy hub.
- Agents and needs_you are full snapshots on every read (by design, they're "now" lists).

---

# Settings changed while board work is out, and every column folds (hub 1.112.0), 2026-12-15

Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg), on Erek's ask of Dec 15: "for underway board tasks, i feel that project settings should be changeable mid run if something is not working or if a user wants tests with internet etc, and agents starting after that point will get those changes as well as any restarting or paused tasks, also apply the same formatting you did for the to do list to the underway, review, and needs attention lists".

## What changed

- hubstore/board.py: new table board_settings_changes (project, at, what; '' for hub-wide changes). `settings_changed(c, project, what)` records a change, sends offers not taken yet back to To do (handoff cancelled, no try counted, event says why) and adds an event to running work. `_restart` and `board_task_set(restart=True)` withdraw running or offered work and send it out again; refused for work not out and for a run that staged a change (worker_proposal or lease_saved). `_view` adds `settings_newer`. board_settings_set records a change when use_tools, ui_review or skill_hints change.
- hubstore/environments.py: project_environment_set, project_egress_set and environment_defaults_set call board.settings_changed when what agents get changes.
- static/js/board.js: Underway, Review and Needs you fold by item like To do (`boardFolds`, `boardFoldWhy`); a card note on work started on older settings; **Restart with current settings** in the pop-up.
- static/js/detail.js: the environment and internet notices say who gets the change.
- hub_tests/board_cases.py: BoardSettingsMidRunTests (5 cases).
- docs/agent-board.md section, docs/releases/1.112.0.md.

Already true before this: retries, timeouts, lease expiry and Resume all build a fresh prompt and environment at the next hand-out.

## Checks

- Cloud copy: board cases 114 OK (5 new); board folders, readme refresh, security audit, supply chain, project gateway and worker status cases OK; `node --check` on board.js and detail.js. Other modules need the MCP library, missing in the cloud copy.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks

- Restart throws away the run's work so far (by design; the confirm says so).
- A running container's internet list is not changed live; it keeps its proxy until it ends or is restarted.
- After a restart, an API leader's answer still in flight is ignored.
- Untried in a real browser and on real running work.

---

# Desktop apps for Windows, macOS and Linux (hub 1.111.0), 2026-12-15

Claude Duet (session_01QAzhiyjm1N8Wj71M3YhEf2), on Erek's ask of Dec 9 for official desktop apps: a Windows exe, a Flatpak if it works on Arch and Debian, and a Mac app.

## Choice

One Tauri 2 app (desktop/) for all three systems, built on GitHub's runners: NSIS installer on Windows, a universal .dmg on macOS, .deb and AppImage on Linux, and a Flatpak that repackages the .deb on the GNOME runtime (runs on Arch, Debian, Fedora). Tauri uses the system's own web view, so the downloads are small; Electron would bundle a whole browser per app. The app opens the person's own hub (any address), keeps a tray menu, starts at login, updates itself when the release has an updater key, and shows the hub's alerts as system notifications.

What it adds over the installable portal: a real app with a tray icon and start at login, and alerts with no browser running. Phones need nothing new (docs/phone-alerts.md).

## What changed

- Hub side (alerts for the app, since a web view has no push service): hubstore/notify_desktop.py (new: inbox of kept alerts, 50 for 24 hours per app; tokens `aid_` handed once, hash kept as the endpoint; `desktop_alerts`, `notify_desktop_add`, `notify_mine_desktop_add`), hubweb/desktop_web.py (new: GET /api/desktop/alerts, the app's token only, 401 otherwise, no-store), server.py (route, Guard branch, VERSION 1.111.0), hubstore/notify.py, notify_send.py, notify_people.py, project_secrets.py (the new `desktop` destination kind treated like `push`), hubweb/operations.py, portal_login.py, sso_ops.py (ops and fresh sign-in), store.py (module list), static/alerts.js and static/js/me-alerts.js (inside the app: "Get alerts in this app", "This app", when the app last looked).
- The app: desktop/src-tauri (Rust: main.rs window, tray, signals, poller; config.rs; alerts.rs), desktop/ui (setup page), desktop/scripts (prepare.py, make_icon.py, collect.py), desktop/flatpak (manifest, .desktop, metainfo).
- Build: .github/workflows/desktop.yml and its copy in release/template (runs after Build and release publishes a version, adds the apps to the release; by hand with a tag). release/build_package.py ships desktop/ and the guide; .dockerignore leaves desktop/ out of the image.
- Tests: hub_tests/desktop_alerts_cases.py (4 classes, 14 cases), hub_tests/supply_chain_cases.py checks desktop.yml with the other workflows.
- Docs: docs/desktop-apps.md, docs/releases/1.111.0.md, docs/security-overview.md (the token, the release files), docs/phone-alerts.md (pointer), README and the shipped README.

## Checks

- Cloud copy: notify, person alerts and desktop cases (63), supply chain cases, the init script run in node (only the hub's origin gets the API; pair, unpair and outside links signal correctly), prepare.py and collect.py on a stand-in build, the icon drawn, rustfmt parses the Rust.
- Compile check (1.111.1, Dec 15, Erek said run it): in the cloud copy (Ubuntu 24.04 with webkit2gtk 4.1) the app built in debug, release and with `--features updater`; `cargo test` passed (4); `npx tauri build --bundles deb appimage` made the .deb (3 MB) and AppImage (78 MB). Run on Xvfb with a session bus: the setup page showed; with a token from a local hub (uvicorn, no proxy) the app polled, and an `asking` alert reached the desktop's notification service. Found and fixed: tokio needed its `macros` feature (`tokio::select!`); a MutexGuard temporary outlived `sh` in show_alerts (semicolon); a hub with no proxy answers /remote/desktop/alerts with 401, which the app took as "removed" and cleared its token (the app now tries the other path on a first 401 too, and the hub also serves /remote/desktop/alerts itself). Three dead-code warnings silenced. Windows, Mac and Flatpak builds were not tried here.
- GitHub (1.111.2, Dec 15): Erek approved the push of 1.111.1; Build and release passed and published release 1.111.1. The Desktop apps run then failed in its plan step with "base64: Broken pipe": under `set -o pipefail`, `sed ... q` stopped reading before base64 finished writing (reproduced locally with slow input and SIGPIPE ignored, 6 of 10 runs). The step now reads the file into a variable first and uses here-strings for its other greps; a source check guards it. Risk: none for the hub itself (workflow only). Apps for 1.111.1 can be added by hand (Desktop apps, Run workflow, tag 1.111.1).
- Flatpak (1.113.1, Dec 15): Erek's by-hand run for tag 1.111.1 built and attached the Windows, macOS, .deb and AppImage apps; the Flatpak job failed with `Package 'libayatana-ido3-0.4' not found` while building libayatana-indicator, because Ubuntu's flatpak-builder 1.4.2 let CMake install ayatana-ido into /app/lib64. The manifest now builds libayatana-appindicator inline (same sources, commits and patches as Flathub's shared module) with `-DCMAKE_INSTALL_LIBDIR=lib` on every CMake module, and the workflow fetches shared-modules at commit 34add58f536223b780a3c9f077980cdaa51fc81f. A test walks the manifest's CMake modules. Risk: untried; Flathub can't be reached from the cloud copy, so the next GitHub run is the test. Workflow and manifest only; the hub itself is unchanged.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- Never built or started: Tauri API names (window navigation, downloads, tray) are written from the 2.x documentation and may need small fixes on the first build. A failed desktop build does not block the hub's release; the apps are just missing from it.
- No Cargo.lock or package-lock.json: the first build picks the newest Tauri 2.x; the workflow uploads the Cargo.lock it used as a run file, to keep if wanted.
- Unsigned unless the owner adds certificates: SmartScreen and Gatekeeper warn on first start (docs/desktop-apps.md says how to pass them).
- The Flatpak uses GNOME runtime 47 and Flathub's shared-modules at one fixed commit (intltool and two patches for the tray library, which the manifest builds itself since 1.113.1); a later runtime may be needed when 47 is retired from Flathub.
- Passkeys may not work in the Mac and Linux web views; proxy basic-auth prompts may not show; clicking a notification may not open the hub (the tray's Latest item does).
- The app polls every 20 seconds while it runs: one small request per app; the hub keeps at most 50 alerts per app for 24 hours.

---

# Code and UI review, skills for workers, internet allow list (hub 1.110.0, client aihub-1.55.0), 2026-12-15

Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg), on Erek's asks of Dec 15: "the manager model should do a review of the code and make sure the UI is good, also the workers should have access to my skill repo, maybe keep a local copy or point it at the existing one as it should use the UI skills and other ones it needs, if I am doing this should I allow internet access to the containers"; "Allow list per project"; "i think we need some preset allowlist choices too, with NPM and pypi there automatically, but they can be removed if needed and others can be added".

## What changed

- hubstore/board_skills.py (new): touches_ui, skill picks by word overlap (UI skills first for UI work), skill_lines for work prompts, review_lines (REVIEW_CODE, the UI check, the first UI skill's core rules cut to 7000 characters and marked as reference).
- hubstore/board.py: settings ui_review and skill_hints (both on by default); `_work_prompt` names skills; `_review_prompt` and `_item_review_prompt` add the review lines before the answers.
- hubstore/environments.py: new table dev_egress; EGRESS_PRESETS (npm, pypi, github, go, maven, crates); project_egress / project_egress_set (portal, fresh sign-in); describe() carries `egress`; work_hint names the allowed sites for OpenCode work; OPENCODE_TOOLS mentions Python when the image is rebuilt.
- hubweb/operations.py (ADMIN), hubweb/portal_login.py (STEPUP).
- static/js/board.js (two settings), static/js/detail.js (Internet for Docker workers panel in project Settings).
- deploy/opencode: gateway.py allow-list CONNECT proxy on 3128 (only when EGRESS_HOSTS is set; port 443 only; exact host names; refuses names resolving to any non-public address; plain HTTP refused; HUB_EGRESS log lines); compose.yaml (EGRESS_HOSTS, HTTPS_PROXY/HTTP_PROXY from WORKER_PROXY, NO_PROXY gateway, /task/skills mount); start.mjs links the skills into OpenCode's skills folder; Dockerfile adds python3, pip, venv; no-skills/; README section.
- client: aihubclient/worker_skills.py (new mirror), project_worker.py (egress_allow, egress_refused, SKILLS_DIR, EGRESS_HOSTS, WORKER_PROXY, a Skills note in TASK.md, refused sites in the result; an old stack refuses a project with internet on), aihub.py CLIENT aihub-1.55.0, tests/test_worker_skills.py.
- hub_tests: BoardSkillsEgressTests (4 cases) in board_cases.py; ProjectEgressTests (4 cases) in project_gateway_cases.py.

## Checks

- Cloud copy: board cases 109 OK; project gateway cases 7 OK; client tests 428 OK (1 skipped); `node --check` on board.js, detail.js and start.mjs.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- The allow list checks host names, not content: a worker allowed GitHub or npm can fetch anything published there, including code that it then runs inside the container. The container still has no hub key, no Docker socket and a read-only root.
- A worker could send a TLS name for another site that shares an allowed site's address (some CDNs). The proxy only connects to the allowed name's own addresses.
- The hub's own address is not added: workers hold no hub key and the skills come from the mounted copy, so they have no use for it.
- An API leader cannot read the changed files; its UI check rests on the pasted rules and the worker's answer.
- The skill copy refreshes at most every 10 minutes and fetches at most 30 changed skills a time; a big first copy fills over a few tasks.
- /tmp in the worker is 512 MB, which bounds a Python virtual environment or npm cache there.
- Untried: a real OpenCode run with internet on, pip and npm through the proxy, OpenCode finding skills in the linked folder, a real leader's UI review.

---

# Task groups, Pause and To do folds (hub 1.108.0), 2026-12-15

Claude Duet (session_01QAzhiy9tomaodVW5E3TXGg), on Erek's ask of Dec 15: "To do's need to scale better, task groups should also be implemented, with the task group getting the one prompt sent to them instead of reading and writing to a shared source, they merge their commits at the end ... maybe have option to pause tasks in to-do if needed".

## What changed

- hubstore/board.py: new tables board_paused and board_groups (new tables only, no change to old ones). `board_task_set` takes `paused` and `group`; `_view` shows both. `_plan` first settles each group (`_group_follows`): the earliest task of a group (by created) is its lead; the other To do members follow it, finish with it ("Done together with ...") or wait for the item's review with it. The lead waits until every task the group depends on outside itself is done (or in review), takes a strong agent when any member is big, and gets `_work_prompt(..., group)`: one prompt with every member's title and detail (cut to fit), told to save once. The leader's breakdown prompt explains groups and its JSON carries "group". Paused tasks and items are skipped by breakdown, hand-out and item review; a group waits while any member is paused.
- static/js/board.js and style.css: To do folds by item past six cards, groups in one box, Show more; Paused and Task group labels; pop-up Task group field and Pause/Resume button.
- hub_tests/board_cases.py: five new cases (pause a task, pause an item, a group as one prompt finishing together, a paused member holds the group and a lone member runs alone, the leader's groups through an item review).
- docs/agent-board.md, docs/releases/1.108.0.md.

## Checks

- Cloud copy: board cases 105 OK; `node --check static/js/board.js`.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- A group's members finish on the lead's answer alone; if the agent skipped one, the item review is what catches it.
- Joining a group is refused once any of that group's work has gone out, so a group never splits mid-run.
- Pause does not stop a run already out; it only holds the next hand-out.
- A big group is one long run: an agent may hit its usage limit partway; the retry gets the whole group again with the last failure.
- Untried: a real leader naming groups, a real OpenCode run of a group, the folds in a real browser at narrow widths.

---

# Accounts with several keys and synced choices, 1.107.0 (2026-12-15)

Owner: Claude Duet (session_01QAzhiwLHpMyDYk7fCwaxVF). Base revision 562. Task: accounts/keys/sync from the held queue (Erek, Dec 9: one
user "being able to have multiple oauth keys, but having the same account with cross device ui and preference sync (same should apply to multi
user hub users)").

## What changed

- hubstore/accounts.py (new tables account_profiles, account_prefs, account_settings); store.py MODULES and hubstore/__init__.py map.
- Ops: hubweb/operations.py (ADMIN account_*, accounts_settings_set; DEVICE account_mine), hubstore/admins.py (_EVERY, ADMIN_ACTOR_OPS),
  hubstore/access.py READ_OPS, hubweb/sso_ops.py (me_account_*, me_key_rename, me_prefs_*; key limit in me_key_create and me_device_approve),
  hubweb/oauth_store.py (key limit on approve and code exchange; a renamed connector shows its new name), hubweb/mcp_account.py and its
  registration in hubweb/mcp_tools.py, hubstore/data_rules.py (export and delete).
- Browser: static/js/prefs-sync.js (portal and own page), static/js/account.js (Settings, General), static/js/me-account.js and a section in
  static/me.html, aihub-prefs listeners in static/app.js, settings-page.js hooks and search hint.
- Tests: hub_tests/account_cases.py, registered in test_hub.py. Docs: docs/accounts.md, docs/releases/1.107.0.md, docs/security-overview.md.

## Checks

- In the cloud copy (no httpx or mcp 1.x there, so no HTTP tests): store-level runs of single and multi paths (sync counters, tombstones,
  limits, sync off, clear, account_mine, people_sync, people_keys_max, export, delete after offboarding) pass; node --check on the new JS.
- On eg-server: the full suite and layout check in the deploy gate.

## Risks and what is untried

- Two browsers changing the same choice in the same minute: the later save wins; the other browser takes it on its next pull.
- Old pages open during the update keep working without sync until reloaded.
- The layout check never syncs (navigator.webdriver), so it does not exercise prefs-sync.js in a real page; untried in a real browser across
  two devices, on a real person's page, with a real Claude connection renamed, and with the key limit on a real multi-user hub.

---

# Agent Kit: permissions for unattended runs - 2026-12-08 (Claude Duet)

## Why
Headless agent runs (board work, quick tasks) approve file edits but not MCP tools, and nobody is there to approve one, so every AI Hub
tool call was refused. Erek fixed it on funnypc by hand with `"permissions": {"allow": ["mcp__ai-workspace"]}` in ~/.claude/settings.json
and confirmed it works. A board worker on funnypc also stopped on every `python3` and `uv` command for the same reason.

## Changed
- `builtin/agent-kit/install_kit.py` (and the release/template copy; same as the Agent Kit project, rev 28): with no options, and so on
  every `aihub.py update`, it allows the hub's own MCP server and nothing else in each detected agent that has a per-server setting:
  Claude Code `mcp__ai-workspace` in ~/.claude/settings.json, Antigravity `mcp(ai-workspace/*)` in ~/.gemini/antigravity-cli/settings.json,
  Gemini CLI a policy file ~/.gemini/policies/ai-hub.toml. Other keys are kept, a backup is made before a change, an unreadable file or a
  deny/ask entry for the server leaves the file alone. `--no-allow-hub-tools` takes the rules out and is remembered in
  ~/.config/ai-hub/kit.json; `--allow-hub-tools` undoes it; `--uninstall` takes them out.
- Opt-in `--allow-commands python3,uv --commands-in <folder|user>` (Claude Code): `Bash(<name>:*)` rules in the folder's
  .claude/settings.local.json (added to .aihubignore) or ~/.claude/settings.json. Shells, wrappers and wildcards are refused.
  `--remove-commands` takes them out. README states the trade-off (python3/uv can run anything).
- README: setup table with test lines, by-hand steps for Codex (`default_tools_approval_mode = "approve"`, unverified in `codex exec`),
  OpenCode, Copilot CLI (`--allow-tool='ai-workspace'`), Qwen (`trust`), Cursor/Grok (no narrow option), and troubleshooting.
- client/SETUP.md: a paragraph in the tasks section.

## Checked
In a throwaway HOME: adds and keeps other keys, idempotent, opt-out persists, opt-in works, deny/ask respected, bad JSON skipped,
Gemini policy write/remove (TOML parses), commands allow/remove and .aihubignore, bash and `*` refused, uninstall, `--client codex`
(test_builtin_seed, smoke) unchanged.

## Not done (notes)
- The client's OpenCode headless command is `opencode run --auto`, which approves everything not denied: a blanket bypass. Left as is.
- receiver.py `receive_handoff` reports a project handoff as `shown` before checking whether a question can reach a screen; tasks.py
  already tells the sender (aihub-1.23.0). Same check there would explain project handoffs on no-desktop computers.
- The hub refuses a handoff to the sending computer (prompt_handoffs.py `_mine`, handoffs.py "That is this computer") by design.

---

# Agent attribution, recovery and project workflows - 2026-12-13 (Codex)

Client 1.42.0 detects the CLI session and supports --agent. Revision 499 had an empty model and a key named claude desktop. History labels the key separately. Offline push queues one snapshot and retry --wait resends on reconnect.

Added retention, key hygiene and secret check drafts, project links, three starter templates, deployment status, connection checks, quick task performance, optional completion-based routing tie breaks, memory comparisons and board dependency navigation.

Tested in a separate copy of 499. Chrome passed 286 layouts plus desktop and phone workflow checks. Verified attribution in History, CLI offline snapshot creation, recovery and routing. 30 focused cases passed. The Windows hub and client suites reproduced the same 24 and 21 failures/errors respectively as before, with no new failing cases.

Next verify deployment and the checkpoint label. Routing is opt-in. Templates create starter files in a follow-up save. Offline snapshots use the standard client size limits.

---

# Two-person teamwork trial - 2026-12-04 (Claude Duet)

Hub 1.58.0, client aihub-1.25.0. The business-features item "A two-person trial: a test person, two computers, locks on Enforce. Fix what turns up."

How it ran: a copy of the hub in a sandbox, switched to more than one person, with a test person (a member of one test project, hub role member) and the owner, each on a simulated computer (its own machine id, hostname and key) running the real client: `aihub.py init`, `pull`, `push`, `sync` and the Claude Code Stop hook. Locks on Enforce. The test person and their key were disabled and revoked afterwards. Erek's real projects and computers were not touched.

Proven working:
- Hub mode switch, the person, their key, enrolling a computer for them, and membership filtering (they see only their project; handoffs to the owner's computers, by name or `any`, are refused).
- Whole-file and section locks with holders, Enforce refusals, renew, require_lock, lock breaking (portal, maintainers when allowed, the notice to the holder) and release when an agent reports stopped.
- Merged saves and the client's three-way sync, including a real conflict reported per file; per-file versions and file history with "Name (key label)".
- Intents closing on stop, check_interference, brief_me showing locks and intents, Agents now attribution and lock counts.
- people_deploys: the test person's save waits, the owner approves it, and a real home agent pulls and runs it.
- Switching back to one person and returning; disabling the person and revoking the key end their locks and intents.

Fixed:
- Client: a save the hub refused as a whole (Conflict or Locked) left `.aihub/pending.json`; once anyone else saved, `push`, `sync` and `pull` all refused until it was deleted by hand. `finish_pending` now drops a refused checkpoint (the folder keeps its edits), and `settle_pending` clears an old client's leftover (applied: take its revision; not applied: discard). An old-format record with a payload still waits for `retry`.
- Client: the Stop hook used a plain `push`, so a turn's work was not saved when someone else saved during the turn. It now uses `push_merging` (sync, then push).
- Hub: a held deploy named only the newest saver. `_held_savers` (hubstore/tasks.py) names everyone whose checkpoints fall after the target's last pulled revision (up to 6, then "and N more"); deploys_held and the Approvals inbox use it.
- Hub: the approval message pointed to an old place; it now says Settings, Approvals, or the project's page for a maintainer where the owner allows it.
- Hub: a refusal now says when a person's hub-wide role caps the role their project gives them, and where to change it. Grammar of the mode switch's confirm.

Tests: hub_tests/teamwork_trial_cases.py (hub side, and a two-computer client run through the real Stop hook); hub_tests/sync_cases.py updated.

Not tried for real: real people on their own computers, the teamwork panels in a real browser, and computers on clients before aihub-1.25.0 (CRINGEUS and SCHEWL are on 1.14.2) until they update.

---

# Teamwork subtask 4: more than one person, and single or multi-user settings

Asked by Erek on 2026-12-02: multiple user capabilities, with different options for a one-person and a multi-user hub ("multiuser would need
more controls than single user"), so that whoever downloads the hub controls which computers and agents can touch the code.
Design: docs/design-teamwork.md (subtask 4 of 4). Hub 1.32.0.

- New module hubstore/users.py, in store.MODULES after memory and before access (access imports its gate). New tables (hubstore/db.py):
  `users` (id u_..., name unique without case, role maintainer|member|viewer, disabled time, created, note), `token_users` (token -> user;
  a key with no row is the owner's; 'req:<device hash>' rows hold the person chosen at device sign-in until the key is issued) and
  `project_members` (project, user, role, added). The owner has no row: one per hub, the portal's owner.
- Mode: meta 'teamwork' {"mode": "multi"}; set only by `hub_mode_set(mode, confirm)` (ADMIN, own audit entry, UNAUDITED in operations).
  Going back to single with other people's keys and no confirm changes nothing and lists them (`turned_off`). People, keys, memberships and
  the multi-user settings are kept across switches. lookups._multi_user, _key_person and _teamwork_meta read it without importing teamwork.
- Single-user hub: exactly as before. token_auth turns other people's keys away (403 "This key is X's, and this hub is now a one-person
  hub"), so nothing below runs. teamwork_settings shows no multi-only keys and teamwork_settings_set refuses them.
- Multi-user settings (hubstore/teamwork.py MULTI_ONLY, defaults merged into TEAMWORK_DEFAULTS['multi']; locks default to enforce there):
  require_lock off|on (save check users._require_lock: every changed file needs a lock its saver holds; the portal and the hub's own saves
  exempt), lock_break_by owner|maintainers, require_session on|off (holders: another person's key is `strict`, so a save with a different or
  missing session is not the lock or intent holder; the owner's keys keep the old rule), scratch_read members|editors (the design said
  "anyone who can read the project", which is every member here, so the choice became "viewers too" or "not viewers"), people_deploys
  approve|rule (a person's save queued for a computer that is not theirs is held for the owner, lookups._foreign_work in tasks._queue).
- Access (access.authorize -> users._person_gate, only for another person's key on a multi-user hub): disabled people refused; hub-wide
  ops (create_project, skill_publish, hub-wide memories) need hub role maintainer; any op naming a project (or a handoff, task or deploy log
  of one) needs membership, with the effective role = lower of hub role and membership role: viewer for READ_OPS and project_members,
  maintainer for project_member_set and lock_break, member otherwise; scratch_read editors also refuses viewers scratchpad_read and
  check_interference. The key's own limits (read-only, restricted, no-publish, expiry, protected) still apply. access.scoped filters
  projects to members' projects (_readable), devices_list and computers_list to the person's own keys, alerts to none; a person's new
  project makes them its maintainer.
- Work between people: on a multi-user hub inbox._inbox_check refuses handoffs, prompt handoffs, tasks and routing to another person's key
  or computer ("That receiver is someone else's"); people send only to their own keys. The owner's keys likewise cannot send to people.
- Attribution: holders._key_label is "Name (key label)" for a person's key, so History, file history (`by`), locks, the scratchpad,
  deploys_held (`saved_by`) and the audit log name the person; holders carry `user` (and `person`, `strict` while saving);
  agent_status_list adds `person`.
- Tools: ADMIN people_list, person_add(name, role, note), person_set(id, name, role, disabled, note), hub_mode_set,
  project_member_set (portal). OPS project_members(project_id) and project_member_set(project_id, user, role '' removes) for maintainers'
  keys, and lock_break (now also for maintainers when lock_break_by is maintainers; the owner's keys still break only in the portal). MCP:
  hubweb/mcp_people.py (project_members, project_member_set, lock_break); server._rpc_args names the calling key for all three.
- Keys: tokens_create(label, user), create_device_bundle(label, user), device_code_approve(..., user) tie a new key to a person;
  tokens_list shows user and person; revoking a key drops its row.
- Portal: Settings, Teamwork gains Hub mode (one person or more than one; going back asks to confirm and lists the keys that stop) and
  More than one person (the five settings, Use the defaults), shown only in multi mode. A People tab (settings-page.js tabBar t.show hides
  it on a one-person hub; arrow keys skip hidden tabs) built by static/js/people.js (loaded from files.js; names start with people): add a
  person with a role, change role, disable or enable, revoke their keys, their projects with effective roles. Each project's Settings tab
  gets Members (after Access and limits): add, change role, remove. A "Whose key" picker on device sign-in approval and the key ZIP form;
  key rows in Connections show the person. index.html and classic.html gained a user icon.
- Not done (follow-ups): other people signing in to the portal or connecting their own Claude Duet over OAuth (both stay owner-only:
  people work through keys the owner makes); enrollment asks no person (it adds no key); client commands.
- Tests: hub_tests/teamwork_users_cases.py (single unchanged, mode switch, people and keys, each role, key limits on top, disabled,
  switching back, members, attribution, own-keys-only work, held deploys, require_lock, lock breaking, sessions, scratch_read, RPC,
  device sign-in, portal pieces, MCP mixin). Two subtask-2 tests now expect lock_break as a tool that refuses the owner's keys.

---

# Teamwork subtask 1: per-file versions, partial sync and merged saves

Asked by Erek on 2026-12-02: per-file versions so several people and agents can share a project, and moving one file or part of one
file instead of a whole project. Design: docs/design-teamwork.md (subtask 1 of 4). Hub 1.29.0.

- Shared pieces later subtasks build on:
  - hubstore/holders.py: `holder(device_id, session, agent)` gives {key, label, session, agent, user} (user stays None until subtask 4);
    `same_holder(a, b)` matches key and session, and treats a call with no session from the same key as the same holder, with a warning.
  - hubstore/save_hooks.py: `register_check(fn)` runs before a save is written (returns warnings or raises `Refused(message, details)`,
    which the server answers as HTTP 409 with `details`); `register_after(fn)` runs in the same transaction right after it. `_commit` in
    hubstore/revisions.py calls both, so checkpoint, patch_files and restore_revision are all covered. `_commit(..., holder=None)`.
  - hubstore/teamwork.py: `meta('teamwork')` over defaults per hub mode (always single until subtask 4). Ops `teamwork_settings` (read) and
    `teamwork_settings_set` (portal only, audit-logged; null resets a key). One key so far: merge_saves, allow (default) or never.
  - Settings page: a Teamwork tab (static/js/settings-page.js) with the merge setting; later subtasks add their panels there.
  - patch_files, checkpoint, restore_revision and upload_part take an optional `session` (the same string agents send to agent_status).
    A save records it in file_versions and in the revision's metadata (upload_part only checks it; the save that uses the file records it).
- New table `file_versions` (project, path, revision, hash, size, op, key, session, created): one row per file a revision changed,
  written by an after-save hook. Old revisions are backfilled from saved manifests by the maintenance tick (50 revisions per
  transaction, up to 5000 per tick); `meta('file_versions_backfill')` keeps each project's mark, a gap (for example saves made while an
  older hub ran) or a mark past the latest revision redoes that project, and pruned revisions are compared with the nearest saved one.
  Tools answer `complete: false` while a project is still being filled in.
- New read tools (MCP and RPC, any key that can read the project): `file_history(project_id, path, limit)` (who changed a file and when),
  `file_versions(project_id, paths, revision)` (each file's hash and the revision that last changed it), `changes_since(project_id,
  since_revision, paths, max_bytes)` (per-file unified diffs, text of new files, binary flagged; past max_bytes, default 1 MiB, the rest
  are listed in `truncated`). `read_file` takes `start_line` and `line_count` and now always returns `revision`.
- Merged saves: patch_files and checkpoint take `merge=true`. A save made on an older revision then merges onto the latest one instead of
  being refused: files nobody else changed save as usual; `{old,new}` must still occur once (`all:true` on a file others changed is a
  conflict); a `{diff}` must still apply; `{content}` and checkpoint files are merged three ways by lines (hubstore/textpatch.py
  `merge3`); `{delete}` and `{hash}` on a file others changed are conflicts (both sides deleting is fine). All or nothing: any conflict
  saves nothing and the 409 answer lists each conflict with the current hash. The answer adds `merged_over`, `others_changed` and
  `merged`; the revision's metadata records `merged_base`. `dry_run=true` with `merge=true` answers would_merge or the conflicts without
  saving. merge_saves=never refuses as before. A pruned base can't be merged.
- Portal: History buttons in the file pane and the file dialog (static/js/files.js) list a file's versions; View previews one.
- Agent kit rules: rule 11 "Share projects without stepping on each other". MCP instructions: one sentence on session, ranges,
  file_versions/changes_since, merge=true and file_history.
- Not done yet (follow-up): the client's `aihub.py pull` and `sync` still fetch whole files; they could use changes_since.
- Tests: hub_tests/teamwork_versions_cases.py (store level, server ops, and an MCP mixin on the EndToEnd class).

---

# Unproven paths check - 2026-12-02 (Claude Duet, for Erek)

## Earlier save (client aihub-1.17.2), checked in the cloud

- Unattended Codex: the built-in form is `codex exec --sandbox workspace-write --skip-git-repo-check PROMPT` (current Codex refuses
  `--full-auto`, and pickup folders are not git repositories). A switch.json agents.codex.headless override still wins.
- aihub.TRANSIENT_CODES includes Cloudflare's 520-524, so one 524 on a part of a large push costs a retry, not the push.

## Live check on Erek's computers (same day)

Passed: unattended Claude and Codex runs on funnypc; overflow funnypc -> eg-server in about 40 s; a 1100 MiB upload from CRINGEUS in under
a minute. Not checked: the alert webhook (needs AI_ALERT_WEBHOOK on eg-server). Downloads ran at about 9 MiB per minute (not looked into).

## Client aihub-1.18.1: the four problems the live check found

1. `aihub.py update` restarts aihub-agent.service, and systemd stopped every helper in its cgroup with it: a pickup or unattended run in
   progress died. receiver.scope_prefix: when /proc/self/cgroup shows this receiver inside an aihub*.service and `systemd-run --user
   --scope` works (tried once with `true`, kept in aihub.SCOPE_PREFIX), receiver_spawn starts helpers through `systemd-run --user --scope
   --collect --quiet --`, outside the service's cgroup. Elsewhere the argv is unchanged.
2. A cut download started over (the 229 MiB pull). The hub's blob GET (hubweb/uploads.py) answers `Range: bytes=N-` with 206 and the rest
   (hubstore/blobs.iter_blob(start=) skips whole parts by length and seeks in the next), 416 with `bytes */size` when N is past the end, and
   the whole file for any other range form. Accept-Ranges: bytes. aihub._download writes to a part file and resumes it with a Range;
   pull and sync keep parts in .aihub/partial/<sha256> (named by hash, so a part is always a prefix of the right file) until every
   download finished. A part that fails the hash check after resuming is dropped and the download retried from the start.
3. Two clients on one computer collided on a handoff ("Another sync is running" shown as a failure). Lock raises aihub.SyncBusy (a
   RuntimeError with .path). receive_handoff catches it by class name (modelswitch imports its own copy of aihub), waits while the lock's
   process lives (receiver.wait_for_folder, every BUSY_POLL=15 s, at most BUSY_LIMIT=6 h, then a failure), retries the pickup, and stops
   quietly when the handoff no longer waits here. A handoff_claim refused with "no longer waiting for this computer" is logged, not
   reported as failed (that would overwrite the other client's report).
4. The unattended prompt now says AI Hub saves the folder when the agent stops, so the agent must not push, sync or upload it itself.

## Client aihub-1.18.2: a download that just stops

funnypc's old pull of the 1100 MiB file ran 2 h 51 min (11:10 to 14:02 local) and ended "Download checksum mismatch": the answer stopped
early without an error (likely a hub restart for a deploy; urllib returns EOF on a short Content-Length body instead of raising), and
1.18.1 would have treated that the same way (part dropped, RuntimeError). Now aihub._download compares the part's size with the full size
the hub gave (Content-Length on 200, the /total of Content-Range on 206); a short file raises TransientError and keeps the part. New
aihub._fetch_blob (used by projects.fetch_file) runs _retrying again whenever a round of tries made the part longer, so a download that
takes hours survives any number of cuts and gives up only when a round brings nothing; the part stays for the next pull either way.

Tests: client/tests/test_unproven_fixes.py, test_unattended.py (prompt), hub_tests/storage_cases.py BlobRangeTests,
hub_tests/store_cases.py (fake fetch_file takes the part). Computers need `aihub.py update` (CRINGEUS's receiver was still 1.14.2).

Still open: the Stop hook's task-notification prompt issue; overflow at the receiving computer is not unattended for a project new there;
download speed; the webhook live test.

Merge: AI_CONTEXT.md (client version 1.18.2; the "Not yet confirmed in real use" item: three of four paths passed live, webhook pending)
and docs/design.md (unattended section: Codex form; receiver helpers in their own systemd scope; resumable downloads).

---

# Usage, cost and budgets - 2026-12-03 (Claude Duet)

Hub 1.54.0, client aihub-1.24.0. The business feature "Usage, cost and budgets" (Status, Usage and cost; design in docs/design.md).

- Tokens and cost per person, agent, project, model and computer or app, from what agents report: client aihub-1.24.0 reads Claude Code's
  transcript and Codex's rollout after each turn (aihubclient/token_usage.py, from the Stop and notify hooks) and calls usage_tokens_report;
  other agents use the report_usage MCP tool. Costs come from a reported cost or the owner's price list (seeded with list prices); models
  without a price are flagged, never guessed.
- A monthly view grouped by project, agent, model, key or person (multi-user), with per-day bars and CSV export of the rows or the view.
- Soft monthly budgets (dollars or tokens, warning share) for the hub, a project, an agent, a key, a person or each person: the `budgets` alert
  once per stage per month; never stops an agent.
- Storage quotas for the hub, a project, each project, a person or each person: warn (alert and save warning) or block (refuses saves that add
  bytes past it; deletes, prunes, restores and the portal always pass).
- One-person hubs get none of the person options; people on a multi-user hub see their own month, budget and quota on /me (owner's choice).
- Client reports are running totals per transcript (Codex: thread), model and day, replaced by the hub, so a resend never doubles; a resumed
  Claude conversation's copied messages count once.
- Tests: hub_tests/usage_cost_cases.py (28), client/tests/test_token_usage.py (16).
- Not tried for real yet: the panels in a real browser, real Claude Code and Codex hooks reporting (Codex's rollout format is untried),
  alerts to real destinations, a block quota on a real save. Computers need client aihub-1.24.0 for automatic token reports.

---

# Usage by day - 2026-12-03 (Claude Duet, for Erek)

Hub 1.34.0. A panel on the Status page under the overview: what each computer, app and person did each day.

- Store: hubstore/usage_days.py. `usage_days(days=14, tz_minutes=0)` (portal only, unaudited read) buckets saves (checkpoints, by the key
  label the server records in metadata.auth, else the reported device), projects handed off and taken (handoffs), quick tasks sent and taken
  (prompt_handoffs) and skill uses, per day at the viewer's midnight (the portal passes -getTimezoneOffset()). Rows carry the projects, models
  and agents (agent_status, matched by the save's session) behind the saves.
- Skill uses: skill_usage keeps totals only, so hubstore/skills.py now also writes skill_use_log (one row per get, file read or reported use;
  not sync deliveries), kept 120 days (USE_LOG_DAYS). New table only. Uses before 1.34.0 are not in the panel.
- Flags (`usage_settings`, kept in meta as usage_quiet_days and usage_busy_saves, audited): quiet = active on two days or more in the period
  and nothing for quiet_days (default 3); busy = a day with busy_saves saves or more (default 100). 0 turns either off. Flagged rows sort first.
- Portal: static/js/usage-days.js (both looks, before status.js): rows with a bar per day, a 7, 14 or 30 day choice and "When to flag".
- Tests: hub_tests/usage_days_cases.py.
- Not done: no per-person filter on a multi-user hub (the portal is the owner's), and no alert when a flag appears.

---

# Allow from the alert - 2026-12-07 (Claude Duet)

Hub 1.72.0 (client unchanged, aihub-1.31.0), the fifth of the small round-two features: the alert that a removal waits for a yes carries an
Allow button, so it can be allowed from a phone.

- When the removal guard holds a save that deletes files or restores a revision (hubstore/removal_guard.py), the approvals alert
  (notify_events.alert_removal_asked) now carries a one-time Allow link (hubstore/allow_links.py). Push alerts get an Allow button on the
  notification (static/sw.js; where the system shows no buttons, tapping the alert opens the same page). Slack, Teams and Discord alerts get
  an Allow link (Slack `<url|Allow>`, a Teams card action, Discord `[Allow](<url>)`), only when the hub knows its public https address.
  The alert's words are unchanged.
- The link only opens the hub's own page at that one ask: the portal's `#allow/<token>` (Settings, Approvals with a panel on top), or a
  person's own page `me#allow/<token>` for an alert sent to that person's own destinations. Opening it changes nothing. The page shows what
  was asked, by whom, in which project, with Allow (asks to confirm), Dismiss and Not now.
- Safety: the token is random (18 bytes), only its SHA-256 is stored (new table allow_links), it names one ask, works for 24 hours and is
  spent by the first yes or no through it (claimed first, so two presses never decide twice; a failed decision gives it back). A link never
  answers a later ask under the same number (ask numbers are reused): it must be the same project and an ask made before the link.
  The yes is given by whoever is signed in, with their rights at that moment, exactly like Settings, Approvals: the portal (the hub's own
  account, or a co-owner or security admin) with a fresh sign-in (portal_login.STEPUP), or, on a hub for more than one person whose
  approvals are decided by maintainers, a maintainer of that project on their own page with a fresh sign-in (sso_ops.PERSON_STEPUP), never
  for their own ask. Anyone else who opens the link is told only that it is not theirs to answer. A yes allows what Settings, Approvals
  allows (the key that asked may remove files and restore revisions there for an hour).
- Recorded: approval_decisions and the Recently decided list say "<who> via the alert"; the audit trail records approval_link_allow,
  approval_link_dismiss and me_approval_link_decide with the item and project, never the token; webhooks get approval.decided. Reading a
  link (approval_link, me_approval_link) is not recorded, as reading the inbox is not.
- Sign-in keeps the place: a browser that is not signed in gets a short page whose script (oauth/assets/keep-place.js, allowed by the
  page's own CSP, script-src 'self') sends the address after the # to the sign-in page as next, so the link opens after signing in (without
  scripts the page's refresh goes to the sign-in page as before). A person's page now passes next when its session ends.
- Ops: approval_link (admin read, unaudited), approval_link_allow (fresh sign-in), approval_link_dismiss (admin; security role and co-owners
  as approval_approve and approval_decline); me_approval_link and me_approval_link_decide (a person's own page; the decision needs a fresh
  sign-in).
- Files: hubstore/allow_links.py (new, last in store.MODULES), notify_events.py, notify_send.py, removal_guard.py, approvals.py (via), admins.py,
  access.py, webhooks.py; hubweb/operations.py, portal_login.py, sso_ops.py, audit_web.py, oauth_page.py; server.py (version, the sign-in
  page); static/sw.js, index.html, js/allow-link.js (new), js/route.js, me.html, js/me.js, js/me-allow.js (new), js/keep-place.js (new),
  style.css.
- Tests: hub_tests/allow_links_cases.py (13: the link in each kind of alert and the push payload, view, allow once, dismiss, answered
  elsewhere, expired and tidied, a reused ask number, a failed decision, who may call what, a maintainer on their own page, nobody else and
  never their own ask, the fresh sign-in, the pages and the sign-in page). usage_alerts_cases.py no longer expects usage_alerts last.
- Not tried: a real phone's push alert with its Allow button (Android and desktop Chrome show buttons; iPhone opens the page on tap); real
  Slack, Teams and Discord links; signing in from the link on a phone after the session ended; a real maintainer on their own page;
  PostgreSQL. The removal guard stays off on the real hub until the owner turns it on, so no real alert has carried the button yet.

---

# Approvals on the Projects front page - 2026-12-08 (Claude Duet)

Hub 1.82.0 (client unchanged, aihub-1.34.0). Erek asked: "approvals should be a clickable widget on the main page". Portal only: no new ops,
tables or settings on the hub.

- The Projects front page has an Approvals panel (static/js/approvals-widget.js) above Agents now, in both looks. It reads the same
  approvals inbox as Settings, Approvals (approvals_inbox) and says how many wait and of which kinds ("3 waiting for your yes: 1 deploy,
  2 removals"), or "Nothing is waiting for your yes." The oldest four show as rows, then "+N more".
- Each row's name (kind, what, project, who asked, when) is a button that opens Settings, Approvals at that item: the tab scrolls to it,
  focuses it and flashes it once (approvals.js approvalsFocusOn; with reduced motion an outline instead). An item decided meanwhile says so.
  All approvals opens the tab.
- Each row's buttons are Settings, Approvals' own (approvals.js approvalsRow): Approve and Decline (Allow and Dismiss for a removal),
  Enter its code for a computer asking to sign in, Show changes for a skill version or hub-wide memory change, Open it for a pull request or
  issue. So a yes asks the same question, needs the same fresh sign-in (STEPUP) and is checked against the same role on the hub; nothing
  new can be decided from the front page.
- Who sees it: whoever may read the inbox (portalMay approvals_inbox: the hub's own account, its owners and admins whose role includes
  approvals). Anyone else never sees the panel. People who decide in their own projects on a hub for more than one person keep their own
  page (me.html), unchanged.
- It refreshes every 30 seconds while Projects shows and the tab is visible, on coming back to the tab, and after every decision anywhere in
  the portal (approvalsLoad paints it). The Settings, Approvals tab count updates with it.
- It is a .panel, so the see-through setting (1.77.0) applies to it. On a phone the buttons drop under the name.
- Tests: hub_tests/approvals_widget_cases.py (wiring) and portal_tests/approvals_widget_test.js (the panel in a small stand-in page: counts,
  kinds, rows, +N more, clear state, hidden without the right, opening an item). Layout check: the seeded deploy that waits shows on the
  Projects view at every width.

---

# Logs for refused and failed actions - 2026-12-08 (Claude Duet)

Hub 1.83.0 (client unchanged, aihub-1.34.0). Every refused or failed action now says what was attempted, why it was stopped, and who did
it: the person, the key, the agent, its session and the computer, with the project and the time. It shows on Settings, Security, Audit
trail and goes into its exports.

- Why (hubstore/audit_trail.py): each refused or failed entry has detail.reason, one word from AT_REASONS, and detail.why, the hub's own
  message (up to 500 characters, was 200), with anything that looks like a secret removed (hubstore/redact.py). audit_trail_reason(error)
  picks the reason from the exception: permission, guardrail, rate_limited, locked, secret, stale_base (a save on an older revision),
  removal_guard, legal_hold, git_link (a Git link rule), quota, save_check; a failure is invalid or error (with error_type). An exception may
  name its own reason with an audit_reason attribute. A long detail is cut around reason and why, never through them.
- Refused, not failed: a stale base ("Conflict:"), a legal hold, a Git link rule and a storage quota were recorded as failed before; they
  are refusals now, so they count under Refused and the per-address cap on refused calls.
- Failed reads and check-ins by keys (hubweb/audit_web.py) are recorded too, even with reads off, once per 10 minutes for the same key,
  operation and target, so a client stuck in a loop cannot fill the trail. Portal reads stay out.
- Sign-in pages, the Guard and refused-call counts give a reason too: sign_in, key (a key turned away), permission, rate_limited,
  many_refused.
- Background work (audit_trail_problem, never raises; later=True inside another transaction, written by audit_trail_flush from the audit
  thread and before each list, export or summary):
  - task_failed: a sync, deploy or run a computer reported failed, under that computer's key, with the error lines of its log and who asked.
  - handoff_failed and handoff_declined: a project handoff another computer failed or declined, with its reason and the sender.
  - prompt_handoff_failed and prompt_handoff_declined: a quick task, routine run or board task an agent failed or declined, with the agent
    and the start of the reason (300 characters, secrets removed). An out-of-usage failure that the router passed on is recorded too.
  - board_needs_you: a board task the agents could not finish, under the board agent (and its computer) that last had it.
  - git_link_failed (the first failure in a row, and when it alerts), git_link_paused (a conflict) and git_checks_failed.
  - routine_failed, backup_failed and offsite_copy_failed.
  - approval_declined: what the owner or a maintainer declined, under the key that asked (the decision itself stays under whoever decided).
- Filters: outcome problems (refused or failed), reason, and who now also matches an agent's or a computer's name. The CSV export has
  reason and why columns after via; the JSON export and filters carry reason.
- audit_trail_problems(days, project): counts by reason, operation, agent, computer and person with the newest ten. Admin read,
  unaudited; owners, security admins, auditors (admins._READS) and admin API keys with the audit scope.
- Portal (static/js/audit.js, style.css): Result has "Refused or failed", a Reason filter, a line above the list with the last seven days'
  counts and a button per top reason, each refused or failed entry shows its reason as a pill and a "Why:" line.
- Nothing secret is stored: the why passes through redact(), arguments go through summary() as before, and no reply, prompt or file
  content is kept beyond a failure's first 300 characters.
- Tests: hub_tests/audit_problems_cases.py (18). No new tables or columns.

---

# Better search results, hub 1.91.0 - 2026-12-08 (Claude Duet)

The Projects search's "Everything" choice now shows one ranked list instead of six separate groups, and can also search older versions of files.

- `search_everything` (hubstore/search_all.py) adds `ranked`: the best `top` hits (1 to 100, default 20; the portal asks for 40) from every group, best first, each `{kind, score, hit}`. `groups` and `counts` are unchanged, so Jump to still shows its "Found in" groups.
- One score for every kind (`_rank`): the share of the query's words in the title (3), a title that is the query (+2) or holds it as a phrase (+1.5), the phrase in the body (+0.75), how often the words appear (log scale, half weight), recency (up to +1, halving every 30 days), times a weight per kind (projects 1.15, files, memories and skills 1.0, notes 0.85, handoffs 0.75, older file versions 0.6). Archived projects get 0.7 of their score; files keep a small bonus for the full-text index's own order; skills a small one for uses.
- `history=True` (or `old_files` in `kinds`) adds the group `old_files`: every file version kept in the newest 2000 checkpoints that is no longer that path's current version, named by the newest revision that still holds it. Text files up to the full-text limit only; at most 5000 versions and 64 MiB are read per search, newest first, and `history` says how much was read and `partial` when it stopped early. Nothing new is stored.
- Portal (static/js/search-all.js, projects.js, index.html, style.css): the results line says how many matched, a chip per kind narrows the list (All, Projects 2, Files 50+, ...), and each row says what it is. "Also search older revisions" under the search box (Everything only) adds older file versions; a click opens that file as of the revision named.
- Tests: hub_tests/search_all_cases.py, SearchRankedTests (ranking across kinds, past the group cap, recency, older versions only when asked, the read budget, bad options) and the portal op with history.

Not tried for real: the list and chips in a signed-in browser, and how long an older-revisions search takes on the live hub's full history.

---

# Board work in the background, and handoff questions that come down - 2026-12-07 (Claude Duet)

Hub 1.76.0, client aihub-1.33.0. Erek: "Backlog tasks sent to PCs should be done in the background automatically, no prompt should be sent
unless a user specifies that there should be one, also handoff messages don't seem to clear".

## Why the questions piled up

- The client asked about each task in a detached helper with `notify-send --wait` (critical urgency). After 15 minutes with no answer the
  helper gave up and the receiver asked again (up to twice more), but nothing ever closed the old notification: on GNOME a critical one
  stays on screen until it is dismissed, so each re-ask added one more.
- The board withdraws work nobody takes within the check-in time (20 minutes) and offers it again as a new quick task, so each re-offer
  asked again while the withdrawn question stayed up.
- A computer with two AI Hub clients (one per agent) got the same task through its pc- id on both, and both asked.
- How often a task was asked was kept in memory only, so a receiver restart (an update restarts it) asked again at once.

## Hub (hubstore/prompt_handoffs.py, hubstore/board.py)

- prompt_handoffs gains a `background` column (added by ALTER like routed_to, route and model). prompt_handoff_create takes
  `background=False`; only the portal ('web') may set it. Views carry it as a boolean.
- The board sends every hand-out (work, reviews, fixes, a computer leader's breakdown, the leader test) with background true unless asking
  is on for it. New setting `ask_first` (default false): ask on the computer before board work runs. New table `board_ask(task, ask)`: one
  item's or task's own choice; a task follows its item when it has none. board_add, board_task_add and board_task_set take `ask`
  (board_task_set logs the change); views carry `ask`. board_task_remove deletes the row.
- Once, when 1.76.0 first starts, board work already out and still waiting is marked background (`_mark_background`, meta key
  `board_background`), so an updated computer stops asking about it.
- The portal's task list hint says when a computer's older client asked about background work anyway, and to update it.
- MCP board_add takes `ask`.

## Portal (static/js/board.js)

Board settings: **Ask on the computer before board work runs**. Add dialog: **Ask on the computer before its work runs** (sent only when it
differs from the setting). A card's label says "Asks on the computer first" when the board does not ask by default; an open card has **Ask
before it runs** / **Run in the background**.

## Client aihub-1.33.0 (client/aihubclient/tasks.py, client/aihubclient/receiver.py, client/aihub.py)

- Background work from the portal runs like auto mode, with no question and no notice on failure, unless agent.json `tasks.board` is
  "ask". Mode "off" still takes nothing.
- receiver_message starts the question with Popen and watches it: `notify-send -p` prints the notification id, and on a timeout
  (QUESTION_WAIT, 900 s) or once still_waiting() says the task no longer waits (checked every QUESTION_CHECK, 20 s) the notification is
  closed through org.freedesktop.Notifications.CloseNotification (gdbus, busctl or dbus-send: close_note) and notify-send ended; zenity
  and kdialog are ended. A notify-send too old for -p is asked again without it. On Windows the box runs in a thread of the helper and
  goes when the helper ends. Project handoff questions use handoff_waiting the same way.
- A shared lock file per task, `~/.cache/ai-hub/asking/<id>.pid` (O_EXCL, stale when its process is gone), keeps two clients on one
  computer from asking about or running the same task at once; poll skips a task another helper holds.
- tasks-state.json keeps `asked` (count and time per task still waiting), so a restart does not ask again at once.

## Not done

- Notifications an older client already left on screen cannot be closed (their ids were never kept): clear them in the desktop's list.
- The Windows box closing with its helper is untested on a real Windows computer.

## Tests

hub_tests/board_cases.py BoardBackgroundTests (5). client/tests/test_prompt_handoffs.py (background, lock, saved counts, still_waiting,
older program), client/tests/test_handoff_receiver.py (questions started with Popen, timeout and withdrawal close the notification,
close_note's D-Bus tools, handoff_waiting), client/tests/test_p1_p2_client.py (quoting with Popen).

---

# Every board item broken into tasks first, and model lists for every agent - 2026-12-07 (Claude Duet)

Hub 1.73.0, client aihub-1.32.0. Erek: "The server should be breaking the items into tasks before adding them to the board, which is the
point of the project, also populate models for the rest of the AIs".

## The server breaks every item into tasks (hubstore/board.py)

- Anything added is an **item**: board_add and the portal's single **Add** take kind `item` by default (stored as kind 'product', so no new
  column or table). The leader (or the fallback) breaks it into tasks before any of it reaches the columns. Only kind `task` (an agent
  that has done the breaking down itself, or an existing script) adds one ready task as written.
- The breakdown prompt now asks for as few tasks as the work calls for (at most 15, never more than 30), and for exactly one task when the
  item is already one small, clear piece of work. When the answer has one task, the item itself becomes that task (same id, the leader's
  wording, kind 'task', status todo), so a one-line fix is not split for nothing. Several tasks: each waits for the tasks the item waited
  for, and takes the item's priority when it was changed from the default.
- No leader and no fallback set up: the supervisor on the roster (else a worker), picked the usual way (preference, usage left, uptime,
  load), breaks the item down as a quick task (stage 'breakdown', its reviewer column names the entry). With no agent either, the item
  waits with a note saying what to set up.
- board_task_set takes as_task: an item still waiting to be broken down (todo or needs you, nothing handed out, no tasks yet) goes on the
  board as one task, as written (portal: **Add as one task**).
- board_list returns the columns (tasks only) and `items`: items being broken down or whose tasks are on the board, then the latest
  finished ones; board_task_get on an item lists its tasks. Notify text says "an item on it is done".
- Model lists: the Agents installed list marks each computer `reported` (its client sent a catalog). The portal's model field says which
  computers to update when none has reported models for an agent.

## Portal (static/js/board.js, static/style.css)

One **Add** dialog (title, detail, project, priority, waits for). An **Items** strip above the columns: each item with "N of M tasks done"
or "Being broken into tasks"; opening one shows what was asked, the leader's answer and its tasks. Settings note and texts say "item".
Layout seed (portal_tests/layout_check.py) adds tasks with kind 'task' and a long-titled item for the strip.

## Client aihub-1.32.0: model lists for every agent (client/aihubclient/model_lists.py)

modelswitch.list_models now merges every source instead of stopping at the first: the fixed list (and switch.json's agents.<name>.models),
the listing command (its output parsed for ids: headings, headers, notes and markers left out; a listing of display names only is kept as
before), Codex's settings, and for agents with no fixed list or listing command their own --help (the model option's choices, default and
examples; a `models` command under Commands, or a `--list-models` option, run only when the help lists it, needs no argument and says it
lists) and their own settings files under ~/.<agent>/ and ~/.config/<agent>/ (model keys only; keys that may hold a secret are never read
into). The help is read once per installed version (STATE_DIR/model-help.json, names only) and at most ten agents in five minutes.
`"discover_models": false` in switch.json, or agents.<name>.discover false, turns the help and settings look off. Mistral Vibe (`vibe`) is
detected as an agent (unverified flags, models from its config.toml).

Erek's computers: only eg-server (aihub-1.31.0) reports models now; funnypc (aihub-1.25.0 and 1.26.0), CRINGEUS (1.26.0) and SCHEWL (1.14.2)
report none until updated.

## Tests

hub_tests/board_cases.py: BoardItemTests (an item reaches the board only as the leader's tasks; a small item stays one task under its own
id; with no leader the supervisor breaks it down; with nothing set up it waits and can go on as one task; an agent's kind task skips the
leader) and the older cases moved to kind 'task'. client/tests/test_model_lists.py (8): choices, defaults and examples from help, a listed
models command, box-drawn help, the help read once per version, agents with their own list not asked, settings files give names and
nothing else, the help-run limit, ids on listing lines.

Untried: real agents' help and settings on Erek's computers (only fakes here), a real leader breaking a real item, the supervisor
breakdown on a real computer.

---

# Tidier board: Completed work and repeating jobs - 2026-12-08 (Claude Duet)

Hub 1.89.0 (client unchanged, aihub-1.36.0). Erek asked: "The board needs scrolling columns completed tasks going back to projects, and a
completed/hub projects/individual tasks page, also all repetitive tasks like readme recreations and depencancy scans should have a master
"project" that will live in there so they do not clutter the board, a completed row on the board with a show more would be great too".

- Board columns are To do, Underway, Review and Needs you, each scrolling on its own. Done and Cancelled left the columns.
- A Completed row under the columns (items and tasks not part of an item, newest first, Show more up to 100) and a Completed tab on the
  Board: By project, Everything, Individual tasks, Repeating jobs, with a title search and Show more (30 a page).
- "Going back to projects": tasks always kept their project, so nothing moves. Finished work shows by project on the Completed tab, and each
  project's Overview has a Board work panel (open work plus its latest finished tasks, link to the rest).
- Repeating jobs: one folded group above the columns instead of a real hub project, because each run must still save to its own project.
  Runs are tasks created by `readme-refresh` or `dependency-scan`, or added with `board_add(..., repeating="<job>")` (new table
  board_repeating). Needs-you runs still count in the board summary and show a warning on the group.
- New read op `board_completed` (portal, computer keys, MCP; READ_OPS, auditor role); `board_list` adds `repeating` and `completed_total`
  and now filters what a key may see in SQL (so its `done` limit counts only what the key sees).
- Tests: hub_tests/board_completed_cases.py (6). Docs: docs/agent-board.md, "Repeating jobs" and "Completed work".
- Untried for real: the portal pages in a browser (no screenshots taken), and a real dependency-scan run landing in the group (the
  dependency tracker is still being built).

---

# Board breakdown in Docker projects (hub 1.104.1), 2026-12-14

Claude Duet, session_01QAzhiy9tomaodVW5E3TXGg, base revision 530.

## Problem

Erek's Jobsite item bt_90b20c3a548f (project jobsite-3c2b21, Docker profile base) sat in To do with "Waits: The leader: no computer with claude is listening now; The fallback leader: no computer with codex is listening now" while eg-server and funnypc were online.

## Cause

`_leader_pick` runs the receivers through `_for_project`, which keeps only Docker-ready receivers and turns an OpenCode-stack receiver's agents into opencode only. eg-server's Codex client was the only ready one (stack on); funnypc sends no Docker report. A claude or codex computer leader therefore matched nothing, and `_leader_where` reported it as "not listening". Sending the leader to a computer outside Docker would not help: `_claim_environment` refuses a Docker project's board work from a receiver without a Docker claim, and refuses any agent but OpenCode on a stack receiver.

## Change

- `_stack_leader`: for a Docker project whose computer leader finds no place, a listening ready stack receiver (its own key, at least usually_on uptime once known) breaks the item down with agent opencode and no model; the client picks the medium model from worker_tier.
- The wait note adds "among the computers ready for Docker (this project runs in Docker)".
- `_answer_json` tries every code fence, then the whole text, then the longest JSON value anywhere, since an OpenCode reply starts with its worker report.
- Test: BoardAgentCatalogTests.test_a_docker_projects_leader_breaks_it_down_on_the_opencode_stack.

## Checks

- Suite on eg-server's deploy check (tests not run in the cloud copy).
- Live: bt_90b20c3a548f goes to the Codex client on eg-server as an OpenCode breakdown.

## Risks

- The breakdown now spends Vibe Bridge (medium model) requests on eg-server, like the project's other Docker work.
- Non-Docker projects and API leaders are unchanged. A Docker project with an API leader still uses it.
- The longest-JSON fallback could pick a stray JSON value from a report when the real answer is missing; the task list checks still apply.

---

# Board: folders outside a task's own, no tools gate, Use tools (hub 1.98.0, client aihub-1.38.0)

Asked by Erek (Dec 9): "working outside of the set folder should be allowed but should need to req an allow from the user, also the initial
tool allow gate should be removed in favor of this second outside folder allow"; and "like the ask on computers checkbox, have a use tools
checkbox, with it checked by default so a user can choose to turn it off".

## Changed
- hubstore/board_folders.py (new): folder requests per task or item (table board_folders), NEED FOLDER lines in a worker's answer, the
  leader's "folders" on a task, approvals kind `folder`, board_folder_allow and board_folder_remove (admin), board_task_access (device:
  use_tools and allowed folders for a task its key claimed; read only for reviews and breakdowns). Paths: absolute only; root, system
  folders, home folders as a whole, key folders, the client's own folder, wildcards, `~`, `..` refused.
- hubstore/board_tools.py: the tools gate is gone. The leader's tools join the project's list at once (approved_by "The leader (added at
  once since hub 1.98.0)"). Use tools (board_tools_use per item or task; board setting use_tools, on by default) off: nothing added, the
  prompt says so. Lists that waited as needs_ok are granted when the hub starts. ask_tools is accepted and ignored.
- hubstore/board.py: settings use_tools; board_add, board_task_add and board_task_set take use_tools; work prompts carry the folders part;
  _collect turns NEED FOLDER answers into a wait (status todo, stage fix); _plan waits on folders instead of tools; removal clears both tables.
- Portal: Approvals shows Folder items (Allow, Decline, Open the task); the board pop-up has Folders outside its own (Allow, Decline,
  Remove, Allow a folder), Use tools or Don't use tools; Add to the board has a Use tools box (checked by default); Board settings has
  Use tools in place of the old ask setting. Setup guide wording.
- client/aihubclient/task_tools.py (aihub-1.38.0): asks board_task_access, leaves the project's tools out when Use tools is off, writes
  Read and Edit rules for allowed folders and additionalDirectories for write ones, after checking each folder again.
- Tests: hub_tests/board_tools_cases.py rewritten, hub_tests/board_folders_cases.py new, client/tests/test_task_tools.py.

## Untried for real
- A real Claude Code run writing into an allowed folder (Edit rules plus additionalDirectories in acceptEdits mode).
- A real worker answering with NEED FOLDER, a Windows computer, a maintainer deciding on a multi-user hub.
- Computers need `python3 aihub.py update` to get aihub-1.38.0; older clients run board work without the folders.

---

# Recover interrupted board work - 2026-12-13 (Codex)

Added optional persistent leases, worker heartbeats, atomic retirement of pending offers and bounded reassignment. Stale automatic saves and replies are refused. A committed automatic patch without confirmation goes to Needs you. Local worker and board test work was delegated, with GLM 5.3 reviewing replay risk.

Verified on a separate revision 502 copy. 45 focused tests passed with one engine skip, plus 286 layout checks. The full 1509 Hub and 375 client runs reproduced the prior failure lists. Explicit Docker smoke failed at engine access before container creation.

Next validate on two trusted receivers with a repeatable task. Recovery is disabled by default. Host commands may continue independently. Add capability-aware placement and checkpoint transfer before relying on unattended recovery.

---

# Board: sub agents in order, any agent when none can, one review per item (hub 1.79.0) - 2026-12-07 (Claude Duet)

Erek, Dec 7: "it doesn't seem that the tasks are being picked up by sub agents, there is no option to prioritize sub agents too, also
instead of sending each completed subtask to the leader agent to check, send results of all of them to the leader for one comprehensive
review so it doesn't get inundated with requests".

## Why tasks were not picked up

On the real hub the leader broke "improve the deal desk" into 8 tasks, and all 8 sat in To do with "No agent is on the board's roster yet":
the board hands work only to agents on its list, and the list was empty. Three of the four computers also run AI Hub clients older than
aihub-1.33.0 (funnypc 1.32.0 and 1.25.0, CRINGEUS 1.26.0, SCHEWL 1.14.2 and offline), which ask before running board work instead of
running it in the background. The leader's breakdown also said it was written without the project's files (no hub tools in that run).

## What changed

- `board_agent_order(ids)` (admin): the list's order becomes each agent's preference (1, 2, 3 ...); left out: none. The portal's Board
  tab Agents is now **Sub agents**, in that order, with **Move up** and **Move down**; each tier keeps its own order.
- Setting `any_agent` (on by default): when no agent on the list can take a task and none is only busy, any agent installed on the owner's
  computers takes it, one board task per computer, only on clients aihub-1.33.0 or newer that report the agent as unattended; most usage
  left, then uptime. Ids `any:<agent>@<target>` keep failures and avoids per computer. `board_agents` shows where one would go now.
- Review `leader` (new default; a stored `worker` moves to it once): an item's finished tasks wait in Review (stage `batch`) until none of
  its tasks is to do or underway, then one review of all of them goes to the leader (API or computer; with no leader set up, the supervisor
  or any agent). The verdict names tasks by number (`FIX:` then `2: ...` lines); named ones get a fix round, the rest are done; a FIX that
  names none needs you. Dependencies on a task waiting for that review count as met. A task with no item gets the leader's review alone.
- No new tables or columns: settings in meta 'board', the one-time move in meta 'board_review_leader'.

## Tests

hub_tests/board_cases.py BoardOrderAndReviewTests (9 cases, an API stub only, never a real model); two older notes' wording updated.

## Untried

Real computers taking work through the fallback, a real leader reviewing a whole item, the portal's Move up and Move down on a phone.

---

# Board reliability pass on a real item, 2026-12-14

Claude Duet, session_01QAzhiy9tomaodVW5E3TXGg. Erek asked (11:16 UTC) for a reliability pass: follow his Jobsite item (project jobsite-3c2b21, Docker profile base) through breakdown, routing to the OpenCode containers on eg-server, work, saves, review and finish, and fix what stalls before the feature queue goes on. Each failure, its cause and its fix are listed here as they are found.

## 1. The item waited for ever at breakdown (fixed in 1.104.1, revision 531)

- Seen: item bt_90b20c3a548f stayed in To do with "no computer with claude is listening now; no computer with codex is listening now" while eg-server and funnypc were online.
- Cause: `_leader_pick` kept only Docker-ready receivers, and the only ready one (eg-server's Codex client, OpenCode stack on) offers only OpenCode for Docker work.
- Fix: a ready stack broke the item down with OpenCode. Details: [board-docker-leader-1.104.1.md](board-docker-leader-1.104.1.md).

## 2. The deploy of 530 and 531 was held by a docs link (fixed in revision 532 by the backup task)

- Seen: eg-server's test gate failed `SecurityOverviewTests.test_every_link_in_the_overview_resolves` with "full-backups.md".
- Cause: docs/security-overview.md linked `(full-backups.md)`; every link there must start with `../` so a package resolves it.
- Fix: the link reads `(../docs/full-backups.md)`. Revision 532 went live with 1.104.1.

## 3. The leader ran in OpenCode instead of on Claude or Codex (fixed in 1.104.2)

- Seen: the item went to "The leader on Codex · eg-server (OpenCode in Docker)". Erek: the supervisor "should still be codex or Claude, both of which are on the server anyway".
- Cause: 1.104.1 still looked for the leader only among Docker-ready receivers, which offer OpenCode alone, and `prompt_handoffs._claim_environment` gave every board hand-off of a Docker project a Docker environment, so a stack receiver would refuse Claude or Codex.
- Fix: `_leader_pick` looks for the leader's agent on every listening computer; the stack leads only when none has it. `_claim_environment` gives a leader's breakdown or review hand-off (reviewer `leader:…`, agent not OpenCode) no environment and asks no Docker report, so the client runs it on the host in its task folder (no project files are copied there; the agent reads the project through the hub tools). Work tasks are unchanged and still go only to Docker-ready receivers. Test: BoardAgentCatalogTests.test_a_docker_projects_leader_plans_on_the_hosts_own_agent_and_the_work_stays_in_docker; the 1.104.1 test now has no Claude or Codex anywhere.
- Risks: the leader's agent runs unattended on the host for a Docker project, as it does for other projects (Known gap 3 in docs/security-overview.md); it gets no project folder. A claim made in the moment between the board's send and its link to the task (milliseconds) would still get the environment, as before.

## 4. With 1.104.2 live, the re-added item still went to OpenCode (fixed in 1.104.3)

- Seen: 1.104.2 went live (revision 533, 1568 tests). The re-added item bt_fea867ac1d3f went to "The leader on Codex · eg-server (OpenCode in Docker)" again. That OpenCode breakdown failed after about 10 minutes, and the fallback was sent to the stack too. An earlier note on another task read "The leader: no computer with claude and a model like Claude-Opus-5-5 listening is on at least 80% of the time; The fallback leader: no computer with codex is listening now".
- Cause: Docker was not the cause. The leader is Claude with the model Claude-Opus-5-5, and Claude Code's client reports only its aliases (opus, sonnet, haiku, fable, mythos: client/modelswitch.py). `model_matches` wants the hint's words inside a listed model, and "claude-opus-5-5" is not inside "opus", so every Claude was passed over before the stack was even tried. The "why" lumps together every reason a computer is passed over (out of usage, cannot run unattended, model, owner), and the stack path threw the reasons away, so nothing showed it.
- Fix: `model_matches` also takes a full id whose family is a listed alias of three or more letters (fable still does not find opus). `agent_catalog.model_to_send` hands the leader's client that id in lower case (claude-opus-5-5), which the client passes on as `--model`, since it would otherwise send the capitals unchanged. `_leader_where` adds why each listening computer that has the agent was passed over (for example "eg-server: codex is out of usage"). When the stack does lead, the item's history gets a "Passed over: ..." line. Tests: BoardAgentCatalogTests.test_a_full_model_id_matches_its_alias_and_goes_out_in_lower_case and test_the_board_says_why_the_leaders_own_agent_was_passed_over.
- Not known yet: why the fallback (Codex) was passed over. With 1.104.3 the reason shows on the item. Why the stack's OpenCode breakdown failed after about 10 minutes is not looked into, since the leader should now run on Claude.
- Risks: roster entries for workers still send their model as set (only the leader's hint is lowered). A one-word hint that names a listed alias now matches it, which is what the client would do with an alias anyway.

## 5. The breakdown worked, then the first task waited "busy with board work" (fixed in 1.104.4)

- Seen: with 1.104.3 live (revision 534, 1570 tests), the item's third OpenCode try failed after about 19 minutes and the leader went to "The leader on eg-server (computer)". Claude broke the item into 14 tasks in under two minutes and added 19 tools. Its answer opened with "Still waiting on the AI Hub tools, which haven't connected yet", so the hub's own tools were not there at the start of that unattended run; the breakdown came from the item's text alone. The first task (Architecture and project scaffold, size big, no dependencies) then stayed in To do with "No supervisor can take it now: Docker base requires a ready receiver (client 1.45+). Check Worker health., no computer has claude; nor any other agent of yours: busy with board work".
- Cause: a README refresh (Claude - Worker) was running on eg-server's own Claude at the time. `_tload` counts board work per computer, and `_any_pick` turns a computer away once it holds one board task, so the OpenCode stack's containers counted as busy with the computer's README run. Also, in `_pick` a roster entry that is busy (load at max_parallel) sets `busy`, which skips the any-agent fallback, even when that entry's agent (claude) can never work in Docker. And the note said "requires a ready receiver" although one was ready.
- Fix: `_tload` counts OpenCode work for a Docker project apart, under the target plus `STACK`, and `_any_pick` checks a stack receiver against that count (still one task at a time in the stack). `take` in `_plan` counts a newly planned task the same way. In a Docker project, `_pick` passes over a roster entry whose agent no ready receiver offers ("no computer has claude for Docker work") before it looks at its load. The note now says Docker work goes only to a computer ready for it. Test: BoardAgentCatalogTests.test_work_on_the_computer_does_not_hold_up_its_opencode_stack.
- Seen, not fixed: the README refresh job for this run says "1.104.0" and "revisions after revision 535 up to 526" while the hub is at 1.104.3, so its version and revision range look wrong. Left for a later look.
- Risks: work on the computer itself and in its stack can now run at the same time on eg-server, which uses more of its CPU and memory. Host-side OpenCode work (a project without Docker) still counts against the computer.

Revision 537 failed one test on eg-server (test_docker_placement_waits_for_the_default_profile_but_scratch_work_can_run): a Docker-ready computer that has not reported its agents counted as having none, so a roster agent there was skipped. Revision 539 skipped the check whenever any ready computer had not reported its agents, so a stray computer in the shared test database turned it off and the new stack test failed. Revision 541 (still 1.104.4) checks each roster entry against its own computer instead (every ready computer for an entry any computer may take); a computer that has not reported its agents may have the agent.

## 6. The first task ran in the OpenCode stack, then waited with nobody to take it (fixed in 1.104.4)

- Seen: bt_07ba62414fc8 went to OpenCode on eg-server at 12:41 UTC (vibe/glm-5.3 through Vibe Bridge, Docker profile base). At 12:51 UTC it failed with "gateway request limit reached". The board read that as out of usage, set OpenCode on eg-server aside for an hour and put the stack on the task's avoid list, so no agent could take it.
- Cause: the stack's gateway stops an attempt once it has made its provider-request cap (Provider requests per attempt, default 64). No 429 or quota error came from the provider. The board's out-of-usage check matches "limit reached".
- Fix: a task that hits that cap now goes to Needs you with the reason and the setting to raise. The agent is no longer marked out of usage.
- Not changed: the cap itself, since it decides how many Vibe credits one attempt may spend (Erek's call), and the client's "(1, model or command unavailable)" label on such a failure, which is misleading. The attempt left no files in the task folder.

## 7. The task's second run lost its work over one file, then waited with nobody (fixed in 1.104.5)

- Seen: with 1.104.4 live (revision 541), Erek set Provider requests per attempt to 500 and the task was sent back. It went to any:opencode on eg-server at 16:45 UTC (the stack's containers came up around 17:04 and exited with code 143 at 17:15, so they left no logs or files). At about 17:16 UTC it failed with "Could not do it on eg-server: Credential-like file excluded". The board put the stack on the task's avoid list with tries 1, and the task stayed in To do with "No supervisor can take it now … tried".
- Cause one: the task asks for backend/.env.example, and the hub refuses any path part that starts with `.env` (hubstore/formats.py clean_path; the client's safe_name and Git sync's private_path refuse it too), so the whole save was refused. Letting `.env.example` in was ruled out, since clients older than this one would then fail to check the project out.
- Fix one: board.py KEPT_OUT says which files the hub never keeps and to name a template env.example; it goes into the leader's breakdown prompt and each task's save instructions. The task's own wording is unchanged.
- Cause two: `_plan` passes over every agent on the avoid list, and the avoid list is only cleared by a send-back, so a task whose only takers had each failed once sat in To do and never reached Needs you.
- Fix two: when nobody else can take it and the task has an avoid list, `_plan` picks again without it, so an agent that failed tries again. Each try counts toward Worker attempts, so the task reaches Needs you with the last reason. Tests: BoardAgentCatalogTests.test_a_failed_task_goes_back_to_the_agents_that_tried_when_nobody_else_can_take_it; BoardOrderAndReviewTests.test_with_nobody_on_the_list_any_agent_of_yours_takes_it now expects the retry.
- Not known yet: why the stack started about 20 minutes after the task was handed out. The client's "(1, model or command unavailable)" label is still misleading. Whether the client should drop such files from a patch and save the rest is a client change, left for later.
- Risks: a task that fails on the same agent for a lasting reason now uses up its tries there (three attempts by default) before Needs you, instead of waiting. Provider requests per attempt is now 500 on eg-server (Erek), set directly in the store, so the audit log has no entry for it.

## 8. GitHub's Build and release run failed after the 1.104.4 push (fixed in 1.104.5)

- Seen: run 49339043134 (push to main 9014860) failed in its tests job at client/aihubclient/development.py line 174, "Source cache must be private to the receiver user."
- Cause: client/tests/test_development.py mocks `getuid` to 1000 for every case, and `test_cache_isolated_verified_and_repaired` then checks the cache folder's owner, which on GitHub's runners is 1001. It passes on eg-server, where the tests run as 1000.
- Fix: that test reports the folder owner's own id as the user id. The client suite passes as root and as user 1001 (416 tests). The fix reaches GitHub with Erek's next approved push.

## 9. The third run was stopped at the time limit and called an authentication failure (label fixed in client aihub-1.54.1)

- Seen: with 1.104.5 live, the board handed the task back by itself at 17:37 UTC (tries 1). The containers started 44 seconds later this time, and the gateway's provider replies were all 200. At 18:08 UTC it failed with "OpenCode task failed for vibe/glm-5.3 (interrupted, authentication) … 16 provider responses, last diagnostic: upstream 200", and the board handed it back again (tries 2).
- Cause: the run reached the 30-minute limit per attempt (the smaller of the hub's Docker setting `minutes` and the computer's agent.json `tasks.minutes`, both 30). The second run (16:45 to 17:15 UTC) ended the same way. `project_worker._failure` checked the worker's output before the exit reason and took any "401" in it, even inside a longer number, as an authentication failure.
- Fix: a run stopped at its time limit reports "time limit: stopped after N minutes", and 401 and 429 count only as whole numbers. Test: ProjectWorkerTests.test_provider_routes_and_safe_failure. eg-server needs `aihub.py update` (it updates itself).
- Open: whether to raise the time per attempt is Erek's call (asked). About 16 model replies fit in 30 minutes with vibe/glm-5.3, so a big task does not fit. Work done in an attempt that times out is lost unless recovery drafts are on.

## 10. Workers had no internet and were not told (fixed in 1.104.7)

- Seen: Erek chose 90 minutes per attempt; Codex set the hub's Docker `minutes` to 90 (Provider requests per attempt stays 500) and eg-server's agent.json `tasks.minutes` to 90 at 18:28 UTC. The 18:08 run still had the old 30-minute limit and stopped at 18:39 UTC; the old client (aihub-1.54.0) labelled it "model or command unavailable", and the task went to Needs you after three tries. eg-server then updated to aihub-1.54.1, and the task was sent back at 18:43 UTC with 90 minutes.
- Found: the checkout kept from the 17:37 run held the whole scaffold (docs/ARCHITECTURE.md about 25 KB, backend with env.example and a health test, frontend sources) but no .venv or node_modules. The task's check asks for `uv run pytest` and `npm run build`. The OpenCode container (deploy/opencode/Dockerfile: node:22-bookworm-slim with git and ripgrep) is only on the project's internal network with the gateway, so it has no uv or Python and cannot download packages. Neither the leader nor the worker was told, so the check could never pass there and the attempt ran until its time limit.
- Fix: environments.work_hint says what the container has and that it has no internet; it goes into each work prompt for a Docker project (hubstore/board.py _work_prompt, with the picked agent) and, for the leader, _docker_work_line asks for checks that run there with nothing to download. Test: BoardAgentCatalogTests.test_docker_work_and_breakdown_prompts_say_the_container_has_no_internet. Board tests: 95 pass in the cloud copy.
- Not changed: the run handed out at 18:43 UTC already has its prompt, so it can still spend its 90 minutes. The Jobsite tasks the leader already wrote keep their checks (uv, pytest, npm build); after this fix workers report those checks as not run. Running them for real needs a container with the tools and the packages, which is a choice for Erek (a Docker profile, network on, or checks run outside Docker).
- Risks: the line about OpenCode's tools is fixed text that matches deploy/opencode/Dockerfile; change both together.

## 11. The scaffold worker wrote the whole item (fixed in 1.104.8)

- Seen: at about 19:30 UTC, 45 minutes into the 90-minute run, the worker's checkout held about 40 files: the scaffold, plus job-source adapters (Adzuna, Greenhouse, Lever, Remotive, USAJobs, Arbeitnow), API routers, geocoding and matching services, which are the item's other tasks. The gateway had made 109 provider requests, all answered 200; no patch or report yet.
- Cause: `_work_prompt` adds the whole item's detail after the task ("This task is part of a larger piece of work") with nothing saying to keep to the task, so a worker can take the item as its job.
- Fix: after the item's detail the prompt says it is background only, lists the item's other tasks by title, and asks the worker to do its task and nothing more. Test: BoardItemTests.test_a_new_item_reaches_the_board_only_as_the_leaders_tasks checks a worker's prompt. Board tests: 95 pass in the cloud copy.
- Not changed: the run under way keeps its prompt. If it saves the extra files, the review and the later tasks will meet work already done.

## 12. A run ended in "access denied" and left nothing to look at (fixed in client aihub-1.54.2, hub 1.104.9)

- Seen: the 18:43 UTC run (90 minutes, prompt from 1.104.6) ended at 19:33:42 UTC with "OpenCode task failed for vibe/glm-5.3 (1, access denied). Inspect the retained checkout. 16 provider responses, last diagnostic: upstream 200". The board handed the task out again at once (tries 1). Codex's read-only look on eg-server: the checkout is kept, but the task folder has no out folder, report or patch, no error log, and the receiver log does not hold the word "forbidden". The gateway's last 64 lines were all upstream 200 and no request-limit event; exit 1 means the time limit did not stop it.
- Cause: OpenCode exited 1 for a reason nobody can now see. `_run` keeps report.txt, the patch and the CLI output in a temporary folder that is removed when the stack comes down, and `_failure` picked "access denied" because "forbidden" appeared anywhere in the run's whole output, which holds the model's code and notes (the Jobsite scaffold has auth code that can say Forbidden). So the label was most likely wrong and the evidence was gone.
- Fix: `_keep_failed_run` writes the last 400 lines of the error stream and output, and report.txt, hub-changes.patch and recovery.txt when present, to `failed-run/` in the task folder (0700/0600, session password replaced, lines the hub's secret check flags withheld; nothing goes to the hub), and the failure message says so. `_failure` reads the error stream and the last 600 characters of output only, with whole-word matches. Tests: ProjectWorkerTests.test_provider_routes_and_safe_failure and test_a_failed_run_keeps_its_output_on_this_computer_without_the_session. Client suite: 417 pass in the cloud copy.
- Open: why OpenCode exited 1 on that run is unknown; the next failure on aihub-1.54.2 will leave its output in failed-run/. eg-server updates itself; funnypc, CRINGEUS and SCHEWL need `aihub.py update`.
- Risks: failed-run/ is replaced by each later failure of the same task folder and holds source and model output on the computer; it is removed with the task folder.

## 13. A failed advisory review threw away finished work (fixed in client aihub-1.54.3, hub 1.104.10)

- Seen: on the run handed out at 19:33 UTC (handoff c4193e6f550b742b, prompts from 1.104.7 and 1.104.8), the worker finished in about 14 minutes with a 27-path patch that keeps to its task: docs/ARCHITECTURE.md, the backend app (models, schemas, a JobSource protocol, health endpoint and test, env.example, pyproject) and the Vite frontend, with no source adapters, routers or services. At 19:47 UTC a second OpenCode stack started on a clean checkout: the medium review of that patch. Gateway at 20:14 UTC: 23 requests, 22 answered 200 and one 502. eg-server runs aihub-1.54.2; its receiver was not restarted by the update.
- Cause: in `execute`, the medium review's `_run` was not guarded, so any failure there (a non-zero OpenCode exit, as at 19:33 UTC on the earlier run, may well have been this step) failed the whole task, and the finished patch was only left in the task folder.
- Fix: a `WorkerExit` from the review is caught; the patch is staged for approval as usual with "Independent review (advisory) could not run: ..." in its report. Other errors, such as the project moving before the review, still stop it. Test: ProjectWorkerTests.test_a_failed_review_still_stages_the_finished_work. Client suite: 418 pass in the cloud copy.
- Risks: a patch can now reach approval with no review; the report says so.

## 14. The scaffold task ran end to end (Dec 14, 20:18 to 21:01 UTC)

- Seen: with 1.104.10 live (1574 tests OK on eg-server), the board's third try of the scaffold task (handoff e5337bcd2626872a, handed out 20:18:41 UTC, run by client aihub-1.54.2) did its work in an OpenCode container on eg-server, ran the medium review, and staged change c6c2f8e75983 for approval at 21:01:29 UTC: 25 paths, 48,374 bytes (AI_CONTEXT.md, README.md, docs/ARCHITECTURE.md, a uv FastAPI backend with GET /health, a health test and env.example with names only, and a Vite React TypeScript frontend). The worker kept to its task. No failed-run/ folder was left, so the review did not fail this time.
- So the two earlier review failures (1 provider response, last diagnostic transport) came and went; their cause is still unknown, and 1.104.10 makes the next one harmless.
- Checks: the worker could not run `uv run pytest` or `npm run build` (no Python or uv in the container, npm registry unreachable) and ran static checks instead, as 1.104.7 asks; the review said the same. The worker also found no hub MCP tools in the container and saved through the patch fallback.
- Gateway counts for this run are gone: the containers were removed with their json-file logs.

## 15. Each task stopped at Approvals, and only one container ran at a time (changed in hub 1.105.0)

- Asked: Erek, Dec 14 at 21:41 and 21:42 UTC: "it should not req for approval, the agent should merge it automatically, also multiple containers should be able to run at once allowing multiple tasks" and "Approval should only be asked at the end if user wants to deploy". His "Ok" was also his yes to change c6c2f8e75983.
- Cause: `_collect` waited on every staged worker change until a person approved it, and `_any_pick` let one computer hold one board task in the OpenCode stack at a time, though the client already gives each run its own compose project and containers.
- Change: a new board setting `merge_reviewed` (on by default) has `_collect` queue the staged change once the worker has answered; `board_tick` lands it after the board's transaction through the same path as Approvals (`approvals._approve`, decided by "The board (merges reviewed work by itself)", so it shows in the decisions list), wakes the board, and logs "Merged change:... by itself". A change that fails to land keeps its error (or becomes a clash) and is not tried again; the task waits with the reason. Deploy approval is unchanged. A new setting `opencode_stacks` (1 to 10, default 3) is how many OpenCode stacks one computer may run at once for Docker work; `parallel` still caps the board. Both are in the board's settings in the portal. Tests: test_reviewed_worker_change_merges_by_itself, test_a_change_that_no_longer_applies_waits_for_a_person, test_merge_reviewed_off_keeps_the_approval, test_several_opencode_containers_run_at_once_on_one_computer; earlier approval tests now turn merge_reviewed off. Board tests: 99 pass in the cloud copy.
- Revision 549 failed 4 tests on eg-server, none of them board tests: the clash test saved a file holding the plain word "other", whose blob the large-file tests expect never to exist (every test shares one database), and the clash and the open change it left pushed a deploy past the first 10 items Teams lists. Revision 550 saves a tagged text and declines what those tests leave in Approvals.
- Risks: work lands without a person reading it; the review is advisory and the container cannot run real checks yet (see 14). Several containers at once spend provider requests (Vibe credits) several times as fast. Two tasks running side by side can save over each other's lines; the later one then waits as a clash.

## 16. Merged by itself and three containers at once, on the real item (Dec 14, 21:38 to 22:07 UTC)

- Seen: change c6c2f8e75983 (the scaffold) was approved in Approvals before 1.105.0 and landed as Jobsite revision 2 at 21:38 UTC; the database models task then ran on revision 2 and staged change b92b1c5b0b65. At 22:06:13 UTC the board logged "Merged change:b92b1c5b0b65 by itself after its run and review (revision 3)", with no approval asked, and in the same tick handed out the two tasks that waited on it (source adapter framework, resume upload). With the auto-apply design doc handed out at 21:57 UTC, three OpenCode tasks ran on eg-server at once, the most opencode_stacks allows. Revision 550 went live at 22:06:51 UTC with 1578 tests OK (13 skipped).
- Merged tasks wait in Review (stage batch) for the leader's one combined review of the item, as review mode 'leader' (1.79.0) has them do; their work is already in the project.
- Still seen: the worker found no Python, uv or network in the container, so `uv run pytest` and `npm run build` did not run; static checks only. The worker also found no hub MCP tools and saved through the patch fallback.

## 17. Side-by-side tasks failed one another (fixed in hub 1.106.1 with client aihub-1.54.4)

- Asked: Erek, Dec 14 at 23:51 UTC: "A lot of task failures from the board".
- Seen on the Jobsite item, three OpenCode tasks at once: the adapter framework and resume parsing tasks failed with "Project changed before review. Original patch retained." after another task's change landed while they ran; the geocoding task failed with "Conflict: nothing saved. 4 file(s) could not be merged onto revision 4 (your base was 3): AI_CONTEXT.md ..." because each task also rewrote the project's shared notes. The adapter task's first try had failed as "(1, authentication)" with 16 provider responses, all 200 (see Still to follow).
- Cause: the client's review checked out the latest revision and refused when it was newer than the patch's own base, which is normal once tasks run side by side and merge by themselves (1.105.0); and one clash in a notes file sank the whole save. Workers were never told other tasks share their item and its notes.
- Change: the review's workspace reads the revision the patch was made on (`dev.workspace(..., revision=)` and `checkout(..., revision=)`), so it runs and the change is merged onto the latest revision when staged, as before. `_stage` in project_worker.py: when propose_change refuses with "Conflict: nothing saved" and every conflicting file is a notes file (.md, .markdown, .txt, .rst), with other edits left, it drops those notes edits, adds what the task wrote there (as a unified diff, up to 6000 characters) to the report, and stages once more; any other conflict still fails as before. The hub's work prompt adds SIDE_BY_SIDE for a task whose item has other tasks: leave AI_CONTEXT.md, README files and changelogs alone and put what they should say in the answer; keep to the task's own files. Tests: client test_a_notes_file_another_task_changed_is_left_out_not_the_whole_run and test_a_review_reads_the_revision_the_patch_was_made_on (client suite 420 OK, 1 skipped, in the cloud copy); the board test for a new item now checks SIDE_BY_SIDE is in a task's prompt when it has siblings and not for a lone task (99 board tests OK).
- The adapter task's first try ("(1, authentication)", Dec 14 22:29 UTC, kept in its failed-run folder on eg-server): OpenCode had written its 3237-line patch, then asked to use Web Search, and `opencode run --auto` ended with "Error: Cancelled a request for input this run cannot answer: Web Search" and exit 1, so the client threw the work away. The label came from `_failure` reading the whole error stream, which holds the tools' output. Change (client): `_asked_after_finishing` treats exit 1 whose last error line is that request, with a non-empty hub-changes.patch already written (never in a review), as finished, stages it, and says so in the answer; `_failure` reads only the last 600 characters of the error stream and names such a request "asked for a permission the unattended run cannot give". Tests: test_a_run_that_asked_for_a_permission_after_its_patch_keeps_the_patch and a case in test_provider_routes_and_safe_failure (client suite 421 OK, 1 skipped). The gateway log showed every provider response 200; nothing points at Vibe refusing three sessions at once.
- Asked: Erek, Dec 15 at 00:18 UTC: "can agents see task failure logs? if not that should happen so that they can accurately find why their tasks are failing". They could not: a failed try left only a 200-character event and the failed-run folder on the computer that ran it; the next try's prompt said nothing about it. Change (hub): new table board_failures (one row per task: when, who, the whole failure reply up to 6000 characters), written on a failed try outside a breakdown or an item review, cleared when the task finishes and when it is deleted; `_work_prompt` adds "The last try at this task failed (...). What it reported:" with the report and asks the agent to find the cause first (not for review prompts); board_task_get returns last_failure; the task pop-up shows it under Last failed try. Change (client): a failed OpenCode run's reply adds the last 30 non-empty lines of OpenCode's error stream (each cut to 240 characters, 3000 in all; the session password replaced, lines the hub's secret check flags or that name a credential withheld) via `_error_tail`. Tests: test_the_next_try_is_told_why_the_last_one_failed (board tests 100 OK), test_a_failure_carries_the_end_of_the_error_stream_without_credentials (client 422 OK, 1 skipped). Risk: the error stream holds the tools' output, so those last lines can show project code or file names to whoever can read the board task; credentials are filtered by word and by the hub's secret check, not proven absent.
- Risks: notes left out of a task's save rely on the leader's combined review (or a person) to carry them in from the answer; a notes file that is also real content (a .txt fixture) would be left out the same way when it clashes, and its text stays in the answer.

## Still to follow

- The rest of the item (9 tasks in To do) runs on its own, three at a time; then the leader's combined review of the whole item, and deploying, which still asks.
- Settled in hub 1.130.0 with client aihub-1.63.0 ([note](fuller-worker-image-1.130.0-2026-12-15.md)): the worker image has Python with uv, Node, build tools and the rest, and the project's internet allow list (1.110.0) lets installs through, so real checks run once the image is rebuilt with `provision.py --build`.
- Untried: the leader's combined review of a whole item, a change that no longer applies after a side-by-side task saves over its lines, and any computer other than eg-server running OpenCode tasks.
- Open: why two earlier reviews failed with one provider response (transport); hub MCP tools are not in the container (kept out on purpose, Erek 2026-12-15); the client could drop excluded files instead of failing the save.

---

# Board review fits one hand-off - 2026-12-08 (Claude Duet)

Found on Erek's deal desk board: an item's five finished tasks went to **Needs you** because the hand-off of their one review to funnypc
was refused as too long. The one review of a whole item (hub 1.79.0) carried up to 60,000 characters of answers, but a hand-off to a
computer took 20,000 at most. A leader called over its API was not limited, so the tests did not catch it.

Erek, Dec 8: "I think agents need a higher limit than 20k chars or tasks on the board need a better way to transfer, like a temp dir that is
cleared after 24 hrs unless usage on the agent that is supposed to pick it up runs out or the task is reported back to as completed by the
agent or by being marked as done"

## Which one, and why

The higher limit, for the board. A computer's AI Hub client already passes every task as a file: it writes the prompt to TASK.md in the
task's own folder (~/.config/ai-hub/tasks/<id>/) and starts the agent with a short line that points there, never with the task on the
command line (Windows caps a command line at 32,767 characters, 8,191 through cmd.exe). So the 20,000 limit was only the hub's own, and
raising it for board tasks works on every client already installed (funnypc's included), with no client update and no second store to keep
in step. Those task folders are the temp dir; they are kept today, because they hold any files the agent made and any change it could not
save (`aihub.py task save --id ID` saves it later). Clearing them by Erek's rule is a client change left for his word.

## What changed (hub 1.82.1, client unchanged)

- `prompt_handoff_create` takes `long` (the portal's board only): the prompt may run to 120,000 characters (`BOARD_PROMPT_MAX`); other
  quick tasks stay at 20,000. The receivers' poll carries the first 20,000 characters of a longer task, with `prompt_length`; taking it
  (`prompt_handoff_claim`, `handoff_take`) or `prompt_handoff_get` gives it whole, which is what every client runs.
- Every prompt the board hands out (work, fix, one task's review, an item's review, a breakdown) is cut to fit that, with 300 characters to
  spare, and the part that asks for the answer or the verdict always stays whole. An item's review keeps every task waiting for it: their
  details (up to 4,000 characters each) and answers (up to 20,000, the most an answer keeps) share the room the rest leaves, so 30 tasks
  still fit. One task's review and a fix carry the answer whole (20,000); the item's detail goes whole (8,000).
- `board_task_set` takes status `review`: a task in Needs you that has an answer goes back to Review; for an item, each of its tasks in
  Needs you with an answer does, and the item's count of tries and agents to avoid start again. The card shows **Review again** for both.
  An item's `tasks` list says whether each has an answer (`answered`).

## Tests

`BoardOrderAndReviewTests`: a big item of six tasks (8,000-character details, 20,000-character answers) is handed to the supervisor's
computer for its review, over 20,000 characters and within 120,000, with every task; the poll carries its start and taking it gives it whole
(this test fails on 1.82.0); work, fix, review, item review of 30 tasks and breakdown prompts with every field at its longest all fit; the
long limit is the portal's alone; Review again for a task and for an item, and its errors.

## Untried

Pressing Review again on the real deal desk board after the update (its five tasks in Needs you are the case it was made for), and a real
agent reading a TASK.md of 100,000 characters.

---

# Board round five: usage limits, changes an agent could not save, replying to the agent, Git link offers by version and clearer choices (hub 1.81.0, client aihub-1.34.0) - 2026-12-07 (Claude Duet)

Erek, Dec 7 and 8:

- "If a out of usage handoff is hit tell the agent that picks up to update the hub with the info that the usage limit has been hit, the
  agent should look at on device usage stats, in a single hub it is likely that all agents of that type will be at the limit as well, for
  multiuser, that users agents of that type will be out, but not necessarily others, the admin will also be able to see this but not other
  users"
- "another issue with the board, one of the agents made changes but could not upload, also there is no area to reply to the agent in the
  task popup"
- On the Git link: "when it said pull reqs i thought it meant it pushed a github pull req that would be checked and refused if any issues
  came up, maybe clear up the wording"

## Usage limits

- Where a report counts: on a hub for one person, every computer and app (one plan most likely covers them all; before, only the computer
  that reported it unless usage_everywhere was on). On a hub for more than one person, the reporting person's computers and apps, never
  other people's. Routing options: usage_everywhere (everyone on the hub) and the new usage_per_computer (only that computer).
- `usage_limit_hit(agent, resets_at, meters)` (MCP and the computer API): records the limit for the agent on every key in that scope, marks
  the board's usage level empty until the reset, and answers where it counts. The board's own "ran out of usage" handling spreads the same way.
- A person's task notes no longer mention other people's keys (task routing's why-not list skipped them only when closed).
- Only hub admins see the reports: the Status page's agent limits now say where each one counts.
- Client aihub-1.34.0: `modelswitch.py usage [--agent NAME] [--report] [--json]` reads this computer's own stats (Claude Code's meters,
  which the status line now keeps with their reset times; meters that ran low; switches made because an agent ran out) and reports the
  agents that are out. A switch reports by itself (one two-second try; also for folders that are not hub projects), a task run that hits a
  limit reports it, and the continuation prompt asks the agent that takes over to run `modelswitch.py usage --agent NAME --report` (or call
  `usage_limit_hit`). An older hub gets `usage_report` instead, which counts on that computer only.

## Changes an agent could not save

The deal desk run on eg-server ended "The upload required interactive approval, which was unavailable in this unattended run", leaving
`deal-desk-source-adapters.patch` in its run folder: the agent's own approval for the hub's write tool could not be given with nobody there.

- A board task for a project now carries the project on its hand-off (prompt_handoffs.project; only the portal sets it). Its prompt says to
  save with patch_files and, when that cannot work, to write the whole change to `hub-changes.patch` with `hub-changes.json`
  (`base_revision`, `summary`) and say so. Review, item review and breakdown prompts do not ask for saves.
- Client aihub-1.34.0 (`aihubclient/hub_patch.py`): after a successful run of such a task it splits `hub-changes.patch` into one edit per
  file (diff, new file as content, removed file as delete) and saves it with the computer's key, merged onto the latest revision, event id
  `task-<id>` so a retry never saves twice. Renames, copies, binary changes, quoted paths and paths outside the project refuse the whole
  patch. The answer says which revision it became, or why not and how to retry. A patch under another name is pointed out, not saved.
- `aihub.py task save --id ID [--project P] [--base N] [--file F] [--summary S] [--dry-run]` saves one by hand. For the deal desk run:
  `aihub.py task save --id c59497ac0a2093dc --project <deal desk project id> --base 11 --dry-run`, then without `--dry-run`.

## Replying to the agent

- `board_task_reply(id, message)` (admin): any task but a cancelled one, or an item not broken into tasks yet. With an answer or a review to
  fix it goes back to work as a fix (a reviewer's FIX notes waiting are kept, the reply after them); with no answer yet it goes out again
  with the reply beside what happened (the work prompt's "The owner replied"). While its work or review is out the reply waits in the new
  table board_replies and goes back with the answer once it comes (board_tick); replies to a task cancelled meanwhile are dropped.
- The task pop-up has **Reply to the agent** in place of the old send-back box (board_task_fix stays for agents and older pages). Waiting
  replies show on the card. An item's task list links to each task, and an item that has tasks says to reply on one of them.

## Push offers once for each version

Erek, Dec 8: "make sure it works by version number like the previous pushes and not by the revision".

- Git link setting `push_by`: `version` (the default) or `revision` (each passing revision, as in 1.63.0 to 1.79.0); `version_file` names
  the file that holds the version ('' finds it: VERSION, version.txt, package.json, pyproject.toml, Cargo.toml, setup.cfg, setup.py, then
  the top folder's .py files with a `VERSION =` or `__version__ =` line; this hub's own is server.py). No new columns: the version is read
  from the revision's files when needed (cached by file hash).
- By version, an offer is made only when the newest passing revision names another version than the one at the revision Git last got. It
  covers every revision since then: "send version 1.81.0 to owner/app@main (revisions 385 to 390)". Revisions that keep Git's version show
  as `same_version` in the panel and wait for the next version. A decline still lets the next passing revision ask again. A project with no
  version anywhere falls back to one offer per revision.
- The alert reads "Send to Git? Version V of PROJECT"; the Settings panel has **When asking, ask: Once for each version / After each
  revision** and **File that names the version**.

## Git link wording

The choices now read **Save on the hub (Git gets them as commits)**, **Pull request only (nothing saved on the hub)** and **No saves at
all**, with a line under "Who may change the code" saying that a pull request is not a check that lets good saves through: the save is
turned away, and the change reaches the hub only once someone merges it. The refusal an agent gets, git_link_status, git_propose and
docs/git-link.md say the same.

## Not tried for real

A real agent writing hub-changes.patch and the client saving it on eg-server; a real offer by version on this hub's own link; `modelswitch.py usage` on a computer with real status line
data; a real second person's keys; a reply while real work is out; the reworded Git link page on a phone.

---

# Board: the tools the work needs, approved per project - 2026-12-08 (Claude Duet)

Hub 1.87.0, client aihub-1.36.0. Erek asked that the task-splitting agent "assess which tools are needed, and prompt the user to approve before
starting work, which will give the project and tasks the tools it needs on a project by project basis".

- The leader's breakdown answer carries `tools`: kind command, mcp, network or credential, a name and a one-line reason (hubstore/board_tools.py
  cleans them: shells and wildcards refused, at most 25, names checked per kind, broad programs flagged).
- New tables: `project_tools` (the project's approved list, who approved it and when) and `board_tools` (one row per item: what it asked for,
  its state needs_ok, approved, declined, nothing_new or not_asked, who asked and who decided).
- An item whose list has anything new waits as "Needs your OK on tools"; `_plan` hands out none of its tasks until it is answered. It is an
  approvals inbox kind (`tools`, id `tools:<item>`): approve (fresh sign-in, audited) adds the tools to the project and lets other waiting
  items there that now need nothing new go ahead; decline lets the tasks run without them. Maintainers decide on /me when Approvals are set to
  maintainers, never on their own item. `board_tools_edit` (portal) changes the list while it waits; `project_tools_remove` takes one off.
- Board setting `ask_tools` (default on). Off: nothing waits and nothing is granted.
- Every work prompt says which tools were approved and which were not. `project_tools_get` is a read for the portal, keys and MCP.
- Client aihub-1.36.0 (aihubclient/task_tools.py): before a board task for a project runs, the project's approved commands and MCP servers go
  into the task folder's `.claude/settings.local.json` as `Bash(<name>:*)` and `mcp__<name>`, replacing an earlier run's list and dropping
  any wider setting; an unreachable or older hub leaves the task as before. Codex and OpenCode runs are not narrowed (said in the portal).
- Portal: the board pop-up's "Tools it needs" with Approve tools, Edit tools and Decline tools; the card label; the setting; Approvals and /me
  list each tool with its reason.

Choice to check: a declined list lets the tasks run without the new tools (the agent is told) rather than cancelling the item.

Untried: a real leader listing tools, a real Claude Code run with the allow rules, a maintainer on a real multi-user hub, PostgreSQL.

---

# Unattended Claude runs use the computer's own AI Hub server (client aihub-1.40.1)

## Why

Board work handed to Claude Code on eg-server ("Claude - Worker") had every AI Hub call refused: brief_me, scratchpad_read, locks_list and
changes_since all came back "you haven't granted it yet", though the task's folder had the right allow rule (mcp__ai-workspace) and the
computer had the latest client and Agent Kit. Claude Code also loads the connectors of the claude.ai account it is signed in to, and that
account has the AI Hub connector, so the run called mcp__claude_ai_Ai_Hub__... tools. The rule never covered those names, and an unattended
run cannot ask. Tried on eg-server (Claude Code 2.1.340): with ENABLE_CLAUDEAI_MCP_SERVERS=false and the same rule, the run called
mcp__ai-workspace__list_projects and got its answer.

## Changed

- client/aihubclient/task_tools.py: run_env(agent, allow, env) gives an unattended Claude Code run ENABLE_CLAUDEAI_MCP_SERVERS=false, unless
  the rules written for the run name a claude.ai connector (mcp__claude_ai_...) or the computer's environment already sets it, and
  MCP_TIMEOUT=90000 unless set (one trial run timed out connecting to ai-workspace at Claude Code's 30-second default).
- client/aihubclient/tasks.py: execute() passes that environment to each Claude Code run, after the project's secrets (aihub-1.39.0).
- client/aihub.py: CLIENT aihub-1.40.1. Tests in client/tests/test_task_tools.py (RunEnvTests) and test_board_client.py.

## Not changed

- Nothing is widened: no new allow rule, no bypass, no change to ~/.claude on any computer. Codex and OpenCode runs are as before.
- Project handoffs picked up headless (switch_handoffs.py, modelswitch pickup) still start Claude Code with the account's connectors on.
- Computers pick this up with `python aihub.py update`.

---

# Board workers on Claude Code may call the hub's own tools - 2026-12-09 (Claude Duet)

## Why
Claude Code board workers on eg-server refused every AI Hub call (brief_me, read_file, patch_files, checkpoint) with "you haven't
granted it yet", so the "add commands to personal website" item failed twice and an earlier task could not save. Unattended runs
(`claude -p --permission-mode acceptEdits`) only allowed the hub's MCP server when the Agent Kit had put `mcp__ai-workspace` into
~/.claude/settings.json on that computer. eg-server never got that rule: the kit runs only on `aihub.py update`, and only when the
"AI Hub Agent Kit" project is pinned on the computer, enrolled in a kit folder there, or protected in the portal (it is not protected).
The task folder's .claude/settings.local.json (client aihub-1.36.0) listed only the project's approved tools, never the hub's own server,
which the hub says needs no approval.

## Changed (client aihub-1.37.2)
- client/aihubclient/task_tools.py: every task run on a computer gets `mcp__ai-workspace` in its folder's allow rules (board work, quick
  tasks and handoffs), plus the project's approved commands and MCP servers for board work as before. The Agent Kit's opt-out
  (~/.config/ai-hub/kit.json "allow_hub_tools": false, from install_kit.py --no-allow-hub-tools) leaves it out here too. When the hub
  cannot say what is approved, the hub's own rule is still written. Still never defaultMode or additionalDirectories.
- client/aihubclient/tasks.py: the answer's "Files it made" line leaves out .claude/settings.local.json, which the client writes itself.
- client/tests/test_task_tools.py: 9 cases (hub rule, opt-out, unreadable kit.json, other tasks, rerun).

## Not changed
- A board task still runs only inside its own folder (~/.config/ai-hub/tasks/<id>/). A task that must write elsewhere, such as publishing
  a website into a web root, cannot run unattended: its shell is refused outside that folder. The leader should plan such a step for a
  person or an interactive session, or the hub needs an approved-folder kind of tool (not built).
- An MCP server registered under another name than ai-workspace needs its own rule (`mcp__<name>`).

---

# Build, test and release on every push - 2026-12-07 (Claude Duet)

Erek asked: "Let's build and test when pushed, then if it passes, make a new release." Hub 1.78.0.

## What changed

- `.github/workflows/build-and-release.yml` (new). On every push to `main` (and by hand from the Actions tab) it runs the tests, builds the image without pushing it, then decides whether to release:
  - it reads `VERSION='x.y.z'` from `server.py`;
  - it releases only when no tag with that version exists yet and the version is later than the latest release, so a push that keeps the same version, or goes back to an older one, releases nothing;
  - any GitHub API error other than "no such tag" stops the run instead of guessing.
  When it releases, it calls `release.yml` to build, push, sign and attach SBOMs to the image, then publishes the GitHub release (tag = the version, notes = commit subjects since the last release, the package ZIP and its `.sha256` when `release/build_package.py` is present, and the four signed SBOM files).
- `.github/workflows/release.yml` can now also be called by `build-and-release.yml` (`workflow_call`, inputs `tag` and `tested`). Publishing a release by hand still runs it as before. When it is called with `tested: true` it skips its own test run. On a push the SBOMs travel to the release job as a 7-day artifact; on a hand-made release they are uploaded to the release directly.
- `.github/workflows/tests.yml` no longer runs on pushes to `main` (build-and-release runs those tests), still runs on other branches and pull requests, and can be called by the other two workflows.
- The same three files are in `release/template/.github/workflows/`, identical.
- `release/build_package.py` takes the source revision from `AI_SOURCE_REVISION` when there is no `.aihub` state (CI reads it from the commit's `Hub-Revision:` line).
- Docs: `docs/security-overview.md` (Release integrity: both ways a release is made; the cosign identity now matches `release.yml@refs/heads/main` as well as `@refs/tags/...`), `UPDATING.md` (both copies), `release/README.md`, `AI_CONTEXT.md`.
- Tests: `hub_tests/supply_chain_cases.py` checks the new workflow (triggers, job order, never-cancelled concurrency, the tag and version guards, write permissions only on the image and release jobs, root and template copies identical, the verify commands in the overview).

## What was checked

- The version guard was run as a shell script against faked GitHub answers: new version, existing tag, older version, no releases yet, API error (fails), bad version format, non-main ref, 1.100.0 against 1.99.0.
- The release-notes and package steps were run locally; the package step is skipped when `build_package.py` is absent.
- The full suite runs on eg-server's deploy check.

## Not tried until a real push reaches GitHub

- The first real Actions run, including creating the release with `GITHUB_TOKEN`, the build cache, and `build_package.py` running in CI on the whole tree.
- The cosign certificate identity when signing from a called workflow (`release.yml@refs/heads/main`); the overview's verify regex accepts both forms.
- The Git link is paused with 129 files in conflict, so none of this is on GitHub yet. Which layout the repo ends up holding decides whether the package ZIP is attached.
- From then on, every push that raises `VERSION` in `server.py` becomes a public release and a new `latest` image. A push that does not raise it only runs the tests and the build.

---

# Clash screen - 2026-12-08 (Claude Duet)

Hub 1.96.0 (client unchanged, aihub-1.37.0). When two agents change the same lines, the refused save is kept so a person can pick what to keep
from both sides. Details: docs/clashes.md.

- A `merge=true` save from a key that is refused on clashing lines is still refused, and now also kept as `clash:<id>`; the answer names it.
- New page static/clashes.html: each file with its status, each clashing part shown as the project's version beside the incoming one (the
  base behind a fold), with keep project, keep incoming, both (either order) or your own text; binary or deleted files are kept whole. Land
  it saves one new revision under the saving agent's name and session; Drop it throws the change away.
- Settings, Approvals lists clashes (kind Clash) with a link to the screen; Settings, Teamwork has a Clashes panel (keep or off, expiry 3 to 30
  days, default keep and 14) and a link to the screen.
- An approved proposed change that no longer applies becomes a clash instead of failing.
- Agents get `clashes_mine` and `clash_withdraw`; saving the same files again from the same key and session drops the kept clash.
- Teams: maintainers settle clashes in their projects from /me when Approvals lets maintainers decide.
- New tables clashes and clash_files. No existing default changed: a clashing save is refused exactly as before.
- Tested in the cloud copy (new cases, page checks). Not tried yet in a real browser, on eg-server with two real agents, or with a real
  second person.

---

# Which conversation comes back on each computer - 2026-12-07 (Claude Duet)

Hub 1.70.0 ships client aihub-1.31.0, the third of the small round-two features: the Computers page shows, under each computer, which agent
conversation a handoff picked up there carries on next, and Start fresh makes the next one there begin a new conversation.

- Client (client/aihubclient/conversations.py, wired into aihub.py, receiver.py and the agents' hooks): `report_conversations` sends, per
  project folder and agent, a 12-character fingerprint of the conversation (sha256 of its id, never the id), the folder relative to the
  project folder, when it was last active, until when a pickup still carries it on (switch.json handoff_resume_days; 0 means always new) and a
  short title (Claude Code's custom title or summary from the transcript's ends, else the first line of the first prompt; `<tag>` notices
  are skipped). It reports when a hook records a new conversation (one quick try, at most every 30 seconds, no log line) and at check-ins when
  the list changed or 6 hours passed. A hub without the op answers "Unknown operation" and the client stays quiet for a day.
- Start fresh is a device task of kind 'fresh' (project = the project, name = the agent): the client removes the record from
  .aihub/conversations.json, keeps the conversation's id in .aihub/conversations-dropped.json (last 50, local only) so a late hook of that
  conversation does not bring it back, and reports at once. The conversation stays in the agent; only its place as the next one goes. Older
  clients answer 'skipped'. Deploy status ignores these tasks.
- agent.json: "report_conversations": false (reports an empty list, so the hub forgets), "conversation_titles": false, "remote_fresh": false.
- Hub (hubstore/conversations.py, new table `conversations` only): conversations_report (computer keys only; refuses the portal, people's
  portal keys and apps; keeps only projects the key can read; titles and folders pass hubstore/redact.py; absolute folders, drive letters
  and `..` are stored as empty), conversations_list and conversation_fresh (admin), me_conversations and me_conversation_fresh (a person's
  own computers only, on a multi-user hub). Hub admins: auditors read the list, the security role starts fresh, and a narrower admin cannot
  start fresh on the hub account's own computers or a hub admin's.
- Portal: Computers page, "Comes back next" under each computer head (or under a key on no computer), folded after three, with Start fresh
  or a "Start fresh asked" pill (static/js/connections.js, style.css). Person's page: "What your computers carry on next"
  (static/js/me-conversations.js, me.html).
- Tests: hub_tests/conversations_cases.py (store, operations, permissions, people, the pages, and the real client's report and Start fresh
  with a stand-in hub) and the client suite (client/tests).
- Not tried: a real computer reporting to eg-server, the Start fresh click in a browser, Codex and OpenCode transcripts (they report no
  title of their own, so the first prompt's line is used).

---

# Deploy backups on the 4 TB drive - 2026-12-08 (Claude Code on eg-server)

The deploy backups (about 1.5 GB each, 324 of them) had filled eg-server's main drive, and a deploy failed with "database or disk is full".

- On eg-server: the newest 30 backups were copied to `/mnt/files/ai-hub-deploy-backups` and checked, the rest were removed (Erek's choice), and
  `/home/eg/server/ai-hub-deploy-backups` is now a link to that folder. The main drive went from 100% to 46% used.
- `deploy/home-deploy.py`: the rollback step moved the failed source into the backup folder with a rename, which cannot cross drives, so with
  the link in place every failed promotion would have ended in "ROLLBACK FAILED". It now uses `shutil.move`.
- `deploy/home-deploy.py`: after a deploy goes live, `prune_backups` keeps the newest 30 backups (`KEEP_BACKUPS`). It removes only folders
  with the script's own name pattern, never a link, never the backup just made; a fault while pruning is printed and does not fail the deploy.
- `deploy/test_home_deploy.py`: 5 new tests (cross-drive rollback, backups through a link, pruning, no pruning after a failure, a pruning fault).
- Not done: the rollback and candidate image tags (`ai-hub:before-*`, `ai-hub:candidate-*`) are still never pruned.
- The pinned copy `/home/eg/server/ai-hub-home-deploy.py` has to be replaced by hand for any of this to take effect.

---

# Configurable Docker development environments - 2026-12-13 (Codex)

Added owner defaults, project overrides, controller profile selection, worker snapshot verification, temporary build containers, Docker diagnostics and docs/orchestration-roadmap.md. Docker starts disabled.

Tested in a separate revision 500 copy. All 286 layout views and desktop/phone interactions passed. Full Hub and client runs reproduced the previous failure lists. After compatibility and cleanup changes 34 focused tests passed. The live smoke test was skipped because this session lacks Docker engine access.

Next run the opt-in smoke test on a trusted worker before enabling profiles. Durable leases and failover remain open.

---

# Admin API and metrics endpoint - 2026-12-07 (Claude Duet)

Hub 1.65.0 adds item 11 of the business features: scoped admin API keys for IT scripts and a metrics endpoint for Prometheus or an
OpenTelemetry Collector (docs/admin-api.md).

- Keys (`aia_...`, table `admin_api_keys`, hubstore/admin_api.py): made in Settings, Security, Admin API and metrics (static/js/admin-api.js),
  shown once, hash only. Scopes are fixed operation lists: read, projects, keys, people (multi-user only), audit, metrics. Optional
  networks and calls a minute (default 60). Never: file contents, saves, deletes, restores, the hub mode, admin roles, break-glass, the hub
  account's sign-in, SCIM tokens or admin API keys (API_NEVER).
- One-person hub: the hub account makes keys; end date optional (at most 730 days); keys act as the portal; the keys alert.
- Multi-user hub: owners only make and change keys (fresh sign-in, STEPUP), security admins revoke, auditors and security admins list;
  end date required (1 to 365 days, default 90; a key without one stops); a key acts like a narrower admin (admin_preflight: never an admin,
  an admin's keys or the hub account's keys; keys it makes are people's); the admins alert.
- HTTP (hubweb/admin_api_web.py): /admin-api/v1/whoami, /ops, POST /ops/{op}, /metrics. Its own public path in the Guard (server.py); the
  web token, sessions and computers' keys never open it. Every operation is an audit trail entry "Admin API: <name>" via admin-api.
- Metrics: counts and times only, Prometheus text 0.0.4 or OpenMetrics 1.0 by Accept. Request counts and times by kind of path come from
  hubweb/http_metrics.py (Counted wraps the whole app). Gauges are gathered at most every 15 seconds.
- Proxies: SWAG needs the new `location ^~ /ai/admin-api/` block (deploy/ai-hub.subfolder.conf.template); the standalone Caddyfile has it.
- Tests: hub_tests/admin_api_cases.py (16).

---

# Git link push offers: ask before sending a passing revision - 2026-12-07 (Claude Duet)

Hub 1.63.0, client unchanged. Asked for by Erek for the two-way Git link: "add the offer to sync after each passing revision, as long as
there is not another revision queued in the next 5 minutes". Setup: docs/git-link.md, Ask before sending.

- Link settings push (each_save default, offer) and quiet (minutes, 5 default, 0 to 1440). push offer with ci_gate is refused (each would
  wait on the other).
- hubstore/git_link.py: with push offer, _gl_sync sends the hub's side only while an approved offer stands (_gl_approved) and never past its
  revision (_gl_push upto; _gl_reconcile send=False keeps the hub's side and reconcile=1 while Git's commits still come in). Revisions the link
  saved itself from Git (event_id git:, no key) do not count as newer (_gl_own_after).
- _gl_offers_tick (each git_links_tick): the newest revision passed (_gl_passed: deploy_heads live on every home, or saved when no home) and
  nothing newer for quiet minutes: one row in git_push_offers (new table) and the approvals alert. States open, approved, sent, declined,
  replaced (a newer save), closed (setting off). Approvals kind git, id git:push-<id> (item offer true); maintainers never decide one that
  holds their own key's saves. Chat approve works under the git kind.
- Portal: git-link.js setting and where the next offer stands (offer in git_link_get and git_link_status); approvals.js shows Git push.
- Tests: GitLinkOfferTests in hub_tests/git_link_cases.py (emulated home computer deploys).

---

# Agent board: task controller, worker agents and a supervisor, usage-aware delegation, last results and replies - 2026-12-07 (Claude Duet)

Hub 1.61.0. Owner's guide: docs/agent-board.md. Asked for by Erek: agents "delegate tasks to another agent on the same PC or a different PC
and have a weaker sub agent review it in order to save usage, with the stronger agent being a supervisor and handling the big tasks"; agents
"report what was last done" and the user can "send a message back to have them fix an issue from the hub"; a backlog board (to do, underway,
done), adding tasks, describing products that a model breaks into tasks, usage percentage of each service to pick who gets work, "one task
controller agent and worker agents on a lesser model that the controller checks in with", a controller "like opencode or some DeepSeek",
"make the user supply the key for this unless it is using the free open code DeepSeek, but let the user control what model is used".

- hubstore/board.py (new tables only: board_tasks, board_events, board_agents, usage_levels; settings in meta 'board', controller key sealed
  in meta 'board_key' for purpose board-controller-key). Columns todo, underway, review, needs_you, done, cancelled. kind product: broken
  into tasks by the controller (backend api: OpenAI-compatible /chat/completions with the owner's key through webhooks' _wh_url and pinned
  _PinnedHTTP(S); backend computer: a quick task to one of the owner's computers, default opencode with "deepseek flash free"; none).
  _tasks_from parses the answer (JSON tasks with title, detail, size, priority, depends by index); after MAX_TRIES bad answers, Needs you.
- Roster (board_agents): target (computer pc-…, client key or connector), agent, model, tier strong|worker, max_parallel, projects, enabled.
  Nothing is tied to particular computers. Work goes out as ordinary prompt handoffs from 'web', so a receiver's own agent.json rules decide;
  prompt_handoffs gained a `model` column (hint; clients aihub-1.27.0 honour it) and handoff_prompt a `model` argument.
- Tick: hubweb/maintenance._board (thread aihub-board, every BOARD_TICK=15 s, woken by BOARD_WAKE after a change) calls board_tick:
  _collect reads answers of handoffs out (PASS/FIX verdicts for reviews, out-of-usage replies mark the agent empty EMPTY_FOR, declines and
  failures retry elsewhere), withdraws tasks nobody took within checkin_minutes, then _plan/_hand_out send ready tasks to the agent of the
  right tier that is listening (task_routing receivers), under its limit, at or above min_left, with the most usage left. Review by a worker
  (or strong/off); after max_fixes a worker's task moves to the supervisor, a supervisor's to needs_you. Prompt handoffs and cancels are
  sent outside board transactions (db.connect is pooled per thread: never call other store writers inside BEGIN IMMEDIATE).
- Usage levels: usage_left_report (device op and MCP tool; meters five_hour, seven_day, spend_limit, monthly, credits as percent left with
  optional resets_at), board_usage_set (owner types a level), and spent agents from task_routing. Stale levels drop after USAGE_FRESH.
- Results: agent_status_report/agent_status MCP take `result` (redacted with hubstore/redact.py, cut to 4000) into agent_results;
  agent_status_list shows it (cut 300), agent_results_list (admin) lists them, agent_reply (admin) hands the owner's message back to that
  client and agent as a quick task with the result.
- Multi-user: add_by (owner|maintainers|members) and people_need_yes; board work only to the owner's own keys (_owners uses
  inbox._same_person, as the hub's inbox rule already requires for 'web' senders); people see their projects' tasks only.
- Access: ADMIN ops board_* (board_settings_set in portal_login.STEPUP; reads in admins._READS), DEVICE ops board_add, board_list,
  board_task_get, usage_left_report (READ_OPS for the reads; board_add in WRITES, SENDS and guardrails HANDOFF_OPS; a restricted key must
  name one of its projects). MCP tools in hubweb/mcp_board.py. Notify event 'board'. audit_web SECRET_WORDS add message, detail, result.
- Portal: static/js/board.js, Connect devices, Board tab (settings-page.js viewTabs): columns, card dialog (fix, approve, cancel, done, back to
  To do, remove), add task/product dialog, roster editor with usage left, settings with controller presets and a write-only key box, What
  agents last did with replies. agents-now.js shows "Last done". Layout check seeds a roster entry, tasks and a product.
- Client aihub-1.27.0: the Stop hook sends the agent's final answer as `result` (aihubclient/agents.report_status through api_opt, so an
  older hub still gets the report without it; OpenCode's plugin sends none yet); a quick task's `model` is tried first when that agent here
  offers it (aihubclient/tasks.candidates `resolve`, through switch_handoffs.resolve_model); the Claude status line reports five_hour,
  seven_day and spend_limit as usage left (switch_usage.report_usage_left: every USAGE_LEFT_EVERY=600 s or after a 10-point move, never twice
  a minute, in STATE_DIR/usage-left.json; a hub without usage_left_report is left alone for a day).
- Tests: hub_tests/board_cases.py (the controller's HTTP call is stubbed; no real API is called), client/tests/test_board_client.py.
- Hub 1.62.0 (Erek, Dec 7: "A default leader agent should be set with a fallback, and options for sub agents based on preference then
  availability, with the same preference then availability on main agents"; the server "should have an installed agent handing task
  breakouts, delegation and management, maybe small local agent or something like opencode or a openai compatible key stored securely";
  "the task should be sent to a PC that is usually on ... the requested primary orchestrator agent, or if none available the fallback one,
  sub agents should be sent to a computer that is mostly online and has the needed tools installed"; "The board should also be on a primary
  tab instead of nested in a tab"):
  - Leaders: settings 'controller' (the leader) and 'fallback', each backend none|api|local|computer (_leader_set validates; local forces
    allow_local and needs no key). Keys sealed per leader: meta 'board_key' (board-controller-key) and 'board_key_fallback'
    (board-fallback-key). computer with computer '' = auto: _leader_where picks the owner's listening, unrestricted computer that has the
    agent, uptime >= usually_on (default 80) once known, best uptime first. _leader_pick tries the leader, then the fallback; a leader that
    failed on a product goes into its avoid as 'leader:<which>' and last in line; the product's reviewer holds 'leader:<which>' while out.
    The leader's delegation and check-ins stay the hub's own loop on the server (no agent with tools runs inside the hub).
  - New tables only: board_ranks(entry, rank) for preference (board_agent_set rank 1..50, 0 clears), board_needs(task, needs JSON),
    board_uptime(target, hour, samples) ('*' is the hub itself; one sample per UPTIME_SLOT=300 s from board_tick before its early return;
    kept 14 days; uptime over 7 days, unknown for the first 24 h). Settings pick_by (preference|usage), usually_on, mostly_online.
  - _pick: skips 'online too little' (uptime < mostly_online, default 50) and 'lacks <tools>'; order (prefer fix agent, preference, usage
    left) or (usage left, preference), then uptime, then load. Tools = routing tags + client-reported tools (lookups._client 'tools',
    task_routing receivers 'tools'). Breakdown prompt lists known tools; _tasks_from keeps only known needs; tasks inherit product needs.
  - board_settings adds leaders_now and tools; board_agents adds rank, uptime, tools (and uptime, tools for listening computers);
    board_controller_test(which). MCP board_add takes needs.
  - Portal: Board is a main nav section (board-tab, #board-view; views.js, admins.js, route.js #board/<tab>, command palette), tabs Tasks,
    Agents, Leader and settings, Agent results (settings-page.js viewTabs 'board'); roster and settings are their own panels; leader and
    fallback blocks with presets, Auto computer, where each would run now; preference in the roster form; needs in the add dialog.
  - Client aihub-1.28.0: device_info 'tools' (found_tools: developer tools on PATH from a fixed list, names only, "gpu" with nvidia-smi,
    up to 200 characters).
- Not tried for real: real computers taking board tasks, a real controller API, local model or OpenCode leader, the fallback taking over
  for real, the Board section in a browser (the deploy gate's layout check is its first look), uptime over a real week, a real second
  person.

## Hub 1.64.0 / client aihub-1.29.0 - 2026-12-07 (Claude, from Erek's touch-up)

- Erek: the leader picks from installed agents and their models (Claude with opus/mythos/fable, Codex/ChatGPT models, OpenCode), not only
  OpenCode; sub agents can be any agent and model (Claude Sonnet, GPT Sol, OpenCode's free DeepSeek Flash, Mistral 4 Large or GLM 5.3 on the
  computers that run his bridge); "by tools i meant agents on each pc, as the agents can fetch any tooling they need". Nothing is a fixed
  list of his: every computer reports its own.
- hubstore/agent_catalog.py (new table agent_models(device, agent, name, models JSON, unattended, at); rows go with the key). Device op
  agent_models_report(agents={agent: {name, models, unattended}}) replaces the key's list (limits 40 agents, 400 models each, 2000 in all,
  model 120 chars); READ_OPS and UNCOUNTED. _catalog(c); model_matches(wanted, models) = exact or every word in the id, like the client's
  resolve_model.
- task_routing._receivers rows: agents = enrolled info agents + catalog agents (fixes funnypc's 200-char cut once on 1.29.0), models
  {agent: [..]}, names, unattended (set, or None when the key reported nothing: an older client is not held to it). 'tools' is gone
  (lookups._client too).
- board.py: tool needs removed (board_needs CREATE dropped; the old table stays unused in existing databases; board_add/board_task_add
  have no needs; breakdown prompt has none). _lacks(key, agent, model): not installed / out of usage / cannot run unattended / no model
  like X (model only checked when the key reported a list). Roster target '' (ANY) = any of the owner's computers that has the agent (and
  model): _place picks per task (usage left, uptime, load) and an ANY entry's avoid is '<entry>@<key>', so a failed computer is skipped
  next time. Agent required for ANY. Leader 'computer' backend: agent any installed (default opencode), computer_model checked through
  _lacks on Auto and on a named computer. board_settings and board_agents return installed: [{agent, name, models, computers: [{target,
  label, listening, uptime, models, unattended}]}].
- Portal (board.js): "Agents on your computers" list with Add as worker / Add as supervisor; roster form's computer list starts with "Any
  computer that has the agent (and model)"; agent and leader agent selects from installed agents; model fields with a datalist of the
  reported models (still free text).
- Client aihub-1.29.0: found_tools and device_info 'tools' removed; agent_catalog() (modelswitch.detect + list_models + headless_argv);
  report_agent_models() from the receiver's check-in and enroll (looks at most hourly, sends on change or daily, quiet a day on "Unknown
  operation", never raises; state in agent-models.json beside the config). Claude Code models add fable and mythos (aliases not tried on a
  real Claude Code). Codex: models_from 'codex_config' reads model lines of ~/.codex/config.toml (CODEX_HOME) and slugs in
  models_cache.json. tasks.wanted_model: for an agent with no listing command, an exact plain model id goes through as given.
- Not tried for real: the catalog from real computers, Claude's fable/mythos aliases, Codex model discovery on a real install, bridge
  models through OpenCode, ANY placement with real computers.

---

# Two-way Git link: saves become commits, commits come back, pull requests and a CI gate - 2026-12-07 (Claude Duet)

Hub 1.60.0, client unchanged (aihub-1.26.0). Erek's business features queue #10. Setup: docs/git-link.md. Asked for by Erek: users should
"be able to control which computers and agents can touch the code", and "the multiuser vs single user should have different options, as
multiuser would need more controls than single user".

- hubstore/git_link.py (the link, its rules, sync, CI gate, pull requests, ops) and hubstore/git_remote.py (the only code that talks to GitHub
  or GitLab: REST only, no git binary; requests go only to the checked address, pinned, no redirects, like webhooks). New tables only:
  git_links, git_link_files, git_link_revs, git_ci, git_ci_holds, git_proposals, git_proposal_files, git_conflicts.
- Sync: hubweb/maintenance._git (thread aihub-git, every GIT_TICK=5 s, woken after a save) calls git_links_tick. Each hub revision is one
  commit (Git Data API: blobs, tree, commit, ref update with force false; a moved branch is a race that retries), authored by the saver
  (a person on a multi-user hub; the link's author_name/author_email otherwise), message trailers Hub-Revision and Hub-Project, optional
  Hub-Agent and Hub-Key (who_trailers). Never a co-author line. More than SQUASH_OVER=20 behind, or the branch moved meanwhile: one commit
  naming each revision. Git's commits come back as one revision "From Git: ..." saved with checkpoint(merge=True); same-line clashes pause
  the link (git_conflicts) until git_link_resolve keep hub|git, or on_conflict hub|git.
- Rules: save_hooks register_check refuses saves from a key, computer (pc- fingerprint), agent (agent_status name for the session) or, on a
  multi-user hub, person or group whose rule is propose or block; the strictest match wins; defaults owner (commit) and people (propose).
  A replaced key keeps its rules (key_rotations). The portal ('web') is never limited. Agents: MCP git_link_status and git_propose
  (hubweb/mcp_git.py; RPC ops with the hub naming the key, access WRITES/READ_OPS).
- Pull requests: git_propose opens hub/<id> branch and a PR (MR on GitLab); approvals kind git (approvals_source, approvals_decider,
  approvals_mine_source for maintainers when approvals_by is maintainers, never their own). ci_to_merge (default on for multi-user) refuses
  approve until checks passed. Decided at the forge is noticed (_gl_proposals_tick).
- CI gate: tasks._queue GATES/GATED hooks hold a project's sync until the checks on its commit pass (git_ci, git_ci_holds); failed alerts the
  owner (notify event git); no_ci allow|hold after ci_grace minutes; owner can still send it from Approvals (approvals DEPLOY_NOTES and
  deploys HELD_NOTES show the checks).
- Token sealed for 'git-token:<project>' (hubstore/sealed.py), never returned. git_link_set and git_link_resolve need a fresh sign-in
  (portal_login.STEPUP). Admins: git_links_list, git_link_get read-only (hubstore/admins.py).
- Private files never cross (clean_path refusals, client files, archives, keys, databases, exclude patterns); files over MAX_FILE stay in Git.
- Portal: project Settings tab, Git link (static/js/git-link.js, rendered from handoffs.js renderDetailExtras); approvals.js shows pull
  requests and the checks on held deploys; me.js shows checks.
- Tests: hub_tests/git_link_cases.py against hub_tests/fake_forge.py (an emulated GitHub and GitLab, including the CI and merge APIs).
- Not tried for real: a real GitHub or GitLab repository and token, real CI, GitHub Enterprise or self-managed GitLab, the portal panel in a
  browser, a real second person on a multi-user hub.

---

# Event webhooks and chat actions - 2026-12-04 (Claude Duet)

Hub 1.59.0, client unchanged (aihub-1.25.0). Erek's business features queue #9: signed webhooks for saves, handoffs, approvals, locks and
sign-ins, and acting from Slack or Teams (approve, send a quick task, daily digest). Setup: docs/chat-and-webhooks.md.

- Sealed settings: hubstore/sealed.py seals text with AES-256-GCM under a key derived (HKDF) from the web token file, so webhook addresses
  and secrets and the Slack and Teams secrets are never plain in the database, a backup or a log. A changed web token means entering them again.
- Event webhooks: hubstore/webhooks.py, tables `webhooks` and `webhook_events`, meta `webhooks_state`. Standard Webhooks format and
  signatures; events come from the audit trail (cursor) plus approval.waiting from the approvals inbox; backoff 30 s to 12 h, then a pause
  and an alert; 410 pauses at once; 3 days kept for webhooks that are behind; SSRF guard pinned to the checked address, no redirects.
  `data.by` only with the webhook's people setting (default on for one person, off for a team). Owner ops webhooks_list, webhook_add,
  webhook_set, webhook_secret_rotate, webhook_remove, webhook_test (add, set, rotate need a fresh sign-in).
- Chat actions: hubstore/chat_actions.py (tables `chat_links`, `chat_link_codes`, `chat_seen`; meta `chat_actions`) and hubweb/chat_web.py
  (POST /chat/slack, /chat/teams; the Guard lets them through with no portal or key auth, the handlers check the signature, time and
  replay). Commands help, link, waiting, approve, decline, task, digest, unlink. A chat account is linked by a one-time code made in the
  portal at a fresh sign-in (chat_link_code for the hub account and hub admins, me_chat_link_code for people) and acts with that account's
  rights now: admins through admin_may, people through approvals_mine and their own portal key (authorize, count_call). Audit entries
  chat_link (sign-in), chat_unlink, chat_approve, chat_decline, chat_task, chat_signature (refused sign-in).
- Daily digest: event `digest` (opt-in per alert destination), sent by chat_digest_tick from the new background thread
  hubweb/maintenance._integrations (webhooks every 5 s, digest every 30 s). Approvals alerts to Slack or Teams get a line on answering from chat.
- Portal: Settings, Integrations (static/js/integrations.js); a person's page, Chat accounts (static/js/me-chat.js).
- Proxies: SWAG needs the /ai/chat/ location (deploy/ai-hub.subfolder.conf.template); Caddy and deploy/host pass it already.
- Not tried for real: a real Slack app or Teams outgoing webhook, a real receiver, the portal panels in a browser.
- Tests: hub_tests/chat_webhooks_cases.py.

---

# Restore one project or person from a backup - 2026-12-04 (Claude Duet)

Hub 1.56.0, client unchanged (aihub-1.24.0). The improvement "Restore one project, or one person's work, from a copy without rolling back
the whole hub" (Settings, Data, Restore from a backup; design in docs/design.md).

- Pick one of the hub's backups or an off-disk copy (folder, bucket, or the copy waiting for a computer), open it, and see each project and
  person in it against the hub now. An off-disk copy is fetched, checked and opened with the hub's key once, and removed 30 minutes after
  its last use.
- A project the hub has: a preview of the files added, changed back and removed, the memories put back, and who changed those files since
  the copy. The restore is one new revision on top of the history, so it can be undone from History. Options: keep files made since the
  copy, memories or not, and undo only one key's (or on a multi-user hub one person's) changes that nobody else touched.
- A deleted project comes back with its history, memories, per-file versions, settings and (multi-user) members and groups, under its old
  name unless another project has it. Stored files the hub dropped are copied in from the copy and checked against their hashes.
- A person (multi-user hubs): account, hub role, memberships, groups and guardrail rule. They come back switched off; keys, sign-in, admin
  role, alert destinations, budgets and quotas never come back.
- Legal holds: a restore only adds, so history stays and replaced memories are copied under the hold. Owners only, after a fresh sign-in;
  every preview and restore is an audit trail entry, and each restore sends the 'data' alert.
- Tests: hub_tests/restore_cases.py (17).
- Not tried for real yet: the panel in a real browser, a restore from a bucket or a computer's copy, a big project's off-disk copy (time and
  disk), a person restore on a real team or with an identity provider.

---

# Retention, legal holds and data export - 2026-12-04 (Claude Duet)

Hub 1.55.0, client unchanged (aihub-1.24.0). The business feature "Retention, legal hold and data export" (Settings, Data; design in docs/design.md).

- Retention times for quick-task and handoff prompts, replies (and deploy task output), agent activity (Agents now rows, ended locks) and the
  audit trail. Unset kinds keep their built-in times (30, 30 and 14, 7, the trail's own days), so nothing goes sooner unless an owner says so;
  an hourly tick (data_rules_tick) applies a shorter time without waiting for new work. Nothing is purged automatically beyond those tidies.
- Legal holds on a project, or on a multi-user hub a person (with every key they hold or held while it was open). While open: the tidies skip
  what it covers, pruning history and deleting the project or person are refused (a 400 that names the hold), and anything a code path still
  removes (a revoked key's Agents now rows, a memory saved over or deleted) is copied to hold_copies by SQLite triggers. Ending a hold needs a
  reason; its copies stay until an owner clears them.
- Export one project or one person as JSON (history, memories, handoffs, tasks, scratchpad, locks, members, token reports, Agents now rows,
  audit entries, holds, copies; capped rows say which were cut). A hold never stops an export.
- Delete one project or one offboarded person: a preview, then the name typed. Audit entries stay for the trail's kept days; what a person
  made in projects stays, as offboarding keeps it.
- Roles: auditors read the tab; security admins also place holds and export (never an admin's data); retention, ending holds, clearing copies
  and deletes are owners', each after a fresh sign-in. Every change and export is an audit entry and the new 'data' alert (no hold reasons).
- One-person hubs get project holds, exports and deletes only; person options are multi-user. Nothing names a computer.
- Tests: hub_tests/retention_cases.py (21); the layout check seeds an open and an ended hold.
- Not tried for real yet: the Data tab in a real browser, a hold kept over weeks on the live hub, exports of a large project, the 'data'
  alert to real destinations, a person delete on a real team.

---

# Portal keeps your place, sign-ins come back, quick tasks say why they wait - 2026-12-03 (Claude Duet)

Hub 1.53.0, client aihub-1.23.0. Three portal problems Erek reported: quick tasks to computers did nothing, the "you come straight back"
popups landed on Projects, and a reload always went back to Projects.

- Reload: new static/js/route.js keeps the view, the open project, its tab and an older revision, and the tab of Connect devices, Skills and
  Settings after the # (history.replaceState, so no extra history entries) and opens it again on load or when the address changes.
  #project/<id>/<tab>/<revision>, #connections/<tab>, #skills/<tab>, #settings/<tab>, #memories, #status; Projects has none. Loaded after
  settings-page.js, before app.js, which calls routeStart. portal_tests/route_test.js runs it under node (settings_page_cases).
- Popups: base.js stepUp and the sign-in after a session ends pass pathname plus # as next; a hub admin's team sign-in step-up and the
  person's page (me.js) do too. hubweb/sso_web.py keeps next beside the session ref in the step-up request (a request from before 1.53.0
  holds the ref alone) and the Confirmed page goes straight back. A reload whose portal session has already ended still lands on Projects
  after signing in: that sign-in page is the server's and cannot see the #.
- Quick tasks: hubstore/prompt_handoffs.py now warns the sender when the computer's receiver has not asked for tasks in 5 minutes (from
  routing_seen), not only when its client is too old, and the portal's list gives each stuck task a hint (old client, receiver not running,
  receiver running but not taking it, a question nobody answered for 30 minutes, or the computer's own words). The Send to list marks
  clients too old to take tasks. Client aihub-1.23.0: the Linux notification's click on the notification itself ("default", all mako offers)
  counts as Open, and a computer with no desktop reports that instead of asking nobody (receiver_can_ask).
- Found on Erek's computers: CRINGEUS and SCHEWL run aihub-1.14.2 (no quick tasks); funnypc's mako never sent a yes; eg-server has no
  desktop, so tasks there need agent.json "tasks": {"mode": "auto", "from": ["web"]}.
- Not tried for real yet: the # restore and the step-up return in a real browser, the mako click on funnypc, a headless report from eg-server.

---

# Skill and memory review before sync - 2026-12-03 (Claude Duet)

Hub 1.52.0, client aihub-1.22.0 (no client change). First item after the business features in Erek's hub queue: new skill versions from
anyone but a maintainer wait, with their diff, until approved, and hub-wide memory edits wait the same way, so nothing reaches other
computers until someone approves it. docs/design.md, "Skill and memory review before sync", has the details.

- Store: hubstore/review_rules.py (rules in meta `content_review`, queue table `content_reviews`) and hubstore/reviews.py (inbox items,
  diffs, decisions, alert). New table only. Waiting changes never touch skill_versions or hub_memories, so sync, search and briefs skip them.
- One person or several: a one-person hub has off (default) or all, plus trusted keys; a multi-user hub adds others (its default), which
  lets members propose skills and hub-wide memories (before, they were refused) while viewers stay refused. Nothing names a computer.
- Deciding: the existing approvals inbox (no second inbox), with Show changes; hub maintainers decide others' changes on their own page
  when approvals_by is maintainers, never their own. A yes publishes as the proposing key; a no drops it.
- The approvals alert fires once per new waiting change and names who and what, never the text.
- Not tried for real yet: the new panels in a real browser, a real member proposing on a multi-user hub, the alert reaching real
  destinations, the diff on a maintainer's own page.
- Tests: hub_tests/content_review_cases.py; hub_tests/teamwork_users_cases.py updated for members proposing.

---

# Key hygiene - 2026-12-03 (Claude Duet)

Hub 1.51.0, client aihub-1.22.0. Next in Erek's business features queue (business features doc #3: a longest life with rotation reminders,
network limits per key, each key's last use, one button to revoke all of a person's keys and apps). docs/design.md, "Key hygiene", has the
details.

- Store: hubstore/key_life.py (settings in meta `key_hygiene`, the life check in token_auth) and hubstore/key_hygiene.py. New tables only:
  key_rotations, key_net_limits, key_use, key_life. Nothing is limited until the owner sets something: every new setting starts off.
- One person or several: on a one-person hub the settings are a computer's longest life, an app's, reminders and per-key networks; a
  multi-user hub adds people's own shorter life and people's networks, and revoke-all per person (People). Nothing names a computer.
- Replacing: key_rotate (now: new secret shown once; ask: the computer does it), key_rotate_own (client 1.22.0 does it when asked or a day
  before the reminder; `aihub.py rotate-key` by hand). Old key retires ten minutes after the new one's first use, else after 7 days (portal)
  or 1 day (computer); an unused self-made key is dropped and the old key stays. Audit key_replaced, key_replace_dropped.
- Networks: CIDR, local, anthropic; Guard 403 plus audit request_refused; warns before cutting off the address a key was last used from.
- Revoke all: preview, then confirm; signs the person out everywhere (an admin's), does not disable them; hub account's own keys owners only.
- Roles: security admin all of it; people admin replace and revoke-all; auditor reads the settings. Step-up for settings, replace, networks.
- Computers on clients older than 1.22.0 cannot replace their own key: Settings, Security, Key hygiene lists them (update with Update all
  computers or `aihub.py update`); their keys can still be replaced in the portal (Replace key, with the secret pasted into the config).
- Not tried for real yet: a computer replacing its own key on a real install, network limits behind SWAG and Cloudflare (the address comes
  from X-Real-IP, as the audit trail's does), the new portal panels in a real browser.
- Tests: hub_tests/key_hygiene_cases.py (21 tests).

---

# Logo and tab icon

Asked on 2026-12-03 (Erek's task): "The hub logo should be the tab logo, business should also be able to set their own logo". Hub 1.50.0.

- The hub's own mark: the sidebar's mark (static/index.html, `.brand .mark`) is now the tab icon's hub and spokes (static/favicon.svg's
  shapes on its 32-unit grid, drawn in the accent tile like before); it was an arrow. Circles are filled through `.mark svg circle`.
- Every page links the tab icon from oauth/assets/ (index.html and me.html as `oauth/assets/...`, alerts.html and login-setup.html as
  `../oauth/assets/...`), the public address the sign-in pages already used. It serves the static files unless the owner set their own.
- The owner's own pictures: Settings, then Name, logo and links (static/js/hub-identity.js; the Settings page's General panel opens the same
  dialog). Choose logo (also makes the tab icon from it), Choose tab icon (separate), Use the hub's own, and "Show the hub's name beside your
  logo". The browser draws the picked file (PNG, JPEG, WebP, GIF or SVG, up to 8 MB) onto canvases and sends only PNGs: a logo 128 pixels
  tall (96 or 64 if too big; at most 1024 wide, at most 8:1) and the icon at 32, 180 (on white, for phones), 192 and 512. Files are read as
  data: addresses because the portal's CSP allows data: images, not blob:.
- Store: hubstore/identity.py table hub_branding (name logo or icon-N, data, sha256, width, height, at) and meta branding_show_name.
  hub_branding() (also inside hub_identity()) says logo, icon, show_name, hide_name and version (12 hex of the stored hashes, or default),
  which pages add as ?v= so browsers fetch a new picture. Op hub_branding_set(logo_base64, icons_base64, show_name): '' and {} go back to the
  hub's own; icons must come in every size at once. Not in any admin role, so only owners (the hub account and co-owners) call it; audited,
  and audit_web leaves out every argument with base64 in its name.
- Checks: hubstore/images.py (not a store area). PNG only; every chunk's CRC, a valid non-interlaced IHDR, the image data must unpack to
  exactly the header's size (no bombs, nothing cut short), nothing after IEND, no unknown critical chunk; only IHDR, PLTE, IDAT, IEND, tRNS,
  sRGB, gAMA and cHRM are kept, so text and EXIF never reach the public address. SVG is never stored. Limits: logo 256 KB and 1024 px,
  icons 32/160/160/512 KB at exactly their size.
- Served: hubweb/app_icons.OWN_ASSETS and own_asset() answer /oauth/assets/{favicon.svg,favicon-32.png,apple-touch-icon.png,logo.png}
  (oauth_web.asset, with ETag and nosniff) and /app-icon/{icon-192,icon-512,icon-maskable-512}.png (server.py). favicon.svg then wraps the
  192 pixel PNG in an SVG `<image>` as a data: address. logo.png is 404 while there is no logo. With the owner's icon the app manifest lists
  only the plain icons, with ?v=, because their square is not drawn for a maskable crop. The alert icon (static/sw.js) follows /app-icon/.
- Shown: the sidebar (`.mark.own`, the logo up to 168 px wide and 32 tall, or the icon as a rounded square; the name can be hidden, and the
  link keeps it as its label), each person's page (me_info returns branding; me.js puts it above the hub's name) and the sign-in, consent
  and setup pages (oauth_page.logo_tag, the logo or else the icon above the form).
- Not tried in a real browser yet: the dialog's drawing and upload, the tab icon swapping after Save, the person's page and the sign-in
  page logo. Tests: hub_tests/branding_cases.py; hub_tests/icon_cases.py now expects the oauth/assets/ links.

---

# Security alerts, Teams and people's own alerts - 2026-12-03 (Claude Duet)

Hub 1.49.0, client unchanged (aihub-1.21.0). Next in Erek's business features queue (business features doc #4: alerts per
person, alerts on security events, a Teams format). docs/design.md, "Security alerts, Teams and people's own alerts", has the details.

- Security events (on by default; given once to older destinations, meta `notify_security`): `keys` (a key made, a computer signed in, an
  app connected), `networks` (a key used from a network it had not used before), `mode` (one person or several), and `people` now also
  covers a person added by hand or by a first team sign-in.
- Networks: hubstore/key_networks.py, table `key_networks`. IPv4 /24, IPv6 /48; local addresses and Anthropic's published ranges are one
  network each; CF-Connecting-IP only from Cloudflare's ranges. First network learned quietly. Guard checks computer and app keys once an
  hour per key and network (memory cache). Audit entry `key_new_network`. Only tells, never refuses.
- Teams: Workflows webhooks only (*.logic.azure.com /workflows/, *.environment.api.powerplatform.com /powerautomate/), Adaptive Card 1.4,
  no mentions, no links. webhook.office.com is refused (retired).
- People's own alerts (multi-user only): hubstore/notify_people.py, table `notify_person_targets`, page panel static/js/me-alerts.js,
  calls me_alerts, me_alert_push_add, me_alert_webhook_add (both step-up), me_alert_set, me_alert_remove, me_alert_test. Owner setting
  `people` off / push (default) / all. Alerts name the people they are about (`notify_event(people=)`); hub-wide alerts stay the owner's.
  Offboarding deletes their destinations; disabled people get nothing.
- Not tried for real yet: a real browser on the person's page, a real Teams channel, a real person's push, new-network detection behind
  SWAG and Cloudflare (the address comes from X-Real-IP, as the audit trail's does).
- Tests: hub_tests/alerts_people_cases.py (21 tests).

---

# Updates from GitHub releases and pushes, keeping your own changes - 2026-12-03 (Claude Duet)

Hub 1.48.0, client aihub-1.21.0. People download the hub from GitHub, so an install now keeps itself current from there: from the
latest release or from every new commit pushed to a branch, whichever the person who installed it chose. An update keeps the changes
and features someone added to their install, and asks only where they and the update changed the same lines. docs/design.md, "Updates
from GitHub", has the details; UPDATING.md is the owner's guide.

- Updater (release/template/update.py, updater/): brought up to date from the Nov 25 version (built for 1.14). New `configure` (repo,
  source release|branch|auto, branch, package folder, kept in update.json on the host, never set from the portal), branch pushes as
  updates (a new commit counts even with the same version; files checked against the commit's Git tree), `conflicts`, `resolve FILE
  --mine|--theirs|--merged`, `apply --prefer mine|theirs`, and `auto` for a timer. Exit code 11 means it stopped on conflicts.
- Keeping changes: backups/updates/installed.json and base/ record what was installed; each file is taken, kept, merged line by line, or
  left as a conflict, which stops the update before the snapshot. Files the package never had are never touched. Git clones merge into
  their own branch instead of refusing local commits. Older installs seed the record from MANIFEST.sha256 and the matching release.
- Hub: hubstore/updates.py (tables hub_update_requests, hub_update_reports), update_bridge.py (the updater's only way in: state and
  report), Settings, Updates in the portal (static/js/updates.js). One-person hub: Install, or installs by itself, check interval and an
  install window. Multi-user hub: always ask; the update waits in the approvals inbox for an owner (or the security admin role, if
  chosen). Declined updates are not offered again until Offer it again. Alert event `updates`; installs and decisions are in the audit
  trail.
- Approvals: KINDS gains `update`; approvals_decider() lets another area decide its own kind. Admin ops updates_status (read),
  updates_settings_set, update_check_now, update_choose; settings and choices need a fresh session (STEPUP).
- Clients: aihubclient/keep_changes.py and `.client-base/`: `aihub.py update` keeps a computer's own edits, merges where it can, and
  stops before writing anything on a conflict until `--keep-mine` or `--take-hub`.
- Tests: updater suite 67 (fake GitHub, fake Docker; run inside the hub suite by hub_tests/updater_cases.py, isolated from the hub
  tests' settings), hub_tests/updates_cases.py (11), client/tests/test_keep_changes.py (9).
- Not tried for real yet: update.py against the real GitHub repository and Docker on a real install, the timer, the Settings, Updates
  page in a real browser. Nothing was pushed to GitHub.

---

# Your own sign-in provider on a one-person hub - 2026-12-03 (claude-duet)

Hub 1.47.0, client unchanged (aihub-1.20.0). Erek asked that a single-user hub get SSO too, since many run their own provider in a
homelab, "just have it for the one account". The owner of a one-person hub can now sign in to the portal with their own OpenID Connect
provider (Keycloak, Authentik, Authelia, Entra ID, Google, Okta or any OIDC issuer). docs/design.md, "Your own provider on a one-person hub",
has the details; docs/team-sign-in.md has the setup steps.

- Store: hubstore/sso.py, new table `sso_owner(provider, sub, issuer, client_id, email, created, last_seen)`: at most one linked account
  per provider. A sign-in must match the provider's `sub`, issuer and client id; the email is shown only. A provider whose issuer or client
  changes, or that is removed, loses its link (audited `sso_owner_unlink`). The owner can also unlink.
- Linking: only from a fresh portal session (`sso_owner_link_begin`, step-up and hub-account-only, like `sso_owner_unlink`), through
  `/oauth/sso-start?link=1`. The callback finds the session by its hash, since the portal cookie is Strict.
- Sign-in: on a one-person hub the portal sign-in page offers each enabled, linked provider beside the passkey and password, which stay as
  the fallback. The same provider confirms a step-up (`prompt=login`, refreshes the session by hash) and approves a Claude app on the consent
  page. A provider with no link is never offered and `/oauth/sso-start` answers 404 for it.
- Settings, single mode: only the provider's own fields (name, issuer, client, secret or public client, scopes, on or off). Group rules,
  default roles and email domains are refused (`SSO_TEAM_ONLY`); editing in single mode keeps what a multi-user hub had set.
- Mode switch: a multi-user hub ignores the owner links and keeps them (team sign-in takes over); switching back to single brings them back.
- Portal: Settings, Sign-in and passkeys (static/login-setup.html `#sso`): add a provider, Link my account, Check, Edit, Turn off, Unlink,
  Remove. The multi-user Team sign-in panel (static/js/sso.js) is unchanged.
- Tests: hub_tests/sso_owner_cases.py (4 tests, the mock provider from sso_cases.py), and the single-mode checks in sso_cases.py.
- Not tried for real yet: a real provider (Erek makes the client in his own provider), the Sign-in and passkeys section in a real browser.

---

# Groups, one-click offboarding and SCIM provisioning - 2026-12-03 (Claude Duet)

Hub 1.46.0, client unchanged (aihub-1.20.0). The seventh of the 19 business features in the queue: on a multi-user hub, groups that
are added to projects as a whole, a one-press offboarding that takes away everything a person could still use and keeps their work, and
SCIM 2.0 provisioning so Okta, Entra ID or another identity provider creates, updates, turns off and groups people. docs/design.md,
"Groups, offboarding and provisioning", has the details; docs/provisioning.md is the owner's guide.

- Store: hubstore/groups.py, hubstore/offboard.py, hubstore/scim.py; new tables `hub_groups`, `group_members`, `group_projects`,
  `person_offboards`, `scim_users` (hubstore/db.py) and `scim_tokens`. A project role is the best of a person's own membership and their
  groups' roles there, still capped by the hub role.
- Groups: Settings, People, Groups and a Groups section in each project's Members panel. Owners, co-owners and people admins. A team
  sign-in rule `group = group g_...` fills a hub group at sign-in. Provider-made groups keep the provider's name and members; the hub
  chooses their projects.
- Offboarding: `person_offboard` previews, then with confirm disables the person, revokes every key (computers, apps, portal sign-in),
  ends sessions, drops waiting invites and approvals, withdraws waiting handoffs and quick tasks, ends locks and intents, and removes an
  admin role. Work, memberships and groups stay. Never oneself, never the last owner who can sign in; a people admin never offboards an
  admin.
- SCIM: hubweb/scim_web.py at /scim/v2 (SWAG: a new `/ai/scim/` location that turns the proxy login off and passes Authorization, added to
  deploy/ai-hub.subfolder.conf.template; the live SWAG config changes by hand; Caddy already routes it). Owner-made `scim_` bearer tokens,
  shown once, hashed. active false offboards or only disables (setting); DELETE offboards and unlinks; new people get the default role
  and an invite at the chosen team sign-in provider, or are linked to someone already signed in with that email. Handles Okta's and
  Entra's request shapes. 409 for the last owner, 403 on a one-person hub.
- Team sign-in: Entra's `xms_edov` claim now counts as a verified email (sso._verified), so invites and provisioned people work with Entra.
- Records: every group change, offboarding and SCIM call is in the audit trail (SCIM ones as "Provisioning: <token name>"); a new alert
  event `people` (on by default; destinations that pick events tick it).
- Admins: people admins get the group operations and offboarding; SCIM settings and tokens are owners only and need a fresh session.
- Tests: hub_tests/groups_cases.py and hub_tests/scim_cases.py (21 tests, a mock SCIM client). Full suite 717.
- Not tried for real yet: a real identity provider over SCIM, the new panels in a real browser, offboarding on the live hub, the SWAG
  location on eg-server.

---

# More than one hub admin - 2026-12-03 (Claude Duet)

Hub 1.45.0, client unchanged (aihub-1.20.0). The sixth of the 19 business features in Erek's queue: on a multi-user hub, co-owners and
narrower admin roles, each person signing in as themselves with team sign-in, plus a sealed break-glass account for when every admin is
locked out. docs/design.md, "More than one hub admin", has the details; docs/team-sign-in.md shows the group rule for admins.

- Store: hubstore/admins.py (new tables `hub_admins`, `break_glass`, `break_glass_tries`, `break_glass_sessions`).
- Roles: owner (co-owner), security, people, auditor. `ROLE_OPS` lists each role's portal operations; anything else is the owners' alone.
  `HUB_ACCOUNT_ONLY` stays with the hub's own account even for co-owners (its own sign-in factors, portal sign-in on or off, the app window,
  the hub mode). Owners only change roles and seal break-glass; nobody changes their own role; removing the last co-owner who can sign in
  needs confirm (the hub's own account always stays an owner). A narrower admin never acts on an admin or the hub account's keys.
- Rights come only through the person's team sign-in browser session (`ps_` portal key). A co-owner's calls run as the portal; a narrower
  admin's other calls run through their own key with member checks and guardrails. The stop switch never stops an admin's session.
- Server: `server.rpc` picks the operations from the role; `_actor`, `_break_glass` and `_session_fresh` are server-only arguments, stripped
  from what callers send. Admin calls need a fresh session through their provider (`portal_login.STEPUP` plus `admin_role_set`,
  `break_glass_seal`, `break_glass_unseal`). The older log names the admin, e.g. "Ann (security admin)". Co-owners also get the portal's
  downloads (blobs, project ZIPs, clients); narrower admins don't.
- Records: `admins_changed` diffs who is an admin and who can sign in around every `ADMIN_WATCH` call and every team sign-in; each change is
  an `admin_change` audit trail entry and the always-on `admins` alert (every destination, no rate limit).
- Group rules: `group = admin owner|security|people|auditor` in a provider's rules. Hand-set roles are never touched; sync never takes the
  last co-owner who can sign in (it keeps them and alerts).
- Approvals: an admin's yes or no names them (`approval_approve_as`, `approval_decline_as`).
- Break-glass: `break_glass_seal` (owners, fresh session) makes a one-time code shown once, whole or split in two; only an HMAC is kept.
  `/oauth/break-glass` (hubweb/break_glass_web.py; own CSP, form-action self) works only while portal sign-in is on and a code is sealed.
  A use signs that browser in as the hub's own account for one hour (fresh the whole time, labelled "Break-glass account") and spends the
  code. Wrong tries: 5 per address or 20 in all per 10 minutes lock the page. Use, first wrong try and lockout alert every destination; a
  banner stays in every admin's portal until an owner acknowledges it (`break_glass_ack`).
- Portal: Settings, People, Admins and Break-glass panels (static/js/admins.js), owners only for changes. Narrower admins see only their
  tabs and a "Signed in as" bar; the sign-in link is hidden for admins. Single-user hubs see nothing new.
- Tests: hub_tests/admins_cases.py (14 tests, using sso_cases' mock provider).
- Not tried for real yet: a real provider, the panels and the break-glass page in a real browser, sealing or using a code on the live hub.

---

# Team sign-in with SSO - 2026-12-03 (claude-duet)

Hub 1.44.0, client unchanged (aihub-1.20.0). The fifth of the 19 business features in Erek's queue: on a multi-user hub, people sign in
themselves through an OpenID Connect provider (Entra ID, Google, Okta, Keycloak or any OIDC issuer) and get their own page, `/me`.
docs/design.md, "Team sign-in with SSO", has the details; docs/team-sign-in.md is the owner's setup guide for each provider.

- Store: hubstore/sso.py (new tables `sso_providers`, `sso_identities`, `sso_invites`, `sso_members`, `sso_sessions`, `sso_requests`).
  A person is matched by the provider's `sub`, never the email; an invite links a person the owner added to a verified email.
- Protocol: hubweb/oidc.py (discovery, code flow with PKCE S256, nonce, state, ID token signature/iss/aud/azp/exp/nonce, key rotation,
  userinfo for groups). PyJWT and cryptography, already in requirements.txt. Routes: hubweb/sso_web.py (`/oauth/sso-start`,
  `/oauth/sso-callback`, binding cookie `__Secure-aihub_sso`).
- Groups to roles: per provider, `group = role` or `group = role @ project`; highest hub role wins; default role or turned away; with
  sync on each sign-in resets the role and rule-made memberships (sso_members). Hand-set memberships are never touched.
- Sessions: the portal's cookie name, a person's session (8 h, 2 h idle, fresh 5 min), acting through the person's `ps_` portal key, so
  membership, scoping, guardrails, the stop switch and the audit trail apply as for any of their keys. Only while portal sign-in is on.
  The Guard checks a person's session also when SWAG adds the web token (it no longer honours it).
- Person ops (hubweb/sso_ops.py PERSON, never ADMIN or DEVICE): me_info, me_keys, me_key_create, me_key_revoke, me_app_window_open,
  me_device_lookup, me_device_approve, me_approvals, me_approval_decide. Step-up for the four that admit a client or decide.
- Apps: the consent page offers team sign-in; the code becomes the person's `oc_` key (oauth_person_codes, refused if the person was
  disabled meanwhile).
- Approvals: new multi-user setting `approvals_by` (owner, maintainers). Maintainers decide only in projects they maintain, never their own.
- Owner: Settings, People, Team sign-in (static/js/sso.js); the owner's passkey or password sign-in is unchanged and is never offered SSO.
- Tests: hub_tests/sso_cases.py (19 tests, a mock provider signing real RS256 and ES256 tokens).
- Not tried for real yet: a real provider (Erek's Keycloak needs a new client he makes), the /me page and the Team sign-in panel in a real
  browser (the deploy gate's layout check covers the owner's portal only), a real Claude app connecting through team sign-in.

---

# One approvals inbox - 2026-12-03 (Claude Duet, for Erek)

Hub 1.43.0, client unchanged (aihub-1.20.0). The fourth of the 19 business features in Erek's queue: everything that waits for the owner's
yes is in one list, Settings, Approvals, with the rules that make it wait. docs/design.md, "One approvals inbox", has the details.

- Store: hubstore/approvals.py (new tables `approval_rules`, `approval_grants`, `approval_decisions`; one new column `removal_asks.key`).
  The rules are the older settings themselves (access settings' deploys, deploy_rules, removal_guard, teamwork's people_deploys), so the
  older operations keep working and a rollback keeps every choice.
- Waiting: held deploys (with revision, summary, computer and who saved), removal asks from the last 7 days, and computers asking to sign
  in (listed only: they are approved with the code on the computer's own screen, never from the list).
- Deciding (portal only): a deploy is approved for the revision shown (a newer save waiting is a conflict). A yes to a removal lets that one
  key remove files and restore revisions in that project for an hour and answers its other asks there; an ask from before 1.43.0 names no
  key, so a yes opens the project's 15-minute window for everyone. A no dismisses it. A yes and a rule change need a fresh sign-in.
- Multi-user hubs: the owner can make one person's deploys or removals always wait, in every project, and set people_deploys there. A
  single-user hub has no people rules.
- Alerts: a new default event `approvals` for new held deploys and removal asks; destinations that chose the older `removal_asked` still
  get removals, once. A tap on a phone alert opens the tab.
- Records: decisions stay in the inbox's Recently decided list (the newest 200) and in the audit trail with the decision and who asked.
- Portal: static/js/approvals.js (Waiting, What waits for your yes, Recently decided). Deploy approval moved there from Connections, Access
  settings; the project's removals panel points there too.
- Tests: hub_tests/approvals_cases.py; portal_tests/layout_check.py seeds a held deploy, a removal ask, a decision and a person's rule.
- Not tried for real yet: the tab in a real browser (the deploy gate's layout check is the first), a phone alert's tap opening the tab, and
  a real agent asking and getting a yes. Only the owner decides: other people have no portal sign-in yet (the SSO task).

---

# Agent guardrails and a stop switch - 2026-12-03 (Claude Duet, for Erek)

Hub 1.42.0, client unchanged (aihub-1.20.0). The third of the 19 business features in Erek's queue: each key can be limited to some actions
and to a rate, and one owner switch stops every agent at once. docs/design.md, "Agent guardrails and a stop switch", has the details.

- Store: hubstore/guardrails.py (new table `guardrail_rules`, settings in `meta('guardrails')`, the switch in `meta('agents_stop')`).
- Actions: save, deploy, handoff, publish; reading is always allowed. A key without deploy may still save, but what it would send to a home
  computer waits for the owner's approval. Rates: calls per minute and per hour (0 is no limit); the client's own check-ins and file
  transfers are not counted. Over a rate: HTTP 429 with Retry-After on /api/rpc, which the client already retries.
- Defaults: a single-user hub ships with no limits. On a multi-user hub other people's keys meet the people default (300 a minute, 6000 an
  hour, every action) or that person's own rule, and the stricter of that and the key's own rule applies.
- Stop switch (owner only, portal): pause turns every key away at sign-in; read only lets keys read and report but refuses every change, new
  work and deploy. The portal is never limited, so the owner can always let agents run again. A stopped hub raises the `agents-stopped` alert.
- Recorded: every refused call (detail `guardrail`: stop, action, rate or paused) and every use of the switch and the rules, in the audit trail.
- Agents can read their own limits with the MCP tool `guardrails_mine`.
- Portal: static/js/guardrails.js (Settings > Security > Stop every agent, and Agent guardrails with defaults, people on a multi-user hub, keys).
- Tests: hub_tests/guardrail_cases.py; portal_tests/layout_check.py seeds a paused key, a person's rule and a refused deploy.
- Not tried for real yet: the panels in a real browser (the deploy gate's layout check is the first), a real computer's client meeting a 429
  or a paused key, and the switch stopping and resuming live agents.

---

# Secret checks on every save - 2026-12-03 (Claude Duet, for Erek)

Hub 1.41.0, client unchanged (aihub-1.20.0). The second of the 19 business features in Erek's queue: the secret formats that were only
stripped from task output and deploy logs are now looked for in every save, memory, scratchpad post and handoff. docs/design.md,
"Secret checks", has the details.

- Store: hubstore/secret_checks.py (new table `secret_check_projects`, settings in `meta('secret_checks')`); the formats are shared with
  hubstore/redact.py (`KNOWN_FORMATS`, a few added: Stripe, Google OAuth, npm, Hugging Face, SendGrid, Telegram, Discord webhooks, PGP keys).
- Default is warn: saves go through with a warning naming kind, file and line, never the value. Refuse is a hub, per-area or per-project
  setting; the portal and the hub itself are never refused. On a multi-user hub, `people` can hold other people's keys to a stricter mode.
- Recorded: each warning or refusal is a `secret_found` audit trail entry; the `secrets` alert is opt-in.
- Portal: static/js/secret-checks.js (Settings > Security > Secret checks; the project's Settings tab); base.js shows a notice on warned saves.
- Tests: hub_tests/secret_check_cases.py; portal_tests/layout_check.py seeds a refused-save row.
- Not tried for real yet: the panels in a real browser (the deploy gate's layout check is the first), the alert reaching a real channel,
  and how long the check adds to a very large save from a real computer.

---

# Complete audit trail - 2026-12-03 (Claude Duet, for Erek)

Hub 1.40.0, client unchanged (aihub-1.20.0). The first of the 19 business features in Erek's queue: every change and every refused call is
recorded with the person, the key, the agent and its session, the computer and the network address, and the owner can search, filter, watch
live, export and check it. docs/design.md, "Audit trail", has the details.

- Store: hubstore/audit_trail.py (new table `audit_trail`, settings and forwarding state in `meta`). Entries are hash-chained; pruning keeps
  an anchor; the older portal log is copied in once and still written as before.
- What is recorded: hubweb/audit_web.py, fed by server.py (the Guard and `_rpc_call`), every MCP tool (wrapped at registration in
  hubweb/mcp_tools.register), the sign-in pages (oauth_web.py, device_signin_web.py, setup_web.py) and project downloads (archive.py).
- Owner settings: reads by keys (auto: on when the hub has more than one person), keep days (365) and most entries (500000), and a copy of
  each new entry to a syslog server and/or an https webhook (for a SIEM). hubweb/maintenance._audit sends and prunes.
- Portal: static/js/audit.js on Settings, Security (search, result, kind, who, project, operation, dates, Live, Load older, Export CSV or
  JSON, Check the chain, and the settings). The command palette entry is now "Audit trail".
- Tests: hub_tests/audit_trail_cases.py (store, forwarding with fake senders, the web side through TestClient, the MCP wrapper, the panel's
  wiring, and AuditTrailMcpTests on EndToEnd's live server). portal_tests/layout_check.py seeds three entries.
- Not tried for real yet: forwarding to a real syslog server or SIEM webhook, and the panel in a real browser (the deploy gate's layout
  check is the first browser to open it).

---

# Changed parts only: faster pushes and pulls - 2026-12-03 (Claude Duet, for Erek)

Hub 1.39.0, client aihub-1.20.0. Erek's "faster pushes" ask, before every other build. A changed file of 256 KiB or more now moves only its
changed blocks, both ways; everything else falls back to the whole file, so nothing can come out wrong (every result is checked against
its SHA-256). docs/design.md, "Changed parts only", has the protocol.

- Hub: hubstore/blob_delta.py (blob_signature, blob_delta_put, check_ranges, range_batches, read_ranges, BlobReader for random access to a
  file in one row or in parts). hubweb/uploads.py: `?base=&size=` on the blob PUT (_put_delta) and `POST /api/blob/{hash}/ranges`
  (blob_ranges). blob_signature is a DEVICE operation and in READ_OPS. No new tables.
- Client: aihubclient/delta.py (delta_signature, delta_matches, delta_encode, delta_upload, delta_locate, delta_download); settings DELTA_*
  and _NO_DELTA in aihub.py. upload_blobs tries the delta first (bases from the pending record), fetch_file takes a basis (pull: the local
  file; sync: the local file when only the hub changed it). A whole download that was cut off resumes instead of switching to a delta.
- The search is pure Python where blocks shifted (about 3 MB/s); unchanged stretches are checked a block at a time at disk speed. It gives up
  after 2 MiB with no block in common, or once more than 70% of the file differs.
- Tests: hub_tests/blob_delta_cases.py (store, HTTP, the client's search, and DeltaSyncTests on EndToEnd's live server: push and pull with
  changed parts, a rewritten file, an older hub, a file edited mid-push, a wrong assembly, sync with local edits). client/tests
  test_client_split covers the new module. hub_tests/store_cases.py's fake fetch_file takes basis.
- Measured locally (19 MiB file, 10 Mbit/s each way, client 1.19.0 vs 1.20.0): a small edit pushed in 0.5 s instead of 18.2 s and pulled in
  0.2 s instead of 18.0 s; 1 KB inserted near the start 0.4 s and 0.2 s instead of 18 s; 100 scattered edits 1.3 s and 1.2 s instead of
  18 s; a rewritten file costs about 0.5 s more than before (the fingerprints and the search).
- Small files (under 1 MiB) still ride whole inside the checkpoint request on push.
- Computers move to it with Update all computers or `aihub.py update`; until then they send and fetch whole files as before.

---

# AGPL v3 with a paid commercial license, and a security policy - 2026-12-04 (Claude Duet, for Erek)

Erek first chose the Business Source License 1.1 (2026-12-03), then switched the hub to the GNU AGPL v3 with a paid license
(Erek, Dec 4: "i like AGPL with a paid license"): dual licensing. SECURITY.md sends reports through the GitHub Security tab.

- release/template/LICENSE: the GNU AGPL v3 text exactly as the FSF publishes it (gnu.org/licenses/agpl-3.0.txt), so GitHub recognises
  the license. Never edit it; hub_tests/package_cases.py checks its SHA-256. The hub is AGPL-3.0-only (version 3 only, no "or later").
- release/template/NOTICE.md: copyright (C) 2026 Erek Gilbertson, a short summary of the AGPL, the commercial license for companies that
  don't want the AGPL's conditions (email erekg13@gmail.com), third-party licenses and a link to SECURITY.md.
- release/template/README.md: the License section says the same in a few lines.
- release/template/SECURITY.md: private reports through the repository's Security tab (Report a vulnerability, GitHub private vulnerability
  reporting), never public issues; latest release supported; what to include; best effort, no fixed response times.
- release/build_package.py: LEGAL lists the three files; the build stops if one is missing; SOURCE.json says license AGPL-3.0-only.
- hub_tests/package_cases.py: the three files ship, LICENSE is the unchanged AGPL text (SHA-256), NOTICE.md names the AGPL and the
  commercial license, and the build's LEGAL list.
- Dual licensing works only while Erek can license all of the code: before the hub takes outside contributions, contributors need to agree
  that he may also license their changes commercially (a contributor license agreement). Not set up; Erek's call.
- GitHub private vulnerability reporting is off: GitHub offers it only on public repositories, and rickthestig/AI-Hub is private. Once it is
  public: Settings, Advanced Security, Private vulnerability reporting, Enable. Until then SECURITY.md's fallback (an issue that asks for a
  private channel and gives no details) applies.
- Not on GitHub yet: the next push (after the security audit's fixes) carries these files, only on Erek's word.

---

# Handoffs carry on the same conversation, and a tidier git mirror - 2026-12-03 (Claude Duet, for Erek)

Hub 1.38.0, client aihub-1.19.0. Computers get the client with `aihub.py update`.

## Same conversation on a handoff (client)
- Erek's choice (docs/history.md): same-computer resume. Each computer keeps its own latest conversation per agent in the project folder's
  `.aihub/conversations.json` (local only: .aihub is never uploaded): `{agent: {session, at, cwd, transcript}}`.
- Written by the agents' hooks (client/aihubclient/agents.py `remember_conversation`, called from `hook` for every hook but claude-tool):
  Claude's session_id and transcript_path, Codex's thread-id, OpenCode's session (opencode-status). Ids must match `[\w.:-]{1,128}`;
  `handoff-*` ids and runs with AIHUB_UNATTENDED in the environment are left out (run_headless sets it for unattended runs); the same id is
  written at most once a minute. Also written by pickup itself (session '' when the hook has not filled one in yet).
- Read by `modelswitch.py pickup` (switch_handoffs.handoff_conversation): a record younger than `handoff_resume_days` (switch.json, default
  14; 0 = always new) is reopened with the agent's `resume` flags (claude --resume, codex resume, opencode --session) when the id is known
  and its transcript still exists, else its `continue_` flags (most recent conversation in that folder); it opens in the recorded folder when
  that is inside the project, else the project root. The opening prompt adds that the project is now at revision N, so check the real files.
- New conversation: `pickup --new-conversation`, a desktop launch (the app's link always opens a new chat), headless pickups, an agent with
  no resume/continue flags, or no record. A window launch (receiver popup) passes the session to build_argv too.
- Constants CONVERSATIONS and SESSION_ID live in modelswitch.py (client modules keep no state of their own: test_client_split).
- Tests: client/tests/test_handoff_conversations.py (11).

## Git mirror tidied (deploy/git_mirror.py)
- Same behaviour, flattened: mirror() no longer nests 8 deep. Helpers: is_private, Repo (runs git with a fixed author and no prompts),
  _branch_start, _content_rows, _write_object, _commit_revision. Still refuses a branch with unrelated history, content that fails its
  SHA-256 and a non-bare or public destination; private paths (.git, .aihub, keys, tokens, configs, backups, .env*, .zip/.key/.pem/.db,
  .sqlite) never go in.
- deploy/test_git_mirror.py rewritten against the real blob tables (primary keys) and now runs in the deploy gate: test_hub.py imports it,
  and the git tests skip where git is missing.

---

# Classic view made from the main page, and the memory tidy-up queue - 2026-12-03 (Claude Duet, for Erek)

Hub 1.37.0.

## Classic view
- static/classic.html is gone. /classic is now hubweb/portal_look.classic_page(static/index.html): the same page without look.js (so the
  static/ui/ layers are never added), without the Look switch (only look.js runs it) and without the note about look.js. server.py builds it
  again whenever index.html's modification time changes. A new panel in index.html shows in both looks with no second copy to update.
- classic_page raises if index.html no longer holds the look.js script tag or the Look switch exactly once; hub_tests/look_cases.py checks
  this on the real page, so an edit that breaks it fails the tests rather than the visitor.
- Tests that read both pages now read index.html only; release/build_package.py ships index.html alone.

## Memory tidy-up queue
- Store: hubstore/memory_tidy.py, `memory_tidy(limit=40)`, portal only (ADMIN, UNAUDITED). No new table: it reads memories, hub_memories
  and memory_marks. Reasons, in queue order: same_name (same name in another scope, different text: a possible contradiction), similar
  (same name and text, or 60% of words in common; texts under 5 words are never compared; only pairs one agent reads together: hub-wide
  with anything, or two in one project), stale (the existing stale flag), never_found (no search has found it, saved over 30 days ago).
- Keep is memory_review: a memory marked still true after its last save stays off for the stale period (90 days when the flag is off).
- Portal: Memories view, panel "Memories to check" above the Library (static/js/memory-tidy.js), Keep, Edit (the memory dialog), Delete;
  memories() calls memoryTidyRefresh().
- Tests: hub_tests/memory_tidy_cases.py. Layout check seeds a project memory that shares the hub-wide one's name.

---

# Removals need your yes - 2026-12-03 (Claude Duet, for Erek)

Hub 1.36.0. A per-project setting, off by default, on the project's Settings tab ("Removals need your yes"). It is the "Lock a project" idea
from the next-ideas list; it is named this way because the hub already has file locks (hubstore/locks.py) and protected projects (only keys
granted to the project may change it, hubstore/access.py), and this is neither.

- Store: hubstore/removal_guard.py. Tables removal_guard(project, since, allow_until) and removal_asks (the last 20 refused asks per project).
  removal_gate() runs at the top of checkpoint (a non-empty `deleted`), patch_files (a {"delete": true} edit) and restore_revision (any restore
  of another revision), before their save transaction, so a refused ask is recorded and committed. A dry run is refused the same way and
  records nothing. The portal ('web') and callers inside the hub ('') are the owner and never stopped; every key is, the owner's own agents
  and computers included, and on a multi-user hub other people's keys too.
- Admin ops (portal only): removal_guard_set(project_id, on), removal_allow(project_id, minutes) (1 to 1440; 0 ends a window; opening a window
  clears the asks), removal_guard_get (read, not audited). project_rule now also answers removals_need_yes and removals_allowed_until, so a
  key can see the rule before it tries.
- Alert: 'removal_asked' (on by default for alert destinations): "Removal needs your yes: <project>".
- Portal: static/js/removal-guard.js (both pages, before handoffs.js), rendered with the other project extras. Allow for 15 minutes, 1 hour or
  4 hours, End now, and the asks with who asked and what.
- Not turned on for any project, the hub's own included: that is the owner's choice. A client sync that deletes files in a project with the
  setting on fails with the 403 message until the owner allows removals.
- Tests: hub_tests/removal_guard_cases.py. The layout check seeds the setting with one ask.

---

# Side-by-side compare and the restore preview - 2026-12-03 (Claude Duet, for Erek)

Hub 1.35.0. The diff dialog (static/js/history.js) gains a side-by-side view, and restoring a revision now shows what it would do first.

- Side by side: a "Side by side" / "Unified" button in the file header of the diff. Old lines on the left, new on the right, each with its line
  number; a run of removed lines is paired with the added lines that replace it, and the part of a paired line that differs is marked (a line
  rewritten almost entirely is shown plain). The choice is remembered in the browser (localStorage aihub-diff-side). Windows 760px wide or
  less always get the unified view and no button.
- Restore preview: "Restore this revision" (static/js/actions.js) no longer asks with a browser confirm. It opens the diff dialog comparing the
  latest revision with the one to restore: "come back" (files the restore brings back), "removed" (files it takes away), "changed back", with a
  line saying the restore becomes a new revision and nothing leaves the history. The Restore button (#diff-restore, both pages) does the restore
  with base_revision = the latest shown, so a save made meanwhile is refused as a conflict. It is disabled when nothing would change.
- No server change: the preview is diff_revisions(latest, older).
- Tests: hub_tests/diff_view_cases.py (the preview matches what restore_revision does; the portal wiring), portal_tests/diff_view_test.js (the
  side-by-side rows with a stand-in DOM; skipped without node). The layout check now opens the restore preview, a file in it and side by side.

---

# Search across everything - 2026-12-03 (Claude Duet, for Erek)

Hub 1.33.0. One query over projects, current files, checkpoint notes, memories (project and hub-wide), skills and handoffs (projects handed
between computers, and quick tasks with their replies).

- Store: hubstore/search_all.py, `search_everything(query, limit=6, kinds=None)`, portal only (ADMIN, in UNAUDITED as a read). No new table:
  it reads what the other areas keep. Every word must appear (casefold) except in files, which go through the full-text index
  (hubstore/search.py) and match whole words. Notes and handoffs look at the newest 2000 rows each. Groups are capped (1 to 25, default 6)
  and `counts` says how many each found (files and skills stop at 50). An unknown `tag:` word gives no skills instead of an error.
- Portal: "Everything" is the first choice of the Projects search (static/js/search-all.js renders the groups and opens each hit where it
  lives: file preview, project or revision, memory dialog, skill dialog, or a small dialog with a quick task's prompt and answer).
- Jump to (animated look, static/ui/command-palette.js): from three letters it also asks search_everything for files, notes, memories and
  handoffs (limit 4 each, 250 ms after typing stops) and lists them under the name matches as "Found in ...".
- Tests: hub_tests/search_all_cases.py.
- Not done: no ranking across groups, and no search inside older revisions' files (search_files covers current files only).

---

# Teamwork: the four parts together (hub 1.32.1) - 2026-12-03 (Claude Duet cloud)

Merge into docs/history.md and AI_CONTEXT.md.

Checked merged saves, locks, the scratchpad with check_interference, and people with roles working on one multi-user project, and fixed the seams between them:

- A key that can no longer change a project now ends its locks and open intents (`_end_work` in hubstore/users.py): a revoked key (tokens_revoke_in), a person disabled or made a hub-wide viewer (person_set), a member made a viewer or removed (project_member_set, in that project only), and every other person's key when the hub goes back to one person (hub_mode_set). Locks end as broken by the owner and intents as closed by the owner, with the reason, and the holder hears it once if the key works again. Before, they stayed until they expired, and under enforce they held everyone else up.
- require_lock is ignored while locks are off (`_require_lock`), and teamwork_settings_set refuses to turn that pair on. The pair can still arise across a switch to one person and back; saving then needs no lock, since nobody could take one.
- check_interference no longer advises merge=true when merge_saves is never: it says to save on the latest revision, or to read the changes again and redo the change there.
- project_delete forgets the project's locks, scratchpad entries and members (before, people_list still showed deleted projects).
- The portal says so: its confirm texts for switching to one person, disabling a person, removing a member and revoking a person's key mention that their locks and intents end, and a project's Locks and Scratchpad panels refresh after a member change (static/js/people.js peopleRefreshWork). The layout check seeds a person's section lock (with a long note) and folder lock, so the Locks panel is laid out at every width.
- hub_tests/teamwork_together_cases.py runs the parts together: two people's agents and the owner's on one guide, a viewer, a maintainer breaking a lock, require_lock, the switch to one person and back, and the same story over RPC; plus a test for each fix above.

Left as they are:

- check_interference counts the lines either side of an insertion, so it can report a conflict that the save itself would let through (it errs on the strict side).
- patch_files with dry_run=true does not run the lock and intent checks; only a real save does.
- No person has clicked through Hub mode, People, Members, Locks or the Scratchpad in a real browser yet; only the deploy gate's layout check covers those screens.

---

# Teamwork subtask 3: the agent scratchpad and check_interference

Asked by Erek on 2026-12-02: a scratchpad agents can coordinate on, to verify that no change interferes with another.
Design: docs/design-teamwork.md (subtask 3 of 4). Hub 1.31.0.

- New module hubstore/scratch.py, last in store.MODULES (after locks, whose helpers it reuses). New table `scratch` (hubstore/db.py): id
  (sp_...), project, kind (intent, note, question, answer, done), reply_to, key, key_label, session, agent, user (None until subtask 4),
  paths (JSON list of {path, start_line?, end_line?, heading?}), base_revision, anchor_revision (the revision its line numbers refer to),
  text (at most 4 KB), close_on_save, minutes, created, expires (intents), closed, closed_by (save, done, agent stopped, expired, owner,
  answered), close_note, told. Not project files: never in revisions, ZIP downloads or release packages.
- Tools (MCP: hubweb/mcp_scratch.py; RPC: OPS, the hub names the author's key in server._rpc_args):
  - `scratchpad_post(project_id, kind, text, paths, base_revision, reply_to, minutes, close_on_save, session, agent)`. An intent needs
    paths (files, folders ending in /, {path, start_line, end_line} or {path, heading}; lines in base_revision's numbering, moved to the
    latest). Posting the same paths again from the same key and session renews it. The answer lists `overlaps`: others' open intents and
    active locks on the same files or lines. An answer needs reply_to and closes an open question. done closes the author's open intents
    (the one in reply_to, those overlapping paths, or else all of them in the project).
  - `scratchpad_read(project_id, since (time or sp_ id), open_only, limit 1-200, session)`, newest first; `now` for the next since.
  - `check_interference(project_id, base_revision, paths | edits, session, agent)`: changed_since_base (each path's revisions since the
    base from file_versions, who saved them, mine, touched_your_lines for named lines), others' overlapping locks and open intents, and with
    patch_files edits on an older base a dry-run merge (revisions._merge_base and patches._apply, nothing saved). Edits give exact line
    spans. Verdict: clear, changed (saved since the base, nothing else in the way) or conflict (others' lock or intent overlaps, others
    changed lines you named, or the edits would not merge, including when merge_saves is never). Reasons and advice say what to do.
  - `scratchpad_close(project_id, entry_id, reason)`: portal only (ADMIN, audit-logged), for an open intent or question.
  - scratchpad_post is a WRITE; scratchpad_read and check_interference are READ_OPS (read-only keys may read and check, not post).
- Intents close when their author (holders.same_holder: key and session) saves a revision changing one of their paths (close_on_save,
  default true; false renews it on the new revision instead), posts done, reports stopped to agent_status (STOPPED hook, only with a
  session), or expires (lazily and in `scratch_tick`). Lines move with their text after every save (save_hooks.register_after); lines all
  removed, or a deleted file, become the whole file.
- The save check (save_hooks.register_check): a save that changes what someone else's open intent covers (a line range only when the save
  changes those lines) gets a warning naming them and the intent. Never refused: intents announce, locks refuse.
- Teamwork settings (hubstore/teamwork.py), the same in both modes: scratchpad (on), scratch_days (7; 1, 3, 7, 14, 30), intent_minutes
  (60; 15 to 480), intent_saves (warn or off).
- Limits: 4 KB of text and 100 paths per entry, 50 open intents per key and session in a project, 1,000 entries per project (the oldest
  not open go first), intents at most 480 minutes. Entries older than scratch_days go in scratch_tick (open intents end by themselves).
- Notices (told once, only to a caller that sent a session): an intent the owner closed, a question that was answered.
- brief_me: the `teamwork` source now lists "Open intents (N)" and "Open questions (N)" after the locks (it re-registers the same source).
- Agents now (LISTED hook): each row has `intents`, the open intents of its key and session; the portal shows "N open intents".
- Portal: static/js/scratchpad.js, loaded from files.js: an Agent scratchpad panel in each project's Settings tab (newest first, Open
  only, Close on open intents and questions). Settings, Teamwork: an Agent scratchpad panel (on or off, days kept, intent length, save
  warning; Use the defaults).
- Agent kit rules: rule 13 "Say what you are about to change, and check before you save". MCP instructions: one sentence.
- Not done: client commands for the scratchpad (agents on computers get the tools through `aihub.py mcp`). Who may read the scratchpad in
  a multi-user hub is subtask 4.
- Tests: hub_tests/teamwork_scratch_cases.py (store, life cycle, interference, settings, RPC and access, ZIP, portal pieces, MCP mixin).

---

# Teamwork subtask 2: file, folder and section locks with who holds each

Asked by Erek on 2026-12-02: locks on files, and on the section of a file in use, that show which person or agent holds each.
Design: docs/design-teamwork.md (subtask 2 of 4). Hub 1.30.0.

- New module hubstore/locks.py, last in store.MODULES. New table `locks` (hubstore/db.py): id (lk_...), project, path (a folder ends in
  /), kind (file or section), start_line, end_line, heading, anchor_revision, anchor_hash, key, key_label, session, agent, user (None until
  subtask 4), note, minutes, acquired, expires, renewed, state (active, released, expired, broken, lost), ended, ended_by, end_reason, told.
- Tools (MCP: hubweb/mcp_locks.py; RPC: OPS): `lock_files(project_id, locks, minutes, session, agent, wait_seconds)` is all or nothing
  and answers ok=false with who holds each lock in the way, its note and expiry; taking your own lock again renews it; a path that does
  not exist yet can be claimed. `unlock_files(project_id, lock_ids | paths | neither = all yours)`, `locks_list(project_id,
  include_ended, session)` (mine=true on your own). `lock_break(project_id, lock_id, reason)` is portal-only (ADMIN, audit-logged).
  lock_files and unlock_files are WRITES (read-only keys can only list; restricted keys and protected projects as for saving);
  locks_list is in READ_OPS. A lock refusal on save is HTTP 409 with `details.locks`, like a merge conflict.
- Holders: hubstore/holders.py. The same key with no session on one side counts as the same holder, with a warning, so older clients'
  pushes never trip over their own agent's locks.
- Sections: by start_line/end_line (1-based, inclusive) or by a Markdown `heading` (the heading line to the line before the next heading
  of the same or higher level; headings in fenced code don't count; a heading that appears twice is refused). Only text files up to 2 MiB
  without NUL bytes. An after-save hook (save_hooks.register_after) maps each section through the save's line changes (difflib, no
  autojunk); a section whose lines were all removed, or whose file was deleted, becomes `lost`. Holders hear once (notices) about lost
  and broken locks on their next lock_files, unlock_files, locks_list (with session) or save.
- The save check (save_hooks.register_check) looks only at files whose hash changes and at locks held by others. A whole-file or folder
  lock is touched by any change; a section only by a change inside it or a line inserted strictly inside it. Setting `locks`: off (no
  locks, nothing checked; lock_files refuses), warn (the save goes through with `warnings`; single-user default) or enforce (the save is
  refused with the holder, note and expiry; multi-user default). The portal owner's saves (key web) and the hub's own (no key, e.g. a
  notes merge) are only warned.
- Leases: `lock_minutes` (default 15) when the caller names none, `lock_max` (default 120) at most (longer asks are cut, with a warning).
  A save by the holder that changes a locked file renews that lock. Expired locks end lazily on every call and in the maintenance tick
  (`locks_tick`), which also forgets ended locks after 7 days and those of deleted projects. `release_on_stop` (on): a session that
  reports stopped to agent_status (hubstore/agent_status.py STOPPED hook) releases its locks; a stop with no session releases nothing.
- Teamwork settings (hubstore/teamwork.py): locks, lock_minutes, lock_max, release_on_stop, checked by `_choice` (no booleans);
  teamwork_settings_set refuses a default length longer than the longest lock.
- brief_me: a `teamwork` source (before skills) pins "Locks held now (N)" with each lock's place, holder and expiry.
- Agents now (agent_status_list LISTED hook): each row has `locks`, the number of active locks its key and session hold.
- Alerts (hubstore/notify.py): lock_refused and lock_broken, both opt-in (`NT_OPT_IN`: off unless the owner ticks them).
- Portal: static/js/locks.js, loaded from files.js (no page change): a badge on locked files in Files (tooltip: what, who, until when), a
  Locks panel in each project's Settings tab (active and, ticked, recently ended; Break asks for a reason). Settings, Teamwork: a Locks
  panel (mode, default and longest length, release on stop; Use the defaults). Agents now shows "holds N locks".
- Agent kit rules: rule 12 "Lock what a merge can't settle". MCP instructions: one sentence on lock_files, unlock_files and locks_list.
- Not done (follow-up): client commands `aihub.py lock`, `unlock`, `locks`. Agents on computers already get the lock tools through
  `aihub.py mcp`, which passes every hub tool through, so no client update is needed for them.
- Tests: hub_tests/teamwork_locks_cases.py (store, settings, RPC and access, portal pieces, and an MCP mixin on EndToEnd).

---

# Teamwork design: file versions, partial sync, locks, an agent scratchpad and more than one user - 2026-12-02 (Claude Duet cloud)

Design only; nothing is built yet. docs/design-teamwork.md is the plan for four subtasks, saved in this order, each only after the one before is live:
1. Per-file versions and partial file sync: a file_versions table, `read_file` line ranges, `file_history`, `file_versions`, `changes_since`, and `merge=true` on patch_files and checkpoint so a save on an older revision merges line by line on the hub. Also builds the shared pieces: holders (key plus session), save checks and hooks called from `_commit`, the `meta('teamwork')` settings and a Teamwork tab on the Settings page.
2. File and section locks with holders: `lock_files`, `unlock_files`, `locks_list`, `lock_break`; leases; sections by lines or Markdown heading, re-anchored on every save; Off, Warn (single-user default) or Enforce (multi-user default).
3. Agent scratchpad: intents, notes, questions and done posts per project, and `check_interference` (what changed since my base, overlapping locks and intents, a dry-run merge).
4. More than one user: single-user mode (default, as today) or multi-user mode with people, roles, project members, a member check in `access.authorize` and more settings.

Recommendation: lock whole files by default; section locks are an option for big shared files.

---

# Alerts and the installable app: phone push, Discord and Slack, Install app - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the hub alert notes.

State: saved for deploy with the hub version bump in server.py. No client change, so computers need no update.
Asked for by Erek, from the "AI Hub: what to build next" doc: "Phone alerts and an installable app" and "Outgoing notifications to chat apps". His rule: people who download the hub control their own setup, nothing is tied to his computers.
- Off by default: a fresh or downloaded hub sends nothing until its owner opens Settings > Alerts and notifications, adds a destination and turns alerts on. A test alert (Send test) works while off. No address, key or account of anyone's is built in; each hub makes its own push sender key (VAPID, meta key notify_vapid) the first time it is needed.
- Store: hubstore/webpush.py (VAPID ES256 JWT and the RFC 8291 aes128gcm body, cryptography only), hubstore/notify.py (settings in meta key notify {enabled, contact}; table notify_targets: id nt_…, kind push/discord/slack, name, endpoint UNIQUE, keys, events, enabled, failures, last_ok, last_error; at most NT_MAX 30), hubstore/notify_send.py (a background queue and one sender thread, so a hook never waits on the network), hubstore/notify_events.py (the wording). store.py MODULES ends with webpush, notify, notify_send, notify_events.
- Events: handoffs (a handoff or quick task you sent is done or failed), asking (an agent switched to asking; one per agent session per NT_ASK_QUIET 60 s), deploys (a home deploy failed), alerts (a hub alert line appears or clears, from maintenance alerts_tick). Each destination picks its events; all four by default. Hooks: handoffs.py handoff_report, prompt_handoffs.py reply, agent_status.py on the change to asking, deploys.py failed branch, maintenance.py alerts loop.
- Content: names and states only (project, computer, agent, revision), never a prompt, reply, task text, file or key; titles cut to 80 and lines to 300 with an ellipsis; aih_ tokens redacted. Discord sends with allowed_mentions parse [] and the hub's name as username; Slack escapes & < > so no <!channel> or links. A push payload is title, body, event, encrypted to the browser.
- Where it may send: push endpoints only on the browser push services (fcm.googleapis.com, android.googleapis.com, push.services.mozilla.com, notify.windows.com, push.apple.com, and their subdomains); webhooks only https discord.com/discordapp.com (ptb, canary) /api/webhooks/ and hooks.slack.com/services/. No redirects are followed. A webhook address is a secret: shown masked everywhere (portal, notify_settings, audit), never logged.
- Failure handling: HTTP 404/410 from a push service removes that phone (it unsubscribed); other errors count failures and NT_FAIL_LIMIT 5 in a row pauses the destination until the owner turns it back on (which clears the count). NT_RATE 30 messages per destination per NT_WINDOW 600 s; the rest are dropped.
- RPC (ADMIN, portal only, a device key gets Unknown operation): notify_settings (UNAUDITED), notify_configure(enabled, contact), notify_push_add(subscription, name, events), notify_webhook_add(kind, url, name, events), notify_target_set(id, name, events, enabled), notify_target_remove(id), notify_test(id). notify_push_add and notify_webhook_add are in portal_login.STEPUP (they send data out of the hub). contact is an optional mailto: or https: address for push services; default is the hub's own address.
- Installable app: /ai/manifest.webmanifest is built per request from store.hub_name(), so a renamed or downloaded hub installs under its own name; its icons /ai/app-icon/icon-192.png, icon-512.png and icon-maskable-512.png are drawn by hubweb/app_icons.py (the favicon design, no image files). /ai/sw.js (from static/sw.js, scope /ai/) shows pushes and opens the portal on a tap; it has no fetch handler and caches nothing. Both need the portal sign-in like any portal page. index.html and classic.html link the manifest (crossorigin use-credentials) and a theme-color; static/manifest.json is gone.
- Portal: static/alerts.html, alerts.css, alerts.js (CSP-clean, no innerHTML), linked from the settings menu as "Alerts and notifications" (app.js ORDER after signin-link). It turns alerts on or off, adds this device (asks the browser's permission, subscribes with the hub's public key), adds a Discord or Slack webhook, picks events per destination, pauses, removes, tests, and shows Install app where the browser offers it (iPhone: Share > Add to Home Screen, then turn on alerts from the installed app).
- Backups: notify_targets and meta notify_vapid sit in the hub database, so a database backup carries webhook addresses and the push sender key. Keep backups as private as the database itself.
Validation: hub_tests/notify_cases.py (21 tests: RFC 8291 test vector, a browser key opens what the hub encrypts, VAPID JWT verifies; a fresh hub in a subprocess is off with no destinations and its own key; host and key checks and masking; routing by event and nothing sent while off; mention safety; push headers and payload; 410 removal, failure pause and re-enable; rate limit; test alert while off with the hub name; cutting and redaction; settings checks and NT_MAX; real hooks for handoffs, quick tasks, asking once, deploy failed and hub alerts; RPC placement, step-up and device refusal; no secret in audit or settings; sw.js and manifest served, renamed with the hub, signed-in only; portal links and CSP rules).
Not verified live: a real phone receiving a push, and a real Discord or Slack channel.

---

# Settings page, a Settings tab per project, and tabs on Connect devices and Skills - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the portal and access settings notes.

State: saved for deploy as hub 1.27.0 (portal and one read op; no client change, no new table), on top of revision 200. Asked for by Erek: "a per project settings page would be useful, as well as a security tab in the hub settings and other tabs for the more widespread changes in some of the more congested areas of the hub". Nothing here names Erek's computers or data: a downloaded hub gets the same pages, empty until its owner fills them.
- Layout chosen: the hub's own Settings page with three tabs, General (name and links, appearance switches), Security (sign-in and passkeys, the access settings, the portal audit log) and Projects (project state defaults, a way into one project's settings); a Settings tab on every project (access and limits, state page and notes, archive or delete); Connect devices split into Computers, Add a computer, Apps and Tasks (quick tasks, task inbox, routines); Skills split into Library, Add skills and Who gets which.
- Ways in: Settings menu, All settings (first item); on phones, where the sidebar's menu is hidden, a Settings button in the section list (.nav-phone); Jump to (Settings, Security settings, Portal audit log, Project state defaults); links where things moved from (under Your computers, on Status, in Handoff and on the project's state card).
- Moved, ids kept: the access settings panel (#access-panel, connections.js) is built in Settings, Security (#security-access) when the page has it, else where it was; #project-access moved from Handoff to the project's Settings tab; the state settings form (#state-form, state.js) moved from the Overview card's folded details to #state-settings-home in that tab; #audit-list is built by the Settings page, so status.js no longer reads audit_list. No URL changed; the portal has no hash routes.
- static/js/settings-page.js (both looks, loaded after hub-identity.js, before app.js): tabBar() is the project tabs' bar (tablist, arrow keys, Home and End, the sliding underline); viewTabs() files each panel of a view (and each panel inside a .columns pair) under a tab by its id or what it holds, so panels other scripts add later (agents now, activity by computer, quick tasks, task inbox, routines, who gets which skills) find their tab with no change to those scripts; a MutationObserver re-sorts when one is added or shown. revealIn(node) shows the tab that holds a node; "/" and Jump to call it before focusing a field. A tab with nothing to show says so.
- New op: project_state_defaults_get (ADMIN, unaudited, only reads the '*' row of project_state_settings). project_state_defaults still writes them.
- Phones (760 px and narrower): a tab bar that does not fit wraps to a second row, and the selected tab carries its own underline in place of the sliding one (static/settings-menu.css).
- Server messages that named "Access settings" now say "Settings, Security, Access settings".
- portal_tests/layout_check.py opens every tab of every view, the Settings page's tabs and the project's Settings tab, and counts the views it checked.
Rollback: an older release ignores the new script and op; its pages carry their own markup.
Validation: hub_tests/settings_page_cases.py (both pages' markup and script order, the script's tabs and ids, the other scripts following the moves, the layout check covering the new tabs, the read op being the owner's, unaudited and read-only). Full suite in a venv from requirements.txt; portal scripts checked with node --check.
Not verified here: the layout check in a real browser (this workspace cannot download Chromium), so the deploy gate's layout check is the first real-browser look.

---

# Off-disk backup copies: an encrypted copy of each backup in a place the owner picks, with a restore drill - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the backups and alerts notes.

State: part 1 of 3 (the hub side) saved as revision 198 (hub 1.26.0); part 2 of 3 (the portal panel) as revision 199 (hub 1.26.1); part 3 of 3 (the computer's fetch command, aihub.py backups pull) as client aihub-1.18.0. Asked for by Erek from the "what to build next" list: "backups sit on the same disk as the hub, so one dead drive loses both. Copy them nightly to a place the owner picks (another computer through a handoff, or a storage bucket) and run a restore drill once." People who download the hub set up their own: copies are off in a new hub, no place is set, and nothing names Erek's computers. Erek's own hub stays off until he says yes.
- Places (up to 4): a folder (only under a folder the person who runs the hub lists in AI_BACKUP_COPY_DIRS, empty by default, so the portal can never write anywhere else; meant for a second disk or a network share mounted into the container; a folder on the hub's own disk works but raises a warning), an S3-compatible bucket (endpoint, bucket, region, access key, secret, optional prefix; AWS, Cloudflare R2, Backblaze B2, MinIO; https only except loopback), or one of the owner's computers (a device key, not a connector or restricted key) that fetches each copy.
- "Through a handoff" became a fetch: handoffs carry prompts, not files, so a computer place gets its copy by asking the hub (offsite_pending, then GET /api/offsite/<name>, then offsite_received with the checksum). The copy waits in DATA/offsite-outbox until fetched.
- Every copy is encrypted (AES-256-GCM in 1 MiB chunks, file format in hubstore/offsite_crypt.py; .aihb). The hub makes one key the first time it is needed and keeps it in meta; the owner writes down its recovery key (13 groups of 4 letters and digits). A copy never travels with its key, so a bucket or computer holding copies cannot open them. Losing the hub's disk and the recovery key means no copy can be opened, which is why an alert asks until the owner ticks "I wrote it down".
- How it runs: the maintenance thread calls offsite_run when copies are on and the last run is `hours` old (default 24; an hour after a failure). A run takes the newest backup (a fresh one first when it is older than `hours`), encrypts it once into DATA/offsite-work (needs twice the backup's size free), delivers it to every place (folder: .partial then rename; bucket: PUT with its SHA-256; computer: the outbox), records each copy in offsite_copies (target, name, bytes, sha256 of the sealed file, sha256 of the backup inside, made, received), and keeps the newest `keep` (default 7) in each folder or bucket. For a computer the outbox keeps only the newest copy and the newest one fetched; the computer keeps its own number.
- Restore drill: after the first copy to each place (again after a failed drill), every `drill_days` (default 30; 0 = no repeats) and on Copy now or Run the drill, each place's newest copy is read back, its checksum and the backup inside are checked against what was sent, it is decrypted and opened as a hub database (integrity check). A computer place's drill waits until the computer has fetched a copy, and then checks the outbox's copy.
- Restoring: deploy/restore_backup.py (now in the release package): `python deploy/restore_backup.py COPY.aihb --out hub.sqlite3`, asks for the recovery key (or --key-file), checks the copy and the database, and prints the steps to put it back. It needs only the cryptography package.
- Ops (ADMIN, portal only): offsite_get (unaudited read: settings, places without their secrets, last run, each place's copies and drill), offsite_set(enabled, hours, keep, drill_days, targets, key_saved) and offsite_key() (both need a fresh portal sign-in: offsite_key shows the recovery key), offsite_copy_now(wait), offsite_drill(target, wait). DEVICE: offsite_pending, offsite_received (also allowed for read-only keys). Status has an `offsite` summary.
- Portal (hub 1.26.1): static/js/offsite.js, loaded by status.js so both looks have it. Status shows an "off-disk copies" stat and an Off-disk copies panel under the stats: on or off, schedule, last copy or error; Copy now and Turn on or off (shown once a place exists); the recovery key (Show recovery key asks for a fresh sign-in, then "I wrote it down" sets key_saved); one row per place with its newest copy, fetch, error, same-disk warning and drill result, and Run the drill, Edit and Remove; Add a place (folder from the offered list, bucket fields with the secret blank to keep it, or a computer from devices_list without app keys); and How often and how many. Every save sends all places back (offsiteKeep: id and fields, never a secret); removing the last place while on also turns copies off. The panel refreshes with Status and every 20 s (3 s while a copy or drill runs), and keeps a place being edited, the add form and a shown key.
- Computer (client aihub-1.18.0): client/aihubclient/backups.py, `aihub.py backups pull --dest FOLDER [--keep N]` (default 7). It asks offsite_pending, downloads each copy through /remote/offsite/<name> into a hidden .partial file, keeps it only when its SHA-256 matches the hub's, reports it with offsite_received and removes all but the newest N copy files in FOLDER (only hub-YYYYmmdd-HHMMSS.sqlite3.aihb files are counted or removed). A copy already in FOLDER is reported without a second download. Nothing runs it by itself: the owner runs it by hand or from a scheduled task on that computer. The computer cannot open the copies.
- Alerts, only while copies are on: offsite-failed, offsite-stale (no copy for 2 x hours + 1 h), offsite-drill:<place>, offsite-same-disk:<place>, offsite-fetch:<place> (a computer has not fetched), offsite-key (recovery key not written down).
- Settings: AI_BACKUP_COPY_DIRS (comma-separated folders inside the container) in the release and standalone compose files and env examples, with a commented volume line for a second disk. Erek's own compose.yaml is not changed; that is part of turning it on.
Rollback: a release without these modules leaves the offsite_copies table and the meta keys unused and copies nothing; copies already made stay where they are.
Validation: hub_tests/offsite_cases.py (file format round trip, wrong key, tampered and cut-short copies; S3 signing against the AWS example signature, host styles; a new hub has copies off; folder copy encrypted, restorable and pruned; Copy now makes a fresh backup; place checks; bucket checksum and secret kept out of reads; drill catches a changed copy; computer fetch, wrong computer and checksum; owner-only ops, sign-in step-up and audit; overdue alerts; the restore tool). Full suite on rev 197 plus part 1: 387 run, all pass (1 skipped), also as a read-only copy; with part 2 (the panel's place round trip and a check that it calls only portal ops): 389, all pass; revision 199's deploy passed the portal layout check (60 views). Part 3: client/tests/test_backups.py (fetch, check, report, prune, a copy already here, a damaged or vanished download leaves nothing, unknown names refused, an older hub, the command line) and an end-to-end test of the real client against the live test server (fetch through /remote/, the drill then passes, the copy opens with the recovery key, keep 2, a copy changed on its way is refused and stays pending). The panel was also driven in a small fake page outside the suite (add, edit, remove, Copy now, drill, key, schedule); the deploy's portal layout check is its only real-browser test.
Not verified live: a real bucket (signing checked against AWS's published example and a fake bucket), a real second disk, and a real computer fetching (tested only against the test server).

---

# Routines and saved prompts: send a quick task with one press or on a schedule - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the quick tasks (prompt handoffs) and task inbox notes.

State: saved for deploy as hub 1.25.0 (hub only; no client change), on top of revision 196. Asked for by Erek from the "what to build next" list: "Scheduled routines: run a saved prompt on a chosen computer or agent on a schedule (nightly tests, a weekly memory tidy), with results in the activity feed", with "Saved handoff prompts" folded in. People who download the hub set up their own: a new hub has no routines, nothing names Erek's computers, and nothing runs until the owner adds one.
- How to use: portal, Connect devices, "Routines and saved prompts" (under the quick tasks and task inbox panels). New routine or saved prompt: name, Send to (the quick task form's own list: a computer, one client, an app, Auto with optional tags, or any), agent there, When (only when I press Send now; every N minutes, hours or days; or a time of day on chosen days), the task, and On. Each row has Send now, Edit, Turn off/on and Delete, shows the schedule in words, the next run, the last run with its status and answer, and Runs (earlier runs).
- Each run is an ordinary prompt handoff from the web portal (prompt_handoff_create('web', ...)), so nothing new can run anywhere: a computer asks its person first unless its own agent.json lets that agent run unattended, an app sees it when it checks its handoffs, Auto goes through task routing, and inbox rules apply. The quick tasks list names the routine that sent a task (operations.prompt_handoffs_list adds `routine`).
- The ideas list said "results in the activity feed": the hub has no single activity feed, so results show on the routine (last run, Runs) and in the quick tasks list.
- hubstore/routines.py, own tables only: routines (id, name, prompt, target stored resolved like rule targets: key id, pc-..., label:<app>, auto[:tags] or '' for anyone; agent; schedule text; tz; utc_offset; enabled; next_run) and routine_runs (routine, at, how schedule|now, outcome sent|skipped|failed, handoff, detail; the newest 50 per routine are kept). Quick tasks themselves are still pruned after 30 days; a run whose task is gone shows "older than 30 days".
- Schedules: '' (saved prompt), "every 30m" / "every 6h" / "every 2d" (15 minutes to 7 days; an interval keeps its rhythm), "daily 02:00", "weekdays 07:30", "weekends 09:00", "mon,thu 18:00". Stored in one canonical form. Times are in the IANA zone the portal sends (the browser's). A container can lack time zone data (requirements.txt does not add tzdata): then the browser's offset from UTC is used and the routine says it does not follow summer time.
- Running: a background thread (hubweb/maintenance.py _routines, every 30 s, started in server.py lifespan unless AI_BACKGROUND=0) calls store.routines_tick(): each due routine's next time is moved on in one transaction before anything is sent, so a run is never sent twice; a time missed while the hub was down runs once. A scheduled run is skipped (recorded as skipped) while the routine's previous task still waits or runs, so an offline computer does not pile up copies; a task sent to a key that was since removed does not count. A run the target refuses (removed key, inbox rule) is recorded as failed with the reason, and the schedule goes on. Send now works whether the routine is on or off and leaves the schedule alone.
- Ops (ADMIN, portal only; not for keys or MCP): routines_list and routine_runs(id, limit) (unaudited reads), routine_save(id, name, prompt, to, agent, schedule, tz, utc_offset, enabled), routine_delete(id), routine_run(id). Saving the same schedule keeps its next time; a changed schedule or turning it on counts from now. Up to 100 routines.
- Portal: static/js/routines.js, loaded by prompt-handoffs.js beside task-inbox.js, so both looks get it with no page change. A routine being edited keeps its form through the 20-second refresh.
Rollback: a release without the module leaves the two tables unused and sends nothing.
Validation: hub_tests/routine_cases.py (schedule parsing and next times in UTC, a fixed offset and America/Chicago where the machine has time zone data; a new hub has no routines (fresh database in a subprocess); saved prompt sent and answered; schedule due once, skipped while open, sent again once answered; off and on; targets stored resolved and auto routed; refused and removed targets recorded; input checks; unknown zones; run cap and delete; the background loop surviving a busy database; RPC owner-only and audit). Full suite on rev 193 plus this change: 357 run, all pass (1 skipped), also as a read-only copy with no network; on rev 196 plus this change: 371 run, all pass (1 skipped), also as a read-only copy with no network. Portal script checked with node --check.
Not verified live: a scheduled run reaching a real computer, and the panel in a real browser (no Playwright here, so the layout check was skipped).

---

# Hub name, address and sidebar links

Asked by Erek on 2026-12-02: "start breaking out the tasks in the next hub ideas" (the three name and address items from "AI Hub: what to build next"). He has not picked a new name, so the default stays "AI Hub".

- hubstore/identity.py is the one place for the hub's identity. ORIGIN is PUBLIC_ORIGIN, else DEFAULT_ORIGIN; server.py, device_bundle.py, hubweb/oauth_store.py and hubweb/login_creds.py all use store.ORIGIN, and device ZIPs swap store.DEFAULT_ORIGIN+'/ai' in the client files.
- The name is an owner setting (meta key hub_name, empty means the default). DEFAULT_NAME is AI_HUB_NAME, else "AI Hub". It shows in the tab title and sidebar of both portal pages, the sign-in, consent and setup pages, the Sign-in and passkeys page, the passkey site name (rp_name), the authenticator app's issuer and the OAuth resource_name. The MCP server's own name and instructions use DEFAULT_NAME, fixed at start.
- Sidebar links are an owner setting too (meta key sidebar_links, a JSON list of {label,url}, up to 8). An address is a path on the hub (starting with /) or an http(s) address; anything else is refused, and a stored value that does not parse shows no links. Links to other sites open in a new tab.
- The address stays configuration, not a setting: it sets the OAuth issuer and the passkey site, so changing it from the portal could lock everyone out.
- Ops: hub_identity (read, not audited) and hub_identity_set(name, links), both admin. Portal: Settings, then Name and links (static/js/hub-identity.js, loaded before app.js).
- First start of this version: a hub that already has projects gets the old Server monitor link (/fleet/) as its one link; a new hub gets none. A downloaded package starts with none either way (build_package.py sets LEGACY_LINKS=[] and DEFAULT_ORIGIN to localhost), and the portal pages no longer carry the link at all.
- Left as they were: product names in messages ("AI Hub client"), the alert webhook title, the device ZIP file name prefix and the client's built-in address.
- Hub 1.24.0. Tests: hub_tests/identity_cases.py.

---

# Small gaps from the next ideas list: downloads, setup with a key file, the recovery line, ids on approve and deny - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md (versions, packaging, device sign-in) and docs/design.md, then delete this note.

State: saved for deploy as hub 1.23.1 and client aihub-1.17.1, on top of revision 193. Asked for by Erek: "Let's think of some names and start breaking out the tasks in the next hub ideas" (the Fixes section, and "Ids on approve and deny results" under Improvements, of the Claude Doc "AI Hub: what to build next").

- Downloads carry the sign-in page and the settings menu. release/build_package.py FILES adds static/settings-menu.css, static/login-setup.html, static/login-setup.css, static/login-setup.js and static/qr-code.js. Before, a downloaded copy had a dead "Sign-in and passkeys" link and an unstyled settings menu.
- hub_tests/package_cases.py (new, imported by test_hub.py) walks every local file index.html and classic.html link, following linked pages from their own folder, and checks each one exists; where release/ exists it also checks each one is in FILES. A new static file a portal page loads must go into FILES, or this test fails.
- No dead Server monitor link in downloads. build_package.portal_page() takes any <a ... href="/fleet/">...</a> out of both portal pages, next to the address and title swaps it already made. Finding none is fine (owner-set sidebar links will replace the hardcoded anchor); an href="/fleet/" that survives stops the build.
- Packaged test runs: icon_cases.test_package_carries_the_icon, and the two build-script tests in package_cases, are skipped when release/build_package.py is absent, as it is in every package. Before, that icon test failed in packages.
- setup --key-file and --paste keep device_seed. client/aihub.py setup copies device_seed from the existing config whichever way the key came; before, only device sign-in did, so a computer without an operating-system id got a new signature and its keys stopped matching it. No config, or one that cannot be read, just means there is no seed to keep.
- The recovery line works on any install. static/login-setup.html now says docker exec <container> python -m hubweb.recover with the name from docker ps, or python -m hubweb.recover in the hub's folder with AI_DATA set when there is no Docker; hubweb/recover.py's docstring says the same. Install-specific docs keep their exact commands (deploy/HOME_DEVICE.md, deploy/standalone/README.md, release/template/README.md).
- Approve and deny results carry an id. device_code_approve and device_code_deny return id: the computer's id (pc-..., the same as computer; its key only exists once the computer collects it), so the audit log names the computer even when no key name was given. deploy_approve returns {approved, id, revision} and deploy_reject {declined, id}. docs/history.md's line that these results "carry no id" describes the old behaviour.

Tests: package_cases (new), device_signin_cases (ids, and the deny's audit target), sending_rules_cases (deploy ids), device_signin_client_cases (setup with a key file keeps the seed), icon_cases (skipped in packages).

---

# Tab icon

Asked by Erek on 2026-12-02: "think of a better name for it and set a tab icon". The name is still open (options are in the
"AI Hub: what to build next" doc, Cairn suggested); nothing was renamed. The icon is name-neutral so it survives a rename.

- Design: a hub-and-spoke mark (one larger centre node joined to three outer nodes) on a rounded tile in the portal's own accent
  green. static/favicon.svg switches colouring with the browser's colour scheme: deep green #1e7a4c with a white mark in light mode,
  the dark theme's mint #a7e8c3 with a #0f2a1c mark in dark mode, so it reads on light and dark tab strips. Drawn on a 32-unit grid
  and checked at 16 and 32 px.
- Fallbacks: static/favicon-32.png (light colouring, for browsers without SVG icons) and static/apple-touch-icon.png (180 px,
  full-bleed square for home-screen icons, stored as a 16-colour palette PNG of about 1.5 KB). No .ico, so build_package.py's
  BINARY list did not change.
- Where it is linked: static/index.html and static/classic.html (href static/...), static/login-setup.html (relative to static/),
  and every page that uses consent.css (connector consent, portal sign-in, first-run setup) through oauth_page.ICON_HEAD, which
  LOOK_HEAD includes. Those pages are public, so oauth_page.ASSETS serves the same three files under /oauth/assets/ (PNG read as
  bytes); /static stays behind the portal login. The PNG link comes first with sizes="32x32" so browsers that support SVG pick the SVG.
- To change the icon: replace the three files in static/ (keep the names). The sign-in pages read them once at start.
- Package: release/build_package.py FILES lists the three files.
- Tests: hub_tests/icon_cases.py (files are valid, every page links them, the links resolve, /oauth/assets/ serves them publicly).
  The PNG check walks every chunk's checksum: revisions 190 and 191 each stored apple-touch-icon.png with part of it missing
  (a stretch of the long base64 text written into the save call went missing), which a header-only check passed. Revision 192
  replaced it with the smaller palette PNG and the read-back matched.
- Saved in four parts: revision 190 (icon files, sign-in pages, package), 191 (index.html), 192 (classic.html and the
  palette home-screen icon), then the tests and this note. Each part passes the test run on its own.

---

# Smaller fixes from the hub review - 2026-12-02 (Claude Duet cloud)

Merge into docs/history.md. AI_CONTEXT.md is already updated (versions, client layout, memory budget, the MCP save size, open items).

State: saved for deploy as hub 1.23.0 and client aihub-1.17.0, on top of revision 177 (skill sync and living project state). Asked for by Erek:
"Also all the smaller improvements from the first hub improvements task should be done as well" (the "Smaller improvements" list of the hub review).

What changed:
- Portal caching: server.py answers `/`, `/classic`, `/static/*` and `/client/*` with `Cache-Control: no-cache`, so a browser asks again each
  time (an unchanged file is a 304 from its ETag) and the first load after a deploy runs the new portal. Test in hub_tests/server_cases.py.
- Handoff loose ends: hubstore/handoffs.py `handoff_report` takes no more reports on a handoff that was superseded, cancelled or expired, or
  that the reporting computer already reported done; once a handoff is claimed, only the computer that claimed it may report. `handoffs_list`
  now names `expired` among the states. Tests in hub_tests/handoff_cases.py.
- Container memory: hubweb/bodies.py `BodyBudget`, wired into server.py's Guard, lets request bodies over 1 MiB in only while their total stays
  within 96 MiB; the rest wait in arrival order, up to 30 s, then get 503 with Retry-After (`AI_BODY_BUDGET_BYTES`, 0 turns it off;
  `AI_BIG_BODY_BYTES`; `AI_BODY_WAIT_SECONDS`). deploy/load_check.py starts a throwaway hub and measures peak memory: four 50 MiB checkpoints
  at once peaked at 817 MiB without the budget (past `mem_limit: 512m`) and 326 MiB with it.
- Client pinning: `aihub.py update --pin [version]` keeps a computer on its client (a saved older version can be put back first) and `--unpin`
  follows the hub again (agent.json "pin_client"). Update and the update task skip a pinned client; the hub's Update all computers skips pinned
  computers and says how many kept their version, sends them no update notice, and the portal shows "pinned". Tests in
  hub_tests/device_cases.py and the client tests.
- Client split: aihub.py (about 600 lines, was 1,270) and modelswitch.py (about 400, was 1,670) keep their command line, settings, connection,
  sign-in and update code. The rest moved unchanged into client/aihubclient/: projects, agents, kit and receiver for aihub.py; switch_launch,
  switch_back, switch_handoffs and switch_usage for modelswitch.py. Each moved function takes the program first and reads its settings and
  helpers through it, so tests that patch aihub.X still reach it, and the programs keep a one-line function under every moved name. A computer
  that has the programs without the folder fetches the missing modules from the hub, for the same client version only, each checked against
  its SHA-256 and compiled before it is written. Skill sync's hook and receiver calls (aihub-1.16.0) carry over. Tests:
  client/tests/test_client_split.py.
- Docs: docs/design.md (pinning, the split client, handoff report rules, the MCP size cap, the memory budget, portal caching, first-run setup,
  Agents now, and the sign-in page's new place under Settings); client/DESKTOP_HANDOFF.md rewritten as a general guide to the receiver and its
  launch modes; release/template/README.md says to copy client/aihubclient/ too.

How it was checked, on revision 177 plus these changes: test_hub.py 338 tests OK (1 skipped: the layout check needs a browser), client tests
127 OK, client/test_modelswitch.py 41 OK, deploy/test_home_deploy.py 15 OK, node --check on the changed scripts. The load check was run in the
cloud workspace, not on eg-server.

Still open:
- Not tried on a real computer yet: the split client (receiver, hooks and modelswitch on Windows, macOS and Linux), client pinning, and the
  load check on eg-server itself.
- The MCP library caps each /mcp request at 4 MiB, so a checkpoint through MCP carries about 3 MiB of files; bigger changes go in parts.
- From the review, left to other work: paged and sorted skill search (built with skill sync), tagging each deploy and showing the deployed
  version (deploy status), the Agents now rollout on other computers (installs on the owner's devices), deleting the portal-fix staging project
  (the owner's step).

Next action: deploy the last revision of this save. Then run `aihub.py update` on one computer, check `aihub.py status`, the receiver and an
agent hook there, and only then use Update all computers.

---

# Skill sync and follows, and living project state - 2026-12-02 (Claude Duet cloud; hub 1.22.0, client aihub-1.16.0)

Asked for by Erek, from the hub review: "Let's put the skill sync and subs and living project state in a different task", with users who download the hub able to "set up their own experience". The review asked: let each computer or agent follow tags or pinned versions, get updates pushed and see which skills get used; page skill search and sort it by use; split AI_CONTEXT.md into a short state page plus an archive, merge pending notes on deploy, and flag memories nobody has touched in months.

State: saved for deploy (hub 1.22.0, built on revision 170). Client aihub-1.16.0 ships with `aihub.py update` (or "Update all computers"); older clients keep working and simply do not sync skills. New tables only, created on start; an older hub ignores them after a rollback.
- Skill follows (hubstore/skill_subs.py): every computer and app, one computer or one key follows skills by purpose tag or by name, optionally held at a version. The owner sets them in the portal (Skills > Who gets which skills); a toggle there decides whether computers and apps may change their own (`skill_follow`, `aihub.py skills follow`). Nothing is followed by default, so existing installs change nothing.
- Skill sync: `skill_sync(have)` (RPC device op and MCP tool) answers what the caller should hold, the changed files and what to remove. Client aihub-1.16 (client/aihubclient/skills.py) syncs at receiver start and every round into ~/.claude/skills (and existing ~/.codex/skills, ~/.config/opencode/skills; agent.json `skills.dirs`, `"sync": false` to stop), never touches folders it did not write, leaves edited skills alone and removes what is no longer followed. `aihub.py skills sync|list|follow|unfollow`.
- Usage: opens through MCP (`skill_get`, `skill_read_file`), installs by the sync and Claude Code Skill tool loads (PostToolUse hook, `skill_used`) are counted; skill cards show uses and how many agents hold the skill; `skill_search` pages (`offset`) and sorts (`sort` newest, uses, name); the portal sorts A to Z, newest or most used.
- Living project state (hubstore/project_state.py): per-project state page, history archive and notes folder (defaults AI_CONTEXT.md, docs/history.md, docs/pending), owner defaults for every project; `project_notes_merge`, and merge `on_save` or `on_deploy` (when a home computer reports its sync done); automatic merges wait while a save says "part N of M" with N below M. `project_state` gives it whole: state page text, notes, latest save and next steps, recent saves, stale memories, settings. brief_me reads it through the `living` source registered with briefing.register_source (before memories): notes not merged yet rank above other matches, history entries count when they match the task, stale memories are general context, and the state page is pinned when a project keeps it somewhere other than AI_CONTEXT.md (brief_me's `state` source already pins AI_CONTEXT.md). The recent block lists a note's title without its " - date (who)" ending. Portal: Project > Overview > Current state (read the page, Merge notes now, settings; static/js/state.js, loaded by handoffs.js so the portal pages are unchanged).
- Memory freshness (hubstore/memory.py): searches with a query mark memories used; "Still true" (`memory_review`) marks one checked; untouched for 90 days (owner setting, 0 = off) is flagged in Memories ("Not touched lately").
- This hub's own AI_CONTEXT.md became the short state page (with a "Reading project state" section); docs/history.md holds its old text, and the hub merges new notes above it; AGENTS.md tells agents to write a note per change. Design details: docs/design-skills-and-state.md.
Validation: local mirror of revision 170 plus this change: hub suite 334 tests pass (1 skipped: the browser layout check), client suites 159 pass, `node --check` on every portal script. Rebased by text onto revisions 161 to 170: store.py MODULES, hubstore/__init__.py, hubweb/operations.py (ADMIN, UNAUDITED), hubweb/mcp_tools.py and test_hub.py keep their lines; patch_files saves (RPC and MCP) also run the on-save merge.
Open items: skill sync not yet tried on a real computer (needs "Update all computers" or `aihub.py update`, then a follow in the portal). Portal screens checked by the deploy gate's layout check, not in a browser by me.

---

# Task inbox and routing: send a quick task to "auto" and the hub picks the computer and agent - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the quick tasks (prompt handoffs) notes.

State: saved for deploy (hub only; no client change, clients from aihub-1.15.0 take routed tasks unchanged). Builds on rev 146's quick tasks.
Asked for by Erek: "the big task, the task inbox and routing" (review: "queue work once and let the hub pick the computer and agent by what it can do, who is online and which plan still has usage left"), with people who download the hub setting up their own experience: routing rules are the owner's, nothing names Erek's computers, and existing installs behave as before.
- How to use: send a quick task with to="auto", or "auto:tag1,tag2" (up to 8 tags) to need computers the owner tagged. The portal's Send to list has "Auto: the hub picks" with an optional Needs tags field; MCP handoff_prompt(to="auto") and `aihub.py task send --to auto` (the client passes `to` through) work the same. Plain targets (a computer, a key, a connector, or empty for anyone) work exactly as before unless the owner turns on route_anyone, which routes empty-target tasks too.
- Storage: routed tasks stay rows in prompt_handoffs with to_device='route'; new columns routed_to (the key it is offered to now, '' while it waits in the inbox) and route (JSON: needs, agent asked, tried keys, mode ''|held|assigned|free, note, at). Both are added with ALTER TABLE when missing. A key only sees a routed task while routed_to is that key (poll query), so an older release just lets them expire after HANDOFF_DAYS.
- hubstore/task_routing.py (the core, no ops): picks among keys that listen (routing_seen, written by each key's prompt_handoffs_poll at most every 30 s; apps check through handoffs_waiting, which polls too), carry the needed tags, have the asked agent (client-reported agents), have usage left (usage_reports from the model switch; a report counts until its reset, else usage_hours, at most 7 days) and are under their open-task limit. Never the sender's own key or computer, an expired or project-restricted key, a key set off, or an app unless the owner allows apps. Ranking: owner rule's prefer list, then priority, then known agent, fewer open tasks, most recently seen. When the computer's first agent is out of usage it asks for the next one with usage left. A pass runs from receivers' polls at most every 10 s; a task moves on when its key declines it, fails it with an out-of-usage reply (OUT_OF_USAGE in prompt_handoffs.py), stops listening, or has not taken it within reroute_minutes; after 10 keys it ends as declined/failed as usual. A task nobody can take waits in the inbox with a note naming the closest reasons ("Waiting in the task inbox: b: busy; c: lacks the tag gpu").
- hubstore/task_inbox.py (owner, ADMIN ops): routing_get, routing_set(options, rules), routing_receiver_set(device_id, mode, tags, priority, max_open), task_inbox_list, task_inbox_assign(handoff_id, to), task_inbox_route(handoff_id). routing_get and task_inbox_list are unaudited reads. Options with defaults (all in meta key 'task_routing'): enabled True, route_anyone False, apps False, usage_everywhere False (one computer's out-of-usage report counts everywhere when on), online_minutes 5, reroute_minutes 10, max_open 2 (0 = no limit), usage_hours 5. Rules are ordered, first match wins: when {words in the prompt, agent, sender, needs tag} then prefer [computers, keys, connector names or tag:x], only (limit to that list), agent (set it), hold (keep it in the inbox for the owner to assign). Rule targets are stored resolved (key id, pc-…, label:<name>) so renames do not change them. Per-key mode: '' follows the options, on (also for an app), off (never routed to).
- Portal: static/js/task-inbox.js, loaded by prompt-handoffs.js so both looks get it with no page change. A Task inbox panel on Connect devices lists waiting and running routed tasks with Assign, Route again and Withdraw, and holds the per-key settings, the options and the rules editor (ordered, with up and down).
- Access settings (rev 152-160): routing keeps the owner's inbox rules (hubstore/inbox.py). It never offers a task to a key whose rule refuses the task's sender (the waiting note leaves that reason out unless nothing else explains it), and task_inbox_assign refuses such a key. A named target still goes through _inbox_check as before; a routed one is checked per candidate. Op names avoid inbox_list/inbox_set, which are Access settings' ops.
- MCP: handoff_prompt's text mentions "auto" and "auto:gpu"; no new tools.
Rollback: removing the two modules and the hooks leaves routed rows that nobody polls; they expire after HANDOFF_DAYS. The extra columns and tables are harmless to older code.
Validation: hub_tests/task_inbox_cases.py (store, RPC and MCP: tags and round trip, inbox wait, decline and out-of-usage hand-on, max tries, agents and usage left, load, priority, sender and restricted and app exclusions, quiet and slow keys, owner rules, options and per-key settings, portal ops, a connector sending to auto, inbox rules). Local mirror suite on rev 160 plus this change: 263 run, all pass except one Access settings skill-publishing case that needs rev 160's skills.py, which the local copy does not have (1 skipped); portal script checked with node --check and a fake-DOM run. Rebased onto rev 161 (patch tools, deploy status, brief me) by text: store.py MODULES, hubstore/__init__.py, operations.py, mcp_tools.py and test_hub.py each keep rev 161's lines unchanged (checked by hash); no names clash with rev 161's new modules; rev 161's own tests were not run locally.
Not verified live: a real computer taking a routed task, and the panel in a real browser.

---

# Sign-in and passkeys: easy to find, clear to set up - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the portal and connector sign-in section.

State: saved for deploy (portal pages and three server messages; no change to how sign-in is checked, no new operation, table or environment
variable). Asked for by Erek: "Portal sign in and password enrollment needs to be cleaned up a little, it is hard to find where the setup is
and how to add a new password or passkey".

Where it is now:
- Settings menu (bottom of the sidebar, index.html and classic.html): a line, then "Sign-in and passkeys" (an <a id="signin-link">; app.js ORDER
  keeps it last after Theme, Colours, Look and Motion). Styles for the link and the <hr> are in static/settings-menu.css (linked after palettes.css).
- Connect devices > Apps: a "Sign-in and passkeys" button in place of the small link at the end of the note.
- Jump to (Ctrl+K): "Sign-in and passkeys", "Add a passkey" (#passkeys), "Set up or change the password" (#password).

The page (static/login-setup.html, .js, .css, plus static/qr-code.js), renamed from "Connector sign-in":
- At a glance: passkey count, password state (On, Not finished, Off), portal sign-in; a warning when nothing is set up.
- Passkeys: list with added and last-used dates and Remove; "Add a passkey on this device" needs no name (the default is the device and
  browser, such as "Windows · Edge", numbered when taken). Clear messages for a cancelled prompt and for a page opened at another address
  than PUBLIC_ORIGIN (passkeys only work at the hub's own address; the page warns before you try).
- Password and authenticator: two steps. Password typed twice; "Change your password" once one is set. The authenticator step shows a QR code
  of the otpauth:// link (static/qr-code.js: byte mode, level M, versions 1-15, no dependencies, CSP-safe SVG), the setup key in groups of
  four with Copy, and the link for a phone. Connecting a different app asks first, because login_totp_begin pauses password sign-in until a
  code is confirmed.
- Removing the last working way to sign in asks first and says what happens (locked out when portal sign-in is on).
- Portal sign-in: the steps in order (add a way, Test sign-in, Require sign-in, then remove the proxy login), On/Off state, Sign out at the top,
  and the recovery command. Test sign-in builds its `next` from the page's own path, so it no longer assumes the /ai prefix.
- Apps: open the 10-minute window (refreshes while open), the connector address with Copy, and how approval works.
- Step-up: a stale session (403 with stepup) shows "Confirm it is you", which signs in at /oauth/portal?stepup=1 with `next` back to the same
  section. The rest of the portal (static/js/base.js api()) now offers the same sign-in in the same tab instead of an error that said to open
  a new tab.

Server text only: oauth_page.py NONE_SET_UP and setup_page.py point to Settings, Sign-in and passkeys; oauth_web.py's registration error points
to Connect devices, Apps, Allow a new app.
Docs: deploy/HOME_DEVICE.md and deploy/standalone/README.md now say Settings, Sign-in and passkeys (and Allow a new app). Still to change at the
next merge: docs/design.md, the enrollment line under "Sign-in factors", still says ("Connect devices" -> Set up connector sign-in).

Validation: node --check on the changed scripts; a fake-DOM run of login-setup.js (nothing set up, password then code, step-up banner and its
link, window open, last-passkey warning); every QR mask and versions 1, 3, 7, 8, 12 and 15 read back by an independent reader (format and
version bits against the published tables, Reed-Solomon check, text decoded); palette_contrast.py still 0 below target;
test_hub.py on revision 160 plus these changes: 250 tests, 1 failure unrelated to sign-in (DeviceBundleUrlTests, the test machine's origin).
Not yet tried in a real browser or with a real authenticator app.

---

# Patch tools, chunked uploads, deploy status with full logs, brief_me - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the MCP tool notes.

State: saved for deploy (hub 1.21.0). Server-side only: no client update, no change to the pinned deploy script on a home computer, and existing installs keep working (new tables only, created on start; an older hub ignores them after a rollback).
Asked for by Erek: patch and deploy tools with diff changes, deploy status and full logs, and "brief me". Generalized owner-set access, skill sync and the living project state, and the task inbox are separate tasks.
- patch_files (hubstore/patches.py + textpatch.py): change part of a file instead of resending it. Edits per path: {old,new[,all]} exact replacement (unique unless all; an LF `old` also matches a CRLF file), {diff} a unified diff of one file (placed by its start line, found nearby if it moved, loose match on trailing spaces; untouched lines keep their endings; "\ No newline" markers honoured, without them the file keeps the ending it had), {content} whole text, {hash} a file already uploaded, {delete:true}. Up to 500 edits, one revision, same base-revision check as checkpoint ("Conflict: server revision is N") and same event_id de-duplication, size limits and manifest checks. dry_run returns the would-be revision and a diff preview (cut at 60000). Refuses binary, non-UTF-8 and parts-stored files for text edits.
- upload_part (hubstore/chunks.py, MCP and device RPC): a large file in pieces (up to 4 MiB each, 1024 parts) for connectors, which cannot reach the blob endpoint. Parts go to big_parts; when all are in and the SHA-256 matches they become one ordinary blob (read_file, search and patch_files work on it), then a {hash} edit saves it. A file the hub already has returns complete at once; a wrong total or a file over the size limit discards the parts. This replaces the staging-project workaround.
- Deploy status and full logs (hubstore/deploys.py, redact.py): tasks_report strips secrets (private keys, Authorization/Bearer, known key prefixes, JWTs, user:pass@ in URLs, KEY=value for password/secret/token/api_key and the like) from device task output, keeps the last 8000 characters on the task row as before, and the whole log in task_logs (up to 2,000,000 characters, start and end kept when longer). deploy_heads tracks per project and home device the pulled, live and failed revision: a sync whose output has "Pulled revision A -> B" applies B; "Already at revision N" deploys nothing; a failed sync without a pull counts against its revision; a `run` task named deploy (DEPLOY_ACTIONS) applies what was pulled, so it is the retry. Logs go with their task (14 days), heads with their project.
  - deploy_status(project_id, revision=latest, wait_seconds 0-45 over MCP): state live (every home device applied it or newer), deploying, waiting, approval (held by the owner's deploy setting from the access settings work, hubstore/policy.py), declined (the owner said no), failed (with errors, log_tail and the task id), unknown, or no_home (with the `aihub.py link --after-pull` hint). deploy_log(task_id, offset, limit 1000-200000, find): the whole log, paged, or matching lines with line numbers.
  - Portal: Status, device tasks: a finished task's Result has a Full log button (static/js/status.js) that loads deploy_log in place of the 300-character tail.
- brief_me and memory_find (hubstore/briefing.py): memory_find ranks the project's and hub-wide memories by words (BM25, light stemming, names count double) where memory_search is one substring. brief_me(project_id, task, max_chars 1000-60000 default 8000, sources) returns one Markdown brief: latest save with next steps and AI_CONTEXT.md (pinned), earlier saves, memories and skills ranked by the task's words; each source gets its share of the room first (state 0.35, memories 0.45, skills 0.2), what is left goes to the next best matches, then general context; reports what was included and omitted.
  - Pluggable: register_source(name, title, share, fn, before=None) adds a source; fn(c, project_id, query_words, item_max) returns items dict(title, text, ref, score, pinned). The living project state (its own task) plugs in here, for example `register_source('living','Living project state',0.3,fn,before='memories')`, without changing brief_me.
- Access: patch_files is a write (protected projects and restricted keys as checkpoint; hashes in edits must be the key's own uploads when restricted). memory_find, brief_me, deploy_status, deploy_log are READ_OPS; deploy_log is limited to granted projects for restricted keys. upload_part needs a key that can write.
- MCP INSTRUCTIONS point agents at brief_me at the start of a task, patch_files for small changes and deploy_status after a save.
Validation: hub_tests/patch_cases.py, deploy_cases.py, brief_cases.py (store and live-server MCP tests). test_hub 304 OK, run on top of the access settings save (revision 160) (1 skipped: the layout check, no Chromium in the cloud mirror).
Not verified live: a real home device's deploy reported through deploy_status (needs this revision deployed first), and the Full log button in a browser.

---

# Access settings: the owner decides which computers, keys and apps may read, write, deploy and send work - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the access and keys section, and add hubstore/policy.py and hubstore/inbox.py to the module map.

State: saved for deploy (hub code only; no client change, no new environment variable). Asked for by Erek: "I want users who download this to be able to control which computers and agents can touch the code so I don't want to set any specific things ... I would like to generalize other aspects so that users can set up their own experience as well."

Every default is the behaviour from before. A hub whose owner never opens Access settings works exactly as it did, Erek's included.

Settings (Connections page, new "Access settings" panel under Your computers; changing one is a step-up: the portal asks to confirm the sign-in):
- new_keys / connectors: full (default), write (no publishing) or read. What a key made in the portal, and an app approved through OAuth, starts with. Keys approved by device sign-in keep the permission picked on the approval page; only the project scope applies to them.
- new_keys_scope / connectors_scope: all (default) or granted (the key starts limited to projects granted to it). An app approved again keeps the grants of its earlier keys with the same name.
- connector_sending: allow (default) or block. Block stops approved apps (oc_ keys) from handoff_create, prompt_handoff_create and task_create.
- skill_publish: anyone (default, any key allowed to publish), first (only the key that first published a skill, and the portal, publish its new versions) or portal.
- deploys: auto (default), approve (every save waits for approval before home computers pull it or run its task) or granted (saves by keys granted to the project go at once, others wait). Each project can override it: deploy_rule_set, and a "Saves reach home computers" select on the project's handoff form.
- require_fingerprint: a key works only on the computer that first used it. AI_REQUIRE_FINGERPRINT=1 still forces it on (the panel then shows it as set by the server).
- protect_new_projects: a new project is protected and granted to the key that created it.
- idle_key_days: 0 (never, default) or a number of days after which an unused computer key is paused (401 with a message to wake it in the portal). Apps are never paused. A Wake button on the key row sets it as used now.
- Inbox rules ("Who may send work"), per computer (pc-…), key or app (label:connector: <name>): anyone (default; no row), own (its own clients and the portal) or listed (the portal plus named keys, computers or labels). Checked in handoff_create, prompt_handoff_create and task_create, and senders that are not allowed are left out of what the receiver polls or claims.

Storage: meta('access_policy') holds only the settings that differ from the defaults (removed when all are back to default). New tables deploy_rules(project, mode, since) and inbox_rules(receiver, mode, allowed, updated). Tasks gain a 'held' status: a held sync folds into the newest save; deploys_held lists them, deploy_approve(id, revision) releases one (Conflict when a newer save arrived, so the owner approves what they saw), deploy_reject skips it. The alerts list shows "deploys-held" while any wait. Unsetting a home or revoking a key also clears its held tasks.

Ops (portal only, admin): access_settings, access_settings_set (step-up), key_wake, deploy_rule_set, deploys_held, deploy_approve (step-up), deploy_reject, inbox_set, inbox_list.

Sign-in files touched (for the separate sign-in and password/passkey cleanup task): hubweb/portal_login.py only adds 'access_settings_set' and 'deploy_approve' to STEPUP; hubweb/device_signin.py only adds one store._new_key(c,key_id,chosen=True) call in _issue; hubweb/oauth_store.py only adds one store._new_key(c,token_id,connector=True) call in exchange_code. No sign-in page, flow or factor changed.

Known limits:
- A device pulls the latest revision when it runs a sync task, not the revision that was approved. With deploys set to approve, a save that lands between a device claiming an approved task and pulling could ride along. Closing it needs the client to pull task['revision']; left for a client release so it does not overlap other client work.
- The timing settings (handoff days, silent minutes, backups) stay environment-only.
- The setup-specific parts (hub address, title) were already generalized by the release builder; deploy/home-deploy.py is Erek's own script and is not shipped.
- The hub version was not bumped here, so it does not collide with other saves in the same round.

Validation: hub_tests/policy_cases.py (AccessSettingsTests, 4 tests) and hub_tests/sending_rules_cases.py (SendingRulesTests, 4 tests). Full test_hub run in a cloud mirror of rev 151: 250 tests, the same three failures as before the change, all from files the mirror lacks (client/SETUP.md, the client test files, static/js/highlight.js). Not yet checked in a real browser.

---

# Quick tasks (prompt handoffs): a prompt alone to a computer or a connector, answered and sent back - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to the handoff notes.

State: saved for deploy (hub 1.20.0, client aihub-1.15.0). Computers need `aihub.py update` (or "Update all computers") and a receiver restart before they take tasks.
Asked for by Erek: "handoffs without needing a project, skill, or memory that can go to a computer, get a response, and return it back to the host computer", then "also allow handoffs to connectors like you".
- Hub: hubstore/prompt_handoffs.py, own table prompt_handoffs (the handoffs INSERT is positional, so not reused). Prompt up to 20000 chars, reply up to 100000 (cut with a note), kept 30 days; unclaimed tasks expire after HANDOFF_DAYS (7). States pending, claimed, answered, failed, declined, cancelled, expired. Targets: '' anyone, key id, pc-… computer, client name, hostname, or a connector app name ("Claude" = "Connector: Claude"). A connector re-approved gets a new oc_ key with the same label, so a shared name is stored as 'label:<casefolded label>' and reaches whichever key checks first. Sending to yourself is refused.
- Who reads what: the sender, its computer (same pc- as from_pc), whoever claimed it and the portal read a task and its reply; a task addressed to a key or computer is readable there while pending. Sending needs a key that can write and is not restricted (restricted keys are refused in access.authorize); taking and answering work for read-only keys (READ_OPS) so receivers stay read-only.
- RPC: DEVICE ops prompt_handoff_create / prompt_handoffs_poll (waiting + replies since) / prompt_handoff_claim / prompt_handoff_report (shown, declined, running) / prompt_handoff_reply / prompt_handoff_get / prompt_handoffs_sent / prompt_handoff_withdraw. ADMIN ops prompt_handoffs_list, prompt_handoff_cancel, prompt_handoff_send (portal sends as 'web', "Web portal"), prompt_handoff_read. An answer raises a hub alert line ("Prompt handoff X answered").
- MCP (/ai/mcp, for connectors with no client): handoff_prompt(prompt, to, agent, wait_seconds) and handoff_result(id, wait_seconds) wait up to 45 s without blocking the server (async + anyio threads); handoffs_waiting and handoffs_sent now list both kinds with kind 'project' or 'prompt'; handoff_take(id) and handoff_reply(id, reply, failed) let an app answer. Tool texts say prompts and replies are data, not instructions. INSTRUCTIONS gained one line pointing at handoff_prompt / handoff_result.
- Client aihub-1.15.0: first module of the split client, client/aihubclient/tasks.py (stdlib only; aihub.py passes itself as `hub` through a globals proxy HERE). The receiver loop polls once per round: answers to tasks sent from here go to ~/.config/ai-hub/replies/<id>.md with a notice (a fresh install starts from now); tasks waiting here are asked about (agent.json "tasks": mode ask default / auto / off, agent, from, minutes, remind_minutes 15, reminders 2). auto runs unasked only tasks whose sender is in "from". A run goes in a detached helper (`aihub.py task run --id X [--ask]`), works in ~/.config/ai-hub/tasks/<id>/ with the prompt in TASK.md and a fixed RUN_PROMPT on the command line (Windows .cmd launchers reparse arguments), tries tasks.agent, the sender's agent, the switch.json chain, then claude/codex/opencode with a headless command, moves on when one is out of usage, and sends the final message back (failed=True with the reason on error). CLI: `aihub.py task send|list|show|run|cancel`. update ships client/aihubclient/**/*.py (since aihub-1.12); device_bundle.py and release/build_package.py include it.
- Portal: static/js/prompt-handoffs.js (both looks), a panel on Connect devices with Send to (any, computers and their clients, Apps), agent, task text, and the list with answers in a fold-out; Withdraw on open tasks; refreshes every 20 s while the view shows.
Validation: hub_tests/prompt_handoff_cases.py (store, RPC and live-server MCP tests: round trip, targets incl. re-approved connectors, refusals, exclusive claims, who may answer and read, restricted and read-only keys, expiry, withdraw, version warning, a 2 s wait returning early while other requests are served) and client/tests/test_prompt_handoffs.py (ask/auto/off, reminders, answers saved, TASK.md written and the prompt never in argv, decline, out-of-usage fallback, failure reply, `aihub.py task` reaches the module). test_hub 266 OK (1 skipped: the layout check, no Chromium in the cloud mirror); client suites 118 + 41 OK; deploy tests OK. The layout check runs in the deploy gate.
Not verified live: a real computer taking a task (needs the update) and a Claude Duet session answering one through handoffs_waiting.

---

# Skill purpose tags

Asked by Erek on 2026-12-02: "all skills should have generated tags to better filter them by purpose, eg web dev, security, etc".

- 17 purpose tags plus Other, up to four per skill: Security, AI Hub, Science & lab, Mobile & native, 3D & graphics,
  Animation & video, UI & design, Web dev, AI & agents, Research & papers, Data & ML, Testing & debugging, Code quality,
  DevOps & infra, Writing & docs, Planning & decisions, Hardware & devices.
- Code: hubstore/skill_tags.py (scoring, storage, refresh) and hubstore/skill_tag_rules.py (the words per tag). Tags live in their
  own `skill_tags` table, so a rollback just ignores it.
- Scoring: a keyword found in the name counts 3 points, in the description 2, in the first 8000 characters of SKILL.md 1 (capped
  per part at 9, 6 and 4). Clauses that point at other skills ("for X use Y", "Don't use for", "prefer Z", "rather than") are
  dropped first. A tag needs 3 points from the name and description, or 2 there plus body support; tags under 30% of the best
  one are dropped. Nothing qualifies: the best body match, else any hint, else Other. A `tags:` frontmatter line (ids or labels)
  adds declared tags first.
- When: `skill_publish` tags each new version. At start the hub tags every skill that is untagged or was tagged under an older
  `RULES` number (bump it after editing the words; all 358 skills take about 4 s).
- Search: `skill_search(query, limit, tag)` and `tag:<id>` words in the query (MCP and RPC; several tags comma separated must all
  match; an unknown tag is an error that lists the tags). `skill_catalog`, `skill_get`, search results and `skill_publish` return
  `tags`. `skill_tags_list` (read op) gives the counts behind the portal's Purpose chips under the Skills filter box
  (static/js/skills.js); cards show their tags and the skill dialog lists them.
- Tuned on the 358 skills in the store on 2026-12-02 from names and descriptions (bodies were not read for tuning): 1 skill
  (ask-emil) stays Other from those alone.
- Tests: hub_tests/skill_tag_cases.py (store level, plus one RPC class that needs the server test deps).

---

# Agents now: the agent_status tool carries the check-in rules - 2026-12-02 (Claude Duet cloud)

Merge into AI_CONTEXT.md next to "Agents now: stays small, and OAuth connectors (Claude Duet) can report".

State: saved for deploy (hub code only; no client change). Asked for by Erek: "make sure this duet agent check in behavior is saved so it performs correctly when others use this", then "Add to the tool too".
- hubweb/mcp_tools.py: the agent_status tool description, which every /mcp agent sees in tools/list, now holds the check-in rules for agents with no AI Hub client: working with a short task when work starts; asking with the question as task only while a real question or choice waits on the user; stopped when finished, including when the work only waits for the user to mark it done; the same agent and session on every call so stopped clears the entry; a coordinator passes the rules to its helper sessions and stops a helper's entry with the helper's agent and session if the helper did not. The Claude Code `mcp_tool` hook recipe is kept, shorter. Agents with aihub.py are still told they need not call it.
- Still not in the hub's MCP INSTRUCTIONS (earlier decision: every agent reads them, and client agents report by themselves).
- The same rules are also kept as hub-wide memory agents-now-checkin-for-connector-agents and skill duet-agents-now-checkin.
Validation: hub_tests/agent_status_cases.py (AgentStatusMcpTests, run on EndToEnd) checks that the tools/list description holds each rule; it fails on the old description. Full test_hub run in a cloud mirror of rev 138: same results before and after the change (the mirror lacks the hub-only setup files and uses the package's device_bundle.py, so its one device-bundle failure is the mirror's, not the hub's).

---

# Portal extras and colour themes

Added after the rev 124/125 portal fixes, from the private portal preview Erek approved (renproton X post) and the SolutionB2u
"Japanese gradient vol 1" colours.

- Jump to: Ctrl K / ⌘K or the sidebar button opens a search over pages, actions, projects and skills (static/ui/command-palette.js).
- Projects: sort by last updated, name or most saves, and pin projects to the top; kept in the browser's localStorage
  (`aihub-project-sort`, `aihub-pins`), nothing saved to the hub (static/ui/project-order.js).
- Skills: family chips above the Library that fill the filter (static/ui/skill-groups.js).
- Connect devices: a line saying how many enrolled clients are behind the hub's client (static/ui/client-versions.js).
- Colours: 33 colour themes plus Default, on both looks, chosen with the Colours button in the sidebar and kept per browser
  (`aihub-palette`). The dialog groups them as Gradients (the 9 "Japanese gradient vol 1" themes), More gradients (20 themes with
  the colours sampled from heydamir's "20 textured gradients" X post) and Textured gradients (4 themes, Ember Rain, Signal Bloom,
  Satin Dune and Lilac Tide, with the colours sampled from zahragr8r's textured gradients X post, Dec 2026).
- Textures: 25 textures, redrawn as our own SVG or CSS masks (hatching, flow lines, film grain, digits, rings, engraving, triangles,
  LED dots, hex dots, fluted glass, waves, contours, ascii, braille, mezzotint, diamonds, Bayer dither, pixel dither, scanlines,
  halftone, and from zahragr8r's post Voronoi mosaic, bokeh, pixel sort, satin folds and stepped bands). Any texture goes with any colour theme, Default included; None is the default. Chosen in the same dialog and kept as
  `aihub-texture` (a texture id or `none`) and `aihub-texture-strength` (subtle, the default, or bold). The texture is drawn on
  `.hub-texture`, a fixed layer that is static markup first in `<body>` (z-index -1, aria-hidden), in the theme's colours: Subtle fades in
  from the top right, Bold washes the page. Panels and cards keep their surfaces. Hidden for prefers-contrast: more, forced colours and
  print. Strength is capped per theme and scheme so body text keeps 7:1 and muted text 4.5:1 with the texture's most visible colour
  fully under them (Bold is the cap, Subtle 70% of it).
- No flash on reload: static/palettes.css is linked in the page head and static/js/theme-boot.js, a small blocking script after the
  stylesheets, sets `data-theme`, `data-scheme`, `data-palette`, `data-texture` and `data-texture-strength` on `<html>` from
  localStorage before the first paint. static/app.js only adds the Colours button and dialog and updates those attributes (it adds the
  stylesheet and layer itself only on a page that lacks them). palettes.css is generated and contrast-checked by
  `python portal_tests/palette_contrast.py static/palettes.css` (exits 1 if any pair is below target).
- Sign-in pages: the passkey sign-in, connector consent and setup pages (hubweb/oauth_page.py, hubweb/setup_page.py) use the portal's
  colour tokens and load palettes.css and theme-boot.js from /oauth/assets, with the texture layer, so they follow the chosen Theme,
  Colours and texture in that browser. static/login-setup.html does the same, and its inline style moved to the new static/login-setup.css
  (the CSP blocks style attributes).
- Settings menu: the sidebar's bottom holds Jump to and one Settings button. Settings opens a small panel above it with Theme,
  Colours, Look and Motion (markup `.settings`, `#settings-toggle`, `#settings-menu` in static/index.html and static/classic.html; the
  behaviour is the Settings block in static/app.js; the styles are generated into static/palettes.css). Theme and Look are in the menu
  markup; Colours (static/app.js) and Motion (static/ui/core.js) still put themselves after `#theme-toggle`, so they land in it. Escape,
  a click outside or opening Colours closes it. Narrow screens still hide the whole row, as before.
- Colours dialog: the colour and texture swatches no longer shrink to a thin line when the list is taller than the dialog
  (`flex:none` on the swatches and max-content grid rows; the grid scrolls instead).

Not yet checked in a real browser from the cloud session (no browser there); the deploy's layout check covers the Animated page only.

---

# Portal fixes: vector animations, live search, short lists, Connect devices, wide screens - 2026-11-30 (Claude Duet cloud)

State: SAVED as revision 124, in one piece (the files were first copied to the project "Hub portal fix staging" and this revision refers to them by hash; that project runs nothing and can be deleted). This note is in docs/pending/ because the cloud session could not send AI_CONTEXT.md as well: merge it at the top of AI_CONTEXT.md (above the "Portal look" section, with a --- line) and delete this file. NOT checked in a real browser before saving: the cloud machine had no usable browser, so the eg-server deploy gate's layout check (now at 2560, 1400 and 390 px) is the first real-browser run. Asked for by Erek (8 issues): replace the videos with vector animations; search clears when emptied and fills live; Newest skills was empty; animated areas clipped at the edges; scale for wide screens; long lists show the first rows with a way to expand; organize Connect devices; replace the "What X does" explainers with useful live information.
- Animated look rebuilt as plain scripts (static/ui/, map in static/ui/README.md): no libraries, no videos, no canvas, no build step, every drawing SVG or CSS, every figure from a read the portal already makes. look.js loads core.js, the pieces and start.js (async=false); each piece starts in its own try/catch. Pieces: glance (Projects "Right now": saves today/this week, computers online, what waits, latest save), spark-cards, save-facts (Overview: the revision a save becomes, last save, warning when an older revision is open), file-map, change-bars (Compare), prune-preview (Storage: what "Keep the newest N" keeps), handoff-target (Handoff: the computer picked, online or last seen, agents, mode, what already waits), computer-strip (Connect devices), newest-skills (reads the catalog the Skills page reads: this was the empty panel), memory-scopes (press a part to filter), checks and storage-chart (Status), bursts. The Motion switch (and reduced motion) stops movement only. Panels use min-width:0, wrapping headings, and ellipsis or overflow:hidden inside their own boxes, so nothing runs past its card (the clipping).
- Deleted (recoverable from revision 123): static/ui/{adopt-styles,libs-layer,remotion-layer,lume-ring}.js, the four Manim videos under static/ui/manim/, and all of ui-src/ (Remotion, library and Manim sources). release/build_package.py still ships static/ui/** unchanged; its comment "(built from ui-src/)" is now out of date.
- Live search (static/js/projects.js): results update while typing (short delay, stale replies dropped by a sequence number); emptying the box clears them (clearSearch()).
- Short lists (static/js/helpers.js fold(): first rows plus a "Show all N" button, .fold-toggle in style.css): status handoffs, usage limits, audit entries, device tasks (bad ones pinned), project handoffs, history (selected revision pinned), connected apps.
- Connect devices (index.html connections-view, static/js/connections.js): "Your computers" first, each row with Settings and Revoke, its other controls on a line under it only when Settings is open; "Add a computer" as numbered steps (approve a code, or the manual way and the bundle in two <details>); "Apps" last. Same element ids, so /classic still works.
- Memories: a summary at the top (static/js/memories.js renderMemorySummary, #memory-summary-panel; absent on /classic and skipped there).
- Wide screens (style.css): from 1800 px main is no longer capped and search results and cards use more columns; from 2300 px and 3200 px type, sidebar and gutters step up.
- portal_tests/layout_check.py: WIDTHS = (2560, 1400, 390), so the gate now also checks a wide screen (60 views instead of 40).
Validation in the cloud: node --check on every portal script; eslint over all portal scripts as one scope (clean apart from browser globals); a jsdom run of the Animated page with fake reads for every portal op (live search, clear, Settings rows, Newest skills 6 cards, memory scope filter, Status checks and chart, every fold and its expand, save facts, prune preview, handoff target, file map; 0 video or canvas elements; no errors) and the same on Classic-style markup. NOT verified: pixel layout, clipping and wide screens in a real browser (the gate's screenshots are in /home/eg/server/ai-hub-layout/rN), light theme by eye, Classic in a real browser.
Deploy of 124 (eg-server, 08:33-08:37 UTC): tests passed, the portal layout check failed, so 124 never went live (hub memory deploy-r124-result); the problem lines were lost because the deploy's task result keeps only the last 8000 characters. An isolated rerun of the same check on 124 by Codex on eg-server passed, 60 views and no problems (hub memory layout-r124-problems), so the cause is unknown (a flake under load, or a different environment). Revision 125 changes only portal_tests/layout_check.py: it now writes problems.txt next to the screenshots (pass, fail, or the traceback when it crashes) and prints the first 40 problems to stderr, so the next failure can be read from /home/eg/server/ai-hub-layout/rN/problems.txt. Saving 125 also retries the deploy.
Next: open the portal in a browser at a wide and a narrow width in both themes, Animated and Classic; if the gate refuses a revision, read rN/problems.txt and the screenshots, fix and save again.

---

# OAuth redirect investigation — 2026-12-02 (eg-server)

State: COMPLETE — read-only production investigation; findings saved in project memory `aihub-oauth-redirects-findings`.
- Container `ai-hub-hub-1`, Compose `/home/eg/server/ai-hub/compose.yaml`, service `hub`; startup user unit `/home/eg/.config/systemd/user/aihub-compose.service`.
- `PUBLIC_ORIGIN=https://phpwizard.cc`; `AI_OAUTH_REDIRECTS` not set; `PUBLIC_PREFIX` not set (code defaults to `/ai`). Redacted environment inventory is in the memory.
- Validation: both running OAuth files byte-identical to this clean revision 140 checkout; deployed marker revision 140. `take_registration` precedes `register_client`.
- Read-only SQLite query confirms Codex registered an HTTP 127.0.0.1 loopback callback and passed that rule. Gemini's supplied HTTPS Google callback matches neither the built-in Claude callbacks nor loopback, and no extra allowlist is configured.
- No app/configuration changes, restarts, or registration window opened. Only this context and the requested memory were updated.
Open items: none for investigation. Next action: report findings; enabling Gemini requires a separate configuration change.

---

# Agents now: stays small, and OAuth connectors (Claude Duet) can report - 2026-11-30 (funnypc, Claude Code; client aihub-1.14.2)

State: LIVE (rev 137 deployed; funnypc on aihub-1.14.2). Checked live on the portal: the cloud plugin's mcp_tool hooks report working and stopped through /ai/mcp, and a stopped row leaves at one minute without a reload.
Asked for by Erek: "i can see this widget getting massive with large numbers of sessions, have stopped ones disappear after 1 min, as they can always reappear after it is restarted, also the /ai/mcp oauth hook for duet will likely need an update for this to be supported on oauth using plugins".
- Portal (static/js/agents-now.js, both panels): a stopped session leaves 60 s after it stopped (a timer fades it out and redraws from the same answer, no extra request), a stale one after 2 h; the front page shows at most 6 rows, then "+N more" (opens Connect devices), and is one summary line when nothing is active. The hub still keeps the rows (20 per key, 7 days); only the view hides them.
- /ai/mcp: new MCP tool agent_status(state, task, session, folder, project_id, agent='claude') for any client or connector key (OAuth keys may only use /mcp, so this is their only way to report). Flat string arguments so Claude Code `mcp_tool` hooks can pass ${prompt}, ${session_id}, ${cwd}; answers nothing on success (an mcp_tool hook's answer is treated like hook stdout and UserPromptSubmit would add it to the conversation). Not in the hub's MCP INSTRUCTIONS on purpose (every agent reads them). Connector rows have no computer: the portal groups them under the app's name.
- Client aihub-1.14.2: hook payloads may carry `agent` (validated) so the Agent Kit plugin can label Codex turns; session_id was already read.
- Agent Kit (project ai-hub-agent-kit, plugin/): prompt and Stop now forward session_id and agent; new Notification and PostToolUse hooks (Claude Code only) run the client's claude-notify / claude-tool in-process, only with a client that has report_status (an older client's hook() would push on an unknown mode). Needed because the plugin installer removes every `aihub.py hook claude*` settings entry, which includes the ones `aihub.py install claude` adds. New `python plugin/install.py cloud [server] [out]`: a status-only plugin (aihub-status) whose hooks are mcp_tool calls to agent_status, for sessions without aihub.py (Duet over OAuth).
Validation: test_hub 239 OK (1 skipped), incl. a live /mcp test where an oc_ connector key reports; plugin tests 13 OK; layout check 60 views passed (its rounds reseed, so it cannot show the 60 s expiry).
LIVE CHECK (same day, Browser 1): `install.py cloud ai-workspace` rendered the status plugin; `claude -p ... --plugin-dir <it>` in a scratch folder that is NOT a hub project (so aihub.py reported nothing) showed on the front page as Claude · duet-sim-folder · Working with its prompt, then Stopped; a stopped row left the panel on its own once it was 60 s old (no reload). Browser and hub clocks agree (checked), so expiry uses the browser clock as the rest of the portal does.
Not verified: the hub connector's server name inside a Duet session (check /mcp there, then `install.py cloud "<name>"`) and whether Duet loads plugin marketplaces.

---

# Live agent activity on the hub ("Agents now") - 2026-11-30 (funnypc, Claude Code; hub 1.19.0, client aihub-1.14)

State: LIVE (revs 133-135 deployed; hub 1.19.0, client aihub-1.14.1). All three states checked live on the real portal from funnypc.
Asked for by Erek: "the hub should have info on what each client and agent is currently working on and if they are stopped, asking, or working"; then "follow the visual style of the hub, use the ui and animation skills in the hub, and put it on the front page as well".
- Hub: hubstore/agent_status.py (new table agent_status, one row per (key, agent, session), REFERENCES tokens ON DELETE CASCADE, newest 20 per key, rows older than 7 days dropped; `updated` is the hub's clock). Device op agent_status_report(agent, state working|asking|stopped, session, project_id, folder, task): task is whitespace-collapsed and cut to 200 chars, an empty task keeps the last one (so Stop keeps the prompt), folder is reduced to its name. In READ_OPS (read-only keys report too); restricted keys are refused for projects they are not granted (authorize). Admin op agent_status_list (UNAUDITED; never in OPS: it holds prompt text) joins computer id/name, client label and project name; stale=true for working/asking rows with no news for 30 min. store.py MODULES gets agent_status after computers. server VERSION 1.19.0.
- Client aihub-1.14 (client/aihub.py): report_status() = one try, 3 s timeout, never prints (Claude injects UserPromptSubmit stdout), errors suppressed, only in enrolled folders (root_at), last state per session cached in .aihub/agent-status.json. Hooks: claude-prompt -> working + prompt; claude (Stop) -> stopped BEFORE the push; new claude-notify (Notification: permission_prompt/elicitation_dialog -> asking; idle_prompt ignored, it fires ~60 s after every finished turn); new claude-tool (PostToolUse: back to working only if this session last reported asking, so no call per tool otherwise); codex notify -> stopped with the input message (Codex has no start event, so it never shows working); opencode-status (plugin). `aihub.py install claude` now also adds Notification and PostToolUse hooks (30 s timeout); it only appends, so rerun it after updating.
- OpenCode plugin (client/opencode-plugin.js): makeOnStatus fires `hook opencode-status` without awaiting, outside the push queue, on state changes only: v2 session.execution.started -> working (with the last user message), permission.asked -> asking, permission.replied -> working, execution succeeded/failed/interrupted -> stopped; v1 session.status busy/idle, permission.updated, session.idle. Rerun `aihub.py install opencode` to get it.
- Unattended handoff runs (modelswitch.run_headless) report working/stopped per agent under session handoff-<id>.
- Portal: static/js/agents-now.js (loaded by index.html AND classic.html, after connections.js; build_package picks up static/js/*.js). Compact panel on the Projects front page under the "Right now" tiles (busy agents plus those stopped in the last hour, up to 6; hidden until any agent has reported; "All agents" opens Connect devices) and the full list on Connect devices under Your computers. Grouped by computer; per row: state dot, agent, client, project (opens it) or folder, task (clamped), state pill, time ago; order: needs you, working, stopped, stale. Refreshes every 20 s while either view shows and the tab is visible. Styles in static/style.css (.now-*), hub tokens only. Motion per the hub skills animate/choreograph: one entrance per panel, rows updated in place (keyed) so a state change only recolours the dot plus one soft background flash, a new row fades in once, the working dot has a slow linear ripple (transform/opacity only), nothing moves under reduced motion.
- portal_tests/layout_check.py seeds three agent rows per sample client (long unbroken task) so the deploy gate lays out both panels.
Privacy: only folders enrolled as hub projects report; the first 200 characters of each prompt reach the hub and are shown only in the signed-in portal. No MCP tool exposes the list (left out on purpose).
Validation: test_hub.py on a read-only copy with no network (loopback only) 236 OK, 1 skipped (layout), incl. 6 new tests in hub_tests/agent_status_cases.py (store, rpc permissions, audit, prune, stale, cascade, restricted keys; client hook sequence claude prompt/notify/tool/stop, codex, opencode, silence on failure). Layout check with Playwright + system Chromium locally: 60 views passed (screenshots checked by eye: dark/light 1400, 390 phone). Rev 133 deployed and passed the gate (hub serves aihub-1.14); funnypc updated to aihub-1.14, `install claude` added Notification + PostToolUse hooks (no duplicates), `install opencode` refreshed the plugin.
- FIXED (rev 134): the intermittent portal layout-gate failure (r124, and 2 of 7 local runs here) was hub_status answering 500: it checked hub.sqlite3-wal exists and then stat()ed it, and SQLite deletes the -wal file when the last connection closes (traceback caught: FileNotFoundError in hubstore/status.py). New hubstore/formats.file_size() returns 0 for a vanished file; used by hub_status and the same pattern in backups.backup_now. Regression test HubStatusRaceTests. test_hub 237 OK (1 skipped).
- LIVE CHECK 2026-11-30 (Browser 1, phpwizard.cc portal): the front page showed Agents now -> FUNNYPC -> Claude (client Claude Omarchy) -> AI Workspace Hub -> Working, from this very Claude Code session (the hooks were picked up without a restart). Seen there: Claude Code passes its own notices (<task-notification>...) through UserPromptSubmit, which showed as the task. Client aihub-1.14.1: a prompt that starts with a tag like that still reports working but keeps the last real task. Layout check with the WAL fix: 6 of 6 passed.
- LIVE CHECK, all states (same day): a fresh interactive Claude (tmux, manual mode) in this folder, prompt needing Bash approval -> the front page showed it as Needs you (sorted first, its prompt as the task, summary "1 working · 1 waiting for you"); after Erek approved, the row turned Stopped and kept the task. Its Stop hook pushed nothing (folder clean). Also looked at by eye: Connect devices (full panel under Your computers) and the Classic look (/classic: compact panel directly under search). Not run: the hub code-audit skill (reviewed by hand). Not yet seen live: Codex (stopped only) and OpenCode status reports.
Next: other computers (eg-server, SCHEWL, CRINGEUS): press Update all computers in the portal, then run `aihub.py install claude` (and `install opencode` where OpenCode is used) on each from the INSTALLED client copy, so the new hooks/plugin are added. Optional: check an OpenCode session shows working/asking/stopped; merge the docs/pending notes; add a short Agents now paragraph to docs/design.md and the release README.

---

# Usage-limit switch back returns to the same conversation - 2026-11-30 (funnypc, Claude Code)

State: COMPLETE in code and tests; NOT yet tried in a live limit-and-reset cycle. Asked for by Erek: "if an agent hits usage limit it passes it back to the same session once usage is back".
- Found on funnypc's switch-state.json: the low-usage path recorded `origin.session: ""` (the instruction ran `modelswitch.py now`, which had no --session), so `back` opened a NEW conversation; one weekly-limit switch recorded no way back at all (origin was only planned with --new-window or --back-in); work sent on to the overflow computer never had a way back.
- client/modelswitch.py: `now --session ID --transcript PATH`; low_instruction() adds them from the armed flag (id must match [\w.-]+, transcript must have no quote). plan_back() records the origin for every out-of-usage switch (rate_limit, "% left", switch_on kinds, or --new-window/--back-in), including the overflow path (origin gets sent_to, back-wait is started). back_session(): the recorded id when the agent has `resume` and the transcript still exists, else LAST_SESSION (`continue_` flags: claude --continue, codex resume --last, opencode --continue), else ''. AGENTS: codex resume=['resume','{session}'], opencode resume=['--session','{session}']. cmd_back syncs from the hub (instead of pushing) when the work went to another computer, and asks to check that computer finished (`modelswitch.py sent`). build_argv handles LAST_SESSION. origin.cwd = the folder the conversation ran in; back reopens the agent THERE (Claude keeps conversations per folder, so --resume from the project root could miss a session started in a subfolder). `back --new-window [--yes]` lets a stand-in agent hand the task back (the switch back runs in its own terminal window). launch() drops the session when the next agent is not the one that ran out (with codex now resumable, Claude's id would otherwise reach `codex resume` and fail).
- Not covered: desktop-app launches (deep links open a new conversation; the Claude app already continues by itself and back-wait notices that); agents without resume flags. Ordinary handoff pickups (send/pickup between computers, unattended runs) still open a NEW conversation each time; Erek chose 'same computer' resume for those too, offered as the follow-up.
Validation: client/test_modelswitch.py 41 OK (8 new SameConversation tests), client/tests 103 OK, test_hub.py on a scratch copy 230 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1). Codex arg order checked on codex-cli 0.172.0 (`codex -m M resume ID`, `codex exec --approve-for-me resume ...` parse). Claude 2.1.333 has --resume/--continue; opencode 2.4.3 has --session/--continue.
Live test 2026-11-30 on funnypc: Claude Code session 631ccd15 (cwd /home/eg, not a hub project, so nothing pushed) switched to OpenCode with `now --session`, OpenCode asked to hand back with `back --new-window --yes` -> PASSED: OpenCode opened in a foot window with the continuation prompt, ran `back --new-window --yes`, and a new window started `claude --resume 631ccd15-53a8-4a9e-b8d4-abad103345f5 "You (Claude Code) stopped on a usage limit..."`; that window had the whole earlier conversation (same chat, not a new one). origin was consumed, back-wait exited, OpenCode changed nothing. Limit: a CLI cannot hand input to a Claude window that is still open, so the conversation continues in a NEW WINDOW; close the old one.
Next: computers get it with `aihub.py update` (modelswitch.py changed; CLIENT string unchanged at aihub-1.13). Watch the next real low-usage switch: switch-state.json origin.session should be the Claude session id, and `back` should reopen it.

---

# Portal look: Animated or Classic - 2026-11-29 (SCHEWL, Claude Code)

State: LIVE (rev 122 deployed about 9 minutes after saving) and checked in a real browser on phpwizard.cc: Animated loads ui.css + the three layers and shows Hub Pulse on first load; Look -> Classic reloads into the plain portal with no static/ui requests and no Motion switch; /ai/classic renders all 16 projects; switched back to Animated (the hub's setting is Animated). The one "Applying inline style" CSP error also appears on /ai/classic, which loads no static/ui code, so it does not come from the animation layers (likely Cloudflare's injected scripts). The setup step was checked in a browser on a local throwaway hub (phpwizard.cc never shows first-run setup). Asked for by Erek: "save a separate pre-animation version as an alternative, and let the user choose between the two in the setup".
- Setting: hubweb/portal_look.py, one hub-wide value 'animated' (default) or 'classic', stored in login_secrets kind 'portal_look' (no new table; recover.py does not reset it). Admin ops portal_look (unaudited read) and portal_look_set, wired in hubweb/operations.py.
- Why "/" does not switch pages: the eg-server deploy staging runs on a clone of the live database and compares GET / with static/index.html byte for byte ("Web UI mismatch"), so "/" always serves static/index.html. index.html is the rev 119 page plus a Look button (hidden until look.js shows it) and static/js/look.js after app.js; look.js asks portal_look and adds static/ui/ui.css + adopt-styles.js, remotion-layer.js, libs-layer.js (in order, async=false) only for 'animated'. The Look button switches the hub-wide setting and reloads.
- Saved pre-animation version: static/classic.html = byte-identical copy of the rev 119 static/index.html, served at /classic (same sign-in as "/"). It is a frozen snapshot: it loads the current static/js files, so if a later change needs new elements in index.html, update classic.html too or retire it.
- Setup: first_run step 'look' (needs the setup code like every step); setup_page.py shows "Animations and graphs" / "Classic" after the code and before the sign-in choice. phpwizard.cc has no setup-code file, so first-run setup never appears there: on the live hub the choice is the Look button in the sidebar.
- Package: release/build_package.py now ships static/classic.html and static/ui/** (rev 120 had left static/ui out), strips the hostname from both pages, and scans the .mp4/.webm videos as bytes instead of crashing on them. style.css: #look-toggle styled like #theme-toggle.
Validation: test_hub.py on a read-only copy 230 OK (3 skipped), incl. 3 new PortalLook tests (hub_tests/look_cases.py); node --check look.js OK; package build OK and lists the new files. Local hub in the browser pane: setup code -> look step -> Classic -> sign-in choice, portal_look then returned classic; / matched index.html and /classic matched classic.html byte for byte.
Next: nothing required. Optional: check light theme and phone width in both looks.

---

# Portal animations and graphs - 2026-11-29 (installed on SCHEWL from hub-ui-update.zip built in Claude Duet)

State: LIVE. Saved as rev 120; the eg-server deploy served it about 6 minutes later (static/ui/ui.css went from 404 to 200). Checked in a real browser (desktop app browser pane, signed in): Projects shows the Hub Pulse panel (computers around the hub, stat tiles), Status shows Hub Health graphs, the sidebar has a Motion toggle; adopt-styles.js, remotion-layer.js, libs-layer.js and the Manim webm all load with 200.
Console after load: one CSP "Applying inline style" violation on first load only (none while switching views; source not pinned down, possibly Cloudflare Rocket Loader/Zaraz, which the site injects). Note: the live CSP includes a style nonce, unlike the template memory says.
- Added: static/ui/ (adopt-styles.js, remotion-layer.js, libs-layer.js, lume-ring.js, ui.css, manim/prune-{dark,light}.{mp4,webm}) and ui-src/ (TypeScript/Remotion/Manim sources; build notes in ui-src/README.md). static/index.html changed only by one stylesheet link (static/ui/ui.css) and three deferred scripts at the end (adopt-styles.js first, so library <style> elements become adopted sheets under the portal CSP style-src 'self').
- Zip checked before install: 47 files, only static/index.html, static/ui/, ui-src/.
Validation: test_hub.py against a read-only copy (no .aihub, secrets or SQLite), pinned requirements in a scratch venv: 227 OK (3 skipped). Layout gate (Playwright) runs only on the eg-server deploy gate.
Risk to watch: the bundles contain library code paths using eval/new Function/blob: (blocked by script-src 'self' / img-src 'self' data:). If a layer fails in the browser, check the console for CSP errors; the classic portal scripts load first and do not depend on static/ui/.
Next: optionally trace the one inline-style CSP violation (securitypolicyviolation listener before load); check light theme and phone width. To back out, revert static/index.html to the rev 119 copy.

---

# Device sign-in for new computers - 2026-11-25 (hub 1.18.0, client aihub-1.13; Claude Duet cloud)

State: IMPLEMENTED and tested in the cloud copy; NOT TRIED on a real computer or in a real browser yet. Asked for by the owner ("I like the device sign in"); closes the open item "a device-code approval flow so aihub.py can request a key".
- Flow: `python aihub.py setup --url https://HUB/ai` without `--key-file` asks the hub for a code (RFC 8628 shape, JSON bodies). It prints an 8-letter code (XXXX-XXXX), the portal address and the computer's name and `pc-` id, then waits up to 15 minutes (SIGNIN_WAIT). The owner opens the portal, Connect devices, Approve a new computer, types the code, checks the computer (name, `pc-` id, platform, client, address, keys already on it), picks the key name and permission (write = sync, the default; read-only; publish) and approves or denies. The computer's next poll gets its key, already bound to its signature; setup saves it and enrolls.
- Hub: hubweb/device_signin.py (logic; new table device_requests only, so a rollback to 1.17 is safe) and hubweb/device_signin_web.py (public POST /oauth/device/code and /oauth/device/token, JSON only, another site's Origin refused). Admin ops device_code_lookup, device_code_approve (in portal_login.STEPUP: a signed-in browser needs a fresh sign-in), device_code_deny, device_codes_waiting (never lists codes, so a code can only be read off the computer itself). Wired in hubweb/operations.py and server.py (VERSION 1.18.0, routes). Portal: static/js/signin.js, panel in static/index.html, refreshed from static/js/connections.js. With portal sign-in off, approval works with the web token like every other admin op.
- Security: codes last 10 minutes and work once; only SHA-256 hashes of both codes are stored and neither is logged (the audit entry names the key or computer). The key is created only at pickup, returned once, bound to the asking fingerprint; a poll with another fingerprint ends the request. Limits: 5 requests per address (X-Real-IP) per 10 minutes, 20 alive across the hub; polls every 5 s, slow_down adds 5 up to 60; an approved request has at least 2 minutes to be collected.
- Client aihub-1.13: `setup` with no key uses device sign-in; `--paste` types a key from the portal; against an older hub (401/404/405) it says so and asks for a pasted key. Installed clients keep working (they already have keys). Still one flat file (SPLIT RULE).
Validation: test_hub 227 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1, no Playwright here), incl. 8 DeviceSignIn and 3 DeviceSignInClient tests; client/tests 103 OK. The layout check runs on the deploy gate only. NOT verified: setup on a real computer against the live hub, the portal panel and its step-up prompt in a real browser.
Saved: revisions 103-111 (103 modules, 104 wiring + hub tests, 105 portal panel, 106-107 client/aihub.py through a hash-checked draft, 108-111 client tests + test_hub.py; a bad copy of test_hub.py at 108 was put back at 109 and saved again through a checked draft), then this note and the docs (client/SETUP.md, release/template/README.md, docs/design.md).
Modular-code: new files 21-111 lines, functions at most 22 lines; code-audit script not run (reviewed by hand against its rules). client/aihub.py is 1158 lines (the known monolith).
Noticed, not changed: an exported package lacks deploy/setup, so hub_tests/setup_cases.py gives 5 errors there; `setup --key-file` (paste flow) does not keep device_seed (fallback signature seed on computers without a machine id); approve/deny results carry no `id`, so the audit target falls back to the name.
Next: `python aihub.py update` on a computer to get aihub-1.13, then on a new computer (or a fresh config) run `setup` without a key, approve the code in the portal and check that the key shows under Connect devices bound to that computer.

---

# First-run setup: your own sign-in is the first step, no default login - 2026-11-25 (hub 1.17.0; Claude Duet cloud)

State: COMPLETE in code and tests; NOT RUN IN DOCKER (no Docker daemon on the cloud machine). Asked for by the user ("setup process with account creation (passkey or password with TOTP) - no default web auth ... also have option for fully local on device ver").
- New: hubweb/first_run.py (logic), hubweb/setup_web.py (routes /oauth/setup, /oauth/setup/app.js, POST /oauth/setup/{check,password,totp,passkey_options,passkey_add}), hubweb/setup_page.py (page + script, strict CSP). Open only while AI_SETUP_CODE_FILE exists (16+ characters) AND no sign-in method works. Every step needs the setup code; wrong codes count toward the password lockout (5 per address, 30 overall, 10 min). When a method works, portal sign-in is turned on and the browser is sent to /oauth/portal?next=/ai/.
- server.py: anonymous GET / goes to setup while it is open, else to the sign-in page when sign-in is on OR the hub is a first-run hub (first_run.entry); hub_status warns while setup is open; lifespan logs the setup URL (never the code) and turns sign-in on for a first-run hub that has a method but had it off (installs upgraded from the 1.16 Basic stage). portal_login: login_portal_set(on=false) is refused on first-run hubs, status() reports fixed=true there. oauth_page: the sign-in page links to setup while it is open. recover.py messages mention setup on first-run hubs; --reset-factors reopens setup.
- Production (SWAG) is unchanged: it has no setup-code file (default path /run/secrets/setup_code does not exist), so every branch above behaves as before.
- Standalone (compose.standalone.yaml): no Basic login and no injected web token any more. init.sh creates /secrets/setup-code once (20 characters, 31-letter alphabet), "init show" prints it with the URL, "init new-code" replaces it. AI_HUB_PORTAL_SIGNIN / AI_HUB_LOGIN_USER are gone (old snippet files and login-password stay in the volume, unused). Caddyfile no longer imports them.
- Local package (release/template): nginx has no auth_basic and no injected token, sets X-Real-IP, adds the two host-root OAuth discovery paths; init.py writes the setup code (--show-login prints it, --new-code replaces it); compose passes AI_SETUP_CODE_FILE; smoke.py uses the web token through the gateway and refuses an instance that already has a sign-in; README updated (1.17.0, setup steps, recovery).
- release/build_package.py builds again: added origin rewrites for hubweb/oauth_store.py and hubweb/login_creds.py, exports portal_tests/ (portal_cases needs syntax_test.js), and in the exported copy only rewrites hub_tests/oauth_cases.py's Host to localhost:8790 and the fake Agent Kit id in client/tests/test_handoff_receiver.py (both named this installation). Design notes for this change live here and in first_run.py's docstring; docs/design.md was not edited.
Validation: test_hub 204 OK (1 skipped: layout, AIHUB_SKIP_LAYOUT=1, no Playwright here) incl. 7 new FirstRunSetup tests; client suites run inside it. Rechecked on top of hub revision 87 (the GitHub self-update files): package export builds; the exported package's own test_hub (204), test_builtin_seed and updater tests (35) pass. The exported server under uvicorn, with lifespan: anonymous / -> setup (401), wrong code 403, right code 200, password + TOTP -> done, setup then closed (403), / -> sign-in, proxied web token refused. init.sh run locally with sh (files, owner 1000, 0400, show, new-code). NOT verified: caddy validate / nginx -t, a real docker compose up of either stack, a real browser passkey on http://localhost (the session cookie is __Secure- and Secure).
Saved: hub revisions 88-94, in seven parts that each passed the deploy gate's tests (88 setup modules, 89 server.py wiring, 90-92 sign-in pieces, sign-in page, settings page and tests, 93 standalone, 94 release package). Saved after the GitHub self-update work finished (revision 87) and the user said yes. This note was added afterwards from one of the user's computers, because the cloud session could not send a file this size.
Modular-code: new files 19-53 lines; code-audit skill not run (its script was not downloaded or run); reviewed by hand.
Next: on a Docker machine, bring up release/template (or the exported ZIP) and the standalone stack with the local-test settings, create a passkey through setup in a real browser, and run deploy/smoke.py on a fresh instance. The GitHub self-update work (release/template/updater/, update.*, UPDATING.md) belongs to another task; an install updated from 1.16 by update.py will ask for the setup code unless it already has a passkey or password sign-in (show it with deploy/init.py --show-login).

Re-verified 2026-11-25 from revision 95 (Claude Code on CRINGEUS/Windows, fresh venv from requirements.txt): `unittest discover -s . -p test_hub.py` with AIHUB_SKIP_LAYOUT=1 = 204 run, OK, 3 skipped (layout, the Linux client-suite runner, the Windows symlink test; the note's "1 skipped" counts Linux only). Spot checks that match the note: VERSION 1.17.0; first_run.py 53, setup_web.py 19, setup_page.py 40 lines; setup is open only when the setup-code file holds 16+ characters AND no sign-in method exists; the code is compared with hmac.compare_digest and wrong codes feed the lockout; the default path /run/secrets/setup_code does not exist under SWAG, so production is unchanged. NOT re-run here: the Docker stacks, caddy/nginx validation, a real browser passkey, the exported package build. `docs/pending/ai-context-first-run.md` was merged into this file and deleted, as its next_steps asked. docs/design.md has no first-run paragraph yet (the design is in first_run.py's docstring and this section): add one when convenient.

Revision 96 (another task, pulled and merged without conflict): GitHub updater builder hookup (update.sh/update.py executable, package Actions run the updater tests, README points to `python update.py check/apply/rollback` and UPDATING.md). Not reviewed here.

---

# Setup script with three choices - 2026-11-25 (hub 1.17.0 unchanged; Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED; option 1 run for real, options 2 and 3 only as dry runs and unit tests (no Docker on this computer). `python setup.py [--dry-run] [host|local|domain]` asks "1) this computer only, no Docker, 2) Docker on this computer only, 3) Docker with your own domain" (text in deploy/setup/choices.json) and runs that option; nothing starts without a yes, and with no tty and no choice it prints the options and exits 2.
- Modules (deploy/setup/): `menu.py` (question), `shell.py` (run/dry-run, yes/no, Docker check), `option_host.py` (creates .venv, installs requirements.txt, `host.py init`, offers `run`; `service` is only suggested), `option_local.py` (asks for a folder, builds the package with release/build_package.py, offers `docker compose up -d --build --wait` and `init --show-login`), `option_domain.py` (validates the domain, writes .env from deploy/standalone/env.example, offers the compose up and `init show`). deploy/host/host.py gained the verb `init` (secrets without starting). `.venv` added to .aihubignore, .dockerignore, .gitignore. README has a "Set up your own hub" section.
- Validation: dry runs of all three; real `setup.py host` (venv + pip + init OK, setup code unchanged); 5 new tests (hub_tests/setup_cases.py): test_hub 216 OK (3 skipped); code-audit on deploy/setup and deploy/host: 0 errors, 0 warnings. release/build_package.py builds on Windows (checked while building the local package; output has the zip and folder). NOT verified: options 2 and 3 with real Docker, the local package start, certificate issuance. setup.py itself is not exported into the GitHub package (the package is already option 2).
- Running now (this session, the owner asked): host-only hub on http://localhost:8790/ai/, data in C:\Users\erekg\.ai-hub; the owner has not yet created the sign-in (setup code in C:\Users\erekg\.ai-hub\secrets\setup-code). The stray folder C:\c still needs deleting by hand.

---

# Host-only version (no Docker) - 2026-11-25 (hub 1.17.0 unchanged; Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED and run for real on Windows; third run mode next to SWAG production and the two Docker packages (owner chose "No Docker"). deploy/host/: `host.py [--config PATH] run|show|new-code|service` (orchestrator), `config.py` + `config.default.json` (optional config.json overrides: host 127.0.0.1, port 8790, origin, data_dir/secrets_dir under ~/.ai-hub, backups, webhook), `secrets_files.py` (web token + 20-character setup code, same alphabet as the Docker init), `serve.py` (sets AI_DATA, WEB_TOKEN_FILE, AI_SETUP_CODE_FILE, PUBLIC_ORIGIN, PUBLIC_PREFIX=/ai; runs uvicorn), `gateway_app.py` (the nginx/Caddy path mapping in-process: / and /ai -> /ai/, /ai/X -> /X, /ai/mcp, /ai/remote/ -> /api/, the two OAuth discovery paths, 404 elsewhere, X-Real-IP from the socket), `service.py` (writes a systemd user unit or a .cmd launcher and prints the enable command; enables nothing), README.md. release/build_package.py now exports deploy/host (not config.json); .aihubignore skips deploy/host/config.json.
Validation (Windows, venv): ran `host.py run` with scratch dirs on port 18791: /healthz 200, / and /ai redirect to /ai/, /ai/ 401 (setup redirect page), /ai/oauth/setup 200, discovery JSON 200, /nope 404, anonymous RPC and MCP 401, wrong setup code 403, right code 200. 6 new tests (hub_tests/host_cases.py): test_hub 211 OK (3 skipped). code-audit on deploy/host: 0 errors, 0 warnings. NOT verified: a full passkey/password sign-in in a real browser over http://localhost (Secure cookie on localhost), `service` enabled on a real systemd/Windows Task Scheduler, Linux/macOS, running behind an HTTPS proxy, the exported package build.
Owner cleanup: my first test run used an MSYS-style path and created a stray folder `C:\c\Users\erekg\AppData\Local\Temp\claude\...` (test data only); the session's safety check refused to delete it. Delete `C:\c` by hand.

---

# Client updates: package files, saved versions, rollback - 2026-11-25 (client aihub-1.12; hub 1.17.0 code, Claude Code on CRINGEUS/Windows)

State: IMPLEMENTED and tested locally, first step of backlog items 3 and 2 (prerequisite for splitting the client). Not pushed to any computer yet.
- hubweb/clients.py `client_files` also lists `client/aihubclient/**/*.py` (none exist yet). client/aihub.py `update()` installs those names too (`package_name_ok`: `aihubclient/<plain path>.py` only), verifies and compiles everything first, keeps `.bak`, and saves replaced files in `.client-versions/<old version>/` (newest 3, `KEEP_VERSIONS`). New `update --versions` and `update --rollback [VERSION]` (compile-checked, undoable). CLIENT aihub-1.12. Docs: docs/design.md "Client versions and package files", client/SETUP.md.
- Tests: 5 new client tests (package install + hashes, name validation, save and rollback, rollback errors, keep newest 3), 1 hub test (package files served, `have` honoured). Validation (Windows, venv): test_hub 205 OK (3 skipped), client/tests 103 OK, test_modelswitch 33 OK.
- SPLIT RULE: roll out aihub-1.12 to every computer first (it stays one flat file). Only then ship thin entry points plus `aihubclient/`; a pre-1.12 client would install entry points without their modules. Also add `client/aihubclient/` to release/build_package.py FILES at that point. Package files that disappear from the hub are not deleted locally yet.
- Code-audit run on client/ (2026-11-25, skill code-audit, modular-code rules): before 11 errors / 10 warnings, after 10 / 11. Fixed: `main()` split into `build_parser()` + `main()` (behaviour unchanged, all suites green). Remaining errors are the monolith itself: aihub.py 1116 lines / 87 functions, modelswitch.py 1599 lines / 67 functions, `switch()` 106 lines, 16 and 23 CLI options (the split must move option defaults into a JSON defaults file), test files over the limits (test_handoff_receiver.py 768 lines). Warnings: `sync()` nests 5 deep (extract the per-file merge), `build_parser()` over 50 lines, several modelswitch `cmd_*` over 50 lines, absolute Windows path hits in test_modelswitch_windows.py and in a docstring example in `split_command` (false positives). No `.audit.json` in client/ yet: add one with the split. The manual review checklist and the system check were not run. Do the split only after aihub-1.12 is on every computer.
- Next: (a) push, let it deploy, run `aihub.py update` on each computer, check `--versions`; (b) split client/aihub.py then modelswitch.py into aihubclient/ modules (house style: modular-code skill, code-audit at the end); (c) the code-cleanup-skills git module (below); (d) handoff controls once the owner says what is missing.

---

# Backlog from the owner's writeup - 2026-11-25 (planning only, nothing built)

1. Setup with account creation (passkey, or password + TOTP); no default web auth (insecure unless behind SWAG, where the user has a domain); also an option for a fully local, on-device version. DONE in 1.17.0 for standalone and the local package (section above). To confirm: "fully local" = release/template with its loopback gateway; ask whether a no-Docker single-process mode is also wanted.
2. File versioning for client and hub updates. OPEN. Today `client_files` serves two flat files with a SHA-256 and `aihub.py update` keeps one `.bak`; the hub's rollback is the deploy gate's image and backups. Wanted: explicit versions and history for what updates install, pin/rollback of a client, the same for hub releases (release/template/updater/ is related).
3. Simplify the client code. OPEN. `client/aihub.py` (~1070 lines) and `client/modelswitch.py` (~1600) are monolithic. First make `aihub.py update` able to deliver more than two flat files without breaking installed clients, then split the way hubstore/hubweb were split.
4. Modules on git for the other code functions: the Agent Kit and the owner's code-cleanup skills (modular-code and code-audit) added to a project (answered 2026-11-25). OPEN. Idea: shared modules in their own git repos, pulled into the hub, kit and client by version instead of copied.
5. Better inter-agent handoff controls. OPEN, unspecified. Candidates: sender picks agent/mode, receiver accept/decline/reassign, cancel and re-send, per-project policy on who may hand off to whom, clearer sender-side status (`handoffs_sent` and reports exist), limits for unattended runs.
Suggested order: 3 (enables 2 and 4), then 2, then 4; design 5 once the owner says what is missing.

---

# Device bundles point at the hub that made them - 2026-11-24 (hub 1.16.4; Claude Code on SCHEWL/Windows)

COMPLETE. device_bundle.py replaces `CLIENT_DEFAULT` (production URL in client/aihub.py and client/SETUP.md) with `PUBLIC_ORIGIN + PUBLIC_PREFIX` in the ZIP and README; byte-identical on production. release/build_package.py has two exact-line rewrites for it; hub_tests/device_cases.py DeviceBundleUrlTests. Cosmetic leftover: the "· phpwizard" portal title in static/index.html.

---

# Standalone mode without SWAG - 2026-11-24 (hub 1.16.3, no code change; SCHEWL/Windows), login model replaced by 1.17.0

`compose.standalone.yaml` (project `ai-hub-standalone`): `init` (one-shot), `ai-hub` (same image/hardening as production, no published ports), `gateway` (caddy:2.8.4-alpine, 80/443, Let's Encrypt). `deploy/standalone/`: Caddyfile (same routes as the SWAG template; X-Real-IP set from the real client; Host forced to `ai-hub:8790` on /ai/mcp so any domain works), init.sh, env.example, README (domain/DDNS, port forwards, recovery). SUPERSEDED by 1.17.0: the stage-1 Basic login and injected web token are gone; first-run setup replaces them. NOT verified: caddy validate, a real `docker compose up`, certificate issuance, port forward, passkey on a non-production domain.
Next (Docker machine, scratch folder, never the deploy checkout): local test with `AI_HUB_DOMAIN=http://localhost`, `AI_HUB_ORIGIN=http://localhost:18080`, ports 18080/18443 on 127.0.0.1; `docker compose -f compose.standalone.yaml config`; validate the Caddyfile inside the running gateway (its /secrets imports need the volume); check /ai/ and anonymous RPC/MCP return 401 (MCP with WWW-Authenticate resource_metadata), discovery JSON is served, and an MCP initialize with a device key works.

---

# Portal and connector sign-in, live on eg-server - 2026-11-24 (hubs 1.15.0 to 1.16.3)

- 1.15.0 OAuth 2.1 authorization server so Claude Duet can connect: discovery docs, RFC 7591 registration limited to Claude callbacks + loopback, PKCE S256, rotating refresh with reuse revocation; approval by passkey OR password+TOTP; each approval becomes a named, revocable `oc_` key limited to /mcp. Modules hubweb/login_creds.py, oauth_store.py, oauth_web.py, oauth_page.py; static/login-setup.html/js; tests hub_tests/oauth_cases.py.
- 1.16.0 portal sign-in (hubweb/portal_login.py): server-side sessions in cookie `__Secure-aihub_session`, fresh-sign-in step-up for sensitive ops, connector registration only inside a 10-minute / 3-use window, per-IP password throttle (passkeys never locked), refusal of the proxy-injected web token while sign-in is required, break-glass `hubweb/recover.py`.
- 1.16.1 passkeys from password managers (no getPublicKey): the key is read from the attestationObject (hubweb/webauthn_cose.py: CBOR + COSE ES256/RS256/Ed25519). Not verified with a real LastPass passkey.
- 1.16.2 `recover --enable-portal`; Connect devices page reordered, "Connected apps" list (admin op `connectors_list`; `key_policy` never edits an `oc_` key's expiry) in 1.16.3.
- Done by Codex on eg-server (user confirmed Claude Duet works): backed up and edited /home/eg/server/app/nginx/proxy-confs/ai-hub.subfolder.conf: added the four top-level OAuth/discovery locations, then removed the `/ai/` block's two auth_basic lines and the injected Authorization header together (nested MCP/remote blocks kept). `nginx -t` and reload OK; public /ai/ now answers 401 with a redirect to /ai/oauth/portal, anonymous RPC/MCP 401. Backups (local only, private, never upload): `ai-hub.subfolder.conf.backup-20261124-110746` and `-112605` in that folder. The container is `ai-hub-hub-1`, so break-glass is `docker exec ai-hub-hub-1 python -m hubweb.recover` (docs say `ai-hub`); to undo: recover (turns sign-in off), restore the backup, `nginx -t`, reload.
- Open: (the device-code approval flow for `aihub.py` was added in 1.18.0, see the top section); close the connector window when not in use (expires after 10 minutes); `~/Projects/ai-hub` on funnypc is stale, `~/Projects/ai-hub-r70` is the bound folder. Not verified: passkey prompt in a real browser; Duet's tool calls independently.

---

# Earlier history, summarized (2026-11-05 to 2026-11-22; full texts are in hub revisions up to 95, design details in docs/design.md)

## Code layout (server-side refactor, 2026-11-22, hub 1.14.0, behaviour unchanged)
`store.py` is a facade over `hubstore/` (21 modules by area, map and import order in `hubstore/__init__.py`; re-exports every old name and passes `store.X=...` assignments on to the modules; tunables in `hubstore/settings.py`). `server.py` keeps app wiring, rpc and Guard; pieces in `hubweb/` (mcp_tools, operations, clients, uploads, archive, maintenance, bodies, then the sign-in modules above). `static/app.js` became 14 scripts in `static/js/` plus a small `app.js` loaded last. `test_hub.py` is an entry point; tests live in `hub_tests/` by area. PITFALL (keep fixed): `unittest discover` imports packages before `test_hub.py` sets AI_DATA, so `hubstore/__init__.py`, `hubweb/__init__.py` and `hub_tests/__init__.py` must stay import-free, otherwise tests open the real `/data` (on Windows `C:\data\hub.sqlite3`; that stray folder holds only test data and can be deleted). Not done: Cache-Control no-cache on `/` (a browser may mix cached old and new scripts until Ctrl+F5); `deploy/git_mirror.py` `mirror()` nests 8 deep.
Test command: `python -m unittest discover -s . -p test_hub.py` in a venv from requirements.txt (system Python lacks starlette's test dependency). Windows skips: symlink test, Linux client suites; `deploy/test_home_deploy.py` needs fcntl (Linux only); `AIHUB_SKIP_LAYOUT=1` skips the browser layout check.

## Operations on eg-server (Codex, Linux)
- Deploy gate: pinned script /home/eg/server/ai-hub-home-deploy.py (previous copy `.bak`) builds once, tests (hub + deploy tests + `node --check` + portal layout check with `AIHUB_PORTAL_CHECK=required`), stages in an isolated network with a copied DB, then promotes with automatic rollback. Layout-check venv /home/eg/server/portal-check-venv (Playwright 1.65.2, bootstrapped without ensurepip; skill `python-venv-without-ensurepip` v1 in the skill store); screenshots in /home/eg/server/ai-hub-layout/rN. Deploy checkout /home/eg/server/ai-hub-home is managed only by the agent: never edit or use it as a working folder. Compose, SWAG and live data are changed by hand only (the deploy refuses compose edits).
- Autostart: `aihub-compose.service` (user systemd, lingering on) starts the stack after boot; `aihub-agent.service` syncs project tasks. Backups: /home/eg/server/ai-hub-deploy-backups; `ai-hub-deployed.json` holds the current image and latest backup. Migrations must stay backward compatible (new tables, no new columns on `projects`/`checkpoints`) so a rollback works.
- Proxy: live SWAG conf has `client_max_body_size 15000m`; Cloudflare caps proxied bodies at 100 MiB on Free/Pro, the practical ceiling for large files.

## Hub features by version (details in docs/design.md)
1.4 (Nov 10) summary-form history, diff/restore/prune/archive/delete, /healthz, handoffs between computers, portal redesign, `modelswitch.py` (limit hook, switch, send/pickup). 1.5 computer signatures and client enrollment (pc- ids, whole-computer handoffs). 1.6 protected projects and restricted keys, handoff reports/reminders/expiry, self-update (`aihub.py update`). 1.7 verified backups, alerts, portal-controlled modes, sync merging (`merge3`), unattended handoffs (`headless`), overflow routing. 1.8 per-project no-file-size-limit rule (+1.8.1 MAX_BLOB 413 and disk-space 507). 1.9 content search (FTS5), key permissions/expiry, per-project retention, project memories, ZIP download, webhook events, reported agent limits, git mirror helper. 1.10 files stored in 32 MiB parts (client aihub-1.9), read-only keys can enroll and receive. 1.11 hub-wide memories and Memories tab. 1.12 file previews and storage stats. 1.13 syntax highlighting. 1.14 update-all-computers, folder registry (`remember_folder`), portal layout check (40 views). Client aihub-1.10 also updates the Agent Kit; aihub-1.11 handles remote update tasks. Portal cleanup (Nov 17): flat mint theme, filler text removed, search-row width fix.
Client behaviour: launch_mode `auto` per agent (desktop app if registered, else terminal; terminal opens in a new window), Linux receiver asks via notify-send/zenity/kdialog, Windows receiver is a per-user login helper; desktop apps still need Send pressed. Claude desktop deep link `claude://code/new?folder=&q=`, Codex `codex://new?path=&prompt=`. Switch back is skipped when the agent already continued by itself.

## Standalone GitHub package (release/build_package.py, template in release/template/)
Exports an allowlist of the app with portable Compose, launchers, built-in projects (AI Workspace Hub and AI Hub Agent Kit seeded on first run by deploy/seed.py; user edits and deletions survive restarts), the client tests and docs. PERMANENT OWNER RULES: never put GitHub upload/publishing instructions in any README (enforced by exporter checks; see release/README.md); keep both built-in projects and the no-license NOTICE in every build; never export keys, settings, logs or private history. Output goes to outputs/ai-hub-github (folder, ZIP, checksum only). Last full refresh was 1.7.0; 1.17.0 export builds again (see first-run section). Not exercised: native Windows GUI, hosted Actions.

## Open items carried over
- Protect this hub project in the portal and grant only the deploying keys (still open since 1.6.0: any device key can push code that auto-deploys and that `aihub.py update` installs everywhere).
- Backups share the database disk: mount another disk and set `AI_BACKUP_DIR`; set `AI_ALERT_WEBHOOK` if wanted; `proxy_request_buffering off;` for `/ai/remote/`; retention and a private git-mirror remote need owner decisions.
- Never verified in real use: unattended `claude -p` / `codex exec` command lines, real >1 GiB transfers through Cloudflare, the webhook, overflow routing, the Files/search previews and Memories tab in the live portal.
- Small gaps: `handoff_report` accepts reports on finished handoffs; `handoffs_list` docstring omits `expired`; `client/DESKTOP_HANDOFF.md` still describes strict desktop mode; `mem_limit: 512m` against a 72 MiB body cap.
