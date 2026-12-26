"""The operations of plugins with screens (hub 1.310.0; hubstore/plugin_calls.py, docs/plugin-api.md).

ADMIN: the portal's, for the hub's own account and co-owners (server.py passes _actor, never the caller). PERSON: the same for a person of a team hub
on their own page (me_…), with the portal key of their session, which the hub fills in. Neither takes a word of the plugin for who asks or for which
project: the hub's page names both (static/js/plugin-host.js), and plugin_calls checks them each time. No computer's key and no app may call these;
agents have hubweb/mcp_plugins.py. The audit trail keeps what a screen changed, named by the plugin and the call, never its words."""
from hubstore import plugin_calls as pc

def plugin_screens(project_id: str='',_actor=None):
 """Admin (portal): the plugin screens you may open in a project, or with project_id '' the hub's own."""
 return pc.pc_screens(pc.pc_portal(_actor),project_id)
def plugin_open(id: str,screen: str,project_id: str='',_actor=None):
 """Admin (portal): the address of a plugin's screen, for the locked frame that shows it."""
 return pc.pc_open(pc.pc_portal(_actor),id,screen,project_id)
def plugin_call(id: str,method: str,args: dict | None=None,project_id: str='',_actor=None):
 """Admin (portal): one call of a plugin's screen, passed on by the hub's page around it (docs/plugin-api.md)."""
 return pc.pc_call(pc.pc_portal(_actor),id,method,args,project_id)
def me_plugin_screens(device_id: str,project_id: str=''):
 """The plugin screens you may open in a project of yours, or with project_id '' the hub's own."""
 return pc.pc_screens(pc.pc_person(device_id),project_id)
def me_plugin_open(device_id: str,id: str,screen: str,project_id: str=''):
 """The address of a plugin's screen, for the locked frame that shows it."""
 return pc.pc_open(pc.pc_person(device_id),id,screen,project_id)
def me_plugin_call(device_id: str,id: str,method: str,args: dict | None=None,project_id: str=''):
 """One call of a plugin's screen, with your own rights."""
 return pc.pc_call(pc.pc_person(device_id),id,method,args,project_id)
ADMIN={f.__name__:f for f in (plugin_screens,plugin_open,plugin_call)}
UNAUDITED=('plugin_screens','plugin_open','plugin_call')   # of the older portal log, and reads of the trail unless changes() says otherwise
PERSON={f.__name__:f for f in (me_plugin_screens,me_plugin_open,me_plugin_call)}
PERSON_READS={'me_plugin_screens','me_plugin_open','me_plugin_call'}   # a viewer may use a screen; each call that changes something asks for the right of its own
CALLS=('plugin_call','me_plugin_call')
def changes(op,args): return op in CALLS and isinstance(args,dict) and isinstance(args.get('method'),str) and args['method'] in pc.PC_WRITES
def said(op,args,result):
 """(arguments, result) as the audit trail keeps a call: which plugin, which call, which files or how many items; never what they hold."""
 if op not in CALLS or not isinstance(args,dict): return args,result
 inner=args.get('args') if isinstance(args.get('args'),dict) else {}
 out={k:args[k] for k in ('project_id','id','method') if isinstance(args.get(k),str)}
 if isinstance(inner.get('files'),list): out['paths']=[str(f.get('path') or f.get('name') or '')[:200] for f in inner['files'] if isinstance(f,dict)]
 if isinstance(inner.get('collection'),str): out['collection']=inner['collection'][:30]
 n=len(inner['items']) if isinstance(inner.get('items'),list) else len(inner['ids']) if isinstance(inner.get('ids'),list) else 0
 if n: out['count']=n
 if isinstance(result,dict):
  if isinstance(result.get('refused'),dict): result=dict(state='refused: '+str(result['refused'].get('code'))[:20])
  elif 'ok' in result: result=result['ok'] if isinstance(result['ok'],dict) else {}
 return out,result
