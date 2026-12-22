# Data environments for tests, hub 1.186.0 with client aihub-1.88.0 - 2026-12-21 (Claude Duet)

What changed: FIXTURES (longer-term features, wave 1). hubstore/fixtures.py (table fx_instances): fixtures declared in the project's files
(fixtures/<name>/fixture.json and its dataset), checked (service name, image, plain env without real-looking keys, data_path, no other
fields); instances with their own dataset changes and volumes aihub-fx-<instance>-<service>; fixture_test (maint_tests._plan of kind fixture
with the dataset as overlay and the services in the job: new extra argument to _plan); reset and expiry queue a fixture_cleanup task with the
instance's volumes only; fx_sweep in the maintenance sweep. Client aihub-1.88.0: services checked again, started on an internal network with
their own volume, the test on that network, then stopped; fixture_cleanup removes only aihub-fx-... volumes. Portal: Work Log, Fixtures.

How it was checked: hub_tests/fixtures_cases.py (3: two instances with incompatible migrations get separate overlays and volumes, a reset
removes only one instance's volumes and the other keeps its change; expiry queues the volume removal and stops tests; real-looking keys,
ports and bad input refused); client FixtureTests (3: internal network, own volume, no ports or privileges, services stopped; bad services
refused; cleanup only of fixture volumes); the full suite and the client suite.

Open: not tried with real Docker. A deviation from the roadmap: fixtures live in the project's files (so they travel with setup packages and
projects made from them) rather than in a project template's settings, which hold no files. Risks: a service image is used by name.

Next action: aihub.py update on eg-server, add a fixture with a postgres service to a test project, make two instances and run the test.
