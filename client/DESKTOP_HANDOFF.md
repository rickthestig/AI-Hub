# Desktop handoffs

Keep aihub.py and modelswitch.py together in a permanent tooling folder outside uploaded projects. Set up this instance using SETUP.md and its generated device key.

Choose the receiving app:

```sh
python modelswitch.py choose --set codex --mode desktop
python modelswitch.py detect
python modelswitch.py status
```

To receive notifications, install the receiver with its default notify policy:

```sh
python aihub.py install agent --handoff-mode notify
```

Windows registers per-user login startup and shows an Open handoff? dialog. Linux uses its user service and desktop notifications; run modelswitch.py pickup to collect a waiting handoff. Automatic opening is optional via --handoff-mode auto. Desktop composers require pressing Send.

Send from an enrolled project using modelswitch.py send --to "DEVICE LABEL" --note "Next steps". Inspect incoming requests with modelswitch.py inbox and receive with modelswitch.py pickup. Keep AI_CONTEXT.md current before sending. Local edits and pending uploads block conflicting pulls.

Validate actual delivery and login startup on each target computer. The regression tests mock native Windows APIs. Keep device config, keys, receiver logs and local handoff transcripts out of GitHub.
