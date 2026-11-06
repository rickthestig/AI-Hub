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

## Skill store
`skills` (latest pointer) and `skill_versions` (files as JSON text, author, changelog) in the same SQLite file; kept out of `blobs` so `gc_blobs` cannot collect them. Read ops (`skill_search`, `skill_get`, `skill_read_file`) are plain ops and MCP tools; `skill_publish` is a device op over RPC and an MCP tool, and in both the author is the authenticated key (the MCP wrapper reads `device_id` from the request scope), never a caller argument. `skill_delete` is admin-only. Any key can publish a new version of any name; every version records its author. Limits: 200 files, 512 KiB per file, 2 MiB per skill.

## Limits
20 MiB per file, 50 MiB per client snapshot, 5,000 files (`AI_MAX_FILE_BYTES`, `AI_MAX_CHECKPOINT_BYTES`, `AI_MAX_BODY_BYTES`; default body 72 MiB, keep nginx `client_max_body_size` at or above it). Git-like versions only: no Git wire protocol, no automatic merging. Native chat history and hidden reasoning are not migrated. Device tokens currently access all projects.

## Tests
They use temporary SQLite data and cover version history, conflicts, competing writers, idempotent retries, token revocation, two-device sync, path containment, staged/resumed large uploads, mid-push edits, an older hub without blob endpoints, 413/401/403/503 handling and orphan-blob cleanup. The real client runs against the real ASGI app over HTTP.
