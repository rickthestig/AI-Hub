# Computers that update by themselves

Hub 1.265.0 with client aihub-1.98.0. When the hub gets a newer AI Hub client, your computers can take it by themselves: one first, and the others once it works there. It is
off until you switch it on: **Computers**, **Update by themselves**, beside Update all computers. On a hub for more than one person, each person has the switch for their own
computers on their own page (**Updates of your computers**); yours never touches theirs.

## How it goes

1. **One goes first.** The computer you picked under **Goes first**, or one that is on, [always on](other-computers.md#always-on-or-comes-and-goes) and has nothing running. It is
   never the one this hub is deployed from while there is another, and a Windows computer only when there is nothing else.
2. **It must work there.** The new client checks in and then runs for 10 minutes without a fault of its own. Only then is it the others' turn.
3. **The others follow, one at a time**, each when nothing runs there. A computer that is off follows when it is back.

A computer is asked exactly as by **Update all computers**, the Agent Kit included. The list says how each one stands: done, updating now, next, off for 30 hours, pinned.

## When it does not work

An update is there whole or not at all. When the disk is full the files before it come back at once; when it is cut off half way (a power cut), the next start of `aihub.py` or
of an agent's hook puts them back, and the update is tried again later. This also holds for `aihub.py update` and `--rollback` by hand.

The new client watches over itself. It puts the version before back when it did not stay after three starts (ten, when each got through to the hub), when it had three faults of
its own, or when it did not reach the hub for 25 minutes although the hub's address answers. None of these counts: an outage of the hub, a computer that sleeps or is shut
down, a receiver that you stop or start a second time, and a pause of every agent.

The hub then stops the round, and also after 30 minutes without a word or after a failed update. You get one alert, "Update stopped: funnypc went back to aihub-1.97.0", and two
buttons: **Try again** goes on with the same version, **Leave it** waits for the next one. Nothing tries that version again by itself. A newer client in the next hub release
starts a new round. The round goes on by itself, and the alert goes, when a computer that was silent (switched off for the night) is back and says that the new version works, and
when you updated every computer by hand. The time in which every agent, or that computer's key, was paused is nobody's silence.

What you ask for yourself with **Update all computers** stays asked, also when the round stops or you switch it off.

## Who is left alone

| The page says | What to do |
| --- | --- |
| one last update by hand | a client before aihub-1.98.0 cannot watch over itself: run `aihub.py update` there once |
| pinned there | `aihub.py update --unpin` there, when it may follow again |
| updates from the hub are switched off there | `"remote_update": false` in its agent.json |
| its key is limited to some projects | update it by hand |
| the Agent Kit stays as it is | `"auto_update_kit": false` in its agent.json: the client follows, the kit does not |
| waits for your signature | that computer takes a client only when your key signed it: `aihub.py signed-updates sign` ([signed updates](signed-updates.md)) |
| no AI Hub receiver answers there | `aihub.py install agent` there, or update it by hand |
| changes made there touch the same lines | `aihub.py update` there says which files |

A hub that was put back to an older version asks nobody to go back with it. When you ask them yourself, a client before aihub-1.98.0 is put there without a trial.

## Docker workers

Computers that run Docker workers [keep themselves up to date](worker-updates.md) as before while the switch is off. With it on they take part in the same round, also with a client
before aihub-1.98.0, and are not asked twice.

## Windows

Windows computers take part. There a program cannot turn into another one while it runs, so the old receiver starts the new one and stays as its small keeper; the same holds on
Linux and macOS for a receiver that was started by hand. `"auto_update"` in agent.json stays without effect on Windows. This was tried with stand-ins, not yet on a real Windows
computer.

For scripts: `client_updates`, `client_updates_set` (on, first), `client_updates_again`, `client_updates_leave` (portal), and the same with `me_`. Code: `hubstore/client_rounds.py`,
`client/aihubclient/update_watch.py`; tests: `hub_tests/client_rounds_cases.py`, `client/tests/test_update_watch.py`,
`client/tests/test_update_whole.py`.
