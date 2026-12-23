"""Setup discovery and the routing preview (hub 1.142.0, docs/setup-discovery.md, static/js/setup-discovery.js): the first milestone of the
generalization plan (docs/generalization-plan.md). Settings, General, Setup shows, read-only, what this hub can use for AI work and where each
kind of work would go now, so a person can finish setting up without editing code and see why a route was picked or skipped.

Two parts:
- the collector (_collect) reads the hub's own records into one inventory: the computers whose AI Hub client reports to it (listening, uptime,
  client version, CPUs, memory, GPU when reported, Docker readiness), the agents and models each reports (can run unattended, out of usage,
  usage left), the board's leaders (backend, model, whether a key is stored: never the key), the board's roster and its settings. It uses the
  board's own read-only helpers (hubstore/board.py), so the hub's records are read the same way the board reads them;
- the evaluator (evaluate) turns an inventory into each route's states (installed, reachable, authenticated, permitted, ready: true, false or
  null for not known, each with a reason), the setup checklist and, per kind of work (delegation, simple work, complex work, review,
  summaries, documentation), the route that wins, the ones skipped and why, the fallback order and where the data goes (stays on a computer,
  goes to a server on your network, or goes to a cloud service). It reads nothing but the inventory, so the same code runs on the live hub and
  on the synthetic setups (FIXTURES: no AI, local CPU, GPU host, cloud only, mixed) that the screen and the tests use.

Live, the preview also asks the board itself who it would pick now (_leader_pick, _pick) and says whether the preview agrees: a disagreement is
the plan's "mistaken readiness" measure, and the board's own pick is the one shown. Nothing here makes a network request, probes a provider,
starts a task, writes to the database or changes a setting: an API leader is "not tested" until a person presses Test on the board. Installs,
model downloads and driver changes are not offered here; later steps keep them behind the owner's confirmation (docs/setup-discovery.md)."""
import copy, ipaddress, json, time
from urllib.parse import urlsplit
from hubstore.db import connect

ROLES=(('delegation','Delegation','Breaks an item into tasks and hands them out: the board\'s leader, then its fallback.'),
 ('simple','Simple work','Ordinary board tasks: the worker agents on the board\'s roster.'),
 ('complex','Complex work','Bigger tasks and full README runs: the supervisor agents on the roster.'),
 ('review','Review','Checks finished work before it lands, as the board\'s review setting says.'),
 ('summaries','Summaries','Project start pages and their "where the work stands" text: written by the hub itself, no AI.'),
 ('documentation','Documentation','README refreshes: a worker refreshes, a supervisor does a full run.'))
DESTINATIONS=dict(local='stays on that computer',network='goes to a server on your network',cloud='goes to the agent\'s cloud service',none='no data leaves the hub')
LOCAL_AGENTS=('ollama','llama.cpp','llamacpp','lmstudio','localai','vllm','llamafile')
LOCAL_MODEL_PREFIXES=('ollama/','lmstudio/','llama.cpp/','llamacpp/','local/','vllm/')
PREVIEW_TASK='setup-preview'   # the made-up task id the board is asked about: never saved
MAX_MACHINES=200; MAX_ROSTER=200; MAX_MODELS=40
STATE_KEYS=('installed','reachable','authenticated','permitted','ready')

# ---- where the data goes ----
def _private_host(host):
 host=(host or '').strip('[]').lower()
 if not host: return False
 if host=='localhost' or host.endswith('.local') or host.endswith('.internal') or host.endswith('.lan') or '.' not in host: return True
 try: ip=ipaddress.ip_address(host)
 except ValueError: return False
 return ip.is_private or ip.is_loopback or ip.is_link_local
def destination(agent='',model='',base_url=''):
 """Where a route sends the work's text: local (the agent runs a model on that computer), network (a server on a private address) or cloud."""
 if base_url:
  try: host=urlsplit(base_url).hostname or ''
  except ValueError: host=''
  return 'network' if _private_host(host) else 'cloud'
 a=(agent or '').lower(); m=(model or '').lower()
 if a in ('codex-cloud','claude-cloud'): return 'cloud'   # 1.247.0: whatever its model is called (hubstore/cloud_agents.py)
 if a in LOCAL_AGENTS or m.startswith(LOCAL_MODEL_PREFIXES): return 'local'
 return 'cloud'
def _host(url):
 try: p=urlsplit(url or '')
 except ValueError: return ''
 return (p.hostname or '')+(f':{p.port}' if p.port else '') if p.hostname else ''

# ---- hardware ----
def hardware_fit(m):
 """What a computer's own hardware suits, from what its client reports: (fit, words). Advice only: nothing is installed or changed."""
 gpu=m.get('gpu'); mem=m.get('memory_mb'); cpus=m.get('cpus')
 if gpu and gpu.get('shared'):   # Apple silicon: the GPU uses the computer's own memory
  if (mem or 0)>=16384: return 'gpu',f"{gpu.get('name') or 'Its GPU'} shares its {round(mem/1024)} GB of memory: mid-sized local models run well"
  return 'small_gpu',f"{gpu.get('name') or 'Its GPU'} shares {round(mem/1024) if mem else 'little'} GB of memory: small local models only"
 if gpu and (gpu.get('vram_mb') or 0)>=8000: return 'gpu',f"its GPU ({gpu.get('name') or 'reported'}, {round(gpu['vram_mb']/1024)} GB) can run mid-sized local models"
 if gpu: return 'small_gpu',f"its GPU ({gpu.get('name') or 'reported'}) has little memory: small local models only"
 if mem is None: return 'unknown','its client has not reported its hardware (an AI Hub client with Docker work reports CPUs and memory)'
 if mem>=16384 and (cpus or 0)>=8: return 'cpu',f'{cpus} CPUs and {round(mem/1024)} GB of memory: small local models run slowly on the CPU; cloud agents suit it better'
 if mem>=8192: return 'light','enough memory for very small local models only; cloud agents suit it better'
 return 'thin','too little memory for local models; use cloud agents or another computer'

def size_advice(m):
 """Which local model sizes this computer suits, from its own GPU or memory (1.145.0, plan section 2). Advice only: it downloads nothing and
 prefers a runtime the computer already has; a 4-bit model needs about 0.6 GB per billion parameters plus room for its context."""
 gpu=m.get('gpu') or {}; mem=m.get('memory_mb')
 room=(gpu.get('vram_mb') or 0) if gpu and not gpu.get('shared') else (int(mem*0.6) if gpu and gpu.get('shared') and mem else 0)
 if room>=40000: return 'up to about 70B models at 4-bit on its GPU'
 if room>=20000: return 'up to about 32B models at 4-bit on its GPU'
 if room>=10000: return 'up to about 14B models at 4-bit on its GPU'
 if room>=6000: return 'about 7B to 8B models at 4-bit on its GPU'
 if room: return 'only 3B to 4B models on its GPU'
 if mem is None: return ''
 if mem>=32768: return 'about 7B to 8B models on the CPU, slowly; better for summaries than for code'
 if mem>=16384: return '3B to 4B models on the CPU, for summaries and sorting'
 return 'no local model: use a cloud agent or another computer'
def _gpu_from_found(m):
 """The computer's biggest GPU from what it found, in the shape hardware_fit reads; a found GPU is a fact the client saw, not a route."""
 gpus=(m.get('found') or {}).get('gpus') or []
 if not gpus or m.get('gpu'): return
 g=max(gpus,key=lambda g:(g.get('memory_mb') or 0))
 m['gpu']=dict(name=g.get('name',''),vram_mb=g.get('memory_mb'),vendor=g.get('vendor',''),shared=bool(g.get('shared')),count=len(gpus))
def _found_notes(m,inv):
 """For one computer: each model service it found, whether a route already uses it, and what to do next. Finding a service turns nothing on."""
 f=m.get('found') or {}; out=[]
 used=[e for e in inv.get('roster') or [] if e.get('target') in ({m['id']}|set(m.get('keys') or ())) or e.get('target')=='*']
 for sv in f.get('services') or []:
  k=sv['kind']; prefix={'ollama':'ollama','lm-studio':'lmstudio','llama.cpp':'llama','vllm':'vllm'}[k]
  uses=any(e.get('agent')==k or (e.get('model') or '').lower().startswith(prefix) for e in used)
  models=sv.get('models') or []
  text=f"{k} answers on this computer (port {sv['port']})"+(f" with {len(models)} model{'s' if len(models)!=1 else ''}: "+', '.join(models[:4])+(' ...' if len(models)>4 else '') if models else ' with no model yet')
  t=next((t for t in m.get('tests') or [] if t['kind']==k),None)
  out.append(dict(kind=k,port=sv['port'],models=models,used=uses,text=text,test=t,ready=bool(t and t.get('ok')),
   action='' if uses else (f"Board, Sub agents: add an OpenCode worker on this computer with one of these models, so work can stay here" if models else
    (f"Get a model below (Details, then Download), or pull one into {k} yourself" if k=='ollama' else f"Pull a model into {k} on this computer yourself, then it shows here"))))
 return out
# ---- the collector (live) ----
def _first(ms,seen=None):
 """The MAX_MACHINES computers to show: listening ones first, then the most recently seen (1.145.0: before, the oldest keys filled the cap).
 seen: {computer id: last check-in time}, finer than seen_ago's whole seconds."""
 seen=seen or {}
 return sorted(ms,key=lambda m:(not m.get('listening'),-seen.get(m['id'],-(m['seen_ago'] if m.get('seen_ago') is not None else 1e12)),m['id']))[:MAX_MACHINES]

def _collect(project=''):
 """The live inventory and the board's own picks, read from the hub's records. Read-only: no writes, no requests."""
 from hubstore import board as b
 now=time.time()
 with connect() as c:
  s=b._settings(c); receivers,o=b._receivers(c,now); levels=b._levels(c,now); uptimes=b._uptimes(c,now)
  entries=b._entries(c); load=b._load(c); tload=b._tload(c); ranks=b._ranks(c); clients=b._clients(c)
  from hubstore import setup_found as sf
  found=sf.found_by_key(c,now); look=sf._look_on(c); tests=sf.tests_by_key(c,now)
  from hubstore import setup_models as sm   # 1.147.0: model jobs, models the hub downloaded and limits per computer
  jobs=sm.jobs_by_key(c,now); managed=sm.managed_by_key(c); limits=sm.limits_by_computer(c)
  reports={}
  for dev,observed,rep in c.execute('SELECT device,observed,report FROM worker_status'):
   try: d=json.loads(rep)
   except ValueError: continue
   if not 0<=now-observed<=240: d=dict(d,ready=False,reason='stale')
   reports[dev]=d
  machines={}; seen={}; here={}; newest={}; last={k:t for k,t in c.execute('SELECT id,last_seen FROM tokens')}   # last: any contact, as Connect devices says it (1.258.1)
  for x in receivers:
   if x['expired']: continue
   tgt=x['pc'] or x['id']
   m=machines.get(tgt)
   if m is None:
    m=machines[tgt]=dict(id=tgt,label=b._target_label(c,tgt),kind='app' if x['app'] else 'computer',listening=False,seen_ago=None,
     uptime=b._uptime_of(uptimes,receivers,tgt),client='',cpus=None,memory_mb=None,gpu=None,docker=None,restricted=False,owner=bool(b._owners(c,tgt)),
     routing_off=False,keys=[],agents={},found=None)
   m['keys'].append(x['id'])
   m['listening']=m['listening'] or bool(x['app']) or b._listens(x,o,now)
   if x['seen']: seen[tgt]=max(seen.get(tgt,0),x['seen']); m['seen_ago']=min(m['seen_ago'] if m['seen_ago'] is not None else 1e12,max(0,int(now-x['seen'])))
   at=last.get(x['id']) or 0; here[tgt]=max(here.get(tgt,0),at); has=clients.get(x['id'],'')
   if has and at>=newest.get(tgt,0): m['client']=has; newest[tgt]=at   # 1.258.1: of two clients the one that was here last, not the first one found
   m['restricted']=m['restricted'] or x['restricted']; m['routing_off']=m['routing_off'] or x['mode']=='off'
   r=reports.get(x['id'])
   f=found.get(x['id'])   # 1.144.0: what the computer found when it looked for AI on itself (hubstore/setup_found.py)
   if f and (not m.get('found') or f['observed']>m['found']['observed']): m['found']=f
   m.setdefault('tests',[]).extend(tests.get(x['id'],[]))   # 1.145.0: owners' tests of a found model
   m.setdefault('jobs',[]).extend(jobs.get(x['id'],[])); m.setdefault('managed',[]).extend(managed.get(x['id'],[]))
   if r:
    m['cpus']=r.get('cpus'); m['memory_mb']=r.get('memory_mb')
    m['docker']=dict(ready=bool(r.get('ready')),reason=r.get('reason',''),profiles=r.get('profiles') or [],opencode_stack=bool(r.get('opencode_stack')))
   for a in x['agents']:
    g=m['agents'].setdefault(a,dict(agent=a,models=[],unattended=None,spent=False,left=None))
    g['models']+=[v for v in ((x.get('models') or {}).get(a) or []) if v not in g['models']]
    if x.get('unattended') is not None: g['unattended']=bool(g['unattended']) or a in x['unattended']
    g['spent']=g['spent'] or a in x['spent']
    vals=[v[0] for k in {tgt,x['id']} for ag in (a,'') for v in levels.get((k,ag),[])]
    if vals: g['left']=min(vals+([g['left']] if g['left'] is not None else []))
  for m in machines.values():
   if not m['listening'] and here.get(m['id'],0)>seen.get(m['id'],0): seen[m['id']]=here[m['id']]; m['seen_ago']=max(0,int(now-here[m['id']]))   # 1.258.1: it no longer listens for work, but was here since
   f=m.get('found')
   if f:
    m['found']={k:f.get(k) for k in ('gpus','gpu_containers','services','os','arch','age','stale','cpus','memory_mb','disk_free_gb')}
    if m['cpus'] is None: m['cpus']=f.get('cpus')   # 1.145.0: the computer's own size, when no Docker report gave it
    if m['memory_mb'] is None: m['memory_mb']=f.get('memory_mb')
    _gpu_from_found(m)
   m['tests']=sorted(m.get('tests') or [],key=lambda t:t['asked_ago'])[:10]
   m['jobs']=sorted(m.get('jobs') or [],key=lambda j:j['asked_ago'])[:10]
   m['limits']=limits.get(m['id']) or sm._limits_row(c,'')
  from hubstore import route_rules as rr   # 1.149.0: the owner's routing rules for this project (or the hub's), with today's usage
  hub_rules,proj_rules=rr._read(c,'hub'),(rr._read(c,'project:'+project) if project else rr._blank())
  eff,conflicts=rr.effective(hub_rules,proj_rules)
  rules=dict(effective=eff,conflicts=conflicts,today=rr.preview_usage(c,project,now,hub_rules,eff),set=bool(any(hub_rules.values()) or any(proj_rules.values())))
  inv=dict(source='live',multi_user=bool(b._multi_user(c)),look=look,rules=rules,
   machines=[dict(m,agents=sorted(({**g,'models':g['models'][:MAX_MODELS]} for g in m['agents'].values()),key=lambda g:g['agent'])) for m in _first(machines.values(),seen)],
   machines_hidden=max(0,len(machines)-MAX_MACHINES),
   leaders={w:dict(backend=s[w]['backend'],host=_host(s[w]['base_url']),model=s[w]['model'],computer=s[w]['computer'],agent=s[w]['agent'],
     computer_model=s[w]['computer_model'],key_stored=bool(b._key_stored(c,w))) for w in b.LEADERS},
   roster=[dict(id=e['id'],label=e['label'],tier=e['tier'],target='*' if e['target']==b.ANY else e['target'],agent=e['agent'],model=e['model'],projects=b._json(e['projects'],[]),
     max_parallel=e['max_parallel'],busy=load.get(e['id'],0),rank=ranks.get(e['id'])) for e in entries][:MAX_ROSTER],
   settings={k:s[k] for k in ('running','review','leader_order','pick_by','min_left','usually_on','mostly_online','any_agent','failover')})
  board={}
  t=dict(id=PREVIEW_TASK,product='',project=project or '',size='small',avoid='[]')
  try:
   if any(s[w]['backend']!='none' for w in b.LEADERS):
    w,e=b._leader_pick(c,s,t,receivers,o,uptimes,now)
    board['delegation']=dict(leader=w,target=(e or {}).get('target','') if w else '',agent=(e or {}).get('agent','') if w else '',why='' if w else e)
   for tier,role in (('worker','simple'),('strong','complex')):
    t=dict(t,size='big' if tier=='strong' else 'small')   # 1.149.0: the routing rules tell simple from complex work by the task's size
    e,why=b._pick(c,t,tier,entries,receivers,o,levels,load,s,now,ranks=ranks,uptimes=uptimes,tload=tload)
    board[role]=dict(entry=(e or {}).get('id',''),target=(e or {}).get('target',''),agent=(e or {}).get('agent',''),why=why)
  except Exception as ex:   # the preview stays up when the board can't answer; it says so
   board['error']=type(ex).__name__
 return inv,board

# ---- the evaluator (pure) ----
def _state(v,why=''): return dict(value=v,why=why)
def _agents_of(m): return {g['agent']:g for g in m.get('agents') or []}
def _model_ok(g,model):
 if not model or not g.get('models'): return True
 want=model.lower().replace(' ','').replace('-','')
 return any(want in v.lower().replace(' ','').replace('-','') or v.lower().replace(' ','').replace('-','') in want for v in g['models'])
def _check(m,agent,model,s,uptime_floor,multi,unreported_ok=False):
 """One computer and agent: (states, usage left or None, reason it can't take work or ''). unreported_ok: a computer whose client has not
 reported its agents may have it (the board's rule for its roster; a computer leader needs the agent reported)."""
 g=_agents_of(m).get(agent) if agent else None
 if agent and unreported_ok and not m.get('agents'): installed=_state(None,"its client has not reported its agents, so it may have it")
 elif agent: installed=_state(g is not None,'' if g else f'{agent} is not installed there')
 else: installed=_state(bool(m.get('agents')),'' if m.get('agents') else 'no agent installed there')
 reach_why='' if m.get('listening') else ('its AI Hub receiver is not running' if m.get('kind')!='app' else '')
 reachable=_state(bool(m.get('listening')),reach_why)
 authenticated=_state(None,'the client reports no sign-in state; an agent out of usage shows up after it runs out')
 if g and g.get('spent'): authenticated=_state(True,'it reported running out of usage, so it was signed in')
 permit=[]
 if multi and not m.get('owner',True): permit.append("another person's computer")
 if m.get('restricted'): permit.append('its key is limited to granted projects')
 if m.get('routing_off'): permit.append('routing is off there')
 if g and g.get('unattended') is False: permit.append(f'{agent} cannot run a task unattended there')
 permitted=_state(not permit,'; '.join(permit))
 why=[st['why'] for st in (installed,reachable,permitted) if st['value'] is False]
 left=g.get('left') if g else None
 if g and g.get('spent'): why.append('out of usage')
 elif left is not None and left<s.get('min_left',10): why.append('low on usage')
 if g and model and not _model_ok(g,model): why.append(f'{agent} there has no model like {model}')
 up=m.get('uptime')
 if up is not None and up*100<uptime_floor: why.append(f'on {round(up*100)}% of the time')
 ready=_state(not why,'; '.join(why))
 return dict(installed=installed,reachable=reachable,authenticated=authenticated,permitted=permitted,ready=ready),left,'; '.join(why)
def _route(**k):
 r=dict(id='',label='',kind='',machine='',agent='',model='',destination='none',states={},skipped='',last_seen=None,source='',next_action='')
 r.update(k); r['destination_text']=DESTINATIONS[r['destination']]; return r
def _leader_routes(inv):
 s=inv['settings']; out=[]
 order=[w for w in ('controller','fallback') if inv['leaders'].get(w,{}).get('backend','none')!='none']
 if s.get('leader_order')=='local_first': order.sort(key=lambda w:inv['leaders'][w]['backend']!='local')
 for w in order:
  L=inv['leaders'][w]; name='Leader' if w=='controller' else 'Fallback leader'
  if L['backend'] in ('api','local'):
   miss=[x for x,v in (('an address',L.get('host')),('a model',L.get('model'))) if not v]
   key=L['backend']=='local' or L.get('key_stored')
   if not key: miss.append('a key')
   st=dict(installed=_state(not miss[:2],'needs '+' and '.join(miss[:2]) if miss[:2] else ''),
    reachable=_state(None,'not tested: press Test in Board, Leader and settings (the preview sends nothing)'),
    authenticated=_state(True if L['backend']=='local' else bool(L.get('key_stored')),'' if key else 'no key stored'),
    permitted=_state(True),ready=_state(not miss,'needs '+', '.join(miss) if miss else ''))
   out.append(_route(id='leader:'+w,label=f"{name}: {'an API' if L['backend']=='api' else 'a local model server'} at {L.get('host') or '(no address)'}",kind=L['backend'],
    model=L.get('model',''),destination=destination(base_url='http://'+L['host'] if L.get('host') else ''),states=st,skipped=st['ready']['why'],source='board settings',
    next_action='' if not miss else 'Board, Leader and settings: add '+', '.join(miss)))
  else:
   best=None; whys=[]
   cands=[m for m in inv['machines'] if m.get('kind')!='app' and (not L.get('computer') or m['id']==L['computer'] or L['computer'] in (m.get('keys') or ()))]
   for m in cands:
    st,left,why=_check(m,L['agent'],L.get('computer_model',''),s,s.get('usually_on',80) if not L.get('computer') else 0,inv.get('multi_user'))
    if why:
     if st['installed']['value']: whys.append(f"{m['label']}: {why}")
     continue
    rank=(-(0.5 if m.get('uptime') is None else m['uptime']),m.get('seen_ago') if m.get('seen_ago') is not None else 1e12)
    if best is None or rank<best[0]: best=(rank,m,st)
   if best:
    m,st=best[1],best[2]
    out.append(_route(id='leader:'+w,label=f"{name}: {L['agent']} on {m['label']}",kind='computer',machine=m['id'],agent=L['agent'],model=L.get('computer_model',''),
     destination=destination(L['agent'],L.get('computer_model','')),states=st,last_seen=m.get('seen_ago'),source='client report'))
   else:
    why=f"no computer with {L['agent']} is listening and ready"+(' ('+'; '.join(whys[:4])+')' if whys else '')
    out.append(_route(id='leader:'+w,label=f"{name}: {L['agent']} on {'the named computer' if L.get('computer') else 'any computer that has it'}",kind='computer',agent=L['agent'],
     model=L.get('computer_model',''),destination=destination(L['agent'],L.get('computer_model','')),states=dict(ready=_state(False,why)),skipped=why,source='board settings',
     next_action=f"Install {L['agent']} on a computer that is usually on and run its AI Hub client, or pick another leader"))
 return out
def _entry_routes(inv,tier,project=''):
 s=inv['settings']; out=[]
 for e in inv['roster']:
  if e['tier']!=tier: continue
  base=dict(id=e['id'],label=e['label'] or f"{e['agent'] or 'agent'} ({tier})",agent=e['agent'],model=e.get('model',''),source='board roster',
   destination=destination(e['agent'],e.get('model','')))
  if e.get('projects') and project and project not in e['projects']:
   out.append(_route(**base,kind='entry',states=dict(permitted=_state(False,'kept to other projects'),ready=_state(False,'kept to other projects')),skipped='kept to other projects')); continue
  if e.get('busy',0)>=e.get('max_parallel',1):
   out.append(_route(**base,kind='entry',states=dict(ready=_state(False,'busy')),skipped='busy',busy=True)); continue
  ms=[m for m in inv['machines'] if m.get('kind')!='app'] if e['target']=='*' else [m for m in inv['machines'] if m['id']==e['target'] or e['target'] in (m.get('keys') or ())]
  if not ms:
   why='its key is gone or expired' if e['target']!='*' else 'no computer reports to the hub'
   out.append(_route(**base,kind='entry',states=dict(ready=_state(False,why)),skipped=why,next_action='Run the AI Hub client on a computer (client/SETUP.md)')); continue
  best=None; whys=[]
  for m in ms:
   st,left,why=_check(m,e['agent'],e.get('model',''),s,s.get('mostly_online',50),inv.get('multi_user'),unreported_ok=e['target']!='*')
   if why: whys.append(why if e['target']!='*' else f"{m['label']}: {why}"); continue
   rank=(-(50.0 if left is None else left),-(0.5 if m.get('uptime') is None else m['uptime']))
   if best is None or rank<best[0]: best=(rank,m,st,left)
  if best:
   _,m,st,left=best
   out.append(_route(**dict(base,label=base['label']+('' if e['target']!='*' else f" on {m['label']}")),kind='entry',machine=m['id'],states=st,left=left,
    rank=e.get('rank'),last_seen=m.get('seen_ago')))
  else:
   why='; '.join(dict.fromkeys(whys)) or 'not available'
   out.append(_route(**base,kind='entry',states=dict(ready=_state(False,why)),skipped=why))
 return out
def _order(routes,s):
 ready=[r for r in routes if r['states'].get('ready',{}).get('value')]
 def key(r):
  pref=r.get('rank') or 999; more=-(50.0 if r.get('left') is None else r['left'])
  return (pref,more) if s.get('pick_by','preference')=='preference' else (more,pref)
 return sorted(ready,key=key)
def _any_routes(inv):
 s=inv['settings']; best=None; whys=[]
 for m in inv['machines']:
  if m.get('kind')=='app' or not m.get('agents'): continue
  for g in m['agents']:
   if g.get('unattended') is None: continue   # an older client: the board's any-agent fallback needs aihub-1.33.0 or newer
   st,left,why=_check(m,g['agent'],'',s,s.get('mostly_online',50),inv.get('multi_user'))
   if why: whys.append(f"{g['agent']} on {m['label']}: {why}"); continue
   rank=(-(50.0 if left is None else left),-(0.5 if m.get('uptime') is None else m['uptime']),g['agent'])
   if best is None or rank<best[0]: best=(rank,m,g,st)
 if not best: return None,'; '.join(whys[:4])
 _,m,g,st=best
 return _route(id=f"any:{g['agent']}@{m['id']}",label=f"{g['agent']} on {m['label']} (any available agent)",kind='any',machine=m['id'],agent=g['agent'],
  destination=destination(g['agent']),states=st,last_seen=m.get('seen_ago'),source='client report'),''
def _tier_role(inv,tier,project=''):
 s=inv['settings']; mine=_entry_routes(inv,tier,project); other='strong' if tier=='worker' else 'worker'
 note=''
 if any(e['tier']==tier for e in inv['roster']): cands=mine
 else:
  cands=_entry_routes(inv,other,project)
  if cands: note=f"no {'worker' if tier=='worker' else 'supervisor'} is on the roster, so a {'supervisor' if tier=='worker' else 'worker'} does it"
 order=_order(cands,s); busy=any(r.get('busy') for r in cands)
 if not order and not busy and s.get('failover',True) and cands is mine:
  more=_order(_entry_routes(inv,other,project),s)
  if more: order=more; note=f"no {'worker' if tier=='worker' else 'supervisor'} can take it, so a {'supervisor' if tier=='worker' else 'worker'} takes it (failover)"
 if not order and not busy and s.get('any_agent',True):
  r,_=_any_routes(inv)
  if r: order=[r]; note='no agent on the roster can take it, so any available agent of yours takes it'
 skipped=[r for r in cands if r not in order]
 return order,skipped,note,busy
def evaluate(inv,project=''):
 """Routes, the setup checklist and the preview for each kind of work, from an inventory (live or a fixture). Pure: reads only inv."""
 inv=copy.deepcopy(inv); s=inv['settings']
 leaders=_leader_routes(inv)
 roles={}
 # delegation
 lead_ready=[r for r in leaders if r['states'].get('ready',{}).get('value')]
 if leaders:
  roles['delegation']=dict(winner=lead_ready[0] if lead_ready else None,fallbacks=lead_ready[1:],skipped=[r for r in leaders if r not in lead_ready],
   note='' if lead_ready else 'Items wait until a leader can take them')
 else:
  order,skipped,note,busy=_tier_role(inv,'strong',project)
  roles['delegation']=dict(winner=order[0] if order else None,fallbacks=order[1:],skipped=skipped,
   note='No leader is set, so a supervisor on the roster breaks items down'+(f' ({note})' if note else '')+('' if order else ', and none can take it now'))
 for role,tier in (('simple','worker'),('complex','strong')):
  order,skipped,note,busy=_tier_role(inv,tier,project)
  roles[role]=dict(winner=order[0] if order else None,fallbacks=order[1:],skipped=skipped,
   note=note or ('every agent that could take it is busy: it waits for one' if busy and not order else '' if order else 'no agent can take it now'))
 rv=s.get('review','leader')
 if rv=='off': roles['review']=dict(winner=None,fallbacks=[],skipped=[],note='Review is off: finished work lands without a check',off=True)
 else:
  src={'leader':'delegation','worker':'simple','strong':'complex'}[rv]
  who='leader' if rv=='leader' else 'worker' if rv=='worker' else 'supervisor'
  roles['review']=dict(roles[src],note=f"Review goes to the {who} ({src} route)"+('' if roles[src]['winner'] else ', and none can take it now'))
 roles['summaries']=dict(winner=_route(id='hub',label='The hub itself',kind='hub',destination='none',states={k:_state(True) for k in STATE_KEYS},source='built in'),
  fallbacks=[],skipped=[],note='Start pages are written by the hub from its own records, with no AI')
 roles['documentation']=dict(roles['simple'],note='README refreshes go to a worker; a full README run goes to a supervisor ('+
  (roles['complex']['winner']['label'] if roles['complex']['winner'] else 'none can take it now')+')')
 for k,v in roles.items(): v['ready']=bool(v.get('winner')) or bool(v.get('off'))
 checklist=_checklist(inv,leaders,roles)
 machines=[]
 for m in inv['machines']:
  fit,words=hardware_fit(m) if m.get('kind')!='app' else ('app','a connected app: it runs in its own service')
  machines.append(dict(m,fit=fit,fit_text=words,found_services=_found_notes(m,inv) if m.get('kind')!='app' else [],
   size_advice=size_advice(m) if m.get('kind')!='app' else '',
   agents=[dict(g,destination=destination(g['agent'])) for g in m.get('agents') or []]))
 view=dict(source=inv.get('source','live'),multi_user=bool(inv.get('multi_user')),machines=machines,leaders=leaders,
  roles=[dict(id=k,title=t,about=a,**roles[k]) for k,t,a in ROLES],checklist=checklist,
  complete=all(i['ok'] for i in checklist if i['required']),settings=s,look=bool(inv.get('look')),machines_hidden=inv.get('machines_hidden',0))
 if inv.get('rules'):   # 1.149.0: the owner's routing rules (hubstore/route_rules.py): routes they bar are skipped, preferences order the rest
  from hubstore import route_rules
  r=inv['rules']; route_rules.apply_to_view(view,r['effective'],r.get('today') or {},r.get('conflicts') or ())
 return view
def _checklist(inv,leaders,roles):
 comps=[m for m in inv['machines'] if m.get('kind')!='app']
 listening=[m for m in comps if m.get('listening')]
 agents=[g for m in comps for g in m.get('agents') or []]
 api=[r for r in leaders if r['kind'] in ('api','local')]
 out=[dict(id='computer',required=not api,ok=bool(listening),text='A computer runs the AI Hub client and is listening for work',
   detail=f'{len(listening)} of {len(comps)} listening' if comps else 'No computer reports to this hub yet',
   action='' if listening else 'Install and start the AI Hub client on a computer that is usually on (client/SETUP.md)'),
  dict(id='agent',required=not api,ok=bool(agents) or bool(roles['simple']['winner']),text='An AI agent is installed on a computer',
   detail=', '.join(sorted({g['agent'] for g in agents}))[:200] or ('Not reported by the client yet' if roles['simple']['winner'] else 'None reported'),
   action='' if agents or roles['simple']['winner'] else 'Install an agent such as Claude Code, Codex or OpenCode where the client runs; the client finds it by itself'),
  dict(id='leader',required=True,ok=bool(roles['delegation']['winner']),text='Someone can break items into tasks (a leader or a supervisor)',
   detail=roles['delegation']['winner']['label'] if roles['delegation']['winner'] else roles['delegation']['note'],
   action='' if roles['delegation']['winner'] else 'Board, Leader and settings: pick a leader, or put a supervisor on the roster in Board, Sub agents'),
  dict(id='worker',required=True,ok=bool(roles['simple']['winner']),text='An agent can take ordinary board tasks',
   detail=roles['simple']['winner']['label'] if roles['simple']['winner'] else roles['simple']['note'],
   action='' if roles['simple']['winner'] else 'Board, Sub agents: add a worker, or leave "any available agent" on'),
  dict(id='review',required=False,ok=roles['review']['ready'],text='Finished work gets a review',
   detail=roles['review']['note'],action='' if roles['review']['ready'] else 'Board, Leader and settings: set who reviews, once that route can take work'),
  dict(id='private',required=False,ok=any(w['destination'] in ('local','network') for r in (roles['simple'],roles['complex'],roles['delegation']) for w in [r['winner'],*r['fallbacks']] if w),
   text='Some work can stay on your own computers or network',detail='Only cloud agents can take work now' if agents or api else 'No agent yet',
   action=_private_action(inv))]
 return out
def _private_action(inv):
 unused=[(m['label'],sv['kind']) for m in inv['machines'] for sv in _found_notes(m,inv) if not sv['used'] and sv['models']]
 if unused: return f"{unused[0][1]} was found on {unused[0][0]} but no worker uses it yet: Board, Sub agents can add one"
 return 'Optional: a local model (Ollama, LM Studio) on a computer with enough memory or a GPU keeps that work at home'
def _agrees(view,board):
 """Whether the preview picks what the board itself would pick now: {role: true or false}, only for the roles the board was asked about."""
 if 'error' in board: return {'error':board['error']}
 roles={r['id']:r for r in view['roles']}; out={}
 def same_place(machine,target): return not target or not machine or target==machine or target in _keys_for(view,machine)
 d=board.get('delegation')
 if d is not None:
  w=roles['delegation']['winner']
  if not w or not w['id'].startswith('leader:'): out['delegation']=not d['leader']
  else: out['delegation']=w['id']=='leader:'+(d['leader'] or '') and same_place(w.get('machine',''),d['target'])
 for role in ('simple','complex'):
  d=board.get(role)
  if d is None: continue
  w=roles[role]['winner']
  out[role]=(not d['entry']) if not w else (w['id']==d['entry'] and same_place(w.get('machine',''),d['target']))
 return out
def _keys_for(view,machine): return {k for m in view['machines'] if m['id']==machine for k in m.get('keys',[])}

# ---- the synthetic setups ----
def _m(id,label,listening=True,uptime=0.95,cpus=8,memory_mb=16384,gpu=None,agents=(),seen=20,client='aihub-1.72.0',found=None):
 m=dict(id=id,label=label,kind='computer',listening=listening,seen_ago=seen if listening else 86400,uptime=uptime,client=client,cpus=cpus,memory_mb=memory_mb,gpu=gpu,
  docker=None,restricted=False,owner=True,routing_off=False,keys=[],agents=[dict(agent=a,models=list(ms),unattended=True,spent=False,left=None) for a,ms in agents],
  found=dict(dict(gpus=[],gpu_containers=None,services=[],os='linux',arch='x86_64',age=600,stale=False),**found) if found else None)
 _gpu_from_found(m); return m
def _inv(machines=(),leaders=None,roster=(),**settings):
 base=dict(running=True,review='leader',leader_order='standard',pick_by='preference',min_left=10,usually_on=80,mostly_online=50,any_agent=True,failover=True)
 base.update(settings)
 none=dict(backend='none',host='',model='',computer='',agent='opencode',computer_model='deepseek flash free',key_stored=False)
 L={'controller':dict(none),'fallback':dict(none)}
 for k,v in (leaders or {}).items(): L[k]=dict(none,**v)
 return dict(source='',multi_user=False,machines=list(machines),leaders=L,roster=list(roster),settings=base)
def _e(id,tier,target,agent,model='',rank=None): return dict(id=id,label=f'{agent} ({tier})',tier=tier,target=target,agent=agent,model=model,projects=[],max_parallel=1,busy=0,rank=rank)
FIXTURES={
 'no_ai':('No AI yet','A fresh hub: no computer reports to it and no leader is set.',lambda:_inv()),
 'local_cpu':('One computer, local model on the CPU','A home server with Ollama and a small model, no GPU and no cloud agent.',
  lambda:_inv([_m('pc-home','Home server',cpus=8,memory_mb=16384,agents=[('ollama',['qwen2.5:7b','llama3.2:3b'])],
    found=dict(services=[dict(kind='ollama',port=11434,models=['qwen2.5:7b','llama3.2:3b'])]))],
   leaders={'controller':dict(backend='local',host='ollama:11434',model='qwen2.5:7b')},roster=[_e('e-ollama','worker','pc-home','ollama','qwen2.5:7b')])),
 'gpu_host':('GPU host with local models','A desktop with a 24 GB GPU running OpenCode on local models, plus Claude Code for the hard parts.',
  lambda:_inv([_m('pc-gpu','GPU desktop',cpus=16,memory_mb=65536,
    agents=[('opencode',['ollama/qwen2.5-coder:32b','ollama/llama3.1:8b']),('claude',['sonnet','opus'])],
    found=dict(gpus=[dict(vendor='nvidia',name='GeForce RTX 4090',memory_mb=24576,shared=False)],gpu_containers=True,
     services=[dict(kind='ollama',port=11434,models=['qwen2.5-coder:32b','llama3.1:8b']),dict(kind='lm-studio',port=1234,models=['mistral-small'])]))],
   leaders={'controller':dict(backend='computer',agent='claude',computer_model='opus')},
   roster=[_e('e-local','worker','pc-gpu','opencode','ollama/qwen2.5-coder:32b'),_e('e-claude','strong','pc-gpu','claude','opus')])),
 'cloud_only':('Cloud agents only','A laptop with Claude Code and Codex signed in; every model runs in the cloud.',
  lambda:_inv([_m('pc-laptop','Laptop',cpus=8,memory_mb=8192,uptime=0.9,agents=[('claude',['sonnet','opus']),('codex',['default'])])],
   leaders={'controller':dict(backend='computer',agent='claude',computer_model='opus')},
   roster=[_e('e-codex','worker','*','codex'),_e('e-claude','strong','pc-laptop','claude','opus')])),
 'mixed':('Mixed: home server, laptop and an API','A home server with OpenCode on DeepSeek and Ollama, a laptop that is often off with Claude Code, and an API leader as fallback.',
  lambda:_inv([_m('pc-server','Home server',cpus=12,memory_mb=32768,agents=[('opencode',['deepseek flash free','ollama/llama3.1:8b']),('ollama',['llama3.1:8b'])],
    found=dict(services=[dict(kind='ollama',port=11434,models=['llama3.1:8b'])])),
    _m('pc-laptop','Laptop',listening=False,uptime=0.3,agents=[('claude',['sonnet','opus'])])],
   leaders={'controller':dict(backend='computer',agent='claude',computer_model='opus'),'fallback':dict(backend='api',host='api.deepseek.com',model='deepseek-chat',key_stored=True)},
   roster=[_e('e-claude','strong','pc-laptop','claude','opus',1),_e('e-open','worker','pc-server','opencode','deepseek flash free',1),
    _e('e-ollama','worker','pc-server','ollama','llama3.1:8b',2)])),
}
def fixture_inventory(name):
 if name not in FIXTURES: raise ValueError('fixture: one of '+', '.join(FIXTURES))
 inv=FIXTURES[name][2](); inv['source']='fixture:'+name; return inv

# ---- the operations ----
def setup_discovery(fixture: str='',project_id: str=''):
 """Admin, read-only: what this hub can use for AI work and where each kind of work would go now (Settings, General, Setup). fixture: one of
 the sample setups (no_ai, local_cpu, gpu_host, cloud_only, mixed) to see instead of this hub; project_id: preview the routes for one project
 (roster entries kept to other projects and Docker-only work count). Live, the board is also asked who it would pick, and agrees says whether
 the preview matches it (the board's pick is the one that counts). Sends nothing, tests no provider, changes nothing."""
 t0=time.monotonic()
 if fixture:
  view=evaluate(fixture_inventory(fixture),project_id); view['board']={}; view['agrees']={}
  view['fixture']=dict(id=fixture,title=FIXTURES[fixture][0],about=FIXTURES[fixture][1])
 else:
  inv,board=_collect(project_id)
  view=evaluate(inv,project_id); view['board']=board; view['agrees']=_agrees(view,board); view['fixture']=None
 view['fixtures']=[dict(id=k,title=v[0],about=v[1]) for k,v in FIXTURES.items()]
 view['project']=project_id or ''
 view['took_ms']=round((time.monotonic()-t0)*1000,1)
 view['note']=('Read-only: this screen sends nothing, tests no provider and changes nothing. An API leader shows as not tested until you press Test '
  'in Board, Leader and settings. Installing agents or models stays with you.')
 return view
