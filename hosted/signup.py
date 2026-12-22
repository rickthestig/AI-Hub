"""Sign-up (docs/hosted-hub.md, Sign-up). Closed unless the operator opens it.

Modes, kept in the control plane's settings: closed (the default: only the operator makes teams), invite (an invite code is needed) and open.
A sign-up asks for an email address, a team name and an address (slug). It sends a check link to that address (into the outbox: this build
sends no mail itself) that works once, within a day. With approval on (the default) a checked sign-up waits for the operator; with it off,
the team is made when the link is used. Each step is rate limited by visitor address and by email address."""
import secrets, time
from hosted import mailer, registry, teams

MODES=('closed','invite','open')
LINK_HOURS=24
LIMITS={'ip':(10,3600),'email':(3,3600),'verify':(30,3600)}   # bucket kind: (tries, seconds)

def mode(c): return registry.setting(c,'signup_mode','closed')
def needs_approval(c): return bool(registry.setting(c,'signup_approval',True))
def set_mode(c,new_mode,actor,approval=None):
 if new_mode not in MODES: raise ValueError('Sign-up mode is closed, invite or open')
 registry.setting_set(c,'signup_mode',new_mode)
 if approval is not None: registry.setting_set(c,'signup_approval',bool(approval))
 registry.audit(c,actor,'signup_mode',new_mode,{'approval':needs_approval(c)})
 return dict(mode=new_mode,approval=needs_approval(c))

def limited(c,kind,key):
 """Count one try against a bucket; True when it is over its limit (the try is still counted)."""
 n,window=LIMITS[kind]; bucket=f'{kind}:{registry.sha(key)[:24]}'; now=time.time()
 c.execute('DELETE FROM attempts WHERE at<?',(now-86400,))
 used=c.execute('SELECT COUNT(*) FROM attempts WHERE bucket=? AND at>?',(bucket,now-window)).fetchone()[0]
 c.execute('INSERT INTO attempts VALUES(?,?)',(bucket,now))
 return used>=n

def make_invite(c,actor,note='',plan='',uses=1,days=14):
 """An invite code (shown once; only its hash is kept)."""
 if plan:
  from hosted import plans
  plans.get(c,plan)
 code='inv-'+secrets.token_urlsafe(12)
 c.execute('INSERT INTO invites VALUES(?,?,?,?,?,?)',(registry.sha(code),str(note)[:120],plan,time.time(),time.time()+max(1,int(days))*86400,max(1,min(int(uses),1000))))
 registry.audit(c,actor,'invite_made',registry.sha(code)[:12],{'note':str(note)[:120],'plan':plan,'uses':uses})
 return code
def _invite(c,code):
 r=c.execute('SELECT * FROM invites WHERE code_hash=?',(registry.sha(str(code or '').strip()),)).fetchone()
 if not r or r['uses_left']<1 or (r['expires'] and r['expires']<time.time()): return None
 return r

def start(c,email,team_name,slug,ip,invite=''):
 """Someone fills in the form. Returns a message for the page; never says whether an email address already has a team."""
 m=mode(c)
 if m=='closed': raise PermissionError('Sign-up is closed')
 if limited(c,'ip',ip or '-'): raise PermissionError('Too many tries from here: try again later')
 email=teams.check_email(email); name=teams.check_name(team_name); slug=teams.check_slug(slug)
 if limited(c,'email',email): raise PermissionError('Too many tries for this email address: try again later')
 inv=''
 if m=='invite':
  r=_invite(c,invite)
  if not r: raise PermissionError('That invite code is not valid')
  inv=r['code_hash']
 if teams.slug_taken(c,slug) or c.execute("SELECT 1 FROM signups WHERE slug=? AND ((used IS NULL AND expires>?) OR team='waiting')",(slug,time.time())).fetchone():
  raise ValueError(f'{slug} is taken')
 token=secrets.token_urlsafe(24); sid='su_'+secrets.token_hex(6); now=time.time()
 c.execute('INSERT INTO signups VALUES(?,?,?,?,?,?,?,?,?,?,?)',(sid,email,name,slug,registry.sha(token),str(ip or '')[:64],now,now+LINK_HOURS*3600,None,inv,''))
 from hosted import config
 link=f'{config.origin()}/signup/check?t={token}'
 mailer.send(c,email,f'Check your address to make {name}',
             f'Someone asked to make the team "{name}" with this address.\n\nTo carry on, open this link within {LINK_HOURS} hours:\n{link}\n\n'
             'If it was not you, ignore this mail and nothing is made.','signup_check')
 registry.audit(c,'signup','signup_started',sid,{'slug':slug})
 return 'Check your mail: we sent a link to carry on.'

def _pending(c,token):
 r=c.execute('SELECT * FROM signups WHERE token_hash=?',(registry.sha(str(token or '')),)).fetchone()
 if not r or r['used'] or r['expires']<time.time(): return None
 return r
def peek(c,token):
 """For the check page: the sign-up a link is for, without using it (a mail scanner may open links)."""
 r=_pending(c,token)
 return dict(team_name=r['team_name'],slug=r['slug'],email=r['email']) if r else None
def confirm(c,token,ip):
 """The person pressed the button on the check page. Returns (state, setup code or ''): state is waiting or made."""
 if limited(c,'verify',ip or '-'): raise PermissionError('Too many tries from here: try again later')
 r=_pending(c,token)
 if not r: raise ValueError('This link has been used or has run out')
 c.execute('UPDATE signups SET used=? WHERE id=?',(time.time(),r['id']))
 if r['invite']:
  c.execute('UPDATE invites SET uses_left=uses_left-1 WHERE code_hash=? AND uses_left>0',(r['invite'],))
 if needs_approval(c):
  c.execute('UPDATE signups SET team=? WHERE id=?',('waiting',r['id']))
  registry.audit(c,'signup','signup_checked',r['id'],{'slug':r['slug']})
  return 'waiting',''
 team,code=_make(c,r,'signup')
 return 'made',code
def _make(c,r,actor):
 plan=''
 if r['invite']:
  i=c.execute('SELECT plan FROM invites WHERE code_hash=?',(r['invite'],)).fetchone()
  plan=i['plan'] if i else ''
 team,code=teams.create(c,r['team_name'],r['slug'],r['email'],actor,plan=plan or None)
 c.execute('UPDATE signups SET team=? WHERE id=?',(team['id'],r['id']))
 mailer.send(c,r['email'],f"{team['name']} is ready",
             f"Your team hub is at {team['origin']}\n\nOpen it and enter this setup code on its first page to make your owner account:\n{code}\n\n"
             'The code works once. Keep this mail private.','team_ready')
 return team,code
def waiting(c):
 return [dict(id=r['id'],email=r['email'],team_name=r['team_name'],slug=r['slug'],created=r['created'],invite=bool(r['invite']))
         for r in c.execute("SELECT * FROM signups WHERE team='waiting' ORDER BY created")]
def approve(c,sid,actor):
 r=c.execute("SELECT * FROM signups WHERE id=? AND team='waiting'",(sid,)).fetchone()
 if not r: raise LookupError('No sign-up waiting with that id')
 team,_code=_make(c,r,actor)
 registry.audit(c,actor,'signup_approved',sid,{'team':team['id']})
 return team
def decline(c,sid,actor):
 r=c.execute("SELECT * FROM signups WHERE id=? AND team='waiting'",(sid,)).fetchone()
 if not r: raise LookupError('No sign-up waiting with that id')
 c.execute("UPDATE signups SET team='declined' WHERE id=?",(sid,))
 registry.audit(c,actor,'signup_declined',sid,{'slug':r['slug']})
 return True
