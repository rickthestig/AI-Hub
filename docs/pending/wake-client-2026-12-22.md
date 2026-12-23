# Wake a sleeping computer: the client's part (aihub-1.97.0)

Off as installed. Nothing of it runs, and nothing is said to the hub, until somebody runs `aihub.py wake on` on a computer. With a hub before 1.258.0 the report is refused as an
unknown operation and tried again at the next check-in; no `wake` task ever comes.

## Changed

- New: `client/aihubclient/wake.py`, `client/tests/test_wake.py`.
- `aihub.py`: one line in the table (`report_wake`). `receiver.py`: the check-in tells the hub, and the task kind `wake`. `receiver_jobs.py`: loaded with the rest at the start.
  `cli.py`, `cli_parser.py`: the verb, and a hold around `task run`, `task job` and `receive --headless`. `client/SETUP.md`.

## Changed after the check (H-C)

- `wake on` refuses inside an agent and without a terminal (`answers.by_a_person`, shared with `answers on`). The hardware address is shown as its last four characters.
- `wake off` is told to the hub also where this client never had it on. A client told that another one on this computer switched it off switches itself off.
- The report also names whose quick tasks run here without asking, and is sent again when the key or the hub changed (a hash in `wake.json`).
- A real card is taken before a virtual one, a VPN that is up takes nothing away, and the card of a virtual machine counts as virtual. On Windows a virtual switch is looked at through the
  real card with the same address: read only, never run.

## Checks

`client/tests/test_wake.py`, 23 tests: every signal goes to a socket of the test on 127.255.255.255, `systemd-inhibit` is a stand-in. End to end with a real hub: see
`wake-2026-12-22.md`.

## Not tried

No real wake signal was ever sent, on any system. The look at the network card was read on Linux only; Windows (PowerShell) and Mac (`ifconfig`, `networksetup`) are tested on written-down
answers. Windows' own call to stay awake was never made. A user service with no session at the screen may not be allowed to use `systemd-inhibit`: `wake status` says so.
