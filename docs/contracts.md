# Contract rehearsal

Hub 1.177.0. P1 CONTRACTS of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

Before you approve a change to an API or schema, the hub says which other projects it breaks and which of their tests would fail.

## The files

A project that serves an API or schema keeps its contract in `contracts/provides.json`:

```json
{"endpoints": {"GET /orders/{id}": {"response": {"id": "string", "total": "number", "customer": {"name": "string"}}}}}
```

Types: string, number, integer, boolean, object, array, null, any. Nested objects are named with dots (`customer.name`). Tables or messages
can be written as endpoints the same way.

A project that uses it keeps `contracts/uses/<provider project id>.json`:

```json
{"provider": "orders-api-1a2b3c", "check": "contract",
 "endpoints": {"GET /orders/{id}": {"fields": ["id", "total", "customer.name"], "test": "tests/test_orders.py"}}}
```

`check` (optional) names one of its [scheduled tests](scheduled-tests.md) to rehearse with.

## Before approval

For a proposed change to `contracts/provides.json`, Approvals (and the [decision page](decision-inbox.md)) shows:

- **breaks**: each consumer with a removed endpoint, a removed field or a changed type it uses, with the test that relies on it;
- **unverified**: consumers found through the [project graph](project-graph.md) that have no uses file, or whose file cannot be read, or
  whose rehearsal could not run. Unverified is never counted as passed.

Projects the caller may not read are left out entirely. The check is `contracts_check(project_id, change)`, a read for keys and the portal.

## Rehearsal

`contracts_rehearse(project_id, change)` (admin) runs each consumer's named scheduled test on its own computer, on its latest revision, in a
disposable container without network, with the candidate contract laid over it at `contracts/candidate/<provider>.json`. A failed run marks
that consumer as broken; a run that could not run marks it unverified. Nothing is sent to a running service, and the runs stay out of the
consumer's schedule report and never open a repair.
