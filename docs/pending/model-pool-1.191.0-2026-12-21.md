# Model pool, hub 1.191.0 - 2026-12-21 (Claude Duet)

What changed: MODEL-POOL (longer-term features, wave 3). hubstore/model_pool.py (tables mp_hosts, mp_loaded, mp_requests; meta model_pool):
consent per computer, hosts from setup_found reports and setup_limits, placement preferring loaded models then room, routing rules'
allowed computers, interactive before maintenance, moves on a lost or paused host in model_pool_tick (maintenance sweep mp_sweep), no cloud
fallback. route_rules.RANK_HOOKS: rank is now place*10 plus hooks (0 to 9); the pool's hook prefers a local route where its model is loaded.
Portal: Work Log, Model pool.

How it was checked: hub_tests/model_pool_cases.py (3: two requests share one loaded model, a missing model waits and names no cloud, the
board hook ranks a loaded route first; a lost host's private work moves to the other allowed host, with only the lost host allowed it waits
and is placed when the host returns; maintenance waits behind interactive work, consent and pause count, the pool off, wiring); the full
suite.

Open: not tried with real GPU hosts; the pool knows what it placed, not what a person loaded by hand. Risks: route ranks changed scale
(place*10), only compared within the board's sort.

Next action: share two GPU computers and send two requests for one model.
