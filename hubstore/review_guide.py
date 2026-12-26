"""A change in an order that reads as a story (hub 1.243.0, docs/reviewing-changes.md): by rules alone, no model.

The same guide serves every place a person reads a change: the decision page and Approvals (a proposed change, a skill version, a hub-wide
memory), a project's comparison of two revisions, and the work of a board task. The order, each file saying in a few words why it is there:
- core: what the other changed files use, and the largest changes.
- uses: what builds on them (it imports a changed file), nearest first.
- rest: small changes nothing else here uses. setup: settings, data and pictures. tests, after what they test. docs.
- folded: lock files and generated files (told by their name, never by what the file says about itself), files that only moved or got a new name,
  and changes of white space alone. Each keeps its own line saying what it is, and opens like any other. In a language where indentation means
  something (Python, YAML) a changed indentation is not white space alone.
What imports what is read as the project graph reads it (hubstore/graph.py), among the changed files only. A large change stays fast: files are
looked into within a budget of bytes and seconds, the rest are placed by name (partial says so), and diffs that do not fit the first answer are
fetched one file at a time (review_file).

Reading marks (review_reads) belong to a person and a change. A file's mark holds the fingerprint of both its sides, so a newer version of the
file reads as "changed since you read it", and an untouched one stays read. Which versions are the same change: see _rvg_scope.
Every top-level name starts with rvg_, _rvg_, RVG_ or review_."""
import hashlib, json, posixpath, re, time
from collections import Counter
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project
from hubstore.policy import Forbidden
from hubstore.settings import MAX_DIFF_FILE, MAX_DIFF_TEXT
from hubstore.textpatch import unified_lines

RVG_BYTES=24<<20; RVG_SECONDS=2.0   # what one guide reads at most
RVG_INLINE=250_000                  # characters of diffs sent with the list; the others are fetched when their file is opened
RVG_MOVE_TRIES=40; RVG_MOVE_LIKE=0.6; RVG_MOVE_SIZE=200_000
RVG_MARKS=2000                      # files marked in one call
RVG_LOCKS=re.compile(r'(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|poetry\.lock|uv\.lock|pdm\.lock|Pipfile\.lock|Cargo\.lock|go\.sum|composer\.lock|Gemfile\.lock|flake\.lock|packages\.lock\.json)$')
RVG_MADE=re.compile(r'\.min\.(js|css)$|\.(js|css)\.map$|_pb2(_grpc)?\.pyi?$|\.pb\.go$|\.snap$|(^|/)(dist|build|node_modules|__pycache__|__snapshots__)/')
RVG_TESTS=re.compile(r'(^|/)([^/]*[_-])?(tests?|__tests__|specs?|testdata|fixtures)/',re.I)
RVG_DOCS=re.compile(r'\.(md|markdown|mdx|rst|adoc|asciidoc|tex|docx?|odt|pdf)$|(^|/)(docs?|documentation)/[^/]*\.(txt|html?)$|(^|/)(readme|licen[cs]e|changelog|changes|authors|contributing|notice|copying)(\.[a-z]+)?$',re.I)
RVG_PICTURES=re.compile(r'\.(png|jpe?g|gif|webp|bmp|ico|avif|svg|woff2?|ttf|otf|mp3|mp4|mov|wav)$',re.I)
RVG_SHOWN=re.compile(r'\.(png|jpe?g|gif|webp|bmp|ico|avif|svg)$',re.I)   # what a browser shows as a picture: IMAGE_TYPES in static/js/files.js
RVG_CODE=re.compile(r'\.(py|pyi|[cm]?[jt]sx?|go|java|kts?|scala|groovy|rb|rs|c|h|cc|cpp|cxx|hpp|cs|fs|vb|php|swift|m|mm|dart|lua|pl|pm|r|jl|ex|exs|erl|clj|hs|ml|sql|sh|bash|zsh|ps1|psm1|bat|cmd|vue|svelte|astro|html?|css|scss|sass|less|graphql|proto|tf|ipynb|sol|zig|nim)$',re.I)
RVG_INDENT=re.compile(r'\.(py|pyi|ya?ml|sass|haml|pug|slim|coffee|nim|fs|hs|mk|styl|rst|ipynb)$|(^|/)(Makefile|makefile|GNUmakefile)$',re.I)
RVG_SECTIONS=(('core','Start here','What the other changes rest on, and the largest changes'),('uses','What builds on it','These use the files above'),
 ('rest','Also changed','Small changes that nothing else here uses'),('setup','Settings, data and pictures',''),('tests','Tests',''),('docs','Documents',''),
 ('folded','Folded','Nothing here was written by hand, or only its place or its white space changed. Open any of them to see it.'))

# ---- which change, and who may read it ----------------------------------------------------------------------------------------------------
def _rvg_text(c,h):
 """A stored file as text ('' when absent), or None: binary, stored in parts or too large to compare."""
 if not h: return ''
 row=c.execute('SELECT length(data) FROM blobs WHERE hash=?',(h,)).fetchone()
 if not row or row[0] is None or row[0]>MAX_DIFF_FILE: return None
 data=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0])
 if b'\x00' in data: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None
def _rvg_sha(text): return hashlib.sha256(text.encode('utf-8','surrogatepass')).hexdigest()
def _rvg_may(c,actor,project_id):
 """A narrower hub admin reads a project here only when their own key may read it, as in the rest of the portal."""
 if not actor or actor.get('role')=='owner': return
 from hubstore.access import _readable
 mine=_readable(c,actor.get('key') or '')
 if mine is not None and project_id not in mine: raise Forbidden('You are not a member of this project')
def rvg_task_of(c,handoff):
 """The board task a hand-off worked on: (id, title, status), or None."""
 if not handoff or handoff=='api': return None
 r=c.execute('SELECT id,title,status FROM board_tasks WHERE handoff=?',(handoff,)).fetchone()
 if not r:
  a=c.execute('SELECT task FROM board_attempts WHERE handoff=? ORDER BY id DESC LIMIT 1',(handoff,)).fetchone()
  r=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(a[0],)).fetchone() if a else None
 return dict(r) if r else None
def _rvg_handoff(c,proposal):
 r=c.execute('SELECT id FROM prompt_handoffs WHERE worker_proposal=?',(proposal,)).fetchone()
 return r[0] if r else ''
def _rvg_scope(c,r):
 """What stays one change through its versions: the board task that made it, the repair it is for, or the change its author proposed next
 after someone asked for changes on the one before."""
 task=rvg_task_of(c,_rvg_handoff(c,r['id']))
 if task: return 'task:'+task['id'],task
 rep=c.execute('SELECT id FROM mf_repairs WHERE proposal=?',(r['id'],)).fetchone()   # hubstore/maint_fix.py
 if rep: return 'repair:'+rep[0],None
 first=r['id']; at=r['created']
 for _ in range(20):
  was=c.execute('SELECT id,created FROM change_proposals WHERE project=? AND key=? AND created<? ORDER BY created DESC LIMIT 1',(r['project'],r['key'],at)).fetchone()
  if not was or not c.execute('SELECT 1 FROM cr_feedback WHERE proposal=? AND at<?',(was['id'],at)).fetchone(): break
  first,at=was['id'],was['created']
 return 'change:'+first,None
def _rvg_revisions(c,pid,a,b):
 """(old manifest, new manifest) of two revisions; a=0 is the empty project."""
 return _manifest(c,pid,a) if a else {},_manifest(c,pid,b)
def rvg_subject(c,actor=None,item='',project_id='',a=None,b=None,task='',load=True):
 """The change to read, as one of: item (an Approvals item: change:, skill: or memory:), task (a board task's own work) or project_id with two
 revisions. Returns {kind, scope, project, version, made, title, files: [(path, status, old hash, new hash)], text(path, side), ...}; without
 load only who and what it is, which is all a mark needs."""
 given=[bool(item),bool(task),bool(project_id)]
 if sum(given)!=1 or not all(isinstance(x,str) for x in (item,task,project_id)): raise ValueError('Name one change: an item, a task, or a project and two revisions')
 s=dict(kind='',scope='',project='',version='',made=0.0,title='',files=[],conflicts=[],task=None,proposal='',a=None,b=None,notes='')
 if task:
  t=c.execute('SELECT id,title,status,project,handoff,kind FROM board_tasks WHERE id=?',(task,)).fetchone()
  if not t: raise ValueError('No such task on the board')
  if not t['project']: raise ValueError('This task names no project, so it has no change to read')
  _rvg_may(c,actor,t['project']); s.update(kind='task',scope='task:'+t['id'],project=t['project'],title=t['title'],task=dict(id=t['id'],title=t['title'],status=t['status']))
  if not load: return s
  return _rvg_task(c,s,dict(t))
 if project_id:
  p=project(c,project_id); _rvg_may(c,actor,project_id)
  for v in (a,b):
   if v is not None and (not isinstance(v,int) or isinstance(v,bool) or v<0): raise ValueError('a and b are revision numbers')
  if a is None: raise ValueError('a is the older revision (0 for the empty project)')
  b=p['revision'] if b is None else b
  s.update(kind='compare',scope=f'compare:{project_id}:{a}',project=project_id,version=f'r{b}',a=a,b=b,title=f'Revision {a} to {b}')
  if not load: return s
  old,new=_rvg_revisions(c,project_id,a,b)
  r=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(project_id,b)).fetchone(); s['made']=r[0] if r else 0.0
  return _rvg_fill(c,s,old,new)
 kind,_,ref=item.partition(':')
 if kind=='change':
  from hubstore.proposals import _cr_proposal,_cr_try
  r=_cr_proposal(c,ref)
  if not r: raise ValueError('No such change: it may have been decided long ago')
  s['scope'],s['task']=_rvg_scope(c,r)
  handoff=_rvg_handoff(c,r['id'])
  s.update(kind='change',project=r['project'],version='h:'+handoff if s['task'] else item,made=r['created'],title=r['title'],proposal=r['id'],who=r['who'],state=r['state'],key=r['key'])
  if r['state'] not in ('open','landing'): _rvg_may(c,actor,r['project'])   # one that waits is every admin's to read, as in Approvals; a decided one is its project's history
  if not load: return s
  if r['state'] not in ('open','landing'):
   if r['revision']: return _rvg_landed(c,s,r['revision'])
   raise ValueError('That change no longer waits, and it was not saved: there is nothing left to read')
  latest,current,manifest,texts,done,conflicts=_cr_try(c,r['project'],r['base_rev'],json.loads(r['edits']))
  s['conflicts']=[dict(path=x.get('path',''),reason=x.get('reason','')) for x in conflicts or []]
  return _rvg_fill(c,s,current,manifest,texts,{} if conflicts else done)
 if kind in ('skill','memory'):
  from hubstore.reviews import _review_sides
  r=c.execute('SELECT * FROM content_reviews WHERE id=? AND kind=?',(ref,kind)).fetchone()
  if not r: raise ValueError('No such request waiting: it may have been decided already')
  s.update(kind=kind,scope=f'{kind}:{r["name"]}',version=item,made=r['at'],title=r['name'])
  if not load: return s
  old,new=_review_sides(c,r); ho={p:_rvg_sha(t) for p,t in old.items()}; hn={p:_rvg_sha(t) for p,t in new.items()}
  s['files']=_rvg_changed(ho,hn); s['text']=lambda path,side: (old if side=='old' else new).get(path,''); s['known']=lambda path,side: path in (old if side=='old' else new); s['man']=set(new)
  return s
 raise ValueError('Name a change from Approvals (change:, skill: or memory:), a task, or a project and two revisions')
def _rvg_changed(old,new,only=None):
 return [(p,'added' if p not in old else 'removed' if p not in new else 'changed',old.get(p,''),new.get(p,'')) for p in sorted(set(old)|set(new)) if old.get(p)!=new.get(p) and (only is None or p in only)]
def _rvg_fill(c,s,old,new,texts=None,only=None):
 """The files that differ between two manifests; texts are new sides not stored yet (a proposed change), only limits it to these paths."""
 texts=texts or {}
 if texts: new=dict(new,**{p:_rvg_sha(t) for p,t in texts.items()})
 def text(path,side):
  if side=='new' and path in texts: return texts[path]
  return _rvg_text(c,(old if side=='old' else new).get(path))
 s['pic']=lambda a,b: a!=b and all(c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() for h in (a,b) if h)   # stored: a proposed text is not yet
 s['files']=_rvg_changed(old,new,only); s['text']=text; s['known']=lambda path,side: path in (old if side=='old' else new); s['man']=set(new)
 return s
def _rvg_landed(c,s,rev):
 old,new=_rvg_revisions(c,s['project'],_rvg_before(c,s['project'],rev),rev); s.update(a=rev-1,b=rev)
 return _rvg_fill(c,s,old,new)
def _rvg_before(c,pid,rev):
 """The newest kept revision before this one (0: none), so a change can still be read when the one right before it was pruned."""
 r=c.execute('SELECT MAX(revision) FROM checkpoints WHERE project=? AND revision<?',(pid,rev)).fetchone()
 return r[0] or 0
def _rvg_task(c,s,t):
 """A board task's change: the one it proposed last when that still waits, else what all its saves changed, from before the first of them."""
 from hubstore.work_log import _handoff_rows,_tagged_saves
 rows=_handoff_rows(c,t)
 for h in reversed(rows):
  p=c.execute("SELECT * FROM change_proposals WHERE id=? AND state IN ('open','landing')",(h['worker_proposal'],)).fetchone() if h['worker_proposal'] else None
  if p: return dict(rvg_subject(c,None,item='change:'+p['id']),kind='task',title=s['title'],scope=s['scope'],task=s['task'],version='h:'+h['id'])
 saves=[]; last=None
 for h in rows:
  got=_tagged_saves(c,t['project'],h)
  if got: saves+=got; last=h
 saves=sorted(set(saves))
 kept=[r for r in saves if c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(t['project'],r)).fetchone()]
 if not kept: raise ValueError('Its saves were pruned, so there is nothing left to read' if saves else 'This task has saved no change yet')
 touched=set()
 for r in kept:
  o,n=_rvg_revisions(c,t['project'],_rvg_before(c,t['project'],r),r); touched|={p for p in set(o)|set(n) if o.get(p)!=n.get(p)}
 a,b=_rvg_before(c,t['project'],kept[0]),kept[-1]; old,new=_rvg_revisions(c,t['project'],a,b)
 made=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(t['project'],b)).fetchone()[0]
 s.update(version='h:'+last['id'],made=made,a=a,b=b)
 others=[r for r in range(kept[0],b+1) if r not in saves]
 if others: s['notes']=f'It shows the files this task saved, from revision {a} to {b}. Other saves came in between, so a file that others changed too shows their lines as well.'
 return _rvg_fill(c,s,old,new,only=touched)

# ---- what a file is, and what it uses -------------------------------------------------------------------------------------------------------
def _rvg_role(path):
 if RVG_LOCKS.search(path): return 'lock'
 if RVG_MADE.search(path): return 'made'
 from hubstore.graph import GR_TEST
 if GR_TEST.search(path) or RVG_TESTS.search(path): return 'tests'
 if RVG_DOCS.search(path): return 'docs'
 if RVG_PICTURES.search(path): return 'pictures'
 return 'code' if RVG_CODE.search(path) else 'setup'
_RVG_FROM=re.compile(r'^[ \t]*from[ \t]+(\.*)([A-Za-z_][\w.]*)?[ \t]+import[ \t]+(?:\(([^)]{0,4000})\)|([^\n#]*))',re.M)
_RVG_IMPORT=re.compile(r'^[ \t]*import[ \t]+([^\n#]+)',re.M)
_RVG_JS=re.compile(r'''(?:import\s[^'"]{0,2000}?from\s*|export\s[^'"]{0,2000}?from\s*|import\s*\(\s*|require\s*\(\s*|import\s+)['"](\.{1,2}/[^'"\n]{1,300})['"]''')   # graph's, with a limit on how far it looks: a file may be written to be slow
RVG_IMPORTS=3000   # import lines read per file
def _rvg_py(path,text,man,ends):
 """The changed Python files one file imports. ends: {last part of the path: [changed paths]}."""
 here=posixpath.dirname(path); out=set()
 def find(base):   # an exact file of the project decides; else a changed file whose path ends so (a src/ folder), the nearest one
  for cand in (base+'.py',base+'/__init__.py'):
   if cand in man: return cand
   near=[p for p in ends.get(cand.rsplit('/',1)[-1],()) if p.endswith('/'+cand)]
   if near: return max(near,key=lambda p:(len(posixpath.commonprefix([p,path])),p))
  return None
 def down(mod):   # a.b.c: a/b/c.py, else a/b.py, else a.py
  parts=mod.split('.')
  for n in range(len(parts),0,-1):
   t=find('/'.join(parts[:n]))
   if t: return t
  return None
 for dots,mod,many,one in _RVG_FROM.findall(text)[:RVG_IMPORTS]:
  names=[x.split(' as ')[0].strip() for x in (many or one).replace('\n',' ').split(',')]; names=[x for x in names if re.fullmatch(r'[A-Za-z_]\w*',x)][:200]
  if dots:
   base=here
   for _ in dots[1:]: base=posixpath.dirname(base)
   base=posixpath.join(base,*(mod.split('.') if mod else ())) if base or mod else base
   hits=[t for t in (find(posixpath.join(base,n)) for n in names) if t] or [find(base)] if base else [find(n) for n in names]
  else: hits=[t for t in (find('/'.join(mod.split('.')+[n])) for n in names) if t] or [down(mod)] if mod else []
  out.update(h for h in hits if h)
 for line in _RVG_IMPORT.findall(text)[:RVG_IMPORTS]:
  for part in line.split(',')[:50]:
   mod=part.split(' as ')[0].strip()
   if re.fullmatch(r'[A-Za-z_][\w.]*',mod):
    t=down(mod.strip('.'))
    if t: out.add(t)
 return out
def _rvg_uses(path,text,man,changed,ends):
 """The changed files this one imports, as the project graph reads imports."""
 if path.endswith(('.py','.pyi')): got=_rvg_py(path,text,man,ends)
 elif re.search(r'\.([cm]?[jt]sx?|vue|svelte)$',path):
  from hubstore.graph import _js_target
  got={_js_target(path,rel,man) for rel in _RVG_JS.findall(text)[:RVG_IMPORTS]}
 else: return set()
 return {t for t in got if t and t!=path and t in changed}
def _rvg_levels(names,uses):
 """{file: how many steps it stands above files that use no other changed file}. A circle of imports is broken at its most used file."""
 left=set(names); users={}; need={}; out={}; level=0
 for f in names:
  mine=[t for t in uses.get(f,()) if t in left]; need[f]=len(mine)
  for t in mine: users.setdefault(t,[]).append(f)
 free=[f for f in names if not need[f]]
 while left:
  if not free: free=[max(left,key=lambda f:(len(users.get(f,())),f))]
  after=[]
  for f in free: out[f]=level; left.discard(f)
  for f in free:
   for u in users.get(f,()):
    need[u]-=1
    if not need[u] and u in left: after.append(u)
  free=after; level+=1
 return out

# ---- the order --------------------------------------------------------------------------------------------------------------------------------
def _rvg_plain(path,text):
 """The text without what counts as white space alone: line endings, blank lines, spaces at the end, and (where indentation means nothing) how
 much of it there is between words."""
 lines=[x.rstrip() for x in text.splitlines()]; lines=[x for x in lines if x]
 return lines if RVG_INDENT.search(path) else [' '.join(x.split()) for x in lines]
def _rvg_diff(old,new,path,was=''):
 """(diff text, cut)."""
 lines=list(unified_lines(old.splitlines(),new.splitlines(),'a/'+(was or path),'b/'+path,lineterm=''))
 text='\n'.join(lines)
 return text[:MAX_DIFF_TEXT],len(text)>MAX_DIFF_TEXT
def _rvg_counts(diff):
 add=rem=0
 for x in diff.split('\n')[2:]:
  if x.startswith('+'): add+=1
  elif x.startswith('-'): rem+=1
 return add,rem
def _rvg_like(a,b):
 """How much of two texts is the same lines, 0 to 1."""
 x,y=[l for l in a.splitlines() if l.strip()],[l for l in b.splitlines() if l.strip()]
 if len(x)<5 or len(y)<5: return 0.0
 return 2*sum((Counter(x)&Counter(y)).values())/(len(x)+len(y))
def _rvg_moves(s,read):
 """{new path: (old path, whether anything else changed)}: a removed and an added file with the same content, or nearly the same lines."""
 gone=[f for f in s['files'] if f[1]=='removed']; come=[f for f in s['files'] if f[1]=='added']; out={}; taken=set()
 empty=_rvg_sha('')
 for f in gone:
  if f[2]==empty: continue
  same=[g for g in come if g[3]==f[2] and g[0] not in out]
  if same:
   best=max(same,key=lambda g:(posixpath.basename(g[0])==posixpath.basename(f[0]),len(posixpath.commonprefix([g[0],f[0]])))); out[best[0]]=(f[0],False); taken.add(f[0])
 gone=[f for f in gone if f[0] not in taken]; come=[f for f in come if f[0] not in out]
 if not gone or not come or len(gone)>RVG_MOVE_TRIES or len(come)>RVG_MOVE_TRIES: return out
 ext=lambda p: posixpath.splitext(p)[1]
 pairs=[]
 for f in gone:
  a=read(f[0],'old')
  if not a or len(a)>RVG_MOVE_SIZE: continue
  for g in come:
   if ext(f[0])!=ext(g[0]): continue
   b=read(g[0],'new')
   if not b or len(b)>RVG_MOVE_SIZE: continue
   k=_rvg_like(a,b)
   if k>=RVG_MOVE_LIKE: pairs.append((k,f[0],g[0]))
 for k,f,g in sorted(pairs,key=lambda x:(-x[0],x[1],x[2])):
  if f in taken or g in out: continue
  out[g]=(f,True); taken.add(f)
 return out
def _rvg_names(paths,most=2):
 """a.py and b.py, or a.py and 4 others: by their file name, or the whole path where two share one."""
 names=Counter(p.rsplit('/',1)[-1] for p in paths); say=[p.rsplit('/',1)[-1] if names[p.rsplit('/',1)[-1]]==1 else p for p in paths]
 if len(say)<=most: return ' and '.join(say)
 return f'{say[0]} and {len(say)-1} others'
def rvg_order(s):
 """The files of a subject in the order to read them: ([(section id, [entry])], partial). An entry has path, status (added, removed, changed or
 moved), was (the old path of a moved file), add and del (about: counted roughly), why, sig (the fingerprint a reading mark keeps), and diff
 with cut when there was room, binary when there is no text to show."""
 began=time.monotonic(); spent=[0]; cache={}
 def read(path,side):
  k=(path,side)
  if k not in cache:
   if spent[0]>RVG_BYTES or time.monotonic()-began>RVG_SECONDS: return None
   cache[k]=s['text'](path,side); spent[0]+=len(cache[k] or '')
  return cache[k]
 moves=_rvg_moves(s,read); left={was for was,_ in moves.values()}; sides={f[0]:f for f in s['files']}
 entries={}; unread=0; inline=RVG_INLINE
 for path,status,ho,hn in s['files']:
  if path in left: continue
  was,edited=moves.get(path,('',False))
  if was: ho=sides[was][2]; status='moved'
  e=dict(path=path,status=status,sig=hashlib.sha256(f'{was}\n{ho}\n{hn}'.encode()).hexdigest()[:32]); entries[path]=e
  if was: e['was']=was
  e['_role']=_rvg_role(path)
  if RVG_SHOWN.search(path) and s.get('pic') and s['pic'](ho,hn): e['pic']=[ho,hn]   # 1.302.0: static/js/picture-pair.js shows both
  if was and not edited: e.update(add=0,**{'del':0},_fold='moved'); continue
  if e['_role'] in ('lock','made'): e['_fold']=e['_role']; e['later']=True; continue
  old,new=(read(was or path,'old') if ho else ''),(read(path,'new') if hn else '')
  if old is None or new is None:
   if spent[0]>RVG_BYTES or time.monotonic()-began>RVG_SECONDS: unread+=1; e['later']=True
   else: e['binary']=True
   continue
  if ho and hn and not was and _rvg_plain(path,old)==_rvg_plain(path,new): e['_fold']='space'
  if time.monotonic()-began>RVG_SECONDS:   # no time left to compare it line by line: counted by which lines are new
   x,y=Counter(old.splitlines()),Counter(new.splitlines()); e.update(add=sum((y-x).values()),about=True,later=True,**{'del':sum((x-y).values())}); continue
  diff,cut=_rvg_diff(old,new,path,was); e['add'],e['del']=_rvg_counts(diff)
  if cut: e['about']=True
  if len(diff)<=inline: inline-=len(diff); e['diff']=diff; e['cut']=cut
  else: e['later']=True
 return _rvg_sections(s,entries,read),unread
def _rvg_sections(s,entries,read):
 out={k:[] for k,_,_ in RVG_SECTIONS}
 size=lambda e:(e.get('add') or 0)+(e.get('del') or 0)
 changed=set(entries); ends={}
 for p in changed:
  if p.endswith('.py'): ends.setdefault(p.rsplit('/',1)[-1],[]).append(p)
 uses={}
 for p,e in entries.items():
  if e.get('_fold') or e['_role'] not in ('code','tests'): continue
  text=read(p,'old' if e['status']=='removed' else 'new')
  if text: uses[p]=_rvg_uses(p,text,s['man'],changed,ends)
 code=[p for p,e in entries.items() if e['_role']=='code' and not e.get('_fold')]
 for p in code: uses[p]={t for t in uses.get(p,()) if t in entries and entries[t]['_role']=='code' and not entries[t].get('_fold')}
 users={}
 for p in code:
  for t in uses[p]: users.setdefault(t,[]).append(p)
 level=_rvg_levels(code,uses); biggest=max((size(entries[p]) for p in code),default=0)
 key=lambda p:(level[p],-len(users.get(p,())),-size(entries[p]),p)
 alone=[p for p in code if not uses[p] and not users.get(p)]; large={p for p in alone if size(entries[p])>=max(15,0.3*biggest)}
 if code and not any(users.values()) and not large: large={max(code,key=lambda p:(size(entries[p]),p))}
 for p in sorted(code,key=key):
  e=entries[p]; n=len(users.get(p,()))
  if p in large: e['why']='the largest change' if size(e)==biggest and len(code)>1 else 'a large change' if len(code)>1 else 'the change itself'; out['core'].append(e)
  elif level[p]==0 and n: e['why']=f'{_rvg_names(sorted(users[p]))} use{"s" if n==1 else ""} it'; out['core'].append(e)
  elif uses[p]: e['why']='uses '+_rvg_names(sorted(uses[p],key=key)); out['uses'].append(e)
  elif n: e['why']=f'{_rvg_names(sorted(users[p]))} use{"s" if n==1 else ""} it, and it uses them'; out['core'].append(e)   # a circle of imports, opened here
  else: e['why']='a small change of its own'; out['rest'].append(e)
 place={e['path']:i for i,e in enumerate(out['core']+out['uses']+out['rest'])}
 stem=lambda p: re.sub(r'^(test|spec)[_-]|[_.-]?(tests?|spec|cases)$','',posixpath.splitext(posixpath.basename(p))[0].replace('.test','').replace('.spec',''),flags=re.I).lower()
 named={}
 for p in code: named.setdefault(posixpath.splitext(posixpath.basename(p))[0].lower(),p)
 tests=[]
 for p,e in entries.items():
  if e.get('_fold'):
   e['why']={'lock':'a lock file: it follows from the packages the project names','made':'generated, by its name: its changes come from the files that make it','moved':'moved from '+e.get('was','')+', nothing else changed',
    'space':'only white space changed'}[e['_fold']]; out['folded'].append(e); continue
  if e['_role']=='tests':
   of=sorted((t for t in uses.get(p,()) if t in place),key=place.get) or [t for t in [named.get(stem(p))] if t]
   e['why']='tests '+_rvg_names(of) if of else 'part of the tests' if RVG_TESTS.search(p) else 'a test'; tests.append((min((place[t] for t in of),default=10**9),p,e))
  elif e['_role']=='docs': e['why']='a document'; out['docs'].append(e)
  elif e['_role']!='code': e['why']='a picture or other media file' if e['_role']=='pictures' else 'settings or data'; out['setup'].append(e)
 out['tests']=[e for _,_,e in sorted(tests,key=lambda x:(x[0],x[1]))]
 out['setup'].sort(key=lambda e:(e['_role']=='pictures',-size(e),e['path'])); out['docs'].sort(key=lambda e:(-size(e),e['path']))
 out['folded'].sort(key=lambda e:(('space','moved','made','lock').index(e['_fold']),e['path']))
 for e in entries.values():
  if e.get('was') and not e.get('_fold'): e['why']+='; moved from '+e['was']+', with changes'
  if e.get('binary') and e['_role'] not in ('pictures',): e['why']+='; not text, or too large to show'
  if e.get('_fold'): e['fold']=e['_fold']
  for k in ('_fold','_role'): e.pop(k,None)
 return [(k,out[k]) for k,_,_ in RVG_SECTIONS if out[k]]

# ---- the version that was read (hub 1.301.0) ------------------------------------------------------------------------------------------------------
RVG_MOVED='This changed since you read it, so nothing was decided. Read what is there now, then decide'
def rvg_seen(s):
 """The fingerprint of a change as it is now: its version and every file with its old and new side. A yes or a reply names the one that was read."""
 return hashlib.sha256(json.dumps([s['version'],s['project'],[list(f) for f in s['files']],[x.get('path','') for x in s['conflicts']]]).encode()).hexdigest()[:32]
def rvg_same(c,seen,item='',task='',actor=None):
 """Refuse a decision on a change (a task's own work, or an Approvals item) that is another one than the one that was read."""
 if not isinstance(seen,str) or not re.fullmatch(r'[0-9a-f]{32}',seen): raise ValueError('seen is the fingerprint that review_guide gave')
 try: now=rvg_seen(rvg_subject(c,actor,item=item,task=task))
 except ValueError: now=''
 if now!=seen: raise ValueError(RVG_MOVED)

# ---- reading marks ------------------------------------------------------------------------------------------------------------------------------
def _rvg_reads(c,account,scope): return {r['path']:r['sig'] for r in c.execute('SELECT path,sig FROM review_reads WHERE account=? AND scope=?',(account,scope))}
def rvg_guide(c,account,s,notes=True):
 """One subject's guide for one person: its files by section with their marks, and their notes (hubstore/review_notes.py)."""
 sections,unread=rvg_order(s); marks=_rvg_reads(c,account,s['scope']); n=dict(files=0,read=0,changed=0,folded=0)
 for sid,files in sections:
  for e in files:
   was=marks.get(e['path']); e['read']='read' if was==e['sig'] else 'changed' if was else ''
   if sid=='folded': n['folded']+=1
   else: n['files']+=1; n['read']+=e['read']=='read'; n['changed']+=e['read']=='changed'
 p=c.execute('SELECT name FROM projects WHERE id=?',(s['project'],)).fetchone() if s['project'] else None
 title={k:(t,w) for k,t,w in RVG_SECTIONS}
 out=dict(kind=s['kind'],scope=s['scope'],version=s['version'],title=_cut(s['title'],200),project=s['project'],project_name=p['name'] if p else '',a=s['a'],b=s['b'],
  seen=rvg_seen(s),sections=[dict(id=k,title=title[k][0],about=title[k][1],files=f) for k,f in sections],counts=n,conflicts=s['conflicts'][:20],about=s['notes'],waits='change:'+s['proposal'] if s['proposal'] and s.get('state')=='open' else '',
  partial=f'{unread} file{"" if unread==1 else "s"} of this large change {"was" if unread==1 else "were"} placed by name alone: open one to see what changed.' if unread else '')
 if notes:
  from hubstore.review_notes import rvn_answer,rvn_for
  out['notes']=rvn_for(c,account,s); out['answer']=rvn_answer(c,s)
 return out
def _rvg_one(s,path,read):
 """(path, old path, status, old text, new text) of one file of a subject, a moved one with its old side."""
 sides={f[0]:f for f in s['files']}
 if path not in sides: raise ValueError('That file is not part of this change any more: open the change again')
 was,_=_rvg_moves(s,read).get(path,('',False)); f=sides[path]
 old=read(was or path,'old') if (f[2] or was) else ''; new=read(path,'new') if f[3] else ''
 return was,('moved' if was else f[1]),old,new
def rvg_file(s,path):
 """The whole diff of one file (up to 200,000 characters; cut says when there is more)."""
 cache={}
 def read(p,side):
  if (p,side) not in cache: cache[(p,side)]=s['text'](p,side)
  return cache[(p,side)]
 was,status,old,new=_rvg_one(s,path,read); out=dict(path=path,status=status,version=s['version'])
 if was: out['was']=was
 if old is None or new is None: return dict(out,binary=True)
 diff,cut=_rvg_diff(old,new,path,was); add,rem=_rvg_counts(diff)
 return dict(out,diff=diff,cut=cut,add=add,**{'del':rem})
def rvg_mark(c,account,s,files,read):
 if not isinstance(files,list) or not 1<=len(files)<=RVG_MARKS: raise ValueError(f'files lists 1 to {RVG_MARKS} files')
 if not isinstance(read,bool): raise ValueError('read is true or false')
 now=time.time(); done=0
 for f in files:
  path,sig=(f.get('path'),f.get('sig')) if isinstance(f,dict) else (None,None)
  if not isinstance(path,str) or not path or len(path)>4096 or not isinstance(sig,str) or not re.fullmatch(r'[0-9a-f]{32}',sig): raise ValueError('Each file needs its path and the fingerprint the guide gave (sig)')
  if read: c.execute('INSERT OR REPLACE INTO review_reads(account,scope,path,sig,project,at) VALUES(?,?,?,?,?,?)',(account,s['scope'],path,sig,s['project'],now))
  else: c.execute('DELETE FROM review_reads WHERE account=? AND scope=? AND path=?',(account,s['scope'],path))
  done+=1
 return dict(marked=done,read=read)

# ---- the portal ----------------------------------------------------------------------------------------------------------------------------------
def _rvg_account(actor):
 from hubstore.accounts import _acc_portal
 return _acc_portal(actor)
def review_guide(item: str='',project_id: str='',a: int | None=None,b: int | None=None,task: str='',_actor=None):
 """Admin (portal): one change in the order to read it, for the person asking: item (an Approvals item: change:, skill: or memory:), task (a
 board task's own work), or project_id with revisions a and b (b: the latest). sections, each with its files (path, status, lines added and
 removed, why it stands there, read: '', read or changed since you read it, and its diff when it fits), counts, your notes on lines, and who
 answers them."""
 with connect() as c: return rvg_guide(c,_rvg_account(_actor),rvg_subject(c,_actor,item,project_id,a,b,task))
def review_file(path: str,item: str='',project_id: str='',a: int | None=None,b: int | None=None,task: str='',_actor=None):
 """Admin (portal): the whole diff of one file of a change (named as in review_guide), a moved file against its old place."""
 with connect() as c: return rvg_file(rvg_subject(c,_actor,item,project_id,a,b,task),path)
def review_mark(files: list,read: bool=True,item: str='',project_id: str='',a: int | None=None,b: int | None=None,task: str='',_actor=None):
 """Admin (portal): mark files of a change as read, or not read: [{path, sig}] as review_guide gave them. It is yours alone and follows your
 account to your other devices; a file that changes later reads as changed since you read it."""
 with connect() as c:
  s=rvg_subject(c,_actor,item,project_id,a,b,task,load=False); c.execute('BEGIN IMMEDIATE'); return rvg_mark(c,_rvg_account(_actor),s,files,read)

# ---- a maintainer's own page (hubweb/sso_ops.py): the changes waiting for their yes, never another one -----------------------------------------
def _rvg_mine(key,id):
 from hubstore.accounts import _acc_me
 from hubstore.approvals import approvals_mine
 mine=approvals_mine(key)
 if not mine['allowed']: raise Forbidden(mine['why'])
 if not isinstance(id,str) or not any(i['id']==id for i in mine['waiting']): raise ValueError('No such request waiting for your yes: it may have been decided already, or it is not yours to decide')
 return _acc_me(key)
def review_guide_mine(key,id):
 who=_rvg_mine(key,id)
 with connect() as c: return rvg_guide(c,who,rvg_subject(c,None,item=id),notes=False)
def review_file_mine(key,id,path):
 _rvg_mine(key,id)
 with connect() as c: return rvg_file(rvg_subject(c,None,item=id),path)
def review_mark_mine(key,id,files,read=True):
 who=_rvg_mine(key,id)
 with connect() as c:
  s=rvg_subject(c,None,item=id,load=False); c.execute('BEGIN IMMEDIATE'); return rvg_mark(c,who,s,files,read)
