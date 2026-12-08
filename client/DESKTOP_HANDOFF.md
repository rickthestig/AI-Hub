# Receiving handoffs: receiver and launch setup

A computer opens incoming handoffs only while its receiver runs. The receiver checks the hub for handoffs addressed to this computer, then opens the project in the agent app or terminal that this computer is set up for. This guide covers installing the receiver, choosing how agents open, checking that it works, and what has been tested where.

## 1. Get the client onto the computer

1. Put `aihub.py`, `modelswitch.py` and the `aihubclient/` folder beside them in a permanent folder outside any project (a short path on Windows, see section 2). A lone `aihub.py` fetches the rest from the hub on first use. Approve the computer with `python aihub.py setup --url YOUR_HUB_URL` and the portal.
2. Keep the client current with `python aihub.py update`. It installs the client version the hub carries, checks every file against the hub's hashes first, and keeps the replaced version for `python aihub.py update --rollback`. `python aihub.py update --pin` keeps this computer on the version it has (`--unpin` follows the hub again), and the portal then shows it as pinned instead of behind.
3. The device config, the device key, `receiver.log` and local handoff transcripts stay on the computer. Never put them in a project or upload them.

## 2. Install the receiver

```sh
python aihub.py install agent --handoff-mode notify
```

- **notify** (default): each handoff asks first (an Open handoff? popup on Windows, a notification on Linux).
- **auto**: handoffs open by themselves. Use it only on a computer where that is what you want.
- The portal can change the mode later (notify, auto or off). The receiver picks it up at its next check-in, every ten minutes.

What the install does on each system:

- **Windows:** adds a per-user login entry (`AIHubReceiver` under the current user's Run key) and starts the receiver now. The login command must fit in 260 characters, so keep Python and the client in a short path. Running the install again replaces the entry instead of adding a second receiver.
- **Linux:** writes the user service `~/.config/systemd/user/aihub-agent.service`. Start it with `systemctl --user daemon-reload && systemctl --user enable --now aihub-agent`.
- **macOS:** not automated. The install prints the command to run at login (a launchd agent).

The receiver has to run in the signed-in user's graphical session, because it opens windows. An agent app that is open with no receiver beside it receives nothing.

## 3. Choose how agents open

```sh
python modelswitch.py choose --mode auto
python modelswitch.py detect
python modelswitch.py status
```

- **auto** (default): the agent's desktop app where one is registered, otherwise its CLI in a terminal.
- **desktop** or **terminal**: only that one. With desktop, a missing app is an error and nothing falls back to a terminal.
- Desktop apps open through their links: Codex with `codex://new`, Claude Desktop with `claude://code/new` (folder and q). The composer is filled in with a short pointer to the handoff saved on this computer, because Windows limits link length. Nothing is sent until you press Send in the app, and the app may reuse a window it already has open.
- To take a handoff by hand, run `python modelswitch.py pickup` in a terminal.
- `python aihub.py headless on` in a project folder lets the receiver run that project's handoffs without asking: the agent does the task, saves and reports. It lets the agent edit files, so check the CLI command on that computer first. `off` turns it off.

## 4. Check that it works

1. From another computer, send a handoff to this one (the portal's Connections view lists each computer by its name).
2. Within about 30 seconds a popup or notification should appear (notify), or the app should open (auto). The handoff then shows as opened in the portal.
3. If nothing happens, read `receiver.log` beside the device config.
4. Run the client tests from `client/`: `python -B -m unittest test_modelswitch` and `python -B -m unittest discover -s tests`. They mock the Windows and desktop parts, so a native check (popup, auto mode, login start, a repeat install) still needs the real computer.

A handoff can't install a receiver on a computer that has none running. That first install is always done on the computer itself.

## What has been tested natively

- **Windows (2026-11-10):** `codex://new` opens the Codex app (the older `threads/new` link left it unchanged), and `claude://code/new` with folder and q opens Claude Desktop's Code composer. The client tests passed on Windows.
- **Not yet checked natively:** Linux desktop launches with the app closed and already open, folders with spaces and non-ASCII names, macOS, and Microsoft Store installs. Running a Windows app on a WSL path, or the other way round, is not supported: each side needs its own paths.

Official deep-link notes for Codex: https://learn.chatgpt.com/docs/app/commands#deep-links
