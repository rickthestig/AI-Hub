# Project OpenCode workers

This optional receiver mode runs one OpenCode server per board attempt. Two simultaneous attempts have separate checkouts, networks and session passwords, even when they work on the same project. It uses the existing board, Docker profiles, leases and patch review flow. It adds no GitHub Actions, scheduled builds or deployment jobs.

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

2. Use an existing Vibe Bridge reachable by the gateway over HTTPS. A loopback URL inside a container refers to that container. Set VIBE_BASE_URL to the trusted bridge URL ending in /v1. DEEPRELAY_BASE_URL defaults to https://api.deeprelay.ai/v1. Configure VIBE_KEY_FILE and DEEPRELAY_KEY_FILE in the receiver's service environment as absolute paths to separate, read-only key files accessible to the receiver UID. Keep keys outside the project and build context. Do not put actual keys in the Hub settings, job prompt or client configuration.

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

Try a small read-only task that reports the first heading of README.md, then a big task using Vibe. Verify the answer, review and removal of the temporary services and network. Provider calls can incur charges. The gateway and worker each have separate CPU and memory limits in compose.yaml in addition to the project's build limits.

A worker leaves its optional report in /task/out/report.txt (16,000 bytes maximum) and the existing Hub patch format in /task/out/hub-changes.patch (2,000,000 bytes maximum). These files are read only after the worker stops. Changes made solely in the checkout remain on the receiver. OpenCode does not receive a Docker socket or a general command bridge into the sibling container. Tests that require a tool absent from the worker image must run separately. Failure to start the stack fails the attempt without falling back to a host agent.

The stack is temporary. After an abrupt receiver shutdown, inspect leftover huboc Compose projects and networks before reuse. The default worker image trusts the configured model for unattended commands inside the container. Use isolated hosts for untrusted workloads.

## Server handoff

Use the same service account, local Docker engine and environment as the receiver. Keep its credentials outside the repository. Run from the root of the trusted release. The default command checks prerequisites without contacting a model. The build option downloads images. Each optional smoke test sends a disposable random marker to the selected model and can incur charges.

    python3 deploy/opencode/provision.py --build
    python3 deploy/opencode/provision.py
    python3 deploy/opencode/provision.py --smoke deeprelay/deepseek-v4.1-flash
    python3 deploy/opencode/provision.py --smoke vibe/glm-5.3
    python3 deploy/opencode/provision.py --smoke vibe/mistral-large-4

Each smoke test checks only the selected provider. A DeepRelay probe can run before Vibe Bridge is available. OpenCode selects deeprelay/deepseek-v4.1-flash. The gateway sends deepseek-v4.1-flash to https://api.deeprelay.ai/v1. OpenCode uses Docker DNS at http://gateway:8080/deeprelay/v1. Keep desktop MCP commands, drive-letter paths and loopback endpoints out of the worker. Full receiver readiness still requires both providers.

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
