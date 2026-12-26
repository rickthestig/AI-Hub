"""Living project state (1.22.0): each project has a short STATE PAGE (what is true now), a HISTORY ARCHIVE (dated entries, newest first) and a
PENDING NOTES folder where agents that cannot send the whole state page or archive leave a note. The hub merges the notes into the archive
(adding a line for each to the state page's "recent" block) on demand (project_notes_merge), right after a save (merge "on_save"), or once the
project's home computer reports that it applied the revision, e.g. deployed it (merge "on_deploy"). project_state(project_id) is the one call
that reads it all: the state page, unmerged notes, the newest saves, stale memories and the settings. brief_me reads it through its "living" source (pending notes, matching history entries, stale
memories, and the state page when it is not AI_CONTEXT.md, which brief_me pins anyway); agents can also call project_state.

Settings live in their own table, per project, with a row for project "*" holding the defaults for every other project (portal: a project's
State card, and Settings > Project state defaults). Merging is off until the owner (or a key that may change the project) turns it on, so
projects saved before 1.22.0 behave as they did."""
import json, re, time, hashlib
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project
from hubstore.memory import memory_stale, _fresh, _stale_days
from hubstore.briefing import register_source, rank
from hubstore.revisions import _commit
from hubstore.real_work import real_work

with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS project_state_settings(project TEXT PRIMARY KEY,settings TEXT NOT NULL,updated REAL NOT NULL,by TEXT NOT NULL)')
DEFAULTS=dict(state_file='AI_CONTEXT.md',archive_file='docs/history.md',notes_dir='docs/pending',merge='off',recent=10,state_limit=8000,start_page='when_quiet',start_quiet=15,
 open_file='docs/open-items.md',work_file='docs/in-progress.md',archive_limit=100000,releases_keep=30)   # 1.326.0: what the merge mode tidy uses (hubstore/docs_tidy.py)
MERGE_MODES=('off','on_save','on_deploy','tidy')
START_MODES=('off','live','when_quiet','on_save')   # 1.123.0: the self-updating start page (hubstore/start_page.py)
HISTORY_MARK='<!-- aihub:history -->'  # new archive entries go right after this line (at the top when it is missing)
RECENT_OPEN,RECENT_CLOSE='<!-- aihub:recent -->','<!-- /aihub:recent -->'  # the state page's list of recent changes, kept by the merge
MAX_TEXT=20000  # characters of the state page returned by project_state
MAX_NOTES=50  # notes merged in one go
PS_FILES=('state_file','archive_file','open_file','work_file')
PS_NUMBERS=dict(recent=(0,50),state_limit=(500,200000),archive_limit=(5000,5000000),releases_keep=(0,1000))   # releases_keep 0: release pages are left alone
def _apart(eff):
 if len({eff[k] for k in PS_FILES})<4: raise ValueError('The state page and the archive must be different files, and so must the open items page and the work page')
def _valid(settings):
 out={}
 for k,v in settings.items():
  if k not in DEFAULTS: raise ValueError('Unknown setting: '+k+'. Settings: '+', '.join(DEFAULTS))
  if k in PS_FILES:
   v=clean_path(v)
   if not v.lower().endswith(('.md','.txt')): raise ValueError(k+' must be a .md or .txt file')
  elif k=='notes_dir': v=clean_path(str(v).strip().rstrip('/'))
  elif k=='merge':
   if v not in MERGE_MODES: raise ValueError('merge must be one of: '+', '.join(MERGE_MODES))
  elif k=='start_page':
   if v not in START_MODES: raise ValueError('start_page must be one of: '+', '.join(START_MODES))
  elif k=='start_quiet':
   if not isinstance(v,int) or isinstance(v,bool) or not 1<=v<=1440: raise ValueError('start_quiet must be 1 to 1440 minutes')
  elif not isinstance(v,int) or isinstance(v,bool) or not PS_NUMBERS[k][0]<=v<=PS_NUMBERS[k][1]: raise ValueError(f'{k} must be {PS_NUMBERS[k][0]} to {PS_NUMBERS[k][1]}')
  out[k]=v
 return out
def _settings(c,project_id):
 """Effective settings of a project: the code defaults, then the hub-wide defaults ("*"), then the project's own."""
 out=dict(DEFAULTS)
 for key in ('*',project_id):
  r=c.execute('SELECT settings FROM project_state_settings WHERE project=?',(key,)).fetchone()
  if r: out.update(json.loads(r[0]))
 return out
def _store_settings(project_id,changes,by):
 changes={k:v for k,v in changes.items() if v is not None}
 _valid(changes)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if project_id!='*': project(c,project_id)
  r=c.execute('SELECT settings FROM project_state_settings WHERE project=?',(project_id,)).fetchone()
  merged={**(json.loads(r[0]) if r else {}),**changes}
  eff={**DEFAULTS,**merged} if project_id=='*' else {**_settings(c,project_id),**changes}
  _apart(eff)
  c.execute('INSERT INTO project_state_settings VALUES(?,?,?,?) ON CONFLICT(project) DO UPDATE SET settings=excluded.settings,updated=excluded.updated,by=excluded.by',(project_id,json.dumps(merged),time.time(),str(by or 'web')[:64]))
  return {'project_id':project_id,'settings':eff}
def project_state_configure(project_id: str,state_file: str | None=None,archive_file: str | None=None,notes_dir: str | None=None,merge: str | None=None,recent: int | None=None,state_limit: int | None=None,start_page: str | None=None,start_quiet: int | None=None,by: str='',
 open_file: str | None=None,work_file: str | None=None,archive_limit: int | None=None,releases_keep: int | None=None):
 """Set how a project keeps its living state (only the arguments given change). state_file: the short page saying what is true now (default
 AI_CONTEXT.md). archive_file: the dated history, newest first (default docs/history.md). notes_dir: where agents leave notes to merge (default
 docs/pending). merge: off (only project_notes_merge merges), on_save (right after a save that leaves notes there), on_deploy (once the
 project's home computer reports it applied the revision, e.g. deployed it) or tidy (1.326.0: the docs stay small by themselves; when enough
 finished notes wait and the project is quiet, each becomes one line in the archive and what it leaves open goes to open_file, default
 docs/open-items.md; sections with a line "State: done" leave work_file, default docs/in-progress.md; the archive stays under archive_limit bytes;
 release pages past the newest releases_keep, 0 for all, fold into docs/releases/older.md; the revision before is named and never pruned). recent: lines kept in the state page's recent block.
 state_limit: bytes after which project_state flags the state page as too long. start_page (1.123.0): how the hub keeps the state page's
 "Where the work stands" part (between <!-- aihub:start --> and <!-- /aihub:start -->): when_quiet (once the project has been quiet for
 start_quiet minutes after new work), on_save (right after each save), live (only shown fresh by start_page, brief_me and the portal; the file
 is left alone) or off."""
 return _store_settings(project_id,dict(state_file=state_file,archive_file=archive_file,notes_dir=notes_dir,merge=merge,recent=recent,state_limit=state_limit,start_page=start_page,start_quiet=start_quiet,
  open_file=open_file,work_file=work_file,archive_limit=archive_limit,releases_keep=releases_keep),by)
def project_state_defaults(state_file: str | None=None,archive_file: str | None=None,notes_dir: str | None=None,merge: str | None=None,recent: int | None=None,state_limit: int | None=None,start_page: str | None=None,start_quiet: int | None=None,
 open_file: str | None=None,work_file: str | None=None,archive_limit: int | None=None,releases_keep: int | None=None):
 """Admin (portal): the defaults for every project without settings of its own (same settings as project_state_configure)."""
 return _store_settings('*',dict(state_file=state_file,archive_file=archive_file,notes_dir=notes_dir,merge=merge,recent=recent,state_limit=state_limit,start_page=start_page,start_quiet=start_quiet,
  open_file=open_file,work_file=work_file,archive_limit=archive_limit,releases_keep=releases_keep),'web')
def project_state_defaults_get():
 """Admin (portal Settings, Projects): the defaults for every project without settings of its own, as project_state_defaults leaves them. Only reads."""
 with connect() as c:
  r=c.execute("SELECT settings FROM project_state_settings WHERE project='*'").fetchone()
 return {'project_id':'*','settings':{**DEFAULTS,**(json.loads(r[0]) if r else {})}}
def _text(c,h):
 """A stored file as text; None when it is binary or stored in parts."""
 if not h: return None
 r=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()
 if not r or r[0] is None: return None
 try: return bytes(r[0]).decode('utf-8')
 except UnicodeDecodeError: return None
def _notes(cfg,manifest):
 prefix=cfg['notes_dir'].rstrip('/')+'/'
 return sorted(p for p in manifest if p.startswith(prefix) and p.lower().endswith(('.md','.txt')))
def _title(text,path):
 first=next((l for l in text.splitlines() if l.strip()),'')
 title=first.lstrip('#').strip() if first.startswith('#') else path.rsplit('/',1)[-1].rsplit('.',1)[0].replace('-',' ')
 return _cut(re.sub(r'\s*\((?:pending|to be merged)[^)]*\)','',title,flags=re.I).strip() or path,160)
def _short(title):
 """A note's title for the state page's recent block: without the " - YYYY-MM-DD (who)" ending (the line has its own date), at most 70 characters."""
 return _cut(re.sub(r'\s+[-–—]\s+\d{4}-\d{2}-\d{2}\b.*$','',title).strip() or title,70)
def _clean_heading(text):
 lines=text.strip('\n').split('\n')
 if lines and lines[0].startswith('#'): lines[0]=re.sub(r'\s*\((?:pending|to be merged)[^)]*\)','',lines[0],flags=re.I).rstrip()
 return '\n'.join(lines).strip()
def _added(c,project_id,paths,revision):
 """When each note path first appeared (the created time of the oldest revision in the unbroken run that holds it), looking back 300 revisions."""
 first={p:None for p in paths}; open_=set(paths)
 for r in c.execute('SELECT revision,created,manifest FROM checkpoints WHERE project=? AND revision<=? ORDER BY revision DESC LIMIT 300',(project_id,revision)):
  m=json.loads(r['manifest'])
  for p in list(open_):
   if p in m: first[p]=r['created']
   else: open_.discard(p)
  if not open_: break
 return {p:(t or time.time()) for p,t in first.items()}
def _with_recent(page,lines,keep):
 if RECENT_OPEN not in page or RECENT_CLOSE not in page: return page
 head,rest=page.split(RECENT_OPEN,1); body,tail=rest.split(RECENT_CLOSE,1)
 old=[l for l in body.splitlines() if l.strip().startswith('- ')]
 kept=(lines+old)[:keep]
 return head+RECENT_OPEN+'\n'+''.join(l+'\n' for l in kept)+RECENT_CLOSE+tail
def _merged_archive(archive,entries,name,state_file):
 block='\n\n---\n\n'.join(entries)
 if archive is None:
  return f'# History: {name}\n\nNewest first. The hub merges pending notes here (project_notes_merge); what is true now is in {state_file}.\n\n{HISTORY_MARK}\n\n{block}\n'
 if HISTORY_MARK in archive:
  head,rest=archive.split(HISTORY_MARK,1); rest=rest.lstrip('\n')
  return head+HISTORY_MARK+'\n\n'+block+('\n\n---\n\n'+rest if rest.strip() else '\n')
 return block+'\n\n---\n\n'+archive
def _put(c,text):
 data=text.encode('utf-8'); h=hashlib.sha256(data).hexdigest()
 c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time()))
 return h
PARTS=re.compile(r'\bpart (\d+) of (\d+)\b',re.I)
def _mid_save(c,project_id,revision):
 """Does the save at `revision` say it is "part N of M" with N below M? Then more parts follow, and an automatic merge waits for the last one,
 so it never puts a revision between someone's parts (their next part would be refused as a conflict)."""
 r=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 m=PARTS.search(json.loads(r['metadata']).get('summary','') if r else '')
 return bool(m) and int(m.group(1))<int(m.group(2))
def _merge(c,project_id,revision,by,auto=False,include_open=False):
 """Inside a transaction: merge the notes of `revision` into a new revision on top of it. Only when `revision` is still the newest, so a save
 that came in since is never overtaken, and, for an automatic merge (auto), not while a multi-part save is under way.
 1.161.0: a note that still holds an open action (an unticked box, or a TODO, Blockers, Next or Open line, as project_context_tidy finds them)
 stays in the notes folder until it is settled, unless include_open; those are listed under kept.
 Returns {'merged': [paths], 'revision': new or None, 'kept': [paths], ...}."""
 from hubstore.work_ops import OPEN_ACTION
 p=project(c,project_id); cfg=_settings(c,project_id)
 if p['revision']!=revision: return {'merged':[],'revision':None,'skipped':f"revision {revision} is no longer the newest ({p['revision']})"}
 if auto and _mid_save(c,project_id,revision): return {'merged':[],'revision':None,'skipped':'a save in several parts is under way'}
 manifest=_manifest(c,project_id,revision); found=[]; kept=[]
 for path in _notes(cfg,manifest):
  text=_text(c,manifest[path])
  if text is None or not text.strip(): continue
  if not include_open and OPEN_ACTION.search(text): kept.append(path); continue
  if len(found)<MAX_NOTES: found.append((path,text))
 if not found: return {'merged':[],'revision':None,**({'kept':kept} if kept else {})}
 added=_added(c,project_id,[p for p,_ in found],revision)
 found.sort(key=lambda n:(-added[n[0]],n[0]))  # newest first, like the archive
 archive=_text(c,manifest.get(cfg['archive_file'])) if cfg['archive_file'] in manifest else None
 if cfg['archive_file'] in manifest and archive is None: return {'merged':[],'revision':None,'skipped':'the archive is not a text file the hub can edit'}
 new=dict(manifest)
 for path,_ in found: new.pop(path)
 new[cfg['archive_file']]=_put(c,_merged_archive(archive,[_clean_heading(t) for _,t in found],p['name'],cfg['state_file']))
 titles=[_title(t,path) for path,t in found]
 page=_text(c,manifest.get(cfg['state_file'])) if cfg['state_file'] in manifest else None
 if page is not None and cfg['recent']:
  lines=[f"- {time.strftime('%Y-%m-%d',time.gmtime(added[path]))}: {_short(title)} (in {cfg['archive_file']})" for (path,_),title in zip(found,titles)]
  updated=_with_recent(page,lines,cfg['recent'])
  if updated!=page: new[cfg['state_file']]=_put(c,updated)
 summary=_cut(f"Merged {len(found)} pending note{'s' if len(found)!=1 else ''} into {cfg['archive_file']}: "+'; '.join(titles),1000)
 meta=dict(summary=summary,prompt='',next_steps=f"The state page is {cfg['state_file']}; history is in {cfg['archive_file']}.",model='',device='AI Hub',event_id=f'notes-merge-{revision}')
 _commit(c,project_id,revision+1,meta,new,by)
 return {'merged':[path for path,_ in found],'revision':revision+1,'archive':cfg['archive_file'],'titles':titles,'kept':kept}
def project_notes_merge(project_id: str,by: str='',include_open: bool=False):
 """Merge the project's pending notes (the .md files in its notes folder, docs/pending by default) into its history archive now, newest first,
 add a line for each to the state page's recent block (between <!-- aihub:recent --> and <!-- /aihub:recent -->, when the page has it),
 and remove the notes, as one new revision, up to 50 at a time. Does nothing when there are no notes. A note that still holds an open action
 (an unticked box, or a TODO, Blockers, Next or Open line) stays until it is settled (listed under kept); include_open=true merges it too.
 With the merge setting tidy every note becomes one line, what it leaves open goes to the open items page, and the rest of the docs is tidied
 too (project_state_configure says how); the answer counts what was folded."""
 if not isinstance(include_open,bool): raise ValueError('include_open is true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _settings(c,project_id)['merge']=='tidy':
   from hubstore.docs_tidy import tidy
   return tidy(c,project_id,by)
  return _merge(c,project_id,project(c,project_id)['revision'],by,include_open=include_open)
def state_after_save(project_id,revision,by=''):
 """After a save: merge its notes when the project's merge setting is on_save, then (1.123.0) bring its start page up to date when that is set
 to on_save (hubstore/start_page.py). Never fails the save it follows."""
 out=None
 try:
  with connect() as c:
   if _settings(c,project_id)['merge']=='on_save':
    c.execute('BEGIN IMMEDIATE')
    out=_merge(c,project_id,revision,by,auto=True)
 except Exception: out=None
 from hubstore.start_page import start_page_after_save
 start_page_after_save(project_id,(out or {}).get('revision') or revision,by)
 return out
def state_after_sync(device_id,task_id):
 """After a home computer reports a sync task done (it pulled the revision and its after-pull commands, such as a deploy, succeeded): merge that
 revision's notes when the project's merge setting is on_deploy. Never fails the report it follows."""
 try:
  with connect() as c:
   t=c.execute("SELECT project,kind,revision,target,status FROM tasks WHERE id=?",(task_id,)).fetchone()
   if not t or t['kind']!='sync' or t['status']!='done' or t['target']!=device_id or not t['revision']: return None
   if _settings(c,t['project'])['merge']!='on_deploy': return None
   c.execute('BEGIN IMMEDIATE')
   return _merge(c,t['project'],t['revision'],'',auto=True)
 except Exception: return None
def project_state(project_id: str):
 """The project's living state in one call, for an agent starting work or a "brief me" summary: `state` is the short state page (what is true
 now; `too_long` when it outgrew state_limit), `notes` the pending notes not merged into the history archive yet, `latest` the newest save's
 summary (the hub's own start page and notes merge saves are passed over) and the last next steps anyone named (next_revision says in which save), `recent` the five other newest saves, `memories` the project's and hub-wide memories nobody saved, found or reviewed for
 stale_days, and `settings` where the page, archive and notes live and when notes merge. `rules`: the project's rules for agents (hub 1.263.0; project_rules
 fits them to a task). Read the archive with read_file when history matters."""
 with connect() as c:
  p=project(c,project_id); cfg=_settings(c,project_id); m=_manifest(c,project_id,p['revision'])
  page=_text(c,m.get(cfg['state_file'])) if cfg['state_file'] in m else None
  size=len(page.encode()) if page is not None else 0
  notes=[]
  for path in _notes(cfg,m):
   t=_text(c,m[path]); notes.append(dict(path=path,title=_title(t,path) if t else path,bytes=len(t.encode()) if t else None))
  rows=[dict(revision=r['revision'],created=r['created'],**json.loads(r['metadata'])) for r in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 6',(project_id,))]
  w=real_work(c,project_id,p['revision']); d=w['done']   # 1.307.0: not the hub's own start page or notes merge
 latest=dict(d['meta'],revision=d['revision'],created=d['created']) if d else rows[0] if rows else {}; next_=w['next']
 out=dict(project_id=project_id,name=p['name'],revision=p['revision'],updated=p['updated'],settings=cfg,
  state=dict(file=cfg['state_file'],exists=page is not None,bytes=size,limit=cfg['state_limit'],too_long=size>cfg['state_limit'],truncated=bool(page) and len(page)>MAX_TEXT,text=(page or '')[:MAX_TEXT]),
  archive=dict(file=cfg['archive_file'],exists=cfg['archive_file'] in m),open_items=dict(file=cfg['open_file'],exists=cfg['open_file'] in m),notes=notes,
  latest=dict(revision=latest.get('revision'),created=latest.get('created'),summary=_cut(latest.get('summary',''),2000),next_steps=_cut(next_['text'],2000) if next_ else '',next_revision=next_['revision'] if next_ else None,device=latest.get('device',''),auth=latest.get('auth','')) if latest else None,
  recent=[dict(revision=r['revision'],created=r['created'],summary=_cut(r.get('summary',''),300)) for r in rows if r['revision']!=latest.get('revision')][:5])
 out['memories']=memory_stale(project_id)
 try:
  from hubstore.start_page import start_page
  sp=start_page(project_id); out['start_page']={k:sp.get(k) for k in ('mode','quiet_minutes','state','written_for','in_file','block')}   # 1.123.0
 except Exception: out['start_page']=None
 from hubstore.agent_rules import rules_text
 out['rules']=rules_text(project_id)   # 1.263.0: the project's rules for agents, beside the page and never in it
 return out
# brief_me's "living" source: what brief_me's own state source (latest save, AI_CONTEXT.md) does not already give. Pending notes (news not merged
# into the archive yet) rank above other matches; archive entries count only when they match the task; stale memories are general context.
ENTRY_LINE=re.compile(r'- (?:\d{4}-\d{2}-\d{2}|earlier): [^\n]*\Z')   # 1.326.0: an entry folded to one line (hubstore/docs_tidy.py)
def archive_entries(body):
 """The entries of a history: those between rules, and each line of a run of one-line entries."""
 out=[]
 for part in re.split(r'\n-{3,}\s*\n','\n'+body):
  part=part.strip()
  while part:
   first,_,rest=part.partition('\n')
   if not ENTRY_LINE.match(first.rstrip()): out.append(part); break
   out.append(first.rstrip()); part=rest.strip()
 return out
def _archive_entries(text): return archive_entries(text.split(HISTORY_MARK,1)[1] if HISTORY_MARK in text else text)
def _entry_title(e,path):
 m=ENTRY_LINE.match(e) and re.search(r'\*\*(.+?)\*\*',e)
 return _cut(m.group(1).rstrip('.'),160) if m else _title(e,path)
def _living(c,project_id,q,item_max):
 if not project_id: return []
 cfg=_settings(c,project_id); m=_manifest(c,project_id,project(c,project_id)['revision']); items=[]
 if cfg['state_file']!='AI_CONTEXT.md':   # brief_me's state source already pins AI_CONTEXT.md
  page=_text(c,m.get(cfg['state_file']))
  if page: items.append(dict(title=f"{cfg['state_file']} (the state page: what is true now)",text=page,ref='read_file '+cfg['state_file'],score=1,pinned=True))
 notes=[(path,t) for path in _notes(cfg,m)[:MAX_NOTES] for t in [_text(c,m[path])] if t]
 for (path,t),s in sorted(zip(notes,rank(q,[(_title(t,path),t) for path,t in notes])),key=lambda x:-x[1]):
  items.append(dict(title='Not merged yet: '+_title(t,path),text=_clean_heading(t),ref='read_file '+path,score=round(s+0.5,3)))
 archive=_text(c,m.get(cfg['archive_file'])) if q else None
 if archive:
  entries=_archive_entries(archive)
  hits=sorted(((e,s) for e,s in zip(entries,rank(q,[(_entry_title(e,cfg['archive_file']),e) for e in entries])) if s>0),key=lambda x:-x[1])[:10]
  items+=[dict(title='History: '+_entry_title(e,cfg['archive_file']),text=_clean_heading(e),ref='read_file '+cfg['archive_file'],score=round(s,3)) for e,s in hits]
 rows=[dict(name=r['name'],updated=r['updated'],hub_wide=False,project_id=project_id) for r in c.execute('SELECT name,updated FROM memories WHERE project=?',(project_id,))]
 rows+=[dict(name=r['name'],updated=r['updated'],hub_wide=True,project_id='') for r in c.execute('SELECT name,updated FROM hub_memories')]
 days=_stale_days(c); stale=sorted((r for r in _fresh(c,rows,days) if r['stale']),key=lambda r:r['touched'])
 if stale:
  names=', '.join(r['name']+(' (hub-wide)' if r['hub_wide'] else '') for r in stale[:20])+(f' and {len(stale)-20} more' if len(stale)>20 else '')
  items.append(dict(title=f"Memories not touched in {days} days",text=f"Check before relying on them, then mark them reviewed or delete them: {names}.",ref='memory_stale',score=0))
 return items
register_source('living','Living project state',0.2,_living,before='memories')
