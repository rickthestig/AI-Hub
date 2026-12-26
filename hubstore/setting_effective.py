"""Why a setting has the value it has (hub 1.208.0; UX-21 in docs/orchestration-roadmap.md). For a project's spending caps, internet access
and automation, setting_effective answers with the value that holds now, computed by the same code the hub runs work with
(route_rules.effective, environments.project_egress, automation_control.control_dry_run), every setting that contributes and which one
wins, who may change it and where, the work it affects, what a reset would leave, and a version that changes whenever any contributing
setting changes, so a page can refuse to save over a change it has not seen. A read: it changes nothing."""
import hashlib, json
from hubstore.db import connect
from hubstore.lookups import project

SE_SETTINGS=('budget','network','automation')

def _version(*parts): return hashlib.sha256(json.dumps(parts,sort_keys=True,default=str).encode()).hexdigest()[:16]
def _row(c,q,a):
 r=c.execute(q,a).fetchone()
 return dict(r) if r else None

def setting_effective(project_id: str,setting: str):
 """Admin (portal): one project setting explained. setting: budget (spending and usage caps), network (the internet allow list of its
 Docker workers) or automation (what may hand out, merge and deploy by itself now). Returns value (what holds now), sources (each
 contributing setting, its value, and wins true for the ones that decide), conflicts, who_changes (who may change it and where),
 affected (work it decides for), reset (what holds after the project's own setting is reset), version (changes when any source changes)."""
 if setting not in SE_SETTINGS: raise ValueError('setting is budget, network or automation')
 from hubstore import route_rules as rr
 with connect() as c:
  project(c,project_id)
  if setting=='budget':
   hub,proj=rr._read(c,'hub'),rr._read(c,'project:'+project_id)
   rules,conflicts=rr.effective(hub,proj)
   reset,_=rr.effective(hub,rr._blank())
   caps=rules.get('caps') or {}
   sources=[]
   for k in rr.CAPS:
    h,p=(hub['caps'].get(k) or 0),(proj['caps'].get(k) or 0)
    if not (h or p): continue
    sources.append(dict(name=rr.CAP_TEXT.get(k,k),hub=h or None,project=p or None,holds=caps.get(k) or None,
                        wins='hub' if h and (not p or h<=p) else 'project'))
   ac=_row(c,'SELECT policy FROM ac_policies WHERE project=?',(project_id,))
   pol=json.loads(ac['policy']) if ac else None
   out=dict(setting=setting,value=dict((rr.CAP_TEXT.get(k,k),v) for k,v in caps.items()) or 'No cap: nothing limits this project\'s spending or usage',
            sources=sources,conflicts=conflicts,
            who_changes='Hub owners: Settings, Tasks and board, Routing rules (hub-wide), or the project\'s routing rules. A project can only make a cap lower than the hub\'s.',
            reset=dict((rr.CAP_TEXT.get(k,k),v) for k,v in (reset.get('caps') or {}).items()) or 'No cap',
            version=_version(hub,proj,pol))
  elif setting=='network':
   from hubstore.environments import project_egress
   e=project_egress(c,project_id)
   sources=[dict(name='Internet for Docker workers',value='on' if e['enabled'] else 'off (only the model gateway)',wins=True)]
   for ch in e['choices']:
    if ch['id'] in e['presets']: sources.append(dict(name='Preset: '+ch['label'],value=', '.join(ch['hosts']),wins=e['enabled']))
   if e['hosts']: sources.append(dict(name='Sites you added',value=', '.join(e['hosts']),wins=e['enabled']))
   out=dict(setting=setting,value=('HTTPS to '+', '.join(e['allow'])) if e['enabled'] else 'Offline apart from the model gateway',sources=sources,conflicts=[],
            who_changes='Hub owners: the project\'s Settings, Workers and environment, Internet access. Where an agent runs is a separate setting (Board routing).',
            reset='Offline apart from the model gateway (internet off)',version=_version(e['enabled'],e['presets'],e['hosts']))
  affected=[dict(id=r['id'],title=r['title'],status=r['status']) for r in c.execute(
   "SELECT id,title,status FROM board_tasks WHERE project=? AND kind='task' AND status IN ('todo','underway','review') ORDER BY created LIMIT 20",(project_id,))]
 if setting=='network':
  out['affected']=[dict(a,how='gets the new list when it is handed out' if a['status']=='todo' else 'keeps the list it started with until it is restarted') for a in affected]
  return out
 from hubstore.automation_control import control_dry_run, _default
 now=control_dry_run(project_id)
 if setting=='budget':
  out['affected']=[dict(id=t['id'],title=t['title'],how=t['would']) for t in now['ready_tasks']]
  return out
 after=control_dry_run(project_id,policy=_default())
 with connect() as c:
  ac=_row(c,'SELECT policy,state FROM ac_policies WHERE project=?',(project_id,))
  try:
   from hubstore.guardrails import _stop
   stop=bool(_stop(c))
  except Exception: stop=False
 sources=[dict(name='Hub-wide stop switch',value='on' if stop else 'off',wins=stop),
          dict(name='This project paused',value='yes' if ac and ac['state']=='paused' else 'no',wins=bool(ac and ac['state']=='paused')),
          dict(name='Automation policy',value=now['summary'],wins=not stop and not (ac and ac['state']=='paused'))]
 if now['window']['set']: sources.append(dict(name='Window',value=('open now' if now['window']['inside'] else 'closed now')+(', '+now['window']['next_change'] if now['window']['next_change'] else ''),wins=not now['window']['inside']))
 for s in now['spending']: sources.append(dict(name='Spending cap '+s['cap'],value=f"{s['spent']:.2f} of {s['limit']:.2f} USD",wins=s['over']))
 for s in now['stops_met']: sources.append(dict(name='Stop condition',value=str(s),wins=True))
 return dict(setting=setting,value=[dict(action=a['words'],allowed=a['allowed'],why=a['why']) for a in now['actions']],sources=sources,conflicts=[],
             who_changes='Hub owners: the project\'s Tools, Runs by itself (or the Work Log). The stop switch is in Settings, Security.',
             affected=[dict(id=t['id'],title=t['title'],how=t['would']) for t in now['ready_tasks']],
             reset=[dict(action=a['words'],allowed=a['allowed'],why=a['why']) for a in after['actions']],
             version=_version(ac,stop))
