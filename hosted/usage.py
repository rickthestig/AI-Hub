"""Reading each team's usage and writing the limits file its hub enforces (docs/hosted-hub.md, Plans and limits).

Usage is read from outside the team's hub, so a team cannot change it: the size of its whole folder on disk, and from its database, opened
read-only, how many projects, people (with the owner) and live keys it has. A team whose hub stores in PostgreSQL gets its folder size only.
The limits file (hosted/limits.json in the team's folder) says what the team's hub must refuse; hubstore/hosted_limits.py reads it."""
import json, os, sqlite3, time
from hosted import plans, provision, registry

def folder_bytes(path):
 total=0
 for root,dirs,files in os.walk(path):
  for name in files:
   try: st=os.lstat(os.path.join(root,name))
   except OSError: continue
   total+=st.st_blocks*512 if hasattr(st,'st_blocks') else st.st_size
 return total
def counts(data_dir):
 """(projects, people, keys) from a team hub's SQLite database, opened read-only; Nones when it has none yet."""
 db=os.path.join(data_dir,'hub.sqlite3')
 if not os.path.exists(db): return None,None,None
 c=sqlite3.connect(f'file:{db}?mode=ro',uri=True,timeout=5)
 try:
  def one(sql,*a):
   try: return c.execute(sql,a).fetchone()[0]
   except sqlite3.Error: return None
  projects=one('SELECT COUNT(*) FROM projects p WHERE NOT EXISTS(SELECT 1 FROM project_flags f WHERE f.project=p.id AND f.archived IS NOT NULL)')
  if projects is None: projects=one('SELECT COUNT(*) FROM projects')
  people=one('SELECT COUNT(*) FROM users WHERE disabled IS NULL')
  keys=one('SELECT COUNT(*) FROM tokens')   # computer and app keys; an agent's own key hangs off one of these and is not counted
  return projects,(people+1 if people is not None else 1),keys   # +1: the owner, who has no row
 finally: c.close()
def read(team):
 f=provision.folder(team['id'])
 out=dict(storage_bytes=folder_bytes(f) if f.exists() else 0,projects=None,people=None,keys=None,error='')
 try: out['projects'],out['people'],out['keys']=counts(str(f/'data'))
 except sqlite3.Error as e: out['error']=f'Could not read its database: {e}'[:300]
 return out
def write_limits(team,limits,usage):
 """The team's limits.json, written whole and then moved into place so its hub never reads half a file."""
 f=provision.folder(team['id'])/'hosted'
 if not f.exists(): return None
 cap=limits.get('max_storage_mb')
 doc=dict(team=team['id'],slug=team['slug'],plan=team['plan'],state=team['state'],suspended=team['state'] in ('suspended','closed'),
          reason=(team.get('state_note') or ('This team is closed' if team['state']=='closed' else 'This team is suspended')) if team['state'] in ('suspended','closed') else '',
          limits=limits,storage_bytes=int(usage.get('storage_bytes') or 0),over_storage=bool(cap is not None and (usage.get('storage_bytes') or 0)>cap*1024*1024),
          updated=time.time())
 tmp=f/'limits.json.tmp'; tmp.write_text(json.dumps(doc,indent=1),encoding='utf-8'); tmp.chmod(0o644); os.replace(tmp,f/'limits.json')
 return doc
def refresh(c,team,record=True):
 """Read one team's usage, keep it, and write its limits file. Returns (usage, limits file)."""
 u=read(team); limits=plans.team_limits(c,team)
 c.execute('INSERT INTO team_usage VALUES(?,?,?,?,?,?,?) ON CONFLICT(team) DO UPDATE SET at=excluded.at,storage_bytes=excluded.storage_bytes,'
           'projects=excluded.projects,people=excluded.people,keys=excluded.keys,error=excluded.error',
           (team['id'],time.time(),u['storage_bytes'],u['projects'],u['people'],u['keys'],u['error']))
 if record and team['state'] in ('ready','running'):
  from hosted import billing
  billing.provider().record_usage(c,team,u)
 return u,write_limits(team,limits,u)
def refresh_all(record=False):
 """Every team that has a folder: read usage and rewrite its limits file. The front runs this every few minutes."""
 done=0
 with registry.connect() as c:
  for r in c.execute('SELECT * FROM teams WHERE state!=? ORDER BY created',('purged',)).fetchall():
   try: refresh(c,dict(r),record=record); done+=1
   except (OSError,ValueError) as e: registry.audit(c,'hosted','usage_failed',r['id'],{'error':str(e)[:200]})
 return done
