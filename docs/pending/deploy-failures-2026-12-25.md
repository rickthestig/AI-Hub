# The failures behind Keeps coming back - 2026-12-25 (Claude Duet)

Hub 1.290.0, base revision 1426. Cause: Erek, Dec 25: "Also a lot of issues in the keeps coming back area" (seven lines on Status).

## What the seven lines were

| Line | Runs | Cause | Now |
|---|---|---|---|
| RuntimeError: Tests failed (exit 1) | 53, Dec 21 to 24 | about twenty different failing tests under one line | fixed in 1.290.0, see below |
| CalledProcessError, docker run ... test_hub.py | 28 in 14 days, last Dec 16 | the same thing as said by the deploy script before 1.159.0 | over; read anew by test |
| HTTP 402 | 18, all Dec 15 | the Vibe provider (vibe/glm-5.3) was out of credit | not seen since; the next model takes over (1.120.0), and it is left out as out of usage |
| OpenCode stack failed to start | 5, Dec 15 | never shown: the client threw the reason away; Docker was still removing older containers at the time | not seen since; aihub-1.55.1 keeps the reason |
| Project changed before review | 4, last Dec 16 | another task's save landed during a review | not seen since; aihub-1.54.4 and 1.66.1 |
| Read the file and make the diff again | 4, last Dec 15 | two tasks changed the same lines | not seen since; patch fit in 1.152.0 |
| TimeoutExpired, docker run | 3, Dec 19 and 20 | the suite took longer than its 600 s in one process | over since the parallel suite (1.159.0) |

## The failed deploys of Dec 22 to 24 (39 read, log by log)

- Tests that met what another class had left in the shared database: open_doors (6), look_two (3), tool_list (2), hub_health. Ended at the root: each class starts from a clean database.
- A slow disk under six workers: planted_cases (4, a save of nine seconds, "database is locked"), thinking_cases. Test connections no longer wait for the disk.
- Tests that relied on the clock: the portal sign-in cache (its five seconds passed between two lines), preview_open's count read a moment early. Both fixed.
- Real faults that a later save fixed: look_limit (4), the client's save problem text (4), links in the release package (5), a missing entry in the retention list and others.
- Not tests: the layout check (4), and Docker Hub not answering during one image build (revision 1412).

A README refresh saves too, so a revision that fails its tests failed again with the refresh on top of it (1393 and 1395 after 1392 and 1394).

## Checks

hub_tests/again_cases.py (four new), gate_cases.py (two new); the whole suite in the cloud copy at its baseline (seven end_to_end cases need the real MCP library).

## Risks

- A test that passes only because an earlier class left something shows now; one class was found and fixed (marketplace_cases). On PostgreSQL the classes still share one database.
- A test that fails now and then can count as fixed after five good deploys, and then stands as Came back.
- The deploy script on eg-server is unchanged: nothing to copy there.
