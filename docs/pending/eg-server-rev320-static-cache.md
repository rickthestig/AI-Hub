# Deploy revision 320 and enable SWAG static caching - 2026-12-04 (Codex)

AI Hub reported revision 320 live on eg-server. The production container had the new bundle handler and returned HTTP 200 with `{"ok":true}` from `/healthz`.

Applied the promoted template's `/ai/static/` route to live SWAG so the backend sets static cache headers. The portal's existing sign-in configuration, CSP `object-src 'none'`, `Referrer-Policy: no-referrer`, and client Authorization forwarding on the OAuth token endpoint were preserved. The private rollback copy is in the SWAG config directory. The config outside the inserted block matches that copy. `docker exec swag nginx -t` passed before reload, and reload succeeded.

The authenticated direct application check returned HTTP 200 for `/static/bundle-core.js?v=058ef3eeee3c` with `Cache-Control: public, max-age=31536000, immutable` and `Content-Encoding: gzip`. The body decompressed to the expected versioned JavaScript. The live SWAG listener and public URL both returned `Cache-Control: no-store` on unauthenticated `/ai/` and `/ai/api/rpc` responses. Their bundle requests returned HTTP 401, and the SWAG static response omitted the proxy's `no-store` header.

End-to-end bundle header verification is blocked on a signed-in portal session. At the next sign-in, request `/ai/static/bundle-core.js?v=058ef3eeee3c` with gzip accepted and confirm HTTP 200 with immutable caching and gzip through SWAG. Use the current bundle version from the page if it has changed.
