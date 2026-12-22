# Updating your hub

`update.py` checks this hub's GitHub repository for a newer version, either a published release or new
commits pushed to a branch. It installs the new version while keeping the changes you made to this folder,
and it puts the old version and its data back if the new one does not start healthy.

## What you need

- Python 3.8 or newer on the computer that runs the hub (standard library only, nothing to install).
- Docker running, the same as for `start.sh` / `start.ps1`, or for a hub without Docker, the Python that runs it.
- Your own files (`.env`, `update.json`, `backups/`) are never touched. Files you edited or added are kept
  (see "Your own changes" below).

## Commands

Run these in the install folder. `./update.sh` (Linux, macOS) and `.\update.ps1` (Windows) are
shortcuts for `python update.py`.

| Command | What it does | Exit code |
|---|---|---|
| `python update.py check` | Says whether GitHub has a newer version. Changes nothing. | 10 when one is available, 0 when not |
| `python update.py apply` | Snapshots, installs the newer version keeping your changes, rebuilds and checks health. Rolls back on failure. | 0 updated or up to date, 1 failed and rolled back, 2 rollback did not finish, 11 stopped on conflicts |
| `python update.py conflicts` | Lists the files the last update stopped on and where to compare each one. | 11 when some wait, 0 when none |
| `python update.py resolve FILE --mine` | Answers one conflict: `--mine` keeps yours, `--theirs` takes the update's, `--merged` uses the `.merged` file you edited. | 0 |
| `python update.py apply --prefer mine` | Installs, answering every open conflict the same way (`mine` or `theirs`). | as `apply` |
| `python update.py rollback` | Returns to the version and data saved before the last update. | 0 done, 1 stopped |
| `python update.py status` | Installed version, saved snapshots and the last five updates. | 0 |
| `python update.py auto` | One pass for a timer: checks and installs as the portal's Settings, Updates say. | as `check` or `apply` |
| `python update.py configure` | Shows or changes where updates come from (see below). | 0 |

`--config other.json` uses another settings file instead of `update.json`.

## How this folder runs the hub

`update.py` rebuilds and checks the hub this folder runs, so it needs to know which one that is. `setup.py` writes it into
`update.json`; a package started with `start.sh`, `start.ps1` or `docker compose` needs nothing. For a hub set up before
`setup.py` wrote this down (hub 1.232.0), say it once:

| How the hub runs | Say once |
|---|---|
| The package's Docker stack (`compose.yaml`) | nothing (`--kind package` goes back to it) |
| Docker with your own domain (`compose.standalone.yaml`) | `python update.py configure --kind domain` |
| Without Docker (`deploy/host/host.py`) | `python update.py configure --kind host` |

**From the source.** In a folder that holds the hub's source (a Git clone or GitHub's source ZIP) updates are the source of
each release, not the package. `setup.py` records the files as you downloaded them, so only files you changed count as yours.
A source folder without that record takes the original files from the release it came from; when GitHub has no such release,
you are asked about each file the update changes.

**Without Docker.** The settings and data stay in `~/.ai-hub`, outside this folder. Use the hub's own Python:
`.venv/bin/python update.py apply` (Windows: `.venv\Scripts\python update.py apply`), or any Python when the hub's is in `.venv`.

- A hub that starts at sign-in through its systemd entry (`host.py service`) is stopped, updated and started again by itself.
- A hub you started in a terminal, or with Windows Task Scheduler: stop it first. The update starts the new version once to
  check it, stops it and prints the command that starts it again.
- The snapshot holds the whole data folder except the hub's own checked backups, which are left alone. Python packages are
  installed again only when `requirements.txt` changed.

With `AI_HUB_DATA` set to a folder instead of a Docker volume, an update's snapshot does not hold the hub's data: make a full
backup in the portal first ([full backups](docs/full-backups.md)).

## Where updates come from

Whoever installs the hub chooses this, on the computer that runs it. The portal never changes it.

```
python update.py configure --repo owner/name --source release
python update.py configure --source branch --branch main
python update.py configure --source auto
```

- `release`: the latest published release of the repository.
- `branch`: every new commit pushed to the branch (the repository's default branch when `--branch` is empty).
- `auto` (the default): the latest release, or the default branch when the repository has no releases.

This repository releases each new version by itself: after a push to main, once the tests and a build of the image pass,
`.github/workflows/build-and-release.yml` publishes a release tagged with the `VERSION` in `server.py` if that version has none yet. So
`release` and `auto` follow every new version, and `branch` every commit, tested or not.

`--package-dir FOLDER` names the folder inside the repository that holds the package, when it is not the
root. `configure` with no options shows the current choice. The settings are kept in `update.json`.

## How it decides a version is newer

1. It reads the latest release, or the newest commit on the branch, as chosen above.
2. It reads that version's `server.py` (`VERSION = '…'`) and `SOURCE.json` (`source_revision`).
3. A higher `VERSION` is newer. With the same `VERSION`, a higher hub revision is newer. Following a
   branch, a new commit with the same version is newer too. An older version is never installed.

## Your own changes

`backups/updates/installed.json` records every file of the version installed last, and `backups/updates/base/`
keeps an untouched copy of them. On the next update each file is compared three ways: as installed,
as it is in your folder now, and as it is in the update.

- **Only the update changed it:** the update's version is written.
- **Only you changed it:** yours stays.
- **You both changed it:** the two are merged line by line, and a merged Python file must still compile.
- **A file you added** is never touched. A file you removed stays removed unless the update changed it.
- **A conflict** (you both changed the same lines, a changed file that is not text, or a file one side
  removed and the other changed) stops the update **before anything changes**, with exit code 11.

To settle conflicts:

1. `python update.py conflicts` lists them. For each file, `backups/updates/review/files/` holds
   `FILE.original`, `FILE.yours`, `FILE.update` and, for text, `FILE.merged` with conflict markers
   (`<<<<<<< yours`, `||||||| original`, `=======`, `>>>>>>> update`) where both sides changed the same lines.
2. Answer each one: `python update.py resolve FILE --mine`, `--theirs`, or edit `FILE.merged`, remove the
   markers and use `--merged`.
3. Run `python update.py apply` again. An answer counts only for the exact two versions you answered for:
   if either changes, the file is asked about again.

You can also answer in the portal (Settings, Updates), or set `"conflicts": "keep_mine"` or `"take_theirs"`
in `update.json` to answer every conflict the same way without stopping.

A folder installed before this existed has no record yet. Its first update takes the original of each file
from the package's `MANIFEST.sha256` and the matching release on GitHub, and asks you about any file it
cannot tell apart.

## What an update does

1. **Download.** The release asset `ai-workspace-hub-test.zip` when the release has one and this folder is not the
   hub's source, otherwise GitHub's source ZIP of that release or commit. Downloads stay on GitHub's own addresses and are
   capped at `max_download_mb`.
2. **Verify, before anything changes.** The ZIP must match the release's published `.sha256` file when
   there is one, every file must match the package's `MANIFEST.sha256` (or, for GitHub's source ZIP of a tag
   or commit, that commit's file list on GitHub), and the version inside must be the one GitHub announced. Unsafe archive entries
   (links, `..` paths) are refused. Any mismatch stops the update with the hub still running.
3. **Plan your changes** as above. A conflict stops here.
4. **Snapshot** into `backups/updates/<time>-<version>/`: every file the update replaces or removes
   (or, for a Git clone, the commit), the current hub image under a `rollback-…` tag, and each data
   volume as a `.tgz`. The hub is stopped while its volumes are copied, so the copy is consistent.
5. **Install**: write the planned files, rebuild, start, and wait until the hub's `/healthz?full=1`
   reports ok and the new version.
6. **Roll back automatically** if any part of step 5 fails: files, image and volumes go back to the
   snapshot and the old version starts again.

The hub is offline from the snapshot until the new version is healthy, usually a minute or two plus
the image build. The newest three snapshots are kept (`keep_snapshots`).

## Updates from the portal

When the hub is running, `update.py` tells it what it found and did, and the portal's **Settings, Updates**
shows the installed version, what is available, the last checks and installs, and any conflicts.

- **One-person hub:** press **Install** on an available update, or choose **Installs by itself**. You can
  also set how often to check and an hour window for installs.
- **Multi-user hub:** an available update goes to the **approvals inbox**. Owners approve it (or owners and
  the security role, when Settings, Updates says so); maintainers cannot. Installs never happen by
  themselves, and the install window is kept.
- Declining an update hides it until you press **Offer it again**. Alerts and notifications (in the
  Settings menu) can tell you when an update is ready, needs an answer, installed or rolled back.

The portal decides only whether and when to install. The repository, branch and source stay in
`update.json` on this computer. The hub cannot run `update.py` by itself, so to act on the portal's
choices it needs a timer that runs `python update.py auto` (below). `"hub_bridge": false` stops the updater
from talking to the hub; `"hub_installs": false` keeps the portal's answers from starting installs.

## Running it on a timer

`auto` does only what is due: a check when the portal asked for one or the last check is older than the
check interval, and an install when one is approved for exactly the version GitHub has now. Without an
answer from the hub it installs only with `"auto_install": true` in `update.json`. Run it every 15 minutes:

- **Linux, cron:** `*/15 * * * * cd /path/to/ai-workspace-hub-test && python3 update.py auto >> backups/update-auto.log 2>&1`
- **Linux, systemd:** a service and a timer, as root:

  ```
  # /etc/systemd/system/aihub-update.service
  [Service]
  Type=oneshot
  WorkingDirectory=/path/to/ai-workspace-hub-test
  ExecStart=/usr/bin/python3 update.py auto

  # /etc/systemd/system/aihub-update.timer
  [Timer]
  OnCalendar=*:0/15
  Persistent=true
  [Install]
  WantedBy=timers.target
  ```

  then `systemctl daemon-reload && systemctl enable --now aihub-update.timer`.
- **Windows, Task Scheduler:**

  ```
  schtasks /Create /TN "AI Hub update" /SC MINUTE /MO 15 /TR "powershell -NoProfile -File C:\path\to\ai-workspace-hub-test\update.ps1 auto"
  ```

The account running the timer needs Docker access, as for `start.sh`. Without Docker, run it as the user the hub runs as; a hub
started by hand is never stopped by a timer. `check` alone changes nothing and
exits with 10 when an update is available, if you would rather only be told.

## Rolling back by hand

`python update.py rollback` restores the newest snapshot that has not been used yet: package files,
image and volumes. Anything the hub saved after that snapshot is replaced by the snapshot's data. Run
it again to go back one more update, if an older snapshot is still kept.

## Git clones

If this folder is a Git clone of the repository, the update fetches the release tag (or branch commit) and
verifies its files the same way. With no commits of your own it fast-forwards. With commits of your own it
merges the update into your branch, so your changes stay; where both changed the same lines it stops before
changing anything, and you merge with Git or run `python update.py apply --prefer mine|theirs`. Uncommitted
edits to tracked files stop the update: commit them and it merges them. The snapshot is the commit and branch
you were on, so a rollback checks it out again. A clone whose `origin` points at another repository is refused.

## Settings

Put only the keys you want to change in `update.json` next to `update.py` (`configure` writes it for you).
Unknown keys are refused.

| Key | Default | Meaning |
|---|---|---|
| `repo` | `rickthestig/AI-Hub` | GitHub repository, `owner/name` |
| `kind` | `docker` | `docker` or `host` (without Docker); `configure --kind` sets this and the next three |
| `layout` | `package` | `source` when this folder holds the hub's source |
| `compose` | `docker compose` | The Compose command and file, as a list of words |
| `health_service` | `hub` | The hub's service in that file |
| `host_config` | empty | Without Docker: the settings file, when you start the hub with `--config` |
| `source` | `auto` | `release`, `branch`, or `auto` (latest release, else the branch) |
| `branch` | (default branch) | Branch to follow |
| `package_dir` | (repository root) | Folder inside the repository that holds the package, when it is not the root |
| `asset` | `ai-workspace-hub-test.zip` | Release asset to download |
| `token_env` | `GITHUB_TOKEN` | Environment variable holding a token, for a private repository |
| `conflicts` | `stop` | `stop` and ask, `keep_mine` or `take_theirs` |
| `check_hours` | `6` | Hours between checks made by `auto` (0: only when asked); the portal's setting wins |
| `auto_install` | `false` | Let `auto` install without a yes when the hub cannot answer |
| `hub_bridge` | `true` | Tell the hub what the updater does, and ask it what its owner chose |
| `hub_installs` | `true` | Let a yes in the portal start an install at the next `auto` pass |
| `max_download_mb` | `300` | Largest download and unpacked size accepted |
| `keep_snapshots` | `3` | Snapshots kept after a successful update |
| `backup_volumes` | `true` | Copy the data volumes into the snapshot (turning this off means a rollback cannot undo data changes) |
| `health_timeout_seconds` | `240` | How long the new version has to report healthy |

The full list, with the Docker commands used, is in `updater/config.default.json`.

## A private repository

Set the environment variable named by `token_env` (`GITHUB_TOKEN` by default) to a GitHub token with
read-only access to the repository's contents before running `update.py`. It is sent only to the
GitHub API, never to download hosts, and is never written to disk or printed. A timer needs the variable
in its own environment (for systemd, an `Environment=` or `EnvironmentFile=` line).

## If something goes wrong

- **"Another update is running"**: if none is, the last one was stopped hard. Delete
  `backups/updates/update.lock` and run the command again.
- **Stopped on conflicts (exit 11)**: nothing changed. See "Your own changes".
- **Stopped part-way** (Ctrl+C, power cut, Docker stopped): run `python update.py rollback`. The
  snapshot stays usable until a rollback from it finishes.
- **"Rollback did not finish" (exit 2)**: fix what stopped it (usually Docker), then run
  `python update.py rollback`. Everything needed is in the snapshot folder it names:
  - `code/` holds the old package files (`code-files.json` lists them), or `git.json` the old commit.
  - `snapshot.json` names the rollback image tag for each image; `docker image tag <rollback tag> <image>`
    puts one back.
  - `volumes/<volume>.tgz` holds each volume. With the hub stopped, restore one with:

    ```
    docker run --rm --network none --user 0:0 --entrypoint sh \
      --mount type=volume,source=<volume>,target=/v \
      --mount type=bind,source="$PWD/backups/updates/<snapshot>/volumes",target=/backup,readonly \
      <rollback tag> -c 'find /v -mindepth 1 -delete && tar -xzf /backup/<volume>.tgz -C /v'
    ```

`backups/` holds copies of your hub's data, including its secrets volume. Keep it private. It is left
out of Docker builds and of Git.
