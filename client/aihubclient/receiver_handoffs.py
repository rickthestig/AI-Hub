"""The receiver and project handoffs: asking about or opening each handoff sent to this computer (or running it unattended), reminding
when nobody answered, waiting while another sync holds the folder, and telling the sender what happened. Part of receiver.py until client
aihub-1.57.0; receiver.py and aihub.py still offer every name below.

Every function takes `hub`, the running aihub program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...).
"""
import contextlib
import sys
import time
from pathlib import Path


def handoff_report(hub,handoff_id,state,detail=''):
 """Tell the sender what happened here (shown, declined, opened, failed). Never allowed to break the receiver: an older hub has no such operation."""
 with contextlib.suppress(Exception): hub.api('handoff_report',_retries=False,_timeout=20,handoff_id=handoff_id,state=state,detail=str(detail)[:500])

def sync_busy(hub,error):
 """The lock file when `error` says another sync holds the folder (aihub's SyncBusy, from whichever copy of aihub raised it), else None."""
 return getattr(error,'path',None) if type(error).__name__=='SyncBusy' else None

def wait_for_folder(hub,handoff_id,lock,deadline):
 """Wait while another sync holds a handoff's folder (a second AI Hub client on this computer, or its pull still running). True once the
 folder is free; False when the handoff no longer waits for this computer, as when that other client took it. Raises past the deadline."""
 lock=Path(lock)
 while True:
  try:
   pid=int(lock.read_text().strip() or 0) or None
   if (pid is not None and not hub.pid_alive(pid)) or (pid is None and time.time()-lock.stat().st_mtime>=60): return True
  except FileNotFoundError: return True
  except (ValueError,OSError): pass
  with contextlib.suppress(RuntimeError):
   row=next((h for h in hub.api('handoffs_pending') if h['id']==handoff_id),None)
   if row is None or row.get('my_state') in ('declined','failed','opened','running','done'): return False
  if time.time()>=deadline: raise RuntimeError('The project folder stayed busy with another sync for too long (see '+str(lock)+').')
  time.sleep(hub.BUSY_POLL)

def handoff_waiting(hub,handoff_id):
 """Whether a project handoff still waits for this computer, for its question on screen (client aihub-1.33.0): False once it was taken here or
 elsewhere, declined, cancelled or expired; True when the hub cannot be asked just now."""
 try: rows=hub.api('handoffs_pending',_retries=False,_timeout=20)
 except Exception: return True
 row=next((h for h in rows or [] if isinstance(h,dict) and h.get('id')==handoff_id),None)
 return row is not None and row.get('my_state') not in ('declined','failed','opened','running','done')

def receive_handoff(hub,handoff_id,ask=False,headless=False):
 """Runs on the receiving computer, outside the polling loop so a popup cannot block polling."""
 try:
  hub.receiver_gui_env()
  waiting=hub.api('handoffs_pending')
  handoff=next((h for h in waiting if h['id']==handoff_id),None)
  if not handoff:
   hub.log('Handoff is no longer pending: '+handoff_id); return
  if ask:
   hub.handoff_report(handoff_id,'shown')
   answer=hub.receiver_message(f"{handoff['project_name']} from {handoff['from_label']} is ready.\n\nOpen the handoff in your coding agent?",question=True,
                               still_waiting=lambda:hub.handoff_waiting(handoff_id))
   if not answer:
    if answer is False: hub.handoff_report(handoff_id,'declined')  # no answer at all is asked again later
    return
  import modelswitch
  argv=['pickup','--id',handoff_id,'--headless' if headless else '--background']
  preferred=hub.receiver_options().get('agent')
  if preferred: argv+=['--agent',preferred]
  deadline=time.time()+hub.BUSY_LIMIT
  while True:
   try: modelswitch.main(argv); break
   except Exception as e:
    lock=hub.sync_busy(e)
    if lock is None: raise
    hub.log('Handoff '+handoff_id+': another sync is using its folder; waiting for it to finish')
    if not hub.wait_for_folder(handoff_id,lock,deadline):
     hub.log('Handoff '+handoff_id+' no longer waits for this computer (another AI Hub client here took it)'); return
  if headless: hub.log('Unattended handoff finished: '+handoff_id); return  # the run reported running/done itself
  hub.handoff_report(handoff_id,'opened',getattr(modelswitch,'LAST_OPENED',''))
  hub.log('Handoff opened: '+handoff_id+' (a desktop app waits for Send)')
 except (Exception,SystemExit) as e:
  if isinstance(e,SystemExit) and e.code in (0,None): return
  msg=f'exit status {e.code}' if isinstance(e,SystemExit) else str(e)
  if 'no longer waiting for this computer' in msg:  # another client here claimed it first: its report stands, nothing failed
   hub.log('Handoff '+handoff_id+' was taken by another AI Hub client on this computer'); return
  hub.log('Handoff failed: '+msg)
  hub.handoff_report(handoff_id,'failed',msg)
  if headless: hub.receiver_notice('An unattended handoff did not finish:\n\n'+msg[:400])
  elif sys.platform=='win32' or sys.platform.startswith('linux'): hub.receiver_message('Could not open the handoff:\n\n'+msg+'\n\nDetails: '+str(hub.CONFIG.with_name('receiver.log')))
  raise

def announce_handoffs(hub,seen):
 """Ask on arrival (or open, in auto mode). `seen` maps handoff id -> {at, count, proc}. A question nobody answered is asked again every
 handoffs.remind_minutes (default 10), up to handoffs.reminders more times (default 3); a No, a failure or an open is final."""
 options=hub.receiver_options(); mode=options.get('mode','notify')
 if mode=='off': return
 try: waiting=hub.api('handoffs_pending')
 except RuntimeError as e:
  if 'Unknown operation' in str(e): return  # older hub
  raise
 remind=float(options.get('remind_minutes',10))*60; repeats=int(options.get('reminders',3)); now=time.time()
 projects=hub.agent_config()['projects']
 for h in waiting:
  if h.get('my_state') in ('declined','failed','opened','running','done'): continue
  last=seen.get(h['id'])
  entry=projects.get(h.get('project')); entry=entry if isinstance(entry,dict) else {}
  if entry.get('headless') is True:
   # This computer marked the project for unattended runs (aihub.py link --headless): no question, the agent runs the task and reports back.
   if not last:
    hub.log(f"handoff: {h['project_name']} from {h['from_label']}: running unattended")
    seen[h['id']]={'at':now,'count':1,'proc':hub.receiver_spawn(hub.receiver_argv('receive','--id',h['id'],'--headless'))}
   continue
  if last:
   if mode!='notify' or h.get('my_state','declined') in ('declined','failed','opened'): continue  # an older hub reports no state: ask once
   if last['count']>repeats or now-last['at']<remind: continue
   if last['proc'] is not None and last['proc'].poll() is None: continue  # that question is still on screen
  text=f"{h['project_name']} from {h['from_label']} is waiting: run modelswitch.py pickup"
  hub.log('handoff: '+text); proc=None
  if sys.platform=='win32' or sys.platform.startswith('linux') or mode=='auto':
   # Windows and Linux ask "Open handoff?" in a detached helper; accepting runs the pickup.
   argv=hub.receiver_argv('receive','--id',h['id'])
   if mode=='notify': argv+=['--ask']
   proc=hub.receiver_spawn(argv)
  seen[h['id']]={'at':now,'count':(last['count'] if last else 0)+1,'proc':proc}

def announce_tasks(hub,asked):
 """Prompt handoffs (a task alone, no project): answers to tasks sent from here, and tasks sent here. A fault in that module is logged, not fatal."""
 tasks=hub.prompt_tasks()
 if not tasks: return
 try: tasks.poll(hub,asked)
 except (RuntimeError,OSError): raise
 except Exception as e: hub.log('prompt handoffs: '+repr(e))
