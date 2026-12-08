"""MCP tools added in hub 1.96.0 (docs/clashes.md): clashes_mine and clash_withdraw. A save with merge=true refused because someone else changed
the same lines is kept for a person to settle on the clash screen (hubstore/clashes.py); these let the agent that made it see what became of it
and take it back. The caller is the calling key (the hub sets it from the request, never the caller); read-only keys may read but not withdraw."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller as _key

def _caller(ctx):
 who=_key(ctx)
 if not who: raise ValueError('Kept clashes need a client or connector key')
 return who
def clashes_mine(project_id: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'clashes_mine',{'project_id':project_id} if project_id else {})
 return store.clashes_mine(project_id,auth=who)
clashes_mine.__doc__=store.clashes_mine.__doc__
def clash_withdraw(id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'clash_withdraw',{})
 return store.clash_withdraw(id,auth=who)
clash_withdraw.__doc__=store.clash_withdraw.__doc__
def register(mcp):
 for fn in (clashes_mine,clash_withdraw): mcp.tool()(fn)
