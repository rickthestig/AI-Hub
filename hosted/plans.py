"""Plans and the limits each gives a team (docs/hosted-hub.md, Plans and limits).

A team's limits are its plan's, with any of the operator's per-team overrides on top (teams.limits). A limit of None means no limit.
- max_projects, max_people: what the team's hub lets it create (hubstore/hosted_limits.py checks them when a project or person is added)
- max_storage_mb: the team's whole folder on disk (database, stored files, backups); over it, its hub refuses saves that add content
- max_keys: computer and app keys; over it, the team's hub refuses new keys
The prices are for the test billing provider only (billing.py): nothing is ever charged by this build."""
import copy
from hosted import registry

LIMIT_KEYS=('max_projects','max_people','max_storage_mb','max_keys')
DEFAULT={
 'trial':dict(name='Trial',price_cents=0,currency='usd',interval='month',trial_days=30,
              limits=dict(max_projects=3,max_people=3,max_storage_mb=500,max_keys=6)),
 'team':dict(name='Team',price_cents=2000,currency='usd',interval='month',trial_days=0,
             limits=dict(max_projects=25,max_people=25,max_storage_mb=10240,max_keys=60)),
 'business':dict(name='Business',price_cents=10000,currency='usd',interval='month',trial_days=0,
                 limits=dict(max_projects=200,max_people=200,max_storage_mb=102400,max_keys=500)),
}
FIRST='trial'   # the plan a team signs up on unless its invite names another

def _clean_limits(limits):
 out={}
 for k,v in (limits or {}).items():
  if k not in LIMIT_KEYS: raise ValueError(f'Unknown limit {k!r}: use '+', '.join(LIMIT_KEYS))
  if v is None or v=='': out[k]=None; continue
  try: n=int(v)
  except (TypeError,ValueError): raise ValueError(f'{k} must be a whole number, or empty for no limit') from None
  if n<0 or n>10**9: raise ValueError(f'{k} must be between 0 and 1000000000')
  out[k]=n
 return out
def all_plans(c):
 return copy.deepcopy(registry.setting(c,'plans') or DEFAULT)
def get(c,plan_id):
 plans=all_plans(c)
 if plan_id not in plans: raise ValueError(f'No plan {plan_id!r}: '+', '.join(plans))
 return plans[plan_id]
def set_plan(c,plan_id,name,price_cents,limits,actor,currency='usd',interval='month',trial_days=0):
 """Add or change a plan. Changing a plan's limits reaches its teams at the next usage reading (usage.refresh_all)."""
 if not isinstance(plan_id,str) or not plan_id.isidentifier() or len(plan_id)>32: raise ValueError('A plan id is a short word, such as team')
 if interval not in ('month','year'): raise ValueError('interval must be month or year')
 plans=all_plans(c)
 plans[plan_id]=dict(name=str(name)[:60] or plan_id,price_cents=max(0,int(price_cents)),currency=str(currency)[:3].lower() or 'usd',
                     interval=interval,trial_days=max(0,int(trial_days)),limits={k:None for k in LIMIT_KEYS}|_clean_limits(limits))
 registry.setting_set(c,'plans',plans); registry.audit(c,actor,'plan_set',plan_id,plans[plan_id])
 return plans[plan_id]
def team_limits(c,team):
 """A team's limits now: its plan's, with the operator's overrides for this team on top."""
 base=dict(get(c,team['plan'])['limits'])
 r=c.execute('SELECT limits FROM team_limits WHERE team=?',(team['id'],)).fetchone()
 if r:
  import json
  base.update(json.loads(r[0]))
 return {k:base.get(k) for k in LIMIT_KEYS}
def set_overrides(c,team_id,limits,actor):
 """The operator's limits for one team, over its plan's (an empty dict takes them all away)."""
 import json, time
 clean=_clean_limits(limits)
 if clean: c.execute('INSERT INTO team_limits VALUES(?,?,?) ON CONFLICT(team) DO UPDATE SET limits=excluded.limits,updated=excluded.updated',(team_id,json.dumps(clean),time.time()))
 else: c.execute('DELETE FROM team_limits WHERE team=?',(team_id,))
 registry.audit(c,actor,'limits_set',team_id,clean)
 return clean
