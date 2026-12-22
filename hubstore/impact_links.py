"""Impact links (hub 1.157.0; Work Log P2, "connect requirements, decisions, files, defects and releases in the impact map";
docs/impact-map.md#links).

A project keeps items of five kinds: requirement, decision, defect, release and note. Each names the files it is about (paths or patterns),
and may link to revisions (the changes responsible), board tasks and other items (in any project: a defect blocks a release, a decision
answers a requirement).

- impact_trace(item): the item with its links followed: the revisions since it was made that changed its files (the responsible changes,
  newest first, with who saved them), the checks before going live on those revisions, the board tasks with their outcome, the linked items,
  and the projects affected: those that use this project (packages and declared uses, hubstore/impact.py) whose used paths the item's files
  touch, and the open impact flags those changes raised.
- impact_portfolio: across every project: each one's open defects, requirements and releases, its open impact flags, and the projects an
  open item reaches, so one view says which projects a change or a defect touches and links to the changes and checks behind it.

Admin (portal) only. New tables only; plain SQL (SQLite and PostgreSQL)."""
import fnmatch, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import project

IL_KINDS=('requirement','decision','defect','release','note'); IL_STATES=('open','done','dropped')
IL_MAX_PATHS=30; IL_MAX_LINKS=30; IL_REVS=20

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS impact_items(id TEXT PRIMARY KEY,project TEXT NOT NULL,kind TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  state TEXT NOT NULL DEFAULT 'open',paths TEXT NOT NULL DEFAULT '[]',revisions TEXT NOT NULL DEFAULT '[]',tasks TEXT NOT NULL DEFAULT '[]',
  links TEXT NOT NULL DEFAULT '[]',since INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS impact_items_project ON impact_items(project,state);
 ''')

def _list(v,what,most,kind=str):
 v=v or []
 if not isinstance(v,list) or len(v)>most or not all(isinstance(x,kind) and not isinstance(x,bool) for x in v): raise ValueError(f'{what} is a list of up to {most}')
 return v

def impact_item_set(project_id: str,kind: str,title: str,detail: str='',paths: list | None=None,revisions: list | None=None,tasks: list | None=None,
  links: list | None=None,state: str='open',id: str=''):
 """Admin: add or change an item of a project's impact map: kind requirement, decision, defect, release or note; the files it is about
 (paths or patterns, up to 30), the revisions responsible, board tasks and other items it links to (any project). state open, done or
 dropped. id changes an existing item."""
 if kind not in IL_KINDS: raise ValueError('kind is one of: '+', '.join(IL_KINDS))
 if state not in IL_STATES: raise ValueError('state is open, done or dropped')
 title=' '.join(str(title or '').split())
 if not title or len(title)>200: raise ValueError('A title of 1 to 200 characters')
 if not isinstance(detail,str) or len(detail)>8000: raise ValueError('detail is at most 8000 characters')
 paths=[p.strip() for p in _list(paths,'paths',IL_MAX_PATHS) if p.strip()]
 revisions=_list(revisions,'revisions',IL_MAX_LINKS,int); tasks=_list(tasks,'tasks',IL_MAX_LINKS); links=_list(links,'links',IL_MAX_LINKS)
 now=time.time()
 with connect() as c:
  p=project(c,project_id)
  bad=[r for r in revisions if not 1<=r<=p['revision']]
  if bad: raise ValueError('No such revision of this project: '+', '.join(map(str,bad)))
  for t in tasks:
   if not c.execute('SELECT 1 FROM board_tasks WHERE id=?',(t,)).fetchone(): raise ValueError(f'No such board task: {t}')
  for l in links:
   if l==id or not c.execute('SELECT 1 FROM impact_items WHERE id=?',(l,)).fetchone(): raise ValueError(f'No such item to link: {l}')
  vals=(kind,title,detail,state,json.dumps(paths),json.dumps(sorted(set(revisions))),json.dumps(tasks),json.dumps(links),now)
  if id:
   if not c.execute('UPDATE impact_items SET kind=?,title=?,detail=?,state=?,paths=?,revisions=?,tasks=?,links=?,updated=? WHERE id=? AND project=?',(*vals,id,project_id)).rowcount:
    raise ValueError('No such item in this project')
  else:
   id='ii_'+secrets.token_hex(6)
   c.execute('INSERT INTO impact_items(id,project,kind,title,detail,state,paths,revisions,tasks,links,since,created,updated,by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
    (id,project_id,*vals[:-1],p['revision'],now,now,'web'))
 return impact_trace(id)

def impact_item_remove(id: str):
 """Admin: remove an item (links to it from other items are dropped)."""
 with connect() as c:
  if not c.execute('DELETE FROM impact_items WHERE id=?',(id,)).rowcount: raise ValueError('No such item')
  for r in c.execute("SELECT id,links FROM impact_items WHERE links LIKE ?",(f'%{id}%',)).fetchall():
   c.execute('UPDATE impact_items SET links=? WHERE id=?',(json.dumps([x for x in json.loads(r['links']) if x!=id]),r['id']))
 return dict(removed=id)

def impact_items(project_id: str='',kind: str='',state: str='open'):
 """Admin: a project's items (or every project's), newest first, with how many links each has. state open, done, dropped or all."""
 if kind and kind not in IL_KINDS: raise ValueError('kind is one of: '+', '.join(IL_KINDS))
 if state not in IL_STATES+('all',): raise ValueError('state is open, done, dropped or all')
 q='SELECT * FROM impact_items WHERE 1=1'+(' AND project=?' if project_id else '')+(' AND kind=?' if kind else '')+(' AND state=?' if state!='all' else '')+' ORDER BY updated DESC LIMIT 500'
 with connect() as c:
  rows=c.execute(q,[x for x in (project_id,kind,state if state!='all' else '') if x]).fetchall()
  return [_item(r) for r in rows]

def _item(r):
 return dict(id=r['id'],project=r['project'],kind=r['kind'],title=r['title'],detail=r['detail'],state=r['state'],paths=json.loads(r['paths']),
  revisions=json.loads(r['revisions']),tasks=json.loads(r['tasks']),links=json.loads(r['links']),since=r['since'],created=r['created'],updated=r['updated'])

def _touches(paths,changed):
 return [p for p in changed if any(fnmatch.fnmatch(p,pat) or p==pat or p.startswith(pat.rstrip('/')+'/') for pat in paths)]

def _overlap(a,b):
 return any(x==y or fnmatch.fnmatch(x,y) or fnmatch.fnmatch(y,x) or x.startswith(y.rstrip('/')+'/') or y.startswith(x.rstrip('/')+'/') for x in a for y in b)

def _responsible(c,pid,item,most=IL_REVS):
 """Revisions saved after the item was made (and the ones it names) that changed its files, newest first."""
 from hubstore.lookups import _manifest
 out={}
 for rev in item['revisions']:
  out[rev]=None
 if item['paths']:
  rows=c.execute('SELECT revision FROM checkpoints WHERE project=? AND revision>? ORDER BY revision DESC LIMIT 200',(pid,item['since'])).fetchall()
  for (rev,) in rows:
   try: new=_manifest(c,pid,rev); old=_manifest(c,pid,rev-1) if rev>1 else {}
   except ValueError: continue
   hit=_touches(item['paths'],sorted(p for p in set(old)|set(new) if old.get(p)!=new.get(p)))
   if hit: out[rev]=hit
   if len(out)>=most: break
 views=[]
 for rev in sorted(out,reverse=True)[:most]:
  r=c.execute('SELECT metadata,created FROM checkpoints WHERE project=? AND revision=?',(pid,rev)).fetchone()
  if not r: continue
  meta=json.loads(r['metadata'] or '{}')
  try: checks=[dict(name=x['name'],state=x['state']) for x in c.execute('SELECT name,state FROM live_check_results WHERE project=? AND revision=?',(pid,rev))]
  except Exception: checks=[]
  views.append(dict(revision=rev,summary=_cut(str(meta.get('summary') or ''),160),by=meta.get('device') or meta.get('model') or '',at=r['created'],files=(out[rev] or [])[:10],checks=checks))
 return views

def _affected(c,pid,item):
 """Projects this item reaches: those that use its project (packages and declared uses) where the item's files fall in what they use."""
 from hubstore import impact
 names=impact._names(c)
 try: _,used_by=impact._edges(c,pid,None,{})
 except Exception: used_by=[]
 out={}
 for u in used_by:
  pats=u.get('paths') or []
  if pats and item['paths'] and not _overlap(item['paths'],pats): continue
  out.setdefault(u['project'],dict(project=u['project'],name=names.get(u['project'],u['project']),how=[]))['how'].append(f"{u['how']}: {u['what']}".strip(': '))
 flags=[dict(id=f['id'],target=f['target'],name=names.get(f['target'],f['target']),what=f['what'],revision=f['source_rev'])
  for f in c.execute("SELECT * FROM impact_flags WHERE source=? AND state='open' ORDER BY created DESC LIMIT 50",(pid,))]
 for f in flags: out.setdefault(f['target'],dict(project=f['target'],name=f['name'],how=[]))['how'].append(f"flag: {f['what']}")
 return list(out.values()),flags

def impact_trace(id: str):
 """Admin: one item with its links followed: the responsible changes (revisions that changed its files, with their checks before going
 live), its board tasks and their outcome, its linked items (both ways) and the projects it reaches."""
 from hubstore import work_log
 with connect() as c:
  r=c.execute('SELECT * FROM impact_items WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such item')
  item=_item(r); pid=item['project']
  item['project_name']=(c.execute('SELECT name FROM projects WHERE id=?',(pid,)).fetchone() or [pid])[0]
  item['changes']=_responsible(c,pid,item)
  tasks=[]
  for tid in item['tasks']:
   t=c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone()
   if t: tasks.append(dict(id=tid,title=t['title'],status=t['status'],outcome=work_log.wl_outcome(c,t)['state']))
  item['board_tasks']=tasks
  linked=[_item(x) for x in c.execute(f"SELECT * FROM impact_items WHERE id IN ({','.join('?'*len(item['links']))})",item['links'])] if item['links'] else []
  linked+=[_item(x) for x in c.execute('SELECT * FROM impact_items WHERE links LIKE ? AND id!=?',(f'%"{id}"%',id)) if id in json.loads(x['links'])]
  item['linked']=[dict(id=x['id'],project=x['project'],kind=x['kind'],title=x['title'],state=x['state']) for x in linked]
  item['affected'],item['flags']=_affected(c,pid,item)
  item['failed_checks']=[dict(revision=ch['revision'],name=k['name']) for ch in item['changes'] for k in ch['checks'] if k['state']=='failed']
 return item

def impact_portfolio():
 """Admin: every project's open defects, requirements and releases, its open impact flags, and the projects its open items reach, worst
 first (open defects, failed checks on their changes, open flags)."""
 with connect() as c:
  names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
  ids=[r[0] for r in c.execute("SELECT id FROM impact_items WHERE state='open' ORDER BY updated DESC LIMIT 300")]
  flags={}
  for f in c.execute("SELECT source,target,what FROM impact_flags WHERE state='open'"):
   flags.setdefault(f['target'],[]).append(dict(source=f['source'],source_name=names.get(f['source'],f['source']),what=f['what']))
 per={}
 for iid in ids:
  t=impact_trace(iid)
  p=per.setdefault(t['project'],dict(project=t['project'],name=names.get(t['project'],t['project']),defects=[],requirements=[],releases=[],decisions=[],notes=[],reaches=set(),failed_checks=0))
  key={'defect':'defects','requirement':'requirements','release':'releases','decision':'decisions','note':'notes'}[t['kind']]
  p[key].append(dict(id=iid,title=t['title'],changes=[ch['revision'] for ch in t['changes']][:5],affected=[a['name'] for a in t['affected']]))
  p['reaches'].update(a['name'] for a in t['affected']); p['failed_checks']+=len(t['failed_checks'])
 for pid,fl in flags.items():
  per.setdefault(pid,dict(project=pid,name=names.get(pid,pid),defects=[],requirements=[],releases=[],decisions=[],notes=[],reaches=set(),failed_checks=0))['flags']=fl
 out=[]
 for p in per.values():
  p['reaches']=sorted(p['reaches']); p.setdefault('flags',[])
  out.append(p)
 out.sort(key=lambda p:(-len(p['defects']),-p['failed_checks'],-len(p['flags']),p['name']))
 return dict(projects=out,open_items=len(ids))
