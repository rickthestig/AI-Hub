"""Compliance evidence reports (hub 1.118.0; docs/compliance-evidence.md): what this hub's own settings and records show for SOC 2 (the
2017 Trust Services Criteria, 2022 points of focus) and FedRAMP High (NIST SP 800-53 Rev. 5 controls), made on demand in Settings, Security,
Compliance evidence and downloaded as JSON, CSV or Markdown.

- It is evidence, not a verdict. Each entry names the criteria and controls it speaks to, what the hub shows now (counts, switches, dates),
  and what the hub cannot show: the policies, people, other systems and outside reviews an auditor also asks for. The report never says the
  hub, or the organisation running it, is compliant with anything.
- Statuses: on (the hub shows it set up), partial (some of it, or set up with a weaker choice), off (the hub can do it, but it is not turned
  on), gap (the hub cannot do it yet), org (only the organisation's own policy or outside evidence covers it), na (not used on this hub, for
  example team sign-in on a hub for one person), unknown (the hub could not read it).
- Read-only on the hub's settings: it reads tables and meta values directly and never calls a function that writes (no flush, no key made).
  It never reads or returns a secret: no keys, passwords, tokens, addresses of alert or webhook receivers, or sealed values; only whether they
  exist and counts. The audit chain check (audit_trail_verify) reads every entry, so the person making the report may leave it out.
- Each report made is kept (the newest CR_KEEP) with its SHA-256 digest over the canonical JSON, so an owner can show what the hub said on a
  given day and that the copy handed to an auditor was not changed. Making a report is a portal operation, so the audit trail records who made
  it. Owners, security admins and auditors may make and read reports (hubstore/admins.py _READS)."""
import hashlib, json, os, secrets, time
from hubstore.db import connect
from hubstore.admins import admin_name

CR_KEEP=50                   # reports kept
CR_FRAMEWORKS=('both','soc2','fedramp')
CR_STATUSES=('on','partial','off','gap','org','na','unknown')
CR_STATUS_TEXT=dict(on='Set up',partial='Partly',off='Off',gap='Not built',org='Outside the hub',na='Not used',unknown='Could not read')
CR_NOTE=('Evidence from this hub\'s own settings and records, made on demand. It is not an audit opinion and does not say this hub or the '
 'organisation running it meets SOC 2 or FedRAMP. "Outside the hub" items need the organisation\'s own policies, records or outside reviews.')

with connect() as c:
 c.execute('''CREATE TABLE IF NOT EXISTS compliance_reports(id TEXT PRIMARY KEY,at REAL NOT NULL,by TEXT NOT NULL DEFAULT '',framework TEXT NOT NULL,
  version TEXT NOT NULL DEFAULT '',summary TEXT NOT NULL DEFAULT '{}',digest TEXT NOT NULL,body TEXT NOT NULL)''')
 c.execute('CREATE INDEX IF NOT EXISTS compliance_reports_at ON compliance_reports(at)')

# ---- small readers (never write, never return a secret) -----------------------------------------------------------------------------------
def _cr_meta(c,key,default=None):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 if not r: return default
 try: v=json.loads(r[0])
 except (TypeError,ValueError): return default
 return v if default is None or isinstance(v,type(default)) else default
def _cr_has(c,key): return bool(c.execute('SELECT 1 FROM meta WHERE key=?',(key,)).fetchone())
def _deploys_held(c):
 try:
  from hubstore.approvals import deploys_held_count
  return deploys_held_count(c)
 except Exception: return 0
def _cr_n(c,sql,args=()):
 try: r=c.execute(sql,args).fetchone(); return int(r[0] or 0) if r else 0
 except Exception: return None
def _cr_when(t):
 if not t: return 'never'
 return time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(float(t)))
def _cr_ago(t,now):
 if not t: return 'never'
 d=max(0,now-float(t))
 if d<3600: return f'{int(d//60)} minutes ago'
 if d<2*86400: return f'{int(d//3600)} hours ago'
 return f'{int(d//86400)} days ago'
def _cr_plural(n,word): return f'{n} {word}'+('' if n==1 else 's')
def _cr_login(c,kind):
 """A sign-in setting's switches only (the tables are made by hubweb/login_creds.py): never the stored secret."""
 try: r=c.execute('SELECT data FROM login_secrets WHERE kind=?',(kind,)).fetchone()
 except Exception: return None
 if not r: return {}
 try: d=json.loads(r[0])
 except (TypeError,ValueError): return {}
 return {'on':bool(d.get('on')),'active':bool(d.get('active')),'set':True} if isinstance(d,dict) else {}
def _cr_setup_file():
 """Whether this hub signs people in itself (the standalone and local packages have a setup-code file; hubweb/first_run.py). Size only."""
 try: return os.path.getsize(os.environ.get('AI_SETUP_CODE_FILE','/run/secrets/setup_code'))>=16
 except OSError: return False

def _cr_rules(c):
 """The sign-in rules as they are kept (hubstore/signin_rules.py; Settings, Security, Sign-in rules), read in this report's own connection."""
 from hubstore.signin_rules import _sr_read
 return _sr_read(c)

class _Ctx:
 def __init__(self,c,now,verify):
  from hubstore.lookups import _multi_user
  self.c=c; self.now=now; self.verify=verify; self.multi=_multi_user(c)

def _r(status,evidence,note=''):
 return dict(status=status,evidence=[e for e in evidence if e],note=note)

# ---- the checks --------------------------------------------------------------------------------------------------------------------------
_CR_NOT_IN_FORCE='Portal sign-in is not required on this hub, so the login in front of it lets people in and these rules are not in force for them.'
def _cr_in_force(c): return bool((_cr_login(c,'portal_login') or {}).get('on'))
def _ck_portal_signin(x):
 c=x.c; portal=_cr_login(c,'portal_login'); pw=_cr_login(c,'password'); totp=_cr_login(c,'totp')
 passkeys=_cr_n(c,'SELECT COUNT(*) FROM login_passkeys')
 if portal is None and passkeys is None: return _r('partial',['The hub\'s own sign-in has not been set up on this hub: only the login in front of it (the reverse proxy) guards the portal.'])
 on=bool((portal or {}).get('on')); pwd=bool(pw and pw.get('set') and totp and totp.get('active'))
 ev=[f'Portal sign-in required: {"yes" if on else "no"}'+('' if on else ' (the portal relies on the login in front of the hub)'),
  f'Passkeys on the hub account: {passkeys or 0}',f'Password with an authenticator app: {"yes" if pwd else "no"}',
  'New passwords: at least 12 characters and not a well-known word or pattern; checked against known leaks: '+('yes' if _cr_rules(c)['breach_check']=='online' else 'no')+' (IA-5(1))',
  'Wrong passwords: 5 from one address or 30 from anywhere lock password sign-in for 10 minutes (fixed).',
  'This hub signs people in itself (setup-code file present).' if _cr_setup_file() else 'This hub sits behind a proxy login (no setup-code file).']
 if on and (passkeys or pwd): return _r('on',ev)
 return _r('partial',ev,'Turn on Settings, Your account, Sign-in and passkeys, Require sign-in, or keep the proxy login\'s own records as evidence.')

def _ck_phishing_resistant(x):
 c=x.c; passkeys=_cr_n(c,'SELECT COUNT(*) FROM login_passkeys') or 0; pw=_cr_login(c,'password') or {}
 only=_cr_rules(c)['passkeys_only']; force=_cr_in_force(c); weak=0
 if not x.multi:   # the owner's own provider signs in the hub account too
  try:
   for r in c.execute('SELECT p.data FROM sso_owner o JOIN sso_providers p ON p.id=o.provider'):
    d=json.loads(r[0]); weak+=bool(d.get('enabled') and not (d.get('require_acr') or d.get('require_amr')))
  except Exception: pass
 ev=[f'Passkeys on the hub account: {passkeys} (each needs user verification on the device)',f'Passkeys only: {"yes" if only else "no"}',
  ('A password is kept, but it does not sign in while passkeys only is on.' if only and passkeys else 'A password with an authenticator app is still accepted.') if pw.get('set') else 'No password is set: the hub account signs in with passkeys only.' if passkeys else 'The hub account has no passkey or password yet.',
  'The hub reads no PIV or CAC smart card itself: they work through an identity provider (Team sign-in), and what kind of authenticator a passkey is made on is not checked (no attestation).']
 if weak: ev.append('The owner\'s own provider signs in the hub account too, and no acr or amr value is asked of it.')
 if not force: ev.append(_CR_NOT_IN_FORCE)
 if passkeys and only: return _r('on' if force and not weak else 'partial',ev,'PIV or CAC cards (IA-2(12)) need an identity provider that takes them.')
 if passkeys and not pw.get('set'): return _r('partial',ev,'Passkeys only in practice, but nothing stops a password being added: turn on Passkeys only in Settings, Security, Sign-in rules.')
 return _r('partial' if passkeys else 'off',ev,'Turn on Passkeys only in Settings, Security, Sign-in rules.' if passkeys else '')

def _ck_sessions(x):
 c=x.c; s=_cr_rules(c); most=lambda n:f'at most {_cr_plural(n,"browser")} at once, looked at when somebody signs in' if n else 'no limit on browsers at once'
 n=_cr_n(c,'SELECT COUNT(*) FROM portal_sessions WHERE last_seen>?',(x.now-s['owner_idle']*60,))
 ev=[f'The hub account\'s portal sessions end after {s["owner_idle"]} minutes idle or {s["owner_total"]} in all; {most(s["owner_sessions"])}',
  f'Team sign-in sessions end after {s["team_idle"]} minutes idle or {s["team_total"]} in all; {most(s["team_sessions"])}' if x.multi else '',
  'Idle counts what the person does in the page: '+('yes' if s['idle_by_use'] else 'no, a page left open keeps its session alive'),
  'Changing a setting that matters asks for a sign-in within the last 5 minutes (fixed).',
  'Sessions are ended when the hub account\'s password or authenticator app is changed or removed, or a passkey is removed.',
  f'Portal sessions open now: {n}' if n is not None else '']
 if not _cr_in_force(c): ev.append(_CR_NOT_IN_FORCE)
 done=_cr_in_force(c) and s['owner_sessions'] and s['idle_by_use'] and (s['team_sessions'] or not x.multi)
 return _r('on' if done else 'partial',ev,'' if done else 'Set a limit on browsers at once (AC-10), and let only use count (AC-12), in Settings, Security, Sign-in rules. The times are the organisation\'s to define.')

def _ck_banner(x):
 s=_cr_rules(x.c)
 if not s['notice_on']: return _r('off',['No use notice is shown before signing in.'],'Write your organisation\'s notice and turn it on in Settings, Security, Sign-in rules.')
 return _r('on' if _cr_in_force(x.c) else 'partial',['A use notice is shown before signing in to the portal, connecting an app and using the break-glass code.',
  '' if _cr_in_force(x.c) else _CR_NOT_IN_FORCE,f'Accepted with a button first: {"yes" if s["notice_accept"] else "no"}',f'Notice: {len(s["notice_text"])} characters (the words are the organisation\'s own to check).'],
  '' if s['notice_accept'] else 'AC-8 also asks that the notice stays until the person accepts it: turn that on beside the notice.')

def _ck_team_signin(x):
 c=x.c
 if not x.multi: return _r('na',['Hub for one person: team sign-in and provisioning are for a multi-user hub.'])
 on=0; total=0; strong=0
 try:
  for r in c.execute('SELECT data FROM sso_providers'):
   total+=1
   try: d=json.loads(r[0])
   except (TypeError,ValueError): continue
   on+=bool(d.get('enabled')); strong+=bool(d.get('enabled') and (d.get('require_acr') or d.get('require_amr')))
 except Exception: pass
 scim=_cr_n(c,'SELECT COUNT(*) FROM scim_tokens'); people=_cr_n(c,'SELECT COUNT(*) FROM scim_users')
 ev=[f'Team sign-in providers: {total} ({on} on)',f'Provisioning (SCIM) tokens: {scim or 0}'+(f', people the provider manages: {people}' if people else ''),
  f'Providers whose sign-ins must show how strong they were (acr or amr in the ID token): {strong} of {on}; for the others the provider\'s own multi-factor rule is all there is.' if on else '',
  'Provisioning tokens have no end date.']
 return _r('on' if on and scim and strong==on else 'partial' if on else 'off',ev,'' if not on or strong==on else 'Name the acr or amr values a sign-in must carry in Settings, People, Team sign-in and groups, once you have seen what your provider sends.')

def _ck_people(x):
 c=x.c
 if not x.multi: return _r('na',['Hub for one person: the hub account is the only person.'])
 active=_cr_n(c,'SELECT COUNT(*) FROM users WHERE disabled IS NULL'); off=_cr_n(c,'SELECT COUNT(*) FROM users WHERE disabled IS NOT NULL')
 offb=_cr_n(c,'SELECT COUNT(*) FROM person_offboards WHERE at>?',(x.now-90*86400,))
 idle=(_policy(c).get('idle_key_days') or 0); unused=_cr_rules(c)['person_idle_days']
 return _r('on' if unused and idle else 'partial',[f'People: {active} active, {off} turned off',f'Offboardings in the last 90 days: {offb}',
  f'Keys unused for {idle} days are paused' if idle else 'Unused keys are not paused (Settings, Security, Access).',
  f'People unused for {unused} days are turned off (AC-2(3)); never the last owner who can sign in' if unused else 'People are not turned off for want of use (AC-2(3)): Settings, Security, Sign-in rules, or the identity provider\'s own rule through provisioning.'])

def _policy(c):
 from hubstore.policy import _policy as p
 return p(c)

def _ck_admins(x):
 c=x.c; from hubstore.admins import _bg_view
 bg=_bg_view(c)['state']; bgt={'none':'none sealed','sealed':'sealed, unused','used':'used, waiting for an owner to check','spent':'used and acknowledged'}.get(bg,bg)
 if not x.multi: return _r('partial',['Hub for one person: the hub account holds every right, so duties are not split.',f'Break-glass account: {bgt}'])
 roles={}
 try:
  for r in c.execute('SELECT a.role,COUNT(*) FROM hub_admins a JOIN users u ON u.id=a.user WHERE u.disabled IS NULL GROUP BY a.role'): roles[r[0]]=r[1]
 except Exception: pass
 ev=['Hub admins: '+(', '.join(f'{roles[k]} {k}' for k in sorted(roles)) or 'only the hub account'),f'Break-glass account: {bgt}',
  'Narrower roles: security, people and auditor (read only); a narrower admin never acts on another admin.','Every role change is in the audit trail and raises the admins alert.']
 return _r('on' if len(roles)>1 or roles.get('auditor') or roles.get('security') else 'partial',ev)

def _ck_keys(x):
 c=x.c; from hubstore.key_life import _kh
 kinds=dict(computer=0,app=0); expiring=0; ro=0; restricted=0
 try:
  for r in c.execute('SELECT id,expires,read_only,restricted FROM tokens'):
   k='app' if r['id'].startswith('oc_') else 'portal' if r['id'].startswith('ps_') else 'computer'
   if k=='portal': continue
   kinds[k]+=1; expiring+=bool(r['expires']); ro+=bool(r['read_only']); restricted+=bool(r['restricted'])
 except Exception: pass
 s=_kh(c); agents=_cr_n(c,'SELECT COUNT(*) FROM agent_keys WHERE revoked IS NULL'); nets=_cr_n(c,'SELECT COUNT(*) FROM key_net_limits')
 api=_cr_n(c,'SELECT COUNT(*) FROM admin_api_keys'); api_end=_cr_n(c,'SELECT COUNT(*) FROM admin_api_keys WHERE expires IS NOT NULL')
 life=s.get('max_days') or 0; app_life=s.get('app_max_days') or 0
 ev=[f'Keys: {kinds["computer"]} for computers, {kinds["app"]} for connected apps, {agents or 0} agent keys under them',
  f'Keys with an end date: {expiring}; read-only: {ro}; limited to granted projects: {restricted}',
  f'Longest life: computers {str(life)+" days" if life else "no limit"}, apps {str(app_life)+" days" if app_life else "no limit"}',
  f'Keys limited to networks: {nets or 0}',f'Admin API keys: {api or 0} ({api_end or 0} with an end date)' if api else '',
  'Keys are kept only as SHA-256 hashes; a key used from a new network raises an alert.']
 return _r('on' if life and app_life else 'partial',ev,'' if life and app_life else 'Set a longest life in Settings, Security, Key hygiene.')

def _ck_devices(x):
 p=_policy(x.c)
 from hubstore.provenance import _pv_settings
 return _r('partial',[f'A key works only from the computer it was first used on (its reported signature): {"yes" if p.get("require_fingerprint") else "no"}',
  f'A computer that registered a signing key may save only with a good Ed25519 signature: {"yes" if _pv_settings(x.c)["require_signed"] else "no"} (docs/provenance.md)',
  'Signatures cover saves, not every call, and the key is a file on the computer: nothing here is hardware-backed.'])

def _ck_project_access(x):
 c=x.c; p=_policy(c)
 projects=_cr_n(c,'SELECT COUNT(*) FROM projects'); prot=_cr_n(c,'SELECT COUNT(*) FROM protected')
 ev=[f'Protected projects: {prot} of {projects}',f'New projects protected: {"yes" if p.get("protect_new_projects") else "no"}',
  f'New keys get: {p.get("new_keys")} access, {"every project" if p.get("new_keys_scope")=="all" else "only projects granted to them"}',
  f'Connected apps get: {p.get("connectors")} access, {"every project" if p.get("connectors_scope")=="all" else "only projects granted to them"}']
 if x.multi:
  ev.append(f'Project members on a multi-user hub: {_cr_n(c,"SELECT COUNT(*) FROM project_members")}')
 tight=p.get('new_keys_scope')=='granted' or p.get('protect_new_projects') or x.multi
 return _r('on' if tight else 'partial',ev,'' if tight else 'Every key reaches every project by default (Settings, Security, Access).')

def _ck_guardrails(x):
 c=x.c; from hubstore.guardrails import _stop, _default
 stop=_stop(c); d=_default(c,'keys'); rules=_cr_n(c,'SELECT COUNT(*) FROM guardrail_rules'); paused=_cr_n(c,'SELECT COUNT(*) FROM guardrail_rules WHERE paused IS NOT NULL AND paused!=0')
 ev=[f'Stop switch: {"on ("+stop.get("mode","")+")" if stop else "off, agents working"}',
  f'Hub-wide limit for keys: {d.get("per_minute") or "no"} calls a minute, {d.get("per_hour") or "no"} an hour; actions: {", ".join(d.get("actions") or [])}',
  f'Keys or people with their own rule: {rules}'+(f', paused: {paused}' if paused else '')]
 return _r('on' if rules or d.get('per_minute') or d.get('per_hour') else 'partial',ev)

def _ck_change_control(x):
 c=x.c; p=_policy(c)
 rules={}
 try:
  for r in c.execute('SELECT mode,COUNT(*) FROM deploy_rules GROUP BY mode'): rules[r[0]]=r[1]
 except Exception: pass
 homes=_cr_n(c,'SELECT COUNT(DISTINCT project) FROM homes'); guard=_cr_n(c,'SELECT COUNT(*) FROM removal_guard')
 review=_cr_n(c,'SELECT COUNT(*) FROM change_review'); appr=_cr_n(c,'SELECT COUNT(*) FROM approval_rules')
 held=_deploys_held(c)
 try:
  from hubstore.review_rules import review_mode
  sk,me=review_mode(c,'skills'),review_mode(c,'memories')
 except Exception: sk=me='?'
 ev=[f'Deploys by default: {p.get("deploys")} ("approve" waits for a yes)'+(', project rules: '+', '.join(f'{v} {k}' for k,v in sorted(rules.items())) if rules else ''),
  f'Projects a home computer deploys: {homes}',f'Projects where removing files waits for a yes: {guard}',f'Projects whose changes are reviewed before they land: {review}',
  f'Approval rules: {appr}',f'Deploys waiting for a yes now: {held}',f'Skill review: {sk}; hub-wide memory review: {me}',
  'Every save is a numbered revision with who saved it and a summary; any revision can be restored.']
 strict=p.get('deploys')=='approve' or rules.get('approve')
 return _r('on' if strict else 'partial',ev,'' if strict else 'Deploys run without a yes unless a project says otherwise (Settings, Security, Access).')

def _ck_live_checks(x):
 c=x.c; on=0
 try:
  for r in c.execute('SELECT project,settings FROM live_checks'):
   try: on+=bool(json.loads(r['settings'] or '{}').get('checks'))
   except (TypeError,ValueError): pass
 except Exception: return _r('unknown',[])
 return _r('on' if on else 'off',[f'Projects (or the hub-wide set) with checks before going live: {on}',
  'A failed check holds the deploy, or refuses the save, and both are in the audit trail.'])

def _ck_secret_checks(x):
 c=x.c; from hubstore.secret_checks import _values, _project_modes
 v=_values(c); own=_project_modes(c)
 ev=[f'Secret checks on saves, memories, scratchpad and handoffs: {v.get("mode")}'+(' (found secrets are refused)' if v.get('mode')=='refuse' else ' (found secrets are stored with a warning)' if v.get('mode')=='warn' else ''),
  f'Projects with their own setting: {len(own)}' if own else '','Kept secrets (alert receivers, Git tokens, the audit forward header) are sealed in the database.']
 return _r({'refuse':'on','warn':'partial'}.get(v.get('mode'),'off'),ev)

def _ck_audit(x):
 c=x.c; from hubstore.audit_trail import AT_DEFAULTS
 s=dict(AT_DEFAULTS); s.update({k:v for k,v in (_cr_meta(c,'audit_trail',{}) or {}).items() if k in ('reads','keep_days','max_rows')})
 n=_cr_n(c,'SELECT COUNT(*) FROM audit_trail'); oldest=c.execute('SELECT MIN(at) FROM audit_trail').fetchone()[0]
 refused=_cr_n(c,"SELECT COUNT(*) FROM audit_trail WHERE outcome!='ok' AND at>?",(x.now-30*86400,))
 reads=s['reads']=='on' or (s['reads']=='auto' and x.multi)
 return _r('on',[f'Entries: {n}, oldest {_cr_when(oldest)}',f'Refused or failed calls in the last 30 days: {refused}',
  f'Reads by keys recorded: {"yes" if reads else "no"} (setting: {s["reads"]})',
  'Each entry names the person, key, agent, computer, network address, operation, target and outcome; no secrets or file contents.'])

def _ck_audit_integrity(x):
 v=x.verify
 if v is None: return _r('partial',['Chain check left out of this report.','Entries are chained with SHA-256 and signed by the hub, with a key that is not readable from the database (docs/signed-audit-trail.md). The hub signs what it recorded, not the person.','Every saved revision of a project does have a signed record (docs/provenance.md).'])
 if not v.get('ok'): return _r('partial',[f'Chain check: BROKEN at entry {v.get("problem",{}).get("id")}: {v.get("problem",{}).get("why","")}',f'Entries checked before the break: {v.get("checked")}'])
 head=v.get('head') or {}; s=v.get('signing') or {}
 return _r('on' if s.get('state')=='signed' else 'partial',[f'Chain check: unbroken over {v.get("checked")} entries',f'Newest entry {head.get("id")}, hash {str(head.get("hash") or "")[:16]}… (keep it: a later check that no longer reaches it shows a rewrite)' if head else '',
  {'signed':f'Signed by the hub since entry {int(s.get("start") or 0)+1} ({_cr_when(s.get("since"))}): {s.get("signed")} signatures checked, all good','none':'Entries are not signed yet'}.get(s.get('state'),
   'Signatures: '+str(s.get('words') or 'not checked')),'The hub signs what it recorded, not the person (AU-10). Somebody with the hub\'s own web token could sign too: copies sent off the hub are the record they cannot reach. Every saved revision of a project has a signed record as well (docs/provenance.md).'])

def _ck_audit_retention(x):
 c=x.c; from hubstore.audit_trail import AT_DEFAULTS
 s=dict(AT_DEFAULTS); s.update({k:v for k,v in (_cr_meta(c,'audit_trail',{}) or {}).items() if k in ('keep_days','max_rows')})
 holds=_cr_n(c,'SELECT COUNT(*) FROM legal_holds WHERE ended IS NULL')
 return _r('on' if int(s['keep_days'])>=365 else 'partial',[f'Entries kept {s["keep_days"]} days, at most {s["max_rows"]} entries (oldest removed first; the last removed hash stays as the anchor)',
  f'Open legal holds: {holds} (entries of held projects and people are kept past the limit)'])

def _ck_audit_forward(x):
 c=x.c; s=_cr_meta(c,'audit_trail',{}) or {}; fw=_cr_meta(c,'audit_trail_forward',{}) or {}
 sys_=s.get('syslog') if isinstance(s.get('syslog'),dict) else None; hook=s.get('webhook') if isinstance(s.get('webhook'),dict) else None
 if not sys_ and not hook: return _r('off',['No copy of the audit trail is sent off the hub.'],'Send it to a syslog server or SIEM in Settings, Security, Audit trail.')
 ev=[]; ok=True
 for name,conf,label in (('syslog',sys_,lambda v:f'syslog over {v.get("protocol","udp")}'),('webhook',hook,lambda v:'HTTPS webhook')):
  if not conf: continue
  f=fw.get(name) or {}; fails=int(f.get('failures') or 0)
  ev.append(f'{label(conf)}: last delivered {_cr_when(f.get("last_ok"))}'+(f', failing ({fails} tries)' if fails else ''))
  ok=ok and not fails and bool(f.get('last_ok'))
 plain=sys_ and not hook and sys_.get('protocol','udp')!='tls'
 if plain: ev.append('Syslog without TLS travels in plain text.')
 return _r('on' if ok and not plain else 'partial',ev)

def _ck_log_review(x):
 return _r('org',['The hub keeps, checks and forwards the record; reviewing it on a schedule, and correlating it with other systems, is the organisation\'s (a SIEM or a named reviewer).',
  'Clocks: the hub uses its server\'s clock; keeping it in step (NTP) is the host\'s.'])

def _ck_alerts(x):
 c=x.c; from hubstore.notify import _nt_conf, NT_SECURITY
 conf=_nt_conf(c); on=0; sec=0
 try:
  for r in c.execute('SELECT events,enabled FROM notify_targets'):
   if not r['enabled']: continue
   on+=1
   try: ev_=set(json.loads(r['events'] or '[]'))
   except (TypeError,ValueError): ev_=set()
   sec+=bool(ev_&set(NT_SECURITY))
 except Exception: pass
 hooks=_cr_n(c,"SELECT COUNT(*) FROM webhooks WHERE enabled=1 AND paused=''")
 ev=[f'Alerts: {"on" if conf.get("enabled") else "off"}',f'Alert destinations on: {on}, with security events (keys, networks, hub mode, people): {sec}',
  'Admin changes always alert every destination that is on.',f'Event webhooks on: {hooks}']
 if conf.get('enabled') and sec: return _r('on',ev)
 return _r('partial' if on or hooks else 'off',ev,'Add a destination with security events in Settings, Alerts.')

def _ck_detections(x):
 """1.126.0: detection rules (hubstore/detections.py). On with rules on and alerts going out; partial when on but quiet or every rule off."""
 c=x.c
 try:
  from hubstore.detections import _settings as _dt_settings
  s=_dt_settings(c)
 except Exception: return _r('off',['Detection rules could not be read.'],'Open Settings, Security, Detections.')
 rules=[k for k,v in (s.get('rules') or {}).items() if v.get('on')]+[r['id'] for r in s.get('custom') or [] if r.get('on')]
 openn=_cr_n(c,"SELECT COUNT(*) FROM detection_cases WHERE state IN ('open','acknowledged') AND test=0")
 closed=_cr_n(c,"SELECT COUNT(*) FROM detection_cases WHERE state='closed' AND test=0")
 ev=[f'Detection rules: {"on" if s.get("on") else "off"}, {len(rules)} rule(s) on, alerts {"on" if s.get("alert") else "off"}',
  f'Cases waiting for review: {openn}; closed with a note: {closed}; closed cases kept {s.get("keep_days")} days (longer under a legal hold)']
 if not s.get('on'): return _r('off',ev,'Turn detection rules on in Settings, Security, Detections.')
 if rules and s.get('alert'): return _r('on',ev)
 return _r('partial',ev,'Turn rules and their alerts on in Settings, Security, Detections.')

def _ck_flight(x):
 """1.127.0: the agent flight recorder (hubstore/flight_recorder.py). On when recording, encrypted and its chain holds."""
 c=x.c
 try:
  from hubstore.flight_recorder import _fr_settings, _fr_how
  s=_fr_settings(c)
  n=_cr_n(c,'SELECT COUNT(*) FROM flight_records')
  last=c.execute('SELECT body FROM flight_records ORDER BY id DESC LIMIT 1').fetchone()
 except Exception: return _r('off',['The flight recorder could not be read.'],'Open Settings, Security, Flight recorder.')
 how=_fr_how(last[0]) if last else ''
 ev=[f'Flight recorder: {"on" if s.get("on") else "off"}, {n} entries kept {s.get("keep_days")} days (longer under a legal hold)',
  'Each entry is chained by SHA-256 to the one before it; what was done is encrypted'+(f' (newest with the {how})' if how else ''),
  'Exports for evidence carry every entry hash and the chain check (Settings, Security, Flight recorder)']
 if not s.get('on'): return _r('off',ev,'Turn the flight recorder on in Settings, Security, Flight recorder.')
 if how=='plain': return _r('partial',ev,'The hub cannot read its web token file, so new entries are not encrypted: check the secrets volume.')
 return _r('on',ev)

def _ck_incident(x):
 return _r('org',['Hub support for a response: the stop switch for every agent, revoking every key at once, offboarding a person, the audit trail export and alerts.',
  'An incident response plan, its tests and reporting to an agency (and US-CERT for FedRAMP) are the organisation\'s.'])

def _ck_retention(x):
 c=x.c; from hubstore.holds import _rt_conf, RT_BUILTIN
 conf=_rt_conf(c); days={k:conf.get(k) or RT_BUILTIN[k] for k in RT_BUILTIN}
 holds=_cr_n(c,'SELECT COUNT(*) FROM legal_holds WHERE ended IS NULL'); copies=_cr_n(c,'SELECT COUNT(*) FROM hold_copies')
 return _r('on',['Kept: '+', '.join(f'{k} {v} days{" (built-in)" if k not in conf else ""}' for k,v in days.items()),
  f'Open legal holds: {holds}, copies kept under them: {copies}','A project or person can be exported whole, and deleted after a hold ends.'])

def _ck_backups(x):
 c=x.c; from hubstore.backups import _backup_state
 from hubstore.backup_full import _full_settings, _bf_json
 b=_backup_state(c); test=_bf_json(c,'backup_test',{}); tdays=_full_settings(c).get('test_days') or 0
 kept=x.backups or []; enc=sum(1 for k in kept if str(k.get('name','')).endswith('.aihb'))
 ev=[f'Backups: {"every "+str(b["hours"]).rstrip("0").rstrip(".")+" hours" if b["enabled"] else "no schedule"}; kept now: {b["count"]} ({enc} encrypted)',
  f'Last good backup: {_cr_when(b["last_ok"])} ({_cr_ago(b["last_ok"],x.now)})'+(f'; last error: {b["last_error"][:120]}' if b.get('last_error') and b['last_attempt']>=b['last_ok'] else ''),
  f'Restore test: every {tdays} days; last {_cr_when(test.get("at"))}, {"passed" if test.get("ok") else "failed" if test.get("at") else "not run"}' if tdays else 'Restore tests are off.']
 fresh=b['enabled'] and b['last_ok'] and x.now-b['last_ok']<=2*b['hours']*3600+3600
 tested=test.get('ok') and tdays and x.now-float(test.get('at') or 0)<=2*tdays*86400
 return _r('on' if fresh and tested else 'partial' if b['enabled'] else 'off',ev)

def _ck_offsite(x):
 c=x.c; from hubstore.offsite import offsite_summary
 o=offsite_summary(c)
 if not o['enabled']: return _r('off',['Off-site copies: off (backups stay on the hub\'s own disk).'],'Turn on copies to another disk or a bucket in Settings, Data, Copies and clean up.')
 ev=[f'Off-site places: {o["places"]}',f'Last copy: {_cr_when(o["last_ok"])}'+(f'; last error: {str(o["last_error"])[:120]}' if o.get('last_error') else ''),
  f'Recovery key written down: {"yes" if o["key_saved"] else "no"}','Copies are encrypted with the recovery key before they leave.']
 return _r('on' if o['last_ok'] and not o.get('last_error') and o['key_saved'] else 'partial',ev)

def _ck_failover(x):
 from hubstore.ha import status
 s=status(x.c)
 ev=[f'Storage: {"PostgreSQL" if s.get("storage")=="postgres" else "SQLite"}',f'Standby hub: {"yes, "+str(s.get("standbys",0))+" waiting" if s.get("failover") else "no"}',
  'An alternate site, and the plan and tests for moving to it, are the organisation\'s.']
 return _r('on' if s.get('failover') and s.get('standbys') else 'partial' if s.get('failover') else 'off',ev)

def _ck_contingency(x):
 return _r('org',['A contingency plan with recovery time and point objectives, its yearly test and the people who run it are the organisation\'s; the hub\'s backups, restore tests and off-site copies are evidence for it.'])

def _ck_atrest(x):
 c=x.c; from hubstore import atrest
 s=atrest._settings(c); made=bool(atrest._slot(c,'token')); rk=_cr_has(c,'offsite_key'); saved=_cr_has(c,'offsite_key_saved')
 disk=atrest.disk_encryption()
 ev=[f'Secrets kept by the hub encrypted: {"yes, since "+_cr_when(s.get("since")) if s.get("on") else "no"}',f'Backups encrypted: {"yes" if s.get("backups") and s.get("on") else "no"}',
  f'Data key made: {"yes" if made else "no"}; recovery key made: {"yes" if rk else "no"}, written down: {"yes" if saved else "no"}',
  f'Disk under the data folder: {disk.get("state")} ({disk.get("seen")})','The database file itself is not encrypted by the hub; disk encryption on the host covers it.']
 if s.get('on') and disk.get('state')=='encrypted': return _r('on',ev)
 return _r('partial' if s.get('on') or disk.get('state')=='encrypted' else 'off',ev)

def _ck_transit(x):
 c=x.c; from hubstore import atrest
 s=atrest._settings(c); seen=_cr_n(c,'SELECT COUNT(*) FROM transport_seen WHERE last>?',(x.now-7*86400,))
 ev=[f'Keys over plain HTTP from other machines: {s.get("plain_http")} (allow, warn or refuse)',f'HSTS header: {"on" if s.get("hsts") else "off"}',
  f'Keys seen over plain HTTP in the last 7 days: {seen}','TLS itself ends at the reverse proxy in front of the hub (its settings are the host\'s).']
 if s.get('plain_http')=='refuse' and s.get('hsts'): return _r('on',ev)
 return _r('partial',ev,'Refuse plain HTTP and turn on HSTS in Settings, Security, Encryption.')

def _ck_fips(x):
 from hubstore.fips import enforced, module_state
 s=module_state(); outside=['Not seen by the hub: TLS at the proxy in front of it, the host\'s kernel, disk and entropy source, the database server, and what each computer and agent app uses.']
 if not (s['active'] and enforced()): return _r('gap',['The hub uses approved algorithms from Python\'s and the system\'s standard cryptography, and does not run in FIPS mode, at rest or in transit.',*outside],
  'Run the FIPS image (docs/fips.md).')
 named=f'{s["provider"]} {s["version"]}'
 return _r('partial',[f'The hub runs in FIPS mode: what it encrypts, signs, derives and generates is done in the FIPS provider {named}. Python\'s own code still makes some checksums that protect nothing (docs/fips.md).',
  f'That name and version is on NIST CMVP certificate #{s["certificate"]} (FIPS 140-3, active until {s["until"]} as read on 2026-12-24).' if s['certificate'] else 'That name and version is not one of the validated modules this hub version knows: check it on NIST\'s CMVP pages.',
  'The hub reads the module\'s own name; that it was built and installed as its security policy says is for the organisation to show.',*outside])

def _ck_key_mgmt(x):
 c=x.c; from hubstore import atrest
 made=bool(atrest._slot(c,'token')); saved=_cr_has(c,'offsite_key_saved')
 return _r('partial',[f'Data key wrapped with the web token: {"yes" if made else "no"}; recovery key written down: {"yes" if saved else "no"}',
  'No outside key service (KMS or HSM), and keys are not rotated on a schedule.'])

def _ck_boundary(x):
 return _r('partial',['The hub expects a reverse proxy in front of it; requests from other sites are refused (same-origin checks).',
  'Every portal page is sent with a content security policy that allows only the hub\'s own scripts and no framing by other sites.',
  'Previews of what agents build are off unless an owner turns them on; they open sandboxed with no origin of their own, or from a host name of their own when one is set (docs/open-previews.md).',
  'Network boundary, firewall and denial-of-service protection are the host\'s.'])

def _ck_releases(x):
 from hubstore.backup_full import _bf_version
 from hubstore.client_signatures import cs_counts
 asks,live=cs_counts(x.c,x.now)
 return _r('partial',[f'This hub reports version {_bf_version() or "unknown"}.',
  'Hub images published by the release workflow are signed (cosign, keyless) and come with SBOMs (SPDX and CycloneDX).',
  'The release workflows name every outside Action by its commit hash; a scan workflow looks through the code, the packages and the image on each push to main and every Monday (it lists what it finds, it does not stop a release).',
  f'Computers seen in the last 30 days that take a new client only when a key of their owner signed it: {asks} of {live} (docs/signed-updates.md, by their own word). On the others client updates are checked by hash and not signed (CM-14, SI-7(15)).',
  'An agent that runs with nobody there leaves out the agent settings a project carries (hooks, tool servers, plugins) with client aihub-1.100.0, for Claude Code, Codex and OpenCode (CM-7, docs/project-agent-settings.md); not for other agents.',
  'The hub cannot check from inside which image it runs.'])

def _ck_updates(x):
 c=x.c; from hubstore.updates import _up_settings, _up_meta
 s=_up_settings(c); st=_up_meta(c,'updates_state'); seen=st.get('seen') or 0
 avail=st.get('available') or {}
 ev=[f'Updates: checked every {s.get("check_hours")} hours, installed {"after a yes" if s.get("install")=="ask" else s.get("install")}',
  f'Updater last talked to the hub: {_cr_when(seen)}',f'Update available now: {(avail.get("version") or {}).get("version") or avail.get("name") or "yes"}' if avail else 'No update waiting.']
 return _r('on' if seen and x.now-seen<2*86400 and not avail else 'partial',ev)

def _ck_deps(x):
 c=x.c; on=0
 try:
  for r in c.execute('SELECT settings FROM dep_projects'):
   try: on+=bool(json.loads(r['settings'] or '{}').get('on'))
   except (TypeError,ValueError): pass
 except Exception: return _r('unknown',[])
 vulns=_cr_n(c,"SELECT COUNT(*) FROM dep_entries WHERE vulns NOT IN ('','[]')")
 return _r('on' if on else 'off',[f'Projects with dependency checks on: {on}',f'Dependencies with known security issues now: {vulns}',
  'Checks use public registries and OSV; scanning the hub\'s own image and host is the organisation\'s.'])

def _ck_config(x):
 return _r('org',['This report lists the hub\'s security settings as they are now; a written baseline (secure configuration guide) and checking against it are the organisation\'s.',
  'Not built: malware scanning of saved files (SI-3).'])

def _ck_vendors(x):
 c=x.c
 hooks=_cr_n(c,'SELECT COUNT(*) FROM webhooks'); git=_cr_n(c,'SELECT COUNT(*) FROM git_links')
 leaks=_cr_rules(c)['breach_check']=='online'; sso=_cr_n(c,'SELECT COUNT(*) FROM sso_providers'); deps=_cr_n(c,'SELECT COUNT(*) FROM dep_projects')
 return _r('org',[f'Outside services this hub sends to: event webhooks {hooks}, Git links {git}, plus the alert destinations and off-site places above and the AI services each computer\'s agents use.',
  f'Also: identity providers {sso or 0}, projects that look packages up in public registries and OSV {deps or 0}, leaked-password service {"on" if leaks else "off"}, GitHub for updates and plugins. Issue trackers, chat links and peer hubs are listed in Settings where they are set up.',
  'Reviewing those providers (their reports, data location, contracts) is the organisation\'s.'])

def _ck_governance(x):
 return _r('org',['Policies, risk assessment, security training, personnel screening, the control environment and management review (SOC 2 CC1 to CC5; NIST PL, PM, RA, AT, PS).'])

def _ck_physical(x):
 return _r('org',['Physical access, media and maintenance of the computer the hub runs on (NIST PE, MP, MA; SOC 2 CC6.4, CC6.5) are the host\'s.'])

def _ck_assessment(x):
 return _r('org',['An independent assessment (a CPA firm for SOC 2, a 3PAO for FedRAMP), the plan of action and milestones and continuous monitoring reports.'])

# id, area, title, SOC 2 criteria, NIST SP 800-53 Rev. 5 controls, check, where to change it
CONTROLS=(
 ('portal-signin','Identity and access','Sign-in to the portal',('CC6.1','CC6.2'),('IA-2','IA-2(1)','IA-2(2)','AC-7'),_ck_portal_signin,'Settings, Your account, Sign-in and passkeys'),
 ('phishing-resistant','Identity and access','Phishing-resistant sign-in',('CC6.1',),('IA-2(6)','IA-2(8)','IA-2(12)'),_ck_phishing_resistant,'Settings, Your account, Sign-in and passkeys; Settings, Security, Sign-in rules'),
 ('sessions','Identity and access','Session limits',('CC6.1',),('AC-10','AC-11','AC-12','IA-11'),_ck_sessions,'Settings, Security, Sign-in rules'),
 ('banner','Identity and access','Use notice at sign-in',(),('AC-8',),_ck_banner,'Settings, Security, Sign-in rules'),
 ('team-signin','Identity and access','Team sign-in and provisioning',('CC6.2',),('IA-2','IA-8','AC-2','AC-2(1)'),_ck_team_signin,'Settings, People, Team sign-in and groups'),
 ('people','Identity and access','People and offboarding',('CC6.2','CC6.3'),('AC-2','AC-2(3)','PS-4','PS-5'),_ck_people,'Settings, People'),
 ('admins','Identity and access','Admin roles and emergency access',('CC6.3',),('AC-5','AC-6(1)','AC-6(2)','AC-2(2)','AC-2(4)'),_ck_admins,'Settings, People, Hub admins'),
 ('keys','Identity and access','Keys for computers and apps',('CC6.1','CC6.6'),('IA-5','IA-5(1)','AC-2','AC-17'),_ck_keys,'Settings, Security, Access and API'),
 ('devices','Identity and access','Computer identity',('CC6.1',),('IA-3',),_ck_devices,'Settings, Security, Access and API'),
 ('project-access','Access control','Project access and protected projects',('CC6.1','CC6.3'),('AC-3','AC-6','CM-5'),_ck_project_access,'Settings, Security, Access and API'),
 ('guardrails','Access control','Agent guardrails and the stop switch',('CC6.1','CC7.4'),('AC-3','AC-6','SI-4'),_ck_guardrails,'Settings, Security, Agent security'),
 ('change-control','Change management','Change approval and review',('CC8.1',),('CM-3','CM-5','CM-4'),_ck_change_control,'Settings, Security, Access and API; each project\'s Settings'),
 ('live-checks','Change management','Checks before going live',('CC8.1',),('SA-11','SI-7','CM-3(2)'),_ck_live_checks,'Settings, Projects; each project\'s Settings'),
 ('secret-checks','Change management','Secret checks on what agents save',('CC6.1','CC6.7'),('IA-5(7)','SC-28'),_ck_secret_checks,'Settings, Security, Agent security'),
 ('audit-trail','Logging and monitoring','Audit trail',('CC7.2','CC4.1'),('AU-2','AU-3','AU-12'),_ck_audit,'Settings, Security, Agent stop and encryption (Audit trail)'),
 ('audit-integrity','Logging and monitoring','Audit trail integrity',('CC7.2',),('AU-9','AU-10'),_ck_audit_integrity,'Settings, Security (Audit trail, Check the chain)'),
 ('audit-retention','Logging and monitoring','Audit record retention',('CC7.2',),('AU-4','AU-11'),_ck_audit_retention,'Settings, Security (Audit trail)'),
 ('audit-forward','Logging and monitoring','Audit copies off the hub',('CC7.2',),('AU-4(1)','AU-9(2)','AU-6(4)'),_ck_audit_forward,'Settings, Security (Audit trail, Send to)'),
 ('log-review','Logging and monitoring','Log review and time source',('CC7.2','CC7.3'),('AU-6','AU-8','SI-4'),_ck_log_review,''),
 ('flight-recorder','Logging and monitoring','Agent flight recorder',('CC7.2','CC4.1'),('AU-3(1)','AU-9(3)','AU-10','AU-11(1)'),_ck_flight,'Settings, Security, Flight recorder'),
 ('detections','Logging and monitoring','Detection rules and cases',('CC7.2','CC7.3'),('SI-4','SI-4(4)','IR-4','IR-5'),_ck_detections,'Settings, Security, Detections'),
 ('alerts','Logging and monitoring','Security alerts',('CC7.3',),('SI-4(5)','AU-5','IR-5'),_ck_alerts,'Settings, Alerts'),
 ('incident','Incident response','Incident response',('CC7.4','CC7.5'),('IR-4','IR-6','IR-8'),_ck_incident,''),
 ('retention','Data','Data retention and legal holds',('C1.1','C1.2'),('SI-12','AU-11'),_ck_retention,'Settings, Data, Keeping data'),
 ('backups','Availability','Backups and restore tests',('A1.2','A1.3'),('CP-9','CP-9(1)','CP-10'),_ck_backups,'Settings, Data, Export and restore'),
 ('offsite','Availability','Off-site backup copies',('A1.2',),('CP-6','CP-9(8)'),_ck_offsite,'Settings, Data, Copies and clean up'),
 ('failover','Availability','Standby hub',('A1.2',),('CP-7','CP-10(2)'),_ck_failover,'docs/postgres-and-standby.md'),
 ('contingency','Availability','Contingency plan and tests',('A1.3',),('CP-2','CP-4'),_ck_contingency,''),
 ('at-rest','Encryption','Encryption at rest',('CC6.1','C1.1'),('SC-28','SC-28(1)'),_ck_atrest,'Settings, Security, Agent stop and encryption'),
 ('in-transit','Encryption','Encryption in transit',('CC6.7',),('SC-8','SC-8(1)'),_ck_transit,'Settings, Security, Agent stop and encryption'),
 ('fips','Encryption','FIPS-validated cryptography',(),('SC-13','IA-7'),_ck_fips,''),
 ('key-mgmt','Encryption','Key management',('CC6.1',),('SC-12',),_ck_key_mgmt,'Settings, Security, Agent stop and encryption'),
 ('boundary','System protection','Boundary protection',('CC6.6',),('SC-7','SC-5'),_ck_boundary,''),
 ('releases','System protection','Signed releases and software inventory',('CC8.1','CC7.1'),('SR-4','SR-11','SI-7','CM-8'),_ck_releases,''),
 ('updates','System protection','Updates and patching',('CC7.1','CC8.1'),('SI-2','CM-3'),_ck_updates,'Settings, Infrastructure, Updates'),
 ('dependencies','System protection','Dependency and vulnerability tracking',('CC7.1',),('RA-5','SI-2','SR-3'),_ck_deps,'each project\'s Settings, Dependencies'),
 ('config','System protection','Configuration baseline and malware scanning',('CC7.1',),('CM-2','CM-6','SI-3'),_ck_config,''),
 ('vendors','Organisation','Outside services',('CC9.2',),('SA-9','SA-9(5)'),_ck_vendors,''),
 ('governance','Organisation','Policies, risk, people and training',('CC1.1','CC2.1','CC3.1','CC5.3'),('PL-2','RA-3','AT-2','PS-3'),_ck_governance,''),
 ('physical','Organisation','Physical and media protection',('CC6.4','CC6.5'),('PE-3','MP-6','MA-2'),_ck_physical,''),
 ('assessment','Organisation','Independent assessment and monitoring',('CC4.1',),('CA-2','CA-5','CA-7'),_ck_assessment,''),
)
CR_IDS=frozenset(x[0] for x in CONTROLS)

def _cr_framework(framework):
 f=(framework or 'both').strip().lower()
 if f not in CR_FRAMEWORKS: raise ValueError('framework is both, soc2 or fedramp')
 return f
def _cr_digest(body):
 doc={k:v for k,v in body.items() if k!='digest'}
 return hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')).hexdigest()

def _cr_build(framework,verify,now,by):
 from hubstore.backups import backups_list
 from hubstore.backup_full import _bf_version
 check=None
 if verify:
  from hubstore.audit_trail import audit_trail_verify
  try: check=audit_trail_verify()
  except Exception as e: check=dict(ok=False,checked=0,problem=dict(id=None,why=f'the check could not run ({type(e).__name__})'))
 try: kept=backups_list()
 except Exception: kept=[]
 controls=[]
 with connect() as c:
  from hubstore.teamwork import hub_mode
  x=_Ctx(c,now,check); x.backups=kept; mode=hub_mode(c)
  for cid,area,title,soc2,nist,fn,where in CONTROLS:
   if framework=='soc2' and not soc2: continue
   if framework=='fedramp' and not nist: continue
   try: res=fn(x)
   except Exception as e: res=_r('unknown',[f'The hub could not read this ({type(e).__name__}).'])
   controls.append(dict(id=cid,area=area,title=title,soc2=list(soc2) if framework!='fedramp' else [],nist=list(nist) if framework!='soc2' else [],
    status=res['status'],status_text=CR_STATUS_TEXT[res['status']],evidence=res['evidence'],note=res['note'],where=where))
 summary={s:sum(1 for k in controls if k['status']==s) for s in CR_STATUSES}
 body=dict(kind='aihub-compliance-evidence',format=1,id='cr_'+time.strftime('%Y%m%d%H%M%S',time.gmtime(now))+'_'+secrets.token_hex(3),
  generated=round(now,3),generated_utc=_cr_when(now),by=by,hub_version=_bf_version(),hub_mode=mode,framework=framework,
  frameworks=dict(soc2='SOC 2: AICPA Trust Services Criteria (2017, points of focus 2022)',fedramp='FedRAMP High baseline: NIST SP 800-53 Rev. 5 controls'),
  note=CR_NOTE,audit_chain_checked=bool(verify),summary=summary,controls=controls)
 body['digest']=_cr_digest(body)
 return body

# ---- operations --------------------------------------------------------------------------------------------------------------------------
def compliance_report(framework: str='both',verify_audit: bool=True,_actor=None):
 """Admin (portal), owners, security admins and auditors: make a compliance evidence report now and keep it. framework: both (default),
 soc2 or fedramp. verify_audit: also check the audit trail's chain (reads every entry; leave it out on a very large trail). Returns the
 report: each entry's criteria and controls, status (on, partial, off, gap, org, na, unknown), evidence and where to change it, the summary
 counts and the SHA-256 digest of the report. Never returns a secret."""
 f=_cr_framework(framework); now=time.time()
 by=admin_name(_actor) if _actor else 'the hub account'
 body=_cr_build(f,bool(verify_audit),now,by)
 text=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False)
 with connect() as c:
  c.execute('INSERT INTO compliance_reports(id,at,by,framework,version,summary,digest,body) VALUES(?,?,?,?,?,?,?,?)',
   (body['id'],now,by,f,body['hub_version'],json.dumps(body['summary'],sort_keys=True),body['digest'],text))
  c.execute('DELETE FROM compliance_reports WHERE id NOT IN (SELECT id FROM compliance_reports ORDER BY at DESC LIMIT ?)',(CR_KEEP,))
 return body

def compliance_reports_list():
 """Admin (portal): the reports kept, newest first: id, when, who made it, framework, hub version, summary counts and digest."""
 with connect() as c:
  rows=c.execute('SELECT id,at,by,framework,version,summary,digest FROM compliance_reports ORDER BY at DESC LIMIT ?',(CR_KEEP,)).fetchall()
 out=[]
 for r in rows:
  try: s=json.loads(r['summary'])
  except (TypeError,ValueError): s={}
  out.append(dict(id=r['id'],at=r['at'],by=r['by'],framework=r['framework'],version=r['version'],summary=s,digest=r['digest']))
 return dict(reports=out,keep=CR_KEEP,frameworks=list(CR_FRAMEWORKS),statuses={k:CR_STATUS_TEXT[k] for k in CR_STATUSES},note=CR_NOTE)

def compliance_report_get(id: str):
 """Admin (portal): one kept report, whole, as it was made, with digest_ok: whether its digest still matches its contents."""
 with connect() as c: r=c.execute('SELECT body,digest FROM compliance_reports WHERE id=?',(str(id or ''),)).fetchone()
 if not r: raise KeyError('No such report (only the newest %d are kept)'%CR_KEEP)
 body=json.loads(r['body'])
 return dict(body,digest_ok=_cr_digest(body)==r['digest']==body.get('digest'))
