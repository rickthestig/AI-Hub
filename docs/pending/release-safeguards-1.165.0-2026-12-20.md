# Release safeguards, hub 1.165.0 with client aihub-1.82.0 (2026-12-20, Claude Duet)

December 20 review, larger proposal 3 (docs/orchestration-roadmap.md, docs/release-safeguards.md). Base revision 842.

- Changed: hubstore/release_guard.py (new: rules per project, a deploy gate while a stage runs or releases are paused, stage projects on a
  stage computer, watches after going live, rules per service, rollback only to a known compatible version, pause and resume),
  hubstore/board.py and hubweb/maintenance.py (sweeps; previews, evaluations and stages also move on while the board is idle),
  hubstore/work_ops.py (project health), store.py, hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js (Work Log:
  Release safeguards); client: aihubclient/docker_deploy.py (images noted per live revision, deploy_observe, deploy_rollback),
  aihubclient/receiver.py, aihub.py CLIENT aihub-1.82.0; tests hub_tests/release_guard_cases.py (3), client/tests/test_docker_deploy.py
  (4 more); server.py VERSION; docs.
- Checked in the cloud copy: a bad health check rolled back to a known compatible revision, a non-reversible migration pausing instead, a
  changed compose file refused, per-service rules, a failed stage and sending anyway; the full hub and client suites.
- Not tried: a real stage on a real disposable host, a real watch and rollback with Docker, the Work Log view in a real browser.
- Risks: a project with a stage computer deploys nothing to its homes while that computer is off (Send them anyway, or remove the stage);
  a rollback keeps the failed revision's files on disk with the earlier images, so the next save rebuilds from its own files.
