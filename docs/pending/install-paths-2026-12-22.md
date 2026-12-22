# Installing, updating each kind of install, and a second computer (2026-12-22)

Faults found by the install audit of hub 1.226.0. Text in the guides says "hub 1.232.0" for what is new here: correct it if the release gets another number.

## What changed

1. **Add a computer.** The button gave a lone `aihub.py`, which cannot run `setup` (its commands live in `aihubclient/`) and said "run setup, then update". It
   now gives `/client/aihub-client.zip`: the whole client pointed at this hub, no key, a README.txt with the line for Windows, macOS and Linux. Same guard as
   `/client/aihub.py` (portal, co-owner, demo visitor; computers' keys and anonymous callers get the same refusal). A lone `aihub.py` with no key says where to
   get the ZIP; with a key it fetches its modules as before. The key ZIP's README, the page's steps, README and SETUP.md say the same.
2. **Updates know the install.** New update.json keys `kind` (docker, host), `layout` (package, source), `host_config`; `configure --kind package|domain|host`;
   setup.py writes them (`deploy/setup/record.py`). Without them nothing changes for a packaged install. A source folder updates from the release's source, not
   the package, and compares with a record setup.py makes (or, without one, the release it came from). A domain install without the setting stops before it
   changes anything and names the command. `updater/host_stack.py` updates a hub without Docker: stop (its systemd entry, or the person), copy the data folder,
   install, start, check, put back on failure. The root's `MANIFEST.sha256` (revision 307's files) and `SOURCE.json` are old and no longer believed for a source install; the two files stay until the owner removes them. Each package still makes its own.
3. **Settings of a hub without Docker** may live in `~/.ai-hub/config.json`. `deploy/host/config.json` still counts and comes first; a copy is kept beside the data.
4. **A hub without Docker started from another folder** (as its own systemd entry does) stopped at once with "Directory 'static' does not exist". Fixed.
5. **Other computers.** `AI_EXTRA_HOSTS` / `extra_hosts` (empty by default) adds names the MCP endpoint answers to; doctor asks the MCP path too and explains a 421,
   and so does the MCP bridge. New guide docs/other-computers.md (Tailscale route, own proxy, 421, plain HTTP).
6. **Files of a hub without Docker**: data folder 700, database and backups 600 at each start, umask 077 while it runs. Docker is untouched.
7. **Package**: all guides and release notes, setup.py, deploy/setup, deploy/standalone, compose.standalone.yaml. The build stops at a dead link. orchestration-roadmap.md no longer ships.
8. **Recovery key**: the last screen of first-run setup and the setup guide's backups step say to write it down and link to Settings, Security. Encryption, restores and start_from.py's refusal are unchanged.

## Files

client/aihub.py, client/aihubclient/{cli,agents}.py, client/SETUP.md, device_bundle.py, server.py, static/index.html, hubweb/{extra_hosts (new),setup_guide,setup_page}.py,
update.py, UPDATING.md, updater/ (host_stack.py new) and their copies in release/template, setup.py's deploy/setup/ (record.py new), deploy/host/, deploy/standalone/, compose.standalone.yaml,
release/build_package.py, release/README.md, release/template/{README.md,compose.yaml,env.example}, README.md, .gitignore, builtin/projects.json, docs/{other-computers (new),setup-guide,security-overview,
file-editor,demo-hub,test-gate}.md, tests: hub_tests/install_paths_cases.py (new), hub_tests/setup_cases.py, client/tests/test_client_{split,reshape}.py, updater/tests/test_installs.py (new). Not deleted, but no longer used: MANIFEST.sha256 and SOURCE.json at the root.

The live hub's compose.yaml, Dockerfile, .dockerignore and deploy/home-deploy.py are not touched.

## Checks

- hub_tests/install_paths_cases.py: 14 tests, among them the page's own link to an enrolled, pushed project in an empty HOME, and a real hub without Docker updated, rolled back and asked under other names.
- Client 721 tests pass. Updater suite passes. Whole suite 2536 tests: the 7 known EndToEnd failures of this environment, no others.
- The package was built and its install, setup, help and security tests run inside it.

## Untried

- Real Docker (compose files were not started here), real GitHub, a real systemd user session, Windows and macOS, and the Tailscale steps.

## Risks

- A hub without Docker whose data folder was read by another account (a backup program, say) shuts it out from the next start.
- An update of a hub with `AI_HUB_DATA` set to a folder still does not copy that folder (as before; UPDATING.md now says so).
- update.py from before this release refuses an update.json that holds `kind` or `layout`; only going back to such a version by hand meets this.
