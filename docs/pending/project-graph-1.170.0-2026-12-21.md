# The project knowledge graph, hub 1.170.0 - 2026-12-21 (Claude Duet)

What changed: GRAPH from the next delivery sequence. hubstore/graph.py (no tables; a small in-memory cache per project, revision and caller):
graph_view, graph_trace and graph_compare for keys and the portal (the hub names the caller, server._rpc_args; access READ_OPS). Nodes from
the impact map's package reading (publishes, uses, declared uses, with other projects only when the caller may read them), test files and the
modules they import (Python and relative JS/TS imports), compose services and their build folders, checks before going live and scheduled
tests with their last passing revision, home computers with the revision they run, and open impact link items. Every edge has evidence: a
file at a revision or a hub record. Portal: Work Log, Project graph (SVG drawing with focusable nodes and Enter to trace, the edge list,
revision, project filter, compare, trace).

How it was checked: hub_tests/graph_cases.py (5: every edge's evidence and kinds, the trace through package, user project, test, service,
compose file and release, a restricted key never sees a hidden project, comparing revisions and old revisions, compose without PyYAML); the
full hub suite in the cloud copy (only the known cloud-only failures).

Open: not tried in a real browser or on the real hub's projects. Risks: import reading is heuristic (no Go or Java imports); a big project's
first graph reads up to 8 MiB of test files.

Next action: open Work Log, Project graph on the AI Hub project and on Jobsite in a real browser, trace one file and check the steps.
