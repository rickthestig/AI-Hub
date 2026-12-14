"""Listing, creating and reading projects and their files."""
import base64, json, re, secrets, time
from hubstore.db import connect
from hubstore import environments
from hubstore.formats import _brief, _cut, clean_path
from hubstore.lookups import _manifest, project

def list_projects():
 """Every project, newest first, in summary form: id, name, a short description, revision, whether it is archived, and one line about the latest checkpoint."""
 with connect() as c:
  out=[]
  guarded={r[0] for r in c.execute('SELECT project FROM protected')}
  unbounded={r[0] for r in c.execute('SELECT project FROM project_limits')}
  for r in c.execute('SELECT p.*,f.archived AS flag,k.metadata AS meta FROM projects p LEFT JOIN project_flags f ON f.project=p.id LEFT JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision ORDER BY p.updated DESC'):
   meta=json.loads(r['meta']) if r['meta'] else {}
   out.append(dict(id=r['id'],name=r['name'],description=_cut(r['description'],400),revision=r['revision'],updated=r['updated'],archived=bool(r['flag']),protected=r['id'] in guarded,no_file_limit=r['id'] in unbounded,
    last=dict(summary=_cut(meta.get('summary',''),200),model=meta.get('model',''),device=meta.get('device',''))))
  return out
RESERVED=('AI Hub Agent Kit',)   # clients find the Agent Kit by this name and run its installer (client/aihubclient/kit.py): only one may exist
def create_project(name: str, description: str='', environment: str=''):
 """Create a project. Optional environment chooses base, python, node, java or go when allowed. Omit for hub defaults."""
 if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Name required (up to 120 characters)')
 p=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:60] or 'project'
 p+='-'+secrets.token_hex(3)
 with connect() as c:
  if ' '.join(name.split()).casefold() in {r.casefold() for r in RESERVED} and c.execute('SELECT 1 FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE lower(trim(p.name))=? AND f.archived IS NULL',(' '.join(name.split()).casefold(),)).fetchone():
   raise ValueError(f'{name.strip()} already exists: computers install the one project with that name, so pick another name')
  c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(p,name,description[:10000],time.time()))
  environments.initialize(c,p,environment)
  return project(c,p)
def get_project(project_id: str, revision: int | None=None, history: bool=True, history_limit: int=20, full_history: bool=False, include_context: bool=False):
 """Read project state, the current (or a historical) file manifest, and the saved handoff context in `checkpoint`. `history` is a summary list: the newest
 history_limit revisions (default 20, up to 500) with a one-line summary, model and device each. Pass full_history=true for every checkpoint's complete prompt
 and notes (large), or history=false to skip the list. Revisions that were pruned appear with pruned=true and only their summary. Set include_context=true for languages, suggested reading paths and Docker profile hints inferred from the selected manifest."""
 with connect() as c:
  p=project(c,project_id)
  rev=p['revision'] if revision is None else int(revision)
  r=c.execute('SELECT * FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
  if rev and not r:
   if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,rev)).fetchone(): raise ValueError('Revision was pruned: only its summary is kept')
   raise ValueError('Revision not found')
  p.update(selected_revision=rev,manifest=json.loads(r['manifest']) if r else {},checkpoint=json.loads(r['metadata']) if r else {})
  p['archived']=bool(c.execute('SELECT archived FROM project_flags WHERE project=?',(project_id,)).fetchone())
  p['no_file_limit']=bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone())
  p['environment']=environments.describe(c,project_id)
  if include_context:
   from hubstore.context_index import summarize
   p['context_index']=summarize(p['manifest'])
  p['history_total']=c.execute('SELECT count(*) FROM checkpoints WHERE project=?',(project_id,)).fetchone()[0]
  p['pruned_total']=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0]
  p['history']=[]
  if history:
   limit=max(1,min(int(history_limit),500))
   for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit)):
    meta=json.loads(x['metadata']); p['history'].append(dict(revision=x['revision'],created=x['created'],metadata=meta if full_history else _brief(meta)))
   for x in c.execute('SELECT * FROM pruned WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit-len(p['history']))):
    p['history'].append(dict(revision=x['revision'],created=x['created'],pruned=True,metadata=dict(summary=x['summary'],model=x['model'],device=x['device'],event_id='')))
  return p
def read_file(project_id: str,path: str,revision: int | None=None,include_text: bool=True,include_base64: bool=True,start_line: int | None=None,line_count: int | None=None):
 """Retrieve a versioned file as text and base64 bytes. For a text file pass include_base64=false to get only `text` (half the size);
 pass include_text=false to get only the bytes. A binary file always returns base64. start_line (1-based) and line_count read just those lines of a
 text file: `text` is that part, with total_lines; hash and size stay the whole file's, so compare the hash with file_versions to see if it changed."""
 part=start_line is not None or line_count is not None
 if part:
  for name,v in (('start_line',start_line),('line_count',line_count)):
   if v is not None and (not isinstance(v,int) or isinstance(v,bool) or v<1): raise ValueError(f'{name} must be a whole number of at least 1')
 with connect() as c:
  p=project(c,project_id); path=clean_path(path)
  rev=p['revision'] if revision is None else int(revision)
  h=_manifest(c,project_id,rev).get(path)  # manifest only: get_project would also load the history; says so if the revision was pruned
  if not h: raise ValueError('File not found')
  row=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
  if not row: raise ValueError('This file is stored in parts and is too large to read here: pull the project with the sync client, or download it')
  data=bytes(row[0])
 text=None
 if include_text or part:
  try: text=data.decode('utf-8')
  except UnicodeDecodeError: pass
 if part:
  if text is None: raise ValueError('start_line and line_count read part of a text file; this file is binary')
  lines=text.splitlines(keepends=True); first=(start_line or 1)-1
  chunk=lines[first:first+line_count if line_count else None]
  return dict(path=path,hash=h,size=len(data),revision=rev,text=''.join(chunk),start_line=first+1,line_count=len(chunk),total_lines=len(lines))
 out=dict(path=path,hash=h,size=len(data),revision=rev,text=text)
 if include_base64 or text is None: out['content_base64']=base64.b64encode(data).decode()
 return out
def project_activity_summary(days: int=30,device_id=None):
 """Lightweight save-activity summary across readable projects: {project_id: [created_timestamps...]} over the last `days` days (1 SQL query, no manifests)."""
 if isinstance(days,bool) or not isinstance(days,(int,float)) or days<=0: raise ValueError('days must be a positive number')
 cutoff=time.time()-min(float(days),3650.0)*86400
 with connect() as c:
  mine=None
  if device_id and device_id!='web':
   from hubstore.access import _readable
   mine=_readable(c,device_id)
  if mine is not None and not mine: return {}
  out={}
  for proj,created in c.execute('SELECT project,created FROM checkpoints WHERE created>=? ORDER BY created ASC',(cutoff,)):
   if mine is not None and proj not in mine: continue
   out.setdefault(proj,[]).append(created)
 return out

def _link_table(c):
 c.execute("CREATE TABLE IF NOT EXISTS related_projects("
           "first_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,"
           "second_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,"
           "PRIMARY KEY(first_id,second_id))")

def related_projects(project_id: str):
 """Owner-only navigation links. Linking projects never grants access."""
 with connect() as c:
  project(c,project_id)
  _link_table(c)
  rows=c.execute("SELECT first_id,second_id FROM related_projects WHERE first_id=? OR second_id=?",(project_id,project_id))
  return sorted(b if a==project_id else a for a,b in rows)

def project_link_set(project_id: str,other: str,linked: bool):
 """Keep a single undirected edge even on a double click or concurrent edit."""
 if type(linked) is not bool or project_id==other: raise ValueError('Choose two different projects and a link state')
 with connect() as c:
  project(c,project_id)
  project(c,other)
  _link_table(c)
  pair=tuple(sorted((project_id,other)))
  if linked: c.execute("INSERT INTO related_projects(first_id,second_id) VALUES(?,?) ON CONFLICT DO NOTHING",pair)
  else: c.execute("DELETE FROM related_projects WHERE first_id=? AND second_id=?",pair)
 return {'linked':linked}
