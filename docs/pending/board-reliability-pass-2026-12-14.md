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

## Still to follow

- The board stops at Approvals for each of the item's 14 tasks: someone with approval rights decides each change (here, change c6c2f8e75983). After that: the leader's combined review, and the 13 tasks that wait on this one.
- Real checks need a container with the tools and packages: a choice for the owner (network on for the environment, another Docker profile, or checks run outside Docker).
- Untried: the leader's combined review of a whole item, a later task building on an approved one, and any computer other than eg-server running OpenCode tasks.
