"""The app tester (hub 1.322.0, client aihub-1.101.0; hubweb/tester_ops.py, static/js/app-tester.js, client/aihubclient/app_tester.py, docs/app-tester.md): an
agent uses a project's app the way a person would and puts what breaks on that project's board.

- Off until an owner switches it on for a project (at_settings). Then it runs when somebody presses Try it now, and on a schedule where one is set.
- One run (at_runs): the hub brings the project up as a private preview of its own on a computer that allows Docker deploys (hubstore/previews.py, candidate
  tst:<revision>: a copy with no secrets, its own data and only the computer's own address), sends that computer one task (app_test) and takes the preview down when it
  is done. The model that decides what to press has no tools: it is run on that computer as a text run is (hubstore/text_runs.py, whose rules on which
  project's text may go to which model hold here too).
- What it costs: the computer says after every step what the model used (app_test_step), the hub prices it and answers whether it goes on. It stops at the run's
  dollars, at AT_TOKENS tokens of a model without a price, on Stop, when every agent is stopped, and when time is up. A number of runs in seven days bounds the rest.
- What it finds (at_finds) becomes a board task each, paused: no agent starts on it until a person resumes it, unless the owner said that agents may start at once. A
  picture goes with it. The same fault is one task: told apart by a key (what the browser itself showed) or by its words (_same). One whose task was cancelled or
  removed, or that somebody marked as no fault, is never put there again; one that was fixed and comes back is a new task that says so.
- What the app shows may hold words of strangers: they stand in the task as a quoted block marked as data, with the hub's mark where they look like a planted instruction.

Kept AT_KEEP days, or until the project goes. New tables only; plain SQL (SQLite and PostgreSQL)."""
import json, logging, re, secrets, sqlite3, time
from hubstore import board as _bd, git_work as _gw, previews as _pv, text_runs as _tr
from hubstore.automation_control import _why as _control_why
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS
from hubstore.lookups import _label, _manifest, _multi_user, project
from hubstore.maint_tests import _iso, _occurrences
from hubstore.policy import Forbidden
from hubstore.redact import redact
from hubstore.routines import TZ_RE, _canon, _parse, _when, _zone
from hubstore.usage_cost import _money, _norm_model, _price_for, _prices

_LOG=logging.getLogger('aihub.app_tester')
AT_CLIENT=(1,101); AT_CLIENT_WORDS='aihub-1.101.0'
AT_KEEP=180                # days a run and a fault are kept
AT_USD=(0.05,50.0,1.0)     # dollars of one run: least, most, as installed
AT_STEPS=(10,150,40); AT_MINUTES=(5,90,30); AT_WEEK=(1,50,7)
AT_TOKENS=600_000          # of a model without a price in one run, for each dollar of its limit
AT_FILE_RUN=10             # tasks one run puts on the board; the rest stays in the list
AT_FILE_OPEN=30            # its open tasks in a project
AT_READY=45*60             # until the preview has to run
AT_CLAIM=20*60             # until the computer has to take the task
AT_SILENT=12*60            # without a word from it (one answer of the model may take three minutes)
AT_LATE=6*3600             # a time the hub missed still runs this much later
AT_EVERY_MIN=360           # minutes: the shortest schedule
AT_LIVE=('preparing','sent','trying'); AT_ENDED=('done','stopped','failed')
AT_WEIGHTS={'blocks':1,'wrong':2,'rough':3}
AT_WEIGHT_WORDS={'blocks':'It cannot be done at all','wrong':'It does the wrong thing','rough':'It works but is rough'}
AT_KINDS=('tried','hang','script','call','missing','crash','sideways','picture','odd-word','no-label','no-name')
AT_AGENTS=('claude','codex')   # besides models of a person's own: these say what every answer took
AT_ROWS=500
AT_WORDS=dict(preparing='Starting the copy of the app',sent='Waiting for the computer',trying='Trying the app',done='Done',stopped='Stopped',failed='It did not work')
_AT_ODD=re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f'+''.join(map(chr,(0x200b,0x200c,0x200e,0x200f,0x2028,0x2029,0xfeff)))+chr(0x202a)+'-'+chr(0x202e)+chr(0x2060)+'-'+chr(0x2069)+chr(0xd800)+'-'+chr(0xdfff)+']')
_AT_DULL=frozenset('the a an is are does do not no of on in to and or it its with when after for at be was that this page app button field form press pressing pressed click clicking clicked happen happens work works doe will can cannot could'.split())

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS at_settings(project TEXT PRIMARY KEY,state TEXT NOT NULL,data TEXT NOT NULL,last_planned REAL,said TEXT NOT NULL DEFAULT '',by_name TEXT NOT NULL DEFAULT '',at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS at_runs(id TEXT PRIMARY KEY,project TEXT NOT NULL,how TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',data TEXT NOT NULL,
  preview TEXT NOT NULL DEFAULT '',device TEXT NOT NULL DEFAULT '',task TEXT NOT NULL DEFAULT '',stop INTEGER NOT NULL DEFAULT 0,steps INTEGER NOT NULL DEFAULT 0,tokens INTEGER NOT NULL DEFAULT 0,
  bare INTEGER NOT NULL DEFAULT 0,usd REAL NOT NULL DEFAULT 0,diary TEXT NOT NULL DEFAULT '[]',result TEXT NOT NULL DEFAULT '{}',by_name TEXT NOT NULL DEFAULT '',created REAL NOT NULL,started REAL,seen REAL,finished REAL);
 CREATE INDEX IF NOT EXISTS at_runs_project ON at_runs(project,created);
 CREATE TABLE IF NOT EXISTS at_finds(id TEXT PRIMARY KEY,project TEXT NOT NULL,run TEXT NOT NULL,kind TEXT NOT NULL,mark TEXT NOT NULL,title TEXT NOT NULL,route TEXT NOT NULL DEFAULT '',data TEXT NOT NULL,
  state TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',times INTEGER NOT NULL DEFAULT 1,first_rev INTEGER NOT NULL,last_rev INTEGER NOT NULL,last_run TEXT NOT NULL,first REAL NOT NULL,last REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS at_finds_project ON at_finds(project,last);
 ''')

def _at_line(text,n): return _cut(' '.join(_AT_ODD.sub(' ',redact(text if isinstance(text,str) else '')).split()),n-1)
def _at_text(text,n): return _cut('\n'.join(l.rstrip() for l in _AT_ODD.sub('',redact(text if isinstance(text,str) else '').replace('\r\n','\n')).split('\n')).strip(),n-1)

# ---- what an owner sets -------------------------------------------------------------------------------------------------------------------------------
def _at_default(): return dict(writer={},what='',start='/',service='',usd=AT_USD[2],steps=AT_STEPS[2],minutes=AT_MINUTES[2],week=AT_WEEK[2],schedule='',tz='',utc_offset=None,changed=True,outside='',go=False,keys=False)
def _at_number(name,v,low,high,whole=True):
 if isinstance(v,bool) or not isinstance(v,(int,) if whole else (int,float)) or not low<=v<=high: raise ValueError(f'{name} is {low:g} to {high:g}')
 return v
def _at_clean(given,old):
 """Settings as stored, from what the owner sent on top of what was there."""
 if not isinstance(given,dict) or set(given)-set(_at_default()): raise ValueError('settings takes '+', '.join(_at_default()))
 g=dict(old,**given)
 w=g['writer']
 if not isinstance(w,dict) or any(not isinstance(w.get(k,''),str) or len(w.get(k,''))>200 for k in ('computer','agent','model')): raise ValueError('writer is {computer, agent, model}')
 g['writer']={k:w.get(k,'') for k in ('computer','agent','model')} if w.get('computer') else {}
 if not isinstance(g['what'],str) or len(g['what'])>1500: raise ValueError('What to look at: up to 1500 characters')
 g['what']=_at_text(g['what'],1501)
 s=g['start'].strip() if isinstance(g['start'],str) else None
 if s is None or len(s)>300 or (s and (not s.startswith('/') or s.startswith('//') or '\\' in s or not s.isprintable())): raise ValueError('The first page is an address within the app, such as / or /login')
 g['start']=s or '/'
 if not isinstance(g['service'],str) or not re.fullmatch(r'[A-Za-z0-9_.-]{0,63}',g['service']): raise ValueError('service is the name of a service of the compose file')
 g['usd']=round(float(_at_number('The limit in dollars',g['usd'],*AT_USD[:2],whole=False)),2)
 for k,name,(low,high,_) in (('steps','Steps',AT_STEPS),('minutes','Minutes',AT_MINUTES),('week','Runs in seven days',AT_WEEK)): _at_number(name,g[k],low,high)
 sites=[x.lower().rstrip('.') for x in re.split(r'[\s,;]+',g['outside'])if x] if isinstance(g['outside'],str) else [None]
 if len(sites)>20 or any(not x or len(x)>200 or not re.fullmatch(r'(?:[a-z0-9_-]+\.)+[a-z][a-z0-9-]*',x) for x in sites): raise ValueError('Other sites: up to 20 names such as cdn.jsdelivr.net, without https:// and without a path')
 g['outside']=' '.join(dict.fromkeys(sites))
 for k in ('changed','go','keys'):
  if type(g[k]) is not bool: raise ValueError(f'{k} is true or false')
 if not isinstance(g['schedule'],str): raise ValueError('schedule is text, such as "daily 03:00"')
 if g['schedule'].strip():
  p=_parse(g['schedule'])
  if p[0]=='every' and p[1]<AT_EVERY_MIN: raise ValueError(f'It runs at most every {AT_EVERY_MIN//60} hours')
  g['schedule']=_canon(p) if p[0] else ''
 else: g['schedule']=''
 if not isinstance(g['tz'],str) or (g['tz'] and not TZ_RE.fullmatch(g['tz'])): raise ValueError('tz is a time zone name such as Europe/Berlin or America/New_York')
 off=g['utc_offset']
 if off is not None and (isinstance(off,bool) or not isinstance(off,int) or not -14*60<=off<=14*60): raise ValueError('utc_offset is minutes east of UTC')
 return g
def _at_row(c,pid):
 """(state: on, off or '' when nobody ever switched it on; its settings; the row)."""
 r=c.execute('SELECT * FROM at_settings WHERE project=?',(pid,)).fetchone()
 return (r['state'],dict(_at_default(),**json.loads(r['data'])),r) if r else ('',_at_default(),None)

# ---- which computer and model can do it ---------------------------------------------------------------------------------------------------------------------
def _at_boxes(c,now):
 """{computer: its key that runs previews} of those that allow Docker deploys now."""
 from hubstore.deploy_targets import _computer, _report
 out={}
 for r in c.execute('SELECT device FROM deploy_found ORDER BY observed DESC').fetchall():
  rep=_report(c,r['device'],now)
  if rep and rep.get('allowed') and not rep['stale'] and not rep.get('hidden'):
   x=_computer(c,r['device'])
   if x: out.setdefault(x['computer'] or x['key'],r['device'])
 return out
def _at_client(c,device):
 from hubstore.formats import _info
 from hubstore.prompt_handoffs import _client_version
 r=c.execute('SELECT info FROM tokens WHERE id=?',(device,)).fetchone()
 return (_client_version(str(_info(r['info']).get('client') or '')) if r else None) or (0,0)
def _at_choices(c,pid,now):
 """[{computer, agent, model, label, local, priced, device, why}] of what could try this project now; why: what stands in the way of that one."""
 prices=_prices(c); boxes=_at_boxes(c,now); out=[]
 for w in _tr._writers(c,'','web',now):
  if w['computer'] not in boxes or w['agent']=='opencode' or not w['local'] and w['agent'] not in AT_AGENTS: continue   # OpenCode does not say what an answer took
  old=_at_client(c,boxes[w['computer']])<AT_CLIENT
  out.append(dict({k:w[k] for k in ('computer','name','agent','model','local','label')},device=boxes[w['computer']],priced=w['local'] or w['agent']=='claude' and not w['model'] or bool(_price_for(prices,w['model'],{})),
   why=f"{w['name']} needs client {AT_CLIENT_WORDS}: press Update all computers in Computers" if old else _tr._barred(c,'','web',dict(w,device=None),[pid],now)))
 return out
def _at_stands(c,pid,now,man=None,choices=None):
 """What keeps this project from being tried at all, in words, or ''."""
 p=project(c,pid)
 if c.execute('SELECT 1 FROM board_previews WHERE preview=?',(pid,)).fetchone(): return 'This project is itself a preview'
 if not p['revision']: return 'The project has no files yet'
 if not any(f in (man if man is not None else _manifest(c,pid,p['revision'])) for f in _pv.PV_COMPOSE): return 'The project has no Docker compose file, so no computer knows how to start it. Add one, such as compose.yaml, that publishes the port of its page'
 if not _at_boxes(c,now): return 'No computer may run a copy of the app yet. On a computer with Docker, run: python aihub.py deploys docker on. Then press Rescan in Settings, Deploy targets'
 if not (choices if choices is not None else _at_choices(c,pid,now)): return 'A computer that runs copies of apps is there, but no model on it can do this now. It needs Claude Code, Codex or a model of your own (Ollama, vLLM), signed in, with the AI Hub receiver running'
 return ''
def _at_key(c,pid,man):
 """Where the project's own files hold what looks like a real key ('path line n'), or ''. The copy has no secret of the project's, but it has its files: with a key in them
 it could send or pay for real."""
 from hubstore.redact import KNOWN_FORMATS
 from hubstore.secret_checks import SC_SAVE_MAX, _blob_text, _skipped, _values, find
 kinds={k for k,*_ in KNOWN_FORMATS}-{'private key'}; skip=_values(c)['skip_paths']; budget=[SC_SAVE_MAX]
 for path in sorted(man,key=lambda p:(p.count('/'),p)):
  if _skipped(path,skip) or path.endswith(('.md','.rst','.lock')) or re.search(r'(^|/)(tests?|docs?|examples?)/',path): continue
  hit=next((x for x in find(_blob_text(c,man[path],budget),prose=False,guesses=False) if x[0] in kinds),None)
  if hit: return f'{path} line {hit[1]} ({hit[0]})'
 return ''
def _at_pick(c,pid,s,now):
 """The choice that was made, or the first that can do it when none was. ValueError says why there is none."""
 rows=_at_choices(c,pid,now); why=_at_stands(c,pid,now,choices=rows)
 if why: raise ValueError(why)
 w=s['writer']
 if not w:
  got=next((r for r in rows if not r['why'] and not r['local']),None) or next((r for r in rows if not r['why']),None)
  if not got: raise ValueError(rows[0]['why'])
  return got
 got=next((r for r in rows if all(r[k]==w[k] for k in ('computer','agent','model'))),None)
 if not got: raise ValueError('The model you chose is not there now: its computer is off, or it no longer has that model. Choose another one')
 if got['why']: raise ValueError(got['why'])
 return got

# ---- a run ----------------------------------------------------------------------------------------------------------------------------------------------
def _at_live(c,pid): return c.execute("SELECT * FROM at_runs WHERE project=? AND state IN ('preparing','sent','trying') ORDER BY created DESC LIMIT 1",(pid,)).fetchone()
def _at_week(c,pid,now): return c.execute("SELECT count(*) FROM at_runs WHERE project=? AND created>? AND started IS NOT NULL",(pid,now-7*86400)).fetchone()[0]
def _at_start(pid,how,by,now=None):
 """Begin one run. ValueError says why not."""
 from hubstore.guardrails import stopped_now
 now=now or time.time()
 if stopped_now(): raise ValueError('Every agent is stopped (Settings, Security): nothing starts now')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); state,s,_=_at_row(c,pid)
  if state!='on': raise ValueError('Turn the app tester on for this project first')
  if _at_live(c,pid): raise ValueError('It is trying this app already')
  if _at_week(c,pid,now)>=s['week']: raise ValueError(f"It ran {s['week']} time{'' if s['week']==1 else 's'} in the last seven days, the most you allow. Raise that number to run it again now")
  w=_at_pick(c,pid,s,now); rev=project(c,pid)['revision']; name=project(c,pid)['name']; files=dict(_manifest(c,pid,rev)); key='' if s['keys'] else _at_key(c,pid,files)
  if key: raise ValueError(f'{key} looks like a real key, and the copy would have it, so it could send or pay for real. Take it out of the files, or allow it in Settings')
  id='at_'+secrets.token_hex(8)
  data=dict(s,writer={k:w[k] for k in ('computer','agent','model')},label=w['label'],priced=w['priced'],local=w['local'])
  c.execute("INSERT INTO at_runs(id,project,how,revision,state,data,device,by_name,created) VALUES(?,?,?,?,'preparing',?,?,?,?)",(id,pid,how,rev,json.dumps(data),w['device'],str(by)[:120],now))
 try: pv=_pv._bring_up(pid,'',f'tst:{rev}',files,w['device'],-(-(s['minutes']+int((AT_READY+AT_CLAIM)/60))//60)+1,by or 'the app tester',f'App tester: {name}, revision {rev}',f'revision {rev} for the app tester',f'{pid} at revision {rev}, for the app tester')
 except Exception as e:
  with connect() as c: _at_finish(c,id,'failed','The copy of the app could not be set up: '+str(e),time.time())
  raise
 with connect() as c: c.execute('UPDATE at_runs SET preview=? WHERE id=?',(pv['id'],id)); over=c.execute('SELECT state FROM at_runs WHERE id=?',(id,)).fetchone()[0] not in AT_LIVE
 if over: _pv._stop(pv['id'],'The app tester was stopped')   # while the copy was being set up
 return id
def _at_finish(c,id,state,detail,now,result=None):
 """In the caller's transaction. True when it was still going."""
 r=c.execute("SELECT * FROM at_runs WHERE id=? AND state IN ('preparing','sent','trying')",(id,)).fetchone()
 if not r: return False
 c.execute('UPDATE at_runs SET state=?,detail=?,finished=?,result=? WHERE id=?',(state,_at_line(detail,600),now,json.dumps(result) if result else r['result'],id))
 if r['task']: c.execute("UPDATE tasks SET status='skipped',finished=?,result=? WHERE id=? AND status IN ('pending','held')",(now,'The app tester ended this run',r['task']))
 return True
def _at_down(preview):
 if preview: _pv._stop(preview,'The app tester is done')
def _at_over(id,state,detail,result=None):
 """End a run and take its copy of the app down. One alert when it put something new on the board."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _at_finish(c,id,state,detail,now,result): return False
  r=c.execute('SELECT * FROM at_runs WHERE id=?',(id,)).fetchone(); n=c.execute("SELECT count(*) FROM at_finds WHERE run=? AND state='open'",(id,)).fetchone()[0]; name=project(c,r['project'])['name'] if c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone() else ''
 _at_down(r['preview'])
 if n and name:
  from hubstore.notify_send import notify_event
  from hubstore.places import place_project
  try: notify_event('board',_cut(f"{n} new fault{'' if n==1 else 's'} found in {name}",120),f"The app tester used revision {r['revision']} of {name} and put {n} new task{'' if n==1 else 's'} on the board"+('.' if json.loads(r['data']).get('go') else '. They are paused until you resume them.'),also=('alerts',),open=place_project(r['project']))
  except Exception: pass   # the tasks are there all the same
 return True

def app_tester_run(project_id: str,_actor=None):
 """Admin (portal), owners: try the project's app once now, at its newest revision. Uses the model you chose, up to the limits you set."""
 from hubstore.admins import admin_name
 with connect() as c: project(c,project_id)
 _at_start(project_id,'now',str(admin_name(_actor) if _actor else ''))
 return app_tester_get(project_id)
def app_tester_stop(id: str):
 """Admin (portal), owners: stop a run. What it found until then stays."""
 with connect() as c:
  r=c.execute('SELECT * FROM at_runs WHERE id=?',(id if isinstance(id,str) else '',)).fetchone()
  if not r: raise ValueError('No such run')
  if r['state'] in AT_LIVE: c.execute('UPDATE at_runs SET stop=1 WHERE id=?',(id,))
 if r['state'] in ('preparing','sent'): _at_over(id,'stopped','Stopped by you')
 return app_tester_get(r['project'])

# ---- what the computer says ------------------------------------------------------------------------------------------------------------------------------
def _at_mine(c,device_id,run):
 """The run this computer is on. Forbidden for every other key."""
 if not device_id or device_id=='web': raise Forbidden('That is for the computer that tries the app')
 r=c.execute('SELECT * FROM at_runs WHERE id=?',(run if isinstance(run,str) else '',)).fetchone()
 if not r or r['device']!=device_id or not r['task']: raise Forbidden('That run is not for this computer')
 return r
def app_test_begin(device_id,run: str):
 """Device (client aihub-1.101.0): what this computer needs for the run its app_test task names: the model that thinks, the limits, what to look at, and the faults that are known."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_at_mine(c,device_id,run)
  if r['state'] not in ('sent','trying') or r['stop']: raise ValueError('That run is over')
  if r['steps']: again=True   # its client started anew in the middle: it would do, and spend, everything once more
  else: again=False
  if again: _at_finish(c,r['id'],'done','Its client was started again in the middle, so the run ended there',now)
 if again: _at_down(r['preview']); raise ValueError('That run is over')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); d=json.loads(r['data']); w=dict(d['writer'],local=d['local'])
  why=_tr._barred(c,'','web',w,[r['project']],now)   # a rule that changed since it was sent
  if why: raise ValueError(why)
  c.execute("UPDATE at_runs SET state='trying',started=coalesce(started,?),seen=? WHERE id=?",(now,now,r['id'])); p=project(c,r['project'])
  _at_settle(c,r['project'],now)
  known=[dict(id=x['id'],title=x['title'],route=x['route']) for x in c.execute("SELECT id,title,route FROM at_finds WHERE project=? AND state IN ('open','listed','no_fault') ORDER BY CASE state WHEN 'no_fault' THEN 1 ELSE 0 END,last DESC LIMIT 60",(r['project'],)).fetchall()]
  out=dict(run=r['id'],name=p['name'],about=_at_line(p['description'] or '',400),readme=_at_readme(c,r['project'],r['revision']),writer=d['writer'],known=known,**{k:d[k] for k in ('what','start','service','steps','minutes','outside')})
  if d['local']:
   from hubstore.setup_models import limits_for_device
   out['limits']=limits_for_device(c,device_id)
 return out
def _at_readme(c,pid,rev):
 from hubstore.live_checks import _text_of
 man=_manifest(c,pid,rev); name=next((n for n in man if n.lower() in ('readme.md','readme.txt','readme')),'')
 try: return _at_text(_text_of(c,man[name],[1<<20]) or '',1801) if name else ''
 except Exception: return ''
_AT_USED=('input','output','cache_read','cache_write')
def _at_used(used):
 if not isinstance(used,dict): raise ValueError('used is an object')
 out={}
 for k in _AT_USED:
  v=used.get(k) or 0
  if isinstance(v,bool) or not isinstance(v,int) or not 0<=v<=10**8: raise ValueError('A number in the report is out of range')
  out[k]=v
 return dict(out,model=_at_line(used.get('model'),100),local=used.get('local') is True)
def _at_reach(r,d):
 """(how much of its limit a run has used, 0 and up; why it ends now or '')."""
 usd,bare=r['usd']/d['usd'],r['bare']/(AT_TOKENS*d['usd'])
 why=f"It reached its limit of {_money(d['usd'])}" if usd>=1 else f"It reached {int(AT_TOKENS*d['usd']):,} tokens, its limit for a model without a price" if bare>=1 else ''
 return max(usd,bare),why
def app_test_step(device_id,run: str,n: int,used: dict,said: str=''):
 """Device (client aihub-1.101.0): step n of a run is done: what the model used for it, and one line on what it did. Answers {go, why, ratio, stop}: whether to go on, how much of the limit is used, and whether everything ends at once."""
 from hubstore.guardrails import stopped_now
 now=time.time(); u=_at_used(used)
 if isinstance(n,bool) or not isinstance(n,int) or not 1<=n<=10**4: raise ValueError('n is the number of the step')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_at_mine(c,device_id,run); d=json.loads(r['data'])
  if r['state']!='trying': return dict(go=False,why=r['detail'] or 'The run is over',ratio=1,stop=True)
  if n>r['steps']:   # the same step told again counts once
   total=sum(u[k] for k in _AT_USED); model=u['model'] or d['writer']['model']; usd=bare=0
   if total and not d['local']:
    p=_price_for(_prices(c),model,{}) if model else None
    if p: usd=sum(u[k]*x for k,x in zip(_AT_USED,p[1]))/1e6
    else: bare=u['input']+u['output']+u['cache_write']
   elif not total and not d['local']: bare=20_000   # it did not say what it took: counted as a step of an ordinary size, so that no run goes on for free
   diary=json.loads(r['diary']); line=_at_line(said,200)
   if line: diary=(diary+[line])[-200:]
   c.execute('UPDATE at_runs SET steps=?,tokens=tokens+?,bare=bare+?,usd=usd+?,diary=? WHERE id=?',(n,total,bare,usd,json.dumps(diary),r['id']))
  c.execute('UPDATE at_runs SET seen=? WHERE id=?',(now,r['id'])); r=c.execute('SELECT * FROM at_runs WHERE id=?',(r['id'],)).fetchone()
  ratio,why=_at_reach(r,d)
  stop=bool(r['stop'])
  if stop: why='Stopped by you'
  elif not why and n>d['steps']: why='All its steps are used'
  elif not why and not c.execute("SELECT 1 FROM board_previews WHERE id=? AND state='running'",(r['preview'],)).fetchone(): why,stop='The copy of the app is gone',True
 if stopped_now(): why,stop='Every agent was stopped',True
 if any(u[k] for k in _AT_USED) and not u['local']:   # the Usage page has it too
  from hubstore.usage_cost import usage_tokens_report
  e=dict({k:u[k] for k in _AT_USED},model=u['model'] or d['writer']['model'],agent=d['writer']['agent'],session=r['id'],event=f"tester-{r['id']}-{n}")
  for more in (dict(project_id=r['project']),{}):   # a key that may not read the project says it without
   try: usage_tokens_report(device_id,[dict(e,**more)]); break
   except ValueError: continue
 return dict(go=not why,why=why,ratio=round(ratio,3),stop=stop)
def _at_said(v,n,many=20): return [_at_line(x,n) for x in v[:many] if isinstance(x,str)] if isinstance(v,list) else []
def app_test_end(device_id,run: str,why: str='',broken: bool=False,unsure: list | None=None,dropped: list | None=None,turned: list | None=None,browser: str='',pages: int=0,notes: list | None=None):
 """Device (client aihub-1.101.0): the run is over. why: what ended it early. broken: it could not try the app at all. unsure: what it saw once and could not repeat; dropped: what turned out to be no fault;
 turned: other sites the app asked for, which it did not get."""
 with connect() as c: r=_at_mine(c,device_id,run)
 why=_at_line(why,500); n=pages if type(pages) is int and 0<=pages<10**5 else 0
 res=dict(unsure=_at_said(unsure,160),dropped=_at_said(dropped,160),turned=_at_said(turned,120),notes=_at_said(notes,200),browser=_at_line(browser,120),pages=n)
 state='failed' if broken is True or why and not r['steps'] else 'stopped' if r['stop'] else 'done'
 _at_over(r['id'],state,why,res)
 return dict(kept=True)

# ---- faults ---------------------------------------------------------------------------------------------------------------------------------------------
def _at_bag(text): return {w[:-1] if len(w)>4 and w.endswith('s') else w for w in re.findall(r'\w+',str(text or '').casefold())}-_AT_DULL
def _like(a,b): return len(a&b)/len(a|b) if a and b else 0.0
def _same(row,f):
 """Whether a kept fault and one that was told are the same: what the browser itself showed by its key, what the model saw by its words."""
 if (row['kind']=='tried')!=(f['kind']=='tried'): return False
 if f['kind']!='tried': return row['mark']==f['mark']
 if row['title'].casefold()==f['title'].casefold(): return True
 a,b=_at_bag(row['title']),_at_bag(f['title'])
 if a-b and b-a: return False   # each names something that the other does not ("cannot add a task", "cannot delete a task")
 t=_like(a,b)
 if row['route']==f['route']: return t>=0.5 or t>0 and _like(_at_bag(json.loads(row['data'])['happened']),_at_bag(f['happened']))>=0.75
 return t>=0.75
def _at_akin(row,f):
 """Whether a fault can be the one the model named: a wrong number hides nothing. What the browser showed and what the model saw of it need two words in common (1.322.1)."""
 return len(_at_bag(row['title']+' '+json.loads(row['data'])['happened'])&_at_bag(f['title']+' '+f['happened']))>=(1 if row['kind']==f['kind'] else 2)
def _at_fault(f):
 if not isinstance(f,dict): raise ValueError('fault is an object')
 kind=f.get('kind') if f.get('kind') in AT_KINDS else 'tried'; title=_at_line(f.get('title'),150); happened=_at_text(f.get('happened'),1500)
 if not title or not happened: raise ValueError('A fault says what is wrong and what happened')
 out=dict(kind=kind,title=title,happened=happened,tried=_at_text(f.get('tried'),1200),expected=_at_text(f.get('expected'),1200),page=_at_line(f.get('page'),300),route=_at_line(f.get('route'),200),
  width=f.get('width') if f.get('width') in ('desktop','tablet','phone') else 'desktop',weight=f.get('weight') if f.get('weight') in AT_WEIGHTS else 'wrong',steps=_at_said(f.get('steps'),240,16),same_as=str(f.get('same_as') or '')[:40])
 key=_at_line(f.get('key'),300) or title
 return dict(out,mark=kind+'|'+('' if kind in ('call','missing') else out['route'])+'|'+key)
def _at_settle(c,pid,now):
 """What became of the tasks: done is fixed, cancelled or taken away is no fault to file again."""
 for r in c.execute("SELECT f.id,f.task,f.state,t.status FROM at_finds f LEFT JOIN board_tasks t ON t.id=f.task WHERE f.project=? AND f.task<>'' AND f.state IN ('open','fixed')",(pid,)).fetchall():
  if r['state']=='open' and r['status']=='done': c.execute("UPDATE at_finds SET state='fixed' WHERE id=?",(r['id'],))
  elif r['state']=='open' and r['status'] in (None,'cancelled'): c.execute("UPDATE at_finds SET state='no_fault' WHERE id=?",(r['id'],))
  elif r['state']=='fixed' and r['status'] not in (None,'done','cancelled'): c.execute("UPDATE at_finds SET state='open' WHERE id=?",(r['id'],))
def _at_back(c,row,rev):
 """Whether a fixed fault that is seen in this revision came back: the revision has the fix."""
 t=c.execute('SELECT * FROM board_tasks WHERE id=?',(row['task'],)).fetchone() if row['task'] else None
 if not t: return True
 from hubstore.again import _ag_saved
 saved=_ag_saved(c,t); return not saved or rev>=saved
def _at_detail(c,f,rev,name,back):
 where=dict(desktop='a desktop window (1280 x 800)',tablet='a tablet (820 wide)',phone='a phone (390 wide)')[f['width']]
 quoted='\n'.join(x for x in (f"Page: {f['page'] or '/'}",'What was tried: '+f['tried'] if f['tried'] else '','What happened: '+f['happened'],'What should have happened: '+f['expected'] if f['expected'] else '',
  'How to get there:\n'+'\n'.join(f'{i}. {s}' for i,s in enumerate(f['steps'],1)) if f['steps'] else '') if x)
 parts=[f"The app tester used revision {rev} of {name} the way a person would and found this"+(' again, after it had been fixed.' if back else '.')+f" It saw it in {where}. {AT_WEIGHT_WORDS[f['weight']]}.",
  'Find the cause and fix it there. Look at it again in the running app, at phone and desktop width, and add a test that fails without the fix if one can show it. If it turns out to be no fault, say so and change nothing.',
  _gw._marked(c,[('the title',f['title']),('the fault',quoted)])]
 return _gw._whole(parts,(lambda n: _gw._quote('What the tester wrote down, with words from the app itself',_cut(quoted,n)),5000))
class _AtFull(Exception): pass
def _at_put(find,go,picture=b'',name=''):
 """Put one fault on the board, as a task. Its id."""
 from hubstore.ask_files import ask_file_put
 import base64
 with connect() as c:
  r=c.execute('SELECT * FROM at_finds WHERE id=?',(find,)).fetchone(); f=json.loads(r['data']); detail=_at_detail(c,f,r['last_rev'],project(c,r['project'])['name'],f.get('back')); odd=bool(_gw._marked(c,[('the title',f['title']),('the fault',' '.join(str(f.get(k) or '') for k in ('title','tried','happened','expected','page'))+' '+' '.join(f['steps']))]))
 files=[]
 if picture:
  try: files=[ask_file_put('','fault.jpg',base64.b64encode(picture).decode())['id']]
  except ValueError: pass   # a fault without its picture is still one
 def link(c,task,now):
  if not c.execute("UPDATE at_finds SET state='open',task=? WHERE id=? AND state='listed'",(task,find)).rowcount: raise _AtFull()
  if not go or odd: c.execute('INSERT INTO board_paused(task,at,by) VALUES(?,?,?)',(task,now,'web'))
  _bd._event(c,task,"Found by the app tester (the project's Tools, App tester)"+('. Paused: its words look like an instruction to an agent, so read it first' if odd else '' if go else '. Paused: press Resume to let an agent fix it'),now)
 try: return _bd.board_add('web',_cut(('Back: ' if f.get('back') else '')+(f"A fault on {f['route'] or 'the app'}, in words that look like an instruction" if odd else f['title']),_bd.TITLE_MAX-1),detail,r['project'],'small',AT_WEIGHTS[f['weight']],kind='task',_files=files,_also=link)['id']
 except _AtFull: return ''
def app_test_fault(device_id,run: str,fault: dict,picture: str=''):
 """Device (client aihub-1.101.0): one fault the tester is sure of, with a picture (a JPEG in base64). Answers {state}: open (on the board now), known (it was there), listed (kept in the list only) or no_fault (somebody said it is none)."""
 import base64, binascii
 f=_at_fault(fault); now=time.time()
 try: raw=base64.b64decode(picture.encode('ascii'),validate=True) if isinstance(picture,str) and picture and len(picture)<2_000_000 else b''
 except (binascii.Error,ValueError): raw=b''
 if raw[:3]!=b'\xff\xd8\xff': raw=b''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_at_mine(c,device_id,run)
  if r['state']!='trying': raise ValueError('That run is over')
  pid,rev,d=r['project'],r['revision'],json.loads(r['data']); c.execute('UPDATE at_runs SET seen=? WHERE id=?',(now,r['id'])); _at_settle(c,pid,now)
  rows=c.execute("SELECT * FROM at_finds WHERE project=? ORDER BY CASE state WHEN 'open' THEN 0 WHEN 'listed' THEN 1 WHEN 'no_fault' THEN 2 ELSE 3 END,last DESC",(pid,)).fetchall()
  had=next((x for x in rows if x['id']==f['same_as'] and _at_akin(x,f)),None) or next((x for x in rows if _same(x,f)),None); back=False
  if had:
   c.execute('UPDATE at_finds SET last=?,last_rev=?,last_run=?,times=times+? WHERE id=?',(now,max(rev,had['last_rev']),r['id'],0 if had['last_run']==r['id'] else 1,had['id']))
   back=had['state']=='fixed' and _at_back(c,had,rev)
   if not back: return dict(state='no_fault' if had['state']=='no_fault' else 'known',id=had['id'])
  kept={k:f[k] for k in ('happened','tried','expected','page','route','width','weight','steps','title')}|dict(back=back)
  if back: id=had['id']; c.execute("UPDATE at_finds SET state='listed',run=?,title=?,data=?,task='' WHERE id=?",(r['id'],f['title'],json.dumps(kept),id))
  else:
   id='af_'+secrets.token_hex(8)
   c.execute("INSERT INTO at_finds(id,project,run,kind,mark,title,route,data,state,first_rev,last_rev,last_run,first,last) VALUES(?,?,?,?,?,?,?,?,'listed',?,?,?,?,?)",(id,pid,r['id'],f['kind'],f['mark'],f['title'],f['route'],json.dumps(kept),rev,rev,r['id'],now,now))
  mine=c.execute("SELECT count(*) FROM at_finds WHERE run=? AND state='open'",(r['id'],)).fetchone()[0]; out=c.execute("SELECT count(*) FROM at_finds WHERE project=? AND state='open'",(pid,)).fetchone()[0]
  room=mine<AT_FILE_RUN and out<AT_FILE_OPEN and f['kind'] not in ('no-label','no-name')   # what only a screen reader meets is listed; a press puts it on the board
 if room and _at_put(id,d['go'],raw): return dict(state='open',id=id)
 return dict(state='listed',id=id)

# ---- the page -------------------------------------------------------------------------------------------------------------------------------------------
def _at_next(s,row,now):
 if not s['schedule'] or not row or row['state']!='on': return None
 got=_occurrences(dict(schedule=s['schedule'],tz=s['tz'],utc_offset=s['utc_offset'],last_planned=row['last_planned'] or row['at']),max(now,row['last_planned'] or 0),now+60*86400,1)
 return got[0] if got else None
def _at_run_view(c,r,now):
 d=json.loads(r['data']); res=json.loads(r['result']); n=c.execute("SELECT count(*) FROM at_finds WHERE run=?",(r['id'],)).fetchone()[0]; seen=c.execute('SELECT count(*) FROM at_finds WHERE last_run=? AND run<>?',(r['id'],r['id'])).fetchone()[0]
 return dict({k:r[k] for k in ('id','how','revision','state','detail','steps','tokens','bare','created','started','finished')},words=AT_WORDS[r['state']],usd=round(r['usd'],4),model=d.get('label',''),local=bool(d.get('local')),steps_most=d['steps'],computer=_label(c,r['device']),
  by=r['by_name'],stopping=bool(r['stop']) and r['state'] in AT_LIVE,new=n,again=seen,diary=json.loads(r['diary']),**{k:res.get(k,[]) for k in ('unsure','dropped','turned','notes')},pages=res.get('pages',0),browser=res.get('browser',''))
def _at_find_view(c,r):
 d=json.loads(r['data']); t=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(r['task'],)).fetchone() if r['task'] else None
 return dict({k:r[k] for k in ('id','kind','title','state','times','first_rev','last_rev','first','last')},weight=d['weight'],page=d['page'],width=d['width'],happened=d['happened'],expected=d['expected'],tried=d['tried'],steps=d['steps'],back=bool(d.get('back')),
  task=dict(t,paused=bool(c.execute('SELECT 1 FROM board_paused WHERE task=?',(t['id'],)).fetchone())) if t else None)
def app_tester_get(project_id: str):
 """Admin (portal), owners: the app tester of a project: whether it is on, its settings, what could do it and what stands in the way, its last runs with what they used, and the faults it found."""
 now=time.time()
 with connect() as c:
  p=project(c,project_id); c.execute('BEGIN IMMEDIATE'); _at_settle(c,project_id,now); state,s,row=_at_row(c,project_id); choices=_at_choices(c,project_id,now); why=_at_stands(c,project_id,now,choices=choices)
  runs=[_at_run_view(c,r,now) for r in c.execute('SELECT * FROM at_runs WHERE project=? ORDER BY created DESC LIMIT 10',(project_id,)).fetchall()]
  finds=c.execute("SELECT * FROM at_finds WHERE project=? ORDER BY CASE state WHEN 'open' THEN 0 WHEN 'listed' THEN 1 WHEN 'fixed' THEN 2 ELSE 3 END,last DESC LIMIT 200",(project_id,)).fetchall()
  done=[r for r in runs if r['state']=='done' and r['steps']][:5]; paid=[r for r in done if not r['local'] and r['usd']]
  nxt=_at_next(s,row,now); zone=_zone(s['tz'],s['utc_offset'])[1]
  return dict(now=now,revision=p['revision'],on=state=='on',ever=bool(row),settings=s,choices=[{k:x[k] for k in ('computer','agent','model','label','local','priced','why')} for x in choices],why=why,runs=runs,live=bool(runs and runs[0]['state'] in AT_LIVE),
   finds=[_at_find_view(c,r) for r in finds],week=_at_week(c,project_id,now),typical=round(sum(r['usd'] for r in paid)/len(paid),2) if paid else None,typical_minutes=round(sum((r['finished'] or 0)-(r['started'] or 0) for r in done)/len(done)/60) if done else None,
   when=_when(_parse(s['schedule']),zone) if s['schedule'] else '',next_at=nxt,said=row['said'] if row else '',tokens_most=int(AT_TOKENS*s['usd']),bounds=dict(usd=AT_USD[:2],steps=AT_STEPS[:2],minutes=AT_MINUTES[:2],week=AT_WEEK[:2]))
def app_tester_set(project_id: str,on: bool | None=None,settings: dict | None=None,_actor=None):
 """Admin (portal), owners: switch the app tester on or off for a project, or change its settings: writer ({computer, agent, model} of one of app_tester_get's choices; {} for the first that can), what (what to
 look at most of all), start (the first page), service, usd (about how much one run may use), steps, minutes, week (runs in seven days), schedule ("daily 03:00", "mon 03:00"; '' for by hand only), tz, utc_offset,
 changed (a planned time is left out when nothing was saved since the last run), outside (names of other sites, such as cdn.jsdelivr.net, that the app may load scripts, styles, fonts and pictures from), keys (it may run although the files hold what looks like a real key) and go (agents may start on what it finds at once)."""
 from hubstore.admins import admin_name
 if on is not None and type(on) is not bool: raise ValueError('on is true or false')
 now=time.time(); live=None
 with connect() as c:
  project(c,project_id); c.execute('BEGIN IMMEDIATE'); state,s,row=_at_row(c,project_id); new=_at_clean(settings or {},s); now_on=state=='on' if on is None else on
  if now_on and state!='on':
   why=_at_stands(c,project_id,now)
   if why: raise ValueError(why)
  if new['writer'] and new['writer']!=s['writer'] and not any(all(x[k]==new['writer'][k] for k in ('computer','agent','model')) for x in _at_choices(c,project_id,now)): raise ValueError('That model is not there now. Choose another one')
  fresh=not row or new['schedule']!=s['schedule'] or new['tz']!=s['tz'] or now_on and state!='on'
  c.execute("""INSERT INTO at_settings(project,state,data,last_planned,said,by_name,at) VALUES(?,?,?,?,'',?,?) ON CONFLICT(project) DO UPDATE SET state=excluded.state,data=excluded.data,last_planned=excluded.last_planned,said='',by_name=excluded.by_name,at=excluded.at""",
   (project_id,'on' if now_on else 'off',json.dumps(new),now if fresh else row['last_planned'],str(admin_name(_actor) if _actor else '')[:120],now))
  if not now_on: live=_at_live(c,project_id)
 if live: app_tester_stop(live['id'])
 return app_tester_get(project_id)
def app_tester_find(id: str,do: str):
 """Admin (portal), owners: about one thing it found. file: put it on the board. no_fault: it is none, never put it there (its paused task, if it has one, is cancelled). back: into the list again."""
 if do not in ('file','no_fault','back'): raise ValueError('do is file, no_fault or back')
 cancel=''
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM at_finds WHERE id=?',(id if isinstance(id,str) else '',)).fetchone()
  if not r: raise ValueError('That is not in the list any more')
  _at_settle(c,r['project'],time.time()); r=c.execute('SELECT * FROM at_finds WHERE id=?',(id,)).fetchone(); go=_at_row(c,r['project'])[1]['go']
  if do=='no_fault':
   if r['state']=='open' and r['task']:
    t=c.execute('SELECT status FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
    if t and t['status']!='todo': raise ValueError('An agent is on it already. Stop or cancel its task on the board first')
    cancel=r['task']
   c.execute("UPDATE at_finds SET state='no_fault' WHERE id=?",(id,))
  elif r['state']=='open': raise ValueError('It is on the board already')
  else: c.execute("UPDATE at_finds SET state='listed',task='' WHERE id=?",(id,))
 if cancel: _bd.board_task_set(cancel,status='cancelled')
 if do=='file': _at_put(id,go)
 return app_tester_get(r['project'])

# ---- time passes ----------------------------------------------------------------------------------------------------------------------------------------
def at_sweep(now=None):
 """Every look of the board's thread: planned times, copies that are ready, computers that went silent. Returns how many changed."""
 now=now or time.time(); n=0
 with connect() as c:
  live=[dict(r) for r in c.execute("SELECT * FROM at_runs WHERE state IN ('preparing','sent','trying')").fetchall()]
  plan=[dict(r) for r in c.execute("SELECT * FROM at_settings WHERE state='on'").fetchall()]
  left=[r[0] for r in c.execute("SELECT id FROM board_previews WHERE candidate LIKE 'tst:%' AND state IN ('starting','running','stale') AND created<? AND id NOT IN (SELECT preview FROM at_runs WHERE state IN ('preparing','sent','trying'))",(now-600,)).fetchall()]
  told=[r[0] for r in c.execute("SELECT DISTINCT f.project FROM at_finds f LEFT JOIN board_tasks t ON t.id=f.task WHERE f.state='open' AND f.task<>'' AND (t.id IS NULL OR t.status IN ('done','cancelled'))").fetchall()]
 for id in left: _at_down(id); n+=1   # the hub was stopped between a run's end and this
 for pid in told:   # at once, so that a task that is done and then taken off the board counts as done
  with connect() as c: c.execute('BEGIN IMMEDIATE'); _at_settle(c,pid,now)
 for go,rows in ((lambda r: _at_step(r,now),live),(lambda r: _at_plan(r,s,now) if (s:=dict(_at_default(),**json.loads(r['data'])))['schedule'] else False,plan)):
  for r in rows:   # one that fails keeps no other project from its turn
   try: n+=bool(go(r))
   except sqlite3.OperationalError: raise   # a busy database: the next look
   except Exception: _LOG.exception('App tester: %s',r['project'])
 return n
def _at_step(r,now):
 from hubstore.tasks import _queue
 with connect() as c:
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): pv=None; gone=True
  else: gone=False; pv=c.execute('SELECT * FROM board_previews WHERE id=?',(r['preview'],)).fetchone() if r['preview'] else None
  t=c.execute('SELECT * FROM tasks WHERE id=?',(r['task'],)).fetchone() if r['task'] else None; view=_pv._row_view(c,pv) if pv else None
 if gone: return _at_over(r['id'],'stopped','The project was deleted')
 if r['state']=='preparing':
  if not r['preview']: return _at_over(r['id'],'failed','The hub was stopped while it set this up. Run it again') if now-r['created']>300 else False
  last=view and view['last']
  if not pv or pv['state'] in ('stopping','ended','stale'): return _at_over(r['id'],'failed','The copy of the app was taken down before it could be tried')
  if last and last['status'] in ('failed','skipped'): return _at_over(r['id'],'failed','The app did not start: '+(last['result'].strip()[-420:] or 'the computer gave no reason'))
  if pv['state']!='running': return _at_over(r['id'],'failed',f"The app was not ready after {AT_READY//60} minutes. Is {_name(r['device'])} on?") if now-r['created']>AT_READY else False
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute("SELECT 1 FROM at_runs WHERE id=? AND state='preparing'",(r['id'],)).fetchone(): return False
   rev=c.execute('SELECT revision FROM projects WHERE id=?',(pv['preview'],)).fetchone(); task=_queue(c,pv['preview'],r['device'],'app_test',r['id'],rev[0],'AI Hub') if rev else ''
   if task: c.execute("UPDATE at_runs SET state='sent',task=?,seen=? WHERE id=?",(task,now,r['id']))
  return True if task else _at_over(r['id'],'failed','The copy of the app was deleted before it could be tried')
 if t is None: return _at_over(r['id'],'failed','Its work on the computer is gone (the hub came back from a backup, perhaps). Run it again')
 if t['status'] in ('done','failed','skipped'):   # it ended without its last word
  said=(t['result'] or '').strip()
  if 'Unknown task kind' in said: said=f"{_name(r['device'])} needs client {AT_CLIENT_WORDS}: run aihub.py update there"
  return _at_over(r['id'],'failed',said[-500:] or 'The computer ended it without a word')
 if r['state']=='sent' and now-(r['seen'] or r['created'])>AT_CLAIM: return _at_over(r['id'],'failed',f"{_name(r['device'])} did not take it within {AT_CLAIM//60} minutes. Is it on?")
 d=json.loads(r['data']); began=r['started'] or r['seen'] or r['created']
 if r['state']=='trying' and (now-(r['seen'] or now)>AT_SILENT or now-began>d['minutes']*60+AT_SILENT): return _at_over(r['id'],'stopped' if r['stop'] else 'done' if r['steps'] else 'failed',f"{_name(r['device'])} stopped answering in the middle")
 return False
def _name(device):
 with connect() as c: return _label(c,device)
def _at_plan(row,s,now):
 """One planned time: a run, or one line on why there is none this time."""
 due=_occurrences(dict(s,last_planned=row['last_planned'] or row['at']),row['last_planned'] or row['at'],now)
 if not due: return False
 with connect() as c:
  if not c.execute('UPDATE at_settings SET last_planned=? WHERE project=? AND coalesce(last_planned,0)<?',(due[-1],row['project'],due[-1])).rowcount: return False   # another thread was here first
  gone=not c.execute('SELECT 1 FROM projects WHERE id=?',(row['project'],)).fetchone(); why='' if gone else _control_why(c,row['project'],'hand_out',now)
  rev=0 if gone else project(c,row['project'])['revision']; last=c.execute("SELECT revision FROM at_runs WHERE project=? AND state='done' ORDER BY created DESC LIMIT 1",(row['project'],)).fetchone()
 if gone: return False
 if now-due[-1]>AT_LATE: why='The hub was not running at that time'
 elif not why and s['changed'] and last and last[0]==rev: why=f'Nothing was saved since it tried revision {rev}'
 if not why:
  try: _at_start(row['project'],'plan','')
  except ValueError as e: why=str(e)
 with connect() as c: c.execute('UPDATE at_settings SET said=? WHERE project=?',(_cut(f'{_iso(due[-1],s)}: no run. {why}' if why else '',400),row['project']))
 return True
def at_tidy(c,now):
 """Hourly (hubstore/data_rules.py data_rules_tick)."""
 old=now-AT_KEEP*86400
 c.execute(f"DELETE FROM at_runs WHERE finished<? AND project NOT IN {HELD_PROJECTS}",(old,))
 c.execute(f"DELETE FROM at_finds WHERE last<? AND state<>'no_fault' AND project NOT IN {HELD_PROJECTS} AND task NOT IN (SELECT id FROM board_tasks WHERE status NOT IN ('done','cancelled'))",(old,))   # what is no fault is remembered, or it would come again
 for t in ('at_settings','at_runs','at_finds'): c.execute(f'DELETE FROM {t} WHERE project NOT IN (SELECT id FROM projects)')
 for r in c.execute('SELECT project FROM at_finds GROUP BY project HAVING count(*)>?',(AT_ROWS,)).fetchall():
  c.execute("DELETE FROM at_finds WHERE project=? AND state NOT IN ('open','no_fault') AND id NOT IN (SELECT id FROM at_finds WHERE project=? ORDER BY last DESC LIMIT ?)",(r[0],r[0],AT_ROWS))
def at_forget_key(c,key):
 """A computer whose key is gone finishes no run."""
 c.execute("UPDATE at_runs SET state='failed',detail='The key of the computer that ran it was removed',finished=? WHERE device=? AND state IN ('preparing','sent','trying')",(time.time(),key))
