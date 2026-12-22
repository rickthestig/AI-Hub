# Data environments for tests (hub 1.186.0, client aihub-1.88.0)

Tests often need data and a service or two, such as a database with a few rows. Fixtures give each piece of work its own private copy, so
two agents testing two migrations never write where the other reads.

## Declaring a fixture

In the project's files:

```
fixtures/shop/fixture.json
fixtures/shop/customers.csv
fixtures/shop/orders.sql
```

`fixture.json` names a version and the disposable services, for example:

```
{"version": "3", "services": [{"name": "db", "image": "postgres:16",
  "env": {"POSTGRES_PASSWORD": "synthetic", "POSTGRES_DB": "shop"}, "data_path": "/var/lib/postgresql/data"}]}
```

The other files in that folder are the synthetic dataset. A service takes a name, an image, plain settings and the folder where it keeps its
data, nothing else: no ports, no host paths, no privileges. Settings that look like real keys are refused: fixtures hold synthetic data only.
Because fixtures live in the project's files, they are versioned with it and travel with its setup package (docs/setup-packages.md).

## Instances

Work Log, Fixtures, with a project picked: make an instance of a fixture on the computer that will run the tests, with a note of what it is
for. Each instance has:

- the dataset as at the revision, and its own changes to it (an owner or a tool can change its files; nothing else sees them);
- one Docker volume per service, named for the instance alone (`aihub-fx-<instance>-<service>`).

Run the test sends the project's scheduled test (docs/scheduled-tests.md) to that computer with the instance: the dataset is laid into the
revision, the services start on an internal Docker network with no way out (no production connection), the test runs on that network, and the
services stop afterwards. Their volumes keep the instance's state for its next run.

Reset takes one instance back to its fixture: its dataset changes go and its volumes are removed on its computer. No other instance is
touched. When an instance expires (24 hours by default, 1 to 168), its volumes are removed the same way.

The computer needs client aihub-1.88.0 for services and volume removal, and Docker.

## Operations

`fixtures_list(project_id, revision)`, `fixture_instance_create(project_id, name, host, owner, hours)`, `fixture_instance_write(id, path, content)`,
`fixture_instance_reset(id)`, `fixture_test(id, schedule_id)`, `fixture_instances(project_id)`. Admin operations.
