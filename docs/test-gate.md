# The deploy gate's tests (hub 1.159.0)

Each revision of this project is tested on its home computer before it goes live (deploy/home-deploy.py, installed as a pinned copy on
eg-server). The December 20 review (docs/orchestration-roadmap.md, reliability item 1) found the gate failing on time alone: revision 825
changed only AI_CONTEXT.md, yet the test container hit the 600-second command limit; the last good run of 2,109 tests took 546 seconds.

## What changed in the suite (live with the next deploy, no step on the server)

The gate's command is unchanged (`python -m unittest discover -s . -p test_hub.py`). test_hub.py's `load_tests` now hands the run to
hub_tests/parallel.py:

- Worker processes (AIHUB_TEST_WORKERS, default the computer's CPUs from 2 to 6) each import the suite fresh, with a temporary data folder
  of their own, and take whole test classes one at a time: three long self-contained classes first, then the rest in the order one
  process runs them (by name), so each worker meets shared test state in the same order as before. Every test still runs and is counted as before; any failure
  or error fails the gate.
- A progress line every 30 seconds: how many tests are done and the test each worker is in. At the end, the slowest classes and the total.
- Lost progress is told apart from slow work: a test with no progress for AIHUB_TEST_STALL seconds (240) is stopped and reported as an
  error that names it; the rest of its class runs on another worker. Slow but moving work is left alone.
- A budget of the suite's own (AIHUB_TEST_BUDGET, 540 s by default, under the gate's 600): when it runs out, the run stops with one error
  that lists what never ran and what each worker was in, instead of a bare timeout.
- AIHUB_TEST_WORKERS=1 (or AIHUB_TEST_SERIAL=1) runs it in one process as before.

In the cloud copy the suite went from 315 s in one process to 55 s on 4 workers (44 s on 6), with the same results. Five tests that relied
on state other classes left behind (open hand-offs, lock settings) now set or ignore it themselves.

## A clean database for every class (hub 1.290.0)

About a third of the deploys that failed on their tests between December 22 and 24 failed on a test that was fine: it met people, keys, waiting tasks or
settings that another class had left in the worker's database. Which classes meet changes with every run, so it passed on the computer that wrote it and
failed on the gate, or the other way round. Now each worker keeps the database as the import left it and puts it back before every class
(hub_tests/parallel.py, `_CleanStart`). A class that needs something makes it itself. On PostgreSQL the classes share one database as before.

The hub's own connections in tests do not wait for the disk (`PRAGMA synchronous=OFF`, hub_tests/fixtures.py): six workers saving at once on a slow disk held one
save for nine seconds, and ended in "database is locked" now and then. Hubs that tests start as programs of their own, and the real hub, write as always.

## What changed in the gate script (needs the pinned copy updated)

- Each test container is named `aihub-gate-r<revision>-<run id>` and labelled `io.aihub.gate=1`, has its own budget (AIHUB_GATE_TEST_SECONDS,
  900 by default) apart from other commands' 600, and is removed by that name when it runs out; containers left by a stopped gate are
  removed at the start. The suite gets AIHUB_TEST_BUDGET (the gate's budget less 60 s), so it stops first with its own reason.
- Each step prints `AIHUB-STEP <step> <state> [detail]`: snapshot, tests, portal, image, staging, live.
- Documentation-only saves: when every file that differs from the live record is a Markdown page (AI_CONTEXT.md or docs/**/*.md, never
  docs/plugin-example/), the live record has an image id, and every relative link in the changed pages leads to a file in the revision, the
  gate copies those pages into the live folder and records the revision with the image already running: no tests, no rebuild, no restart.
  Anything else (code, tests, packaging, compose, policy files, a page removed, a broken link) runs the full gate. AIHUB_DOCS_FAST=0 turns
  it off. The hub reads no Markdown page at run time, so the running image is not affected.

To use it where a hub deploys itself with `deploy/home-deploy.py`: copy that file over the pinned copy the timer or service runs (outside the project folder), as for earlier gate fixes.

## On Home

Home has a Deploys panel (admins): each project with a home computer, its latest revision and, for each home, saved, pulled, tested and
live, with the step that failed ("Failed at tests: out of time after 600 s"). deploy_status's homes carry the same `steps` and
`failed_step`, and its message names the failed step. The steps come from the gate's AIHUB-STEP lines, or from an older gate's own words
(hubstore/deploy_steps.py). The admin read is `deploy_pipelines`.
