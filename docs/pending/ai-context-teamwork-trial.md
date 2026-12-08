# Two-person teamwork trial - 2026-12-04 (Claude Duet)

Hub 1.58.0, client aihub-1.25.0. The business-features item "A two-person trial: a test person, two computers, locks on Enforce. Fix what turns up."

How it ran: a copy of the hub in a sandbox, switched to more than one person, with a test person (a member of one test project, hub role member) and the owner, each on a simulated computer (its own machine id, hostname and key) running the real client: `aihub.py init`, `pull`, `push`, `sync` and the Claude Code Stop hook. Locks on Enforce. The test person and their key were disabled and revoked afterwards. Erek's real projects and computers were not touched.

Proven working:
- Hub mode switch, the person, their key, enrolling a computer for them, and membership filtering (they see only their project; handoffs to the owner's computers, by name or `any`, are refused).
- Whole-file and section locks with holders, Enforce refusals, renew, require_lock, lock breaking (portal, maintainers when allowed, the notice to the holder) and release when an agent reports stopped.
- Merged saves and the client's three-way sync, including a real conflict reported per file; per-file versions and file history with "Name (key label)".
- Intents closing on stop, check_interference, brief_me showing locks and intents, Agents now attribution and lock counts.
- people_deploys: the test person's save waits, the owner approves it, and a real home agent pulls and runs it.
- Switching back to one person and returning; disabling the person and revoking the key end their locks and intents.

Fixed:
- Client: a save the hub refused as a whole (Conflict or Locked) left `.aihub/pending.json`; once anyone else saved, `push`, `sync` and `pull` all refused until it was deleted by hand. `finish_pending` now drops a refused checkpoint (the folder keeps its edits), and `settle_pending` clears an old client's leftover (applied: take its revision; not applied: discard). An old-format record with a payload still waits for `retry`.
- Client: the Stop hook used a plain `push`, so a turn's work was not saved when someone else saved during the turn. It now uses `push_merging` (sync, then push).
- Hub: a held deploy named only the newest saver. `_held_savers` (hubstore/tasks.py) names everyone whose checkpoints fall after the target's last pulled revision (up to 6, then "and N more"); deploys_held and the Approvals inbox use it.
- Hub: the approval message pointed to an old place; it now says Settings, Approvals, or the project's page for a maintainer where the owner allows it.
- Hub: a refusal now says when a person's hub-wide role caps the role their project gives them, and where to change it. Grammar of the mode switch's confirm.

Tests: hub_tests/teamwork_trial_cases.py (hub side, and a two-computer client run through the real Stop hook); hub_tests/sync_cases.py updated.

Not tried for real: real people on their own computers, the teamwork panels in a real browser, and computers on clients before aihub-1.25.0 (CRINGEUS and SCHEWL are on 1.14.2) until they update.
