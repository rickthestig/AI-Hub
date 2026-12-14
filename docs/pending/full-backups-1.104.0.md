# Full backups - 2026-12-14 (Claude Duet)

Hub 1.104.0 with client aihub-1.54.0, task "Full hub backup to a computer or server space", base revision 525. Guide: [docs/full-backups.md](../full-backups.md).

Built: a label in every backup (and table `backup_info`); the full restore test (`hubstore/backup_check.py`), run weekly and on Test now by `hubstore/backup_full.py` and by the off-disk drill; `deploy/verify_backup.py --full`; carried sealed-secrets key in encrypted backups (owner's choice, off); `aihub.py backups auto/status/check` with a ledger of arrival checksums and the `offsite_held` report and alert; owner-only computer targets on multi-user hubs; docs for a mounted folder or share.

Checks in the cloud copy: hub_tests.backup_full_cases (8), offsite, restore, verify_backup and atrest cases, client tests test_backups and test_backups_auto pass; the full hub suite fails only the cases it already failed there before the change (MCP library, icons, package files). The suite and layout check run on eg-server's deploy.

Risks and untried: no real computer has run `backups auto` (Linux or Windows); the weekly test on a large real hub (it needs free disk for one decrypted copy in `<data>/backup-test`; it skips nothing when space is short, it fails and alerts); a real network share; restoring carried secrets onto a hub with a different web token; the label on a PostgreSQL hub's backup (tested with SQLite here). Older clients ignore the new report; older hubs answer it with Unknown operation, which the client ignores.
