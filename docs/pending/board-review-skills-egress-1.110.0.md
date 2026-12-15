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
