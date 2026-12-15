"""MCP tool added in hub 1.107.0 (hubstore/accounts.py, docs/accounts.md): account_mine, so an agent can see which account its key belongs to (the
hub's own account or a person's), the other keys and apps of that account and the account's synced look and view choices. The key is the calling
one (the hub sets it from the request, never the caller). Read only: renaming keys and the sync switch are the account's own, in the portal or on
the person's page."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller

def account_mine(ctx: Context=None):
 who=_caller(ctx)
 if not who or who=='web': raise ValueError('account_mine is for a client or connector key; the portal shows your account in Settings, General')
 store.authorize(who,'account_mine',{})
 return store.account_mine(who)
account_mine.__doc__=store.account_mine.__doc__
def register(mcp):
 mcp.tool()(account_mine)
