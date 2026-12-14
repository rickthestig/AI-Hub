# Docker claim review - 2026-12-13 (Codex)

Three OpenCode GLM 5.3 reviews informed the fixes. Require explicit Docker claims before replies, handle null policies and retry pending background tasks within reminder limits after helper exit. Added regression coverage and a disconnect scenario to the roadmap.

Local revision 501 copy with fixes passed 52 focused tests with the real Docker test skipped. Running server tests after store tests exposed shared waiting fixtures. Server tests passed first. The local Linux engine pipe is unavailable.

Next verify a real Docker task and design durable leases with attempt identifiers before enabling reassignment. A lost response after a committed claim still needs recovery.
