"""New errors after a deploy (hub 1.278.0, client aihub-1.99.0; docs/new-errors-after-a-deploy.md, client/aihubclient/app_errors.py): what the log of an app that
a computer deploys into Docker says since a revision and did not say before.

- Off until an owner switches it on for a project (app_error_watch). The computer asks for which projects it is on (app_errors_want), reads the containers' logs
  itself, cleans them there, and tells only what is new, or came again of what it told (app_errors_report): a key, the cleaned message, the places of the stack,
  how often and when. A computer whose agent.json says "app_errors": false says that it refuses.
- States: new; handed (a board task looks at it); fixed (a later revision has run for a day and nobody saw it there: fixed in the first one without it);
  ignored. One that was fixed, or whose task is done, and is seen in a revision that has the fix is new again: "back since revision N".
- One alert for a revision on a computer, with the count and never the words, and none when the release safeguards (hubstore/release_guard.py) spoke of that
  revision already; what they say names the errors (ae_note).
- A task is a person's press: app_errors_get gives a draft with the message as a quoted block (it may be written by strangers through the app), and the files
  changed between the revision that ran before and this one, those in the stack first. app_errors_task adds it as the board would and links it, once.
- The text is hostile until shown otherwise: secrets out here too (redact), control and turning characters out, one line, cut by code points, shown as text.
Rows are kept AE_KEEP days after they were last seen. New tables only; plain SQL."""
import json, re, secrets, time
from hubstore.access import _readable
from hubstore import board as _ae_board, git_work as _ae_git, planted as _ae_planted, task_templates as _ae_templates
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS
from hubstore.lookups import _label, _manifest, project
from hubstore.policy import Forbidden
from hubstore.redact import redact

AE_KEEP=90; AE_DAY=86400; AE_ROWS=500; AE_SHOWN=200; AE_TOLD=200   # days; seconds without it until it is fixed; rows of a project; of them shown; errors in one report
AE_MESSAGE=500; AE_STACK=5; AE_LINE=200; AE_FILES=30
AE_KEY=re.compile(r'[0-9a-f]{24}'); AE_SERVICE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,62}'); AE_KINDS=('stack','level','http')
AE_STATES=('new','handed','fixed','ignored'); AE_CLIENT=(1,99)
AE_SPOKE=('paused','rolling_back','rolled_back','kept_unhealthy')   # phases of a release run in which the safeguards said that something is wrong
_AE_ODD=re.compile(r'[\x00-\x1f\x7f-\x9f'+''.join(map(chr,(0x200b,0x200c,0x200e,0x200f,0x2028,0x2029,0xfeff)))+chr(0x202a)+'-'+chr(0x202e)+chr(0x2060)+'-'+chr(0x2069)+chr(0xd800)+'-'+chr(0xdfff)+']+')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS app_error_watch(project TEXT PRIMARY KEY,by_name TEXT NOT NULL,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS app_error_looks(project TEXT NOT NULL,device TEXT NOT NULL,n INTEGER NOT NULL,data TEXT NOT NULL,told INTEGER NOT NULL DEFAULT 0,at REAL NOT NULL,PRIMARY KEY(project,device));
 CREATE TABLE IF NOT EXISTS app_errors(id TEXT PRIMARY KEY,project TEXT NOT NULL,device TEXT NOT NULL,key TEXT NOT NULL,service TEXT NOT NULL,kind TEXT NOT NULL,message TEXT NOT NULL,stack TEXT NOT NULL,
  state TEXT NOT NULL,first_rev INTEGER NOT NULL,last_rev INTEGER NOT NULL,before_rev INTEGER NOT NULL DEFAULT 0,back_rev INTEGER NOT NULL DEFAULT 0,gone_rev INTEGER NOT NULL DEFAULT 0,
  count INTEGER NOT NULL,first REAL NOT NULL,last REAL NOT NULL,task TEXT NOT NULL DEFAULT '',UNIQUE(project,device,key));
 CREATE INDEX IF NOT EXISTS app_errors_task ON app_errors(task);
 ''')

def _ae_line(text,n): return _cut(' '.join(_AE_ODD.sub(' ',redact(_ae_planted._UNSEEN.sub('',text if isinstance(text,str) else ''))).split()),n-1)
def _ae_on(c,pid): return bool(c.execute('SELECT 1 FROM app_error_watch WHERE project=?',(pid,)).fetchone())
def _ae_home(c,pid,device):
 """Whether this computer deploys the project, and its key may read it."""
 mine=_readable(c,device)
 return (mine is None or pid in mine) and bool(c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone()) and bool(
  c.execute('SELECT 1 FROM deploy_targets WHERE project=? AND device=?',(pid,device)).fetchone() or c.execute('SELECT 1 FROM homes WHERE project=? AND device=?',(pid,device)).fetchone())

# ---- what a computer says -----------------------------------------------------------------------------------------------------------------------
def app_errors_want(device_id,projects: list,refuses: bool=False):
 """Device (client aihub-1.99.0): for which of these projects, that this computer deploys into Docker, somebody wants to hear of new errors in the app's log.
 refuses: agent.json there says "app_errors": false, so nothing will come; the project's page says so."""
 if not device_id or device_id=='web': raise Forbidden('app_errors_want is for a computer key')
 if not isinstance(projects,list) or any(not isinstance(p,str) for p in projects): raise ValueError('projects is a list of project ids')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); on=[p for p in dict.fromkeys(projects[:200]) if _ae_on(c,p) and _ae_home(c,p,device_id)]
  for p in on:
   had=c.execute('SELECT data FROM app_error_looks WHERE project=? AND device=?',(p,device_id)).fetchone(); d=json.loads(had['data']) if had else {}
   if bool(d.get('refuses'))!=(refuses is True):
    d=dict(refuses=True) if refuses is True else {}
    c.execute('INSERT INTO app_error_looks(project,device,n,data,at) VALUES(?,?,0,?,?) ON CONFLICT(project,device) DO UPDATE SET data=excluded.data,at=excluded.at',(p,device_id,json.dumps(d),now))
 return dict(on=on)
def _ae_number(v,most,least=0):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not least<=v<=most: raise ValueError('A number in the report is out of range')
 return v
def _ae_errors(rows,now,latest):
 out=[]
 if not isinstance(rows,list): raise ValueError('errors is a list')
 for e in rows[:AE_TOLD]:
  if not isinstance(e,dict) or not isinstance(e.get('key'),str) or not AE_KEY.fullmatch(e['key']) or not isinstance(e.get('service'),str) or not AE_SERVICE.fullmatch(e['service']) or not isinstance(e.get('stack'),list):
   raise ValueError('An error is {key, service, kind, message, stack, count, first, last, revision}')
  out.append(dict(key=e['key'],service=e['service'],kind=e['kind'] if e.get('kind') in AE_KINDS else 'level',message=_ae_line(e.get('message'),AE_MESSAGE) or 'An error without a message',stack=[_ae_line(x,AE_LINE) for x in e['stack'][:AE_STACK] if isinstance(x,str)],
   count=int(_ae_number(e.get('count'),10**9,1)),first=now-_ae_number(e.get('first'),10**9),last=now-_ae_number(e.get('last'),10**9),revision=min(latest,int(_ae_number(e.get('revision'),10**9)))))
 return out
def app_errors_report(device_id,project_id: str,data: dict):
 """Device (client aihub-1.99.0): one look at the app's log: {n (counts the looks: the same number twice is one that was sent again), revision (live here),
 before (the one before it, 0 when unknown), deployed (seconds ago), learning (seconds left in which everything counts as known), cut (the log was longer than one
 look takes), more (new errors beyond those told), containers, unread (containers whose log Docker cannot read), errors: [{key, service, kind, message, stack,
 count, first, last (seconds ago), revision}]}. Kept only while it is switched on for the project."""
 if not device_id or device_id=='web': raise Forbidden('app_errors_report is for a computer key')
 if not isinstance(data,dict) or not isinstance(project_id,str): raise ValueError('data is an object')
 now=time.time(); n=int(_ae_number(data.get('n'),10**12)); say=None
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _ae_home(c,project_id,device_id): raise Forbidden('This computer does not deploy that project')
  if not _ae_on(c,project_id): return dict(kept=False)
  latest=project(c,project_id)['revision']; rev=min(latest,int(_ae_number(data.get('revision'),10**9))); before=min(rev,int(_ae_number(data.get('before'),10**9))); errors=_ae_errors(data.get('errors'),now,latest)
  num=lambda k: int(_ae_number(data.get(k) or 0,10**9)); live=dict(revision=rev,before=before,deployed=now-num('deployed') if data.get('deployed') is not None else None,learning=now+num('learning') if num('learning') else 0,cut=data.get('cut') is True,more=num('more'),containers=num('containers'),unread=num('unread'))
  had=c.execute('SELECT n,told FROM app_error_looks WHERE project=? AND device=?',(project_id,device_id)).fetchone(); again=bool(had and n and had['n']==n)
  c.execute('INSERT INTO app_error_looks(project,device,n,data,at) VALUES(?,?,?,?,?) ON CONFLICT(project,device) DO UPDATE SET n=excluded.n,data=excluded.data,at=excluded.at',(project_id,device_id,n,json.dumps(live),now))
  if again:   # the answer to that look got lost; what the next one found beside it is still news
   errors=[e for e in errors if not c.execute('SELECT 1 FROM app_errors WHERE project=? AND device=? AND key=?',(project_id,device_id,e['key'])).fetchone()]
  if errors:
   fresh=[e['revision'] for e in errors if _ae_put(c,project_id,device_id,e,before if e['revision']==rev else 0,now)]
   say=_ae_alert(c,project_id,device_id,max(fresh),had['told'] if had else 0) if fresh else None
  _ae_settle(c,project_id,now); _ae_most(c,project_id)
 if say: say()
 return dict(kept=True)
def _ae_put(c,pid,device,e,before,now):
 """Write one error down. True when it is new, or back."""
 r=c.execute('SELECT * FROM app_errors WHERE project=? AND device=? AND key=?',(pid,device,e['key'])).fetchone()
 if not r:
  c.execute("INSERT INTO app_errors(id,project,device,key,service,kind,message,stack,state,first_rev,last_rev,before_rev,count,first,last) VALUES(?,?,?,?,?,?,?,?,'new',?,?,?,?,?,?)",
   ('ae_'+secrets.token_hex(8),pid,device,e['key'],e['service'],e['kind'],e['message'],json.dumps(e['stack']),e['revision'],e['revision'],before,e['count'],e['first'],e['last'])); return True
 back=r['state']=='fixed'
 if r['state']=='handed':
  t=c.execute('SELECT * FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
  if t and t['status']=='done':
   from hubstore.again import _ag_saved
   saved=_ag_saved(c,t); back=bool(saved and e['revision']>=saved)   # the revision it was seen in has the fix
 c.execute('UPDATE app_errors SET message=?,stack=?,count=count+?,last=CASE WHEN last<? THEN ? ELSE last END,last_rev=CASE WHEN last_rev<? THEN ? ELSE last_rev END,gone_rev=0 WHERE id=?',(e['message'],json.dumps(e['stack']),e['count'],e['last'],e['last'],e['revision'],e['revision'],r['id']))
 if back: c.execute("UPDATE app_errors SET state='new',back_rev=?,before_rev=?,task='' WHERE id=?",(e['revision'],before,r['id']))
 return back
def _ae_settle(c,pid,now):
 """What a later revision no longer says is fixed after a day; a task that was cancelled or deleted looks at nothing any more."""
 for r in c.execute("SELECT a.id,a.state,a.last_rev,a.gone_rev,a.task,a.device,t.status FROM app_errors a LEFT JOIN board_tasks t ON t.id=a.task WHERE a.project=? AND a.state IN ('new','handed')",(pid,)).fetchall():
  if r['state']=='handed' and r['status'] in (None,'cancelled'): c.execute("UPDATE app_errors SET state='new',task='' WHERE id=?",(r['id'],))
  l=c.execute('SELECT data,at FROM app_error_looks WHERE project=? AND device=?',(pid,r['device'])).fetchone(); d=json.loads(l['data']) if l else {}
  if not d.get('revision') or d['revision']<=r['last_rev'] or d.get('deployed') is None or (d.get('containers') or 0)<=(d.get('unread') or 0): continue   # no log was read there: nothing is known
  gone=r['gone_rev'] or d['revision']
  if not r['gone_rev']: c.execute('UPDATE app_errors SET gone_rev=? WHERE id=?',(gone,r['id']))
  if l['at']-d['deployed']>=AE_DAY: c.execute("UPDATE app_errors SET state='fixed' WHERE id=?",(r['id'],))
def _ae_most(c,pid):
 n=c.execute('SELECT count(*) FROM app_errors WHERE project=?',(pid,)).fetchone()[0]
 if n>AE_ROWS: c.execute("DELETE FROM app_errors WHERE id IN (SELECT id FROM app_errors WHERE project=? AND state<>'handed' ORDER BY CASE state WHEN 'fixed' THEN 0 WHEN 'ignored' THEN 1 ELSE 2 END,last LIMIT ?)",(pid,n-AE_ROWS))

# ---- beside the release safeguards ------------------------------------------------------------------------------------------------------------------
def _ae_count(c,pid,rev,device=''): return c.execute("SELECT count(*) FROM app_errors WHERE project=? AND state IN ('new','handed') AND (first_rev=? OR back_rev=?) AND (?='' OR device=?)",(pid,rev,rev,device,device)).fetchone()[0]
def ae_count(c,pid,rev):
 """How many new errors the log has since this revision; 0 where nobody asked. Never raises (a hub in the middle of its start)."""
 try: return _ae_count(c,pid,rev)
 except Exception: return 0
def ae_note(c,pid,rev):
 """For what the safeguards say of a revision: that its log has new errors too, so nobody hears of one fault as if it were two."""
 n=ae_count(c,pid,rev); return f". The app's log has {n} new error{'' if n==1 else 's'} since then (the project's Tools, New errors)" if n else ''
def _ae_alert(c,pid,device,rev,told):
 """The one alert for a revision here, or None."""
 if rev<=told: return None
 c.execute('UPDATE app_error_looks SET told=? WHERE project=? AND device=?',(rev,pid,device))
 r=c.execute('SELECT phase FROM release_runs WHERE project=? AND revision=?',(pid,rev)).fetchone()
 if r and r['phase'] in AE_SPOKE: return None
 n=_ae_count(c,pid,rev,device); name=c.execute('SELECT name FROM projects WHERE id=?',(pid,)).fetchone()['name']; where=_label(c,device)
 if not n: return None
 def say():
  from hubstore.notify_send import notify_event
  from hubstore.places import place_project
  notify_event('deploys',_cut(f"{n} new error{'' if n==1 else 's'} since revision {rev}: {name}",120),f"The log of {name} on {where} has {'an error' if n==1 else 'errors'} that it did not have before revision {rev}. See the project's Tools, New errors.",also=('alerts',),open=place_project(pid))
 return say

# ---- what a person sees -------------------------------------------------------------------------------------------------------------------------
def _ae_row(c,id):
 r=c.execute('SELECT * FROM app_errors WHERE id=?',(id if isinstance(id,str) else '',)).fetchone()
 if not r: raise ValueError('That error is not in the list any more')
 return r
def _ae_view(c,r):
 t=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(r['task'],)).fetchone() if r['task'] else None
 return dict(id=r['id'],device=r['device'],computer=_label(c,r['device']),service=r['service'],kind=r['kind'],message=r['message'],stack=json.loads(r['stack']),state=r['state'],since=r['back_rev'] or r['first_rev'],back=bool(r['back_rev']),
  revision=r['last_rev'],fixed=r['gone_rev'] if r['state']=='fixed' else 0,count=r['count'],first=r['first'],last=r['last'],task=dict(t) if t else None)
def app_errors_list(project_id: str):
 """Admin (portal), owners: the errors in the app's log since a deploy that were not there before, newest first, each with its state (new, handed to an agent,
 fixed, ignored), and how the computers that deploy the project stand: the revision they run, when they looked, whether they still learn what is usual."""
 from hubstore.prompt_handoffs import _client_version
 now=time.time()
 with connect() as c:
  project(c,project_id); c.execute('BEGIN IMMEDIATE'); _ae_settle(c,project_id,now); on=_ae_on(c,project_id); computers=[]
  for h in c.execute('SELECT DISTINCT d.device,t.info,t.last_seen FROM deploy_targets d JOIN tokens t ON t.id=d.device WHERE d.project=?',(project_id,)).fetchall():
   l=c.execute('SELECT data,at FROM app_error_looks WHERE project=? AND device=?',(project_id,h['device'])).fetchone(); d=json.loads(l['data']) if l else {}
   try: v=_client_version(str(json.loads(h['info'] or '{}').get('client') or ''))
   except (ValueError,AttributeError): v=None
   run=c.execute('SELECT phase FROM release_runs WHERE project=? AND revision=?',(project_id,d.get('revision') or 0)).fetchone()
   computers.append(dict(device=h['device'],name=_label(c,h['device']),looked=l['at'] if l and d.get('revision') is not None else None,refuses=bool(d.get('refuses')),old=v is None or v<AE_CLIENT,**{k:d.get(k) for k in ('revision','before','deployed','learning','cut','more','containers','unread')},release=run['phase'] if run and run['phase'] in AE_SPOKE else ''))
  rows=c.execute("SELECT * FROM app_errors WHERE project=? ORDER BY CASE state WHEN 'new' THEN 0 WHEN 'handed' THEN 1 WHEN 'fixed' THEN 2 ELSE 3 END,last DESC,id LIMIT ?",(project_id,AE_SHOWN)).fetchall()
  total=c.execute('SELECT count(*) FROM app_errors WHERE project=?',(project_id,)).fetchone()[0]
  return dict(now=now,on=on,docker=bool(computers),computers=sorted(computers,key=lambda x:(x['name'].casefold(),x['device'])),errors=[_ae_view(c,r) for r in rows],left_out=max(0,total-len(rows)))
def _ae_files(c,r):
 """(the files changed between the revision that ran before and the one this error came with, those in its stack first, how many; the two revisions)."""
 since=r['back_rev'] or r['first_rev']; before=r['before_rev'] or since-1
 try: old,new=_manifest(c,r['project'],before) if before>0 else {},_manifest(c,r['project'],since)
 except (ValueError,KeyError,TypeError,IndexError): old=new=None
 if old is None or new is None: return None,0,before,since
 names=sorted(n for n in {*old,*new} if old.get(n)!=new.get(n)); stack=json.loads(r['stack'])
 at=lambda n: next((i for i,s in enumerate(stack) if re.search(r'(?<![\w.-])'+re.escape(n.rsplit('/',1)[-1])+r'(?![\w-])',s)),99)
 names.sort(key=lambda n:(at(n),n)); return [dict(path=n,in_stack=at(n)<99) for n in names[:AE_FILES]],len(names),before,since
def _ae_draft(c,r):
 files,total,before,since=_ae_files(c,r); name=lambda f: _ae_line(f['path'],160)+(' (in the stack)' if f['in_stack'] else ''); when=lambda t: time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(t))
 text='\n'.join([r['message'],*json.loads(r['stack'])])
 lines=[f"Since revision {since} went live, the app's log has an error that was not there "+('for a while: it is back.' if r['back_rev'] else 'before.')+' Find the cause and fix it there, not the place that reports it.',
  f"Service {r['service']} on {_ae_line(_label(c,r['device']),80)}, {r['count']} time{'' if r['count']==1 else 's'}, first {when(r['first'])}, last {when(r['last'])}.",
  (f"Changed between revision {before} and {since}, one of these likely caused it:\n"+'\n'.join('- '+name(f) for f in files)+(f'\n- and {total-len(files)} more' if total>len(files) else '') if files else f'No file changed between revision {before} and {since}.') if files is not None else f'The files of revision {before} are no longer kept, so what changed is not known.',
  'Values in the message are taken out: <n> a number, <id>, <ip>, <email>, <time>, <token>. Say in your answer what the cause was. If a test can show it, add one that fails without the fix.',_ae_git._marked(c,[('the log',text)])]
 return dict(title=_cut(f'New error since revision {since}: '+_ae_line(r['message'],120),_ae_board.TITLE_MAX-1),detail=_ae_git._whole(lines,(lambda n: _ae_git._quote("The error in the app's log, which strangers may have written",_cut(text,n)),2000)),project=r['project'])
def app_errors_get(id: str):
 """Admin (portal), owners: one error of the app's log with the files that changed when it came, and the words for a board task about it (draft)."""
 with connect() as c:
  r=_ae_row(c,id); files,total,before,since=_ae_files(c,r); return dict(_ae_view(c,r),project=r['project'],before=before,files=files or [],files_total=total,files_known=files is not None,draft=_ae_draft(c,r))

# ---- what a person does -------------------------------------------------------------------------------------------------------------------------
class _AeTaken(Exception): pass
def app_errors_task(id: str,title: str,detail: str='',add: dict | None=None,_actor=None):
 """Admin (portal), owners: put a task on the board about an error of the app's log, with the title and detail you give (app_errors_get's draft, changed as you
 like). add: what board_task_add also takes. When a task looks at it already, that one is answered with already true and nothing is added."""
 add=add or {}
 if not isinstance(add,dict) or any(k not in _ae_templates.TT_ADD for k in add): raise ValueError('add takes '+', '.join(_ae_templates.TT_ADD))
 with connect() as c: r=_ae_row(c,id)
 def link(c,task,now):
  q=_ae_row(c,id)
  if q['state']=='handed' and c.execute("SELECT 1 FROM board_tasks WHERE id=? AND status NOT IN ('done','cancelled')",(q['task'],)).fetchone(): raise _AeTaken(q['task'])
  c.execute("UPDATE app_errors SET state='handed',task=? WHERE id=?",(task,id)); _ae_board._event(c,task,"For an error in the app's log since a deploy (the project's Tools, New errors)",now)
 try: t=_ae_board.board_add('web',title,detail,add.get('project_id',r['project']),'small',add.get('priority',2),_files=add.get('files') or (),_owner=(_actor or {}).get('user') or '',_also=link,**{k:v for k,v in add.items() if k not in ('project_id','priority','files')})
 except _AeTaken as e:
  with connect() as c: return dict(_ae_board._view(c,_ae_board._row(c,str(e)),True),already=True)
 return dict(t,already=False)
def app_errors_set(id: str,state: str):
 """Admin (portal), owners: ignored: leave an error out of the counts, also when it comes again; new: put it back."""
 if state not in ('ignored','new'): raise ValueError('state is ignored or new')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_ae_row(c,id)
  if r['state']=='handed': raise ValueError('A board task is looking at it, so it stays in the list')
  c.execute('UPDATE app_errors SET state=? WHERE id=?',(state,id)); return _ae_view(c,_ae_row(c,id))
def app_errors_watch(project_id: str,on: bool,_actor=None):
 """Admin (portal), owners: whether the computers that deploy this project look for new errors in the app's log. On: lines that look like errors are cleaned on
 the computer and sent to the hub. Off: no computer reads the log any more; the list stays until its time is over."""
 from hubstore.admins import admin_name
 with connect() as c:
  project(c,project_id); c.execute('BEGIN IMMEDIATE')
  if on is True: c.execute('INSERT INTO app_error_watch(project,by_name,at) VALUES(?,?,?) ON CONFLICT(project) DO NOTHING',(project_id,str(admin_name(_actor) if _actor else '')[:120],time.time()))
  else: c.execute('DELETE FROM app_error_watch WHERE project=?',(project_id,)); c.execute('DELETE FROM app_error_looks WHERE project=?',(project_id,))
 return dict(project=project_id,on=on is True)

# ---- tidying ------------------------------------------------------------------------------------------------------------------------------------
def ae_tidy(c,now):
 """Hourly (hubstore/data_rules.py data_rules_tick)."""
 c.execute(f"DELETE FROM app_errors WHERE last<? AND state<>'handed' AND project NOT IN {HELD_PROJECTS}",(now-AE_KEEP*86400,))
 c.execute(f"DELETE FROM app_errors WHERE last<? AND project NOT IN {HELD_PROJECTS} AND task NOT IN (SELECT id FROM board_tasks WHERE status NOT IN ('done','cancelled'))",(now-AE_KEEP*86400,))
 for t in ('app_error_watch','app_error_looks','app_errors'): c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT id FROM projects)')
 for t in ('app_error_looks','app_errors'): c.execute(f'DELETE FROM {t} WHERE device NOT IN (SELECT id FROM tokens)')
def ae_forget_key(c,key):
 for t in ('app_error_looks','app_errors'): c.execute(f'DELETE FROM {t} WHERE device=?',(key,))
