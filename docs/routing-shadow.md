# Routing shadow runs (hub 1.181.0)

Before you change where board work goes (Settings, General, Setup and routing; docs/setup-discovery.md), a shadow run shows what the change
would have done to the work the board actually handed out.

## What it does

Work Log, Routing shadow, with a project picked for that project's rules or none for the hub's. Edit the rules (the same JSON the routing
rules take: `data`, `computers`, `roles` with `prefer` and `caps`, and `caps`), pick how many days of hand-outs to replay (1 to 90) and
press Run shadow. The hub replays each recorded hand-out (the Work Log's attempts) twice, under the rules in force and under yours, and
shows:

- **Changed routes:** how many hand-outs would have gone to another route, or waited on the board, grouped by the route they move to.
- **Policy violations:** recorded hand-outs your rules would refuse, with the reason (a cloud service under "never to a cloud service", a
  computer left out, a cap).
- **Cost:** what was recorded (known cost from the cost ledger) against a low and high estimate for your rules, from each route's own
  recorded costs. A hand-out with no cost report counts as unknown, never as zero.
- **Quality:** for each route work moves to, the share of criteria it met in the newest finished model evaluation that ran it
  (docs/evaluations.md). A route no evaluation covers is labelled unknown quality, and the run suggests the changed tasks as an evaluation
  set, so you can measure the current and proposed routes on them.

A shadow run reads the hub's records only: it calls no agent or provider, hands out nothing and changes no rule. It does not know whether a
computer was asleep or a usage limit was hit at the time, so the current column is what the rules alone give.

## Adopting

Adopt these rules sets them at the run's level, and only when you press it. While a route the work moves to has unknown quality, you also
tick that you accept that. Adopting is refused when the rules at that level changed since the run (run it again), and a run is adopted
once. Breakdowns follow the leader order, so for delegation the run only reports whether your rules would refuse the recorded route.

## Operations

`route_shadow_run(proposed, project_id, days)`, `route_shadow_get(id)`, `route_shadow_list(project_id)`,
`route_shadow_adopt(id, approve, accept_unknown_quality)`. Admin operations; the run and adoption are audited.
