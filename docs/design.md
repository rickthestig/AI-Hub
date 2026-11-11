# Design notes

## Storage (`store.py`)
SQLite holds project metadata, content-addressed file blobs, immutable checkpoint manifests, hashed device tokens, and the `homes`/`tasks` tables. Checkpoints carry a base revision; a stale base is rejected as a conflict.

## Large files
- Files over 1 MiB upload one at a time as raw bytes to `PUT /api/blob/<sha256>` (`/ai/remote/blob/<sha256>` for devices); the checkpoint then references them by hash. `blobs_missing` lets an interrupted push resume.
- Downloads stream from `GET /api/blob/<sha256>` using incremental SQLite blob reads.
- `read_file` and `get_project` accept `include_text=false` / `history=false` to avoid duplicate payloads.
- Blobs no checkpoint references are removed by the admin operation `gc_blobs` (dry run by default; only blobs older than 7 days).
- The client retries transient failures, scales timeouts to payload size, detects a checkpoint the hub accepted despite a dropped connection, clears stale `sync.lock` files, and falls back to the single-request protocol against an older hub.
- Oversized requests return JSON `413`. The browser-token origin check covers every state-changing method.
- Cloudflare requires the client's explicit `User-Agent: AIHub/1.1`.

## Device fingerprints
A device key binds to the first fingerprint it presents (SHA-256 of the machine id, header `X-AIHub-Fingerprint`) and then works only from that computer. Keys issued earlier stay unbound until their client upgrades; `AI_REQUIRE_FINGERPRINT=1` rejects unbound keys. An admin re-pairs a replacement computer with **Unbind** in the portal. Fingerprints are client-asserted, not hardware attestation.

## Computers and enrollment (hub 1.5.0)
The fingerprint is the computer's signature: all clients on one computer present the same one, so keys bound to the same fingerprint are that computer's clients (`computers_list`, id `pc-` + first 12 hex digits; the full value never leaves the hub). `device_enroll` (client `aihub.py enroll`, run by `setup` and `install`) records the client under its computer with the integrations it serves (`agent`) and the agent apps found there (`agents`), and sets `tokens.enrolled`. A handoff `to` a computer (pc id or hostname) is stored as the pc id and is pending for, and claimable once by, any client of that signature; a key id or unique name still addresses one client. Keys whose client has not enrolled (older than `aihub-1.3`) keep working: the portal marks them "needs enrollment", `device_register` answers with `notice`, and device calls to `checkpoint` / `get_project` carry the same `notice` so the agent behind an old client is told to update and enroll. New clients prompt once on `list`/`pull`/`push`/`status`. Unbind clears enrollment. Grouping inherits the fingerprint's trust level: client-asserted, not attestation.

## Access: protected projects and restricted keys (hub 1.6.0)
Nothing configured means every key reads and writes every project, as before. An admin can set two independent limits in the portal. A **protected** project (`protected` table, `project_protect`) can be changed only by the portal and by keys granted to it (`grants` table, `access_grant`): `checkpoint`, `restore_revision` and `task_create` answer 403 for other keys, reading is unaffected. A **restricted** key (`tokens.restricted`, `device_restrict`) sees and uses only the projects granted to it: list answers are filtered (`store.scoped`), any call naming another project is 403, and it cannot create projects. `store.authorize(device, op, args)` is called for every RPC operation and by every MCP tool that names a project (`_guarded` in `server.py` adds the request context to the plain store tools). Blobs stay addressed by hash alone, so a restricted key that already knows a file's SHA-256 can fetch it. Protect the hub's own project: a checkpoint there deploys to production and is what `aihub.py update` installs on every computer.

## Client updates
The hub serves the client it was deployed with: `client_files` (any key) returns the version (`CLIENT` in `client/aihub.py`) and `aihub.py` / `modelswitch.py` with their SHA-256, omitting text the caller already has. `aihub.py update` verifies the hash, compiles each file, keeps the old one as `.bak`, replaces it, re-enrolls and restarts the Linux agent service. `device_register` / `device_enroll` answers carry `latest_client`, and `update` (a sentence) when the caller's client is older; the agent logs it and, with `"auto_update": true` in `agent.json` (not on Windows), installs it and restarts itself. It re-checks hourly.

## Home devices
`homes(project, device)` records which devices own a project. Each checkpoint queues one coalesced `sync` task per home device; `task_create` can also queue a `run` task naming an action. The hub sends only a kind and a name; `aihub.py agent` maps names to commands in the device's own `~/.config/ai-hub/agent.json` and skips anything unconfigured. Device-only operations ignore any caller-supplied `device_id`; `home_set`, `home_unset` and `device_unbind` are admin-only. Setup: `client/SETUP.md` section 6.

## History: summaries, diff, restore, prune
`list_projects` and the `history` list of `get_project` are summaries (one line per project or revision, default 20 revisions; `full_history=true` returns complete notes). `diff_revisions` compares two manifests and can return a unified text diff of one file. `restore_revision` saves an old manifest as a new checkpoint on top of the latest, so nothing is lost and a restore can be undone. `checkpoints_prune` (admin, dry run by default) keeps the newest N revisions and reduces older ones to a row in `pruned` (summary, model, writer, date), deleting their manifests and any blob no remaining checkpoint of any project uses; pruned revisions cannot be opened or restored. `project_archive` only sets a flag in `project_flags`; `project_delete` (admin, id repeated as confirmation) removes a project and its unshared blobs. SQLite reuses the freed pages; the file itself does not shrink without a manual `VACUUM`.

Every checkpoint written through the RPC or MCP endpoints records `auth`, the name of the key that was authenticated, next to the free-text `device` and `model` the client reports. New tables are used instead of new columns on `projects`/`checkpoints`, because those are written with positional INSERTs and an added column would break the previous release after a rollback.

## Health
`/healthz` is unauthenticated and answers exactly `{"ok": true}` while SQLite responds, 503 otherwise (the deploy smoke test compares that body, so do not extend it). `/healthz?full=1` adds version, uptime and a low-disk flag. `hub_status` (any key) returns sizes, counts and warnings; the portal's Status tab shows it with device tasks and handoffs.

## Handoffs between computers
`handoffs(id, project, revision, from_device, to_device, note, agent, status)`: a device asks for a project to be continued elsewhere (`handoff_create`, or `handoff_send` from the portal), another lists what waits for it (`handoffs_pending`) and takes it (`handoff_claim`, exclusive, never the sender). The sender and claimer are always the authenticated key. A newer request for a project supersedes its pending one; finished requests are deleted after 30 days. As with tasks, the hub carries data only: `modelswitch.py pickup` on the receiving computer decides which folder and which agent. Client side: `client/SETUP.md` sections 8 and 9.

Feedback (hub 1.6.0): the receiving client reports what happened with `handoff_report` (`handoff_reports` table; states `shown`, `declined`, `opened` with the agent and whether it was the app or a terminal, `failed` with the error). Every handoff answer carries `reports` and `progress`; the sender reads them with `handoffs_sent` (RPC, MCP tool, `modelswitch.py sent`) and the portal shows them. `handoffs_pending` adds `my_state`, the caller's own last report: the receiver asks again about a question nobody answered (every `handoffs.remind_minutes`, default 10, up to `handoffs.reminders` more times, default 3) but never after a No, a failure or an open. A pending handoff older than `AI_HANDOFF_DAYS` (default 7) is `expired`: not offered, not claimable. Enrollment records how each agent opens on a client (`agents` sent as `codex:desktop,opencode:terminal`; `computers_list` returns `agents` and `launch`), and `handoff_create` adds a `warning` when the named agent was not reported by the target.

## Skill store
`skills` (latest pointer) and `skill_versions` (files as JSON text, author, changelog) in the same SQLite file; kept out of `blobs` so `gc_blobs` cannot collect them. Read ops (`skill_search`, `skill_get`, `skill_read_file`) are plain ops and MCP tools; `skill_publish` is a device op over RPC and an MCP tool, and in both the author is the authenticated key (the MCP wrapper reads `device_id` from the request scope), never a caller argument. `skill_delete` is admin-only. Any key can publish a new version of any name; every version records its author. Limits: 200 files, 512 KiB per file, 2 MiB per skill.

## Limits
20 MiB per file, 50 MiB per client snapshot, 5,000 files (`AI_MAX_FILE_BYTES`, `AI_MAX_CHECKPOINT_BYTES`, `AI_MAX_BODY_BYTES`; default body 72 MiB, keep nginx `client_max_body_size` at or above it). Git-like versions only: no Git wire protocol, no automatic merging. Native chat history and hidden reasoning are not migrated. Device tokens currently access all projects.

## Tests
They use temporary SQLite data and cover version history, conflicts, competing writers, idempotent retries, token revocation, two-device sync, path containment, staged/resumed large uploads, mid-push edits, an older hub without blob endpoints, 413/401/403/503 handling and orphan-blob cleanup. The real client runs against the real ASGI app over HTTP.
