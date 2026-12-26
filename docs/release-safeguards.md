# Release safeguards (hub 1.165.0, client aihub-1.82.0)

The December 20 review (docs/orchestration-roadmap.md, larger proposal 3) asked for staged promotion, a monitored observation window and
per-service rollback rules on Docker deploy targets, starting with a disposable host, and to restore only a known compatible version,
otherwise to pause for the owner.

Set them per project in the Work Log (pick the project, Release safeguards) or with `release_rules_set`. They apply to homes that run the
project in a Docker stack (docs/deploy-targets.md).

## Staged promotion

Pick a stage computer: one that allows Docker deploys, ideally a disposable host. Each new revision first runs there as a stage of its own:
the hub copies the revision's files into a stage project and the computer starts it like a preview (every port only on 127.0.0.1, with
`AIHUB_PREVIEW=1` and `AIHUB_SYNTHETIC_DATA=1`; client aihub-1.81.0 or later). Meanwhile the deploy to the project's home computers waits,
like a deploy held by the checks before going live. When the stage starts healthy, the homes get the revision; when it fails, they keep
what they run and you get an alert. A newer save replaces a stage that has not finished. Each stage is taken down with its volumes and its
project deleted once it answered. Send them anyway sends the waiting deploys without a stage.

## Observation window

With 1 to 120 minutes set, a home that went live watches its stack for that long (`deploy_observe`, client aihub-1.82.0). A service that is
unhealthy or not running at two looks in a row, 15 seconds apart, ends the watch. A revision that passed its watch on a home is known
good there. An older client skips the watch; the release then reads Not watched and is not counted as known good.

## Rules per service

Each service that turns unhealthy gets its rule (the default for the rest): rollback, pause or ignore. Any pause wins; all ignore keeps
the revision and says so.

A rollback goes only to a known compatible version: the newest revision that passed its watch on that home, when the failed revision has
the same compose file and the same data schema. A project states its schema in `deploy/release.json`:

```json
{"schema": 3, "reversible": false}
```

A revision that changes the schema and does not say `"reversible": true` cannot be rolled back over, because the earlier version might not
read the data. The computer then puts back the images it noted for that revision (`deploy_rollback`, `.aihub/docker-history.json` keeps the
last five revisions) and confirms each service runs one of them and is healthy, as after a failed start.

With no known compatible version, a pause rule, or a rollback that cannot be confirmed, releases pause: the version that runs stays as it
is, new saves wait, project health and an alert say why, and Resume releases (`release_resume`) lets the waiting deploys go.

Where [New errors after a deploy](new-errors-after-a-deploy.md) is on for a project (hub 1.278.0), what the safeguards say of a revision also names
how many new errors its log has. The safeguards decide nothing from them.

Admin calls: `release_rules_get`, `release_rules_set`, `release_status`, `release_resume`, `release_send_anyway`.
