# Portable installation checks, hub 1.166.0 with client aihub-1.83.0 (2026-12-20, Claude Duet)

December 20 review, larger proposal 4 (docs/orchestration-roadmap.md, docs/install-checks.md). Base revision 844.

- Changed: hubstore/install_check.py (new: the map of needs for a computer from this hub's setup, a starter or a profile file; rehearsals
  and their comparison), hubstore/tasks.py (a restricted computer can take a rehearsal, which belongs to no project), store.py,
  hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js (Work Log: Installation check); client:
  aihubclient/rehearsal.py (new: the probe in a blank folder with a guard on every connection, `aihub.py rehearse`), receiver.py, cli.py,
  cli_parser.py, aihub.py CLIENT aihub-1.83.0; tests hub_tests/install_check_cases.py (2), client/tests/test_rehearsal.py (5);
  server.py VERSION; docs.
- Checked in the cloud copy: the map (providers, folders, secret names, GPU, Docker, where work goes with no_cloud), a rehearsal that fails
  on a missing need and an unexpected connection, one that passes CPU-only and offline, an older client skipping it; the client's guard
  refusing a real connection to an outside host while loopback works; the full suites.
- Not tried: a rehearsal on a real blank computer, the Work Log view in a real browser.
- Risks: the guard covers connections this client's own process makes; a program it starts (docker, nvidia-smi) talks only to local
  sockets here, but its own network use is not watched.
