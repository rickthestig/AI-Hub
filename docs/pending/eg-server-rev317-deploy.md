# Deploy revision 317 on eg-server - 2026-12-04 (Codex)

Installed the four reviewed Compose changes and updated the pinned deploy gate from the revision 317 home checkout. Staging and production both use 2 GiB RAM, four CPUs, 256 PIDs and a 512 MiB /tmp. The gate built the candidate, staged it on an isolated copy of the production database, then promoted revision 317. This deployment includes the zero-copy multipart staging migration and SQLite cache settings, plus the audit fixes from revisions 314 through 316.

Applied the portal CSP, frame and referrer headers and the exact OAuth token location from the template to live SWAG. The token location forwards the incoming Authorization header. Existing portal authentication and the web token were preserved.

Verified the 967-test suite (four skips), 15 deployment regression tests, the Chromium layout check, and staging smoke checks. The running image matched the deployed record, Docker reported healthy with the requested limits, and the direct /healthz returned HTTP 200. SWAG passed nginx -t and reloaded. The live listener returned the expected portal headers and a JSON invalid_client response with Cache-Control: no-store for an OAuth request without credentials.

The requested deployment is complete. A credentialed OAuth token exchange remains to be checked during the next connector sign-in. The owner operational items in AI_CONTEXT.md remain open.
