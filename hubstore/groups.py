"""Groups (hub 1.46.0) on a multi-user hub: named sets of people that are added to projects as a whole, so access is managed by group. A
person in a group gets the group's role in each of its projects; with their own membership as well, the better of the two counts, and as
always nobody gets more than their hub-wide role (hubstore/users.py: _member_role, _effective).

- Made by hand in the portal (Settings, People, Groups) by the owner, a co-owner or a people admin, or by the company's identity provider
  through SCIM (hubstore/scim.py, source 'scim'). A provider's group keeps its name and members in step with the provider, so the portal does
  not change them; which projects it reaches, and with which role, is always the hub's choice (group_project_set).
- Team sign-in (hubstore/sso.py) can fill a hand-made group: a provider rule {"group": <provider's group>, "hub_group": <hub group id>} adds
  whoever signs in with that provider group (membership source 'sso:<provider>'), and with sync on takes them out again when it is gone. A
  member added by hand is never taken out by the rules.
- When a change leaves someone a viewer or nothing in a project, their locks and open intents there end (users._end_work), as for a member.
- Every change is an audit trail entry: portal calls through /api/rpc like every admin operation, SCIM calls by hubweb/scim_web.py. A change of
  which projects a group reaches raises the 'people' alert (hubstore/notify_events.alert_people). A group's tables live in hubstore/db.py.
On a one-person hub groups give nothing (people's keys do not work there at all) and the portal does not show them; they are kept for
switching back. New tables only."""
import secrets, time
from hubstore.db import connect
from hubstore.lookups import project
from hubstore.notify_events import alert_people
from hubstore.sso import GROUP_SYNC
from hubstore.teamwork import hub_mode
from hubstore.users import PERSON_ROLES, RANK, _effective, _end_work, _keys_of_person, _lower, _row

GROUP_NAME_MAX=80; GROUP_NOTE_MAX=300; MAX_GROUPS=500; MAX_GROUP_MEMBERS=2000
GROUP_SOURCES=('hand','scim')

def _gname(name):
 if not isinstance(name,str): raise ValueError('name must be text')
 name=' '.join(name.split())
 if not name or len(name)>GROUP_NAME_MAX: raise ValueError(f'A group name of 1 to {GROUP_NAME_MAX} characters is required')
 return name
def _gnote(note):
 if not isinstance(note,str): raise ValueError('note must be text')
 return ' '.join(note.split())[:GROUP_NOTE_MAX]
def _multi(c):
 if hub_mode(c)!='multi': raise ValueError('Groups are for a hub for more than one person: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
def _group(c,group_id):
 r=c.execute('SELECT * FROM hub_groups WHERE id=?',(group_id,)).fetchone() if isinstance(group_id,str) else None
 if not r: raise ValueError('No such group')
 return dict(r)
def _hand(g,what):
 if g['source']=='scim': raise ValueError(f"{g['name']} comes from your identity provider (provisioning): change its {what} there")
def _group_view(c,r):
 r=dict(r)
 members=[dict(user=m['user'],name=m['name'],role=m['role'],disabled=bool(m['disabled']),source='rules' if m['source'].startswith('sso:') else m['source'])
  for m in c.execute('SELECT gm.user,gm.source,u.name,u.role,u.disabled FROM group_members gm JOIN users u ON u.id=gm.user WHERE gm.grp=? ORDER BY u.name COLLATE NOCASE',(r['id'],))]
 projects=[dict(project=p['project'],name=p['name'] or p['project'],role=p['role']) for p in
  c.execute('SELECT gp.project,gp.role,pr.name FROM group_projects gp LEFT JOIN projects pr ON pr.id=gp.project WHERE gp.grp=? ORDER BY pr.name COLLATE NOCASE',(r['id'],))]
 return dict(id=r['id'],name=r['name'],note=r['note'],source=r['source'],provisioned=r['source']=='scim',created=r['created'],updated=r['updated'],members=members,projects=projects)

# ---- where access changes: end the work of anyone a change leaves a viewer or nothing ---------------------------------------------------------
def _roles(c,users,projects):
 """{(user, project): effective role} for these people in these projects."""
 out={}
 for u in users:
  try: person=_row(c,u)
  except ValueError: continue
  for p in projects: out[(u,p)]=_effective(c,person,p)
 return out
def _settle(c,before,why):
 """After a group change: end the locks and open intents of everyone it left a viewer or nothing in a project where they could change things
 before. Returns how many people lost some access."""
 after=_roles(c,{u for u,_ in before},{p for _,p in before}); lost=set()
 for (u,p),was in before.items():
  now=after.get((u,p),'')
  if RANK.get(was,0)>=RANK['member'] and RANK.get(now,0)<RANK['member']: _end_work(c,_keys_of_person(c,u),why,p)
  if RANK.get(now,0)<RANK.get(was,0): lost.add(u)
 return len(lost)
def _members_of(c,group_id): return [r[0] for r in c.execute('SELECT user FROM group_members WHERE grp=?',(group_id,))]
def _projects_of_group(c,group_id): return [r[0] for r in c.execute('SELECT project FROM group_projects WHERE grp=?',(group_id,))]

# ---- the portal's operations (owners and people admins) --------------------------------------------------------------------------------------
def groups_list():
 """Admin (portal): the hub mode and its groups, each with where it comes from (made here, or provisioned by your identity provider), its
 members and the projects it reaches with its role there."""
 with connect() as c:
  return dict(mode=hub_mode(c),roles=list(PERSON_ROLES),groups=[_group_view(c,r) for r in c.execute('SELECT * FROM hub_groups ORDER BY name COLLATE NOCASE')])
def group_add(name: str,note: str=''):
 """Admin (portal), multi-user hubs: make a group. Then add people to it and add it to projects (here, or in each project's Settings tab,
 Members). Group names are unique on the hub."""
 name=_gname(name); note=_gnote(note)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c)
  if c.execute('SELECT 1 FROM hub_groups WHERE name=?',(name,)).fetchone(): raise ValueError(f'There is already a group called {name}')
  if c.execute('SELECT COUNT(*) FROM hub_groups').fetchone()[0]>=MAX_GROUPS: raise ValueError(f'A hub holds up to {MAX_GROUPS} groups')
  gid='g_'+secrets.token_hex(6); now=time.time()
  c.execute('INSERT INTO hub_groups(id,name,note,source,external_id,created,updated) VALUES(?,?,?,?,?,?,?)',(gid,name,note,'hand','',now,now))
  return _group_view(c,_group(c,gid))
def group_set(id: str,name: str | None=None,note: str | None=None):
 """Admin (portal): rename a group or change its note. A provisioned group's name comes from your identity provider."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); g=_group(c,id)
  if name is not None:
   name=_gname(name)
   if name!=g['name']:
    _hand(g,'name')
    if c.execute('SELECT 1 FROM hub_groups WHERE name=? AND id<>?',(name,id)).fetchone(): raise ValueError(f'There is already a group called {name}')
  c.execute('UPDATE hub_groups SET name=?,note=?,updated=? WHERE id=?',(g['name'] if name is None else name,g['note'] if note is None else _gnote(note),time.time(),id))
  return _group_view(c,_group(c,id))
def group_remove(id: str):
 """Admin (portal): remove a group made here. Its members lose what the group gave them (their own memberships stay), and anyone left a viewer
 or nothing in a project loses their locks and open intents there. A provisioned group is removed by your identity provider."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); g=_group(c,id); _hand(g,'existence (remove it there)')
  projects=_projects_of_group(c,id); before=_roles(c,_members_of(c,id),projects)
  _delete(c,id)
  lost=_settle(c,before,f"the group {g['name']} was removed")
 if projects: alert_people('Group removed',f"The group {g['name']} was removed: {len(projects)} project{'s' if len(projects)!=1 else ''} it reached, {lost} {'people' if lost!=1 else 'person'} lost access.")
 return dict(removed=True,id=id,name=g['name'],lost=lost)
def _delete(c,group_id):
 for t,col in (('group_members','grp'),('group_projects','grp'),('hub_groups','id')): c.execute(f'DELETE FROM {t} WHERE {col}=?',(group_id,))
def group_member_set(id: str,user: str,member: bool=True):
 """Admin (portal): add a person to a group made here, or take them out (member false). Anyone a removal leaves a viewer or nothing in one of
 the group's projects loses their locks and open intents there. A provisioned group's members come from your identity provider."""
 if not isinstance(member,bool): raise ValueError('member must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c); g=_group(c,id); _hand(g,'members'); person=_row(c,user)
  if member:
   if c.execute('SELECT COUNT(*) FROM group_members WHERE grp=?',(id,)).fetchone()[0]>=MAX_GROUP_MEMBERS: raise ValueError(f'A group holds up to {MAX_GROUP_MEMBERS} people')
   c.execute("INSERT INTO group_members(grp,user,source,added) VALUES(?,?,'hand',?) ON CONFLICT(grp,user) DO UPDATE SET source='hand'",(id,user,time.time()))
  else:
   before=_roles(c,[user],_projects_of_group(c,id))
   c.execute('DELETE FROM group_members WHERE grp=? AND user=?',(id,user))
   _settle(c,before,f"{person['name']} was taken out of the group {g['name']}")
  c.execute('UPDATE hub_groups SET updated=? WHERE id=?',(time.time(),id))
  return _group_view(c,_group(c,id))
def group_project_set(id: str,project_id: str,role: str=''):
 """Admin (portal), multi-user hubs: add a group to a project with a role there (maintainer, member or viewer), change it, or take the group
 off the project (role ""). Works for provisioned groups too: which projects a group reaches is the hub's choice. Members left a viewer or
 nothing there lose their locks and open intents in it."""
 if role!='' and role not in PERSON_ROLES: raise ValueError('role must be maintainer, member or viewer, or empty to take the group off')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _multi(c); g=_group(c,id); project(c,project_id)
  old=c.execute('SELECT role FROM group_projects WHERE grp=? AND project=?',(id,project_id)).fetchone()
  old=old['role'] if old else ''
  before=_roles(c,_members_of(c,id),[project_id])
  if role: c.execute('INSERT OR REPLACE INTO group_projects(grp,project,role,added) VALUES(?,?,?,?)',(id,project_id,role,time.time()))
  else: c.execute('DELETE FROM group_projects WHERE grp=? AND project=?',(id,project_id))
  _settle(c,before,f"the group {g['name']} "+(f'became a {role} in' if role else 'was taken off')+' this project')
  name=c.execute('SELECT name FROM projects WHERE id=?',(project_id,)).fetchone()[0]
  view=_group_view(c,_group(c,id))
 if old!=role: alert_people('Group access changed',f"{g['name']} ({len(view['members'])} {'people' if len(view['members'])!=1 else 'person'}) "+(f'is now a {role} in {name}.' if role else f'no longer reaches {name}.'))
 return view

# ---- sign-in group rules (sso_resolve calls this inside its transaction) -------------------------------------------------------------------
def _sso_groups(c,provider_id,user,name,wanted,sync):
 """{"group", "hub_group"} rules: put the person in the hub groups their provider groups name, and with sync take them out of the ones a rule
 put them in that no longer match. A membership added by hand, and a provisioned group, are left alone."""
 src='sso:'+provider_id; changes=[]; now=time.time()
 have={r['grp']:r['source'] for r in c.execute('SELECT grp,source FROM group_members WHERE user=?',(user,))}
 for gid in sorted(wanted):
  g=c.execute('SELECT name,source FROM hub_groups WHERE id=?',(gid,)).fetchone()
  if not g or g['source']=='scim' or gid in have: continue
  c.execute('INSERT INTO group_members(grp,user,source,added) VALUES(?,?,?,?)',(gid,user,src,now)); changes.append(f"group {g['name']}: added")
 if sync:
  for gid,source in sorted(have.items()):
   if source!=src or gid in wanted: continue
   g=c.execute('SELECT name FROM hub_groups WHERE id=?',(gid,)).fetchone()
   before=_roles(c,[user],_projects_of_group(c,gid))
   c.execute('DELETE FROM group_members WHERE grp=? AND user=?',(gid,user)); changes.append(f"group {g['name'] if g else gid}: removed")
   _settle(c,before,f"{name} left the group {g['name'] if g else gid} (sign-in groups)")
 return changes
GROUP_SYNC[0]=_sso_groups

# ---- what SCIM (hubstore/scim.py) uses ----------------------------------------------------------------------------------------------------------
def _scim_group_new(c,name,external_id=''):
 name=_gname(name)
 if c.execute('SELECT 1 FROM hub_groups WHERE name=?',(name,)).fetchone(): raise ValueError(f'There is already a group called {name}')
 if c.execute('SELECT COUNT(*) FROM hub_groups').fetchone()[0]>=MAX_GROUPS: raise ValueError(f'A hub holds up to {MAX_GROUPS} groups')
 gid='g_'+secrets.token_hex(6); now=time.time()
 c.execute("INSERT INTO hub_groups(id,name,note,source,external_id,created,updated) VALUES(?,?,'','scim',?,?,?)",(gid,name,str(external_id or '')[:200],now,now))
 return gid
def _scim_members(c,group_id,add=(),remove=(),replace=None):
 """Change a provisioned group's members inside the caller's transaction; returns (added, removed). People a removal leaves a viewer or
 nothing in one of the group's projects lose their locks and open intents there."""
 g=_group(c,group_id); now=time.time()
 current=set(_members_of(c,group_id))
 if replace is not None: add,remove=set(replace)-current,current-set(replace)
 add={u for u in add if u not in current}; remove={u for u in remove if u in current}
 if len(current)+len(add)-len(remove)>MAX_GROUP_MEMBERS: raise ValueError(f'A group holds up to {MAX_GROUP_MEMBERS} people')
 before=_roles(c,remove,_projects_of_group(c,group_id)) if remove else {}
 for u in sorted(add): c.execute("INSERT OR REPLACE INTO group_members(grp,user,source,added) VALUES(?,?,'scim',?)",(group_id,u,now))
 for u in sorted(remove): c.execute('DELETE FROM group_members WHERE grp=? AND user=?',(group_id,u))
 if before: _settle(c,before,f"left the group {g['name']} (identity provider)")
 if add or remove: c.execute('UPDATE hub_groups SET updated=? WHERE id=?',(now,group_id))
 return len(add),len(remove)
def _scim_group_delete(c,group_id):
 before=_roles(c,_members_of(c,group_id),_projects_of_group(c,group_id)); g=_group(c,group_id)
 _delete(c,group_id)
 return _settle(c,before,f"the group {g['name']} was removed by the identity provider")
