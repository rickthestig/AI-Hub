# Admin API and metrics (hub 1.65.0)

Two things for IT and for whoever runs the hub:

- **The admin API**: scripts manage people, keys and projects with an **admin API key** of their own (`aia_...`), at your hub's address
  followed by `/admin-api/v1`, for example `https://hub.example.com/ai/admin-api/v1`. Each key has **scopes** that say what it may do.
- **The metrics endpoint**: `/admin-api/v1/metrics` gives the hub's numbers in the Prometheus text format (or OpenMetrics), for Prometheus,
  Grafana Agent or Alloy, Datadog, or an **OpenTelemetry Collector**. It needs a key with the `metrics` scope.

An admin API key opens only `/admin-api/`. It never works as a computer's key, at `/mcp`, at `/api/` or in the portal, and the portal's own
login, a person's session and a computer's key never open the admin API.

## One-person hub and multi-user hub

| | One-person hub | Multi-user hub (more controls) |
|---|---|---|
| Who makes and changes keys | The hub account | Owners only, each time with a fresh sign-in |
| Who revokes keys | The hub account | Owners and security admins |
| Who sees the list | The hub account | Owners, security admins and auditors |
| End date | Optional (at most 730 days) | Required: 1 to 365 days, 90 when left out |
| Scopes offered | read, projects, keys, audit, metrics | The same plus **people** |
| What a key may touch | Like the portal, within its scopes | Like a narrower admin: never a hub admin, an admin's keys or the hub account's keys; keys it makes are people's keys |
| Alerts | The keys alert, for a destination that wants it | Making, changing or revoking a key alerts every admin |

A key made on a one-person hub without an end date **stops** if the hub becomes multi-user, until an owner gives it one (the list shows
"needs an end date"). The `people` scope on such a key does nothing until the hub is multi-user.

## 1. Let scripts reach the hub

Scripts call your hub's address plus `/admin-api/v1`. The portal shows the exact address in Settings, Security, Admin API and metrics.

- **Standalone install (Caddy)**: the Caddyfile from 1.65.0 passes `/ai/admin-api/` through. With an older Caddyfile, add this before the
  portal's `handle /ai/* {` block and reload Caddy:

```caddy
handle /ai/admin-api/* {
	header Cache-Control "no-store"
	request_body {
		max_size 2MB
	}
	uri strip_prefix /ai
	reverse_proxy ai-hub:8790 {
		import upstream
	}
}
```

- **Behind SWAG or another nginx with a login in front of the portal**: add this location next to the hub's other `/ai/` locations
  (`deploy/ai-hub.subfolder.conf.template` has it), then reload nginx. It must be its own location so it gets neither the basic login nor
  the web-token header the `/ai/` block adds:

```nginx
location ^~ /ai/admin-api/ {
    auth_basic off;
    client_max_body_size 2m;
    add_header Cache-Control "no-store" always;
    include /config/nginx/proxy.conf;
    include /config/nginx/resolver.conf;
    set $ai_backend ai-hub;
    rewrite ^/ai/admin-api/(.*)$ /admin-api/$1 break;
    proxy_pass http://$ai_backend:8790;
    proxy_set_header Authorization $http_authorization;
}
```

Check it: `curl -s https://hub.example.com/ai/admin-api/v1/whoami` should answer `401` with "An admin API key is required". A login
page or `403` from the proxy means the location above is missing.

## 2. Make a key

Settings, Security, **Admin API and metrics**, **Make a key**: a name (it shows in the audit trail), the scopes, how many days it works,
optionally the networks it may be used from (addresses, ranges such as `203.0.113.0/24`, or `local`) and its calls a minute (1 to 600,
default 60). The key is shown **once**: put it in your script's or scraper's secret store. Only a hash is kept.

| Scope | What it allows |
|---|---|
| `read` | See the hub's state, projects, people, keys, computers, agents, usage and approvals (changes nothing) |
| `projects` | Create projects, archive and protect them, lift their file-size limit and set their members |
| `keys` | Make, revoke, replace, pause and limit computers' and apps' keys, and which projects a key reaches |
| `people` | Add, change and offboard people, invite them to team sign-in, and keep groups (multi-user hubs only) |
| `audit` | Read, export and verify the audit trail |
| `metrics` | Read `/admin-api/v1/metrics` |

No key ever reaches file contents or saves, deleting or restoring a project, the hub account's own sign-in, the hub mode, admin roles,
break-glass, retention and legal-hold ends, provisioning (SCIM) tokens, or admin API keys themselves. Those stay in the portal.

**Change** a key (name, scopes, end date, networks, calls a minute) without changing its secret, or **Revoke** it: scripts using it are
turned away at once. For a new secret, make a new key and revoke the old one.

## 3. Call it

| Request | What it does |
|---|---|
| `GET /admin-api/v1/whoami` | This key: name, scopes, end date, networks, calls a minute, the hub's version and mode |
| `GET /admin-api/v1/ops` | The operations this key may call, each with its scope and what it does |
| `POST /admin-api/v1/ops/{op}` | Call one. The body is its arguments as a JSON object (`{}` or nothing for none); the answer is its result |
| `GET /admin-api/v1/metrics` | The metrics (needs the `metrics` scope) |

Every request needs `Authorization: Bearer aia_...`.

```sh
export AIHUB=https://hub.example.com/ai/admin-api/v1
export AIHUB_KEY="$(cat /run/secrets/aihub-admin-key)"   # from your secret store, never in the script itself

curl -s -H "Authorization: Bearer $AIHUB_KEY" "$AIHUB/whoami"
curl -s -H "Authorization: Bearer $AIHUB_KEY" "$AIHUB/ops"
curl -s -X POST -H "Authorization: Bearer $AIHUB_KEY" -H 'Content-Type: application/json' \
     -d '{"name":"Q3 research","description":"Made by the onboarding script"}' "$AIHUB/ops/create_project"
```

The same in Python, with only the standard library:

```python
import json, os, urllib.request

BASE = 'https://hub.example.com/ai/admin-api/v1'
KEY = os.environ['AIHUB_KEY']

def hub(op, **args):
    req = urllib.request.Request(f'{BASE}/ops/{op}', data=json.dumps(args).encode(), method='POST',
                                 headers={'Authorization': 'Bearer ' + KEY, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req) as r:
        return json.load(r)

# multi-user hub, a key with the people and projects scopes: add a person and put them in a project
person = hub('person_add', name='Robin Lee', role='member')
hub('project_member_set', project_id='p_...', user=person['id'], role='member')
# a key with the keys scope: make Robin a key for their laptop (shown once: hand it over safely)
laptop = hub('tokens_create', label="Robin's laptop", user=person['id'])
```

Offboarding someone who left (people scope): call `person_offboard` with their `id` first without `confirm` to see what will go, then
again with `"confirm": true`.

Errors are JSON `{"error": "..."}`:

| Status | Meaning |
|---|---|
| 400 | Bad arguments (the message says which), or the body is not a JSON object |
| 401 | No key, or not a valid admin API key |
| 403 | Not allowed: the key lacks the scope, the operation is portal-only, a multi-user rule (an admin or the hub account's keys), the network, or the end date has passed |
| 404 | No such operation or path |
| 409 | A conflict (for example a lock) |
| 413 | The body is over 1 MB |
| 429 | Over the key's calls a minute; wait for `Retry-After` seconds |
| 503 | The hub is busy; retry shortly |

## Audit trail

Every call to an operation is an audit trail entry under **"Admin API: <key name>"**, with its address and `via admin-api`, refused
calls too. Admin changes also go to the older portal log as "admin API key <name>". Requests without a good key are recorded as refused sign-ins
(capped per address). `whoami`, `ops` and successful scrapes are not recorded. Settings, Security, Audit trail: filter by the key's name.

## Metrics

`GET /admin-api/v1/metrics` with a key that has the `metrics` scope. The answer is the Prometheus text format (0.0.4); send
`Accept: application/openmetrics-text` for OpenMetrics 1.0. The hub's own numbers are gathered at most every 15 seconds, so a scrape
interval of 30 to 60 seconds is plenty (one scrape a minute is well inside the default 60 calls a minute).

Only counts and times: no project, file, person or key-holder name ever appears, except the admin API keys' own names on
`aihub_admin_api_calls_total`.

| Metric | Type | What it is |
|---|---|---|
| `aihub_build_info{version,mode}` | info | The hub's version and `single` or `multi` |
| `aihub_uptime_seconds` | gauge | Seconds since the hub started |
| `aihub_database_bytes`, `aihub_disk_free_bytes` | gauge | Database size and free disk space |
| `aihub_projects{state}` | gauge | Projects, `active` and `archived` |
| `aihub_revisions`, `aihub_stored_files`, `aihub_file_bytes`, `aihub_file_bytes_latest`, `aihub_upload_bytes` | gauge | Saved revisions and stored data |
| `aihub_keys`, `aihub_keys_seen_24h` | gauge | Keys of computers, apps and people; those used in the last day |
| `aihub_tasks_waiting`, `aihub_tasks_failed_7d`, `aihub_handoffs_waiting` | gauge | Quick tasks, deploys and handoffs |
| `aihub_board_tasks{status}` | gauge | Agent board tasks by status |
| `aihub_agents{state}`, `aihub_agents_stopped` | gauge | Agents on the Agents now panel; 1 while the stop switch is on |
| `aihub_locks`, `aihub_intents_open`, `aihub_reviews_waiting` | gauge | Active locks, open scratchpad intents, changes waiting for review |
| `aihub_skills`, `aihub_memories` | gauge | Skills and memories |
| `aihub_backup_enabled`, `aihub_backup_last_success_timestamp_seconds`, `aihub_backups_kept` | gauge | Scheduled database backups |
| `aihub_offsite_enabled`, `aihub_offsite_last_success_timestamp_seconds` | gauge | Off-disk backup copies |
| `aihub_alerts{level}` | gauge | Alerts that need attention now |
| `aihub_approvals_waiting{kind}` | gauge | Items waiting for an admin's yes |
| `aihub_multi_user` | gauge | 1 on a multi-user hub |
| `aihub_people{state}`, `aihub_admins` | gauge | Multi-user hubs only: people (`active`, `disabled`) and hub admins |
| `aihub_admin_api_keys` | gauge | Admin API keys |
| `aihub_http_requests_total{route,code}` | counter | Answers since the hub started, by kind of path (`mcp`, `rpc`, `files`, `api`, `sign_in`, `scim`, `chat`, `admin_api`, `static`, `health`, `portal`) and status class (`2xx` ... `5xx`) |
| `aihub_http_request_duration_seconds{route}` | summary | `_sum` and `_count` of answer times by kind of path |
| `aihub_admin_api_calls_total{key,outcome}` | counter | Admin API calls by key name and `ok`, `refused`, `failed` or `limited` |
| `aihub_audit_unwritten_total` | counter | Audit trail entries that could not be written (should stay 0) |

Counters start again at 0 when the hub restarts; Prometheus and the OpenTelemetry Collector treat that as a reset.

### Prometheus

Put the key in a file only Prometheus can read (for example `/etc/prometheus/aihub-key`, mode 0600), then:

```yaml
scrape_configs:
  - job_name: ai-hub
    scrape_interval: 60s
    scheme: https
    metrics_path: /ai/admin-api/v1/metrics
    authorization:
      type: Bearer
      credentials_file: /etc/prometheus/aihub-key
    static_configs:
      - targets: ['hub.example.com']
```

Some alert rules worth having:

```yaml
groups:
  - name: ai-hub
    rules:
      - alert: AIHubBackupStale
        expr: aihub_backup_enabled == 1 and time() - aihub_backup_last_success_timestamp_seconds > 2 * 86400
      - alert: AIHubDiskLow
        expr: aihub_disk_free_bytes < 5e9
      - alert: AIHubServerErrors
        expr: sum(rate(aihub_http_requests_total{code="5xx"}[10m])) > 0.05
      - alert: AIHubAgentsStopped
        expr: aihub_agents_stopped == 1
        for: 30m
      - alert: AIHubAuditNotWritten
        expr: increase(aihub_audit_unwritten_total[1h]) > 0
      - alert: AIHubAdminKeyRefused
        expr: increase(aihub_admin_api_calls_total{outcome="refused"}[15m]) > 10
```

### OpenTelemetry Collector

The Collector's `prometheus` receiver scrapes the same address and sends the metrics on as OTLP:

```yaml
receivers:
  prometheus:
    config:
      scrape_configs:
        - job_name: ai-hub
          scrape_interval: 60s
          scheme: https
          metrics_path: /ai/admin-api/v1/metrics
          authorization:
            type: Bearer
            credentials_file: /etc/otelcol/aihub-key
          static_configs:
            - targets: ['hub.example.com']
exporters:
  otlphttp:
    endpoint: https://otel.example.com:4318
service:
  pipelines:
    metrics:
      receivers: [prometheus]
      exporters: [otlphttp]
```

A scraper on the same machine as the hub's containers can skip the proxy and scrape `http://ai-hub:8790/admin-api/v1/metrics` on the
hub's Docker network (`scheme: http`, `metrics_path: /admin-api/v1/metrics`); it still needs the key.

## Keeping it safe

- Give each script its own key with the fewest scopes it needs, a short end date, and its networks when it runs from a known place.
- Keep keys in a secret store or a file only the script can read, never in the script, a repository or a chat.
- A metrics-only key cannot change anything; use one for every scraper.
- Lost a key, or a script you no longer trust? Revoke it in Settings, Security, Admin API and metrics. It stops at once.
- Settings, Security, Audit trail shows everything each key did, under "Admin API: <key name>".
