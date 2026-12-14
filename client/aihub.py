#!/usr/bin/env python3
"""AI Workspace client. Python 3.10+, standard library only."""
import argparse, base64, contextlib, importlib, fnmatch, getpass, hashlib, http.client, io, json, os, platform, re, shlex, shutil, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path
CONFIG=Path(os.environ['AIHUB_CONFIG']) if os.environ.get('AIHUB_CONFIG') else Path.home()/'.config'/'ai-hub'/'config.json'
AGENT_CONFIG=CONFIG.with_name('agent.json')  # per-device: which local folder and commands each project may use. The hub never supplies either.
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
   with os.fdopen(fd,'wb') as f: f.write(data)
  except Exception:
   with contextlib.suppress(OSError): tmp.unlink()
   raise
 else: tmp.write_bytes(data)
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
 pin=client_pin()
 if pin: info['client_pin']=pin   # the hub then sends no update notice and Update all computers leaves this client alone
 return info
CLIENT='aihub-1.54.2'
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
def agent_catalog():
 """The agents installed here, each with its name, the models it offers here and whether it can run a task with nobody there, for the board's
 leader and worker lists (hub 1.64.0): {"claude": {"name": "Claude Code", "models": ["opus", ...], "unattended": true}, ...}. Names and model ids
 only, never paths, keys or settings. Kept within the hub's limits (40 agents, 400 models each, 2000 in all). Best effort: {} without
 modelswitch.py."""
 here=str(Path(__file__).resolve().parent)
 try:
  sys.path.insert(0,here)
  import modelswitch
  conf=modelswitch.load_config(); out={}; total=0
  for k,spec,_ in modelswitch.detect(conf):
   if not isinstance(k,str) or not AGENT_KEY.fullmatch(k) or len(out)>=40: continue
   models=[]
   with contextlib.suppress(Exception):
    for m in modelswitch.list_models(spec) or []:
     m=str(m).strip()
     if m and len(m)<=120 and m.isprintable() and m not in models and len(models)<400 and total+len(models)<2000: models.append(m)
   total+=len(models)
   unattended=False
   with contextlib.suppress(Exception): unattended=bool(modelswitch.headless_argv(spec,{'agent':k,'model':''},''))
   name=''.join(ch for ch in str(spec.get('name') or k) if ch.isprintable())[:60].strip()
   out[k]={'name':name,'models':models,'unattended':unattended}
  return out
 except Exception: return {}
 finally:
  with contextlib.suppress(ValueError): sys.path.remove(here)
def report_agent_models(force=False):
 """Tell the hub which agents and models this computer has (agent_models_report, hub 1.64.0). Looks again at most once an hour (listing OpenCode's
 models runs `opencode models`), and sends when the list changed or a day has passed; force (enrollment) sends now. Quiet for a day on a hub
 older than 1.64.0. Never raises: the receiver goes on either way. Returns what was sent, or None."""
 try:
  path=CONFIG.with_name('agent-models.json'); now=time.time()
  try: st=load(path) if path.exists() else {}
  except (ValueError,OSError): st={}
  if not isinstance(st,dict): st={}
  if not force and (now<st.get('quiet_until',0) or now-st.get('looked',0)<3600): return None
  cat=agent_catalog(); digest=hashlib.sha256(json.dumps(cat,sort_keys=True).encode()).hexdigest()
  st['looked']=now; sent=None
  if force or digest!=st.get('digest') or now-st.get('sent',0)>86400:
   try:
    api('agent_models_report',_retries=False,_timeout=30,agents=cat)
    st.update(digest=digest,sent=now); st.pop('quiet_until',None); sent=cat
   except RuntimeError as e:
    if 'Unknown operation' in str(e): st['quiet_until']=now+86400
    else: st['looked']=0; log('Could not report the agents on this computer: '+str(e)[:200])
  save(path,st)
  return sent
 except Exception as e:
  with contextlib.suppress(Exception): log('Could not report the agents on this computer: '+str(e)[:200])
  return None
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
 report_agent_models(force=True)   # hub 1.64.0: every agent here with its models, for the board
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
  if (here/name).exists(): (dest/name).parent.mkdir(parents=True,exist_ok=True); shutil.copy2(here/name,dest/name)
 if not dest.exists(): return
 os.utime(dest)
 for old in sorted((d for d in root.iterdir() if d.is_dir()),key=lambda d:d.stat().st_mtime,reverse=True)[KEEP_VERSIONS:]: shutil.rmtree(old,ignore_errors=True)
def client_versions(here):
 root=here/'.client-versions'
 return [d.name for d in sorted(root.iterdir(),key=lambda d:d.stat().st_mtime,reverse=True) if d.is_dir()] if root.is_dir() else []
def install_files(here,staged):
 """Write staged {name: bytes} next to this program, each through a .new file, keeping the old one as <name>.bak."""
 for name,data in staged.items():
  target=here/name; target.parent.mkdir(parents=True,exist_ok=True); tmp=target.with_name(target.name+'.new'); tmp.write_bytes(data)
  if target.exists():
   shutil.copy2(target,target.with_name(target.name+'.bak'))
   if os.name!='nt': tmp.chmod(target.stat().st_mode & 0o777)
  os.replace(tmp,target)
def rollback(version=''):
 """Put back the files of a version saved by `update` (the newest when none is named). The replaced files are saved first, so a rollback can be undone."""
 here=Path(__file__).resolve().parent; versions=client_versions(here)
 if not versions: raise RuntimeError('No earlier client version is saved here')
 version=version or versions[0]
 if version not in versions: raise RuntimeError('Saved versions: '+', '.join(versions)+'; there is no '+version)
 src=here/'.client-versions'/version; staged={f.relative_to(src).as_posix():f.read_bytes() for f in src.rglob('*') if f.is_file()}
 for name,data in staged.items():
  if name not in UPDATE_FILES and not package_name_ok(name): raise RuntimeError('Saved version holds an unexpected file: '+name)
  try:
   text=data.decode('utf-8')
   if name.endswith('.py'): compile(text,name,'exec')
  except (SyntaxError,UnicodeDecodeError) as e: raise RuntimeError(f'{name} in saved version {version} does not compile ({e}); nothing was changed') from e
 save_version(here,list(staged)); install_files(here,staged)
 keep=keep_part()
 if keep: keep.forget(here)   # these are the hub's files of that version, not changes made here: the next update replaces them as before
 print('Rolled back to '+version+': '+', '.join(sorted(staged))); return True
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
  rollback(version)
 conf=agent_config(); conf['pin_client']=version; save(AGENT_CONFIG,conf)
 with contextlib.suppress(Exception): api('device_register',_retries=False,_timeout=20,info=device_info())   # tell the hub now, not at the next check-in
 print(f'This computer stays on {version}. Run aihub.py update --unpin to follow the hub again.'); return version
def unpin_client():
 conf=agent_config(); was=conf.pop('pin_client',None); save(AGENT_CONFIG,conf)
 with contextlib.suppress(Exception): api('device_register',_retries=False,_timeout=20,info=device_info())
 print(('No longer pinned to '+str(was) if was else 'This computer was not pinned')+'. Run aihub.py update to install the client the hub carries.'); return bool(was)
def update(check=False,restart=True,prefer=''):
 """Install the client programs the hub carries next to this one (aihub.py, modelswitch.py and the aihubclient/ modules they load).
 Each file is verified against the hub's SHA-256 and must compile before anything is replaced; the old files are kept as <name>.bak and in
 .client-versions/<version>/ (newest 3 versions, see `update --rollback`). Returns True when something was (or, with check, would be) replaced.
 Changes made to these files on this computer are kept (aihubclient/keep_changes.py): merged with the hub's where they touch other lines;
 where both changed the same lines nothing is replaced until you choose, for those files, prefer 'mine' (--keep-mine) or 'hub' (--take-hub).
 The hub's copy comes from the hub project itself: whoever can change that project decides what runs here, so protect it in the portal."""
 here=Path(__file__).resolve().parent
 try: r=api('client_files',have=local_client_files(here))
 except RuntimeError as e:
  if 'Unknown operation' in str(e): raise RuntimeError('This hub is older than client updates: copy client/aihub.py and client/modelswitch.py from the hub project by hand') from e
  raise
 files={n:f for n,f in r['files'].items() if n in UPDATE_FILES or package_name_ok(n)}  # never a file name the hub made up
 new={n:f for n,f in files.items() if 'text' in f}
 keep=keep_part()
 same={n:(here/n).read_bytes() for n in files if n not in new and (here/n).is_file()}   # the hub has these exactly as they are here
 if not new:
  if keep and not check and not (here/keep.BASE_DIR).is_dir(): keep.record(here,same)   # the base the next update compares with
  print('AI Hub client is up to date ('+(r.get('client') or CLIENT)+')'); return False
 pin=client_pin()
 if pin: print(f'This computer stays on {pin} (agent.json "pin_client"); the hub carries {r.get("client") or "a newer client"}. Run aihub.py update --unpin to follow the hub again.'); return False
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
 save_version(here,list(write)); install_files(here,write)
 if keep: keep.record(here,{**same,**staged})   # the hub's own files, never the merged ones
 print('Updated to '+(r.get('client') or 'the hub version')+': '+', '.join(sorted(write))+' (previous files kept as .bak and in .client-versions/; `update --rollback` restores them)'
       +(f'. Changes made here were merged into '+', '.join(sorted(merged)) if merged else '')+(f'. Kept this computer\'s '+', '.join(sorted(kept)) if kept else ''))
 if restart:
  # The new code tells the hub its version and how each agent opens here; a running receiver keeps the old code until restarted.
  with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run([sys.executable,str(here/'aihub.py'),'--config',str(CONFIG),'enroll'],timeout=120)
  if sys.platform.startswith('linux') and shutil.which('systemctl'):
   with contextlib.suppress(OSError,subprocess.SubprocessError): subprocess.run(['systemctl','--user','try-restart','aihub-agent.service'],timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  elif sys.platform=='win32': print('Restart the receiver to use it: sign out and in, or end its pythonw process and run: aihub.py install agent')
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
def auth_headers(cfg): return {'Authorization':'Bearer '+cfg['token'],'User-Agent':USER_AGENT,'X-AIHub-Fingerprint':fingerprint()}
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
def _request(cfg,data,timeout,length=None):
 headers={**auth_headers(cfg),'Content-Type':'application/json'}
 if length is not None: headers['Content-Length']=str(length)  # required when data is a file object
 return _open(urllib.request.Request(cfg['url'].rstrip('/')+'/remote/rpc',data=data,headers=headers),timeout)
def _put_blob(cfg,path,h,timeout,project=''):
 """Stream one file as raw bytes (no base64, no JSON). The hub checks the bytes against the hash in the URL. ?project names the project
 this upload is for, so a project the portal exempted from the file-size limits may exceed the default per-file cap."""
 if not valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 with open(path,'rb') as f:
  headers={**auth_headers(cfg),'Content-Type':'application/octet-stream','Content-Length':str(os.fstat(f.fileno()).st_size)}
  url=cfg['url'].rstrip('/')+'/remote/blob/'+h+(('?project='+urllib.parse.quote(project)) if project else '')
  return _open(urllib.request.Request(url,data=f,headers=headers,method='PUT'),timeout)
PART_SIZE=32*1024*1024       # one request per part: under the body cap of a proxy such as Cloudflare (100 MiB)
PART_THRESHOLD=64*1024*1024  # larger files go up in parts when the hub supports it
def _put_parts(cfg,path,h,project,label=''):
 """Upload one large file as numbered parts and finish it. The hub is asked first which parts it already holds, so an interrupted upload
 continues where it stopped. Returns False when the hub predates uploads in parts (the caller then sends the file in one request)."""
 if not valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 size=path.stat().st_size; parts=max(1,-(-size//PART_SIZE))
 try: state=api('blob_parts',hash=h)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): return False
  raise
 if state.get('complete'): return True
 have=set(state.get('have',[])) if state.get('parts')==parts else set()
 if have: log(f'{label}: resuming, {len(have)} of {parts} part(s) already on the hub')
 base=cfg['url'].rstrip('/')+'/remote/blob/'+h+'?project='+urllib.parse.quote(project)+f'&parts={parts}'
 with open(path,'rb') as f:
  for seq in range(parts):
   if seq in have: continue
   f.seek(seq*PART_SIZE); data=f.read(PART_SIZE)
   req=lambda: _open(urllib.request.Request(base+f'&part={seq}&sha='+hashlib.sha256(data).hexdigest(),data=data,headers={**auth_headers(cfg),'Content-Type':'application/octet-stream'},method='PUT'),600)
   _retrying(req,f'upload {label} part {seq+1}/{parts}')
 api('blob_finish',_timeout=min(3600,120+(size>>20)),hash=h)
 return True
def _download(cfg,h,dest,timeout=300,part=None):
 """Stream a blob to `dest`, verifying its hash on the fly. Raises Unsupported if the hub has no blob endpoint. The bytes go to `part` first
 (default: dest + '.part'), which a network failure leaves in place: the next attempt asks the hub for the rest only (an HTTP Range), so a cut
 connection or a restarted service resumes a large download instead of starting it again. A hub without ranges sends the whole file."""
 if not valid_hash(h): raise RuntimeError('Invalid blob hash: '+repr(h))
 dest=Path(dest); part=Path(part) if part else dest.with_name(dest.name+'.part')
 headers=dict(auth_headers(cfg)); have=0
 with contextlib.suppress(OSError): have=part.stat().st_size
 if have: headers['Range']=f'bytes={have}-'
 req=urllib.request.Request(cfg['url'].rstrip('/')+'/remote/blob/'+h,headers=headers)
 digest=hashlib.sha256()
 try:
  with urllib.request.urlopen(req,timeout=timeout) as r:
   resume=bool(have) and getattr(r,'status',200)==206 and str(r.headers.get('Content-Range','')).startswith(f'bytes {have}-')
   whole=str(r.headers.get('Content-Range','')).rpartition('/')[2] if resume else str(r.headers.get('Content-Length') or '')
   total=int(whole) if whole.isdigit() else None  # the file's full size, when the hub says it
   if resume:
    log(f'Resuming a download at {have>>20} MiB')
    with open(part,'rb') as old:
     for block in iter(lambda:old.read(1<<20),b''): digest.update(block)
   with open(part,'ab' if resume else 'wb') as out:
    for block in iter(lambda:r.read(1<<20),b''): digest.update(block); out.write(block)
 except urllib.error.HTTPError as e:
  if e.code==416 and have:  # the part already holds every byte, or is longer than the file
   e.close()
   if sha256_file(part)==h: os.replace(part,dest); return
   part.unlink(missing_ok=True); raise TransientError('partial download did not match; starting it again') from e
  if e.code in (403,404,405): e.close(); raise Unsupported('no blob endpoint') from e
  raise _fail(e) from e
 except (urllib.error.URLError,socket.timeout,TimeoutError,ConnectionError,http.client.HTTPException) as e:
  raise TransientError('network error: '+str(e)) from e
 got=part.stat().st_size
 if total is not None and got<total:  # the answer ended early without an error (a hub restart, a dropped line): keep it, ask for the rest
  raise TransientError(f'the download was cut off at {got>>20} of {total>>20} MiB')
 if digest.hexdigest()!=h:
  part.unlink(missing_ok=True)
  if resume: raise TransientError('resumed download did not match; starting it again')
  raise RuntimeError('Download checksum mismatch')
 os.replace(part,dest)
def _fetch_blob(cfg,h,dest,label,part=None):
 """_download with retries, for a file that takes hours on a slow line: each round of tries that got further starts the count of retries
 over, so the download survives any number of cuts (a hub restart, a dropped connection) and only gives up when a round brings nothing."""
 part=Path(part) if part else Path(dest).with_name(Path(dest).name+'.part')
 def have():
  try: return part.stat().st_size
  except OSError: return 0
 while True:
  before=have()
  try: return _retrying(lambda:_download(cfg,h,dest,part=part),label)
  except RuntimeError:
   if have()<=before: raise
   log(f'{label}: the connection keeps dropping, but the download got further ({have()>>20} MiB so far); going on')
def _retrying(call,label):
 for attempt in range(len(RETRY_DELAYS)+1):
  try: return call()
  except TransientError as e:
   if attempt==len(RETRY_DELAYS): raise RuntimeError(f'{label} failed after {attempt+1} attempts: {e}') from e
   log(f'{label} failed ({e}); retrying in {RETRY_DELAYS[attempt]}s ({attempt+1}/{len(RETRY_DELAYS)})'); time.sleep(RETRY_DELAYS[attempt])
SIGNIN_WAIT=900  # longest wait for approval in the portal; the hub's codes expire sooner (10 minutes)
def _signin_post(url,path,body):
 """POST JSON to the hub's device sign-in endpoint (no key yet). Returns (HTTP status, JSON answer)."""
 req=urllib.request.Request(url.rstrip('/')+'/oauth/device/'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','User-Agent':USER_AGENT})
 try:
  with urllib.request.urlopen(req,timeout=30) as r: return r.status,json.load(r)
 except urllib.error.HTTPError as e:
  try: data=json.load(e)
  except Exception: data={}
  e.close(); return e.code,(data if isinstance(data,dict) else {})
 except (urllib.error.URLError,socket.timeout,TimeoutError,ConnectionError,http.client.HTTPException) as e: raise TransientError('network error: '+str(e)) from e
def hub_url_problem(url,allow_http=False):
 """'' when this client may use url as its hub, else why not (aihub-1.35.0). HTTPS; plain HTTP to a hub on this computer; with allow_http
 (setup --allow-http) also plain HTTP to one on the local network (a private address or a .local, .lan or .home.arpa name). Never a user name or password."""
 import ipaddress
 u=urllib.parse.urlsplit(url); host=(u.hostname or '').lower()
 if u.username or u.password or u.scheme not in ('http','https') or not host: return 'The hub address must be https://host/path, with no user name or password'
 if u.scheme=='https' or host in ('localhost','127.0.0.1','::1'): return ''
 try: local=ipaddress.ip_address(host).is_private
 except ValueError: local=host.endswith(('.local','.lan','.home.arpa')) or '.' not in host
 if allow_http and local: return ''
 return ('HTTPS is required except for a hub on this computer (localhost)'+('' if allow_http else '; for a hub on your local network, add --allow-http')
         if local or not allow_http else 'Plain HTTP is only allowed to a hub on your local network; use HTTPS')
def device_signin(url):
 """Device sign-in (hub 1.18): ask the hub for this computer's own key. Shows a short code to enter in the portal (Connect devices, Approve a
 new computer), waits for the approval and returns the hub's answer {access_token, device_id, label, mode}. The key comes already bound to this
 computer's signature. Returns None when the hub is older than device sign-in (the caller then asks for a key from the portal)."""
 if not CONFIG.exists(): save(CONFIG,{'url':url})   # machine_id() keeps its fallback seed in this file, and the new key is bound to that seed
 fp=fingerprint(); status,start=_signin_post(url,'code',{'info':device_info(),'fingerprint':fp})
 if status in (401,404,405): return None
 if status!=200 or 'device_code' not in start: raise RuntimeError('Device sign-in failed: '+str(start.get('error_description') or start.get('error') or f'HTTP {status}'))
 print('To connect this computer, open the AI Hub portal at '+url.rstrip('/')+'/ and go to Connect devices, Approve a new computer.')
 print('Enter this code there:\n\n    '+str(start['user_code'])+'\n')
 print(f"The portal shows the computer asking. Approve only if it says {socket.gethostname()} ({'pc-'+fp[:12]}).")
 print('Waiting for approval (Ctrl+C to stop)...',flush=True)
 interval=max(1,int(start.get('interval',5))); deadline=time.time()+min(float(start.get('expires_in',600)),SIGNIN_WAIT)
 while time.time()<deadline:
  time.sleep(interval)
  try: status,r=_signin_post(url,'token',{'device_code':start['device_code'],'fingerprint':fp})
  except TransientError: continue
  if status==200 and str(r.get('access_token','')).startswith('aih_'): return r
  if r.get('error')=='authorization_pending': continue
  if r.get('error')=='slow_down': interval+=5; continue
  raise RuntimeError('Device sign-in stopped: '+str(r.get('error_description') or r.get('error') or f'HTTP {status}'))
 raise RuntimeError('The code expired before it was approved: run setup again')
def api(op,_retries=True,_timeout=60,**args):
 cfg=load(CONFIG); body=json.dumps({'op':op,'args':args}).encode()
 if not _retries:
  try: return _request(cfg,body,_timeout)
  except TransientError as e: raise RuntimeError(str(e)) from e
 return _retrying(lambda:_request(cfg,body,_timeout),op)
def rotate_key():
 """Replace this computer's own hub key (hub 1.51.0): the hub makes a new key with the same name and settings, this saves it in the config in
 place of the old one, and the first call with it lets the hub retire the old key ten minutes later. Called by the agent when the hub asks
 (device_register answers rotate: the owner asked, or the key nears the longest life set in Settings, Security, Key hygiene) and by
 `aihub.py rotate-key`. The new key is written before it is ever used; if that fails the old key keeps working and the hub drops the new one."""
 r=api('key_rotate_own',_retries=False,_timeout=30)
 token=r.get('token') if isinstance(r,dict) else None
 if not isinstance(token,str) or not token: raise RuntimeError('The hub did not return a new key')
 cfg=load(CONFIG); cfg['token']=token; save(CONFIG,cfg)
 with contextlib.suppress(Exception): api('device_register',_retries=False,_timeout=20,info=device_info())   # first use of the new key
 return r.get('label') or 'this computer'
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
class Lock:
 def __init__(self,root): self.path=root/'.aihub'/'sync.lock'
 def __enter__(self):
  for attempt in range(2):
   try: self.fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.write(self.fd,str(os.getpid()).encode()); return self
   except FileExistsError:
    try: pid=int(self.path.read_text().strip())
    except (ValueError,OSError): pid=None
    if pid is not None and pid_alive(pid): break
    if pid is None and time.time()-self.path.stat().st_mtime<60: break
    log('Removing stale sync lock left by a process that is no longer running')
    try: self.path.unlink()
    except FileNotFoundError: pass
  raise SyncBusy('Another sync is running (see '+str(self.path)+').',self.path)
 def __exit__(self,*args): os.close(self.fd); self.path.unlink()







MERGE_LIMIT=2*1024*1024  # files larger than this, or not UTF-8 text, are never merged: both sides changing one is a conflict to settle by hand



ASKING=('permission_prompt','elicitation_dialog')  # Claude Notification types that wait for the user's answer; idle_prompt only means the turn ended
STATUS_HOOKS=('claude-notify','claude-tool','opencode-status')  # status-only hook modes: they report and never push



def agent_config():
 try: conf=load(AGENT_CONFIG)
 except FileNotFoundError: return {'projects':{}}
 if not isinstance(conf.get('projects'),dict): raise RuntimeError('agent.json needs a "projects" object')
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
 from the hub once: the same client version only, each checked against the hub's SHA-256 and compiled before it is written."""
 here=Path(__spec__.origin if __spec__ and __spec__.origin else __file__).resolve().parent   # the real folder, also while tests move __file__
 if str(here) not in sys.path: sys.path.insert(0,str(here))
 try: return importlib.import_module(PACKAGE_DIR+'.'+name)
 except ModuleNotFoundError as e:
  if e.name not in (PACKAGE_DIR,PACKAGE_DIR+'.'+name): raise
 fetch_parts(here); importlib.invalidate_caches()
 return importlib.import_module(PACKAGE_DIR+'.'+name)
def fetch_parts(here):
 """Write the aihubclient/ modules of this client version that are missing here, from the hub (see client_part). Nothing that exists is replaced."""
 if not CONFIG.exists(): raise RuntimeError('This client is missing its aihubclient/ folder: run aihub.py setup, then aihub.py update')
 r=api('client_files',have=local_client_files(here))
 if r.get('client')!=CLIENT: raise RuntimeError(f'This client ({CLIENT}) is missing its aihubclient/ folder and the hub carries {r.get("client") or "another version"}: run aihub.py update')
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
# ---- Moved to aihubclient/ (client aihub-1.17.0): each name below loads its module and passes this program,
# so commands, hooks, modelswitch.py and tests still find it here.
# aihubclient/projects.py
def project_rule(*args,**kwargs): return client_part('projects').project_rule(HERE,*args,**kwargs)
def root_at(*args,**kwargs): return client_part('projects').root_at(HERE,*args,**kwargs)
def safe_name(*args,**kwargs): return client_part('projects').safe_name(HERE,*args,**kwargs)
def local_path(*args,**kwargs): return client_part('projects').local_path(HERE,*args,**kwargs)
def plan_changes(*args,**kwargs): return client_part('projects').plan_changes(HERE,*args,**kwargs)
def preview(*args,**kwargs): return client_part('projects').preview(HERE,*args,**kwargs)
def scan(*args,**kwargs): return client_part('projects').scan(HERE,*args,**kwargs)
def write_checkpoint_body(*args,**kwargs): return client_part('projects').write_checkpoint_body(HERE,*args,**kwargs)
def already_applied(*args,**kwargs): return client_part('projects').already_applied(HERE,*args,**kwargs)
def upload_blobs(*args,**kwargs): return client_part('projects').upload_blobs(HERE,*args,**kwargs)
def send_checkpoint(*args,**kwargs): return client_part('projects').send_checkpoint(HERE,*args,**kwargs)
def push(*args,**kwargs): return client_part('projects').push(HERE,*args,**kwargs)
def settle_pending(*args,**kwargs): return client_part('projects').settle_pending(HERE,*args,**kwargs)
def finish_pending(*args,**kwargs): return client_part('projects').finish_pending(HERE,*args,**kwargs)
def merge3(*args,**kwargs): return client_part('projects').merge3(HERE,*args,**kwargs)
def sync(*args,**kwargs): return client_part('projects').sync(HERE,*args,**kwargs)
def push_merging(*args,**kwargs): return client_part('projects').push_merging(HERE,*args,**kwargs)
def fetch_file(*args,**kwargs): return client_part('projects').fetch_file(HERE,*args,**kwargs)
def pull(*args,**kwargs): return client_part('projects').pull(HERE,*args,**kwargs)
def link(*args,**kwargs): return client_part('projects').link(HERE,*args,**kwargs)
def headless_set(*args,**kwargs): return client_part('projects').headless_set(HERE,*args,**kwargs)
def unlink(*args,**kwargs): return client_part('projects').unlink(HERE,*args,**kwargs)
# aihubclient/delta.py
def delta_signature(*args,**kwargs): return client_part('delta').delta_signature(HERE,*args,**kwargs)
def delta_matches(*args,**kwargs): return client_part('delta').delta_matches(HERE,*args,**kwargs)
def delta_encode(*args,**kwargs): return client_part('delta').delta_encode(HERE,*args,**kwargs)
def delta_upload(*args,**kwargs): return client_part('delta').delta_upload(HERE,*args,**kwargs)
def delta_locate(*args,**kwargs): return client_part('delta').delta_locate(HERE,*args,**kwargs)
def delta_download(*args,**kwargs): return client_part('delta').delta_download(HERE,*args,**kwargs)
# aihubclient/agents.py
def report_status(*args,**kwargs): return client_part('agents').report_status(HERE,*args,**kwargs)
def agent_of(*args,**kwargs): return client_part('agents').agent_of(HERE,*args,**kwargs)
def status_hook(*args,**kwargs): return client_part('agents').status_hook(HERE,*args,**kwargs)
def remember_conversation(*args,**kwargs): return client_part('agents').remember_conversation(HERE,*args,**kwargs)
def hook(*args,**kwargs): return client_part('agents').hook(HERE,*args,**kwargs)
def bridge_task_id(*args,**kwargs): return client_part('agents').bridge_task_id(HERE,*args,**kwargs)
def tag_task_save(*args,**kwargs): return client_part('agents').tag_task_save(HERE,*args,**kwargs)
def mcp_bridge(*args,**kwargs): return client_part('agents').mcp_bridge(HERE,*args,**kwargs)
def install(*args,**kwargs): return client_part('agents').install(HERE,*args,**kwargs)
# aihubclient/token_usage.py
def report_tokens(*args,**kwargs): return client_part('token_usage').report_tokens(HERE,*args,**kwargs)
def send_tokens(*args,**kwargs): return client_part('token_usage').send_tokens(HERE,*args,**kwargs)
def read_new_lines(*args,**kwargs): return client_part('token_usage').read_new_lines(HERE,*args,**kwargs)
def iso_time(*args,**kwargs): return client_part('token_usage').iso_time(HERE,*args,**kwargs)
def usage_entry(*args,**kwargs): return client_part('token_usage').usage_entry(HERE,*args,**kwargs)
def day_totals(*args,**kwargs): return client_part('token_usage').day_totals(HERE,*args,**kwargs)
def claude_tokens(*args,**kwargs): return client_part('token_usage').claude_tokens(HERE,*args,**kwargs)
def codex_tokens(*args,**kwargs): return client_part('token_usage').codex_tokens(HERE,*args,**kwargs)
def backfill_tokens(*args,**kwargs): return client_part('token_usage').backfill_tokens(HERE,*args,**kwargs)
# aihubclient/kit.py
def kit_folder(*args,**kwargs): return client_part('kit').kit_folder(HERE,*args,**kwargs)
def pinned_kit_project(*args,**kwargs): return client_part('kit').pinned_kit_project(HERE,*args,**kwargs)
def pin_kit_project(*args,**kwargs): return client_part('kit').pin_kit_project(HERE,*args,**kwargs)
def find_kit(*args,**kwargs): return client_part('kit').find_kit(HERE,*args,**kwargs)
def update_kit(*args,**kwargs): return client_part('kit').update_kit(HERE,*args,**kwargs)
def kit_plugin(*args,**kwargs): return client_part('kit').kit_plugin(HERE,*args,**kwargs)
def has_project_kit(*args,**kwargs): return client_part('kit').has_project_kit(HERE,*args,**kwargs)
def plugin_folder(*args,**kwargs): return client_part('kit').plugin_folder(HERE,*args,**kwargs)
def install_bundled(*args,**kwargs): return client_part('kit').install_bundled(HERE,*args,**kwargs)
def run_installer(*args,**kwargs): return client_part('kit').run_installer(HERE,*args,**kwargs)
def kit_rel(*args,**kwargs): return client_part('kit').kit_rel(HERE,*args,**kwargs)
# aihubclient/conversations.py (aihub-1.31.0, hub 1.70.0): which conversation each agent carries on next here, and the portal's Start fresh
def conversation_resume_days(*args,**kwargs): return client_part('conversations').conversation_resume_days(HERE,*args,**kwargs)
def conversation_folders(*args,**kwargs): return client_part('conversations').conversation_folders(HERE,*args,**kwargs)
def conversation_title(*args,**kwargs): return client_part('conversations').conversation_title(HERE,*args,**kwargs)
def conversation_agent_title(*args,**kwargs): return client_part('conversations').conversation_agent_title(HERE,*args,**kwargs)
def conversation_entries(*args,**kwargs): return client_part('conversations').conversation_entries(HERE,*args,**kwargs)
def report_conversations(*args,**kwargs): return client_part('conversations').report_conversations(HERE,*args,**kwargs)
def conversation_dropped(*args,**kwargs): return client_part('conversations').conversation_dropped(HERE,*args,**kwargs)
def conversation_fresh_task(*args,**kwargs): return client_part('conversations').conversation_fresh_task(HERE,*args,**kwargs)
# aihubclient/receiver.py
def command_list(*args,**kwargs): return client_part('receiver').command_list(HERE,*args,**kwargs)
def receiver_python(*args,**kwargs): return client_part('receiver').receiver_python(HERE,*args,**kwargs)
def receiver_argv(*args,**kwargs): return client_part('receiver').receiver_argv(HERE,*args,**kwargs)
def receiver_spawn(*args,**kwargs): return client_part('receiver').receiver_spawn(HERE,*args,**kwargs)
def run_commands(*args,**kwargs): return client_part('receiver').run_commands(HERE,*args,**kwargs)
def project_root(*args,**kwargs): return client_part('receiver').project_root(HERE,*args,**kwargs)
def update_task(*args,**kwargs): return client_part('receiver').update_task(HERE,*args,**kwargs)
def usage_backfill_task(*args,**kwargs): return client_part('receiver').usage_backfill_task(HERE,*args,**kwargs)
def handle_task(*args,**kwargs): return client_part('receiver').handle_task(HERE,*args,**kwargs)
def check_task(*args,**kwargs): return client_part('receiver').check_task(HERE,*args,**kwargs)
def checks_set(*args,**kwargs): return client_part('projects').checks_set(HERE,*args,**kwargs)
def receiver_options(*args,**kwargs): return client_part('receiver').receiver_options(HERE,*args,**kwargs)
def receiver_gui_env(*args,**kwargs): return client_part('receiver').receiver_gui_env(HERE,*args,**kwargs)
def receiver_message(*args,**kwargs): return client_part('receiver').receiver_message(HERE,*args,**kwargs)
def close_note(*args,**kwargs): return client_part('receiver').close_note(HERE,*args,**kwargs)
def receiver_can_ask(*args,**kwargs): return client_part('receiver').receiver_can_ask(HERE,*args,**kwargs)
def handoff_report(*args,**kwargs): return client_part('receiver').handoff_report(HERE,*args,**kwargs)
def handoff_waiting(*args,**kwargs): return client_part('receiver').handoff_waiting(HERE,*args,**kwargs)
def receive_handoff(*args,**kwargs): return client_part('receiver').receive_handoff(HERE,*args,**kwargs)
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
def report_secrets(force=False):
 try: return client_part('secrets_local').report(HERE,force)
 except Exception as e: log('Secrets: '+repr(e)[:200])
SCOPE_PREFIX=None  # cached: the systemd-run words that start a receiver helper outside the service's cgroup ([] where none is needed or possible)
CGROUP_FILE=Path('/proc/self/cgroup')
BUSY_POLL=15; BUSY_LIMIT=6*3600  # a handoff whose folder another sync holds waits for it, checking every BUSY_POLL s, at most BUSY_LIMIT s
QUESTION_WAIT=900; QUESTION_CHECK=20  # a desktop question comes down after QUESTION_WAIT s with no answer; every QUESTION_CHECK s it looks whether what it asks about still waits here (aihub-1.33.0)
def scope_prefix(*args,**kwargs): return client_part('receiver').scope_prefix(HERE,*args,**kwargs)
def sync_busy(*args,**kwargs): return client_part('receiver').sync_busy(HERE,*args,**kwargs)
def wait_for_folder(*args,**kwargs): return client_part('receiver').wait_for_folder(HERE,*args,**kwargs)
def announce_handoffs(*args,**kwargs): return client_part('receiver').announce_handoffs(HERE,*args,**kwargs)
def announce_tasks(*args,**kwargs): return client_part('receiver').announce_tasks(HERE,*args,**kwargs)
def agent(*args,**kwargs): return client_part('receiver').agent(HERE,*args,**kwargs)
def agent_loop(*args,**kwargs): return client_part('receiver').agent_loop(HERE,*args,**kwargs)
def restart_receiver(*args,**kwargs): return client_part('receiver').restart_receiver(HERE,*args,**kwargs)
def alert_options(*args,**kwargs): return client_part('receiver').alert_options(HERE,*args,**kwargs)
def receiver_notice(*args,**kwargs): return client_part('receiver').receiver_notice(HERE,*args,**kwargs)
def show_alerts(*args,**kwargs): return client_part('receiver').show_alerts(HERE,*args,**kwargs)
def apply_modes(*args,**kwargs): return client_part('receiver').apply_modes(HERE,*args,**kwargs)
def split_command(*args,**kwargs): return client_part('receiver').split_command(HERE,*args,**kwargs)
def install_agent(*args,**kwargs): return client_part('receiver').install_agent(HERE,*args,**kwargs)
def build_parser():
 """The command line: one verb and its few options (the settings themselves live in the device config files)."""
 p=argparse.ArgumentParser(description=__doc__); p.add_argument('--config',type=Path,help='device config path (never uploaded)'); sub=p.add_subparsers(dest='cmd',required=True)
 setup=sub.add_parser('setup'); setup.add_argument('--url',default='http://localhost:8080/ai'); setup.add_argument('--key-file',help='Read the device token from the downloaded KEY.txt'); setup.add_argument('--paste',action='store_true',help='type a key from the portal instead of approving this computer in the portal'); setup.add_argument('--agent',default='',help='agent this client serves (codex, claude, opencode)'); setup.add_argument('--allow-http',action='store_true',help='allow plain http to a hub on your local network (the key is then sent unencrypted)')
 ep=sub.add_parser('enroll',help='enroll this client under its computer on the hub'); ep.add_argument('--agent',default='',help='agent this client serves (codex, claude, opencode)')
 sub.add_parser('computers',help='list computers and their clients (handoff targets)')
 up=sub.add_parser('update',help='install the client version the hub carries (aihub.py, modelswitch.py), then pull and reinstall the Agent Kit'); up.add_argument('--check',action='store_true',help='only say whether an update is available')
 up.add_argument('--no-kit',action='store_true',help='update the client only, not the Agent Kit'); up.add_argument('--kit-only',action='store_true',help='update the Agent Kit only')
 up.add_argument('--kit-project',default='',metavar='PROJECT',help='pin and use this hub project ID for the Agent Kit'); up.add_argument('--force-kit',action='store_true',help='update the Agent Kit even when this computer is pinned to a client version')
 up.add_argument('--versions',action='store_true',help='list the client versions saved by earlier updates'); up.add_argument('--rollback',nargs='?',const='',metavar='VERSION',help='put back a saved client version (the newest when none is named)')
 up.add_argument('--pin',nargs='?',const='',metavar='VERSION',help='stay on the installed client version (or put back a saved one and stay on it): updates leave the client alone')
 up.add_argument('--unpin',action='store_true',help='follow the hub again: the next update installs the client the hub carries')
 up.add_argument('--keep-mine',action='store_true',help='where a file was changed here and on the hub on the same lines, keep this computer\'s version')
 up.add_argument('--take-hub',action='store_true',help='where a file was changed here and on the hub on the same lines, install the hub\'s (yours stays in .client-versions/)')
 init=sub.add_parser('init'); init.add_argument('project'); init.add_argument('--create',action='store_true')
 sub.add_parser('mcp'); ip=sub.add_parser('install'); ip.add_argument('client',choices=['codex','claude','opencode','agy','agent']); ip.add_argument('--handoff-mode',choices=['notify','auto'],default='notify'); sub.add_parser('list'); sub.add_parser('pull'); sub.add_parser('retry').add_argument('--wait',action='store_true',help='retry transient connection failures until the checkpoint is sent'); sub.add_parser('status'); sub.add_parser('whoami'); sub.add_parser('unlink'); sub.add_parser('rotate-key',help="replace this computer's hub key with a new one (the old one stops soon after)")
 ap=sub.add_parser('agent'); ap.add_argument('--once',action='store_true'); ap.add_argument('--interval',type=int,default=30)
 ap.add_argument('--background',action='store_true')
 rp=sub.add_parser('receive'); rp.add_argument('--id',required=True); rp.add_argument('--ask',action='store_true'); rp.add_argument('--headless',action='store_true')
 lp=sub.add_parser('link'); lp.add_argument('--after-pull',action='append',default=[],metavar='CMD'); lp.add_argument('--action',action='append',default=[],metavar='NAME=CMD')
 ck=sub.add_parser('checks',help='in a project folder: the checks this computer runs before a revision goes live: list, add NAME "COMMAND", remove NAME')
 ck.add_argument('action',choices=['list','add','remove']); ck.add_argument('name',nargs='?',default=''); ck.add_argument('commands',nargs='*',metavar='COMMAND')
 hl=sub.add_parser('headless',help='in a project folder: handoffs for this project run unattended on this computer (no question; the agent does the task, saves and reports)'); hl.add_argument('state',choices=['on','off'])
 host=sub.add_parser('docker-host',help='Check or prepare this receiver for Docker board work')
 host.add_argument('--setup',action='store_true',help='pull approved build images and enable reporting without granting automatic execution')
 host.add_argument('--disable',action='store_true',help='stop advertising Docker placement on this receiver')
 sub.add_parser('doctor',help='check connectivity, authentication, client version and project access').add_argument('--docker',action='store_true',help='check the local Docker development runtime')
 preview=sub.add_parser('preview',help='show local changes since the last sync without uploading')
 preview.add_argument('--only',nargs='+',action='extend',metavar='FILE',help='use push --only selection rules')
 pushp=sub.add_parser('push')
 pushp.add_argument('--agent',help='agent label for this save, overriding session detection')
 pushp.add_argument('--offline',action='store_true',help='queue a local snapshot for retry without contacting the hub')
 pushp.add_argument('--only',nargs='+',action='extend',metavar='FILE',help='push only these existing project-relative files, without deletions or automatic merging'); pushp.add_argument('--summary',required=True); pushp.add_argument('--prompt',default=''); pushp.add_argument('--next-steps',default=''); pushp.add_argument('--allow-empty',action='store_true',help='save a checkpoint even if no files changed'); pushp.add_argument('--no-merge',action='store_true',help='fail when the hub has newer work instead of merging it in')
 sub.add_parser('sync',help='combine newer work on the hub with local edits (three-way merge); pull refuses when there are local edits')
 np=sub.add_parser('notice'); np.add_argument('--text',required=True)
 tk=sub.add_parser('task',help='prompt handoffs: send a task to another computer or a connector and get its answer back (aihub.py task -h)'); tk.add_argument('rest',nargs=argparse.REMAINDER)
 sk=sub.add_parser('skills',help='hub skills on this computer: sync the ones it follows, list, follow, unfollow (aihub.py skills -h)'); sk.add_argument('rest',nargs=argparse.REMAINDER)
 bk=sub.add_parser('backups',help="off-disk copies of the hub: fetch the encrypted copies the hub keeps for this computer, by hand or by itself (aihub.py backups -h)"); bk.add_argument('rest',nargs=argparse.REMAINDER)
 us=sub.add_parser('usage',help='token usage: backfill past Claude Code and Codex transcripts to the hub (aihub.py usage -h)'); us.add_argument('rest',nargs=argparse.REMAINDER)
 for verb,text in (('lock','claim files, folders or sections of a project so others do not change them meanwhile (aihub.py lock -h)'),('unlock','release your locks (aihub.py unlock -h)'),
                   ('locks','who holds which locks in a project (aihub.py locks -h)'),('scratchpad','read or post to a project\'s scratchpad: intents, notes, questions, done, and the collision check (aihub.py scratchpad -h)'),
                   ('secrets','keys and passwords this computer keeps for projects; the hub lists names only (aihub.py secrets -h)')):
  sub.add_parser(verb,help=text,add_help=False).add_argument('rest',nargs=argparse.REMAINDER)
 hp=sub.add_parser('hook'); hp.add_argument('client',choices=['claude','claude-prompt','codex','opencode',*STATUS_HOOKS]); hp.add_argument('payload',nargs='?')
 return p
OWN_OPTIONS=('lock','unlock','locks','scratchpad','secrets')  # verbs whose options all belong to their module (argparse's REMAINDER drops a leading option)
def split_verb(argv):
 """(argv for build_parser, the verb's own arguments or None). For the verbs in OWN_OPTIONS everything after the verb goes to its module as
 written, so `aihub.py locks --mine` and `aihub.py lock -h` reach aihubclient/teamwork.py."""
 i=0
 while i<len(argv):
  a=argv[i]
  if a=='--config': i+=2; continue
  if a.startswith('--config='): i+=1; continue
  return (argv[:i+1],argv[i+1:]) if a in OWN_OPTIONS else (argv,None)
 return argv,None
def push_agent(explicit=None):
 label=explicit or os.environ.get('AIHUB_AGENT')
 if label:
  if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ._+-]{0,63}',label):
   raise RuntimeError('Use a short agent label with letters, numbers, spaces, dots, +, _ or -.')
  return label.strip()
 signals={'Codex':('CODEX_THREAD_ID','CODEX_SESSION_ID'),'Claude Code':('CLAUDECODE','CLAUDE_CODE_SESSION_ID'),
          'OpenCode':('OPENCODE','OPENCODE_SESSION_ID')}
 active=[name for name,keys in signals.items() if any(os.environ.get(k) for k in keys)]
 return active[0] if len(active)==1 else 'CLI'

def doctor():
 """Read-only checks. Do not echo server bodies, credentials or configuration."""
 print('Installed client:',CLIENT)
 try:
  cfg=load(CONFIG)
  url=urllib.parse.urlsplit(cfg['url'])
  port=url.port or (443 if url.scheme=='https' else 80)
  if not url.hostname or url.scheme not in ('http','https') or not cfg.get('token'): raise ValueError()
 except (OSError,KeyError,TypeError,ValueError,RuntimeError):
  raise RuntimeError('Missing or invalid client configuration. Run setup.') from None
 try:
  socket.getaddrinfo(url.hostname,port,type=socket.SOCK_STREAM)
 except OSError:
  raise RuntimeError('DNS lookup failed. Check the hub address and network access.') from None
 print('DNS OK')
 try:
  with socket.create_connection((url.hostname,port),timeout=8): pass
 except OSError:
  raise RuntimeError('Connection failed. Check the hub port and network access.') from None
 print('TCP connection OK')
 def check(op,**args):
  try: return api(op,_retries=False,_timeout=10,**args)
  except (RuntimeError,ValueError) as error:
   cause=error.__cause__
   if isinstance(cause,urllib.error.HTTPError):
    if cause.code==401: raise RuntimeError('Authentication failed. Check device enrollment.') from None
    if cause.code==403: raise RuntimeError('Access denied for '+op+'. Check device permissions.') from None
    raise RuntimeError(f'{op} failed with HTTP {cause.code}.') from None
   if 'CERTIFICATE_VERIFY_FAILED' in str(error): raise RuntimeError('TLS certificate verification failed.') from None
   raise RuntimeError('No valid hub response for '+op+'. Check the URL and gateway.') from None
 latest=check('client_latest')['client']
 print('Authenticated. Hub offers:',latest)
 try: root=root_at()
 except RuntimeError:
  print('Project check skipped outside an enrolled folder.')
  return
 state=load(root/'.aihub'/'state.json')
 project=check('get_project',project_id=state['project'],history=False)
 print('Project read access OK. Local revision:',state['revision'],'Server revision:',project['revision'])

def main():
 global CONFIG,AGENT_CONFIG
 argv,rest=split_verb(sys.argv[1:]); args=build_parser().parse_args(argv)
 if rest is not None: args.rest=rest
 if args.config:
  CONFIG=args.config.expanduser().resolve(); AGENT_CONFIG=CONFIG.with_name('agent.json')
  os.environ['AIHUB_CONFIG']=str(CONFIG)  # imported modelswitch/aihub must use the same device connection
 if args.cmd=='push' and args.offline:
  push(root_at(),args.summary,args.prompt,args.next_steps,model=push_agent(args.agent),only=args.only,offline=True)
  return
 if args.cmd=='docker-host':
  if args.setup and args.disable: raise RuntimeError('Choose setup or disable')
  dev=client_part('development')
  if not args.disable:
   cli,version=dev.check()
   print('Local engine:',version)
   if not args.setup:
    print('Run docker-host --setup to pull the supported build images and enable capability reports.')
    return
  conf=agent_config()
  opts=dict(client_part('tasks').options(HERE))
  if args.setup:
   if opts.get('mode')=='off': raise RuntimeError('Task pickup is disabled. Select a receiver with tasks.mode ask or auto.')
   for image in dev.IMAGES.values():
    print('Pulling',image)
    dev.docker(cli,'pull',image,timeout=900)
   if 'mode' not in opts: opts.update(mode='ask',board='ask')
  opts['report_capabilities']=args.setup
  conf['tasks']=opts
  save(AGENT_CONFIG,conf)
  print('Docker reporting enabled.' if args.setup else 'Docker reporting disabled.')
  print('Start the enrolled receiver with aihub.py agent if it is not running. Check Infrastructure after the next report.')
  return
 if args.cmd=='doctor':
  if args.docker:
   cli,version=client_part('development').check()
   print('Docker ready:',version)
  else: doctor()
  return
 if args.cmd=='preview':
  print(json.dumps(preview(root_at(),args.only),indent=2)); return
 if args.cmd=='mcp': mcp_bridge(); return
 if args.cmd=='install': install_agent(args.handoff_mode) if args.client=='agent' else install(args.client); return
 if args.cmd=='notice': receiver_message(args.text); return
 if args.cmd=='receive':
  logfile=CONFIG.with_name('receiver.log'); logfile.parent.mkdir(parents=True,exist_ok=True)
  with logfile.open('a',encoding='utf-8',buffering=1) as output,contextlib.redirect_stdout(output),contextlib.redirect_stderr(output): receive_handoff(args.id,args.ask,args.headless)
  return
 if args.cmd=='task':
  tasks=prompt_tasks()
  if not tasks: raise RuntimeError('Prompt handoffs need the aihubclient folder beside aihub.py: run aihub.py update')
  tasks.main(HERE,args.rest or ['-h']); return
 if args.cmd=='skills':
  skills=skills_module()
  if not skills: raise RuntimeError('Skill sync needs the aihubclient folder beside aihub.py: run aihub.py update')
  skills.main(HERE,args.rest or ['-h']); return
 if args.cmd=='backups': client_part('backups').main(HERE,args.rest or ['-h']); return
 if args.cmd=='usage': client_part('token_usage').main(HERE,args.rest or ['-h']); return
 if args.cmd in ('lock','unlock','locks','scratchpad'): client_part('teamwork').main(HERE,args.cmd,args.rest); return   # aihubclient/teamwork.py (aihub-1.30.0)
 if args.cmd=='secrets': sys.exit(client_part('secrets_local').main(HERE,args.rest or ['-h']))   # aihubclient/secrets_local.py (aihub-1.39.0)
 if args.cmd=='agent':
  if args.background:
   logfile=CONFIG.with_name('receiver.log'); logfile.parent.mkdir(parents=True,exist_ok=True)
   with logfile.open('a',encoding='utf-8',buffering=1) as output,contextlib.redirect_stdout(output),contextlib.redirect_stderr(output): agent(args.once,max(5,args.interval))
  else: agent(args.once,max(5,args.interval))
  return
 if args.cmd=='rotate-key': print('New key saved for '+rotate_key()+'; the old one stops working in a few minutes.'); return
 if args.cmd=='whoami': print(json.dumps({**device_info(),'computer':'pc-'+fingerprint()[:12],'enrolled':load(CONFIG).get('enrolled',0)>=ENROLL_REV},indent=2)); return
 if args.cmd=='enroll': enroll(args.agent); return
 if args.cmd=='update' and args.versions: print('\n'.join(client_versions(Path(__file__).resolve().parent)) or 'No earlier client version is saved here'); return
 if args.cmd=='update' and args.rollback is not None: rollback(args.rollback); return
 if args.cmd=='update' and args.pin is not None: pin_client(args.pin); return
 if args.cmd=='update' and args.unpin: unpin_client(); return
 if args.cmd=='update':
  if args.keep_mine and args.take_hub: raise SystemExit('Choose --keep-mine or --take-hub, not both')
  if not args.kit_only and update(args.check,prefer='mine' if args.keep_mine else 'hub' if args.take_hub else '') and not args.check and not args.no_kit:
   # The client was just replaced: the kit step runs in the new program, so it follows the newest kit logic.
   cmd=[sys.executable,str(Path(__file__).resolve()),'--config',str(CONFIG),'update','--kit-only']
   if args.kit_project: cmd+=['--kit-project',args.kit_project]
   if args.force_kit: cmd.append('--force-kit')
   subprocess.run(cmd,check=True); return
  if not args.no_kit: update_kit(args.check,force=args.force_kit,kit_project=args.kit_project)
  return
 if args.cmd=='computers':
  for pc in api('computers_list'):
   print(f"{pc['name']}  {pc['id'] or '(not bound to a computer yet)'}")
   for c in pc['clients']:
    how=c.get('launch') or {}; names=[a+(f" ({'app' if how[a]=='desktop' else 'terminal'})" if a in how else '') for a in c['agents']] or ([c['agent']] if c['agent'] else [])
    print(f"    {c['label']}  {c['id']}  "+('agents: '+', '.join(names) if names else 'agents unknown')+('' if c['enrolled'] else '  [not enrolled]'))
  return
 if args.cmd=='setup':
  why=hub_url_problem(args.url,args.allow_http)
  if why: raise RuntimeError(why)
  if urllib.parse.urlsplit(args.url).scheme=='http' and args.allow_http: print('Warning: plain HTTP. This computer\'s key travels unencrypted on your network; use HTTPS when the hub has an address with a certificate.')
  got=None if args.key_file or args.paste else device_signin(args.url)   # no key given: this computer asks the hub for its own
  if got: token=got['access_token']; print(f"Approved as {got.get('label','this computer')} ({got.get('mode','write')} access)")
  else:
   if not (args.key_file or args.paste): print('This hub does not offer device sign-in yet: create a key in the portal (Connect devices) and paste it.')
   token=Path(args.key_file).read_text(encoding='utf-8').strip() if args.key_file else getpass.getpass('Device token from the web portal: ').strip()
  if not token.startswith('aih_') or any(c.isspace() for c in token): raise RuntimeError('Invalid device token')
  cfg={'url':args.url,'token':token}
  with contextlib.suppress(OSError,ValueError,AttributeError):   # keep this computer's signature (machine_id's fallback seed) however the key came, or a key file would change it
   if load(CONFIG).get('device_seed'): cfg['device_seed']=load(CONFIG)['device_seed']
  save(CONFIG,cfg); print('Connection saved')
  try: enroll(args.agent)  # first contact binds the key to this computer's signature and lists the client under it
  except RuntimeError as e: print('Not enrolled yet (no connection?):',e,'- run `aihub.py enroll` later')
  return
 if args.cmd in ('list','init','pull','push','sync','status','link','checks'): enroll_prompt()
 if args.cmd=='list': print(json.dumps(api('list_projects'),indent=2)); return
 if args.cmd=='hook': hook(args.client,json.loads(args.payload or sys.stdin.read())); return
 if args.cmd=='init':
  root=Path.cwd().resolve(); path=root/'.aihub'/'state.json'
  if path.exists(): raise RuntimeError('Already enrolled')
  project=api('create_project',name=args.project) if args.create else api('get_project',project_id=args.project)
  save(path,{'project':project['id'],'revision':0,'manifest':{}})
  remember_folder(root)
  print('Enrolled',project['id']); print('Run pull to retrieve existing work, or push --summary "Initial import" for a new project.'); return
 root=root_at(); remember_folder(root)
 if args.cmd=='pull': pull(root)
 if args.cmd=='sync': sync(root)
 if args.cmd=='link': link(root,args.after_pull,args.action)
 if args.cmd=='headless': headless_set(root,args.state=='on')
 if args.cmd=='checks': checks_set(root,args.action,args.name,args.commands)
 if args.cmd=='unlink': unlink(root)
 if args.cmd=='push' and args.only:
  push(root,args.summary,args.prompt,args.next_steps,model=push_agent(args.agent),allow_empty=args.allow_empty,only=args.only)
 elif args.cmd=='push': (push if args.no_merge else push_merging)(root,args.summary,args.prompt,args.next_steps,model=push_agent(args.agent),allow_empty=args.allow_empty)
 if args.cmd=='retry':
  while True:
   try:
    with Lock(root): finish_pending(root,load(root/'.aihub'/'state.json'))
    break
   except RuntimeError as error:
    if not args.wait or not isinstance(error.__cause__,TransientError): raise
    log('Connection interrupted. Retrying in 30 seconds. Ctrl+C keeps the checkpoint.')
    time.sleep(30)
 if args.cmd=='status':
  state=load(root/'.aihub'/'state.json'); manifest=scan(root,project_rule(root,offline=True))
  changed=sorted(p for p,h in manifest.items() if state['manifest'].get(p)!=h)
  deleted=sorted(set(state['manifest'])-set(manifest))
  print(json.dumps({'project':state['project'],'local_revision':state['revision'],'pending':(root/'.aihub'/'pending.json').exists(),'changed_files':changed,'deleted_files':deleted},indent=2))
  remote=api_opt('get_project',{'history':False},project_id=state['project'])
  print('Server revision:',remote['revision']); print('Latest checkpoint:',remote['checkpoint'].get('summary','None'))
if __name__=='__main__':
 try: main()
 except Exception as e:
  print('AI Workspace:',str(e),file=sys.stderr); sys.exit(1)
