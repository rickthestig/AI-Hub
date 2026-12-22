# Project decisions for agents, hub 1.179.0 - 2026-12-21 (Claude Duet)

What changed: P1 MEMORY. hubstore/decision_memory.py (table dm_decisions): decision_add (with replaces), decision_withdraw, decisions_list
(history), decision_packet (ranked by shared words, size limit, sources, tokens against every decision and memory); access._readable checked on
each call; board.WORK_PROMPT_EXTRAS puts the packet in board work prompts. Ops for keys and the portal (server names the caller; reads in
READ_OPS). Portal: Work Log, Decisions.

How it was checked: hub_tests/decision_memory_cases.py (5: replacing keeps history and leaves packets, sources and token savings; withdrawn
and expired leave packets; a removed grant stops retrieval at once; board work prompts carry the packet; checks and ops); the full suite.

Open: no MCP tool yet (agents reach it through the RPC ops and board prompts); not tried on real board work. Risks: ranking is by shared
words only.

Next action: add two decisions to a real project, replace one, run a board task and read its prompt.
