"""Allow from the alert (hub 1.72.0; docs/pending/allow-from-alert-1.72.0.md): the alert that says a removal waits for a yes carries an Allow
button. On a phone or computer that has the hub's push alerts it is a button on the notification (static/sw.js); in a Slack, Teams or Discord
alert it is a link. Either opens the hub's own page at that one ask, with the ask's details and Allow and Dismiss.

Nothing in the alert approves anything. The button is a one-time link: a random token (LINK_BYTES of randomness; only its SHA-256 is kept
here) that names one removal ask, works for ALLOW_LINK_HOURS, and is spent by the first yes or no given through it. Opening it only shows the
ask. The yes is given by whoever is signed in, with their own rights at that moment, exactly as in Settings, Approvals:
- in the portal (/#allow/<token>): the hub's own account, or a hub admin whose role decides approvals (co-owners and security admins), with a
  fresh sign-in like approval_approve (hubweb/portal_login.STEPUP): approval_link, approval_link_allow and approval_link_dismiss;
- on a person's own page (/me#allow/<token>), on a hub for more than one person whose approvals_by is maintainers: a maintainer of that
  project, never for their own ask, with a fresh sign-in (hubweb/sso_ops.PERSON_STEPUP): me_approval_link and me_approval_link_decide. Anyone
  else is told only that it is not theirs to decide, without the ask's details.
Someone who gets hold of the link (a shared chat channel, a forwarded alert) gets nothing from it without that sign-in and those rights. A yes
gives exactly what Settings, Approvals gives (approvals._approve: the key that asked may remove files and restore revisions in that project
for an hour, and every ask of that key there is answered); a no dismisses the ask. Each decision is in approval_decisions (decided by "<who>
via the alert") and, through /api/rpc, in the audit trail with who decided, never the token (the argument is named token, which the trail
drops), and goes to the approval.decided webhooks. A link whose ask was answered another way (the portal, chat, another alert) says so.

New table only: allow_links (hash, ask, project, created, expires, used, used_by, decision). A link is dropped LINKS_KEPT_DAYS after it ran
out; a hub without this module ignores the table."""
import hashlib, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.holders import _key_label, _person_of
from hubstore.lookups import _key_person
from hubstore.admins import ROLE_LABELS
from hubstore.approvals import _approve, _ask_row, _decline, _mine, _removal_item, approval_decide_mine, removal_pass
from hubstore.notify_events import ALLOW_LINKS
from hubstore.policy import Forbidden

ALLOW_LINK_HOURS=24      # a link works this long after the alert
LINKS_KEPT_DAYS=7        # then it is kept this long, so opening it says it ran out rather than that it is unknown
LINK_BYTES=18            # 24 characters of base64url
TOKEN_RE=re.compile(r'[A-Za-z0-9_-]{16,64}')
VIA=' via the alert'
STATES=('waiting','allowed','answered','used','expired')
UNKNOWN='That Allow link is not one this hub knows (it may be incomplete, or very old). Open Settings, Approvals to see what waits'
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS allow_links(hash TEXT PRIMARY KEY,ask INTEGER NOT NULL,project TEXT NOT NULL,created REAL NOT NULL,"
           "expires REAL NOT NULL,used REAL,used_by TEXT NOT NULL DEFAULT '',decision TEXT NOT NULL DEFAULT '')")
 c.execute('CREATE INDEX IF NOT EXISTS allow_links_expires ON allow_links(expires)')

def _hash(token): return hashlib.sha256(token.encode()).hexdigest()
def allow_link_new(ask_id,project_id):
 """A new one-time Allow link for one removal ask: its token, or '' when none could be made (the alert then goes without the button).
 Called by notify_events.alert_removal_asked only when an alert goes out; old links are tidied here."""
 try:
  if not isinstance(ask_id,int) or isinstance(ask_id,bool) or ask_id<=0 or not isinstance(project_id,str) or not project_id: return ''
  token=secrets.token_urlsafe(LINK_BYTES); now=time.time()
  with connect() as c:
   c.execute('DELETE FROM allow_links WHERE expires<?',(now-LINKS_KEPT_DAYS*86400,))
   c.execute('INSERT INTO allow_links(hash,ask,project,created,expires) VALUES(?,?,?,?,?)',(_hash(token),ask_id,project_id,now,now+ALLOW_LINK_HOURS*3600))
  return token
 except Exception: return ''   # an alert must never fail for its button
ALLOW_LINKS[:]=[allow_link_new]

def _row(c,token):
 if not isinstance(token,str) or not TOKEN_RE.fullmatch(token): raise ValueError(UNKNOWN)
 r=c.execute('SELECT * FROM allow_links WHERE hash=?',(_hash(token),)).fetchone()
 if not r: raise ValueError(UNKNOWN)
 return r
def _own_ask(c,r):
 """The ask a link was made for, or None once it is gone. An ask's number can be used again after it is answered (removal_asks keeps no
 counter), so a later ask under the same number, or in another project, is never this link's: the link was made just after its own ask."""
 ask=_ask_row(c,r['ask'])
 return ask if ask and ask['project']==r['project'] and ask['at']<=r['created'] else None
def _view(c,r,now=None):
 """What the link's page shows: its state and, while the ask is still there, what was asked. Never the key that asked."""
 now=time.time() if now is None else now
 out=dict(state='waiting',id=f"removal:{r['ask']}",project=r['project'],expires=r['expires'])
 ask=_own_ask(c,r)
 if ask:
  item=_removal_item(ask)
  out.update(project_name=item['project_name'],what=item['what'],asked_by=item['asked_by'],at=item['at'],allow_minutes=item['allow_minutes'],for_everyone=item['for_everyone'])
 else:
  p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone(); out['project_name']=p[0] if p else r['project']
 if r['used'] is not None:
  out.update(state='used',used=r['used'],decided_by=r['used_by'],decision=r['decision'] if r['decision'] in ('approved','declined') else '')
 elif r['expires']<=now: out['state']='expired'
 elif not ask:
  out['state']='answered'
  d=c.execute('SELECT decided_by,decision,at FROM approval_decisions WHERE item=? AND project=? AND at>=? ORDER BY at DESC,id DESC LIMIT 1',(out['id'],r['project'],r['created'])).fetchone()
  if d: out.update(decided_by=d['decided_by'],decision=d['decision'],decided_at=d['at'])
 elif (ask['allow_until'] and ask['allow_until']>now) or removal_pass(c,ask['project'],ask['key']): out['state']='allowed'   # already allowed: the agent may simply try again
 return out
def _why(v):
 """Why a link can no longer decide, in the page's words."""
 who=f" by {v['decided_by']}" if v.get('decided_by') else ''
 if v['state']=='used': return f"This Allow link was already used{who}: it works once. Settings, Approvals shows what waits now"
 if v['state']=='expired': return f'This Allow link ran out: it works for {ALLOW_LINK_HOURS} hours. Settings, Approvals shows what waits now'
 if v['state']=='allowed': return 'Removals are already allowed there: the agent can simply try again'
 return f"This removal was already answered{who}: nothing waits for your yes here any more"
def _decide(token,by,run):
 """Spend the link once and run the decision. The link is claimed first, so two presses (or two people) never decide twice; a decision that
 fails gives the link back."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=_row(c,token); v=_view(c,r,now)
  if v['state']!='waiting': raise ValueError(_why(v))
  c.execute("UPDATE allow_links SET used=?,decision='pending',used_by=? WHERE hash=? AND used IS NULL",(now,_cut(by,120),r['hash']))
 try: done=run(v['id'])
 except BaseException:
  with connect() as c: c.execute("UPDATE allow_links SET used=NULL,decision='',used_by='' WHERE hash=? AND decision='pending'",(r['hash'],))
  raise
 with connect() as c: c.execute('UPDATE allow_links SET decision=? WHERE hash=?',(done.get('decision') or '',r['hash']))
 return dict(done,link='used',decided_by=by)

# ---- the portal: the hub's own account and hub admins ------------------------------------------------------------------------------------
def _by(actor): return ('You (portal)' if not actor else f"{actor['name']} ({ROLE_LABELS.get(actor['role'],'admin').lower()})")+VIA
def approval_link(token: str):
 """Admin (portal): what an alert's Allow link names, before you decide. state: waiting (Allow or Dismiss it with approval_link_allow or
 approval_link_dismiss), allowed (removals are already allowed there), answered (decided some other way, with decided_by when known), used
 (this link was used, with decided_by and decision) or expired (after 24 hours). Opening a link changes nothing."""
 with connect() as c: return _view(c,_row(c,token))
def approval_link_allow(token: str,_actor=None):
 """Admin (portal), fresh sign-in only: allow the removal an alert's Allow link names, exactly as Allow in Settings, Approvals (the key that
 asked may remove files and restore revisions in that project for an hour). The link works once."""
 by=_by(_actor)
 return _decide(token,by,lambda id: _approve(id,0,by,_actor))
def approval_link_dismiss(token: str,_actor=None):
 """Admin (portal): dismiss the removal an alert's Allow link names, as Dismiss in Settings, Approvals: the agent stays refused. The link
 works once."""
 by=_by(_actor)
 return _decide(token,by,lambda id: _decline(id,by,_actor))

# ---- a person's own page: maintainers, when the owner lets them decide ---------------------------------------------------------------------
def _theirs(c,key,r):
 """'' when this person decides the link's ask, else why not (said without the ask's details)."""
 got=_mine(c,key)
 if got is None: return "Only the hub's owner decides what waits on this hub"
 person,projects,keys=got
 if r['project'] not in projects: return 'Only the maintainers of that project decide it, and this alert is not yours to answer'
 ask=_own_ask(c,r)
 if ask and ask['key'] and (ask['key'] in keys or _key_person(c,ask['key'])==person['id']): return 'This is your own ask: it waits for someone else\'s yes'
 return ''
def approval_link_mine(key,token):
 """A person's view of an alert's Allow link (hubweb/sso_ops.me_approval_link): as approval_link when they decide that ask, else state
 not_yours with why and nothing else."""
 with connect() as c:
  r=_row(c,token); why=_theirs(c,key,r)
  return dict(state='not_yours',why=why) if why else _view(c,r)
def approval_link_decide_mine(key,token,decision):
 """A person's yes or no through an alert's Allow link (a fresh sign-in, hubweb/sso_ops.me_approval_link_decide). The same checks as their
 own approvals list (approvals.approval_decide_mine): a maintainer of that project, never their own ask, while the owner lets maintainers
 decide."""
 if decision not in ('approve','decline'): raise ValueError('decision must be approve or decline')
 with connect() as c:
  r=_row(c,token); why=_theirs(c,key,r)
  by=(_person_of(c,key)[1] or _key_label(c,key))+' (maintainer)'+VIA
 if why: raise Forbidden(why)
 return _decide(token,by,lambda id: approval_decide_mine(key,id,decision,via=VIA))
