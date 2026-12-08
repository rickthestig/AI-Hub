"""MCP tools added in hub 1.93.0 (docs/proposed-changes.md): propose_change, proposals_mine and proposal_withdraw. The proposer is the calling
key (the hub sets it from the request, never the caller), with the session the caller sends; the access rules are the same as saving
(store.authorize: read-only keys may read their proposals but not propose, restricted keys only their projects, protected projects only granted
keys). Whether a project's changes wait for review is the owner's, in the portal; approving is the approvals inbox's."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller as _key, _run

def _caller(ctx):
 who=_key(ctx)
 if not who: raise ValueError('Proposed changes need a client or connector key')
 return who

async def propose_change(project_id: str,base_revision: int,title: str,edits: list[dict],body: str='',session: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'propose_change',{'project_id':project_id})
 return await _run(store.propose_change,project_id,base_revision,title,edits,body,session,who)
propose_change.__doc__=store.propose_change.__doc__
def proposals_mine(project_id: str='',session: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'proposals_mine',{'project_id':project_id} if project_id else {})
 return store.proposals_mine(project_id,session,auth=who)
proposals_mine.__doc__=store.proposals_mine.__doc__
def proposal_withdraw(id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'proposal_withdraw',{})
 return store.proposal_withdraw(id,auth=who)
proposal_withdraw.__doc__=store.proposal_withdraw.__doc__
def register(mcp):
 for fn in (propose_change,proposals_mine,proposal_withdraw): mcp.tool()(fn)
