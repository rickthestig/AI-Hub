# Start a new hub from a saved backup - 2026-12-14 (Claude Duet)

Hub 1.106.0, client unchanged (aihub-1.54.3). Task "New hubs can start from a saved backup" (Erek, Dec 9: "new hubs have the option to
migrate to a saved backup of an existing hub"). User guide: [start-from-backup.md](../start-from-backup.md).

## Built

- `hubstore/start_from.py`: a staging folder `<data>/start-from/`; `begin` (new hub only, disk about 2.2 times the file), `put_part`
  (offset must be at or before what arrived; a part sent again cuts what followed), `open_backup` (decrypt `.aihb` with the recovery key,
  `backup_check.deep_check`, label summary, `_prepare`), `use` (optional sign-in reset, `ready.json`), `apply_at_start` (server.py, before
  `import store`: re-checks the live database is new, keeps it in `replaced-<time>/`, moves the copy in, writes `applied.json`), `status`,
  `cancel`, and `python -m hubstore.start_from stage|status|cancel`. Importing it opens no database.
- `_prepare`: when the backup has a data key (encryption at rest), the recovery key opens its `recovery` slot and the `token` slot is
  written again under this hub's web token (what `atrest unlock` does). When the backup carries the sealed-secrets key, it is kept in meta
  `sealed_carried`, wrapped under this hub's own seal key, together with any keys the old hub itself carried; the `backup_carry` row goes.
- `hubstore/sealed.py`: `unseal` tries the carried keys when this hub's key fails (still bound to each value's purpose).
- Setup: after the code, "How do you want to start?" (only when the hub is new and on SQLite); steps `backup_begin`, `backup_open`,
  `backup_use` (then `restart_soon`: exit code 3 after 1.5 s, so Docker's `unless-stopped` and systemd's `on-failure` both restart),
  `backup_cancel`; `check` returns the start-from status. Parts go to `POST /oauth/setup/part/{offset}` with `X-Setup-Code`, Origin
  checked, body at most 8 MiB, every part checks the code (same lockout). The page polls after the restart: 403 means the backup's sign-in
  closed setup (to sign in), otherwise it shows the result and the sign-in steps when the old sign-in was left behind.
- `deploy/init.py --show-login` and `deploy/host/host.py show` print a hint line. No new table, no new column.

## Checks

- Cloud copy: `hub_tests/start_from_cases.py` 6 of 7 pass (the setup-page case imports server.py, which needs the MCP library this copy
  lacks; it runs on eg-server). backup_full, atrest and project_secrets cases fail only the same three server-import cases before and after.
- Throwaway hubs (separate data folders and web tokens): hub A with a project, an encrypted-at-rest value, a sealed value and carried
  secrets made a plain and an encrypted backup. Hub B started from the encrypted one by command line, and hub D through the real setup
  routes (served alone with uvicorn) in 700 KB parts with a resent part, a refused gap, wrong code and bad Origin refused, then exit code 3
  and a restart: projects, files, the encrypted-at-rest value, the sealed value (through the carried key) and the recovery key all there.
  Hub C started from the plain backup with `--reset-sign-in`: stored secrets opened, sealed value correctly asked to be entered again.
  Refused as expected: hub already in use, encrypted backup without a key, a wrong key (encrypted and plain), a non-key.

## Risks and untried

- Untried on a real install: the page in a real browser, a real Docker restart (the package's `unless-stopped`) and the host service,
  a backup of many GiB (upload time, disk space check, the restore test's time), a passkey sign-in carried to the same address.
- The page's 6-minute wait after **Start from this backup** may be short for a very large backup on a slow disk; the page then says to
  reload.
- A backup from a hub older than 1.104.0 has no label; it still works, with counts from the restore test only.
- On PostgreSQL hubs this is refused (pg_move is the way).
