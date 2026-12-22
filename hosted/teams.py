"""Teams: making, changing, pausing, closing and deleting them (docs/hosted-hub.md, Teams).

Each team gets its own id (tm_ and 12 hex characters), its own folder, port and hub (provision.py). Its slug is the name in its address,
such as acme in acme.hub.example.com. Nothing here reads or changes any team's work: that lives only in the team's own hub."""
import re, secrets, time
from hosted import billing, config, plans, provision, registry

SLUG=re.compile(r'^[a-z][a-z0-9-]{2,30}[a-z0-9]$')
RESERVED={'www','api','app','admin','hub','mail','smtp','imap','pop','ftp','ns1','ns2','status','help','support','docs','blog','signup','sign-up',
          'login','signin','sign-in','auth','sso','oauth','billing','pay','operator','root','static','assets','cdn','test','demo','staging','dev',
          'internal','localhost','security','abuse','postmaster','hostmaster','webmaster','team','teams','account','accounts','www1','portal'}
STATES=('ready','running','suspended','closed')

def check_slug(slug):
 s=str(slug or '').strip().lower()
 if not SLUG.match(s) or '--' in s: raise ValueError('A team address is 4 to 32 lowercase letters, numbers and single dashes, starting with a letter')
 if s in RESERVED: raise ValueError(f'{s} is kept for the service: pick another')
 return s
def check_name(name):
 n=' '.join(str(name or '').split())
 if not 2<=len(n)<=60: raise ValueError('A team name is 2 to 60 characters')
 return n
def check_email(email):
 e=str(email or '').strip().lower()
 if len(e)>254 or not re.fullmatch(r'[^@\s<>"\',;]+@[a-z0-9.-]+\.[a-z]{2,}',e): raise ValueError('That is not an email address')
 return e
def max_teams(c):
 n=registry.setting(c,'max_teams',100)
 return None if n is None else int(n)
def _free_port(c):
 a,b=config.ports(); used={r[0] for r in c.execute('SELECT port FROM teams WHERE port IS NOT NULL')}
 for p in range(a,b+1):
  if p not in used: return p
 raise RuntimeError('No free port left in AI_HOSTED_PORTS')
def slug_taken(c,slug):
 return bool(c.execute('SELECT 1 FROM teams WHERE slug=?',(slug,)).fetchone())
def public(row,usage=None):
 """A team as the operator sees it: never its web token or setup code."""
 t=dict(row); t.pop('folder',None)
 if usage: t['usage']={k:usage[k] for k in ('at','storage_bytes','projects','people','keys','error')}
 return t
def get(c,ref):
 r=c.execute('SELECT * FROM teams WHERE id=? OR slug=?',(ref,ref)).fetchone()
 if not r: raise LookupError(f'No team {ref!r}')
 return dict(r)
def listing(c):
 out=[]
 for r in c.execute('SELECT * FROM teams WHERE state!=? ORDER BY created',('purged',)).fetchall():
  u=c.execute('SELECT * FROM team_usage WHERE team=?',(r['id'],)).fetchone()
  t=public(r,dict(u) if u else None); t['limits']=plans.team_limits(c,dict(r)); out.append(t)
 return out

def create(c,name,slug,owner_email,actor,plan=None,start=True):
 """Make a team: its row, folder, keys and (test) billing; start its hub if the provisioner can. Returns (team, setup code).
 The setup code is shown once: whoever makes the team passes it to the owner, who uses it on the team hub's first-run page."""
 name=check_name(name); slug=check_slug(slug); email=check_email(owner_email); plan=plan or plans.FIRST; p=plans.get(c,plan)
 if slug_taken(c,slug): raise ValueError(f'{slug} is taken')
 cap=max_teams(c); n=c.execute('SELECT COUNT(*) FROM teams WHERE state!=?',('purged',)).fetchone()[0]
 if cap is not None and n>=cap: raise RuntimeError(f'The service is full ({cap} teams): the operator can raise the limit')
 tid='tm_'+secrets.token_hex(6); port=_free_port(c); now=time.time()
 team=dict(id=tid,slug=slug,name=name,owner_email=email,plan=plan,state='ready',state_note='',created=now,updated=now,port=port,
           origin=config.team_origin(slug,port),folder=str(provision.folder(tid)),billing_customer='',billing_subscription='')
 c.execute('INSERT INTO teams VALUES(:id,:slug,:name,:owner_email,:plan,:state,:state_note,:created,:updated,:port,:origin,:folder,'
           ':billing_customer,:billing_subscription)',team)
 code=provision.prepare(team)
 bp=billing.provider()
 team['billing_customer']=bp.create_customer(c,team) or ''
 team['billing_subscription']=bp.start_subscription(c,team,plan,p) or ''
 c.execute('UPDATE teams SET billing_customer=?,billing_subscription=? WHERE id=?',(team['billing_customer'],team['billing_subscription'],tid))
 from hosted import usage
 usage.refresh(c,team,record=False)
 if start: _start(c,team)
 registry.audit(c,actor,'team_created',tid,dict(slug=slug,plan=plan,owner=email))
 return get(c,tid),code
def _start(c,team):
 state,note=provision.start(team)
 c.execute('UPDATE teams SET state=?,state_note=?,updated=? WHERE id=?',(state,note[:300],time.time(),team['id']))
 team.update(state=state,state_note=note)
 return note
def start(c,ref,actor):
 t=get(c,ref)
 if t['state'] in ('suspended','closed'): raise ValueError(f"The team is {t['state']}: resume it first" if t['state']=='suspended' else 'The team is closed')
 note=_start(c,t); registry.audit(c,actor,'team_started',t['id']); return note
def change_plan(c,ref,plan,actor):
 t=get(c,ref); p=plans.get(c,plan)
 if t['state']=='closed': raise ValueError('The team is closed')
 c.execute('UPDATE teams SET plan=?,updated=? WHERE id=?',(plan,time.time(),t['id'])); t['plan']=plan
 billing.provider().change_plan(c,t,plan,p)
 from hosted import usage
 usage.refresh(c,t,record=False)
 registry.audit(c,actor,'team_plan',t['id'],{'plan':plan}); return get(c,t['id'])
def set_limits(c,ref,limits,actor):
 t=get(c,ref); plans.set_overrides(c,t['id'],limits,actor)
 from hosted import usage
 usage.refresh(c,t,record=False); return plans.team_limits(c,t)
def suspend(c,ref,reason,actor):
 """Pause a team: its hub stays up but refuses saves and sign-ins with the reason (hubstore/hosted_limits.py). Its data is kept."""
 t=get(c,ref)
 if t['state']=='closed': raise ValueError('The team is closed')
 note=(' '.join(str(reason or '').split()) or 'Suspended by the operator')[:200]
 c.execute('UPDATE teams SET state=?,state_note=?,updated=? WHERE id=?',('suspended',note,time.time(),t['id'])); t.update(state='suspended',state_note=note)
 from hosted import usage
 usage.refresh(c,t,record=False); registry.audit(c,actor,'team_suspended',t['id'],{'reason':note}); return get(c,t['id'])
def resume(c,ref,actor):
 t=get(c,ref)
 if t['state']!='suspended': raise ValueError('Only a suspended team can be resumed')
 state='running' if provision.running(t) else 'ready'
 c.execute('UPDATE teams SET state=?,state_note=?,updated=? WHERE id=?',(state,'',time.time(),t['id'])); t.update(state=state,state_note='')
 from hosted import usage
 usage.refresh(c,t,record=False); registry.audit(c,actor,'team_resumed',t['id']); return get(c,t['id'])
def close(c,ref,actor):
 """Close a team: cancel its (test) subscription, stop its hub and lock it. Its folder stays until purge, so it can still be exported."""
 t=get(c,ref)
 if t['state']=='closed': return t
 billing.provider().cancel(c,t)
 note=provision.stop(t)
 c.execute('UPDATE teams SET state=?,state_note=?,updated=? WHERE id=?',('closed','Closed by the operator',time.time(),t['id'])); t.update(state='closed')
 from hosted import usage
 usage.write_limits(t,plans.team_limits(c,t),{'storage_bytes':0})
 registry.audit(c,actor,'team_closed',t['id'],{'stop':note}); return get(c,t['id'])
def purge(c,ref,typed_slug,actor):
 """Delete a closed team's whole folder for good. The operator types the team's slug to confirm."""
 t=get(c,ref)
 if t['state']!='closed': raise ValueError('Close the team first')
 if str(typed_slug or '').strip().lower()!=t['slug']: raise ValueError('Type the team address exactly to delete it for good')
 provision.purge(t)
 c.execute('UPDATE teams SET state=?,state_note=?,port=NULL,updated=? WHERE id=?',('purged','Deleted',time.time(),t['id']))
 c.execute('DELETE FROM team_usage WHERE team=?',(t['id'],)); c.execute('DELETE FROM team_limits WHERE team=?',(t['id'],))
 registry.audit(c,actor,'team_purged',t['id'],{'slug':t['slug']})
 return True
