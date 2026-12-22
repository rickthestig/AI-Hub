# Portable installation checks (hub 1.166.0, client aihub-1.83.0)

The December 20 review (docs/orchestration-roadmap.md, larger proposal 4) asked to extend profile imports with a rehearsal on a blank host:
map missing providers, local paths, secrets by reference, plugins, GPU requirements and Docker permissions, show what will run locally or
leave the machine, and verify CPU-only and offline setups with zero unexpected outbound calls.

## Map it

Work Log, Installation check: pick a computer and a setup (this hub's own, a starter profile or a pasted profile file; docs/profiles.md),
then Map it (`install_check_plan`). Nothing is sent. It lists what the setup needs on that computer, each found or missing:

- **Providers**: each agent a preferred route names (Setup and routing), against the agents and local model services the computer reported.
- **Local paths**: each project the setup routes, and whether the computer has a local folder for it (`aihub.py link` there otherwise).
- **Secrets by reference**: the secret names each project expects (Settings, Secrets), present or not on that computer. Never a value.
- **Plugins**: the hub's plugins that are on, and which of them run work on computers.
- **GPU**: what the computer's hardware suits; without a GPU, local models run on its CPU (CPU-only).
- **Docker**: whether it allows Docker deploys, for projects that deploy to Docker stacks and for OpenCode worker containers.

It also shows, per role, where each preferred route sends the work: on the computer itself, to a server in its own network, or out of the
machine to a cloud service, marked refused where the rules keep data off cloud services.

## Rehearse

Rehearse on that computer (`install_rehearsal_start`) asks the computer, at its next check-in, to rehearse the setup on itself (client
aihub-1.83.0). On a computer without the hub set up yet, `aihub.py rehearse [--online] [--json]` does the same and prints it.

The rehearsal works in a blank folder of its own that it removes afterwards and changes nothing: no setting, no agent.json, no install,
no download, no container. It reports the agents on the PATH, the local model services on the loopback address, GPUs, CPUs and memory, and
whether Docker is installed, whether its daemon answers, whether this user may use it without sudo and whether Compose is there.

Every network connection it tries is recorded. Offline (the default) only the loopback address is allowed; online also the hub. Any other
connection is refused and listed. The hub compares the answer with the map: Ready when nothing needed is missing and no connection tried to
leave, Not ready with each missing need and how to fix it otherwise. A computer without a GPU passes as CPU-only, with a note. An older
client skips the task, and the rehearsal reads Skipped.

Admin calls: `install_check_plan`, `install_rehearsal_start`, `install_rehearsal_get`, `install_rehearsals`.
