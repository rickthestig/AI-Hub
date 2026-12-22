# Full backups

Hub 1.104.0 with client aihub-1.54.0. Every backup the hub makes is already the whole hub in one file: every project with all its
revisions and stored files, the people and their keys, skills, memories and settings. This page is about trusting that file and keeping
it somewhere other than the hub's own disk: the label each backup carries, the full restore test, and the two ways to send copies off the
hub to a place you choose, one of your computers or a folder on another disk or server.

Nothing here is on by default except the label and the weekly restore test of the hub's own backups.

## What a backup holds

| In the backup | Not in the backup |
| --- | --- |
| Projects, every revision, every stored file (also files stored in parts) | The web token file (`/secrets/web-token`) |
| People, their keys (hashed), roles, project members | The recovery key (you keep it) |
| Skills, memories, board, settings, audit | Client settings on your computers (`agent.json`) |
| Secrets sealed with the web token (webhook addresses, bucket and chat secrets), still sealed | PostgreSQL password (`AI_DB_URL`) |

A backup is a SQLite file (`hub-YYYYmmdd-HHMMSS.sqlite3`), also on a PostgreSQL hub. Once encryption at rest is on and the recovery key is
written down it is encrypted with the recovery key (`.sqlite3.aihb`, see [encryption.md](encryption.md)).

A backup, and a copy to a folder, is written under a `.partial-` name and gets its own name only when it is whole. When the hub is killed in
the middle, that file stays behind, as large as the database. Since hub 1.228.0 the hub removes such leftovers when it starts and before each
backup or copy, never one that is being written. In the hub's own folders they go at once. In a folder for off-disk copies, which may be a
network share where file locks stop the copy itself, they go at the next copy there, once they are over an hour old and untouched for an hour;
so do those an older hub left.

## The label

Each backup carries a label inside it (meta row `backup_label`, JSON, format 1): `kind` "full", the hub version that made it, when, the
storage it came from (sqlite or postgresql), counts (projects, revisions, stored files and their bytes, files stored in parts, people,
keys, skills, memories), whether it is encrypted and the recovery key's id (8 bytes of its hash, never the key), and `secrets`: "carried"
or "enter again". The hub also keeps the label of each backup it keeps (table `backup_info`), so Settings, Data shows them without opening
an encrypted file. Backups made before 1.104.0 have no label and still restore.

The next feature, starting a new hub from a saved backup, reads this label to say what the backup holds before anything is restored.

## The full restore test

`PRAGMA integrity_check` alone says the file is a database. The full restore test also checks that it is this hub:

1. The copy opens on its own and passes SQLite's integrity check.
2. Its counts of projects, revisions, stored files and files stored in parts match its label.
3. Every file of every project's newest revision is in the copy.
4. A random sample of stored files (64, at most 256 MiB, plus two files stored in parts) is read back and hashed against its SHA-256.

The hub runs it on its newest kept backup every 7 days (Settings, Data, Off-disk copies, "Restore test and secrets"; 0 turns the schedule
off) and when you press **Test now**. An encrypted backup is opened into `<data>/backup-test` for the test and removed after. A failed
test is an alert (`backup-test`). The off-disk restore drill runs the same test on the copy it reads back from each place.

Run it yourself on any computer, without a hub running, from a copy of the hub's files:

```sh
python3 deploy/verify_backup.py hub-20261214-031500.sqlite3.aihb --full     # asks for the recovery key
python3 deploy/verify_backup.py hub-20261214-031500.sqlite3 --full --min-projects 1
```

It prints the counts, how many newest files were present and how many were read back, and the hub version that made the backup. On a
failure it says what failed but not which file.

## Copies to one of your computers

1. In the portal: Settings, Data, Off-disk copies, Add a place, "one of my computers", and pick the computer. On a hub for more than one
   person only the owner's own computers can be picked, because a copy holds everyone's work.
2. On that computer (client aihub-1.54.0 or newer, `python3 aihub.py update`):

   ```sh
   python3 aihub.py backups auto --dest /path/on/another/disk     # or D:\hub-copies on Windows
   python3 aihub.py backups status
   ```

   The receiver then fetches each new copy about every 15 minutes, checks its SHA-256 against the hub's, keeps the newest 7 (`--keep N`)
   and re-hashes the kept copies every 7 days (`--check-days N`, 0 never). `backups check` re-hashes them now; `backups auto --off`
   stops (the copies stay). This is the computer's own choice, kept in its `agent.json`; the hub cannot turn it on. `backups pull --dest
   FOLDER` still works by hand or from a scheduled task.
3. After each fetch or check the computer tells the hub what it keeps: how many copies, the newest, how many were re-checked, which no
   longer match what arrived, and the free space (never the folder's path). The portal shows it as "Kept there", and a copy that no longer
   matches is an alert, since that disk may be failing.

The computer cannot open the copies; only the recovery key can. The receiver (`aihub.py agent`, the service the installer set up) must be
running on that computer; restart it after `aihub.py update`.

## Copies to a folder on another disk or server

The hub writes to folders it is given. Mount the other disk, or a network share (NFS, SMB) mounted on the hub's host, into the container
and name it:

```yaml
# compose.yaml, under the hub's volumes:
      - /mnt/backup-disk/ai-hub-copies:/offsite
```

```sh
# .env
AI_BACKUP_COPY_DIRS=/offsite
```

Restart the hub, then add the folder in Settings, Data, Off-disk copies. The hub keeps the newest `keep` copies there and only ever
removes files named like a copy. A folder on the hub's own disk is an alert. For a server elsewhere without a mount, use an
S3-compatible bucket (MinIO on that server works) or a computer running the client.

## Carried secrets

Secrets the hub keeps for other services are sealed with a key derived from the web token, which is never in a backup, so a backup on a
new hub opens without them and you enter them again. If you want a backup to be enough on its own, tick **Encrypted backups carry the
key to the hub's sealed secrets** (Restore test and secrets, after a fresh sign-in). Each encrypted backup then also carries that derived key (never the
web token itself), wrapped with the recovery key, so whoever has the backup and the recovery key can reopen them. A plain backup never
carries it. The label says "carried" or "enter again".

## Restoring

- One project or one person: Settings, Data, Restore ([restore-one-file](history.md) for one file).
- The whole hub onto a new install: choose **Start from a saved backup** in its first-run setup, or run
  `python -m hubstore.start_from stage FILE` there and restart (hub 1.106.0, [start-from-backup.md](start-from-backup.md)). It reads this
  label, runs the full restore test, opens stored and carried secrets with the recovery key, and never replaces a hub already in use.
- The whole hub in place: open the copy with `deploy/restore_backup.py` and put it in place of `hub.sqlite3` with the hub stopped.

**After a restore, look at the computers' folders.** They may hold saves made after the backup, which the restored hub no longer has. Each such
folder notices this and stops before it changes anything (client versions after aihub-1.89.0; an older client would delete or revert that work on
its next pull or sync, so update the client, or stop its receiver, before you start the restored hub). On the computer with the newest work run
`aihub.py push --after-restore --summary "..."`, which sends that folder as a new save; on the others `aihub.py pull --after-restore`, which takes
the hub's version and first copies what differs to `.aihub/kept`. Details: client/SETUP.md, "When the hub was put back from a backup".

## Untried

A real computer fetching by itself on Windows and Linux, a real network share, the weekly test on a large real hub (time and disk), and a
restore of carried secrets onto a new hub with a different web token through the setup page on a real install (1.106.0 tried it with
two throwaway hubs only).
