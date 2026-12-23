"""Cloud agents (hub 1.247.0, client aihub-1.95.0; docs/cloud-agents.md): a board task handed to Codex Cloud or Claude Code in the cloud, on the
plan of the person whose computer starts it. Off until the owner turns it on, and then off for every project until the owner allows it there.

- The hub holds no sign-in of a provider and never talks to one. The computer that starts the work is signed in with its own plan and uses the
  provider's own command: `codex exec --cloud` (Codex 0.175.0 or newer). Claude Code lets no program start a session on Anthropic's own
  machines (`claude -p` refuses --cloud with a task; its --environment is for a self-hosted environment), so that one is handed over by hand: the task gives you the text and a link that fills it in, you
  press start there and paste the link of what came of it.
- A cloud agent is an entry of the board's list like any other (its agent is codex-cloud or claude-cloud, on one named computer), but a kind of
  its own: it is never on the list of installed agents, never taken for "any agent", never a leader and never a reviewer. claude-cloud takes only
  tasks a person gave it; codex-cloud also takes tasks by itself, once it is on the list and the project allows it.
- What decides whether it may have a task (cloud_block): the two switches, the project's Git link (GitHub only: the provider reads the code
  there), the routing rules (no-cloud work never goes), limits, pauses and budgets as for every agent, the plan's usage left where the computer
  reports it, whose plan it is (on a hub for more than one person a plan runs only its own person's tasks unless an owner allows more), and
  whether GitHub has the hub's latest revision. When it has not, the task waits, or a person chooses to start from what GitHub has. Nothing here
  pushes.
- What comes back: the cloud agent leaves its work on a branch of its own in that repository. The computer reads the branch (or the pull request
  you name) with its own git, turns it into a change on top of the revision it started from and stages that with propose_change, so it goes
  through the board's review, checks and approvals. Its change waits for a person's yes even where the board lands reviewed work by itself,
  unless the owner chose otherwise (merge 'board').
- A cloud task goes on when the computer that started it sleeps or stops. Then the task needs you, and Bring its result back looks for the branch
  again. The computer asks here right before it starts one (cloud_report 'starting') and starts nothing without the answer; from then on only a clear no
  from the provider, before it took the task, counts as not started.
- One rule keeps a task from being started twice, and it is asked where a run is started (_once, in that answer; also before a hand-out): a task that a
  provider may have had before (_took: also with its group's first task) is started there again only when a person asked for it since (cloud_asked: Back
  to To do, a fix, a reply, Give it). The start uses that up. So it does not matter which part of the hub put the task back. The other checks (_may_go) are
  asked at the same place, since things change between the hand-out and the start. While the earlier run brought nothing back, no other agent takes the
  task either (cloud_again), and a reply that waited and news from GitHub (hubstore/git_work.py) wait too (cloud_held).
- What the provider and its agent say is text from outside: shown as text, never a setting, an approval or a tool. A link is kept only when it is
  https and on the provider's own site.

New tables only; plain SQL (SQLite and PostgreSQL). The settings are in meta 'cloud_agents'."""
import json, re, secrets, time
from urllib.parse import quote, urlsplit
from hubstore.agent_catalog import CLOUD_AGENTS, is_cloud
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS
from hubstore.lookups import _key_person, _multi_user
from hubstore.redact import redact
from hubstore import board as _bd, route_rules as _rr

PROVIDERS={'codex-cloud':dict(name='Codex Cloud',plan='your ChatGPT plan',base='codex',page='https://chatgpt.com/codex',sites=('chatgpt.com',),guided=False,
  stop='Codex has no command that stops a cloud task. The hub stops waiting for it; stop the task itself on its page too, or it goes on using your plan.',
  terms=dict(url='https://openai.com/policies/row-terms-of-use/',name='OpenAI\'s terms of use',text='Not settled: OpenAI\'s terms of use do not allow taking its output out automatically or by a program, while its '
   'own documentation offers this command for scripts. Nothing says which of the two counts here. Read the terms first. Whether you use Codex Cloud this way is your decision.')),
 'claude-cloud':dict(name='Claude Code in the cloud',plan='your Claude plan',base='claude',page='https://claude.ai/code',sites=('claude.ai',),guided=True,
  stop='Claude Code has no command that stops a cloud session. The hub stops waiting for it; stop or archive the session on its page too.')}
LEAVES=['The provider reads the project\'s repository on GitHub, through the GitHub connection you made there. It reads the whole repository, not only the files this project keeps.',
 'The task\'s words go to the provider: its title and detail, what done means, the item it is part of, and what to fix after a review.',
 'It uses your plan\'s allowance with that provider, as if you had started it yourself. The hub cannot see what it cost.',
 'The cloud agent puts its work on a new branch in that GitHub repository. The hub never pushes for it and never merges that branch on GitHub.']
OPEN=('sent','starting','running','fetching','wait_start','wait_result')   # a run that is not over yet
WORDS=dict(sent='Being started on the computer',starting='Being started at the provider',running='Working in the cloud',fetching='Bringing its result back',wait_start='Waits for you to start it',
 wait_result='Waits for its result',back='Its result came back',failed='Did not work out',stopped='Stopped',left='No longer followed')
READY_FOR=26*3600      # a computer's report of what it can start counts this long (it sends one at least every six hours)
RUN_MINUTES=240        # how long the computer watches one cloud task before it needs you
SILENT=1800            # a computer that took one looks in here every 15 seconds: after this long without a word it is no longer waited for
LATE=3600              # past RUN_MINUTES: the time to bring the result back
LINKING=120            # the board writes a hand-off down right after it is made: until then the computer that took it waits with the start
PROMPT_MAX=60_000; LINK_MAX=6000; WHY_MAX=300; KEEP_DAYS=90
RUN_RE=re.compile(r'cr_[0-9a-f]{12}'); ENV_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}'); SHA_RE=re.compile(r'[0-9a-f]{40}([0-9a-f]{24})?')
BRANCH_RE=re.compile(r'(?!-)(?!/)(?!.*//)(?!.*\.\.)(?!.*@\{)[A-Za-z0-9._/#+-]{1,200}(?<![/.])')
SESSION_RE=re.compile(r'/code/((?:session|cse)_[A-Za-z0-9]{6,80})/?')
DEFAULTS=dict(on=False,others=False,merge='ask',agreed_at=0,agreed_by='',look=0)
BEHIND='GitHub does not have the hub\'s latest revision yet'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS cloud_projects(project TEXT PRIMARY KEY,allowed INTEGER NOT NULL DEFAULT 0,environment TEXT NOT NULL DEFAULT '',updated REAL NOT NULL,
  by_who TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS cloud_choice(task TEXT PRIMARY KEY REFERENCES board_tasks(id) ON DELETE CASCADE,entry TEXT NOT NULL DEFAULT '',older INTEGER NOT NULL DEFAULT 0,
  at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS cloud_asked(task TEXT PRIMARY KEY REFERENCES board_tasks(id) ON DELETE CASCADE,at REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS cloud_runs(id TEXT PRIMARY KEY,task TEXT NOT NULL REFERENCES board_tasks(id) ON DELETE CASCADE,project TEXT NOT NULL,entry TEXT NOT NULL,
  provider TEXT NOT NULL,device TEXT NOT NULL DEFAULT '',handoff TEXT NOT NULL DEFAULT '',mode TEXT NOT NULL DEFAULT 'start',state TEXT NOT NULL,repo TEXT NOT NULL,
  base TEXT NOT NULL,base_sha TEXT NOT NULL,base_rev INTEGER NOT NULL,folder TEXT NOT NULL DEFAULT '',branch TEXT NOT NULL,pull INTEGER NOT NULL DEFAULT 0,
  environment TEXT NOT NULL DEFAULT '',thread TEXT NOT NULL DEFAULT '',url TEXT NOT NULL DEFAULT '',prompt TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',
  tokens INTEGER NOT NULL DEFAULT 0,mates TEXT NOT NULL DEFAULT '',since TEXT NOT NULL DEFAULT '',created REAL NOT NULL,started REAL NOT NULL DEFAULT 0,seen REAL NOT NULL DEFAULT 0,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS cloud_runs_task ON cloud_runs(task,created);
 CREATE INDEX IF NOT EXISTS cloud_runs_handoff ON cloud_runs(handoff);
 CREATE TABLE IF NOT EXISTS cloud_ready(device TEXT PRIMARY KEY REFERENCES tokens(id) ON DELETE CASCADE,report TEXT NOT NULL,at REAL NOT NULL);
 ''')

# ---- the switches ----
def _conf(c):
 r=c.execute("SELECT value FROM meta WHERE key='cloud_agents'").fetchone(); saved=_bd._json(r[0] if r else '',{})
 return {k:(saved[k] if type(saved.get(k)) is type(d) or (isinstance(d,int) and not isinstance(d,bool) and isinstance(saved.get(k),(int,float))) else d) for k,d in DEFAULTS.items()}
def _save(c,s): c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('cloud_agents',?)",(json.dumps(s,sort_keys=True),))
def _by(c,_actor):
 from hubstore.undo import _undo_portal
 return _undo_portal(c,_actor)['name'] if _actor else 'you'
def cloud_poll(c):
 """For a computer's poll (hubstore/prompt_handoffs.py): {'look': stamp} while cloud agents are on, so its client checks what it can start
 (again, when the stamp changed), else None: with them off no computer looks at anything."""
 s=_conf(c); return dict(look=int(s['look'])) if s['on'] else None
def cloud_agents_set(on: bool | None=None,agreed: bool=False,others: bool | None=None,merge: str | None=None,_actor=None):
 """Admin: turn cloud agents on or off for the hub, and how they are used. The first time, on needs agreed=true: the person read what leaves the
 computer (cloud_agents_get leaves). Turning them on starts nothing: a project has to allow them, and an agent has to be on the board's list.
 others (a hub for more than one person): your plan may also run tasks other people added. merge: ask (a change from the cloud always waits for a
 yes) or board (as the board's other work)."""
 for k,v in (('on',on),('others',others),('agreed',agreed)):
  if v is not None and not isinstance(v,bool): raise ValueError(f'{k} is true or false')
 if merge is not None and merge not in ('ask','board'): raise ValueError('merge is ask or board')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_conf(c); now=time.time()
  if on and not s['agreed_at']:
   if not agreed: raise ValueError('Read what leaves the computer first, then turn it on')
   s.update(agreed_at=now,agreed_by=_by(c,_actor))
  if on is not None:
   if on and not s['on']: s['look']=int(now)
   s['on']=on
  if others is not None:
   if others and not _multi_user(c): raise ValueError('That is for a hub with more than one person')
   s['others']=others
  if merge is not None: s['merge']=merge
  _save(c,s)
 _bd.BOARD_WAKE.set()
 return cloud_agents_get()
def cloud_project_set(project_id: str,allowed: bool | None=None,environment: str | None=None,_actor=None):
 """Admin: whether cloud agents may take this project's tasks (off until you say so), and the Codex environment to use for it (its id on the
 provider's page; empty: Codex finds the project by its GitHub repository)."""
 if allowed is not None and not isinstance(allowed,bool): raise ValueError('allowed is true or false')
 if environment is not None and (not isinstance(environment,str) or (environment.strip() and not ENV_RE.fullmatch(environment.strip()))): raise ValueError('environment is the id of a Codex environment: letters, digits, . _ and -')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('Project not found')
  if allowed:
   if not _conf(c)['on']: raise ValueError('Turn cloud agents on for the hub first')
   _,why=_repo(c,project_id)
   if why: raise ValueError(why)
  r=c.execute('SELECT * FROM cloud_projects WHERE project=?',(project_id,)).fetchone()
  c.execute('INSERT INTO cloud_projects(project,allowed,environment,updated,by_who) VALUES(?,?,?,?,?) ON CONFLICT(project) DO UPDATE SET allowed=excluded.allowed,'
   'environment=excluded.environment,updated=excluded.updated,by_who=excluded.by_who',(project_id,int(allowed if allowed is not None else bool(r and r['allowed'])),
   environment.strip() if environment is not None else r['environment'] if r else '',time.time(),_by(c,_actor)))
  out=_project_view(c,project_id)
 _bd.BOARD_WAKE.set()
 return out
def cloud_look_again():
 """Admin: ask the computers to check again what they can start (after an update or a sign-in there). Each looks at its next check-in."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_conf(c)
  if not s['on']: raise ValueError('Turn cloud agents on first')
  s['look']=max(int(time.time()),int(s['look'])+1); _save(c,s)
 return {'asked':True}

# ---- what a computer can start ----
def _report(data):
 """Only short, known fields are kept of what a client says about itself."""
 if not isinstance(data,dict): raise ValueError('Expected a report of what this computer can start')
 out={}
 for k in ('codex','claude','git'):
  v=data.get(k)
  if not isinstance(v,dict): continue
  if type(v.get('ok')) is not bool: raise ValueError(f'{k}: ok is true or false')
  line=lambda x,n: _cut(' '.join(''.join(ch for ch in str(x or '') if ch.isprintable()).split()),n)
  out[k]=dict(ok=v['ok'],version=line(v.get('version'),40),why='' if v['ok'] else line(v.get('why'),WHY_MAX) or 'It cannot start one')
 return out
def cloud_agents_report(device_id,report: dict):
 """Device (client aihub-1.95.0): what this computer can start or fetch: {codex: {ok, version, why}, claude: {...}, git: {...}}. No sign-in, path or
 account is part of it. The answer says whether cloud agents are on."""
 if not device_id or device_id=='web': raise ValueError('cloud_agents_report is for a computer key')
 got=_report(report); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  c.execute('INSERT INTO cloud_ready(device,report,at) VALUES(?,?,?) ON CONFLICT(device) DO UPDATE SET report=excluded.report,at=excluded.at',(device_id,json.dumps(got),now))
  on=_conf(c)['on']
 _bd.BOARD_WAKE.set()
 return {'on':on}
def _ready_reports(c,now): return {r['device']:json.loads(r['report']) for r in c.execute('SELECT device,report FROM cloud_ready WHERE at>?',(now-READY_FOR,))}
def _can(report,agent):
 """Why a computer with this report cannot do this provider's work, or ''."""
 p=PROVIDERS[agent]
 if not report: return 'its AI Hub client has not said yet what it can start (it needs aihub-1.95.0 or newer)'
 if not report.get('git',{}).get('ok'): return report.get('git',{}).get('why') or 'git is not installed there'
 if not p['guided'] and not report.get(p['base'],{}).get('ok'): return report.get(p['base'],{}).get('why') or p['name']+' cannot be started there'
 return ''
def _keys(c,target,receivers,agent,now,reports=None):
 """(the keys of this target that can do it now, why none can)."""
 reports=_ready_reports(c,now) if reports is None else reports; keys=[x for x in _bd._keys_of(receivers,target) if not x['expired'] and not x['app'] and x['mode']!='off']
 if not keys: return [],'its key is gone or expired'
 can=[x for x in keys if not _can(reports.get(x['id']),agent)]
 if can: return can,''
 return [],next((w for x in keys if reports.get(x['id']) for w in [_can(reports[x['id']],agent)]),'') or _can(None,agent)
def cloud_not_for(c,handoff,device_id):
 """hubstore/prompt_handoffs.py: a cloud task or its result is only for a key whose client can do it. Another client on the same computer would run
 the text with an ordinary agent."""
 r=c.execute('SELECT provider,mode FROM cloud_runs WHERE handoff=?',(handoff,)).fetchone()
 if not r: return False
 row=c.execute('SELECT report FROM cloud_ready WHERE device=?',(device_id,)).fetchone(); rep=json.loads(row['report']) if row else None
 return bool(_can(rep,r['provider'])) if r['mode']=='start' else not (rep and rep.get('git',{}).get('ok'))

# ---- may a cloud agent have this task ----
def _repo(c,project_id):
 """(the project's GitHub repository as the Git link knows it, why there is none that a provider can read)."""
 l=c.execute('SELECT * FROM git_links WHERE project=?',(project_id,)).fetchone() if project_id else None
 if not l: return None,'Link the project to its GitHub repository first (the project\'s Settings, Git link): a cloud agent reads the code there'
 if l['provider']!='github' or (l['api'] or 'https://api.github.com').rstrip('/')!='https://api.github.com':   # a link to github.com is saved without an address
  return None,'Cloud agents read code from github.com, and this project is linked to another place'
 if not re.fullmatch(r'[A-Za-z0-9._-]+/[A-Za-z0-9._-]+',l['repo'] or ''): return None,'The Git link does not name its repository as owner/name'
 if not l['synced_sha']: return None,'The Git link has not brought the project and GitHub together yet'
 return l,''
def _behind(c,project_id,l):
 rev=c.execute('SELECT revision FROM projects WHERE id=?',(project_id,)).fetchone()
 return max(0,(rev[0] if rev else 0)-l['synced_rev'])
def _choice(c,task):
 r=c.execute('SELECT entry,older FROM cloud_choice WHERE task=?',(task,)).fetchone()
 return (r['entry'],bool(r['older'])) if r else ('',False)
def cloud_wanted(c,t):
 """The cloud entry a person gave this task to, while it is still on the board's list and cloud agents are on, or ''."""
 if t is None or 'id' not in t.keys(): return ''
 w=_choice(c,t['id'])[0]
 return w if w and _conf(c)['on'] and c.execute('SELECT 1 FROM board_agents WHERE id=? AND enabled=1',(w,)).fetchone() else ''
def _group(c,t):
 """(the task that t's group goes out with, the tasks of the group still to be done with it), or (None, []) for a task in no group: as the board's
 own look counts them (board._group_follows)."""
 ms=_bd._group_members(c,t) if _rr._f(t,'id') else []; mine=[m for m in ms[1:] if m['status']=='todo' and not m['stage'] and not m['handoff']]
 return (ms[0],mine) if mine else (None,[])
def _stays(c,t,e,s):
 """Why the words of this one task may not go to e's provider, or '' (each task of a group is asked)."""
 from hubstore import ask_files
 f=lambda k: _rr._f(t,k)
 if _multi_user(c) and not s['others'] and _task_person(c,t)!=_target_person(c,e['target']): return 'it runs only its own person\'s tasks'
 pull=c.execute("SELECT kind FROM git_work_items WHERE task=? AND kind IN ('pull','review') AND state NOT IN ('closed','dropped') LIMIT 1",(f('id'),)).fetchone() if f('id') else None
 if pull: return 'it follows up on a pull request of the hub, and only an agent on one of your computers can change that' if pull[0]=='pull' else 'it is a review of a pull request, and a cloud agent only makes changes'
 if ask_files.files_at(c,'b:'+f('id'),'b:'+f('product') if f('product') else ''): return 'the task came with files, and a cloud agent would not get them'
 if f('id') and c.execute("SELECT 1 FROM tk_sessions WHERE task=? AND state='returned' LIMIT 1",(f('id'),)).fetchone(): return 'it was handed back with a correction or instructions, which a cloud agent would not get'
 if any(redact(x)!=x for x in (f('title'),f('detail'),f('fix'))): return 'its words look like they hold a secret, which must not leave the hub'
 return ''
def cloud_block(c,t,e,now=None,given=False,prompt='',run=None):
 """Why cloud entry e may not have task t now ('' when it may). given: a person is handing it over right now. run: the run it is about to be started for
 (it has its group already). The routing rules, limits and usage are the board's own checks and come after this."""
 from hubstore import environments
 p=PROVIDERS[e['agent']]; s=_conf(c); f=lambda k: _rr._f(t,k); own=cloud_wanted(c,t)==e['id']   # t may be a made-up task (the routing preview)
 if not s['on']: return 'cloud agents are turned off'
 if f('kind') not in ('task','') or f('status')=='review': return 'cloud agents only do tasks'
 if p['guided'] and not given: return f"{p['name']} only takes tasks you give it"
 if not f('project'): return 'cloud agents need a project that is on GitHub'
 lead,mine=(t,_mates(c,run)) if run else _group(c,t)
 if any(m['id']==f('id') for m in mine): return f'it goes with "{_cut(lead["title"],80)}" (task group {_bd._group_of(c,t)}): give that one'
 a=c.execute('SELECT allowed FROM cloud_projects WHERE project=?',(t['project'],)).fetchone()
 if not a or not a['allowed']: return 'the project does not allow cloud agents'
 l,why=_repo(c,t['project'])
 if why: return why
 why=_stays(c,t,e,s)
 if why: return why
 for m in mine:
  why='it waits for a yes first' if m['needs_yes'] else _stays(c,m,e,s)
  if why: return f'"{_cut(m["title"],80)}" in its task group: {why}'
 had=_once(c,t,mine,given) if f('id') and not run else None   # for a run _start asked it already
 if had: return ('it' if had[0]['id']==f('id') else f'"{_cut(had[0]["title"],80)}" in its task group')+' was in the cloud before, and only you start it there again: open it and press Give it'
 if environments.describe(c,t['project']).get('require_review'): return 'the project requires a review in its own Docker workers'
 if redact(prompt)!=prompt: return 'its words look like they hold a secret, which must not leave the hub'
 if l['state']!='on': return 'the Git link is paused'
 n=_behind(c,t['project'],l)
 if n and not (_choice(c,f('id'))[1] and (own or given)): return f"{BEHIND}: GitHub is {n} revision{'' if n==1 else 's'} behind, and only you push. Push first, or start from what GitHub has (open the task)"
 return ''
def _may_go(c,t,group,e,now,given=False,text='',run=None):
 """Why task t (with the tasks of its group) may not be started with cloud entry e now, or ''. The one list of checks for each place where a run begins: the
 board's hand-out (cloud_send), a person who gives it by hand (_offer), and the moment before the provider's command (cloud_report starting: run), since
 a project, a rule, a pause or the agent itself may have been changed in between."""
 from hubstore.guardrails import _stop
 from hubstore.board_folders import folders_wait
 all_=[t,*group]; note=lambda f: next((x for m in all_ for x in [f(m)] if x),''); got=c.execute('SELECT * FROM board_agents WHERE id=?',(e['id'],)).fetchone()
 if not got or not got['enabled']: return 'that cloud agent is off the board\'s list'
 if _bd._allowed(c,got,t,None) is False: return 'that cloud agent is kept to other projects'
 if _stop(c): return 'the stop switch is on'
 if not _bd._settings(c)['running']: return 'the board is stopped: turn on Hand board tasks to agents (Board, Leader and settings) first'
 if run and len(group)!=len([x for x in run['mates'].split(',') if x]): return 'its task group changed after it went out'
 return (_bd._paused(c,t) or note(lambda m: _bd._paused(c,m) and 'a task in its group is paused') or note(lambda m: 'it waits for a yes first' if m['needs_yes'] else '') or (_bd._group_apart(c,all_) if group else '')
  or ('it waits for the tasks it depends on' if not (_bd._group_ready(c,all_) if group else _bd._ready(c,t)) else '') or _bd.send_later.not_before_wait(c,t,now,group)
  or note(lambda m: 'it waits for a folder you have not answered' if folders_wait(c,m) else '') or cloud_block(c,t,e,now,given,text,run) or _rr.blocks(c,t,e,now))
def _task_person(c,t):
 """Whose task it is: who added it, or who added the item it is part of ('' is the owner)."""
 by=_rr._f(t,'created_by')
 if _rr._f(t,'product') and by in ('controller','web',''):
  p=c.execute('SELECT created_by FROM board_tasks WHERE id=?',(t['product'],)).fetchone(); by=p[0] if p else by
 if not by or by=='web' or not c.execute('SELECT 1 FROM tokens WHERE id=?',(by,)).fetchone(): return '' if by in ('','web','controller') else 'someone else'
 return _key_person(c,by)
def _target_person(c,target):
 if not target.startswith('pc-'): return _key_person(c,target)
 who={_key_person(c,r[0]) for r in c.execute("SELECT id FROM tokens WHERE fingerprint IS NOT NULL AND 'pc-'||substr(fingerprint,1,12)=?",(target,))}
 return '' if '' in who or not who else sorted(who)[0]
def cloud_entry_block(c,t,e,now):
 """hubstore/route_rules.py: a task a person gave to a cloud agent does not go to another one."""
 if t is None or _rr._f(t,'status')=='review' or _rr._f(t,'kind')!='task': return ''
 w=cloud_wanted(c,t)
 return 'you gave it to a cloud agent' if w and e['id']!=w else ''
_rr.ENTRY_HOOKS.append(cloud_entry_block)
def cloud_state(c,e,receivers,o,levels,now):
 """(can it take work now, usage left of its plan or None, why not) for a cloud entry of the list, as board._state says it for the others."""
 p=PROVIDERS[e['agent']]
 if not _conf(c)['on']: return False,None,'cloud agents are turned off'
 keys,why=_keys(c,e['target'],receivers,e['agent'],now)
 if not keys: return False,None,why
 if not any(_bd._listens(x,o,now) for x in keys): return False,None,'its AI Hub receiver is not running'
 if any(p['base'] in x['spent'] or e['agent'] in x['spent'] for x in keys): return False,0.0,'out of usage'
 vals=[v[0] for k in {e['target']}|{x['id'] for x in keys} for a in (p['base'],e['agent']) for v in levels.get((k,a),[])]
 return True,(min(vals) if vals else None),''
def cloud_look(c,t,e,receivers,o,levels,load,s,now,uptimes):
 """(usage left, uptime, '') when a cloud entry can take t now, else (None, None, why)."""
 why=cloud_block(c,t,e,now) or _rr.blocks(c,t,e,now)
 if why: return None,None,why
 if load.get(e['id'],0)>=e['max_parallel']: return None,None,'busy'
 ok,left,why=cloud_state(c,e,receivers,o,levels,now)
 if not ok: return None,None,why
 if left is not None and left<s['min_left']: return None,None,'low on usage'
 up=_bd._uptime_of(uptimes or {},receivers,e['target'])
 if up is not None and up*100<s['mostly_online']: return None,None,'online too little'
 return left,up,''
def cloud_entry_check(c,target,agent,model,enabled):
 """hubstore/board.py board_agent_set: a cloud agent goes on the list only while they are on, and on one named computer (its plan is that computer's)."""
 p=PROVIDERS[agent]
 if not target: raise ValueError(f"Name the computer for {p['name']}: it is started there, with the plan that computer is signed in to")
 if target.startswith(('label:','oc_')): raise ValueError(f"{p['name']} is started by a computer, not by a connected app")
 if enabled and not _conf(c)['on']: raise ValueError('Turn cloud agents on first (Board, Cloud agents)')
 if p['guided'] and model: raise ValueError('You pick the model on the provider\'s page when you start it')

# ---- what goes out ----
def _new_run(c,t,e,mode,state,prompt,now,handoff='',group=()):
 l,why=_repo(c,t['project'])
 if why: raise ValueError(why)
 row=c.execute('SELECT environment FROM cloud_projects WHERE project=?',(t['project'],)).fetchone(); id='cr_'+secrets.token_hex(6)
 for old in c.execute(f"SELECT id,handoff FROM cloud_runs WHERE task=? AND state IN ({','.join('?'*len(OPEN))})",(t['id'],*OPEN)).fetchall():
  c.execute("UPDATE cloud_runs SET state='left',prompt='',updated=? WHERE id=?",(now,old['id'])); _withdraw(c,old['handoff'],now)
 c.execute('INSERT INTO cloud_runs(id,task,project,entry,provider,handoff,mode,state,repo,base,base_sha,base_rev,folder,branch,environment,prompt,mates,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
  (id,t['id'],t['project'],e['id'],e['agent'],handoff,mode,state,l['repo'],l['branch'],l['synced_sha'],l['synced_rev'],l['folder'] or '','aihub/'+id[3:],
   row['environment'] if row and e['agent']=='codex-cloud' else '',prompt,','.join(['',*(m['id'] for m in group),'']) if group else '',now,now))
 return c.execute('SELECT * FROM cloud_runs WHERE id=?',(id,)).fetchone()
def cloud_prompt(c,t,product=None,group=()):
 """The task's words for a cloud agent. It has no hub, no other files and nobody to ask, so this says only what the task is, what done means and what
 to fix; the hub's own lines (its tools, skills, notes and folders) stay here. A title from outside is only in the quoted text (board._to_agent), and the
 line of hubstore/git_work.py that forbids a push goes, since a cloud agent hands its work back with one."""
 from hubstore.acceptance import ac_prompt_lines
 from hubstore.git_work import NAMES, SEND_LINE
 def ours(x):
  if not x: return x
  x=_bd._to_agent(x); f={k:x[k] or '' for k in ('detail','fix')}
  for n in NAMES.values(): f={k:v.replace(SEND_LINE.format(forge=n)+'\n\n','').replace(SEND_LINE.format(forge=n),'') for k,v in f.items()}
  return dict(x,**f)
 t,product,group=ours(t),ours(product),[ours(m) for m in group]
 parts=[f"Task: {t['title']}",'',t['detail'] or '(No more detail was given.)','']
 for i,m in enumerate(group,2): parts+=[f"Also part of this task, {i}. {m['title']}",'',_cut(m['detail'] or '',8000),'',*(['What was said about that part since:','',_cut(m['fix'],4000),''] if m['fix'] else [])]
 parts+=ac_prompt_lines(c,t)
 from hubstore.people_tasks import people_answer_lines
 parts+=people_answer_lines(c,t,group)   # 1.259.0: what a person wrote for this work
 if product: parts+=[f"It is part of a larger piece of work, \"{product['title']}\". That is background only: do this task and nothing more.",'',_cut(product['detail'] or '',4000),'']
 if t['stage']=='fix' and (t['fix'] or t['review']):
  parts+=['This was done before and needs another pass. The earlier work may already be in the repository. What to fix:','',_cut(t['fix'] or t['review'],12000),'']
 elif t['fix']: parts+=['What was said about it since:','',_cut(t['fix'],12000),'']
 return _cut('\n'.join(parts),PROMPT_MAX)
def _whole(r,text):
 """The task's words with where to work and how to hand the result back."""
 where=f" Only the folder {r['folder']} belongs to this project: leave everything outside it as it is." if r['folder'] else ''
 return (f"Work in the GitHub repository {r['repo']}, starting from its branch {r['base']} (commit {r['base_sha'][:12]}).{where}\n\n{text.rstrip()}\n\n"
  f"How to hand it back: commit your work and push it to a new branch named {r['branch']} in that repository. Do not push to {r['base']} or any other branch that is "
  "already there, do not merge anything and do not change the repository's settings. Leave binary files as they are and do not rename files: keep the old "
  "file's change and the new file apart if you must. If you cannot push, say so and leave the work where it is.\n"
  "Nobody can answer questions while you work. End with a short account: what changed, how you checked it, what is left, and the name of the branch.")
def cloud_send(t,e,prompt):
 """hubstore/board.py _send: start t with cloud entry e: a hand-off to its computer, whose client runs the provider's own command."""
 from hubstore.prompt_handoffs import prompt_new
 with connect() as c:
  why=_may_go(c,t,_group(c,t)[1],e,time.time(),text=prompt)
  if why: raise ValueError(why)
  ask=_bd._asks(c,t)
 def link(c,id):
  r=_new_run(c,t,e,'start','sent','',time.time(),id,_group(c,t)[1])
  c.execute('UPDATE prompt_handoffs SET prompt=? WHERE id=?',(_whole(r,prompt),id))
 h=prompt_new('web',prompt,e['target'],e['agent'],e['model'],background=not ask,project=t['project'],long=True,link=link)
 return h['id'],h.get('warning','')
def cloud_claim(c,handoff):
 """What the computer that took a cloud hand-off needs to know, or None when it is an ordinary one."""
 r=c.execute('SELECT * FROM cloud_runs WHERE handoff=?',(handoff,)).fetchone()
 return dict(run=r['id'],mode=r['mode'],provider=r['provider'],repo=r['repo'],base=r['base'],base_sha=r['base_sha'],folder=r['folder'],branch=r['branch'],pull=r['pull'],
  environment=r['environment'],minutes=RUN_MINUTES) if r else None
def cloud_handoff(c,handoff): return bool(c.execute('SELECT 1 FROM cloud_runs WHERE handoff=?',(handoff,)).fetchone())

# ---- what the computer says while it runs ----
def _page(provider,url):
 """A provider's page, when the link is https and on that provider's own site, without a query."""
 try: p=urlsplit(url or '')
 except ValueError: return ''
 return f'https://{p.hostname}{p.path}'[:400] if p.scheme=='https' and p.hostname in PROVIDERS[provider]['sites'] and not p.username and not p.port and re.fullmatch(r'[A-Za-z0-9/_.~-]*',p.path or '') else ''
def cloud_report(device_id,handoff_id: str,state: str='',thread: str='',url: str='',note: str='',tokens: int=0,sha: str=''):
 """Device (client aihub-1.95.0): how the cloud task of a hand-off this computer took is going. state: starting (asked right before the provider's
 command; nothing is started without the answer, and with wait in it the computer asks again in a moment), running (the provider took it; thread
 and url name it), failed (the provider says it did not work; that is a no only before it took the task) or none (only looking in). starting is also answered
 with stop when something changed since the hand-out, or when only a person may start this task again (_start). sha: a commit of the linked branch, to learn which revision it is
 (revision in the answer, null when the hub does not know it). The answer's stop says to stop waiting: a person stopped it or the task moved on."""
 if state not in ('','starting','running','failed'): raise ValueError('state is starting, running or failed')
 if any(not isinstance(x,str) for x in (thread,url,note,sha)) or isinstance(tokens,bool) or not isinstance(tokens,int): raise ValueError('thread, url, note and sha are text, tokens a number')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM cloud_runs WHERE handoff=?',(handoff_id,)).fetchone()
  h=c.execute('SELECT status,claimed_by FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
  if not r or not h or h['claimed_by']!=device_id: raise ValueError('That is no cloud task of yours')
  t=c.execute('SELECT handoff FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
  if state=='starting' and h['status']=='claimed' and r['state']=='sent' and t and not t['handoff'] and now-r['created']<LINKING: return dict(stop=False,wait=True)
  if h['status']!='claimed' or r['state'] not in OPEN or not t or t['handoff']!=handoff_id: return dict(stop=True)
  if state=='starting':
   if r['mode']!='start' or r['state'] not in ('sent','starting'): raise ValueError('That cloud task was started already')
   if not _start(c,r,now): _bd.BOARD_WAKE.set(); return dict(stop=True)
  if state in ('starting','running') and r['state']=='sent': _ask_used(c,[r['task'],*r['mates'].split(',')])
  f=dict(device=device_id,seen=now,updated=now)
  if re.fullmatch(r'[A-Za-z0-9_-]{6,100}',thread): f['thread']=thread
  page=_page(r['provider'],url)
  if page: f['url']=page
  if note: f['note']=_cut(redact(' '.join(note.split())),300)
  if 0<tokens<10**12: f['tokens']=tokens
  if state=='starting': f.update(state='starting',started=r['started'] or now)
  if state=='running' and r['state'] in ('sent','starting'):
   f.update(state='running',started=now); _bd._event(c,r['task'],f"{PROVIDERS[r['provider']]['name']} took it: it works in the cloud now",now)
  if state=='failed' and r['mode']=='start':
   f['state']='running' if r['state']=='running' or r['thread'] or 'thread' in f else 'failed'   # once it was taken it may still be working, or have left some work
   if f['state']=='failed': _ask_back(c,r,now)
  c.execute(f"UPDATE cloud_runs SET {','.join(k+'=?' for k in f)} WHERE id=?",(*f.values(),r['id']))
  from hubstore.board_pickup import progressed
  if note or state: progressed(c,handoff_id,now)
  out=dict(stop=False)
  if sha:
   if not SHA_RE.fullmatch(sha): raise ValueError('sha is a whole commit id')
   out['revision']=r['base_rev'] if sha==r['base_sha'] else _revision(c,r['project'],sha)
 return out
def _start(c,r,now):
 """Whether run r may be started now: the last question before the provider's command, and the only place that says yes to it. After a no nothing was
 started, so the task waits in To do as before, or needs you when the provider may have had it already (_once)."""
 t=_bd._row(c,r['task']); group=_mates(c,r); before=_once(c,t,group,run=r) if r['state']=='sent' else None   # asked again (its answer was lost): that was settled the first time
 if before:   # whatever sent it here, no person asked for it since
  _withdraw(c,r['handoff'],now); _bd._set(c,t['id'],now,status='todo',handoff='',note=''); c.execute('DELETE FROM cloud_runs WHERE id=?',(r['id'],))   # it never was one: the earlier run is what the task shows
  _ask_you(c,*before,now); return False
 why=_may_go(c,t,group,c.execute('SELECT * FROM board_agents WHERE id=?',(r['entry'],)).fetchone() or dict(id=r['entry']),now,run=r)
 if why: _put_off(c,t,r,why,now)
 return not why
def _put_off(c,t,r,why,now):
 """Run r was not started: its task waits in To do again, with no try counted."""
 _ask_back(c,r,now)
 _withdraw(c,r['handoff'],now); c.execute("UPDATE cloud_runs SET state='failed',note=?,updated=? WHERE id=?",(_cut('Not started: '+why,300),now,r['id']))
 _bd._set(c,t['id'],now,status='todo',handoff='',note=_cut('Waits: '+why,_bd.NOTE_MAX)); _bd._event(c,t['id'],f"Not started in {PROVIDERS[r['provider']]['name']}: {why}",now)
def _revision(c,project_id,sha):
 x=c.execute('SELECT revision FROM git_link_revs WHERE project=? AND sha=? ORDER BY revision DESC LIMIT 1',(project_id,sha)).fetchone()
 if x: return x[0]
 l=c.execute('SELECT synced_sha,synced_rev FROM git_links WHERE project=?',(project_id,)).fetchone()
 return l['synced_rev'] if l and l['synced_sha']==sha else None

# ---- what became of it ----
def _withdraw(c,handoff,now):
 if handoff: c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=?,detail='The task moved on' WHERE id=? AND status IN ('pending','claimed')",(now,handoff))
def _needs(c,t,r,state,why,now):
 c.execute('UPDATE cloud_runs SET state=?,updated=? WHERE id=?',(state,now,r['id'])); _bd._needs_you(c,t,why,now)
def cloud_collect(c,t,hs,reply,label,now):
 """hubstore/board.py: the hand-off of a cloud task ended. True when that was dealt with here; False lets the board go on as with any agent's
 answer. A cloud task that was started, or may have been, is never started a second time by itself: it may still be working and using the plan."""
 r=c.execute('SELECT * FROM cloud_runs WHERE handoff=?',(t['handoff'],)).fetchone()
 if not r:
  if hs=='answered': c.execute("UPDATE cloud_runs SET since=since||? WHERE task=? OR mates LIKE ?",(f",{t['id']},",t['id'],f"%,{t['id']},%"))   # another agent did it: what a cloud run left open is settled (_empty_handed)
  return False
 name=PROVIDERS[r['provider']]['name']
 if hs=='failed' and _bd.OUT_OF_USAGE.search((reply or '')[:2000]):   # its plan ran out: the same agent on that computer waits for it too
  e=c.execute('SELECT * FROM board_agents WHERE id=?',(r['entry'],)).fetchone(); _bd._empty(c,dict(e) if e else None,reply,now)
 if hs=='answered':
  c.execute("UPDATE cloud_runs SET state='back',updated=? WHERE id=?",(now,r['id'])); c.execute('DELETE FROM cloud_choice WHERE task=?',(t['id'],)); return False
 if r['state']=='failed' or r['state']=='sent':   # it never got going: this computer did not ask to start it, or the provider turned it down
  c.execute("UPDATE cloud_runs SET state='failed',updated=? WHERE id=?",(now,r['id']))
  if cloud_wanted(c,t)!=r['entry']: return False   # the board picked it: another agent on the list takes over, as always
  c.execute('DELETE FROM cloud_choice WHERE task=?',(t['id'],))
  _bd._failed_try(c,t['id'],label,reply or hs,now)
  _bd._needs_you(c,t,f'{name} could not do it: '+_cut(reply or f'the computer {hs} it',200)+' Give it to a cloud agent again, or press Back to To do and another agent takes it',now)
  return True
 why=_cut(reply or 'The computer that started it stopped waiting for it',220)
 _needs(c,t,r,'wait_result',f"{name}: {why.rstrip('.')}. It is not started again by itself. Look at its page, then bring its result back here",now)
 return True
def cloud_untaken(c,t,label,minutes,now):
 """hubstore/board.py: no computer took this hand-off in time. True when it was only to bring a result back: the work is done or still going at the
 provider, so the task needs you instead of going out again."""
 r=c.execute('SELECT * FROM cloud_runs WHERE handoff=?',(t['handoff'],)).fetchone()
 if r and r['mode']!='fetch': c.execute("UPDATE cloud_runs SET state='left',prompt='',updated=? WHERE id=?",(now,r['id'])); return False   # now, not at the next look: then it would seem newer than the next agent's work
 if r: _needs(c,t,r,'wait_result',f'Nobody at {label} took it in {minutes} minutes, so its result was not fetched. Bring it back again once that computer is there',now)
 return bool(r)
def cloud_waits(c,task):
 """Whether a cloud run of this task is not over (it is out, waits for you to start it, or waits for its result), or the run of its group's first task that
 does it along: what you say about it waits for that result."""
 return bool(c.execute(f"SELECT 1 FROM cloud_runs WHERE task=? AND state IN ({','.join('?'*len(OPEN))}) LIMIT 1",(task,*OPEN)).fetchone() or _along(c,_bd._row(c,task)))

# ---- never twice by itself ----
def _last(c,task): return c.execute('SELECT * FROM cloud_runs WHERE task=? ORDER BY created DESC,id DESC LIMIT 1',(task,)).fetchone()
def _mates(c,r):
 """The tasks run r takes along with its own that are still as they were then: in its group, and waiting for it in To do."""
 ids={m['id'] for m in _group(c,_bd._row(c,r['task']))[1]}; return [_bd._row(c,x) for x in r['mates'].split(',') if x in ids]
def _took(c,task,but=''):
 """The latest run (but this one) in which a provider may have had this task, on its own or along with its group's first task, whatever became of it; None
 when there was none. A run that no computer started, or that the provider turned down before it took it, is none."""
 guided=[k for k,p in PROVIDERS.items() if p['guided']]   # these you start yourself, so the hub cannot know that you did not
 return c.execute(f"SELECT * FROM cloud_runs WHERE (task=? OR mates LIKE ?) AND id<>? AND state<>'failed' AND (started>0 OR mode='fetch' OR provider IN ({','.join('?'*len(guided))})) "
  'ORDER BY created DESC,id DESC LIMIT 1',(task,f'%,{task},%',but,*guided)).fetchone()
def cloud_asked(c,task,now):
 """A person sends this task to work, by an act of their own: Back to To do, a fix, a reply, Give it, or handing it back after taking it over. Nothing else
 calls this. It lasts while the task is on its way (board._set lets go of it otherwise) and is used up by the start, unless that start came to nothing."""
 c.execute('INSERT INTO cloud_asked(task,at) VALUES(?,?) ON CONFLICT(task) DO UPDATE SET at=excluded.at',(task,now))
def _asked(c,t): return t['status'] in ('todo','underway') and bool(c.execute('SELECT 1 FROM cloud_asked WHERE task=?',(t['id'],)).fetchone())
def _ask_used(c,tasks): tasks=[x for x in tasks if x]; c.execute(f"DELETE FROM cloud_asked WHERE task IN ({','.join('?'*len(tasks))})",tasks)
def _ask_back(c,r,now):
 """Run r was allowed to start and was not taken after all (a clear no): what a person had asked for still stands."""
 for x in [r['task'],*r['mates'].split(',')]*bool(r['started']):
  if x and _took(c,x,r['id']): cloud_asked(c,x,now)
def _once(c,t,group=(),given=False,run=None):
 """The rule: a task that a provider may have had before starts there again only when a person asked for it since. (the task of t and its group for which that
 is not so, its earlier run), or None when t may start. Asking for the group's first task asks for what went along with it then."""
 ok=given or _asked(c,t)
 for m in (t,*group):
  r=_took(c,m['id'],run['id'] if run else '')
  if r and not (ok if t['id'] in (m['id'],r['task']) else _asked(c,m)): return m,r
 return None
def _empty_handed(t,r):
 """Whether run r brought nothing back for t, and no other agent did it since."""
 return r['state']!='back' and f",{t['id']}," not in r['since']
def _along(c,t):
 """The run that does t along with its group's first task, while t waits for that in To do; None once you sent t out on its own."""
 if t['status']!='todo' or _asked(c,t): return None
 r=c.execute('SELECT * FROM cloud_runs WHERE mates LIKE ? ORDER BY created DESC,id DESC LIMIT 1',(f"%,{t['id']},%",)).fetchone(); own=_took(c,t['id'])
 if not r or not (r['state']=='sent' or own and own['id']==r['id']): return None
 lead,mine=_group(c,t); return r if r['state'] in OPEN or r['state']=='back' and lead and lead['id']==r['task'] and any(m['id']==t['id'] for m in mine) else None
def cloud_put_back(c,task,now):
 """hubstore/board.py: a person pressed Back to To do: what is in the cloud is no longer followed, and any agent may take the task."""
 c.execute(f"UPDATE cloud_runs SET state='left',prompt='',updated=? WHERE task=? AND state IN ({','.join('?'*len(OPEN))})",(now,task,*OPEN)); c.execute('DELETE FROM cloud_choice WHERE task=?',(task,)); cloud_asked(c,task,now)
def cloud_owes(c,t):
 """Whether a cloud run that brought nothing back (stopped, turned down, no longer followed) is the last thing that was done for t."""
 r,had=_last(c,t['id']),_took(c,t['id'])
 return bool(had and _empty_handed(t,had) or r and r['state'] in ('failed','stopped') and (t['sent'] or 0)<r['updated'])
def cloud_held(c,t):
 """Whether only a person may send task t back to work now: its cloud run is not over, or it brought nothing back and you did not ask for it again since. A task
 on its way to another agent after a clear no is not held."""
 r=_last(c,t['id'])
 if r and r['state'] in OPEN or _along(c,t): return True
 if _asked(c,t) or t['status'] not in ('needs_you','review','todo'): return False
 if t['status']!='todo': return cloud_owes(c,t)
 had=_took(c,t['id']); return bool(had and _empty_handed(t,had))
def cloud_going(c,t):
 """Whether t's work may be going on at the provider now, also when you stopped waiting for it. Such a task is not taken off the board by itself."""
 r=_last(c,t['id'])
 return bool(r and (r['state'] in OPEN and r['state']!='sent' or t['status']=='needs_you' and r['state']=='stopped' and r['started'] and (t['sent'] or 0)<r['updated']))
def cloud_closed(c,t):
 """Whether t is done without the result of its last cloud run: a person accepted it as it is, so a reply that waited for that result starts nothing."""
 return t['status']=='done' and cloud_owes(c,t)
def _ask_you(c,t,r,now):
 """Task t needs you: only you start again what the provider may have had in run r."""
 name=PROVIDERS[r['provider']]['name']; over='press Back to To do to start over'
 if r['task']!=t['id'] and r['state']!='back':
  lead=c.execute('SELECT title FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
  why=f"It went to {name} with \"{_cut(lead['title'],80) if lead else 'another task'}\", and that work may be going on or be done. Press Back to To do to start it on its own"
 elif not _empty_handed(t,r) and r['state'] not in OPEN: why=f'It needs another round, and {name} had it before, so only you start it there again. Press Back to To do and it goes out'
 elif r['state']=='stopped': why=f'You stopped waiting for {name}, and its work may have gone on there. Bring its result back, or {over}'
 else:
  _withdraw(c,r['handoff'],now); start=r['state']=='wait_start'
  _needs(c,t,r,'wait_start' if start else 'wait_result',f'You may have started it in {name} already. Paste its pull request or branch in the task, or {over}' if start else
   f'Its cloud work may still be going on, so it is not started again by itself. Bring its result back, or {over}',now); return
 _bd._needs_you(c,t,why,now)
def cloud_again(c,t,now,group=()):
 """hubstore/board.py _plan: task t (with the tasks of its group) is in To do and nobody has it. True when only a person sends it to work again: then it needs
 you, and no agent takes it. After a result came back another agent on the list may do the next round; a cloud agent only when you say so (_once)."""
 r=_last(c,t['id'])
 if r and r['state'] in OPEN and r['state']!='sent': _ask_you(c,t,r,now); return True
 r=_along(c,t)
 if r and r['state']=='sent': _put_off(c,_bd._row(c,r['task']),r,'its task group changed after it went out',now)   # nothing was started: each goes out with its own words
 for m in (t,*group):
  r=_took(c,m['id'])
  if not r or r['task']==t['id']!=m['id'] or _asked(c,m): continue
  if _empty_handed(m,r): _ask_you(c,m,r,now); return True
 return False
def cloud_yours(c,t,group,now):
 """hubstore/board.py _plan: no agent can take task t now. True when the list has only cloud agents for it and one had it before: then it needs you, since
 nothing else would ever move it."""
 had=_once(c,t,group)
 if not had or not cloud_wanted(c,t) and any(not is_cloud(e['agent']) and _bd._allowed(c,e,t,None) for e in c.execute('SELECT * FROM board_agents WHERE enabled=1')): return False
 _ask_you(c,*had,now); return True
def _merge_wait(c,t,now=None):
 r=c.execute('SELECT 1 FROM cloud_runs WHERE handoff=?',(t['handoff'],)).fetchone() if t is not None and t['handoff'] else None
 return 'a change made in the cloud waits for your yes' if r and _conf(c)['merge']!='board' else ''
_bd.MERGE_HOLDS.append(_merge_wait)
def cloud_tick(c,now):
 """Each look at the board: a run whose task moved on (cancelled, done, sent back, given to another agent) is no longer followed and its hand-off is
 withdrawn, so a computer that has it starts nothing. A computer that took one and went quiet is no longer waited for. A task that something
 other than you put back in To do while its cloud work may be going on needs you again. What old runs said goes."""
 for r in c.execute(f"SELECT r.*,t.status,t.handoff AS now_with,h.status AS hs,h.claimed,h.worker_proposal FROM cloud_runs r LEFT JOIN board_tasks t ON t.id=r.task LEFT JOIN prompt_handoffs h ON h.id=r.handoff "
   f"WHERE r.state IN ({','.join('?'*len(OPEN))})",OPEN).fetchall():
  out=r['state'] in ('sent','starting','running','fetching')
  if out and r['status'] is not None and r['now_with']==r['handoff']:
   if r['hs']!='claimed' or r['worker_proposal']: continue
   last=max(r['seen'],r['claimed'] or 0,r['updated'] if r['state']=='fetching' else 0,_bd.STARTED); why=''   # a hub that was off heard nothing either
   if now-last>SILENT: why=f'The computer that took it has said nothing for {SILENT//60} minutes'
   elif r['state'] in ('starting','running') and now-(r['started'] or r['claimed'] or now)>RUN_MINUTES*60+LATE: why=f'It took longer than {RUN_MINUTES//60} hours'
   if why: c.execute("UPDATE prompt_handoffs SET status='expired',finished=?,detail=? WHERE id=? AND status='claimed'",(now,why,r['handoff']))   # board._collect goes on from there (cloud_collect)
   continue
  if r['status']=='todo' and not r['now_with'] and r['state']!='sent' and cloud_again(c,_bd._row(c,r['task']),now): continue
  if not out and r['status']=='needs_you': continue
  if r['status']=='needs_you' and not r['now_with'] and r['state']!='sent' and not r['worker_proposal']:   # the board itself stopped with it (a fault): its result can still be fetched
   _withdraw(c,r['handoff'],now); c.execute("UPDATE cloud_runs SET state='wait_result',updated=? WHERE id=?",(now,r['id'])); continue
  c.execute("UPDATE cloud_runs SET state='left',prompt='',updated=? WHERE id=?",(now,r['id'])); _withdraw(c,r['handoff'],now)
 c.execute("DELETE FROM cloud_asked WHERE task IN (SELECT id FROM board_tasks WHERE status NOT IN ('todo','underway'))")
 old=f"state NOT IN ({','.join('?'*len(OPEN))}) AND updated<? AND project NOT IN {HELD_PROJECTS} AND task NOT IN (SELECT id FROM board_tasks WHERE status NOT IN ('done','cancelled'))"
 c.execute("DELETE FROM cloud_runs WHERE started=0 AND mode='start' AND "+old,(*OPEN,now-KEEP_DAYS*86400))
 c.execute("UPDATE cloud_runs SET prompt='',note='',thread='',url='' WHERE (prompt<>'' OR note<>'' OR thread<>'' OR url<>'') AND "+old,(*OPEN,now-KEEP_DAYS*86400))   # that the provider had it stays as long as the task (_took)

# ---- a person hands a task over, stops it, brings its result back ----
def _entry(c,id):
 r=c.execute('SELECT * FROM board_agents WHERE id=?',(id,)).fetchone()
 if not r or not is_cloud(r['agent']): raise ValueError('That cloud agent is not on the board\'s list')
 if not r['enabled']: raise ValueError('That cloud agent is turned off on the board\'s list')
 return dict(r)
def _run(c,task):
 r=c.execute('SELECT * FROM cloud_runs WHERE task=? ORDER BY created DESC,id DESC LIMIT 1',(task,)).fetchone()
 if not r: raise ValueError('That task was not given to a cloud agent')
 return r
def _with(t,r):
 """Whether the task still waits for this run."""
 return t['handoff']==r['handoff'] if t['handoff'] else t['status']=='needs_you'
def cloud_give(task: str,entry: str='',older: bool=False):
 """Admin: give a task in To do to a cloud agent on the board's list (entry: its id; empty: to any agent again). older: start from what GitHub has
 when it does not have the latest revision. Codex Cloud starts at the board's next look, once the board's rules let it. Claude Code in the cloud is
 started by you: the task moves to Needs you with the text and a link that fills it in."""
 if not isinstance(older,bool): raise ValueError('older is true or false')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task)
  if t['kind']!='task': raise ValueError('Give a cloud agent one task: open one of this item\'s tasks')
  if not entry:
   c.execute('DELETE FROM cloud_choice WHERE task=?',(task,)); _bd._event(c,task,'Any agent on the list may take it again: set by you',now)
  else:
   e=_entry(c,entry); p=PROVIDERS[e['agent']]
   if t['status']!='todo' or t['handoff']: raise ValueError('Only a task still in To do is given to a cloud agent. Press Back to To do first')
   cloud_asked(c,task,now)
   c.execute('INSERT INTO cloud_choice(task,entry,older,at) VALUES(?,?,?,?) ON CONFLICT(task) DO UPDATE SET entry=excluded.entry,older=excluded.older,at=excluded.at',(task,entry,int(older),now))
   if _bd._allowed(c,e,t,None) is False: raise ValueError('That cloud agent is kept to other projects')
   if p['guided']: _offer(c,t,e,now)
   else:
    why=cloud_block(c,t,e,now,True)
    if why and BEHIND not in why: raise ValueError(why[0].upper()+why[1:])
    _bd._event(c,task,f"Given to {p['name']} by you"+(', from what GitHub has now' if older else ''),now)
  out=_bd._view(c,_bd._row(c,task),True)
 _bd.BOARD_WAKE.set()
 return out
def _offer(c,t,e,now):
 """A cloud agent only a person can start: the text and the link wait on the task. The same rules decide as when the board hands work out."""
 p=PROVIDERS[e['agent']]; s=_bd._settings(c); lead,group=_group(c,t)
 if any(m['id']==t['id'] for m in group): raise ValueError(f'It goes with "{_cut(lead["title"],80)}" (task group {_bd._group_of(c,t)}): give that one')
 product=c.execute('SELECT * FROM board_tasks WHERE id=?',(t['product'],)).fetchone() if t['product'] else None
 text=cloud_prompt(c,t,product,group); why=_may_go(c,t,group,e,now,True,text) or _rr.cap_reached(c,t,now,'work')
 if not why:
  n=c.execute(f"SELECT count(*) FROM cloud_runs WHERE entry=? AND state IN ({','.join('?'*len(OPEN))})",(e['id'],*OPEN)).fetchone()[0]
  if n>=e['max_parallel']: why=f"it has {n} task{'' if n==1 else 's'} already, its limit on the board's list"
 if not why:
  rx,o=_bd._receivers(c,now); ok,left,no=cloud_state(c,e,rx,o,_bd._levels(c,now),now)
  why='' if ok or no=='its AI Hub receiver is not running' else no   # the computer is only needed to bring the result back
  if not why and left is not None and left<s['min_left']: why='your plan is low on usage'
 if why: raise ValueError(why[0].upper()+why[1:])
 r=_new_run(c,t,e,'start','wait_start','',now,group=group); c.execute('UPDATE cloud_runs SET prompt=? WHERE id=?',(_whole(r,text),r['id']))
 _ask_used(c,[t['id'],*(m['id'] for m in group)]); _rr.counted(c,t,now,'work')
 _bd._event(c,t['id'],f"Given to {p['name']} by you: you start it on its page",now)
 _bd._set(c,t['id'],now,status='needs_you',assignee=e['id'],note=f"Start it in {p['name']}: open the task for the text and the link")
def _parse(r,link):
 """What a person pasted: ('page', url), ('pull', number) or ('branch', name). ValueError says what fits."""
 link=(link or '').strip(); p=PROVIDERS[r['provider']]
 if not link: return 'branch',r['branch']
 if '://' not in link and not link.startswith('github.com/'):
  if not BRANCH_RE.fullmatch(link): raise ValueError('Paste the link of the pull request, or the name of the branch')
  kind,val='branch',link
 else:
  try: u=urlsplit(link if '://' in link else 'https://'+link)
  except ValueError: raise ValueError('That link cannot be read') from None
  if u.scheme!='https' or u.username or u.port: raise ValueError('Paste an https link')
  if u.hostname in p['sites']:
   page=_page(r['provider'],link)
   if not page or (r['provider']=='claude-cloud' and not SESSION_RE.fullmatch(urlsplit(page).path)): raise ValueError('That is not the page of one session')
   return 'page',page
  if u.hostname not in ('github.com','www.github.com'): raise ValueError(f"Paste a link on github.com, or the page of the session on {p['sites'][0]}")
  m=re.fullmatch(r'/([^/]+/[^/]+)/(?:pull/(\d{1,9})(?:/.*)?|tree/(.+?)/?)',u.path)
  if not m: raise ValueError('That is not the link of a pull request or a branch')
  if m.group(1).casefold()!=r['repo'].casefold(): raise ValueError(f"That is another repository: this project is linked to {r['repo']}")
  if m.group(2): return 'pull',int(m.group(2))
  from urllib.parse import unquote
  kind,val='branch',unquote(m.group(3))
  if not BRANCH_RE.fullmatch(val): raise ValueError('That is not the name of a branch')
 if val==r['base']: raise ValueError(f"{val} is the branch the project itself is linked to: what lands there comes to the hub through the Git link")
 return kind,val
def cloud_result(task: str,link: str=''):
 """Admin: tell the hub about a cloud task. link: its page at the provider (kept, and shown on the task), or its pull request or branch on GitHub
 (then the computer fetches it and the task goes on to review). Empty: look for the branch the cloud agent was asked to use."""
 from hubstore.prompt_handoffs import prompt_new
 if not isinstance(link,str) or len(link)>1000: raise ValueError('link is one link or the name of a branch')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task); r=_run(c,task); kind,val=_parse(r,link); name=PROVIDERS[r['provider']]['name']
  if kind=='page':
   if r['state'] not in ('wait_start','wait_result','running') or not _with(t,r): raise ValueError('This cloud task is over')
   c.execute("UPDATE cloud_runs SET url=?,state=CASE WHEN state='wait_start' THEN 'wait_result' ELSE state END,started=CASE WHEN started=0 THEN ? ELSE started END,updated=? WHERE id=?",(val,now,now,r['id']))
   if r['state']=='wait_start':
    _bd._event(c,task,f'You started it in {name}',now); _bd._set(c,task,now,note=f'{name} works on it. When it is done, paste its pull request or branch in the task')
   return _bd._view(c,_bd._row(c,task),True)
  if t['status']!='needs_you' or t['handoff'] or r['state'] not in ('wait_start','wait_result','stopped','failed'): raise ValueError('Its result cannot be fetched now: '+('it is still being worked on' if r['state'] in OPEN else 'the task has moved on'))
  e=c.execute('SELECT * FROM board_agents WHERE id=?',(r['entry'],)).fetchone()
  if not e: raise ValueError('The cloud agent it was given to is off the board\'s list: add it again to fetch its result')
  if not _bd._owners(c,e['target']): raise ValueError("That is another person's computer")
  rx,o=_bd._receivers(c,now); reports=_ready_reports(c,now)
  keys=[x for x in _bd._keys_of(rx,e['target']) if not x['expired'] and not x['app'] and (reports.get(x['id']) or {}).get('git',{}).get('ok')]
  if not keys: raise ValueError(_bd._target_label(c,e['target'])+' cannot fetch it: it needs git and AI Hub client aihub-1.95.0 or newer')
  if not any(_bd._listens(x,o,now) for x in keys): raise ValueError(_bd._target_label(c,e['target'])+' is not there now: its AI Hub receiver has to run to fetch it')
  e=dict(e)
 what=f'pull request {val}' if kind=='pull' else 'branch '+val
 def put(c,hid):
  t=_bd._row(c,task); r2=_run(c,task)
  if t['status']!='needs_you' or t['handoff'] or r2['id']!=r['id']: raise ValueError('The task has moved on: open it again')
  c.execute("UPDATE cloud_runs SET handoff=?,mode='fetch',state='fetching',pull=?,branch=CASE WHEN ?='' THEN branch ELSE ? END,updated=? WHERE id=?",
   (hid,val if kind=='pull' else 0,val if kind=='branch' else '',val if kind=='branch' else '',now,r['id']))
  _bd._set(c,task,now,status='underway',stage=t['stage'] if t['stage'] in ('work','fix') else 'work',handoff=hid,assignee=e['id'],sent=now,note='')
  _bd._event(c,task,f'Its result is being fetched from GitHub ({what})',now)
  _bd.work_log.wl_attempt(c,task,hid,'work',e['id'],e['label'] or name,now)
 prompt_new('web',f'Bring back the result of a cloud agent from GitHub: {what}.',e['target'],e['agent'],'',background=True,project=t['project'],long=True,link=put)
 _bd.BOARD_WAKE.set()
 with connect() as c: return _bd._view(c,_bd._row(c,task),True)
def cloud_stop(task: str):
 """Admin: stop waiting for a cloud task. The task moves to Needs you. The providers have no command that ends the cloud task itself, so the answer's
 cloud.stop_note says what to do on its page."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_bd._row(c,task); r=_run(c,task); p=PROVIDERS[r['provider']]
  if r['state'] not in OPEN: raise ValueError('It is not in the cloud now')
  if not _with(t,r): raise ValueError('The task has moved on: open it again')   # a card that is out of date
  if t['handoff'] and t['handoff']==r['handoff']:
   if c.execute("SELECT worker_proposal FROM prompt_handoffs WHERE id=?",(r['handoff'],)).fetchone()[0]: raise ValueError('Its result is here already: it waits in Approvals')
   c.execute("UPDATE prompt_handoffs SET status='cancelled',finished=?,detail='Stopped by a person' WHERE id=? AND status IN ('pending','claimed')",(now,r['handoff']))
  c.execute("UPDATE cloud_runs SET state='stopped',prompt='',updated=? WHERE id=?",(now,r['id'])); c.execute('DELETE FROM cloud_choice WHERE task=?',(task,))
  _bd._event(c,task,f"You stopped waiting for {p['name']}",now)
  _bd._set(c,task,now,status='needs_you',handoff='',note=f"You stopped waiting for {p['name']}"+('' if r['state'] in ('sent','wait_start') else ': stop it on its page too'))
  out=_bd._view(c,_bd._row(c,task),True)
 _bd.BOARD_WAKE.set()
 return out

# ---- what people see ----
def start_link(r):
 """The provider's page with the repository, and the text while it fits a link, filled in (documented for Claude Code: docs/cloud-agents.md)."""
 url=f"{PROVIDERS[r['provider']]['page']}?repositories={quote(r['repo'],safe='/')}"
 full=url+'&prompt='+quote(r['prompt'],safe='')
 return (full,True) if len(full)<=LINK_MAX else (url,False)
def cloud_view(c,t,full=False):
 """A task's cloud part for its card and its window: how its latest cloud run stands, and with full whether it can be given to one."""
 r=c.execute('SELECT * FROM cloud_runs WHERE task=? ORDER BY created DESC,id DESC LIMIT 1',(t['id'],)).fetchone() if t['kind']=='task' else None; out=None
 if r and (full or r['state'] in OPEN):
  p=PROVIDERS[r['provider']]; on=r['state'] in OPEN
  out=dict(run=r['id'],provider=r['provider'],name=p['name'],state=r['state'],words=WORDS.get(r['state'],r['state']),open=on,url=r['url'] or p['page'],own_page=bool(r['url']),
   can_stop=on,stop_note=p['stop'] if r['state'] not in ('sent','wait_start') else '',started=r['started'] or None,seen=r['seen'] or None,note=r['note'],tokens=r['tokens'],
   computer=_bd._target_label(c,r['device']).removesuffix(' (computer)') if r['device'] else '',repo=r['repo'],branch=r['branch'],revision=r['base_rev'],
   pull=f"https://github.com/{r['repo']}/pull/{r['pull']}" if r['pull'] else '',
   can_fetch=bool(t['status']=='needs_you' and not t['handoff'] and r['state'] in ('wait_start','wait_result','stopped','failed')))
  if full and r['state']=='wait_start' and r['prompt']:
   out['prompt']=r['prompt']; out['start'],out['filled']=start_link(r)
 if not full: return out
 can=[]
 if t['kind']=='task' and t['status']=='todo' and not t['handoff'] and _conf(c)['on']:
  chosen,older=_choice(c,t['id'])
  for e in [dict(x) for x in c.execute(f"SELECT * FROM board_agents WHERE enabled=1 AND agent IN ({','.join('?'*len(CLOUD_AGENTS))}) ORDER BY created",CLOUD_AGENTS)]:
   why=cloud_block(c,t,e,given=True) if _bd._allowed(c,e,t,None) else 'it is kept to other projects'
   can.append(dict(id=e['id'],label=_bd._entry_label(c,e),provider=e['agent'],name=PROVIDERS[e['agent']]['name'],guided=PROVIDERS[e['agent']]['guided'],chosen=e['id']==chosen,older=older,
    why='' if BEHIND in why else why,behind=why if BEHIND in why else ''))
 return dict(run=out,agents=can) if out or can else None
def _project_view(c,pid,row=None):
 p=c.execute('SELECT id,name,revision FROM projects WHERE id=?',(pid,)).fetchone(); r=c.execute('SELECT * FROM cloud_projects WHERE project=?',(pid,)).fetchone(); l,why=_repo(c,pid)
 return dict(id=pid,name=p['name'] if p else pid,allowed=bool(r and r['allowed']),environment=r['environment'] if r else '',repo=l['repo'] if l else '',branch=l['branch'] if l else '',
  revision=p['revision'] if p else 0,on_github=l['synced_rev'] if l else None,behind=_behind(c,pid,l) if l else None,why=why)
def cloud_agents_get():
 """Admin: cloud agents on this hub: whether they are on, what leaves the computer (leaves), what each provider is, which of your computers can start
 one (or what is missing there), the ones on the board's list, and the projects with their GitHub repository and whether they are allowed."""
 now=time.time()
 with connect() as c:
  s=_conf(c); multi=_multi_user(c); rx,o=_bd._receivers(c,now); reports=_ready_reports(c,now); levels=_bd._levels(c,now); pcs={}
  for x in rx:
   tgt=x['pc'] or x['id']
   if x['app'] or x['expired'] or x['mode']=='off' or not _bd._owners(c,tgt): continue
   d=pcs.setdefault(tgt,dict(target=tgt,label=_bd._target_label(c,tgt).removesuffix(' (computer)'),listening=False,reported=False,can={a:_can(None,a) for a in CLOUD_AGENTS},versions={}))
   d['listening']=d['listening'] or _bd._listens(x,o,now); rep=reports.get(x['id'])
   if not rep: continue
   for a in CLOUD_AGENTS:
    why=_can(rep,a); d['can'][a]='' if not why or (d['reported'] and not d['can'][a]) else why
    if rep.get(PROVIDERS[a]['base'],{}).get('version'): d['versions'][a]=rep[PROVIDERS[a]['base']]['version']
   d['reported']=True
  agents=[]; ranks=_bd._ranks(c)
  for e in [dict(r) for r in c.execute(f"SELECT * FROM board_agents WHERE agent IN ({','.join('?'*len(CLOUD_AGENTS))}) ORDER BY created",CLOUD_AGENTS)]:
   ok,left,why=cloud_state(c,e,rx,o,levels,now); n=c.execute(f"SELECT count(*) FROM cloud_runs WHERE entry=? AND state IN ({','.join('?'*len(OPEN))})",(e['id'],*OPEN)).fetchone()[0]
   agents.append(dict(id=e['id'],agent=e['agent'],name=PROVIDERS[e['agent']]['name'],target=e['target'],label=_bd._entry_label(c,e),own_label=e['label'],rank=ranks.get(e['id'],0),model=e['model'],tier=e['tier'],enabled=bool(e['enabled']),
    max_parallel=e['max_parallel'],projects=_bd._json(e['projects'],[]),ready=ok,why=why,usage_left=left,running=n))
  archived={r[0] for r in c.execute('SELECT project FROM project_flags')}
  projects=[_project_view(c,r[0]) for r in c.execute('SELECT id FROM projects ORDER BY lower(name),id') if r[0] not in archived]
 return dict(on=s['on'],others=s['others'],merge=s['merge'],agreed=bool(s['agreed_at']),multi=multi,leaves=LEAVES,computers=sorted(pcs.values(),key=lambda d:d['label'].casefold()),
  agents=agents,projects=projects,providers=[dict(id=k,**{x:p[x] for x in ('name','plan','page','guided','stop')},terms=p.get('terms')) for k,p in PROVIDERS.items()])
