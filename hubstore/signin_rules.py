"""Sign-in rules (docs/signin-rules.md): what an owner may tighten about signing in to the portal, for a hub that has to meet
a security baseline (NIST SP 800-53 AC-2(3), AC-8, AC-10, AC-11, AC-12, IA-2, IA-5(1)) or whose owner simply wants it stricter. Settings, Security,
Sign-in rules. Every rule is off, or as it always was, until an owner changes it, and none of them concerns a computer's key or a connected app
(but for the keys of a person who is turned off): agents and computers go on as before.

- Use notice: a title and a text shown before anyone signs in (the portal, an app that asks to connect, the break-glass page), and, when the
  owner wants it, accepted with a button first.
- Session times: how long a browser stays signed in, idle and in all, for the hub's own account and for people. They only get shorter than
  the hub's own (SR_MOST), never longer. idle_by_use counts only what the person does in the page as use: without it an open tab, which asks
  the hub for news by itself, keeps the session alive. The page says how long ago that was (static/js/idle-use.js, X-AI-Idle).
- Sessions at once: how many browsers one account may have signed in; a new sign-in ends the oldest. The break-glass session never counts.
- Passkeys only: the hub account's password with an authenticator code no longer signs in. It can be turned on only once a passkey has signed
  in here, and it holds only while such a passkey is registered (login_creds.methods), so it can never leave a hub with no way in.
- New passwords: always refused when they are little more than well-known words, a pattern or the hub's own name. breach_check 'online' also
  asks the Have I Been Pwned range service, which gets the first five characters of the password's SHA-1 and nothing else (off by default,
  since it talks to an outside service). Only when a password is set: it never turns away a sign-in.
- Unused people: on a multi-user hub, someone who has not signed in and whose keys nobody used for person_idle_days days is turned off, as an
  owner would by hand; an owner turns them on again and they get the same time anew. Never the last owner who can sign in.

One JSON value in meta ('signin_rules') and one small table (person_kept). New table only, so a rollback is safe."""
import hashlib, json, re, threading, time, urllib.error, urllib.parse, urllib.request
from hubstore.db import cache_token, connect
from hubstore.teamwork import hub_mode

SR_DEFAULTS=dict(notice_on=False,notice_title='Notice',notice_text='',notice_accept=False,owner_idle=120,owner_total=720,team_idle=120,team_total=480,
 idle_by_use=False,owner_sessions=0,team_sessions=0,passkeys_only=False,breach_check='off',person_idle_days=0)
SR_MOST=dict(owner_idle=120,owner_total=720,team_idle=120,team_total=480)   # minutes: the hub's own limits (portal_login.IDLE and ABSOLUTE, sso.SSO_IDLE and SSO_ABSOLUTE)
SR_LEAST=dict(owner_idle=5,owner_total=30,team_idle=5,team_total=30)
SR_ACCOUNT=('owner_idle','owner_total','owner_sessions','passkeys_only')   # about the hub's own account, so only that account changes them, as with its passkeys
SR_TEAM=('team_idle','team_total','team_sessions','person_idle_days')
SR_SESSIONS_MAX=50; SR_DAYS=(7,730); SR_TITLE_MAX=80; SR_TEXT_MAX=4000
SR_BREACH=('off','online'); SR_BREACH_URL='https://api.pwnedpasswords.com/range/'
_SR_TTL=5.0; _SR_LOCK=threading.Lock(); _SR_CACHE=[None]   # (monotonic time, database token, the rules)
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS person_kept(user TEXT PRIMARY KEY,at REAL NOT NULL)')   # when an owner turned someone on again: their unused time counts from then

def _sr_read(c):
 r=c.execute("SELECT value FROM meta WHERE key='signin_rules'").fetchone(); out=dict(SR_DEFAULTS)
 try: saved=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): saved={}
 if isinstance(saved,dict): out.update({k:v for k,v in saved.items() if k in out and type(v) is type(out[k])})
 for k,most in SR_MOST.items(): out[k]=min(max(out[k],SR_LEAST[k]),most)
 return out
def signin_rules():
 """The rules in force, from a cache a few seconds old at most (every portal request asks)."""
 tok=cache_token()[0]; now=time.monotonic(); hit=_SR_CACHE[0]
 if hit and hit[1]==tok and now-hit[0]<_SR_TTL: return hit[2]
 with connect() as c: out=_sr_read(c)
 with _SR_LOCK: _SR_CACHE[0]=(now,tok,out)
 return out
def signin_rules_warm():
 """Whether signin_rules() answers from memory now (portal_login.web_auth_cached, which must not wait for the database)."""
 hit=_SR_CACHE[0]; return bool(hit and hit[1]==cache_token()[0] and time.monotonic()-hit[0]<_SR_TTL-0.5)
def signin_rules_forget():
 with _SR_LOCK: _SR_CACHE[0]=None

def _people_used(c):
 """{person id: (name, when they or one of their keys last did anything)} for the people who are on."""
 out={}
 for r in c.execute('''SELECT u.id,u.name,u.created,(SELECT MAX(i.last_seen) FROM sso_identities i WHERE i.user=u.id) AS signed,
  (SELECT MAX(t.last_seen) FROM tokens t JOIN token_users k ON k.token=t.id WHERE k.user=u.id) AS used,(SELECT p.at FROM person_kept p WHERE p.user=u.id) AS kept
  FROM users u WHERE u.disabled IS NULL'''):
  out[r['id']]=(r['name'],max(float(r[k] or 0) for k in ('created','signed','used','kept')))
 return out
def signin_rules_get():
 """Admin (portal), read: the sign-in rules (Settings, Security, Sign-in rules; docs/signin-rules.md), the longest and shortest session times
 they may hold (most, least; minutes), multi, passkeys and passkey_used (how many passkeys the hub account has, and whether one has signed in
 here, which passkeys_only needs), and on a multi-user hub unused: the people the unused-people rule would turn off now."""
 with connect() as c:
  s=_sr_read(c); multi=hub_mode(c)=='multi'; out=dict(s,most=SR_MOST,least=SR_LEAST,multi=multi,defaults=SR_DEFAULTS)
  try: keys=c.execute('SELECT COUNT(*),COUNT(last_used) FROM login_passkeys').fetchone()
  except Exception: keys=(0,0)   # the sign-in tables are made by hubweb/login_creds.py
  out.update(passkeys=keys[0],passkey_used=keys[1]>0)
  if multi:
   days=s['person_idle_days']; old=time.time()-days*86400
   out['unused']=sorted(n for n,at in _people_used(c).values() if days and at<old)
 return out
def _whole(name,value,low,high):
 if isinstance(value,bool) or not isinstance(value,int) or not low<=value<=high: raise ValueError(f'{name} must be a whole number from {low} to {high}')
 return value
def _said(name,value,most,lines=False):
 if not isinstance(value,str): raise ValueError(f'{name} must be text')
 value='\n'.join(' '.join(x.split()) for x in value.replace('\r','').split('\n')).strip() if lines else ' '.join(value.split())
 if len(value)>most: raise ValueError(f'{name}: at most {most} characters')
 return value
def signin_rules_set(notice_on: bool | None=None,notice_title: str | None=None,notice_text: str | None=None,notice_accept: bool | None=None,
                     owner_idle: int | None=None,owner_total: int | None=None,team_idle: int | None=None,team_total: int | None=None,idle_by_use: bool | None=None,
                     owner_sessions: int | None=None,team_sessions: int | None=None,passkeys_only: bool | None=None,breach_check: str | None=None,
                     person_idle_days: int | None=None,_actor=None):
 """Admin (portal), owners, fresh sign-in: change the sign-in rules; leave one out to keep it. notice_on, notice_title, notice_text (plain text),
 notice_accept: the use notice before signing in, and whether it is accepted with a button first. owner_idle, owner_total, team_idle, team_total:
 minutes a browser stays signed in, idle and in all, for the hub account and for people; only shorter than the hub's own limits (most in
 signin_rules_get). idle_by_use: only what a person does in the page counts as use, not the page's own requests. owner_sessions, team_sessions:
 browsers signed in at once per account (0: no limit); the oldest is signed out. passkeys_only: the hub account's password no longer signs in
 (needs a passkey that has signed in here). breach_check: off, or online to refuse a new password found in known leaks (asks haveibeenpwned.com
 with five characters of its SHA-1). person_idle_days: turn off people unused for that many days (0: never; multi-user hubs). The times and
 number for the hub's own account, and passkeys_only, are that account's own to change."""
 new={k:v for k,v in dict(notice_on=notice_on,notice_title=notice_title,notice_text=notice_text,notice_accept=notice_accept,owner_idle=owner_idle,owner_total=owner_total,
  team_idle=team_idle,team_total=team_total,idle_by_use=idle_by_use,owner_sessions=owner_sessions,team_sessions=team_sessions,passkeys_only=passkeys_only,
  breach_check=breach_check,person_idle_days=person_idle_days).items() if v is not None}
 for k,v in new.items():
  if isinstance(SR_DEFAULTS[k],bool):
   if not isinstance(v,bool): raise ValueError(f'{k} must be true or false')
  elif k in SR_MOST: _whole(k+' (minutes)',v,SR_LEAST[k],SR_MOST[k])
  elif k in ('owner_sessions','team_sessions'): _whole(k,v,0,SR_SESSIONS_MAX)
  elif k=='person_idle_days':
   if v!=0: _whole(k,v,*SR_DAYS)
   elif isinstance(v,bool): raise ValueError('person_idle_days must be a number')
  elif k=='breach_check':
   if v not in SR_BREACH: raise ValueError('breach_check is off or online')
  elif k=='notice_title': new[k]=_said(k,v,SR_TITLE_MAX) or SR_DEFAULTS[k]
  elif k=='notice_text': new[k]=_said(k,v,SR_TEXT_MAX,lines=True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_sr_read(c); before=dict(s); multi=hub_mode(c)=='multi'
  changed={k:v for k,v in new.items() if s[k]!=v}
  if _actor and any(k in SR_ACCOUNT for k in changed): raise ValueError('The hub account\'s own session limits and passkeys only are changed by the hub account itself, as its passkeys are')
  if not multi and any(k in SR_TEAM for k in changed): raise ValueError("Rules for people are for a hub for more than one person (Settings, Teamwork, Hub mode)")
  s.update(changed)
  if s['notice_on'] and not s['notice_text']: raise ValueError('Write the notice first: its text is empty')
  if s['owner_idle']>s['owner_total'] or s['team_idle']>s['team_total']: raise ValueError('The idle time cannot be longer than the whole session')
  if s['passkeys_only'] and not before['passkeys_only'] and not c.execute('SELECT 1 FROM login_passkeys WHERE last_used IS NOT NULL LIMIT 1').fetchone():
   raise ValueError('Sign in with a passkey once first: passkeys only needs one that has worked on this hub')
  keep={k:v for k,v in s.items() if v!=SR_DEFAULTS[k]}
  if keep: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('signin_rules',?)",(json.dumps(keep,sort_keys=True),))
  else: c.execute("DELETE FROM meta WHERE key='signin_rules'")
  # A break-glass session's hour is counted back from the longest session (portal_login.create_session): with another limit its start moves, so it ends when it would have.
  if s['owner_total']!=before['owner_total']: c.execute('UPDATE portal_sessions SET created=created+? WHERE hash IN (SELECT hash FROM break_glass_sessions)',((before['owner_total']-s['owner_total'])*60,))
 signin_rules_forget()
 return signin_rules_get()

# ---- the use notice ----------------------------------------------------------------------------------------------------------------------
def signin_notice():
 """The notice for the sign-in pages: {title, text, accept}, or None."""
 s=signin_rules()
 return dict(title=s['notice_title'],text=s['notice_text'],accept=s['notice_accept']) if s['notice_on'] and s['notice_text'] else None

def notice_mark(): return str(int(time.time()))
def notice_seen(mark):
 """Whether a sign-in link comes from a page that showed the notice within the last hour, so a saved link shows it again (hubweb/sso_web.py)."""
 return bool(re.fullmatch(r'[0-9]{9,11}',mark or '')) and 0<=time.time()-int(mark)+5<=3600

# ---- sessions ----------------------------------------------------------------------------------------------------------------------------
def session_limits(who):
 """(idle, whole) seconds a browser session lasts now. who: owner or team."""
 s=signin_rules(); return s[who+'_idle']*60,s[who+'_total']*60
def idle_from(value):
 """Seconds since the person last did something in the page, from its X-AI-Idle header; 0 (just now) without the rule or a usable number."""
 if not value or not signin_rules()['idle_by_use']: return 0
 text=value.decode('ascii','replace') if isinstance(value,bytes) else str(value)
 return min(int(text),86400) if re.fullmatch(r'[0-9]{1,9}',text) else 0
def sessions_trim(c,table,most,user='',spare=()):
 """End the oldest of an account's sessions beyond `most` (0: no limit), in the transaction that adds a new one. spare: hashes that do not count."""
 if not most: return 0
 where,args=(' WHERE user=?',(user,)) if user else ('',())
 rows=[r[0] for r in c.execute(f'SELECT hash FROM {table}{where} ORDER BY created DESC,last_seen DESC',args) if r[0] not in spare]
 for h in rows[most:]: c.execute(f'DELETE FROM {table} WHERE hash=?',(h,))
 return len(rows[most:])

# ---- new passwords -----------------------------------------------------------------------------------------------------------------------
# Words and patterns people use most when a password must be long. Not a list of leaked passwords (that is breach_check's): a new password made
# of one or two of these and some digits is the first thing a guesser tries.
SR_COMMON=frozenset('''password passwort passw0rd passphrase admin administrator root user guest login signin welcome letmein changeme default secret master
 qwerty qwertyuiop qwertyui asdfghjkl asdfgh asdf zxcvbnm zxcvbn azerty iloveyou monkey dragon sunshine princess football baseball basketball
 superman batman pokemon starwars trustno shadow michael jordan jennifer computer internet server homelab company business security access temporary temp
 test testing sample example demo hello whatever freedom summer winter spring autumn january february march april june july august september october
 november december monday tuesday wednesday thursday friday saturday sunday google facebook microsoft windows linux ubuntu github claude openai chatgpt
 workspace hub aihub'''.split())
SR_KNOWN=frozenset(('correcthorsebatterystaple','thequickbrownfox','thequickbrownfoxjumpsoverthelazydog','onetwothreefourfive','ilovemyfamily','nevergonnagiveyouup'))
_SR_LEET=str.maketrans({'0':'o','1':'i','3':'e','4':'a','5':'s','7':'t','@':'a','$':'s','!':'i'})
def _runs(text):
 """True for one short piece repeated, or characters that only count up or down (aaaaaaaaaaaa, abcabcabcabc, 123456789012)."""
 n=len(text)
 if any(n%k==0 and text[:k]*(n//k)==text for k in range(1,min(6,n//2)+1)): return True
 steps=[ord(b)-ord(a) for a,b in zip(text,text[1:])]
 return sum(1 for s in steps if s in (0,1,-1))>=0.8*len(steps)
def password_common(password,own=()):
 """Why a new password is too easy to guess, or ''. own: this hub's names, which a guesser tries too."""
 low=password.lower()
 if _runs(low): return 'That password is a simple pattern: choose something that is not a repeat or a sequence'
 words=sorted(SR_COMMON|{w for o in own for w in re.findall(r'[a-z]{4,}',str(o).lower())},key=len,reverse=True)
 for form in {re.sub('[^a-z]','',low),re.sub('[^a-z]','',low.translate(_SR_LEET))}:
  if form in SR_KNOWN: return 'That password is one everybody knows: choose another'
  left=form; used=[]
  for w in words:
   n=left.count(w)
   if n: used+= [w]*n; left=left.replace(w,' ')
  if used and len(set(used))<=2 and len(left.replace(' ',''))<=3: return 'That password is little more than a well-known word: add words of your own, or let a password manager make one'
 return ''
class _NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw): return None
_SR_OPENER=urllib.request.build_opener(_NoRedirect)
def _range_get(prefix):
 """The leaked-password service's answer for five hash characters (padded, so its size says nothing). Replaced in the tests."""
 req=urllib.request.Request(SR_BREACH_URL+prefix,headers={'User-Agent':'AI-Hub','Add-Padding':'true'})
 with _SR_OPENER.open(req,timeout=8) as r: return r.read(2<<20).decode('ascii','replace')
def password_leaked(password):
 """How often a password is in known leaks (0: not found). Raises ValueError when the service cannot be asked."""
 digest=hashlib.sha1(password.encode(),usedforsecurity=False).hexdigest().upper()   # the service's index, not how anything is protected
 try: text=_range_get(digest[:5])
 except (urllib.error.URLError,OSError,ValueError): raise ValueError('Could not reach the leaked-password service, so the password was not changed. Try again, or turn the check off in Settings, Security, Sign-in rules') from None
 for line in text.splitlines():
  tail,_,count=line.strip().partition(':')
  if tail.upper()==digest[5:] and count.strip().isdigit(): return int(count)
 return 0
def password_check(password,own=()):
 """Raise ValueError when a new password is too easy to guess, or (breach_check online) known from a leak."""
 why=password_common(password,own)
 if why: raise ValueError(why)
 if signin_rules()['breach_check']=='online' and password_leaked(password): raise ValueError('That password is in a known leak: choose another')

# ---- unused people -----------------------------------------------------------------------------------------------------------------------
def person_kept(c,user): c.execute('INSERT OR REPLACE INTO person_kept VALUES(?,?)',(user,time.time()))
_SR_TICK=[0.0]
def signin_rules_tick(now=None,force=False):
 """Maintenance, hourly: turn off the people nobody has seen for person_idle_days days. Returns their names."""
 if not force and time.monotonic()-_SR_TICK[0]<3600 and _SR_TICK[0]: return []
 _SR_TICK[0]=time.monotonic(); days=signin_rules()['person_idle_days']
 if not days: return []
 now=now or time.time()
 with connect() as c:
  if hub_mode(c)!='multi': return []
  due=[(u,n,at) for u,(n,at) in _people_used(c).items() if at<now-days*86400]
 from hubstore.admins import admins_changed, admins_snapshot
 from hubstore.audit_trail import audit_trail_record
 from hubstore.notify_events import alert_person_unused
 from hubstore.offboard import _last_owner
 from hubstore.users import person_set
 done=[]
 for user,name,at in due:
  with connect() as c:
   if _last_owner(c,user)=='last owner': continue   # it would lock everyone out
  before=admins_snapshot(); person_set(user,disabled=True); done.append(name)
  try: audit_trail_record('person_unused',key_label='Hub',target=name,via='signin_rules',detail=dict(user=user,days=days,last=time.strftime('%Y-%m-%d',time.gmtime(at))))
  except Exception: pass
  admins_changed(before,'the unused people rule'); alert_person_unused(name,days)
 return done
