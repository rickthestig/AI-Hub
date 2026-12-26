"""Listing, creating and reading projects and their files."""
import base64, json, re, secrets, sqlite3, time
from hubstore.db import connect
from hubstore import environments, hosted_limits
from hubstore.formats import _brief, _cut, clean_path
from hubstore.lookups import _manifest, project
from hubstore.project_groups import pl_looks
from hubstore.real_work import real_work, rw_is_undo, rw_upkeep
from hubstore.revision_names import rev_names
from hubstore.settings import MAX_CHECKPOINT, MAX_FILE, MAX_FILES   # hub 1.219.0: get_project says the limits a save meets (upload_limits)

def list_projects():
 """Every project, newest first, in summary form: id, name, a short description, revision, whether it is archived, the group its owner put it in (group, where there is one), and one line about the latest save that is real work (last: the hub's own upkeep and README refreshes are passed over; last.revision then says which save it is)."""
 with connect() as c:
  out=[]
  guarded={r[0] for r in c.execute('SELECT project FROM protected')}
  unbounded={r[0] for r in c.execute('SELECT project FROM project_limits')}; looks=pl_looks(c)   # 1.295.0: its group, colour and mark, where they are set (hubstore/project_groups.py)
  for r in c.execute('SELECT p.*,f.archived AS flag,k.metadata AS meta FROM projects p LEFT JOIN project_flags f ON f.project=p.id LEFT JOIN checkpoints k ON k.project=p.id AND k.revision=p.revision ORDER BY p.updated DESC'):
   meta=json.loads(r['meta']) if r['meta'] else {}; at=r['revision']
   if meta and (rw_is_undo(meta) or rw_upkeep(c,meta)):   # 1.312.6: nor does an Undo; 1.307.0: the start page the hub wrote last says nothing about the work (hubstore/real_work.py)
    done=real_work(c,r['id'],at)['done']
    if done: meta,at=done['meta'],done['revision']
   out.append(dict(id=r['id'],name=r['name'],description=_cut(r['description'],400),revision=r['revision'],updated=r['updated'],archived=bool(r['flag']),protected=r['id'] in guarded,no_file_limit=r['id'] in unbounded,
    last=dict(summary=_cut(meta.get('summary',''),200),model=meta.get('model',''),device=meta.get('device',''),**({} if at==r['revision'] else dict(revision=at))),**looks.get(r['id'],{})))
  return out
RESERVED=('AI Hub Agent Kit',)   # clients find the Agent Kit by this name and run its installer (client/aihubclient/kit.py): only one may exist
# hub 1.203.0 (UX-12): one project for one intent. A portal or agent that sends request_id gets a receipt, written in the same transaction as
# the project and bound to the authenticated caller and the normalized input: the same request again returns the same project (replayed),
# the same id with other input is refused, and check_only reads the receipt without creating anything. Receipts are kept for 7 days.
CREATE_RECEIPT_DAYS=7
_RID=re.compile(r'[A-Za-z0-9_-]{16,80}')
with connect() as _c:
 _c.execute('CREATE TABLE IF NOT EXISTS create_receipts(request_id TEXT PRIMARY KEY,caller TEXT NOT NULL,input TEXT NOT NULL,project TEXT NOT NULL,created REAL NOT NULL)')
def _create_input(name,description,environment):
 import hashlib
 return hashlib.sha256(json.dumps([' '.join(name.split()),description[:10000],environment or ''],ensure_ascii=False).encode()).hexdigest()
def _receipt(c,request_id,caller,digest):
 """The project an earlier request with this id made, or None. Another caller's receipt reads as none (nothing about it is told)."""
 r=c.execute('SELECT * FROM create_receipts WHERE request_id=?',(request_id,)).fetchone()
 if not r or r['caller']!=caller or r['created']<time.time()-CREATE_RECEIPT_DAYS*86400: return None
 if r['input']!=digest: raise ValueError('This request was already used to create a project with a different name, description or environment: start a new request')
 if not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): raise ValueError('The project this request created was deleted since')
 return r['project']
def create_project(name: str, description: str='', environment: str='', request_id: str='', check_only: bool=False, auth: str=''):
 """Create a project. Optional environment chooses base, python, node, java or go when allowed. Omit for hub defaults.
 request_id (16 to 80 letters, digits, - or _): one id per intent, kept through retries. Sending the same request again returns the project
 it made (replayed=true) instead of a second one; the same id with a different name, description or environment is refused. check_only=true
 with request_id only reads: state created (with the project) or not_found (nothing was created for it), and never creates."""
 if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Name required (up to 120 characters)')
 description=description or ''
 if request_id and not _RID.fullmatch(str(request_id)): raise ValueError('request_id is 16 to 80 letters, digits, - or _')
 if check_only and not request_id: raise ValueError('check_only needs the request_id of the request to check')
 caller=auth or 'web'; digest=_create_input(name,description,environment) if request_id else ''
 if request_id:
  with connect() as c:
   got=_receipt(c,request_id,caller,digest)
   if got: return dict(project(c,got),replayed=True,state='created')
   if check_only: return dict(state='not_found',request_id=request_id)
 p=re.sub('[^a-z0-9]+','-',name.lower()).strip('-')[:60] or 'project'
 p+='-'+secrets.token_hex(3)
 try:
  with connect() as c:
   if ' '.join(name.split()).casefold() in {r.casefold() for r in RESERVED} and c.execute('SELECT 1 FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE lower(trim(p.name))=? AND f.archived IS NULL',(' '.join(name.split()).casefold(),)).fetchone():
    raise ValueError(f'{name.strip()} already exists: computers install the one project with that name, so pick another name')
   hosted_limits.check(c,'projects')   # hub 1.135.0: a hosted team's plan (off on every other hub)
   if request_id:
    c.execute('DELETE FROM create_receipts WHERE created<?',(time.time()-CREATE_RECEIPT_DAYS*86400,))
    c.execute('INSERT INTO create_receipts(request_id,caller,input,project,created) VALUES(?,?,?,?,?)',(request_id,caller,digest,p,time.time()))
   c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(p,name,description[:10000],time.time()))
   environments.initialize(c,p,environment)
   out=project(c,p)
 except sqlite3.IntegrityError:
  if not request_id: raise
  with connect() as c:   # the same request arrived twice at once: the first one's project is the answer
   got=_receipt(c,request_id,caller,digest)
   if got: return dict(project(c,got),replayed=True,state='created')
  raise ValueError('This request id is already in use: start a new request')
 if request_id: out=dict(out,state='created',replayed=False)
 return out
def get_project(project_id: str, revision: int | None=None, history: bool=True, history_limit: int=20, full_history: bool=False, include_context: bool=False):
 """Read project state, the current (or a historical) file manifest, and the saved handoff context in `checkpoint` (`work`, when there: the newest save that is real work, and the newest prompt and next steps, each with its
 revision, where the selected save has none of its own). `history` is a summary list: the newest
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
  if r and rev!=p['revision']: p['selected_created']=r['created']   # 1.312.6: `updated` is the project's; an older revision says when it was saved itself
  # 1.307.0: what was done last and what comes next, where the selected save itself does not say (hubstore/real_work.py); each says its revision
  w=real_work(c,project_id,rev) if r else {}
  if any(x and x['revision']!=rev for x in w.values()) or r and not w['done']: p['work']={k:x and dict(revision=x['revision'],created=x['created'],text=x['text']) for k,x in w.items()}
  p['archived']=bool(c.execute('SELECT archived FROM project_flags WHERE project=?',(project_id,)).fetchone())
  p['no_file_limit']=bool(c.execute('SELECT 1 FROM project_limits WHERE project=?',(project_id,)).fetchone())
  p['upload_limits']=dict(file=None if p['no_file_limit'] else MAX_FILE,save=None if p['no_file_limit'] else MAX_CHECKPOINT,files=MAX_FILES)   # 1.219.0: bytes per file and per save (None: this project is exempt) and files per project, so the portal can say what a save would be refused for before sending it
  p['environment']=environments.describe(c,project_id)
  if include_context:
   from hubstore.context_index import summarize, environment_plan
   p['context_index']=summarize(p['manifest'])
   p['environment_plan']=environment_plan(p['manifest'],p['context_index'])
  p['history_total']=c.execute('SELECT count(*) FROM checkpoints WHERE project=?',(project_id,)).fetchone()[0]
  p['pruned_total']=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0]
  p['history']=[]
  if history:
   limit=max(1,min(int(history_limit),500))
   for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit)):
    meta=json.loads(x['metadata']); p['history'].append(dict(revision=x['revision'],created=x['created'],metadata=meta if full_history else _brief(meta)))
   for x in c.execute('SELECT * FROM pruned WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit-len(p['history']))):
    p['history'].append(dict(revision=x['revision'],created=x['created'],pruned=True,metadata=dict(summary=x['summary'],model=x['model'],device=x['device'],event_id='')))
   _history_marks(c,project_id,p['history'])
  return p
def _history_marks(c,project_id,rows):
 named=rev_names(c,project_id)   # 1.243.0 (hubstore/revision_names.py)
 for h in rows:
  if h['revision'] in named: h['name']=named[h['revision']]
 from hubstore.provenance import pv_brief_for   # 1.128.0: each listed revision's signed provenance, in short (hubstore/provenance.py)
 signed=pv_brief_for(c,project_id,[h['revision'] for h in rows])
 for h in rows:
  if h['revision'] in signed: h['provenance']=signed[h['revision']]
 from hubstore.take_out import take_history
 take_history(c,project_id,rows)   # 1.271.0: what was taken back out, and the revisions that did it (hubstore/take_out.py)
 try:
  from hubstore.work_log import wl_readable_history   # 1.155.0: readable titles for worker saves, the hub's start page saves marked
  wl_readable_history(c,project_id,rows)
 except Exception: pass
def project_history(project_id: str,before: int=0,limit: int=100):
 """Portal (1.231.0): one page of a project's revisions, newest first, kept and pruned ones in one order: those below `before` (0: from the newest),
 at most `limit` (1 to 500), each as get_project lists it. more says whether older ones are left; ask again with the last revision as `before`."""
 for name,v in (('before',before),('limit',limit)):
  if not isinstance(v,int) or isinstance(v,bool): raise ValueError(f'{name} must be a whole number')
 limit=max(1,min(limit,500)); below=min(before,2**31-1) if before>0 else 2**31-1
 with connect() as c:
  project(c,project_id); rows=[]
  for x in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? AND revision<? ORDER BY revision DESC LIMIT ?',(project_id,below,limit+1)):
   rows.append(dict(revision=x['revision'],created=x['created'],metadata=_brief(json.loads(x['metadata']))))
  for x in c.execute('SELECT * FROM pruned WHERE project=? AND revision<? ORDER BY revision DESC LIMIT ?',(project_id,below,limit+1)):
   rows.append(dict(revision=x['revision'],created=x['created'],pruned=True,metadata=dict(summary=x['summary'],model=x['model'],device=x['device'],event_id='')))
  rows.sort(key=lambda r:-r['revision']); more=len(rows)>limit; rows=rows[:limit]
  _history_marks(c,project_id,rows)
  return dict(project=project_id,history=rows,more=more,history_total=c.execute('SELECT count(*) FROM checkpoints WHERE project=?',(project_id,)).fetchone()[0],
   pruned_total=c.execute('SELECT count(*) FROM pruned WHERE project=?',(project_id,)).fetchone()[0])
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

# ---- hub 1.218.0 (Q-33): change a project's name and description after it is made -----------------------------------------------------------
# Only the two columns of the project's own row change: the id never does, and everything that points at a project points at its id (homes,
# tasks, the board, memories, locks, share links, the Git link, deploy targets and their stack names, hub-to-hub links, webhooks' project
# lists). Lists and pages read the name from the row each time, so they follow at once. What does not follow is text that was already
# written (docs/pending/project-rename-1.218.0-2026-12-21.md has the whole table).
def _rename_by(c,project_id,auth,_actor):
 """Who is changing a project's name, as the audit log names them, or Forbidden. The portal's owners always may: the hub's own account
 ('web'), or a co-owner the hub names in _actor. On a multi-user hub a maintainer of this project may too, through their own key (the hub
 names the caller in auth). The owner's computers, apps and agents do not rename projects."""
 from hubstore.policy import Forbidden
 if not auth or auth=='web':
  if not _actor: return 'web'
  if _actor.get('role')!='owner': raise Forbidden("Only an owner or one of the project's maintainers changes its name and description")
  from hubstore.admins import admin_name
  return admin_name(_actor)
 from hubstore.holders import _key_label
 from hubstore.teamwork import hub_mode
 from hubstore.users import _person, _effective
 person=_person(c,auth)
 if person is None or hub_mode(c)!='multi': raise Forbidden("A project's name and description are changed in the portal (the project's page, Edit name and description)")
 if person['disabled'] or _effective(c,person,project_id)!='maintainer':
  raise Forbidden(f"{person['name']} is not a maintainer of this project, so cannot change its name or description")
 return _key_label(c,auth)
def project_rename(project_id: str,name: str | None=None,description: str | None=None,auth: str='',_actor=None):
 """Change a project's name, its description, or both; leave one out to keep it as it is. The rules are create_project's: a name of 1 to 120
 characters (spaces at its ends are dropped), a description kept up to 10,000 characters. Two projects may share a name, except the reserved
 name computers install by: only one live project may have it, and that project keeps its name until it is archived. The project's id never
 changes, so computers, links, shares and deploys keep working; folders on computers and text written earlier keep the old name. An
 archived project can be renamed. The portal's owners may always; on a multi-user hub a maintainer of the project may too (the hub names the
 caller). Recorded in the audit log with the old and the new name. Answers the project, with changed (name, description) and was (the old name)."""
 if name is None and description is None: raise ValueError('Give a new name, a new description, or both')
 if name is not None:
  if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValueError('Name required (up to 120 characters)')
  name=name.strip()
 if description is not None and not isinstance(description,str): raise ValueError('The description must be text')
 squash=lambda s:' '.join(s.split()).casefold()
 reserved={r.casefold() for r in RESERVED}
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); p=project(c,project_id)
  by=_rename_by(c,project_id,auth,_actor)
  archived=bool(c.execute('SELECT 1 FROM project_flags WHERE project=?',(project_id,)).fetchone())
  new_name=p['name'] if name is None else name
  new_description=p['description'] if description is None else description[:10000]
  changed=[k for k,old,new in (('name',p['name'],new_name),('description',p['description'],new_description)) if old!=new]
  if 'name' in changed and not archived:   # an archived project does not count for the reserved name, as in create_project
   if squash(p['name']) in reserved:
    raise ValueError(f"{p['name'].strip()} keeps its name: computers install the one project with that name. Archive it first if they should stop using it")
   if squash(new_name) in reserved and c.execute('SELECT 1 FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE lower(trim(p.name))=? AND f.archived IS NULL AND p.id<>?',(squash(new_name),project_id)).fetchone():
    raise ValueError(f'{new_name} already exists: computers install the one project with that name, so pick another name')
  if changed:
   c.execute('UPDATE projects SET name=?,description=? WHERE id=?',(new_name,new_description,project_id))
   what=f'"{_cut(p["name"],40)}" to "{_cut(new_name,40)}"' if 'name' in changed else 'description changed'
   c.execute('INSERT INTO audit(at,actor,operation,target) VALUES(?,?,?,?)',(time.time(),str(by)[:120],'project_rename',f'{project_id}: {what}'[:160]))
  out=dict(project(c,project_id),archived=archived,changed=changed)
  if 'name' in changed: out['was']=p['name']
  return out
