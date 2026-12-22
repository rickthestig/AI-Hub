"""Portable installation checks (hub 1.166.0 with client aihub-1.83.0; December 20 review, larger proposal 4; docs/install-checks.md).

Before a profile (hubstore/profiles.py), a starter profile or this hub's own setup is taken to another computer, an owner sees what that
computer would need, and can have it rehearse the installation:

- install_check_plan (read only, nothing is sent): for one computer, what the setup needs and what is missing there. Providers: each agent a
  preferred route names, found or not among the agents and model services the computer reported. Local paths: each project with routing in
  the setup, and whether the computer already has a local folder for it (`aihub.py link` there otherwise). Secrets by reference: the names
  each project expects (Settings, Secrets), present or not on that computer, never a value. Plugins: the hub's plugins that are on, and which
  run work on computers. GPU: what the computer's hardware suits, and that local models run on its CPU where it has no GPU. Docker: whether
  it allows Docker deploys, for projects that deploy to Docker stacks and for OpenCode worker containers. Where the work goes: per role,
  each preferred route as running on the computer, on a server in its own network, or leaving the machine for a cloud service, with the
  rule that keeps data off cloud services where it is set.
- install_rehearsal_start: the computer rehearses on itself (task "rehearse", client aihub-1.83.0, aihubclient/rehearsal.py), in a blank
  folder of its own that is removed afterwards, touching none of its settings: which agents and model services it has, its GPU, whether
  Docker answers and whether this user may use it, its CPUs and memory. Every network connection the rehearsal tries is recorded; offline
  (the default) allows only the computer's own loopback address, online also the hub. The result maps each need to found or missing and
  passes only when nothing needed is missing and no connection left the machine unexpectedly.

New table only; plain SQL (SQLite and PostgreSQL)."""
import json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut

IC_KEEP=100
ROUTE_ANY=re.compile(r'^any:([A-Za-z0-9._-]{1,60})@')
REHEARSAL_LINE=re.compile(r'^Rehearsal: (\{.*\})\s*$',re.M)
NEEDS_BROWSER=('ui_shots','ui_review')

with connect() as c:
 c.execute("""CREATE TABLE IF NOT EXISTS install_rehearsals(id TEXT PRIMARY KEY,computer TEXT NOT NULL,source TEXT NOT NULL,mode TEXT NOT NULL,
  plan TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,result TEXT NOT NULL DEFAULT '{}',created REAL NOT NULL,finished REAL)""")

def _settings_of(c,text,starter,mapping):
 """(settings, source) of a profile file, a starter, or this hub's own setup when neither is given."""
 from hubstore import profiles as pf
 if text or starter:
  t,source=pf._source(text,starter)
  return pf._parse(t),source
 warn=[]
 return pf._export_settings(c,pf.PF_SECTIONS,warn.append),'this hub'

def _computer(c,key):
 r=c.execute('SELECT id,label,info,fingerprint FROM tokens WHERE id=?',(key,)).fetchone()
 if not r: raise ValueError('No such computer key')
 try: info=json.loads(r['info'] or '{}')
 except ValueError: info={}
 return dict(key=r['id'],label=r['label'],hostname=info.get('hostname') or '',pc=('pc-'+r['fingerprint'][:12]) if r['fingerprint'] else '',
             agents=[a.split(':')[0] for a in str(info.get('agents') or '').split(',') if a])

def _routes(settings):
 """[(scope, role, route id)] of every preferred route in the setup."""
 rt=settings.get('routing') or {}
 out=[]
 scopes=[('the hub',rt.get('hub') or {})]+[((p.get('project') or {}).get('name') or (p.get('project') or {}).get('id') or '?',p.get('rules') or {}) for p in rt.get('projects') or []]
 for where,rules in scopes:
  for role,v in (rules.get('roles') or {}).items():
   for rid in v.get('prefer') or []: out.append((where,role,rid))
 return out

def _no_cloud(settings):
 rt=settings.get('routing') or {}
 scopes=[('the hub',rt.get('hub') or {})]+[((p.get('project') or {}).get('name') or '?',p.get('rules') or {}) for p in rt.get('projects') or []]
 return [w for w,r in scopes if r.get('data')=='no_cloud']

def _route_agent(c,rid):
 """(agent, model) a route id names, or ('', '') when it is not one this hub can read (a leader or an entry of another hub's roster)."""
 m=ROUTE_ANY.match(rid)
 if m: return m.group(1),''
 r=c.execute('SELECT agent,model FROM board_agents WHERE id=?',(rid,)).fetchone()
 return (r['agent'],r['model'] or '') if r else ('','')

def _plan(c,key,settings,source,projects=None):
 from hubstore.setup_discovery import destination, hardware_fit
 from hubstore.setup_found import found_by_key
 from hubstore.deploy_targets import _report
 now=time.time(); comp=_computer(c,key)
 found=found_by_key(c,now).get(key) or {}
 services=[s.get('kind') for s in found.get('services') or [] if s.get('kind')]
 have=set(a.lower() for a in comp['agents'])|set(s.lower() for s in services)
 needs=[]; where=[]
 for scope,role,rid in _routes(settings):
  agent,model=_route_agent(c,rid)
  if not agent:
   where.append(dict(scope=scope,role=role,route=rid,goes='unknown',text='a route this hub cannot read (a leader, or another hub\'s roster entry)')); continue
  dest=destination(agent,model)
  where.append(dict(scope=scope,role=role,route=rid,agent=agent,model=model,goes=dest,
   text={'local':'runs on the computer itself','network':'goes to a server in its own network','cloud':f'leaves the machine for {agent}\'s cloud service'}[dest]))
  needs.append(dict(kind='provider',name=agent,why=f'{scope}, {role}: preferred route {rid}',found=agent.lower() in have))
 no_cloud=_no_cloud(settings)
 for w in where:
  if w['goes']=='cloud' and no_cloud: w['text']+=' (refused: '+', '.join(no_cloud)+' keep data off cloud services)'
 board=settings.get('board') or {}
 dep=_report(c,key,now)
 docker_ok=bool(dep and dep.get('allowed') and not dep['stale'])
 if board.get('opencode_stacks'):
  needs.append(dict(kind='docker',name='OpenCode worker containers',why='board setting opencode_stacks',found=docker_ok,
   fix='' if docker_ok else '`aihub.py deploys docker on` and `aihub.py docker-host --setup` on that computer'))
 if any(board.get(k) for k in NEEDS_BROWSER):
  needs.append(dict(kind='browser',name='a browser for UI review screenshots',why='board settings '+', '.join(k for k in NEEDS_BROWSER if board.get(k)),found=None,
   fix='the agent that reviews needs Playwright and a browser on that computer'))
 # projects: local folders, secrets by reference, Docker deploys
 pids=list(projects) if projects else [((p.get('project') or {}).get('id')) for p in (settings.get('routing') or {}).get('projects') or []]
 proj=[]
 from hubstore.project_secrets import _ss_merged
 for pid in [p for p in pids if p]:
  r=c.execute('SELECT id,name FROM projects WHERE id=?',(pid,)).fetchone()
  if not r: proj.append(dict(id=pid,found=False,note='not on this hub')); continue
  linked=bool(c.execute('SELECT 1 FROM homes WHERE project=? AND device=?',(pid,key)).fetchone())
  try: names=[e['name'] for e in _ss_merged(c,pid) if not e['computers'] or key in e['computers'] or comp['pc'] in e['computers']]   # names that apply to this computer
  except Exception: names=[]
  present={x[0] for x in c.execute("SELECT name FROM secret_presence WHERE device=? AND project IN (?,'') AND has=1",(key,pid))} if names else set()
  docker=bool(c.execute('SELECT 1 FROM deploy_targets WHERE project=?',(pid,)).fetchone())
  proj.append(dict(id=pid,name=r['name'],local_folder=linked,secrets=[dict(name=n,present=n in present) for n in names],docker=docker))
  if not linked: needs.append(dict(kind='path',name=r['name'],why='a local folder for the project',found=False,fix='`aihub.py link` in a folder there'))
  for n in names:
   if n not in present: needs.append(dict(kind='secret',name=n,why=f"{r['name']} expects it (by name only)",found=False,fix=f'`aihub.py secrets set {n}` there'))
  if docker and not docker_ok: needs.append(dict(kind='docker',name=r['name'],why='it deploys to a Docker stack',found=False,fix='`aihub.py deploys docker on` there'))
 # plugins
 plugins=[]
 try:
  for p in c.execute("SELECT id,manifest FROM plugins WHERE state='on'"):
   m=json.loads(p['manifest'] or '{}')
   plugins.append(dict(id=p['id'],name=m.get('name') or p['id'],on_computers=bool(m.get('jobs') or m.get('agents'))))
 except Exception: pass
 # GPU and local models
 local=[w for w in where if w.get('goes')=='local']+[dict(goes='local',route='local AI limits')]*bool(settings.get('local_ai'))
 hw=dict(gpus=found.get('gpus') or [],memory_mb=found.get('memory_mb'),cpus=found.get('cpus'))
 try: fit,words=hardware_fit(dict(gpu=(found.get('gpus') or [None])[0],memory_mb=found.get('memory_mb'),cpus=found.get('cpus')))
 except Exception: fit,words='',''
 if local:
  needs.append(dict(kind='gpu',name='local models',why='routes that run a model on the computer',found=bool(hw['gpus']),
   fix='' if hw['gpus'] else 'no GPU reported: local models run on the CPU, so keep them small (Setup and routing shows what fits)'))
 missing=[n for n in needs if n['found'] is False]
 return dict(computer=comp,source=source,report_age=found.get('age'),report_stale=found.get('stale',True) if found else True,needs=needs,missing=len(missing),
  where=where,no_cloud=no_cloud,projects=proj,plugins=plugins,hardware=dict(hw,fit=fit,words=words),docker=dict(allowed=docker_ok),
  local_only=bool(where) and all(w['goes'] in ('local','network','unknown') for w in where),
  note='Nothing was sent. A rehearsal on that computer checks what it reported, and that nothing leaves it unexpectedly.')

def install_check_plan(computer: str,text: str='',starter: str='',projects: list | None=None):
 """Admin, read only: what a setup needs on one computer (its key): a profile file (text), a starter profile, or this hub's own setup when
 neither is given. Providers, local folders, secrets by name, plugins, GPU, Docker, and per role whether the work runs on the computer,
 in its own network or leaves the machine. projects: the project ids to map (default: those the setup's routing names)."""
 if projects is not None and (not isinstance(projects,list) or len(projects)>50 or not all(isinstance(p,str) for p in projects)): raise ValueError('projects is a list of up to 50 project ids')
 with connect() as c:
  settings,source=_settings_of(c,text,starter,None)
  return _plan(c,computer,settings,source,projects)

def install_rehearsal_start(computer: str,text: str='',starter: str='',projects: list | None=None,offline: bool=True,by: str='web'):
 """Admin: ask a computer to rehearse the setup on itself (client aihub-1.83.0), in a blank folder of its own that it removes afterwards,
 changing none of its settings. offline (default): only its own loopback address may be reached; otherwise also the hub. Its answer is
 compared with install_check_plan's needs."""
 if not isinstance(offline,bool): raise ValueError('offline is true or false')
 from hubstore.tasks import _queue
 plan=install_check_plan(computer,text,starter,projects)
 id='ir_'+secrets.token_hex(6); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  tid=_queue(c,'',computer,'rehearse','offline' if offline else 'online',0,str(by)[:64])
  c.execute('INSERT INTO install_rehearsals(id,computer,source,mode,plan,task,state,created) VALUES(?,?,?,?,?,?,?,?)',
            (id,computer,plan['source'],'offline' if offline else 'online',json.dumps(plan),tid or '',"waiting",now))
  c.execute('DELETE FROM install_rehearsals WHERE id NOT IN (SELECT id FROM install_rehearsals ORDER BY created DESC LIMIT ?)',(IC_KEEP,))
 return install_rehearsal_get(id)

def _compare(plan,facts,mode):
 """The rehearsal's verdict: each need found or missing on the computer, and the connections that left it."""
 have=set(a for a,ok in (facts.get('agents') or {}).items() if ok)|set((s.get('kind') or '') for s in facts.get('services') or [])
 have={h.lower() for h in have if h}
 docker=facts.get('docker') or {}
 out=[]
 for n in plan['needs']:
  n=dict(n)
  if n['kind']=='provider': n['found']=n['name'].lower() in have
  elif n['kind']=='docker': n['found']=bool(docker.get('daemon') and docker.get('permission'))
  elif n['kind']=='gpu':
   n['found']=bool(facts.get('gpus'))
   if not n['found']: n['fix']='no GPU here: local models run on the CPU (CPU-only); keep them small'
  out.append(n)
 outbound=[x for x in facts.get('outbound') or [] if not x.get('allowed')]
 missing=[n for n in out if n['found'] is False and n['kind']!='gpu']   # CPU-only is a note, not a failure
 cpu_only=not facts.get('gpus')
 ok=not missing and not outbound
 lines=[f"{'Ready' if ok else 'Not ready'}: {len(missing)} need(s) missing, {len(outbound)} unexpected connection(s) ({mode})"]
 lines+=[f"Missing {n['kind']}: {n['name']}"+(f" ({n['fix']})" if n.get('fix') else '') for n in missing]
 lines+=[f"Unexpected connection: {x.get('host')}:{x.get('port')}" for x in outbound[:10]]
 if cpu_only: lines.append('CPU-only: no GPU found, local models run on the CPU')
 return dict(ok=ok,needs=out,missing=len(missing),outbound=outbound,cpu_only=cpu_only,docker=docker,agents=facts.get('agents') or {},
  services=facts.get('services') or [],hardware={k:facts.get(k) for k in ('os','arch','python','cpus','memory_mb','disk_free_gb')},
  blank=bool(facts.get('blank_home')),summary=lines)

def _ir_reported(c,task,status,text):
 if task['kind']!='rehearse': return None
 r=c.execute('SELECT * FROM install_rehearsals WHERE task=?',(task['id'],)).fetchone()
 if not r: return None
 m=REHEARSAL_LINE.findall(text or '')
 if status!='done' or not m:
  why=(text or '').strip().splitlines()[-1:] or ['no answer']
  state='skipped' if status=='skipped' else 'failed'
  c.execute('UPDATE install_rehearsals SET state=?,result=?,finished=? WHERE id=?',(state,json.dumps(dict(ok=False,summary=[_cut(why[0],300)])),time.time(),r['id']))
  return None
 try: facts=json.loads(m[-1])
 except ValueError: facts={}
 res=_compare(json.loads(r['plan']),facts,r['mode'])
 c.execute('UPDATE install_rehearsals SET state=?,result=?,finished=? WHERE id=?',('passed' if res['ok'] else 'needs_work',json.dumps(res),time.time(),r['id']))
 return None
from hubstore import tasks as _tasks
_tasks.REPORTED.append(_ir_reported)

def install_rehearsal_get(id: str):
 """Admin: one rehearsal: its plan, its state (waiting, passed, needs_work, failed, skipped) and the result."""
 with connect() as c:
  r=c.execute('SELECT * FROM install_rehearsals WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such rehearsal')
  return dict(id=r['id'],computer=r['computer'],source=r['source'],mode=r['mode'],state=r['state'],created=r['created'],finished=r['finished'],
   plan=json.loads(r['plan']),result=json.loads(r['result'] or '{}'))

def install_rehearsals(computer: str=''):
 """Admin: the latest rehearsals (of one computer, or all)."""
 with connect() as c:
  rows=c.execute("SELECT id FROM install_rehearsals WHERE ?='' OR computer=? ORDER BY created DESC LIMIT 30",(computer,computer)).fetchall()
 return [install_rehearsal_get(r[0]) for r in rows]
