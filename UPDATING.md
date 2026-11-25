# Updating your hub

`update.py` checks this hub's GitHub repository for a newer version, installs it, and puts the old
version and its data back if the new one does not start healthy.

## What you need

- Python 3.8 or newer on the computer that runs Docker (standard library only, nothing to install).
- Docker running, the same as for `start.sh` / `start.ps1`.
- Package files you have not edited. Your own files (`.env`, `update.json`, `backups/`) are never touched.

## Commands

Run these in the install folder. `./update.sh` (Linux, macOS) and `.\update.ps1` (Windows) are
shortcuts for `python update.py`.

| Command | What it does | Exit code |
|---|---|---|
| `python update.py check` | Says whether GitHub has a newer version. Changes nothing. | 10 when one is available, 0 when not |
| `python update.py apply` | Snapshots, installs the newer version, rebuilds and checks health. Rolls back on failure. | 0 updated or already up to date, 1 failed and rolled back, 2 rollback did not finish |
| `python update.py rollback` | Returns to the version and data saved before the last update. | 0 done, 1 stopped |
| `python update.py status` | Installed version, saved snapshots and the last five updates. | 0 |

`--config other.json` uses another settings file instead of `update.json`.

## How it decides a version is newer

1. It reads the latest release of the repository. If the repository has no releases, it uses the newest
   commit on the default branch (or the branch set in `update.json`).
2. It reads that version's `server.py` (`VERSION = '…'`) and `SOURCE.json` (`source_revision`).
3. A higher `VERSION` is newer. With the same `VERSION`, a higher hub revision is newer. An equal or
   older version is never installed.

## What an update does

1. **Download.** The release asset `ai-workspace-hub-test.zip` when the release has one, otherwise
   GitHub's source ZIP of that release or commit. Downloads stay on GitHub's own addresses and are
   capped at `max_download_mb`.
2. **Verify, before anything changes.** The ZIP must match the release's published `.sha256` file when
   there is one, every file must match the package's `MANIFEST.sha256`, and the version inside must be
   the one GitHub announced. Unsafe archive entries (links, `..` paths) are refused. Any mismatch stops
   the update with the hub still running.
3. **Snapshot** into `backups/updates/<time>-<version>/`: every file the update replaces or removes
   (or, for a Git clone, the commit), the current hub image under a `rollback-…` tag, and each data
   volume as a `.tgz`. The hub is stopped while its volumes are copied, so the copy is consistent.
4. **Install**: replace the package files, rebuild, start, and wait until the hub's `/healthz?full=1`
   reports ok and the new version.
5. **Roll back automatically** if any part of step 4 fails: files, image and volumes go back to the
   snapshot and the old version starts again.

The hub is offline from the snapshot until the new version is healthy, usually a minute or two plus
the image build. The newest three snapshots are kept (`keep_snapshots`).

## Rolling back by hand

`python update.py rollback` restores the newest snapshot that has not been used yet: package files,
image and volumes. Anything the hub saved after that snapshot is replaced by the snapshot's data. Run
it again to go back one more update, if an older snapshot is still kept.

## Git clones

If this folder is a Git clone of the repository, the update fetches the release tag (or branch commit),
verifies its files the same way, and fast-forwards to it. The snapshot is the commit you were on, so a
rollback checks it out again. Uncommitted edits to tracked files stop the update. A clone whose
`origin` points at another repository is refused.

## Settings

Put only the keys you want to change in `update.json` next to `update.py`. Unknown keys are refused.

| Key | Default | Meaning |
|---|---|---|
| `repo` | `rickthestig/AI-Hub` | GitHub repository, `owner/name` |
| `source` | `auto` | `auto`: latest release, else the branch. `release` or `branch`: only that |
| `branch` | (default branch) | Branch to follow when there is no release |
| `package_dir` | (repository root) | Folder inside the repository that holds the package, when it is not the root |
| `asset` | `ai-workspace-hub-test.zip` | Release asset to download |
| `token_env` | `GITHUB_TOKEN` | Environment variable holding a token, for a private repository |
| `max_download_mb` | `300` | Largest download and unpacked size accepted |
| `keep_snapshots` | `3` | Snapshots kept after a successful update |
| `backup_volumes` | `true` | Copy the data volumes into the snapshot (turning this off means a rollback cannot undo data changes) |
| `health_timeout_seconds` | `240` | How long the new version has to report healthy |

The full list, with the Docker commands used, is in `updater/config.default.json`.

## A private repository

Set the environment variable named by `token_env` (`GITHUB_TOKEN` by default) to a GitHub token with
read-only access to the repository's contents before running `update.py`. It is sent only to the
GitHub API, never to download hosts, and is never written to disk or printed.

## Checking on a schedule

`check` changes nothing and exits with 10 when an update is available, so it can run from cron or Task
Scheduler, for example every morning:

```
0 8 * * * cd /path/to/ai-workspace-hub-test && python3 update.py check
```

Running `apply` on a schedule works too, but it restarts the hub whenever a new version is published.

## If something goes wrong

- **"Another update is running"**: if none is, the last one was stopped hard. Delete
  `backups/updates/update.lock` and run the command again.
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
