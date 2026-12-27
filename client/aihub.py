#!/usr/bin/env python3
"""AI Workspace client. Python 3.10+, standard library only."""
import base64, contextlib, errno, importlib, getpass, hashlib, http.client, json, os, platform, re, shlex, shutil, socket, subprocess, sys, threading, time, urllib.request, urllib.error, urllib.parse  # noqa: F401 (shlex: hub tests use client.shlex)
from pathlib import Path
CONFIG=Path(os.environ['AIHUB_CONFIG']) if os.environ.get('AIHUB_CONFIG') else Path.home()/'.config'/'ai-hub'/'config.json'
AGENT_CONFIG=CONFIG.with_name('agent.json')  # per-device: which local folder and commands each project may use. The hub never supplies either.
# ---- A new version on trial (aihub-1.98.0, aihubclient/update_watch.py). This part stands before everything else and uses nothing of the rest: it is what brings
# the version before back when the new one does not start, and what puts an update right that was cut off half way (a full disk, a power cut, a kill).
# .client-trial/state.json says what stands: 'installing' (files are being replaced), 'trying' (whole, and watched), 'putting' (the old files are being put back),
# 'good' or 'back'. old and new are {file: SHA-256}, '' for a file that was not there. aihub.py is always replaced last: until then the guard on disk is the one that ran before.
_TRIAL_ME=Path(__file__).resolve()
def _trial_file(): return Path(globals().get('__file__') or _TRIAL_ME).resolve().parent/'.client-trial'/'state.json'   # Python takes __file__ away before what runs at the very end
_TRIAL=dict(counted=False,reached=False,refused=False,leave=False); _TRIAL_ONE=threading.RLock()   # this process: its start was counted, it got through, the hub turned it away, its exit code stays
def _digest(path):
 try: return hashlib.sha256(Path(path).read_bytes()).hexdigest()
 except FileNotFoundError: return ''
 except OSError: return '?'
def _swap(tmp,path):
 for n in range(20):   # Windows: a virus scanner or a reader may hold the file for a moment
  try: os.replace(tmp,path); return
  except PermissionError:
   if os.name!='nt' or n==19: raise
   time.sleep(.1)
def _write_whole(path,data,mode=None,swap=True,by=''):
 """Beside its place first and on the disk for real, then in its place: a cut leaves the old file or the new one."""
 tmp=path.with_name(path.name+by+'.new')
 try:
  with open(tmp,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
  if mode is not None and os.name!='nt': tmp.chmod(mode & 0o777)
  if swap: _swap(tmp,path)
 except OSError:
  with contextlib.suppress(OSError): tmp.unlink()
  raise
def _trial():
 try: got=json.loads(_trial_file().read_text(encoding='utf-8'))
 except (OSError,ValueError): return {}
 return got if isinstance(got,dict) else {}
def _trial_put(state):
 """On a full disk the file is written over in place, which needs no room: it is kept a little longer than its text for that."""
 path=_trial_file(); data=json.dumps(state).encode('utf-8')
 try:
  path.parent.mkdir(exist_ok=True); _write_whole(path,data+b' '*400,by=f'.{os.getpid()}')   # two starts at once do not write into each other
 except OSError:
  if not path.is_file() or len(data)>path.stat().st_size: raise
  with open(path,'r+b') as f: f.write(data.ljust(path.stat().st_size)); f.flush(); os.fsync(f.fileno())
def _trial_set(**f):
 """Change these words of the trial that goes on, against another thread of this program. {} when none does."""
 with _TRIAL_ONE:
  state=_trial()
  if state.get('state')!='trying': return {}
  state.update(f); _trial_put(state); return state
def _trial_bases(but=''):
 for d in _trial_file().parent.glob('base*'):
  if d.name!=but: shutil.rmtree(d,ignore_errors=True)
def _trial_forget():
 with contextlib.suppress(OSError): _trial_file().unlink()   # first: what is left of the folder says nothing without it
 _trial_bases()
def _trial_undone(state):
 """After an update that did not take place: what was written there before it stands again (a trial that goes on, a version that did not work here)."""
 if state.get('left'): _trial_put(state['left']); _trial_bases(state['left'].get('base') or '')
 else: _trial_forget()
@contextlib.contextmanager
def _trial_lock(wait):
 """One update or way back at a time. Yields True, False (another process holds it for longer than wait) or None (files cannot be locked here). It is free as soon as its holder dies."""
 held=None; f=None
 with contextlib.suppress(OSError): f=open(_trial_file().with_name('lock'),'a+b')
 try:
  end=time.monotonic()+wait
  while f:
   try:
    if os.name=='nt':
     import msvcrt
     f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    else:
     import fcntl
     fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    held=True; break
   except (ImportError,OSError) as e:
    if getattr(e,'errno',0) not in (errno.EACCES,errno.EAGAIN,errno.EWOULDBLOCK,errno.EDEADLK): break
    held=False
    if time.monotonic()>=end: break
    time.sleep(.05)
  yield held
 finally:
  if f: f.close()
def _back_todo(state):
 """The files that are not as they were before the update, or None when one of them cannot be had back whole: then nothing is touched."""
 here=_trial_file().parent.parent; src=here/'.client-versions'/re.sub(r'[^A-Za-z0-9._-]','_',str(state.get('was',''))); old=state.get('old'); new=state.get('new') or {}; todo=[]
 if not isinstance(old,dict) or not old.get('aihub.py'): return None
 for name,was in old.items():
  now=_digest(here/name)
  if now==was or not was and now!=new.get(name): continue   # as before, or a file of somebody's own under a name that was free
  if was and _digest(src/name)!=was: return None
  todo.append((here/name,src/name if was else None))
 return sorted(todo,key=lambda t:t[0]==here/'aihub.py')
def _put_back(state,todo):
 """The files as they were, and what the hub had delivered then, so that changes made here are still known as such. Cut off anywhere it can be done again."""
 here=_trial_file().parent.parent; base=here/'.client-base'; kept=_trial_file().with_name(str(state.get('base') or 'none'))   # none: there was none before
 for target,saved in todo:
  if saved is None: target.unlink(missing_ok=True); continue
  try: _write_whole(target,saved.read_bytes(),saved.stat().st_mode)
  except OSError as e:
   if e.errno not in (errno.ENOSPC,getattr(errno,'EDQUOT',-1)): raise
   _swap(saved,target)   # no room: the saved copy itself takes the place
 for name in state.get('new') or {}:
  with contextlib.suppress(OSError): (here/(name+'.new')).unlink()
 if kept.is_dir() or not state.get('base'): shutil.rmtree(base,ignore_errors=True)
 with contextlib.suppress(OSError): os.replace(kept,base)
def _trial_again(argv):
 """This process goes on as the program that is on disk now."""
 sys.stdout.flush(); sys.stderr.flush()
 if os.environ.get('AIHUB_KEPT_BY')==str(os.getppid()) and 'agent' in argv: os._exit(75)   # update_watch.keep() starts it again
 if os.name!='nt': os.execv(sys.executable,[sys.executable,*sys.argv]); return
 if 'agent' not in argv: os._exit(subprocess.run([sys.executable,*sys.argv]).returncode)   # a hook or a command: whoever waits for it gets its answer
 subprocess.Popen([sys.executable,*sys.argv],env={**os.environ,'AIHUB_AFTER':'1'},creationflags=0x08000000|0x00000200); os._exit(0)
def trial_back(why):
 """Put the files of the version before back (.client-versions/), say why, and go on as that program. False when that cannot be done (now)."""
 with _trial_lock(20) as free, _TRIAL_ONE:
  state=_trial(); todo=_back_todo(state) if free is not False and state.get('state')=='trying' else None
  if todo is None: return False
  state={**state,'state':'putting','why':str(why)[:120],'at':int(time.time())}
  try:
   with contextlib.suppress(OSError): _trial_put(state)
   _put_back(state,todo)
  except OSError as e: print(f"AI Hub: {state['version']} did not work here ({why}), and the files of {state['was']} cannot be put back now ({e}); the next start tries again",file=sys.stderr,flush=True); return False
  with contextlib.suppress(OSError): _trial_put({**state,'state':'back'})
 print(f"AI Hub: {state['version']} did not work here ({why}); back to {state['was']}",file=sys.stderr,flush=True)
 _trial_again(sys.argv[1:]); return True
def _trial_cut(go_on=True,wait=5):
 """An update, or a way back, that was cut off: the files as they were before it. By any start of this program, so no hook runs half of each version for long."""
 state=_trial()
 if state.get('state') not in ('installing','putting'): return
 me=_digest(__file__)
 with _trial_lock(wait) as free:
  state=_trial()
  if state.get('state') in ('installing','putting') and (free or free is None and time.time()-float(state.get('at') or 0)>600):   # not one that goes on now
   if _digest(__file__) not in ((state.get('old') or {}).get('aihub.py'),(state.get('new') or {}).get('aihub.py')): _trial_forget()   # another update came since
   else:
    todo=_back_todo(state)
    if todo is None: print(f"AI Hub: an update to {state.get('version')} was cut off and the files before it are gone. Run aihub.py update",file=sys.stderr,flush=True)
    else:
     _put_back(state,todo)
     if state['state']=='putting':
      with contextlib.suppress(OSError): _trial_put({**state,'state':'back'})
     else: _trial_undone(state); print(f"AI Hub: the update to {state.get('version')} was cut off half way; back to {state.get('was')}",file=sys.stderr,flush=True)
 if go_on and _digest(__file__)!=me: _trial_again(sys.argv[1:])
def _trial_hub(config):
 """Whether the hub's address answers at all, asked without this client's own code. A proxy before a hub that is down says 502 or 503."""
 try:
  with urllib.request.urlopen(urllib.request.Request(json.loads(config.read_text(encoding='utf-8'))['url'].rstrip('/')+'/healthz',headers={'User-Agent':'AIHub/1.1'}),timeout=20): return True
 except urllib.error.HTTPError as e: e.close(); return e.code<500
 except Exception: return False
def _trial_uncount():
 """This start says nothing against the new version: it was stopped, the hub is away, or the hub turned this key away. Once in a process."""
 if not _TRIAL['counted']: return
 _TRIAL['counted']=False
 with contextlib.suppress(OSError): _trial_set(starts=max(0,int(_trial().get('starts') or 0)-1),reached=0)
def _trial_watch(config,wait):
 """Beside the new receiver until its first check-in. A computer that sleeps, a hub that is away and a hub that turns this key away (every agent paused) do not count."""
 answered=0
 while True:
  time.sleep(wait/30); state=_trial()
  if state.get('state')!='trying' or state.get('reached') or _TRIAL['reached']: return
  if _TRIAL['refused']: _TRIAL['refused']=False; answered=0
  if _trial_hub(config): answered+=1
  else: _trial_uncount()
  if answered>=30 and not _TRIAL['reached'] and not _TRIAL['refused'] and not trial_back('it did not reach the hub, which answers'): return
def _trial_running(config):
 """Whether a receiver with this configuration runs already: this start then ends by itself and says nothing about the new version."""
 try:
  if sys.platform=='win32':
   import ctypes
   kernel=ctypes.WinDLL('kernel32'); kernel.OpenMutexW.restype=ctypes.c_void_p; kernel.CloseHandle.argtypes=[ctypes.c_void_p]
   handle=kernel.OpenMutexW(0x00100000,False,'Local\\AIHubReceiver-'+hashlib.sha256(str(config).encode()).hexdigest()[:20])
   if handle: kernel.CloseHandle(handle)
   return bool(handle)
  import fcntl
  with open(config.with_name('receiver.lock'),'r+b') as f:
   try: fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB); return False
   except OSError as e: return e.errno in (errno.EACCES,errno.EAGAIN,errno.EWOULDBLOCK)
 except Exception: return False
def _trial_ends(version):
 """How this receiver ends while on trial: a stop signal is nobody's failure; any other end is one and never code 0, or nothing starts it again (systemd: Restart=on-failure)."""
 import atexit, signal
 def stop(number,frame):
  _trial_uncount(); _TRIAL['leave']=True
  if number==signal.SIGINT: raise KeyboardInterrupt
  signal.signal(number,signal.SIG_DFL); os.kill(os.getpid(),number)
 for name in ('SIGINT',) if os.name=='nt' else ('SIGINT','SIGTERM','SIGHUP'):
  if signal.getsignal(getattr(signal,name)) in (signal.SIG_DFL,signal.default_int_handler): signal.signal(getattr(signal,name),stop)
 def end():
  state=_trial()
  if _TRIAL['leave'] or state.get('state')!='trying' or state.get('version')!=version: return
  with contextlib.suppress(Exception): print(f'AI Hub: the receiver ended while {version} is on trial',file=sys.stderr,flush=True); sys.stdout.flush()
  os._exit(1)
 atexit.register(end)
def _trial_start(argv):
 """At each start: put right what was cut off; and count the starts of the receiver while a version is on trial for it."""
 _trial_cut(); state=_trial(); config=CONFIG; rest=list(argv)
 for i,a in enumerate(argv):
  if a=='--config' and i+1<len(argv): config=Path(argv[i+1]); rest=argv[:i]+argv[i+2:]; break
  if a.startswith('--config='): config=Path(a.split('=',1)[1]); rest=argv[:i]+argv[i+1:]; break
 if state.get('state')!='trying' or rest[:1]!=['agent']: return
 mine=re.search(rb"(?m)^CLIENT='([^']+)'",Path(__file__).read_bytes()); mine=mine.group(1).decode() if mine else ''
 if mine!=state.get('version'):   # not the one on trial: a client that knows no trial was here in between, or the last word of a way back was lost
  if mine==state.get('was') and _back_todo(state)==[]: _trial_put({**state,'state':'back','why':state.get('why') or 'it did not work here'})
  else: _trial_forget()
  return
 config=config.expanduser().resolve(); once='--once' in rest
 if state.get('config')!=str(config) or _trial_running(config) or once and not _trial_hub(config): return
 starts=int(state.get('starts') or 0)+1; through=int(state.get('through') or 0)
 if state.get('reached'): through+=1; starts=1   # the start before this one got through to the hub and then ended: that alone needs more to say that the version is bad
 if starts>int(state.get('most') or 3) or through>=10: trial_back(f'it started {max(starts-1,through)} times and did not stay'); return
 _TRIAL['counted']=True
 with contextlib.suppress(OSError): _trial_set(starts=starts,through=through,reached=0)   # a full disk must not keep the receiver from starting
 if once: return
 _trial_ends(mine); threading.Thread(target=_trial_watch,args=(config,float(state.get('wait') or 1500)),daemon=True,name='update-trial').start()
if __name__=='__main__':
 try: _trial_start(sys.argv[1:])
 except Exception as e: print('AI Hub: the watch over the new version failed: '+repr(e)[:200],file=sys.stderr,flush=True)   # never a reason not to start
USER_AGENT='AIHub/1.1'  # Cloudflare in front of the hub rejects the default Python agent
SKIP={'.git','.aihub','.ssh','.aws','node_modules','__pycache__','.venv','venv','dist','build','.next','.vs'}
MAX_FILE=20*1024*1024; MAX_PROJECT=50*1024*1024; MAX_FILES=5000
INLINE_FILE=1024*1024; INLINE_TOTAL=8*1024*1024  # smaller files ride inside the checkpoint request; larger ones are uploaded one by one first
CHUNK=3*256*1024  # multiple of 3: base64 of consecutive chunks concatenates without padding
RETRY_DELAYS=(2,5,15)  # seconds between attempts; transient failures only
# Changed parts only (aihubclient/delta.py, hub 1.39.0): a file of at least DELTA_MIN bytes whose earlier version the hub (push) or this computer
# (pull, sync) already holds moves only its changed blocks, unless more than DELTA_SHARE of it changed; then, and on any failure, it moves whole.
DELTA_MIN=256*1024
DELTA_SHARE=0.7
DELTA_MAX=32*1024*1024        # the hub's largest delta body
DELTA_QUIET=2*1024*1024       # give up the search after this many positions without finding a single block in common
DELTA_ROLL_MAX=256*1024*1024  # most positions searched one at a time in one file
DELTA_BATCH=32*1024*1024; DELTA_BATCH_RANGES=20000   # bytes and ranges per download request (the hub allows 64 MiB and 100000)
HOOK_TIMEOUT=900  # seconds the agent hook may run; a large push must not be killed mid-upload
def log(*a): print(*a,file=sys.stderr,flush=True)
def save(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 data=json.dumps(obj,indent=2).encode('utf-8'); tmp=path.with_name(f'{path.name}.{os.getpid()}.tmp')
 if os.name!='nt':
  fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
  try:
   os.fchmod(fd,0o600)
   with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(fd)   # or a power cut can leave an empty file under the final name
  except Exception:
   with contextlib.suppress(OSError): tmp.unlink()
   raise
 else:
  with open(tmp,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
 os.replace(tmp,path)
def load(path): return json.loads(path.read_text(encoding='utf-8'))
def machine_id():
 """A stable per-computer identifier, from the operating system where it offers one."""
 try:
  if sys.platform.startswith('linux'):
   for p in ('/etc/machine-id','/var/lib/dbus/machine-id'):
    if os.path.exists(p) and Path(p).read_text().strip(): return Path(p).read_text().strip()
  elif sys.platform=='win32':
   import winreg
   with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Microsoft\Cryptography',0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as k: return winreg.QueryValueEx(k,'MachineGuid')[0]
  elif sys.platform=='darwin':
   out=subprocess.check_output(['ioreg','-rd1','-c','IOPlatformExpertDevice'],text=True)
   for line in out.splitlines():
    if 'IOPlatformUUID' in line: return line.split('=')[1].strip().strip('"')
 except Exception: pass
 # No OS identifier: keep a random one next to the key so the device is at least stable across runs.
 cfg=load(CONFIG)
 if not cfg.get('device_seed'): cfg['device_seed']=base64.urlsafe_b64encode(os.urandom(24)).decode(); save(CONFIG,cfg)
 return cfg['device_seed']
def fingerprint():
 """SHA-256 of the machine id, so the raw identifier never leaves the computer. The hub binds a key to the first fingerprint it sees."""
 return hashlib.sha256(('aihub-fingerprint-v1:'+machine_id()).encode()).hexdigest()
def device_info():
 try: user=getpass.getuser()
 except (KeyError,OSError): user=str(os.getuid()) if hasattr(os,'getuid') else 'unknown'
 info={'hostname':socket.gethostname(),'platform':platform.platform()[:150],'arch':platform.machine(),'user':user,'client':CLIENT,'fingerprint':fingerprint()[:12]}
 with contextlib.suppress(Exception):  # the modes in force here, so the portal shows what the computer really does
  handoffs=load(AGENT_CONFIG).get('handoffs') if AGENT_CONFIG.exists() else None
  info['handoff_mode']=str((handoffs or {}).get('mode','notify'))[:20]
  switch=CONFIG.with_name('switch.json'); info['launch_mode']=str((load(switch) if switch.exists() else {}).get('launch_mode','auto'))[:20]
 with contextlib.suppress(Exception):   # aihub-1.96.0: the agents whose questions this computer sends to the hub
  asks=client_part('answers').reported(HERE)
  if asks: info['answers']=asks
 with contextlib.suppress(Exception):   # aihub-1.98.0: how the last update by itself went, and whether the hub may ask for one
  went=client_part('update_watch').said(HERE)
  if went: info['update']=went
  if AGENT_CONFIG.exists() and load(AGENT_CONFIG).get('remote_update') is False: info['updates']='off'
 with contextlib.suppress(Exception):   # aihub-1.100.0: the keys that a client from the hub must be signed by here
  if CONFIG.with_name('update-keys.json').exists():
   signed=client_part('update_signing').reported(HERE)
   if signed: info['update_keys']=signed
 pin=client_pin()
 if pin: info['client_pin']=pin   # the hub then sends no update notice and Update all computers leaves this client alone
 return info
CLIENT='aihub-1.107.0'
PROGRAM_DOC=__doc__   # aihubclient/cli.py shows it as the command line's description
SETUP_URL=dict(default='http://localhost:8080/ai')   # setup --url (aihubclient/cli_parser.py); the hub swaps this address for its own when it hands this file out
ENROLL_REV=1  # raise when enrollment must be repeated; a config whose `enrolled` is lower gets the prompt again
def detected_agents():
 """Agents found on this computer and how each opens here, as "codex:desktop" or "opencode:terminal", so the hub can show which model is where
 and as what. Best effort: empty without modelswitch.py."""
 try:
  sys.path.insert(0,str(Path(__file__).resolve().parent))
  import modelswitch
  conf=modelswitch.load_config()
  return sorted({k+':'+(modelswitch.launch_kind(conf,spec) or 'terminal') for k,spec,_ in modelswitch.detect(conf)})
 except Exception: return []
 finally:
  with contextlib.suppress(ValueError): sys.path.remove(str(Path(__file__).resolve().parent))
AGENT_KEY=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')   # what the hub takes as an agent's name (hubstore/agent_catalog.py)
def enroll(agent=''):
 """Enroll this client under its computer. The computer is its signature (the fingerprint sent with every request); every client enrolled with the same
 signature appears under that computer on the hub, and a handoff sent to the computer reaches all of them."""
 cfg=load(CONFIG); served=sorted(set(cfg.get('integrations',[]))|({agent} if agent else set()))
 info=device_info(); info['agents']=','.join(detected_agents())[:200]; info['agent']=','.join(served)[:200]
 try: r=api('device_enroll',info=info)
 except RuntimeError as e:
  if 'Unknown operation' not in str(e): raise
  r=api('device_register',info=device_info()); print('Device registered:',r['label'],'(this hub is older than computer enrollment; enroll again after it is updated)'); return r
 cfg=load(CONFIG); cfg['enrolled']=ENROLL_REV
 if served: cfg['integrations']=served
 save(CONFIG,cfg)
 pc=r['computer']; others=[c['label'] for c in pc['clients'] if c['id']!=r['id']]
 print(f"Enrolled {r['label']} on computer {pc['name']} ({pc['id']})"+(f"; agents here: {info['agents']}" if info['agents'] else ''))
 print('Other clients on this computer: '+', '.join(others) if others else 'This is the first client enrolled on this computer.')
 report_agent_models(force=True)   # noqa: F821 (made by _forward below); hub 1.64.0: every agent here with its models, for the board
 got=agent_keys_ensure(force=True)   # noqa: F821 (made by _forward below); hub 1.115.0: each agent here signs in with its own key
 if got: print('Each of these agents now has its own hub key: '+', '.join(got))
 signing_register(force=True)   # noqa: F821 (made by _forward below); hub 1.128.0: signing keys for signed provenance
 if r.get('update'): print(r['update'])
 return r
UPDATE_FILES=('aihub.py','modelswitch.py','opencode-plugin.js')
PACKAGE_DIR='aihubclient'  # modules of a split client; clients before aihub-1.12 ignore them, so the flat files must keep working without them
KEEP_VERSIONS=3  # replaced versions kept under .client-versions/<version>/ for `update --rollback`
def package_name_ok(name):
 """A file the hub may deliver next to aihub.py: aihubclient/<...>.py with a plain relative path (no .., no absolute or odd parts)."""
 parts=name.split('/')
 return len(parts)>1 and parts[0]==PACKAGE_DIR and name.endswith('.py') and all(p and p not in ('.','..') and ':' not in p and chr(92) not in p for p in parts)
def local_client_files(here):
 """name -> SHA-256 of the client files installed next to this program (the flat files and any package modules)."""
 found={n:sha256_file(here/n) for n in UPDATE_FILES if (here/n).exists()}
 for f in sorted((here/PACKAGE_DIR).rglob('*.py')) if (here/PACKAGE_DIR).is_dir() else []: found[f.relative_to(here).as_posix()]=sha256_file(f)
 return found
def installed_version(here):
 try: found=re.search(r"^CLIENT='([^']+)'",(here/'aihub.py').read_text(encoding='utf-8'),re.M)
 except OSError: found=None
 return found.group(1) if found else 'unknown'
def save_version(here,files):
 """Copy the files about to be replaced to .client-versions/<installed version>/ (same relative paths) and drop all but the newest KEEP_VERSIONS."""
 root=here/'.client-versions'; dest=root/re.sub(r'[^A-Za-z0-9._-]','_',installed_version(here))
 for name in files:
  if (here/name).exists():   # whole or not at all: an earlier copy of this version stays until this one is on the disk
   (dest/name).parent.mkdir(parents=True,exist_ok=True); _write_whole(dest/name,(here/name).read_bytes(),(here/name).stat().st_mode)
 if not dest.exists(): return
 os.utime(dest)
 for old in sorted((d for d in root.iterdir() if d.is_dir()),key=lambda d:d.stat().st_mtime,reverse=True)[KEEP_VERSIONS:]: shutil.rmtree(old,ignore_errors=True)
def client_versions(here):
 root=here/'.client-versions'
 return [d.name for d in sorted(root.iterdir(),key=lambda d:d.stat().st_mtime,reverse=True) if d.is_dir()] if root.is_dir() else []
def install_files(here,staged,ready=None):
 """Write staged {name: bytes} next to this program, keeping the old one as <name>.bak. Every file is written beside its place first (<name>.new), so a full
 disk is found before anything is replaced (aihub-1.98.0); this program itself is replaced last (the guard at the top). ready runs just before the first is."""
 names=sorted(staged,key=lambda n:n=='aihub.py')
 try:
  for name in names:
   target=here/name; target.parent.mkdir(parents=True,exist_ok=True); _write_whole(target,staged[name],target.stat().st_mode if target.exists() else None,swap=False)
   if target.exists(): shutil.copy2(target,target.with_name(target.name+'.bak'))
 except OSError:
  for name in names:
   with contextlib.suppress(OSError): (here/(name+'.new')).unlink()
  raise
 if ready: ready()
 for name in names: _swap((here/name).with_name((here/name).name+'.new'),here/name)
class ClientMoved(RuntimeError):
 """The client files are not those that this update was made for: another one was done meanwhile."""
def install_whole(here,staged,seen,after=None,trial=None):
 """Replace the client by these files whole or not at all (aihub-1.98.0). The files before it are kept and named in .client-trial/state.json first; when this fails they
 come back at once, when it is cut off (a power cut, a kill) the next start of this program puts them back. seen: local_client_files when it was decided. after: what
 belongs to it (.client-base/). trial: the words with which the new version is watched (update_watch.opened), or None. Returns the version that is here now."""
 where=_trial_file().parent; where.mkdir(exist_ok=True)
 with _trial_lock(60) as free:
  if free is False: raise RuntimeError('Another update of this client is running here; try again in a minute')
  if local_client_files(here)!=seen: raise ClientMoved('The client files changed while this update was made ready; nothing was changed. Run it again')
  was=installed_version(here); names=sorted({*staged,'aihub.py'}); old={n:_digest(here/n) for n in names}
  data=staged.get('aihub.py') or (here/'aihub.py').read_bytes(); found=re.search(rb"(?m)^CLIENT='([^']+)'",data); version=found.group(1).decode() if found else 'unknown'
  if version==was or not re.search(rb'(?m)^def _trial_start\(',data): trial=None   # a file of the same version put right; or a client before 1.98.0, which knows of no trial and would never end it
  left={k:v for k,v in _trial().items() if k!='left'}; left={} if left.get('state') in ('installing','putting') else left   # those could not be put right: this update does it
  save_version(here,names); saved=here/'.client-versions'/re.sub(r'[^A-Za-z0-9._-]','_',was)
  if any(d and _digest(saved/n)!=d for n,d in old.items()): raise RuntimeError('The files that are here now could not be kept; nothing was changed')
  base='base-'+str(time.time_ns()) if (here/'.client-base').is_dir() else ''
  if base:
   try: shutil.copytree(here/'.client-base',where/base)
   except shutil.Error as e: raise OSError(errno.ENOSPC if 'Errno 28' in str(e) else errno.EIO,f'What the hub delivered before could not be kept; nothing was changed ({e.args[0][0][2]})') from e
  state=dict(state='installing',version=version,was=was,at=int(time.time()),why='',old=old,new={n:hashlib.sha256(staged[n]).hexdigest() if n in staged else old[n] for n in names},base=base,left=left,**(trial or {}))
  try:
   install_files(here,staged,lambda: _trial_put(state))
   if after: after()
   if trial: _trial_put({**state,'state':'trying','left':{}}); _trial_bases(base)
   else: _trial_forget()
  except BaseException:   # Ctrl+C as well
   try:
    if _trial().get('state')=='installing': _put_back(state,_back_todo(state)); _trial_undone(state)
    else: _trial_bases(left.get('base') or '')   # nothing was replaced yet, and what stood there stands
   except (OSError,TypeError) as e: log(f'AI Hub: the update to {version} failed half way and the files of {was} cannot be put back now ({e}); the next start of aihub.py tries again')
   raise
 return version
def restart_installed(here):
 """After the client files here were replaced: the new code tells the hub its version and how each agent opens here; a running receiver keeps the
 old code until restarted."""
 with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run([sys.executable,str(here/'aihub.py'),'--config',str(CONFIG),'enroll'],timeout=120)
 if sys.platform.startswith('linux') and shutil.which('systemctl'):
  with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run(['systemctl','--user','try-restart','aihub-agent.service'],timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 elif sys.platform=='win32': print('Restart the receiver to use it: sign out and in, or end its pythonw process and run: aihub.py install agent')
def rollback(version='',restart=True):
 """Put back the files of a version saved by `update` (the newest when none is named). The replaced files are saved first, so a rollback can be undone."""
 _trial_cut(False); here=Path(__file__).resolve().parent; versions=client_versions(here); seen=local_client_files(here)
 if not versions: raise RuntimeError('No earlier client version is saved here')
 version=version or versions[0]
 if version not in versions: raise RuntimeError('Saved versions: '+', '.join(versions)+'; there is no '+version)
 if 'aihubclient/update_signing.py' not in local_client_files(here/'.client-versions'/version) and signed_updates() and signed_updates().trusted(HERE):   # aihub-1.100.0
  raise RuntimeError(version+' asks for no signatures, and this computer takes signed updates only. To go back to it all the same: aihub.py signed-updates off, then again. Nothing was changed')
 src=here/'.client-versions'/version; staged={f.relative_to(src).as_posix():f.read_bytes() for f in src.rglob('*') if f.is_file()}
 for name,data in staged.items():
  if name not in UPDATE_FILES and not package_name_ok(name): raise RuntimeError('Saved version holds an unexpected file: '+name)
  try:
   text=data.decode('utf-8')
   if name.endswith('.py'): compile(text,name,'exec')
  except (SyntaxError,UnicodeDecodeError) as e: raise RuntimeError(f'{name} in saved version {version} does not compile ({e}); nothing was changed') from e
 warning=''
 with contextlib.suppress(Exception): warning=client_part('sync_conflicts').going_back(HERE,version)   # while this version's modules are still here
 keep=keep_part()
 install_whole(here,staged,seen,after=keep and (lambda: keep.forget(here)))   # forgotten: these are the hub's files of that version, not changes made here, and the next update replaces them as before. A trial ends: somebody took over
 print('Rolled back to '+version+': '+', '.join(sorted(staged)))
 if warning: print(warning)
 if restart: restart_installed(here)
 return True
def keep_part():
 """The module that keeps changes made on this computer through an update (aihubclient/keep_changes.py), or None where it cannot load."""
 try: return client_part('keep_changes')
 except Exception: return None
PIN_RE=re.compile(r'[A-Za-z0-9._-]{1,40}')
def client_pin():
 """The client version this computer stays on (agent.json "pin_client"), or ''. Set it with `aihub.py update --pin`; the owner of each computer
 decides, the hub only reads it."""
 try: pin=load(AGENT_CONFIG).get('pin_client','') if AGENT_CONFIG.exists() else ''
 except (OSError,ValueError,AttributeError): return ''
 return pin if isinstance(pin,str) and PIN_RE.fullmatch(pin) else ''
def pin_client(version=''):
 """Keep this computer on one client version: the installed one, or (after putting it back) a version saved by an earlier update. `update`,
 agent.json "auto_update" and the portal's Update all computers then leave the client alone until `update --unpin`. The Agent Kit is skipped too unless `update --kit-only --force-kit`."""
 here=Path(__file__).resolve().parent; installed=installed_version(here); version=version or installed
 if not PIN_RE.fullmatch(version): raise RuntimeError('A client version looks like aihub-1.15.0')
 if version!=installed:
  if version not in client_versions(here): raise RuntimeError(f'This computer runs {installed} and has no saved {version} to go back to (saved: '+(', '.join(client_versions(here)) or 'none')+')')
  rollback(version,restart=False)
 conf=agent_config(); conf['pin_client']=version; save(AGENT_CONFIG,conf)
 if version!=installed: restart_installed(here)   # after the pin: a receiver with "auto_update" would fetch the newer client again
 with contextlib.suppress(Exception): api('device_register',_retries=False,_timeout=20,info=device_info())   # tell the hub now, not at the next check-in
 print(f'This computer stays on {version}. Run aihub.py update --unpin to follow the hub again.'); return version
def unpin_client():
 conf=agent_config(); was=conf.pop('pin_client',None); save(AGENT_CONFIG,conf)
 with contextlib.suppress(Exception): api('device_register',_retries=False,_timeout=20,info=device_info())
 print(('No longer pinned to '+str(was) if was else 'This computer was not pinned')+'. Run aihub.py update to install the client the hub carries.'); return bool(was)
def signed_updates():
 """The module that holds the hub's files against the keys this computer trusts (aihub-1.100.0), or None where `signed-updates` was never run. It never comes from the
 hub here: a computer that asks for signatures and lacks the module takes nothing."""
 if not CONFIG.with_name('update-keys.json').exists(): return None
 here=str(Path(__file__).resolve().parent)
 if here not in sys.path: sys.path.insert(0,here)
 try: return importlib.import_module(PACKAGE_DIR+'.update_signing')
 except ModuleNotFoundError as e: raise RuntimeError('This computer takes signed updates only, and the part that checks them is missing here. Put the version before back with aihub.py update --rollback, or unzip a client you trust over this one. Nothing was changed.') from e
def update(check=False,restart=True,prefer='',trial=False,newer=False,_again=True):
 """Install the client programs the hub carries next to this one (aihub.py, modelswitch.py and the aihubclient/ modules they load).
 Each file is verified against the hub's SHA-256 and must compile before anything is replaced; the old files are kept as <name>.bak and in
 .client-versions/<version>/ (newest 3 versions, see `update --rollback`). The files are replaced all or not at all (install_whole). Returns True when something was (or, with check, would be) replaced.
 Changes made to these files on this computer are kept (aihubclient/keep_changes.py): merged with the hub's where they touch other lines;
 where both changed the same lines nothing is replaced until you choose, for those files, prefer 'mine' (--keep-mine) or 'hub' (--take-hub).
 A computer that trusts a key of yours takes only files that it signed (aihub-1.100.0, aihubclient/update_signing.py; off until you run `signed-updates` there).
 trial (aihub-1.98.0): the new version is watched and the one before comes back when it does not work (aihubclient/update_watch.py). newer: never an older one.
 The hub's copy comes from the hub project itself: whoever can change that project decides what runs here, so protect it in the portal."""
 if not check: _trial_cut(False)   # an earlier one that was cut off is put right first
 here=Path(__file__).resolve().parent; seen=local_client_files(here)
 try: r=api('client_files',have=seen)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): raise RuntimeError('This hub is older than client updates: copy client/aihub.py and client/modelswitch.py from the hub project by hand') from e
  raise
 have,theirs=(tuple(int(x) for x in re.findall(r'\d+',str(v))[:3]) for v in (installed_version(here),r.get('client')))
 if newer and theirs<have: print(f'The hub carries an older client ({r.get("client")}); this computer keeps {installed_version(here)}'); return False
 files={n:f for n,f in r['files'].items() if n in UPDATE_FILES or package_name_ok(n)}  # never a file name the hub made up
 new={n:f for n,f in files.items() if 'text' in f}
 keep=keep_part()
 same={n:(here/n).read_bytes() for n in files if n not in new and (here/n).is_file()}   # the hub has these exactly as they are here
 if not new:
  if keep and not check and not (here/keep.BASE_DIR).is_dir(): keep.record(here,same)   # the base the next update compares with
  asks=None if check else signed_updates()
  if asks: asks.seen(HERE,{n:f['sha256'] for n,f in files.items()})   # aihub-1.100.0: when it was signed, so nothing signed before it is taken later
  print('AI Hub client is up to date ('+(r.get('client') or CLIENT)+')'); return False
 pin=client_pin()
 if pin: print(f'This computer stays on {pin} (agent.json "pin_client"); the hub carries {r.get("client") or "a newer client"}. Run aihub.py update --unpin to follow the hub again.'); return False
 signed=signed_updates()
 made=signed and signed.check(HERE,{n:f['sha256'] for n,f in files.items()})   # each text is held against its SHA-256 below
 if made and any(seen.get(n)!=f['sha256'] for n,f in files.items() if n not in new): raise RuntimeError('The hub left out files that are not here; nothing was changed')
 staged={}
 for name,f in new.items():
  data=f['text'].encode('utf-8')
  if hashlib.sha256(data).hexdigest()!=f['sha256']: raise RuntimeError(name+' arrived damaged; nothing was changed')
  if name.endswith('.py'):
   try: compile(f['text'],name,'exec')
   except SyntaxError as e: raise RuntimeError(f'{name} from the hub does not compile ({e}); nothing was changed') from e
  staged[name]=data
 write,kept,merged,conflicts=keep.plan(here,staged) if keep else (staged,[],[],[])
 if conflicts and prefer in ('mine','hub'): write,kept=keep.settle(staged,write,kept,conflicts,prefer); conflicts=[]
 version=r.get('client') or 'newer'
 if conflicts and check:
  print(f'Update available ({version}), but changes made here and on the hub touch the same lines in '+', '.join(n for n,_ in conflicts)+'. Run aihub.py update --keep-mine or --take-hub'); return True
 if conflicts:
  print(f'Update to {version} stopped before changing anything: '+'; '.join(f'{n} ({why})' for n,why in conflicts)+'. Changes made here and on the hub touch the same lines.'
        ' Run aihub.py update --keep-mine to keep this computer\'s version of those files, or aihub.py update --take-hub to install the hub\'s (yours stays in .client-versions/).')
  return False
 if not write:
  if keep and not check: keep.record(here,{**same,**staged})
  print(f'AI Hub client is up to date ({version}); kept the changes made here to '+', '.join(sorted(kept))); return False
 if check:
  print(f'Update available ({version}): '+', '.join(sorted(write))+(f'; changes made here are kept in '+', '.join(sorted(kept+merged)) if kept or merged else '')+'. Run: aihub.py update'); return True
 watched=None
 if trial:
  with contextlib.suppress(Exception): watched=client_part('update_watch').opened(CONFIG.resolve())
 try: install_whole(here,write,seen,after=keep and (lambda: keep.record(here,{**same,**staged})),trial=watched)   # recorded: the hub's own files, never the merged ones
 except ClientMoved:
  if not _again: raise
  return update(check,restart,prefer,trial,newer,_again=False)
 if made: signed.took(HERE,made)
 print('Updated to '+(r.get('client') or 'the hub version')+': '+', '.join(sorted(write))+' (previous files kept as .bak and in .client-versions/; `update --rollback` restores them)'
       +(f'. Changes made here were merged into '+', '.join(sorted(merged)) if merged else '')+(f'. Kept this computer\'s '+', '.join(sorted(kept)) if kept else ''))
 if restart: restart_installed(here)
 return True
def remember_folder(root):
 """Note where a project lives on this computer (projects.json next to the config), so handoffs, pickups and Agent Kit updates find the folder.
 The last folder used wins. Never fails the command it runs in."""
 with contextlib.suppress(Exception):
  project=load(Path(root)/'.aihub'/'state.json')['project']; known_file=CONFIG.with_name('projects.json')
  known=load(known_file) if known_file.exists() else {}
  if known.get(project)!=str(root): known[project]=str(root); save(known_file,known)
KIT_NAME='AI Hub Agent Kit'
KIT_HOME=Path.home()/'ai-hub-agent-kit'  # where the kit is downloaded the first time
def enroll_prompt():
 """Clients set up before computer enrollment (or by an older aihub.py) are asked to enroll once; nothing is blocked if they do not."""
 try:
  if load(CONFIG).get('enrolled',0)>=ENROLL_REV: return
  if sys.stdin and sys.stdin.isatty() and sys.stderr.isatty():
   if input('This AI Hub client is not enrolled under its computer yet (the hub uses that to show which agents are where and to hand off to the whole computer). Enroll now? [Y/n] ').strip().lower() in ('','y','yes'): enroll()
  else: log('AI Hub: this client is not enrolled under its computer yet. Run: python '+str(Path(__file__).resolve())+' enroll')
 except Exception as e: log('AI Hub: enrollment skipped: '+str(e))
class _KeyStaysHome(urllib.request.HTTPRedirectHandler):
 """A redirect of a request that carries the hub key is followed only to the same host and port, and never from https to http, so the key
 is never sent anywhere else (aihub-1.57.0). Requests without the key follow redirects as before."""
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  if req.has_header('Authorization'):
   old,new=urllib.parse.urlsplit(req.full_url),urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url,newurl))
   same=(new.hostname or '').lower()==(old.hostname or '').lower() and new.scheme in (old.scheme,'https')
   if not same or (new.scheme==old.scheme and new.port!=old.port) or (new.scheme!=old.scheme and new.port not in (None,443)):
    raise urllib.error.HTTPError(req.full_url,code,f'the hub answered with a redirect to {new.scheme}://{new.netloc}; the key goes only to '
                                 f'{old.scheme}://{old.netloc}. If the hub moved, set its address with aihub.py setup',headers,None)
  return super().redirect_request(req,fp,code,msg,headers,newurl)
urllib.request.install_opener(urllib.request.build_opener(_KeyStaysHome))
AGENT_SIGNALS={'codex':('CODEX_THREAD_ID','CODEX_SESSION_ID','CODEX_HOME'),'claude':('CLAUDECODE','CLAUDE_CODE_SESSION_ID','CLAUDE_CODE_ENTRYPOINT'),'opencode':('OPENCODE','OPENCODE_SESSION_ID')}   # the variables each agent sets for what it runs (aihubclient/agent_keys.py)
SIGNIN_WAIT=900  # longest wait for approval in the portal; the hub's codes expire sooner (10 minutes)
AGENT_KEY_FOR=''   # aihub-1.56.0: the agent this run serves (`aihub.py mcp --agent claude`, a hook): it signs in with that agent's own key
def agent_token(cfg,agent=None):
 """The key this run signs in with: the agent's own key (hub 1.115.0) when this run serves an agent and the hub issued it one, else the
 computer's key. A revoked agent key is not swapped for the computer's: the hub turns the agent away, which is what revoking it means."""
 agent=AGENT_KEY_FOR if agent is None else agent
 own=(cfg.get('agent_keys') or {}).get(agent) if agent else None
 return own['token'] if isinstance(own,dict) and isinstance(own.get('token'),str) and own['token'].startswith('aih_') else cfg['token']
def auth_headers(cfg): return {'Authorization':'Bearer '+agent_token(cfg),'User-Agent':USER_AGENT,'X-AIHub-Fingerprint':fingerprint()}
HEX64_RE=re.compile(r'[0-9a-f]{64}')
def valid_hash(h): return isinstance(h,str) and bool(HEX64_RE.fullmatch(h))
def sha256_file(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1<<20),b''): h.update(block)
 return h.hexdigest()

# 52x are Cloudflare's own answers when it could not reach or hear back from the hub in time (524: no answer within 100 s): a retry is safe.
TRANSIENT_CODES=(408,429,502,503,504,520,521,522,523,524)
class TransientError(RuntimeError):
 """Network trouble or a gateway/overload status: the request may be retried."""
class Unsupported(RuntimeError):
 """The hub predates this feature; callers fall back to the older protocol."""
def _fail(e):
 try: message=json.load(e).get('error',str(e))
 except Exception: message=str(e)
 e.close()
 return (TransientError if e.code in TRANSIENT_CODES else RuntimeError)(message)
def _open(req,timeout):
 try:
  with urllib.request.urlopen(req,timeout=timeout) as r: return json.load(r)
 except urllib.error.HTTPError as e: raise _fail(e) from e
 except (urllib.error.URLError,socket.timeout,TimeoutError,ConnectionError,http.client.HTTPException) as e:
  raise TransientError('network error: '+str(e)) from e
 except ValueError as e:   # aihub-1.90.0: a proxy's own page with status 200 (maintenance, a sign-in), or an answer cut off half way
  raise TransientError("the hub's address answered with something that is not the hub's (a proxy or sign-in page?)") from e
SIGNED_RPC=re.compile(rb'^\{"op":\s*"(?:checkpoint|patch_files|restore_revision)"')   # the saves a run signs (hub 1.128.0)
def _save_signature(data):
 """hub 1.128.0: {X-AIHub-Signature: ...} when the request is a save, signed by this run's own key (aihubclient/signing.py), else {}. The op is
 checked before the module loads (fetching a missing module is itself a request, never a save); a spooled body (push) is hashed in place and
 rewound. Never raises: a save goes unsigned rather than not at all."""
 try:
  if isinstance(data,bytes):
   return client_part('signing').signature_header(HERE,data) if SIGNED_RPC.match(data[:80]) else {}
  if not (hasattr(data,'read') and hasattr(data,'seek')): return {}
  start=data.tell(); head=data.read(80); data.seek(start)
  if not SIGNED_RPC.match(head): return {}
  h=hashlib.sha256()
  for block in iter(lambda:data.read(1<<20),b''): h.update(block)
  data.seek(start)
  return client_part('signing').signature_header(HERE,None,digest=h.hexdigest())
 except Exception:
  with contextlib.suppress(Exception): data.seek(start)
  return {}
def _request(cfg,data,timeout,length=None):
 headers={**auth_headers(cfg),'Content-Type':'application/json'}
 if length is not None: headers['Content-Length']=str(length)  # required when data is a file object
 headers.update(_save_signature(data))
 return _open(urllib.request.Request(cfg['url'].rstrip('/')+'/remote/rpc',data=data,headers=headers),timeout)
PART_SIZE=32*1024*1024       # one request per part: under the body cap of a proxy such as Cloudflare (100 MiB)
PART_THRESHOLD=64*1024*1024  # larger files go up in parts when the hub supports it
def _retrying(call,label):
 for attempt in range(len(RETRY_DELAYS)+1):
  try: return call()
  except TransientError as e:
   if attempt==len(RETRY_DELAYS): raise RuntimeError(f'{label} failed after {attempt+1} attempts: {e}') from e
   log(f'{label} failed ({e}); retrying in {RETRY_DELAYS[attempt]}s ({attempt+1}/{len(RETRY_DELAYS)})'); time.sleep(RETRY_DELAYS[attempt])
def api(op,_retries=True,_timeout=60,**args):
 cfg=load(CONFIG); body=json.dumps({'op':op,'args':args}).encode()
 if not _retries:
  try: return _request(cfg,body,_timeout)
  except TransientError as e: raise RuntimeError(str(e)) from e
 return _retrying(lambda:_request(cfg,body,_timeout),op)
_NO_ARG=set()
_NO_DELTA=set()  # hub addresses that answered blob_signature with Unknown operation: this run sends and fetches whole files there
def api_opt(op,optional,**args):
 """Call `op` with optional arguments newer hubs understand; if this hub rejects one, drop it and remember."""
 extra={k:v for k,v in optional.items() if (op,k) not in _NO_ARG}
 try: return api(op,**args,**extra)
 except RuntimeError as e:
  bad=[k for k in extra if "unexpected keyword argument '"+k+"'" in str(e)]
  if not bad: raise
  _NO_ARG.update((op,k) for k in bad); return api_opt(op,optional,**args)

def pid_alive(pid):
 if os.name=='nt':  # os.kill(pid,0) would terminate the process on Windows
  import ctypes
  handle=ctypes.windll.kernel32.OpenProcess(0x1000,False,pid)
  if not handle: return False
  code=ctypes.c_ulong(); ok=ctypes.windll.kernel32.GetExitCodeProcess(handle,ctypes.byref(code)); ctypes.windll.kernel32.CloseHandle(handle)
  return bool(ok) and code.value==259
 try: os.kill(pid,0)
 except ProcessLookupError: return False
 except PermissionError: return True
 return True
class SyncBusy(RuntimeError):
 """Another sync holds this project folder's lock (.path), for instance a second client on this computer working on the same folder."""
 def __init__(self,message,path=None): super().__init__(message); self.path=path
def process_start(pid):
 """When this process started, as text that stays the same while it runs and that a later process with the same number does not share: the
 boot and the start tick on Linux, the start time on Windows and macOS. '' when the system does not say."""
 try:
  if sys.platform.startswith('linux'):
   return Path('/proc/sys/kernel/random/boot_id').read_text().strip()+':'+Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
  if os.name=='nt':
   import ctypes
   handle=ctypes.windll.kernel32.OpenProcess(0x1000,False,pid)
   if not handle: return ''
   t=[ctypes.c_ulonglong() for _ in range(4)]; ok=ctypes.windll.kernel32.GetProcessTimes(handle,*(ctypes.byref(x) for x in t)); ctypes.windll.kernel32.CloseHandle(handle)
   return str(t[0].value) if ok else ''
  return subprocess.run(['ps','-o','lstart=','-p',str(pid)],capture_output=True,text=True,timeout=10,env={**os.environ,'LC_ALL':'C'}).stdout.strip()
 except Exception: return ''
def process_age(pid):
 """Seconds since this process started, or None: how a lock without a note of its holder's start (an older client's) is told from a reused number."""
 try:
  if sys.platform.startswith('linux'): return float(Path('/proc/uptime').read_text().split()[0])-int(Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19])/os.sysconf('SC_CLK_TCK')
  if os.name=='nt': return time.time()-(int(process_start(pid))/1e7-11644473600)
  return time.time()-time.mktime(time.strptime(process_start(pid)))
 except Exception: return None
def lock_left(path):
 """Whether a sync.lock was left behind: its process is gone, or its number now belongs to a process that started after the lock was made (a
 crash or power cut, then a restart). The note beside it (sync.lock.owner) says when its holder started; sync.lock itself keeps only the number,
 as older clients read it. An unreadable lock counts as left after a minute."""
 try:
  made=path.stat(); text=path.read_text().strip()
 except FileNotFoundError: return True
 except OSError: return False
 try: pid=int(text)
 except ValueError: return time.time()-made.st_mtime>=60
 if not pid_alive(pid): return True
 now=process_start(pid)
 with contextlib.suppress(OSError,ValueError,AttributeError):
  note=load(path.with_name(path.name+'.owner'))
  if note.get('pid')==pid and note.get('lock')==[made.st_ino,made.st_mtime_ns] and note.get('start') and now: return note['start']!=now
 age=process_age(pid)
 return age is not None and time.time()-made.st_mtime-age>600   # ten minutes of doubt: a clock set right after the start must not free a held lock
class Lock:
 def __init__(self,root): self.path=root/'.aihub'/'sync.lock'; self.note=self.path.with_name('sync.lock.owner')
 def __enter__(self):
  for attempt in range(2):
   try: self.fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
   except FileExistsError:
    if not lock_left(self.path): break
    log('Removing stale sync lock left by a process that is no longer running')
    for left in (self.note,self.path): left.unlink(missing_ok=True)
    continue
   os.write(self.fd,str(os.getpid()).encode())
   with contextlib.suppress(OSError):
    made=os.stat(self.path); save(self.note,{'pid':os.getpid(),'start':process_start(os.getpid()),'lock':[made.st_ino,made.st_mtime_ns]})
   return self
  raise SyncBusy('Another sync is running (see '+str(self.path)+').',self.path)
 def __exit__(self,*args):
  os.close(self.fd)
  with contextlib.suppress(OSError): self.note.unlink()
  self.path.unlink()

MERGE_LIMIT=2*1024*1024  # files larger than this, or not UTF-8 text, are never merged: both sides changing one is a conflict to settle by hand

ASKING=('permission_prompt','elicitation_dialog')  # Claude Notification types that wait for the user's answer; idle_prompt only means the turn ended
SAVE_LEFT_OUT={}   # {path: why}: the files this run's last save had to leave out (aihubclient/projects.py push)
STATUS_HOOKS=('claude-notify','claude-tool','opencode-status','claude-ask','opencode-ask')  # status-only hook modes: they report and never push; the last two (aihub-1.96.0) wait for an answer from the hub

def agent_config():
 try: conf=load(AGENT_CONFIG)
 except FileNotFoundError: return {'projects':{}}
 except ValueError as e: raise RuntimeError(f'{AGENT_CONFIG} is damaged and cannot be read ({e})') from e
 if isinstance(conf,dict) and any(isinstance(conf.get(k),dict) for k in ('tasks','handoffs','alerts','backups')): conf.setdefault('projects',{})   # aihub-1.106.0: a file a person began by hand, as SETUP.md shows it
 if not isinstance(conf,dict) or not isinstance(conf.get('projects'),dict): raise RuntimeError('agent.json needs a "projects" object')
 return conf
class _Here:
 """This program as an object for the aihubclient modules: each attribute is read from the live globals (main() changes CONFIG, tests patch
 functions), whatever name the program was loaded under (__main__, aihub, or a test's own)."""
 def __getattr__(self,name):
  try: return globals()[name]
  except KeyError: raise AttributeError(name) from None
 def __setattr__(self,name,value): globals()[name]=value
HERE=_Here()
def prompt_tasks():
 """The prompt-handoff module (aihubclient/tasks.py, installed by `update` since aihub-1.15), or None where it is not installed here."""
 here=str(Path(__file__).resolve().parent)
 if here not in sys.path: sys.path.insert(0,here)
 try: from aihubclient import tasks
 except ImportError: return None
 return tasks
def skills_module():
 """The skill-sync module (aihubclient/skills.py, installed by `update` since aihub-1.16), or None where it is not installed here."""
 here=str(Path(__file__).resolve().parent)
 if here not in sys.path: sys.path.insert(0,here)
 try: from aihubclient import skills
 except ImportError: return None
 return skills
def sync_skills():
 """Receiver: install and update the hub skills this computer follows (aihubclient/skills.py). A fault there is logged, never fatal."""
 mod=skills_module()
 if not mod: return
 try:
  for line in mod.sync(HERE): log('AI Hub skills: '+line)
 except (RuntimeError,OSError) as e: log('skill sync: '+str(e))
 except Exception as e: log('skill sync: '+repr(e))

def client_part(name):
 """A module of this client in aihubclient/ beside this program (projects, agents, kit, receiver, tasks, ...). A computer that has this program
 without its modules (a lone download of aihub.py, or an update by a client before aihub-1.12, which skips package files) fetches the missing ones
 from the hub once, when it already has a key: the same client version only, each checked against the hub's SHA-256 and compiled before it is
 written. Without a key it says where to get the whole client (lone_message)."""
 here=Path(__spec__.origin if __spec__ and __spec__.origin else __file__).resolve().parent   # the real folder, also while tests move __file__
 if str(here) not in sys.path: sys.path.insert(0,str(here))
 try: return importlib.import_module(PACKAGE_DIR+'.'+name)
 except ModuleNotFoundError as e:   # this module, or one it imports from aihubclient/ (aihub-1.57.0 split some modules in parts)
  if e.name!=PACKAGE_DIR and not str(e.name).startswith(PACKAGE_DIR+'.'): raise
 fetch_parts(here); importlib.invalidate_caches()
 return importlib.import_module(PACKAGE_DIR+'.'+name)
def has_key():
 """Whether this computer already has its hub key. setup writes the address alone first (aihubclient/signin.py), so a config can be there without one."""
 try: return bool(load(CONFIG).get('token'))
 except (OSError,ValueError,AttributeError): return False
def lone_message():
 """What to do with an aihub.py that came without its aihubclient folder on a computer with no key yet: nothing can be fetched from the hub without one."""
 return ('this is aihub.py on its own, and it needs the aihubclient folder that comes with it. Open the portal at '+SETUP_URL['default'].rstrip('/')+'/, go to Connect devices, '
         'Add a computer, press Download the client (ZIP), unzip all of it into one folder, and run setup from that folder. A key ZIP works the same way: unzip all of it and run setup there.')
def fetch_parts(here):
 """Write the aihubclient/ modules of this client version that are missing here, from the hub (see client_part). Nothing that exists is replaced."""
 if not has_key(): raise RuntimeError(lone_message())
 r=api('client_files',have=local_client_files(here))
 if r.get('client')!=CLIENT: raise RuntimeError(f'This client ({CLIENT}) is missing its aihubclient/ folder and the hub carries {r.get("client") or "another version"}: run aihub.py update')
 signed=signed_updates()
 if signed: signed.check(HERE,{n:f['sha256'] for n,f in r['files'].items() if n in UPDATE_FILES or package_name_ok(n)})
 staged={}
 for name,f in r['files'].items():
  if not package_name_ok(name) or 'text' not in f or (here/name).exists(): continue
  data=f['text'].encode('utf-8')
  if hashlib.sha256(data).hexdigest()!=f['sha256']: raise RuntimeError(name+' arrived damaged; nothing was changed')
  if name.endswith('.py'):
   try: compile(f['text'],name,'exec')
   except SyntaxError as e: raise RuntimeError(f'{name} from the hub does not compile ({e}); nothing was changed') from e
  staged[name]=data
 if not staged: raise RuntimeError('The hub has no aihubclient/ modules for this client: run aihub.py update')
 install_files(here,staged); log('Fetched the client modules that were missing here: '+', '.join(sorted(staged)))
# ---- Moved to aihubclient/ (client aihub-1.17.0 onward). Each name in FORWARDED is made below by _forward: it loads its module and passes
# this program, so commands, hooks, modelswitch.py and tests still find every name here, and tests can patch it here.
FORWARDED={
 'sync_rules':'folder_state check_restored',
 'projects':('shell_note project_rule root_at safe_name local_path plan_changes preview scan write_checkpoint_body already_applied upload_blobs '
   'send_checkpoint push settle_pending finish_pending merge3 sync push_merging fetch_file pull after_restore repair folder_plan link headless_set unlink '
   'checks_set'),
 'delta':'delta_signature delta_matches delta_encode delta_upload delta_locate delta_download',
 'agents':'report_status agent_of status_hook remember_conversation hook bridge_task_id tag_task_save relay_answer mcp_bridge mcp_wants_signature own_codex_notify codex_notify_set codex_mcp_add install answers_part hook_command opencode_plugin_put',
 'token_usage':'report_tokens send_tokens read_new_lines iso_time usage_entry day_totals claude_tokens codex_tokens backfill_tokens',
 'kit':('kit_folder pinned_kit_project pin_kit_project find_kit update_kit kit_plugin has_project_kit plugin_folder '
   'install_bundled run_installer kit_rel'),
 'conversations':('conversation_resume_days conversation_folders conversation_title conversation_agent_title conversation_entries '
   'report_conversations conversation_dropped conversation_fresh_task'),
 'cli_parser':'build_parser split_verb',
 'cli':'push_agent doctor',
 'agent_catalog':'agent_catalog report_agent_models',
 'signin':'_signin_post hub_url_problem device_signin rotate_key',
 'transfer':'_put_blob _put_parts _download _fetch_blob',
 'agent_keys':'agent_of_run hook_agent agent_keys_wanted agent_keys_ensure',
 'signing':'signing_register signature_header',
 'wake':'report_wake',
 'undo_back':'report_undo undo_tick',
 'unsaved':'unsaved_tick',
 'app_errors':'app_errors_tick',
 'break_in':'break_in_tick',
 'tool_list':'report_tools',
 'receiver':('command_list receiver_python receiver_argv receiver_spawn run_commands project_root update_by_itself update_task usage_backfill_task '
   'handle_task check_task scope_prefix agent agent_locked agent_loop start_anew restart_receiver apply_modes split_command install_agent'),
 'receiver_desktop':('receiver_options receiver_gui_env receiver_message close_note receiver_can_ask alert_options receiver_notice '
   'show_alerts'),
 'receiver_state':'agent_settings',
 'receiver_handoffs':'handoff_report handoff_waiting receive_handoff sync_busy wait_for_folder announce_handoffs announce_tasks',
}
def _forward(module,name):
 """A function named `name` that runs aihubclient/<module>.py's own `name` with this program as its first argument."""
 def call(*args,**kwargs): return getattr(client_part(module),name)(HERE,*args,**kwargs)
 call.__name__=call.__qualname__=name; call.__doc__=f'aihubclient/{module}.py: {name}(hub, ...)'
 return call
for _module,_names in FORWARDED.items():
 for _name in _names.split(): globals()[_name]=_forward(_module,_name)
del _module,_names,_name
# Secrets stay on computers (aihub-1.39.0, hub 1.99.0, aihubclient/secrets_local.py): a run's environment gets the names its project lists,
# filled from this computer's own store; the values never go to the hub.
def secret_env(project,use='',agent=''): return client_part('secrets_local').environ(HERE,project,use,agent)
def secret_scrub(text,values): return client_part('secrets_local').scrub(text,values)
def secrets_guard(root,paths): return client_part('secrets_local').guard(HERE,root,paths)
def secrets_in(text): return client_part('secrets_local').guard_text(HERE,text)
def backups_auto():
 """Receiver (aihub-1.54.0): when this computer chose `aihub.py backups auto`, fetch new off-disk copies and re-check kept ones
 (aihubclient/backups.py). A fault is logged, never fatal."""
 try:
  for line in client_part('backups').auto_tick(HERE): log('AI Hub backups: '+line)
 except Exception as e: log('AI Hub backups: '+str(e)[:300])
def worker_stack_tick():
 """Receiver (aihub-1.66.0, hub 1.136.0): on a computer that runs Docker workers, start the stack folder and worker image update in its own
 process (aihubclient/worker_stack.py). A fault is logged, never fatal."""
 try: client_part('worker_stack').tick(HERE)
 except Exception as e: log('OpenCode stack update: '+str(e)[:300])
def preview_line_tick():
 """Receiver (aihub-1.94.0, hub 1.246.0): while a preview runs here that this computer's owner lets people open on other devices, keep the one
 waiting call to the hub going (aihubclient/preview_line.py). A fault is logged, never fatal."""
 try: client_part('preview_line').tick(HERE)
 except Exception as e: log('Previews on other devices: '+(str(e) or repr(e))[:200])
def find_line_tick():
 """Receiver (aihub-1.99.0, hub 1.280.0): while `aihub.py find on` or `talks on` (aihub-1.107.0) holds here, keep the one waiting call going through which the portal asks for a search of
 this computer's conversations (aihubclient/talk_find.py). A fault is logged, never fatal."""
 try: client_part('talk_find').tick(HERE)
 except Exception as e: log('Find a conversation: '+(str(e) or repr(e))[:200])
def report_docker_stacks(force=False):
 """Receiver, at check-in (aihub-1.78.0, hub 1.153.0): where Docker is installed, tell the hub so, and where this computer's owner turned on
 Docker deploys (aihub.py deploys docker on), its Compose stacks as deploy candidates (aihubclient/docker_deploy.py). Never fatal."""
 try: return client_part('docker_deploy').report(HERE,force)
 except Exception as e: log('Docker stacks here: '+str(e)[:300])
def report_local_ai(force=False):
 """Receiver, at check-in (aihub-1.72.0, hub 1.144.0): when the hub's owner allows it and agent.json doesn't say "look_for_ai": false, look for
 GPUs and model services on this computer only and tell the hub (aihubclient/local_ai.py). A fault is logged, never fatal."""
 try: return client_part('local_ai').report(HERE,force)
 except Exception as e: log('Looking for AI here: '+repr(e)[:200])
def report_secrets(force=False):
 try: return client_part('secrets_local').report(HERE,force)
 except Exception as e: log('Secrets: '+repr(e)[:200])
def undo_keep(root,agent='',why='prompt',*more):
 """aihub-1.98.0: keep this moment of a project folder on this computer, so it can be had back (aihubclient/undo.py). Never fails, and never holds an agent up for long."""
 with contextlib.suppress(Exception): return client_part('undo').quietly(HERE,root,agent,why,*more)
SCOPE_PREFIX=None  # cached: the systemd-run words that start a receiver helper outside the service's cgroup ([] where none is needed or possible)
CGROUP_FILE=Path('/proc/self/cgroup')
BUSY_POLL=15; BUSY_LIMIT=6*3600  # a handoff whose folder another sync holds waits for it, checking every BUSY_POLL s, at most BUSY_LIMIT s
QUESTION_WAIT=900; QUESTION_CHECK=20  # a desktop question comes down after QUESTION_WAIT s with no answer; every QUESTION_CHECK s it looks whether what it asks about still waits here (aihub-1.33.0)
def main():
 """aihub.py's verbs live in aihubclient/cli.py. When that module cannot be loaded here (a lone aihub.py whose hub carries another client
 version), a bare `aihub.py update` still runs, so a computer can always bring its client back whole (client aihub-1.57.0)."""
 global CONFIG,AGENT_CONFIG
 argv=sys.argv[1:]; i=argv.index('--config') if '--config' in argv else -1
 path=argv[i+1] if 0<=i<len(argv)-1 else next((a.split('=',1)[1] for a in argv if a.startswith('--config=')),'')
 if path:
  CONFIG=Path(path).expanduser().resolve(); AGENT_CONFIG=CONFIG.with_name('agent.json')
  os.environ['AIHUB_CONFIG']=str(CONFIG)  # imported modelswitch/aihub must use the same device connection
 try: cli=client_part('cli')
 except Exception:
  if [a for a in argv if a not in ('--config',path) and not a.startswith('--config=')]!=['update'] or not has_key(): raise
  log('The aihubclient folder could not be loaded here: updating the client by itself'); update(); return
 cli.main(HERE,argv)
if __name__=='__main__':
 try: main()
 except Exception as e:
  print('AI Workspace:',str(e),file=sys.stderr); sys.exit(1)
