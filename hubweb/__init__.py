"""HTTP and MCP pieces of the hub server. server.py builds the app from them and keeps the request core (rpc, Guard, routes).

  bodies       request bodies read with a size limit, the 413 answer
  clients      client programs this hub carries (`aihub.py update`), version notices
  mcp_tools    MCP tools agents call; register(mcp) adds them
  mcp_work     the 1.21 tools: patch_files, upload_part, deploy_status, deploy_log, memory_find, brief_me, and memory_history (1.229) (added by mcp_tools.register)
  operations   what /api/rpc may call: OPS (any key), DEVICE (client keys), ADMIN (portal)
  uploads      raw file upload and download by SHA-256 (/api/blob/{hash})
  archive      ZIP download of one project revision
  maintenance  background backups, retention and alert webhook
  oauth_store  OAuth 2.1 authorization-server state for MCP connectors (clients, codes, grants, refresh rotation)
  oauth_web    its HTTP routes: discovery, registration, sign-in, token endpoint
  oauth_page   the sign-in page and its script/CSS
  login_creds  operator sign-in factors: password + TOTP, passkeys, lockout; admin operations login_*
  portal_login browser sessions for the portal, step-up, the connector registration window
  first_run    first-run setup on hubs with no proxy login: the setup code, then the owner's first sign-in
  setup_web    its HTTP routes (/oauth/setup); setup_page holds the page and its script
  recover      server-side switch for portal sign-in (python -m hubweb.recover)
  oidc         team sign-in's OpenID Connect side (hub 1.44.0): discovery, the code exchange with PKCE, checking the ID token
  sso_web      team sign-in's routes (/oauth/sso-start, /oauth/sso-callback) and the Guard's view of a person's session
  sso_ops      team sign-in's operations: the owner's settings (ADMIN) and a person's own page, /me (PERSON)
  invite_web   the pages of an invite link and of signing in with the passkey made from it (/oauth/invite, /oauth/person, hub 1.332.0); person_keys checks the
               passkeys, invite_ops holds the owner's and the person's operations (docs/invite-links.md)
  break_glass_web  the sealed break-glass page (/oauth/break-glass, hub 1.45.0): signs a browser in as the hub's account when every admin is locked out
  scim_web     SCIM 2.0 provisioning (/scim/v2, hub 1.46.0): the identity provider creates, changes, turns off and groups people (hubstore/scim.py)
  preview_web  the pages of a running preview opened on another device (hub 1.246.0): their headers, a path under the hub or a host of their own, and
               the calls of the computer that runs it; preview_relay holds the requests in memory between the two, preview_ops the operations
"""
