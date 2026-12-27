"""What is open to the outside, on one page (hub 1.270.0; docs/open-to-the-outside.md, hubweb/open_ops.py, static/js/open-doors.js): every way in that somebody
opened, with what it lets in, who opened it, when it was last used, when it ends, and which operation closes it.

- It keeps nothing: no table, no setting. Each part below reads the rows its own feature keeps, as that feature's list does, and never calls a function that writes.
- Never a secret, a whole address or a hash: an answer holds names, times and ids that the portal shows already. Names somebody typed go through redact.
- A door is open, closed by a switch of its feature ("switch"), or stands on something else that keeps it shut for now ("held": its project is archived, its person's
  account is off). What was turned off by itself, or ended, is no door and is left out.
- Closing uses the door's own operation (hubweb/operations.py), with its own rights and its own fresh sign-in; close is there only when this reader may call it.
- Who reads it: owners, security admins, auditors. A door in a project a narrower admin may not open is only counted (hidden), and so is what only owners see.
- A part that cannot be read is named (unread), so that a page without a door never means more than it knows.

Not here: people's own sign-ins (Settings, People), the hub's sign-in page, a sealed break-glass code, and push alerts, which let nobody in."""
import json, re, time
from hubstore.admins import admin_may
from hubstore.db import connect
from hubstore.formats import _cut, _info
from hubstore.lookups import _multi_user
from hubstore.redact import redact

OW_UNUSED=30*86400    # not used for this long: worth a look
OW_MAX=1000           # rows in one answer, those that deserve a look first
OW_NAME=100
OW_GROUPS=dict(address='Whoever has the address',service='Programs and services with a key of their own',key='Your computers and connected apps')
OW_WEIGHT=dict(gone=4,unused=2,noend=1)
OW_KINDS=dict(share='Share link',progress='Progress page',online='Page online',outside='Address that starts work',calendar='Calendar address',preview='Opened preview',feed='Public marketplace',
 chat='Chat app',chat_account='Linked chat account',tracker='Issue tracker',api='Admin API key',scim='Provisioning token',sso='Sign-in provider',hub='Project shared with another hub',
 job='Job for another hub',market='Marketplace key',plugin='Plugin read key',window='Window for new apps',desktop='Desktop app alerts',app='Connected app',key="Computer's key",invite='Invite link')
_HUB_NAMES={'','the hub account','you (portal)','you','portal','an owner','an account from the hosting platform'}

def _name(v,other=''): return _cut(redact(' '.join(str(v or '').split())),OW_NAME) or other
def _json(v,default):
 try: d=json.loads(v or '')
 except (TypeError,ValueError): return default
 return d if isinstance(d,type(default)) else default
def _n(n,word): return f'{n} {word}'+('' if n==1 else 's')

class _Look:
 """One reading: who asks, what they may open, and the rows so far."""
 def __init__(self,c,actor,now):
  self.now=now; self.role=(actor or {}).get('role') or 'owner'; self.owner=self.role=='owner'; self.actor=actor; self.multi=_multi_user(c); self.doors=[]; self.sends=[]; self.hidden=0; self.pages=dict(share=0,progress=0,online=0); self.reopens=0
  self.projects={r['id']:r['name'] for r in c.execute('SELECT id,name FROM projects').fetchall()}
  self.people={r['id']:(r['name'],bool(r['disabled'])) for r in c.execute('SELECT id,name,disabled FROM users').fetchall()}; self.here={' '.join(n.split()).casefold() for n,off in self.people.values() if not off}
  self.mine=None
  from hubstore.guardrails import _stop
  self.stopped='Every agent is stopped (Settings, Security, Agent guardrails)' if (_stop(c) or {}).get('mode')=='pause' else ''   # no key gets in; read only, they still read
  if not self.owner:
   from hubstore.users import _projects_of
   u=c.execute('SELECT * FROM users WHERE id=?',((actor or {}).get('user') or '',)).fetchone(); self.mine=set(_projects_of(c,dict(u))) if u else set()
 def sees(self,project):
  return not project or self.mine is None or project in self.mine
 def person(self,id):
  """(name, whether they are no longer here) of who a row names by id; '' is the hub's own account."""
  if not id: return 'the hub account',False
  name,off=self.people.get(id) or ('someone who left',True); return name,off
 def said(self,by):
  """The same for a row that kept only the words, such as "Ann (co-owner)"."""
  by=' '.join(str(by or '').split()); plain=re.sub(r' \([^()]*\)$','',by).casefold()
  return by,bool(plain not in _HUB_NAMES and not plain.startswith(('admin api key ','admin api:')) and plain not in self.here and by.casefold() not in self.here)   # a name may end in brackets itself
 def away(self,c,person):
  """Why what this person opened answers nobody now, or '': each door asks the same (calendar_feed._cf_find, preview_open.po_check)."""
  from hubstore.preview_open import _paused
  return '' if not person else f"{self.person(person)[0]}'s own key is paused or was taken away" if _paused(c,person) else ''
 def add(self,group,kind,id,name,lets,by='',gone=False,project='',made=None,last=None,known=True,ends=None,may_end=False,state='open',why='',close=None,says='',go=None,first=''):
  """One door. close: (operation, arguments) of its own way to close it; first: what the feature calls it when it has no name."""
  if project and project not in self.projects: return
  if not self.sees(project): self.hidden+=1; return
  marks=[m for m,yes in (('gone',gone),('unused',known and self.now-(last or made or self.now)>OW_UNUSED),('noend',may_end and not ends)) if yes]
  d=dict(id=kind+':'+str(id),kind=kind,kind_name=OW_KINDS[kind],group=group,name=_name(name,first or OW_KINDS[kind]),lets=lets,project=project,project_name=_name(self.projects.get(project,'')),by=_name(by),made=made,last=last,last_known=known,
   ends=ends,state=state,why=_cut(redact(why or ''),200),marks=marks,go=go or {})
  if close and (not self.actor or admin_may(self.role,close[0])): d['close']=dict(op=close[0],args=close[1],says=says)
  self.doors.append(d)
 def send(self,kind,name,to,last=None,state='on',why='',project='',go=None):
  if project and project not in self.projects or not self.sees(project): return
  self.sends.append(dict(kind=kind,name=_name(name),to=_name(to),last=last,state=state,why=_cut(redact(why or ''),200),project=project,project_name=_name(self.projects.get(project,'')),go=go or {}))

# ---- pages: whoever has the address ----------------------------------------------------------------------------------------------------------------
_OPEN="off IS NULL AND (expires IS NULL OR expires>?)"
def _pages(c,x,table,kind,lets,close,panel):
 from hubstore.share_links import _sl_on
 on=_sl_on(c); why='Pages people outside can open are off: turning them on opens this again'
 for r in c.execute(f'SELECT * FROM {table} WHERE {_OPEN} ORDER BY made DESC',(x.now,)).fetchall():
  r=dict(r); by,gone=x.said(r['by']); name=r['label'] if kind=='share' else r['title']
  if r['project'] in x.projects: x.reopens+=not on; x.pages[kind]+=on   # of every project: the switch asks nobody which
  x.add('address',kind,r['id'],name,lets(r),by,gone,r['project'],r['made'],r['last_view'],True,r['expires'],True,'open' if on else 'switch','' if on else why,close(r),'It opens nothing from now on. An owner can turn it on again.',dict(project=r['project'],panel=panel))
def _shares(c,x):
 def lets(r):
  o=_json(r['options'],{}); n=len(o.get('include') or [])
  return f"Reads the files of {_n(n,'folder')}" if n else 'Reads the files of the project' if not r['revision'] else f"Reads the files of revision {r['revision']}"
 _pages(c,x,'share_links','share',lambda r:lets(r)+(' and the list of saves' if _json(r['options'],{}).get('history') else ''),lambda r:('share_link_off',dict(id=r['id'])),'share-links-panel')
def _progress(c,x): _pages(c,x,'progress_pages','progress',lambda r:'Reads the page an owner wrote about how it goes',lambda r:('progress_off',dict(id=r['id'])),'progress-pages-panel')
def _online(c,x):   # 1.333.0
 from hubstore.online_pages import _on_conf
 on=_on_conf(c)['on']; why='Pages online are off: turning them on opens this again'
 for r in c.execute(f'SELECT id,project,name,revision,first,by,last_view,expires FROM online_pages WHERE {_OPEN} ORDER BY first DESC',(x.now,)).fetchall():
  by,gone=x.said(r['by']); x.pages['online']+=on and r['project'] in x.projects
  x.add('address','online',r['id'],r['name'],f"Shows a page of the project, as of revision {r['revision']}",by,gone,r['project'],r['first'],r['last_view'],True,r['expires'],True,'open' if on else 'switch','' if on else why,('online_down',dict(id=r['id'])),
   'The page is gone for everybody. An owner can put it back.',dict(project=r['project'],panel='online-pages-panel'))
def _outside(c,x):
 from hubstore.outside import _od_closed
 for r in c.execute("SELECT * FROM outside_doors WHERE state<>'off' ORDER BY made DESC").fetchall():
  r=dict(r); what=dict(task='Starts a task an owner wrote',person='Gives a person a task an owner wrote',alert='Sends an alert')[r['then_']]
  lets='Shows what comes and starts nothing yet' if r['state']=='listen' else what+(', each after a yes' if r['ask'] and r['then_']=='task' else ', without asking' if r['then_']=='task' else '')
  _,gone=x.person(r['owner']); shut=_od_closed(c,r)
  x.add('address','outside',r['id'],r['name'],lets,r['by_name'],gone,r['project'],r['made'],r['last_at'],True,None,False,'held' if shut else 'open',shut,('outside_off',dict(project_id=r['project'],id=r['id'])),
   'It answers nothing from now on. An owner can turn it on again.',dict(project=r['project'],panel='outside-panel'))
def _calendars(c,x):
 from hubstore.admins import _role
 me=(x.actor or {}).get('user') or ''
 for r in c.execute('SELECT owner,names,made,read_at FROM calendar_feeds').fetchall():
  name,gone=x.person(r['owner']); yours=x.owner and r['owner']==me
  shut='' if not r['owner'] else 'It is another person\'s, and this hub is for one person' if not x.multi else f'{name} is no owner now' if _role(c,r['owner'])!='owner' else x.away(c,r['owner'])
  x.add('address','calendar',r['owner'] or 'hub',f'Calendar of {name}' if r['owner'] else "Calendar of the hub account",'Reads what runs next and when'+(', with the names' if r['names'] else ', without names'),name,gone,'',r['made'],r['read_at'],state='held' if shut else 'open',why=shut,
   close=('calendar_feed_off',{}) if yours else None,says='The address stops now and for good. A new one can be made at any time.',go=dict(view='week'))
def _previews(c,x):
 from hubstore.preview_open import _allowed, _title
 for r in c.execute('SELECT o.* FROM preview_openings o WHERE o.closed IS NULL AND o.expires>? ORDER BY o.created DESC',(x.now,)).fetchall():
  name,gone=x.person(r['person']); no=_allowed(c,r['project']); shut='' if no else x.away(c,r['person'])
  x.add('address','preview',r['id'],_title(c,r['preview']),'Opens the app that a task made, on one computer' if r['task'] else 'Opens this project as an app, on one computer',name,gone,r['project'],r['created'],r['last_used'],True,r['expires'],True,'switch' if no else 'held' if shut else 'open','Opening previews is off' if no else shut,
   ('board_preview_close',dict(opening=r['id'])),'The page stops now. It can be opened again '+('from the task.' if r['task'] else 'from the plugin that shows it.'),dict(tab='projects',panel='preview-open-panel'),'A preview')
def _market(c,x):
 from hubstore.marketplace import _mk_settings
 s=_mk_settings(c); go=dict(tab='plugins',panel='market-publish')
 if s['public']: x.add('address','feed','public','What this hub shares with everybody','Reads the skills and plugins listed there, without a key',known=False,close=('market_hub_set',dict(public=False)),says='Only hubs that hold a key read it from now on.',go=go)
 for r in c.execute('SELECT id,label,made,by,last_read FROM market_keys ORDER BY made DESC').fetchall():
  by,gone=x.said(r['by']); x.add('service','market',r['id'],r['label'],'Reads the skills and plugins this hub shares',by,gone,'',r['made'],r['last_read'],state='open' if s['publish'] else 'switch',why='' if s['publish'] else 'Publishing is off',
   close=('market_key_remove',dict(id=r['id'])),says='The hub that holds it reads nothing more from here. This cannot be undone: it would need a new key.',go=go)

# ---- services, each with a key or a signature of its own --------------------------------------------------------------------------------------------
def _chat(c,x):
 from hubstore.chat_actions import CHAT_ACTIONS, CHAT_APPS, _chat_conf
 conf=_chat_conf(c); go=dict(tab='integrations',panel='integrations-chat')
 for app,name in CHAT_APPS.items():
  if conf[app]['on']: x.add('service','chat',app,name,'Commands from linked accounts: '+(', '.join(CHAT_ACTIONS[a] for a in conf['actions'] if a in CHAT_ACTIONS) or 'none'),last=conf[app]['seen'],known=bool(conf[app]['seen']),
   close=('chat_settings_set',{app+'_on':False}),says=f'Commands and buttons from {name} do nothing from now on. Linked accounts stay linked.',go=go)
 for r in c.execute('SELECT * FROM chat_links ORDER BY created DESC').fetchall():
  name,gone=x.person('' if r['account']=='owner' else r['account'][5:]); on=r['app'] in conf and conf[r['app']]['on']; app=CHAT_APPS.get(r['app'],r['app']); shut='' if r['account']=='owner' else 'It is another person\'s, and this hub is for one person' if not x.multi else f"{name}'s account is off" if gone else ''
  x.add('service','chat_account',r['id'],f"{r['chat_name']} in {app}",f'Acts as {name}',name,gone,'',r['created'],r['last_used'],state='switch' if not on else 'held' if shut else 'open',why=shut if on else f'{app} is off',close=('chat_link_remove',dict(id=r['id'])),
   says='That chat account can do nothing here until it is linked again.',go=go)
def _trackers(c,x):
 from hubstore.trackers import TK_KINDS, _tk_settings
 go=dict(tab='integrations',panel='settings-trackers')
 for r in c.execute('SELECT * FROM tracker_links ORDER BY created DESC').fetchall():
  r=dict(r); s=_tk_settings(r); kind=TK_KINDS.get(r['kind'],r['kind'])
  if r['hook_secret']: x.add('service','tracker',r['id'],r['name'],f'{kind} starts work from an issue',made=r['created'],last=r['last_hook'],state='switch' if s['paused'] else 'open',why='This link is paused' if s['paused'] else '',
   close=None if s['paused'] else ('tracker_link_set',dict(id=r['id'],settings=dict(paused=True))),says='The link is paused: nothing starts from its issues, and nothing is written back, until you resume it.',go=go)
  x.send('Issue tracker',r['name'],r['site'] or kind,r['last_poll'],'paused' if s['paused'] else 'fails' if r['state']=='error' else 'on',r['error'] if r['state']=='error' else '',go=go)
def _api(c,x):
 from hubstore.admin_api import _ak_state
 for r in c.execute('SELECT id,label,scopes,created,created_by,expires,last_used FROM admin_api_keys ORDER BY created DESC').fetchall():
  st=_ak_state(r,x.multi,x.now)
  if st=='expired': continue
  by,gone=x.said(r['created_by']); x.add('service','api',r['id'],r['label'],'May: '+', '.join(_json(r['scopes'],[])),by,gone,'',r['created'],r['last_used'],True,r['expires'],True,'open' if st=='ok' else 'held','' if st=='ok' else 'It works again once it has an end date',
   ('admin_api_revoke',dict(id=r['id'])),'Scripts that use it stop working. This cannot be undone: they would need a new key.',dict(tab='security',panel='settings-admin-api'))
def _scim(c,x):
 rows=c.execute('SELECT id,label,created,created_by,last_used FROM scim_tokens ORDER BY created DESC').fetchall()
 if not x.owner: x.hidden+=len(rows); return   # owners alone read the provisioning settings (hubstore/admins.py OWNERS_ONLY)
 for r in rows:
  by,gone=x.said(r['created_by']); x.add('service','scim',r['id'],r['label'],'Adds, changes and turns off people',by,gone,'',r['created'],r['last_used'],state='open' if x.multi else 'held',why='' if x.multi else 'This hub is for one person',
   close=('scim_token_revoke',dict(id=r['id'])),says='Your identity provider is refused from now on. People it made stay. This cannot be undone: it would need a new token.',go=dict(tab='people',panel='scim-panel'))
def _sso(c,x):
 used={r[0]:r[1] for r in c.execute('SELECT provider,max(last_seen) FROM sso_identities GROUP BY provider').fetchall()}
 for r in c.execute('SELECT provider,max(last_seen) FROM sso_owner GROUP BY provider').fetchall(): used[r[0]]=max(used.get(r[0]) or 0,r[1] or 0) or None
 linked={r[0] for r in c.execute('SELECT provider FROM sso_owner').fetchall()}
 for r in c.execute('SELECT id,data,created FROM sso_providers ORDER BY created').fetchall():
  d=_json(r['data'],{})
  if not d.get('enabled'): continue
  held='' if x.multi or r['id'] in linked else 'This hub is for one person, and no account of yours is linked there'
  x.add('service','sso',r['id'],d.get('name'),('Signs people in'+(', new ones too' if d.get('create_people') else ', those you invited')) if x.multi else "Signs the hub's own account in",made=r['created'],last=used.get(r['id']),state='held' if held else 'open',why=held,
   go=dict(tab='people',panel='settings-sso'))
def _invites(c,x):
 """1.332.0: open invite links, each worth one passkey for one person (hubstore/invites.py). The passkeys people made are their sign-ins: Settings, People."""
 from hubstore.invites import _inv_dead
 go=dict(tab='people',panel='settings-invites')
 for r in c.execute("SELECT * FROM invite_links WHERE state='open' AND expires>? ORDER BY created DESC",(x.now,)).fetchall():
  by,gone=x.said(r['by_name']); name,_=x.person(r['user']); dead=_inv_dead(c,r,x.now)
  x.add('address','invite',r['id'],f'Invite for {name}','Lets one person make a passkey and sign in as '+name+(', with a code' if r['code'] else ', without a code'),by,gone,'',r['created'],None,False,r['expires'],True,'held' if dead else 'open',dead[:1].upper()+dead[1:],
   ('invite_link_withdraw',dict(id=r['id'])),'The link never opens again. The person stays on the hub without a way in until an owner makes a new one.',go)
def _hubs(c,x):
 for r in c.execute('SELECT s.*,t.last_seen,t.read_only,t.expires FROM peer_shares s JOIN tokens t ON t.id=s.key ORDER BY s.created DESC').fetchall():
  if r['expires'] and r['expires']<=x.now: continue
  by,gone=x.said(r['by']); x.add('service','hub',r['id'],r['name'],'Reads the project' if r['read_only'] else 'Reads the project and saves to it',by,gone,r['project'],r['created'],r['last_seen'],True,r['expires'],False,state='held' if x.stopped else 'open',why=x.stopped,
   close=('peer_share_remove',dict(id=r['id'])),says='The other hub reads and sends nothing more. What it has already stays there. Sharing again needs a new code.',go=dict(project=r['project'],panel='peer-hubs-panel'))
 for r in c.execute("SELECT j.id,j.project,j.name,j.partner,j.files,j.created,j.by,j.expires,t.last_seen FROM pj_jobs j JOIN tokens t ON t.id=j.key WHERE j.state IN ('offered','fetched') AND j.expires>? ORDER BY j.created DESC",(x.now,)).fetchall():
  by,gone=x.said(r['by']); x.add('service','job',r['id'],f"{r['name']} for {r['partner']}",f"Reads {_n(len(_json(r['files'],{}) or _json(r['files'],[])),'file')} and sends back one result",by,gone,r['project'],r['created'],r['last_seen'],True,r['expires'],True,state='held' if x.stopped else 'open',why=x.stopped,
   close=('peer_job_revoke',dict(id=r['id'])),says='The job ends now. What the other hub has fetched stays there.',go=dict(project=r['project'],panel='peer-hubs-panel'))
 for r in c.execute('SELECT project,name,url,last_ok,state,why FROM peer_links ORDER BY created DESC').fetchall():
  x.send('Project from another hub',r['name'],_host(r['url']),r['last_ok'],'on' if r['state']=='on' else 'paused',r['why'],r['project'],dict(project=r['project'],panel='peer-hubs-panel'))
def _plugins(c,x):
 from hubstore import plugins as pl
 hub=pl._pl_hub(c)
 for r in c.execute('SELECT k.plugin,k.made,k.by,k.used,p.state,p.manifest FROM plugin_data_keys k JOIN plugins p ON p.id=k.plugin ORDER BY k.made DESC').fetchall():
  on=hub['on'] and r['state']=='on'; by,gone=x.said(r['by']); x.add('service','plugin',r['plugin'],_json(r['manifest'],{}).get('name') or r['plugin'],'Reads what was approved for this plugin',by,gone,'',r['made'],r['used'],state='open' if on else 'switch',
   why='' if on else 'Plugins are off' if not hub['on'] else 'The plugin is off',close=('plugin_data_key_remove',dict(id=r['plugin'])),says='The program that reads with it stops. This cannot be undone: it would need a new key.',go=dict(tab='plugins'))
def _window(c,x):
 r=c.execute("SELECT data FROM login_secrets WHERE kind='register_window'").fetchone(); w=_json(r[0],{}) if r else {}   # hubweb/portal_login.py: open for ten minutes at most
 if w.get('uses',0)>0 and w.get('until',0)>x.now: x.add('service','window','now','New apps may ask to be connected',f"Lets {_n(w['uses'],'more app')} ask for your approval",known=False,ends=w['until'],
  close=('connector_window_close',{}) if not x.actor else None,says='No new app can ask from now on.',go=dict(view='connections'))   # the hub's own account alone (HUB_ACCOUNT_ONLY)
def _desktops(c,x):
 seen={r['target']:r['at'] for r in c.execute('SELECT target,at FROM notify_desktop_seen').fetchall()}
 for table,mine in (('notify_targets',True),('notify_person_targets',False)):
  for r in c.execute(f"SELECT * FROM {table} WHERE kind='desktop' AND enabled=1").fetchall():
   name,gone=('the hub account',False) if mine else x.person(r['user'])
   x.add('service','desktop',r['id'],r['name'] if mine else f'Desktop app of {name}','Reads the alerts sent to it',name,gone,'',r['created'],seen.get(r['id']),close=('notify_target_remove',dict(id=r['id'])) if mine else None,
    says='The app gets no more alerts until you press Get alerts in this app there.',go=dict(page='static/alerts.html') if mine else {})

# ---- computers and apps ------------------------------------------------------------------------------------------------------------------------------
def _keys(c,x):
 from hubstore.key_life import _hygiene_view
 from hubstore.policy import _paused, _policy
 taken={r[0] for q in ('SELECT key FROM peer_shares','SELECT key FROM pj_jobs') for r in c.execute(q).fetchall()}
 rows=[dict(r) for r in c.execute("SELECT id,label,created,last_seen,read_only,expires,info,restricted FROM tokens ORDER BY created DESC").fetchall() if not r['id'].startswith('ps_') and r['id'] not in taken]   # ps_: a person's browser session
 life=_hygiene_view(c,[r['id'] for r in rows],x.now); whose={r[0]:r[1] for r in c.execute('SELECT token,user FROM token_users').fetchall()}; policy=_policy(c); held={r[0] for r in c.execute('SELECT subject FROM guardrail_rules WHERE paused=1').fetchall()}
 admins={r[0] for r in c.execute('SELECT user FROM hub_admins').fetchall()}   # as hubstore/admins.py admin_preflight: their keys, and the hub account's own, are an owner's to take away
 grants={}; renews={r[0]:r[1] for r in c.execute('SELECT token_id,refresh_expires FROM oauth_grants').fetchall()} if any(r['id'].startswith('oc_') for r in rows) else {}
 for r in c.execute('SELECT device,count(*) AS n FROM grants GROUP BY device').fetchall(): grants[r['device']]=r['n']
 for r in rows:
  app=r['id'].startswith('oc_'); h=life.get(r['id'],{}); ends=renews.get(r['id']) if app else min([t for t in (r['expires'],h.get('replace_by')) if t],default=None)
  if ends and ends<=x.now: continue   # it opens nothing any more
  user=whose.get(r['id'],''); name,gone=x.person(user); why=''
  if user and (gone or not x.multi): why=f"{name}'s account is off" if gone else 'It is another person\'s, and this hub is for one person'
  elif r['id'] in held: why='It is paused'
  elif _paused(policy,r,x.now): why='It rests, since nobody used it for long'
  elif x.stopped: why=x.stopped
  x.add('key','app' if app else 'key',r['id'],r['label'] if not app else r['label'].removeprefix('Connector: '),('Reads' if r['read_only'] else 'Reads and saves')+(f", {_n(grants.get(r['id'],0),'project')}" if r['restricted'] else ', every project it may' if user else ', every project'),
   name,gone,'',r['created'],max(r['last_seen'] or 0,h.get('last_used') or 0) or None,True,ends,not app,'held' if why else 'open',why,('tokens_revoke',dict(id=r['id'])) if x.owner or user and user not in admins else None,
   'It must be approved again to connect.' if app else f"{_info(r['info']).get('hostname') or 'The computer'} can no longer reach the hub with it. This cannot be undone: it would need a new key.",dict(view='connections'))

# ---- what the hub sends to ------------------------------------------------------------------------------------------------------------------------------
def _host(url):
 from urllib.parse import urlsplit
 try: return urlsplit(url or '').hostname or ''
 except ValueError: return ''
def _webhooks(c,x):
 for r in c.execute('SELECT name,host,enabled,paused,last_ok,last_error,fails FROM webhooks ORDER BY created DESC').fetchall():
  x.send('Event webhook',r['name'] or r['host'],r['host'],r['last_ok'],'paused' if r['paused'] or not r['enabled'] else 'fails' if r['fails'] else 'on',r['last_error'] if r['fails'] else '',go=dict(tab='integrations',panel='integrations-webhooks'))
def _git(c,x):
 for r in c.execute('SELECT project,provider,api,repo,state,why,last_ok FROM git_links ORDER BY created DESC').fetchall():
  x.send('Git link',r['repo'],_host(r['api']),r['last_ok'],'on' if r['state']=='on' else 'paused',r['why'],r['project'],dict(project=r['project'],panel='git-link-panel'))

OW_PARTS=(('share links',_shares),('progress pages',_progress),('pages online',_online),('addresses that start work',_outside),('calendar addresses',_calendars),('opened previews',_previews),('the marketplace',_market),('chat apps',_chat),('issue trackers',_trackers),
 ('admin API keys',_api),('provisioning tokens',_scim),('sign-in providers',_sso),('invite links',_invites),('other hubs',_hubs),('plugins that read data',_plugins),('the window for new apps',_window),('desktop apps',_desktops),('computers and apps',_keys),('event webhooks',_webhooks),('Git links',_git))
def _order(d,now): return (d['state']!='open',-sum(OW_WEIGHT[m] for m in d['marks']) if d['state']=='open' else 0,list(OW_GROUPS).index(d['group']),d['last'] or 0,d['name'].casefold(),d['id'])
def open_doors_of(actor,brief=False,now=None):
 """{open: how many of pages and services answer now, keys: of computers and apps, look: how many deserve a look, look_keys: how many of those are keys, doors, sends, hidden, unread, ...}. brief: the numbers alone."""
 now=now or time.time()
 with connect() as c: x=_Look(c,actor,now)
 unread=[]
 for name,part in OW_PARTS:
  had=len(x.doors),len(x.sends),x.hidden,x.reopens,dict(x.pages)
  try:
   with connect() as c: part(c,x)
  except Exception: unread.append(name); del x.doors[had[0]:]; del x.sends[had[1]:]; x.hidden,x.reopens,x.pages=had[2:]   # all of a part or none of it, and its name on the page
 live=[d for d in x.doors if d['state']=='open']; ways=[d for d in live if d['group']!='key']
 out=dict(open=len(ways),keys=len(live)-len(ways),look=sum(bool(d['marks']) for d in live),look_keys=sum(bool(d['marks']) for d in live if d['group']=='key'),hidden=x.hidden,unread=unread,pages=x.pages,reopens=x.reopens)
 if brief: return out
 x.doors.sort(key=lambda d:_order(d,now))
 return dict(out,doors=x.doors[:OW_MAX],more=max(0,len(x.doors)-OW_MAX),sends=x.sends[:OW_MAX],groups=OW_GROUPS,unused_days=OW_UNUSED//86400,can_close_pages=bool(sum(x.pages.values())) and admin_may(x.role,'share_links_hub_set'))
