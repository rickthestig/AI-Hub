# Desktop handoffs

Keep aihub.py and modelswitch.py together in a permanent tooling folder outside uploaded projects. Set up this instance using SETUP.md and its generated device key.

Choose the receiving app (auto selects its desktop app or CLI; use --mode desktop for strict desktop launching):

```sh
python modelswitch.py choose --set codex --mode auto
python modelswitch.py detect
python modelswitch.py status
```

To receive notifications, install the receiver with its default notify policy:

```sh
python aihub.py install agent --handoff-mode notify
```

Windows registers per-user login startup and shows an Open handoff? dialog. Linux uses its user service and shows an Open handoff? notification with an Open button (or a zenity/kdialog question); modelswitch.py pickup still collects a waiting handoff by hand. Automatic opening is optional via --handoff-mode auto. Desktop composers require pressing Send.

Send from an enrolled project using modelswitch.py send --to "COMPUTER OR CLIENT" --note "Next steps". Inspect incoming requests with modelswitch.py inbox and receive with modelswitch.py pickup. Keep AI_CONTEXT.md current before sending. Local edits and pending uploads block conflicting pulls.

Validate actual delivery and login startup on each target computer. The regression tests mock native Windows APIs. Keep device config, keys, receiver logs and local handoff transcripts out of GitHub.

Senders can inspect receiver feedback with modelswitch.py sent. Unanswered prompts have bounded reminders; pending requests expire after seven days by default. Use aihub.py update --check to check for client updates.
