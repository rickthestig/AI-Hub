"""The previews.* calls of a plugin's screen (hub 1.312.0; docs/plugin-api.md, Previews; the browser's side is static/js/plugin-previews.js): which previews
of this project there are, starting one of the project as it is now or of what a board task changed, and opening one for the person who looks.

- Every call needs the permission previews and the project, and runs as the viewer. Starting and stopping are the owners', as in a task's pop-up.
  Opening goes by the rules of hubstore/preview_open.py for that person: its switches stay as they are and nothing here turns one on.
- A plugin learns the title of a preview only when it shows the project itself or work this plugin asked for, and it can start and stop only those.
- previews.open, enter, look and close are for the hub's own page around the screen. A plugin that asks for one is refused there, so the
  address of an opened preview never reaches it. Opening and closing are in the audit trail, with starting and stopping."""
import time
from hubstore.db import connect
from hubstore.formats import _info
from hubstore.plugin_calls import METHODS, _tasks_of
from hubstore.plugin_store import PluginRefused
from hubstore.plugins import _pl_log
from hubstore import preview_open as _pp_open, previews as _pp_run

PP_RUNS=('starting','running')
PP_NONE='No computer may run previews yet. On a computer with Docker, run: python aihub.py deploys docker on. Then press Rescan in Settings, Deploy targets'
PP_MEMBERS="Opening previews is off for this project. An owner turns it on in Settings, Projects, Open previews on other devices"
PP_OFF='Previews cannot be opened on this hub yet. An owner turns that on in Settings, Projects, Open previews on other devices'

def _pp_need(x): x.in_project(); x.need('previews','show previews')
def _pp_why(c,project): return {'':'','off':PP_OFF,'project':PP_MEMBERS}[_pp_open._allowed(c,project)]
def _pp_own(c,x,task):
 """Whether this plugin asked for the board task, or for the item it belongs to."""
 return bool(c.execute('SELECT 1 FROM plugin_asks a JOIN board_tasks t ON t.id=? WHERE a.plugin=? AND a.project=? AND t.project=? AND a.task IN (t.id,t.product)',(task,x.id,x.project,x.project)).fetchone())
def _pp_row(c,x,id):
 r=c.execute('SELECT * FROM board_previews WHERE id=? AND project=?',(id,x.project)).fetchone() if isinstance(id,str) else None
 if not r or not _pp_open._sees(c,x.who['user'],x.project): raise PluginRefused('not_found','There is no such preview in this project')
 return dict(r)
def _pp_words(state,why,services,computer,last=None):
 """What stands in the way of showing it, in words; '' when nothing does."""
 name=computer['name']
 if state not in PP_RUNS: return 'It is not running any more'+(': '+why[0].lower()+why[1:] if why else '')
 if last and last['status'] in ('failed','skipped'): return f"It did not start on {name}: "+(last['result'].strip()[-400:] or 'the computer gave no reason')
 if state=='starting' and not services: return f'It is starting on {name}. This can take a few minutes'
 if not services: return 'It runs, but the app offers no page to open: its compose file publishes no port'
 if computer['ready']: return ''
 return {'old':f"{name} needs a newer AI Hub client to pass previews on. Update it with Update all computers",
  'switch':f"{name} does not pass previews on yet. Its owner allows it there with: python aihub.py deploys previews on. It takes up to half a minute after that",
  'gone':'The computer that ran it is no longer connected to the hub'}.get(computer['why'],f"{name} does not answer. It may be off, asleep or offline")
def _pp_view(c,x,r):
 v=_pp_run._row_view(c,r); own=not r['task'] or _pp_own(c,x,r['task']); places=[s for s,_ in _pp_open._places(v)]; now=time.time(); pc=_pp_open._computer(c,r['device'],now)
 last=v['last']
 if last and not (own and x.who['owner']): last=dict(last,result='an owner of this hub can see why in its task or in Settings, Deploy targets')   # what the computer printed can hold paths and values of it
 words=_pp_words(r['state'],r['why'],places,pc,last)
 rev=r['candidate'][4:]
 return dict(id=r['id'],task=r['task'] if own else '',title=v['title'] if own else 'Work of a board task',own=own,state=r['state'],words=words,ready=not words,computer=pc['name'],left_seconds=v['left_seconds'],services=places,
  revision=int(rev) if not r['task'] and rev.isdigit() else None)

def _pp_list(x):
 _pp_need(x); _pp_open.po_fresh(); now=time.time()
 with connect() as c:
  why=_pp_why(c,x.project); rev=c.execute('SELECT revision FROM projects WHERE id=?',(x.project,)).fetchone()[0]
  if why or not _pp_open._sees(c,x.who['user'],x.project): return dict(on=False,why=why or PP_MEMBERS,can_start=False,start_why=why,computers=[],previews=[],revision=rev)
  computers=[]; start=''
  if x.who['owner']:
   from hubstore.deploy_targets import _report
   for r in c.execute('SELECT t.id,t.label,t.info FROM deploy_found d JOIN tokens t ON t.id=d.device ORDER BY d.observed DESC').fetchall():
    rep=_report(c,r['id'],now)
    if rep and rep.get('allowed') and not rep['stale'] and not rep.get('hidden'): computers.append(dict(id=r['id'],name=_info(r['info']).get('hostname') or r['label']))
   from hubstore.lookups import _manifest
   man=_manifest(c,x.project,rev)
   start=PP_NONE if not computers else '' if any(f in man for f in _pp_run.PV_COMPOSE) else _pp_run.PV_NO_COMPOSE
  else: start='Only the owners of this hub start a preview. Ask one of them to start it'
  rows=[_pp_view(c,x,r) for r in c.execute("SELECT * FROM board_previews WHERE project=? AND candidate NOT LIKE 'tst:%' AND state IN ('starting','running') AND expires>? ORDER BY created DESC LIMIT 30",(x.project,now)).fetchall()]
 return dict(on=bool(computers or rows or not x.who['owner']),why='' if computers or rows or not x.who['owner'] else PP_NONE,can_start=not start,start_why=start,computers=computers,previews=rows,revision=rev)
def _pp_may_start(x):
 _pp_need(x)
 if not x.who['owner']: raise PluginRefused('refused','Only the owners of this hub start and stop previews')
 with connect() as c: why=_pp_why(c,x.project)
 if why: raise PluginRefused('refused',why)
def _pp_started(x,got):
 with connect() as c: _pl_log(c,x.id,'started a preview',got['title'],x.who['name'])
 return dict(id=got['id'],title=got['title'])
def _pp_start(x,hours=_pp_run.PV_DEFAULT_HOURS,computer='',revision=None):
 _pp_may_start(x); return _pp_started(x,_pp_run.project_preview_start(x.project,hours,computer,x.who['name'],revision))
def _pp_start_task(x,task,hours=_pp_run.PV_DEFAULT_HOURS,computer=''):
 _pp_may_start(x)
 with connect() as c:
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(task,)).fetchone() if isinstance(task,str) and _pp_own(c,x,task) else None
  if not t: raise PluginRefused('not_found','The plugin asked for no such work here')
  parts=[k for k in _tasks_of(c,t) if k['handoff'] and k['status']!='cancelled']; live=[k for k in parts if k['status']!='done']
 if parts and not live: raise PluginRefused('refused','This work is finished, so it has no preview of its own any more. Start a preview of the project to see it, once its change is in the project')
 if not live: raise PluginRefused('refused','There is nothing to show yet: the work has not handed anything back')
 return _pp_started(x,_pp_run.board_preview_start(max(live,key=lambda k:k['updated'])['id'],hours,computer,x.who['name']))
def _pp_stop(x,id):
 _pp_need(x)
 if not x.who['owner']: raise PluginRefused('refused','Only the owners of this hub start and stop previews')
 with connect() as c:
  r=_pp_row(c,x,id)
  if r['task'] and not _pp_own(c,x,r['task']): raise PluginRefused('refused','This preview belongs to other work. Stop it from its task on the board')
 return dict(id=id,state=_pp_run.board_preview_stop(id)['state'])

# ---- for the hub's page around the screen ----------------------------------------------------------------------------------------------------------------
def _pp_page(x,id,page=None):
 """What the hub's page shows of one preview, and this person's opening of it."""
 from hubweb import preview_ops   # hubweb imports store; here, not at the top
 page=page or preview_ops._page(x.who['user'],id); o=page['opening']
 with connect() as c: v=_pp_view(c,x,_pp_row(c,x,id)); why=_pp_why(c,x.project)
 if page['computer']['ready'] and v['services'] and v['state'] in PP_RUNS: v.update(words='',ready=True)   # the line to the computer was heard of just now
 if why: v.update(words=why,ready=False)
 return dict(v,boot=page['boot'],address=page['address'],opening=dict(id=o['id'],outside=o['outside'],service=o['service'],live=o['live'],left_seconds=o['left_seconds']) if o else None,ended=(page['last'] or {}).get('why','') if not o else '')
def _pp_look(x,id):
 _pp_need(x)
 with connect() as c: _pp_row(c,x,id)
 return _pp_page(x,id)
def _pp_opened(x,id,hours=_pp_open.PO_DEFAULT,service='',outside=None):
 """Open it for this person. One they have open already, on a phone say, keeps its time, its part and whether it may load from other sites."""
 from hubweb import preview_ops
 was=_pp_look(x,id)['opening']
 if outside is not None and type(outside) is not bool: raise PluginRefused('bad','outside is true or false')
 page=preview_ops._open(x.who['user'],id,0 if was else hours,service or (was or {}).get('service',''),(was or {}).get('outside',False) if outside is None else outside)
 return dict(_pp_page(x,id,page),fresh=not was)
def _pp_enter(x,id):
 """A new address under the hub's own, for the frame beside the screen. This way in works also where previews have a host name of their own: only there
 can the page around it hear what is clicked."""
 from hubweb import preview_relay as relay
 o=_pp_look(x,id)['opening']
 if not o: raise PluginRefused('closed','This preview is closed. Open it again')
 word=relay.page_address(o['id']); return dict(url=f'{relay.PREFIX}{relay.AT}{word}/',boot=relay.BOOT,address=relay._number(word))
def _pp_close(x,id):
 from hubweb import preview_ops
 o=_pp_look(x,id)['opening']
 if o: preview_ops._close(x.who['user'],o['id'],False)
 return dict(closed=bool(o))
METHODS.update({'previews.list':_pp_list,'previews.start':_pp_start,'previews.start_task':_pp_start_task,'previews.stop':_pp_stop,
 'previews.look':_pp_look,'previews.open':_pp_opened,'previews.enter':_pp_enter,'previews.close':_pp_close})
