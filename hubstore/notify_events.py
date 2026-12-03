"""The words of each alert, from names and states only: never a prompt, a reply, a note, a log line or a key. The code that saw the
event calls these once its change is made; each does nothing unless some destination wants that event, and none of them ever raises."""
import time
from hubstore.db import connect
from hubstore.lookups import _label
from hubstore.notify import notify_wanted
from hubstore.notify_send import notify_event

NT_ASK_QUIET=60   # one "waiting for you" alert per agent session in this many seconds
_NT_ASKED={}
def _nt_project(c,project_id):
 r=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()
 return r[0] if r else project_id
def alert_handoff(handoff_id,device_id,state):
 """A computer reported a handoff done or failed (hubstore/handoffs.py)."""
 if state not in ('done','failed') or not notify_wanted('handoffs'): return
 try:
  with connect() as c:
   r=c.execute('SELECT project FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
   if not r: return
   name,computer=_nt_project(c,r['project']),_label(c,device_id)
  notify_event('handoffs',f'Handoff {state}: {name}',f'{computer} reported the handoff of {name} {state}.')
 except Exception: pass
def alert_prompt_handoff(device_id,failed):
 """A computer or connector answered a quick task, or said it failed (hubstore/prompt_handoffs.py)."""
 if not notify_wanted('handoffs'): return
 try:
  with connect() as c: who=_label(c,device_id)
  notify_event('handoffs','Quick task failed' if failed else 'Quick task answered',f'{who} '+('could not do' if failed else 'answered')+' a task you sent. Open the hub to read it.')
 except Exception: pass
def alert_asking(device_id,agent,session,project_id,folder):
 """An agent started waiting for the owner's answer or approval (hubstore/agent_status.py)."""
 now=time.monotonic(); key=(device_id,agent,session)
 if _NT_ASKED.get(key,-NT_ASK_QUIET)>now-NT_ASK_QUIET or not notify_wanted('asking'): return
 if len(_NT_ASKED)>500: _NT_ASKED.clear()
 _NT_ASKED[key]=now
 try:
  with connect() as c: computer=_label(c,device_id); where=_nt_project(c,project_id) if project_id else folder
  notify_event('asking',f'{agent} is waiting for you',f'{agent} on {computer} is waiting for your answer'+(f' in {where}.' if where else '.'))
 except Exception: pass
def alert_deploy_failed(c,project_id,device_id,revision):
 """A deploy, or a deploy action, failed on a home computer: called inside tasks_report's transaction (hubstore/deploys.py), with its connection."""
 if not notify_wanted('deploys'): return
 try:
  name,computer=_nt_project(c,project_id),_label(c,device_id)
  notify_event('deploys',f'Deploy failed: {name}',f'Revision {revision} of {name} did not go live on {computer}. Open the hub for its log.')
 except Exception: pass
def alert_hub(line):
 """A hub alert appeared or cleared (hubweb/maintenance.py, from alerts_tick)."""
 if not isinstance(line,str) or not notify_wanted('alerts'): return
 cleared=line.startswith('Resolved: ')
 notify_event('alerts','Hub alert cleared' if cleared else 'Hub alert',line[len('Resolved: '):] if cleared else line)
def alert_lock_refused(c,project_id,path,holder_label):
 """A save was refused because it touched someone else's lock: called inside the save's transaction (hubstore/locks.py), with its connection."""
 if not notify_wanted('lock_refused'): return
 try: notify_event('lock_refused',f'Save refused: {_nt_project(c,project_id)}',f'A save to {_nt_project(c,project_id)} was refused: {path} is locked by {holder_label}.')
 except Exception: pass
def alert_lock_broken(project_id,path,holder_label):
 """The owner broke a lock (hubstore/locks.py)."""
 if not notify_wanted('lock_broken'): return
 try:
  with connect() as c: name=_nt_project(c,project_id)
  notify_event('lock_broken',f'Lock broken: {name}',f'The lock {holder_label} held on {path} in {name} was broken.')
 except Exception: pass
