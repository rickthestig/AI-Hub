"""MCP tool added in hub 1.42.0 (hubstore/guardrails.py): guardrails_mine, so an agent can see what its key may do, how fast, and whether the
hub's owner stopped every agent. The key is the calling one (the hub sets it from the request, never the caller). Changing guardrails is the
owner's, in the portal, so it is not a tool."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller

def guardrails_mine(ctx: Context=None):
 who=_caller(ctx)
 if not who or who=='web': raise ValueError('guardrails_mine is for a client or connector key; the portal is never limited')
 store.authorize(who,'guardrails_mine',{})
 return store.guardrails_mine(who)
guardrails_mine.__doc__=store.guardrails_mine.__doc__
def register(mcp):
 mcp.tool()(guardrails_mine)
