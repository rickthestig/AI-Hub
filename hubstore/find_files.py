"""Find anything, replace everywhere (hub 1.300.0; hubweb/find_file_ops.py, docs/find-and-replace.md): files by their name in every project, exact text in one project's files with
its lines, the edits that replace it, the hub's search with filters, and which remembered places are still there. Reads only, no table: a replacement is saved by patch_files or
propose_change like any other change, so every rule of a save holds.

- Names come from the newest file lists. A list is read once per revision and kept in memory (at most FF_KEEP paths), so a letter typed costs no reading of the data.
- Exact text is looked for in the stored files themselves: the word index knows whole words only, no punctuation. A search stops after FF_SECONDS or FF_LINES lines and says so.
- What is skipped is said: files that are no text, private ones (keys, databases and the like: git_paths.private_path) and those over FF_FILE bytes or stored in parts. A replacement
  also leaves out files somebody has locked and the part of the start page the hub writes itself.
- Who asks sees only the projects they may read (as get_project has it for a hub admin who is not an owner)."""
import json, re, time
from hubstore.admins import _projects_of
from hubstore.db import connect
from hubstore.git_paths import private_path
from hubstore.lookups import project
from hubstore.start_page import CLOSE, OPEN
from hubstore.textpatch import PatchError, apply_diff, text_lines

FF_KEEP=400_000; FF_FILE=1024*1024; FF_SECONDS=6.0; FF_LINES=1000; FF_PLACES=5000; FF_FILES=500; FF_TEXT=500; FF_NEW=2000; FF_NAMED=20; FF_HITS=200
_FF={}   # project -> (revision, updated, paths, the same in lower case)
def _ff_now(): return time.monotonic()
def _ff_mine(c,actor):
 """The projects the caller may read: None for all of them (an owner), else a set."""
 if not actor or actor.get('role')=='owner': return None
 r=c.execute('SELECT * FROM users WHERE id=?',(actor.get('user') or '',)).fetchone(); return set(_projects_of(c,dict(r))) if r else set()
def _ff_project(c,actor,project_id):
 mine=_ff_mine(c,actor)
 if mine is not None and project_id not in mine: raise ValueError('Project not found')
 return project(c,project_id)
def _ff_str(v,name,most,least=0):
 if not isinstance(v,str) or not least<=len(v)<=most: raise ValueError(f'{name} is text of {least} to {most} characters' if least else f'{name} is text of at most {most} characters')
 return v

# ---- files by name ---------------------------------------------------------------------------------------------------------------------------
def _ff_lists(c,rows):
 """{project: (revision, updated, paths, lower)} for these projects, read again only where a revision is new."""
 out={}; stale=[]
 for r in rows:
  kept=_FF.get(r['id'])
  if kept and kept[0]==r['revision'] and kept[1]==r['updated']: out[r['id']]=kept
  elif r['revision']: stale.append(r)
 for at in range(0,len(stale),50):
  part={r['id']:r for r in stale[at:at+50]}
  for k in c.execute(f"SELECT k.project,k.revision,k.manifest FROM checkpoints k JOIN projects p ON p.id=k.project AND p.revision=k.revision WHERE k.project IN ({','.join('?'*len(part))})",list(part)):
   paths=tuple(json.loads(k['manifest'] or '{}')); out[k['project']]=_FF[k['project']]=(k['revision'],part[k['project']]['updated'],paths,tuple(p.lower() for p in paths))
 total=sum(len(x[2]) for x in list(_FF.values()))
 for pid in list(_FF):
  if total<=FF_KEEP: break
  gone=_FF.pop(pid,None); total-=len(gone[2]) if gone else 0
 return out
def _ff_loose(q):
 """A pattern for q's letters in order: each step stops at the first one, so a path is read once however it is made."""
 return re.compile(''.join(f'[^{re.escape(ch)}]*{re.escape(ch)}' for ch in q),re.S)
def _ff_span(path,q,rx):
 """How many characters the letters of q take, in order and as close together as the first way to end them allows, or 0."""
 m=rx.match(path)
 if not m: return 0
 at=m.end()
 for ch in reversed(q): at=path.rfind(ch,0,at)
 return m.end()-at
def _ff_grade(p,q,words):
 """How well a path (lower case) answers what was typed: 9 is its name, 8 its name starts so, 7 a word of the name does, 6 in the name, 5 and 4 the same in the path, 3 every word is
 somewhere, 0 not at all."""
 if any(w not in p for w in words): return 0
 name=p[p.rfind('/')+1:]; i=name.find(q)
 if i==0: return 9 if name==q or name.rsplit('.',1)[0]==q else 8
 if i>0: return 7 if any(not name[j-1].isalnum() for j in _ff_all(name,q)) else 6
 i=p.find(q)
 return 0 if not words else 3 if i<0 else 5 if i==0 or not p[i-1].isalnum() else 4
def _ff_all(s,q):
 i=s.find(q)
 while i>=0: yield i; i=s.find(q,i+1)
def file_names(query: str,project_id: str='',limit: int=10,_actor=None):
 """Admin (portal): files by name, over the newest revision of every project you may read: part of a name or path, words in any order, or (from three letters) letters in order such as
 'lyck' for layout_check.py. project_id: the open project, whose files come first. Returns {files: [{project, name, path, revision, loose}], more, looked}."""
 q=' '.join(_ff_str(query,'query',200).lower().replace('\\','/').split()); words=q.split()
 if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=50: raise ValueError('limit is 1 to 50')
 if len(q.replace(' ',''))<2: return dict(files=[],more=False,looked=0)
 _ff_str(project_id,'project_id',100)
 with connect() as c:
  mine=_ff_mine(c,_actor)
  rows=[r for r in c.execute('SELECT p.id,p.name,p.revision,p.updated,f.archived AS flag FROM projects p LEFT JOIN project_flags f ON f.project=p.id').fetchall() if mine is None or r['id'] in mine]
  lists=_ff_lists(c,rows)
 if mine is None:
  for pid in set(_FF)-{r['id'] for r in rows}: _FF.pop(pid,None)
 found=[]; looked=0; close=[]
 for r in rows:
  if r['id'] not in lists: continue
  _,_,paths,lower=lists[r['id']]; looked+=len(paths); here=r['id']!=project_id
  for i,p in enumerate(lower):
   if words[0] in p:
    g=_ff_grade(p,q,words)
    if g: found.append((here,-g,bool(r['flag']),len(p),paths[i],r,False))
 if len(found)<limit and len(q.replace(' ',''))>=3:
  bare=q.replace(' ',''); rx=_ff_loose(bare); have={(x[5]['id'],x[4]) for x in found}; most=3*len(bare)+6
  for r in rows:
   if r['id'] not in lists: continue
   _,_,paths,lower=lists[r['id']]; here=r['id']!=project_id
   for i,p in enumerate(lower):
    cut=p.rfind('/')+1; n=_ff_span(p[cut:],bare,rx) or (_ff_span(p,bare,rx)+most//3 if cut and rx.match(p) else 0)
    if 0<n<=most and (r['id'],paths[i]) not in have: close.append((here,n,bool(r['flag']),len(p),paths[i],r,True))
 key=lambda x:(x[0],x[1],x[2],x[3],x[4],x[5]['id'])
 out=(sorted(found,key=key)+sorted(close,key=key))
 return dict(files=[dict(project=r['id'],name=r['name'],path=p,revision=lists[r['id']][0],loose=loose) for _,_,_,_,p,r,loose in out[:limit]],more=len(out)>limit,looked=looked)

# ---- exact text ------------------------------------------------------------------------------------------------------------------------------
def _ff_pattern(text,case,whole):
 """The text as it stands, its case and whole words as asked. A word ends where no letter, digit or _ follows; an end of the text that is none of these asks for nothing. Upper and
 lower case of plain letters only (a to z) unless the text has others: then a file's bytes can be looked through before it is read as text."""
 body=re.escape(text)
 if not case: body=f'(?ai:{body})' if text.isascii() else f'(?i:{body})'
 return re.compile(('(?<!\\w)' if whole and re.match(r'\w',text) else '')+body+('(?!\\w)' if whole and re.search(r'\w\Z',text) else ''))
def _ff_maybe(data,text,case):
 """False when these bytes cannot hold the text."""
 if case: return text.encode() in data
 return not text.isascii() or text.lower().encode() in data.lower()
def _ff_ask(text,case,whole):
 _ff_str(text,'text',FF_TEXT,1)
 if not text.strip(): raise ValueError('Type the text to look for')
 if any(x in text for x in '\n\r\0'): raise ValueError('The text to look for is on one line')
 try: text.encode()
 except UnicodeEncodeError: raise ValueError('That text has half a character in it') from None
 if not isinstance(case,bool) or not isinstance(whole,bool): raise ValueError('case and whole must be true or false')
 return _ff_pattern(text,case,whole)
def _ff_lines(text,rx,room=FF_PLACES):
 """[{line, n, parts}] of the lines with places: parts is what stands before, the place, what stands between, the place and so on; n is the number of its first place in the file."""
 out=[]; line=1; pos=0; k=0; end=-1
 for m in rx.finditer(text):
  if k>=room: break
  if m.start()>=end:   # another line
   line+=text.count('\n',pos,m.start()); pos=m.start(); start=text.rfind('\n',0,pos)+1; end=text.find('\n',pos); end=len(text) if end<0 else end; at=start
   out.append(dict(line=line,n=k,parts=[],at=start,end=end))
  row=out[-1]; row['parts']+=[text[at:m.start()],m.group()]; at=m.end(); k+=1; row['rest']=at
 for r in out: r['parts'].append(text[r.pop('rest'):r['end']].rstrip('\r'))
 return out,k
def _ff_short(parts):
 """The parts of a line cut to what one reads: the places stay whole."""
 out=list(parts); last=len(out)-1
 for i in range(0,len(out),2):
  s=out[i]
  if i==0 and len(s)>90: s='…'+s[-80:]
  elif i==last and len(s)>180: s=s[:160]+'…'
  elif 0<i<last and len(s)>120: s=s[:50]+' … '+s[-50:]
  out[i]=s
 return out
def _ff_hub_part(text):
 """(start, end) of the part of a start page the hub writes, or None."""
 i=text.find(OPEN); j=text.find(CLOSE,i) if i>=0 else -1
 return (i,j+len(CLOSE)) if j>=0 else None
def _ff_texts(c,manifest,paths,stop):
 """(path, bytes or None when too large or stored in parts) for each path, a hundred files at a time, until stop() says so."""
 for at in range(0,len(paths),100):
  if stop(): return
  part=paths[at:at+100]; hashes=list({manifest[p] for p in part})
  got={r['hash']:bytes(r['data']) for r in c.execute(f"SELECT hash,data FROM blobs WHERE hash IN ({','.join('?'*len(hashes))}) AND length(data)<=?",(*hashes,FF_FILE))}
  for p in part: yield p,got.get(manifest[p])
def _ff_locks(c,project_id):
 from hubstore.locks import _active, _expire
 from hubstore.teamwork import teamwork_settings
 if teamwork_settings().get('settings',{}).get('locks')=='off': return []
 now=time.time(); return [r for r in _active(c,project_id) if not r['expires'] or r['expires']>now]
def _ff_locked(locks,path):
 from hubstore.locks import _covers
 r=next((r for r in locks if _covers(r,path)),None); return '' if r is None else r['key_label'] or r['agent'] or 'somebody'
def _ff_manifest(c,p,revision):
 rev=revision or p['revision']
 r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(p['id'],rev)).fetchone()
 if not r and rev: raise ValueError(f'Revision {rev} is not there any more')
 return rev,json.loads(r['manifest'] or '{}') if r else {}
def text_find(project_id: str,text: str,case: bool=False,whole: bool=False,folder: str='',revision: int=0,_actor=None):
 """Admin (portal): exact text in one project's files, by line: punctuation counts, no patterns. case: upper and lower case count too; whole: whole words; folder: only files under it
 ('docs/'); revision: an older one (0: the newest). Returns {revision, latest, files: [{path, places, locked, lines: [{line, n, parts, hub}]}], places, looked, of, skipped: {binary, private,
 large}, skipped_names, full}: parts is the line cut at its places; full is '' or why the search stopped early (time or many)."""
 rx=_ff_ask(text,case,whole); folder=_ff_str(folder,'folder',500).strip('/')
 if isinstance(revision,bool) or not isinstance(revision,int) or revision<0: raise ValueError('revision is a whole number')
 until=_ff_now()+FF_SECONDS; files=[]; places=lines=looked=0; skipped=dict(binary=[],private=[],large=[]); full=''
 with connect() as c:
  p=_ff_project(c,_actor,project_id); rev,manifest=_ff_manifest(c,p,revision); locks=_ff_locks(c,project_id)
  inside=sorted((x for x in manifest if not folder or x.startswith(folder+'/')),key=lambda x:(x.lower(),x)); open_=[]
  for x in inside: (skipped['private'] if private_path(x) else open_).append(x)
  for path,data in _ff_texts(c,manifest,open_,lambda: _ff_now()>until):
   looked+=1
   if data is None: skipped['large'].append(path); continue
   if b'\0' in data: skipped['binary'].append(path); continue
   if not _ff_maybe(data,text,case):
    if data.isascii(): continue
    try: data.decode()
    except UnicodeDecodeError: skipped['binary'].append(path)
    continue
   try: body=data.decode()
   except UnicodeDecodeError: skipped['binary'].append(path); continue
   rows,n=_ff_lines(body,rx)
   if not n: continue
   if files and (lines+len(rows)>FF_LINES or places+n>FF_PLACES or len(files)>=FF_FILES): full='many'; looked-=1; break
   if len(rows)>FF_LINES or n>=FF_PLACES: full='many'; rows=rows[:FF_LINES]
   hub=_ff_hub_part(body); places+=n; lines+=len(rows)
   files.append(dict(path=path,places=n,locked=_ff_locked(locks,path),lines=[dict(line=r['line'],n=r['n'],parts=_ff_short(r['parts']),hub=bool(hub and hub[0]<=r['at']<hub[1])) for r in rows]))
   if full: break
  if not full and looked<len(open_): full='time'
 return dict(project_id=project_id,revision=rev,latest=p['revision'],files=files,places=places,looked=looked,of=len(open_),skipped={k:len(v) for k,v in skipped.items()},
  skipped_names={k:v[:FF_NAMED] for k,v in skipped.items()},full=full)
def _ff_diff(a,b):
 """The unified diff of two lists of as many lines each (a replacement never adds or drops one), three lines around each change."""
 at=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]; hunks=[]
 for i in at:
  if hunks and i-hunks[-1][1]<=6: hunks[-1][1]=i
  else: hunks.append([i,i])
 out=[]
 def put(op,line): out.append(op+line if line.endswith('\n') else op+line+'\n\\ No newline at end of file\n')
 for first,last in hunks:
  s,e=max(0,first-3),min(len(a),last+4); out.append(f'@@ -{s+1},{e-s} +{s+1},{e-s} @@\n'); i=s
  while i<e:
   if a[i]==b[i]: put(' ',a[i]); i+=1; continue
   j=i
   while j<e and a[j]!=b[j]: j+=1
   for k in range(i,j): put('-',a[k])
   for k in range(i,j): put('+',b[k])
   i=j
 return ''.join(out)
def _ff_edit(path,old,new):
 """The edit of patch_files that makes old into new: a small diff when that gives exactly this text, else the whole text."""
 a,b=text_lines(old),text_lines(new)
 if len(a)==len(b):
  diff=_ff_diff(a,b)
  try:
   if apply_diff(old,diff)[0]==new: return dict(path=path,diff=diff)
  except PatchError: pass
 return dict(path=path,content=new)
def text_replace_plan(project_id: str,revision: int,text: str,new_text: str,case: bool=False,whole: bool=False,picks: dict | None=None,_actor=None):
 """Admin (portal): what replacing exact text would change, saving nothing. revision: the one text_find showed; refused when the project moved on since. picks: {path: [numbers of the
 places in that file, from 0] or null for all of them}. Returns {base_revision, places, files, edits, back, left}: edits is for patch_files or propose_change, back takes it back again,
 left names the files that were left out and why (locked by somebody, or only in the part of the start page the hub writes)."""
 rx=_ff_ask(text,case,whole); _ff_str(new_text,'new_text',FF_NEW)
 if any(x in new_text for x in '\n\r\0'): raise ValueError('The new text is on one line')
 try: new_text.encode()
 except UnicodeEncodeError: raise ValueError('The new text has half a character in it') from None
 if isinstance(revision,bool) or not isinstance(revision,int): raise ValueError('revision is a whole number')
 if not isinstance(picks,dict) or not picks or len(picks)>FF_FILES or any(not isinstance(k,str) or not (v is None or isinstance(v,list) and v and len(v)<=FF_PLACES and all(isinstance(n,int) and not isinstance(n,bool) for n in v)) for k,v in picks.items()):
  raise ValueError(f'picks names 1 to {FF_FILES} files, each with the numbers of its places or null for all')
 edits=[]; back=[]; left=[]; places=0
 with connect() as c:
  p=_ff_project(c,_actor,project_id)
  if p['revision']!=revision: raise ValueError(f"The project moved on: it is at revision {p['revision']} now, and you looked at {revision}. Search again to see the places as they are")
  _,manifest=_ff_manifest(c,p,revision); locks=_ff_locks(c,project_id); gone=[x for x in picks if x not in manifest]
  if gone: raise ValueError(gone[0]+' is not in this revision')
  for path,data in _ff_texts(c,manifest,sorted(picks),lambda: False):
   who=_ff_locked(locks,path)
   if who: left.append(dict(path=path,why='locked',by=who)); continue
   try: old=data.decode() if data is not None and b'\0' not in data and not private_path(path) else None
   except UnicodeDecodeError: old=None
   if old is None: left.append(dict(path=path,why='not text',by='')); continue
   found=list(rx.finditer(old)); want=picks[path]; hub=_ff_hub_part(old)
   if not found or want is not None and any(not 0<=n<len(found) for n in want): raise ValueError(f'{path} does not have these places. Search again')
   take=[m for n,m in enumerate(found) if (want is None or n in set(want))]; mine=[m for m in take if not (hub and hub[0]<=m.start()<hub[1])]
   if not mine: left.append(dict(path=path,why='hub part',by='')); continue
   out=[]; at=0
   for m in mine: out+=[old[at:m.start()],new_text]; at=m.end()
   out.append(old[at:]); made=''.join(out)
   if made==old: continue
   edits.append(_ff_edit(path,old,made)); back.append(_ff_edit(path,made,old)); places+=len(mine)
 return dict(base_revision=revision,places=places,files=len(edits),edits=edits,back=back,left=left)

# ---- the hub's search with filters -------------------------------------------------------------------------------------------------------------
def _ff_changed(c,since,ids):
 """{(project, path)} that a save changed since then. A file whose history is not filled in yet counts as changed when its project was."""
 got={(r['project'],r['path']) for r in c.execute('SELECT DISTINCT project,path FROM file_versions WHERE created>=?',(since,))}
 known={r['project'] for r in c.execute('SELECT DISTINCT project FROM file_versions')}
 return got,{x for x in ids if x not in known}
def _ff_files(c,words,exact,names,updated,project_id,exts,since,now,rank,snippet):
 """Files holding the exact text, or every word, one hit a file with its first line. Projects saved last come first; stops after FF_SECONDS or FF_HITS hits."""
 until=_ff_now()+FF_SECONDS; ids=[project_id] if project_id else sorted((x for x in names if not since or updated[x]>=since),key=lambda x:-updated[x])
 changed,unknown=_ff_changed(c,since,ids) if since else (None,()); q=words[0]; rx=_ff_pattern(exact,False,False) if exact else None; out=[]; looked=of=0; full=''; blobs={}
 for pid in ids:
  p=c.execute('SELECT id,revision FROM projects WHERE id=?',(pid,)).fetchone()
  if not p or not p['revision']: continue
  if full: break
  rev,manifest=_ff_manifest(c,p,0)
  paths=[x for x in sorted(manifest) if not private_path(x) and (not exts or x.rsplit('/',1)[-1].rpartition('.')[2].lower() in exts and '.' in x.rsplit('/',1)[-1]) and (changed is None or (pid,x) in changed or pid in unknown)]
  of+=len(paths)
  for path,data in _ff_texts(c,manifest,paths,lambda: _ff_now()>until):
   looked+=1
   if data is None or b'\0' in data or exact and not _ff_maybe(data,exact,False): continue
   try: body=data.decode()
   except UnicodeDecodeError: continue
   if exact:
    m=rx.search(body)
    if not m: continue
    at=m.start()
   else:
    low=body.casefold()
    if any(w not in low for w in words): continue
    at=low.find(q) if len(low)==len(body) else 0
   start=body.rfind('\n',0,at)+1; end=body.find('\n',at); row=body[start:end if end>=0 else len(body)].strip()
   out.append((dict(project=pid,name=names.get(pid,pid),path=path,revision=rev,line=body.count('\n',0,at)+1,snippet=snippet(row,[exact.casefold()] if exact else words)),rank('files',words,path,body[:200000],updated.get(pid),now)))
   if len(out)>=FF_HITS: full='many'; break
  if not full and _ff_now()>until: full='time'
 return len(out),out,dict(looked=looked,of=of,full=full)
def search_narrow(query: str,project_id: str='',exact: bool=False,exts: list | None=None,days: int=0,kinds: list | None=None,top: int=40,history: bool=False):
 """Admin (portal): search_everything with filters: project_id, only what belongs to that project (no skills, no hub-wide memories); exact, the words as they stand, punctuation too;
 exts, only files with these endings (['py','js']); days, only what changed in that many days. The answer has the same shape, and `files`: {looked, of, full} when the files were
 read themselves instead of the word index (full: '' or why it stopped, time or many)."""
 from hubstore import search_all as sa
 from hubstore.search import search_files
 from hubstore.skills import skill_search
 words=sa._find_words(query)
 if not isinstance(exact,bool) or not isinstance(history,bool): raise ValueError('exact and history must be true or false')
 if isinstance(days,bool) or not isinstance(days,int) or not 0<=days<=3650: raise ValueError('days is 0 to 3650')
 if isinstance(top,bool) or not isinstance(top,int) or not 1<=top<=100: raise ValueError('top is 1 to 100')
 exts=exts or []
 if not isinstance(exts,list) or len(exts)>60 or any(not isinstance(x,str) or not re.fullmatch(r'[a-z0-9]{1,12}',x) for x in exts): raise ValueError('exts is a list of file endings such as py')
 kinds=list(sa.SEARCH_KINDS)+([sa.HISTORY_KIND] if history else []) if kinds is None else kinds
 if not isinstance(kinds,list) or not kinds or any(k not in sa.ALL_KINDS for k in kinds): raise ValueError('kinds must be a list of: '+', '.join(sa.ALL_KINDS))
 if exts: kinds=[k for k in kinds if k in ('files',sa.HISTORY_KIND)]
 if project_id: kinds=[k for k in kinds if k!='skills']
 phrase=_ff_str(query,'query',2000).strip(); now=time.time(); since=now-days*86400 if days else 0; found={}; scanned=files=None
 if exact: _ff_ask(phrase,False,False); words=[phrase.casefold()]
 with connect() as c:
  if project_id: project(c,_ff_str(project_id,'project_id',100))
  names=sa._find_names(c); updated=sa._find_updated(c)
  for kind,look in (('projects',lambda: sa._find_projects(c,words,now)),('notes',lambda: sa._find_notes(c,words,names,now)),('memories',lambda: sa._find_memories(c,words,names,now)),
   ('handoffs',lambda: sa._find_handoffs(c,words,names,now)),('board',lambda: sa._find_board(c,words,names,now)),('people',lambda: sa._find_people(c,words,names,now))):
   if kind in kinds: found[kind]=look()[1]
  if sa.HISTORY_KIND in kinds: _,found[sa.HISTORY_KIND],scanned=sa._find_old_files(c,words,names,now)
  if 'files' in kinds and (exact or exts or since): _,found['files'],files=_ff_files(c,words,phrase if exact else '',names,updated,project_id,set(exts),since,now,sa._rank,sa._find_snippet)
 if 'files' in kinds and files is None:
  rows=search_files(' '.join(query.split()[:16]),project_id,FF_HITS)
  found['files']=[(dict(r,name=names.get(r['project'],r['project'])),sa._rank('files',words,r['path'],r.get('snippet',''),updated.get(r['project']),now,extra=1.0/(1+i))) for i,r in enumerate(rows)]
 if 'skills' in kinds:
  try: rows=skill_search(' '.join(query.split()[:16])[:400],50)
  except ValueError: rows=[]
  found['skills']=[(dict(name=r['name'],description=sa._cut(r['description'],200),version=r['version'],tags=r['tags'],uses=r['uses'],updated=r.get('updated')),sa._rank('skills',words,r['name'],r['description'],r.get('updated'),now))
   for r in rows if r.get('match')!='meaning' and (not exact or words[0] in (r['name']+'\n'+r['description']).casefold())]
 def fits(kind,h):
  if project_id and (h.get('project_id') if kind=='memories' else h.get('project'))!=project_id: return False
  if kind==sa.HISTORY_KIND and exts and h['path'].rpartition('.')[2].lower() not in exts: return False
  return not since or kind=='files' or (h.get('updated') or h.get('created') or 0)>=since
 found={k:[(h,s) for h,s in v if fits(k,h)] for k,v in found.items()}
 pool=[(s,sa.ALL_KINDS.index(k),n,k,h) for k,v in found.items() for n,(h,s) in enumerate(v)]; pool.sort(key=lambda x:(-x[0],x[1],x[2]))
 out=dict(query=' '.join(query.split()),ranked=[dict(kind=k,score=s,hit=h) for s,_,_,k,h in pool[:top]],groups={},counts={k:len(found[k]) for k in sa.ALL_KINDS if k in found},similar=[],similar_on=False,files_most=FF_HITS)
 if files is not None: out['files']=files
 if scanned is not None: out['history']=scanned
 return out

# ---- what was opened last ------------------------------------------------------------------------------------------------------------------------
def recent_check(items: list,_actor=None):
 """Admin (portal): of the things a browser remembers as opened ({kind: project, file, task, talk or page; id; path for a file}, at most 40), those that are still there and that you may
 open, in the same order, each {i: its place in items, label, project, project_name}. The hub keeps none of it."""
 if not isinstance(items,list) or len(items)>40: raise ValueError('items is a list of at most 40')
 owner=not _actor or _actor.get('role')=='owner'; me=(_actor or {}).get('user') or ''; out=[]
 with connect() as c:
  mine=_ff_mine(c,_actor); names={r['id']:r for r in c.execute('SELECT id,name,revision,updated FROM projects') if mine is None or r['id'] in mine}
  want=[x for x in items if isinstance(x,dict) and isinstance(x.get('id'),str) and isinstance(x.get('path',''),str)]
  lists=_ff_lists(c,[names[k] for k in {x['id'] for x in want if x.get('kind')=='file'} if k in names]); pages=None
  for i,x in enumerate(items):
   if x not in want: continue
   kind,id=x.get('kind'),x['id']; label=''; pid=''
   if kind=='project' and id in names: label,pid=names[id]['name'],id
   elif kind=='file' and id in lists and x.get('path') in set(lists[id][2]): label,pid=x['path'],id
   elif kind=='task':
    r=c.execute('SELECT title,project FROM board_tasks WHERE id=?',(id,)).fetchone()
    if r and (owner or r['project'] in names): label,pid=r['title'],r['project']
   elif kind=='talk':
    r=c.execute('SELECT title FROM talks WHERE id=? AND owner=?',(id,me)).fetchone()
    if r: label=r['title'] or 'Conversation'
   elif kind=='page':
    if pages is None:
     from hubstore.widget_pages import _wp_seen
     from hubstore.widgets import _wg_portal
     pages={r['id']:r['name'] for r in _wp_seen(c,_wg_portal(c,_actor))}
    label=pages.get(id,'')
   if label: out.append(dict(i=i,label=label[:200],project=pid if pid in names else '',project_name=names[pid]['name'] if pid in names else ''))
 return dict(items=out)
