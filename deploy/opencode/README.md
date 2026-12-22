# Project OpenCode workers

This optional receiver mode runs one OpenCode server per board attempt. Two simultaneous attempts have separate checkouts, networks and session passwords, even when they work on the same project. It uses the existing board, Docker profiles, leases and patch review flow. It adds no GitHub Actions, scheduled builds or deployment jobs.

## Which providers a worker can use

The hub keeps the list: **Settings > Infrastructure > Model providers for Docker workers** (hub 1.216.0, [docs/worker-providers.md](../../docs/worker-providers.md)). A worker runs only models of a provider on that list.

- **An OpenAI-compatible endpoint you add there**: its base address, the model ids it uses and the name of its key file. Nothing is set on this computer for it. The key is one of the hub's key files (Settings > Infrastructure > OpenCode for board workers > Key files), or a secret of the same name kept here (`aihub.py secrets set NAME`, allowed for the project and for OpenCode). This needs client aihub-1.89.0 and the files of this folder from hub 1.216.0; a model server on your own network (plain http, a private address) works when the provider says so.
- **Codex or Claude Code on your own plan**: fixed models, signed in with a key file (docs/plan-signins.md).
- **The providers this folder knew before the list** (a DeepRelay key file, a Vibe Bridge): set up on this computer as described under Setup. A hub that was in use before 1.216.0 keeps them on its list; a new hub lists them only if its owner adds them, and step 2 of Setup can then be skipped.

A new hub starts with an empty list, so add a provider first.

## Components

| Component | Access |
| --- | --- |
| Hub controller | Runs outside the project stack. Claude or OpenAI receives the board prompt, file-list hints and the returned answer and report during review. |
| Receiver | Runs as a non-root user on a trusted Docker host. Verifies a project snapshot, manages the task network and saves a patch under the current lease. |
| Profile container | Mounts the same checkout at /workspace. Joins the task's private network. The ordinary project network preference controls its additional external connection. |
| OpenCode server | Runs on the private network at opencode:4096. Reads /task/TASK.md and edits /task/source. No host port or Docker socket is exposed. |
| Provider gateway | Holds one provider key and accepts only the assigned model. Only this service has an outbound network for model traffic when the profile's general network access is off. |

The controller reads the exported report through the board. It has no shell, arbitrary filesystem access or Docker credentials. Source may be sent to the worker's model. The external controller also receives any data in the report. Only enable this for projects allowed to use those providers.

## Setup on a trusted Linux receiver

1. Upgrade both the Hub and receiver to the release containing client 1.47. Use Docker Compose v2 or later. Keep this trusted deployment directory outside task checkouts. From the repository root run

   ```sh
   docker build -t aihub-opencode:2.2.6 deploy/opencode
   docker pull python:3.12-slim-bookworm
   python client/aihub.py doctor --docker
   ```

2. Only for the DeepRelay and Vibe Bridge providers (skip this step when the hub's list has neither): use an existing Vibe Bridge reachable by the gateway over HTTPS. A loopback URL inside a container refers to that container. Set VIBE_BASE_URL to the trusted bridge URL ending in /v1. DEEPRELAY_BASE_URL defaults to https://api.deeprelay.ai/v1. Configure VIBE_KEY_FILE and DEEPRELAY_KEY_FILE in the receiver's service environment as absolute paths to separate, read-only key files accessible to the receiver UID. Keep keys outside the project and build context. Do not put actual keys in the Hub settings, job prompt or client configuration.

3. Merge these fields into the existing receiver's tasks settings. Change the example path and restart the receiver. Omit opencode_stack to restore the regular worker.

   ```json
   {
     "tasks": {
       "opencode_stack": "/opt/ai-hub/deploy/opencode",
       "opencode_medium": "vibe/mistral-large-4"
     }
   }
   ```

4. Enable a Docker profile for a disposable project. Confirm **Board > Sub agents > Worker health** shows a ready OpenCode stack. Use a specific receiver key on the roster, select OpenCode and leave its model blank for automatic selection. Assign the worker only to appropriate projects. Disable unrestricted agent fallback when the board must use only this roster. Other receivers retain their existing behavior.

5. In **Leader and settings** select the Claude or OpenAI API preset, enter a supported model ID and supply the controller key in the protected key field. Set review to Leader. A fallback is optional. Changing hosts requires replacing or clearing the old key.

## Routing and verification

The board's leader breaks a Docker project's item down and reviews it outside the stack: an API leader, or a computer leader's own agent (Claude, Codex) on its host, with no Docker environment (hub 1.104.2). Only when no computer has that agent listening does a listening receiver with this stack break the item down itself with OpenCode (hub 1.104.1). The work tasks run in the stack. Small tasks use `deeprelay/deepseek-v4.1-flash`. Big tasks and worker-side review or breakdown use `vibe/mistral-large-4` or the configured `vibe/glm-5.3`. A supported explicit model takes precedence. GLM uses the Vibe Bridge upstream model ID `zai-glm-5-3`. Other worker models are rejected. The default is generated inside the task container. Your desktop OpenCode configuration stays separate.

When a model's provider refuses the work (Vibe Bridge answering 402 when out of credits, no access, a rate limit, an outage, a Codex or Claude plan at its limit), the same attempt goes down one fallback chain set in **Settings > Infrastructure > Development environments > OpenCode workers > Fallback when a provider fails** (hub 1.139.0, receivers on client aihub-1.68.0). Each step picks a provider and its model: DeepRelay (DeepSeek Flash), Mistral through Vibe Bridge (Mistral Large 4 or GLM 5.3, one provider, so when one fails the other is skipped), Codex on your ChatGPT plan, or Claude Code on your Claude plan. Step 1 is tried when the selected model fails, step 2 when step 1 fails, and the last step may list several models, tried in order. A step whose provider already failed in that attempt, or that this computer has no key file or sign-in for, is passed over. The default chain is DeepSeek Flash alone. Fall back when the provider fails, on any failed attempt, or never. The gateway's own request limit never falls back. Receivers on client aihub-1.58.0 to 1.67.x still fall back, along the chain's OpenCode models only (hub 1.120.0's per-model chains, which the hub still sends). From client aihub-1.69.0 (hub 1.139.2), when OpenCode sits after the provider refused instead of ending (seen after a Vibe 402), the receiver stops it so the chain moves on: after a minute with nothing new for a payment or access refusal (401 to 404), three minutes for other provider trouble, or at once after six failed answers in a row. From client aihub-1.70.1 (hub 1.140.1) a 429 (a rate limit, or DeepRelay's allowance used up) counts as a refusal too: two refusals in a row stop the run at once, and a lone 429 after 20 seconds, instead of OpenCode retrying it a dozen times. A provider that ran out (402, 401, 403, 429, a plan's limit or sign-in) is remembered on that computer for 30 minutes, and the next attempts start on the first model of the chain whose provider has not; From client aihub-1.71.0, that memory and the model that last worked for the same project, role (work or review), tier, chain and key files are kept in `worker-routes.json` beside the client's config (no secrets: a hash names the work), so they outlast a receiver restart: after a provider failure the attempt goes straight to the model that last worked instead of replaying the chain from the top, a provider still cooling down is not asked again in the fallback either, and with every provider of the chain out nothing runs: the attempt ends at once saying it is out of usage and when the next try on that computer is, so the board counts that worker as out and tries another agent or waits, without spending a try.

Screenshots for the board's UI review (hub 1.121.0): the image now has Chromium, fonts and an `aihub-shot <url or file> <picture>` command, so a worker on UI work can leave before and after pictures in `/task/out/shots`; client aihub-1.59.0 sends them to the hub with the answer. Rebuild the image to get them (`docker build -t aihub-opencode:2.2.6 deploy/opencode`); until then a Docker worker says it has no browser and the review judges the UI from the code.

Try a small read-only task that reports the first heading of README.md, then a big task using Vibe. Verify the answer, review and removal of the temporary services and network. Provider calls can incur charges. The gateway and worker each have separate CPU and memory limits in compose.yaml in addition to the project's build limits.

A worker leaves its optional report in /task/out/report.txt (16,000 bytes maximum) and the existing Hub patch format in /task/out/hub-changes.patch (2,000,000 bytes maximum). These files are read only after the worker stops. Changes made solely in the checkout remain on the receiver. OpenCode does not receive a Docker socket or a general command bridge into the sibling container. Tests that require a tool absent from the worker image (what it has is listed under Fuller image and managed rebuilds below) must run separately. Failure to start the stack fails the attempt without falling back to a host agent.

The stack is temporary. After an abrupt receiver shutdown, inspect leftover huboc Compose projects and networks before reuse. The default worker image trusts the configured model for unattended commands inside the container. Use isolated hosts for untrusted workloads.

## Server handoff

Use the same service account, local Docker engine and environment as the receiver. Keep its credentials outside the repository. Run from the root of the trusted release. The default command checks prerequisites without contacting a model. The build option downloads images. Each optional smoke test sends a disposable random marker to the selected model and can incur charges.

    python3 deploy/opencode/provision.py --build
    python3 deploy/opencode/provision.py
    python3 deploy/opencode/provision.py --smoke deeprelay/deepseek-v4.1-flash
    python3 deploy/opencode/provision.py --smoke vibe/glm-5.3
    python3 deploy/opencode/provision.py --smoke vibe/mistral-large-4

Each smoke test checks only the selected provider. A DeepRelay probe can run before Vibe Bridge is available. OpenCode selects deeprelay/deepseek-v4.1-flash. The gateway sends deepseek-v4.1-flash to https://api.deeprelay.ai/v1. OpenCode uses Docker DNS at http://gateway:8080/deeprelay/v1. Keep desktop MCP commands, drive-letter paths and loopback endpoints out of the worker. From client aihub-1.71.0 each route is offered on its own: a computer with only the DeepRelay key file offers DeepSeek Flash, and one with only the Vibe key file, the Vibe Bridge address and its gateway image offers Mistral Large 4 and GLM 5.3 (before, readiness needed both providers and offered neither when one was missing).

A successful probe verifies a three-member private task network and a returned checkout marker. Verify cleanup with Docker after testing. Run a disposable board task with a short lease and review enabled. Disconnect the submitting desktop and confirm the server finishes and records a single result. On a separate test worker, interrupt heartbeats and confirm a replacement can finish after expiry and stale replies are rejected.

Settings > Infrastructure controls medium model preference and optional escalation on a retry or requested fix. A pinned model wins. The gateway allows 64 upstream requests per attempt by default (1 to 500). Each attempt has its own allowance, including failed upstream calls. This is independent of token costs. Upgrade the gateway and Compose files with the receiver. Check worker reports for running container counts, which reflect the latest heartbeat across that Docker engine.

For optional checkout reuse set AIHUB_SOURCE_CACHE to a dedicated absolute directory owned by the receiver with mode 0700, outside any checkout. This stores plaintext project source. Only enable it where permitted. Each task still validates the current Hub manifest and sizes. Blobs up to 4 MiB are copied independently and checked by digest. Entries older than 24 hours are pruned at the next nonempty checkout. The cache trims payloads above 256 MiB to 224 MiB. SQLite may retain allocated space. Disable by unsetting the variable. No running services or writable checkouts are shared.

## Stage edits for approval

Update the Hub first and use client 1.48 or later. Set tasks.opencode_review in the receiver's agent.json to one of the following values.

- direct (default) preserves the existing save policy.
- proposal sends each explicit patch to Settings > Approvals as worker_<handoff ID> on the task's project.
- medium adds an independent review before proposing. This starts a second, temporary OpenCode stack on the same source revision. The selected medium provider receives the original task and patch. The review has its own time and request limits and can incur additional charges.

The receiver generates the configuration without desktop plugins or Hub credentials. Workers must export a unified diff to /task/out/hub-changes.patch. The receiver keeps the patch and base revision in the task directory. Unexported edits remain local. Reviewers cannot submit replacement patches. They give advisory findings to the approver and, after approval, to the board's usual review stage. They do not automatically merge or execute the proposed change.

Pending proposals release worker capacity. Approval applies the existing Hub merge and conflict rules. Declined or withdrawn changes need attention. Inspect outstanding proposals when cancelling a task. A failed review or submission never falls back to a direct save. For Git links requiring pull requests use the existing Git workflow.

## Embedded Vibe Bridge on Linux

An external HTTPS bridge is optional. A receiver can start a private bridge inside each Vibe gateway using a trusted checkout of Vibe Bridge (core/config.py, features/proxy.py and config.default.json). Run the following as the receiver user from the trusted Hub release directory.

    python3 deploy/opencode/provision.py --build-bridge /path/to/trusted/vibe-bridge
    export VIBE_BASE_URL=embedded
    python3 deploy/opencode/provision.py

Set the same environment on the receiver service alongside VIBE_KEY_FILE and DEEPRELAY_KEY_FILE. Use a Vibe credential authorized for the intended models. Review the selected source and requirements before building. Only the default config, requirements and Python modules in core and features enter the build context. User configuration, local credentials and the desktop OpenCode plugin are excluded.

The gateway loads the supplied file at runtime. The bridge listens on loopback in that gateway only. It connects to https://api.mistral.ai and leaves retries to the caller. DeepRelay continues to use the stock gateway. No desktop connection or public port is required. Update Compose, the gateway and receiver together. To revert, restore the previous HTTPS bridge setting.

## Two-worker integration test

Run the following from a trusted source checkout with the Hub test dependencies, a non-root Docker account and the receiver environment. This explicitly opts into two billable workers with up to eight model requests each. Do not set the flag on the regular service or in CI.

    AIHUB_PARALLEL_SMOKE=1 python3 -m unittest test_hub.BoardAgentCatalogTests.test_parallel_worker_proposals

The test uses a temporary Hub database, two disposable receiver identities, DeepRelay Flash and Vibe GLM 5.3. It submits distinct new files from the same revision, verifies that neither lands immediately, approves them in reverse order, and checks both resulting files and task states. Without the flag the test simulates only model and container execution. No production approvals or routing are changed.

## Combined project checks (Hub client 1.50)

Upgrade receivers before setting a minimum review level in Settings > Infrastructure. The receiver's stricter policy wins. Existing direct saves keep their previous behavior until a policy is changed. Normal Hub approvals, Git restrictions, deployment controls and review rules remain in effect.

To enable automatic checks on a trusted receiver, merge these example settings into agent.json and replace the example project ID and command. Use a tool already installed in the project's image. Never put credentials in command arguments.

    {
      "tasks": {
        "opencode_review": "proposal",
        "integration_projects": {
          "example-project": {"command": ["python", "-m", "unittest", "discover"], "repair": false}
        }
      }
    }

The check combines the exported patch with up to 20 pending worker proposals from the same project and receiver key. Run parallel jobs under the same receiver key to check them together. Other keys' private edits are excluded. Different bases or shared paths require manual review. Tests run in a separate network-disabled build container. Output is discarded and the exit code determines success. The existing workspace retention policy preserves changed copies, so monitor disk usage.

When both the receiver and the Hub permit repair, a nonzero test result can start one fresh attempt with the prior diff and exit code. Each run has its own configured time and request limits. Infrastructure errors, a changed base, failed retest or a changed proposal set block submission. Existing board retry limits still apply. A check is receiver-reported evidence, not an independent attestation. Stale results are advisory and do not prevent a human from approving. No automatic promotion is added. Existing leases recover interrupted board work when enabled. A lost container is restarted as a new attempt rather than resumed mid-command.

## Monitoring and project checks

Update the receiver to 1.51.0 or later and refresh its gateway.py before relying on Home counts. They measure admitted requests per phase, including upstream failures, not invoices. Older gateways can show zero. Elapsed time starts at claim.

In project settings select a fixed Python, Node or Go profile and its matching check. The receiver runs python -m unittest discover, node --test or go test ./... on the combined candidate before proposing edits. Receiver integration_projects commands take precedence. The repair option allows one more work pass if the global policy permits it. Clear the preset before switching profiles. Older receivers can ignore presets, so upgrade before enabling them.

Checkpoint agent labels are self-reported. Use --agent Codex on push for explicit attribution. Use a separately issued device key and a separate --config path when independent authentication is required.

## Recovery drill

Upgrade the Hub and participating receivers to client 1.53 or newer. In board settings choose a nonzero heartbeat timeout for repeatable tasks and a maximum worker attempt count (1–10, default 3). The timeout defaults to zero. A stalled API planning or review call is eligible for recovery after at least 180 seconds with recovery enabled. Existing infrastructure settings limit requests per container. They do not impose a dollar cap or a cumulative cap across retries.

On hosts with safe no-follow file reads, a leased OpenCode worker can record up to 32 KiB of notes and draft diff in /task/out/recovery.txt. The receiver samples the file during gateway monitoring and screens it for secrets. Do not include credentials. Set tasks.recovery_drafts to false to disable publishing and using these drafts on a receiver. The Hub retains drafts with their handoffs. A matching replacement gets the latest eligible draft from an expired attempt as untrusted context, only for the same task scope and revision. It must verify and reconstruct edits. Unsaved files, running processes and model sessions do not migrate.

A saved patch without a reply still requires review. An expired deployment claim for a board-gated sync fails instead of automatically running twice. Check the home host before retrying any operation with external effects.

From a disposable test environment, run python -m unittest test_hub.BoardItemTests.test_recovered_objective_to_approved_deployment. The default test has no provider calls. With AIHUB_RECOVERY_SMOKE=1 and both provider file paths and the Vibe endpoint configured, it invokes DeepRelay Flash and a separate Vibe GLM reviewer, up to 32 requests per container. The first disconnect, controller, approvals and home deployment are simulated. Only the replacement worker, isolated integration check and reviewer use Docker. Do not run the live variant without an approved budget.

## Skills and the internet allow list (hub 1.110.0, client 1.55.0)

Update the Hub, the receiver (`python3 client/aihub.py update`) and these deployment files together, then rebuild the worker image, which now also has Python 3 with pip and venv:

    docker build -t aihub-opencode:2.2.6 deploy/opencode

**Skills.** The receiver keeps a read-only copy of the Hub's whole skill store in `worker-skills/` next to its configuration, refreshed at most every 10 minutes before a task starts, and mounts it at `/task/skills` in the OpenCode container. OpenCode finds the skills there itself, and the task's prompt names the ones that may fit. The copy holds only what the Hub's skill store holds. Skills are written by agents: the worker is told to read one before following it and never to run a script in one unread. Set `"worker_skills": false` under `tasks` in agent.json to mount an empty folder instead. Older receivers mount `no-skills/`.

**Internet.** Off by default: the OpenCode container reaches only the model gateway. A project's owner can turn it on in the project's Settings, **Internet for Docker workers**: npm and PyPI are ticked by default, GitHub, Go, Maven and Rust crates can be ticked, any of them unticked, and other sites added by host name (up to 40). The receiver passes the list to the gateway in `EGRESS_HOSTS` and points the OpenCode container's `HTTPS_PROXY` at `gateway:3128`. The gateway then tunnels HTTPS (port 443 only) to exactly those host names, refuses any name that resolves to a private, loopback or link-local address, and refuses everything else, including plain HTTP. Each attempt logs `HUB_EGRESS allowed|refused|private <host>`, and the worker's result names the sites it was refused, so you can add the ones it really needs. The allow list checks host names, not what is fetched: a site that serves anyone's files (such as GitHub) lets a worker download anything kept there. Workers still hold no Hub key. A receiver whose Compose and gateway files predate the allow list refuses a task from a project with internet on, rather than run it offline without saying so.

## Fuller image and managed rebuilds (hub 1.130.0, client aihub-1.63.0)

The worker image now carries what a project's own checks usually need: Node.js 22 with npm and corepack (pnpm and yarn are fetched on first use), Python 3 with pip, venv and uv, gcc, make, pkg-config and the common headers (libffi, OpenSSL), git, ripgrep, curl, jq, sqlite3, zip and unzip, with Chromium and `aihub-shot` from 1.121.0. Its label `aihub.worker.tools` (2 for this image, an image without it counts as 1) says which set it has. A receiver on client aihub-1.63.0 reports it, and **Board > Sub agents > Worker health** shows "worker tools 2", or "(rebuild: provision.py --build)" when the image is older than this folder's Dockerfile. uv keeps to the image's own Python and never downloads one.

Installs still go only through the project's internet allow list (off by default; npm and PyPI are ticked when it is on). The root stays read-only, so installs work in the project folder (`uv sync`, `uv run`, a virtual environment, `npm install`). uv, pip, npm and corepack keep their downloads in `/task/cache`, a folder the receiver makes for that one attempt and removes when it ends; nothing is shared between attempts, tasks or projects. With an older receiver the worker keeps them in /tmp (512 MB). Workers are told to leave .venv and node_modules out of their patch, and the hub and client already leave both out of saves.

AI Hub tools stay out of the worker container (an owner decision, hub 1.131.0: keeping them out prevents conflicting changes). A worker hands back a patch, and the receiver saves it under the task's lease.

Copy the whole folder to the receiver's stack folder, including `.dockerignore` and `no-cache/` (before 1.130.0 the `.dockerignore` left out `aihub-shot`, so a build from this folder stopped at that step), update the receiver (`python3 client/aihub.py update`), then, as the receiver's user, from the stack folder:

    python3 provision.py --build      # build a candidate, check it, keep the old image as -previous, then switch
    python3 provision.py --images     # list the managed images and say whether the worker image is up to date
    python3 provision.py --rollback   # put the -previous image back

`--build` pulls fresh base images, builds `aihub-opencode:2.2.6-candidate` and runs it once with no network, a read-only root and an unprivileged user to check python3, uv, pip, node, npm, git, gcc, make, curl, jq and opencode. Only then does `aihub-opencode:2.2.6` move to it; the image it replaces stays as `aihub-opencode:2.2.6-previous`. A failed build or check leaves the working image in place. Moving a tag stops nothing: running attempts keep the image they started with, and the next attempt gets the new one. `--images` and `--rollback` run alone and change nothing else. A plain `docker build -t aihub-opencode:2.2.6 .` still works but keeps no previous image.

The image is larger than before (build tools and headers), and the worker's memory limit in compose.yaml (1536 MB) is unchanged, so a heavy build may need more. This is the receiver part of the IMAGES plan for the OpenCode worker only: rebuilding on each deploy, the build profile images, custom image revisions and plugin profiles are not here (docs/in-progress.md, IMAGES).

## Your OpenCode config and key files (hub 1.131.0, client aihub-1.64.0)

Owners set the OpenCode config board workers use (MCP servers for the services they use, instructions) and the key files it reads in
the portal: Settings, Infrastructure, OpenCode for board workers ([docs/opencode-config.md](../../docs/opencode-config.md)). For each attempt
the receiver fetches the config and the key files it names for that work only, writes them to the attempt's private folder and mounts them
read-only into the OpenCode container: the config at `/task/user-config`, the keys at `/run/aihub-keys`. `start.mjs` adds the config under
the hub's own settings (model, providers, server and permissions stay the hub's). The gateway gets neither.

compose.yaml now also mounts `start.mjs` from this folder, so copying the folder is enough: no image rebuild for this change. The empty
`no-user-config/` and `no-keys/` folders are what an attempt without a config mounts; keep them. Sites a remote MCP server needs go on the
project's internet allow list. An older stack folder runs the work without the config, and the client log says so.

## Updates by themselves (hub 1.136.0, client aihub-1.66.0)

After the hub deploys, a receiver that runs Docker workers gets the new client, syncs this folder into its stack folder (keeping local
changes, three-way merge) and rebuilds the worker image with `provision.py --build`'s checked build only when the Dockerfile, start.mjs,
aihub-shot or .dockerignore changed. Nothing is written or built while a worker container runs. `aihub.py worker-stack status` shows
what happened; `aihub.py worker-stack update` runs it by hand. Settings, Infrastructure, Docker worker updates turns it off. Before a worker
uses an OpenCode config or key file, the hub tests it ([docs/opencode-config.md](../../docs/opencode-config.md), "The test before use").
Details: [docs/worker-updates.md](../../docs/worker-updates.md).

## Readiness checks and timings (client aihub-1.71.0)

The receiver tells the hub what this computer can run about every 95 seconds. From client aihub-1.71.0 it reads the worker, gateway and
kept images in one `docker image inspect` and keeps what it saw for 5 minutes (30 seconds while the worker or Python gateway image is
missing, so an image you build by hand is seen soon), one cache per Docker engine (DOCKER_CONTEXT and DOCKER_HOST). The running containers
are counted on every report. A rebuild or rollback, the stack update's pulls, and a stack that fails to start make it look again at once.
Before, each report ran about seven Docker commands; now it runs one between those looks.

Each board attempt in a Docker worker is timed step by step (prepare, workspace, start, work, stop, result) and its Docker commands are
counted. One line per attempt goes to `worker-timings.jsonl` beside the client's config (no prompt, answer, path, key or sign-in; the
worker image's id and whether this computer had run it before, so cold starts can be told apart). `aihub.py worker-timings` prints the
median and 95th percentile of each step, warm and cold apart; `--clear` starts a new measurement and `--json` prints the raw lines. To
compare a change, clear it, run the same small task about 30 times, and compare.

## Codex and Claude Code on your plan (hub 1.137.0, client aihub-1.67.0)

The image (worker tools 3) also holds the Codex CLI and Claude Code. A board task on `codex/default`, `claude/sonnet` or `claude/opus` runs
that program in the same container instead of OpenCode, signed in with the account's ChatGPT or Claude plan from the key files
`CODEX_AUTH_JSON` and `CLAUDE_CODE_OAUTH_TOKEN` (API keys as fallback). The receiver writes the sign-in to the attempt's private folder,
mounted at `/task/plan-home` (`no-plan-home` is the empty placeholder); the gateway holds no key for these runs and only proxies the
engine's own sites plus the project's allow list; start.mjs keeps the health check answering instead of starting OpenCode. Setup, the
providers' rules and the risks: [docs/plan-signins.md](../../docs/plan-signins.md).

Since hub 1.140.0 (client aihub-1.70.0) the Codex sign-in is made on the worker computer itself with a device code: Settings,
Infrastructure, OpenCode for board workers, **Sign in Codex with a device code**, or `aihub.py plan-login` on that computer. Allow device
code login in ChatGPT (Settings, Security) first. Don't copy another computer's `~/.codex/auth.json`: signing out or in again there breaks
the copy.

## Python 3.12 and 3.13 for uv (hub 1.153.1, client aihub-1.78.1)

Debian's `python3` in this image is 3.11, and uv was told to use only the system Python and never download one, so a project whose
`pyproject.toml` asks for Python 3.12 or newer failed at `uv sync`. Worker tools 4 installs uv's own Python 3.12 and 3.13 into
`/opt/uv-python` when the image is built (with `python3.12` and `python3.13` in `/usr/local/bin`), and uv now prefers the system Pythons
while still finding those. uv still never downloads a Python while a task runs, so the project's allow list needs no new site. The
checked build's smoke test asks for both versions and for `uv python find '>=3.12'`. A receiver with Docker worker updates on rebuilds the
image by itself once this Dockerfile reaches it; otherwise run `provision.py --build`.
