# Jobs between hubs (hub 1.192.0)

Board, Work Log, Jobs between hubs lets one hub hand a partner hub a single, time-limited job, such as running a test suite, without sharing
the project. It builds on sharing a project with another hub (docs/peer-hubs.md) but shares far less.

## Offering a job (the source hub)

The owner picks a project and names:

- the approved files: paths of the project's current revision, at most 200 files and 5 MB, and nothing else;
- the instructions;
- the output contract: the result fields expected (such as passed, failures, summary) and a size limit (256 bytes to 64 KB, 16 KB by
  default);
- how long the job may run: 1 to 72 hours.

Offering needs a fresh sign-in. The hub makes a key for the job alone: restricted, granted no project, unable to publish. With it the partner
can only fetch this job (the instructions, the contract and the approved files as they were when it was offered) and send one result. It
cannot list projects, read any other file, save or deploy. The job code that carries the key is shown once; pass it only to the partner.

Every fetch is recorded with its files, hashes and time. **Revoke** ends the key at once and says what had already been fetched and when; a
revoke cannot pull back what the partner already has, and the answer says so.

A result is checked against the contract and taken once. A late result (after the job ended), one after a revoke, a second result or one
with fields the contract does not name is refused with the reason, and the refusal is recorded on the job.

The source hub stays responsible: a result waits for the owner to **Accept** or **Reject** it. Accepting can publish it into the project as
one JSON file, saved as a new revision by this hub, never by the partner. Once reviewed, the job's key is revoked, with any key made to replace it.

## Taking a job (the partner hub)

Paste the job code and press Take the job (fresh sign-in). The hub fetches the job once, checks every file's SHA-256 and keeps the approved
files in a new project of its own made for the job, so its agents work only on those. Send result posts the one result (checked against the
contract here first). When its answer was lost on the way, send the same result again: the source hub knows it. The other hub's address is checked as for a shared project: https only, no private network unless allowed.

## Operations

Source: `peer_job_create(project_id, partner, files, instructions, contract, hours)`, `peer_job_revoke(id)`,
`peer_job_review(id, accept, note, publish_path)`, `peer_jobs_list(project_id)`; the job key's own calls `peer_job_fetch(job_id)` and
`peer_job_result(job_id, result, nonce)`. Partner: `peer_job_accept(code, allow_local)`, `peer_job_submit(id, result)`, `peer_jobs_inbound()`.
