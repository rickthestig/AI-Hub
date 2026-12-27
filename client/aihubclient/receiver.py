"""The receiver (`aihub.py agent`, `aihub.py install agent`): check in, carry out tasks the hub queues for this computer, and open or run the
project handoffs sent here.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.
"""
import contextlib
import errno
import hashlib
import io
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from .receiver_desktop import receiver_options, receiver_gui_env, receiver_can_ask, close_note, receiver_message, alert_options, receiver_notice, show_alerts  # noqa: F401  (moved to receiver_desktop.py in client aihub-1.57.0; still found here)
from .receiver_state import CONF, after_pull_state  # aihub-1.90.0
from .sync_rules import left_text, split_paths
from .receiver_handoffs import handoff_report, sync_busy, wait_for_folder, handoff_waiting, receive_handoff, announce_handoffs, announce_tasks  # noqa: F401  (moved to receiver_handoffs.py in client aihub-1.57.0; still found here)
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
  except FileNotFoundError: out.append('command not found: '+argv[0]); return False,hub.secret_scrub('\n'.join(out),values)
  except subprocess.TimeoutExpired: out.append(f'timed out after {timeout}s'); return False,hub.secret_scrub('\n'.join(out),values)
  out.append((r.stdout+r.stderr).strip())
  if r.returncode: out.append(f'exit status {r.returncode}'); return False,hub.secret_scrub('\n'.join(out),values)
 return True,hub.secret_scrub('\n'.join(out),values)
def project_root(hub,entry):
 root=Path(entry['dir']).expanduser().resolve()
 if not (root/'.aihub'/'state.json').exists(): raise RuntimeError(f'{root} is not an enrolled project folder (run init there)')
 return root
def update_by_itself(hub):
 """agent.json "auto_update". One that no trusted key signed yet waits, and is no fault of this check-in (aihub-1.100.0, update_signing.py)."""
 try: return hub.update(restart=False,trial=True,newer=True)
 except RuntimeError as e:
  if type(e).__name__!='Unsigned': raise
  hub.log('AI Hub: '+str(e)); return False
def update_task(hub,task,conf):
 """A portal request to install the client this hub carries (task name 'kit': then also the Agent Kit). Sets task['restart'] when the client
 was replaced, so the receiver restarts into it. agent.json "remote_update": false refuses these requests on this computer; a computer pinned
 to its client version (`update --pin`) keeps it and runs only the Agent Kit step."""
 if conf.get('remote_update') is False: return 'skipped','Remote updates are turned off on this computer (agent.json "remote_update": false)'
 pin=hub.client_pin(); out=io.StringIO()
 if pin and task.get('name')!='kit': return 'skipped',f'This computer stays on {pin} (agent.json "pin_client"; aihub.py update --unpin follows the hub again)'
 if pin: out.write(f'Client kept at {pin} (pinned on this computer)\n')
 else:
  # aihub-1.98.0: the new version is on trial (update_watch.py); one that the hub asked for by itself is never an older one. A program on disk that another
  # update replaced meanwhile is only started anew.
  try:
   with contextlib.redirect_stdout(out): task['restart']=hub.update(restart=False,trial=True,newer=str(task.get('created_by') or '') in hub.client_part('update_watch').BY_ITSELF) or hub.installed_version(Path(hub.__file__).resolve().parent)!=hub.CLIENT
  except RuntimeError as e:
   if type(e).__name__!='Unsigned': raise
   return 'skipped',str(e)   # aihub-1.100.0: it waits for the signature of a key this computer trusts
 if task.get('name')=='kit' and str(task.get('created_by') or '') in hub.client_part('update_watch').BY_ITSELF and conf.get('auto_update_kit',True) is not True:
  out.write('Agent Kit left as it is (agent.json "auto_update_kit": false)')   # aihub-1.98.0: nobody pressed anything, so what holds for auto_update holds here
 elif task.get('name')=='kit':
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
 if task['kind']=='plan_login': return hub.client_part('plan_login').task(hub,task,conf)   # aihub-1.70.0: a Codex sign-in of the worker's own
 if task['kind']=='deploy_setup': return hub.client_part('docker_deploy').setup_task(hub,task,conf)   # aihub-1.78.0: a Docker stack picked as deploy target
 if task['kind']=='deploy_teardown': return hub.client_part('docker_deploy').teardown_task(hub,task,conf)   # aihub-1.81.0: a preview taken down
 if task['kind']=='rehearse': return hub.client_part('rehearsal').task(hub,task,conf)   # aihub-1.83.0: an installation rehearsed here
 if task['kind']=='deploy_observe': return hub.client_part('docker_deploy').observe_task(hub,task,conf)   # aihub-1.82.0: a live deploy watched
 if task['kind']=='deploy_rollback': return hub.client_part('docker_deploy').rollback_task(hub,task,conf)   # aihub-1.82.0: back to a known version
 if task['kind']=='maint_test': return hub.client_part('maint_tests').task(hub,task,conf)   # aihub-1.84.0: a scheduled test on a pinned revision
 if task['kind']=='break_in': return hub.client_part('break_in').task(hub,task,conf)   # aihub-1.104.0: a break-in test of a sealed copy of the project's app (hub 1.325.0)
 if task['kind']=='wake': return hub.client_part('wake').task(hub,task,conf)   # aihub-1.97.0: wake another computer on this network, only where its owner allowed it (hub 1.258.0)
 if task['kind']=='fixture_cleanup': return hub.client_part('maint_tests').cleanup_task(hub,task,conf)   # aihub-1.88.0: a fixture instance's volumes removed (hub 1.186.0)
 if task['kind']=='undo': return hub.client_part('undo_back').task(hub,task,conf)   # aihub-1.98.0: a person's request in the portal about the moments kept here (hub 1.266.0)
 if task['kind']=='save_here': return hub.client_part('unsaved').task(hub,task,conf)   # aihub-1.99.0: Save it now, a person's press in the portal (hub 1.277.0)
 if task['kind']=='app_test': return hub.client_part('app_tester').task(hub,task,conf)   # aihub-1.101.0: a preview used as a person would, to find what breaks (hub 1.322.0)
 entry=conf['projects'].get(task['project'])
 if not entry: return 'skipped','This device has no local folder for the project (agent.json)'
 root=hub.project_root(entry)
 if task['kind']=='sync':
  before=hub.load(root/'.aihub'/'state.json')['revision']
  docker=hub.client_part('docker_deploy') if entry.get('docker_stack') else None   # aihub-1.78.0: the project runs in a Docker stack here
  steps=entry.get('after_pull'); owed=bool(steps and after_pull_state(hub,root).get('owed'))
  if task['revision'] and before>=task['revision'] and not owed and not (docker and docker.needs_deploy(root,before)): return 'done',f'Already at revision {before}'
  buffer=io.StringIO()
  if steps and not owed: after_pull_state(hub,root,{'owed':True})   # written first: a stop between the pull and the commands leaves it owed
  try:
   with contextlib.redirect_stdout(buffer): hub.pull(root,revision=task['revision'])  # no further than the task's own (aihub-1.94.0); refuses to overwrite local edits or a pending checkpoint
  except Exception:
   if steps and not owed and hub.load(root/'.aihub'/'state.json')['revision']==before: after_pull_state(hub,root,{'owed':False})   # nothing moved, so nothing is owed
   raise
  after=hub.load(root/'.aihub'/'state.json')['revision']
  note=f'Pulled revision {before} -> {after}'+''.join('\n'+l for l in buffer.getvalue().splitlines() if l.startswith(('Cannot be read here','Kept a copy')))
  if steps and after==before and not owed: after_pull_state(hub,root,{'owed':False})
  if steps and (after!=before or owed):
   if after==before: note+=' (its commands had not succeeded here yet, so they run again)'
   ok,output=hub.run_commands(steps,root,project=task['project'],use='deploys')
   if ok: after_pull_state(hub,root,{'owed':False,'done':after})
   if not ok or not docker: return ('done' if ok else 'failed'),note+'\n'+output
   note+='\n'+output
  if docker and docker.needs_deploy(root,after):
   ok,output=docker.deploy(hub,root,entry,task['project'],after)
   return ('done' if ok else 'failed'),note+'\n'+output
  return 'done',note
 if task['kind']=='run':
  commands=(entry.get('actions') or {}).get(task['name'])
  if commands is None: return 'skipped',f"Action '{task['name']}' is not defined for this project on this device"
  if hasattr(hub,'undo_keep'): hub.undo_keep(root,'','run',15.0)   # aihub-1.98.0: an action may write over the folder's files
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
  caps={'blob':True}; held,left=split_paths(hub,remote['manifest'])   # a path no computer holds (dist/x, from an agent's save) is not worth a failed check
  for name,h in sorted(held.items()):
   if not hub.valid_hash(h): raise RuntimeError('Invalid blob hash for '+name)
   dest=hub.local_path(work,name); dest.parent.mkdir(parents=True,exist_ok=True)
   hub.fetch_file(task['project'],name,h,remote['revision'],dest,caps)
  ok,output=hub.run_commands(commands,work,project=task['project'],use='checks')
  return ('done' if ok else 'failed'),f"Checked revision {remote['revision']} ({len(held)} files) in a temporary folder\n"+(f'Not among them, because computers never hold them: {left_text(left)}\n' if left else '')+output
 finally: shutil.rmtree(work,ignore_errors=True)
def agent(hub,once=False,interval=30):
 """One receiver per device config; repeated starts cannot duplicate popups or tasks. After an update that no service starts again: update_watch.keep."""
 watch=hub.client_part('update_watch')
 try: return hub.agent_locked(once,interval)
 except watch.Again: pass
 hub._TRIAL['leave']=True   # from here on this process ends with the code that is asked for
 sys.exit(watch.AGAIN if os.environ.get(watch.KEPT)==str(os.getppid()) else watch.keep(hub))
def agent_locked(hub,once,interval):
 if sys.platform!='win32':
  if once: return hub.agent_loop(once,interval)
  import fcntl
  lock_path=hub.CONFIG.with_name('receiver.lock'); lock_path.parent.mkdir(parents=True,exist_ok=True)
  lock_f=open(lock_path,'a+',encoding='utf-8')
  try:
   try: fcntl.flock(lock_f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
   except OSError as e:
    if e.errno in (errno.EACCES,errno.EAGAIN,errno.EWOULDBLOCK): hub.log('AI Hub receiver is already running'); hub._trial_uncount(); hub._TRIAL['leave']=True; return
    raise
   return hub.agent_loop(once,interval)
  finally:
   with contextlib.suppress(OSError): fcntl.flock(lock_f.fileno(),fcntl.LOCK_UN)
   lock_f.close()
 if os.environ.pop('AIHUB_AFTER',''): time.sleep(5)   # aihub-1.98.0: the program this one replaces is ending and still holds the lock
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
  if ctypes.get_last_error()==183: hub.log('AI Hub receiver is already running'); hub._trial_uncount(); hub._TRIAL['leave']=True; return
  return hub.agent_loop(once,interval)
 finally: kernel.CloseHandle(handle)
def agent_loop(hub,once=False,interval=30):
 """Poll the hub for tasks addressed to this device and carry them out locally: sync (pull) project updates, then run the commands this device configured."""
 def checkin():
  """Register, and learn whether the hub carries a newer client. agent.json "auto_update": true installs it and restarts this agent (not on Windows)."""
  says={}
  try:
   r=hub.api('device_register',info=hub.device_info())
   if isinstance(r.get('hub'),str): says={'version':r['hub']}   # aihub-1.98.0: which version of the hub this is (hub 1.265.0)
   if r.get('notice'): hub.log('AI Hub: this client is not enrolled under its computer yet. Run: aihub.py enroll')
   if r.get('update'):
    hub.log('AI Hub: '+r['update'])
    if hub.agent_config().get('auto_update') is True and sys.platform!='win32' and not once and not watch.refused(hub,r.get('latest_client')) and update_by_itself(hub):
     if hub.agent_config().get('auto_update_kit',True) is True:
      try:
       result=subprocess.run([sys.executable,str(Path(hub.__file__).resolve()),'--config',str(hub.CONFIG),'update','--kit-only'],capture_output=True,text=True,timeout=600)
       hub.log('Agent Kit update failed' if result.returncode else result.stdout.strip()[-500:])
      except (OSError,subprocess.SubprocessError) as e: hub.log('Agent Kit update failed: '+str(e))
     hub.log('AI Hub: client updated; restarting the agent'); hub.start_anew()
   watch.reached(hub,once)   # aihub-1.98.0: a new version on trial got through
   if isinstance(r.get('modes'),dict):
    for change in hub.apply_modes(r['modes']): hub.log('AI Hub: set from the portal: '+change)
   if r.get('rotate'):   # hub 1.51.0: the owner asked, or this key nears its longest life (Settings, Security, Key hygiene)
    try: hub.log('AI Hub: replaced the hub key of '+hub.rotate_key())
    except (RuntimeError,OSError) as e: hub.log('Could not replace this computer\'s hub key: '+str(e))
  except (RuntimeError,OSError) as e: hub.log('Could not register this device: '+str(e)); watch.turned_away(hub,e)
  report=getattr(hub,'report_agent_models',None)   # hub 1.64.0: the agents and models here, for the board (looks at most hourly, sends on change)
  if report: report(**says)
  own_keys=getattr(hub,'agent_keys_ensure',None)   # hub 1.115.0: a key of its own for each agent here (calls the hub only for an agent with none)
  if own_keys: own_keys()
  signing=getattr(hub,'signing_register',None)   # hub 1.128.0: signing keys for this computer and its agents (calls the hub only for a new one)
  if signing: signing()
  conversations=getattr(hub,'report_conversations',None)   # hub 1.70.0: which conversation each agent here carries on next (sends on change)
  if conversations: conversations()
  local_ai=getattr(hub,'report_local_ai',None)   # hub 1.144.0: GPUs and model services on this computer, only when the owner turned looking on
  if local_ai and not once: local_ai()
  docker_stacks=getattr(hub,'report_docker_stacks',None)   # hub 1.153.0: Docker stacks as deploy candidates, only where the owner allowed it here
  if docker_stacks and not once: docker_stacks()
  secrets=getattr(hub,'report_secrets',None)   # hub 1.99.0: which secret names this computer has, never a value (at most every 10 minutes, or on change)
  if secrets: secrets()
  waking=getattr(hub,'report_wake',None)   # hub 1.258.0: this computer may be woken, or wake others, only while its owner allows it here (aihub.py wake on)
  if waking: waking()
  undo=getattr(hub,'report_undo',None)   # hub 1.266.0: how many moments this computer keeps for Undo, and how much they take (on change or once a day, never a name)
  if undo: undo()
  tools=getattr(hub,'report_tools',None)   # hub 1.279.0: the hub's list of tools and permissions, only where a person here switched something of it on (aihub.py tools)
  if tools: tools()
  if not once: hub.sync_skills()   # skills this computer follows (portal: Skills > Who gets which skills); nothing when it follows none
  return time.time()
 def look_in():
  """checkin, where a fault of any kind costs that check-in only (aihub-1.90.0); the next try comes a minute later."""
  try: return checkin()
  except Exception as e: hub.log('check-in: '+(str(e) or repr(e))); watch.fault(hub,e); return time.time()-540
 watch=hub.client_part('update_watch'); jobs=hub.client_part('receiver_jobs'); outbox=hub.client_part('receiver_outbox'); saves=hub.client_part('save_problems'); tidy=hub.client_part('receiver_tidy')
 CONF['loop']=True
 if not once: jobs._load_all(hub)   # now, not when first needed: the program on disk may be another version by then (an update, --rollback, --pin)
 checked=look_in()
 hub.log(f'AI Hub agent running on {socket.gethostname()}; computer pc-{hub.fingerprint()[:12]}')
 announced={}; asked={}; down=None; told=False; alerts_at=0; backups_at=time.time()-840   # the first automatic fetch a minute after start
 stack_at=time.time()-840   # aihub-1.66.0: the first look at the OpenCode stack a minute after start (an update restarts the receiver)
 tidy_at=0; faults=0; fault=None; said=('',0)   # aihub-1.90.0: the clean-up of old task folders and the log; how many looks in a row went wrong, and what was logged about it
 while True:
  try:
   if time.time()-checked>600 or not once and watch.tick(hub): checked=look_in()  # also how a mode chosen in the portal arrives
   outbox.resend(hub)   # aihub-1.90.0: what an outage left unsent goes first, before the hub hands the same work out again
   hub.announce_handoffs(announced)
   hub.announce_tasks(asked)
   if not once and time.time()-alerts_at>300: alerts_at=time.time(); hub.show_alerts()
   if not once and time.time()-backups_at>900:   # aihub-1.54.0: off-disk copies this computer chose to fetch by itself (aihub.py backups auto)
    backups_at=time.time(); auto=getattr(hub,'backups_auto',None)
    if auto: auto()
   if not once and time.time()-stack_at>900:   # aihub-1.66.0: Docker workers keep their stack folder and worker image up to date
    stack_at=time.time(); stack_tick=getattr(hub,'worker_stack_tick',None)
    if stack_tick: stack_tick()
   if told: hub.receiver_notice('AI Hub is reachable again.')
   down=None; told=False
   conf=hub.agent_settings()
   restart=False
   outbox.resend(hub)   # again: this look may have begun with the hub still away
   here=[] if once else jobs.tick(hub); running=jobs.names(here)
   for task in hub.api_opt('tasks_claim',{'running':running} if running else {}) if jobs.room(hub,here) else []:
    hub.log(f"task {task['id']}: {task['kind']} {task['name']} {task['project']}")
    if task['id'] in running: continue   # still going here (an older hub hands it out again after 30 minutes)
    kept=outbox.get(hub,'task',task['id'])
    if kept: hub.log('  done here before: sending what came of it'); outbox.send(hub,kept); continue
    if once: jobs.forget(hub,str(task['id']))   # left waiting by a receiver that no longer runs
    elif jobs.is_long(hub,task,conf): jobs.add(hub,task,jobs.key_of(task,conf)); continue   # beside this loop (receiver_jobs.py)
    try: status,output=hub.handle_task(task,conf)
    except Exception as e:
     status,output='failed',str(e)
     if isinstance(e,watch.OWN): watch.fault(hub,e)
    hub.log(f'  -> {status}: {output.splitlines()[0] if output else ""}')
    outbox.send(hub,outbox.keep(hub,'task',task['id'],output,status))   # one that cannot be sent now is kept; the rest of the batch goes on
    if task.get('restart'): restart=True
   for root in saves.due(hub):   # end-of-turn saves that failed, now that the hub answers (save_problems.py)
    if once: saves.again(hub,root)
    else:
     job=jobs.save_job(root)
     if not any(j['id']==job['id'] for j in here): jobs.add(hub,job,os.path.realpath(root),lane='save')
   if not once: jobs.tick(hub)
   passing=None if once else getattr(hub,'preview_line_tick',None)   # aihub-1.94.0: previews here, opened on other devices
   if passing: passing()
   moments=None if once else getattr(hub,'undo_tick',None)   # aihub-1.106.0: a moment kept since the last look
   if moments: moments()
   unsaved=getattr(hub,'unsaved_tick',None)   # aihub-1.99.0: how much is not saved in the project folders here, looked at where something happened
   if unsaved: unsaved()
   app_errors=None if once else getattr(hub,'app_errors_tick',None)   # aihub-1.99.0: what the log of an app deployed here says since its last deploy, where its owner switched that on (hub 1.278.0)
   if app_errors: app_errors()
   boxes=None if once else getattr(hub,'break_in_tick',None)   # aihub-1.104.0: the box of a break-in test that outlived its run is thrown away
   if boxes: boxes()
   finding=None if once else getattr(hub,'find_line_tick',None)   # aihub-1.99.0: the portal's search through this computer's conversations, only after `aihub.py find on`
   if finding: finding()
   if not once and time.time()-tidy_at>3600: tidy_at=time.time(); tidy.tick(hub)
   if faults: hub.log('agent: working again'+(f' after {faults} tries' if faults>1 else '')); faults=0; said=('',0)
   if restart and not once: hub.restart_receiver()
  except Exception as e:   # aihub-1.90.0: anything but a stop signal, or one bad answer would end the receiver for good
   if once: raise
   if not isinstance(e,(RuntimeError,OSError)): watch.fault(hub,e)
   faults+=1; fault=e; text=str(e) if isinstance(e,(RuntimeError,OSError)) and str(e) else repr(e)
   if said[0]!=text or time.time()-said[1]>3600: hub.log('agent: '+text); said=(text,time.time())   # once, not at every look
   # Tell the person at this computer once when the hub stays unreachable, and once when it is back.
   if not isinstance(e,(RuntimeError,OSError)): options={'mode':'off'}   # a fault here, not an outage: the log has it
   else:
    down=down or time.time()
    try: options=hub.alert_options()
    except RuntimeError: options={}   # agent.json is damaged and never was good
   if not told and options.get('mode','notify')!='off' and time.time()-down>=float(options.get('down_minutes',5))*60:
    told=True; hub.receiver_notice('AI Hub cannot be reached since '+time.strftime('%H:%M',time.localtime(down))+'.\n\n'+str(e)[:300])
  if once: return
  jobs.rest(hub,interval if not faults or isinstance(fault,(RuntimeError,OSError)) else min(300,interval*2**min(faults-1,6)))   # a fault of this program itself: less and less often; an outage: as always
def restart_receiver(hub):
 """After a portal-requested update replaced the client: tell the hub the new version (enroll with the new program) and run it."""
 here=Path(hub.__file__).resolve()
 with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run([sys.executable,str(here),'--config',str(hub.CONFIG),'enroll'],timeout=120,capture_output=True)
 hub.log('AI Hub: client updated from the portal; restarting the agent'); hub.start_anew()
def start_anew(hub):
 """systemd starts this service again when the new program fails (on trial it never ends with code 0 by itself, so in every case), so the process becomes it. Anywhere else (Windows, started by hand) the lock is given
 free first, and this process stays as the small keeper that starts the new program (update_watch.keep, aihub-1.98.0)."""
 watch=hub.client_part('update_watch')
 if watch.in_service(hub): os.execv(sys.executable,[sys.executable,*sys.argv])
 raise watch.Again()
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
