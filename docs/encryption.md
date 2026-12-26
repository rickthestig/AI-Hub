# Encryption

What AI Workspace Hub encrypts, with which key, how to keep that key safe, and how to get back in if a key is lost. Hub 1.102.0 and later.
Code: [`hubstore/atrest.py`](../hubstore/atrest.py), [`hubstore/sealed.py`](../hubstore/sealed.py), [`hubweb/transport.py`](../hubweb/transport.py),
[`hubstore/offsite_crypt.py`](../hubstore/offsite_crypt.py). The wider picture is in [docs/security-overview.md](security-overview.md).

Computers, connected apps (Claude, Codex, OpenCode and others over MCP) and the Agent Kit keep working as before: nothing here changes how
they sign in or talk to the hub. A computer on client aihub-1.36.0 or later needs no update for it.

For cryptography in a FIPS 140-validated module, see [fips.md](fips.md) (hub 1.281.0, off unless you switch images). There, AES-256-CCM
takes the place of AES-256-GCM on this page.

## The keys

| Key | Where it lives | What it opens |
|---|---|---|
| **Web token** | The secrets volume (`/run/secrets/web_token` in the container), never in the database or a backup | Through a key derived from it: the data key (slot "token"), and every value sealed with `hubstore/sealed.py` |
| **Data key** | The `atrest_keys` table, only wrapped: once under the web token's key, once under the recovery key | The values encrypted at rest (below) |
| **Recovery key** | Written down by you. The hub keeps a copy, itself encrypted with the data key while encryption is on | The data key, encrypted backups, off-disk copies and deploy backups |

A copy of the database alone (a backup that leaves the server, a disk image without the secrets volume) opens nothing on its own.

## What is encrypted

- **Secrets for other services**, sealed with the web token since 1.99.0 whatever the setting below: alert and event webhook addresses, the
  audit trail webhook's header, S3 bucket secrets, sign-in provider (OIDC) client secrets, Git link and issue tracker tokens, chat app
  secrets. If the web token is lost these are entered again; the portal asks for them.
- **Encrypted at rest** (Settings, Security, Encryption, "Encrypt stored secrets"): the portal's authenticator-app (TOTP) secret, the Web
  Push sender key and the hub's copy of the recovery key. These open with the recovery key too, so changing the web token never locks you
  out of your own sign-in.
- **Backups** (on by default once encryption is on): each scheduled backup becomes `hub-YYYYmmdd-HHMMSS.sqlite3.aihb`, AES-256-GCM under the
  recovery key, checked before the plain file is removed. Backups stay plain until you have written the recovery key down. Restores
  (Settings, Data) and off-disk copies open them by themselves.
- **Off-disk copies**: always encrypted with the recovery key (unchanged).
- **Deploy backups** (the home deploy script's copy of the database before each deploy): encrypted by the running hub with the recovery key,
  through `python -m hubstore.atrest seal-stream`, then checked; any problem keeps the plain copy and the deploy goes on. Older deploy
  backups: `python3 deploy/encrypt_deploy_backups.py --backups <deploy backups folder> --dry-run`, then again without `--dry-run`.
- **Not encrypted by the hub**: the live database file and project files. Encrypt the disk they are on (below). The Encryption panel says
  whether it can see an encrypted disk under the data folder; inside some containers it cannot tell.

A new hub starts with encryption on. A hub that was in use before 1.102.0 keeps it off until you turn it on.

## Turning it on

1. Settings, Security, Encryption: **Show the recovery key**. Write it down somewhere other than this server (a password manager on another
   device, or paper), then tick **I wrote it down**. It is the same key off-disk copies use, so if you already wrote that one down you are done.
2. Tick **Encrypt stored secrets**. The hub rewrites the values above in one step and says how many.
3. Leave **Encrypt new backups** ticked.

Turning it off writes every value back as plain text; backups already encrypted stay encrypted.

## If the web token is lost or replaced

The hub keeps running, values encrypted at rest do not open, an alert says so, and new values are kept plain until you unlock:

```sh
docker compose exec hub python -m hubstore.atrest unlock     # asks for the recovery key; wraps the data key under the new token
docker compose exec hub python -m hubstore.atrest status     # data_key.opens should be true
```

Secrets sealed with the old web token (webhook addresses, bucket and provider secrets) are entered again in the portal, unless the backup
you start from carries their key (hub 1.104.0, an owner's choice, off by default: [full-backups.md](full-backups.md#carried-secrets)).
A new hub started from a backup in its first-run setup (hub 1.106.0, [start-from-backup.md](start-from-backup.md)) does this unlock itself
with the recovery key you enter there, and keeps a carried sealed-secrets key wrapped under its own web token.

## Opening a backup by hand

```sh
python3 deploy/restore_backup.py hub-20261210-031500.sqlite3.aihb --out hub.sqlite3            # asks for the recovery key
python3 deploy/restore_backup.py <deploy backup>/hub.sqlite3.aihb --key-file recovery.txt       # or read it from a file
```

## Going back to a hub older than 1.102.0

An older hub cannot read encrypted values. Before rolling back, run
`docker compose exec hub python -m hubstore.atrest off`. Encrypted backups stay readable with `deploy/restore_backup.py`.

## Encrypting the disk under the data folder

The database and project files are only as safe as the disk. Either put the data folder on a LUKS volume, or keep it inside a gocryptfs
folder. Stop the hub first and keep a copy of the data folder until the hub runs again.

```sh
# LUKS on a spare partition or disk (this erases it):
sudo cryptsetup luksFormat /dev/sdX1
sudo cryptsetup open /dev/sdX1 aihub-data && sudo mkfs.ext4 /dev/mapper/aihub-data
sudo mount /dev/mapper/aihub-data /mnt/aihub-data          # then move the data folder here and point compose.yaml at it

# or gocryptfs on the disk you have:
gocryptfs -init /srv/aihub-data.enc
gocryptfs /srv/aihub-data.enc /srv/aihub-data               # move the data folder in, point compose.yaml at it
```

Either way the volume must be unlocked before the hub starts after a reboot (crypttab with a key file on another device, or unlocking by
hand). The Encryption panel then shows the disk as encrypted.

## In transit

- **HTTPS** comes from the reverse proxy in front of the hub (SWAG, Caddy or nginx). Every computer and app should use an `https://` address.
- **Keys over plain HTTP** (Settings, Security, Encryption): when a computer's or app's key reaches the hub over plain HTTP from another
  machine, the hub can allow it, allow it and alert you (the default), or turn it away. The portal, sign-in pages and the server itself
  are never turned away. Turn them away only once every computer uses `https://`.
- **HSTS**: off by default. When on, browsers that reach the hub over HTTPS use only HTTPS for this host name for a year. It covers every
  site on that host name, so turn it on only when all of them use HTTPS.
- **Syslog**: the audit trail can forward over TLS (protocol `tls`, usually port 6514), checked against the system's certificate store.
- **PostgreSQL**: TLS as the database address asks (docs/postgres-and-standby.md).

## Command line

In the hub's container (`docker compose exec hub python -m hubstore.atrest <command>`): `status`, `unlock`, `off`, and `seal-stream` /
`check-stream`, which the deploy script uses.
