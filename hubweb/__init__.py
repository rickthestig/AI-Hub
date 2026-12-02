"""HTTP and MCP pieces of the hub server. server.py builds the app from them and keeps the request core (rpc, Guard, routes).

  bodies       request bodies read with a size limit, the 413 answer
  clients      client programs this hub carries (`aihub.py update`), version notices
  mcp_tools    MCP tools agents call; register(mcp) adds them
  mcp_work     the 1.21 tools: patch_files, upload_part, deploy_status, deploy_log, memory_find, brief_me (added by mcp_tools.register)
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
"""
