# Recovery targets by project (hub 1.190.0)

Board, Work Log, Recovery targets says which projects would miss their recovery targets if the hub's host were lost now.

## Targets

Per project, the owner sets a recovery time (how long a recovery may take, RTO) and an acceptable data loss (how much recent work may be
lost, RPO), both in minutes.

## What is measured

- **Data loss.** A lost host is recovered from the newest kept backup, which holds every project, revision and stored file
  (docs/full-backups.md). A project's last recoverable save is its newest revision at or before that backup. If it saved since, those
  revisions are at risk, and so is the time from the backup to now. A target shorter than the time between scheduled backups (AI_BACKUP_HOURS,
  24 by default) is flagged, since that schedule cannot meet it. With a standby hub on one PostgreSQL database
  (docs/postgres-and-standby.md), losing a host loses no saves.
- **Recovery time.** Rehearse losing the host opens a copy of the newest backup (decrypted with the recovery key when it is encrypted) in a
  folder of its own, in a separate process on the code the hub runs. It measures the time until the restored hub has opened and checked its
  storage, then the time to the first verified task: a new computer key takes a sync of the most recently saved project, a file of that
  revision is read back and its SHA-256 checked, and the task is reported done. It also sends the kind of save a lost controller could still
  hold, built on a revision the restored hub never got, and checks that it is refused rather than merged. The folder is deleted afterwards;
  the live hub is not touched apart from the rehearsal's record.

A project with no rehearsal yet shows recovery time as unknown and is listed as at risk; one whose last rehearsal failed misses. A rehearsal
over 30 days old is noted.

Restoring service configuration, the web token, compose files and proxy settings on a new machine is outside the rehearsal; see
docs/restore-drill.md for an off-site copy's check.

## Operations

`continuity_set(project_id, rto_minutes, rpo_minutes)`, `continuity_clear(project_id)`, `continuity_status()`,
`continuity_rehearse(timeout)`. Admin operations; setting targets and rehearsing are the owner's, and a rehearsal needs a fresh sign-in.
