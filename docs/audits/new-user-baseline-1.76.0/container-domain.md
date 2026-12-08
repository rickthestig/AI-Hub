# container-domain: does the Docker container work on the new user's own domain?

Method: copy of the source at `work/container-domain/`; rootless podman 6.1.4 driven through `docker compose` 5.6.1 against a private podman socket; stand-in names `hub.newuser.test`, `moved.newuser.test`, `root.newuser.test`, `www.existing-site.test` reached with SNI/Host set and the TCP connection pointed at 127.0.0.1 (ports 18841-18862). HTTPS came from Caddy's internal CA: I added `tls internal` to MY copy of `deploy/standalone/Caddyfile` and used my own Caddy as "the user's existing proxy". The whole flow was driven over HTTP by `work/container-domain/drive.py` (first-run setup with password + TOTP, sign-in, portal assets, portal RPC, device ZIP, device key API, MCP initialize + tools/list + tools/call, OAuth register/authorize/token, discovery documents). The live hub was never contacted.

Short answer: **the hub itself is domain-clean once `PUBLIC_ORIGIN` is set**. In all four shapes (own hostname through the bundled gateway; `/ai` of an existing site; domain root; `/tools/hub` of an existing site) every redirect, cookie, OAuth document, passkey option, TOTP label and device ZIP named the user's origin. The problems are around it: two of the three documented install routes do not complete, the client file the portal hands out is not rewritten, the repo root's default compose file is the author's, and anything other than `/ai` needs hand-written proxy config.

## Findings

### 1. The portal's "Download aihub.py" serves the author's hub address as the setup default (standalone / `setup.py domain` install)
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `client/aihub.py:694` (`--url` default `https://phpwizard.cc/ai`), `client/SETUP.md:5`, served unmodified by `server.py:361` (`Mount('/client',…)`); portal text `static/index.html:49` ("Download aihub.py … `python aihub.py setup`", no `--url`). Only `device_bundle.py:16` (the ZIP) and `release/build_package.py:96,99` rewrite it.
- **What a new user gets**: on a hub built from the source tree (what `setup.py domain` / `compose.standalone.yaml` builds), the portal's own Add-a-computer steps make the new computer run `python aihub.py setup` against `https://phpwizard.cc/ai`: `device_signin()` (`client/aihub.py:430-436`) posts `device_info()` (hostname, system) and the machine fingerprint there and tells the user to open the author's portal. The setup guide link shows `Portal: https://phpwizard.cc/ai/`.
- **Evidence**: `drive.py https://hub.newuser.test /ai … portal` → `GET /ai/client/aihub.py 200` / `aihub.py --url default served: https://phpwizard.cc/ai` / `SETUP.md Portal line: Portal: https://phpwizard.cc/ai/`. Same on the root-path and `/tools/hub` hubs. The device ZIP from the same hub is right: `bundle aihub.py --url default: https://hub.newuser.test/ai`. (The client was not run against the default; behaviour read from code.)
- **Control today**: none (the user must know to add `--url`; `deploy/standalone/README.md:33` mentions it only for "a copy taken from anywhere else").
- **Suggested baseline**: no default URL in the client source (require `--url` or a prompt); serve `/client/aihub.py` and `/client/SETUP.md` with the hub's own address filled in, as the ZIP does; show the full `setup --url <this hub>` command in the portal.
- **Severity**: high

### 2. Same button on the packaged (`local`) build points at `http://localhost:8080/ai` whatever the hub's address is
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `release/build_package.py:39,96,99`; `static/index.html:49`
- **What a new user gets**: hub at `https://www.existing-site.test/ai` (package + own proxy, the README's "LAN or internet access" route): downloaded `aihub.py` defaults to `http://localhost:8080/ai`, so `python aihub.py setup` on another computer talks to that computer's own localhost and fails.
- **Evidence**: `drive.py https://www.existing-site.test /ai … portal` → `aihub.py --url default served: http://localhost:8080/ai`, `SETUP.md Portal line: Portal: http://localhost:8080/ai/`; ZIP from the same hub: `https://www.existing-site.test/ai`.
- **Control today**: none (`--url` by hand).
- **Suggested baseline**: as finding 1.
- **Severity**: medium

### 3. `setup.py local` cannot build: `release/build_package.py` stops twice on this source revision
- **Kind**: device-specific (needs files only the author has) 
- **Mode**: both
- **Where**: `deploy/setup/option_local.py:22` (calls `build_package.py <out>` with no `--images`); `release/build_package.py:69-74` and `:137`; `hub_tests/conversations_cases.py:61`
- **What a new user sees**: `python setup.py local` → traceback `RuntimeError: README.md shows images the package lacks: docs/images/architecture.svg, … Pass --images with a folder that holds them` (the 19 images are not in the source; `release/README.md:33` says they live only in the GitHub repository). With `--images` supplied by hand it stops again: `RuntimeError: Private installation reference or credential-like string: …/hub_tests/conversations_cases.py` (line 61 holds `/home/eg/secret`, which the exporter's own scan `/home/eg/` refuses). The failed run leaves a half-made folder, and a second try answers "`<folder>` is not empty: choose another folder, or remove it first".
- **Evidence**: ran `option_local.run()` with a folder in my work dir → `rc 1` and the first traceback; `python3 release/build_package.py out --images stubimg` → the second. It built only after I made 19 stub images and edited the test file in a copy (`work/container-domain/src-patched`): both are edits a newcomer is not told to make.
- **Control today**: none.
- **Suggested baseline**: ship the README images (or skip the image check when called from setup), make the fixture path neutral, and run `setup.py local` in CI.
- **Severity**: high (breaks install)

### 4. The repo root's default compose file and `start.sh` are the author's deployment
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `compose.yaml:8,11,12,31-34` (`PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub:/data`, `./web-token`, external network `server_default`); `start.sh:4-5`, `start.ps1` (plain `docker compose up`, then service `init`, which this file lacks); `README.md:5,29-30`; `deploy/aihub-compose.service:8-12` (`/home/eg/server/...`); `deploy/home-deploy.py:177`
- **What a new user gets**: none of the three `setup.py` options uses `compose.yaml` (`host` → `deploy/host`, `local` → package's own compose, `domain` → `compose.standalone.yaml`). But the natural commands in the source root pick it: `docker compose up -d --build --wait` → `network server_default declared as external, but could not be found`; `sh start.sh` then → `no such service: init`. If they supply what it asks for (network, data folder, `web-token`), the hub runs as the author's site: no first-run setup, portal sign-in off, and every identity value is the author's.
- **Evidence**: with only the bind path and network name changed in a copy: discovery `{"issuer":"https://phpwizard.cc/ai","authorization_endpoint":"https://phpwizard.cc/ai/oauth/authorize",…}`, `login_status` → `"rp_id":"phpwizard.cc","origin":"https://phpwizard.cc"`, `hub_status` warning `Portal sign-in is off: the portal is protected only by the proxy login`. Image run with no `PUBLIC_ORIGIN` at all: `https://phpwizard.cc/ai phpwizard.cc https://phpwizard.cc/ai` (issuer, RP ID, client URL; `hubstore/identity.py:22`).
- **Control today**: env var only (`PUBLIC_ORIGIN`), and the file sets it to the author's.
- **Suggested baseline**: move the author's file out of the default name (`deploy/author/…`), make the default refuse to start without `PUBLIC_ORIGIN` instead of falling back to `DEFAULT_ORIGIN`, and remove or fix root `start.sh`.
- **Severity**: high

### 5. The image `setup.py domain` builds carries the author's deployment files and notes
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `Dockerfile:5` (`COPY . .`) with `.dockerignore` (no docs/deploy exclusions)
- **What a new user gets**: `ai-hub-standalone:local` (184 MB, uid 1000) holds `AI_CONTEXT.md`, `docs/history.md`, `docs/pending/*`, `compose.yaml`, `deploy/HOME_DEVICE.md`, `deploy/aihub-compose.service`, `deploy/home-deploy.py`, `release/build_package.py`, `README.md`: author's domain, paths, host names and work log. Not served to browsers except `client/` (finding 1).
- **Evidence**: `podman exec cdom-a-ai-hub-1 sh -c 'cd /app; grep -rIlE "phpwizard|/home/eg|/mnt/files|server_default" .'` → 16 files (list above plus `client/SETUP.md`, `client/aihub.py`, `hubstore/identity.py`, `hub_tests/conversations_cases.py`, `docs/postgres-and-standby.md`). The package image (279 MB, has git) has one hit: `docs/postgres-and-standby.md:140` (`server_default`).
- **Control today**: none.
- **Suggested baseline**: build the standalone image from the same allowlist as the package.
- **Severity**: medium

### 6. `domain` and `local` build two different hubs
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `Dockerfile` vs `release/template/Dockerfile:3`; `deploy/standalone/init.sh` vs `deploy/init.py:38`
- **What a new user gets**: `domain`: no `git` in the image (the package installs it for the Git link), no built-in projects seeded (`list_projects` → `[]`; the package returned `builtin-ai-hub-agent-kit` …), unpatched defaults (findings 1, 4), data folder mode 755 / database 644 (package: 700 / 600).
- **Evidence**: `podman exec … which git` empty on A, `/usr/bin/git` on B; `device remote/rpc list_projects` `[]` on A vs the two built-in projects on B; `ls -la /data` in each.
- **Control today**: none.
- **Suggested baseline**: one image and one init for both; the gateway is the only difference.
- **Severity**: medium

### 7. The URL path is `/ai` unless the user writes their own gateway
- **Kind**: owner-remnant (the `/ai` prefix) / not-controllable
- **Mode**: both
- **Where**: `PUBLIC_PREFIX` read at `hubweb/oauth_store.py:7`, `hubweb/portal_login.py:8`, `device_bundle.py:10`; not passed by `compose.standalone.yaml:26-34` or `release/template/compose.yaml:21-29`; `/ai` literal 25 times in `deploy/standalone/Caddyfile`, 8 in `deploy/nginx.conf.template`, 31 in `deploy/ai-hub.subfolder.conf.template`; `deploy/host/serve.py:17`; `deploy/standalone/init.sh:22`, `deploy/init.py:40` (printed URL); `device_bundle.py:8` and `release/build_package.py:39` (`CLIENT_DEFAULT`); `option_domain.py` never asks.
- **What a new user gets**: the hub code is path-clean. With `PUBLIC_PREFIX=` (root) and `PUBLIC_PREFIX=/tools/hub`, run by hand with my own Caddy routes, everything was right: cookie `Path=/` and `Path=/tools/hub`, issuer `https://root.newuser.test` / `https://www.existing-site.test/tools/hub`, MCP resource, `WWW-Authenticate`, setup redirect, ZIP client URL; portal pages use only relative URLs (`absolute refs: []`, no `/ai` literal in any served script). But no shipped file lets them choose it: they must edit the compose file and write the whole route table (`/mcp`, `/remote/→/api/`, the two root `/.well-known/…/<prefix>` paths) themselves.
- **Evidence**: `work/container-domain/r-out.txt`, `t-out.txt`.
- **Control today**: env var only, plus hand-written proxy config.
- **Suggested baseline**: a `AI_HUB_PATH` line in `.env` that both compose files pass and both gateway templates use; ask it in `setup.py domain`; default could stay `/ai`.
- **Severity**: medium

### 8. Mounting the hub in an existing site: the only template is the author's SWAG file
- **Kind**: device-specific
- **Mode**: both
- **Where**: `deploy/ai-hub.subfolder.conf.template` (`/config/nginx/proxy.conf`, `/config/nginx/.htpasswd`, `auth_basic "AI Workspace - existing SWAG login"`, `REPLACE_WITH_WEB_TOKEN`, "240s on this server"); package README "LAN or internet access" (one sentence, "TLS setup isn't included"); no `setup.py` option
- **What a new user gets**: no documented route for "part of my existing site". The package behind my own proxy did work with only `AI_HUB_ORIGIN` set, but the user has to find out for themselves that (a) `/.well-known/oauth-authorization-server/ai` and `/.well-known/oauth-protected-resource/ai/mcp` at the site root must be forwarded too, and (b) the proxy must keep the Host header (finding 9).
- **Evidence**: shape B run: all steps 200 with origin `https://www.existing-site.test`; my proxy config is `work/container-domain/siteproxy/Caddyfile`.
- **Control today**: n/a (docs).
- **Suggested baseline**: a generic nginx and Caddy snippet for "behind your own proxy", without SWAG paths or the Basic-login stage.
- **Severity**: medium

### 9. MCP host allowlist: the user's domain works, but only when the proxy forwards the public Host
- **Kind**: not-controllable (minor) / stale docs
- **Mode**: both
- **Where**: `server.py:42` (`allowed_hosts=[netloc of PUBLIC_ORIGIN,'localhost:*','127.0.0.1:*','ai-hub:8790']`, `allowed_origins=[ORIGIN]`); `deploy/standalone/Caddyfile:60-61,66`
- **What a new user gets**: the Caddyfile comment "that list names the production domain" is out of date: the list follows `PUBLIC_ORIGIN`, so the Host rewrite is not needed and nothing of the author's is accepted. Direct test on the package gateway: `Host: www.existing-site.test` 200, `127.0.0.1:18851` 200, `localhost:18851` 200, `hub:8790` 200; `www.existing-site.test:443` **421**, `192.168.1.5:18851` **421**, `other.example` 421, `phpwizard.cc` 421. So a proxy on another machine that sends its upstream address as Host breaks MCP only (portal and device API ignore Host), with the bare message `Invalid Host header`. A browser-based MCP client sending `Origin: https://claude.ai` gets `403 Invalid Origin header`.
- **Control today**: `PUBLIC_ORIGIN` only (one host); no setting for extra hosts.
- **Suggested baseline**: fix the comment, document "keep the Host header", and add an optional extra-hosts setting.
- **Severity**: low

### 10. OAuth connectors: only Claude's callbacks are built in
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `hubweb/oauth_store.py:12` (`CALLBACKS=('https://claude.ai/…','https://claude.com/…')`), `:27` (`AI_OAUTH_REDIRECTS`); neither compose file passes that variable; documented only in `docs/design.md:97`; error text and pages say "start again from Claude" (`hubweb/oauth_web.py:84,96`)
- **What a new user gets**: any other app with an https callback is refused: `register non-Claude https redirect: HTTP 400 {"error":"invalid_redirect_uri","error_description":"Redirect URIs must be Claude callbacks or loopback addresses"}`. To allow one they must add a variable to the compose file by hand. The flow itself is right on the user's domain (register 201, authorize, token 200, `iss=https://hub.newuser.test/ai`, a foreign `resource` refused with the user's own URL in the message).
- **Control today**: env var only, not wired into the shipped compose files.
- **Suggested baseline**: a portal setting (Apps: allowed callback addresses), or at least pass the variable through `.env`.
- **Severity**: medium

### 11. Behind the user's own proxy every sign-in attempt counts as one address
- **Kind**: wrong-default
- **Mode**: both (worse on a multi-user hub)
- **Where**: `deploy/nginx.conf.template:19,25,32,40,46` (`X-Real-IP $remote_addr`); rewritten into the secrets volume on every start (`deploy/init.py:33`), so an edit does not last; `hubweb/login_creds.py:14`
- **What a new user gets**: five wrong passwords from anyone lock password sign-in for everybody for ten minutes.
- **Evidence**: six attempts through my site proxy, each claiming a different client address: attempts 1-5 `403 Sign-in failed`, attempt 6 `429 Too many failed attempts. Try again in 600 seconds.`; `select ip,count(*) from login_ip_failures` → `[('10.89.1.4', 5)]`. (Under rootless podman the collapsed address is podman's forwarder; under Docker it would be the user's proxy. The collapse itself follows from the template.)
- **Control today**: none.
- **Suggested baseline**: a "trusted proxy" setting so the gateway keeps a forwarded address from the user's proxy.
- **Severity**: medium

### 12. `GET /ai` (no slash) behind the user's proxy redirects to `http://<host>:8080/ai/`
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `deploy/nginx.conf.template:13-14`
- **Evidence**: `GET https://www.existing-site.test/ai` → `302 Location: http://www.existing-site.test:8080/ai/` (wrong scheme and port).
- **Control today**: none. **Suggested baseline**: `absolute_redirect off;`. **Severity**: low

### 13. Changing the domain later is undocumented
- **Kind**: not-controllable (docs)
- **Mode**: both
- **Where**: `hubstore/identity.py:3` ("read once when the hub starts, because it is the OAuth issuer and the passkey RP ID"); no "move" section in any README
- **What happens** (ran it: `.env` changed from `hub.newuser.test` to `moved.newuser.test`, `up -d`): password + TOTP sign-in works, the old browser session, device key, MCP and the old OAuth access token all still work on the new name, and discovery names the new one. What breaks: the old name is no longer served at all (`000`), so every enrolled client's saved URL is dead until `setup --url` is run again or its config edited; connector apps hold the old MCP URL and must be added again; passkeys are bound to the old RP ID (`hubweb/login_creds.py:155` "Wrong relying party"; not run, needs a browser), so a passkey-only owner is locked out until `python -m hubweb.recover --reset-factors`; the authenticator app keeps the old name in its label.
- **Control today**: env only. **Suggested baseline**: a short "Moving to another address" section, and a warning in the portal when passkeys exist for another RP ID. **Severity**: medium

### 14. uid 1000 and data-folder ownership are fixed
- **Kind**: device-specific
- **Mode**: both
- **Where**: `Dockerfile:6`, `compose*.yaml` `user: "1000:1000"`, `deploy/standalone/init.sh:15,33,35`, `deploy/init.py:35-37`
- **What a new user gets**: with the root `compose.yaml` and a data folder not owned by uid 1000 the hub dies in a restart loop with a bare traceback: `sqlite3.OperationalError: unable to open database file` (ran it). The standalone and package stacks avoid that by running a root init step that `chown`s `/data` to 1000:1000; with `AI_HUB_DATA=/absolute/folder` that hands the user's host folder to whoever is uid 1000 on the host (not run with a bind path; read from `init.sh:35`).
- **Control today**: code constant. **Suggested baseline**: `AI_HUB_UID`/`GID` in `.env`, and a clear message when `/data` is not writable. **Severity**: low

### 15. `setup.py domain` details
- **Kind**: wrong-default (minor)
- **Mode**: both
- **Where**: `deploy/setup/option_domain.py:23-25,34`; `.gitignore`
- **What a new user gets**: no way to give the domain without a terminal (`python setup.py domain </dev/null` → "That is not a domain name", rc 1); it says ".env is ignored by sync and Docker builds" but `.gitignore` does not list `.env`; it always writes ports 80/443 on `0.0.0.0` and `https://<domain>` with no question about an existing proxy, a path or a port. The `caddy` image's `/data/caddy` folder is copied into the hub's data volume (cosmetic).
- **Control today**: edit `.env`. **Severity**: low

## Checked and fine
- **Shape A (own hostname, bundled Caddy)** on `hub.newuser.test`: build 47 s; `init show` prints `Create your sign-in at https://hub.newuser.test/ai/`; http → `308 https://hub.newuser.test/`; `/` → `302 /ai/`; setup → `{"done":true,"redirect":"https://hub.newuser.test/ai/oauth/portal?next=/ai/"}`; cookie `__Secure-aihub_session; HttpOnly; Max-Age=43200; Path=/ai; SameSite=strict; Secure` with no Domain attribute; TOTP label `AI Hub (hub.newuser.test)`; passkey options `rp_id: hub.newuser.test`; all four discovery paths name `https://hub.newuser.test/ai`; `WWW-Authenticate: Bearer resource_metadata="https://hub.newuser.test/ai/.well-known/oauth-protected-resource"`; MCP with a device key and with an OAuth token: initialize, tools/list (59 tools), tools/call all 200; device ZIP (`aihub.py` default, SETUP.md, README) all the user's URL.
- **Shape B (existing site, `/ai`, package + own proxy)**: the same list, all on `https://www.existing-site.test`.
- No `phpwizard` in any response of either hub except the two `/client/` files of finding 1; no absolute asset URL in the portal; CSP uses only `'self'`.
- Origin/CSRF checks follow `PUBLIC_ORIGIN`: portal RPC with a foreign or missing Origin → `403 Invalid web request origin`; sign-in and setup posts with a foreign Origin → `403 Bad origin`.
- Container hygiene: runs as uid 1000, root filesystem read-only (`touch /app/x` → `Read-only file system`), `cap_drop: ALL`, `no-new-privileges`, healthcheck goes healthy, hub port never published, standalone gateway publishes only the ports from `.env`; package gateway binds 127.0.0.1 by default.
- Secrets: web token and setup code live only in the `secrets` volume (mode 0400 for uid 1000 in standalone); the setup code is printed only by `init show` / `init.py --show-login` (address + code, no token, no password); no default login; setup closes once a sign-in exists and a registration window is needed before any app can register (`403` when closed).
- `build_package.py` does rewrite the author's address in the package (`DEFAULT_ORIGIN='http://localhost:8080'`, `LEGACY_LINKS=[]`, MCP host `hub:8790`) and refuses private strings, when it runs at all.

## Could not test
- Let's Encrypt issuance on a real name, ports 80/443, HTTP/3: no public DNS or privileged ports; Caddy's internal CA stood in.
- Passkeys (create, sign in, behaviour after a domain change, `__Secure-` cookie handling) in a real browser: only the options JSON and the server code were checked.
- A real Claude / claude.ai connector against the stand-in domain: the OAuth flow was driven with a loopback redirect instead.
- Real Docker (rootful): the socket is not available to this user; rootless podman with the docker-compose plugin was used. Address handling (finding 11) and folder ownership (14) differ in detail there.
- `deploy/ai-hub.subfolder.conf.template` inside a real SWAG container: it needs SWAG's `/config/nginx/*` includes; read only.
- `start.ps1` / Windows, and the `aihub.py setup` client run against the hubs (the client was not run, to keep it away from its default address; the device API it uses was called directly).
- Emails/notification links: no mail or push target was configured, so no outgoing link was produced.

## Cleanup
Removed: all `cdom-*` containers, volumes and networks, the buildkit container and its state volume, the five images I built, and the `caddy`, `nginx` and `buildkit` images pulled during the run; my podman API service is stopped. Left in place: the images that were there before (`php` ×2, `kali-rolling`) and one untagged image labelled for another agent's project (`ghbuild`, `f50e383abee2`).
