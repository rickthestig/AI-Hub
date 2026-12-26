"""Moved files (hub 1.299.0, docs/file-editor.md "Rename, move, copy and remove"): where a file came from and which files name it. Keeps nothing itself.

fm_moves: a revision that takes a file away and adds one with the same contents has moved it, whoever saved it and whatever the save's words say. It is worked
out from file_versions when somebody asks. Several files with the same contents are told apart by how much of their paths' end is the same; where two fit
equally well, or an empty file only looks moved because all empty files are alike, nothing is said.

file_mentions: the text files of the latest revision that hold a file's name, for the question before a rename, a move or a removal. It reads the
files as they are (the word index knows words, not names such as notes-2.md), within a budget; complete=false says that it did not get through."""
import hashlib, re, time, urllib.parse
from hubstore.db import connect
from hubstore.lookups import _manifest, project

FM_PAIRS=40_000            # files added times files removed with the same contents that are compared in one revision
FM_NAMES=50; FM_SKIP=1000; FM_LISTED=200
FM_FILE=1024*1024; FM_BYTES=48*1024*1024; FM_SECONDS=3.0; FM_BATCH=40
FM_EMPTY=hashlib.sha256(b'').hexdigest()

def _fm_near(a,b):
 """How much of the end of two paths is the same, in whole parts."""
 n=0
 for x,y in zip(reversed(a.split('/')),reversed(b.split('/'))):
  if x!=y: break
  n+=1
 return n
def _fm_pairs(added,gone,empty=False):
 """{new path: old path} for files with the same contents: the best fit first, and no answer where two fit equally well."""
 if len(added)*len(gone)>FM_PAIRS: return {}
 left=sorted(((_fm_near(a,g),a,g) for a in added for g in gone),key=lambda x:(-x[0],x[1],x[2])); out={}; used=set(); i=0
 while i<len(left):
  score=left[i][0]; same=[]
  while i<len(left) and left[i][0]==score: same.append(left[i][1:]); i+=1
  same=[(a,g) for a,g in same if a not in out and g not in used]
  if empty and not score: break
  for a,g in same:
   if sum(1 for x in same if x[0]==a)==1 and sum(1 for x in same if x[1]==g)==1: out[a]=g; used.add(g)
 return out
def fm_moves(c,project_id,revision):
 """What this revision moved: ({new path: old path}, {old path: new path})."""
 gone={}
 for path,h in c.execute("SELECT d.path,(SELECT p.hash FROM file_versions p WHERE p.project=d.project AND p.path=d.path AND p.revision<d.revision ORDER BY p.revision DESC LIMIT 1)"
   " FROM file_versions d WHERE d.project=? AND d.revision=? AND d.op='delete'",(project_id,revision)).fetchall():
  if h: gone.setdefault(h,[]).append(path)
 if not gone: return {},{}
 added={}
 for path,h in c.execute("SELECT path,hash FROM file_versions WHERE project=? AND revision=? AND op='add'",(project_id,revision)).fetchall():
  if h in gone: added.setdefault(h,[]).append(path)
 came={}
 for h,paths in added.items(): came.update(_fm_pairs(paths,gone[h],h==FM_EMPTY))
 return came,{old:new for new,old in came.items()}
def fm_note(c,project_id,path,versions,seen=None):
 """Adds moved_from (a version that added the file) and moved_to (one that took it away) to rows with revision and op."""
 seen={} if seen is None else seen
 for v in versions:
  if v['op'] not in ('add','delete') or v['revision']<2: continue
  if v['revision'] not in seen: seen[v['revision']]=fm_moves(c,project_id,v['revision'])
  other=seen[v['revision']][0 if v['op']=='add' else 1].get(path)
  if other: v['moved_from' if v['op']=='add' else 'moved_to']=other

def _fm_needles(names):
 """What to look for: each name as it is and as it stands in a web address. A folder ends in /."""
 out=[]
 for name in names:
  for text in dict.fromkeys((name,urllib.parse.quote(name))):
   raw=text.encode('utf-8'); out.append((raw,re.compile(rb'(?<![\w-])'+re.escape(raw)+(b'' if name.endswith('/') else rb'(?![\w-])'))))
 return out
def _fm_line(data,needles):
 """The first line (1-based) that holds one of the names, or 0."""
 at=[m.start() for raw,rx in needles if raw in data for m in [rx.search(data)] if m]
 return data.count(b'\n',0,min(at))+1 if at else 0
def file_mentions(project_id: str,names: list[str],skip: list[str] | None=None):
 """Which text files of the latest revision hold these names as whole names (file names such as notes.md, or a folder's name ending in /): files, each with the
 path and the first line that does, count (all of them; files lists the first ones) and complete, false when the project was too large to read through.
 skip: paths, or folders ending in /, that do not count. Read-only."""
 for what,v,most in (('names',names,FM_NAMES),('skip',skip or [],FM_SKIP)):
  if not isinstance(v,list) or len(v)>most or any(not isinstance(x,str) or not x.strip('/ ') or len(x)>500 for x in v): raise ValueError(f'{what} is a list of at most {most} names')
 if not names: raise ValueError('Say which names to look for')
 needles=_fm_needles(names); out=skip or []; end=time.monotonic()+FM_SECONDS; used=0; complete=True; found=[]
 with connect() as c:
  p=project(c,project_id); manifest=_manifest(c,project_id,p['revision'])
  paths=[x for x in sorted(manifest) if not any(x==s or s.endswith('/') and x.startswith(s) for s in out)]
  for i in range(0,len(paths),FM_BATCH):
   part=paths[i:i+FM_BATCH]; hashes=list(dict.fromkeys(manifest[x] for x in part))
   if time.monotonic()>end or used>FM_BYTES: complete=False; break
   lines={}
   for h,data in c.execute(f"SELECT hash,data FROM blobs WHERE length(data)<=? AND hash IN ({','.join('?'*len(hashes))})",(FM_FILE,*hashes)):
    data=bytes(data); used+=len(data)
    if b'\x00' not in data[:8192]: lines[h]=_fm_line(data,needles)
   found+=[dict(path=x,line=lines[manifest[x]]) for x in part if lines.get(manifest[x])]
 return dict(project=project_id,revision=p['revision'],files=found[:FM_LISTED],count=len(found),complete=complete)
