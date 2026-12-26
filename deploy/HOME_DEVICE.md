# eg-server home device

Project `ai-workspace-hub-6e1994` is linked to `Home agent · eg-server`. The user service `aihub-agent.service` polls every 15 seconds and runs with lingering enabled (boot and logout). Keep `/home/eg/server/ai-hub-home` clean; edit in a separate checkout and push there. Production source is `/home/eg/server/ai-hub`; its database remains `/mnt/files/.ai-hub/hub.sqlite3`.

## Deployment pipeline

The local pinned `/home/eg/server/ai-hub-home-deploy.py` performs these steps under an exclusive lock:

1. Copy only manifest files into a separate snapshot, verifying hashes and rejecting unsafe paths and symlinks. Ignore untracked files. Reject Compose infrastructure changes for manual review. Run the application suite, deployment regression tests and JavaScript syntax validation.
   Then the portal layout check (`portal_tests/layout_check.py`): every view of the candidate in headless Chromium at desktop and phone width, dark and light, failing on script errors, failed requests, sideways scrolling, squeezed or off-screen controls and overlapping controls. It runs in a container of the image named by `AIHUB_PORTAL_CHECK_IMAGE`, or without one with the Python named by `AIHUB_PORTAL_CHECK_PYTHON`, and saves screenshots to `/home/eg/server/ai-hub-layout/rN`; without either variable it is skipped with a note, and `AIHUB_PORTAL_CHECK=required` makes a skip refuse the deploy.
2. Build once as `ai-hub:candidate-rN`. Resolve its immutable image ID; use that ID for staging and promotion.
3. Back up SQLite consistently, then copy that backup into temporary staging data. Remove production device keys, homes and queued tasks from the clone. Generate an independent web token. Start `ai-hub-staging` on the internal-only `ai-hub-staging-private` Docker network with no published ports, using only temporary data/token mounts. The real database directory and real web-token are never mounted into staging.
4. Smoke-test health; exact copied project inventory; a staging-only device key creating a checkpoint and reading it back; skill publication and retrieval; authenticated web UI and JavaScript content; unauthenticated RPC rejection with 401. Remove the staging container, network and temporary files. Any staging or cleanup failure aborts before changing production files or container.
5. Save a fresh production source/SQLite backup and tag the actual currently running image for rollback. Copy the verified source to production, retag the tested image ID as `ai-hub-hub`, and recreate only the hub service with `--no-build --pull never`. Confirm that the running image ID matches the candidate and wait up to 120 seconds for healthy status.
6. On promotion failure, restore the previous source tree, retag the previous image and recreate it without rebuilding. Verify rollback health. The live database is never restored, including writes made after the backup. Report the deployment as failed even when rollback succeeds. If rollback also fails, report it explicitly with the backup location.

Successful deployments atomically update `/home/eg/server/ai-hub-deployed.json` with revision, manifest, exact image ID, staging result and backup details. Backups live in `/home/eg/server/ai-hub-deploy-backups/` and contain private data/credentials; never upload them. Since 2026-12-08 that path is a link to `/mnt/files/ai-hub-deploy-backups` (the 4 TB drive), because about 1.5 GB per deploy had filled the main drive. After a deploy goes live the script keeps the newest 30 backups (`KEEP_BACKUPS`) and removes older ones; it only removes folders with its own name pattern, and a failed deploy removes nothing. Candidate and rollback image tags are retained for diagnosis; they are not pruned.

Source for the pinned action is `deploy/home-deploy.py`. Project uploads do not automatically replace the pinned copy. Review and deliberately install changes to it. `--stage-only` runs validation/build/staging without promotion. The isolated `ai-hub-test-runtime` image supplies test dependencies and Git; review it when requirements change. Staging itself always runs the candidate image and its actual dependencies.

## Enabling the portal layout check (one time, on eg-server)

Needs the pinned script from this revision or later (install it as above).

**In a container (hub 1.282.0, the safer way).** The candidate's code then never runs as a program of this computer: the container has no network, sees the candidate read only and can write only the screenshots. From `/home/eg/server/ai-hub`:

```
docker build -f deploy/portal-check/Dockerfile -t ai-hub-portal-check .
```

Then give the deploy its environment as below with `Environment=AIHUB_PORTAL_CHECK_IMAGE=ai-hub-portal-check` in place of the Python line. Build the image again when `requirements.txt` changes. When both variables are set the image is used.

**With this computer's own Python.**

```
python3 -m venv /home/eg/server/portal-check-venv
/home/eg/server/portal-check-venv/bin/pip install -r /home/eg/server/ai-hub/requirements.txt playwright uvicorn
/home/eg/server/portal-check-venv/bin/playwright install chromium   # or point AIHUB_CHROMIUM at a system Chromium
/home/eg/server/portal-check-venv/bin/python /home/eg/server/ai-hub/portal_tests/layout_check.py   # expect "passed"
```

Then give the deploy its environment (`systemctl --user edit aihub-agent.service`):

```
[Service]
Environment=AIHUB_PORTAL_CHECK_PYTHON=/home/eg/server/portal-check-venv/bin/python
Environment=AIHUB_PORTAL_CHECK=required
```

and `systemctl --user restart aihub-agent.service`. Leave out the `required` line to let deploys continue when the check cannot run.

## Recovery and operation

- Status: `systemctl --user status aihub-agent.service`.
- Logs: `journalctl --user -u aihub-agent.service`; failed task results also include diagnostics.
- Retry a deployment with a `run` task named `deploy`, or run the pinned script locally. Syncing an already-pulled revision skips after-pull commands, including after a failed deployment.
- Pause: `systemctl --user stop aihub-agent.service`; disable startup with `systemctl --user disable aihub-agent.service`.
- Remove the home link: from the home checkout, run the dedicated client with `AIHUB_CONFIG=/home/eg/.config/ai-hub-home/config.json` and `unlink`.

A crash/power loss can leave staging resources behind. Inspect them before removing `ai-hub-staging` or `ai-hub-staging-private`; the pipeline refuses pre-existing named resources. No staging ports are published. Unrelated services and the existing Codex MCP credential are preserved.

Database migrations must remain backward-compatible for code/image rollback to work with the newer database. An incompatible migration can cause rollback health checks to fail; the script reports that and never silently restores old data. All device keys currently access all projects, so writers to this project can trigger production code deployment. Queue claims may be reissued after 30 minutes; the local deployment lock prevents overlapping runs.

## Enabling connector sign-in (OAuth for Claude Duet), hub 1.15.0
1. After the deploy, copy the new locations from `deploy/ai-hub.subfolder.conf.template` (everything after the `/ai/` block) into the live SWAG conf, keeping the real web token in the existing block. `docker exec swag nginx -t`, then reload SWAG.
2. In the portal open Settings -> Sign-in and passkeys. Add a passkey and/or set a password and confirm the authenticator code. Nothing can be approved until one is set up.
3. On that page, under "Connect an app such as Claude Duet", click **Allow a new app** (it stays open for 10 minutes; new connectors cannot register themselves otherwise). Then in Claude add a custom connector with URL `https://phpwizard.cc/ai/mcp` and approve it on the page that opens. It appears in the device list as `Connector: ...`; revoke it there.
4. Check from outside: `curl -i https://phpwizard.cc/ai/mcp` returns 401 with a `WWW-Authenticate` header; `curl https://phpwizard.cc/.well-known/oauth-authorization-server/ai` returns JSON.

## Portal sign-in (hub 1.16.0): same passkey / password + authenticator as connectors, instead of the SWAG login
Order matters; every step can be undone, and nothing changes until you turn it on.
1. Deploy. Portal sign-in is OFF by default and the Status tab warns about it.
2. Portal -> Settings -> Sign-in and passkeys. Enroll a passkey and/or a password with an authenticator app.
3. Click **Test sign-in** (signs you in and brings you back), then **Require sign-in**. It refuses unless a factor is enrolled and you have just signed in.
4. Check in a private window: `https://phpwizard.cc/ai/` now shows the sign-in page (HTTP 401 first), and the old proxy token no longer works through the proxy.
5. Only now edit SWAG: remove the two `auth_basic` lines and the `proxy_set_header Authorization "Bearer ..."` line of the `/ai/` block TOGETHER, `docker exec swag nginx -t`, reload. Removing only the basic-auth lines while sign-in is off would expose the portal.
6. Locked out (lost passkey and password)? On the server: `docker exec ai-hub-hub-1 python -m hubweb.recover` turns portal sign-in off, signs everyone out and clears lockouts; add `--reset-factors` to delete all passkeys and the password. Then put the two `auth_basic` lines and the Authorization line back in SWAG if you removed them.
What now needs a recent sign-in (last 5 minutes; the portal tells you to re-verify): creating a device key or bundle, unbinding a device, changing any sign-in factor, turning portal sign-in on or off, opening the connector registration window. New connectors cannot register themselves at all unless you opened that ten-minute window first.

### Turning portal sign-in on from the server (when the SWAG prompt blocks the portal)
The portal toggle sits behind the very login it replaces, so on a locked-out or password-less site use the server: 1) in a browser open `https://phpwizard.cc/ai/oauth/portal` (it is public) and sign in with your passkey or password + code (it then redirects to `/ai/`; ignore the SWAG prompt); 2) within 15 minutes run `docker exec ai-hub-hub-1 python -m hubweb.recover --enable-portal` (refuses unless a factor is enrolled and that sign-in happened); 3) edit SWAG: delete the two `auth_basic` lines AND the `proxy_set_header Authorization "Bearer ..."` line of the `/ai/` block together, `nginx -t`, reload; 4) `https://phpwizard.cc/ai/` now shows the sign-in page. Undo: `docker exec ai-hub-hub-1 python -m hubweb.recover`, then restore the three SWAG lines.
