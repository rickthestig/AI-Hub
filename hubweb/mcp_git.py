"""MCP tools added in hub 1.60.0 (docs/git-link.md): git_link_status and git_propose. The author of a pull request is the calling key (the hub
sets it from the request, never the caller), with the session the caller sends; the access rules are the same as saving (store.authorize:
read-only keys may read the link but not propose, restricted keys only their projects, protected projects only granted keys). Linking a project,
its token and its rules are the owner's, in the portal, so they are not tools; approving a request is the approvals inbox's."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller, _run

async def git_link_status(project_id: str,session: str='',request: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'git_link_status',{'project_id':project_id})
 return await _run(store.git_link_status,project_id,session,who,request)   # 1.245.0: with request it asks the forge
git_link_status.__doc__=store.git_link_status.__doc__
async def git_propose(project_id: str,title: str,edits: list[dict],body: str='',session: str='',update: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'git_propose',{'project_id':project_id})
 return await _run(store.git_propose,project_id,title,edits,body,session,who,update)   # the forge may be slow: off the event loop
git_propose.__doc__=store.git_propose.__doc__
def register(mcp):
 for fn in (git_link_status,git_propose): mcp.tool()(fn)
