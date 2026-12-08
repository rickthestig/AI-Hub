# Unproven paths check - 2026-12-02 (Claude Duet, for Erek)

## Earlier save (client aihub-1.17.2), checked in the cloud

- Unattended Codex: the built-in form is `codex exec --sandbox workspace-write --skip-git-repo-check PROMPT` (current Codex refuses
  `--full-auto`, and pickup folders are not git repositories). A switch.json agents.codex.headless override still wins.
- aihub.TRANSIENT_CODES includes Cloudflare's 520-524, so one 524 on a part of a large push costs a retry, not the push.

## Live check on Erek's computers (same day)

Passed: unattended Claude and Codex runs on funnypc; overflow funnypc -> eg-server in about 40 s; a 1100 MiB upload from CRINGEUS in under
a minute. Not checked: the alert webhook (needs AI_ALERT_WEBHOOK on eg-server). Downloads ran at about 9 MiB per minute (not looked into).

## Client aihub-1.18.1: the four problems the live check found

1. `aihub.py update` restarts aihub-agent.service, and systemd stopped every helper in its cgroup with it: a pickup or unattended run in
   progress died. receiver.scope_prefix: when /proc/self/cgroup shows this receiver inside an aihub*.service and `systemd-run --user
   --scope` works (tried once with `true`, kept in aihub.SCOPE_PREFIX), receiver_spawn starts helpers through `systemd-run --user --scope
   --collect --quiet --`, outside the service's cgroup. Elsewhere the argv is unchanged.
2. A cut download started over (the 229 MiB pull). The hub's blob GET (hubweb/uploads.py) answers `Range: bytes=N-` with 206 and the rest
   (hubstore/blobs.iter_blob(start=) skips whole parts by length and seeks in the next), 416 with `bytes */size` when N is past the end, and
   the whole file for any other range form. Accept-Ranges: bytes. aihub._download writes to a part file and resumes it with a Range;
   pull and sync keep parts in .aihub/partial/<sha256> (named by hash, so a part is always a prefix of the right file) until every
   download finished. A part that fails the hash check after resuming is dropped and the download retried from the start.
3. Two clients on one computer collided on a handoff ("Another sync is running" shown as a failure). Lock raises aihub.SyncBusy (a
   RuntimeError with .path). receive_handoff catches it by class name (modelswitch imports its own copy of aihub), waits while the lock's
   process lives (receiver.wait_for_folder, every BUSY_POLL=15 s, at most BUSY_LIMIT=6 h, then a failure), retries the pickup, and stops
   quietly when the handoff no longer waits here. A handoff_claim refused with "no longer waiting for this computer" is logged, not
   reported as failed (that would overwrite the other client's report).
4. The unattended prompt now says AI Hub saves the folder when the agent stops, so the agent must not push, sync or upload it itself.

## Client aihub-1.18.2: a download that just stops

funnypc's old pull of the 1100 MiB file ran 2 h 51 min (11:10 to 14:02 local) and ended "Download checksum mismatch": the answer stopped
early without an error (likely a hub restart for a deploy; urllib returns EOF on a short Content-Length body instead of raising), and
1.18.1 would have treated that the same way (part dropped, RuntimeError). Now aihub._download compares the part's size with the full size
the hub gave (Content-Length on 200, the /total of Content-Range on 206); a short file raises TransientError and keeps the part. New
aihub._fetch_blob (used by projects.fetch_file) runs _retrying again whenever a round of tries made the part longer, so a download that
takes hours survives any number of cuts and gives up only when a round brings nothing; the part stays for the next pull either way.

Tests: client/tests/test_unproven_fixes.py, test_unattended.py (prompt), hub_tests/storage_cases.py BlobRangeTests,
hub_tests/store_cases.py (fake fetch_file takes the part). Computers need `aihub.py update` (CRINGEUS's receiver was still 1.14.2).

Still open: the Stop hook's task-notification prompt issue; overflow at the receiving computer is not unattended for a project new there;
download speed; the webhook live test.

Merge: AI_CONTEXT.md (client version 1.18.2; the "Not yet confirmed in real use" item: three of four paths passed live, webhook pending)
and docs/design.md (unattended section: Codex form; receiver helpers in their own systemd scope; resumable downloads).
