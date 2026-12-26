# Deploy targets: projects into Docker stacks (hub 1.153.0, client aihub-1.78.0)

A project can deploy into a Docker Compose stack on one of your computers: a new stack of its own, or an existing stack it joins (for
example the stack your reverse proxy and other apps already run in). You pick where in Settings, Tasks and board, Deploy targets, or under
"Deploy to" when you add a board item with "Request deployment after completion". Before 1.153.0 a deploy needed a home computer set up by
hand (`aihub.py link` with `after_pull` steps); that still works and stays the default for projects that have one.

## Turning it on, per computer

Nothing is listed or deployed on a computer until its own owner allows it there:

```
python aihub.py deploys docker on      # allow it (agent.json "deploys": {"docker": true})
python aihub.py deploys docker status  # on or off, Docker found or not, which projects deploy into which stack
python aihub.py deploys docker off     # stop: nothing more is listed or deployed (what runs keeps running)
```

The hub can never turn it on. Where Docker is installed but deploys are off, the computer only tells the hub that Docker is there, so the
Settings page can say how to allow it. `"deploys": {"docker": false}` in agent.json stops even that. New project folders go under
`~/aihub-deploys/<stack>` unless agent.json sets `"deploys": {"docker_dir": "..."}`.

## What the computer reports

While deploys are on, the receiver asks the hub at each check-in whether to look (about every 30 minutes, or when an owner pressed Look
again) and sends, for each Compose stack on that computer (`docker compose ls -a`): its name and status, and each service's name and the
project that deployed it (the `io.aihub.project` label), at most 40 stacks of 30 services. Never an environment value, a file, a volume or
an image. Reports older than a day offer no candidates; after 7 days they are dropped. Hide keeps a computer off the list until it reports
something new; Forget drops its report.

## Picking a target

Owners pick, for one project, one candidate:

- **A new stack of its own** (`KEY:new`): the stack is named after the project id (lower case).
- **Join a stack** (`KEY:join:STACK`): the project's services run in that stack beside what is already there. A service name that the stack
  already runs for another project, or for nothing the hub deployed, is refused, so a project never replaces someone else's container.

A key limited to projects can be picked only for its own projects. Picking queues a `deploy_setup` task for that computer and makes it the
project's home (moving the project from another computer removes the old home and its waiting tasks there). Stop using removes the target
and the home; what already runs keeps running.

The setup, on the computer: make (or reuse) the project's folder, enroll it, pull the latest revision, check its compose file (below) and
write the project's agent.json entry with `"docker_stack": {"stack": ..., "mode": "new" | "join"}`. **It starts nothing.**

## Deploying

Each later sync of the project deploys it: Deploy now in Settings, or a board deploy you approve after its work is done. The computer pulls
the revision, runs the project's own `after_pull` steps if it has any (again at the next sync when they failed or were cut off, client
aihub-1.90.0), checks the compose file again, labels each service with the project,
and runs `docker compose up -d --build --wait` (5 minutes to become healthy) for the project's own services only. A new stack also drops
services the compose file no longer has; a joined stack never touches the other services. When the start fails, the images the services ran
before are tagged back and started again, and the task fails with the output. The revision that went live is kept in
`.aihub/docker-deployed`, so a sync with no new revision does not rebuild. Secrets for deploys come from that computer's own store
(`aihub.py secrets`), are passed to `docker compose` as environment for `${...}` in the compose file, and are scrubbed from the output.

The compose file is the project's `deploy/compose.yaml` (or `compose.yaml` and the usual names at the top). Relative paths in it are from its
own folder, so `context: ..` in `deploy/compose.yaml` is the project folder.

## Ready when the deploy ends (client aihub-1.79.0, hub 1.153.2)

A deploy that succeeds leaves the project running and checked:

- **Readable files.** The hub pulls project files readable only by their owner, and a Dockerfile `COPY` keeps those modes, so an image
  that runs as a non-root user could not read them. Before each build the computer gives group and others read on the files and folders
  inside the project folder (never `.aihub`) and makes the folder itself private (0700) when it made it under the deploy folder. A project
  folder elsewhere that other users on the computer can open is left as it is, and the output says so.
- **Moving to another target.** The project's own containers (labelled `io.aihub.project`) found in another stack are stopped before the
  new start, so their ports are free, and removed once the new start and its checks pass; when the deploy fails they are started again.
  Their volumes stay, with their data, and the output names them (`docker volume rm` once no longer needed). Nothing else in that stack is
  touched, and `--remove-orphans` is never used on a stack the project joined. Picking a new target makes the next Deploy now deploy, even
  when the revision is already live in the old stack. The new stack starts with new, empty volumes.
- **Readiness checks.** A service labelled `io.aihub.check: "true"`, in the profile `aihub-check` so that `up` never starts it, runs once
  after each start (`docker compose run --rm --no-deps`). It goes through the same check as the other services. When it exits non-zero the
  deploy fails and the images that ran before are put back. Jobsite's `ready-check` service runs its `deploy/smoke.py` against `web`.
- **Why it failed.** When the start or a check fails, the output ends with the services' last 60 log lines (secrets scrubbed), so
  `deploy_log` shows the reason without a visit to the computer.

Errors that only show in the log once people use the app: [New errors after a deploy](new-errors-after-a-deploy.md) (hub 1.278.0, client aihub-1.99.0).

Still by hand: a reverse proxy's own configuration (SWAG's proxy-confs, DNS, certificates, logins) and deploy keys (`aihub.py secrets`).

## What the check refuses

Before anything starts, the computer reads `docker compose config` and refuses:

- privileged containers; the host's network, process, IPC, UTS, cgroup or user namespace, or another container's; added capabilities;
  devices and GPUs; an unconfined seccomp or AppArmor profile or disabled SELinux labels; privileged or host-network builds;
- anything read from outside the project's folder: bind mounts (`..` and links resolved), the Docker socket, build contexts and Dockerfiles,
  build contexts from the network, env files, secret and config files, and volume devices.

### Files from outside the project (client aihub-1.105.0)

Docker Compose opens more files while it only reads the compose file: other compose files (`include`, `extends`), `env_file` and `label_file`. So
the computer reads the project's file itself first, checks those paths, and gives Compose a copy with them written out (`.aihub/compose` in the
project's folder). A path outside the project's folder, on the network or with a variable in it is refused before Compose runs; files of the project
work as usual. A compose file written in a way the check cannot read (tags such as `!reset`, for one) is refused too, with the line. A build may not
take an SSH key file from outside, and `use_api_socket`, `provider` and the volumes of another project's container are refused.

Values a deploy needs from the computer belong in its deploy keys (`aihub.py secrets`), as `${NAME}` in the compose file.

Ports, images, networks and everything else are the project's own choice. A published port is reachable as written, so publish on
`127.0.0.1` unless something in front of it (a reverse proxy with a login) should be the way in.

## Operations

| Operation | Who | What |
|---|---|---|
| `deploy_found_report` | computer keys | ask whether to look; send a report |
| `deploy_targets_list` | owners | computers, candidates, targets, homes set up by hand |
| `deploy_target_set` | owners | pick a candidate for a project; queues the setup |
| `deploy_target_unset` | owners | stop using a target |
| `deploy_rescan` | owners | every computer looks again at its next check-in |
| `deploy_found_forget` | owners | forget or hide one computer's report |

`board_add` and `board_task_add` take `deploy_target` together with `deploy_after` (portal only, like `deploy_after`).
