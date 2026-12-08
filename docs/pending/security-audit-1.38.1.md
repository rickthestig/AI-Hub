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
