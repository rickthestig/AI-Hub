# Starting a new hub from a saved backup

Hub 1.106.0. A new hub can take a full backup of another hub as its whole starting point: every project with its revisions and stored
files, the people and their keys, skills, memories, settings and the board. Use it to move a hub to another computer or another install
type (host, local package, domain), or to bring a hub back from an off-disk copy. Code: [`hubstore/start_from.py`](../hubstore/start_from.py),
the setup steps in [`hubweb/first_run.py`](../hubweb/first_run.py) and [`hubweb/setup_web.py`](../hubweb/setup_web.py).

## What you need

- A backup the old hub made: `hub-YYYYmmdd-HHMMSS.sqlite3`, or `hub-YYYYmmdd-HHMMSS.sqlite3.aihb` when it is encrypted. They are in
  `<data>/backups` on the old hub's disk; off-disk copies and the copies a computer keeps (`aihub.py backups auto`) are the same files.
- The old hub's **recovery key**, when the backup is encrypted or the old hub had encryption at rest on (every hub made since 1.102.0
  starts with it on). The key is used to open the backup on the new hub and is never written to its disk.
- A new hub on SQLite storage (the default) that has nothing of its own yet: no projects besides the two built-in ones and no computer or
  app keys. A hub that is already in use is never replaced. A hub on PostgreSQL takes a backup with
  `python -m hubstore.pg_move --from FILE --replace` instead, after opening an encrypted one with `deploy/restore_backup.py`
  ([postgres-and-standby.md](postgres-and-standby.md)).

## In the browser

1. Install the new hub as usual and open its setup page with the setup code your install printed.
2. Choose **Start from a saved backup** (or **Start fresh** for an empty hub).
3. Choose the backup file and enter the recovery key, then **Send and check**. The file goes up in 8 MiB parts; if the connection drops,
   press the button again and it carries on where it stopped. The hub then opens the backup, runs the full restore test (every file of each
   project's newest revision is there, a sample of stored files still matches its checksum, the counts match the backup's label) and shows
   what it holds: projects, revisions, people, keys, skills, memories, when and by which hub version it was made, and whether the old hub's
   chat and webhook secrets come along. A wrong recovery key costs no second upload.
4. Decide about sign-in. The backup brings the old hub's sign-in: its passkeys, password and authenticator, or team sign-in. A passkey only
   works at the web address it was made for, so if the new hub has a different address, or you no longer have the old password and
   authenticator, tick **Make a new sign-in here instead of the old hub's**. The page ticks it for you when the backup has passkeys only.
5. Press **Start from this backup**. The hub stops and its restart policy starts it again (Docker's `restart: unless-stopped` in the
   packages, `Restart=on-failure` for the host install's service; a hub started by hand needs starting again). Before it opens its
   database it checks once more that it is still new, puts its own database aside in `<data>/start-from/replaced-<time>/`, and takes the
   backup's place. The page waits, then sends you to sign in as on the old hub, or to create the new sign-in if you ticked the box.

## From a command line

Where the hub runs (in its container for the Docker installs):

```
python -m hubstore.start_from stage /path/to/hub-20261214-101500.sqlite3.aihb   # asks for the recovery key when it is needed
python -m hubstore.start_from stage FILE --key-file KEYFILE --reset-sign-in      # or read it from a file; make a new sign-in
python -m hubstore.start_from status
python -m hubstore.start_from cancel
```

Without Docker (`deploy/host`), run it in the hub's folder with its own Python and tell it where the hub's data and web token are, as in your
`config.json` (these are the defaults on Linux and macOS):

```
AI_DATA=~/.ai-hub/data WEB_TOKEN_FILE=~/.ai-hub/secrets/web-token .venv/bin/python -m hubstore.start_from stage FILE
```

Then restart the hub. `stage` runs the same checks as the page.

## What comes along, and what does not

- **Stored secrets encrypted at rest** (authenticator secret, saved tokens and keys the hub keeps): they open on the new hub. The new hub's
  web token is different, so the data key is wrapped again under it with the recovery key, as `python -m hubstore.atrest unlock` does.
  The recovery key stays the same: keep using the one you wrote down for the old hub.
- **Sealed secrets** (chat app signing secrets, webhook addresses and signing secrets, the keys of projects linked to another hub, of jobs
  taken from one and of its marketplace): they come along only when the old hub's encrypted
  backups carried their key ([full-backups.md](full-backups.md#carried-secrets)). The new hub keeps that key wrapped under its own web
  token (meta row `sealed_carried`) and opens old values with it; a hub moved again carries it on. Otherwise enter them again, as the
  portal asks.
- **Computers and apps** keep their keys and find the new hub once their client points at its address (`aihub.py setup --url`, or edit
  the client config). A project folder with saves made after the backup stops and asks which version to keep
  ([full-backups.md](full-backups.md#restoring)).
- **Not in a backup**: the old hub's web token and setup code, its TLS certificates and proxy settings, and anything outside the database
  (the deploy log, off-disk copy folders). Settings that name the old address, such as `PUBLIC_ORIGIN`, a Git link's push key on a
  computer or alert destinations, may need checking.

## When it does not work

- "This hub is already in use": the hub has projects or keys of its own. Start from a fresh install, or use `deploy/restore_backup.py`
  with the hub stopped ([full-backups.md](full-backups.md#restoring)).
- "This backup did not pass the full restore test": the file is damaged or not a hub backup. Nothing changed; try another copy.
- The setup page shows "The backup was not used" after the restart: someone made a project or a key on the new hub meanwhile, or the file
  could not be moved. The hub's own database is untouched; the reason is on the page and in the hub's log.
- To go back after a move: stop the hub and put `<data>/start-from/replaced-<time>/hub.sqlite3` back in place of `hub.sqlite3`.

## Security

Every step needs the setup code, which only someone on the server can read, and a wrong code counts toward the same lockout as a wrong
password. The setup page is closed for good once a sign-in exists, including the one a backup brings. The staging folder
`<data>/start-from` holds the backup while it is checked and is as sensitive as the database; it is emptied when the backup is used or
cancelled. See [security-overview.md](security-overview.md).
