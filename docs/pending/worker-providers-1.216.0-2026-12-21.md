# The provider list for Docker workers, hub 1.216.0 with client aihub-1.89.0 (2026-12-21)

Audit items: docs/audits/qol-2026-12-21/generic.md A1, A3, B1, B2, B3, C1, D5 (A2 and C2 only in part, see "Left out"). Guide:
docs/worker-providers.md. Release notes: docs/releases/1.216.0.md.

## The path from a setting to a model, as it was (and still is for the four built-in providers)

1. Portal, Settings > Infrastructure > Development environments (static/js/settings-page.js buildEnvironmentSettings) saves
   `environment_defaults_set`: Docker on or off, the medium model, escalate, the request limit, the fallback chain.
2. hubstore/environments.py keeps them (dev_defaults, dev_stack, dev_fallback, dev_fallback_steps) and checked them against fixed
   constants (WORKER_MODELS, PLAN_MODELS, PROVIDERS). `describe(c, project)` builds the project's environment: the settings plus
   `fallback` (on, steps, chains for clients older than aihub-1.68.0, and each model's provider).
3. A worker computer's receiver reports what it can run with each poll (`prompt_handoffs_poll(capabilities=...)`,
   client/aihubclient/tasks.py _worker_report, project_worker.readiness): `models` from the key files in its own environment
   (DEEPRELAY_KEY_FILE, VIBE_KEY_FILE and VIBE_BASE_URL) and the plan engines its image holds. hubstore/worker_status.py keeps only
   known model ids.
4. The board places a Docker task (hubstore/board.py _for_project): a ready stack computer offers its reported models (or the three
   old ones); a roster entry that names a model is matched against them.
5. The computer claims the task (hubstore/prompt_handoffs.py prompt_handoff_claim, _claim_environment): the claim carries
   `environment` (describe) and `worker_tier`.
6. client/aihubclient/project_worker.py: model_for picks the model (the task's own, else the medium model for the medium tier, else
   the fixed small model); _plan finds the provider's key file from the environment (or prepares a plan sign-in); _open_workspace
   makes the task network, the checkout and the private folder; _compose runs deploy/opencode/compose.yaml with WORKER_MODEL, the key
   file as the gateway's secret and the provider's base address from the environment; _run_falling_back walks the fallback chain.
7. In the task's Compose project, deploy/opencode/start.mjs writes OpenCode's config (one provider pointing at
   `http://gateway:8080/<provider>/v1`, a fixed map from model id to the provider's own id), and deploy/opencode/gateway.py takes the
   worker's chat requests, checks the session password, the model and the request limit, and forwards them to the provider with the key.

## What changed

Hub
- hubstore/worker_providers.py (new): table `worker_providers`; meta `worker_providers` (new or existing, decided once when the store
  loads, the way hubweb/setup_guide.py decides) and `worker_small_model`. Operations `worker_providers_get`, `worker_provider_save`,
  `worker_provider_remove` (portal, owners only: in no narrower admin role) and `worker_provider_models` (device). `stack_offer`,
  `for_worker`, `hub_is_new`, `adopt_builtin` (for the tests' hub).
- hubstore/environments.py: the medium model, the new small model (`low`) and the fallback chain are checked against the list;
  `fallback_catalog` comes from it; the default chain names a provider only where it is listed; `describe` hands the list's
  model-to-provider map. The constants stay: they define the four built-in entries and the chains for the oldest clients.
- hubstore/worker_status.py: a report may hold models of listed providers. hubstore/board.py: a stack computer offers its reported
  models that are on the list, and none when a picked listed model is not among them (the task says why); the leader default and the
  first preset name no agent or model on a new hub. hubstore/prompt_handoffs.py: the claim refuses the same cases and adds `providers`
  (for_worker) for listed endpoints; nothing is added when there are none.
- hubstore/opencode_setup.py: the AI setup runs on a free model the computer reports (setup_model_for), or on `model` when given.
- hubweb/operations.py: registration (after the last line). hub_tests/fixtures.py: one line, the suite's hub is "in use before the list".

Client (aihub-1.89.0) and stack files
- client/aihubclient/worker_providers.py (new): reads and re-checks the claim's `providers`, the key file (hub key file through
  `opencode_key_fetch`, else the computer's own secret, as worker_opencode_config does), the Compose variables, and the listed models
  this computer can run (asks `worker_provider_models` at most every 5 minutes).
- client/aihubclient/project_worker.py: five small hooks (model_for, the two fallback readers, _plan, _open_workspace, _compose) and
  readiness takes the listed models. client/aihubclient/tasks.py: the probe passes them. client/aihub.py: CLIENT.
- deploy/opencode/gateway.py: `configure_listed` and `listed_endpoint`, used only when PROVIDER_BASE_URL is set; do_POST reads an
  optional path and an optional public-address check from the server object. start.mjs: UPSTREAM_MODEL, MODEL_CONTEXT, MODEL_OUTPUT.
  compose.yaml: five variables, all empty unless the client sets them (AIHUB_WORKER_*). README.md: which providers a worker can use.

Portal
- static/js/worker-providers.js (new, after opencode-config.js in static/index.html): the panel and `workerEnvChoices`.
- static/js/settings-page.js: the medium and small model lists are filled from the list, an "add a provider first" note, neutral help
  text, the panel's build and load calls, one search hint. static/js/opencode-config.js: the AI setup's model picker and wording.
  static/js/board.js: one line (no agent preselected in the leader form). static/style.css: one block at the end.

## Design choices

- The four old providers are rows with fixed ids and fixed models, not rewritten as generic endpoints: every client already runs
  them by id, so existing hubs, tasks in flight and old clients see no change. Their keys and addresses stay where they were (on the
  computer, or the plan sign-in key files).
- A listed endpoint's model id is `<provider id>/<the endpoint's model id with other characters turned into ->`; the endpoint's own id
  travels separately (`upstream`), so ids with `/` or `:` work.
- Provider details go only into the claim, never into `describe` (which every project reader sees through get_project).
- A new hub is one with no keys, people or projects of its own when 1.216.0 first loads the store. It is decided once.
- No hub call is made to a provider's address, so there is no model fetch and no Test button.
- The small model is new because the old path fixed it to one vendor's model. Empty means "as before" (and, with a listed medium
  model, the medium model).
- The board is strict for listed models only: a computer that does not report the picked listed medium or small model gets no
  OpenCode board work. That keeps a task from failing on a computer with an older client.

## Checks

- hub_tests/worker_providers_cases.py: 19 cases (list, migration, permissions, address rules, keys, new hub, leader and AI setup
  defaults, chain, removal in use, placement and claim on the real board path, gateway with stand-in connections, portal test).
- client/tests/test_worker_providers.py: 13 cases (the client's own suite: 674 run, all pass here).
- portal_tests/worker_providers_test.js and private_names_test.js.
- The full suite: see the report (compared with /home/user/tools/baseline.txt).

## Risks

- **No real worker run.** Docker cannot run where this was built. Untried for real: compose.yaml's new variables, the gateway's listed
  route against a real endpoint, OpenCode with a model whose limits come from the hub, and the key fetch on a real computer.
- OpenCode's provider config in start.mjs is the shape the three old models use. An endpoint that needs another wire format than chat
  completions (or tools it does not support) will fail at its first request; the fallback chain then goes on.
- The gateway checks that a listed address resolves to public addresses and then connects by name, so a name that changes between the
  two lookups is not caught (the allow-list proxy in the same file connects to the checked address; this path does not).
- An owner can point a provider at any address and name any of the hub's key files as its key, which sends that key there. Owners can
  already do the same with an MCP server in the OpenCode config; adding or removing a key file still needs a fresh sign-in.
- Turning off the bridge while the medium model is "Receiver default" is allowed (the computer's own default may be a plan model);
  a computer whose default is the bridge then fails over to the chain.
- A computer on a client older than aihub-1.89.0 ignores the small model setting and uses its own fixed small model, and still
  runs a built-in provider the owner turned off when a roster entry or its own default names it.
- worker-routes.json's "last good model" is not read back for a listed model after a receiver restart (the first attempt replays
  the chain once).
- A stack computer on a hub whose owner turned off every built-in provider it reports is no longer offered OpenCode board work. That
  is the point of turning them off, but it is new behaviour.

## Not tried in a real browser

The whole panel and the changed worker settings form: the empty state, the editor at 390 px and 2560 px, both themes, both looks,
keyboard order and focus return, a screen reader. The layout check has not run. The editor's model rows use an auto-fit grid
(`.wp-model`), the rows reuse `.token-row`, and long addresses wrap (`overflow-wrap:anywhere`).

## Left out

- Fetching an endpoint's model list, and a Test button (no hub call to an arbitrary address; a computer-side fetch would be a new task type).
- A2's wording and placeholders in board.js beyond the one line, C2 (usage meters), the sample inventory in hubstore/setup_discovery.py
  (labelled samples), and the example model names in error messages.
- Listed providers for the board leader's API settings and for agents outside Docker.
