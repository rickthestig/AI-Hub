"""The words of each alert, from names and states only: never a prompt, a reply, a note, a log line or a key (but for alert_ask, hub 1.251.0: what an agent asks,
to the devices known to be the person's it asks, alone). The code that saw the
event calls these once its change is made; each does nothing unless some destination wants that event, and none of them ever raises.
Hub 1.49.0: an alert about one person's work also names them (people=), for their own destinations on a multi-user hub; the security
alerts (alert_key_new, alert_key_network, alert_mode, alert_person_new) are new."""
import time
from hubstore.db import connect
from hubstore.faults import db_fault
from hubstore.lookups import _key_person, _label
from hubstore.notify import notify_wanted, notify_wanted_people
from hubstore.notify_send import notify_event
from hubstore.places import place, place_decision, place_project, place_task   # hub 1.262.0: every alert opens the thing it is about
from hubstore.teamwork import _teamwork_values
from hubstore.users import RANK, _members

NT_ASK_QUIET=60   # one "waiting for you" alert per agent session in this many seconds
_NT_ASKED={}
ALLOW_LINKS=[]   # hub 1.72.0: a function (ask_id, project_id) giving the one-time token of a removal alert's Allow button (hubstore/allow_links.py)
def _nt_project(c,project_id):
 r=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()
 return r[0] if r else project_id
# ---- whom an alert is about (hub 1.49.0): worked out only when some person's own destination wants the event ----
def _nt_people_of(c,event,*keys):
 """The people behind these keys (never the owner, the portal or a computer of the owner's)."""
 if not notify_wanted_people(event): return set()
 return {u for u in (_key_person(c,k) for k in keys if k and k!='web') if u}
def _nt_people_in(c,event,project_id,need='member',but=()):
 """The people who reach this project with at least `need` (their effective role there), not disabled, except the people behind `but` keys."""
 if not project_id or not notify_wanted_people(event): return set()
 skip={u for u in (_key_person(c,k) for k in but if k and k!='web') if u}
 return {m['user'] for m in _members(c,project_id) if not m['disabled'] and RANK.get(m['effective'],0)>=RANK[need] and m['user'] not in skip}
def _nt_deciders(c,event,project_id,but=()):
 """The maintainers who decide what waits in this project, when the owner lets maintainers decide (Settings, Approvals)."""
 if not notify_wanted_people(event) or _teamwork_values(c).get('approvals_by')!='maintainers': return set()
 return _nt_people_in(c,event,project_id,'maintainer',but)
def alert_handoff(handoff_id,device_id,state):
 """A computer reported a handoff done or failed (hubstore/handoffs.py)."""
 if state not in ('done','failed') or not notify_wanted('handoffs'): return
 try:
  with connect() as c:
   r=c.execute('SELECT project,from_device FROM handoffs WHERE id=?',(handoff_id,)).fetchone()
   if not r: return
   name,computer,people=_nt_project(c,r['project']),_label(c,device_id),_nt_people_of(c,'handoffs',r['from_device'])
  notify_event('handoffs',f'Handoff {state}: {name}',f'{computer} reported the handoff of {name} {state}.',people=people,open=place_project(r['project'],'handoff'))
 except Exception: pass
def alert_prompt_handoff(device_id,failed,handoff_id=''):
 """A computer or connector answered a quick task, or said it failed (hubstore/prompt_handoffs.py). handoff_id (hub 1.49.0): whose task it was."""
 if not notify_wanted('handoffs'): return
 try:
  with connect() as c:
   who=_label(c,device_id)
   r=c.execute('SELECT from_device FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone() if handoff_id else None
   people=_nt_people_of(c,'handoffs',r['from_device']) if r else set()
   talk=c.execute('SELECT x.talk,t.owner FROM talk_turns x JOIN talks t ON t.id=x.talk WHERE x.handoff=?',(handoff_id,)).fetchone() if handoff_id else None   # 1.241.0: a message of a conversation
  if talk: return notify_event('handoffs','Your message could not be done' if failed else 'Your message was answered',f'{who} '+('could not do' if failed else 'answered')+' what you wrote. Open the hub to read it.',people=people,
   open='' if talk['owner'] else '#talk/'+talk['talk'])
  notify_event('handoffs','Quick task failed' if failed else 'Quick task answered',f'{who} '+('could not do' if failed else 'answered')+' a task you sent. Open the hub to read it.',people=people,open=place('connections','quick',handoff_id))
 except Exception: pass
def alert_asking(device_id,agent,session,project_id,folder):
 """An agent started waiting for the owner's answer or approval (hubstore/agent_status.py)."""
 now=time.monotonic(); key=(device_id,agent,session)
 if _NT_ASKED.get(key,-NT_ASK_QUIET)>now-NT_ASK_QUIET or not notify_wanted('asking'): return
 if len(_NT_ASKED)>500: _NT_ASKED.clear()
 _NT_ASKED[key]=now
 try:
  with connect() as c: computer=_label(c,device_id); where=_nt_project(c,project_id) if project_id else folder; people=_nt_people_of(c,'asking',device_id)
  notify_event('asking',f'{agent} is waiting for you',f'{agent} on {computer} is waiting for your answer'+(f' in {where}.' if where else '.'),people=people,open=place_project(project_id) or '#connections')
 except Exception: pass
_NT_AGENT_NAMES={'claude':'Claude','codex':'Codex','opencode':'OpenCode'}
def alert_ask(device_id,id,agent,session,project_id,folder,kind,title):
 """An agent asks its person something they can answer on the hub (hubstore/agent_asks.py, hub 1.251.0). What it asks (title, '' when that
 computer leaves it out) goes only to the phones, computers and desktop apps of the person whose agent it is; chat channels and everybody else
 get that it asks, a co-owner's phone too. Each new question alerts, also within the quiet time of the plain "is waiting" alert, which it takes the place of."""
 if len(_NT_ASKED)>500: _NT_ASKED.clear()
 _NT_ASKED[(device_id,agent,session)]=time.monotonic()
 if not notify_wanted('asking'): return
 try:
  from hubstore.agent_asks import _ak_plain
  with connect() as c:
   computer=_label(c,device_id); person=_key_person(c,device_id); where=_nt_project(c,project_id) if project_id else folder; people=_nt_people_of(c,'asking',device_id)
   name=(c.execute('SELECT name FROM users WHERE id=?',(person,)).fetchone() or [''])[0] if person else ''
  who=_NT_AGENT_NAMES.get(agent,agent)+' on '+computer; place=f' ({where})' if where else ''
  notify_event('asking',who+' is waiting for you' if not person else f'{who} is waiting'+(f' for {name}' if name else ''),f'{who} {_ak_plain(kind)}{place}.',people=people,
   private=dict(user=person,title=who+' asks',body=(title+place) if title else f'{who} {_ak_plain(kind)}{place}.',open='' if person else '#talk/ask/'+id))
 except Exception: pass
def alert_deploy_failed(c,project_id,device_id,revision,log=''):
 """A deploy, or a deploy action, failed on a home computer: called inside tasks_report's transaction (hubstore/deploys.py), with its connection. Hub 1.262.0: the
 same failure again says nothing, but for the 5th and the 25th time (hubstore/alert_faults.py)."""
 from hubstore.alert_faults import fault_failed, fault_said
 try:
  got=fault_failed(c,'deploy',project_id,device_id,log,revision)
  if not got['say'] or not notify_wanted('deploys'): return
  name,computer=_nt_project(c,project_id),_label(c,device_id)
  title,body=(f'Deploy failed: {name}',f'Revision {revision} of {name} did not go live on {computer}. Open the hub for its log.') if got['say']=='new' else (
   f"Still failing, {got['times']} times: {name}",f'The deploy of {name} on {computer} fails with the same problem each time, last with revision {revision}. Open the hub for its log.')
  if notify_event('deploys',title,body,people=_nt_people_in(c,'deploys',project_id),open=place_project(project_id)): fault_said(c,got)   # 1.109.0: a tapped phone alert opens the project
 except Exception as e:
  if db_fault(e): raise
def alert_deploy_works(c,project_id,device_id,revision):
 """It went live: what failed there before is over (hub 1.262.0), said once, when the failure was told."""
 from hubstore.alert_faults import fault_passed
 try:
  times=fault_passed(c,'deploy',project_id,device_id,revision)
  if not times or not notify_wanted('deploys'): return
  name,computer=_nt_project(c,project_id),_label(c,device_id)
  notify_event('deploys',f'Works again: {name}',f"Revision {revision} of {name} is live on {computer}"+(f', after {times} failed tries.' if times>1 else '.'),people=_nt_people_in(c,'deploys',project_id),open=place_project(project_id))
 except Exception as e:
  if db_fault(e): raise
def alert_hub(line):
 """A hub alert appeared or cleared (hubweb/maintenance.py, from alerts_tick)."""
 if not isinstance(line,str) or not notify_wanted('alerts'): return
 cleared=line.startswith('Resolved: ')
 notify_event('alerts','Hub alert cleared' if cleared else 'Hub alert',line[len('Resolved: '):] if cleared else line,open=getattr(line,'place',''),unless=('deploys',) if getattr(line,'told',False) else ())   # 1.262.0: on Status, at that problem (hubstore/places.py)
def alert_lock_refused(c,project_id,path,holder_label):
 """A save was refused because it touched someone else's lock: called inside the save's transaction (hubstore/locks.py), with its connection."""
 if not notify_wanted('lock_refused'): return
 try: notify_event('lock_refused',f'Save refused: {_nt_project(c,project_id)}',f'A save to {_nt_project(c,project_id)} was refused: {path} is locked by {holder_label}.',open=place_project(project_id))
 except Exception: pass
def alert_lock_broken(project_id,path,holder_label):
 """The owner broke a lock (hubstore/locks.py)."""
 if not notify_wanted('lock_broken'): return
 try:
  with connect() as c: name=_nt_project(c,project_id)
  notify_event('lock_broken',f'Lock broken: {name}',f'The lock {holder_label} held on {path} in {name} was broken.',open=place_project(project_id))
 except Exception: pass
def alert_removal_asked(project_id,who_label,key='',ask_id=0):
 """A key tried to remove files or restore a revision in a project whose removals need the owner's yes (hubstore/removal_guard.py). Since hub
 1.43.0 it is the approvals alert, which destinations that chose the older removal_asked event get too (once). key (hub 1.49.0): who asked,
 so the maintainers who may decide hear of it and the asker does not. ask_id (hub 1.72.0): the ask recorded, so the alert carries an Allow
 button, a one-time link to that ask on the hub's own page (hubstore/allow_links.py); it approves nothing by itself."""
 if not (notify_wanted('approvals') or notify_wanted('removal_asked')): return
 try:
  with connect() as c: name=_nt_project(c,project_id); people=_nt_deciders(c,'approvals',project_id,(key,))
  allow=''
  if ask_id and ALLOW_LINKS:
   try: allow=ALLOW_LINKS[0](ask_id,project_id) or ''
   except Exception: allow=''   # the alert still goes, without the button
  notify_event('approvals',f'Removal needs your yes: {name}',f'{who_label} asked to remove files or restore a revision in {name}. Open Settings, Approvals in the hub to allow it.',also=('removal_asked',),people=people,allow=allow,open=place_decision(f'removal:{ask_id}') if ask_id else '')
 except Exception: pass
def alert_deploy_held(c,project_id,target,kind,name,revision,writer,task=''):
 """A deploy started waiting for the owner's yes (hubstore/tasks.py, inside the save's transaction, with its connection)."""
 if not notify_wanted('approvals'): return
 try:
  project,computer=_nt_project(c,project_id) if project_id else 'a project',_label(c,target)
  who=_label(c,writer) if writer and writer!='web' else 'A save'
  doing=f'run {name} on {computer}' if kind=='run' else f'send revision {revision} of {project} to {computer}' if revision else f'send work to {computer}'
  notify_event('approvals',f'Deploy waits for your yes: {project}',f'{who} wants to {doing}. Open Settings, Approvals in the hub to approve or decline it.',people=_nt_deciders(c,'approvals',project_id,(writer,)),open=place_decision('deploy:'+task) if task else '')
 except Exception: pass
def alert_secret_found(project_id,count,refused,key):
 """The secret checks (hubstore/secret_checks.py) warned about or refused possible secrets in a save, memory, post or handoff. Says where and
 how many, never what: called by hubweb/audit_web.py once the operation is over."""
 if not notify_wanted('secrets'): return
 try:
  with connect() as c: where=f' in {_nt_project(c,project_id)}' if project_id else ''; who=_label(c,key) if key and key!='web' else 'The portal'
  n=f"{count} possible secret{'' if count==1 else 's'}"
  notify_event('secrets',f"Secret {'refused' if refused else 'warning'}{where}",f"{who} sent {n}{where}; "+('nothing was stored.' if refused else 'it was stored with a warning.')+' See the audit trail.',open=place_project(project_id) or '#settings/security')
 except Exception: pass
def alert_planted_found(found):
 """The background look (hubstore/planted_marks.py) marked texts for the first time: found is [(what it is, project id)]. How many and where, never
 what they say or are called: a name can be made to say something too."""
 if not notify_wanted('planted'): return
 try:
  with connect() as c: where=sorted({k.lower()+(f' in {_nt_project(c,p)}' if p else '') for k,p in found})
  n=len(found); notify_event('planted',f"{n} text{'' if n==1 else 's'} to look at",f"Signs of planted instructions: {', '.join(where[:5])}{' and more' if len(where)>5 else ''}. Open Settings, Security, Texts to look at in the hub.",open='#settings/security/agents')
 except Exception: pass
def alert_people(title,body):
 """Hub 1.46.0: a person was offboarded (hubstore/offboard.py), the identity provider created, turned off or brought back a person
 (hubstore/scim.py), or the projects a group reaches changed (hubstore/groups.py). Names and counts only."""
 if not notify_wanted('people'): return
 try: notify_event('people',title,body)
 except Exception: pass
def alert_admins(title,body):
 """A hub admin role was granted, changed or removed, an admin can no longer sign in, or the break-glass account was used or tried
 (hubstore/admins.py). Every alert destination that is on gets it, whatever events it chose (notify.NT_ALWAYS)."""
 if not notify_wanted('admins'): return
 try: notify_event('admins',title,body)
 except Exception: pass
# ---- security events (hub 1.49.0) ----
def _nt_key_place(key_id): return '#connections/apps' if key_id.startswith('oc_') else place('connections','computers',key_id)   # 1.262.0: its Details
def alert_key_new(key_id,how):
 """A new key: how is made (Settings, Connections, or a person's own page), computer (a computer signed in with a code) or app (an app such as
 Claude connected). Called once its transaction is over (hubstore/tokens.py, hubweb/device_signin.py, hubweb/oauth_store.py)."""
 if not notify_wanted('keys'): return
 try:
  with connect() as c:
   r=c.execute('SELECT label FROM tokens WHERE id=?',(key_id,)).fetchone()
   if not r: return
   user=_key_person(c,key_id); who=(c.execute('SELECT name FROM users WHERE id=?',(user,)).fetchone() or ['a removed person'])[0] if user else ''
   people=_nt_people_of(c,'keys',key_id)
  label=r['label']; app=label[len('Connector: '):] if label.startswith('Connector: ') else label
  title,body={'computer':('New computer: '+label,f'{label} signed in to the hub'+(f' as a computer of {who}.' if who else ' as one of your computers.')),
   'app':('New app: '+app,f'The app {app} connected to the hub'+(f' as {who}.' if who else ' as you.'))}.get(how,('New key: '+label,f'A key named {label} was made'+(f' for {who}.' if who else '.')))
  notify_event('keys',title,body+' If you did not expect it, revoke it.',people=people,open=_nt_key_place(key_id))
 except Exception: pass
def alert_key_network(key_id,shown):
 """A key was used from a network it had not used before (hubstore/key_networks.py; the first network a key uses is learned quietly)."""
 if not notify_wanted('networks'): return
 try:
  with connect() as c: label=_label(c,key_id); people=_nt_people_of(c,'networks',key_id)
  notify_event('networks','Key used from a new network',f'{label} was used from {shown} for the first time. If that was not expected, revoke the key and check the audit trail.',people=people,open=_nt_key_place(key_id))
 except Exception: pass
def alert_mode(mode,turned_off=0):
 """The hub switched between one person and several (hubstore/users.hub_mode_set)."""
 if not notify_wanted('mode'): return
 try:
  if mode=='multi': notify_event('mode','Hub switched to several people','Other people can now be added and use their own keys, with their own roles and projects (Settings, People).')
  else: notify_event('mode','Hub switched to one person','Every key is the owner\'s again'+(f'; {turned_off} key{"s" if turned_off!=1 else ""} of other people stopped working.' if turned_off else '.'))
 except Exception: pass
def alert_person_new(name,role,how):
 """A person was added in Settings, People, or by signing in with team sign-in (the identity provider's own adds are alert_people's)."""
 if not notify_wanted('people'): return
 try: notify_event('people','Person added',f'{name} was added as a {role} {how}.')
 except Exception: pass
def alert_person_unused(name,days):
 """The unused people rule turned someone off (hubstore/signin_rules.py signin_rules_tick)."""
 if not notify_wanted('people'): return
 try: notify_event('people','Person turned off',f'{name} was turned off: nobody had seen them or their keys for {days} days (Settings, Security, Sign-in rules). Turn them on again in Settings, People.')
 except Exception: pass
# ---- key hygiene (hub 1.51.0) ----
def alert_key_due(key_id,stage,left):
 """A key is near or past the longest life Settings, Security, Key hygiene allows (hubstore/key_hygiene.py key_hygiene_tick): stage 1
 within the reminder days, 2 within the last day, 3 stopped. Sent once per stage; a computer with client 1.22.0+ replaces its own key first."""
 if not notify_wanted('keys'): return
 try:
  with connect() as c: label=_label(c,key_id); people=_nt_people_of(c,'keys',key_id)
  app=key_id.startswith('oc_'); name=label[len('Connector: '):] if label.startswith('Connector: ') else label
  days=int(max(left,0)//86400)
  when=('stopped working: it reached' if stage>=3 else 'stops working within a day: it nears' if stage==2 else
        f"stops working in {days} day{'' if days==1 else 's'}: it nears")
  fix=('Connect the app again to keep using it.' if app else
       'Replace its key in Settings, Connections (Replace key), or run "aihub.py rotate-key" on that computer.')
  notify_event('keys',('App' if app else 'Key')+(' stopped: ' if stage>=3 else ' due for replacement: ')+name,
   f"{'The app '+name if app else name} {when} the longest life a key may have (Settings, Security, Key hygiene). {fix}",people=people,open=_nt_key_place(key_id) if stage<3 else '')
 except Exception: pass
def alert_keys_revoked(name,count,by,user=''):
 """Every key and app of a person, or of the hub account, was revoked at once (hubstore/key_hygiene.py keys_revoke_all, keys_revoke_own)."""
 if not notify_wanted('keys'): return
 try:
  people={user} if user and notify_wanted_people('keys') else set()
  n=f'{count} in all' if count else 'there were none'
  who=(by or 'An admin'); who=who[:1].upper()+who[1:]
  what=f'every key and app of their own at once ({n})' if by==name else f'every key and app of {name} at once ({n})'
  notify_event('keys',f'All keys revoked: {name}',f'{who} revoked {what}. Computers sign in again with a code; apps connect again.',people=people,open='#connections')
 except Exception: pass
