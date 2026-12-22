# Contract rehearsal, hub 1.177.0 - 2026-12-21 (Claude Duet)

What changed: P1 CONTRACTS. hubstore/contracts.py (table ct_runs): contracts_check (read op for keys and the portal; the hub names the caller,
hidden projects left out), contracts_rehearse (admin), diff_contracts; consumers through impact's package uses and contracts/uses files;
proposals.ITEM_EXTRAS adds `contracts` to change items that touch contracts/provides.json; decision pages show it as evidence and risk.
Rehearsal runs are maint_tests runs of kind 'contract' with the candidate at contracts/candidate/<provider>.json (REPAIR_HOWS/SIDE_HOWS).
(The hub refuses dot-folders like .aihub/ in saves, so the files live under contracts/.)

How it was checked: hub_tests/contracts_cases.py (4: a removed field names the consumer and its test in Approvals, a graph-only consumer is
unverified; a type change and a removed endpoint; a rehearsal in a container without network, readable only by that computer, failing marks
it broken, no other tasks, no repair; a restricted key sees no hidden consumer); the full suite.

Open: not tried on real projects. Risks: contracts are hand-written files; a consumer's real use beyond its uses file is not seen.

Next action: add contracts/provides.json to one API project and a uses file to a consumer, propose a field removal, look at Approvals.
