# Event webhooks and chat actions

Hub 1.59.0. Two things in **Settings, Integrations** (hub account and hub admins whose role allows it):

- **Event webhooks** send a small signed JSON event to your own HTTPS address when work is saved, handed off, approved, locked or signed in
  to, so another tool (a SIEM, n8n, Zapier, your own bot) can act on it.
- **Chat actions** let people act from Slack or Microsoft Teams: see what waits for a yes, approve or decline it, send a quick task and get
  the daily digest. Each chat account acts as the hub account it is linked to, with that account's rights, and every action is written to
  the audit trail.

Both are off until you set them up. Nothing here needs a client update.

The other way round, another tool that starts work on this hub, is [Start from outside](start-from-outside.md) (hub 1.261.0).

## Event webhooks

### Add one

Settings, Integrations, Event webhooks, **Add**: the receiver's address (`https://`; `http://` and addresses on your own network only with
**Allow my own network**), a name, the events you want, and optionally only some projects. The hub shows the signing secret (`whsec_…`)
once: put it in the receiver. Up to 20 webhooks.

| Category | Event types |
|---|---|
| saves | `project.saved` (a save or a merged save), `project.restored` |
| handoffs | `handoff.sent`, `handoff.updated` (opened, done or failed), `task.sent` (a quick task, also from chat), `task.answered` |
| approvals | `approval.waiting` (something new waits for a yes), `approval.decided` (a yes or a no from the portal, a person's page or chat) |
| locks | `lock.taken`, `lock.released`, `lock.broken`, `lock.refused` |
| signins | `signin.allowed`, `signin.refused` (the portal, a person's page, apps, computers, chat links, chat requests with a bad signature) |

**Send a test** sends `webhook.test`. Events carry names and states only (project, revision, state, the item that waits), never a file, a
prompt, a reply or a key. Who did it (`data.by`: person, key label, agent, computer) is included only when the webhook's **Name people**
setting is on: on by default on a one-person hub, off on a hub for more than one person.

### Check the signature

The format is [Standard Webhooks](https://www.standardwebhooks.com/): a POST with `Content-Type: application/json`, the body
`{"type": "...", "timestamp": "2026-12-04T15:00:00Z", "data": {...}}`, and these headers:

- `webhook-id`: the event's id, the same on every retry of it (use it to drop repeats);
- `webhook-timestamp`: Unix seconds when it was sent (refuse ones more than five minutes off);
- `webhook-signature`: `v1,<base64 HMAC-SHA256>` of `<webhook-id>.<webhook-timestamp>.<body>`, keyed with the base64-decoded part of the
  secret after `whsec_`. After **Rotate secret**, the old secret also signs, as a second space-separated signature, for the hours you chose.

```python
import base64, hashlib, hmac, time

def check(secret, headers, body: bytes) -> bool:
    msg_id, ts = headers['webhook-id'], headers['webhook-timestamp']
    if abs(time.time() - int(ts)) > 300:
        return False
    key = base64.b64decode(secret.removeprefix('whsec_'))
    want = base64.b64encode(hmac.new(key, f'{msg_id}.{ts}.'.encode() + body, hashlib.sha256).digest()).decode()
    return any(hmac.compare_digest(want, sig.split(',', 1)[1])
               for sig in headers['webhook-signature'].split() if sig.startswith('v1,'))
```

The Standard Webhooks libraries (Python `standardwebhooks`, JavaScript `standardwebhooks`, Svix) check it the same way.

### Retries and pauses

Answer with any 2xx within 10 seconds. Anything else is retried after 30 seconds, 2 minutes, 10 minutes, 30 minutes, 1, 3, 6 and 12 hours;
after that the webhook is paused and the hub raises an alert. A `410 Gone` answer pauses it at once. **Resume** sends what waited: events are
kept for 3 days for a webhook that is behind (the list shows how many it missed). Redirects are never followed.

Since hub 1.238.0 one event your receiver cannot handle no longer holds up the rest: when it answers the same event with `400`, `413` or `422`
three times (about 2.5 minutes), the hub skips that event, counts it as missed, shows it on the webhook's row and goes on with the next. Three
events skipped in a row with none taken between them mean that the receiver refuses everything, so nothing more is skipped: the hub retries
as above, then pauses the webhook, and the events wait.

### What the hub refuses

Each address is looked up before every send and the connection goes to the address that was checked. Loopback, link-local (cloud metadata),
multicast and reserved addresses are always refused; private and shared ranges (home networks, carrier NAT, Tailscale) only with **Allow my
own network**. The address and the secret are sealed in the database (AES-256-GCM with a key derived from the hub's web token file), so a
copy of the database or a backup alone does not reveal them; the portal shows only the host and the last characters.

## Chat actions

### Commands

In Slack type `/aihub <command>`; in Teams, `@<webhook name> <command>` (the name you gave the outgoing webhook, **AI Hub** by default).

| Command | What it does |
|---|---|
| `help` | What you may do here, and as whom |
| `link <code>` | Link this chat account to a hub account (see below) |
| `waiting` | What waits for a yes (up to 10; Slack adds Approve and Decline buttons), and how many of your own tasks are due (a number, never what they say; 1.262.0) |
| `approve <id> [revision]` | Say yes. A deploy needs the revision you reviewed, as the waiting list shows it |
| `decline <id>` | Say no |
| `task <computer, auto or anyone> <what to do>` | Send a quick task |
| `digest` | The last 24 hours (hub admins who read the audit trail) |
| `unlink` | Unlink this chat account |

Slack answers only you (ephemeral). **Teams answers in the channel**, so everyone there sees the waiting list and the answers: use a team or
channel of people who may see them.

### Link each chat account

A chat account does nothing but `help` and `link` until it is linked. The hub account and hub admins make a code in Settings, Integrations,
Chat actions, **Link my chat account**; on a hub for more than one person, people make one on their own page (Chat accounts) when you allow it.
Making a code needs a fresh sign-in. Type `link <code>` within 10 minutes, in a direct message or private channel. The code works once, and
the chat account then acts as whoever made the code. Five wrong codes from one chat account, or thirty from everyone, in ten minutes stop
linking for ten minutes. A new link raises the **keys** alert. Linked accounts are listed in Settings, Integrations (and on each person's
page) and can be unlinked there.

### Who may do what

- **The hub account** (on a one-person hub, the only one): everything ticked under **What chat may do**.
- **Hub admins**: what waits and yes or no for everything, if their role may decide approvals (owners and security admins); the digest if
  their role reads the audit trail (also auditors); quick tasks through their own portal key, if people may send them (owners always).
- **People** (a hub for more than one person, only what you tick under **What people may do**): what waits for them, and yes or no where they
  maintain the project and maintainers decide (Settings, Approvals); quick tasks through their own portal key, under every rule that key
  meets (projects, guardrails and the stop switch, rates, secret checks).

**What chat may decide** limits the kinds of item: deploys, skill versions and memory changes by default; removals and hub updates only if you
tick them. A computer's sign-in is never approved from chat. Rights are checked when each command runs: a disabled person, a paused key or a
hub switched to one person stops a link from working.

### Slack setup

1. At api.slack.com/apps, **Create New App**, From scratch, in your workspace.
2. **Slash Commands**, Create: command `/aihub`, request URL `https://<your hub>/ai/chat/slack`, a short description.
3. **Interactivity & Shortcuts**: on, request URL `https://<your hub>/ai/chat/slack` (for the Approve and Decline buttons).
4. **Install App** to your workspace.
5. **Basic Information**, App Credentials, **Signing Secret**: paste it in Settings, Integrations, Chat actions, Slack, and turn Slack on.
6. Type `/aihub help` in Slack, then link your account.

### Teams setup

1. In the team: **Manage team**, Apps, **Create an outgoing webhook**. Name: what people type after `@` (put the same name in Settings,
   Integrations). Callback URL: `https://<your hub>/ai/chat/teams`.
2. Teams shows a **security token** once: paste it in Settings, Integrations, Chat actions, Teams, and turn Teams on.
3. Type `@<name> help` in a channel of that team, then link your account.

Outgoing webhooks work in channels of the team they were made in, not in chats, and Teams waits only 5 seconds for an answer.

### Signatures the hub checks

- Slack: `X-Slack-Signature` (`v0=` HMAC-SHA256 of `v0:<X-Slack-Request-Timestamp>:<body>` with the signing secret).
- Teams: `Authorization: HMAC <base64 HMAC-SHA256 of the body>`, keyed with the base64-decoded security token.

Requests more than five minutes old, or seen before, are refused, and so is a bad signature (written to the audit trail as a refused
`chat_signature` sign-in). With an app turned off, its address answers 404. Both secrets are sealed like the webhook secrets and are never
shown again; a secret that no longer opens (the web token file changed) must be entered again.

### Proxy

- **Standalone install (Caddy)**: nothing to do; the Caddyfile passes `/ai/chat/` through.
- **Behind SWAG or another nginx with a login in front of the portal**: add this location next to the hub's other `/ai/` locations
  (`deploy/ai-hub.subfolder.conf.template` has it), then reload nginx:

```nginx
location ^~ /ai/chat/ {
    auth_basic off;
    client_max_body_size 64k;
    add_header Cache-Control "no-store" always;
    include /config/nginx/proxy.conf;
    include /config/nginx/resolver.conf;
    set $ai_backend ai-hub;
    rewrite ^/ai/chat/(.*)$ /chat/$1 break;
    proxy_pass http://$ai_backend:8790;
    proxy_set_header Authorization $http_authorization;
}
```

- **No Docker (deploy/host)**: nothing to do.

## Daily digest

Settings, Integrations, Daily digest: turn it on and pick a time and zone. Once a day the hub sends a few lines (saves and projects, quick
tasks and how they ended, decisions, refused sign-ins, broken locks, what waits, how many tasks for people are due, whether the stop switch is on) to every alert destination
that ticked **Daily digest** in Settings, Alerts, such as a Slack or Teams channel webhook. **Send now** sends it at once. In chat, `digest`
shows it to hub admins.

When approvals alerts go to a Slack or Teams destination and chat actions are on there, the alert adds a line saying how to answer from chat.
