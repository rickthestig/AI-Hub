"""MCP tools added in hub 1.61.0 (docs/agent-board.md): board_add, board_list, board_task_get and usage_left_report (and usage_limit_hit, hub 1.81.0:
the agent that takes over after one ran out of usage tells the hub; project_tools_get, hub 1.87.0: the tools a project's board work may use). The calling key is the hub's
(never the caller's); the access rules are the board's (store.authorize: board_add counts as handing work out, so the guardrails, a read-only key,
a restricted key's projects, a protected project and a connected app's sending setting apply; on a hub for more than one person the board's own
add_by rule too). The roster, settings, controller and the owner's yes are the portal's, so they are not tools; the hub hands board tasks to
agents as ordinary quick tasks, which they answer with handoff_reply or their AI Hub client."""
from mcp.server.fastmcp import Context, Image

import store
from hubweb.mcp_tools import _caller as _key

def _caller(ctx):
 who=_key(ctx)
 if not who: raise ValueError('The board needs a key or the portal')
 return who

def board_add(title: str,detail: str='',project_id: str='',size: str='small',priority: int=2,depends: list[str] | None=None,kind: str='item',
 ask: bool | None=None,tools: list[dict] | None=None,repeating: str='',use_tools: bool | None=None,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'board_add',{'project_id':project_id})
 return store.board_add(who,title,detail,project_id,size,priority,depends,kind,ask,tools,repeating,use_tools)
board_add.__doc__=store.board_add.__doc__
def board_list(project_id: str='',done: int=20,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'board_list',{'project_id':project_id})
 return store.board_list(who,project_id,done)
board_list.__doc__=store.board_list.__doc__
def board_completed(view: str='all',project_id: str='',job: str='',query: str='',offset: int=0,limit: int=30,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'board_completed',{'project_id':'' if project_id==store.NO_PROJECT else project_id})
 return store.board_completed(who,view,project_id,job,query,offset,limit)
board_completed.__doc__=store.board_completed.__doc__
def board_task_get(id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'board_task_get',{})
 return store.board_task_get(who,id)
board_task_get.__doc__=store.board_task_get.__doc__
def usage_left_report(meters: dict,agent: str='claude',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'usage_left_report',{})
 return store.usage_left_report(who,agent,meters)
usage_left_report.__doc__=store.usage_left_report.__doc__
def usage_limit_hit(agent: str,resets_at: float=0,meters: dict | None=None,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'usage_limit_hit',{})
 return store.usage_limit_hit(who,agent,resets_at,meters)
usage_limit_hit.__doc__=store.usage_limit_hit.__doc__
def project_tools_get(project_id: str='',ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'project_tools_get',{'project_id':project_id})
 return store.project_tools_get(who,project_id)
project_tools_get.__doc__=store.project_tools_get.__doc__
def project_deps_get(project_id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'project_deps_get',{'project_id':project_id})
 return store.project_deps_get(who,project_id)
project_deps_get.__doc__=store.project_deps_get.__doc__
def project_secrets_get(project_id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'project_secrets_get',{'project_id':project_id})
 return store.project_secrets_get(who,project_id)
project_secrets_get.__doc__=store.project_secrets_get.__doc__
def board_shot_get(task: str,name: str,ctx: Context=None):
 """One screenshot a board worker took of a page it changed (hub 1.121.0), for the reviewer: task is the board task's id (bt_...), name one of
 the names its review lists, such as before-home.png or after-home.png (for an item's review, drop the task-<n>- in front and use that task's
 id). Answers the picture itself."""
 who=_caller(ctx); store.authorize(who,'board_shot_get',{})
 shot=store.board_shot_read(who,task,name)
 import base64
 return Image(data=base64.b64decode(shot['data']),format=shot['mime'].split('/')[1])
def work_log_task(id: str,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'work_log_task',{})
 return store.work_log_task(who,id)
work_log_task.__doc__=store.work_log_task.__doc__
def work_log_search(filters: dict | None=None,offset: int=0,limit: int=50,ctx: Context=None):
 who=_caller(ctx); store.authorize(who,'work_log_search',{'project_id':(filters or {}).get('project_id','') if isinstance(filters,dict) else ''})
 return store.work_log_search(who,filters,offset,limit)
work_log_search.__doc__=store.work_log_search.__doc__
def register(mcp):
 for fn in (board_add,board_list,board_completed,board_task_get,usage_left_report,usage_limit_hit,project_tools_get,project_deps_get,project_secrets_get,board_shot_get,
            work_log_task,work_log_search): mcp.tool()(fn)   # 1.155.0: the Work Log (hubstore/work_log.py)
