# Reproducible workspaces, hub 1.184.0 - 2026-12-21 (Claude Duet)

What changed: REPRO (longer-term features, wave 1). hubstore/repro.py (table rp_runs): repro_plan (revision from the run, or the last
revision a board attempt saved by work_log._tagged_saves, else the one before it; image by recorded digest; lockfiles; fixtures; check and
commands fingerprint; missing inputs including secret names, never values), repro_start (maint_tests._plan of kind repro on a chosen
computer that holds the project, image pinned, commands fingerprint of the failed run), rp_sweep (results; expiry cancels an untaken run and
drops its output), repro_get, repro_list. Run kind repro added to REPAIR_HOWS and the NOT IN lists. Portal: Work Log, Reproduce.

How it was checked: hub_tests/repro_cases.py (4: the plan names the digest, lockfile, fixtures and the missing secret; a seeded failure
reproduces on a second computer with the digest and no secret, nothing goes to the original, passed gives not reproduced, runs stay out of
the report; expiry cancels the run before any computer takes it; a board task as the source and bad input); the full suite.

Open: not tried on a second real computer. Risks: a board attempt is reproduced with the project's scheduled test, not the agent's own steps.

Next action: plan a real failed scheduled-test run and reproduce it on another computer.
