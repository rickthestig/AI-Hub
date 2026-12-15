# Security overview

The page a security review of AI Workspace Hub starts from: what the hub stores, where, how each secret is kept, what guards each request,
what is known to be weak, and how to check that a release image is the one this repository built. Every claim below was read from the code
it links, last checked against hub 1.57.0. To report a problem privately, follow [`SECURITY.md`](../SECURITY.md). The hub is dual-licensed:
the GNU AGPL v3 ([`LICENSE`](../LICENSE)) or a paid commercial license ([`NOTICE.md`](../NOTICE.md)).

## What runs where

- **The hub**: one Python web server (Starlette and Uvicorn) in a container ([`compose.yaml`](../compose.yaml)). It runs as user 1000 with a
  read-only root filesystem, every Linux capability dropped, `no-new-privileges` and `/tmp` in memory. An nginx gateway in front of it
  listens on `127.0.0.1:8080` by default. The hub does not terminate TLS: put an HTTPS reverse proxy in front before anyone else uses it.
  Since 1.102.0 it alerts on, or turns away, computers' and apps' keys that arrive over plain HTTP, and can send HSTS ([docs/encryption.md](../docs/encryption.md)).
- **Computers**: `aihub.py` on each computer holds one hub key and syncs projects, skills and handoffs ([`client/aihub.py`](../client/aihub.py)).
- **Connected apps**: AI apps connect to `/mcp` through OAuth 2.1 ([`hubweb/oauth_store.py`](../hubweb/oauth_store.py)).
- **Plugins** (hub 1.100.0): a plugin is data, never code the hub runs. It brings widgets in the widget builder's kinds (no HTML or scripts),
  agent instructions and board jobs. It is installed off, works only after an owner approves each permission it needs, and fetches from
  GitHub's own hosts only ([`docs/plugins.md`](../docs/plugins.md)). Only plugins that come with the hub release may put files on computers (the
  Agent Kit): computers check each file against its SHA-256 before its `install_kit.py` runs, which still trusts the hub as client updates do.
- **People**: the owner signs in to the portal; on a multi-user hub, others sign in through the owner's identity provider (OIDC).

## Where data lives

| Place | What is there | Protection |
|---|---|---|
| `<data>/hub.sqlite3` ([`hubstore/settings.py`](../hubstore/settings.py)) | Everything: project files and every saved revision, memories, skills, scratchpad, handoffs, quick-task prompts and replies, people, keys (as hashes), sign-in settings, the audit trail, usage and costs, computers' reported names, platforms and user names | The data volume is owned by the hub's user, mode 700 ([`deploy/init.py`](../deploy/init.py)). The secrets in it are sealed or encrypted (below), but **the file itself is not encrypted by the hub**: encrypt the disk it is on ([docs/encryption.md](../docs/encryption.md)); Settings, Security, Encryption says whether the hub can see an encrypted disk. |
| PostgreSQL instead, when `AI_DB_URL` is set (hub 1.67.0; [`hubstore/pgdb.py`](../hubstore/pgdb.py), [docs/postgres-and-standby.md](../docs/postgres-and-standby.md)) | The same as `hub.sqlite3` (which is then not used), plus the standby hubs' lease and names | As the database server protects it: the hub's role should own only the hub's database and not be a superuser. **Not encrypted by the hub**. The connection uses TLS when the address asks for it (`sslmode=verify-full` with `sslrootcert` checks the server); the hub refuses to send a plain password without TLS and never logs the address. |
| Conversations table ([`hubstore/conversations.py`](../hubstore/conversations.py), hub 1.70.0) | Which agent conversation each computer carries on next, per project: a 12-character fingerprint of the conversation (a hash of its id, never the id), the folder relative to the project folder, the times and a short title of at most 80 characters | Inside the database above. Titles and folders go through the hub's secret stripping; an absolute folder, a drive letter or `..` is stored as empty. Transcripts, conversation ids, prompts and paths on the computer never reach the hub. Only a computer key reports, only for projects it can read; the portal lists them and each person sees only their own computers'. |
| Usage alert tables ([`hubstore/usage_alerts.py`](../hubstore/usage_alerts.py), hub 1.71.0) | Usage alert rules (the kind, what they watch: the hub, a project, an agent, a key or a person, and the line), what each is crossed for now, and the alerts sent in the last 90 days (a title and a sentence naming a key or person and the usage numbers) | Inside the database above. An admin's alert goes to the owner's alert destinations and the webhooks that chose usage; a person's own rules and alerts reach only their own destinations, never a webhook. Deleting a person deletes their rules, the rules about them and their alerts. |
| Allow link table ([`hubstore/allow_links.py`](../hubstore/allow_links.py), hub 1.72.0) | One row per removal alert's Allow link: the SHA-256 of its token (never the token), the ask and project it names, when it was made, ran out and was used, and who decided | Inside the database above. The token travels only in the alert (end-to-end encrypted for push; in the chat message for Slack, Teams and Discord). It opens a page and approves nothing: the yes needs the portal's fresh sign-in or a project maintainer's own fresh sign-in, works once and for 24 hours, and the audit trail never records the token. Rows are deleted a week after they run out. |
| Dependency tracker tables ([`hubstore/deps.py`](../hubstore/deps.py), hub 1.90.0) | Each project's dependencies (names, versions, the file that declares them, a note), the latest versions and advisories found for them, the checks run, and cached registry and OSV answers shared by every project | Inside the database above. **Outbound**: only when a project's owner turns its checks on, the hub sends package names and versions (never code, paths or project names) over https to the public registries (pypi.org, registry.npmjs.org, crates.io, proxy.golang.org, rubygems.org, repo.packagist.org, api.nuget.org, search.maven.org) and to api.osv.dev, through [`hubstore/dep_remote.py`](../hubstore/dep_remote.py): each address is checked like a webhook's (no private or local address), redirects are not followed, answers are capped. `AI_DEP_LOOKUPS=0` turns every lookup off hub-wide. |
| Account tables ([`hubstore/accounts.py`](../hubstore/accounts.py), hub 1.107.0) | Each account's name and sync switch, its synced look and view choices (theme, colours, views, pinned projects; names and short plain-text values, up to 100 per account) and which device last changed each, and the owners' rules for people (whether they sync, how many keys they may add) | Inside the database above. No secret: keys are listed by id, name and last use only. A person reads and changes only their own; an admin in the portal only their own; agents read their own key's account (`account_mine`). Deleting a person's data deletes theirs, and their export includes it. |
| `<data>/backups` ([`hubstore/backups.py`](../hubstore/backups.py)) | Verified copies of the database (by default every 24 hours, 7 kept); SQLite files even on a PostgreSQL hub | Same disk. Since 1.102.0, encrypted with the recovery key (`hub-*.sqlite3.aihb`, the off-disk format) once encryption at rest is on and the recovery key is written down; plain before that ([`hubstore/atrest.py`](../hubstore/atrest.py)). |
| Deploy backups (the home deploy script's copy of the database before each deploy) | Up to 30, wherever the owner keeps them | Since 1.102.0 encrypted by the running hub with the recovery key and checked before the plain copy is removed; any problem keeps the plain copy ([`deploy/home-deploy.py`](../deploy/home-deploy.py), [`deploy/encrypt_deploy_backups.py`](../deploy/encrypt_deploy_backups.py)). |
| Off-disk copies ([`hubstore/offsite.py`](../hubstore/offsite.py)) | Off by default. Copies of a backup in another folder, an S3-compatible bucket or another computer | AES-256-GCM in 1 MiB chunks, each chunk authenticated with its place in the file ([`hubstore/offsite_crypt.py`](../hubstore/offsite_crypt.py)). On a hub for more than one person, only the owner's own computers can hold them (1.104.0). A computer that fetches by itself (`aihub.py backups auto`, its own choice) keeps the SHA-256 each copy arrived with and tells the hub only counts, the newest name, damaged names and free space, never its folder ([docs/full-backups.md](../docs/full-backups.md)). |
| Starting from a backup (1.106.0, [`hubstore/start_from.py`](../hubstore/start_from.py)) | `<data>/start-from`: a backup sent in first-run setup or by `python -m hubstore.start_from stage`, opened and checked there, then moved in place of the new hub's database at its next start; the new hub's own database kept in `replaced-<time>/`; `applied.json` (counts, no secret) | As sensitive as the database while it is there, and emptied when used or cancelled. Only on a hub with no projects or keys of its own, and every step needs the setup code (same lockout as a password). The recovery key entered for it rewraps the data key under this hub's web token and opens a carried sealed-secrets key, which is kept in meta `sealed_carried` wrapped under this hub's own seal key; neither key is written to disk in the clear. |
| Backup labels and the restore test (1.104.0, [`hubstore/backup_full.py`](../hubstore/backup_full.py)) | A label inside each backup (counts, hub version, recovery key id, never a key) and in table `backup_info`; the weekly restore test opens a backup in `<data>/backup-test` and removes it after | The opened copy is as sensitive as the database and lives only for the test. Encrypted backups may carry the sealed-secrets key (derived from the web token, never the token) wrapped with the recovery key, only when the owner turns that on. |
| The secrets volume ([`deploy/init.py`](../deploy/init.py)) | The web token, the setup code and the gateway's nginx.conf, written once at install | Files mode 444, mounted read-only into the hub and the gateway. |

## How each secret is kept

| Secret | How it is kept | Code |
|---|---|---|
| Computer and app keys (`aih_…`) | Shown once; only a SHA-256 hash is stored. A key can be read-only, limited to some projects, bound to one computer, given an expiry and limited to networks. | [`hubstore/tokens.py`](../hubstore/tokens.py), [`hubstore/key_hygiene.py`](../hubstore/key_hygiene.py) |
| Connected apps' OAuth tokens | Access (`aio_…`, 1 hour) and refresh (`aor_…`, 30 days, replaced on each use) tokens and sign-in codes (single use, 60 seconds) are stored as SHA-256 hashes. PKCE S256 is required. New apps can register only while the owner holds a 10-minute window open (3 registrations). | [`hubweb/oauth_store.py`](../hubweb/oauth_store.py), [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Device sign-in codes | SHA-256 hashes, single use, 10 minutes. | [`hubweb/device_signin.py`](../hubweb/device_signin.py) |
| Desktop app alert tokens (`aid_…`, hub 1.111.0) | Handed once to the AI Hub desktop app by the portal page inside it, which never shows it; only a SHA-256 hash is stored, as the destination's address. It opens one thing, `GET /api/desktop/alerts`, which gives that app's own kept alerts (title, line, the page to open; at most 50, for 24 hours) and nothing else; every other path refuses it. Setting the app up again replaces it, and removing the app's row in Alerts ends it. The app keeps it in its own settings file (mode 600 where the system has file modes). | [`hubstore/notify_desktop.py`](../hubstore/notify_desktop.py), [`hubweb/desktop_web.py`](../hubweb/desktop_web.py) |
| Portal password | scrypt (N=2^15, r=8, p=1, 16-byte random salt). Five wrong tries from one address, or thirty from anywhere, lock password sign-in for ten minutes. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Authenticator-app (TOTP) secret | **Encrypted at rest** (hub 1.102.0) with the data key while encryption is on; the data key opens with the web token or the recovery key, so a changed web token never locks the owner out. Plain before it is turned on. Shown only while enrolling; each code works once. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Passkeys | Only the public key is stored. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Portal sessions | Cookie `__Secure-aihub_session` (HttpOnly, Secure, SameSite=Strict); the server keeps only its SHA-256. Idle limit 2 hours, absolute 12 hours. Sensitive changes need a sign-in in the last 5 minutes. | [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Web token | A file on the secrets volume, compared in constant time. The hub refuses to start when it is empty. While portal sign-in is on, it counts only for callers that did not come through the gateway. | [`server.py`](../server.py), [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Setup code | A file on the secrets volume, accepted only while no sign-in method works yet, with the password lockout. | [`hubweb/first_run.py`](../hubweb/first_run.py) |
| Team sign-in (OIDC) client secret | **Sealed** (hub 1.99.0) like the event webhook secrets below, for `sso-client:<provider>`; the hub opens it only to send it to the provider. Never returned to the portal. Sign-ins use state, nonce, PKCE and a browser binding cookie, and ID tokens are checked against the provider's published keys. | [`hubstore/sso.py`](../hubstore/sso.py), [`hubweb/oidc.py`](../hubweb/oidc.py) |
| Provisioning (SCIM) tokens | Shown once; only a SHA-256 hash is stored. | [`hubstore/scim.py`](../hubstore/scim.py) |
| Admin API keys (`aia_…`, hub 1.65.0) | Shown once; only a SHA-256 hash is stored. Each has scopes (fixed lists of operations), an end date (required, at most 365 days, on a multi-user hub; optional, at most 730, on a one-person hub), optional networks and calls a minute. They open only `/admin-api/`, never file contents, the hub account's sign-in, the hub mode, admin roles, break-glass, deletes, restores, provisioning tokens or admin API keys. On a multi-user hub only owners make or widen one, with a fresh sign-in, and a key never changes a hub admin, an admin's keys or the hub account's keys. Making, changing and revoking one is an alert. | [`hubstore/admin_api.py`](../hubstore/admin_api.py), [`hubweb/admin_api_web.py`](../hubweb/admin_api_web.py) |
| Break-glass code | 160 random bits or more, shown once (whole or in two parts); only a salted HMAC is stored. Wrong codes lock the page. | [`hubstore/admins.py`](../hubstore/admins.py) |
| Off-disk copy key, the recovery key | 32 random bytes in the database; the owner keeps it as the recovery key. Since 1.102.0 it also opens the data key, encrypted backups and deploy backups, and the hub's copy is itself encrypted with the data key while encryption at rest is on. | [`hubstore/offsite_crypt.py`](../hubstore/offsite_crypt.py) |
| Data key (hub 1.102.0) | 32 random bytes, never stored as they are: the `atrest_keys` table keeps it wrapped (AES-256-GCM) under a key derived from the web token and under the recovery key. `python -m hubstore.atrest unlock` wraps it again after the web token changes. | [`hubstore/atrest.py`](../hubstore/atrest.py) |
| S3 bucket secret | **Sealed** (hub 1.99.0) the same way, for `offsite-bucket:<target>`; never returned to the portal. | [`hubstore/offsite_targets.py`](../hubstore/offsite_targets.py) |
| PostgreSQL password (hub 1.67.0) | In the database address (`AI_DB_URL`), or better in a file the hub reads (`AI_DB_URL_FILE`, or `password_file` in the address) so it is in no environment variable. Never logged, never in the database or a backup. | [`hubstore/pgwire.py`](../hubstore/pgwire.py), [`hubstore/settings.py`](../hubstore/settings.py) |
| Web Push sender (VAPID) key | **Encrypted at rest** like the authenticator secret (hub 1.102.0); plain before it is turned on. | [`hubstore/notify.py`](../hubstore/notify.py), [`hubstore/webpush.py`](../hubstore/webpush.py) |
| Alert webhook addresses, the audit trail's webhook header | **Sealed** (hub 1.99.0) the same way, for `alert-hook:<target>` and `audit-webhook-header`; the portal shows them masked. Values an older hub stored as is are sealed once the hub has run for 15 minutes after the update (so a quick rollback still reads them); after that, a rollback to an older hub cannot use them until they are entered again. | [`hubstore/notify.py`](../hubstore/notify.py), [`hubstore/audit_trail.py`](../hubstore/audit_trail.py), [`hubstore/project_secrets.py`](../hubstore/project_secrets.py) |
| Projects' own secrets (API keys and passwords their agents, deploys and checks need; hub 1.99.0) | **Never on the hub.** A project lists only the names (like `OPENAI_API_KEY`), with a note, the computers, agents and kinds of run that get each; a note that looks like it holds a value is refused. Each computer keeps the values in its own store (the system keychain by default, or a file only its user can read) and fills them in as environment variables for a run, only when the hub lists the name and that computer has allowed the project for it. Values are replaced by `[secret NAME]` in what a run sends back, a push refuses a file holding one (by a keyed fingerprint kept on that computer), and the hub's secret checks flag `NAME=value` for a listed name. The hub only hears which names a computer has. | [`hubstore/project_secrets.py`](../hubstore/project_secrets.py), [`client/aihubclient/secrets_local.py`](../client/aihubclient/secrets_local.py), [docs/secrets.md](../docs/secrets.md) |
| Event webhook addresses and signing secrets, Slack signing secret, Teams security token | **Sealed**: AES-256-GCM, with a key derived (HKDF-SHA256) from the web token file, so the database or a backup alone does not reveal them (unless the owner lets encrypted backups carry their key, which only the recovery key opens; 1.104.0). A webhook's secret is shown once; the portal shows only a webhook's host and last characters, and never the chat secrets. | [`hubstore/sealed.py`](../hubstore/sealed.py), [`hubstore/webhooks.py`](../hubstore/webhooks.py), [`hubstore/chat_actions.py`](../hubstore/chat_actions.py) |
| Agent board leader keys (any OpenAI-compatible API) | **Sealed** the same way, for `board-controller-key` (the leader) and `board-fallback-key` (the fallback, hub 1.62.0), each in its own meta row; never shown again or returned to the portal or an agent. A local model server (backend local) is called with no key unless the owner stores one. The hub calls a leader only to break products into tasks, only at the address the owner set, checked like a webhook's (https, no redirects, pinned, private networks only when the owner allows it); the tests never reach a real API. Changing the board's settings needs a fresh sign-in. What agents report they last did is stored with secret-looking values removed and kept like other agent activity. What each computer reports about its agents (hub 1.64.0: agent names, model ids and whether it can run unattended; never paths, keys or settings) is kept per key and removed with the key. | [`hubstore/board.py`](../hubstore/board.py), [`hubstore/agent_status.py`](../hubstore/agent_status.py), [`hubstore/agent_catalog.py`](../hubstore/agent_catalog.py) |
| Git link tokens (GitHub or GitLab) | **Sealed** the same way, for `git-token:<project>`; never shown again or returned to the portal or an agent. The hub calls only the forge's own API, or an address the owner typed that is checked like a webhook's (no redirects, pinned to the checked address, private networks only when the owner allows it). Linking, a new token and new rules need a fresh sign-in. Files the hub never stores, keys, archives and databases never cross either way. | [`hubstore/git_link.py`](../hubstore/git_link.py), [`hubstore/git_remote.py`](../hubstore/git_remote.py) |
| Keys of a shared project (another hub) | The sharing hub keeps only the key's hash, like any key; the key is limited to the one project, read-only when the other hub may only receive, and revoked when the share is removed. The linked hub keeps it **sealed** for `peer-token:<project>`, bound to a random fingerprint, never shown again. The other hub's address is checked like a webhook's (no redirects, pinned, private networks only when the owner allows it, never this computer). Files the hub never stores, keys, archives and databases never cross. Sharing, linking and settling need a fresh sign-in. | [`hubstore/peer_hubs.py`](../hubstore/peer_hubs.py), [docs/peer-hubs.md](../docs/peer-hubs.md) |
| Issue tracker tokens and webhook secrets (Jira, Linear; hub 1.66.0) | **Sealed** the same way, for `tracker-token:<link>` and `tracker-hook:<link>`; never shown again or returned to the portal or an agent (a Jira webhook secret the hub makes is shown once). The hub calls only Linear's API or the Jira address the owner typed, checked like a webhook's (no redirects, pinned, private networks only when the owner allows it); the tests never reach a real tracker. Adding or changing a link needs a fresh sign-in. The issue text it reads is kept up to 12,000 characters, 90 days after the work ends; what goes back as a comment has secret-looking values removed, or is only how the work ended. | [`hubstore/trackers.py`](../hubstore/trackers.py), [`hubstore/tracker_remote.py`](../hubstore/tracker_remote.py) |
| Chat link codes | Ten random characters, single use, 10 minutes; only a SHA-256 hash is stored. Wrong codes are limited per chat account and hub-wide. | [`hubstore/chat_actions.py`](../hubstore/chat_actions.py) |
| A computer's own key | In the client's settings file, mode 600 on Linux and macOS. On Windows the file keeps the default permissions of the user's profile. | [`client/aihub.py`](../client/aihub.py) |

## What guards each request

- **One gate** ([`server.py`](../server.py), `Guard`): every request is a portal session, a person's session, the web token or a key, and is
  checked against what that caller may use. Browser requests that change anything must carry `X-AI-Request: 1` and the hub's own `Origin`.
  `/mcp` checks the Host and Origin headers against DNS rebinding. Request bodies are capped (72 MiB by default) and held in memory a few at
  a time.
- **Access settings**: read-only and no-publish keys, keys limited to projects, protected projects, guardrails, approvals for what the owner
  wants to see first, and networks a key may be used from ([`hubstore/access.py`](../hubstore/access.py),
  [`hubstore/guardrails.py`](../hubstore/guardrails.py), [`hubstore/approvals.py`](../hubstore/approvals.py)).
- **Paths**: files named like credentials (`.env*`, `id_rsa`, `*.pem`, `*.key`, `credentials.json`) and folders such as `.git` and `.ssh`
  are refused, including their Windows short-name forms ([`hubstore/formats.py`](../hubstore/formats.py)).
- **Secret checks**: saves, memories, scratchpad posts and handoffs are scanned for known key formats; the default is to warn, and the owner
  can turn it off or make it refuse. The value found is never stored ([`hubstore/secret_checks.py`](../hubstore/secret_checks.py)). Task
  output and deploy logs have known key formats removed ([`hubstore/redact.py`](../hubstore/redact.py)).
- **Audit trail**: every change and every refused call, with who, which key, from where and the outcome; no keys, passwords, file contents
  or prompts. Entries are hash-chained, so editing one breaks the chain; someone who can rewrite the database could rebuild it, so forward
  the trail to a syslog server or an HTTPS webhook ([`hubstore/audit_trail.py`](../hubstore/audit_trail.py)).
- **Chat actions** (`/chat/slack`, `/chat/teams`): not behind the portal sign-in; each request must carry a valid Slack or Teams signature
  less than five minutes old and not seen before, and acts only as the hub account its chat account was linked to with a one-time portal
  code, with that account's current rights ([`hubstore/chat_actions.py`](../hubstore/chat_actions.py)).
- **Admin API and metrics** (`/admin-api/v1`, hub 1.65.0): not behind the portal sign-in; each request needs an admin API key (`aia_…`)
  and refuses the web token, sessions and computers' keys. Every operation it calls is an audit trail entry as "Admin API: <key name>",
  refused ones too. `/admin-api/v1/metrics` needs the metrics scope and gives counts and times only, never a project's, file's or
  person's name ([`hubstore/admin_api.py`](../hubstore/admin_api.py), [`hubweb/http_metrics.py`](../hubweb/http_metrics.py)). Behind SWAG
  it needs its own `/ai/admin-api/` location (docs/admin-api.md).
- **Issue tracker webhooks** (`/trackers/jira/<link>`, `/trackers/linear/<link>`, hub 1.66.0): not behind the portal sign-in; each request
  must carry a valid signature with the link's webhook secret (`X-Hub-Signature` or `Linear-Signature`), be less than an hour (Jira) or
  five minutes (Linear) old and not seen before; a link with no secret, or paused, answers 404. A webhook only names an issue: the hub reads
  the issue itself with the link's token, ignores changes the link's own account made, may limit who starts work to named tracker accounts,
  and on a multi-user hub acts as the hub account or one person and waits for a yes by default ([`hubstore/trackers.py`](../hubstore/trackers.py),
  [`hubweb/tracker_web.py`](../hubweb/tracker_web.py)). Behind SWAG it needs its own `/ai/trackers/` location (docs/trackers.md).
- **Event webhooks** send names and states only, signed (Standard Webhooks), and never to loopback, link-local or reserved addresses, nor to
  private ones unless the owner allows it; redirects are not followed ([`hubstore/webhooks.py`](../hubstore/webhooks.py)).
- **Legal holds**: copies kept for a hold stay until an owner clears them. Deleting a project keeps them, deleting a project's or a
  person's data keeps the copies another open hold covers, and past usage totals outlive a deleted project
  ([`hubstore/holds.py`](../hubstore/holds.py), [`hubstore/data_rules.py`](../hubstore/data_rules.py)).
- **Hand-offs to agents on Windows**: an agent started through a `.cmd` or `.bat` shim gets only arguments `cmd.exe` cannot misread; the
  hand-off text waits in a file the agent is pointed to, so it is never read as commands
  ([`client/aihubclient/switch_launch.py`](../client/aihubclient/switch_launch.py)).

## Known gaps

Items marked *(open from the 1.38.1 audit)* wait on the owner's decision.

1. **Data at rest**: the live database file and project files are not encrypted by the hub; encrypt the disk under the data folder
   ([docs/encryption.md](../docs/encryption.md)). Encryption at rest is off on hubs in use before 1.102.0 until the owner turns it on, and backups stay
   plain until the recovery key is written down. Sealed values are only as safe as the web token file, so keep it out of backups that leave
   the hub's disk; they are entered again if it is lost.
2. **Projects that deploy run what is saved**: a computer set as a project's home applies every new revision with its own commands, so any
   key that can write that project can run code on that computer. Projects are not protected by default: protect a deploying project, grant
   it only the keys that deploy, and have its deploys wait for approval. A deploy check that runs the project's own test scripts with the
   host's interpreter runs that code before the tests pass. *(open from the 1.38.1 audit)*
3. **Unattended agents load project settings**: a computer that takes quick tasks or unattended handoffs runs an agent in the project's
   folder, and agents read config from it (`.claude/settings.json` hooks, `.mcp.json`, `opencode.json`), so anyone who can write a shared
   project can run commands there. *(open from the 1.38.1 audit)* Since hub 1.76.0 the board's own work runs unattended on your computers by
   default, in a task folder of its own (never a project folder); turn asking on in the board's settings, or set `"board": "ask"` in a
   computer's `agent.json`, to be asked first. Only the portal can send work to run so.
4. **Portal sessions survive a password or authenticator change.** *(open from the 1.38.1 audit)*
5. **Same-origin neighbours**: served under a path of a domain that hosts other sites, the portal shares their origin; give it a host name
   of its own. The main portal pages also send no Content-Security-Policy or frame-ancestors header (the sign-in, OAuth and break-glass pages
   do). *(open from the 1.38.1 audit)*
6. **Client updates are not signed**: computers check updated client files against SHA-256 hashes the hub sends, so a compromised hub can
   change the client on every computer that updates from it. Further client-side checks wait for client work in progress. *(open from the
   1.38.1 audit)*
7. **A computer's signature is reported by the computer** (a hash of its machine id): it keeps an honest client's key on one computer, but
   it is not hardware-backed proof.
8. **Syslog over UDP or TCP is not encrypted**; since 1.102.0 choose TLS (usually port 6514), or the HTTPS webhook, across untrusted networks.

## Release integrity

Releases are made in two ways, and both build the image with [`.github/workflows/release.yml`](../.github/workflows/release.yml):

- **On a push to main** (hub 1.78.0): [`.github/workflows/build-and-release.yml`](../.github/workflows/build-and-release.yml) runs the
  tests and a test build of the image on every push to main. When both pass and the `VERSION` line in `server.py` names a version that has
  no release yet and is later than the latest release, it runs `release.yml` and then publishes the release, tagged with that version (such
  as `1.78.0`). A push that keeps the same version is only tested and built, so no version is released twice.
- **By hand**: publishing a release runs `release.yml` itself, which runs the tests first.

The desktop apps (hub 1.111.0) are built by [`.github/workflows/desktop.yml`](../.github/workflows/desktop.yml) once a release is
published, and added to it with `SHA256SUMS-desktop.txt`. They are not signed with a code-signing certificate unless the owner adds one
(the Mac app is signed ad hoc), so Windows SmartScreen and macOS Gatekeeper warn on first start. The app's own updates install only what
the release's updater key signed; without that key the apps are built with no updater. [docs/desktop-apps.md](../docs/desktop-apps.md) has the steps.

`release.yml` builds the container image for linux/amd64 and linux/arm64, pushes it to the GitHub Container Registry as
`ghcr.io/<owner>/<repository>` (lower case), tagged with the version, its major and minor version and `latest`, and then:

- signs the image by its digest with Sigstore cosign, keyless: GitHub's OIDC token proves which workflow signed it, and the signature is
  recorded in Sigstore's public transparency log, so there is no signing key to keep or leak;
- attaches BuildKit's provenance and per-platform SBOM attestations, and a signed SPDX SBOM attestation;
- adds SPDX and CycloneDX SBOMs of the image to the release, each with a Sigstore bundle that verifies it.

The SBOM files describe the linux/amd64 image; each platform's own SBOM is in BuildKit's attestations. To check an image before you run it
(with `OWNER/REPO` the repository in lower case and `TAG` the release's tag):

```sh
cosign verify ghcr.io/OWNER/REPO:TAG \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github.com/OWNER/REPO/.github/workflows/release.yml@refs/(tags/.+|heads/main)$'
cosign verify-attestation --type spdxjson ghcr.io/OWNER/REPO:TAG \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github.com/OWNER/REPO/.github/workflows/release.yml@refs/(tags/.+|heads/main)$'
```

The certificate identity matches GitHub's repository name, whose case may differ from the image name. An image released by hand is signed
from its tag (`release.yml@refs/tags/TAG`); one released on a push is signed from main (`release.yml@refs/heads/main`), because
`release.yml` then runs inside `build-and-release.yml`. Images released before hub 1.78.0 match the tag form only. A release's SBOM file is checked with
`cosign verify-blob --bundle <file>.sigstore.json` and the same two certificate options. Packages built with `release/build_package.py` are
checked by their `MANIFEST.sha256` and `.zip.sha256` files, which are not signed. A release made on a push carries that package ZIP and its
`.zip.sha256` when the repository holds `release/build_package.py`; otherwise `update.py` installs GitHub's source archive of the tagged
commit and checks each file against the commit.

### Offline checkpoints and project links

A client using push --offline keeps a local copy of changed files under .aihub until retry succeeds. Conflicts keep that copy for manual recovery. The client checks for locally registered secrets before queuing and sending. Agent labels are descriptive and can be set by the caller. The authenticated key still determines access. Only portal owners can manage related project pairs. Links store two project IDs and convey no permissions.

## Docker build environments

Only enable Docker on trusted workers and projects. The agent runs on the host with its normal credentials and Docker access. It can run host commands. The temporary container isolates build tools only. Its resource and network limits apply to container processes. Host downloads, including image pulls by mutable preset tag, remain possible. Preload reviewed images when appropriate.

The worker mounts the project snapshot writable. It supplies neither the Docker socket nor host secrets as container settings. Keep credentials out of project files. Network access defaults off. Enabling it permits outbound connections. The source size limit covers the initial download only. Monitor disk use and review retained task folders before removal.
