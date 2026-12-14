"""The receiver (`aihub.py agent`, `aihub.py install agent`): check in, carry out tasks the hub queues for this computer, and open or run the
project handoffs sent here.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.
"""
import contextlib
import errno
import hashlib
import html
import io
import os
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
def command_list(hub,value):
 """agent.json commands are argument lists (no shell), e.g. [["docker","compose","up","-d","--build"]]."""
 if not isinstance(value,list) or any(not isinstance(c,list) or not c or any(not isinstance(a,str) for a in c) for c in value): raise RuntimeError('Commands must be a list of argument lists')
 return value
def receiver_python(hub):
 executable=Path(sys.executable)
 windowless=executable.with_name('pythonw.exe')
 return str(windowless) if sys.platform=='win32' and windowless.exists() else str(executable)
def receiver_argv(hub,*args):
 return [hub.receiver_python(),str(Path(hub.__file__).resolve()),'--config',str(hub.CONFIG.resolve()),*args]
def scope_prefix(hub):
 """Linux, when this receiver runs as the systemd user service: the words that start a helper in a scope of its own, outside the service's
 cgroup, so that restarting the service (aihub.py update does) no longer kills a pickup or an unattended run it started. Empty elsewhere, and
 wherever systemd-run is missing or refuses. Tried once, then kept in hub.SCOPE_PREFIX."""
 if hub.SCOPE_PREFIX is not None: return hub.SCOPE_PREFIX
 prefix=[]
 if sys.platform.startswith('linux'):
  try: leaves=[line.rsplit('/',1)[-1].strip() for line in hub.CGROUP_FILE.read_text().splitlines()]
  except OSError: leaves=[]
  if any(leaf.startswith('aihub') and leaf.endswith('.service') for leaf in leaves) and shutil.which('systemd-run'):
   words=['systemd-run','--user','--scope','--collect','--quiet','--']
   try:
    if subprocess.run(words+['true'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15).returncode==0: prefix=words
   except (OSError,subprocess.SubprocessError): pass
   if not prefix: hub.log('systemd-run could not start a scope here: a restart of the receiver service also stops what it started')
 hub.SCOPE_PREFIX=prefix
 return prefix
def receiver_spawn(hub,argv):
 """Detached GUI helper with durable diagnostics, without a shell."""
 logfile=hub.CONFIG.with_name('receiver.log'); logfile.parent.mkdir(parents=True,exist_ok=True)
 argv=hub.scope_prefix()+list(argv)
 kwargs={'stdin':subprocess.DEVNULL}
 if sys.platform=='win32': kwargs['creationflags']=0x08000000 | 0x00000200  # CREATE_NO_WINDOW, NEW_PROCESS_GROUP
 else: kwargs['start_new_session']=True
 with logfile.open('a',encoding='utf-8') as output:
  return subprocess.Popen(argv,stdout=output,stderr=output,**kwargs)
def run_commands(hub,commands,cwd,timeout=1800,project='',use=''):
 """Run each command in turn (stopping at the first failure). Returns (ok, output). With a project, the commands get the secrets it lists for
 this kind of run (use: deploys, actions, checks) from this computer's own store, and their values never appear in the output (aihub-1.39.0)."""
 out=[]
 env,values=(None,[])
 if project:
  try: env,values=hub.secret_env(project,use)
  except RuntimeError as e: return False,str(e)   # a required secret this computer does not have
 for argv in hub.command_list(commands):
  out.append('$ '+' '.join(argv))
  try: r=subprocess.run(argv,cwd=cwd,capture_output=True,text=True,timeout=timeout,stdin=subprocess.DEVNULL,env=env)
  except FileNotFoundError: out.append('command not found: '+argv[0]); return False,'\n'.join(out)
  except subprocess.TimeoutExpired: out.append(f'timed out after {timeout}s'); return False,hub.secret_scrub('\n'.join(out),values)
  out.append((r.stdout+r.stderr).strip())
  if r.returncode: out.append(f'exit status {r.returncode}'); return False,hub.secret_scrub('\n'.join(out),values)
 return True,hub.secret_scrub('\n'.join(out),values)
def project_root(hub,entry):
 root=Path(entry['dir']).expanduser().resolve()
 if not (root/'.aihub'/'state.json').exists(): raise RuntimeError(f'{root} is not an enrolled project folder (run init there)')
 return root
def update_task(hub,task,conf):
 """A portal request to install the client this hub carries (task name 'kit': then also the Agent Kit). Sets task['restart'] when the client
 was replaced, so the receiver restarts into it. agent.json "remote_update": false refuses these requests on this computer; a computer pinned
 to its client version (`update --pin`) keeps it and runs only the Agent Kit step."""
 if conf.get('remote_update') is False: return 'skipped','Remote updates are turned off on this computer (agent.json "remote_update": false)'
 pin=hub.client_pin(); out=io.StringIO()
 if pin and task.get('name')!='kit': return 'skipped',f'This computer stays on {pin} (agent.json "pin_client"; aihub.py update --unpin follows the hub again)'
 if pin: out.write(f'Client kept at {pin} (pinned on this computer)\n')
 else:
  with contextlib.redirect_stdout(out): task['restart']=hub.update(restart=False)
 if task.get('name')=='kit':
  # In a separate process: after a client update that is already the new program, with the newest kit logic.
  try: r=subprocess.run([sys.executable,str(Path(hub.__file__).resolve()),'--config',str(hub.CONFIG),'update','--kit-only'],capture_output=True,text=True,timeout=600)
  except (OSError,subprocess.SubprocessError) as e: return 'failed',out.getvalue()+'Agent Kit: '+str(e)
  out.write(r.stdout+r.stderr)
  if r.returncode: return 'failed',out.getvalue().strip()
 return 'done',out.getvalue().strip()
def usage_backfill_task(hub,task,conf):
 """A portal request to backfill past Claude Code and Codex token usage from local transcripts. agent.json "remote_backfill": false refuses."""
 if conf.get('remote_backfill') is False: return 'skipped','Remote token backfill disabled in agent.json'
 try: days=int(task.get('name') or 400)
 except (TypeError,ValueError): days=400
 days=max(1,min(3650,days))
 res=hub.backfill_tokens(days=days)
 summary=f"Backfilled {res['entries_sent']} token usage entries across {res['projects_matched']} project(s) from {res['files_scanned']} transcript file(s) (last {days} days)"
 if res.get('skipped_old'): summary+=f"; {res['skipped_old']} older entries skipped"
 if res.get('errors'): return 'failed',summary+'; errors: '+'; '.join(str(e) for e in res['errors'])
 return 'done',summary
def handle_task(hub,task,conf):
 """Do one hub task using only this device's agent.json. Returns (status, output)."""
 if task['kind']=='update': return hub.update_task(task,conf)
 if task['kind']=='usage_backfill': return hub.usage_backfill_task(task,conf)
 if task['kind']=='fresh': return hub.conversation_fresh_task(task,conf)   # portal: Start fresh (aihub-1.31.0, aihubclient/conversations.py)
 if task['kind']=='check': return check_task(hub,task,conf)   # a check before a revision goes live (aihub-1.37.0, hub 1.95.0)
 entry=conf['projects'].get(task['project'])
 if not entry: return 'skipped','This device has no local folder for the project (agent.json)'
 root=hub.project_root(entry)
 if task['kind']=='sync':
  before=hub.load(root/'.aihub'/'state.json')['revision']
  if task['revision'] and before>=task['revision']: return 'done',f'Already at revision {before}'
  buffer=io.StringIO()
  with contextlib.redirect_stdout(buffer): hub.pull(root)  # refuses to overwrite local edits or a pending checkpoint
  after=hub.load(root/'.aihub'/'state.json')['revision']
  note=f'Pulled revision {before} -> {after}'
  if entry.get('after_pull') and after!=before:
   ok,output=hub.run_commands(entry['after_pull'],root,project=task['project'],use='deploys')
   return ('done' if ok else 'failed'),note+'\n'+output
  return 'done',note
 if task['kind']=='run':
  commands=(entry.get('actions') or {}).get(task['name'])
  if commands is None: return 'skipped',f"Action '{task['name']}' is not defined for this project on this device"
  ok,output=hub.run_commands(commands,root,project=task['project'],use='actions')
  return ('done' if ok else 'failed'),output
 return 'skipped','Unknown task kind '+str(task['kind'])
def check_task(hub,task,conf):
 """A check the hub asks for before a revision goes live (client aihub-1.37.0, hub 1.95.0): the commands this computer itself listed under that
 name for the project ("checks" in agent.json, `aihub.py checks add`), run on that revision downloaded to a temporary folder, which is removed
 afterwards. The project's own folder here is never touched. The hub sends the check's name, never a command."""
 import tempfile
 entry=conf['projects'].get(task['project'])
 commands=((entry or {}).get('checks') or {}).get(task['name'])
 if commands is None: return 'skipped',f"No check named '{task['name']}' for this project on this computer (in the project folder here: aihub.py checks add {task['name']} \"COMMAND\")"
 work=Path(tempfile.mkdtemp(prefix='aihub-check-')).resolve()
 try:
  remote=hub.api('get_project',project_id=task['project'],revision=task['revision'],history=False)
  caps={'blob':True}
  for name,h in sorted(remote['manifest'].items()):
   if not hub.valid_hash(h): raise RuntimeError('Invalid blob hash for '+name)
   dest=hub.local_path(work,name); dest.parent.mkdir(parents=True,exist_ok=True)
   hub.fetch_file(task['project'],name,h,remote['revision'],dest,caps)
  ok,output=hub.run_commands(commands,work,project=task['project'],use='checks')
  return ('done' if ok else 'failed'),f"Checked revision {remote['revision']} ({len(remote['manifest'])} files) in a temporary folder\n"+output
 finally: shutil.rmtree(work,ignore_errors=True)
def receiver_options(hub):
 options=hub.agent_config().get('handoffs') or {}
 if not isinstance(options,dict) or options.get('mode','notify') not in ('notify','auto','off'): raise RuntimeError('agent.json handoffs.mode must be notify, auto or off')
 return options
def receiver_gui_env(hub):
 """A systemd user service (lingering) can start before the graphical session: borrow that session's display variables so dialogs and xdg-open reach the desktop."""
 if not sys.platform.startswith('linux') or os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY') or not shutil.which('systemctl'): return
 with contextlib.suppress(OSError,subprocess.SubprocessError):
  r=subprocess.run(['systemctl','--user','show-environment'],capture_output=True,text=True,timeout=5,stdin=subprocess.DEVNULL)
  for line in r.stdout.splitlines():
   key,sep,value=line.partition('=')
   if sep and key in ('DISPLAY','WAYLAND_DISPLAY','XAUTHORITY','XDG_CURRENT_DESKTOP','XDG_SESSION_TYPE','DBUS_SESSION_BUS_ADDRESS') and key not in os.environ: os.environ[key]=value
def receiver_can_ask(hub):
 """Whether receiver_message can put a question on a screen here: Windows, or a Linux desktop session (its display found, even from a service)
 with notify-send, zenity or kdialog. A server with no desktop cannot ask anyone (aihub-1.23.0)."""
 if sys.platform=='win32': return True
 hub.receiver_gui_env()
 if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')): return False
 return any(shutil.which(t) for t in ('notify-send','zenity','kdialog'))
def close_note(hub,note_id):
 """Take a desktop notification down by the id notify-send -p printed (org.freedesktop.Notifications.CloseNotification), with whichever D-Bus
 tool is here (client aihub-1.33.0): notify-send has no way to take one down, and a critical one stays on a GNOME screen until it is."""
 note_id=str(note_id or '').strip()
 if not note_id.isdigit(): return False
 dest,path='org.freedesktop.Notifications','/org/freedesktop/Notifications'
 for argv in (['gdbus','call','--session','--dest',dest,'--object-path',path,'--method',dest+'.CloseNotification',note_id],
              ['busctl','--user','call',dest,path,dest,'CloseNotification','u',note_id],
              ['dbus-send','--session','--type=method_call','--dest='+dest,path,dest+'.CloseNotification','uint32:'+note_id]):
  if not shutil.which(argv[0]): continue
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10).returncode==0: return True
 return False
def receiver_message(hub,text,question=False,still_waiting=None,wait=None,check=None):
 """YES/NO question or an error message, shown on the desktop. A question answers True (yes), False (no) or None (dismissed, timed out, withdrawn,
 or no way to ask here): only a real no stops the receiver asking again. A question comes down by itself after `wait` seconds (hub.QUESTION_WAIT)
 with no answer, and as soon as still_waiting() (checked every `check` seconds, hub.QUESTION_CHECK) says what it asks about no longer waits
 here (client aihub-1.33.0): the notification is closed or the dialog ended, so nothing is left on screen to answer."""
 wait=hub.QUESTION_WAIT if wait is None else wait; check=hub.QUESTION_CHECK if check is None else check
 def answered(ended):
  """'done' once ended(seconds) says the question closed, 'timeout' after `wait` seconds, 'withdrawn' as soon as still_waiting() says no
  (a failing check counts as still waiting)."""
  deadline=time.monotonic()+wait
  while True:
   left=deadline-time.monotonic()
   if left<=0: return 'timeout'
   if ended(min(check,left)): return 'done'
   if still_waiting is not None:
    try: waiting=still_waiting()
    except Exception: waiting=True
    if not waiting: return 'withdrawn'
 def exited(p):
  def ended(seconds):
   try: p.wait(timeout=seconds); return True
   except subprocess.TimeoutExpired: return False
  return ended
 def down(p,how):
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if p.poll() is None: p.kill()
   p.wait(timeout=5)
  hub.log('A question came down unanswered: '+('nobody answered it in time' if how=='timeout' else 'what it asked about no longer waits here'))
 if sys.platform=='win32':
  import ctypes
  flags=(0x00000004 | 0x00000020 if question else 0x00000010) | 0x00010000  # foreground
  if not question: return ctypes.windll.user32.MessageBoxW(None,text,'AI Hub handoff',flags)==6
  # The box runs in a thread of this helper, so that a question nobody answers, or one about a task that no longer waits, ends with the helper.
  box={}
  shown=threading.Thread(target=lambda:box.setdefault('yes',ctypes.windll.user32.MessageBoxW(None,text,'AI Hub handoff',flags)==6),daemon=True)
  shown.start()
  def ended(seconds):
   shown.join(seconds); return not shown.is_alive()
  return box.get('yes') if answered(ended)=='done' else None
 if not question:
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if shutil.which('notify-send'):
    subprocess.run(['notify-send','-a','AI Hub','-u','critical','--','AI Hub handoff',html.escape(text,quote=False)],capture_output=True,text=True,timeout=10,stdin=subprocess.DEVNULL)
  return False
 # A notification with an Open button where the notification service supports actions, else a dialog. "default" is what a click on the
 # notification itself does: mako (Omarchy, Sway) and others offer no buttons and act only on that one; GNOME and KDE show Open as well (aihub-1.23.0).
 # -p prints the notification's id first, so that it can be taken down; a notify-send too old for -p is asked again without it.
 safe_text=html.escape(text,quote=False)
 actions={'default':True,'open':True,'later':False}
 note=['-a','AI Hub','-u','critical','--wait','--action=default=Open','--action=open=Open','--action=later=Not now','--','AI Hub handoff',safe_text]
 if shutil.which('notify-send'):
  for with_id in (True,False):
   try: p=subprocess.Popen(['notify-send',*(['-p'] if with_id else []),*note],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
   except OSError: break
   lines=[]
   def read(out=p.stdout,into=lines):
    with contextlib.suppress(OSError,ValueError,TypeError):
     for line in out: into.append(line.strip())
   reader=threading.Thread(target=read,daemon=True); reader.start()
   how=answered(exited(p))
   if how!='done':
    if with_id: hub.close_note(next((x for x in lines if x.isdigit()),''))
    down(p,how); return None
   reader.join(5)
   if p.returncode==0:
    words=[x for x in lines if x]
    if with_id and words and words[0].isdigit(): words=words[1:]
    return actions.get(words[-1] if words else '')
  # an old notify-send without --action falls through to a dialog
 for argv in (['zenity','--question','--no-markup','--title=AI Hub handoff','--text='+text],['kdialog','--title','AI Hub handoff','--yesno',safe_text]):
  if not shutil.which(argv[0]): continue
  try: p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  except OSError: continue
  how=answered(exited(p))
  if how!='done': down(p,how); return None
  return p.returncode==0  # anything else is a no
 hub.log('No way to ask on this desktop (notify-send with actions, zenity or kdialog). Run: modelswitch.py pickup (a project) or aihub.py task list (a task)')
 return None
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
def agent(hub,once=False,interval=30):
 """One receiver per device config; repeated starts cannot duplicate popups or tasks."""
 if sys.platform!='win32':
  if once: return hub.agent_loop(once,interval)
  import fcntl
  lock_path=hub.CONFIG.with_name('receiver.lock'); lock_path.parent.mkdir(parents=True,exist_ok=True)
  lock_f=open(lock_path,'a+',encoding='utf-8')
  try:
   try: fcntl.flock(lock_f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
   except OSError as e:
    if e.errno in (errno.EACCES,errno.EAGAIN,errno.EWOULDBLOCK): hub.log('AI Hub receiver is already running'); return
    raise
   return hub.agent_loop(once,interval)
  finally:
   with contextlib.suppress(OSError): fcntl.flock(lock_f.fileno(),fcntl.LOCK_UN)
   lock_f.close()
 import ctypes
 from ctypes import wintypes
 kernel=ctypes.WinDLL('kernel32',use_last_error=True)
 kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
 kernel.CreateMutexW.restype=wintypes.HANDLE
 kernel.CloseHandle.argtypes=[wintypes.HANDLE]
 name='Local\\AIHubReceiver-'+hashlib.sha256(str(hub.CONFIG.resolve()).encode()).hexdigest()[:20]
 handle=kernel.CreateMutexW(None,False,name)
 if not handle: raise ctypes.WinError(ctypes.get_last_error())
 try:
  if ctypes.get_last_error()==183: hub.log('AI Hub receiver is already running'); return
  return hub.agent_loop(once,interval)
 finally: kernel.CloseHandle(handle)
def agent_loop(hub,once=False,interval=30):
 """Poll the hub for tasks addressed to this device and carry them out locally: sync (pull) project updates, then run the commands this device configured."""
 def checkin():
  """Register, and learn whether the hub carries a newer client. agent.json "auto_update": true installs it and restarts this agent (not on Windows)."""
  try:
   r=hub.api('device_register',info=hub.device_info())
   if r.get('notice'): hub.log('AI Hub: this client is not enrolled under its computer yet. Run: aihub.py enroll')
   if r.get('update'):
    hub.log('AI Hub: '+r['update'])
    if hub.agent_config().get('auto_update') is True and sys.platform!='win32' and not once and hub.update(restart=False):
     if hub.agent_config().get('auto_update_kit',True) is True:
      try:
       result=subprocess.run([sys.executable,str(Path(hub.__file__).resolve()),'--config',str(hub.CONFIG),'update','--kit-only'],capture_output=True,text=True,timeout=600)
       hub.log('Agent Kit update failed' if result.returncode else result.stdout.strip()[-500:])
      except (OSError,subprocess.SubprocessError) as e: hub.log('Agent Kit update failed: '+str(e))
     hub.log('AI Hub: client updated; restarting the agent'); os.execv(sys.executable,[sys.executable,*sys.argv])
   if isinstance(r.get('modes'),dict):
    for change in hub.apply_modes(r['modes']): hub.log('AI Hub: set from the portal: '+change)
   if r.get('rotate'):   # hub 1.51.0: the owner asked, or this key nears its longest life (Settings, Security, Key hygiene)
    try: hub.log('AI Hub: replaced the hub key of '+hub.rotate_key())
    except (RuntimeError,OSError) as e: hub.log('Could not replace this computer\'s hub key: '+str(e))
  except (RuntimeError,OSError) as e: hub.log('Could not register this device: '+str(e))
  report=getattr(hub,'report_agent_models',None)   # hub 1.64.0: the agents and models here, for the board (looks at most hourly, sends on change)
  if report: report()
  conversations=getattr(hub,'report_conversations',None)   # hub 1.70.0: which conversation each agent here carries on next (sends on change)
  if conversations: conversations()
  secrets=getattr(hub,'report_secrets',None)   # hub 1.99.0: which secret names this computer has, never a value (at most every 10 minutes, or on change)
  if secrets: secrets()
  if not once: hub.sync_skills()   # skills this computer follows (portal: Skills > Who gets which skills); nothing when it follows none
  return time.time()
 checked=checkin()
 hub.log(f'AI Hub agent running on {socket.gethostname()}; computer pc-{hub.fingerprint()[:12]}')
 announced={}; asked={}; down=None; told=False; alerts_at=0; backups_at=time.time()-840   # the first automatic fetch a minute after start
 while True:
  try:
   if time.time()-checked>600: checked=checkin()  # also how a mode chosen in the portal arrives
   hub.announce_handoffs(announced)
   hub.announce_tasks(asked)
   if not once and time.time()-alerts_at>300: alerts_at=time.time(); hub.show_alerts()
   if not once and time.time()-backups_at>900:   # aihub-1.54.0: off-disk copies this computer chose to fetch by itself (aihub.py backups auto)
    backups_at=time.time(); auto=getattr(hub,'backups_auto',None)
    if auto: auto()
   if told: hub.receiver_notice('AI Hub is reachable again.')
   down=None; told=False
   conf=hub.agent_config()
   restart=False
   for task in hub.api('tasks_claim'):
    hub.log(f"task {task['id']}: {task['kind']} {task['name']} {task['project']}")
    try: status,output=hub.handle_task(task,conf)
    except Exception as e: status,output='failed',str(e)
    hub.log(f'  -> {status}: {output.splitlines()[0] if output else ""}')
    hub.api('tasks_report',task_id=task['id'],status=status,result=output)
    if task.get('restart'): restart=True
   if restart and not once: hub.restart_receiver()
  except (RuntimeError,OSError) as e:
   hub.log('agent: '+str(e))
   if once: raise
   # Tell the person at this computer once when the hub stays unreachable, and once when it is back.
   down=down or time.time(); options=hub.alert_options()
   if not told and options.get('mode','notify')!='off' and time.time()-down>=float(options.get('down_minutes',5))*60:
    told=True; hub.receiver_notice('AI Hub cannot be reached since '+time.strftime('%H:%M',time.localtime(down))+'.\n\n'+str(e)[:300])
  if once: return
  time.sleep(interval)
def restart_receiver(hub):
 """After a portal-requested update replaced the client: tell the hub the new version (enroll with the new program) and run it."""
 here=Path(hub.__file__).resolve()
 with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run([sys.executable,str(here),'--config',str(hub.CONFIG),'enroll'],timeout=120,capture_output=True)
 if sys.platform=='win32': hub.log('AI Hub: client updated; restart the receiver to use it (sign out and in, or run: aihub.py install agent)'); return
 hub.log('AI Hub: client updated from the portal; restarting the agent'); os.execv(sys.executable,[sys.executable,*sys.argv])
def alert_options(hub):
 options=hub.agent_config().get('alerts') or {}
 return options if isinstance(options,dict) else {}
def receiver_notice(hub,text):
 """A plain desktop note that never blocks the polling loop: a detached helper on Windows (its message box waits for OK), a notification on Linux."""
 with contextlib.suppress(Exception):
  if sys.platform=='win32': hub.receiver_spawn(hub.receiver_argv('notice','--text',text))
  else: hub.receiver_gui_env(); hub.receiver_message(text)
def show_alerts(hub):
 """Show each hub alert (failed backup, low disk space, a silent home device, failed tasks) once on this computer. agent.json "alerts": {"mode": "off"} disables."""
 if hub.alert_options().get('mode','notify')=='off': return
 try: current=hub.api('alerts_pending',_retries=False,_timeout=20)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): return  # older hub
  raise
 path=hub.CONFIG.with_name('alerts-seen.json')
 try: seen=set(hub.load(path))
 except (FileNotFoundError,ValueError,TypeError): seen=set()
 current=[a for a in current if isinstance(a,dict) and a.get('id') and a.get('text')]; ids={a['id'] for a in current}
 for a in current:
  if a['id'] not in seen: hub.log('hub alert: '+a['text']); hub.receiver_notice('AI Hub: '+a['text'])
 if ids!=seen: hub.save(path,sorted(ids))  # an alert that cleared and comes back is shown again
def apply_modes(hub,modes):
 """Apply what the portal chose for this client to its own files: handoffs (notify/auto/off) in agent.json, launch (auto/desktop/terminal) in
 switch.json. Only these fixed values are accepted; anything else from the hub is ignored. Returns what changed."""
 changed=[]
 if modes.get('handoffs') in ('notify','auto','off'):
  conf=hub.agent_config(); current=conf.get('handoffs') if isinstance(conf.get('handoffs'),dict) else {}
  if current.get('mode','notify')!=modes['handoffs']: conf['handoffs']={**current,'mode':modes['handoffs']}; hub.save(hub.AGENT_CONFIG,conf); changed.append('incoming handoffs: '+modes['handoffs'])
 if modes.get('launch') in ('auto','desktop','terminal'):
  path=hub.CONFIG.with_name('switch.json')
  try: sw=hub.load(path)
  except (FileNotFoundError,ValueError): sw={}
  if isinstance(sw,dict) and sw.get('launch_mode','auto')!=modes['launch']: sw['launch_mode']=modes['launch']; hub.save(path,sw); changed.append('agents open as: '+modes['launch'])
 return changed
def split_command(hub,text):
 """Split a command line into an argument list. On Windows backslashes are kept as they are (paths), and the quotes around a quoted argument are
 removed: non-POSIX shlex leaves them on, so a quoted program path such as "C:\\Program Files\\x.exe" was stored with its quotes and never found."""
 if os.name!='nt': return shlex.split(text)
 return [a[1:-1] if len(a)>=2 and a[0]==a[-1] and a[0] in '"\'' else a for a in shlex.split(text,posix=False)]
def install_agent(hub,handoff_mode='notify'):
 if sys.platform=='win32':
  import winreg
  argv=hub.receiver_argv('agent','--background')
  command=subprocess.list2cmdline(argv)
  if len(command)>260: raise RuntimeError('Windows login command exceeds 260 characters; put the client/Python in a shorter permanent path')
  conf=hub.agent_config(); conf.setdefault('handoffs',{})['mode']=handoff_mode; hub.save(hub.AGENT_CONFIG,conf)
  with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
   winreg.SetValueEx(key,'AIHubReceiver',0,winreg.REG_SZ,command)
  process=hub.receiver_spawn(argv)
  print(f'Installed Windows login receiver and started it (PID {process.pid}). Mode: {handoff_mode}. Logs: {hub.CONFIG.with_name("receiver.log")}')
  print('Incoming handoffs will '+('open the desktop app automatically.' if handoff_mode=='auto' else 'show an Open handoff? popup.'))
  return
 if not sys.platform.startswith('linux'): print('Run this at login:',shlex.join([sys.executable,str(Path(hub.__file__).resolve()),'agent']),'(Task Scheduler on Windows, launchd on macOS).'); return
 conf=hub.agent_config(); conf.setdefault('handoffs',{})['mode']=handoff_mode; hub.save(hub.AGENT_CONFIG,conf)
 print('Incoming handoffs will '+('open the desktop app automatically.' if handoff_mode=='auto' else 'show an Open handoff? notification.'))
 unit=Path.home()/'.config'/'systemd'/'user'/'aihub-agent.service'; unit.parent.mkdir(parents=True,exist_ok=True)
 exec_start=shlex.join([sys.executable,str(Path(hub.__file__).resolve()),'--config',str(hub.CONFIG.resolve()),'agent']).replace('%','%%')
 unit.write_text('[Unit]\nDescription=AI Hub agent\nAfter=network-online.target\n\n[Service]\nExecStart='+exec_start+'\nRestart=on-failure\nRestartSec=30\n\n[Install]\nWantedBy=default.target\n',encoding='utf-8')
 print('Wrote',unit); print('Start it with: systemctl --user daemon-reload && systemctl --user enable --now aihub-agent')
