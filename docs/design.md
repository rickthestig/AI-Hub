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

## Home devices
`homes(project, device)` records which devices own a project. Each checkpoint queues one coalesced `sync` task per home device; `task_create` can also queue a `run` task naming an action. The hub sends only a kind and a name; `aihub.py agent` maps names to commands in the device's own `~/.config/ai-hub/agent.json` and skips anything unconfigured. Device-only operations ignore any caller-supplied `device_id`; `home_set`, `home_unset` and `device_unbind` are admin-only. Setup: `client/SETUP.md` section 6.

## History: summaries, diff, restore, prune
`list_projects` and the `history` list of `get_project` are summaries (one line per project or revision, default 20 revisions; `full_history=true` returns complete notes). `diff_revisions` compares two manifests and can return a unified text diff of one file. `restore_revision` saves an old manifest as a new checkpoint on top of the latest, so nothing is lost and a restore can be undone. `checkpoints_prune` (admin, dry run by default) keeps the newest N revisions and reduces older ones to a row in `pruned` (summary, model, writer, date), deleting their manifests and any blob no remaining checkpoint of any project uses; pruned revisions cannot be opened or restored. `project_archive` only sets a flag in `project_flags`; `project_delete` (admin, id repeated as confirmation) removes a project and its unshared blobs. SQLite reuses the freed pages; the file itself does not shrink without a manual `VACUUM`.

Every checkpoint written through the RPC or MCP endpoints records `auth`, the name of the key that was authenticated, next to the free-text `device` and `model` the client reports. New tables are used instead of new columns on `projects`/`checkpoints`, because those are written with positional INSERTs and an added column would break the previous release after a rollback.

## Health
`/healthz` is unauthenticated and answers exactly `{"ok": true}` while SQLite responds, 503 otherwise (the deploy smoke test compares that body, so do not extend it). `/healthz?full=1` adds version, uptime and a low-disk flag. `hub_status` (any key) returns sizes, counts and warnings; the portal's Status tab shows it with device tasks and handoffs.

## Handoffs between computers
`handoffs(id, project, revision, from_device, to_device, note, agent, status)`: a device asks for a project to be continued elsewhere (`handoff_create`, or `handoff_send` from the portal), another lists what waits for it (`handoffs_pending`) and takes it (`handoff_claim`, exclusive, never the sender). The sender and claimer are always the authenticated key. A newer request for a project supersedes its pending one; finished requests are deleted after 30 days. As with tasks, the hub carries data only: `modelswitch.py pickup` on the receiving computer decides which folder and which agent. Client side: `client/SETUP.md` sections 8 and 9.

## Skill store
`skills` (latest pointer) and `skill_versions` (files as JSON text, author, changelog) in the same SQLite file; kept out of `blobs` so `gc_blobs` cannot collect them. Read ops (`skill_search`, `skill_get`, `skill_read_file`) are plain ops and MCP tools; `skill_publish` is a device op over RPC and an MCP tool, and in both the author is the authenticated key (the MCP wrapper reads `device_id` from the request scope), never a caller argument. `skill_delete` is admin-only. Any key can publish a new version of any name; every version records its author. Limits: 200 files, 512 KiB per file, 2 MiB per skill.

## Limits
20 MiB per file, 50 MiB per client snapshot, 5,000 files (`AI_MAX_FILE_BYTES`, `AI_MAX_CHECKPOINT_BYTES`, `AI_MAX_BODY_BYTES`; default body 72 MiB, keep nginx `client_max_body_size` at or above it). Git-like versions only: no Git wire protocol, no automatic merging. Native chat history and hidden reasoning are not migrated. Device tokens currently access all projects.

## Tests
They use temporary SQLite data and cover version history, conflicts, competing writers, idempotent retries, token revocation, two-device sync, path containment, staged/resumed large uploads, mid-push edits, an older hub without blob endpoints, 413/401/403/503 handling and orphan-blob cleanup. The real client runs against the real ASGI app over HTTP.
