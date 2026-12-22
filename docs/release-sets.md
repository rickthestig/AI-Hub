# Coordinated releases (hub 1.187.0)

When several projects (services) have to be released together, a release set gives you one plan and a rehearsal of it before anything
deploys.

## The plan

Work Log, Release set: name the plan, tick two to twelve projects and Make the plan. The hub orders them so that every project another one
uses comes first (from the project graph and contract files, docs/project-graph.md and docs/contracts.md), and shows per step:

- the revision to release and the one it replaces (the newest that went live and passed its observation, docs/release-safeguards.md);
- the owners: the hub owner and the project's maintainers;
- the compatibility window: whether every user of its contract still finds the fields it reads;
- the rollback limit: a revision that changes the data schema in deploy/release.json without `"reversible": true` cannot be rolled back over;
- the gates and Git actions that already apply (release safeguards, checks before going live, the Git link) and the scheduled test a
  rehearsal runs.

Making a plan with the same name again makes the next version; older versions never change.

## Rehearsing it

Rehearse runs the steps in order, one at a time, each with that project's scheduled test on the step's revision. It deploys nothing.

- A step that cannot be rolled back waits for an owner's Go ahead or Stop here before it runs.
- When a step fails, every later step is stopped and never runs; the earlier steps' runs and results are kept as evidence.
- A step runs once per rehearsal and a plan version has one rehearsal at a time, so nothing is launched twice.

Real deploys stay with each project's own gates and Git actions.

## Operations

`release_set_plan(name, projects)`, `release_set_get(id)`, `release_sets()`, `release_set_rehearse(id)`, `release_set_decide(id, step,
decision)`. Admin operations; plans, rehearsals and decisions are audited.
