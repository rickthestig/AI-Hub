"""Experiments (hub 1.324.0; docs/experiments.md, hubweb/experiment_ops.py, static/js/experiments.js): one question, written down first, then every combination
of the settings run several times, and results that show how much runs differ and never call a difference real too early.

This module is the plan. hubstore/experiment_runs.py sends the runs and takes what comes back, experiment_results.py makes the tables and the files,
experiment_stats.py does the arithmetic, experiments_store.py keeps it.

WHAT CAN RUN (plan.what.kind)
- command: a computer check of the project (docs/live-checks.md): commands the computer keeps itself, so the hub only names it and never sends a command. The
  settings of a run are laid into the pinned revision as files (aihub-trial/), and the last line of its output that is a JSON object holds its measures.
- question: a text for a model with no tools (hubstore/text_runs.py), with the settings filled in where it says {name}. The hub reads the measures from the answer.
- task: a finished board task with acceptance criteria that the hub can check itself, done again by an agent in a copy of the project (hubstore/evals.py).
  An evaluation compares routes once per task; this repeats them, varies more than the route, and says what the repeats allow to say.

THE PLAN: {name, question, expect, what, factors: [{name, levels: [{value, label, expected}]}], repeats, seed, measures: [{name, how, text}], main, better, failed_as,
compare, baseline, revision, limits: {usd, hours}, together}. xp_plan checks it and gives it back complete; it raises ValueError with one plain reason. At the start it is
frozen: every name in it is resolved (which computer, model, roster entry, revision, the words of each task), a fingerprint is kept, and it never changes again.
Later runs can be added and limits changed, and the log says so, because it matters for what the numbers mean.

SEEDS: run number r of every combination gets the seed plan.seed + r - 1, so two settings are compared on the same seeds. A model of one's own is given it (client
aihub-1.103.0); an agent like Claude Code takes none, and then the run says so.
Nothing starts by itself. New tables only; plain SQL (SQLite and PostgreSQL)."""
import hashlib, itertools, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.lookups import _key_person, _label, _manifest, _multi_user, project
from hubstore.maint_tests import IMAGE_RE
from hubstore.settings import NAME_RE

XP_KINDS=dict(command='A command of the project',question='A question to a model',task='A finished board task')
XP_FACTORS=6; XP_LEVELS=24; XP_COMBOS=120; XP_REPEATS=100; XP_RUNS=dict(command=1000,question=1000,task=60); XP_MEASURES=8; XP_KEEP=100
XP_TEXT=4000; XP_PROMPT=12000; XP_PLAN=200000; XP_USD=1000.0; XP_HOURS=(1,24*14); XP_MINUTES=(1,240,30); XP_TOGETHER=4
XP_NAME=re.compile(r'[a-z][a-z0-9_]{0,30}'); XP_KEY=re.compile(r'[A-Za-z_][\w.-]{0,60}'); XP_BLANK=re.compile(r'\{([a-z][a-z0-9_]{0,30})\}')
XP_HOWS=dict(answer='The answer is the expected one',has='The answer contains the expected words',number='The last number in the answer',json='A field of a JSON answer')
XP_TUNE=(1,103)   # the client that gives a model of one's own its temperature and seed
XP_OWN=dict(command=(),question=('length',),task=('passed','criteria','retries'))   # measures that are there without asking
XP_ALWAYS=('seconds','cost','tokens')
_RESERVED={'seed','repeat','run','round','state','why'}

def _words(v,what,most,need=False):
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(what+' is a text')
 v=v.replace('\r\n','\n').strip()
 if len(v)>most: raise ValueError(f'{what} is at most {most:,} characters')
 if need and not v: raise ValueError('Fill in '+what[:1].lower()+what[1:])
 return v
def _whole(v,what,low,high):
 if isinstance(v,bool) or not isinstance(v,int) or not low<=v<=high: raise ValueError(f'{what} is a whole number from {low} to {high}')
 return v

# ---- the parts of a plan ----
def _level(v,kind,name):
 """One level: {value, label, expected}. A command's values keep their kind: 0.1 is a number, true a yes or no."""
 if not isinstance(v,dict): v=dict(value=v)
 value=v.get('value')
 if isinstance(value,str):
  value=value.replace('\r\n','\n').strip()
  if len(value)>XP_TEXT: raise ValueError(f'A setting of {name} is at most {XP_TEXT:,} characters')
  if kind=='command' and re.fullmatch(r'-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|true|false',value): value=json.loads(value) if re.fullmatch(r'-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false',value) else value
 elif not isinstance(value,(int,float,bool)) or value!=value or value in (float('inf'),float('-inf')): raise ValueError(f'A setting of {name} is a text or a number')
 if value=='' : raise ValueError(f'{name} has an empty setting')
 label=_words(v.get('label'),'A label',80) or _cut(' '.join(str(value).lower().split() if isinstance(value,bool) else str(value).split()),60)
 return dict(value=value,label=label,expected=_words(v.get('expected'),'An expected answer',1000))
def _factors(given,kind):
 if not isinstance(given,list): raise ValueError('factors is a list')
 if len(given)>XP_FACTORS: raise ValueError(f'An experiment varies at most {XP_FACTORS} things')
 out=[]; seen=set()
 for f in given:
  if not isinstance(f,dict): raise ValueError('Each thing that varies has a name and settings')
  name=re.sub(r'[\s-]+','_',str(f.get('name') or '').strip().lower())
  if not name: raise ValueError('Give each thing that varies a name')
  if not XP_NAME.fullmatch(name): raise ValueError(f'"{_cut(name,40)}" is no name for something that varies: small letters, digits and _, starting with a letter')
  if name in _RESERVED: raise ValueError(f'{name} is kept by the hub. Choose another name')
  if name in seen: raise ValueError(f'{name} is there twice')
  seen.add(name); levels=f.get('levels')
  if not isinstance(levels,list) or not levels: raise ValueError(f'{name} has no settings yet')
  if len(levels)>XP_LEVELS: raise ValueError(f'{name} has more than {XP_LEVELS} settings')
  ls=[_level(v,kind,name) for v in levels]; labels=[l['label'] for l in ls]
  if len({json.dumps(l['value']) for l in ls})<len(ls): raise ValueError(f'{name} has the same setting twice')
  for i,l in enumerate(ls):   # two long texts that begin the same way
   if labels.count(l['label'])>1: l['label']=_cut(l['label'],54)+f' ({i+1})'
  out.append(dict(name=name,levels=ls))
 return out
def _hosts(c,pid,owner):
 """The computers that hold the project and that this person may use for it: on a hub for several people, their own."""
 from hubstore.maint_tests import _hosts_view
 multi=_multi_user(c); return [h for h in _hosts_view(c,pid,owner) if not multi or _key_person(c,h['key'])==owner]
def _writers(c_unused,owner,pid):
 from hubstore.text_runs import text_run_writers
 return text_run_writers(owner,[pid],sender='web',every=True)
def _what(c,pid,owner,given,factors):
 if not isinstance(given,dict) or given.get('kind') not in XP_KINDS: raise ValueError('Choose what runs')
 kind=given['kind']; names={f['name']:f for f in factors}
 if kind=='command':
  check=str(given.get('check') or '').strip(); host=str(given.get('host') or '')
  if not check: raise ValueError('Name the check that runs, as it is called on the computer')
  if not NAME_RE.fullmatch(check): raise ValueError('The name of a check has letters, digits, dot, dash and underscore only')
  if not host: raise ValueError('Choose the computer that runs it')
  if host not in {h['key'] for h in _hosts(c,pid,owner)}: raise ValueError('That computer does not hold this project, or it is not yours. In a folder there: aihub.py init')
  image=str(given.get('image') or '').strip()
  if image and (not IMAGE_RE.fullmatch(image) or '..' in image): raise ValueError('The image is a Docker image such as python:3.12-slim, in small letters')
  minutes=given.get('minutes',XP_MINUTES[2]); _whole(minutes,'The time limit of a run in minutes',XP_MINUTES[0],XP_MINUTES[1])
  if 'revision' in names:
   for l in names['revision']['levels']:
    if isinstance(l['value'],bool) or not isinstance(l['value'],int) or not c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(pid,l['value'])).fetchone(): raise ValueError(f"This project has no revision {l['value']}")
    _files(c,pid,l['value'])
  guess=given.get('usd_each')
  if guess is not None and (isinstance(guess,bool) or not isinstance(guess,(int,float)) or not 0<=guess<=XP_USD): raise ValueError('What one run costs is an amount in dollars')
  return dict(kind=kind,check=check,host=host,image=image,network=bool(given.get('network')),minutes=minutes,usd_each=guess)
 if kind=='question':
  text=_words(given.get('text'),'The question',XP_PROMPT,True); used=set(XP_BLANK.findall(text)); special={'model','temperature'}
  missing=sorted(used-set(names))
  if missing: raise ValueError(f'The question says {{{missing[0]}}}, but nothing of that name varies')
  if 'model' not in names: raise ValueError('Choose at least one model')
  idle=[n for n in names if n not in used and n not in special]
  if idle: raise ValueError(f'{idle[0]} changes nothing yet: write {{{idle[0]}}} in the question where its setting belongs')
  if 'temperature' in names:
   for l in names['temperature']['levels']:
    try: v=float(l['value'])
    except (TypeError,ValueError): v=-1
    if isinstance(l['value'],bool) or not 0<=v<=2: raise ValueError('A temperature is a number from 0 to 2')
    l['value']=v
  return dict(kind=kind,text=text)
 if owner and _multi_user(c): raise ValueError('The agents of the board work for the whole hub, so only the hub\'s own account can run board tasks again')
 tasks=given.get('tasks')
 if not isinstance(tasks,list) or not tasks or not all(isinstance(t,str) for t in tasks): raise ValueError('Choose at least one finished board task')
 tasks=list(dict.fromkeys(tasks))
 if len(tasks)>10: raise ValueError('At most 10 tasks in one experiment')
 if 'task' in names: raise ValueError('The tasks are chosen above: "task" can\'t vary once more')
 if 'agent' not in names: raise ValueError('Choose at least one agent')
 text=_words(given.get('text'),'The extra instructions',XP_TEXT); used=set(XP_BLANK.findall(text)); missing=sorted(used-set(names))
 if missing: raise ValueError(f'The extra instructions say {{{missing[0]}}}, but nothing of that name varies')
 idle=[n for n in names if n not in used and n not in ('agent','thinking')]
 if idle: raise ValueError(f'{idle[0]} changes nothing yet: write {{{idle[0]}}} in the extra instructions where its setting belongs')
 if 'thinking' in names and any(l['value'] not in ('set','low','medium','high','highest') for l in names['thinking']['levels']): raise ValueError('thinking is low, medium, high, highest or set')
 return dict(kind=kind,tasks=tasks,text=text)
def _files(c,pid,rev):
 try: return _manifest(c,pid,rev)
 except ValueError: raise ValueError(f'The files of revision {rev} are not kept any more') from None
def _measures(given,kind,factors):
 if given is None: given=[]
 if not isinstance(given,list): raise ValueError('measures is a list')
 if len(given)>XP_MEASURES: raise ValueError(f'At most {XP_MEASURES} measures')
 if kind=='task': return []
 out=[]; seen=set(XP_ALWAYS)|set(XP_OWN[kind]); expected=any(all(l['expected'] for l in f['levels']) for f in factors)
 for m in given:
  name=str((m or {}).get('name') or '').strip() if isinstance(m,dict) else ''
  if not name: raise ValueError('Give each measure a name')
  if not XP_KEY.fullmatch(name): raise ValueError(f'"{_cut(name,40)}" is no name for a measure: letters, digits, dot, dash and _')
  if name in seen: raise ValueError(f'{name} is measured already')
  seen.add(name); how='json' if kind=='command' else m.get('how') or 'answer'
  if how not in XP_HOWS: raise ValueError('how is answer, has, number or json')
  if how in ('answer','has') and not expected: raise ValueError(f'{name} needs an expected answer behind every setting of one thing that varies, as in "2 + 2 => 4"')
  out.append(dict(name=name,how=how))
 return out

# ---- the whole plan ----
def xp_plan(c,pid,owner,given):
 """The plan checked and complete. ValueError with one plain reason otherwise."""
 if not isinstance(given,dict): raise ValueError('plan is an object')
 name=' '.join(_words(given.get('name'),'The name',100).split()); question=_words(given.get('question'),'What you want to know',1000,True)
 if not name: name=_cut(question,60)
 kind=(given.get('what') or {}).get('kind') if isinstance(given.get('what'),dict) else None
 if kind not in XP_KINDS: raise ValueError('Choose what runs')
 factors=_factors(given.get('factors') or [],kind); what=_what(c,pid,owner,given.get('what'),factors); measures=_measures(given.get('measures'),kind,factors)
 if kind=='command' and not measures: raise ValueError('Name at least one measure: a field of the JSON line your program prints at the end')
 if kind=='task' and len(what['tasks'])>1: factors=[dict(name='task',levels=[dict(value=t,label=_task_name(c,t),expected='') for t in what['tasks']])]+factors
 combos=1
 for f in factors: combos*=len(f['levels'])
 if combos>XP_COMBOS: raise ValueError(f'That is {combos:,} combinations, and an experiment has at most {XP_COMBOS}. Vary less at once')
 repeats=_whole(given.get('repeats',5),'How often each is run',1,XP_REPEATS)
 if combos*repeats>XP_RUNS[kind]: raise ValueError(f'That is {combos*repeats:,} runs, and at most {XP_RUNS[kind]:,} are possible')
 seed=_whole(given.get('seed',1),'The first seed',0,2**31-1-XP_REPEATS)
 all_=[m['name'] for m in measures]+list(XP_OWN[kind])+list(XP_ALWAYS); main=given.get('main') or all_[0]
 if main not in all_: raise ValueError(f'"{_cut(str(main),40)}" is not measured')
 better=given.get('better') or ('lower' if main in XP_ALWAYS+('retries','length') else 'higher')
 if better not in ('higher','lower'): raise ValueError('better is higher or lower')
 failed_as=given.get('failed_as') or 'out'
 if failed_as not in ('out','zero'): raise ValueError('failed_as is out or zero')
 if failed_as=='zero' and (better!='higher' or main in XP_ALWAYS): raise ValueError('A failed run can count 0 only where more is better, or failing would look like the best result')
 several=[f for f in factors if len(f['levels'])>1]; compare=given.get('compare') or ''
 if not several: compare=''
 elif compare not in {f['name'] for f in several}: compare=next((f['name'] for f in several if f['name'] in ('model','agent')),several[-1]['name'] if several[0]['name']!='task' or len(several)>1 else several[0]['name'])
 levels=next((f['levels'] for f in factors if f['name']==compare),[]); baseline=given.get('baseline') or 0
 if isinstance(baseline,bool) or not isinstance(baseline,int) or not 0<=baseline<max(1,len(levels)): baseline=0
 limits=given.get('limits') if isinstance(given.get('limits'),dict) else {}
 if kind=='question':
  from hubstore.experiment_runs import xp_fill
  from hubstore.text_runs import TEXT_PROMPT
  long=max(len(xp_fill(what['text'],xp_settings(dict(factors=factors),k))) for k in xp_combos(dict(factors=factors)))
  if long>TEXT_PROMPT: raise ValueError(f'With its longest settings the question has {long:,} characters, and at most {TEXT_PROMPT:,} can go to a model')
 rev=given.get('revision')
 if rev is not None and kind=='command': _whole(rev,'The revision',1,10**9); project(c,pid); _rev_there(c,pid,rev)
 return dict(name=name,question=question,expect=_words(given.get('expect'),'What you expect',1000),what=what,factors=factors,repeats=repeats,seed=seed,measures=measures,main=main,better=better,failed_as=failed_as,
  compare=compare,baseline=baseline,revision=rev if kind=='command' else None,limits=xp_limits(limits,kind),together=_whole(given.get('together',1),'How many at the same time',1,XP_TOGETHER) if kind=='task' else 1)
def _rev_there(c,pid,rev):
 if not c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(pid,rev)).fetchone(): raise ValueError(f'This project has no revision {rev}')
 _files(c,pid,rev)
def _task_name(c,t):
 r=c.execute('SELECT title FROM board_tasks WHERE id=?',(t,)).fetchone()
 if not r: raise ValueError('One of the tasks is not on the board any more')
 return _cut(r[0],60)
def xp_limits(given,kind):
 """{usd: dollars or None, hours}. None: no limit in dollars, said on purpose (no_usd) where runs can cost something."""
 usd=given.get('usd'); hours=_whole(given.get('hours',24),'The hours it may take',*XP_HOURS)
 if usd is None:
  if kind!='command' and not given.get('no_usd'): raise ValueError('Say how many dollars it may use, or tick that there is no limit')
 elif isinstance(usd,bool) or not isinstance(usd,(int,float)) or not 0<usd<=XP_USD: raise ValueError(f'The limit in dollars is more than 0 and at most {XP_USD:g}')
 return dict(usd=None if usd is None else float(usd),hours=hours,**({'no_usd':True} if usd is None and given.get('no_usd') else {}))
def xp_combos(plan):
 """Every combination: [{factor: index of its level}], in the plan's order."""
 names=[f['name'] for f in plan['factors']]
 return [dict(zip(names,ix)) for ix in itertools.product(*(range(len(f['levels'])) for f in plan['factors']))]
def xp_settings(plan,combo):
 """A combination in values: {factor: value}."""
 return {f['name']:f['levels'][combo[f['name']]]['value'] for f in plan['factors']}
def xp_label(plan,combo,leave=()):
 """A combination in words, without the factors that have one level only."""
 return ' · '.join(f['levels'][combo[f['name']]]['label'] for f in plan['factors'] if len(f['levels'])>1 and f['name'] not in leave)

# ---- fixing it ----
def xp_freeze(c,pid,owner,plan):
 """Everything the plan names, as it is now. {revision, computer, client, writers, entries, cases}. Kept with the plan and in its fingerprint."""
 kind=plan['what']['kind']; out=dict(revision=plan['revision'] or project(c,pid)['revision'])
 levels={f['name']:f['levels'] for f in plan['factors']}
 if kind=='command':
  if not out['revision']: raise ValueError('The project has no saved revision yet')
  t=c.execute('SELECT label,info FROM tokens WHERE id=?',(plan['what']['host'],)).fetchone(); info=_info(t['info'] or '')
  out.update(computer=t['label'],client=info.get('client',''),system=_cut(' '.join(str(info.get(k) or '') for k in ('platform','system','os') if info.get(k)),60))
 elif kind=='question':
  have={w['id']:w for w in _writers(c,owner,pid)}; out['writers']={}
  for l in levels['model']:
   w=have.get(str(l['value']))
   if not w: raise ValueError(f"{l['label']} is not there now: its computer is off, or the project's rules keep its text from it")
   if w['not_for'].get(pid): raise ValueError(f"The project's rules keep its text from {w['label']}: {w['not_for'][pid]}")
   if 'temperature' in levels and not w.get('tunes'): raise ValueError(f"{w['label']} can't be told a temperature"+(': its computer needs aihub-1.103.0 (aihub.py update)' if w['local'] and w['agent'] not in ('claude','codex','opencode') else '. Only a model that runs on a computer of yours can'))
   out['writers'][w['id']]={k:w.get(k) for k in ('computer','name','agent','agent_name','model','local','label','tunes')}
 else:
  from hubstore.evals import _case
  out['entries']={}; out['cases']=[_case(c,t,i+1) for i,t in enumerate(plan['what']['tasks'])]
  for k in out['cases']:
   if k['project']!=pid: raise ValueError(f"\"{_cut(k['title'],60)}\" belongs to another project")
  for l in levels['agent']:
   a=c.execute('SELECT * FROM board_agents WHERE id=?',(str(l['value']),)).fetchone()
   if not a: raise ValueError(f"{l['label']} is not on the board's list of agents any more")
   if a['agent'].endswith('-cloud'): raise ValueError(f"{l['label']} is a cloud agent: it works from GitHub, not from a copy on the hub")
   out['entries'][a['id']]=dict(label=a['label'] or a['agent'],agent=a['agent'],model=a['model'] or '',target=a['target'])
 return out
def xp_fingerprint(plan,frozen):
 return hashlib.sha256(json.dumps([{k:v for k,v in plan.items() if k!='limits'},frozen],sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]

# ---- what it may take ----
def _median(v):
 v=sorted(v); n=len(v); return None if not n else v[n//2] if n%2 else (v[n//2-1]+v[n//2])/2
def _price(c,model):
 from hubstore.usage_cost import _price_for, _prices
 p=_price_for(_prices(c),model,{}) if model else None; return p[1] if p else None
def xp_guess(c,pid,plan,frozen):
 """What all the runs may cost and take: {usd, seconds, from, unknown: [who]}. From earlier runs of the same kind where there are any. usd is None when a part of it is not known:
 then the first runs tell, and nothing is made up."""
 kind=plan['what']['kind']; usd=0.0; seconds=0.0; basis=set(); unknown=set(); timed=True; cache={}
 for combo in xp_combos(plan):
  s=xp_settings(plan,combo); who=xp_who(plan,frozen,s)
  if who not in cache:
   rows=c.execute("SELECT cost,seconds FROM exp_trials WHERE who=? AND state='done' ORDER BY finished DESC LIMIT 40",(who,)).fetchall()
   cost,secs=_median([r[0] for r in rows if r[0] is not None]),_median([r[1] for r in rows if r[1] is not None])
   if cost is not None: basis.add('earlier runs')
   elif kind=='command':
    cost=plan['what']['usd_each']
    if cost is not None: basis.add('what you say a run costs')
   elif kind=='question': cost,why=_guess_text(c,plan,frozen['writers'][s['model']]); basis|={why} if cost is not None else set()
   cache[who]=(cost,secs)
  cost,secs=cache[who]
  if cost is None: unknown.add(who.split('|')[-1] if kind=='command' else frozen['writers'][s['model']]['label'] if kind=='question' else frozen['entries'][s['agent']]['label'])
  else: usd+=cost*plan['repeats']
  if secs is None: timed=False
  else: seconds+=secs*plan['repeats']
 return dict(usd=None if unknown else round(usd,6),seconds=round(seconds/plan['together']) if timed else None,basis=sorted(basis),unknown=sorted(unknown))
def _guess_text(c,plan,w):
 """What one answer of this writer costs: from its last texts, else from the length of the question and 400 tokens of answer."""
 if w['local']: return 0.0,'your own model costs nothing'
 rows=c.execute("SELECT model,input,output,cache_read,cache_write FROM usage_tokens WHERE event LIKE 'text-%' AND agent=? ORDER BY at DESC LIMIT 30",(w['agent'],)).fetchall(); costs=[]
 for r in rows:
  p=_price(c,r['model']) if not w['model'] or w['model'] in r['model'] else None
  if p: costs.append((r['input']*p[0]+r['output']*p[1]+r['cache_read']*p[2]+r['cache_write']*p[3])/1e6)
 if costs: return _median(costs),'what earlier texts of this agent used'
 p=_price(c,w['model'])
 return ((len(plan['what']['text'])/4+300)*p[0]+400*p[1])/1e6 if p else None,'the length of the question and an answer of about 300 words'
def xp_who(plan,frozen,settings):
 """What a run's cost and time are remembered under: the check on its computer, the writer, or the roster entry."""
 k=plan['what']['kind']
 return f"command|{plan['what']['host']}|{plan['what']['check']}" if k=='command' else 'question|'+settings['model'] if k=='question' else 'task|'+settings['agent']

# ---- drafts ----
def xp_row(c,id,pid=None):
 r=c.execute('SELECT * FROM experiments WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r or (pid and r['project']!=pid): raise ValueError('No such experiment')
 return dict(r,**{k:json.loads(r[k]) for k in ('plan','frozen','limits','log')})
def xp_choices(owner,pid):
 """What an experiment of this project can use now: {computers, checks, writers, agents, tasks, revision}."""
 from hubstore.acceptance import ac_criteria
 from hubstore.evals import EV_AUTO
 with connect() as c:
  p=project(c,pid); hosts=_hosts(c,pid,owner)
  seen={r[0] for r in c.execute("SELECT name FROM tasks WHERE project=? AND kind='check'",(pid,))}|{r[0] for r in c.execute('SELECT check_name FROM mt_schedules WHERE project=?',(pid,))}
  for r in c.execute('SELECT plan FROM experiments WHERE project=?',(pid,)): seen.add((json.loads(r[0]).get('what') or {}).get('check') or '')
  agents=[dict(id=r['id'],label=' · '.join(x for x in (r['label'] or r['agent'],r['model']) if x)) for r in c.execute('SELECT * FROM board_agents ORDER BY label,agent') if not r['agent'].endswith('-cloud')]
  tasks=[]
  for t in c.execute("SELECT id,title,finished FROM board_tasks WHERE project=? AND kind='task' AND status='done' ORDER BY finished DESC LIMIT 200",(pid,)).fetchall():
   if any(x['kind'] in EV_AUTO for x in ac_criteria(c,t['id'])): tasks.append(dict(id=t['id'],title=t['title'],finished=t['finished']))
 ws=[{k:w.get(k) for k in ('id','label','local','agent','tunes')} for w in _writers(None,owner,pid) if not w['not_for'].get(pid)]
 return dict(project=pid,revision=p['revision'],kinds=[dict(id=k,title=v) for k,v in XP_KINDS.items()],computers=hosts,checks=sorted(x for x in seen if x and NAME_RE.fullmatch(x)),writers=ws,agents=agents,tasks=tasks,
  hows=[dict(id=k,title=v) for k,v in XP_HOWS.items()],limits=dict(factors=XP_FACTORS,levels=XP_LEVELS,combos=XP_COMBOS,repeats=XP_REPEATS))
def xp_check(owner,pid,plan):
 """What this plan would run, before anything does: {ok, problem} or {ok, runs, combinations, repeats, guess, notes, plan}. Saves and sends nothing."""
 from hubstore.experiment_stats import XS_ENOUGH, xs_least
 with connect() as c:
  project(c,pid)
  try: p=xp_plan(c,pid,owner,plan); f=xp_freeze(c,pid,owner,p)
  except ValueError as e: return dict(ok=False,problem=str(e))
  combos=xp_combos(p); g=xp_guess(c,pid,p,f); notes=[]
 kind=p['what']['kind']; side=len(combos)//max(1,len(next((x['levels'] for x in p['factors'] if x['name']==p['compare']),[1])))*p['repeats']
 if p['compare']:
  others=len(next(x['levels'] for x in p['factors'] if x['name']==p['compare']))-1; strata=side//p['repeats']; least=xs_least([([0]*p['repeats'],[0]*p['repeats'])]*strata)*others
  if side<XS_ENOUGH or least>=0.05: notes.append(f"With {side} run{'' if side==1 else 's'} of each setting no difference can be told from chance. Run each more often, at least {XS_ENOUGH} per setting.")
 elif len(combos)==1: notes.append('Nothing varies: this shows only how much one setting differs from run to run.')
 if kind=='question' and any(not w['tunes'] for w in f['writers'].values()): notes.append('Seeds are written down, but '+', '.join(sorted({w['agent_name'] for w in f['writers'].values() if not w['tunes']}))+' can\'t be given one: the same run can come out differently.')
 if kind=='command':
  if p['limits']['usd'] and p['what']['usd_each'] is None: notes.append('The limit in dollars works only when your program says what a run cost: a field "cost" in its JSON line.')
  if not p['what']['image']: notes.append('No image: the command runs directly on the computer, not isolated.')
 if p['limits']['usd'] and g['usd'] is not None and g['usd']>p['limits']['usd']: notes.append(f"It would stop early: about ${g['usd']:.2f} is needed and ${p['limits']['usd']:.2f} is the limit.")
 return dict(ok=True,problem='',plan=p,runs=len(combos)*p['repeats'],combinations=len(combos),each=side,guess=g,notes=notes,revision=f['revision'])
def xp_save(owner,pid,plan,id=''):
 """Keep a draft, also an unfinished one. Returns its id."""
 if not isinstance(plan,dict): raise ValueError('plan is an object')
 text=json.dumps(plan,ensure_ascii=False)
 if len(text)>XP_PLAN: raise ValueError('The plan is too long')
 name=_cut(' '.join(str(plan.get('name') or plan.get('question') or '').split()),100) or 'Untitled experiment'; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,pid)
  if id:
   r=xp_row(c,id,pid)
   if r['state']!='draft': raise ValueError('It has started, so its plan stays as it is. Copy it to change something')
   c.execute('UPDATE experiments SET name=?,plan=?,owner=?,updated=? WHERE id=?',(name,text,owner,now,id))
  else:
   if c.execute('SELECT count(*) FROM experiments WHERE project=?',(pid,)).fetchone()[0]>=XP_KEEP: raise ValueError(f'A project keeps at most {XP_KEEP} experiments. Export and delete an old one first')
   id='xp_'+secrets.token_hex(8); c.execute("INSERT INTO experiments(id,project,owner,name,state,plan,created,updated) VALUES(?,?,?,?,'draft',?,?,?)",(id,pid,owner,name,text,now,now))
 return id
def xp_copy(owner,id):
 """A new draft with the same plan, and its revision, so that it can be run again as it was or changed."""
 with connect() as c: r=xp_row(c,id)
 plan=dict(r['plan'],name=_cut(r['name'],92)+' (copy)')
 if r['state']!='draft':
  plan['limits']={k:v for k,v in r['limits'].items() if k in ('usd','hours','no_usd')}
  if plan['what']['kind']=='command': plan['revision']=r['frozen'].get('revision')
  if plan['what']['kind']=='task': plan['factors']=[f for f in plan['factors'] if f['name']!='task']
 return xp_save(owner,r['project'],plan)
