# Recover interrupted board work - 2026-12-13 (Codex)

Added optional persistent leases, worker heartbeats, atomic retirement of pending offers and bounded reassignment. Stale automatic saves and replies are refused. A committed automatic patch without confirmation goes to Needs you. Local worker and board test work was delegated, with GLM 5.3 reviewing replay risk.

Verified on a separate revision 502 copy. 45 focused tests passed with one engine skip, plus 286 layout checks. The full 1509 Hub and 375 client runs reproduced the prior failure lists. Explicit Docker smoke failed at engine access before container creation.

Next validate on two trusted receivers with a repeatable task. Recovery is disabled by default. Host commands may continue independently. Add capability-aware placement and checkpoint transfer before relying on unattended recovery.
