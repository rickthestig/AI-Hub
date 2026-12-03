"""MCP tools added in hub 1.30.0 (docs/design-teamwork.md, subtask 2): lock_files, unlock_files and locks_list. The holder is the calling key
(the hub sets it from the request, never the caller), with the session and agent the caller sends; the access rules are the same as saving
(store.authorize: read-only keys may only list, restricted keys only their projects, protected projects only granted keys). Breaking someone
else's lock is the owner's, in the portal (lock_break), so it is not a tool."""
import anyio
from mcp.server.fastmcp import Context

import store
from hubstore import locks as _locks
from hubweb.mcp_tools import _caller, _run

async def lock_files(project_id: str,locks: list[dict],minutes: float | None=None,session: str='',agent: str='',wait_seconds: float=0,ctx: Context=None):
 # Async, like deploy_status: a sync tool would hold the server's event loop for the whole wait. Each try runs in a worker thread.
 who=_caller(ctx); await _run(store.authorize,who,'lock_files',{'project_id':project_id})
 if isinstance(wait_seconds,bool) or not isinstance(wait_seconds,(int,float)): raise ValueError('wait_seconds must be a number')
 deadline=anyio.current_time()+max(0.0,min(float(wait_seconds),_locks.WAIT_MAX))
 while True:
  got=await _run(store.lock_files,project_id,locks,minutes,session,agent,0,who)
  if got['ok'] or anyio.current_time()+_locks.WAIT_STEP>deadline: return got
  await anyio.sleep(_locks.WAIT_STEP)
lock_files.__doc__=store.lock_files.__doc__
def unlock_files(project_id: str,lock_ids: list[str] | None=None,paths: list[str] | None=None,session: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'unlock_files',{'project_id':project_id})
 return store.unlock_files(project_id,lock_ids,paths,session,auth=who)
unlock_files.__doc__=store.unlock_files.__doc__
def locks_list(project_id: str,include_ended: bool=False,session: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'locks_list',{'project_id':project_id})
 return store.locks_list(project_id,include_ended,session,auth=who)
locks_list.__doc__=store.locks_list.__doc__
def register(mcp):
 for fn in (lock_files,unlock_files,locks_list): mcp.tool()(fn)
