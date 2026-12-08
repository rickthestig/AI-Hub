# Deploy backups on the 4 TB drive - 2026-12-08 (Claude Code on eg-server)

The deploy backups (about 1.5 GB each, 324 of them) had filled eg-server's main drive, and a deploy failed with "database or disk is full".

- On eg-server: the newest 30 backups were copied to `/mnt/files/ai-hub-deploy-backups` and checked, the rest were removed (Erek's choice), and
  `/home/eg/server/ai-hub-deploy-backups` is now a link to that folder. The main drive went from 100% to 46% used.
- `deploy/home-deploy.py`: the rollback step moved the failed source into the backup folder with a rename, which cannot cross drives, so with
  the link in place every failed promotion would have ended in "ROLLBACK FAILED". It now uses `shutil.move`.
- `deploy/home-deploy.py`: after a deploy goes live, `prune_backups` keeps the newest 30 backups (`KEEP_BACKUPS`). It removes only folders
  with the script's own name pattern, never a link, never the backup just made; a fault while pruning is printed and does not fail the deploy.
- `deploy/test_home_deploy.py`: 5 new tests (cross-drive rollback, backups through a link, pruning, no pruning after a failure, a pruning fault).
- Not done: the rollback and candidate image tags (`ai-hub:before-*`, `ai-hub:candidate-*`) are still never pruned.
- The pinned copy `/home/eg/server/ai-hub-home-deploy.py` has to be replaced by hand for any of this to take effect.
