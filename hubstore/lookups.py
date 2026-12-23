"""Small single-row lookups shared across areas (project, manifest, device, computer, access flags, modes)."""
import json
from hubstore.formats import _info

def project(c,p):
 r=c.execute('SELECT * FROM projects WHERE id=?',(p,)).fetchone()
 if not r: raise ValueError('Project not found')
 return dict(r)
def _manifest(c,project_id,revision):
 """The file manifest of one revision ({} for revision 0). Says so when the revision was pruned."""
 if not isinstance(revision,int) or isinstance(revision,bool) or revision<0: raise ValueError('Integer revision required')
 if revision==0: return {}
 r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 if r: return json.loads(r[0])
 if c.execute('SELECT 1 FROM pruned WHERE project=? AND revision=?',(project_id,revision)).fetchone(): raise ValueError(f'Revision {revision} was pruned: only its summary is kept')
 raise ValueError('Revision not found')
def _admin(device_id): return not device_id or device_id=='web'
def _restricted(c,device_id):
 r=c.execute('SELECT restricted FROM tokens WHERE id=?',(device_id,)).fetchone()
 return bool(r and r['restricted'])
def _granted(c,device_id): return {r[0] for r in c.execute('SELECT project FROM grants WHERE device=?',(device_id,))}
# The portal stores a wish; the client applies it to its own agent.json / switch.json at its next check-in. Only these fixed choices travel:
# the hub still never sends commands.
MODES=dict(handoffs=('notify','auto','off'),launch=('auto','desktop','terminal'))
def _modes(c,device_id):
 r=c.execute('SELECT handoffs,launch FROM client_modes WHERE device=?',(device_id,)).fetchone()
 return {k:r[k] for k in MODES if r and r[k]}
def _pc_clients(c,pc):
 return c.execute("SELECT id,label,info,last_seen,enrolled FROM tokens WHERE fingerprint IS NOT NULL AND 'pc-'||substr(fingerprint,1,12)=? ORDER BY label",(pc,)).fetchall()
def _pc_name(rows,pc):
 """A computer is called by the hostname its most recently seen client reported."""
 named=sorted((r for r in rows if _info(r['info']).get('hostname')),key=lambda r:r['last_seen'] or 0,reverse=True)
 return _info(named[0]['info'])['hostname'] if named else pc
def _client(r):
 info=_info(r['info'])
 # `agents` arrives as "codex:desktop,opencode:terminal" from clients that know how each agent opens there; older ones send bare names.
 pairs=[a.partition(':') for a in info.get('agents','').split(',') if a]
 return dict(id=r['id'],label=r['label'],agent=info.get('agent',''),agents=[p[0] for p in pairs],launch={p[0]:p[2] for p in pairs if p[2]},client=info.get('client',''),client_pin=str(info.get('client_pin',''))[:40],hostname=info.get('hostname',''),last_seen=r['last_seen'],enrolled=bool(r['enrolled']))
def _device(c,device_id):
 if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
def _label(c,author):
 r=c.execute('SELECT label FROM tokens WHERE id=?',(author,)).fetchone()
 return r[0] if r else author
# Teamwork lookups (docs/design-teamwork.md) that modules above hubstore/teamwork.py and hubstore/users.py need: the saved teamwork settings, whether
# the hub is in multi-user mode, and the person behind a key ('' for the owner: the portal, the hub itself and every key with no person).
def _teamwork_meta(c):
 r=c.execute("SELECT value FROM meta WHERE key='teamwork'").fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except ValueError: saved={}
 return saved if isinstance(saved,dict) else {}
def _multi_user(c): return _teamwork_meta(c).get('mode')=='multi'
def _key_person(c,key):
 if not key or key=='web': return ''
 r=c.execute('SELECT user FROM token_users WHERE token=?',(key,)).fetchone()
 return r[0] if r else ''
def _page_key(c,person):
 """The key of a person's own page, made at their first sign-in (hubstore/sso.py), or '' (hub 1.251.0)."""
 r=c.execute("SELECT t.id FROM tokens t JOIN token_users k ON k.token=t.id WHERE k.user=? AND substr(t.id,1,3)='ps_'",(person,)).fetchone(); return r[0] if r else ''
def _foreign_work(c,writer,target):
 """Multi-user hubs: is this work another person's save sending something to a computer that is not theirs (such as the owner's deploy server)?
 It then waits for the owner's approval unless the teamwork setting people_deploys is rule (default approve, hubstore/teamwork.py)."""
 if not writer or writer=='web' or not _multi_user(c): return False
 who=_key_person(c,writer)
 return bool(who) and _key_person(c,target)!=who and _teamwork_meta(c).get('people_deploys','approve')!='rule'
def _needs_staged(c,device_id):
 """Whether this key's blob access is scoped (a restricted key, or another person's key on a multi-user hub), so its uploads must be recorded in staged_by."""
 if not device_id or device_id=='web': return False
 if _restricted(c,device_id): return True
 if not _multi_user(c): return False
 who=_key_person(c,device_id)
 return bool(who and c.execute('SELECT 1 FROM users WHERE id=?',(who,)).fetchone())
