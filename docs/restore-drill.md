# Verify an offline backup

Use an isolated machine and a completed, standalone SQLite backup or encrypted `.aihb` copy. Never use a live database. Provide a trusted temporary directory with free space for a full decrypted database. Keep the recovery key separate.

From the Hub source root run

```sh
python deploy/verify_backup.py COPY --min-projects 1 --min-checkpoints 1
```

Replace COPY with the backup path. Set minimum counts using a known inventory for that date. The encrypted format requires the cryptography package. Enter the key at the hidden prompt, or use `--key-file FILE` with an access-controlled file.

The verifier checks a temporary copy, runs SQLite integrity checks and compares project and checkpoint counts. Add `--full` (hub 1.104.0) to also run the hub's full restore test: the backup's label must match, every file of each project's newest revision must be present, and a sample of stored files must hash to their SHA-256 ([full-backups.md](full-backups.md)). It names what failed, not which file. Record the date, backup identifier, counts and outcome. The temporary copy is removed after normal completion and handled errors. Check for leftover staging files after forced termination.

On failure, preserve the original backup. Check the key and available storage, then try a separate known-good copy. For a manual drill, use `python deploy/restore_backup.py COPY --out drill.sqlite3` for an encrypted backup in an isolated directory. Treat the output as sensitive and remove it after inspection.

Passing this check verifies the database copy only. Separately rehearse restoring service configuration, credentials, file storage and application startup before relying on a disaster recovery plan.
