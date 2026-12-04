"""MCP tools added in hub 1.31.0 (docs/design-teamwork.md, subtask 3): scratchpad_post, scratchpad_read and check_interference. The author is
the calling key (the hub sets it from the request, never the caller), with the session and agent the caller sends; the access rules are the same
as saving (store.authorize: read-only keys may read the scratchpad and check a change but not post, restricted keys only their projects,
protected projects only granted keys). Closing someone else's intent is the owner's, in the portal (scratchpad_close), so it is not a tool."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller

def scratchpad_post(project_id: str,kind: str,text: str,paths: list | None=None,base_revision: int | None=None,reply_to: str='',minutes: float | None=None,close_on_save: bool=True,session: str='',agent: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'scratchpad_post',{'project_id':project_id})
 return store.scratchpad_post(project_id,kind,text,paths,base_revision,reply_to,minutes,close_on_save,session,agent,auth=who)
scratchpad_post.__doc__=store.scratchpad_post.__doc__
def scratchpad_read(project_id: str,since: str | float | None=None,open_only: bool=False,limit: int=50,session: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'scratchpad_read',{'project_id':project_id})
 return store.scratchpad_read(project_id,since,open_only,limit,session,auth=who)
scratchpad_read.__doc__=store.scratchpad_read.__doc__
def check_interference(project_id: str,base_revision: int,paths: list | None=None,edits: list[dict] | None=None,session: str='',agent: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'check_interference',{'project_id':project_id,'edits':edits})   # hash edits: only files this key may read
 return store.check_interference(project_id,base_revision,paths,edits,session,agent,auth=who)
check_interference.__doc__=store.check_interference.__doc__
def register(mcp):
 for fn in (scratchpad_post,scratchpad_read,check_interference): mcp.tool()(fn)
