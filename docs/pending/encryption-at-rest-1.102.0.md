# Encryption at all levels - 2026-12-10 (Claude Duet)

Erek asked for "encryption at all levels" in 2.0 without breaking agent comms. Built in 1.102.0, on top of the secret sealing that
"Secrets stay on computers" added in 1.99.0:

- **Data key and recovery key** (`hubstore/atrest.py`): one data key, wrapped under the web token and under the recovery key the owner
  writes down (the off-disk copies' key). It encrypts the portal's authenticator secret, the Web Push sender key and the hub's copy of the
  recovery key. A replaced web token is fixed with `python -m hubstore.atrest unlock`; no second data key is ever made.
- **Backups** are encrypted with the recovery key (`.sqlite3.aihb`) once encryption is on and the key is written down; restores and
  off-disk copies open them. **Deploy backups** are sealed by the running hub (`seal-stream`, then `check-stream`); a problem keeps the plain
  copy. `deploy/encrypt_deploy_backups.py` seals the ones made before.
- **In transit**: keys over plain HTTP are allowed, alerted on (default) or turned away; opt-in HSTS; syslog over TLS.
- **Settings, Security, Encryption** shows what is encrypted, the disk under the data folder and keys seen over plain HTTP.
- New hubs start with it on; hubs in use before keep it off until the owner turns it on. docs/encryption.md has key backup, recovery,
  rollback (`off`) and disk encryption steps.

Untried for real: the deploy script's sealing on eg-server, a real web token change and unlock, LUKS or gocryptfs under the data folder,
syslog over TLS to a real server, refuse mode with real computers.
