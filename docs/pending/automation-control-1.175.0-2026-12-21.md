# Automation control, hub 1.175.0 - 2026-12-21 (Claude Duet)

What changed: P0 CONTROL. hubstore/automation_control.py (tables ac_policies, ac_holds, ac_events): control_get/set/dry_run/pause/resume and
ac_sweep. Hooks into existing controls: route_rules.BLOCK_HOOKS (checked in blocks, blocks_leader and cap_reached, so the board neither
plans nor sends a hand-out), board.MERGE_HOLDS (reviewed work waits in Approvals with the reason), tasks.GATES/GATED/GATE_HOLDS 'control'
(deploys held, released by ac_sweep through gate_release). Spending writes the project's spend_day/spend_month routing caps, keeping its
other routing rules. Stop conditions pause the project by itself. Portal: Board, Work Log, Automation control.

How it was checked: hub_tests/automation_control_cases.py (5: dry run explains allow and denial with the window's next opening and a window
past midnight; pause blocks hand-out, send, merge and deploy while running work stays listed, resume releases the held deploy; a failed
deploy pauses it, resume refuses while met and past spending only with anyway; caps kept with other routing rules, validation; ops); the
full hub suite.

Open: not tried on the real board or in a real browser. Risks: a project paused by its policy holds every deploy of that project until
resumed; scheduled tests and repairs are not governed by it (they are read-only runs and owner-pressed asks).

Next action: set a policy on a test project, run a dry run, pause during a board run and resume.
