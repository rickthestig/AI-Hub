"""Setup guide (hub 1.94.0, docs/setup-guide.md): a walk through the choices a new owner should make, opened from static/setup-guide.html.

A downloaded hub starts with defaults that suit one person trying it out: new keys and apps may do everything, the board runs in the
background, updates ask first, a new Git link commits and pushes after each save, and so on. The guide shows each of those choices with what it
is now, why it matters and the other choices, so the owner decides once instead of finding out later. It changes nothing by itself: every
button calls the setting's own operation (hub_mode_set, access_settings_set, board_settings_set, updates_settings_set, hub_identity_set,
teamwork_settings_set, approval_rule_set), so each keeps its own checks, its fresh sign-in and its audit line. The guide only remembers which
steps the owner has looked at (kept, changed or skipped) and whether it is finished.

A one-person hub gets the steps one person needs; a multi-user hub gets those and the team's (people and team sign-in, hub admins, what every
person can read, teamwork defaults, approvals, records). Each step is built from the live settings every time it is read, so it never shows a
stale value.

Fresh hubs only: start() runs when the server starts. A hub with no record yet is "open" (the portal's front page offers the guide) when it has
no keys, no people and no projects apart from the built-in ones (ids starting builtin-), and "existing" otherwise, so a hub that was already in
use before this version is never pushed into it. Either way the owner can open it from Settings, General.

Stored as one JSON value in meta('setup_guide'): {state: open|done|existing, marks: {step: kept|changed|skipped}, since, done_at}. No new table.
Portal operations (hubweb/operations.py): setup_guide (a read, not written to the older portal log), setup_guide_mark and setup_guide_finish.
Owners only (hubstore/admins.py denies every other role by default)."""
import json, time
import store
from hubweb import login_creds as lc, portal_login

KEY='setup_guide'
STATES=('open','done','existing')
MARKS=('kept','changed','skipped')
PORTAL='../'   # the guide page is static/setup-guide.html, so the portal is one folder up

def _read(c):
 row=c.execute('SELECT value FROM meta WHERE key=?',(KEY,)).fetchone()
 if not row: return None
 try: v=json.loads(row[0])
 except ValueError: return None
 return v if isinstance(v,dict) and v.get('state') in STATES else None
def _write(c,v): c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(KEY,json.dumps(v,sort_keys=True)))
def _in_use(c):
 """True when the hub already has keys, people or projects of its own (the built-in projects every hub gets do not count)."""
 if c.execute('SELECT 1 FROM tokens LIMIT 1').fetchone(): return True
 if c.execute('SELECT 1 FROM users LIMIT 1').fetchone(): return True
 return c.execute("SELECT 1 FROM projects WHERE substr(id,1,8)!='builtin-' LIMIT 1").fetchone() is not None
def _record(c):
 v=_read(c)
 if v is None:
  v=dict(state='existing' if _in_use(c) else 'open',marks={},since=int(time.time()))
  _write(c,v)
 return v
def start():
 """At server start: decide once whether this is a fresh hub (the guide is offered) or one that was already in use (it is not)."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); return _record(c)['state']
def offered():
 """True while the portal's front page should offer the guide."""
 with store.connect() as c: return _record(c)['state']=='open'

# ---- the steps ------------------------------------------------------------------------------------------------------------------------------
def _yes(v): return 'On' if v else 'Off'
def _choice(id,label,text,current,*calls,confirm=''):
 out=dict(id=id,label=label,text=text,current=bool(current),apply=[dict(op=op,args=args) for op,args in calls])
 if confirm: out['confirm']=confirm
 return out
def _step(id,title,why,now=(),choices=(),links=(),notes=(),field=None,team=False):
 out=dict(id=id,title=title,why=why,now=[list(x) for x in now],choices=list(choices),links=[list(x) for x in links],notes=list(notes),team=team)
 if field: out['field']=field
 return out

def _mode_step(mode):
 return _step('mode','Who uses this hub',
  'A hub for one person treats every key as yours. A hub for a team adds people, roles, project members, team sign-in and more controls '
  '(locks that are enforced, approvals for other people\'s deploys, hub admins). You can switch later; going back to one person turns '
  'other people\'s keys off until you switch again.',
  now=[('Mode','Just me' if mode=='single' else 'A team')],
  choices=[_choice('single','Just me','One owner. The guide shows the steps one person needs.',mode=='single',('hub_mode_set',dict(mode='single'))),
           _choice('multi','A team','Several people with their own sign-in. The guide adds the team\'s steps.',mode=='multi',('hub_mode_set',dict(mode='multi')))],
  links=[('Settings, Teamwork',PORTAL+'#settings/teamwork')])

def _name_step():
 i=store.hub_identity(); b=i.get('branding') or {}
 return _step('name','Name and logo',
  'The name shows in the browser tab, the sidebar, on the sign-in pages and in passkey prompts. A logo and tab icon of your own are optional.',
  now=[('Name',i['name']),('Logo',_yes(b.get('logo'))),('Tab icon','Your own' if b.get('icon') else 'The hub\'s')],
  field=dict(op='hub_identity_set',arg='name',label='Hub name',value=i['name'],max=i.get('max_name',40)),
  links=[('Logo, tab icon and sidebar links',PORTAL+'#settings/general')])

def _signin_step(mode):
 m=lc.methods(); on=portal_login.required()
 now=[('Portal sign-in','Required' if on else 'Not asked (only the login in front of the hub, if any)'),('Passkey',_yes(m.get('passkey'))),('Password and authenticator',_yes(m.get('password')))]
 notes=[] if on else ['Without portal sign-in, anyone who gets past the login in front of the hub (or anyone on your network, if there is none) can use the portal.']
 if mode=='single':
  prov=store.sso_providers().get('owner') or []
  now.append(('Your own provider','Linked' if prov else 'Not linked'))
  return _step('signin','How you sign in',
   'Passkeys are the easiest strong sign-in. If you already run a sign-in provider (Keycloak, Authentik, Authelia, Google or Microsoft), '
   'you can link your one account there instead of, or beside, a passkey. Only your account signs in that way; nobody else is let in.',
   now=now,notes=notes,
   links=[('Sign-in and passkeys',PORTAL+'#settings/account/signin'),('Add a passkey',PORTAL+'#settings/account/signin/passkeys'),('Your own sign-in provider',PORTAL+'#settings/account/signin/sso')])
 sso=store.sso_providers()
 now+=[('Team sign-in providers',str(len([p for p in sso.get('providers',[]) if p.get('enabled',True)]))),('Open invites',str(len(sso.get('invites',[]))))]
 return _step('signin','How you and your team sign in',
  'You keep your own passkey or password. People sign in with your team\'s provider (OIDC, such as Okta, Entra, Google, Keycloak or Authentik) '
  'or with an invite. Team sign-in needs portal sign-in on.',
  now=now,notes=notes,
  links=[('Your own sign-in',PORTAL+'#settings/account/signin'),('Team sign-in and invites',PORTAL+'#settings/people')])

OPEN=dict(new_keys='full',new_keys_scope='all',connectors='full',connectors_scope='all',connector_sending='allow',skill_publish='anyone',deploys='auto')
CAREFUL=dict(new_keys='write',new_keys_scope='granted',connectors='write',connectors_scope='granted',connector_sending='block',skill_publish='portal',deploys='approve')
def _access_step():
 a=store.access_settings(); now_set={k:a.get(k) for k in OPEN}
 label=dict(full='everything',write='save but not publish skills',read='read only')
 now=[('New computer keys',label.get(a['new_keys'],a['new_keys'])+(', every project' if a['new_keys_scope']=='all' else ', only projects you grant')),
      ('New apps (connectors)',label.get(a['connectors'],a['connectors'])+(', every project' if a['connectors_scope']=='all' else ', only projects you grant')),
      ('Apps may hand work to your computers','Yes' if a['connector_sending']=='allow' else 'No'),
      ('Who publishes skills',dict(anyone='Any key',first='The key that first published it, and you',portal='Only you, in the portal').get(a['skill_publish'],a['skill_publish'])),
      ('Saves reach home computers',dict(auto='At once',approve='After your yes',granted='At once from granted keys, others wait').get(a['deploys'],a['deploys']))]
 mix=now_set not in (OPEN,CAREFUL)
 return _step('access','What new keys and apps may do',
  'Every computer you sign in and every app you connect gets a key. As installed, a new key may read and change every project, publish '
  'skills, and its saves reach your home computers at once. The careful set starts each key with less, and you grant more where needed.',
  now=now,
  choices=[_choice('open','Open (as installed)','Simplest for one person trying the hub. Every key may do everything.',now_set==OPEN,('access_settings_set',dict(settings=dict(OPEN)))),
           _choice('careful','Careful','New keys and apps save but never publish skills, see only projects you grant, apps cannot hand work to your computers, only you publish skills, and saves wait for your yes before they reach home computers.',now_set==CAREFUL,('access_settings_set',dict(settings=dict(CAREFUL))))],
  notes=['These are your own mix of settings. Either button replaces them.'] if mix else [],
  links=[('Every access setting',PORTAL+'#settings/security')])

def _board_step():
 b=store.board_settings()
 now=[('Board','Running' if b['running'] else 'Off'),('Before board work runs on a computer','Ask there first' if b['ask_first'] else 'Runs in the background'),
      ('Tools the leader names','Used (added to the project)' if b.get('use_tools',True) is not False else 'Not used'),('Folders outside a task\'s own','Each waits for your OK'),('Any installed agent may take work',_yes(b.get('any_agent')))]
 return _step('board','The agent board',
  'The board hands tasks to agents on your computers. As installed it runs that work in the background, with no question on the computer, '
  'and asks you only when a task needs a folder outside its own. You can have each piece of work ask on the computer first, or turn the board off.',
  now=now,
  choices=[_choice('background','Run in the background (as installed)','Work starts on its own on a computer that has the agent.',b['running'] and not b['ask_first'],('board_settings_set',dict(running=True,ask_first=False))),
           _choice('ask','Ask on the computer first','Each piece of board work shows a question on the computer before it runs.',b['running'] and b['ask_first'],('board_settings_set',dict(running=True,ask_first=True))),
           _choice('off','Board off','Nothing is handed out until you turn it back on.',not b['running'],('board_settings_set',dict(running=False)))],
  links=[('Settings, Tasks and board',PORTAL+'#settings/tasks')])

def _updates_step(mode):
 u=store.updates_status(); s=u['settings']; src=(u.get('updater') or {}).get('source') or {}
 now=[('Checks for updates',f"every {s['check_hours']} hours" if s['check_hours'] else 'only when you ask'),
      ('Installs','by itself' if s['install']=='auto' else 'after your yes'),
      ('Updater on the hub\'s computer','seen' if (u.get('updater') or {}).get('seen') else 'not seen yet')]
 if src.get('source'): now.append(('Updates come from',dict(release='releases only',branch='new commits on a branch',auto='new commits, or releases when there are none').get(src['source'],src['source'])))
 notes=['Where updates come from is set on the hub\'s computer, not here: python update.py configure --source release (releases only), branch '
        '(every new commit) or auto. Your own changes to the hub\'s files are kept through an update; a clash stops the update and asks you.']
 if mode=='single':
  choices=[_choice('ask','Ask me before installing (as installed)','An update waits in Settings, Updates until you say yes.',s['install']!='auto',('updates_settings_set',dict(install='ask'))),
           _choice('auto','Install by itself','The updater installs each update it finds, and rolls back if the hub does not come back healthy.',s['install']=='auto',('updates_settings_set',dict(install='auto')))]
 else:
  now.append(('Who approves an update','owners' if s['approvers']=='owners' else 'owners and security admins'))
  notes.append('On a hub for a team every update waits for a yes.')
  choices=[_choice('owners','Owners approve updates (as installed)','',s['approvers']=='owners',('updates_settings_set',dict(approvers='owners'))),
           _choice('owners_security','Owners and security admins approve','',s['approvers']=='owners_security',('updates_settings_set',dict(approvers='owners_security')))]
 return _step('updates','Updates',
  'The updater on the hub\'s computer fetches new versions from GitHub and installs them with a backup it can roll back to.',
  now=now,choices=choices,notes=notes,links=[('Settings, Updates',PORTAL+'#settings/updates')])

RECOVERY='#settings/security/main'   # Encryption, Show the recovery key (static/js/encryption.js)
def _safety_step():
 o=store.offsite_get(); n=store.notify_settings()
 return _step('safety','Backups, the recovery key and alerts',
  'The hub keeps daily backups on its own disk. Copies somewhere else (another disk, a NAS or a cloud bucket) survive the disk failing. '
  'Write down the recovery key and keep it somewhere other than this computer: without it, encrypted backups, off-disk copies and the hub\'s '
  'encrypted secrets cannot be opened when this computer is lost. Nobody can make it again for you. '
  'Alerts tell you on your phone, computer or a chat channel when an agent waits for you, a deploy fails or something security-related happens.',
  now=[('Copies off this disk','On' if o.get('enabled') else 'Off'),('Recovery key','Written down' if o.get('key_saved') else 'Not written down yet'),('Alerts','On' if n.get('enabled') else 'Off')],
  links=[('Write down the recovery key',PORTAL+RECOVERY),('Backups and off-disk copies',PORTAL+'#settings/data'),('Alerts and notifications','alerts.html')])

def _git_step():
 d=store.GL_DEFAULTS
 return _step('git','Linking a project to GitHub, GitLab or Azure DevOps',
  'Each project can be linked to a branch. A new link starts like this, and the Link form lets you change it before the first sync:',
  now=[('Your saves','Committed straight to the branch' if d['owner']=='commit' else d['owner']),
       ('Pushing','After each save' if d['push']=='each_save' else 'Offered, then pushed after your yes'),
       ('Merging with failing or missing checks','Allowed' if d['no_ci']=='allow' and not d['ci_gate'] else 'Held'),
       ('Commit signing','Off' if not d['sign'] else 'On')],
  notes=['If you would rather review first, choose "Ask me after it passes" for pushing when you link a project. Nothing is linked until you do it.'],
  links=[('Projects',PORTAL+'#projects')])

def _kit_step():
 return _step('kit','Agent Kit on your computers',
  'The Agent Kit gives each agent the hub\'s tools and rules. What it does as installed:',
  now=[('Hub tools','Allowed without asking (install_kit.py --no-allow-hub-tools turns that off, and it is remembered)'),
       ('Saving','Agents save a checkpoint to the hub after each major change without asking'),
       ('End-of-turn hook','Uploads the turn\'s prompt and the agent\'s last answer as the checkpoint\'s notes'),
       ('Which conversation comes back','Reported to the hub; "report_conversations": false in agent.json stops it')],
  notes=['Install the end-of-turn hook (aihub.py install <agent>) only on computers where you want prompts and answers kept on the hub. '
         'Nothing is installed on a computer until you run the Kit there.',
         'You have rules and chats already? Bring in on the Memories page turns them into memories, and you pick which.'],   # hub 1.250.0
  links=[('Computers',PORTAL+'#connections'),('Bring in, on Memories',PORTAL+'#memories')])

def _github_step():
 return _step('copy','Keeping your own copy on GitHub',
  'If you keep the hub\'s package in a GitHub repository, its workflow (.github/workflows/build-and-release.yml) tests every push to main and, '
  'when the version in server.py rises, publishes a GitHub release and a signed container image on ghcr.io.',
  notes=['To stop releases, delete that workflow file or turn it off in the repository\'s Actions tab before your first push.',
         'Before making a repository public, look through its history for passwords, keys and addresses you would not share.',
         'Install or move the hub with setup.py or compose.standalone.yaml from the package.'])

def _people_step():
 p=store.people_list(); s=store.scim_settings()
 return _step('people','People',
  'Add people by invite or let your identity provider add them (SCIM). Each person gets their own keys and sees only the projects they are a member of.',
  now=[('People',str(len(p.get('people',[])))),('Identity provider adds people','Yes' if s.get('tokens') else 'No')],
  links=[('Settings, People',PORTAL+'#settings/people')],team=True)

def _admins_step():
 a=store.admins_list(); bg=a.get('break_glass') or {}
 notes=[a['warning']] if a.get('warning') else []
 return _step('admins','Hub admins and the break-glass code',
  'Co-owners, security admins, people admins and auditors share the work of running the hub. A sealed break-glass code lets you in if every '
  'sign-in fails.',
  now=[('Hub admins',str(len(a.get('admins',[])))),('Break-glass code','Sealed' if bg.get('state') not in (None,'none') else 'Not made')],
  notes=notes,links=[('Settings, Security',PORTAL+'#settings/security'),('Settings, People',PORTAL+'#settings/people')],team=True)

def _sharing_step():
 r=store.approvals_settings().get('content') or {}
 mode=lambda v: dict(off='Never',others='Changes from people who are not maintainers',all='Every change').get(v,v)
 sk,me=r.get('skills','off'),r.get('memories','off')
 return _step('sharing','What every person can read',
  'Hub-wide memories and the whole skill store are read by every person\'s agents, in every project. A wrong or harmful skill or memory '
  'reaches everyone. Review makes a new skill version or a hub-wide memory change wait for a yes first. Hub-wide maintainers skip review '
  'under "not maintainers".',
  now=[('Skills wait for review',mode(sk)),('Hub-wide memories wait for review',mode(me))],
  choices=[_choice('off','No review (as installed)','',sk=='off' and me=='off',('approval_rule_set',dict(kind='skills',mode='off')),('approval_rule_set',dict(kind='memories',mode='off'))),
           _choice('others','Review changes from people who are not maintainers','',sk=='others' and me=='others',('approval_rule_set',dict(kind='skills',mode='others')),('approval_rule_set',dict(kind='memories',mode='others'))),
           _choice('all','Review every change','Except keys you mark as trusted.',sk=='all' and me=='all',('approval_rule_set',dict(kind='skills',mode='all')),('approval_rule_set',dict(kind='memories',mode='all')))],
  links=[('Settings, Approvals',PORTAL+'#settings/approvals'),('Settings, Skills and memories',PORTAL+'#settings/skills')],team=True)

def _teamwork_step():
 t=store.teamwork_settings(); team=store.TEAMWORK_DEFAULTS['multi']; s=t['settings']
 kept={k:s.get(k) for k in t.get('own',[]) if k in team and s.get(k)!=team[k]}
 now=[('Locks',s.get('locks')),('A lock is needed to save',s.get('require_lock')),('Other people\'s deploys',dict(approve='wait for a yes',rule='follow the project\'s rule').get(s.get('people_deploys'),s.get('people_deploys'))),
      ('Who decides approvals',dict(owner='you',maintainers='you and project maintainers').get(s.get('approvals_by'),s.get('approvals_by')))]
 notes=['Settings you chose while the hub was for one person carried over and differ from the team defaults: '+', '.join(f'{k} {v} (team default {team[k]})' for k,v in sorted(kept.items()))] if kept else []
 choices=[_choice('team','Use the team defaults','Enforced locks, other people\'s deploys wait for a yes, you decide approvals.',not kept,('teamwork_settings_set',dict(settings={k:None for k in kept} or {'locks':None})))]
 return _step('teamwork','How people share projects',
  'With several people in one project, locks keep two of them from changing the same lines, and other people\'s saves wait before they reach '
  'a computer that is not theirs.',
  now=now,choices=choices,notes=notes,links=[('Settings, Teamwork',PORTAL+'#settings/teamwork'),('Settings, Approvals',PORTAL+'#settings/approvals')],team=True)

def _records_step():
 at=store.audit_trail_settings().get('settings') or {}
 return _step('records','Records',
  'The audit trail records every change and refused call. Retention says how long prompts, replies and records are kept, and a legal hold keeps '
  'them longer.',
  now=[('Audit trail kept',f"{at.get('keep_days')} days")],
  links=[('Settings, Security (audit trail)',PORTAL+'#settings/security'),('Settings, Data (retention)',PORTAL+'#settings/data')],team=True)

def _steps(mode):
 steps=[_mode_step(mode),_name_step(),_signin_step(mode)]
 if mode=='multi': steps+=[_people_step(),_admins_step()]
 steps+=[_access_step(),_board_step()]
 if mode=='multi': steps+=[_sharing_step(),_teamwork_step()]
 steps+=[_updates_step(mode),_safety_step(),_git_step(),_kit_step(),_github_step()]
 if mode=='multi': steps.append(_records_step())
 return steps

# ---- portal operations --------------------------------------------------------------------------------------------------------------------
def setup_guide():
 """Admin (portal): the setup guide: its state (open: offered on the front page; done; existing: a hub that was in use before the guide came),
 the hub mode and the steps for that mode, each with what it is now, why it matters, the choices (each names the portal operations it calls)
 and whether you kept, changed or skipped it. Reading changes nothing."""
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); v=_record(c); mode=store.hub_mode(c)
 steps=_steps(mode); marks=v.get('marks') or {}
 for s in steps: s['mark']=marks.get(s['id'],'')
 return dict(state=v['state'],mode=mode,steps=steps,looked=sum(1 for s in steps if s['mark']),total=len(steps))
def setup_guide_mark(step: str,mark: str):
 """Admin (portal): note that you kept, changed or skipped a step of the setup guide (mark kept, changed or skipped; empty clears it). It only
 remembers your answer: the step's setting is changed by its own operation."""
 if not isinstance(step,str) or not isinstance(mark,str): raise ValueError('step and mark are text')
 if mark and mark not in MARKS: raise ValueError('mark must be kept, changed or skipped, or empty')
 with store.connect() as c:
  mode=store.hub_mode(c)
 if step not in {s['id'] for s in _steps(mode)}: raise ValueError('No such step in the setup guide')   # the steps read settings through their own connections: never under the write lock
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); v=_record(c)
  if store.hub_mode(c)!=mode: raise ValueError('The hub mode just changed: open the setup guide again')
  marks=dict(v.get('marks') or {})
  if mark: marks[step]=mark
  else: marks.pop(step,None)
  v['marks']=marks; _write(c,v)
 return setup_guide()
def setup_guide_finish(state: str='done'):
 """Admin (portal): finish the setup guide (state done: the front page stops offering it) or offer it again (state open). Your answers are kept."""
 if state not in ('done','open'): raise ValueError('state must be done or open')
 with store.connect() as c:
  c.execute('BEGIN IMMEDIATE'); v=_record(c); v['state']=state
  if state=='done': v['done_at']=int(time.time())
  _write(c,v)
 return setup_guide()
def setup_guide_offered():
 """Admin (portal): whether the front page should offer the setup guide (true while it is open). A read."""
 return dict(offered=offered())
ADMIN={f.__name__:f for f in (setup_guide,setup_guide_mark,setup_guide_finish,setup_guide_offered)}
UNAUDITED=('setup_guide','setup_guide_offered')
