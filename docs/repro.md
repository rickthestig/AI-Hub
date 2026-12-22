# Reproducible workspaces (hub 1.184.0)

When an attempt or a scheduled test fails, you can reopen exactly what it ran on another computer and see whether it fails there too.

## Planning

Work Log, Reproduce. Give a failed scheduled-test run (`mtr_...`, from Scheduled tests) or a board task id (its last attempt), then Plan.
Nothing is sent. The plan shows:

- the revision: the run's own, or the last revision the attempt saved (else the one it started from);
- the image by the digest the failed run recorded (or the newest run of that test), so the same image runs again;
- the dependency lockfiles in that revision, the test (the scheduled test's check and the fingerprint of the commands that ran) and the
  fixtures it holds (`fixtures/` or `tests/fixtures/`);
- every missing input, named: no lockfile, an image known only by name or by a local id, secrets the project expects (named, never their
  values: they are not sent), a pruned revision.

## Running it

Pick a computer (another one than the original shows it is not tied to that host) and how many hours to keep it (1 to 168), then Reproduce
there. The computer runs the test with the scheduled test's own Docker setup and approved commands, the image pinned to the digest, no
network unless the test allows it, and no secrets, agents or models. If that computer's commands for the check differ from those that ran, it
does not run and says so. The answer is reproduced (it failed again), not reproduced (it passed) or could not run, with why. When the time is
up, a run not taken yet is cancelled and the run's output is dropped.

Reproduction runs are scheduled-test runs of kind `repro` and stay out of the schedule's own report. They need client aihub-1.84.0 or newer,
as scheduled tests do.

## Operations

`repro_plan(task_id, run_id, schedule_id)`, `repro_start(task_id, run_id, host, schedule_id, hours)`, `repro_get(id)`, `repro_list(project_id)`.
Admin operations; starting one is audited.
