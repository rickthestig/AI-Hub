"""Detection rules (hub 1.126.0, docs/detections.md): rules that watch what agents do on the hub and open a case when one does something risky, such
as deleting many files at once or using a key from another computer. A case is reviewed in Settings, Security, Detections: acknowledged while
someone looks, then closed with a note (and, if it was expected, the same rule can be muted for that key for a while). A new case is an alert
(event detections) to the owner's alert destinations, an event webhook (category detections, type detection.opened) and a line in the hub's
alerts list while it is open.

Where it looks: the audit trail (hubstore/audit_trail.py), in the background (hubweb/maintenance._audit, every few seconds), reading the entries
added since its last look. The first look only notes where the trail ends, so turning the hub on with this module never raises old activity;
while detections are off the mark keeps up with the trail, so turning them on later raises nothing old either. Entries of the portal's own
account (key web) and the module's own entries (op detection_...) are never looked at.

Built-in rules (DT_RULES), each on or off with its own count, minutes and severity:
- mass_delete: one key removes at least `count` files (saves, patches, restored revisions, counted from file_versions) or memories within
  `minutes`.
- other_computer: a key was presented by another computer (its computer signature did not match): a copied key.
- new_network: a key was used from a network it had not used before (hubstore/key_networks.py).
- refused_key: a known key that was revoked, expired or replaced is still being presented.
- refused_burst: one key, or one address with no known key, has at least `count` calls refused within `minutes`.
- secret_refused: a save, memory or post was refused because it held a possible secret.
- legal_hold: a key tried to change or remove something a legal hold covers.
- removal_guard: removals that wait for a yes (off by default; the approvals inbox already asks).
- bulk_read: one key reads at least `count` files or file lists within `minutes` (only where the audit trail records reads).
Own rules (custom): up to DT_CUSTOM_MAX, each a list of operation names, an outcome and a count within minutes.

Cases (detection_cases): one per rule and subject (a key, or an address when no key was known) while it is open or acknowledged; more matches
add to it (an acknowledged case goes back to open and alerts again, at most once an hour). Each case keeps a copy of the audit entries behind it,
the newest DT_EVIDENCE_MAX, with each entry's chain hash (detection_evidence), so pruning the trail never takes a case's evidence. Closed cases are
kept keep_days (default a year), and never removed while a legal hold covers their project or person. A case shows whether a hold covers it, and
the portal offers to place one (legal_hold_place, owners and security admins).

Who: the portal only, never an agent's key (no MCP tools), so an agent can neither read nor close a case about itself. On a multi-user hub,
owners, security admins and auditors read cases; owners and security admins acknowledge, close, mute and change the rules (hubstore/admins.py).
People see no cases, their own included. New tables only; plain SQL that runs on SQLite and PostgreSQL."""
import json, re, secrets, time
from hubstore.admins import admin_name
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holds import HELD_PROJECTS, HELD_USERS, person_held, project_held
from hubstore.notify_send import notify_event

DT_META='detections'
DT_CURSOR='detections_cursor'
DT_SEVERITIES=('low','medium','high')
DT_STATES=('open','acknowledged','closed')
DT_OUTCOMES=('any','ok','refused','failed','problems')
# id, name, what it watches, defaults (on, count, minutes, severity)
DT_RULES=(
 ('mass_delete','Mass deletes','One key removes many files or memories in a short time',dict(on=True,count=25,minutes=10,severity='high')),
 ('other_computer','Key used from another computer','A key was presented by a computer it does not belong to (a copied key)',dict(on=True,count=1,minutes=60,severity='high')),
 ('new_network','Key used from a new network','A key was used from a network it had not used before',dict(on=True,count=1,minutes=60,severity='medium')),
 ('refused_key','Old key still in use','A revoked, expired or replaced key is still being presented',dict(on=True,count=3,minutes=60,severity='medium')),
 ('refused_burst','Many refused calls','One key, or one address with no known key, has many calls refused in a short time',dict(on=True,count=30,minutes=10,severity='medium')),
 ('secret_refused','Secret refused','A save, memory or post was refused because it held a possible secret',dict(on=True,count=1,minutes=60,severity='medium')),
 ('legal_hold','Legal hold touched','A key tried to change or remove something a legal hold covers',dict(on=True,count=1,minutes=60,severity='high')),
 ('removal_guard','Removals waiting for a yes','A key asked to remove files or restore a revision where removals need a yes',dict(on=False,count=3,minutes=60,severity='low')),
 ('bulk_read','Many reads','One key reads many files or file lists in a short time (only where the audit trail records reads)',dict(on=True,count=500,minutes=10,severity='medium')),
)
DT_RULE_IDS=tuple(r[0] for r in DT_RULES)
DT_NAMES={r[0]:r[1] for r in DT_RULES}
DT_DEFAULTS=dict(on=True,alert=True,keep_days=365)
DT_COUNT=(1,100000); DT_MINUTES=(1,1440); DT_KEEP=(30,3650); DT_MUTE_DAYS=(0,90)
DT_CUSTOM_MAX=20; DT_CUSTOM_OPS=10; DT_NAME_MAX=60; DT_NOTE_MAX=1000
DT_OP_RE=re.compile(r'[a-z][a-z0-9_]{0,59}')
DT_EVIDENCE_MAX=50      # audit entries kept on one case (the newest)
DT_PROJECTS_MAX=10      # projects named on one case
DT_BUDGET=2000          # audit entries looked at in one tick
DT_SETTLE=2             # seconds: entries newer than this wait for the next look, so one written a moment late is not skipped
DT_HITS_KEEP=2*86400    # matches kept for counting (the longest window is a day)
DT_REALERT=3600         # an acknowledged case that matches again alerts at most this often
DT_SAVE_OPS=('checkpoint','patch_files','restore_revision')
DT_READ_OPS=('read_file','changes_since','get_project','file_versions','search_files','search_context','diff_revisions')
DT_SKIP_REFUSED=('key_check','secret_found')   # counted by their own rules, not as a burst

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS detection_hits(id INTEGER PRIMARY KEY,rule TEXT NOT NULL,subject TEXT NOT NULL,at REAL NOT NULL,amount INTEGER NOT NULL,audit_id INTEGER NOT NULL);
 CREATE INDEX IF NOT EXISTS detection_hits_subject ON detection_hits(rule,subject,at);
 CREATE INDEX IF NOT EXISTS detection_hits_at ON detection_hits(at);
 CREATE TABLE IF NOT EXISTS detection_cases(id TEXT PRIMARY KEY,rule TEXT NOT NULL,name TEXT NOT NULL,severity TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'open',
  subject TEXT NOT NULL,key TEXT NOT NULL DEFAULT '',key_label TEXT NOT NULL DEFAULT '',person TEXT NOT NULL DEFAULT '',user TEXT NOT NULL DEFAULT '',
  agent TEXT NOT NULL DEFAULT '',computer TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',project TEXT NOT NULL DEFAULT '',projects TEXT NOT NULL DEFAULT '[]',
  count INTEGER NOT NULL DEFAULT 0,entries INTEGER NOT NULL DEFAULT 0,first_at REAL NOT NULL,last_at REAL NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,
  acked_by TEXT NOT NULL DEFAULT '',acked_at REAL NOT NULL DEFAULT 0,closed_by TEXT NOT NULL DEFAULT '',closed_at REAL NOT NULL DEFAULT 0,
  notes TEXT NOT NULL DEFAULT '[]',alerted_at REAL NOT NULL DEFAULT 0,reopened INTEGER NOT NULL DEFAULT 0,test INTEGER NOT NULL DEFAULT 0);
 CREATE INDEX IF NOT EXISTS detection_cases_subject ON detection_cases(rule,subject,state);
 CREATE INDEX IF NOT EXISTS detection_cases_state ON detection_cases(state,last_at);
 CREATE TABLE IF NOT EXISTS detection_evidence(case_id TEXT NOT NULL,audit_id INTEGER NOT NULL,at REAL NOT NULL,op TEXT NOT NULL,outcome TEXT NOT NULL,
  project TEXT NOT NULL DEFAULT '',target TEXT NOT NULL DEFAULT '',hash TEXT NOT NULL DEFAULT '',detail TEXT NOT NULL DEFAULT '',PRIMARY KEY(case_id,audit_id));
 CREATE TABLE IF NOT EXISTS detection_mutes(rule TEXT NOT NULL,subject TEXT NOT NULL,until REAL NOT NULL,by TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',
  set_at REAL NOT NULL,PRIMARY KEY(rule,subject));
 ''')
 # Once: the owner's alert destinations that already get the security events (keys, networks) get detections too, so a hub that had alerts set
 # up before 1.126.0 hears of its first case without a visit to Settings, Alerts.
 try:
  if not c.execute("SELECT 1 FROM meta WHERE key='notify_detections'").fetchone():
   c.execute('BEGIN IMMEDIATE')
   if not c.execute("SELECT 1 FROM meta WHERE key='notify_detections'").fetchone():
    for r in c.execute('SELECT id,events FROM notify_targets').fetchall():
     try: had=json.loads(r['events'])
     except (TypeError,ValueError): continue
     if isinstance(had,list) and ('networks' in had or 'keys' in had) and 'detections' not in had:
      c.execute('UPDATE notify_targets SET events=? WHERE id=?',(json.dumps(had+['detections']),r['id']))
    c.execute("INSERT INTO meta(key,value) VALUES('notify_detections','1')")
   c.execute('COMMIT')
 except Exception:
  try: c.execute('ROLLBACK')
  except Exception: pass

# ---- settings ---------------------------------------------------------------------------------------------------------------------------
def _rule_defaults(): return {r[0]:dict(r[3]) for r in DT_RULES}
def _int(v,lo,hi,name):
 if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise ValueError(f'{name} is a whole number from {lo} to {hi}')
 return v
def _clean_rule(d,base,name):
 if not isinstance(d,dict): raise ValueError(f'{name} must be an object')
 bad=set(d)-{'on','count','minutes','severity'}
 if bad: raise ValueError(f'{name}: unknown setting '+', '.join(sorted(bad)))
 out=dict(base)
 if 'on' in d:
  if not isinstance(d['on'],bool): raise ValueError(f'{name}: on is true or false')
  out['on']=d['on']
 if 'count' in d: out['count']=_int(d['count'],*DT_COUNT,f'{name}: count')
 if 'minutes' in d: out['minutes']=_int(d['minutes'],*DT_MINUTES,f'{name}: minutes')
 if 'severity' in d:
  if d['severity'] not in DT_SEVERITIES: raise ValueError(f'{name}: severity is one of '+', '.join(DT_SEVERITIES))
  out['severity']=d['severity']
 return out
def _clean_custom(items):
 if not isinstance(items,list): raise ValueError('custom must be a list')
 if len(items)>DT_CUSTOM_MAX: raise ValueError(f'At most {DT_CUSTOM_MAX} own rules')
 out=[]; seen=set()
 for i,d in enumerate(items):
  if not isinstance(d,dict): raise ValueError(f'Own rule {i+1} must be an object')
  bad=set(d)-{'id','name','ops','outcome','on','count','minutes','severity'}
  if bad: raise ValueError(f'Own rule {i+1}: unknown setting '+', '.join(sorted(bad)))
  name=' '.join(str(d.get('name') or '').split())
  if not name or len(name)>DT_NAME_MAX: raise ValueError(f'Own rule {i+1}: a name of 1 to {DT_NAME_MAX} characters')
  ops=d.get('ops')
  if isinstance(ops,str): ops=[o for o in re.split(r'[\s,]+',ops) if o]
  if not isinstance(ops,list) or not ops or len(ops)>DT_CUSTOM_OPS or not all(isinstance(o,str) and DT_OP_RE.fullmatch(o) for o in ops):
   raise ValueError(f'Own rule {i+1}: 1 to {DT_CUSTOM_OPS} operation names, such as memory_delete or lock_break')
  outcome=d.get('outcome','any')
  if outcome not in DT_OUTCOMES: raise ValueError(f'Own rule {i+1}: outcome is one of '+', '.join(DT_OUTCOMES))
  rid=d.get('id') if isinstance(d.get('id'),str) and re.fullmatch(r'c_[a-f0-9]{8}',d.get('id') or '') else 'c_'+secrets.token_hex(4)
  if rid in seen: rid='c_'+secrets.token_hex(4)
  seen.add(rid)
  rule=_clean_rule({k:d[k] for k in ('on','count','minutes','severity') if k in d},dict(on=True,count=1,minutes=60,severity='medium'),f'Own rule {i+1}')
  out.append(dict(rule,id=rid,name=name,ops=sorted(set(ops)),outcome=outcome))
 return out
def _settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(DT_META,)).fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): saved={}
 if not isinstance(saved,dict): saved={}
 out=dict(DT_DEFAULTS); out.update({k:v for k,v in saved.items() if k in DT_DEFAULTS})
 rules=_rule_defaults()
 for k,v in (saved.get('rules') or {}).items():
  if k in rules and isinstance(v,dict):
   try: rules[k]=_clean_rule(v,rules[k],k)
   except ValueError: pass
 out['rules']=rules
 try: out['custom']=_clean_custom(saved.get('custom') or [])
 except ValueError: out['custom']=[]
 return out
def _mutes(c,now):
 return [dict(rule=r['rule'],name=_rule_name(c,r['rule']),subject=r['subject'],until=r['until'],by=r['by'],note=r['note'],set_at=r['set_at'])
  for r in c.execute('SELECT * FROM detection_mutes WHERE until>? ORDER BY until',(now,)).fetchall()]
def _settings_view(c):
 s=_settings(c); now=time.time()
 rules=[dict(id=rid,name=name,text=text,defaults=dict(d),**s['rules'][rid]) for rid,name,text,d in DT_RULES]
 return dict(settings=dict(on=s['on'],alert=s['alert'],keep_days=s['keep_days']),rules=rules,custom=s['custom'],mutes=_mutes(c,now),
  severities=list(DT_SEVERITIES),outcomes=list(DT_OUTCOMES),limits=dict(count=list(DT_COUNT),minutes=list(DT_MINUTES),keep_days=list(DT_KEEP),
  mute_days=list(DT_MUTE_DAYS),custom=DT_CUSTOM_MAX,ops=DT_CUSTOM_OPS),reads_recorded=_reads_on(c),started=_cursor(c) is not None)
def _reads_on(c):
 try:
  from hubstore.audit_trail import _at_settings
  from hubstore.lookups import _multi_user
  r=_at_settings(c)['reads']
  return r=='on' or (r=='auto' and _multi_user(c))
 except Exception: return None
def detection_settings():
 """Admin (portal): the detection rules and their settings. on: look at the audit trail at all; alert: send the detections alert for a new case;
 keep_days: how long closed cases are kept (never while a legal hold covers them). rules: the built-in rules, each with on, count, minutes and
 severity and what it watches; custom: the owner's own rules; mutes: rules muted for a key or address until a time; reads_recorded: whether the
 audit trail records reads (bulk_read sees nothing otherwise)."""
 with connect() as c: return _settings_view(c)
def detection_settings_set(on: bool | None=None,alert: bool | None=None,keep_days: int | None=None,rules: dict | None=None,custom: list | None=None):
 """Admin (portal), owners and security admins: change the detection settings. rules: {rule id: {on, count, minutes, severity}} for the built-in
 rules given (the others stay). custom: the whole list of own rules, each {name, ops (operation names, as the audit trail shows them), outcome
 (any, ok, refused, failed or problems), count, minutes, severity, on}; keep a rule's id to keep its cases' name."""
 with connect() as c:
  s=_settings(c)
  for k,v in (('on',on),('alert',alert)):
   if v is not None:
    if not isinstance(v,bool): raise ValueError(f'{k} is true or false')
    s[k]=v
  if keep_days is not None: s['keep_days']=_int(keep_days,*DT_KEEP,'keep_days')
  if rules is not None:
   if not isinstance(rules,dict): raise ValueError('rules must be an object')
   bad=set(rules)-set(DT_RULE_IDS)
   if bad: raise ValueError('Unknown rule: '+', '.join(sorted(bad)))
   for k,v in rules.items(): s['rules'][k]=_clean_rule(v,s['rules'][k],k)
  if custom is not None: s['custom']=_clean_custom(custom)
  c.execute('DELETE FROM meta WHERE key=?',(DT_META,)); c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(DT_META,json.dumps(s,sort_keys=True)))
  return _settings_view(c)

# ---- the background look ----------------------------------------------------------------------------------------------------------------
def _cursor(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(DT_CURSOR,)).fetchone()
 try: return int(r[0]) if r else None
 except (TypeError,ValueError): return None
def _cursor_set(c,v):
 c.execute('DELETE FROM meta WHERE key=?',(DT_CURSOR,)); c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(DT_CURSOR,str(int(v))))
def _detail(row):
 try: d=json.loads(row['detail']) if row['detail'] else {}
 except (TypeError,ValueError): d={}
 return d if isinstance(d,dict) else {}
def _deleted(c,row,d):
 """Files a save, patch or restore removed: from file_versions for the revision it made, else what the save itself listed."""
 rev=d.get('result_revision') if row['op']=='restore_revision' else d.get('revision',d.get('result_revision'))
 n=0
 if isinstance(rev,int) and not isinstance(rev,bool) and row['project']:
  try: n=c.execute("SELECT count(*) FROM file_versions WHERE project=? AND revision=? AND op='delete'",(row['project'],rev)).fetchone()[0] or 0
  except Exception: n=0
 if not n and isinstance(d.get('deleted'),dict) and isinstance(d['deleted'].get('count'),int): n=d['deleted']['count']
 return n
def _outcome_ok(want,outcome):
 return want=='any' or want==outcome or (want=='problems' and outcome in ('refused','failed'))
def _matches(c,row,s):
 """[(rule, amount)] for one audit entry."""
 op,outcome,d,rules,out=row['op'],row['outcome'],_detail(row),s['rules'],[]
 on=lambda r: rules[r]['on']
 reason=d.get('reason') or ''
 why=str(d.get('why') or '')
 if on('mass_delete') and outcome=='ok':
  if op in DT_SAVE_OPS:
   n=_deleted(c,row,d)
   if n: out.append(('mass_delete',n))
  elif op=='memory_delete': out.append(('mass_delete',1))
 if op=='key_check' and outcome=='refused':
  if 'another computer' in why:
   if on('other_computer'): out.append(('other_computer',1))
  elif row['key'] and reason=='key' and on('refused_key'): out.append(('refused_key',1))
 if op=='key_new_network' and on('new_network'): out.append(('new_network',1))
 if outcome=='refused' and op not in DT_SKIP_REFUSED and on('refused_burst'):
  n=d.get('count') if op=='refused_calls_left_out' and isinstance(d.get('count'),int) else 1
  out.append(('refused_burst',max(int(n),1)))
 if op=='secret_found' and outcome=='refused' and on('secret_refused'): out.append(('secret_refused',1))
 if reason=='legal_hold' and outcome=='refused' and on('legal_hold'): out.append(('legal_hold',1))
 if reason=='removal_guard' and on('removal_guard'): out.append(('removal_guard',1))
 if row['kind']=='read' and outcome=='ok' and op in DT_READ_OPS and on('bulk_read'): out.append(('bulk_read',1))
 for r in s['custom']:
  if r['on'] and op in r['ops'] and _outcome_ok(r['outcome'],outcome): out.append(('custom:'+r['id'],1))
 return out
def _rule_conf(s,rule):
 if rule.startswith('custom:'):
  return next((r for r in s['custom'] if 'custom:'+r['id']==rule),None)
 return s['rules'].get(rule)
def _rule_name(c,rule,s=None):
 if rule in DT_NAMES: return DT_NAMES[rule]
 if rule=='test': return 'Test case'
 r=_rule_conf(s or _settings(c),rule)
 return r['name'] if r else 'An own rule that was removed'
def _subject(row):
 if row['key']: return row['key']
 return 'address:'+row['address'] if row['address'] else ''
def _evidence(c,case_id,row,d):
 short={k:d[k] for k in ('reason','why','count','network','guardrail','revision','result_revision','deleted','during','area') if k in d}
 c.execute('INSERT INTO detection_evidence(case_id,audit_id,at,op,outcome,project,target,hash,detail) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(case_id,audit_id) DO NOTHING',
  (case_id,row['id'],row['at'],row['op'],row['outcome'],row['project'] or '',_cut(row['target'] or '',200),row['hash'] or '',json.dumps(short,sort_keys=True,ensure_ascii=False,default=str)[:1000]))
 extra=c.execute('SELECT count(*) FROM detection_evidence WHERE case_id=?',(case_id,)).fetchone()[0]-DT_EVIDENCE_MAX
 if extra>0:
  for r in c.execute('SELECT audit_id FROM detection_evidence WHERE case_id=? ORDER BY audit_id LIMIT ?',(case_id,extra)).fetchall():
   c.execute('DELETE FROM detection_evidence WHERE case_id=? AND audit_id=?',(case_id,r['audit_id']))
def _projects_add(case,project):
 try: ps=json.loads(case['projects'])
 except (TypeError,ValueError): ps=[]
 if project and project not in ps and len(ps)<DT_PROJECTS_MAX: ps.append(project)
 return json.dumps(ps)
def _handle(c,row,rule,amount,s,now,events):
 conf=_rule_conf(s,rule); subject=_subject(row)
 if not conf or not subject: return
 if c.execute('SELECT 1 FROM detection_mutes WHERE rule=? AND subject=? AND until>?',(rule,subject,now)).fetchone(): return
 c.execute('INSERT INTO detection_hits(rule,subject,at,amount,audit_id) VALUES(?,?,?,?,?)',(rule,subject,row['at'],amount,row['id']))
 d=_detail(row)
 case=c.execute("SELECT * FROM detection_cases WHERE rule=? AND subject=? AND state<>'closed' ORDER BY created DESC LIMIT 1",(rule,subject)).fetchone()
 if case:
  state=case['state']; reopened=case['reopened']; alerted=case['alerted_at']
  if state=='acknowledged':
   state='open'; reopened+=1
   if now-alerted>=DT_REALERT: alerted=now; events.append(('again',case['id']))
  c.execute('UPDATE detection_cases SET count=count+?,entries=entries+1,last_at=?,updated=?,state=?,reopened=?,alerted_at=?,project=?,projects=? WHERE id=?',
   (amount,max(row['at'],case['last_at']),now,state,reopened,alerted,row['project'] or case['project'],_projects_add(case,row['project']),case['id']))
  _evidence(c,case['id'],row,d); return
 since=c.execute("SELECT max(closed_at) FROM detection_cases WHERE rule=? AND subject=? AND state='closed'",(rule,subject)).fetchone()[0] or 0
 start=max(float(since),row['at']-conf['minutes']*60)
 hits=c.execute('SELECT audit_id,amount FROM detection_hits WHERE rule=? AND subject=? AND at>=? AND at<=? ORDER BY audit_id',(rule,subject,start,row['at'])).fetchall()
 total=sum(h['amount'] for h in hits)
 if total<conf['count']: return
 cid='dc_'+secrets.token_hex(8)
 projects=[]
 ids=[h['audit_id'] for h in hits][-DT_EVIDENCE_MAX:]
 rows=[]
 for i in range(0,len(ids),200):
  part=ids[i:i+200]
  rows+=c.execute(f"SELECT * FROM audit_trail WHERE id IN ({','.join('?'*len(part))}) ORDER BY id",part).fetchall()
 if not any(r['id']==row['id'] for r in rows): rows.append(row)
 for r in rows:
  if r['project'] and r['project'] not in projects and len(projects)<DT_PROJECTS_MAX: projects.append(r['project'])
 first=min([r['at'] for r in rows]+[row['at']])
 c.execute('''INSERT INTO detection_cases(id,rule,name,severity,state,subject,key,key_label,person,user,agent,computer,address,project,projects,count,entries,
  first_at,last_at,created,updated,alerted_at) VALUES(?,?,?,?,'open',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
  (cid,rule,_rule_name(c,rule,s),conf['severity'],subject,row['key'] or '',row['key_label'] or '',row['person'] or '',row['user'] or '',row['agent'] or '',
   row['computer'] or '',row['address'] or '',row['project'] or (projects[-1] if projects else ''),json.dumps(projects),total,len(rows),first,row['at'],now,now,now))
 for r in rows: _evidence(c,cid,r,_detail(r))
 events.append(('new',cid))
def _tidy(c,now,s):
 c.execute('DELETE FROM detection_hits WHERE at<?',(now-DT_HITS_KEEP,))
 c.execute('DELETE FROM detection_mutes WHERE until<=?',(now,))
 old=f"state='closed' AND closed_at<? AND project NOT IN {HELD_PROJECTS} AND user NOT IN {HELD_USERS}"
 for r in c.execute(f'SELECT id FROM detection_cases WHERE {old}',(now-s['keep_days']*86400,)).fetchall():
  c.execute('DELETE FROM detection_evidence WHERE case_id=?',(r['id'],)); c.execute('DELETE FROM detection_cases WHERE id=?',(r['id'],))
def detections_tick(now=None,budget=DT_BUDGET):
 """Background (hubweb/maintenance._audit): look at the audit entries added since the last look, count what each rule matches and open or add
 to cases. Returns the ids of the cases opened or opened again, after alerting for them."""
 now=time.time() if now is None else now
 events=[]
 with connect() as c:
  s=_settings(c)
  c.execute('BEGIN IMMEDIATE')
  try:
   cur=_cursor(c)
   if cur is None or not s['on']:   # first look, or off: note where the trail ends and raise nothing old
    head=c.execute('SELECT max(id) FROM audit_trail').fetchone()[0] or 0
    if cur is None or head>cur: _cursor_set(c,head)
    _tidy(c,now,s); c.execute('COMMIT'); return []
   rows=c.execute('SELECT * FROM audit_trail WHERE id>? ORDER BY id LIMIT ?',(cur,budget)).fetchall()
   last=cur
   for row in rows:
    if row['at']>now-DT_SETTLE: break
    last=row['id']
    if row['key']=='web' or (row['op'] or '').startswith('detection_'): continue
    for rule,amount in _matches(c,row,s): _handle(c,row,rule,amount,s,now,events)
   if last!=cur: _cursor_set(c,last)
   _tidy(c,now,s)
   c.execute('COMMIT')
  except Exception:
   c.execute('ROLLBACK'); raise
 _after(events,s,now)
 return [cid for _k,cid in events]

# ---- what goes out when a case opens --------------------------------------------------------------------------------------------------
def _who(r):
 if r['agent'] and r['computer']: return f"{r['agent']} on {r['computer']}"
 return r['key_label'] or r['computer'] or r['agent'] or (('the address '+r['address']) if r['address'] else 'an unknown caller')
def _names(c):
 return {r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects').fetchall()}
def _summary(r,names,conf=None):
 who=_who(r); n=r['count']; where=f" in {names.get(r['project'],r['project'])}" if r['project'] else ''
 mins=f" within {conf['minutes']} minutes" if conf and conf.get('minutes') else ''
 rule=r['rule']
 if rule=='mass_delete': return f"{who} removed {n} files or memories{mins}{where}."
 if rule=='other_computer': return f"The key {r['key_label'] or r['key']} was presented by a computer it does not belong to ({n} time{'s' if n!=1 else ''}), from {r['address'] or 'an unknown address'}."
 if rule=='new_network': return f"{who} was used from a network it had not used before ({n} time{'s' if n!=1 else ''}), last from {r['address'] or 'an unknown address'}."
 if rule=='refused_key': return f"The old key {r['key_label'] or r['key']} was turned away {n} times{mins}, last from {r['address'] or 'an unknown address'}."
 if rule=='refused_burst': return f"{who} had {n} calls refused{mins}{where}."
 if rule=='secret_refused': return f"{who} sent a possible secret that was refused ({n} time{'s' if n!=1 else ''}){where}."
 if rule=='legal_hold': return f"{who} tried to change something a legal hold covers ({n} time{'s' if n!=1 else ''}){where}."
 if rule=='removal_guard': return f"{who} asked {n} times to remove files or restore a revision{where}."
 if rule=='bulk_read': return f"{who} read {n} files or file lists{mins}{where}."
 if rule=='test': return 'A test case made from the portal, to check that detection alerts reach you. Close it when you have seen it.'
 return f"{who} matched the own rule {r['name']} {n} time{'s' if n!=1 else ''}{mins}{where}."
def _after(events,s,now):
 if not events: return
 with connect() as c:
  names=_names(c); rows=[]
  for kind,cid in events:
   r=c.execute('SELECT * FROM detection_cases WHERE id=?',(cid,)).fetchone()
   if r: rows.append((kind,r))
  try:
   from hubstore.webhooks import _wh_wanted
   hooks='detections' in _wh_wanted(c)
  except Exception: hooks=False
  if hooks:
   c.execute('BEGIN IMMEDIATE')
   for kind,r in rows:
    data=dict(case=r['id'],rule=r['rule'],name=r['name'],severity=r['severity'],count=r['count'],state=r['state'],again=kind=='again',project=r['project'] or None)
    c.execute('INSERT INTO webhook_events(at,type,project,data) VALUES(?,?,?,?)',(now,'detection.opened',r['project'] or '',json.dumps(data,sort_keys=True,ensure_ascii=False,default=str)))
   c.execute('COMMIT')
 try:
  from hubstore.audit_trail import audit_trail_record
  for kind,r in rows:
   audit_trail_record('detection_case_opened' if kind=='new' else 'detection_case_again',key='',key_label='Detection rules',target=r['id'],project=r['project'] or '',
    via='detections',detail=dict(rule=r['rule'],severity=r['severity'],count=r['count'],subject_key=r['key'] or None))
 except Exception: pass
 if not s['alert']: return
 for kind,r in rows:
  try:
   title=_cut(('Detection again: ' if kind=='again' else 'Detection: ')+r['name']+(' (high)' if r['severity']=='high' else ''),80)
   notify_event('detections',title,_summary(r,names,_rule_conf(s,r['rule']))+' Review it in Settings, Security, Detections.',open='#settings/security/detect')
  except Exception: pass

# ---- reviewing cases -------------------------------------------------------------------------------------------------------------------
def _notes(r):
 try: n=json.loads(r['notes'])
 except (TypeError,ValueError): n=[]
 return n if isinstance(n,list) else []
def _view(c,r,names,s):
 try: projects=json.loads(r['projects'])
 except (TypeError,ValueError): projects=[]
 held=dict(project=bool(r['project']) and project_held(c,r['project']),person=bool(r['user']) and person_held(c,r['user']))
 return dict(id=r['id'],rule=r['rule'],name=r['name'],severity=r['severity'],state=r['state'],subject=r['subject'],key=r['key'] or None,key_label=r['key_label'],
  person=r['person'],user=r['user'] or None,agent=r['agent'],computer=r['computer'],address=r['address'],project=r['project'] or None,
  project_name=names.get(r['project'],r['project']) if r['project'] else None,projects=[dict(id=p,name=names.get(p,p)) for p in projects],
  count=r['count'],entries=r['entries'],first_at=r['first_at'],last_at=r['last_at'],created=r['created'],updated=r['updated'],
  acked_by=r['acked_by'] or None,acked_at=r['acked_at'] or None,closed_by=r['closed_by'] or None,closed_at=r['closed_at'] or None,
  reopened=r['reopened'],test=bool(r['test']),notes=_notes(r),held=held,summary=_summary(r,names,_rule_conf(s,r['rule'])),
  audit_who=r['key'] or r['address'] or '')
def detection_cases(state: str='active',rule: str='',limit: int=100,before: float | None=None):
 """Admin (portal): the cases, newest activity first. state: active (open and acknowledged, the default), open, acknowledged, closed or all.
 rule: one rule's cases. before: page back (a last_at from the previous page). Also the counts by state and severity."""
 if state not in ('active','all')+DT_STATES: raise ValueError('state is one of active, open, acknowledged, closed or all')
 limit=_int(limit,1,500,'limit')
 where=[]; args=[]
 if state=='active': where.append("state<>'closed'")
 elif state!='all': where.append('state=?'); args.append(state)
 if rule: where.append('rule=?'); args.append(rule)
 if before is not None:
  if isinstance(before,bool) or not isinstance(before,(int,float)): raise ValueError('before is a time')
  where.append('last_at<?'); args.append(float(before))
 with connect() as c:
  s=_settings(c); names=_names(c)
  rows=c.execute('SELECT * FROM detection_cases'+(' WHERE '+' AND '.join(where) if where else '')+' ORDER BY last_at DESC LIMIT ?',(*args,limit+1)).fetchall()
  counts={k:0 for k in DT_STATES}; sev={k:0 for k in DT_SEVERITIES}
  for r in c.execute('SELECT state,severity,count(*) AS n FROM detection_cases GROUP BY state,severity').fetchall():
   counts[r['state']]=counts.get(r['state'],0)+r['n']
   if r['state']!='closed': sev[r['severity']]=sev.get(r['severity'],0)+r['n']
  return dict(cases=[_view(c,r,names,s) for r in rows[:limit]],more=len(rows)>limit,counts=counts,active_by_severity=sev,on=s['on'],
   rules=[dict(id=k,name=v) for k,v in DT_NAMES.items()]+[dict(id='custom:'+r['id'],name=r['name']) for r in s['custom']])
def detection_case_get(id: str):
 """Admin (portal): one case with the audit entries kept as its evidence (newest first, each with its chain hash) and its notes."""
 with connect() as c:
  r=c.execute('SELECT * FROM detection_cases WHERE id=?',(id,)).fetchone()
  if not r: raise KeyError('No such case')
  out=_view(c,r,_names(c),_settings(c))
  ev=[]
  for e in c.execute('SELECT * FROM detection_evidence WHERE case_id=? ORDER BY audit_id DESC',(id,)).fetchall():
   try: d=json.loads(e['detail']) if e['detail'] else {}
   except (TypeError,ValueError): d={}
   ev.append(dict(audit_id=e['audit_id'],at=e['at'],op=e['op'],outcome=e['outcome'],project=e['project'] or None,target=e['target'],hash=e['hash'],detail=d))
  out['evidence']=ev; out['evidence_kept']=DT_EVIDENCE_MAX
  return out
def _by(_actor):
 return admin_name(_actor) if _actor else 'the hub account'
def detection_case_set(id: str,state: str,note: str='',mute_days: int=0,_actor=None):
 """Admin (portal), owners and security admins: move a case. state acknowledged (someone is looking), closed (note needed: what was found and
 done) or open (opened again). mute_days (closing only, 0 to 90): no new case from this rule for this key or address for that many days, for
 activity that was expected. Each change is kept on the case's notes with who made it, and in the audit trail."""
 if state not in DT_STATES: raise ValueError('state is open, acknowledged or closed')
 note=' '.join(str(note or '').split()) if not isinstance(note,str) else note.strip()
 if len(note)>DT_NOTE_MAX: raise ValueError(f'A note is at most {DT_NOTE_MAX} characters')
 if state=='closed' and not note: raise ValueError('Closing a case needs a note: what you found and what was done')
 mute_days=_int(mute_days,*DT_MUTE_DAYS,'mute_days')
 if mute_days and state!='closed': raise ValueError('mute_days goes with closing a case')
 by=_by(_actor); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM detection_cases WHERE id=?',(id,)).fetchone()
  if not r: c.execute('ROLLBACK'); raise KeyError('No such case')
  if r['state']==state and not note: c.execute('ROLLBACK'); raise ValueError(f'The case is already {state}')
  notes=_notes(r); notes.append(dict(at=now,by=by,state=state,note=note,**({'mute_days':mute_days} if mute_days else {})))
  notes=notes[-100:]
  if state=='acknowledged': c.execute("UPDATE detection_cases SET state='acknowledged',acked_by=?,acked_at=?,notes=?,updated=? WHERE id=?",(by,now,json.dumps(notes),now,id))
  elif state=='closed': c.execute("UPDATE detection_cases SET state='closed',closed_by=?,closed_at=?,notes=?,updated=? WHERE id=?",(by,now,json.dumps(notes),now,id))
  else:
   if r['state']=='closed' and c.execute("SELECT 1 FROM detection_cases WHERE rule=? AND subject=? AND state<>'closed' AND id<>?",(r['rule'],r['subject'],id)).fetchone():
    c.execute('ROLLBACK'); raise ValueError('A newer case for the same rule and key is open; add to that one')
   c.execute("UPDATE detection_cases SET state='open',closed_by='',closed_at=0,notes=?,updated=? WHERE id=?",(json.dumps(notes),now,id))
  if mute_days:
   c.execute('DELETE FROM detection_mutes WHERE rule=? AND subject=?',(r['rule'],r['subject']))
   c.execute('INSERT INTO detection_mutes(rule,subject,until,by,note,set_at) VALUES(?,?,?,?,?,?)',(r['rule'],r['subject'],now+mute_days*86400,by,_cut(note,300),now))
  c.execute('COMMIT')
 return detection_case_get(id)
def detection_mute_remove(rule: str,subject: str):
 """Admin (portal), owners and security admins: end a mute early, so the rule opens cases for that key or address again."""
 with connect() as c:
  n=c.execute('DELETE FROM detection_mutes WHERE rule=? AND subject=?',(rule,subject)).rowcount
  if not n: raise KeyError('No such mute')
  return dict(removed=True,mutes=_mutes(c,time.time()))
def detection_test(_actor=None):
 """Admin (portal), owners and security admins: open a test case (severity low) and send its alert, to check the alert reaches the owner's
 destinations. It names no key; close it when it has been seen."""
 now=time.time(); cid='dc_'+secrets.token_hex(8); by=_by(_actor)
 with connect() as c:
  s=_settings(c)
  c.execute('''INSERT INTO detection_cases(id,rule,name,severity,state,subject,key_label,count,entries,first_at,last_at,created,updated,alerted_at,test,notes)
   VALUES(?,'test','Test case','low','open',?,?,1,0,?,?,?,?,?,1,?)''',(cid,'test:'+cid,'Test from the portal',now,now,now,now,now,json.dumps([dict(at=now,by=by,state='open',note='Test case made')])))
 _after([('new',cid)],dict(s,alert=True),now)
 return detection_case_get(cid)

# ---- elsewhere in the hub ---------------------------------------------------------------------------------------------------------------
def detection_alerts(c):
 """For the hub's alerts list (hubstore/alerts.py): open cases (not acknowledged ones), by severity."""
 rows=c.execute("SELECT severity,count(*) AS n FROM detection_cases WHERE state='open' AND test=0 GROUP BY severity").fetchall()
 return {r['severity']:r['n'] for r in rows}
