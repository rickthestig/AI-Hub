# Docker workers keep themselves up to date

Hub 1.136.0 with client aihub-1.66.0. Before this, a new hub version reached a computer that runs Docker workers only by hand:
`aihub.py update` on it, the hub's `deploy/opencode` folder copied over its stack folder, and `provision.py --build`. Now a deploy of the
hub does those steps by itself, and never stops a task that is running.

## What happens after a deploy

1. **The client updates.** When a computer whose receiver runs Docker workers (it reported an OpenCode stack in the last day) checks in
   with an older client than the hub carries, the hub queues the same update the portal's Update all computers button sends, for that
   computer alone. It waits while board work runs on any client of that computer, and it skips a client pinned to its version, a
   restricted key, and a receiver whose agent.json says `"remote_update": false`. It tries at most once an hour and 24 times per version.
   With [Update by themselves](updates-by-themselves.md) switched on (hub 1.265.0) the computer takes part in that round instead: one first, then the others.
2. **The stack folder syncs.** About every 15 minutes the receiver asks the hub for the stack files (`worker_stack_files`, with the
   SHA-256 of what it already has, so only changed files come down). Each file's hash is checked before it is written. Files you changed
   in the stack folder are kept: the same three-way merge as client updates. Where a file changed both there and on the hub, nothing is
   written and the computer reports `failed` with the file's name, until you run `aihub.py worker-stack update --keep-mine` or
   `--take-hub` there. The files replaced are kept in `.aihub-stack-versions/` (the last 3 sets).
3. **The worker image rebuilds only when its files changed** (Dockerfile, start.mjs, aihub-shot, .dockerignore), or when the image is
   missing. It uses the checked build from 1.130.0 (`provision.py --build`): a candidate is built and checked, the old image stays as
   `-previous`, and a failed build leaves the working image in place. A failed build is not tried again for 6 hours unless its files
   change.
4. **Running work is left alone.** Nothing is written and nothing is built while a worker container runs. From client aihub-1.74.0 the
   update starts again as soon as the last worker task on that computer finishes, and the 15-minute round stays as the way back if that
   is missed. A new board attempt waits up to 30 seconds while files are being written, then fails with a message to try again.

The receiver reports what happened in its worker report (`stack`: current, updated, kept, busy, failed or off, the stack version, and the
image: ok, rebuilt, failed or skipped). Settings, Infrastructure, Docker worker updates shows each worker computer with its client, stack
version and that state.

## Shorter wait after a deploy (client aihub-1.74.0, hub 1.146.0)

- **After the last task.** An update that waited for running workers is marked as waiting (`aihub.py worker-stack status` says since
  when). When a worker task's containers stop and no other worker runs there, the receiver starts the update at once instead of at its
  next 15-minute round.
- **Only the newest version.** Hub versions that arrive while it waits are not queued one by one: the update that runs takes the hub's
  latest files and applies them once. Only one update runs at a time on a computer (`.aihub-stack-run`); a second start joins it.
- **No guessing when Docker does not answer.** If Docker cannot list the worker containers, the update waits and says why, instead of
  taking the computer as idle and writing files under a running task.
- **Gateway and profile images apart from the worker image.** The Python gateway image and the build profile images this computer already
  has (the ones it opted into) are pulled when the hub's stack version changes or the worker image was rebuilt, and their image ids are
  kept apart from the four files the worker image is built from (`aihub.py worker-stack status` lists them). A deploy that changed
  nothing pulls and builds nothing. A profile this computer never had is not fetched.
- **Pull failures are reported.** If a pull fails (an offline registry), the note names the image, the copy already here stays in use,
  and only the failed ones are tried again after an hour.
- **Embedded Vibe gateway.** When `aihub-vibe-gateway:1` is here and `Vibe.Dockerfile` changed since it was built, the note says to
  rebuild it with `provision.py --build-bridge` and your Vibe Bridge checkout. It is never rebuilt or pulled by itself, since that needs
  your checkout.

## Worker budget and startup timing (client aihub-1.76.0, hub 1.148.0)

Docker plan priorities 4 and 6. Nothing changes until the computer's owner sets one of these in agent.json `"tasks"`:

| Setting | What it does |
|---|---|
| `"max_parallel_starts": 2` | At most this many worker starts (`docker compose up`) and stack-update image pulls at once on this computer. Others wait for a slot; the wait shows in `aihub.py worker-timings` as start_queue. A slot is let go when its process ends, also after a crash or cancel. |
| `"min_free_mb": 4096` | Before a worker starts, wait while less memory than this is free (Linux only). After 5 minutes the attempt stops with a clear message and the board sends it again later. |
| `"fast_health": true` | Trial a quicker startup health check for the OpenCode container (every half second while it starts, instead of every 3 seconds). Only on Docker Engine 25 or later (API 1.44); older engines keep the usual check, and the log says so. |
| `"prefetch_profiles": ["node", "python"]` | During an idle stack update, pull these build profile images when they are missing here, so the first task that needs one does not wait. Names: base, python, node, java, go. |

Every attempt now records how long the OpenCode container took to pass its first health check and how long Compose took to notice
(probe_lag), read from the container's own health log. `aihub.py worker-timings` shows both, with fast-probe attempts summed apart, so
the two probes can be compared on the same computer before anyone changes the default. `aihub.py worker-stack status` lists the budget
settings that are on.

Each attempt still has its own network, workspace and credentials; the budget only decides when it starts.

## Turning it off

- For the whole hub: Settings, Infrastructure, Docker worker updates, untick **Update Docker workers by themselves**. Nothing is queued and
  receivers stop syncing; `aihub.py worker-stack update` on a computer still works by hand.
- For one computer: agent.json `tasks.stack_updates: false` stops its sync; `"remote_update": false` stops client updates from the hub.

## By hand

    python3 client/aihub.py worker-stack status
    python3 client/aihub.py worker-stack update [--no-build] [--keep-mine | --take-hub] [--stack FOLDER]

The stack folder is agent.json `tasks.opencode_stack`, which `aihub.py docker-host --setup` sets.

## What it does not do

- It does not rebuild the embedded Vibe gateway (it says when it should be), keep custom image revisions or add plugin image profiles.
  Those stay in Codex's IMAGES plan (docs/orchestration-roadmap.md). It pulls the gateway and profile images, it does not build them.
- A Windows receiver does not restart itself after a client update.
- The first sync on a computer has no record of what it had before, so files that differ from the hub's are replaced by the hub's
  (copies kept in `.aihub-stack-versions/`), and the image is rebuilt once.
- A receiver needs `report_capabilities` on (`aihub.py docker-host --setup`) for the hub to know it runs Docker workers.
