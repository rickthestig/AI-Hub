# Taking a task over, hub 1.185.0 - 2026-12-21 (Claude Duet)

What changed: TAKEOVER (longer-term features, wave 1). hubstore/takeover.py (table tk_sessions): takeover_begin (the handoff expired with its
lease in the past, so revisions._lease_fence and prompt_handoff_report refuse the old worker; a take over steer where the computer reports a
live view; the worker_receipts draft and a staged change's edits kept, the change withdrawn; the task paused and in Needs you), a single-writer
hold (token hash, ten-minute lease, takeover_claim only once it lapsed, old tokens refused), takeover_edit (whole-file edits and instructions
kept at once; a diff against the task's revision), takeover_return (unpaused, To do; board.WORK_PROMPT_EXTRAS gives the next worker the diff
and instructions), takeover_cancel, takeover_get. Portal: Work Log, Take over.

How it was checked: hub_tests/takeover_cases.py (3: begin refuses the old worker's save and heartbeat and brings its draft; a second claim is
refused while the hold is alive; after a disconnect a new claim gets the draft and the old token is refused; return puts the diff and the
instructions in the next work prompt and saves nothing; a staged change comes along and is withdrawn, one takeover at a time, cancel;
wiring); the full suite.

Open: not tried on a real running task or in a browser. Risks: the correction reaches the next worker as prompt text, cut at 20,000
characters.

Next action: take a real running task over, correct a file, close the tab, hold it again and hand it back.
