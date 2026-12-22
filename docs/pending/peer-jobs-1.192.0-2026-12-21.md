# Jobs between hubs, hub 1.192.0 - 2026-12-21 (Claude Duet)

What changed: PEER-JOBS (longer-term features, wave 3). hubstore/peer_jobs.py (tables pj_jobs, pj_events, pj_inbound): peer_job_create
(owner, step-up; restricted job key with no grants, files pinned to the current revision, contract, 1 to 72 hours, code shown once);
device ops peer_job_fetch and peer_job_result for the job's own key (refused when ended, revoked, duplicate or off-contract, each refusal an
event); peer_job_revoke explains what was fetched; peer_job_review accepts (optionally publishing a JSON file as a source-hub revision) or
rejects, then revokes the key; partner side peer_job_accept (step-up; fetch over hubstore/peer_hubs.Peer with a new fingerprint, hash check,
own project with only those files) and peer_job_submit. Portal: Work Log, Jobs between hubs.

How it was checked: hub_tests/peer_jobs_cases.py (3, over the real /api/rpc route: the partner's project holds only the approved files; the
job key lists no project, reads no other project file and cannot queue a task; an off-contract result is refused on the partner; one result
taken, a duplicate refused and recorded; review publishes a file as a new revision; an ended job hands nothing over; a revoke after a fetch
names the files that left; a late result is refused; limits and wiring); the full suite.

Open: not tried between two real hubs. Risks: a job's files are sent inline (5 MB cap), not through /api/blob.

Next action: offer a test job from one real hub to another and review its result.
