"""Computers and their client keys: register, enroll, list, home devices, update requests."""
import json, time
from hubstore.db import connect
from hubstore.formats import _info, _pc
from hubstore.key_life import _rotate_due
from hubstore.lookups import _client, _device, _modes, _pc_clients, _pc_name, project
from hubstore.settings import UPDATE_SEEN_DAYS
from hubstore.tasks import _queue

# The signature is the fingerprint a client presents (a hash of the operating system's machine id), so every client on one computer presents
# the same one. Keys that share it are that computer's clients. Only the first 12 hex digits ever leave the hub, as the computer id "pc-…".
ENROLL_NOTICE=('This AI Hub client is not enrolled, so the hub cannot tell which computer it runs on or which agents are there. '
 'Update aihub.py and modelswitch.py from the hub (a new device ZIP from Connect devices in the portal), then run: python aihub.py enroll')
def _info_ok(info):
 if not isinstance(info,dict) or len(info)>20 or any(not isinstance(k,str) or not isinstance(v,str) or len(k)>40 or len(v)>200 for k,v in info.items()): raise ValueError('Invalid device info')
def device_register(device_id,info):
 """Device: describe this computer (hostname, platform, ...). Shown in the portal; never used for authorization.
 Clients older than enrollment call only this; the answer carries `notice` until the key's client has enrolled (device_enroll)."""
 _info_ok(info)
 with connect() as c:
  r=c.execute('SELECT label,fingerprint,info,enrolled FROM tokens WHERE id=?',(device_id,)).fetchone()
  if not r: raise ValueError('Device not found')
  info={**{k:v for k,v in _info(r['info']).items() if k in ('agent','agents')},**info}  # a plain re-registration keeps what enrollment recorded
  c.execute('UPDATE tokens SET info=?,last_seen=? WHERE id=?',(json.dumps(info),time.time(),device_id))
  modes=_modes(c,device_id); rotate=_rotate_due(c,device_id)
 out=dict(id=device_id,label=r['label'],bound=bool(r['fingerprint']),enrolled=bool(r['enrolled']))
 if not r['enrolled']: out['notice']=ENROLL_NOTICE
 if modes: out['modes']=modes  # chosen in the portal; the client applies them to its own configuration
 if rotate: out['rotate']=True  # 1.51.0: replace this key now (key_rotate_own): the owner asked, or its longest life is near (hubstore/key_life.py)
 return out
def device_enroll(device_id,info):
 """Device: enroll this client under its computer. The computer is the signature the request carried; every key enrolled with the same
 signature is listed as one of that computer's clients, and a handoff sent to the computer reaches all of them. `info` describes the client
 (hostname, client version, `agent` = the integrations this key serves, `agents` = the agent apps found on the computer). Returns the computer and its clients."""
 _info_ok(info)
 with connect() as c:
  r=c.execute('SELECT label,fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
  if not r: raise ValueError('Device not found')
  if not r['fingerprint']: raise ValueError('Enrollment needs the computer signature: update the AI Hub client')
  now=time.time(); c.execute('UPDATE tokens SET info=?,last_seen=?,enrolled=? WHERE id=?',(json.dumps(info),now,now,device_id))
  pc=_pc(r['fingerprint']); rows=_pc_clients(c,pc)
  return dict(id=device_id,label=r['label'],bound=True,enrolled=True,computer=dict(id=pc,name=_pc_name(rows,pc),clients=[_client(x) for x in rows]))
def enroll_notice(device_id):
 """The reminder shown to a device key whose client has not enrolled; empty for enrolled keys and for the portal."""
 if not device_id or device_id=='web': return ''
 with connect() as c: r=c.execute('SELECT enrolled FROM tokens WHERE id=?',(device_id,)).fetchone()
 return ENROLL_NOTICE if r and not r['enrolled'] and not device_id.startswith('oc_') else ''   # 1.329.0: a connected app has no client to enroll
def computers_list():
 """Computers a handoff can be sent to, each with its clients (the device keys enrolled or bound under its signature): id `pc-…`, name (hostname),
 last contact, and per client its key id, name, agents and whether it has enrolled. A key not yet bound to any computer is listed alone with an empty id.
 No credentials or full signatures. A person's own page on a team hub (ps_) is no computer and takes no handoff: left out (1.329.0)."""
 with connect() as c:
  groups={}
  for r in c.execute("SELECT id,label,fingerprint,info,last_seen,enrolled FROM tokens WHERE substr(id,1,3)<>'ps_' ORDER BY label"): groups.setdefault(r['fingerprint'] or 'key:'+r['id'],[]).append(r)
  out=[]
  from hubstore.worker_status import FRESH_SECONDS
  from hubstore.computer_use import cu_sleepers
  now=time.time(); sleeps=cu_sleepers(c)   # 1.262.0: uses, on or sleeps
  reports={key:json.loads(report) for key,report in c.execute(
   'SELECT w.device,w.report FROM worker_status w JOIN tokens t ON t.id=w.device WHERE w.observed BETWEEN ? AND ? AND (t.expires IS NULL OR t.expires=0 OR t.expires>?)',
   (now-FRESH_SECONDS,now,now))}
  for key,rows in groups.items():
   pc='' if key.startswith('key:') else _pc(key)
   out.append(dict(id=pc,uses='sleeps' if (pc or rows[0]['id']) in sleeps else 'on',name=_pc_name(rows,pc or rows[0]['label']),last_seen=max((r['last_seen'] or 0 for r in rows)) or None,enrolled=all(r['enrolled'] for r in rows),clients=[dict(_client(r),docker_profiles=reports[r['id']]['profiles'],opencode_stack=reports[r['id']].get('opencode_stack',False)) if r['id'] in reports else _client(r) for r in rows]))
 return sorted(out,key=lambda g:(not g['id'],g['name'].casefold()))
def devices_list():
 """Devices a task can target: id, name, host and last contact. No credentials or fingerprints."""
 with connect() as c: return [dict(id=r['id'],label=r['label'],last_seen=r['last_seen'],hostname=_info(r['info']).get('hostname','')) for r in c.execute("SELECT id,label,last_seen,info FROM tokens WHERE substr(id,1,3)<>'ps_' ORDER BY label")]
def home_set(project_id,device_id):
 """Make a device the home of a project: when the project changes, the hub queues a sync task for that device."""
 with connect() as c:
  project(c,project_id); _device(c,device_id)
  c.execute('INSERT OR IGNORE INTO homes VALUES(?,?)',(project_id,device_id))
  rev=c.execute('SELECT revision FROM projects WHERE id=?',(project_id,)).fetchone()[0]
  if rev: _queue(c,project_id,device_id,'sync','',rev,'home')  # bring a new home up to date
 return {'home':True}
def home_unset(project_id,device_id):
 with connect() as c: c.execute('DELETE FROM homes WHERE project=? AND device=?',(project_id,device_id)); c.execute("DELETE FROM tasks WHERE project=? AND target=? AND status IN ('pending','held')",(project_id,device_id))
 return {'home':False}
def homes_list(project_id: str=''):
 with connect() as c: return [dict(r) for r in c.execute('SELECT project,device FROM homes WHERE ?=\'\' OR project=? ORDER BY project',(project_id,project_id))]
def update_request(include_kit: bool=False, created_by: str='web', device: str=''):
 """Portal: ask the computers to install the client this hub carries (with include_kit, also to pull the Agent Kit and rerun its installer).
 One 'update' task (project '', name 'kit' or '') is queued per enrolled, unrestricted key seen in the last 30 days; a pending one is reused.
 The receiver carries it out (an up-to-date client reports so); a computer can refuse with agent.json "remote_update": false. Older clients skip it.
 A client pinned to its version (`aihub.py update --pin`, reported as client_pin) is left out without the Agent Kit; with include_kit it gets
 the task too, and keeps its client while the kit updates. `pinned` counts the clients that keep their version.
 device (1.248.0): only this computer (pc-…, all its keys) or this key, under the same rules; refused when none of its keys can be asked."""
 if not isinstance(include_kit,bool): raise ValueError('include_kit must be true or false')
 if not isinstance(device,str): raise ValueError('device must be a computer or key id')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  rows=c.execute('SELECT id,info FROM tokens WHERE fingerprint IS NOT NULL AND enrolled IS NOT NULL AND restricted IS NULL AND last_seen>=? ORDER BY label',(time.time()-UPDATE_SEEN_DAYS*86400,)).fetchall()
  if device:
   mine={r['id'] for r in _pc_clients(c,device)} if device.startswith('pc-') else {device}; rows=[r for r in rows if r['id'] in mine]
   if not rows: raise ValueError(f'That computer cannot be asked to update: it is not enrolled, has a restricted key, or was not seen in {UPDATE_SEEN_DAYS} days')
  pinned=[r for r in rows if _info(r['info']).get('client_pin')]
  queued=[r for r in rows if include_kit or r not in pinned]
  for r in queued:
   id=_queue(c,'',r['id'],'update','kit' if include_kit else '',None,str(created_by)[:64])
   c.execute("UPDATE tasks SET created_by=? WHERE id=? AND created_by IN ('update-round','auto-worker-update')",(str(created_by)[:64],id))   # 1.265.0: it waited because the hub had asked by itself; a person's word is not taken back with that round
 return {'queued':len(queued),'pinned':len(pinned)}
def usage_backfill_request(days: int=400, device_id: str='', created_by: str='web'):
 """Portal: ask enrolled computers to backfill past local token usage (up to `days`, clamped to keep_days).
 One 'usage_backfill' task (project '', name str(days)) is queued per active enrolled device key (seen in the last 30 days), or for a single
 device_id or computer id ('pc-...'). An already-pending usage_backfill task for the same device is reused (widening its day window if larger).
 Older clients skip it; a computer can refuse with agent.json "remote_backfill": false. Returns {queued, days, devices}."""
 if isinstance(days,bool) or not isinstance(days,int) or not 1<=days<=3650: raise ValueError('days must be a whole number from 1 to 3650')
 if not isinstance(device_id,str): raise ValueError('device_id must be a device or computer id')
 target=device_id.strip()
 from hubstore.usage_cost import _uc_conf   # usage_cost loads after computers (store.py MODULES)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  days=min(days,_uc_conf(c)['keep_days'])
  if target:
   if target.startswith('pc-'):
    rows=[r for r in _pc_clients(c,target) if r['enrolled']]
    if not rows: raise ValueError('Device not found')
   else:
    r=c.execute('SELECT id FROM tokens WHERE id=?',(target,)).fetchone()
    if not r: raise ValueError('Device not found')
    rows=[r]
  else:
   rows=c.execute('SELECT id FROM tokens WHERE fingerprint IS NOT NULL AND enrolled IS NOT NULL AND last_seen>=? ORDER BY label',(time.time()-UPDATE_SEEN_DAYS*86400,)).fetchall()
  devices=[]
  for r in rows:
   did=r['id']
   existing=c.execute("SELECT id,name FROM tasks WHERE project='' AND target=? AND kind='usage_backfill' AND status='pending'",(did,)).fetchone()
   if existing:
    try: want=str(max(int(existing['name']),days))
    except ValueError: want=str(days)
    if want!=existing['name']: c.execute('UPDATE tasks SET name=? WHERE id=?',(want,existing['id']))
   else:
    _queue(c,'',did,'usage_backfill',str(days),None,str(created_by)[:64])
   devices.append(did)
 return {'queued':len(devices),'days':days,'devices':devices}
