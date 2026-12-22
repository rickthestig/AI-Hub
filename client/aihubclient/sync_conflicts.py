"""Files changed both here and on the hub in a way that does not merge (projects.py sync and push).

They wait here one by one instead of stopping the whole folder: everything else is combined and saved, the file in the folder keeps this
computer's version, and the hub's version is written to .aihub/conflicts/hub/<file> (the version both started from to .aihub/conflicts/base/<file>;
nothing in .aihub is uploaded). state.json lists them under `conflicts`: {file: {base, hub, at, local, why}}, hashes or null for "no such file",
`at` the revision both started from. push leaves them out until a person or agent settles them with `aihub.py sync --resolved FILE` (merged by
hand), `--mine FILE` or `--theirs FILE`; then the file's base is the hub's version and the next push sends what is here. The hub is told too: push
sends the file as a merge the hub refuses and keeps on its clash screen (hubstore/clashes.py), and when a person settles it there, the next sync takes
the result. Every function takes `hub`, the running aihub program."""
import base64
import contextlib
import os
import re
import shutil
from pathlib import Path

from . import sync_rules as rules

class SyncConflict(RuntimeError):
 """Some files wait for a choice; everything else went through. .files lists them, .saved is the revision just saved (0: none)."""
 def __init__(self,message,files=(),saved=0): super().__init__(message); self.files,self.saved=list(files),saved
def message(state,saved=0):
 held=state['conflicts']; names=sorted(held); one='"'+names[0]+'"' if len(names)==1 else 'FILE'
 rest=' (several files at once, or --all)' if len(names)>1 else ''
 return (f"Cannot combine {len(names)} file{'s' if len(names)>1 else ''} with the hub's revision {state['revision']}; everything else is combined{f' and saved as revision {saved}' if saved else ''}. "
         'Yours stay in the folder and are not sent until you choose:\n  '+'\n  '.join(f"{n} ({held[n]['why']})" for n in names[:50])+(f'\n  and {len(names)-50} more' if len(names)>50 else '')+
         '\nThe hub\'s versions are in .aihub/conflicts/hub/ (what both started from: .aihub/conflicts/base/). For each file:\n'
         f'  aihub.py sync --resolved {one}   after you merged the hub\'s version into the file by hand\n'
         f'  aihub.py sync --mine {one}       to keep this folder\'s version\n'
         f'  aihub.py sync --theirs {one}     to take the hub\'s (yours is copied to .aihub/kept first)\nThen run aihub.py push{rest}.')
def stop(state,saved=0):
 if state.get('conflicts'): raise SyncConflict(message(state,saved),state['conflicts'],saved)
def _copies(root): return root/'.aihub'/'conflicts'
def write_copies(root,held,staged):
 """The hub's and the base version of each waiting file beside the project, from {(side, file): staged file}; copies of settled files go."""
 top=_copies(root)
 for (side,name),src in staged.items():
  to=top/side/name
  with contextlib.suppress(OSError):   # a courtesy: both versions are on the hub as well
   to.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(src,to)
 clean(root,held)
def clean(root,held):
 top=_copies(root)
 for folder,_,files in os.walk(top,topdown=False):
  for f in files:
   p=Path(folder)/f; side,_,name=p.relative_to(top).as_posix().partition('/')
   if name not in held or held[name].get(side) is None:
    with contextlib.suppress(OSError): p.unlink()
  with contextlib.suppress(OSError): Path(folder).rmdir()
def collisions(manifest,local,going):
 """{file: why} for files here that cannot go to the hub beside what it has: a name that differs only in case, or a file where the hub has a
 folder. manifest: the hub's files; going: those of them this folder's next push deletes."""
 stays={p for p in manifest if p not in going}; by_case={p.casefold():p for p in stays}; folders={'/'.join(p.split('/')[:i]).casefold():p for p in stays for i in range(1,p.count('/')+1)}
 out={}
 for name in local:
  if name in manifest: continue
  key=name.casefold(); other=by_case.get(key)
  if other: why='its name differs only in upper and lower case'; out[name]=f'{why} from {other} on the hub'; out[other]=f'{why} from {name} here'; continue
  if key in folders: out[name]=f'the hub has a folder of that name ({folders[key]})'; continue
  above=next((by_case[a] for a in ('/'.join(key.split('/')[:i]) for i in range(1,key.count('/')+1)) if a in by_case),None)
  if above: out[name]=f'the hub has a file named {above}'; out.setdefault(above,'Local directory blocks file: '+above)
 return out

def over(state,local,names):
 """Drop the waiting files of `state` that need no choice any more: the file here is as the hub's now. With `names` also those held only for
 their name, which the push checks again. Returns how many."""
 held=state.get('conflicts') or {}; stay={n:rec for n,rec in held.items() if local.get(n)!=rec['hub'] and not (names and rec['base'] is None and rec['hub'] is None)}
 if len(stay)<len(held): state['conflicts']=stay
 return len(held)-len(stay)
def misfits(whole,new):
 """{file: why} for the files among `new` that the hub cannot hold beside the rest of `whole`, the file list a push would make: two spellings of
 one name, or a file that is also a folder."""
 out={}; names={}; folders={}; fresh=set(new)
 def add(n):
  names[n.casefold()]=n
  for i in range(1,n.count('/')+1): folders.setdefault('/'.join(n.split('/')[:i]).casefold(),n)
 for n in whole:
  if n not in fresh: add(n)
 for n in sorted(new):
  key=n.casefold(); above=next((names[a] for a in ('/'.join(key.split('/')[:i]) for i in range(1,key.count('/')+1)) if a in names),None)
  if key in names: out[n]=f'its name differs only in upper and lower case from {names[key]}: rename one of them'
  elif key in folders: out[n]=f'the project has a folder of that name ({folders[key]}): rename one of them'
  elif above: out[n]=f'the project has a file named {above}: rename one of them'
  else: add(n)
 return out

def going_back(hub,version):
 """One line of warning before this computer goes back to a client from before aihub-1.90.0, or '': that one knows neither the files that wait for a
 choice nor which files are this computer's own, so its next pull, sync or push overwrites them or stops on them."""
 if [int(n) for n in re.findall(r'[0-9]+',version)][:3]>=[1,90,0]: return ''
 folders=set(); found=[]
 for path,pick in ((hub.CONFIG.with_name('projects.json'),lambda d: d.values()),(hub.AGENT_CONFIG,lambda d: [e['dir'] for e in d['projects'].values()])):
  with contextlib.suppress(OSError,ValueError,KeyError,AttributeError,TypeError): folders|={os.path.realpath(os.path.expanduser(p)) for p in pick(hub.load(path))}
 for folder in sorted(folders):
  state=None
  with contextlib.suppress(OSError): state=rules.readable(hub,Path(folder)/'.aihub'/'state.json')
  if not isinstance(state,dict): continue
  what=[f'{len(state[k])} {text}' for k,text in (('conflicts','waiting for a choice'),('ignored','ignored here but on the hub')) if state.get(k)]
  if what: found.append(f'{folder} ({", ".join(what)})')
 return f'Warning: {version} may overwrite or stop on files in: {"; ".join(found)}. Keep a copy of them before that client syncs there, or run aihub.py update --unpin and aihub.py update to come back and settle them.' if found else ''

# ---- settling --------------------------------------------------------------------------------------------------------------------------------
def _together(held,names):
 """These files and the waiting ones that only fit when they are settled the same way: a file and the folder in its place, or two spellings."""
 out=set(names)
 while True:
  more={n for n in held if n not in out and any(n.casefold()==o.casefold() or n.casefold().startswith(o.casefold()+'/') or o.casefold().startswith(n.casefold()+'/') for o in out)}
  if not more: return out
  out|=more
def settle(hub,root,state,remote,how,names):
 """sync --mine/--theirs/--resolved. names: None for every waiting file."""
 held=state.get('conflicts') or {}; ignored=state.get('ignored') or {}
 asked=sorted(held) if names is None else sorted({n.replace('\\','/').removeprefix('./') for n in names})
 own=[n for n in asked if n not in held and how=='theirs' and n in ignored and n in remote['manifest']]   # an ignored file of this computer: the hub's version was asked for by name
 unknown=[n for n in asked if n not in held and n not in own]
 if unknown or not asked: raise RuntimeError((', '.join(unknown)+': not waiting for a choice. ' if unknown else '')+('Waiting: '+', '.join(sorted(held)) if held else 'No file waits for a choice here: run aihub.py sync or push'))
 chosen=sorted(_together(held,[n for n in asked if n in held])); known=set(state['manifest'])|set(held)|set(own); disk=rules.Disk(root,known)
 now={n:disk.hash(hub,n) for n in chosen+own}; shut=[n for n in now if now[n]==rules.UNREAD]
 if shut: raise RuntimeError(', '.join(shut)+': cannot be read here. Make it readable first, then choose again')
 if how!='theirs':
  for n in chosen:
   twin=next((o for o in chosen if o!=n and o.casefold()==n.casefold() and now[o] and now[n]),None)
   if twin: raise RuntimeError(f'{n} and {twin} differ only in upper and lower case, which the hub cannot hold side by side: rename or remove one of them here, then run aihub.py sync')
 if how=='resolved':
  for n in asked:
   if now[n] is not None and now[n]==held[n].get('local'): raise RuntimeError(f'{n} has not changed since the conflict. Merge the hub\'s version (.aihub/conflicts/hub/{n}) into it first, or keep yours as it is: aihub.py sync --mine "{n}"')
   if now[n] is not None and _markers(root/n): raise RuntimeError(f'{n} still holds conflict markers (<<<<<<< and >>>>>>>): finish the merge first')
 if how=='theirs':
  want={n:held[n]['hub'] if n in held else remote['manifest'][n] for n in chosen+own}
  with rules.staging(root) as (stage,partial):
   take={}; caps={'blob':True}
   for i,n in enumerate(chosen+own):
    if want[n] is None or now[n]==want[n]: continue
    copy=_copies(root)/'hub'/n; take[n]=stage/str(i)
    if copy.is_file() and hub.sha256_file(copy)==want[n]: shutil.copyfile(copy,take[n])
    else: hub.fetch_file(state['project'],n,want[n],state['revision'] if n in held else remote['revision'],take[n],caps,partial/want[n])
   drop=[n for n in chosen if want[n] is None and now[n] is not None]
   for n in rules.in_the_way(disk,take,drop): now[n]=rules.Disk(root).hash(hub,n); want[n]=None; known.add(n); drop.append(n)   # ignored files where the hub's version goes: kept too
   mine=[n for n in now if now[n] is not None and now[n]!=want[n]]; kept=rules.keep_copies(hub,root,mine)
   rules.apply(hub,root,take,drop,now,known,'sync',want)
  if kept: print(f'Your version of {", ".join(mine)} is kept in {kept}/')
  for n in own: ignored[n]=want[n]
 told=[held.pop(n) for n in chosen]
 state['conflicts']=held; state['ignored']=ignored; hub.save(root/'.aihub'/'state.json',state); clean(root,held)
 for rec in told: withdraw(hub,rec)
 print({'mine':'Keeping this folder\'s version of ','theirs':'Took the hub\'s version of ','resolved':'Settled: '}[how]+', '.join(chosen+own)+('' if how=='theirs' else '. The next push sends it.'))
def _markers(path):
 with contextlib.suppress(OSError):
  if path.is_file() and path.stat().st_size<=2*1024*1024:
   raw=path.read_bytes(); return bool(re.search(rb'^<<<<<<< ',raw,re.M) and re.search(rb'^>>>>>>> ',raw,re.M))
 return False

# ---- the hub's clash screen --------------------------------------------------------------------------------------------------------------------
@contextlib.contextmanager
def _as_agent(hub,agent):
 """A kept clash belongs to the key that sent it: the agent's own key when its hook did."""
 before=getattr(hub,'AGENT_KEY_FOR',''); hub.AGENT_KEY_FOR=agent or ''
 try: yield
 finally: hub.AGENT_KEY_FOR=before
def withdraw(hub,rec):
 if rec.get('clash'):
  with contextlib.suppress(Exception), _as_agent(hub,rec.get('agent')): hub.api('clash_withdraw',_retries=False,_timeout=20,id=rec['clash'])
def tell_hub(hub,root,state,meta):
 """Put the waiting files on the hub's clash screen (Settings, Approvals), once for each version of them: a save with merge=true that the hub
 refuses and keeps for a person. A courtesy: an older hub, one that keeps no clashes, or any other trouble changes nothing here."""
 held=state.get('conflicts') or {}; groups={}; disk=rules.Disk(root,set(state['manifest'])|set(held)); size=0
 for name,rec in sorted(held.items()):
  h=disk.hash(hub,name)
  if 'sent' in rec and rec['sent']==h: continue
  if h in (None,rules.UNREAD): continue   # deleted here: nothing of this folder to show, and a deletion may need the owner's yes
  size+=(root/name).stat().st_size
  if size>hub.INLINE_TOTAL: continue
  groups.setdefault(rec['at'],{})[name]=h
 for at,files in groups.items():
  for name in files: withdraw(hub,held[name]); held[name].pop('clash',None); held[name]['sent']=files[name]
  with contextlib.suppress(Exception):
   guard=getattr(hub,'secrets_guard',None)
   if guard: guard(root,list(files))
   ask=dict(project_id=state['project'],base_revision=at,summary=meta['summary'],prompt=meta['prompt'],model=meta['model'],device=meta['device'],merge=True,
            files={n:base64.b64encode(hub.local_path(root,n).read_bytes()).decode() for n in files})
   if hub.api('checkpoint',_retries=False,_timeout=60,dry_run=True,**ask).get('would_merge') is not False: continue   # the hub could merge it: not a clash to show
   try: hub.api('checkpoint',_retries=False,_timeout=60,**ask)
   except RuntimeError as e:
    found=re.search(r'clash:([0-9a-f]{6,40})',str(e))
    if found:
     for name in files: held[name].update(clash=found.group(1),agent=getattr(hub,'AGENT_KEY_FOR',''))
     hub.log('Also on the hub\'s clash screen (Settings, Approvals), where a person can pick what to keep')
 if groups: hub.save(root/'.aihub'/'state.json',state)
def settled_on_hub(hub,state,latest):
 """The waiting files whose clash a person settled on the hub's clash screen by revision `latest`, as {file: the hash this folder sent}."""
 held=state.get('conflicts') or {}; out={}
 for agent in {rec.get('agent') or '' for rec in held.values() if rec.get('clash')}:
  with contextlib.suppress(Exception), _as_agent(hub,agent):
   landed={c['id'].removeprefix('clash:') for c in hub.api('clashes_mine',_retries=False,_timeout=20,project_id=state['project'])['clashes'] if c['state']=='landed' and (c.get('revision') or 0)<=latest}
   out.update({n:rec['sent'] for n,rec in held.items() if rec.get('clash') in landed and (rec.get('agent') or '')==agent})
 return out
