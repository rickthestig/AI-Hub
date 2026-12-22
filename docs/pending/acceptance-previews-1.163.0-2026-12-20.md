# Acceptance criteria and previews, hub 1.163.0 with client aihub-1.81.0 (2026-12-20, Claude Duet)

December 20 review, larger proposal 1 (docs/orchestration-roadmap.md, docs/acceptance.md). Base revision 839.

- Changed: hubstore/acceptance.py (new: criteria, marks tied to the candidate's fingerprint, prompt lines), hubstore/previews.py (new:
  preview project from the candidate, deploy target with a deploy_setup named preview, teardown, sweep in the board tick),
  hubstore/board.py (prompt lines, pop-up view, sweep), hubstore/work_log.py, hubstore/proposals.py (approvals inbox line), store.py,
  hubweb/operations.py, hubstore/admins.py, hubstore/demo.py, static/js/board.js (Acceptance criteria and Preview in the task pop-up);
  client: aihubclient/docker_deploy.py (preview setup, 127.0.0.1 ports with Docker-picked numbers, sample-data flags, addresses in the
  answer, deploy_teardown), aihubclient/receiver.py, aihub.py CLIENT aihub-1.81.0; tests hub_tests/acceptance_cases.py (2),
  hub_tests/previews_cases.py (3), client/tests/test_docker_deploy.py (4 more); server.py VERSION; docs.
- Checked in the cloud copy: the new hub and client tests; the full suite in parallel.
- Not tried: a real Docker preview on a computer (needs `aihub.py update` there to aihub-1.81.0 and Docker deploys on), the pop-up in a
  real browser, a compose file whose services publish no ports.
- Risks: a compose file that hard-codes a host port in an env var or a healthcheck URL still uses the container port inside, which is fine,
  but a service that must be reached on a fixed host port will not be; a computer that never answers the teardown keeps the stack running
  after the preview project is deleted (the doc says how to remove it).
