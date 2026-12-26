"""One approvals inbox (hub 1.43.0; docs/pending/ai-context-approvals.md): everything that waits for the owner's yes, and the rules that make it
wait, in one place (the portal's Settings, Approvals).

What can wait, and where its rule is kept. The inbox reads and writes the same storage the older settings use, so nothing moves, the older
operations keep working, and a rollback keeps every choice:
- deploys: what a save sends to a project's home computers. The hub-wide rule is access_settings' deploys (auto, approve, granted;
  hubstore/policy.py) and a project may have its own (deploy_rules). Waiting deploys are tasks in state held (hubstore/tasks.py). A key without
  the deploy action and the stop switch hold them too (hubstore/guardrails.py), and on a multi-user hub so does another person's save that sends
  work to a computer that is not theirs (people_deploys, hubstore/teamwork.py).
- removals: deleting files or restoring a revision by a key, in a project whose removals need the owner's yes (hubstore/removal_guard.py).
  Waiting removals are the asks recorded when one was refused, from the last WAITING_DAYS days, while no window is open for them.
- sign-ins: a computer asking for its own key (hubweb/device_signin.py adds its list to SOURCES). Listed so the owner sees it, but approved
  only by typing the code the computer shows, since the hub never lists those codes.
- skills and hub-wide memories (hub 1.52.0): a skill version or a hub-wide memory change that waits under the review rules (rules and queue in
  hubstore/review_rules.py, the meta 'content_review'; the inbox items, their diffs and applying a yes in hubstore/reviews.py).
On a multi-user hub the owner may also make one person's deploys or removals always wait (approval_rules, subject "person:<user id>"),
whatever the project's rule. A one-person hub has no such rules: every key is the owner's.

Deciding: approval_approve (a fresh sign-in, hubweb/portal_login.STEPUP) and approval_decline, by the item's id from approvals_inbox. A deploy is
approved for the exact revision the owner saw (tasks.deploy_approve). An approved removal lets the key that asked remove files and restore
revisions in that project for REMOVAL_PASS_MINUTES (approval_grants), and answers every ask of that key there; an ask recorded before 1.43.0
names no key, so approving it opens the project's window for everyone for OLD_ASK_WINDOW minutes. A declined removal is dismissed. Each
decision is kept in approval_decisions for the inbox's Recently decided list and, through /api/rpc, in the audit trail (hubweb/audit_web.py).

The owner decides in the portal. On a multi-user hub whose approvals_by is maintainers (hubstore/teamwork.py), a person signed in through
team sign-in (hubstore/sso.py, their page at /me) also decides deploys and removals in the projects they maintain, never their own asks and
never computers' sign-ins (approvals_mine, approval_decide_mine); the decision names them. A person whose hub-wide role is maintainer also
decides waiting skill versions and hub-wide memory changes there, never their own (hubstore/reviews.py adds them through MINE_SOURCES). The guardrails still apply on top: an approved deploy is not
taken while every agent is stopped (tasks.tasks_claim), and a key the owner paused stays paused. New tables only, plus one column on
removal_asks (key, hubstore/removal_guard.py), which an older hub ignores."""
import json, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _key_person, _label, _multi_user, project
from hubstore.holders import _key_label, _person_of
from hubstore.notify import _nt_conf
from hubstore.policy import DEPLOYS, Forbidden, _policy, access_settings_set, deploy_rule_set
from hubstore.removal_guard import RG_WINDOWS, removal_allow, removal_guard_set
from hubstore.review_rules import review_count, review_rule_set, review_settings_view, review_trust_set
from hubstore.tasks import _board_wait, _actors_parse, _held_savers, deploy_approve, deploy_reject
from hubstore.teamwork import _teamwork_values, teamwork_settings_set

KINDS=('deploy','removal','signin','update','skill','memory','git','tracker','tools','change','clash','folder','peer','lesson','plan')   # plan: hub 1.264.0, the leader's plan for an item that a person looks at first (hubstore/board_plans.py); lesson: hub 1.119.0, a lesson from board reviews to keep or drop (hubstore/lessons.py); peer: hub 1.101.0, another hub's changes to a shared project that wait for review (hubstore/peer_hubs.py); clash: hub 1.96.0, a merged save kept after it clashed, settled on the clash screen (hubstore/clashes.py); change: hub 1.93.0, a proposed change to a project that waits for review (hubstore/proposals.py); tracker: hub 1.66.0, an issue that waits for a yes before work starts (hubstore/trackers.py); tools: hub 1.87.0, the tools board work needs (hubstore/board_tools.py)
RULE_KINDS=('deploys','removals','people_deploys','approvals_by','skills','memories','review_trust')
PERSON_KINDS=('deploys','removals')
REMOVAL_PASS_MINUTES=60   # an approved removal: the key that asked may remove in that project this long
OLD_ASK_WINDOW=15         # an ask recorded before 1.43.0 names no key: approving it opens the project's window this long
WAITING_DAYS=7            # older removal asks are history (the project's Settings tab still lists them), not waiting
DECISIONS_KEPT=200; DECISIONS_SHOWN=30
WHERE='Settings, Approvals'
SOURCES={}   # kind -> function returning waiting items another layer owns (hubweb/device_signin.py adds 'signin', hubstore/updates.py 'update')
DECIDERS={}  # kind -> function(ref,decision,by,actor) deciding one of those items; returns the item (hubstore/updates.py: hub updates)
MINE_SOURCES={}   # kind -> function(c,person,keys) returning the waiting items of that kind a person decides on their own page (hubstore/reviews.py)
DEPLOY_NOTES=[]   # function(c,item,task row) returning facts to add to a waiting deploy (hubstore/git_link.py: the checks on its commit)
SELF_GOING=[]   # function(c) -> ids of held deploys that go on by themselves, so nobody is asked (1.241.1, hubstore/release_parts.py)
MINE_FILTERS=[]   # function(c,item with its _task) -> False to leave a deploy off a maintainer's own list (1.95.0, hubstore/live_checks.py: send_anyway owner)
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS approval_rules(subject TEXT NOT NULL,kind TEXT NOT NULL,mode TEXT NOT NULL,since REAL NOT NULL,PRIMARY KEY(subject,kind))')
 c.execute('CREATE TABLE IF NOT EXISTS approval_grants(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,project TEXT NOT NULL,key TEXT NOT NULL,until REAL NOT NULL,since REAL NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS approval_grants_key ON approval_grants(kind,project,key)')
 c.execute('CREATE TABLE IF NOT EXISTS approval_decisions(id INTEGER PRIMARY KEY,at REAL NOT NULL,kind TEXT NOT NULL,project TEXT NOT NULL,item TEXT NOT NULL,'
           'what TEXT NOT NULL,asked_by TEXT NOT NULL,decided_by TEXT NOT NULL,decision TEXT NOT NULL)')

# ---- what the other areas ask -----------------------------------------------------------------------------------------------------------
def person_waits(c,key,kind):
 """Multi-user hubs: whether the owner made the person behind this key wait for a yes for `kind` (deploys or removals). Never for the owner's
 own keys, the portal or a one-person hub. Called by policy._held and removal_guard.removal_gate with their connection."""
 if not key or key=='web' or not _multi_user(c): return False
 person=_key_person(c,key)
 return bool(person) and bool(c.execute('SELECT 1 FROM approval_rules WHERE subject=? AND kind=?',('person:'+person,kind)).fetchone())
def removal_pass(c,project_id,key):
 """Whether the owner approved a removal this key asked for in this project and its time has not run out (removal_guard.removal_gate)."""
 return bool(key) and bool(c.execute("SELECT 1 FROM approval_grants WHERE kind='removals' AND project=? AND key=? AND until>?",(project_id,key,time.time())).fetchone())
def approvals_source(kind,fn):
 """Let another layer list waiting items of its own kind (hubweb/device_signin.py: computers asking to sign in)."""
 if kind in KINDS: SOURCES[kind]=fn
def approvals_decider(kind,fn):
 """Let another layer decide its own kind of item from the inbox (hubstore/updates.py: hub updates). fn(ref,decision,by,actor) raises when
 there is no such item or the one deciding may not; actor is the hub admin deciding (None for the hub's own account)."""
 if kind in KINDS and kind not in ('deploy','removal','signin'): DECIDERS[kind]=fn
def approvals_mine_source(kind,fn):
 """Let another layer add items a person decides on their own page (hubstore/reviews.py: skills and hub-wide memories for hub maintainers).
 fn(c,person,keys) returns the waiting items that person may decide, never their own."""
 if kind in DECIDERS or kind in KINDS: MINE_SOURCES[kind]=fn

# ---- what waits -------------------------------------------------------------------------------------------------------------------------
def deploys_by_themselves(c):
 """The ids of held deploys that go on without anybody's yes, so nobody is asked about them (SELF_GOING: a save whose parts still come in)."""
 out=set()
 for fn in SELF_GOING:
  try: out|=set(fn(c))
  except Exception: pass   # a source that fails leaves them among what waits for a yes
 return out
def deploys_held_count(c,where='',args=()):
 """How many held deploys wait for a person (where: more SQL on tasks, such as " AND project=?"): the ones the inbox lists. 1.312.6: a sync that waits
 for its project's board work is not one, as in _deploy_items."""
 skip=deploys_by_themselves(c); board={}
 def person(r):
  if r['id'] in skip: return False
  if r['kind']!='sync': return True
  if r['project'] not in board: board[r['project']]=_board_wait(c,r['project'])
  return not board[r['project']]
 return sum(1 for r in c.execute(f"SELECT id,kind,project FROM tasks WHERE status='held'{where}",tuple(args)).fetchall() if person(r))
def _deploy_items(c,task_id=None,_with_task=False):
 q="SELECT t.*,p.name AS project_name FROM tasks t LEFT JOIN projects p ON p.id=t.project WHERE t.status='held'"
 rows=c.execute(q+' AND t.id=?',(task_id,)).fetchall() if task_id else c.execute(q+' ORDER BY t.created').fetchall()
 out=[]
 for r in rows:
  if r['kind']=='sync' and _board_wait(c,r['project']): continue
  meta=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(r['project'],r['revision'])).fetchone()
  try: meta=json.loads(meta[0]) if meta else {}
  except (TypeError,ValueError): meta={}
  computer=_label(c,r['target'])
  if r['kind']=='run' and r['created_by'] not in ('','checkpoint','home'):
   by=_key_label(c,r['created_by']) if c.execute('SELECT 1 FROM tokens WHERE id=?',(r['created_by'],)).fetchone() else _label(c,r['created_by'])
  else: by=_held_savers(c,r['project'],r['target'],r['revision'],meta)   # 1.58.0: everyone whose saves it would send
  what=f"run {r['name']} on {computer}" if r['kind']=='run' else f"send revision {r['revision']} to {computer}" if r['revision'] else f"send work to {computer}"
  item=dict(id='deploy:'+r['id'],kind='deploy',project=r['project'] or '',project_name=r['project_name'] or r['project'] or '',what=what,
   asked_by=by or 'Unknown',at=r['created'],revision=r['revision'],summary=_cut(str(meta.get('summary') or ''),200),computer=computer,decide=['approve','decline'])
  for fn in DEPLOY_NOTES:
   try: item.update(fn(c,item,r) or {})
   except Exception: pass   # a note that fails leaves the item as it was
  if _with_task: item['_task']=r
  out.append(item)
 return out
def _ask_row(c,ask_id):
 return c.execute('SELECT a.id,a.project,a.at,a.who,a.what,a.key,p.name AS project_name,g.allow_until FROM removal_asks a LEFT JOIN projects p ON p.id=a.project '
                  'LEFT JOIN removal_guard g ON g.project=a.project WHERE a.id=?',(ask_id,)).fetchone()
def _removal_items(c):
 now=time.time(); out=[]
 rows=c.execute('SELECT a.id,a.project,a.at,a.who,a.what,a.key,p.name AS project_name,g.allow_until FROM removal_asks a LEFT JOIN projects p ON p.id=a.project '
                'LEFT JOIN removal_guard g ON g.project=a.project WHERE a.at>? ORDER BY a.at,a.id',(now-WAITING_DAYS*86400,)).fetchall()
 for r in rows:
  if (r['allow_until'] and r['allow_until']>now) or removal_pass(c,r['project'],r['key']): continue   # already allowed: the agent may simply try again
  out.append(_removal_item(r))
 return out
def _removal_item(r):
 return dict(id=f"removal:{r['id']}",kind='removal',project=r['project'],project_name=r['project_name'] or r['project'],what=r['what'],asked_by=r['who'],
  at=r['at'],decide=['approve','decline'],allow_minutes=REMOVAL_PASS_MINUTES if r['key'] else OLD_ASK_WINDOW,for_everyone=not r['key'])
def _source_items():
 out=[]
 for kind,fn in SOURCES.items():
  try: got=fn() or []
  except Exception: got=[]   # a source that fails leaves the rest of the inbox working
  out+=[dict(g,kind=kind) for g in got if isinstance(g,dict)]
 return out
def waiting_count(c):
 """How many deploys, removals, skill versions and hub-wide memory changes wait for a yes now (sign-ins wait only minutes and are not
 counted). The settings use it."""
 return deploys_held_count(c)+len(_removal_items(c))+review_count(c)
def _asked_changes(items):
 """1.307.0: on each waiting change whose author was asked for changes (hubstore/decision_inbox.py), asked_changes: {at, times}."""
 ids={i['id'][7:]:i for i in items if i['kind']=='change'}
 if not ids: return
 from hubstore.decision_inbox import cr_asked
 with connect() as c: got=cr_asked(c,list(ids))
 for ref,x in got.items(): ids[ref]['asked_changes']=x
def approvals_inbox():
 """Admin (portal): everything that waits for your yes, oldest first (waiting), and the latest decisions, newest first (decided). Each waiting
 item has an id to pass to approval_approve or approval_decline, its kind (deploy, removal or signin), project, what it would do, who asked and
 when. A deploy also names its revision, the save's summary and the computer; a removal says how long a yes allows it (allow_minutes) and
 whether that is for everyone in the project (for_everyone: an ask from before hub 1.43.0); a sign-in is approved with the code the computer
 shows (Connect devices), never from here. by_itself: deploys that need no yes and go once the rest of their save is in; they are in no count,
 and approval_approve sends one early. asked_changes (1.307.0) on a change: when you last asked its author for changes, and how often."""
 with connect() as c:
  going=deploys_by_themselves(c); deploys=_deploy_items(c)
  by_itself=[i for i in deploys if i['id'][7:] in going]; waiting=[i for i in deploys if i['id'][7:] not in going]+_removal_items(c)
  decided=[dict(r) for r in c.execute('SELECT at,kind,project,item,what,asked_by,decided_by,decision FROM approval_decisions ORDER BY at DESC,id DESC LIMIT ?',(DECISIONS_SHOWN+1,))]
 waiting+=_source_items(); _asked_changes(waiting)
 waiting.sort(key=lambda i:i.get('at') or 0)
 return dict(waiting=waiting,by_itself=by_itself,decided=decided[:DECISIONS_SHOWN],decided_more=len(decided)>DECISIONS_SHOWN,count=len(waiting))   # decided_more: 1.258.1, there are older ones

# ---- deciding ---------------------------------------------------------------------------------------------------------------------------
def _split(id):
 if not isinstance(id,str) or ':' not in id: raise ValueError('Name an item from the approvals inbox (its id, such as deploy:… or removal:…)')
 kind,ref=id.split(':',1)
 if kind not in KINDS or not ref: raise ValueError('Name an item from the approvals inbox (its id, such as deploy:… or removal:…)')
 if kind=='signin': raise ValueError('A computer\'s sign-in is approved or denied with the code its screen shows (Connect devices, Add a computer), never from a list')
 if kind not in ('deploy','removal') and kind not in DECIDERS: raise ValueError('Name an item from the approvals inbox (its id, such as deploy:… or removal:…)')
 return kind,ref
def _gone(): return ValueError('No such request waiting for your yes: it may have been decided already')
def _decided(item,decision,by='You (portal)',**extra):
 with connect() as c:
  c.execute('INSERT INTO approval_decisions(at,kind,project,item,what,asked_by,decided_by,decision) VALUES(?,?,?,?,?,?,?,?)',
            (time.time(),item['kind'],item['project'],item['id'],_cut(item['what'],300),_cut(item['asked_by'],120),_cut(by,120),decision))
  c.execute('DELETE FROM approval_decisions WHERE id NOT IN (SELECT id FROM approval_decisions ORDER BY at DESC,id DESC LIMIT ?)',(DECISIONS_KEPT,))
 if decision=='declined': _declined_problem(item,by)
 return dict(id=item['id'],kind=item['kind'],project=item['project'],decision=decision,asked_by=item['asked_by'],what=item['what'],**extra)
def _declined_problem(item,by):
 """1.83.0: what was declined goes in the audit trail as refused, under whoever asked for it (the decision itself is recorded under the
 person who decided). Never raises."""
 try:
  from hubstore.audit_trail import audit_trail_problem
  key=str(item.get('key') or '')
  audit_trail_problem('approval_declined','refused','declined',f"{by} declined: {item['what']}",key=key,target=item['id'],project=item.get('project') or '',
   key_label='' if key else _cut(str(item.get('asked_by') or ''),120),via='approvals',detail=dict(kind=item['kind'],asked_by=_cut(str(item.get('asked_by') or ''),120),decided_by=_cut(str(by),120)))
 except Exception: pass
def approval_approve(id: str,revision: int=0):
 """Admin (portal), fresh sign-in only: say yes to one waiting item from approvals_inbox. A deploy needs the `revision` you reviewed: a newer
 save waiting under the same deploy is never approved unseen. A removal lets the key that asked remove files and restore revisions in that
 project for an hour (allow_minutes); an ask from before hub 1.43.0 opens the project's window for everyone for 15 minutes instead."""
 return _approve(id,revision,'You (portal)')
def _approve(id,revision,by,actor=None):
 kind,ref=_split(id)
 if kind in DECIDERS: done=DECIDERS[kind](ref,'approved',by,actor); return _decided(done,'approved',by,**done.get('done',{}))
 if kind=='deploy':
  with connect() as c: items=_deploy_items(c,ref)
  if not items: raise _gone()
  deploy_approve(ref,revision)   # refuses a revision other than the one waiting
  return _decided(items[0],'approved',by,revision=revision)
 if not ref.isdigit(): raise _gone()
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=_ask_row(c,int(ref))
  if not r: raise _gone()
  item=_removal_item(r)
  if r['key']:
   until=now+REMOVAL_PASS_MINUTES*60
   c.execute('DELETE FROM approval_grants WHERE until<=?',(now,))
   c.execute("INSERT INTO approval_grants(kind,project,key,until,since) VALUES('removals',?,?,?,?)",(r['project'],r['key'],until,now))
   c.execute('DELETE FROM removal_asks WHERE project=? AND key=?',(r['project'],r['key']))   # every ask of that key there is answered
 if not r['key']:
  try: until=removal_allow(r['project'],OLD_ASK_WINDOW)['allowed_until']
  except ValueError: raise ValueError('Removals in this project no longer need your yes, so there is nothing to allow') from None
 return _decided(item,'approved',by,allowed_until=until,for_everyone=not r['key'])
def approval_decline(id: str):
 """Admin (portal): say no to one waiting item from approvals_inbox. A declined deploy is not sent: the computer keeps what it has and the
 project's next save asks again. A declined removal is dismissed; the agent stays refused."""
 return _decline(id,'You (portal)')
def _decline(id,by,actor=None):
 kind,ref=_split(id)
 if kind in DECIDERS: return _decided(DECIDERS[kind](ref,'declined',by,actor),'declined',by)
 if kind=='deploy':
  with connect() as c: items=_deploy_items(c,ref)
  if not items: raise _gone()
  deploy_reject(ref)
  return _decided(dict(items[0],key=_task_key(ref)),'declined',by)
 if not ref.isdigit(): raise _gone()
 with connect() as c:
  r=_ask_row(c,int(ref))
  if not r: raise _gone()
  c.execute('DELETE FROM removal_asks WHERE id=?',(r['id'],))
 return _decided(dict(_removal_item(r),key=r['key'] or ''),'declined',by)
def _task_key(task_id):
 """The key that asked for a held run (a deploy held after a save names the people who saved instead)."""
 try:
  with connect() as c:
   r=c.execute('SELECT created_by FROM tasks WHERE id=?',(task_id,)).fetchone()
   return r[0] if r and c.execute('SELECT 1 FROM tokens WHERE id=?',(r[0] or '',)).fetchone() else ''
 except Exception: return ''

# ---- the rules --------------------------------------------------------------------------------------------------------------------------
def _alerts(c):
 """Whether alerts are on and how many destinations get the approvals alert (or the older removal one)."""
 rows=[json.loads(r['events']) for r in c.execute('SELECT events FROM notify_targets WHERE enabled=1')]
 return dict(on=_nt_conf(c)['enabled'],destinations=sum(1 for e in rows if 'approvals' in e or 'removal_asked' in e))
def approvals_settings():
 """Admin (portal): what waits for your yes on this hub. mode: single or multi. deploys: the hub-wide rule (hub: auto, approve or granted),
 its choices and the projects with a rule of their own. removals: the projects whose removals need your yes (with allowed_until while a window
 is open), the window lengths offered and how long an approved removal lasts. waiting: how many deploys and removals wait now. alerts: whether
 alerts are on and how many destinations get the approvals alert. Multi-user hubs also get people_deploys (approve or rule) and people: each
 person with their own deploys and removals rule (approve, or empty). content (hub 1.52.0): the skill and hub-wide memory review rules
 (skills and memories: off, others or all; choices: the ones this hub offers), the trusted keys whose changes never wait, every key to pick
 from, and how many changes wait."""
 with connect() as c:
  multi=_multi_user(c); names={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects')}
  view=lambda p,**kw: dict(project=p,project_name=names.get(p,p),**kw)
  deploys=dict(hub=_policy(c)['deploys'],choices=list(DEPLOYS),projects=[view(r['project'],mode=r['mode']) for r in c.execute('SELECT project,mode FROM deploy_rules ORDER BY since') if r['project'] in names])
  now=time.time()
  guarded=[view(r['project'],allowed_until=r['allow_until'] if r['allow_until'] and r['allow_until']>now else None)
           for r in c.execute('SELECT project,allow_until FROM removal_guard ORDER BY since') if r['project'] in names]
  out=dict(mode='multi' if multi else 'single',deploys=deploys,removals=dict(projects=guarded,windows=list(RG_WINDOWS),pass_minutes=REMOVAL_PASS_MINUTES),
           waiting=waiting_count(c),alerts=_alerts(c),content=review_settings_view(c))
  if multi:
   rules={(r['subject'],r['kind']) for r in c.execute('SELECT subject,kind FROM approval_rules')}
   out['people_deploys']=_teamwork_values(c).get('people_deploys','approve')
   out['approvals_by']=_teamwork_values(c).get('approvals_by','owner')
   out['people']=[dict(id=r['id'],name=r['name'],role=r['role'],disabled=bool(r['disabled']),
                       **{k:'approve' if ('person:'+r['id'],k) in rules else '' for k in PERSON_KINDS})
                  for r in c.execute('SELECT id,name,role,disabled FROM users ORDER BY name COLLATE NOCASE')]
 return out
def _person_rule(person,kind,mode):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _multi_user(c): raise ValueError('Rules for one person are for a hub for more than one person: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
  if not isinstance(person,str) or not c.execute('SELECT 1 FROM users WHERE id=?',(person,)).fetchone(): raise ValueError('No such person')
  if mode: c.execute('INSERT OR REPLACE INTO approval_rules(subject,kind,mode,since) VALUES(?,?,?,?)',('person:'+person,kind,mode,time.time()))
  else: c.execute('DELETE FROM approval_rules WHERE subject=? AND kind=?',('person:'+person,kind))
def approval_rule_set(kind: str,mode: str='',project_id: str='',person: str='',key: str=''):
 """Admin (portal), fresh sign-in only: choose what waits for your yes. Give a project_id or a person (multi-user hubs), or neither.
 kind deploys: with neither, the hub-wide rule: auto (saves reach home computers at once), approve (each waits) or granted (saves by keys granted
 to the project go at once, others wait); with project_id, that project's own rule (the same three, or empty to follow the hub's); with person,
 approve makes everything that person's saves send to computers wait, empty ends it.
 kind removals: with project_id, approve makes deleting files and restoring a revision by keys in that project wait for your yes, empty ends it
 (and forgets its asks); with person, approve makes that person's removals wait in every project, empty ends it.
 kind people_deploys (multi-user hubs): approve (what another person's save sends to a computer that is not theirs waits) or rule (it follows
 the project's rule). kind approvals_by (multi-user hubs): owner (only you decide) or maintainers (people signed in with team sign-in also
 decide deploys and removals in the projects they maintain, never their own).
 kind skills or memories (hub 1.52.0): when a new skill version, or a change to a hub-wide memory, waits for a yes before it reaches other
 projects and computers: off (never), others (multi-user hubs: changes from people who are not hub maintainers) or all (every key's, except
 trusted keys). kind review_trust: with key, mode trusted makes that key's skill and memory changes never wait, empty ends it. The portal
 never waits. Returns approvals_settings()."""
 if kind not in RULE_KINDS: raise ValueError('kind must be one of: '+', '.join(RULE_KINDS))
 if not isinstance(mode,str) or not isinstance(project_id,str) or not isinstance(person,str) or not isinstance(key,str): raise ValueError('mode, project_id, person and key are text')
 if project_id and person: raise ValueError('Give a project or a person, not both')
 if key and kind!='review_trust': raise ValueError('A key is named only for review_trust')
 if kind in ('skills','memories','review_trust'):
  if project_id or person: raise ValueError('Skill and memory review is one rule for the whole hub')
  if kind=='review_trust':
   if mode not in ('trusted',''): raise ValueError('review_trust must be trusted, or empty to end it')
   review_trust_set(key,mode=='trusted')
  else: review_rule_set(kind,mode)
 elif kind=='people_deploys':
  if project_id or person: raise ValueError('people_deploys is one rule for the whole hub')
  if mode not in ('approve','rule'): raise ValueError('people_deploys must be approve or rule')
  teamwork_settings_set({'people_deploys':mode})   # refuses it on a one-person hub
 elif kind=='approvals_by':
  if project_id or person: raise ValueError('approvals_by is one rule for the whole hub')
  if mode not in ('owner','maintainers'): raise ValueError('approvals_by must be owner or maintainers')
  teamwork_settings_set({'approvals_by':mode})   # refuses it on a one-person hub
 elif person:
  if mode not in ('','approve'): raise ValueError('A person\'s rule is approve, or empty to end it')
  _person_rule(person,kind,mode)
 elif kind=='deploys':
  if project_id: deploy_rule_set(project_id,mode)
  elif mode in DEPLOYS: access_settings_set({'deploys':mode})
  else: raise ValueError('The hub-wide rule for deploys must be auto, approve or granted')
 else:
  if not project_id: raise ValueError('Removals need your yes per project: give a project_id (or a person on a multi-user hub)')
  if mode not in ('','approve'): raise ValueError('A project\'s removals rule is approve, or empty to end it')
  removal_guard_set(project_id,mode=='approve')
 return approvals_settings()

# ---- people who decide (multi-user hubs with approvals_by maintainers; their page is /me, hubweb/sso_ops.py) ------------------------------
def _mine(c,key):
 """(person, the projects they decide in, their keys) for another person's key, or None when they decide nothing."""
 from hubstore.users import _person, _projects_of   # here, not at the top: users comes before this module but keep the import local
 person=_person(c,key) if key and key!='web' else None
 if person is None or person['disabled'] or not _multi_user(c) or _teamwork_values(c).get('approvals_by')!='maintainers': return None
 keys={r[0] for r in c.execute('SELECT token FROM token_users WHERE user=?',(person['id'],))}
 return person,_projects_of(c,person,'maintainer'),keys
def _own_deploy(c,task,item,person,keys):
 """Whether a held deploy/run task includes work or a request by `person` (checked by explicit key/person IDs, with legacy fallback for pre-migration rows)."""
 pid=person['id']
 if task is not None:
  actor_keys,actor_users=_actors_parse(task['actors'] if 'actors' in task.keys() else None)
  if pid in actor_users or any(k in keys or _key_person(c,k)==pid for k in actor_keys): return True
  cb=task['created_by'] or ''
  if cb and cb not in ('web','checkpoint','home') and (cb in keys or _key_person(c,cb)==pid): return True
  rev=task['revision'] or 0
  if task['kind']=='sync' and rev:
   head=c.execute('SELECT pulled FROM deploy_heads WHERE project=? AND target=?',(task['project'],task['target'])).fetchone()
   has_head=bool(head and head['pulled'] is not None and head['pulled']<rev)
   if has_head:
    for (fk,) in c.execute('SELECT DISTINCT key FROM file_versions WHERE project=? AND revision>? AND revision<=?',(task['project'],head['pulled'],rev)):
     if fk and (fk in keys or _key_person(c,fk)==pid): return True
   if ('actors' not in task.keys()) or task['actors'] is None:   # pre-migration task row without recorded actors
    lo=head['pulled'] if has_head else rev-1
    for (fk,) in c.execute('SELECT DISTINCT key FROM file_versions WHERE project=? AND revision>? AND revision<=?',(task['project'],lo,rev)):
     if fk and (fk in keys or _key_person(c,fk)==pid): return True
    labels={_key_label(c,k) for k in keys}; prefix=person['name']+' ('
    for (raw_meta,) in c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision>? AND revision<=? ORDER BY revision LIMIT 200',(task['project'],lo,rev)):
     try: m=json.loads(raw_meta) or {}
     except (TypeError,ValueError): m={}
     who=str(m.get('auth') or '')
     if who and (who in labels or who.startswith(prefix)): return True
  if ('actors' in task.keys()) and task['actors'] is not None: return False
 # Legacy fallback when no structured task/actors data exists
 labels={_key_label(c,k) for k in keys}; prefix=person['name']+' ('
 parts=[p.strip() for p in str(item.get('asked_by','')).split(',') if p.strip()]
 return any(p in labels or p.startswith(prefix) for p in parts)
def _own(c,item,person,keys):
 """Whether a waiting item is this person's own ask: a removal asked by one of their keys, a deploy/run of work or a request by them."""
 if item['kind']=='removal':
  k=item.get('_key') or ''
  return bool(k) and (k in keys or _key_person(c,k)==person['id'])
 return _own_deploy(c,item.get('_task'),item,person,keys)
def approvals_mine(key):
 """A person's own approvals list: deploys and removals waiting in the projects they maintain, and for a hub maintainer skill versions and
 hub-wide memory changes waiting under the review rules (hub 1.52.0), never asked by them. allowed is false (with why) when they decide
 nothing: the owner decides alone (approvals_by owner), or they maintain no project and are not a hub maintainer."""
 with connect() as c:
  got=_mine(c,key)
  if got is None: return dict(allowed=False,why='Only the hub\'s owner decides what waits on this hub.',waiting=[])
  person,projects,keys=got
  extra=[]
  for kind,fn in MINE_SOURCES.items():
   try: extra+=[dict(i,kind=kind) for i in (fn(c,person,keys) or []) if isinstance(i,dict)]
   except Exception: pass   # a source that fails leaves the rest of the list working
  if not projects and not extra and person['role']!='maintainer': return dict(allowed=False,why='You decide only in projects you maintain, and you maintain none.',waiting=[])
  going=deploys_by_themselves(c)
  items=[i for i in _deploy_items(c,_with_task=True) if i['project'] in projects and i['id'][7:] not in going and all(f(c,i) for f in MINE_FILTERS)]
  rows=c.execute('SELECT a.id,a.project,a.at,a.who,a.what,a.key,p.name AS project_name,g.allow_until FROM removal_asks a LEFT JOIN projects p ON p.id=a.project '
                 'LEFT JOIN removal_guard g ON g.project=a.project WHERE a.at>? AND a.key<>\'\' ORDER BY a.at,a.id',(time.time()-WAITING_DAYS*86400,)).fetchall()
  for r in rows:
   if r['project'] not in projects or (r['allow_until'] and r['allow_until']>time.time()) or removal_pass(c,r['project'],r['key']): continue
   items.append(dict(_removal_item(r),_key=r['key']))
  waiting=[{k:v for k,v in i.items() if not k.startswith('_')} for i in items if not _own(c,i,person,keys)]+extra
 waiting.sort(key=lambda i:i.get('at') or 0)
 return dict(allowed=True,waiting=waiting,count=len(waiting),projects=sorted(projects))
def approval_decide_mine(key,id,decision,revision=0,via=''):
 """A person's yes or no to one item of approvals_mine (a fresh sign-in, hubweb/sso_ops.py). The decision names them. via (hub 1.72.0): how
 they answered, added to their name (' via the alert': an alert's Allow link, hubstore/allow_links.py)."""
 if decision not in ('approve','decline'): raise ValueError('decision must be approve or decline')
 mine=approvals_mine(key)
 if not mine['allowed']: raise Forbidden(mine['why'])
 if not any(i['id']==id for i in mine['waiting']): raise ValueError('No such request waiting for your yes: it may have been decided already, or it is not yours to decide')
 with connect() as c: by=(_person_of(c,key)[1] or _key_label(c,key))+' (maintainer)'+(via if isinstance(via,str) else '')   # the person's own name, even one with brackets in it
 return _approve(id,revision,by) if decision=='approve' else _decline(id,by)
