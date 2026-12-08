"""Keep the changes made on this computer through a client update (aihub-1.21.0; aihub.py update, docs/design.md "Updates from GitHub").

.client-base/ beside aihub.py holds the files exactly as the hub last delivered them. On the next update each file the hub sends is compared
three ways: changed only on the hub, it is replaced; changed only here, it is kept; changed on both sides, the two are merged line by line when
they touch different lines and the result still compiles. Where they change the same lines the update stops before writing anything and says
which files: `aihub.py update --keep-mine` keeps this computer's version of those files, `--take-hub` installs the hub's (yours stays in
.client-versions/). Files you added (a module of your own in aihubclient/) are never touched. A computer updated before this existed has no
.client-base/: its first update replaces files as before (the old ones are kept in .client-versions/) and records the base from then on.
Standard library only, like the rest of the client."""
import shutil
from difflib import SequenceMatcher
from pathlib import Path

BASE_DIR='.client-base'
MINE,BASE,SPLIT,THEIRS='<<<<<<< yours','||||||| original','=======','>>>>>>> hub'

def _regions(base,mine,theirs):
 a=SequenceMatcher(None,base,mine,autojunk=False).get_matching_blocks(); b=SequenceMatcher(None,base,theirs,autojunk=False).get_matching_blocks()
 out,ia,ib=[],0,0
 while ia<len(a) and ib<len(b):
  (z1,m1,l1),(z2,m2,l2)=a[ia],b[ib]; s,e=max(z1,z2),min(z1+l1,z2+l2)
  if s<e: out.append((s,e,m1+s-z1,m1+e-z1,m2+s-z2,m2+e-z2))
  if z1+l1<z2+l2: ia+=1
  else: ib+=1
 out.append((len(base),len(base),len(mine),len(mine),len(theirs),len(theirs)))
 return out
def _ended(chunk): return chunk[:-1]+[chunk[-1]+'\n'] if chunk and not chunk[-1].endswith(('\n','\r')) else chunk
def merge(base,mine,theirs):
 """(merged text, number of places both sides changed differently) for three texts, by lines."""
 z,a,b=(t.splitlines(True) for t in (base,mine,theirs)); out,conflicts,iz,ia,ib=[],0,0,0,0
 for zs,ze,as_,ae,bs,be in _regions(z,a,b):
  x,y,o=a[ia:as_],b[ib:bs],z[iz:zs]
  if x or y:
   if x==y or y==o: out+=x
   elif x==o: out+=y
   else: conflicts+=1; out+=[MINE+'\n',*_ended(x),BASE+'\n',*_ended(o),SPLIT+'\n',*_ended(y),THEIRS+'\n']
  out+=a[as_:ae]; iz,ia,ib=ze,ae,be
 return ''.join(out),conflicts
def _text(data):
 if data is None or b'\0' in data: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _read(path):
 try: return Path(path).read_bytes()
 except OSError: return None
def plan(here,staged):
 """For each file the hub sends ({name: bytes}): what to write. Returns (write {name: bytes}, kept [names], merged [names], conflicts
 [(name, why)]). Nothing is written here."""
 here=Path(here); write,kept,merged,conflicts={},[],[],[]
 for name,new in staged.items():
  local,base=_read(here/name),_read(here/BASE_DIR/name)
  if local is None or local==new or base is None or local==base: write[name]=new; continue   # missing here, already the hub's, no record, or not changed here
  if new==base: kept.append(name); continue   # changed only here: the hub's copy did not change
  texts=[_text(d) for d in (base,local,new)]
  if None in texts: conflicts.append((name,'not text, changed here and on the hub')); continue
  text,places=merge(*texts)
  if places: conflicts.append((name,f'{places} place(s) changed here and on the hub')); continue
  if name.endswith('.py'):
   try: compile(text,name,'exec')
   except (SyntaxError,ValueError) as e: conflicts.append((name,f'merged, but the result does not compile ({e.__class__.__name__})')); continue
  write[name]=text.encode('utf-8'); merged.append(name)
 return write,kept,merged,conflicts
def settle(staged,write,kept,conflicts,prefer):
 """Answer every conflict with prefer ('mine' keeps this computer's file, 'hub' takes the hub's). Returns the new (write, kept)."""
 write,kept=dict(write),list(kept)
 for name,_ in conflicts:
  if prefer=='hub': write[name]=staged[name]
  else: kept.append(name)
 return write,kept
def record(here,files):
 """Remember {name: bytes} as the hub's version of each file (the base of the next update's comparison)."""
 root=Path(here)/BASE_DIR
 for name,data in files.items():
  dest=root/name; dest.parent.mkdir(parents=True,exist_ok=True); tmp=dest.with_name(dest.name+'.new'); tmp.write_bytes(data); tmp.replace(dest)
def forget(here):
 shutil.rmtree(Path(here)/BASE_DIR,ignore_errors=True)
