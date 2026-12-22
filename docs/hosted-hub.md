# Hosted hub for teams

Hub 1.135.0 adds a hosted mode: one service that runs a separate hub for each team that signs up. It is **off by default**. An ordinary
hub, single-user or multi-user, does not load any of it and behaves exactly as before.

Out of the box it only listens on this machine, sign-up is closed, billing is a test provider that charges nothing, and no mail is sent.
Making it reachable from outside, opening sign-up, a real payment provider and a mail provider are the owner's decisions (Going public).

## How teams are kept apart

Each team gets **its own hub**: the same hub code, run as its own process or container, with its own folder. Nothing a team stores is in a
shared table, so one team's data, keys and storage can't be read through another team's hub.

| Kept apart | How |
|---|---|
| Data | Each team's hub has its own `AI_DATA` folder and database (`teams/<team id>/data`). |
| Keys | Each team's hub has its own web token and setup code (`teams/<team id>/secrets`, readable by the service user only) and makes its own computer, app and agent keys. A key from one team's hub means nothing to another. |
| Storage | Each team's folder is measured on its own; its plan's storage limit applies to that folder only. |
| Encryption at rest | Each team's hub has its own data key, opened with its own web token (docs/encryption.md). It is off until the team's owner turns it on in that hub. |
| Network | In containers, each team's hub has its own Docker network and listens only on `127.0.0.1:<its port>`. |
| Limits | Each team's hub reads only its own limits file, mounted read-only. |

The service itself (the "control plane", in `hosted/`) keeps only what running it needs: teams, plans, sign-ups, invites, usage readings,
test billing records, the mail outbox and an audit log. It never reads a team's work; it reads only folder size and, read-only, how many
projects, people and keys a team's database holds.

The process provisioner (below) runs teams' hubs as plain local processes under one user: fine for trying the service, but it puts no
container walls between teams. Use the compose provisioner for anything shared.

## Running it

```sh
cd deploy/hosted
sh init.sh
docker compose up -d --build
docker compose exec hosted python -m hosted operator-token
```

Then open `http://127.0.0.1:8792/operator` on the same machine and paste the operator token. The same actions are on the command line:

```sh
python -m hosted team-add acme "Acme Co" owner@acme.example --plan team   # prints the team's setup code once
python -m hosted teams
python -m hosted suspend acme --reason "Unpaid bill"
python -m hosted resume acme
python -m hosted close acme
python -m hosted purge acme --confirm acme
python -m hosted signup-mode invite --approval on
python -m hosted invite --note "Pilot customer" --plan team --uses 1
python -m hosted refresh
```

Every command needs `AI_HOSTED=1`; the deploy/hosted compose file sets it.

### How a team's hub runs

`AI_HOSTED_PROVISIONER` chooses:

- **plan** (default): write the team's folder (`data/`, `secrets/`, `hosted/limits.json`, `team.env`, `compose.yaml`) and stop. Start it
  yourself: build the image once with `docker build -t ai-hub:hosted .` from the hub's folder, then
  `docker compose -f teams/<team id>/compose.yaml up -d`.
- **compose**: the same, and with `AI_HOSTED_RUN_DOCKER=1` the service runs `docker compose up -d` and `stop` itself. That needs Docker on
  the machine the service runs on; the deploy/hosted container does not get the Docker socket.
- **process**: run `uvicorn server:app` on `127.0.0.1:<port>` for each team (one machine, no containers; for trying it).

A team's compose file is hardened like the demo hub's: read-only root, `cap_drop: ALL`, no new privileges, memory, CPU and process caps,
its own network, and its port on 127.0.0.1 only. It runs as user 1000, so run the service as user 1000 too (deploy/hosted does), or the
team's hub can't read its own folder.

A team's owner opens the team's address and enters the setup code on its first page to make the owner account (first-run setup, the same
as a new hub). From then on the team's hub is an ordinary hub: multi-user, SSO and SCIM, per-agent keys, quotas and budgets all work
inside it as usual, for that team only.

Each team's address is `https://<slug>.<AI_HOSTED_TEAM_DOMAIN>` when that is set, and `http://127.0.0.1:<port>` otherwise. A proxy you run
in front sends each name to its port; nothing here sets up DNS or certificates.

## Sign-up

`closed` (default): only the operator makes teams. `invite`: an invite code is needed. `open`: anyone may ask.

1. The visitor gives an email address, a team name and an address (slug: 4 to 32 lowercase letters, numbers and single dashes; names such
   as admin, www and api are kept back).
2. A link to check the address goes to the outbox. It works once, within 24 hours. Opening it only shows a button (mail scanners open
   links); pressing the button uses it.
3. With approval on (the default), the sign-up waits for the operator (Sign-ups waiting on the operator page, or `POST /api/signups/<id>/approve`).
   With approval off, the team is made at once and the page shows its setup code.
4. A welcome mail with the team's address and setup code goes to the outbox.

Tries are limited per visitor address (10 an hour), per email address (3 an hour) and for the check button (30 an hour). The page never
says whether an email address already has a team. Behind your own proxy, set `AI_HOSTED_TRUST_PROXY=1` so the visitor's address comes from
`X-Forwarded-For`; never set it without one.

## Plans and limits

| Plan | Test price | Projects | People | Storage | Keys |
|---|---|---|---|---|---|
| trial (30 days) | 0 | 3 | 3 | 500 MB | 6 |
| team | 20.00 USD a month | 25 | 25 | 10 GB | 60 |
| business | 100.00 USD a month | 200 | 200 | 100 GB | 500 |

The operator can change plans (`POST /api/plans`) and set any limit for one team over its plan (`POST /api/teams/<team>/limits`). The
service reads each team's usage every 5 minutes (`AI_HOSTED_REFRESH_SECONDS`) and rewrites its `hosted/limits.json`. The team's hub
(`hubstore/hosted_limits.py`, active only when `AI_HOSTED_LIMITS` names that file) then refuses:

- a new project, person (added by hand, by SSO sign-in or by SCIM) or computer or app key past the limit;
- saves that add or change files while the team is past its storage (removing files still works, so the team can get back under);
- every save and every new project, person or key while the team is suspended or closed. Reading and exporting still work.

If the team's hub can't read its limits file, it refuses those same changes rather than run without limits.

## Billing

Billing sits behind one interface (`hosted/billing.py`: customer, subscription, plan change, cancel, usage, invoice preview, webhook). Two
providers are built in, and neither charges anything:

- **test** (default): records each step as a `test_` event, previews invoices marked `charged: false`, and takes test webhooks
  (`payment.failed`, `payment.succeeded`) signed with HMAC-SHA256 under a secret made on this machine. A failed payment only notes it on the
  team; the operator decides what follows.
- **none**: billing off.

`AI_HOSTED_BILLING` refuses any other name. Adding a real payment provider means opening an account with a payment company, putting in
its keys and charging customers: the owner's decision, not part of this build.

## Mail

No mail server is built in. Check links and welcome mails go to the outbox (`GET /api/outbox`, operator only), which keeps 30 days. Until a
mail provider is added (the owner's decision), the operator passes them on by hand. The outbox holds check links and setup codes, so
treat the operator token like a password.

## Operator API

All under `/api/`, with `Authorization: Bearer <operator token>`. Only the token's hash is compared. `rotate-operator-token` makes a new one.

| Call | What |
|---|---|
| `GET/POST settings` | sign-up mode and approval, team cap (`max_teams`, default 100), billing, provisioner, plans |
| `GET/POST teams` | list (with usage and limits; never tokens or codes) and make (answers the setup code once) |
| `POST teams/<team>/start, plan, limits, suspend, resume, close, purge, invoice, refresh` | one team (purge needs `confirm_slug`) |
| `GET signups`, `POST signups/<id>/approve or decline` | sign-ups waiting |
| `POST invites`, `POST plans` | invite codes (shown once) and plans |
| `GET outbox, audit, billing`, `POST refresh` | the outbox, the audit log, billing records, read every team's usage |

Closing a team cancels its (test) subscription, stops its hub if the service started it, and locks it; its folder stays so it can still
be exported. Purging deletes the folder for good and only works on a closed team with its address typed again. A purged team's address is
not given out again.

## Settings

| Variable | Default | |
|---|---|---|
| `AI_HOSTED` | off | `1` turns the service on |
| `AI_HOSTED_DATA` | `/hosted` | the service's own folder |
| `AI_HOSTED_TEAMS` | `<data>/teams` | teams' folders |
| `AI_HOSTED_BIND`, `AI_HOSTED_PORT` | `127.0.0.1`, `8792` | where the sign-up site and operator API listen |
| `AI_HOSTED_CONTAINER` | off | lets it listen on `0.0.0.0` inside its container (deploy/hosted publishes the port on 127.0.0.1) |
| `AI_HOSTED_PUBLIC` | off | needed to listen on any other address (Going public) |
| `AI_HOSTED_ORIGIN` | `http://127.0.0.1:8792` | the sign-up site's address, used in check links |
| `AI_HOSTED_TEAM_DOMAIN` | none | teams at `https://<slug>.<domain>` |
| `AI_HOSTED_PORTS` | `18800-18999` | teams' ports |
| `AI_HOSTED_PROVISIONER` | `plan` | `plan`, `process` or `compose` |
| `AI_HOSTED_RUN_DOCKER` | off | lets the compose provisioner run Docker |
| `AI_HOSTED_IMAGE` | `ai-hub:hosted` | teams' hub image |
| `AI_HOSTED_TEAM_MEMORY`, `AI_HOSTED_TEAM_CPUS` | `1g`, `1` | each team's container caps |
| `AI_HOSTED_BILLING` | `test` | `test` or `none` |
| `AI_HOSTED_TRUST_PROXY` | off | take visitors' addresses from `X-Forwarded-For` |
| `AI_HOSTED_NAME` | AI Hub for teams | the sign-up site's name |

## Going public

Everything above runs on one machine with nothing reachable from outside. Before anyone else can sign up, the owner decides and does:

1. Put a proxy with TLS in front of the sign-up site and the teams' names, and set `AI_HOSTED_ORIGIN`, `AI_HOSTED_TEAM_DOMAIN`,
   `AI_HOSTED_TRUST_PROXY=1` and, only if the service itself must listen outside, `AI_HOSTED_BIND` with `AI_HOSTED_PUBLIC=1`.
2. Open sign-up (`invite` first is safer than `open`).
3. Add a mail provider so check links and welcome mails are sent.
4. Add a real payment provider, if teams are to pay, with its own terms and keys.
5. Write terms of service and a privacy notice for teams.
