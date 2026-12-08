# git-deploy: the hub acting on outside systems (Git, deploys, self-update, integrations)

Source audited: `/tmp/claude-1000/s/589172505747/scratchpad/src` (hub 1.76.0). Work copy and runs: `/tmp/claude-1000/s/589172505747/scratchpad/work/git-deploy/`.
Fresh instance: `uvicorn server:app --host 127.0.0.1 --port 18821`, own `AI_DATA`, web token, setup code. Stopped at the end.

Two distributions matter and are named per finding:
- **raw source** (what the author's hub project and home checkout hold): everything.
- **package** (`release/build_package.py` output, `ai-workspace-hub-test`): `FILES` list plus `release/template/`. It does NOT ship `deploy/home-deploy.py`, `deploy/HOME_DEVICE.md`, `deploy/aihub-compose.service`, the root `compose.yaml`, `deploy/git_mirror.py`, `docs/pending/`. It DOES ship `updater/`, `update.py`, `UPDATING.md`, `docs/git-link.md`, `docs/trackers.md`, `docs/chat-and-webhooks.md`.

## Table: every automatic action in this slice

| Action | Default on a fresh hub | Exact control | Scope | Where set |
|---|---|---|---|---|
| Git link exists | off (no link) | `git_link_set` / project Settings, Git link | per project | portal (fresh sign-in) |
| Save becomes a commit pushed to the linked branch | **on as soon as linked** (`push='each_save'`, `owner='commit'`) | `settings.push` each_save / offer; `settings.owner` commit / propose / block | per project link | portal, only AFTER linking |
| First comparison on linking copies hub-only files to the branch and Git-only files to the hub | **on, no preview, no confirm** | none (only `push=offer`, which the link form cannot send) | per link | none at link time |
| Git commits come back as hub revisions | on once linked | none (pause link) | per link | portal: pause / unlink |
| Other people's keys (multi) | `people='propose'` | `settings.people` | per link | portal |
| Rules by key / computer / agent / person / group | none | `settings.rules` | per link | portal |
| Pull request merge | never by itself; needs Approve in Settings, Approvals (fresh sign-in) or a merge at the forge | approvals inbox | per request | portal / maintainer page / chat (if `git` added to chat approve kinds; default list is deploy, skill, memory) |
| Merge only after checks pass (`ci_to_merge`) | single: **off**; multi: on | `settings.ci_to_merge` | per link | portal |
| Merge method | `merge` | `settings.merge_method` merge / squash / rebase | per link | portal |
| No checks reported (`no_ci`) | `allow` (treated as passed after 5 min) | `settings.no_ci`, `ci_grace` | per link | portal |
| CI gate on deploys (`ci_gate`) | off | `settings.ci_gate` | per link | portal |
| Same lines changed on both sides | `pause` | `settings.on_conflict` pause / hub / git | per link | portal |
| Push offers ("ask before sending") | off | `settings.push='offer'`, `quiet` (5 min) | per link | portal |
| Commit author / committer (single) | `AI Hub <ai-hub@users.noreply.invalid>` for both | `settings.author_name`, `author_email` | per link | portal |
| Commit author / committer (multi) | the person's hub name and their **team sign-in email** | none | hub-wide behaviour | not settable |
| Git credentials | one token per link, sealed in the hub database (`git_links.token`, seal key from the web token) | paste in portal | per project | portal only; no env var, no file on a device |
| Branch poll | every 60 s | `settings.poll` 30 to 3600 | per link | portal |
| `deploy/git_mirror.py` | never runs by itself (no caller, no timer) | run by hand | per run | CLI args |
| Home device applies each save (pull + its after-pull commands) | **auto** once a computer ran `aihub.py link` | hub rule `deploys` auto / approve / granted; per-project rule | hub-wide + per project | portal: Settings, Approvals |
| Another person's save to a computer not theirs (multi) | waits (`people_deploys='approve'`) | `approval_rule_set('people_deploys')` | hub-wide | portal |
| Who decides approvals (multi) | `approvals_by='owner'` | approve rule | hub-wide | portal |
| Hub self-update check | every 6 h, but only if the user installed a timer for `update.py auto` | portal `check_hours` 0/1/3/6/12/24; `update.json check_hours` | hub-wide | portal + file on hub computer |
| Hub self-update install | `ask` (single); always a yes in Approvals (multi) | portal `install` ask / auto; `update.json auto_install` false, `hub_installs` true | hub-wide | portal + file |
| Update source | `rickthestig/AI-Hub`, `source=auto`, `api=https://api.github.com` | `update.json` / `update.py configure` | per install | file on hub computer only (by design) |
| Update merge of local changes | 3-way merge per file; conflicts `stop` | `update.json conflicts` stop / keep_mine / take_theirs; portal answers per file | per install | file + portal |
| Alerts (push, Discord, Slack, Teams) | off, no destinations, contact empty | Settings, Alerts | hub-wide (+ people's own) | portal |
| `AI_ALERT_WEBHOOK` | empty | env var | hub-wide | env only |
| Event webhooks | none | Settings | hub-wide | portal |
| Slack / Teams chat actions, daily digest | off; digest off (09:00 UTC when turned on) | Settings | hub-wide | portal |
| Tracker links (Jira, Linear) | none | Settings | per link | portal |
| Tracker issue starts agent work without a yes | single: **yes** (`needs_yes=False`); multi: waits | link setting `needs_yes` | per link | portal |
| Routines | none | Connect devices, Routines | hub-wide | portal |
| Off-disk backup copies | off, no targets | Status, Off-disk copies | hub-wide | portal |
| Local database backup | on, every 24 h, keep 7, same disk | `AI_BACKUP_HOURS`, `AI_BACKUP_KEEP`, `AI_BACKUP_DIR` | hub-wide | env only |
| Unattended handoffs | off; a computer opts in with `aihub.py headless on` | `agent.json` `headless` per project | per computer + project | client file only (a sender cannot ask for it) |
| Agent board hands ready tasks to listening agents | `running=True` (board empty on a new hub) | board settings `running`, `ask_first=False` | hub-wide | portal (not examined further: outside this slice) |

## Findings

### 1. Linking a project to Git pushes to the branch at once, with no preview and no way to choose "ask first" beforehand
- **Kind**: wrong-default / not-controllable
- **Mode**: both
- **Where**: `hubstore/git_link.py:47-48` (`GL_DEFAULTS ... owner='commit' ... push='each_save'`), `static/js/git-link.js:47-50` (the Link form sends provider, repo, branch, token, folder, api, allow_local and no `settings`), `hubstore/git_link.py:322` (`_gl_reconcile`).
- **What a new user gets**: pressing **Link to Git** makes the hub compare both sides and, within seconds, commit every hub-only file onto the named branch (the form's Branch field is pre-filled with `main`) and import every Git-only file as a hub revision. From then on every save by any of the user's keys and agents becomes a commit pushed straight to that branch. `push='offer'`, `owner='propose'` and rules can only be chosen after the link exists, that is, after the first push already happened.
- **Evidence** (`python3 work/git-deploy/gitrun.py`, fake forge in place of the network):
  ```
  1. link with NO settings given ->
     settings in force: {"owner": "commit", "people": "propose", ..., "ci_to_merge": false, ..., "push": "each_save", "quiet": 5}
     forge commits before first tick: 1
  2. first tick (no question asked) made 1 change(s); forge log now:
      f8d275bb3f 'hub side first\n\nHub-Revision: 1\nHub-Project: run-85de5d' | AI Hub <ai-hub@users.noreply.invalid>
      21a86fd555 'Initial commit' | Repo Owner <owner@example.com>
     forge files: ['README.md', 'only-in-git.txt', 'only-in-hub.md']
  3. a key saves once ->
     head commit message: 'Add feature\n\nbody text\n\nHub-Revision: 3\nHub-Project: run-85de5d'
     author: AI Hub <ai-hub@users.noreply.invalid>
  ```
  The portal's own notice after linking: "Linked. The hub compares both sides now; files only one side has are copied to the other." (`git-link.js:50`).
- **Control today**: portal setting (project Settings, Git link: *Send the hub's saves to Git*, *default for your keys*), but only after linking. The RPC `git_link_set(settings=...)` accepts them at link time; the form does not.
- **Suggested baseline**: the Link form shows the three choices before the first sync (send each save / ask me first / only pull requests) with "ask me first" or a dry-run summary ("N files will be committed to main, M files will come in") as the default; no pre-filled branch.
- **Severity**: high (acts on a third-party system; this is the author's "automerge to git" worry in its real form: it is direct push, not merge).

### 2. On a multi-user hub, each person's sign-in email is written into public commit history; no setting
- **Kind**: not-controllable
- **Mode**: multi
- **Where**: `hubstore/git_link.py:247-254` (`_gl_identity`).
- **What a new user gets**: a save by a person's key is committed with `name` = their hub name and `email` = the newest email from `sso_identities` (their identity-provider address). `author_name` / `author_email` on the link apply only to the owner's own keys. Without an SSO email it is `<user id>@users.noreply.ai-hub.invalid`.
- **Evidence**: code quoted:
  ```
  user,name=_person_of(c,key)
  if user:
   r=c.execute("SELECT email FROM sso_identities WHERE user=? AND email<>'' ORDER BY last_seen DESC",(user,)).fetchone()
   return dict(name=name,email=r[0] if r else f'{user}@users.noreply.ai-hub.invalid')
  return dict(name=s['author_name'] or 'AI Hub',email=s['author_email'] or 'ai-hub@users.noreply.invalid')
  ```
  Not run with a real SSO person (no identity provider in the test instance); `hub_tests/git_link_cases.py` `GitLinkTeamTests` covers it.
- **Control today**: none.
- **Suggested baseline**: a per-link choice "people's commits use: their sign-in email / a no-reply address / an address they set on their own page", defaulting to no-reply.
- **Severity**: medium.

### 3. Single-user hub: pull requests may merge without waiting for checks, and "no checks" counts as passed
- **Kind**: wrong-default
- **Mode**: single
- **Where**: `hubstore/git_link.py:89-95` (`ci_to_merge` None becomes `_multi_user(c)`), `:47` (`no_ci='allow'`, `merge_method='merge'`), `:860-865`.
- **What a new user gets**: Approve on a pull request merges it at the forge with a merge commit regardless of failing checks; on a multi-user hub checks are required but a commit with no checks after 5 minutes still passes (`no_ci='allow'`). Merging is never automatic: it always needs Approve (fresh sign-in) or a merge at the forge.
- **Evidence**: `rpc.sh git_link_get` on the fresh hub: `'ci_to_merge': False, 'no_ci': 'allow', 'ci_grace': 5, 'merge_method': 'merge'`.
- **Control today**: portal setting (Git link: *A pull request merges only after its checks pass*, *When no checks report*, *How a pull request merges*), per link.
- **Suggested baseline**: `ci_to_merge` on in both modes; keep `no_ci='allow'` only where the repository reports no checks at all.
- **Severity**: low (a deliberate click is still needed).

### 4. Default commit identity is a hub constant, and the mirror script has a second, different one
- **Kind**: not-controllable (mirror) / clean default (link)
- **Mode**: both
- **Where**: `hubstore/git_link.py:254`; `deploy/git_mirror.py:42-44`.
- **What a new user gets**: Git link commits by `AI Hub <ai-hub@users.noreply.invalid>` (author and committer are the same dict, `git_link.py:312`) until they fill *Commit author for your keys*. `deploy/git_mirror.py` (raw source only) hard-codes `AI Hub <hub@localhost>` for author and committer, branch `refs/heads/hub/<project id>`, subject `Hub checkpoint N`, and pushes to the bare repository's `origin` with whatever credentials that repository's Git config has.
- **Evidence**: mirror run against local bare repos (`work/git-deploy/remote.git`, `mirror.git`):
  ```
  python3 src/deploy/git_mirror.py run1/hub.sqlite3 run-85de5d mirror.git   -> exit=0
  c1425e3 Hub checkpoint 3 | AI Hub <hub@localhost> | committer AI Hub <hub@localhost>
  b08b138 Hub checkpoint 2 | AI Hub <hub@localhost> | committer AI Hub <hub@localhost>
  2e58f99 Hub checkpoint 1 | AI Hub <hub@localhost> | committer AI Hub <hub@localhost>
  ```
  No author-specific name, email, GitHub user, repo URL or branch is a default in either path. The only pre-filled value is the portal Branch field `main` (`git-link.js:33`).
- **Control today**: link: portal setting. Mirror: code constant.
- **Suggested baseline**: mirror takes `--author-name/--author-email` (or honours the repository's `user.name`/`user.email`); it is not in the package, so either ship it with those or drop the README line that names it (`README.md:83`).
- **Severity**: low.

### 5. "Pushing to this project deploys automatically" and the whole home-deploy pipeline are the author's server, verbatim
- **Kind**: owner-remnant / device-specific
- **Mode**: both
- **Where** (raw source only; none of these files is in the package):
  - `README.md:26`: "Source `/home/eg/server/ai-hub`, data `/mnt/files/.ai-hub/hub.sqlite3`, Compose project `ai-hub` on network `server_default`, behind SWAG ... Pushing to this project deploys automatically ... `python3 /home/eg/server/ai-hub-home-deploy.py` ... reload SWAG only after `docker exec swag nginx -t` passes."
  - `deploy/home-deploy.py:19-20` `ROOT = Path('/home/eg/server')`, `PROJECT = 'ai-workspace-hub-6e1994'`; `:102` `/mnt/files/.ai-hub/hub.sqlite3`; `:175` `--user 1000:1000`; `:177` `PUBLIC_ORIGIN=https://phpwizard.cc`; `:35,:180` port `8790`; `:203-207` image `ai-hub-hub`, container `ai-hub-hub-1`.
  - `deploy/HOME_DEVICE.md:1-3` "# eg-server home device ... Project `ai-workspace-hub-6e1994` is linked to `Home agent · eg-server`"; `:48` `/home/eg/.config/ai-hub-home/config.json`; `:55,:66` SWAG steps; `:58,:65,:71` `https://phpwizard.cc/ai/...`.
  - `deploy/aihub-compose.service:8-12`: `/home/eg/server/ai-hub`, `mountpoint -q /mnt/files`, `docker network inspect server_default`, `/home/eg/server/.ai-hub-deploy.lock`.
  - `compose.yaml` (root): `user: "1000:1000"`, `PUBLIC_ORIGIN: https://phpwizard.cc`, `/mnt/files/.ai-hub:/data`, external network `server_default`.
  - `docs/pending/eg-server-rev317-deploy.md`, `eg-server-rev320-static-cache.md`.
- **What a new user gets**: anyone who receives the raw source (a pull of the hub's own project, or the repository if it is published as is) gets a README whose Deployment section describes one machine, and a deploy script that cannot run anywhere else. The sentence "pushing to this project deploys automatically" is true only for the author's project `ai-workspace-hub-6e1994` with its home agent; a stranger's hub has no home device and nothing deploys.
- **Evidence**: grep output in the run log; `deploy/test_home_deploy.py` passes on the copy (21 tests with the mirror tests) because it mocks every command.
- **Control today**: code constants.
- **Suggested baseline**: keep these files out of anything public (as the package already does), or move the paths, project id, origin, uid, container and network names into a small config file with no defaults and make README "Deployment" generic.
- **Severity**: medium for the raw source; none for the package. The package's leak guard (`build_package.py` last loop) checks `phpwizard|/home/eg/|/mnt/files|ai-hub-agent-kit-24db41` but not `server_default`, `swag`, `6e1994` or `rickthestig`.

### 6. Home devices: any key's save runs the home computer's after-pull commands, with no approval, by default
- **Kind**: wrong-default
- **Mode**: both (single: every key; multi: softened by `people_deploys`)
- **Where**: `hubstore/policy.py:19-20` (`deploys='auto'`), `:103-115` (`_deploy_mode`, `_held`); `client/aihubclient/projects.py:340-351` (`link`).
- **What "a home device" is**: any computer where the user ran `aihub.py link [--after-pull CMD] [--action NAME=CMD]` in an enrolled project folder and runs `aihub.py agent`. The commands live in that computer's `~/.config/ai-hub/agent.json`; the hub sends only a task kind and an action name (`client/SETUP.md:89-99`). So setting one up is opt-in, per computer and per project, and generic.
- **What a new user gets**: once linked, a save from ANY key (another laptop, a connector, an agent) queues a `sync` task that the home computer claims and runs, including its after-pull commands (tests, a deploy). `HOME_DEVICE.md` states the consequence itself: "All device keys currently access all projects, so writers to this project can trigger production code deployment."
- **Evidence** (`python3 work/git-deploy/deprun.py`):
  ```
  rule for project: {'project': 'deploy-run-c64182', 'mode': 'auto', 'own_rule': False}
  tasks after a save by ANOTHER key, default rules: [('sync', 'pending', 1)]
  home claims: [('sync', 'running')]
  with hub rule approve: [('sync', 'held', 2), ('sync', 'running', 1)]
  inbox: [('deploy', 'send revision 2 to home box')]
  ```
  Fresh hub: `approvals_settings` returns `"deploys":{"hub":"auto","choices":["auto","approve","granted"],"projects":[]}`.
- **Approval that exists**: hub-wide rule auto / approve / granted and a per-project rule (Settings, Approvals; `deploy_rule_set`); a key without the deploy action and the stop switch also hold deploys (guardrails); on a multi-user hub `people_deploys='approve'` (default) makes another person's save to a computer that is not theirs wait, a per-person "deploys always wait" rule exists, and `approvals_by` (default `owner`) says who decides. Approve needs a fresh sign-in and is for the exact revision seen.
- **Control today**: portal setting (Settings, Approvals: deploys).
- **Suggested baseline**: `granted` (only keys granted to the project deploy at once) or `approve` as the hub default, or ask the question the first time a computer claims a home.
- **Severity**: medium.

### 7. Self-update: the update source is the author's GitHub repository, and port / service names assume the package layout
- **Kind**: owner-remnant (intended, but it is the one author value every install inherits)
- **Mode**: both
- **Where**: `updater/config.default.json` (`"repo": "rickthestig/AI-Hub"`, `"api": "https://api.github.com"`, `"asset": "ai-workspace-hub-test.zip"`, `"token_env": "GITHUB_TOKEN"`, `"health_service": "hub"`, `"health_url": "http://127.0.0.1:8790/healthz?full=1"`), `UPDATING.md:182`, `updater/flows.py:21`.
- **What a new user gets**: every install checks and installs from `rickthestig/AI-Hub` (latest release, else the default branch: `source=auto`). A fork or a private mirror must be set in `update.json` on the hub's computer (`update.py configure --repo`); the portal deliberately cannot change it (`updater/config.py:4-6`, `hubstore/updates.py:86`). If the shell that runs the timer has a `GITHUB_TOKEN` for other purposes, the updater sends it to `api.github.com` (API host only, `updater/web.py:43`).
- **What is automatic**: nothing unless the user installs a timer for `update.py auto` (`UPDATING.md:126-155`; no installer creates one). With a timer: a check every 6 h (`check_hours`, portal 0/1/3/6/12/24; 0 = only on Check now); install only after Install / Approve in the portal (`install='ask'`); `install='auto'` is offered on a single-user hub only and is off; with no answer from the hub it installs only with `"auto_install": true` (default false). Applying an update merges it file by file with local changes (3-way; a merged Python file must compile), stops on conflicts by default (`conflicts='stop'`), snapshots first and rolls back on a failed health check. A Git checkout is merged with `git merge` into the user's branch. Turn-offs: no timer; `check_hours=0`; `hub_installs=false`; `hub_bridge=false`.
- **Evidence**: fresh hub `updates_status`: `"settings":{"check_hours":6,"install":"ask","window_start":null,"window_end":null,"approvers":"owners"}`, `"updater":{"seen":null,"late":true,...}`. Tests on the copy: `python3 -m unittest discover -s updater/tests -t .` gave `Ran 67 tests in 33.844s OK` (they use a fake GitHub on 127.0.0.1 and a fake Docker; no network fetch was made).
- **Control today**: client-side file `update.json` (source); portal setting (schedule, ask / auto, window, approvers).
- **Suggested baseline**: fine as a default for an official package; say in the first-run page and README where updates come from and how to point at a fork; name `AIHUB_GITHUB_TOKEN` rather than the generic `GITHUB_TOKEN`.
- **Severity**: low.

### 8. Tracker link on a single-user hub starts agent work from a labelled issue without a yes and posts the answer back
- **Kind**: wrong-default
- **Mode**: single
- **Where**: `hubstore/trackers.py:97` (`needs_yes=bool(multi)`, `post='result'`, `label='ai-hub'`, `command='/aihub'`, `poll_minutes=5`, `act_as='owner'`).
- **What a new user gets**: no link exists by default. Once the user links Jira or Linear, anyone who can label an issue `ai-hub` or comment `/aihub` causes a quick task to be sent to the user's agents, and the whole answer (up to 4000 characters) is posted to the issue. `authors=[]` means no author filter.
- **Evidence**: fresh hub `tracker_links_list` `defaults`: `{"paused":false,"label":"ai-hub","scope":[],"poll_minutes":5,"command":"/aihub",...,"post":"result","reply_max":4000,...,"authors":[],"needs_yes":false,"act_as":"owner"}`. Not run against a tracker.
- **Control today**: portal setting per link (`needs_yes`, `authors`, `post`).
- **Suggested baseline**: `needs_yes=true` in both modes, or require an author list when it is off.
- **Severity**: medium (outside people can trigger work and receive output), opt-in.

### 9. Docs for trackers and chat assume the `/ai` prefix, port 8790, a backend named `ai-hub` and SWAG's include paths
- **Kind**: owner-remnant / device-specific (docs)
- **Mode**: both
- **Where** (shipped in the package): `docs/trackers.md:63-90`, `docs/chat-and-webhooks.md:143-155` (`set $ai_backend ai-hub; ... proxy_pass http://$ai_backend:8790; include /config/nginx/proxy.conf;` "Behind SWAG or another nginx ...", "`deploy/ai-hub.subfolder.conf.template` has it": that template is not in the package).
- **What a new user gets**: copy-paste proxy blocks that match the author's SWAG container; the package's own compose service is called `hub` (the builder rewrites `ai-hub:8790` to `hub:8790` in `server.py` only, `build_package.py:90`).
- **Control today**: none (docs).
- **Suggested baseline**: give the block for the package's own gateway first, and mark the SWAG one as an example with the names to replace.
- **Severity**: low.

### 10. Settings reachable only by environment variable in this slice
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `hubweb/maintenance.py:7` (`AI_ALERT_WEBHOOK`, plain-text POST with header `Title: AI Hub`), `hubstore/settings.py:39` (`AI_BACKUP_HOURS=24`, `AI_BACKUP_KEEP=7`, `AI_BACKUP_DIR`), `:42` (`AI_BACKUP_COPY_DIRS`), `:43` (`AI_SILENT_MINUTES=15`), `server.py:351-357` (`AI_BACKGROUND` turns every background thread on or off together: backups, routines, webhooks, Git links, board, trackers).
- **What a new user gets**: local database backups every 24 h on the same disk with no portal switch; an alert webhook that exists beside the portal's alert destinations and is invisible there. All default to empty or local-only, so nothing leaves the machine.
- **Control today**: env var only.
- **Suggested baseline**: show these in Status as read-only values at least; fold `AI_ALERT_WEBHOOK` into Settings, Alerts.
- **Severity**: low.

## Checked and fine

- Fresh hub (`rpc.sh` on 127.0.0.1:18821): `list_projects` `[]`; `git_links_list` `{"links":[]}`; `routines_list` empty; `webhooks_list` empty; `tracker_links_list` no links; `notify_settings` `enabled:false, contact:""`; `offsite_get` `enabled:false, targets:[], key_made:false`; `chat_settings` slack and teams `on:false`, digest `on:false`; `approvals_inbox` empty. No endpoint, bucket, channel, address, repository or token is pre-filled. Portal placeholders are generic (`owner/name`, `https://git.example.com/api/v4`, `https://s3.us-east-1.amazonaws.com`, `my-hub-backups`).
- Git link is off until linked; the token is per link, sealed in the database, never returned (`git_link.py:226-228`, `_gl_view`); linking, token and rule changes need a fresh sign-in; the forge address is checked like a webhook's (loopback and private addresses refused unless `allow_local`); branch update is non-forced (`git_remote.py:172` `force=False`); the hub never creates repositories or branches except `hub/...` for its own pull requests; private files never cross (`GL_PRIVATE_PARTS`, `GL_PRIVATE_ENDS`). No co-author line, no author-specific identity anywhere in the commit path.
- Pull requests never merge by themselves: Approve (fresh sign-in) or the forge. Chat approval of Git items is not in the default `approve_kinds` (`['deploy','skill','memory']`).
- Multi-user defaults are stricter where it matters: `people='propose'`, `ci_to_merge` on, `people_deploys='approve'`, `approvals_by='owner'`, tracker `needs_yes` on, update install always waits for a yes.
- Home device commands are defined only on the home computer; the hub cannot send a command. Unattended handoffs are a local, per-project opt-in (`aihub.py headless on`, `receiver.py:320-324`); the receiver's default mode is `notify` (asks first).
- Routines: none on a new hub; each run is an ordinary prompt handoff, so the receiving computer still asks unless it opted in.
- Updater: source is never settable from the hub (a compromised portal cannot redirect updates); downloads are checked against `MANIFEST.sha256` or the commit tree; default is ask, stop on conflicts, snapshot and roll back. 67 tests pass.
- Notifications: push contact falls back to the hub's own https origin, else `mailto:owner@ai-hub.invalid` (`notify_send.py:141`); no author address.
- `deploy/git_mirror.py` runs only by hand and refuses a non-bare repository or a branch with unrelated history; mirror and home-deploy tests pass (21).

## Could not test

- Git link against a real GitHub / GitLab, real CI checks, real pull-request merge: forbidden (no network, no real account). The link speaks only the GitHub / GitLab REST APIs, so a local bare repository cannot be its remote; the run used `hub_tests/fake_forge.py` in-process instead of the live instance (the live instance refuses a forge on 127.0.0.1). The local bare repositories were used for `deploy/git_mirror.py`.
- Multi-user commit identity with a real SSO email (finding 2): no identity provider available; traced in code only.
- `deploy/home-deploy.py` for real: needs Docker, `/home/eg/server`, the author's compose project; only its mocked tests were run.
- `update.py auto` against a real install with Docker and a timer, and a real fetch from `rickthestig/AI-Hub`: no network and no containers; traced and unit tests only.
- Trackers, Slack / Teams, event webhooks, off-disk bucket delivery: defaults read from the fresh hub and code; nothing was sent anywhere.
- The portal pages in a browser (Git link panel, Approvals): read from `static/js/git-link.js`, `approvals.js`; not rendered.
- Agent board delegation (`running=True`): noted from `hubstore/board.py:69`, not exercised; it belongs to another slice.
