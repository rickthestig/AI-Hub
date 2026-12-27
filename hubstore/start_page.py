"""Self-updating start page for each project (1.123.0, docs/start-pages.md). Every project gets a start page like the hub's own AI_CONTEXT.md:
the project's state page (project_state's state_file, AI_CONTEXT.md by default) with a part the hub keeps, "Where the work stands", between
<!-- aihub:start --> and <!-- /aihub:start -->. That part says what the newest saves did and what comes next, the open board work and the notes
not merged yet, so an agent can pick the project up cold. Everything outside the two marker lines is the people's and agents' own and the hub
never touches it.

The live part (start_page, brief_me when the project has no state page yet, the portal's Overview) is worked out fresh on every read, with the
locks, intents and open questions of the moment. The copy in the file is brought up to date as a follow-up revision ("AI Hub", event_id
start-page-<rev>), at most once for each new save: once the project has been quiet for start_quiet minutes (start_page "when_quiet", the
default) or right after each save ("on_save"); "live" never writes the file and "off" turns it all off. The hub never creates the file by
itself: "Add it to the project" in the portal (start_page_write) does. Projects saved before 1.123.0 get the part only once new work lands.

Users' changes are kept: the hub remembers the parts it wrote (their hashes). When the part in the file is not one of them, someone edited it,
and the hub stops writing it (state "edited") until someone lets it take over again (start_page_write take_back). Removing the marker lines
stops it too (state "removed"). It waits while anyone holds a lock on the page or a save in several parts is under way.
hubstore/revisions.py lets a save made on the revision just before a start page (or notes merge) revision merge onto it by itself, so these
follow-ups never make an agent's next save stale."""
import hashlib, json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project
from hubstore.briefing import register_source
from hubstore.revisions import _commit, HOUSEKEEPING
from hubstore.real_work import real_work
from hubstore.project_state import _settings, _text, _put, _mid_save, _notes
from hubstore.locks import _where, _who, _until

with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS start_page_marks(project TEXT PRIMARY KEY,state TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,hashes TEXT NOT NULL DEFAULT '[]',at REAL NOT NULL,by TEXT NOT NULL DEFAULT '')")
 c.execute("INSERT INTO meta(key,value) VALUES('start_page_since',?) ON CONFLICT(key) DO NOTHING",(str(time.time()),))   # projects saved before 1.123.0 wait for new work
OPEN,CLOSE='<!-- aihub:start -->','<!-- /aihub:start -->'
MODES=('off','live','when_quiet','on_save')
KEPT_HASHES=30   # the parts the hub wrote last, so an agent's older copy of the page does not count as an edit
STATUS_WORDS={'needs_you':'needs you','underway':'under way','review':'in review','todo':'to do'}
SAVES,BOARD_ROWS=5,12
def _hub_own(meta): return meta.get('device')=='AI Hub' and str(meta.get('event_id','')).startswith(HOUSEKEEPING)
def _work(c,project_id,limit):
 """The newest saves that are real work (not the hub's own start page or notes merge revisions), newest first."""
 out=[]
 for r in c.execute('SELECT revision,created,metadata FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT ?',(project_id,limit*3+10)):
  m=json.loads(r['metadata'])
  if not _hub_own(m): out.append(dict(m,revision=r['revision'],created=r['created']))
  if len(out)>=limit: break
 return out
def _day(ts,full=False): return time.strftime('%Y-%m-%d %H:%M UTC' if full else '%Y-%m-%d',time.gmtime(ts))
def _line(text,n): return _cut(' '.join(str(text or '').split()),n)
def _board(c,project_id):
 try:
  rows=c.execute("SELECT * FROM board_tasks WHERE project=? AND status IN ('needs_you','underway','review','todo') AND id NOT IN (SELECT r.ref FROM brought_rows r JOIN board_paused b ON b.task=r.ref) ORDER BY CASE status WHEN 'needs_you' THEN 0 WHEN 'underway' THEN 1 "
   "WHEN 'review' THEN 2 ELSE 3 END,priority,created LIMIT ?",(project_id,BOARD_ROWS+1)).fetchall()
 except Exception: return []
 from hubstore.board import _view   # brought_rows: 1.331.0, what waits as it was brought in (hubstore/bring_work.py) is not told to an agent
 out=[]
 for r in rows:
  try: who=_view(c,r).get('assignee_label','')
  except Exception: who=''
  out.append(f"- {'Item: ' if r['kind']=='product' else ''}{_line(r['title'],120)}: {STATUS_WORDS.get(r['status'],r['status'])}"+(f", {who}" if who else ''))
 return out
def _held(c,project_id):
 """Locks, open intents and open questions now: only for the live part, since they change by the minute."""
 now=time.time(); out=[]
 for r in c.execute("SELECT * FROM locks WHERE project=? AND state='active' AND expires>? ORDER BY path,start_line LIMIT 20",(project_id,now)):
  out.append(f"- Lock: {_where(r)}, {_who(r)}, until {_until(r['expires'])}")
 for r in c.execute("SELECT * FROM scratch WHERE project=? AND kind IN ('intent','question') AND closed IS NULL AND (expires IS NULL OR expires>?) ORDER BY created DESC LIMIT 15",(project_id,now)):
  try: paths=[i.get('path','') for i in json.loads(r['paths'] or '[]') if isinstance(i,dict)]
  except ValueError: paths=[]
  what='Intent' if r['kind']=='intent' else 'Open question'
  out.append(f"- {what}: {_line(r['text'],160)} ({_who(r)}"+(f"; {', '.join(paths[:4])}" if paths else '')+')')
 return out
def _block(c,p,cfg,live):
 """The hub's part of the start page, markers included."""
 pid=p['id']; saves=_work(c,pid,SAVES+1); m=_manifest(c,pid,p['revision']); notes=_notes(cfg,m)
 try:   # 1.155.0: a worker's save titled only "worker_<id> edits" shows its board task's title and what changed (hubstore/work_log.py)
  from hubstore.work_log import wl_readable_history
  rows=[dict(revision=r['revision'],metadata=dict(summary=r.get('summary',''),event_id=r.get('event_id',''),device=r.get('device',''))) for r in saves]
  wl_readable_history(c,pid,rows)
  saves=[dict(r,summary=x['readable']['title']) if x.get('readable') else r for r,x in zip(saves,rows)]
 except Exception: pass
 head=f"{OPEN}\n## Where the work stands\n\n"
 at=f"revision {saves[0]['revision']}, {_day(saves[0]['created'],True)}" if saves else 'no saves yet'
 out=[head+(f"_Worked out by AI Hub just now ({at})._" if live else f"_Kept by AI Hub from the project's saves and board ({at})._")+
  " Write your own notes outside the two marker lines. If anyone changes this part, the hub stops rewriting it until someone lets it take over again (the project's Overview, Start page)."]
 if saves:
  s=saves[0]; by=s.get('device') or ''
  out.append(f"**Latest save (revision {s['revision']}, {_day(s['created'])}{', '+_line(by,60) if by else ''}):** {_line(s.get('summary'),600) or 'no summary given'}")
  nx=real_work(c,pid,s['revision'])['next']   # 1.307.0: a save that names no next step does not take the last one away
  if nx: out.append(f"**Next steps{'' if nx['revision']==s['revision'] else ' (from revision '+str(nx['revision'])+')'}:** {_line(nx['text'],600)}")
  if len(saves)>1: out.append('**Earlier saves:**\n'+'\n'.join(f"- Revision {r['revision']}, {_day(r['created'])}: {_line(r.get('summary'),200) or 'no summary given'}" for r in saves[1:]))
 board=_board(c,pid)
 out.append(f"**Open on the board ({len(board) if len(board)<=BOARD_ROWS else str(BOARD_ROWS)+'+'}):**\n"+'\n'.join(board[:BOARD_ROWS]) if board else '**Open on the board:** nothing.')
 if notes: out.append(f"**Notes not merged yet:** {len(notes)} in {cfg['notes_dir']} (they go into {cfg['archive_file']}).")
 held=_held(c,pid) if live else []
 if live: out.append('**Held now:**\n'+'\n'.join(held) if held else '**Held now:** no locks, intents or open questions.')
 if live:   # 1.124.0: changes in other projects to check here (hubstore/impact.py); only those everyone who reads this project may see
  try:
   from hubstore.impact import impact_lines
   lines=impact_lines(c,pid)
  except Exception: lines=[]
  if lines: out.append('**Changes in other projects to check (impact map):**\n'+'\n'.join(lines))
 else: out.append('Locks, intents and open questions change by the minute: brief_me (or locks_list and scratchpad_read) gives them as they are now.')
 return '\n\n'.join(out)+'\n'+CLOSE
def _split(page):
 """(text before, the hub's part with its markers or None, text after). A start marker with no end marker counts as an edit."""
 i=page.find(OPEN)
 if i<0: return page,None,''
 j=page.find(CLOSE,i)
 if j<0: return page,page[i:],''
 j+=len(CLOSE); return page[:i],page[i:j],page[j:]
def _hash(block): return hashlib.sha256('\n'.join(l.rstrip() for l in block.replace('\r\n','\n').split('\n')).strip().encode()).hexdigest()
def _mark(c,project_id):
 r=c.execute('SELECT * FROM start_page_marks WHERE project=?',(project_id,)).fetchone()
 return dict(r,hashes=json.loads(r['hashes'])) if r else None
def _set_mark(c,project_id,state,revision,hashes,by=''):
 c.execute('INSERT INTO start_page_marks VALUES(?,?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET state=excluded.state,revision=excluded.revision,hashes=excluded.hashes,at=excluded.at,by=excluded.by',
  (project_id,state,revision,json.dumps(hashes[-KEPT_HASHES:]),time.time(),str(by or '')[:64]))
def _state(page,mark):
 """none (no page), new (the hub will add its part at the end), kept, edited or removed."""
 if page is None: return 'none'
 if mark and mark['state'] in ('edited','removed'): return mark['state']
 head,block,tail=_split(page)
 wrote=bool(mark and mark['hashes'])
 if block is None: return 'removed' if wrote else 'new'
 if not block.endswith(CLOSE): return 'edited'
 if wrote and _hash(block) in mark['hashes']: return 'kept'
 return 'new' if not wrote and _hash(block)==_hash(OPEN+'\n'+CLOSE) else 'edited'   # empty markers placed by a person say where it goes
def _locked(c,project_id,path):
 for r in c.execute("SELECT path FROM locks WHERE project=? AND state='active' AND expires>?",(project_id,time.time())):
  if r['path']==path or (r['path'].endswith('/') and path.startswith(r['path'])): return True
 return False
def _skeleton(p,block):
 desc=(p['description'] or '').strip()
 return (f"# {p['name']}\n\n"+(desc+'\n\n' if desc else '')+"## How to work on this project\n\nWrite here what any agent should know before changing this project: "
  "how to build, test and deploy it, and the rules to keep. The hub never changes this part.\n\n"+block+'\n')
def _refresh(c,project_id,by='',force=False,take_back=False):
 """Inside a transaction: bring the file's part up to date as a new revision on top of the newest. Returns {'revision': new or None, ...}."""
 p=project(c,project_id); cfg=_settings(c,project_id); rev=p['revision']; f=cfg['state_file']
 m=_manifest(c,project_id,rev); page=_text(c,m.get(f)) if f in m else None
 if f in m and page is None: return dict(revision=None,skipped=f'{f} is not a text file the hub can edit')
 mark=_mark(c,project_id); st=_state(page,mark); work=(_work(c,project_id,1) or [dict(revision=rev)])[0]['revision']
 if st in ('edited','removed') and not take_back:
  if mark is None or mark['state']!=st: _set_mark(c,project_id,st,mark['revision'] if mark else 0,mark['hashes'] if mark else [],by)
  if force: raise ValueError(f"The hub's part of {f} was {'changed' if st=='edited' else 'taken out'} by hand, so the hub stopped writing it. Pass take_back=true to let it take over again (what is between the marker lines is replaced).")
  return dict(revision=None,skipped=f'the part was {st} by hand',state=st)
 if page is None and not force:
  _set_mark(c,project_id,mark['state'] if mark else 'none',work,mark['hashes'] if mark else [],by); return dict(revision=None,skipped=f'the project has no {f}')
 if _locked(c,project_id,f):
  if force: raise ValueError(f'Someone holds a lock on {f}; try again once it is released (locks_list).')
  return dict(revision=None,skipped=f'someone holds a lock on {f}')
 if not force and _mid_save(c,project_id,rev): return dict(revision=None,skipped='a save in several parts is under way')
 block=_block(c,p,cfg,live=False); nl='\r\n' if page and '\r\n' in page else '\n'; ours=block.replace('\n',nl)
 if page is None: new=_skeleton(p,block)
 else:
  head,old,tail=_split(page)
  if old is None: new=page.rstrip()+nl*2+ours+nl
  elif not old.endswith(CLOSE): new=head+ours+page[len(head)+len(OPEN):]   # taken back after its end marker went: only the lone start marker goes
  else: new=head+ours+tail
 hashes=(mark['hashes'] if mark else [])+[_hash(block)]
 _set_mark(c,project_id,'kept',work,hashes,by)
 if new==page: return dict(revision=None,unchanged=True,state='kept')
 manifest=dict(m); manifest[f]=_put(c,new)
 meta=dict(summary=f'Start page: brought "Where the work stands" in {f} up to revision {work}',prompt='',next_steps='',model='',device='AI Hub',event_id=f'start-page-{rev}')
 _commit(c,project_id,rev+1,meta,manifest,by)
 return dict(revision=rev+1,file=f,state='kept',created=page is None)
def start_page_write(project_id: str,take_back: bool=False,by: str=''):
 """Write the project's start page part ("Where the work stands", between <!-- aihub:start --> and <!-- /aihub:start -->) into its state page
 now, as a new revision. Creates the state page (AI_CONTEXT.md unless project_state_configure named another) when the project has none.
 take_back: let the hub take its part over again after someone changed or removed it by hand (what is between the marker lines is replaced)."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _settings(c,project_id)['start_page']=='off': raise ValueError('The start page is off for this project (project_state_configure start_page).')
  return _refresh(c,project_id,by,force=True,take_back=bool(take_back))
def start_page(project_id: str):
 """The project's start page as it stands now: `block` is the hub's part worked out fresh (latest saves and next steps, open board work, notes
 not merged yet, and the locks, intents and open questions of the moment); `page` is the state page file as saved (the hub's copy there is
 brought up to date after saves, see `mode`); `state` says whether the file's part is kept by the hub (kept), changed or taken out by hand
 (edited, removed: the hub stopped writing it), not added yet (new) or the project has no state page (none). `rules` (hub 1.263.0): the project's rules
 for agents, which are never written into the page: a project's files can be public."""
 from hubstore.agent_rules import rules_text
 rules=rules_text(project_id)
 with connect() as c:
  p=project(c,project_id); cfg=_settings(c,project_id); f=cfg['state_file']; m=_manifest(c,project_id,p['revision'])
  page=_text(c,m.get(f)) if f in m else None; mark=_mark(c,project_id)
  out=dict(project_id=project_id,file=f,mode=cfg['start_page'],quiet_minutes=cfg['start_quiet'],state=_state(page,mark),written_for=mark['revision'] if mark and mark['hashes'] else None,rules=rules)
  if cfg['start_page']=='off': return dict(out,block='',page=page)
  return dict(out,block=_block(c,p,cfg,live=True),page=page if page is not None else _skeleton(p,_block(c,p,cfg,live=True)),in_file=page is not None and OPEN in page)
def start_page_after_save(project_id,revision,by=''):
 """After a save (hubstore/project_state.state_after_save): refresh the file's part now when the project's start page is set to on_save."""
 try:
  with connect() as c:
   if _settings(c,project_id)['start_page']!='on_save': return None
   c.execute('BEGIN IMMEDIATE')
   if project(c,project_id)['revision']!=revision: return None   # a later save (or the notes merge) came in: its own call refreshes
   return _refresh(c,project_id,by)
 except Exception: return None
def start_page_tick(now=None):
 """Background (hubweb/maintenance._routines): refresh the file's part of each project set to when_quiet whose newest work is newer than its
 part and has been quiet for start_quiet minutes. Returns the projects written."""
 now=now or time.time(); done=[]
 with connect() as c:
  since=float((c.execute("SELECT value FROM meta WHERE key='start_page_since'").fetchone() or ['0'])[0])
  rows=c.execute('SELECT p.id FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE f.archived IS NULL AND p.revision>0').fetchall()
 for r in rows:
  try:
   with connect() as c:
    cfg=_settings(c,r['id'])
    if cfg['start_page']!='when_quiet': continue
    w=_work(c,r['id'],1); mark=_mark(c,r['id'])
    if not w or w[0]['created']<since or now-w[0]['created']<cfg['start_quiet']*60: continue
    if mark and (mark['revision']>=w[0]['revision'] or mark['state'] in ('edited','removed')): continue
    c.execute('BEGIN IMMEDIATE')
    if _refresh(c,r['id']).get('revision'): done.append(r['id'])
  except Exception: continue
 return done
def _brief_start(c,project_id,q,item_max):
 """brief_me: the live start page part for a project that has no state page yet (brief_me pins AI_CONTEXT.md, which holds the part when it has one)."""
 if not project_id: return []
 cfg=_settings(c,project_id)
 if cfg['start_page']=='off' or cfg['state_file'] in _manifest(c,project_id,project(c,project_id)['revision']): return []
 return [dict(title=f"Where the work stands (live; the project has no {cfg['state_file']} yet)",text=_block(c,project(c,project_id),cfg,live=True),ref='start_page',score=1,pinned=True)]
register_source('start','Start page',0.15,_brief_start,before='living')   # right after brief_me's own state source
