"""Running an experiment (hub 1.324.0; the plan: hubstore/experiments.py). The board's background thread calls xp_sweep every few seconds.

- Every run is a row from the start on (exp_trials), so what never ran is seen as missing. The order: all combinations once, in a random order that the seed
  decides, then all of them again in another one, and so on. An experiment that stops early then still has every combination about equally often, and what
  drifts with time (a warm computer, a busy service) does not fall on one setting alone.
- One run at a time, so that runs do not slow each other down and times can be compared; board tasks may run up to four at once (plan.together).
- A run is sent in the transaction that marks it as sent, so a restart of the hub loses none and sends none twice. What is done is never run again. What was lost
  on the way (the computer restarted, its task is gone) is sent again, XP_AGAIN times; then it stays as "did not run", with the reason.
- failed: the program or the model ended without a result. That is a result of the experiment and is not tried again by itself. lost: it never ran properly
  (the computer, Docker, the network). Both are shown, and can be asked for again; the earlier try is kept.
- It stops by itself, and says why: at the limit in dollars (a run that would likely pass it is not sent), after the hours, after XP_ROW runs in a row without a result, when the
  commands on the computer are not the ones it started with, or when a run's cost can't be known and there is a limit in dollars to keep.
- What it can't send now (the computer is off, every agent is stopped) waits, with the reason, and is tried again."""
import hashlib, json, math, random, re, secrets, threading, time
from hubstore import tasks as _tasks
from hubstore import text_runs as _texts
from hubstore.db import connect
from hubstore.experiments import XP_REPEATS, XP_RUNS, _price, xp_combos, xp_fingerprint, xp_freeze, xp_limits, xp_plan, xp_row, xp_settings, xp_who
from hubstore.formats import _cut
from hubstore.lookups import _key_person, _label, _multi_user, project

XP_AGAIN=2; XP_ROW=5; XP_PAUSE=60; XP_LOST=15*60; XP_OUTPUT=9000
XP_OPEN=('waiting','sent','running'); XP_OVER=('done','failed','lost')
_XP_ONE=threading.Lock()
_NUMBER=re.compile(r'(?<![\w.])-?(?:(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?')
_FOR_GOOD=re.compile(r'(?i)secret|limited to|any more|no longer|is not a project')   # what keeps a run from being sent for ever; anything else is "not now"
XP_HELPER='''"""Laid in by AI Hub for one run of an experiment (aihub-trial/run.py). It starts your program with the settings of this run:

    python3 aihub-trial/run.py python3 train.py --rate {rate} --seed {seed}

{name} becomes the setting of that name, {seed} and {repeat} the run's own. Your program can also read aihub-trial/settings.json, or the variables
AIHUB_<NAME>, AIHUB_SEED and AIHUB_REPEAT. At the end it prints its measures as one line of JSON, such as {"accuracy": 0.91}."""
import json, os, pathlib, subprocess, sys
run = json.loads((pathlib.Path(__file__).parent / 'settings.json').read_text('utf-8'))
values = dict(run['settings'], seed=run['seed'], repeat=run['repeat'])
words = {k: v if isinstance(v, str) else json.dumps(v) for k, v in values.items()}


def fill(text):
    for k, v in words.items():
        text = text.replace('{' + k + '}', v)
    return text


if len(sys.argv) < 2:
    sys.exit('Say what to run: python3 aihub-trial/run.py PROGRAM ...')
sys.stdout.flush()
try:
    sys.exit(subprocess.run([fill(a) for a in sys.argv[1:]], env=dict(os.environ, **{'AIHUB_' + k.upper(): v for k, v in words.items()})).returncode)
except FileNotFoundError:
    sys.exit('Not found: ' + sys.argv[1])
'''

# ---- starting, stopping, going on ----
def _say(r,text,now,**more): r['log'].append(dict(at=now,text=text,**more)); return json.dumps(r['log'][-200:],ensure_ascii=False)
def _rows(c,id,pid,plan,first,last,at=0):
 """The runs number first to last of every combination, each round in an order of its own."""
 n=len(xp_combos(plan))
 for rep in range(first,last+1):
  order=list(range(n)); random.Random(f"{plan['seed']}:{rep}").shuffle(order)
  for i in order:
   at+=1; c.execute("INSERT INTO exp_trials(id,experiment,project,place,combo,round,seed,state) VALUES(?,?,?,?,?,?,?,'waiting')",('xt_'+secrets.token_hex(8),id,pid,at,i,rep,plan['seed']+rep-1))
def xp_start(owner,id,one=False):
 """Fix the plan and start. one: a single run first, then it waits for a word."""
 with connect() as c: r=xp_row(c,id); pid=r['project']
 if r['state']!='draft': raise ValueError('It has started already')
 with connect() as c: plan=xp_plan(c,pid,owner,r['plan']); frozen=xp_freeze(c,pid,owner,plan)
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=xp_row(c,id)
  if r['state']!='draft': raise ValueError('It has started already')
  if c.execute("SELECT count(*) FROM experiments WHERE state='running' AND project=?",(pid,)).fetchone()[0]>=5: raise ValueError('Five experiments of this project are running. Wait for one, or stop one')
  _rows(c,id,pid,plan,1,plan['repeats'])
  c.execute("UPDATE experiments SET state='running',why='',owner=?,name=?,plan=?,frozen=?,fingerprint=?,limits=?,log=?,stop_after=?,updated=?,started=?,since=? WHERE id=?",
   (owner,plan['name'],json.dumps(plan,ensure_ascii=False),json.dumps(frozen,ensure_ascii=False),xp_fingerprint(plan,frozen),json.dumps(plan['limits']),_say(r,'Started. The plan is fixed from here on.',now),1 if one else 0,now,now,now,id))
 xp_wake(); return id
def xp_wake():
 from hubstore import board
 board.BOARD_WAKE.set()
def xp_stop(id,why='You stopped it.'):
 """Stop: nothing more is sent, and what is out is called back. What is done stays."""
 now=time.time(); texts=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=xp_row(c,id)
  if r['state']!='running': return
  c.execute("UPDATE experiments SET state='paused',why=?,wait='',log=?,updated=? WHERE id=?",(why,_say(r,'Stopped: '+why,now),now,id))
  for t in c.execute("SELECT * FROM exp_trials WHERE experiment=? AND state IN ('sent','running')",(id,)).fetchall():
   kind=r['plan']['what']['kind']
   if kind=='question': texts.append(t['ref']); continue
   if kind=='command':
    if c.execute("UPDATE tasks SET status='skipped',finished=?,result='The experiment was stopped' WHERE id=? AND status IN ('pending','held')",(now,t['ref'])).rowcount: _back(c,t)
    continue   # one that a computer took ends by itself within its time limit, and counts
   if c.execute("UPDATE board_tasks SET status='cancelled',note='The experiment was stopped',updated=? WHERE id=? AND status='todo' AND handoff=''",(now,t['ref'])).rowcount: _back(c,t)
 for h in texts:
  try: _texts.text_run_stop(h)
  except ValueError: pass
def _back(c,t): c.execute("UPDATE exp_trials SET state='waiting',ref='',extra='{}',facts='{}',sent=NULL,started=NULL WHERE id=?",(t['id'],))
def xp_go_on(owner,id,limits=None,again=False,one=False):
 """Go on after a stop. limits: new ones ({usd, hours}). again: also run once more what ended without a result; the earlier try is kept."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=xp_row(c,id)
  if r['state'] not in ('paused','done'): raise ValueError('It is running' if r['state']=='running' else 'Start it first')
  if r['owner']!=owner and _multi_user(c): raise ValueError('It uses the computers and plans of the person who started it, so only they can go on. Copy it to run it on yours')
  lim=dict(r['limits']); said=[]
  if limits is not None:
   new=xp_limits(limits,r['plan']['what']['kind'])
   if new.get('usd')!=lim.get('usd'): said.append('The limit is '+(f"${new['usd']:.2f}" if new['usd'] else 'no longer in dollars')+(f" (it was ${lim['usd']:.2f})" if lim.get('usd') else '')+'.')
   lim=new
  if again:
   rows=c.execute("SELECT * FROM exp_trials WHERE experiment=? AND state IN ('failed','lost')",(id,)).fetchall()
   for t in rows:
    old=json.loads(t['tries'])+[dict(state=t['state'],why=t['why'],seconds=t['seconds'],cost=t['cost'],tokens=t['tokens'],finished=t['finished'],output=_cut(t['output'],2000))]
    _back(c,t); c.execute("UPDATE exp_trials SET tries=?,vals='{}',seconds=NULL,cost=NULL,tokens=NULL,why='',output='',finished=NULL WHERE id=?",(json.dumps(old,ensure_ascii=False),t['id']))
   if rows: said.append(f"{len(rows)} run{'' if len(rows)==1 else 's'} without a result {'is' if len(rows)==1 else 'are'} tried again.")
  if r['plan']['what']['kind']=='question':   # a price that was set meanwhile
   for t in c.execute("SELECT id,ref FROM exp_trials WHERE experiment=? AND cost IS NULL AND state IN ('done','failed')",(id,)).fetchall():
    cost=_text_use(c,t['ref'])[2]
    if cost is not None: c.execute('UPDATE exp_trials SET cost=? WHERE id=?',(cost,t['id']))
  if not c.execute("SELECT 1 FROM exp_trials WHERE experiment=? AND state IN ('waiting','sent','running')",(id,)).fetchone(): raise ValueError('Every run is over. Add runs, or try the ones without a result again')
  c.execute("UPDATE experiments SET state='running',why='',wait='',wait_until=0,finished=NULL,limits=?,log=?,stop_after=?,updated=?,since=? WHERE id=?",(json.dumps(lim),_say(r,' '.join(['Went on.']+said),now),_over_count(c,id)+1 if one else 0,now,now,id))
 xp_wake()
def xp_more(owner,id,repeats):
 """More runs of every combination. The log says when results could be seen before, because looking first and then adding makes chance look like a result more often."""
 now=time.time()
 if isinstance(repeats,bool) or not isinstance(repeats,int) or not 1<=repeats<=XP_REPEATS: raise ValueError(f'repeats is a whole number from 1 to {XP_REPEATS}')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=xp_row(c,id)
  if r['state'] not in ('paused','done'): raise ValueError('Stop it first' if r['state']=='running' else 'Start it first')
  have=c.execute('SELECT max(round),count(*),max(place) FROM exp_trials WHERE experiment=?',(id,)).fetchone(); n=len(xp_combos(r['plan'])); kind=r['plan']['what']['kind']
  if have[0]+repeats>XP_REPEATS or have[1]+n*repeats>XP_RUNS[kind]: raise ValueError(f'At most {XP_REPEATS} runs of each combination and {XP_RUNS[kind]:,} in all')
  seen=_over_count(c,id)>0
  _rows(c,id,r['project'],r['plan'],have[0]+1,have[0]+repeats,have[2])
  c.execute("UPDATE experiments SET state='paused',why='Runs were added. Press Go on.',finished=NULL,log=?,updated=? WHERE id=?",(_say(r,f"{repeats} more run{'' if repeats==1 else 's'} of each combination added"+(', after results could be seen.' if seen else '.'),now,added=repeats,seen=seen),now,id))
def _over_count(c,id): return c.execute("SELECT count(*) FROM exp_trials WHERE experiment=? AND state IN ('done','failed','lost')",(id,)).fetchone()[0]
def xp_remove(id):
 """Delete an experiment with all its runs."""
 now=time.time(); texts=[]; xp_stop(id)
 with connect() as c:   # what an agent has already is called back too: nobody would count it any more
  c.execute('BEGIN IMMEDIATE'); what=xp_row(c,id)['plan'].get('what'); kind=what.get('kind') if isinstance(what,dict) else ''
  for t in c.execute("SELECT ref FROM exp_trials WHERE experiment=? AND state IN ('sent','running')",(id,)).fetchall():
   if kind=='question': texts.append(t['ref'])
   elif kind=='command': c.execute("UPDATE tasks SET status='skipped',finished=?,result='The experiment was deleted' WHERE id=? AND status IN ('pending','held')",(now,t['ref']))
   else: c.execute("UPDATE board_tasks SET status='cancelled',note='The experiment was deleted',updated=? WHERE id=? AND status NOT IN ('done','cancelled')",(now,t['ref']))
 for h in texts:
  try: _texts.text_run_stop(h)
  except ValueError: pass
 with connect() as c: c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM exp_trials WHERE experiment=?',(id,)); c.execute('DELETE FROM experiments WHERE id=?',(id,))

# ---- the background look ----
def xp_sweep(now=None):
 """Take what came back, stop what must stop, and send the next runs. Safe to run twice."""
 if not _XP_ONE.acquire(blocking=False): return 0
 try:
  now=now or time.time(); n=0
  with connect() as c:   # the one that sent longest ago first: one person's questions go out one at a time, and two experiments take turns
   ids=[r[0] for r in c.execute("SELECT id FROM experiments WHERE state='running' OR id IN (SELECT experiment FROM exp_trials WHERE state IN ('sent','running'))").fetchall()]
   last={r[0]:r[1] or 0 for r in c.execute("SELECT experiment,max(sent) FROM exp_trials WHERE experiment IN (SELECT id FROM experiments WHERE state='running') GROUP BY experiment").fetchall()}
  ids.sort(key=lambda i: last.get(i,0))
  for id in ids:
   try: n+=_step(id,now)
   except ValueError as e:   # something it needs is gone: said on its page, and the others go on
    with connect() as c: c.execute("UPDATE experiments SET state='paused',why=?,updated=? WHERE id=? AND state='running'",(_cut(str(e),400),now,id))
  return n
 finally: _XP_ONE.release()
def _step(id,now):
 with connect() as c: r=xp_row(c,id); kind=r['plan']['what']['kind']; out=c.execute("SELECT * FROM exp_trials WHERE experiment=? AND state IN ('sent','running') ORDER BY place",(id,)).fetchall()
 n=0
 for t in out: n+=bool(dict(command=_look_command,question=_look_question,task=_look_task)[kind](r,t,now))
 if r['state']!='running': return n
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=xp_row(c,id)
  if r['state']!='running': return n
  why=_must_stop(c,r,now); left=c.execute("SELECT count(*) FROM exp_trials WHERE experiment=? AND state='waiting'",(id,)).fetchone()[0]; busy=c.execute("SELECT count(*) FROM exp_trials WHERE experiment=? AND state IN ('sent','running')",(id,)).fetchone()[0]
  if not left and not busy:
   c.execute("UPDATE experiments SET state='done',why='',wait='',stop_after=0,finished=?,log=?,updated=? WHERE id=?",(now,_say(r,'Every run is over.',now),now,id)); return n+1
  if why:
   if busy: c.execute('UPDATE experiments SET wait=? WHERE id=?',('What is out ends first. '+why,id)); return n
   c.execute("UPDATE experiments SET state='paused',why=?,wait='',stop_after=0,log=?,updated=? WHERE id=?",(why,_say(r,'Stopped: '+why,now),now,id)); return n+1
 room=r['plan']['together']-busy
 if r['stop_after']: room=min(room,r['stop_after']-_count(id)-busy)
 if room<=0 or not left or r['wait_until']>now: return n
 with connect() as c: rows=c.execute("SELECT * FROM exp_trials WHERE experiment=? AND state='waiting' ORDER BY place LIMIT ?",(id,room)).fetchall()
 for t in rows:
  with connect() as c: stop=_too_dear(c,r,t)
  if stop: xp_stop(id,stop); return n+1
  try: dict(command=_send_command,question=_send_question,task=_send_task)[kind](r,t,now)
  except ValueError as e:
   why=str(e); turn=why.startswith('One is being written already')
   if _FOR_GOOD.search(why): xp_stop(id,_cut(why,400)); return n+1
   # not now: say why, and try again in a minute, or as soon as the other experiment's question is back
   with connect() as c: c.execute("UPDATE experiments SET wait=?,wait_until=? WHERE id=? AND state='running'",('Takes turns with another experiment of yours: one question at a time.' if turn else _cut(why,400),now if turn else now+XP_PAUSE,id))
   return n
  with connect() as c: c.execute("UPDATE experiments SET wait='',wait_until=0 WHERE id=?",(id,))
  n+=1
 return n
def _count(id):
 with connect() as c: return _over_count(c,id)
def xp_spent(c,id):
 """(dollars known, runs of unknown cost) of an experiment, with the tries that were repeated."""
 known=0.0; unknown=0
 for t in c.execute("SELECT state,cost,tries FROM exp_trials WHERE experiment=? AND (state IN ('done','failed','lost') OR tries<>'[]')",(id,)):
  for x in ([t['cost']] if t['state'] in XP_OVER else [])+[y.get('cost') for y in json.loads(t['tries'])]:
   if x is None: unknown+=1
   else: known+=x
 return known,unknown
def _must_stop(c,r,now):
 """Why this experiment may not send another run, or ''."""
 id=r['id']; lim=r['limits']
 if r['stop_after'] and _over_count(c,id)>=r['stop_after']: return 'The first run is over. Look at it, then press Go on for the rest.'
 spent,unknown=xp_spent(c,id)
 if lim.get('usd') and spent>=lim['usd']: return f"The limit of ${lim['usd']:.2f} is reached."
 if now-(r['since'] or now)>=lim['hours']*3600: return f"The {lim['hours']} hours are over."
 since=r['since'] or 0; row=c.execute("SELECT state,why,cost,facts FROM exp_trials WHERE experiment=? AND state IN ('done','failed','lost') AND finished>? ORDER BY finished DESC LIMIT ?",(id,since,XP_ROW)).fetchall()
 if len(row)==XP_ROW and all(x['state']!='done' for x in row): return f"{XP_ROW} runs in a row had no result. The last one: {_cut(row[0]['why'],200)}"
 if row and row[0]['state']=='lost' and row[0]['why'].startswith('Stop: '): return row[0]['why'][6:]
 if lim.get('usd') and r['plan']['what']['kind']!='command':
  x=c.execute("SELECT facts FROM exp_trials WHERE experiment=? AND state IN ('done','failed') AND cost IS NULL AND finished>? ORDER BY finished DESC LIMIT 1",(id,since)).fetchone()
  if x:
   m=json.loads(x['facts']).get('model') or ''
   return 'What a run cost is not known, so the limit in dollars can\'t be kept. '+(f'Set a price for {m} under Usage and cost, or go on without a limit in dollars.' if m else 'Its agent did not say what it used. Go on without a limit in dollars, or choose another one.')
 return ''
def _too_dear(c,r,t):
 usd=r['limits'].get('usd')
 if not usd: return ''
 who=xp_who(r['plan'],r['frozen'],xp_settings(r['plan'],xp_combos(r['plan'])[t['combo']])); costs=[x[0] for x in c.execute("SELECT cost FROM exp_trials WHERE experiment=? AND who=? AND cost IS NOT NULL ORDER BY finished DESC LIMIT 10",(r['id'],who))]
 if not costs: return ''
 spent,_=xp_spent(c,r['id']); flying=c.execute("SELECT count(*) FROM exp_trials WHERE experiment=? AND state IN ('sent','running')",(r['id'],)).fetchone()[0]; each=max(costs)
 return f"The next run would likely pass the limit of ${usd:.2f}: ${spent:.2f} is used, and one run takes up to ${each:.2f}." if spent+each*(flying+1)>usd else ''
def _sent(c,r,t,ref,who,facts,now,extra=None):
 if xp_row(c,r['id'])['state']!='running': raise ValueError('It was stopped')   # pressed since the sweep looked
 if c.execute("UPDATE exp_trials SET state='sent',ref=?,who=?,facts=?,extra=?,sent=?,why='' WHERE id=? AND state='waiting'",(ref,who,json.dumps(facts,ensure_ascii=False),json.dumps(extra or {}),now,t['id'])).rowcount!=1: raise ValueError('This run was sent already')
def _finish(c,r,t,state,why,now,vals=None,seconds=None,cost=None,tokens=None,output='',facts=None):
 """One run is over. A lost one goes back into the row until XP_AGAIN tries were lost, unless trying again can't help (why starts with "Stop: ")."""
 facts=dict(json.loads(t['facts']),**(facts or {})); output=str(output or '')
 if len(output)>XP_OUTPUT: output='...\n'+output[-XP_OUTPUT:]
 if state=='lost' and not why.startswith('Stop: '):
  old=json.loads(t['tries'])+[dict(state='lost',why=_cut(why,300),finished=now,cost=cost)]
  if sum(x['state']=='lost' for x in old)<=XP_AGAIN: _back(c,t); c.execute('UPDATE exp_trials SET tries=? WHERE id=?',(json.dumps(old,ensure_ascii=False),t['id'])); return
 c.execute('UPDATE exp_trials SET state=?,why=?,vals=?,seconds=?,cost=?,tokens=?,output=?,facts=?,finished=? WHERE id=?',(state,_cut(why,500),json.dumps(vals or {}),seconds,cost,tokens,output,json.dumps(facts,ensure_ascii=False),now,t['id']))

# ---- a command of the project ----
def _file(c,host,text):
 data=text.encode('utf-8'); h=hashlib.sha256(data).hexdigest()
 if not c.execute('SELECT 1 FROM blobs WHERE hash=?',(h,)).fetchone() and not c.execute('SELECT 1 FROM big_blobs WHERE hash=? AND complete IS NOT NULL',(h,)).fetchone(): c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(h,data,time.time()))
 c.execute('INSERT OR IGNORE INTO staged_by(device,hash) VALUES(?,?)',(host,h)); return h   # only this computer may read it
def _shell(settings,seed,rep):
 q=lambda v: "'"+(v if isinstance(v,str) else json.dumps(v)).replace("'","'\\''")+"'"
 return ''.join(f'export AIHUB_{k.upper()}={q(v)}\n' for k,v in {**settings,'seed':seed,'repeat':rep}.items())
def _send_command(r,t,now):
 from hubstore.maint_tests import _pick_host
 from hubstore.guardrails import stopped_now
 w=r['plan']['what']; host=w['host']; combo=xp_combos(r['plan'])[t['combo']]; s=xp_settings(r['plan'],combo)
 if stopped_now(): raise ValueError('Every agent and computer is stopped (Settings, Security)')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if _multi_user(c) and _key_person(c,host)!=r['owner']: raise ValueError('That computer is no longer one of the person who started this')
  got,why=_pick_host(c,dict(hosts=[host],project=r['project']),now)
  if not got: raise ValueError('Waiting for the computer: '+'; '.join(why))
  rev=s.get('revision') or r['frozen']['revision']; show={k:v for k,v in s.items() if k!='revision'}
  settings=json.dumps(dict(experiment=r['id'],run=t['id'],settings=show,seed=t['seed'],repeat=t['round']),ensure_ascii=False,indent=1)+'\n'
  overlay={'aihub-trial/settings.json':_file(c,host,settings),'aihub-trial/settings.sh':_file(c,host,_shell(show,t['seed'],t['round'])),'aihub-trial/run.py':_file(c,host,XP_HELPER)}
  job=dict(run=t['id'],check=w['check'],image=r['frozen'].get('image') or w['image'],network=w['network'],timeout=w['minutes'],commands=r['frozen'].get('commands') or '',overlay=overlay)
  ref=_tasks._queue(c,r['project'],host,'maint_test',json.dumps(job,separators=(',',':')),rev,'experiment')
  _sent(c,r,t,ref,xp_who(r['plan'],r['frozen'],s),dict(revision=rev,computer=_label(c,host)),now)
def xp_numbers(d,want):
 """The measures a program printed: each name, also one inside an object as a.b; a yes or no counts 1 or 0. What is no number is left out."""
 out={}
 for name in want:
  v=d.get(name)
  if v is None:
   v=d
   for part in name.split('.'): v=v.get(part) if isinstance(v,dict) else None
  if isinstance(v,bool): v=int(v)
  if isinstance(v,(int,float)) and math.isfinite(v): out[name]=v
 return out
def xp_last_json(text):
 for line in reversed((text or '').splitlines()):
  line=line.strip()
  if line.startswith('{') and line.endswith('}'):
   try: d=json.loads(line)
   except ValueError: continue
   if isinstance(d,dict): return d
 return None
def _command_back(c,task,status,text):
 """tasks_report, in its own transaction: what a computer says about a run."""
 if task['kind']!='maint_test' or task['created_by']!='experiment': return None
 t=c.execute("SELECT * FROM exp_trials WHERE ref=? AND state IN ('sent','running')",(task['id'],)).fetchone()
 if not t: return None
 from hubstore.maint_tests import REPORT_RE
 r=xp_row(c,t['experiment']); now=time.time(); rep={}
 for m in REPORT_RE.finditer(text or ''):
  try: rep=json.loads(m.group(1))
  except ValueError: rep={}
 body=REPORT_RE.sub('',text or '').strip(); outcome=rep.get('outcome'); secs=rep.get('seconds'); secs=float(secs) if isinstance(secs,(int,float)) else None
 lines=[l.strip() for l in body.splitlines() if l.strip()]; last=' | '.join(lines[-3:]); fp=str(rep.get('commands') or '')[:64]; digest=str(rep.get('digest') or '')[:200]; facts=dict(commands=fp,image=digest)
 told=xp_last_json(body) or {}; money={k:v for k,v in xp_numbers(told,('cost','tokens')).items() if 0<=v<=1e12}; extra=dict(seconds=secs,cost=money.get('cost'),tokens=int(money['tokens']) if 'tokens' in money else None,output=body,facts=facts)
 if outcome=='passed':
  want=[m['name'] for m in r['plan']['measures']]; vals=xp_numbers(told,want); none=[n for n in want if n not in vals]
  if len(none)==len(want): _finish(c,r,t,'failed','It ended well, but no line of its output is JSON with '+' or '.join(none)+(f'. It ended with: {_cut(lines[-1],160)}' if lines else ''),now,**extra)
  else: _finish(c,r,t,'done','' if not none else 'Not in its result: '+', '.join(none),now,vals=vals,**extra)
 elif outcome in ('failed','timed_out'): _finish(c,r,t,'failed',f"It took longer than {r['plan']['what']['minutes']} minutes" if outcome=='timed_out' else 'It ended with an error: '+last,now,**extra)
 elif outcome=='changed': _finish(c,r,t,'lost',f"Stop: The commands of {r['plan']['what']['check']} on that computer are not the ones this experiment started with, so the runs could not be compared. Put them back, or copy the experiment.",now,**extra)
 elif outcome=='skipped': _finish(c,r,t,'lost','Stop: '+(last or 'That computer did not run it'),now,**extra)
 else: _finish(c,r,t,'lost','That computer needs a newer client: aihub.py update' if 'Unknown task kind' in (text or '') else last or 'The computer gave no result',now,**extra)
 if outcome in ('passed','failed','timed_out') and (fp and not r['frozen'].get('commands') or digest and not r['frozen'].get('image')):   # what the first run used holds for all of them
  f=dict(r['frozen'])
  if fp and not f.get('commands'): f['commands']=fp
  if '@sha256:' in digest and not f.get('image'): f['image']=digest
  c.execute('UPDATE experiments SET frozen=? WHERE id=?',(json.dumps(f,ensure_ascii=False),r['id']))
 return xp_wake
_tasks.REPORTED.append(_command_back)
def _look_command(r,t,now):
 limit=r['plan']['what']['minutes']*60
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=c.execute("SELECT * FROM exp_trials WHERE id=? AND state IN ('sent','running')",(t['id'],)).fetchone()
  if not t: return False
  k=c.execute('SELECT * FROM tasks WHERE id=?',(t['ref'],)).fetchone()
  if not k: _finish(c,r,t,'lost','It was lost on the way (the hub was restored, or its task is gone)',now); return True
  if k['status']=='running':
   if t['state']=='sent': c.execute("UPDATE exp_trials SET state='running',started=? WHERE id=?",(k['claimed'] or now,t['id'])); return True
   if now-(t['started'] or now)>limit+XP_LOST:
    c.execute("UPDATE tasks SET status='failed',finished=?,result='No answer in time' WHERE id=? AND status='running'",(now,t['ref'])); _finish(c,r,t,'lost','The computer took it and did not answer in time',now); return True
  elif k['status'] in ('pending','held'):
   if t['state']=='running': c.execute("UPDATE exp_trials SET state='sent',started=NULL WHERE id=?",(t['id'],)); return True
   if now-(t['sent'] or now)>XP_LOST:   # the computer went off before it took it: back into the row, which waits for the computer
    c.execute("UPDATE tasks SET status='skipped',finished=?,result='Nobody took it in time' WHERE id=?",(now,t['ref'])); _back(c,t); return True
  else: _command_back(c,k,k['status'],k['result'] or ''); return True
 return False

# ---- a question to a model ----
def xp_fill(text,settings):
 """The question with its settings, in one pass, so that a setting that itself says {name} stays as it is."""
 from hubstore.experiments import XP_BLANK
 return XP_BLANK.sub(lambda m: (lambda v: v if isinstance(v,str) else json.dumps(v))(settings[m.group(1)]) if m.group(1) in settings else m.group(0),text)
def _send_question(r,t,now):
 plan=r['plan']; s=xp_settings(plan,xp_combos(plan)[t['combo']]); w=r['frozen']['writers'][s['model']]; extra=None
 if w.get('tunes'): extra=dict(tune=dict(seed=t['seed'],**({'temperature':s['temperature']} if 'temperature' in s else {})))
 facts=dict(agent=w['agent'],asked=w['model'],computer=w['name'],revision=r['frozen']['revision'],seed='given' if w.get('tunes') else 'not given')
 def link(c,id):
  _sent(c,r,t,id,xp_who(plan,r['frozen'],s),facts,now)
 _texts.text_run_start(r['owner'],'web','experiment',xp_fill(plan['what']['text'],s),dict(computer=w['computer'],agent=w['agent'],model=w['model']),[r['project']],shape='json' if any(m['how']=='json' for m in plan['measures']) else '',link=link,extra=extra)
def _plain(s): return re.sub(r'^[\s"\'`*_.(]+|[\s"\'`*_.!)]+$','',' '.join(str(s).split())).casefold()
def xp_read_answer(plan,combo,text):
 """What the hub reads from an answer: ({measure: number}, [the ones it could not read])."""
 expected=next((f['levels'][combo[f['name']]]['expected'] for f in plan['factors'] if all(l['expected'] for l in f['levels'])),''); out=dict(length=len(text)); none=[]; told=None
 for m in plan['measures']:
  v=None
  if m['how']=='answer': v=None if not expected else int(_plain(text)==_plain(expected))
  elif m['how']=='has': v=None if not expected else int(bool(re.search(r'(?<!\w)'+re.escape(_plain(expected))+r'(?!\w)',' '.join(text.split()).casefold())))
  elif m['how']=='number':
   got=_NUMBER.findall(text); v=float(got[-1].replace(',','')) if got else None
  else:
   if told is None:
    a,b=text.find('{'),text.rfind('}'); told={}
    try: told=json.loads(text[a:b+1]) if 0<=a<b else {}
    except ValueError: pass
   v=xp_numbers(told if isinstance(told,dict) else {},(m['name'],)).get(m['name'])
  if v is None or not math.isfinite(v): none.append(m['name'])
  else: out[m['name']]=v
 return out,none
def _text_use(c,handoff):
 """(model, tokens, dollars or None) of a text, from the report its computer made."""
 r=c.execute("SELECT * FROM usage_tokens WHERE event=? ORDER BY at DESC LIMIT 1",('text-'+handoff,)).fetchone()
 if not r: return '',None,None
 n=r['input']+r['output']+r['cache_read']+r['cache_write']
 if r['cost'] is not None: return r['model'],n,float(r['cost'])
 p=_price(c,r['model']); return r['model'],n,(r['input']*p[0]+r['output']*p[1]+r['cache_read']*p[2]+r['cache_write']*p[3])/1e6 if p else None
def _question_back(c,run,text):
 """TEXT_DONE: a question ended, with an answer or without."""
 t=c.execute("SELECT * FROM exp_trials WHERE ref=? AND state IN ('sent','running')",(run['id'],)).fetchone()
 if not t: return
 r=xp_row(c,t['experiment']); now=time.time(); h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(run['id'],)).fetchone(); w=r['frozen']['writers'][xp_settings(r['plan'],xp_combos(r['plan'])[t['combo']])['model']]
 taken=h['claimed'] if h else None; model,tokens,cost=_text_use(c,run['id']); cost=0.0 if w['local'] or not taken else cost   # nobody took it: it cost nothing
 seconds=round(max(0,(h['finished'] or now)-taken),1) if taken else None
 more=dict(seconds=seconds,cost=cost,tokens=tokens,output=text or run['why'],facts=dict(model=model or w['model']))
 if run['state']=='stopped' and r['state']=='running': _finish(c,r,t,'failed','Somebody stopped it',now,**more)
 elif run['state']=='stopped':
  _back(c,t)
  if taken: c.execute('UPDATE exp_trials SET tries=? WHERE id=?',(json.dumps(json.loads(t['tries'])+[dict(state='stopped',why='',finished=now,cost=cost)],ensure_ascii=False),t['id']))   # it may have cost something
 elif len(text)>=_texts.TEXT_ANSWER: _finish(c,r,t,'failed',f'The answer is longer than {_texts.TEXT_ANSWER:,} characters, so its end is missing and it can\'t be read',now,**more)
 elif not text and not taken: _finish(c,r,t,'lost',run['why'] or 'No computer took it',now,**more)
 elif not text: _finish(c,r,t,'lost' if re.search(r'did not answer in time|out of usage|did not come back',run['why'] or '') else 'failed',run['why'] or 'It gave no answer',now,**more)
 else:
  vals,none=xp_read_answer(r['plan'],xp_combos(r['plan'])[t['combo']],text)
  own=[m['name'] for m in r['plan']['measures']]
  if own and len(none)==len(own): _finish(c,r,t,'failed','The answer has no '+' and no '.join(none),now,vals=vals,**more)
  else: _finish(c,r,t,'done','' if not none else 'Not in the answer: '+', '.join(none),now,vals=vals,**more)
 xp_wake()
_texts.TEXT_DONE['experiment']=_question_back
def _look_question(r,t,now):
 with connect() as c:
  _texts.text_look(c,now); h=c.execute('SELECT status,claimed FROM prompt_handoffs WHERE id=?',(t['ref'],)).fetchone()
  if h and h['status']=='claimed' and t['state']=='sent': c.execute("UPDATE exp_trials SET state='running',started=? WHERE id=? AND state='sent'",(h['claimed'],t['id'])); return True
  if not h:
   c.execute('BEGIN IMMEDIATE'); t=c.execute("SELECT * FROM exp_trials WHERE id=? AND state IN ('sent','running')",(t['id'],)).fetchone()
   if t: _finish(c,r,t,'lost','It did not come back',now)
   c.commit(); return True
 return False

# ---- a finished board task, done again ----
def _send_task(r,t,now):
 from hubstore.evals import eval_start_case
 plan=r['plan']; s=xp_settings(plan,xp_combos(plan)[t['combo']]); e=r['frozen']['entries'][s['agent']]; case=next(k for k in r['frozen']['cases'] if k['task']==s.get('task',plan['what']['tasks'][0]))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if xp_row(c,r['id'])['state']!='running': raise ValueError('It was stopped')
  if not c.execute('SELECT 1 FROM board_agents WHERE id=?',(s['agent'],)).fetchone(): raise ValueError(f"{e['label']} is not on the board's list of agents any more")
  if c.execute("UPDATE exp_trials SET state='sent',sent=?,ref=?,who=? WHERE id=? AND state='waiting'",(now,'making',xp_who(plan,r['frozen'],s),t['id'])).rowcount!=1: raise ValueError('This run was sent already')
 v=dict(entry=s['agent'],label=e['label'],prompt=xp_fill(plan['what']['text'],s),skills=[],thinking=s.get('thinking') or '')
 try: got=eval_start_case(r['id'],case,v,24,now)
 except Exception:
  with connect() as c: _back(c,t)
  raise
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); there=c.execute('SELECT state FROM experiments WHERE id=?',(r['id'],)).fetchone()
  if not there or there[0]!='running':   # stopped or deleted while its copy of the project was made
   c.execute("UPDATE board_tasks SET status='cancelled',note='The experiment was stopped',updated=? WHERE id=?",(now,got['task'])); _back(c,t); raise ValueError('It was stopped')
  c.execute('UPDATE exp_trials SET ref=?,extra=?,facts=? WHERE id=?',(got['task'],json.dumps(got),json.dumps(dict(agent=e['agent'],asked=e['model'],computer=_label(c,e['target']) if e['target'] else '',revision=case['base_revision'],seed='not given'),ensure_ascii=False),t['id']))
 from hubstore import board
 board.BOARD_WAKE.set()
def _look_task(r,t,now):
 from hubstore.evals import _score
 if t['ref']=='making':   # the hub stopped between the two: the copy it may have made expires by itself
  if now-(t['sent'] or now)>300:
   with connect() as c: _back(c,t)
   return True
  return False
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=c.execute("SELECT * FROM exp_trials WHERE id=? AND state IN ('sent','running')",(t['id'],)).fetchone()
  if not t: return False
  sc=_score(c,dict(board_task=t['ref'],state='running',score='{}')); b=c.execute('SELECT status,note,handoff,result FROM board_tasks WHERE id=?',(t['ref'],)).fetchone()
  if sc['state']=='running':
   if t['state']=='sent' and b and b['handoff']: c.execute("UPDATE exp_trials SET state='running',started=? WHERE id=?",(now,t['id'])); return True
   return False
  u=c.execute('SELECT model FROM usage_tokens WHERE session IN (SELECT handoff FROM board_attempts WHERE task=?) ORDER BY at DESC LIMIT 1',(t['ref'],)).fetchone(); facts=dict(model=u[0] if u else '')
  if sc['state']!='finished': _finish(c,r,t,'lost',(b['note'] if b else '') or 'It did not finish before its copy of the project expired',now,facts=facts); return True
  vals=dict(passed=int(sc['passed']),criteria=sc['quality'],retries=sc['retries']); more=dict(seconds=sc['seconds'],cost=sc['cost'] if sc['cost_covered'] else None,tokens=sc['tokens'],facts=facts,output=(b['result'] or '')+'\n\n'+'\n'.join(f"{x['id']}: {x['state']}. {x['evidence']}" for x in sc['criteria']))
  if sc['seconds'] is None and not sc['passed']: _finish(c,r,t,'failed',_cut(b['note'] or 'No agent finished it',300),now,**more)
  else: _finish(c,r,t,'done','',now,vals=vals,**more)
 return True
