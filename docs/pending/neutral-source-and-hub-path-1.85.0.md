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
