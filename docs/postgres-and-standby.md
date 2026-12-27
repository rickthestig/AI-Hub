# PostgreSQL storage and a standby hub (hub 1.67.0)

The hub keeps everything in one SQLite file (`hub.sqlite3` in the data folder) unless you tell it otherwise. That stays the default and
needs no setup. A one-person or homelab hub should keep it.

For a team that has outgrown one container, the hub can instead keep its data in a **PostgreSQL** database. With PostgreSQL you can also run
a **standby hub**: a second instance of the hub that waits, and takes over by itself when the first one stops or its machine fails.

- Set `AI_DB_URL` and the hub uses PostgreSQL. Unset it and the hub uses `hub.sqlite3` again.
- `python -m hubstore.pg_move` copies a SQLite hub into PostgreSQL, and back.
- Set `AI_FAILOVER=1` on two or more instances that share one PostgreSQL database: one serves, the others wait.

## What changes with PostgreSQL, and what does not

- **Everything that was in `hub.sqlite3`** is in PostgreSQL: projects, revisions and file contents, memories, skills, people, keys,
  settings, the audit trail and the search index. The hub creates its own tables, a case-insensitive collation and a few helper functions
  in the database's `public` schema when it starts. Give the hub a database of its own.
- **The data folder** (`AI_DATA`, `/data` in the container) still holds the hub's backups and its temporary upload files. The SQLite file is
  not used while `AI_DB_URL` is set; the move tool only reads it, so it stays as it was.
- **The web token** still seals the secrets kept inside the database (connector tokens, webhook secrets and the like). Every instance of the
  hub that uses the database needs the same web token.
- **Backups** are still SQLite files (`hub-YYYYMMDD-HHMMSS.sqlite3`), made from one consistent snapshot of the database. Off-disk copies,
  the restore drill and restoring a project or a person from a backup work as before. The Status page shows the database's size and
  "PostgreSQL" under it.
- **Search** uses PostgreSQL's own full-text search. It finds the same words, but ranks results a little differently from SQLite, and file search
  minds accents: `unicode` finds "Ünïcode" on SQLite only.
- **A NUL character** in a text (terminal output has them now and then) cannot be kept by PostgreSQL. The hub puts the replacement character (U+FFFD)
  in its place, also when it copies a SQLite hub (1.329.0). Files keep every byte.
- Computers, agents, connectors and the portal see no difference.

### What the database needs

- PostgreSQL **14 or newer**. The hub was tested on PostgreSQL 16.
- A database with **UTF8** encoding. The official `postgres` images make UTF8 databases. For a database you create yourself:
  `CREATE DATABASE aihub OWNER aihub ENCODING 'UTF8' TEMPLATE template0;`
- A server built with **ICU** (the official images and the usual Linux packages are). The hub uses it to compare names without regard to
  case, as SQLite did.
- A role that **owns** the hub's database. It does not need to be a superuser.
- Enough connections: each active instance opens up to `AI_DB_POOL` (40) plus two; a standby keeps one open while it waits. PostgreSQL's
  default of 100 is enough for an active instance and a standby.

When something is missing, the hub stops at start and says what to fix.

## Settings

| Setting | What it does |
|---|---|
| `AI_DB_URL` | The database: `postgres://user:password@host:5432/dbname?sslmode=require`. Unset: SQLite in the data folder. |
| `AI_DB_URL_FILE` | A file that holds the address instead, such as a Docker secret. Used before `AI_DB_URL`. |
| `AI_DB_POOL` | The most database connections one instance opens (default 40, at least 4). |
| `AI_FAILOVER` | `1` makes this instance one of an active and standby pair (or more) sharing the database. Needs `AI_DB_URL`. |
| `AI_FAILOVER_LEASE` | Seconds a standby waits after the active instance stops answering before it takes over (default 15, at least 5). |
| `AI_NODE_NAME` | This instance's name on the Status page and in `python -m hubstore.ha status` (default: the host name). Give each instance its own. |
| `AI_HEALTH_URL` | The address `python -m hubstore.ha check` asks when this instance is the active one (default `http://127.0.0.1:8790/healthz`). |

Settings in the address's query (after `?`, joined with `&`):

- `sslmode`: `disable`, `allow`, `prefer` (the default), `require`, `verify-ca` or `verify-full`. Use `verify-full` with `sslrootcert`
  when the connection crosses a network you do not control.
- `sslrootcert`: the CA file the server's certificate must chain to (with `verify-ca` or `verify-full`).
- `password_file`: read the password from this file instead of the address, so the password is never in an environment variable.
- `connect_timeout` (seconds, default 10), `application_name`, and `host=/path/to/socket/folder` for a unix socket.

The hub signs in with SCRAM-SHA-256 (PostgreSQL's default) or MD5, and refuses to send a plain password over a connection without TLS. It
never logs the address or the password.

## One-person hub and multi-user hub

| | One-person hub | Multi-user hub (more controls) |
|---|---|---|
| Storage | SQLite (the default). PostgreSQL only if you already run one and want the hub in it. | PostgreSQL when one container is no longer enough, or when you want a standby. |
| Standby | Not needed: Docker's restart policy and the hub's backups cover a home server. | A standby on a second machine, so the hub stays up when one machine fails. |
| Database connection | On the same machine over a private Docker network, `sslmode=disable` is fine. | `sslmode=verify-full` with `sslrootcert` whenever the connection leaves the machine. |
| Database password | In a file (`password_file` or `AI_DB_URL_FILE`), not in `compose.yaml`. | The same, and the file readable only by the hub and the database. |
| Database role | The role the `postgres` image creates is fine. | A role that owns only the hub's database, not a superuser; nothing else in that database. |
| Database backups | The hub's own backups are enough. | The hub's own backups, plus the database's own (a managed provider's point-in-time recovery, or `pg_dump`). |
| Moving, handing over | Whoever runs the server. | The same: `pg_move` and `step-down` are server commands, not portal settings, so only people with a shell on the server can use them. |

## 1. A hub on PostgreSQL

This is `compose.yaml` with a database beside the hub. Make the password file first; the folder keeps other users of the machine out, and
inside the containers both the database and the hub can read it:

```sh
umask 077; mkdir -p secrets
openssl rand -hex 24 > secrets/db-password && chmod 444 secrets/db-password
```

```yaml
name: ai-hub
services:
  db:
    image: postgres:16
    restart: unless-stopped
    environment:
      POSTGRES_USER: aihub
      POSTGRES_DB: aihub
      POSTGRES_PASSWORD_FILE: /run/secrets/db_password
    volumes:
      - ./pg-data:/var/lib/postgresql/data
      - ./secrets/db-password:/run/secrets/db_password:ro
    networks: [hub]                  # the database is on a network of its own: the proxy never sees it
    shm_size: 256m
    healthcheck:
      test: [CMD-SHELL, "pg_isready -U aihub -d aihub"]
      interval: 5s
      timeout: 5s
      retries: 20
  hub:
    build: .
    restart: unless-stopped
    user: "1000:1000"
    depends_on:
      db: {condition: service_healthy}
    environment:
      PUBLIC_ORIGIN: https://hub.example.com
      AI_DATA: /data
      AI_DB_URL: "postgres://aihub@db:5432/aihub?sslmode=disable&password_file=/run/secrets/db_password"
    volumes:
      - ./hub-data:/data              # backups and temporary uploads
      - ./web-token:/run/secrets/web_token:ro
      - ./secrets/db-password:/run/secrets/db_password:ro
    networks:
      hub: {}
      server:
        aliases: [ai-hub]             # the name the proxy uses, as in compose.yaml
    read_only: true
    tmpfs: ["/tmp:size=512m,mode=1777"]
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    mem_limit: 2g
    cpus: 4
    pids_limit: 256
    healthcheck:
      test: [CMD, python, -c, "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/healthz')"]
      interval: 30s
      timeout: 5s
      retries: 3
networks:
  hub: {}
  server:
    external: true
    name: proxy_network              # your reverse proxy's Docker network (SWAG, Caddy or nginx); compose.standalone.yaml uses its own
```

For a database on another machine or a managed service, leave out the `db` service and `depends_on`, and use an address with TLS:
`postgres://aihub@db.example.com:5432/aihub?sslmode=verify-full&sslrootcert=/run/secrets/db_ca.pem&password_file=/run/secrets/db_password`
(mount the CA file as well).

The standalone install (`compose.standalone.yaml`, Caddy) takes the same `db` service and the same three lines on its `ai-hub` service:
`AI_DB_URL`, the password file's volume and `depends_on`.

## 2. Move an existing hub to PostgreSQL

1. **Make a backup** (Status, Back up now) and keep the latest backup file somewhere safe.
2. **Start only the database**: `docker compose up -d db` (with the compose file above).
3. **Stop the hub**: `docker compose stop hub`. The copy must not change while it is read.
4. **Copy** the SQLite file into PostgreSQL, in a one-off hub container that has the same folders and settings:
   ```sh
   docker compose run --rm --no-deps hub python -m hubstore.pg_move
   ```
   It prints each table's rows as it copies them, compares every table's row count on both sides, and ends with "every count matches". It
   copies from `/data/hub.sqlite3`; `--from FILE` copies another SQLite hub file, such as a backup. It refuses to copy into a database that
   already holds a hub unless you add `--replace`, which removes the hub tables there first (it asks you to type `yes`; `--yes` skips the
   question).
5. **Start the hub**: `docker compose up -d hub`. Check Status: the database tile says PostgreSQL, and your projects are there.

The SQLite file is not changed, so the old hub is still there if you need it.

## 3. Back to SQLite

```sh
docker compose stop hub
docker compose run --rm --no-deps hub python -m hubstore.pg_move --to-sqlite /data/hub-from-postgres.sqlite3
```

Then move the old `hub.sqlite3` (and `hub.sqlite3-wal` and `hub.sqlite3-shm` if they are there) out of the data folder, rename
`hub-from-postgres.sqlite3` to `hub.sqlite3`, remove `AI_DB_URL` from the compose file and start the hub. Any of the hub's backup files can
also be put back as `hub.sqlite3` the same way.

## 4. A standby hub

### How it works

- The instances share one PostgreSQL database. Each runs with `AI_FAILOVER=1` and its own `AI_NODE_NAME`.
- One instance is **active**. It holds a lease in the database and renews it every third of `AI_FAILOVER_LEASE` seconds. The lease's time
  comes from the database server's clock, so the machines' clocks do not matter.
- The others are **standbys**. A standby waits before it opens its port or touches the hub's data, so it serves nothing and the proxy sends
  every request to the active instance. Background work (backups, alerts, routines, the board) runs only on the active instance.
- When the active instance stops renewing (it crashed, hung or its machine went away), a standby takes over after `AI_FAILOVER_LEASE`
  seconds (15 by default), plus up to a third of that until its next look and a few seconds to start; about 10 seconds more when the old one hung in the
  middle of a write. A clean stop (`docker compose stop`, or ending the process with SIGTERM, which needs 1.329.0) gives the lease up, so a standby takes
  over at its next look, within about 6 seconds.
- Before it starts, the new active instance waits for any write the old one began to end; one still stuck after 5 seconds is disconnected,
  and its write is undone. From then on, the database itself refuses every write from an instance that no longer holds the lease, even if
  that instance does not know it yet. When an old instance notices it lost the lease, it stops (exit code 75), and Docker's restart policy
  starts it again as a standby.
- What the standby protects is the hub and the machine it runs on. The database is still one server unless you run it with its own
  replication (a managed PostgreSQL, or Patroni and the like); then point `AI_DB_URL` at the address that always reaches the primary.
- When the database itself restarts, both instances wait for it and keep their roles; calls made meanwhile answer 503, and connections it cut while
  they were idle are opened again without an error (1.329.0).
- Requests that are in flight when the active instance fails are lost, as they would be with one instance. For the seconds before the
  standby takes over, the proxy has no instance to send requests to (the Caddy setting below makes them wait instead).

### On one machine

Two instances on one machine protect against the hub process failing, and let you restart or update one at a time; they do not protect
against the machine failing. Both share the data folder (so backups land in one place) and the network name `ai-hub`, so the proxy needs no
change: SWAG's nginx and Caddy both try the next address when one refuses the connection, and a waiting standby refuses it.

```yaml
x-hub: &hub
  build: .
  image: ai-hub:local
  restart: unless-stopped             # needed: an instance that lost the lease stops, and comes back as a standby
  user: "1000:1000"
  depends_on:
    db: {condition: service_healthy}
  volumes:
    - ./hub-data:/data
    - ./web-token:/run/secrets/web_token:ro
    - ./secrets/db-password:/run/secrets/db_password:ro
  networks:
    hub: {}
    server:
      aliases: [ai-hub]               # the same name on both: the proxy reaches whichever is active
  read_only: true
  tmpfs: ["/tmp:size=512m,mode=1777"]
  cap_drop: [ALL]
  security_opt: [no-new-privileges:true]
  mem_limit: 2g
  cpus: 4
  pids_limit: 256
  healthcheck:
    test: [CMD, python, -m, hubstore.ha, check]   # passes on the active instance and on a waiting standby
    interval: 15s
    timeout: 10s
    retries: 3
    start_period: 60s

services:
  db:                                 # as in section 1
    image: postgres:16
    restart: unless-stopped
    environment: {POSTGRES_USER: aihub, POSTGRES_DB: aihub, POSTGRES_PASSWORD_FILE: /run/secrets/db_password}
    volumes:
      - ./pg-data:/var/lib/postgresql/data
      - ./secrets/db-password:/run/secrets/db_password:ro
    networks: [hub]
    shm_size: 256m
    healthcheck: {test: [CMD-SHELL, "pg_isready -U aihub -d aihub"], interval: 5s, timeout: 5s, retries: 20}
  hub-a:
    <<: *hub
    environment: &hub-env
      PUBLIC_ORIGIN: https://hub.example.com
      AI_DATA: /data
      AI_DB_URL: "postgres://aihub@db:5432/aihub?sslmode=disable&password_file=/run/secrets/db_password"
      AI_FAILOVER: "1"
      AI_NODE_NAME: hub-a
  hub-b:
    <<: *hub
    environment:
      <<: *hub-env
      AI_NODE_NAME: hub-b
networks:
  hub: {}
  server: {external: true, name: proxy_network}
```

Update one instance at a time: `docker compose up -d --build hub-b` (the standby), then `python -m hubstore.ha step-down` so it takes over,
then `docker compose up -d --build hub-a`. A newer version makes its new tables when it becomes active, and the hub's changes to its tables
always keep working for the version before, so an older standby can still take over.

### On two machines

Run the compose file of section 1 on each machine, without the `db` service, with `AI_FAILOVER: "1"`, its own `AI_NODE_NAME`, the same
`AI_DB_URL` (with TLS) and the same `web-token` file. Each instance makes backups only while it is active, into its own data folder; to have
them in one place, mount the same network folder on both and set `AI_BACKUP_DIR` to it, or set up off-disk copies (Status, Off-disk copies),
which go to the same place whichever instance makes them.

Publish the hub's port to the proxy on each machine, on the private address only (and firewall it to the proxy):
`ports: ["192.168.1.10:8790:8790"]`. Then send the proxy to both.

**Caddy** (`deploy/standalone/Caddyfile`): in each `reverse_proxy ai-hub:8790 {` line, list both machines instead, and add the three lines
below to the `(upstream)` snippet at the top, which every `reverse_proxy` block imports. `lb_try_duration` makes Caddy hold a request while
the standby takes over, instead of failing it; keep it above `AI_FAILOVER_LEASE`.

```caddy
(upstream) {
	header_up X-Real-IP {remote_host}
	lb_policy first
	lb_try_duration 20s
	fail_duration 10s
}
...
			reverse_proxy 192.168.1.10:8790 192.168.1.11:8790 {
				import upstream
			}
```

The same three lines help on one machine too, with `reverse_proxy ai-hub:8790` left as it is.

**SWAG or another nginx**: add an upstream next to the hub's site file, outside its `location` blocks:

```nginx
upstream ai_hub_instances {
    server 192.168.1.10:8790 max_fails=1 fail_timeout=10s;
    server 192.168.1.11:8790 max_fails=1 fail_timeout=10s;
}
```

and in each of the hub's locations (`deploy/ai-hub.subfolder.conf.template`), replace `proxy_pass http://$ai_backend:8790;` with
`proxy_pass http://ai_hub_instances;`. Keep everything else in those locations. Then `docker exec swag nginx -t` and reload. nginx tries the
other machine when one refuses the connection; during the seconds before a standby takes over it answers 502.

### Watching it

- The **Status** page shows "standby hubs": how many are waiting, which instance is active and how fast a standby takes over. "none
  waiting" means nothing would take over.
- `docker compose exec hub-a python -m hubstore.ha status` lists every instance seen in the last two minutes, with its role and version,
  and who holds the lease until when. `gone` is one that was active and stopped answering.
- `docker compose exec hub-a python -m hubstore.ha step-down` hands over on purpose, for maintenance on the active machine: the active
  instance stops within a few seconds and a standby takes over.
- `python -m hubstore.ha check` is the container healthcheck above. It passes when this instance checked in recently, and when it is the
  active one, also answers its own `/healthz`.

A standby has a data folder of its own. When it takes over for the first time, the audit trail gets an entry, and an alert for a week, that the mark
beside the database is gone: that is the takeover ([signed-audit-trail.md](signed-audit-trail.md)). Both hubs need the same web token for the signatures to go on.

## Backups and restoring

- The hub's backups stay SQLite files, so they can be opened, checked and put back without PostgreSQL.
- To restore a whole hub from a backup into PostgreSQL: stop the hub (every instance), then
  `docker compose run --rm --no-deps hub python -m hubstore.pg_move --from /data/backups/hub-YYYYMMDD-HHMMSS.sqlite3 --replace`, and start
  it. An off-disk copy (`.aihb`) is opened first with `deploy/restore_backup.py`, which prints the same command.
- Restoring one project or one person from a backup (Settings, Data) works as on SQLite.

## Tests

`python -m unittest discover -s . -p test_hub.py` runs on SQLite. The PostgreSQL cases (hub_tests/postgres_cases.py and
hub_tests/team_pg_cases.py: the translator, the connection, the move both ways and the standby taking over) skip, saying why, when there is no PostgreSQL. Two ways to run them:

- `AIHUB_TEST_POSTGRES=postgres://user:password@host:5432/postgres` runs the **whole suite** on PostgreSQL, each run in a new database on
  that server that is dropped at the end. The user needs `CREATEDB`; it does not need to be a superuser.
- `AIHUB_TEST_POSTGRES=1` starts a private PostgreSQL server for the run, when PostgreSQL's server programs (`initdb`, `pg_ctl`) are
  installed.
