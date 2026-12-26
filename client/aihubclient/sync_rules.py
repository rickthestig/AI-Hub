"""What `push`, `pull` and `sync` (projects.py) agree on before they touch a file: which paths move between the hub and a computer, what this
folder ignores, whether the hub went back to a backup, and how changes are put on disk. Every function takes `hub`, the running aihub program.

- Paths: path_problem says why a path never moves (generated and private folders, credential-like files, names Windows cannot store). The hub's
  hubstore/sync_names.py holds the same rule. pull and sync skip and name such paths; push and status say what was left out.
- Ignored files: a path .aihubignore or git ignores here (or a link, or a file of a nested repository) is not tracked. sync and pull never
  overwrite this computer's own version of it and never delete it, and ignoring a file does not remove it from the hub: that takes
  `push --remove-ignored`. state.json keeps them under `ignored`: path -> the hub's hash the file here came from ('' when it never did).
- .gitignore without git (aihub-1.91.0, gitignore.py): a folder that is no git repository follows its .gitignore files too, for the files the
  hub does not have. As in git, one that is shared already (state.json's manifest) stays shared until someone takes it off the hub by name, and
  one that only the hub has is fetched. A line `!name` in .aihubignore sends a file that .gitignore leaves out.
- A restored hub: state.json keeps the fingerprint of the hub's file list at this folder's revision (`hub`), so a revision number the hub used
  again after a restore is noticed (check_restored). A folder an older client left has none, and is stopped only by clear evidence.
- Unreadable files: one that this user cannot read (or in a folder that cannot be read) stays as it is here and is named. It is kept under
  `ignored` like an ignored one, so it never looks deleted or changed, and is an ordinary file again once it can be read.
- A pull or sync that was cut off: apply() first writes down what it is about to put on disk (.aihub/writing.json), so the next one knows which
  files are its own unfinished work and which were edited here (finish_writing).
- On disk: apply() deletes first, removes emptied folders and then writes, so a file may become a folder, a folder a file, and a name may change
  only in case, also on a disk that ignores case. A replaced file keeps its permissions (a script stays executable)."""
import contextlib
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import time
import unicodedata
from pathlib import Path
from .gitignore import GitIgnore

# ---- one rule for paths (hubstore/sync_names.py says the same on the hub) --------------------------------------------------------------------
PRIVATE_FOLDERS=('.git','.aihub','.ssh','.aws')
QUIET_FOLDERS=('.git','.aihub','node_modules','__pycache__','.venv','venv','.next','.vs')   # skipped without a word outside git: nobody expects them on the hub
SHORT_NAME=re.compile(r'([^~.]{1,6})~[0-9]{1,6}(?:\.[^.]{0,3})?')   # Windows 8.3 names of the folders and files the hub refuses (hubstore/formats.py)
SHORT_STEMS=('git','aihub','ssh','node_m','env','creden','id_ed2')
RESERVED={'CON','PRN','AUX','NUL',*(f'{p}{n}' for p in ('COM','LPT') for n in range(1,10))}
def path_problem(hub,name):
 """None when the path moves between the hub and computers, else (the part it is about, why not): 'docs/build/' for docs/build/guide.md."""
 parts=name.split('/')
 try: name.encode('utf-8')
 except UnicodeEncodeError: return name.encode('utf-8','backslashreplace').decode(),'its name is not valid text'
 if not name or name.startswith('/') or any(p in ('','.','..') for p in parts): return name,'not a path inside the project'
 if len(name)>500: return name,'its path is longer than 500 characters'
 for i,part in enumerate(parts):
  where='/'.join(parts[:i+1])+('/' if i<len(parts)-1 else ''); lo=part.lower()
  if lo in hub.SKIP: return where,('private' if lo in PRIVATE_FOLDERS else f'"{lo}" is kept for generated files')
  if lo.startswith('.env') or lo in ('id_rsa','id_ed25519','credentials.json') or lo.endswith(('.key','.pem')): return where,'may hold passwords or keys'
  if part.endswith((' ','.')) or any(c in part for c in '\\:<>"|?*\x00') or part.split('.')[0].upper() in RESERVED: return where,'Windows cannot store this name'
  m=SHORT_NAME.fullmatch(part)
  if m and m.group(1).lower().startswith(SHORT_STEMS): return where,'Windows reads this name as a private file or folder'
 return None
def own_store(hub,root):
 """aihub-1.98.0: 'x/undo/' when the copies this computer keeps for Undo lie in the project, as in an enrolled home folder: they never leave this computer."""
 try:
  store=hub.CONFIG.with_name('undo')
  return Path(os.path.realpath(store)).relative_to(os.path.realpath(root)).as_posix()+'/' if (store/'undo.sqlite3').exists() else ''
 except (AttributeError,OSError,ValueError): return ''
def left_text(left,limit=8):
 """One line on what is left out ({part: why}), or ''."""
 if not left: return ''
 names=sorted(left); more=len(names)-limit
 return ', '.join(f'{n} ({left[n]})' for n in names[:limit])+(f' and {more} more' if more>0 else '')
def split_paths(hub,manifest):
 """(the part of a hub file list that computers hold, {part: why} for the rest)."""
 held={}; left={}
 for name,h in manifest.items():
  why=None if hub.safe_name(name) else path_problem(hub,name) or (name,'not a safe path')
  if why: left[why[0]]=why[1]
  else: held[name]=h
 return held,left

# ---- what this folder ignores ----------------------------------------------------------------------------------------------------------------
def patterns(text): return [x.strip() for x in text.splitlines() if x.strip() and not x.startswith('#')]
def read_patterns(path):
 try: return patterns(path.read_bytes().decode('utf-8-sig','replace')) if os.path.isfile(path) else []
 except PermissionError as e:   # the one file that must be readable: without it a private file would be sent, or one of this computer's own overwritten
  raise RuntimeError('.aihubignore cannot be read here, so it is not known which files must stay on this computer. Make it readable first; nothing was changed') from e
def ignored_by(pats,name):
 """.aihubignore: each line is matched against the whole path (* also matches /). `data/` leaves out every folder called data, `/data/` or
 `a/data/` only that one, `/secret.txt` only the one at the top."""
 if any(fnmatch.fnmatch(name,p) for p in pats): return True
 parts=name.split('/')
 for p in pats:
  body=p.strip('/')
  if not body or not (p[0]=='/' or p[-1]=='/'): continue
  folder=p[-1]=='/'; whole=p[0]=='/' or '/' in body
  for i in range(1,len(parts)+(0 if folder else 1)):
   if fnmatch.fnmatch('/'.join(parts[:i]) if whole else parts[i-1],body): return True
 return False
def git_text(raw): return raw.decode('utf-8','surrogateescape')   # git writes paths in UTF-8 on Windows too, where Python would guess the ANSI code page
def git_top(root):
 """The top folder of the git repository `root` is in, or None."""
 try: return Path(git_text(subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=root,stderr=subprocess.DEVNULL)).strip()).resolve()
 except (subprocess.CalledProcessError,OSError): return None
def git_ignored(root,names):
 """The names git ignores and does not track, when `root` is a repository of its own (by_gitignore: a folder without git)."""
 if not names or git_top(root)!=root: return set()
 def ask(some):
  try: r=subprocess.run(['git','check-ignore','-z','--stdin'],cwd=root,input='\0'.join(some).encode('utf-8','surrogateescape'),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
  except OSError: return set()
  if r.returncode in (0,1): return set(git_text(r.stdout).split('\0'))&set(some)
  return ask(some[:len(some)//2])|ask(some[len(some)//2:]) if len(some)>1 else set()   # git answers for none of them when one is in a submodule
 return ask(sorted(names))
def shared(hub,root):
 """What this folder last synchronized or has waiting for a choice: these stay ordinary files whatever .gitignore says."""
 path=root/'.aihub'/'state.json'; state=readable(hub,path) if path.exists() else None; state=state if isinstance(state,dict) else {}
 return {n for k in ('manifest','conflicts') if isinstance(state.get(k),dict) for n in state[k]},state.get('ignored') if isinstance(state.get('ignored'),dict) else {}
def no_git_ignore(root,pats=None,read=None):
 """fits(path, is it a folder?) for a folder without git: does its .gitignore leave this out? None when git looks after the folder. A folder is
 never said to be left out while .aihubignore takes something back with !, because that may be in it."""
 if git_top(root) is not None: return None
 back=[p[1:] for p in (read_patterns(root/'.aihubignore') if pats is None else pats) if len(p)>1 and p[0]=='!']; git=GitIgnore(root,read)
 return lambda name,folder=False: (not back and git.folder(name)) if folder else git.ignored(name) and not ignored_by(back,name)
def by_gitignore(hub,root,names,disk):
 """In a folder without git: the hub paths that its .gitignore leaves out and that are this computer's own, there or remembered under `ignored`."""
 fits=no_git_ignore(root) if names else None
 if fits is None: return set()
 ours,own=shared(hub,root)
 return {n for n in names if n not in ours and fits(n) and (n in own or disk.own(n) is not None)}
def on_hub_anyway(hub,root,names):
 """Of these paths, the ones that are on the hub although this folder's .gitignore leaves them out (folders without git): shared before the
 rule counted, or before the line was there. Nothing takes them off the hub by itself."""
 fits=no_git_ignore(root) if names else None
 return sorted(n for n in names if fits(n)) if fits else []
def left_out_by_gitignore(hub,root):
 """In a folder without git, what is here and not sent because of .gitignore: ignored folders by name with a /, and single files."""
 pats=read_patterns(root/'.aihubignore'); fits=no_git_ignore(root,pats); out=[]
 if fits is None: return out
 ours,_=shared(hub,root)
 for folder,dirs,files in os.walk(root):
  here=Path(folder).relative_to(root).as_posix(); here='' if here=='.' else here+'/'; keep=[]
  for d in sorted(dirs):
   if d.lower() in hub.SKIP or os.path.islink(os.path.join(folder,d)): continue
   if fits(here+d,True) and not any(n.startswith(here+d+'/') for n in ours): out.append(here+d+'/')
   else: keep.append(d)
  dirs[:]=keep; out+=[here+f for f in sorted(files) if here+f not in ours and fits(here+f) and not ignored_by(pats,here+f)]
 return sorted(out)
def left_here(hub,root,names,local=None,disk=None):
 """Which of these hub paths this folder leaves alone: ignored by .aihubignore or git, or reached through a link. With `local`, the scan's
 result, also a file that is there but that the scan passed over (one of a nested repository, a generated .NET folder). One that cannot be read
 is left alone too."""
 pats=read_patterns(root/'.aihubignore'); names={n for n in names if local is None or n not in local}; disk=disk or Disk(root,names)
 out={n for n in names if ignored_by(pats,n) or disk.linked(n)}
 if local is not None:
  for n in names-out:
   real=disk.own(n)
   if real and real not in local and not os.path.isdir(root/real): out.add(n)
 out|={n for n in names-out if disk.unreadable(n)}
 return out|git_ignored(root,names-out)|by_gitignore(hub,root,names-out,disk)

# ---- the disk --------------------------------------------------------------------------------------------------------------------------------
UNREAD='unreadable'   # Disk.hash of a file that cannot be read: no hash equals it, so it is never taken for absent, unchanged or the hub's
class Disk:
 """What is in the folder now, spelled as the disk spells it: on a disk that ignores case, README.md also opens Readme.md. `known`: the
 paths of the project before and after; a file spelled like another of them is that other file. Lists each folder once: make a new one after changes."""
 def __init__(self,root,known=()): self.root,self.known,self.lists,self.shut=root,set(known),{},set()
 def names(self,folder):
  if folder not in self.lists:
   try: self.lists[folder]={unicodedata.normalize('NFC',n):n for n in os.listdir(self.root/folder if folder else self.root)}
   except (FileNotFoundError,NotADirectoryError): self.lists[folder]={}
   except OSError: self.lists[folder]={}; self.shut.add(folder)
  return self.lists[folder]
 def real(self,name):
  """The path as it is on disk, or None when nothing is there."""
  out=[]
  for part in name.split('/'):
   here=self.names('/'.join(out)); same=unicodedata.normalize('NFC',part)
   if same in here: out.append(part); continue
   if not os.path.lexists(self.root.joinpath(*out,part)): return None
   other=next((n for k,n in here.items() if k.casefold()==same.casefold()),None)
   if other is None: return None
   out.append(other)
  return '/'.join(out)
 def own(self,name):
  """real(), but None when what is there is another of the project's files spelled in another case."""
  real=self.real(name)
  return None if real is not None and real!=name and real in self.known else real
 def linked(self,name):
  p=self.root
  for part in name.split('/'):
   p=p/part
   if os.path.islink(p): return True   # not Path.is_symlink: that raises below a folder this user cannot enter
  return False
 def unreadable(self,name):
  """Whether a file is there that this user cannot read, or could be: a folder above it cannot be listed or entered."""
  parts=name.split('/')
  for i in range(len(parts)):
   self.names('/'.join(parts[:i]))
   if '/'.join(parts[:i]) in self.shut: return True
  p=self.root/(self.own(name) or name)
  try:
   if stat.S_ISREG(os.stat(p).st_mode): open(p,'rb').close()
  except (FileNotFoundError,NotADirectoryError): return False
  except OSError: return True
  return False
 def hash(self,hub,name):
  if self.unreadable(name): return UNREAD
  real=self.own(name)
  try: return hub.sha256_file(self.root/real) if real is not None and os.path.isfile(self.root/real) else None
  except FileNotFoundError: return None
  except OSError: return UNREAD
def blockers(disk,take,drop):
 """{path to write: why it cannot be} because of something here that no deletion takes away: a file where a folder must go, or a folder with
 files of its own where a file must go."""
 drop=set(drop); out={}; root=disk.root
 for name in take:
  parts=name.split('/')
  for i in range(1,len(parts)):
   real=disk.real('/'.join(parts[:i]))
   if real and not (root/real).is_dir() and real not in drop: out[name]='Local file blocks directory: '+name; break
  if name in out: continue
  real=disk.real(name)
  if real and real!=name and real in disk.known and real not in drop and not (root/real).is_dir(): out[name]=f'{real}, which stays here, differs from {name} only in upper and lower case'; continue
  real=disk.own(name)
  if real and (root/real).is_dir():
   shut=[]; mine=[(Path(f)/x).relative_to(root).as_posix() for f,dirs,files in os.walk(root/real,onerror=shut.append) for x in files+[d for d in dirs if os.path.islink(Path(f)/d)]]
   if shut or any(x not in drop for x in mine): out[name]='Local directory blocks file: '+name
 return out
def in_the_way(disk,take,drop):
 """The files on disk that keep the files in `take` from being written: those in a folder of that name, a file where a folder must go, or, on a
 disk that ignores case, one spelled otherwise."""
 out=[]; root=disk.root
 for name in take:
  parts=name.split('/')
  above=next((r for r in (disk.real('/'.join(parts[:i])) for i in range(1,len(parts))) if r and not (root/r).is_dir()),None); real=disk.real(name)
  found=[above] if above else [real] if real and real!=name and real in disk.known and not (root/real).is_dir() else [(Path(f)/x).relative_to(root).as_posix() for f,_,files in os.walk(root/real) for x in files] if real and (root/real).is_dir() else []
  out+=[n for n in found if n not in drop and n not in out]
 return out
def _empty_up(root,folder):
 """Remove folder and the folders above it while they are empty."""
 while folder!=root and root in folder.parents:
  try: folder.rmdir()
  except OSError: return
  folder=folder.parent
def _respell(root,name):
 """On a disk that ignores case, a folder or file written over an old spelling keeps it: rename it, by way of another name, to the new one."""
 done=root
 for part in name.split('/'):
  try: here=os.listdir(done)
  except OSError: return
  if not any(unicodedata.normalize('NFC',n)==unicodedata.normalize('NFC',part) for n in here):
   old=next((n for n in here if n.casefold()==part.casefold()),None)
   if old is None or not os.path.lexists(done/part): return
   between=done/f'.aihub-rename-{os.getpid()}'
   os.rename(done/old,between); os.rename(between,done/part)
  done=done/part
def _on_disk(do,p,name):
 """Replace or delete the file at p. Windows refuses that for a read-only one: then clear that and try once more. A failure names the file and
 leaves it as it was; the files written before it are the hub's, and the next run goes on from there."""
 try: do(); return
 except OSError as e:
  why=e; mode=os.stat(p).st_mode&0o7777 if os.path.isfile(p) else 0o200
  if isinstance(e,PermissionError) and not mode&0o200:
   try: os.chmod(p,mode|0o200); do(); return
   except OSError as again: why=again
   with contextlib.suppress(OSError): os.chmod(p,mode)
 raise RuntimeError(f'Cannot write {name} ({why.strerror or why}). If another program has it open, close it there and run this again') from why
WRITING='writing.json'
def _will_write(hub,root,since,files):
 """Before the first file is touched: {path: the hash it is about to have, None when it is deleted}, for a folder at revision `since`. What an
 earlier try on the same revision wrote down stays beside it, because its files may still be there. Older clients never look at this file."""
 path=root/'.aihub'/WRITING; old=readable(hub,path) if path.exists() else None; old=old['files'] if isinstance(old,dict) and old.get('revision')==since else {}
 hub.save(path,{'revision':since,'files':{**old,**{n:[h,*(x for x in old.get(n,()) if x!=h)] for n,h in files.items()}}})
def written(root):
 with contextlib.suppress(OSError): (root/'.aihub'/WRITING).unlink()
def finish_writing(hub,root,state):
 """After a pull or sync that died while it wrote: a file that is as that run meant it to be was not edited here, so it becomes what this folder
 last synchronized. Without this every later pull took it for a local edit. Any other content is the person's."""
 path=root/'.aihub'/WRITING; plan=readable(hub,path) if path.exists() else None
 if not isinstance(plan,dict) or plan.get('revision')!=state['revision']: return
 ignored=state.get('ignored') or {}; disk=Disk(root,{*state['manifest'],*ignored,*plan['files']})
 for name,hashes in plan['files'].items():
  now=disk.hash(hub,name)
  if now not in hashes: continue
  if now is None: state['manifest'].pop(name,None)
  else: (ignored if name in ignored else state['manifest'])[name]=now
def apply(hub,root,take,drop,expect,known,what,hashes=None,since=None,merged=()):
 """Put a planned change on disk. take: {path: the staged file}, drop: paths to delete, expect: {path: the hash found when it was planned, None
 for nothing}; a file changed since stops it before anything is touched. hashes: {path: hash} of the taken files, to know a moved one. since: the
 folder's revision, to write down what is about to change (_will_write; the caller calls written() once its state is saved); `merged` files hold
 this folder's own work too and are left out of that."""
 disk=Disk(root,known)
 for name in [*take,*drop]:
  if disk.hash(hub,name)!=expect.get(name): raise RuntimeError(f'File changed during {what}: '+name)
 blocked=blockers(disk,take,drop)
 if blocked: raise RuntimeError('; '.join(blocked.values()))
 mode=lambda n: (root/n).stat().st_mode&0o777
 modes={}; gone={n:disk.own(n) for n in drop}
 by_case={n.casefold():mode(r) for n,r in gone.items() if r}; by_hash={expect[n]:mode(r) for n,r in gone.items() if r and expect.get(n)}
 for name in take:
  hub.local_path(root,name); real=disk.own(name)
  got=mode(real) if real and (root/real).is_file() else by_case.get(name.casefold()) or by_hash.get((hashes or {}).get(name))
  if got is not None: modes[name]=got
 if (take or drop) and hasattr(hub,'undo_keep'): hub.undo_keep(root,'',what,15.0,[*(n for n in take if expect.get(n)),*drop])   # aihub-1.98.0: what is about to be written over, first (undo.py)
 if since is not None and (take or drop): _will_write(hub,root,since,{**{n:hashes[n] for n in take if n not in merged},**dict.fromkeys(drop)})
 for name,real in gone.items():
  if real is None: continue
  p=hub.local_path(root,real); _on_disk(lambda p=p: p.unlink(missing_ok=True),p,real); _empty_up(root,p.parent)
 old={'/'.join(n.split('/')[:i]).casefold() for n in gone for i in range(1,n.count('/')+2)}
 for name,staged in take.items():
  p=hub.local_path(root,name)
  if p.is_dir():   # only empty folders are left in it (blockers)
   for folder,_,_ in os.walk(p,topdown=False): Path(folder).rmdir()
  p.parent.mkdir(parents=True,exist_ok=True)
  if name in modes: os.chmod(staged,modes[name]|0o200)   # writable until it is in place: Windows could not clear it from staging otherwise
  _on_disk(lambda staged=staged,p=p: os.replace(staged,p),p,name)
  if not modes.get(name,0o200)&0o200: os.chmod(p,modes[name])
  if any('/'.join(name.split('/')[:i]).casefold() in old for i in range(1,name.count('/')+2)): _respell(root,name)
def keep_copies(hub,root,names):
 """Copy these files of the folder to .aihub/kept/<time>/ (never uploaded, never cleaned up) and return that folder, relative to the project."""
 if not names: return ''
 stamp=time.strftime('%Y%m%d-%H%M%S'); n=0
 while (root/'.aihub'/'kept'/(stamp+(f'-{n}' if n else ''))).exists(): n+=1
 dest=root/'.aihub'/'kept'/(stamp+(f'-{n}' if n else ''))
 for name in names:
  src=hub.local_path(root,name); to=dest/name; to.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,to)
  if hub.sha256_file(to)!=hub.sha256_file(src): raise RuntimeError('File changed while it was copied: '+name)
 return dest.relative_to(root).as_posix()
def not_dropped(root,drop,take):
 """The files among `drop` that the .aihubignore now arriving in `take` ignores, or in a folder without git the .gitignore: they left the hub
 because someone stopped sharing them, so they stay here."""
 if not drop: return set()
 staged=take.get('.aihubignore') or root/'.aihubignore'; pats=read_patterns(staged)
 def read(folder): return Path(take[folder+'.gitignore']).read_bytes() if folder+'.gitignore' in take else GitIgnore(root).from_disk(folder)
 fits=no_git_ignore(root,pats,read) or (lambda name: False)
 return {n for n in drop if ignored_by(pats,n) or fits(n)}

# ---- the folder's record and a hub that went back ----------------------------------------------------------------------------------------------
def folder_state(hub,root,whole=True):
 """The folder's .aihub/state.json. A damaged one stops with the way out instead of a parser's message. whole=False: only the project matters."""
 path=root/'.aihub'/'state.json'
 state=readable(hub,path)
 if isinstance(state,dict) and isinstance(state.get('project'),str) and state['project'] and (not whole or isinstance(state.get('revision'),int) and isinstance(state.get('manifest'),dict)): return state
 raise RuntimeError(f'The record of what this folder last synchronized ({path}) is damaged, for example by a power cut. Your files are untouched, and '
                    'nothing was sent or fetched. Run: aihub.py repair')
def saved_state(state,record,revision,sha=''):
 """The folder's state after the hub took `record` as `revision`."""
 state.update(revision=revision,manifest=record['manifest'],ignored=record.get('ignored') or {})
 if sha: state['hub']={'revision':revision,'sha':sha}
 else: state.pop('hub',None)
def record_sha(record): return [record['sha']] if record.get('sha') else []   # the last argument of already_applied, for a record that has it
def readable(hub,path):
 """The JSON in a file of .aihub, or None when it is damaged."""
 try: return hub.load(path)
 except ValueError: return None
def tree_sha(manifest): return hashlib.sha256(json.dumps(sorted(manifest.items())).encode()).hexdigest()
def whole_there(hub,record,revision):
 """The fingerprint of the hub's `revision` when it holds all that this record saves, else ''. The hub answers a save whose event id it already
 has with that earlier revision, whatever is in the save now."""
 there=hub.api_opt('get_project',{'history':False},project_id=record['meta']['project_id'],revision=revision)['manifest']; what=record['manifest']
 if (record['changed'] or record['deleted']) and not (revision>record['meta']['base_revision'] and all(there.get(n)==what[n] for n in record['changed']) and not any(n in there for n in record['deleted'])): return ''
 return tree_sha(there)
class HubRestored(RuntimeError):
 """The hub no longer has the revision this folder is based on: it was put back from a backup. sure=False: worked out from the file lists, for a
 folder without a fingerprint; .differ then lists the files recorded here otherwise than on the hub."""
 def __init__(self,message,sure=True,differ=()): super().__init__(message); self.sure,self.differ=sure,list(differ)
RESTORED=('Nothing was changed here or on the hub. Choose one:\n'
 '  aihub.py push --after-restore --summary "..."   sends this folder\'s version to the hub as a new save (files only the hub has are kept and fetched)\n'
 '  aihub.py pull --after-restore                   takes the hub\'s version (files here that differ are first copied to .aihub/kept)')
def get_latest(hub,state,**kw): return hub.api_opt('get_project',{'history':False},project_id=state['project'],**kw)
def no_further(hub,state,remote,revision):
 """The hub's answer for `revision`, in the form of get_latest's, when the hub is further on than that (aihub-1.94.0). Never one below what this
 folder already has. `remote`, the latest, stays when it is no newer than that, as on a hub put back from a backup, and when an old hub does not
 say which revision it answered with. A revision whose files the hub no longer keeps is an error: a later save has a task of its own."""
 n=max(revision,state['revision'])
 if n>=remote['revision']: return remote
 at=hub.api_opt('get_project',{'history':False},project_id=state['project'],revision=n)
 return {**at,'revision':n} if at.get('selected_revision')==n else remote
ASK_AGAIN=2   # seconds
def check_restored(hub,state,remote):
 """_went_back, but one answer is not enough to stop a deploy: the hub is asked once more after a moment, and only a second answer that says the
 same counts. When it does not, `remote` becomes that newer answer, so the caller goes on with that."""
 try: return _went_back(hub,state,remote)
 except HubRestored: time.sleep(ASK_AGAIN)
 again=get_latest(hub,state); remote.clear(); remote.update(again)
 return _went_back(hub,state,remote)
def _went_back(hub,state,remote):
 """Stop when the hub went back to a backup; otherwise a file of this folder that the hub lost looks like one that someone deleted. That is so when
 - the hub's latest revision is below this folder's, or
 - it has another file list under this folder's revision number than the fingerprint this folder keeps (`hub`), or
 - a folder without a fingerprint (last synchronized by an older client) holds a file that is not in the hub's revision of that number and that the
   hub's whole file history never had (HubRestored.sure is False: pull goes on when nothing was edited here).
 Another version of a file proves nothing without a fingerprint: the hub merges a save onto its own start page or notes revision (1.123.0), and an
 older client then recorded a text the hub never stored. Returns those files, so sync and pull keep a copy before they take the hub's version."""
 n,latest=state['revision'],remote['revision']
 if not n: return []
 if latest<n: raise HubRestored(f'The hub is at revision {latest}, but this folder already had revision {n}: the hub was probably put back from a backup. '+RESTORED)
 at=remote
 if latest>n:
  try: at=hub.api_opt('get_project',{'history':False},project_id=state['project'],revision=n)
  except RuntimeError as e:
   if 'pruned' in str(e) or 'not found' in str(e): return []   # the hub no longer has that revision's file list: nothing to compare
   raise
 if at.get('selected_revision')!=n: return []
 known=state.get('hub') or {}
 if known.get('revision')==n and known.get('sha'):
  if known['sha']==tree_sha(at['manifest']): return []
  raise HubRestored(f'The hub\'s revision {n} is not the revision {n} this folder has: the hub was probably put back from a backup and saved to again since. '+RESTORED)
 mine,theirs=state['manifest'],at['manifest']; differ=sorted(p for p in mine if mine[p]!=theirs.get(p))
 for p in [p for p in differ if p not in theirs][:20]:
  if _never_had(hub,state['project'],p):
   raise HubRestored(f'This folder saved {p} by revision {n}, but the hub never had it: the hub was probably put back from a backup and saved to again since, or that save did not reach it whole. '+RESTORED,False,differ)
 return differ
def _never_had(hub,project,path):
 """Whether the hub's file history says for certain that this path was never in the project. Not known (an older hub, history still being filled
 in, a path it refuses) counts as no."""
 try: got=hub.api('file_history',project_id=project,path=path,limit=5)
 except RuntimeError as e:
  if isinstance(e.__cause__,getattr(hub,'TransientError',())): raise
  return False
 return got.get('complete') is True and not any(v.get('hash') for v in got.get('versions') or [])
def keep_unmatched(hub,root,names):
 """Before sync or pull takes the hub's version of files whose version here the hub may never have had (check_restored)."""
 if names: print(f'Kept a copy of {", ".join(names[:8])}{f" and {len(names)-8} more" if len(names)>8 else ""} in {keep_copies(hub,root,names)}/: the hub has another version than this folder recorded')
def gitignore_news(hub,root,state):
 """What .gitignore keeps on this computer and was not said before (state['kept_here'], up to 500 names): a new file beside shared ones is easy to miss."""
 told=state.get('kept_here'); told=told if isinstance(told,list) else []; names=left_out_by_gitignore(hub,root)
 new=[n for n in names if n not in set(told)] if len(told)<500 else []   # past 500 only status tells them all
 if new: state['kept_here']=names[:500]
 return new
def say_gitignore(names):
 if names: print('Not sent, because .gitignore leaves it out: '+', '.join(names[:8])+(f' and {len(names)-8} more' if len(names)>8 else '')+'. To send one all the same, add a line with ! and its name to .aihubignore')
def say_unread(names):
 names=sorted(names)
 if names: print('Cannot be read here, so left as it is and not compared with the hub: '+', '.join(names[:8])+(f' and {len(names)-8} more' if len(names)>8 else ''))
def ignored_step(disk_hash,there,known,remote):
 """What to do with a hub path this folder ignores: (take the hub's?, the hash to remember, is this the person's own version?). remote: the
 hub's hash; known: the hub's hash the file here came from. A missing file is fetched once; a file still as the hub had it is updated; anything
 else is this computer's own and stays."""
 if disk_hash==remote: return False,remote,False
 if disk_hash is None: return (False,known or '',False) if there or known else (True,remote,False)
 if known and disk_hash==known: return True,remote,False
 return False,known or '',remote!=known
def ignored_on_hub(hub,root,remote,local,names):
 """push --remove-ignored: the hub's files that this folder ignores, or those of `names` (a folder ends in /); a name that is not one is refused."""
 held,_=split_paths(hub,remote['manifest']); found=left_here(hub,root,held,local)
 if not names: return sorted(found)   # not what .gitignore names in a folder without git: someone may share that on purpose, so it takes a name
 found|=set(on_hub_anyway(hub,root,held))
 asked={n.replace('\\','/').removeprefix('./') for n in names}; out={p for p in found if p in asked or any(n.endswith('/') and p.startswith(n) for n in asked)}
 wrong=sorted(n for n in asked if not any(p==n or (n.endswith('/') and p.startswith(n)) for p in out))
 if wrong: raise RuntimeError('Not an ignored file on the hub: '+', '.join(wrong)+(' (ignored and on the hub: '+', '.join(sorted(found)[:20])+')' if found else ''))
 return sorted(out)
def say_ignored(own,stopped=(),gone=()):
 for names,text in ((own,'Left alone, because it is ignored here (or cannot be saved) and differs from the hub\'s version: {}. To take the hub\'s (yours is copied to .aihub/kept first): aihub.py sync --theirs FILE'),
                    (stopped,'Now ignored here, so no longer synchronized; the hub and other computers keep their copy: {}. To remove it from the hub too: aihub.py push --remove-ignored --summary "..."'),
                    (gone,'No longer on the hub; the copy here stays, because it is ignored: {}')):
  names=sorted(names)
  if names: print(text.format(', '.join(names[:8])+(f' and {len(names)-8} more' if len(names)>8 else '')))
def _clear(folder):
 """Remove a folder of ours, read-only files in it too: Windows deletes none of those as they are (a client before this one left them)."""
 for f in folder.rglob('*') if folder.is_dir() else ():
  with contextlib.suppress(OSError):
   if not os.stat(f).st_mode&0o200: os.chmod(f,0o600)
 shutil.rmtree(folder,ignore_errors=True)
@contextlib.contextmanager
def staging(root):
 """(folder for finished downloads, folder where unfinished ones wait to be resumed)."""
 stage=root/'.aihub'/'staging'; _clear(stage); stage.mkdir(parents=True,exist_ok=True)   # a leftover that another program holds open stays, under it
 partial=root/'.aihub'/'partial'; partial.mkdir(parents=True,exist_ok=True)
 try: yield stage,partial
 finally: _clear(stage)
