"""MCP tools added in hub 1.32.0 (docs/design-teamwork.md, subtask 4): project_members, project_member_set and lock_break, for other people's
keys on a multi-user hub. The caller is the calling key (the hub sets it from the request, never the caller). project_members is readable by
any key that may read the project; project_member_set and lock_break are a project maintainer's (lock_break only when the owner chose "project
maintainers too"); the owner manages people, members and locks in the portal. The access rules of store.authorize apply first, as for saving."""
from mcp.server.fastmcp import Context

import store
from hubweb.mcp_tools import _caller

def project_members(project_id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'project_members',{'project_id':project_id})
 return store.project_members(project_id,auth=who)
project_members.__doc__=store.project_members.__doc__
def project_member_set(project_id: str,user: str,role: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'project_member_set',{'project_id':project_id})
 return store.project_member_set(project_id,user,role,auth=who)
project_member_set.__doc__=store.project_member_set.__doc__
def lock_break(project_id: str,lock_id: str,reason: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'lock_break',{'project_id':project_id})
 return store.lock_break(project_id,lock_id,reason,auth=who)
lock_break.__doc__=store.lock_break.__doc__
def register(mcp):
 for fn in (project_members,project_member_set,lock_break): mcp.tool()(fn)
