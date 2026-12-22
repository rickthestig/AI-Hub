"""Policy as code (hub 1.129.0, docs/policy-as-code.md, static/js/policy-code.js): the hub's rules as one reviewable JSON file.

What it covers. One file holds the rules a hub runs by, in sections, each loaded through the setting's own operation (so every check those
make still applies):
- access: new keys and apps, connector sending, who publishes skills, the hub-wide deploy rule, fingerprints, protected projects, idle keys
  (hubstore/policy.py, access_settings_set);
- approvals: each project's own deploy rule and removal guard, skill and hub-wide memory review, and on a multi-user hub each person's rule,
  people_deploys and approvals_by (hubstore/approvals.py, approval_rule_set);
- guardrails: the keys default, the people default and each person's own rule (hubstore/guardrails.py); a key's own rule, a pause and the
  stop switch are not rules to standardize and stay out;
- secret_checks: the settings and each project's own mode (hubstore/secret_checks.py);
- retention: how long prompts, replies and agent activity are kept (hubstore/data_rules.py; owners);
- audit_trail: reads, keep_days and max_rows (forwarding destinations hold secrets and stay out; owners);
- provenance: require_signed (owners); internet: each project's allow list for its Docker workers (owners);
- detections: the detection rules and own rules (owners and security admins); flight_recorder: its settings (owners).
Projects and people are named by id and name: loading on another hub finds them by id, then by a name only one of them has; an entry that
matches nothing is skipped with a warning. A section or a setting the file leaves out stays as it is; entries are set one by one, so to end a
project's own rule list it with its empty value (deploys "", removals false, mode "", enabled false).

The three steps. policy_export writes the file (any admin role that reads settings). policy_check reads a file (pasted, or a file kept in a
hub project, so the rules get their own revisions and review there), says what it would change and runs the dry run: what the new or changed
rules would have done to the last days of activity (the audit trail, file versions, provenance records), a count and a few examples for each
rule that would have held, refused or paused something, and "from now on" for rules nothing recorded can show. policy_apply loads it: every
section is checked first, then each changed setting is set through its own operation; when one fails, every table and setting the load touched
is put back as it was, so a file loads whole or not at all. Owners load any section, security admins only the sections whose operations their
role has; it needs a fresh sign-in (hubweb/portal_login.STEPUP) and is recorded in the audit trail with the new version and the sections it
changed. Each load is kept as a version (policy_versions) with the file, its SHA-256, who loaded it and what changed; policy_version_get gives
one back to compare or to load again. New table only; plain SQL that runs on SQLite and PostgreSQL."""
import hashlib, json, time
from hubstore.db import connect
from hubstore.lookups import _multi_user, _key_person
from hubstore import policy as _pol, guardrails as _gr, secret_checks as _sc, detections as _dt, flight_recorder as _fr, provenance as _pv
from hubstore import audit_trail as _at, environments as _env, review_rules as _rv, holds as _ho

PC_FORMAT='aihub-policy'
PC_SCHEMA=1
PC_SECTIONS=('access','approvals','guardrails','secret_checks','retention','audit_trail','provenance','internet','detections','flight_recorder')
PC_OPS=dict(access=('access_settings_set',),approvals=('approval_rule_set',),guardrails=('guardrails_default_set','guardrail_person_set'),
 secret_checks=('secret_check_settings_set','secret_check_project_set'),retention=('data_retention_set',),audit_trail=('audit_trail_settings_set',),
 provenance=('provenance_settings_set',),internet=('project_egress_set',),detections=('detection_settings_set',),flight_recorder=('flight_settings_set',))
PC_META_KEYS=('access_policy','guardrails','content_review','secret_checks','retention','audit_trail',_dt.DT_META,_fr.FR_META,_pv.PV_META,'teamwork')
PC_TABLES=('deploy_rules','removal_guard','approval_rules','guardrail_rules','secret_check_projects','dev_egress')
PC_TEXT_MAX=512*1024        # a policy file
PC_DAYS=(1,90); PC_DAYS_DEFAULT=7
PC_EXAMPLES=5               # examples shown for each dry-run finding
PC_SCAN_MAX=200000          # audit entries the dry run reads at most
PC_VERSIONS_KEPT=500
PC_NOTE_MAX=300
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS policy_versions(version INTEGER PRIMARY KEY,at REAL NOT NULL,loaded_by TEXT NOT NULL DEFAULT \'\',sha256 TEXT NOT NULL,'
  'text TEXT NOT NULL,note TEXT NOT NULL DEFAULT \'\',source TEXT NOT NULL DEFAULT \'\',changes TEXT NOT NULL DEFAULT \'[]\','
  'after_sha256 TEXT NOT NULL DEFAULT \'\')')   # after_sha256: the hub's rules right after the load, so a later change shows

# ---- reading the hub's rules -----------------------------------------------------------------------------------------------------------------
def _names(c,table):
 return {r['id']:r['name'] for r in c.execute(f'SELECT id,name FROM {table}')}
def _ref(id_,names):
 return dict(id=id_,name=names.get(id_,id_))
def _rules(c):
 """The hub's rules now, every section, in the file's shape."""
 multi=_multi_user(c); projects=_names(c,'projects'); people=_names(c,'users') if multi else {}
 access=_pol._policy(c)
 deploys={r['project']:r['mode'] for r in c.execute('SELECT project,mode FROM deploy_rules')}
 guarded={r['project'] for r in c.execute('SELECT project FROM removal_guard')}
 ap_projects=[dict(project=_ref(p,projects),deploys=deploys.get(p,''),removals=p in guarded) for p in sorted(set(deploys)|guarded,key=lambda p:(projects.get(p,p).lower(),p)) if p in projects]
 approvals=dict(projects=ap_projects,skills=_rv.review_mode(c,'skills'),memories=_rv.review_mode(c,'memories'))
 if multi:
  from hubstore.teamwork import _teamwork_values
  tw=_teamwork_values(c); approvals.update(people_deploys=tw.get('people_deploys','approve'),approvals_by=tw.get('approvals_by','owner'))
  rules={}
  for r in c.execute('SELECT subject,kind FROM approval_rules'):
   if r['subject'].startswith('person:') and r['kind'] in ('deploys','removals'): rules.setdefault(r['subject'][7:],set()).add(r['kind'])
  approvals['people']=[dict(person=_ref(u,people),deploys='deploys' in k,removals='removals' in k) for u,k in sorted(rules.items(),key=lambda x:(people.get(x[0],x[0]).lower(),x[0])) if u in people]
 guard=dict(keys=_gr._default(c,'keys'))
 if multi:
  guard['people']=_gr._default(c,'people')
  guard['persons']=[dict(person=_ref(u,people),**{k:v for k,v in _gr._rule(c,'person:'+u).items() if k!='paused'}) for u in sorted(people,key=lambda u:(people[u].lower(),u))
   if any(k!='paused' for k in _gr._rule(c,'person:'+u))]
 sc=dict(_sc._values(c))
 if not multi: sc.pop('people',None)
 secret=dict(settings=sc,projects=[dict(project=_ref(p,projects),mode=m) for p,m in sorted(_sc._project_modes(c).items(),key=lambda x:(projects.get(x[0],x[0]).lower(),x[0])) if p in projects])
 rt=_ho._rt_conf(c)
 retention={k:int(rt.get(k) or _ho.RT_BUILTIN[k]) for k in _ho.RT_KINDS}
 at=_at._at_settings(c)
 internet=[]
 for r in c.execute('SELECT project FROM dev_egress'):
  if r['project'] in projects:
   e=_env.project_egress(c,r['project']); internet.append(dict(project=_ref(r['project'],projects),enabled=e['enabled'],presets=e['presets'],hosts=e['hosts']))
 internet.sort(key=lambda x:(x['project']['name'].lower(),x['project']['id']))
 dt=_dt._settings(c); fr=_fr._fr_settings(c)
 return dict(access=access,approvals=approvals,guardrails=guard,secret_checks=secret,retention=retention,
  audit_trail=dict(reads=at['reads'],keep_days=at['keep_days'],max_rows=at['max_rows']),provenance=dict(require_signed=bool(_pv._pv_settings(c)['require_signed'])),
  internet=dict(projects=internet),detections=dict(on=dt['on'],alert=dt['alert'],keep_days=dt['keep_days'],rules=dt['rules'],custom=dt['custom']),
  flight_recorder={k:fr[k] for k in _fr.FR_DEFAULTS})

def _canon(v): return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def _sha(v): return hashlib.sha256(_canon(v).encode()).hexdigest()
def _hub_version():
 try:
  import server
  return getattr(server,'VERSION','')
 except Exception: return ''
def _document(c,sections=None):
 rules=_rules(c)
 if sections: rules={k:v for k,v in rules.items() if k in sections}
 return dict(format=PC_FORMAT,schema=PC_SCHEMA,hub_mode='multi' if _multi_user(c) else 'single',exported_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
  hub_version=_hub_version(),rules_sha256=_sha(rules),rules=rules)
def _sections_arg(sections):
 if sections in (None,'',[]): return None
 if isinstance(sections,str): sections=[s.strip() for s in sections.split(',') if s.strip()]
 if not isinstance(sections,list) or any(s not in PC_SECTIONS for s in sections): raise ValueError('sections are some of: '+', '.join(PC_SECTIONS))
 return sections
def policy_export(sections: list | None=None):
 """Admin (portal): the hub's rules as a policy file: JSON with format aihub-policy, schema 1, the hub's mode and version, and rules (one
 object per section: access, approvals, guardrails, secret_checks, retention, audit_trail, provenance, internet, detections, flight_recorder).
 sections: only these. rules_sha256 is the SHA-256 of the rules alone (canonical JSON), the same however the file is laid out. Returns
 {text, name, sha256, sections}. Holds no keys, passwords or forwarding addresses."""
 sections=_sections_arg(sections)
 with connect() as c: doc=_document(c,sections)
 text=json.dumps(doc,indent=1,sort_keys=True,ensure_ascii=False)+'\n'
 return dict(text=text,name='aihub-policy-'+time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'.json',sha256=doc['rules_sha256'],sections=sorted(doc['rules']))

# ---- reading a file ------------------------------------------------------------------------------------------------------------------------------
def _source(text,project_id,path,revision):
 """(text, source) from pasted text or a file kept in a hub project."""
 if project_id or path:
  if text: raise ValueError('Give the policy as text, or as project_id and path, not both')
  if not project_id or not path: raise ValueError('A policy kept in a project needs project_id and path')
  from hubstore.projects import read_file
  f=read_file(project_id,path,revision,include_base64=False)
  if f.get('text') is None: raise ValueError('That file is not text')
  return f['text'],f"{project_id}:{path}@{f.get('revision',revision) or 'latest'}"
 if not isinstance(text,str) or not text.strip(): raise ValueError('Paste a policy file, or name a project and path')
 return text,'pasted'
def _parse(text):
 if len(text.encode())>PC_TEXT_MAX: raise ValueError(f'A policy file is at most {PC_TEXT_MAX//1024} KiB')
 try: doc=json.loads(text)
 except ValueError as e: raise ValueError(f'The policy file is not valid JSON: {e}') from None
 if not isinstance(doc,dict) or doc.get('format')!=PC_FORMAT: raise ValueError('Not a policy file: format must be "aihub-policy"')
 if doc.get('schema')!=PC_SCHEMA: raise ValueError(f'This hub reads policy schema {PC_SCHEMA}; the file says {doc.get("schema")!r}')
 rules=doc.get('rules')
 if not isinstance(rules,dict): raise ValueError('rules must be an object of sections')
 bad=sorted(set(rules)-set(PC_SECTIONS))
 if bad: raise ValueError('Unknown section: '+', '.join(bad)+' (sections are '+', '.join(PC_SECTIONS)+')')
 for k,v in rules.items():
  if not isinstance(v,dict): raise ValueError(f'{k} must be an object')
 return doc,rules

class _Plan:
 """What loading a file would change: steps (section, what, before, after, run) and warnings."""
 def __init__(self): self.steps=[]; self.warnings=[]; self.new={}
 def add(self,section,what,before,after,run): self.steps.append(dict(section=section,what=what,before=before,after=after,run=run))
 def warn(self,section,text): self.warnings.append(dict(section=section,text=text))
def _find(c,ref,table,label):
 """The id of a project or person named by {id, name} (or a bare id or name), or None."""
 if isinstance(ref,str): ref=dict(id=ref,name=ref)
 if not isinstance(ref,dict): raise ValueError(f'A {label} is named by {{"id": ..., "name": ...}}')
 i,n=ref.get('id'),ref.get('name')
 if isinstance(i,str) and i and c.execute(f'SELECT 1 FROM {table} WHERE id=?',(i,)).fetchone(): return i
 if isinstance(n,str) and n:
  rows=c.execute(f'SELECT id FROM {table} WHERE name=?',(n,)).fetchall()
  if len(rows)==1: return rows[0]['id']
 return None
def _refname(ref): return (ref.get('name') or ref.get('id')) if isinstance(ref,dict) else str(ref)
def _keys_only(section,d,allowed):
 bad=sorted(set(d)-set(allowed))
 if bad: raise ValueError(f"{section}: unknown setting {', '.join(bad)} (choose from {', '.join(allowed)})")
def _bool(section,k,v):
 if not isinstance(v,bool): raise ValueError(f'{section}.{k} is true or false')
 return v
def _int_in(section,k,v,lo,hi):
 if isinstance(v,bool) or not isinstance(v,int) or not lo<=v<=hi: raise ValueError(f'{section}.{k} is a whole number from {lo} to {hi}')
 return v
def _list(section,k,v):
 if not isinstance(v,list): raise ValueError(f'{section}.{k} is a list')
 return v

def _plan_access(c,p,want,now):
 _keys_only('access',want,tuple(_pol.DEFAULTS))
 diff={}
 for k,v in want.items():
  try: _pol._checked(k,v)
  except ValueError as e: raise ValueError('access: '+str(e)) from None
  if v!=now[k]: diff[k]=v
 if diff: p.add('access','Access settings: '+', '.join(sorted(diff)),{k:now[k] for k in diff},diff,lambda d=diff: _pol.access_settings_set(d))
 p.new['access']=dict(now,**want)
def _plan_approvals(c,p,want,now,multi):
 from hubstore.approvals import approval_rule_set
 _keys_only('approvals',want,('projects','skills','memories','people','people_deploys','approvals_by'))
 cur={x['project']['id']:x for x in now['projects']}; new_proj={k:dict(deploys=v['deploys'],removals=v['removals']) for k,v in cur.items()}
 for e in _list('approvals','projects',want.get('projects',[])):
  if not isinstance(e,dict): raise ValueError('approvals.projects: each entry is {project, deploys, removals}')
  _keys_only('approvals.projects',e,('project','deploys','removals'))
  pid=_find(c,e.get('project'),'projects','project')
  if not pid: p.warn('approvals',f"No project {_refname(e.get('project'))!r} on this hub: its rules are skipped"); continue
  old=cur.get(pid,dict(deploys='',removals=False)); name=_refname(e.get('project'))
  if 'deploys' in e:
   if e['deploys'] not in ('',)+_pol.DEPLOYS: raise ValueError('approvals.projects: deploys is auto, approve, granted, or "" to follow the hub')
   if e['deploys']!=old['deploys']:
    p.add('approvals',f'Deploys in {name}',old['deploys'] or 'hub rule',e['deploys'] or 'hub rule',lambda pid=pid,m=e['deploys']: approval_rule_set('deploys',m,project_id=pid))
   new_proj.setdefault(pid,dict(deploys='',removals=False))['deploys']=e['deploys']
  if 'removals' in e:
   _bool('approvals.projects','removals',e['removals'])
   if e['removals']!=old['removals']:
    p.add('approvals',f'Removals need a yes in {name}',old['removals'],e['removals'],lambda pid=pid,m=e['removals']: approval_rule_set('removals','approve' if m else '',project_id=pid))
   new_proj.setdefault(pid,dict(deploys='',removals=False))['removals']=e['removals']
 nxt=dict(projects=new_proj)
 for k in ('skills','memories'):
  v=want.get(k,now[k])
  if v not in _rv.REVIEW_MODES: raise ValueError(f'approvals.{k} is off, others or all')
  if v=='others' and not multi: p.warn('approvals',f'{k} "others" is for a multi-user hub: left as {now[k]}'); v=now[k]
  if v!=now[k]: p.add('approvals',f'Review of {k}',now[k],v,lambda k=k,v=v: approval_rule_set(k,v))
  nxt[k]=v
 multi_keys=[k for k in ('people','people_deploys','approvals_by') if k in want]
 if multi_keys and not multi: p.warn('approvals','people, people_deploys and approvals_by are for a multi-user hub: skipped')
 people={x['person']['id']:dict(deploys=x['deploys'],removals=x['removals']) for x in now.get('people',[])}
 if multi:
  for k,choices in (('people_deploys',('approve','rule')),('approvals_by',('owner','maintainers'))):
   if k in want:
    if want[k] not in choices: raise ValueError(f"approvals.{k} is {' or '.join(choices)}")
    if want[k]!=now.get(k): p.add('approvals',k.replace('_',' '),now.get(k),want[k],lambda k=k,v=want[k]: approval_rule_set(k,v))
  for e in _list('approvals','people',want.get('people',[])):
   if not isinstance(e,dict): raise ValueError('approvals.people: each entry is {person, deploys, removals}')
   _keys_only('approvals.people',e,('person','deploys','removals'))
   uid=_find(c,e.get('person'),'users','person')
   if not uid: p.warn('approvals',f"No person {_refname(e.get('person'))!r} on this hub: their rules are skipped"); continue
   old=people.get(uid,dict(deploys=False,removals=False)); new=dict(old)
   for k in ('deploys','removals'):
    if k in e:
     _bool('approvals.people',k,e[k]); new[k]=e[k]
     if e[k]!=old[k]: p.add('approvals',f"{_refname(e.get('person'))}'s {k} wait for a yes",old[k],e[k],lambda uid=uid,k=k,v=e[k]: approval_rule_set(k,'approve' if v else '',person=uid))
   people[uid]=new
 nxt['people']=people
 p.new['approvals']=nxt
def _guard_values(section,d,allowed):
 _keys_only(section,d,allowed)
 try: return _gr._clean(d,allowed) if d else {}
 except ValueError as e: raise ValueError(f'{section}: {e}') from None
def _plan_guardrails(c,p,want,now,multi):
 _keys_only('guardrails',want,('keys','people','persons'))
 nxt=dict(keys=now['keys'],people=now.get('people',dict(_gr.PEOPLE_DEFAULTS)),persons={x['person']['id']:{k:v for k,v in x.items() if k!='person'} for x in now.get('persons',[])})
 for scope in ('keys','people'):
  if scope not in want: continue
  if scope=='people' and not multi: p.warn('guardrails','The people default is for a multi-user hub: skipped'); continue
  if not isinstance(want[scope],dict): raise ValueError(f'guardrails.{scope} is an object')
  vals=_guard_values('guardrails.'+scope,want[scope],('actions','per_minute','per_hour'))
  base=_gr.HUB_DEFAULTS if scope=='keys' else _gr.PEOPLE_DEFAULTS
  full={k:(base[k] if vals.get(k,now[scope][k]) is None else vals.get(k,now[scope][k])) for k in ('actions','per_minute','per_hour')}
  diff={k:vals[k] for k in vals if full[k]!=now[scope][k]}
  if diff: p.add('guardrails',f'Guardrails default for {scope}',{k:now[scope][k] for k in diff},diff,lambda s=scope,d=diff: _gr.guardrails_default_set(s,d))
  nxt[scope]=full
 if 'persons' in want:
  if not multi: p.warn('guardrails','Rules for people are for a multi-user hub: skipped')
  else:
   for e in _list('guardrails','persons',want['persons']):
    if not isinstance(e,dict): raise ValueError('guardrails.persons: each entry is {person, actions, per_minute, per_hour}')
    rule={k:v for k,v in e.items() if k!='person'}
    vals=_guard_values('guardrails.persons',rule,('actions','per_minute','per_hour'))
    uid=_find(c,e.get('person'),'users','person')
    if not uid: p.warn('guardrails',f"No person {_refname(e.get('person'))!r} on this hub: their rule is skipped"); continue
    old={k:v for k,v in _gr._rule(c,'person:'+uid).items() if k!='paused'}
    new={k:vals.get(k) for k in ('actions','per_minute','per_hour')}   # a field the entry leaves out follows the people default
    if {k:v for k,v in new.items() if v is not None}!=old:
     p.add('guardrails',f"Guardrails for {_refname(e.get('person'))}",old or 'people default',{k:v for k,v in new.items() if v is not None} or 'people default',
      lambda uid=uid,n=new: _gr.guardrail_person_set(uid,n))
    nxt['persons'][uid]={k:v for k,v in new.items() if v is not None}
    if not nxt['persons'][uid]: nxt['persons'].pop(uid)
 p.new['guardrails']=nxt
def _plan_secret(c,p,want,now,multi):
 _keys_only('secret_checks',want,('settings','projects'))
 nxt=dict(settings=dict(now['settings']),projects={x['project']['id']:x['mode'] for x in now['projects']})
 s=want.get('settings')
 if s is not None:
  if not isinstance(s,dict): raise ValueError('secret_checks.settings is an object')
  _keys_only('secret_checks.settings',s,tuple(_sc.SC_CHOICES)+('skip_paths',))
  diff={}
  for k,v in s.items():
   if k in _sc.SC_MULTI_ONLY and not multi: p.warn('secret_checks',f'{k} is for a multi-user hub: skipped'); continue
   if k=='skip_paths':
    if not _sc._skip_ok(v) and v!=[]: raise ValueError(f'secret_checks.skip_paths is a list of at most {_sc.SC_SKIP_MAX} file patterns')
    v=list(dict.fromkeys(x.strip() for x in v))
   elif v not in _sc.SC_CHOICES[k]: raise ValueError(f"secret_checks.{k} is one of: {', '.join(_sc.SC_CHOICES[k])}")
   if v!=now['settings'].get(k,[] if k=='skip_paths' else None): diff[k]=v
   nxt['settings'][k]=v
  if diff: p.add('secret_checks','Secret checks: '+', '.join(sorted(diff)),{k:now['settings'].get(k) for k in diff},diff,lambda d=diff: _sc.secret_check_settings_set(d))
 for e in _list('secret_checks','projects',want.get('projects',[])):
  if not isinstance(e,dict) or 'mode' not in e: raise ValueError('secret_checks.projects: each entry is {project, mode}')
  _keys_only('secret_checks.projects',e,('project','mode'))
  if e['mode'] not in ('',)+_sc.SC_MODES: raise ValueError('secret_checks.projects: mode is off, warn, refuse, or "" to follow the hub')
  pid=_find(c,e.get('project'),'projects','project')
  if not pid: p.warn('secret_checks',f"No project {_refname(e.get('project'))!r} on this hub: skipped"); continue
  old=nxt['projects'].get(pid,'')
  if e['mode']!=old: p.add('secret_checks',f"Secret checks in {_refname(e.get('project'))}",old or 'hub settings',e['mode'] or 'hub settings',lambda pid=pid,m=e['mode']: _sc.secret_check_project_set(pid,m))
  if e['mode']: nxt['projects'][pid]=e['mode']
  else: nxt['projects'].pop(pid,None)
 p.new['secret_checks']=nxt
def _plan_retention(c,p,want,now):
 from hubstore.data_rules import data_retention_set
 _keys_only('retention',want,_ho.RT_KINDS)
 diff={}
 for k,v in want.items():
  if v==0: v=_ho.RT_BUILTIN[k]
  _int_in('retention',k,v,*_ho.RT_LIMITS)
  if v!=now[k]: diff[k]=v
 if diff: p.add('retention','Retention: '+', '.join(sorted(diff)),{k:now[k] for k in diff},diff,lambda d=diff: data_retention_set(**{k:(0 if v==_ho.RT_BUILTIN[k] else v) for k,v in d.items()},_actor=p.actor))
 p.new['retention']=dict(now,**diff)
def _plan_audit(c,p,want,now):
 _keys_only('audit_trail',want,('reads','keep_days','max_rows'))
 if 'reads' in want and want['reads'] not in _at.AT_READS: raise ValueError('audit_trail.reads is auto, on or off')
 if 'keep_days' in want: _int_in('audit_trail','keep_days',want['keep_days'],1,3650)
 if 'max_rows' in want: _int_in('audit_trail','max_rows',want['max_rows'],10000,5000000)
 diff={k:v for k,v in want.items() if v!=now[k]}
 if diff: p.add('audit_trail','Audit trail: '+', '.join(sorted(diff)),{k:now[k] for k in diff},diff,lambda d=diff: _at.audit_trail_settings_set(**d))
 p.new['audit_trail']=dict(now,**want)
def _plan_provenance(c,p,want,now):
 _keys_only('provenance',want,('require_signed',))
 if 'require_signed' in want:
  _bool('provenance','require_signed',want['require_signed'])
  if want['require_signed']!=now['require_signed']: p.add('provenance','Require signed saves',now['require_signed'],want['require_signed'],lambda v=want['require_signed']: _pv.provenance_settings_set(require_signed=v))
 p.new['provenance']=dict(now,**want)
def _plan_internet(c,p,want,now):
 _keys_only('internet',want,('projects',))
 for e in _list('internet','projects',want.get('projects',[])):
  if not isinstance(e,dict): raise ValueError('internet.projects: each entry is {project, enabled, presets, hosts}')
  _keys_only('internet.projects',e,('project','enabled','presets','hosts'))
  pid=_find(c,e.get('project'),'projects','project')
  if not pid: p.warn('internet',f"No project {_refname(e.get('project'))!r} on this hub: skipped"); continue
  old=_env.project_egress(c,pid); en=_bool('internet.projects','enabled',e.get('enabled',old['enabled']))
  presets=_list('internet.projects','presets',e.get('presets',old['presets'])); hosts=_list('internet.projects','hosts',e.get('hosts',old['hosts']))
  if any(x not in _env.EGRESS_PRESETS for x in presets): raise ValueError('internet.projects: presets are some of: '+', '.join(_env.EGRESS_PRESETS))
  try: hosts=sorted({_env.egress_host(h) for h in hosts})
  except ValueError as x: raise ValueError('internet.projects: '+str(x)) from None
  if len(hosts)>_env.EGRESS_HOSTS_MAX: raise ValueError(f'internet.projects: at most {_env.EGRESS_HOSTS_MAX} added sites')
  presets=[x for x in _env.EGRESS_PRESETS if x in presets]
  if (en,presets,hosts)!=(old['enabled'],old['presets'],old['hosts']):
   p.add('internet',f"Internet for {_refname(e.get('project'))}",dict(enabled=old['enabled'],presets=old['presets'],hosts=old['hosts']),dict(enabled=en,presets=presets,hosts=hosts),
    lambda pid=pid,en=en,pr=presets,h=hosts: _env.project_egress_set(pid,en,pr,h))
def _plan_detections(c,p,want,now):
 _keys_only('detections',want,('on','alert','keep_days','rules','custom'))
 args={}; new=json.loads(json.dumps(now))
 for k in ('on','alert'):
  if k in want: _bool('detections',k,want[k]); new[k]=want[k]
 if 'keep_days' in want: new['keep_days']=_int_in('detections','keep_days',want['keep_days'],*_dt.DT_KEEP)
 if 'rules' in want:
  if not isinstance(want['rules'],dict): raise ValueError('detections.rules is an object of rule ids')
  bad=sorted(set(want['rules'])-set(_dt.DT_RULE_IDS))
  if bad: raise ValueError('detections.rules: unknown rule '+', '.join(bad))
  for k,v in want['rules'].items():
   try: new['rules'][k]=_dt._clean_rule(v,new['rules'][k],k)
   except ValueError as e: raise ValueError('detections.rules: '+str(e)) from None
 if 'custom' in want:
  ids={x['name']:x['id'] for x in now['custom']}   # an own rule named as one the hub has keeps its id (and its cases' name)
  items=[dict(d,id=ids[d['name']]) if isinstance(d,dict) and not d.get('id') and d.get('name') in ids else d for d in _list('detections','custom',want['custom'])]
  try: new['custom']=_dt._clean_custom(items)
  except ValueError as e: raise ValueError('detections.custom: '+str(e)) from None
 for k in ('on','alert','keep_days','rules','custom'):
  if _canon(new[k])!=_canon(now[k]): args[k]=new[k]
 if args: p.add('detections','Detections: '+', '.join(sorted(args)),{k:now[k] for k in args if k not in ('rules','custom')} or 'see the file',{k:v for k,v in args.items() if k not in ('rules','custom')} or 'see the file',lambda a=args: _dt.detection_settings_set(**a))
 p.new['detections']=new
def _plan_flight(c,p,want,now):
 _keys_only('flight_recorder',want,tuple(_fr.FR_DEFAULTS))
 for k in ('on','reads','results'):
  if k in want: _bool('flight_recorder',k,want[k])
 if 'keep_days' in want: _int_in('flight_recorder','keep_days',want['keep_days'],*_fr.FR_KEEP)
 diff={k:v for k,v in want.items() if v!=now[k]}
 if diff: p.add('flight_recorder','Flight recorder: '+', '.join(sorted(diff)),{k:now[k] for k in diff},diff,lambda d=diff: _fr.flight_settings_set(**d))
 p.new['flight_recorder']=dict(now,**want)

def _plan(c,rules,actor=None):
 multi=_multi_user(c); now=_rules(c); p=_Plan(); p.actor=actor
 for section in PC_SECTIONS:
  if section not in rules: continue
  want=rules[section]
  if section=='access': _plan_access(c,p,want,now['access'])
  elif section=='approvals': _plan_approvals(c,p,want,now['approvals'],multi)
  elif section=='guardrails': _plan_guardrails(c,p,want,now['guardrails'],multi)
  elif section=='secret_checks': _plan_secret(c,p,want,now['secret_checks'],multi)
  elif section=='retention': _plan_retention(c,p,want,now['retention'])
  elif section=='audit_trail': _plan_audit(c,p,want,now['audit_trail'])
  elif section=='provenance': _plan_provenance(c,p,want,now['provenance'])
  elif section=='internet': _plan_internet(c,p,want,now['internet'])
  elif section=='detections': _plan_detections(c,p,want,now['detections'])
  else: _plan_flight(c,p,want,now['flight_recorder'])
 return p,now,multi

# ---- the dry run ---------------------------------------------------------------------------------------------------------------------------------
class _Finding:
 def __init__(self,rule,what): self.rule=rule; self.what=what; self.count=0; self.examples=[]
 def hit(self,**ex):
  self.count+=1
  if len(self.examples)<PC_EXAMPLES: self.examples.append(ex)
 def view(self): return dict(rule=self.rule,what=self.what,count=self.count,examples=self.examples)
def _labels(c): return {r['id']:r['label'] for r in c.execute('SELECT id,label FROM tokens')}
def _audit_rows(c,since):
 return c.execute('SELECT at,op,outcome,kind,project,key,key_label,detail FROM audit_trail WHERE at>=? ORDER BY at LIMIT ?',(since,PC_SCAN_MAX)).fetchall()
def _limits_with(c,key,keys_default,people_default,persons,multi):
 own=_gr._rule(c,key); out=_gr._over(keys_default,own)
 person=_key_person(c,key) if multi else ''
 if person: out=_gr._stricter(out,_gr._over(people_default,persons.get(person,{})))
 return out,person
def _dry_guardrails(c,new,now,rows,multi,out,labels):
 if not new: return
 old_persons={x['person']['id']:{k:v for k,v in x.items() if k!='person'} for x in now.get('persons',[])}
 if _canon([new['keys'],new.get('people'),new['persons']])==_canon([now['keys'],now.get('people',new.get('people')),old_persons]): return
 refused=_Finding('guardrails','calls an action limit would have refused'); rate=_Finding('guardrails','calls over a new calls-per-minute or per-hour limit')
 lims={}; bucket_m={}; bucket_h={}
 for r in rows:
  key=r['key']
  if not key or key=='web' or r['outcome']!='ok' or r['op'] in _gr.UNCOUNTED or r['op']=='secret_found': continue
  if key not in lims:
   lims[key]=(_limits_with(c,key,now['keys'],now.get('people',_gr.PEOPLE_DEFAULTS),old_persons,multi)[0],_limits_with(c,key,new['keys'],new.get('people',_gr.PEOPLE_DEFAULTS),new['persons'],multi)[0])
  old,nw=lims[key]
  act=_gr.action_of(r['op'],{'hub_wide':True} if '"hub_wide": true' in (r['detail'] or '') else None)
  who=labels.get(key) or r['key_label'] or key
  if act and act in old['actions'] and act not in nw['actions']:
   refused.hit(at=r['at'],key=who,op=r['op'],project=r['project'],why=f'{act} not allowed'); continue
  for lim_name,size,buckets in (('per_minute',60,bucket_m),('per_hour',3600,bucket_h)):
   b=(key,int(r['at']//size)); buckets[b]=buckets.get(b,0)+1
   if nw[lim_name] and buckets[b]>nw[lim_name] and not (old[lim_name] and buckets[b]>old[lim_name]):
    rate.hit(at=r['at'],key=who,op=r['op'],project=r['project'],why=f"over {nw[lim_name]} {lim_name.replace('_',' ')}"); break
 out+= [refused.view(),rate.view()]
def _mode_after(now_projects,new_projects,hub_now,hub_new,pid):
 o=(now_projects.get(pid) or {}).get('deploys') or hub_now; n=(new_projects.get(pid) or {}).get('deploys') or hub_new
 return o,n
def _waits(c,mode,pid,key):
 return mode=='approve' or (mode=='granted' and not c.execute('SELECT 1 FROM grants WHERE project=? AND device=?',(pid,key)).fetchone())
def _dry_saves(c,new,now,since,multi,out,labels,names):
 """Deploys and removals: each save by a key (not the portal) in the window, as file_versions recorded it."""
 ap=new.get('approvals'); acc=new.get('access')
 if not ap and not acc: return
 now_proj={x['project']['id']:dict(deploys=x['deploys'],removals=x['removals']) for x in now['approvals']['projects']}
 new_proj=ap['projects'] if ap else now_proj
 hub_now=now['access']['deploys']; hub_new=(acc or now['access'])['deploys']
 now_people={x['person']['id']:x for x in now['approvals'].get('people',[])}; new_people=ap.get('people',{}) if ap else {k:v for k,v in now_people.items()}
 homes={r['project'] for r in c.execute('SELECT DISTINCT project FROM homes')}
 dep=_Finding('deploys','saves that would have waited for a yes before reaching home computers')
 rem=_Finding('removals','saves that removed files and would have waited for a yes')
 saves=c.execute("SELECT project,revision,key,MIN(created) AS at,SUM(CASE WHEN op='delete' THEN 1 ELSE 0 END) AS gone FROM file_versions "
  "WHERE created>=? AND key<>'' AND key<>'web' GROUP BY project,revision,key ORDER BY 4 LIMIT ?",(since,PC_SCAN_MAX)).fetchall()
 for s in saves:
  pid,key=s['project'],s['key']; who=labels.get(key,key); person=_key_person(c,key) if multi else ''
  if pid in homes:
   o,n=_mode_after(now_proj,new_proj,hub_now,hub_new,pid)
   ow=_waits(c,o,pid,key) or bool(person and (now_people.get(person) or {}).get('deploys'))
   nw=_waits(c,n,pid,key) or bool(person and (new_people.get(person) or {}).get('deploys'))
   if nw and not ow: dep.hit(at=s['at'],key=who,project=names.get(pid,pid),revision=s['revision'],why=f'deploys {n}' if _waits(c,n,pid,key) else 'their deploys wait')
  if s['gone']:
   ow=bool((now_proj.get(pid) or {}).get('removals')) or bool(person and (now_people.get(person) or {}).get('removals'))
   nw=bool((new_proj.get(pid) or {}).get('removals')) or bool(person and (new_people.get(person) or {}).get('removals'))
   if nw and not ow: rem.hit(at=s['at'],key=who,project=names.get(pid,pid),revision=s['revision'],why=f"removed {s['gone']} file{'s' if s['gone']!=1 else ''}")
 out+=[dep.view(),rem.view()]
def _review_waits(c,mode,key,trusted):
 if mode=='off' or key in trusted: return False
 if mode=='all': return True
 person=_key_person(c,key)
 if not person: return False
 r=c.execute('SELECT role FROM users WHERE id=?',(person,)).fetchone()
 return not r or r[0]!='maintainer'
def _dry_content(c,new,now,rows,out,labels):
 ap=new.get('approvals'); acc=new.get('access')
 trusted=set(_rv._rv_trusted(c))
 if ap and (ap['skills'],ap['memories'])!=(now['approvals']['skills'],now['approvals']['memories']):
  f=_Finding('approvals','skill versions and hub-wide memory changes that would have waited for review')
  for r in rows:
   if r['outcome']!='ok' or not r['key'] or r['key']=='web': continue
   kind='skills' if r['op']=='skill_publish' else 'memories' if r['op'] in ('memory_save','memory_delete') and '"hub_wide": true' in (r['detail'] or '') else ''
   if kind and _review_waits(c,ap[kind],r['key'],trusted) and not _review_waits(c,now['approvals'][kind],r['key'],trusted):
    f.hit(at=r['at'],key=labels.get(r['key'],r['key_label']),op=r['op'],project=r['project'],why=f'{kind} review {ap[kind]}')
  out.append(f.view())
 if acc and acc['skill_publish']=='portal' and now['access']['skill_publish']!='portal':
  f=_Finding('access','skill versions published by agents, which only the portal could then publish')
  for r in rows:
   if r['op']=='skill_publish' and r['outcome']=='ok' and r['key'] and r['key']!='web': f.hit(at=r['at'],key=labels.get(r['key'],r['key_label']),op=r['op'],why='skill_publish portal')
  out.append(f.view())
 if acc and acc['idle_key_days'] and acc['idle_key_days']!=now['access']['idle_key_days']:
  f=_Finding('access','keys that would be paused for not being used'); t=time.time()
  for r in c.execute('SELECT id,label,last_seen,created FROM tokens'):
   if _pol._paused(dict(idle_key_days=acc['idle_key_days']),r,t) and not _pol._paused(now['access'],r,t) and not r['id'].startswith(('ps_','req:')):
    f.hit(key=r['label'],at=r['last_seen'] or r['created'],why=f"unused for more than {acc['idle_key_days']} days")
  out.append(f.view())
def _dry_signed(c,new,now,since,out,names,labels):
 pv=new.get('provenance')
 if not pv or not pv['require_signed'] or now['provenance']['require_signed']: return
 f=_Finding('provenance','saves from computers with a signing key that were not signed, which would have been refused')
 for r in c.execute("SELECT DISTINCT r.project,r.revision,r.at,r.device,r.agent_state FROM provenance_records r JOIN provenance_signers s ON s.device=r.device "
  "WHERE r.at>=? AND r.device<>'' AND r.agent_state<>'verified' AND s.created<=r.at AND (s.retired IS NULL OR s.retired>r.at) ORDER BY r.at LIMIT ?",(since,PC_SCAN_MAX)):
  f.hit(at=r['at'],key=labels.get(r['device'],r['device']),project=names.get(r['project'],r['project']),revision=r['revision'],why='agent signature '+r['agent_state'])
 out.append(f.view())
_AREA_OF=dict(memory_save='memories',scratchpad_post='scratchpad',handoff_create='handoffs',prompt_handoff_create='handoffs')
def _dry_secrets(c,new,now,rows,out,labels):
 sc=new.get('secret_checks')
 if not sc: return
 old_p=dict((x['project']['id'],x['mode']) for x in now['secret_checks']['projects'])
 if _canon([sc['settings'],sc['projects']])==_canon([now['secret_checks']['settings'],old_p]): return
 f=_Finding('secret_checks','saves and posts with a possible secret that would have been refused, not only warned')
 def mode(settings,projects,area,pid):
  m=settings.get(area,'same'); m=settings['mode'] if m=='same' else m
  return projects.get(pid) or m
 for r in rows:
  if r['op']!='secret_found' or r['outcome']!='ok' or not r['key'] or r['key']=='web': continue
  try: d=json.loads(r['detail'] or '{}')
  except ValueError: d={}
  area=d.get('area') if isinstance(d.get('area'),str) else _AREA_OF.get(d.get('during'),'saves')
  if area not in _sc.SC_AREAS: area='saves'
  if mode(sc['settings'],sc['projects'],area,r['project'])=='refuse' and mode(now['secret_checks']['settings'],old_p,area,r['project'])!='refuse':
   f.hit(at=r['at'],key=labels.get(r['key'],r['key_label']),op=d.get('during') or r['op'],project=r['project'],why=f"{d.get('count',1)} possible secret(s) in {area}")
 out.append(f.view())
def _dry_detections(c,new,now,rows,out):
 dt=new.get('detections')
 if not dt: return
 old={x.get('id') or x.get('name'):_canon(x) for x in now['detections']['custom']}
 for rule in dt['custom']:
  if not rule.get('on',True) or old.get(rule.get('id') or rule.get('name'))==_canon(rule): continue
  f=_Finding('detections',f"cases the own rule {rule.get('name')!r} would have opened"); hits={}
  for r in rows:
   if r['op'] not in rule.get('ops',[]) or not _dt._outcome_ok(rule.get('outcome','any'),r['outcome']): continue
   subj=r['key'] or r['key_label'] or 'unknown'; q=hits.setdefault(subj,[]); q.append(r['at'])
   while q and q[0]<r['at']-rule.get('minutes',60)*60: q.pop(0)
   if len(q)>=rule.get('count',1): f.hit(at=r['at'],key=r['key_label'] or subj,op=r['op'],why=f"{len(q)} in {rule.get('minutes',60)} minutes"); q.clear()
  out.append(f.view())
def _dry_retention(c,new,now,out):
 t=time.time()
 at=new.get('audit_trail')
 if at and at['keep_days']<now['audit_trail']['keep_days']:
  n=c.execute('SELECT COUNT(*) FROM audit_trail WHERE at<?',(t-at['keep_days']*86400,)).fetchone()[0]
  out.append(dict(rule='audit_trail',what=f"audit trail entries older than {at['keep_days']} days, removed at the next tidy (a legal hold keeps what it covers)",count=n,examples=[]))
 fr=new.get('flight_recorder')
 if fr and fr['keep_days']<now['flight_recorder']['keep_days']:
  n=c.execute('SELECT COUNT(*) FROM flight_records WHERE at<?',(t-fr['keep_days']*86400,)).fetchone()[0]
  out.append(dict(rule='flight_recorder',what=f"flight recorder entries older than {fr['keep_days']} days, removed at the next tidy (a legal hold keeps what it covers)",count=n,examples=[]))
def _from_now_on(plan):
 """Changes nothing recorded can show: they apply from now on."""
 shown={'guardrails','approvals','provenance','secret_checks','detections'}
 out=[]
 for s in plan.steps:
  sec=s['section']
  if sec=='access' and isinstance(s['after'],dict):
   rest=[k for k in s['after'] if k not in ('deploys','skill_publish','idle_key_days')]
   if rest: out.append(dict(section=sec,what='Access settings: '+', '.join(rest)+' apply to keys and apps added from now on'))
  elif sec=='internet': out.append(dict(section=sec,what=s['what']+': applies to board work handed out from now on'))
  elif sec in ('retention',): out.append(dict(section=sec,what=s['what']+': older records are tidied within the hour'))
  elif sec=='audit_trail' and isinstance(s['after'],dict) and set(s['after'])-{'keep_days'}: out.append(dict(section=sec,what='Audit trail reads or size: from now on'))
  elif sec=='flight_recorder' and isinstance(s['after'],dict) and set(s['after'])-{'keep_days'}: out.append(dict(section=sec,what='Flight recorder on, reads or results: from now on'))
  elif sec not in shown|{'access','audit_trail','flight_recorder'}: out.append(dict(section=sec,what=s['what']+': from now on'))
 return out
def _dry_run(c,plan,now,multi,days):
 since=time.time()-days*86400; rows=_audit_rows(c,since); labels=_labels(c); names=_names(c,'projects'); out=[]
 new=plan.new
 _dry_guardrails(c,new.get('guardrails'),now['guardrails'],rows,multi,out,labels)
 _dry_saves(c,new,now,since,multi,out,labels,names)
 _dry_content(c,new,now,rows,out,labels)
 _dry_signed(c,new,now,since,out,names,labels)
 _dry_secrets(c,new,now,rows,out,labels)
 _dry_detections(c,new,now,rows,out)
 _dry_retention(c,new,now,out)
 for f in out:
  for e in f['examples']:
   if e.get('project') in names: e['project']=names[e['project']]
 reads=_dt._reads_on(c)
 cover=f"{len(rows)} audit entries and the saves of the last {days} day{'s' if days!=1 else ''}"+(' (the audit trail does not record reads now, so rate limits count changes only)' if reads is False else '')+('; only the first entries were read' if len(rows)>=PC_SCAN_MAX else '')
 return dict(days=days,since=since,coverage=cover,findings=out,would_hold=sum(f['count'] for f in out),from_now_on=_from_now_on(plan))

# ---- the operations ------------------------------------------------------------------------------------------------------------------------------
def _steps_view(plan): return [{k:v for k,v in s.items() if k!='run'} for s in plan.steps]
def _role_refusals(plan,actor):
 """The sections this admin may not load: owners (and the hub's own account) may load all, other roles those whose operations they have."""
 role=(actor or {}).get('role') or ''
 if not actor or role=='owner': return []
 from hubstore.admins import admin_may
 return sorted({s['section'] for s in plan.steps if not all(admin_may(role,op) for op in PC_OPS[s['section']])})
def policy_check(text: str='',project_id: str='',path: str='',revision: int | None=None,days: int=PC_DAYS_DEFAULT,_actor=None):
 """Admin (portal): read a policy file without loading it. Give it as text, or as project_id and path (and revision) of a file kept in a hub
 project. Returns sha256 (of its rules), sections, changes (each setting it would change: section, what, before, after), warnings (projects
 or people this hub does not have, multi-user rules on a one-person hub), refused_sections (sections your admin role may not load), and
 dry_run: what the new or changed rules would have held, refused or paused over the last `days` days (1 to 90; findings with a count and a few
 examples each), its coverage, and from_now_on for the changes nothing recorded can show. A file that is not valid is refused with why."""
 days=_int_in('the dry run','days',days,*PC_DAYS)
 text,source=_source(text,project_id,path,revision); doc,rules=_parse(text)
 with connect() as c:
  plan,now,multi=_plan(c,rules,_actor)
  dry=_dry_run(c,plan,now,multi,days)
  cur=_sha(now)
 notes=[]
 if doc.get('hub_mode') and doc['hub_mode']!=('multi' if multi else 'single'): notes.append(f"The file was exported from a {doc['hub_mode']}-user hub; this hub is {'multi' if multi else 'single'}-user.")
 return dict(source=source,sha256=_sha(rules),current_sha256=cur,sections=sorted(rules),changes=_steps_view(plan),warnings=plan.warnings+[dict(section='',text=n) for n in notes],
  refused_sections=_role_refusals(plan,_actor),dry_run=dry,unchanged=not plan.steps)
def _snapshot(c):
 meta={k:(r[0] if r else None) for k in PC_META_KEYS for r in [c.execute('SELECT value FROM meta WHERE key=?',(k,)).fetchone()]}
 tables={t:[dict(r) for r in c.execute(f'SELECT * FROM {t}').fetchall()] for t in PC_TABLES}
 return meta,tables
def _restore(snap):
 meta,tables=snap
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  for k,v in meta.items():
   c.execute('DELETE FROM meta WHERE key=?',(k,))
   if v is not None: c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(k,v))
  for t,rows in tables.items():
   c.execute(f'DELETE FROM {t}')
   for r in rows: c.execute(f"INSERT INTO {t}({','.join(r)}) VALUES({','.join('?'*len(r))})",tuple(r.values()))
 try: _gr.forget_counts()
 except Exception: pass
def _by(actor):
 from hubstore.admins import admin_name
 return admin_name(actor)
def policy_apply(text: str='',project_id: str='',path: str='',revision: int | None=None,expect_sha256: str='',note: str='',_actor=None):
 """Admin (portal), fresh sign-in: load a policy file (as text, or project_id, path and revision of a file kept in a hub project). Every
 section is checked first; then each changed setting is set through its own operation. If one fails, every rule the load touched is put back
 and nothing changes. expect_sha256: the sha256 policy_check showed, so the file loaded is the one you checked (refused when it differs).
 Owners load any section; a security admin only the sections whose operations their role has (access, approvals, guardrails, secret_checks,
 detections). Kept as a new version with the file, who loaded it and what changed; returns {version, changed (the sections, as text),
 sections, changes, warnings}."""
 if not isinstance(note,str) or len(note)>PC_NOTE_MAX: raise ValueError(f'note is text of at most {PC_NOTE_MAX} characters')
 text,source=_source(text,project_id,path,revision); doc,rules=_parse(text); sha=_sha(rules)
 if expect_sha256 and expect_sha256!=sha: raise ValueError('This is not the file you checked (its SHA-256 differs): check it again before loading')
 with connect() as c:
  plan,now,multi=_plan(c,rules,_actor)
  refused=_role_refusals(plan,_actor)
  if refused: raise _pol.Forbidden('Your admin role may not load these sections: '+', '.join(refused)+' (an owner can)')
  snap=_snapshot(c) if plan.steps else None
 done=[]
 for s in plan.steps:
  try: s['run'](); done.append(s)
  except Exception as e:
   _restore(snap)
   raise ValueError(f"Nothing was loaded: {s['what']} failed ({e}); every rule is back as it was") from None
 changed=sorted({s['section'] for s in done})
 steps=_steps_view(plan)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  v=(c.execute('SELECT MAX(version) FROM policy_versions').fetchone()[0] or 0)+1
  after=_sha(_rules(c))
  c.execute('INSERT INTO policy_versions(version,at,loaded_by,sha256,text,note,source,changes,after_sha256) VALUES(?,?,?,?,?,?,?,?,?)',
   (v,time.time(),_by(_actor),sha,text,' '.join(note.split()),source,json.dumps(steps,default=str),after))
  c.execute('DELETE FROM policy_versions WHERE version<=?',(v-PC_VERSIONS_KEPT,))
 return dict(version=v,changed=', '.join(changed) or 'nothing',sections=changed,changes=steps,warnings=plan.warnings,sha256=sha,after_sha256=after)
def policy_versions(limit: int=50):
 """Admin (portal): the policy files loaded on this hub, newest first: version, when, by whom, its SHA-256, the note, where it came from and
 how many settings it changed; after_sha256 is the hub's rules right after that load, and current_sha256 the rules now, so the two match while
 nothing has changed since (the file itself: policy_version_get)."""
 limit=_int_in('limit','limit',limit,1,PC_VERSIONS_KEPT)
 with connect() as c:
  rows=c.execute('SELECT version,at,loaded_by,sha256,note,source,changes,after_sha256 FROM policy_versions ORDER BY version DESC LIMIT ?',(limit,)).fetchall()
  cur=_sha(_rules(c))
 out=[]
 for r in rows:
  try: ch=json.loads(r['changes'])
  except ValueError: ch=[]
  out.append(dict(version=r['version'],at=r['at'],by=r['loaded_by'],sha256=r['sha256'],after_sha256=r['after_sha256'],note=r['note'],source=r['source'],changes=len(ch),sections=sorted({x.get('section','') for x in ch})))
 return dict(versions=out,current_sha256=cur)
def policy_version_get(version: int):
 """Admin (portal): one loaded policy version: its file (text), what it changed, who loaded it and when."""
 version=_int_in('version','version',version,1,10**9)
 with connect() as c: r=c.execute('SELECT * FROM policy_versions WHERE version=?',(version,)).fetchone()
 if not r: raise ValueError('No such policy version')
 return dict(version=r['version'],at=r['at'],by=r['loaded_by'],sha256=r['sha256'],note=r['note'],source=r['source'],text=r['text'],changes=json.loads(r['changes'] or '[]'))
