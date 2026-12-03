"""More than one person on a hub (docs/design-teamwork.md, subtask 4): people with roles, the person each key belongs to, project members, the
hub mode switch, and the member check that access.authorize adds for other people's keys on a multi-user hub.

The owner is the portal owner and has no row here: every key with no person is the owner's, exactly as on a one-person hub. Other people work
through keys the owner makes for them (a computer key, an enrollment bundle or an approved device sign-in, each made for a person). A person's
hub-wide role (maintainer, member or viewer) caps what they may do anywhere; a project member's role (the same three) says what they may do in
that project; they get the lower of the two. A project with no members is the owner's alone.

- viewer: read the project, and its scratchpad unless scratch_read is editors.
- member: also save, take locks, post to the scratchpad, change project memories and send the project's work to their own computers.
- maintainer: also manage the project's members (project_member_set) and, when lock_break_by is maintainers, break locks in it. A person whose
  hub-wide role is maintainer may also create projects (and becomes their maintainer), publish skills and change hub-wide memories.

Only on a multi-user hub: on a one-person hub people's keys do not work at all (tokens.token_auth turns them away), which is how switching back
turns them off; people and memberships are kept, so switching to multi-user again restores them. A disabled person's keys are turned away too.
The key's own limits (read-only, restricted and grants, no-publish, expiry, protected projects) still apply on top in access.authorize: both must
allow a call. Work goes only between one person's own keys (hubstore/inbox.py), and work another person's save sends to someone else's computer
waits for the owner's approval unless people_deploys is rule (hubstore/tasks.py)."""
import json, secrets, time
from hubstore.db import connect
from hubstore.holders import _key_label
from hubstore.lookups import _key_person, project
from hubstore.memory import MEMORY_OPS
from hubstore.policy import Forbidden
from hubstore.save_hooks import Refused, register_check
from hubstore.teamwork import HUB_MODES, _teamwork_saved, _teamwork_values, hub_mode

PERSON_ROLES=('maintainer','member','viewer')
RANK=dict(viewer=1,member=2,maintainer=3)
NAME_MAX=80; NOTE_MAX=300; MAX_PEOPLE=500
HUB_WIDE=('create_project','skill_publish')   # plus hub-wide memory changes: hub-wide role maintainer
MANAGE=('project_member_set','lock_break')     # a project maintainer's ops
_NEEDS=dict(viewer='reading it',member='changing it, taking locks or posting to its scratchpad',maintainer='managing its members and breaking its locks')

def _audit(c,operation,target,actor):
 """The admin audit log (Settings, Security), for a change a person's key made: actor is that key's name."""
 c.execute('INSERT INTO audit(at,actor,operation,target) VALUES(?,?,?,?)',(time.time(),str(actor)[:120],operation,str(target)[:160]))
def _name(name):
 if not isinstance(name,str): raise ValueError('name must be text')
 name=' '.join(name.split())
 if not name or len(name)>NAME_MAX: raise ValueError(f'A name of 1 to {NAME_MAX} characters is required')
 return name
def _role(role):
 if role not in PERSON_ROLES: raise ValueError('role must be maintainer, member or viewer')
 return role
def _row(c,user_id):
 r=c.execute('SELECT * FROM users WHERE id=?',(user_id,)).fetchone() if isinstance(user_id,str) else None
 if not r: raise ValueError('No such person')
 return dict(r)
def _person(c,key):
 """The person behind a key as a dict, or None for the owner's keys, the portal and the hub itself. A key whose person row is gone counts as a
 disabled viewer, so it can do nothing."""
 user=_key_person(c,key)
 if not user: return None
 r=c.execute('SELECT * FROM users WHERE id=?',(user,)).fetchone()
 return dict(r) if r else dict(id=user,name='A removed person',role='viewer',disabled=1,created=0,note='')
def _lower(a,b): return a if RANK.get(a,0)<=RANK.get(b,0) else b
def _effective(c,person,project_id):
 """A person's role in a project: the lower of their hub-wide role and their membership's ('' when they are not a member)."""
 r=c.execute('SELECT role FROM project_members WHERE project=? AND user=?',(project_id,person['id'])).fetchone()
 return _lower(r[0],person['role']) if r else ''
def _projects_of(c,person,least='viewer'):
 return {r['project'] for r in c.execute('SELECT project,role FROM project_members WHERE user=?',(person['id'],)) if RANK.get(_lower(r['role'],person['role']),0)>=RANK[least]}

# ---- the gate: tokens.token_auth, access.authorize and access.scoped call these ----
def _key_turned_away(c,key):
 """Why another person's key may not be used now, or '' when it may (and for every owner's key): the hub is single-user, or they are disabled."""
 user=_key_person(c,key)
 if not user: return ''
 r=c.execute('SELECT name,disabled FROM users WHERE id=?',(user,)).fetchone()
 if not r: return 'This key belonged to a person who is no longer on this hub'
 if hub_mode(c)!='multi': return f"This key is {r['name']}'s, and this hub is now a one-person hub: only the owner's keys work (Settings, Teamwork, Hub mode)"
 if r['disabled']: return f"{r['name']} is disabled on this hub: the owner can enable them again (Settings, People)"
 return ''
def _person_projects(c,key):
 """The projects another person's key may read on a multi-user hub (their member projects), or None for keys the member check leaves alone."""
 if not key or key=='web' or hub_mode(c)!='multi': return None
 person=_person(c,key)
 return None if person is None else (set() if person['disabled'] else _projects_of(c,person))
def _project_of(c,op,args):
 pid=args.get('project_id') or ''
 if op in ('handoff_claim','handoff_report','tasks_report'):
  table,field=('tasks','task_id') if op=='tasks_report' else ('handoffs','handoff_id')
  r=c.execute(f'SELECT project FROM {table} WHERE id=?',(args.get(field),)).fetchone()
  if r: pid=r[0]
 if op=='deploy_log':
  r=c.execute('SELECT project FROM task_logs WHERE task=? UNION ALL SELECT project FROM tasks WHERE id=?',(args.get('task_id'),args.get('task_id'))).fetchone()
  if r: pid=r[0]
 return pid if isinstance(pid,str) else ''
def _person_gate(c,key,op,args,reads):
 """access.authorize's member check. Raises Forbidden when the person behind this key may not run `op` (`reads`: the read operations). Leaves
 the owner's keys, the portal and one-person hubs alone (people's keys never get this far there)."""
 if not key or key=='web' or hub_mode(c)!='multi': return
 person=_person(c,key)
 if person is None: return
 who=person['name']
 if person['disabled']: raise Forbidden(f'{who} is disabled on this hub')
 args=args if isinstance(args,dict) else {}
 if op in HUB_WIDE or (op in MEMORY_OPS and args.get('hub_wide')):
  if person['role']!='maintainer': raise Forbidden(f"{who} is a {person['role']} on this hub: only the owner and maintainers create projects, publish skills and change hub-wide memories")
  return
 pid=_project_of(c,op,args)
 if not pid: return
 role=_effective(c,person,pid)
 if not role: raise Forbidden(f"{who} is not a member of that project: the owner or one of its maintainers can add them")
 need='maintainer' if op in MANAGE else 'viewer' if op in reads or op=='project_members' else 'member'
 if RANK[role]<RANK[need]: raise Forbidden(f"{who} is a {role} in that project, which does not allow {_NEEDS[need]}")
 if op in ('scratchpad_read','check_interference') and role=='viewer' and _teamwork_values(c).get('scratch_read')=='editors':
  raise Forbidden('On this hub only members who can change a project read its scratchpad (Settings, Teamwork)')
def _person_scoped(c,key,op,result):
 """access.scoped for another person's key on a multi-user hub: computers and keys only their own, no hub alerts. Projects are filtered by
 access.scoped itself, with _person_projects."""
 if not isinstance(result,list) or _person_projects(c,key) is None: return result
 me=_key_person(c,key)
 if op=='alerts_pending': return []
 if op=='devices_list': return [r for r in result if isinstance(r,dict) and _key_person(c,r.get('id',''))==me]
 if op=='computers_list':
  out=[]
  for g in result:
   clients=[k for k in g.get('clients',[]) if _key_person(c,k.get('id',''))==me]
   if clients: out.append(dict(g,clients=clients))
  return out
 return result
def _person_created(c,key,project_id):
 """A project another person's key just created: they become its maintainer, or they could not see it."""
 user=_key_person(c,key)
 if user and project_id: c.execute('INSERT OR IGNORE INTO project_members VALUES(?,?,?,?)',(project_id,user,'maintainer',time.time()))

# ---- the owner's side (portal): people, the hub mode ----
def _keys_of_person(c,user_id): return [r[0] for r in c.execute('SELECT token FROM token_users WHERE user=?',(user_id,))]
def _end_work(c,keys,why,project_id=''):
 """End the active locks and close the open intents of keys that can no longer change a project (a revoked key, a person disabled or made
 a hub-wide viewer, a member made a viewer or removed, the hub switched back to one person), in one project or everywhere, inside the
 caller's transaction. Nobody could release them any more, so they would only hold others up until they expire. They end as broken by the
 owner (locks) and closed by the owner (intents) with `why` as the reason, so their holder hears it once if the key works again."""
 keys=sorted({k for k in keys if k and k!='web'})
 if not keys: return 0
 now=time.time(); why=why[:300]
 where=f" AND key IN ({','.join('?'*len(keys))})"+(' AND project=?' if project_id else '')
 args=(*keys,*((project_id,) if project_id else ()))
 n=c.execute("UPDATE locks SET state='broken',ended=?,ended_by='owner',end_reason=?,told=0 WHERE state='active'"+where,(now,why,*args)).rowcount
 return n+c.execute("UPDATE scratch SET closed=?,closed_by='owner',close_note=?,told=0 WHERE kind='intent' AND closed IS NULL"+where,(now,why,*args)).rowcount
def _keys_of(c,user_id):
 return [dict(id=r['id'],label=r['label'],last_seen=r['last_seen'],read_only=bool(r['read_only'])) for r in
  c.execute('SELECT t.id,t.label,t.last_seen,t.read_only FROM tokens t JOIN token_users u ON u.token=t.id WHERE u.user=? ORDER BY t.label',(user_id,))]
def _view(c,r):
 r=dict(r)
 return dict(id=r['id'],name=r['name'],role=r['role'],disabled=bool(r['disabled']),created=r['created'],note=r['note'],keys=_keys_of(c,r['id']),
  projects=[dict(project=m['project'],name=m['name'] or m['project'],role=m['role'],effective=_lower(m['role'],r['role'])) for m in
   c.execute('SELECT m.project,m.role,p.name FROM project_members m LEFT JOIN projects p ON p.id=m.project WHERE m.user=? ORDER BY p.name',(r['id'],))])
def people_list():
 """Admin (portal): the hub mode and every other person on the hub (the owner is not listed), each with their role, whether they are disabled,
 their keys and their projects (role there, and the role they really get: the lower of the two)."""
 with connect() as c:
  return dict(mode=hub_mode(c),roles=list(PERSON_ROLES),people=[_view(c,r) for r in c.execute('SELECT * FROM users ORDER BY name COLLATE NOCASE')])
def person_add(name: str,role: str='member',note: str=''):
 """Admin (portal): add a person with a hub-wide role (maintainer, member or viewer). Then make keys for them (Connections) and add them to
 projects (each project's Settings, Members). Names are unique on the hub."""
 name=_name(name); _role(role)
 if not isinstance(note,str): raise ValueError('note must be text')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE',(name,)).fetchone(): raise ValueError(f'{name} is already on this hub')
  if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]>=MAX_PEOPLE: raise ValueError(f'A hub holds up to {MAX_PEOPLE} people')
  id='u_'+secrets.token_hex(6)
  c.execute('INSERT INTO users(id,name,role,disabled,created,note) VALUES(?,?,?,NULL,?,?)',(id,name,role,time.time(),' '.join(note.split())[:NOTE_MAX]))
  return _view(c,_row(c,id))
def person_set(id: str,name: str | None=None,role: str | None=None,disabled: bool | None=None,note: str | None=None):
 """Admin (portal): rename a person, change their hub-wide role, disable them (their keys stop working at once; their memberships stay) or
 enable them again, or change the note. Arguments left out keep their value. Disabling a person or making them a hub-wide viewer ends their
 locks and open intents everywhere."""
 if disabled is not None and not isinstance(disabled,bool): raise ValueError('disabled must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_row(c,id); before=dict(r)
  if name is not None:
   name=_name(name)
   if c.execute('SELECT 1 FROM users WHERE name=? COLLATE NOCASE AND id<>?',(name,id)).fetchone(): raise ValueError(f'{name} is already on this hub')
   r['name']=name
  if role is not None: r['role']=_role(role)
  if disabled is not None: r['disabled']=(r['disabled'] or time.time()) if disabled else None
  if note is not None:
   if not isinstance(note,str): raise ValueError('note must be text')
   r['note']=' '.join(note.split())[:NOTE_MAX]
  c.execute('UPDATE users SET name=?,role=?,disabled=?,note=? WHERE id=?',(r['name'],r['role'],r['disabled'],r['note'],id))
  if r['disabled'] and not before['disabled']: _end_work(c,_keys_of_person(c,id),f"{r['name']} was disabled on this hub")
  elif r['role']=='viewer' and before['role']!='viewer': _end_work(c,_keys_of_person(c,id),f"{r['name']} became a viewer on this hub")
  return _view(c,_row(c,id))
def _turned_off(c):
 """The other people's keys that stop working on a one-person hub."""
 return [dict(id=r['id'],label=r['label'],person=r['name']) for r in
  c.execute('SELECT t.id,t.label,u.name FROM tokens t JOIN token_users k ON k.token=t.id JOIN users u ON u.id=k.user ORDER BY u.name,t.label')]
def hub_mode_set(mode: str,confirm: bool=False):
 """Admin (portal): switch the hub between single-user (the default: every key is the owner's) and multi-user (people, roles, project members
 and the fuller teamwork settings). Going back to single-user turns every other person's key off (their locks and open intents end); without confirm=true it changes nothing and
 lists them (turned_off). People, their keys and memberships are kept, so switching to multi-user again turns those keys back on."""
 if mode not in HUB_MODES: raise ValueError('mode must be single or multi')
 if not isinstance(confirm,bool): raise ValueError('confirm must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); was=hub_mode(c); off=_turned_off(c) if mode=='single' else []
  if mode=='single' and was=='multi' and off and not confirm:
   return dict(mode=was,changed=False,turned_off=off,confirm=f"{len(off)} key{'s' if len(off)!=1 else ''} of other people stop working on a one-person hub, and their locks and open intents end: switch again with confirm=true")
  saved=_teamwork_saved(c)
  if mode=='single': saved.pop('mode',None)
  else: saved['mode']='multi'
  if saved: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('teamwork',?)",(json.dumps(saved,sort_keys=True),))
  else: c.execute("DELETE FROM meta WHERE key='teamwork'")
  off=off if was=='multi' and mode=='single' else []
  if off: _end_work(c,[k['id'] for k in off],'the hub was switched to one person, which turned this key off')
  if mode!=was: _audit(c,'hub_mode_set',f"{mode}-user"+(f", {len(off)} key{'s' if len(off)!=1 else ''} of other people turned off" if off else ''),'web')
  return dict(mode=mode,changed=mode!=was,turned_off=off)

# ---- project members: the portal, and maintainers' keys ----
def _members(c,project_id):
 return [dict(user=r['user'],name=r['name'] or 'A removed person',role=r['role'],effective=_lower(r['role'],r['urole'] or 'viewer'),disabled=bool(r['disabled']) if r['name'] else True,added=r['added'])
  for r in c.execute('SELECT m.user,m.role,m.added,u.name,u.role AS urole,u.disabled FROM project_members m LEFT JOIN users u ON u.id=m.user WHERE m.project=? ORDER BY u.name COLLATE NOCASE',(project_id,))]
def project_members(project_id: str,auth: str=''):
 """Who besides the owner may use a project, and with which role (maintainer, member or viewer; `effective` is what they really get, the
 lower of that and their hub-wide role). A project with no members is the owner's alone. `people` lists everyone who could be added. Readable
 by the portal and by the project's members (a person's key sees it when they are a member)."""
 with connect() as c:
  project(c,project_id)
  out=dict(project=project_id,mode=hub_mode(c),members=_members(c,project_id))
  out['people']=[dict(id=r['id'],name=r['name'],role=r['role']) for r in c.execute('SELECT id,name,role FROM users WHERE disabled IS NULL ORDER BY name COLLATE NOCASE')]
  return out
def project_member_set(project_id: str,user: str,role: str='',auth: str=''):
 """Add a person to a project, change their role there (maintainer, member or viewer) or remove them (role ""). The portal may always; on a
 multi-user hub a project maintainer's key may too (the hub names the caller), but not change their own membership. A person made a viewer or removed
 loses their locks and open intents in the project. Audit-logged."""
 if role!='': _role(role)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); target=_row(c,user)
  caller=None
  if auth and auth!='web':
   caller=_person(c,auth)
   if caller is None: raise Forbidden("Project members are managed in the portal (the project's Settings tab, Members) or by the project's maintainers")
   if hub_mode(c)!='multi': raise Forbidden('Project members are managed in the portal on a one-person hub')
   if _effective(c,caller,project_id)!='maintainer': raise Forbidden(f"{caller['name']} is not a maintainer of this project")
   if caller['id']==user: raise Forbidden('Ask the owner or another maintainer to change your own membership')
  if role: c.execute('INSERT OR REPLACE INTO project_members VALUES(?,?,?,?)',(project_id,user,role,time.time()))
  else: c.execute('DELETE FROM project_members WHERE project=? AND user=?',(project_id,user))
  if role in ('','viewer'): _end_work(c,_keys_of_person(c,user),f"{target['name']} "+('became a viewer in' if role else 'was removed from')+' this project',project_id)
  if caller is not None: _audit(c,'project_member_set',f"{project_id}: {target['name']} {role or 'removed'}",_key_label(c,auth))
  return dict(project=project_id,members=_members(c,project_id))

# ---- teamwork rules that need people ----
def _may_break(c,key,project_id):
 """Raise Forbidden unless this key may break locks in the project: the portal always; on a multi-user hub whose lock_break_by is maintainers,
 another person's key when they are a maintainer of the project. The owner's own keys and agents break locks only in the portal."""
 if not key or key=='web': return
 person=_person(c,key)
 if person is None or hub_mode(c)!='multi': raise Forbidden("Breaking someone else's lock is done in the portal (the project's Settings tab, Locks)")
 if _teamwork_values(c).get('lock_break_by')!='maintainers': raise Forbidden('On this hub only the owner breaks locks (Settings, Teamwork, Who may break locks)')
 if _effective(c,person,project_id)!='maintainer': raise Forbidden(f"{person['name']} is not a maintainer of this project, so cannot break its locks")
def _require_lock(c,project_id,base,new,holder,settings):
 """Save check (multi-user hubs with require_lock on): every file a save changes needs a lock its saver holds on it: the whole file, a folder it
 is in, or a section of it. The portal's and the hub's own saves are exempt, and nothing is required while locks are off."""
 if settings.get('require_lock')!='on' or settings.get('locks')=='off' or (holder or {}).get('key','') in ('','web'): return   # with locks off nobody could take one
 changed=sorted(p for p in set(base)|set(new) if base.get(p)!=new.get(p))
 if not changed: return
 from hubstore.holders import same_holder   # the same rule the lock check uses
 mine=[r for r in c.execute("SELECT path,key,session FROM locks WHERE project=? AND state='active' AND expires>?",(project_id,time.time()))
  if same_holder(dict(key=r['key'],session=r['session']),holder)[0]]
 missing=[p for p in changed if not any(r['path']==p or (r['path'].endswith('/') and p.startswith(r['path'])) for r in mine)]
 if missing:
  raise Refused(f"Locked: this hub requires a lock to save, and you hold none on {', '.join(missing[:5])}{' and more' if len(missing)>5 else ''}. Take one with lock_files (pass the same session), then save.",
   dict(require_lock=True,missing=missing[:50]))
register_check(_require_lock)
