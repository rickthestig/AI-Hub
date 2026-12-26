"""What needs the owner's attention (silent home devices, low disk, failing backups)."""
import shutil, time
from hubstore.backups import _backup_state, _meta_set
from hubstore.db import connect
from hubstore.faults import alert_cleared_words, disk_full_lately, loop_alert_id, loop_problems, loop_unsure, loop_words
from hubstore.lookups import _restricted
from hubstore.notify_retry import NR_FAILING, NR_PAUSED, nr_alerts, nr_cleared, nr_quiet
from hubstore.atrest import atrest_alerts
from hubstore.audit_sign import audit_sign_alerts
from hubstore.offsite import offsite_alerts
from hubstore.backup_full import backup_full_alerts
from hubstore.places import alert_line, place_project, place_wrong
from hubstore.alert_faults import failed_open, failed_told, failed_words, faults_tidy
from hubstore.computer_use import cu_back_words, cu_off_alerts
from hubstore.settings import BACKUP_HOURS, DATA, LOW_DISK, SILENT_MINUTES, STARTED

def alerts():
 """What needs attention now, each {id, level, text, since}: low disk space, a failed or overdue backup, failed device tasks, a home device that
 stopped polling, deploys waiting for approval, a background job that keeps failing. Shown in the portal, sent to the optional webhook, and offered to the receivers on the user's computers (alerts_pending)."""
 now=time.time(); out=[]; add=lambda id,level,text: out.append(dict(id=id,level=level,text=text))
 free=shutil.disk_usage(DATA).free
 if free<LOW_DISK: add('disk-low','error',f'Low disk space: {free>>20} MiB free')
 if disk_full_lately(now): add('disk-full','error','The hub could not save something because its disk is full: free some space')   # 1.228.0
 for p in loop_problems():   # 1.228.0: a background job that keeps failing (hubstore/faults.py)
  if p['alert']: add(loop_alert_id(p['name']),'error',loop_words(p))
 with connect() as c:
  try:
   from hubstore.client_rounds import cr_alerts   # 1.265.0, here because client_rounds comes later (store.py MODULES)
   for a in cr_alerts(c): add(*a)
  except Exception: pass
  began={r[0][6:]:float(r[1]) for r in c.execute("SELECT key,value FROM meta WHERE key LIKE 'alert:%'")}
  b=_backup_state(c)
  if b['enabled']:
   if b['last_error'] and b['last_attempt']>=b['last_ok']: add('backup-failed','error','The last database backup failed: '+b['last_error'])
   elif now-max(b['last_ok'],STARTED)>2*BACKUP_HOURS*3600: add('backup-stale','warn','No database backup has succeeded for '+str(round((now-max(b['last_ok'],STARTED))/3600))+' hours')
  for a in backup_full_alerts(c,now): add(*a)   # 1.104.0: the last full restore test of a backup failed
  for a in offsite_alerts(c,now): add(*a)   # off-disk copies: failed, overdue, drill failed, not fetched, recovery key not written down
  for a in audit_sign_alerts(c,now): add(*a)   # 1.284.0: the audit trail was changed or cut, or has entries without a good signature
  for a in atrest_alerts(c,now): add(*a)   # 1.102.0: encrypted values do not open, recovery key not written down, keys over plain HTTP
  for a in nr_alerts(c,now): add(*a)   # 1.238.0: an alert destination that fails, or that the hub paused (hubstore/notify_retry.py)
  failed=failed_open(c,now)   # 1.262.0: what still fails, by name; what was put right is over (hubstore/alert_faults.py)
  if failed: add('tasks-failed','warn',failed_words(failed)); out[-1]['told']=failed_told(c,failed)
  from hubstore.approvals import deploys_held_count   # here, not at the top: approvals comes later (store.py MODULES)
  held=deploys_held_count(c)   # 1.312.6: what Approvals lists, not a deploy that goes on by itself
  try:
   from hubstore.deps import deps_alerts   # here, not at the top: deps comes later (store.py MODULES)
   names=deps_alerts(c)
   if names: add('deps-issues','warn',f"Known security issues in the dependencies of {', '.join(names[:5])}"+(f' and {len(names)-5} more' if len(names)>5 else '')+" (each project's Settings tab, Dependencies)")
  except Exception: pass
  try:
   from hubstore.plan_signins import plan_signin_alerts   # 1.323.0, here for the same reason: a worker's sign-in to a plan that is over
   for a in plan_signin_alerts(c): add(*a)
  except Exception: pass
  try:
   from hubstore.routines import routine_alerts   # 1.238.0, here for the same reason: a routine that stands still
   for a in routine_alerts(c): add(*a)
  except Exception: pass
  try:
   from hubstore.impact import impact_alerts   # 1.124.0, here for the same reason
   names=impact_alerts(c)
   if names: add('impact','warn',f"Changes in other projects to check in {', '.join(f'{n} ({k})' for n,k in names[:5])}"+(f' and {len(names)-5} more projects' if len(names)>5 else '')+" (each project's Overview, Impact map)")
  except Exception: pass
  try:
   from hubstore.detections import detection_alerts   # 1.126.0, here for the same reason
   sev=detection_alerts(c); n=sum(sev.values())
   if n: add('detections','error' if sev.get('high') else 'warn',f"{n} open detection case{'' if n==1 else 's'}"+(f" ({sev['high']} high)" if sev.get('high') else '')+' (Settings, Security, Detections)')
  except Exception: pass
  if held: add('deploys-held','warn',f'{held} deploy(s) to home computers wait for your approval in the portal (Settings, Approvals)')
  from hubstore.guardrails import _stop   # here, not at the top: guardrails comes later (store.py MODULES)
  stop=_stop(c)   # 1.42.0: the stop switch
  if stop: add('agents-stopped','warn',('Every agent is stopped: all keys are paused' if stop['mode']=='pause' else 'Every agent is stopped: the hub is read-only for agents')
               +' (Settings, Security, Agent guardrails)')
  if SILENT_MINUTES>0 and not (stop and stop['mode']=='pause'):   # a paused home device cannot check in: that is the switch, not a fault
   for a in cu_off_alerts(c,now,began): add(*a)   # 1.262.0: after a start, time to check in first; a computer that comes and goes only when work waits (hubstore/computer_use.py)
 for a in out: a['since']=began.get(a['id'],now)
 return out
def alerts_tick():
 """Background: remember when each alert began. Returns the lines to send out: one per alert that appeared, one per alert that cleared."""
 current={a['id']:a for a in alerts()}; now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); faults_tidy(c,now)
  known={r[0][6:] for r in c.execute("SELECT key FROM meta WHERE key LIKE 'alert:%'")}
  for id in current.keys()-known: _meta_set(c,'alert:'+id,time.time())
  known={id for id in known if id in current or not loop_unsure(id)}   # 1.228.0: a failing job is not "working again" just because the hub restarted
  for id in known-current.keys(): c.execute('DELETE FROM meta WHERE key=?',('alert:'+id,))
  back={id:cu_back_words(c,id,now) for id in known-current.keys() if id.startswith(('home-silent:','home-waits:'))}
 over=['' if id=='client-update' or id.startswith('routine-skipped:') else nr_cleared(id) if id.startswith((NR_FAILING,NR_PAUSED)) else back[id] if id in back else alert_cleared_words(id) for id in sorted(known-current.keys())]
 return [_alert_words(current[id]) for id in sorted(current.keys()-known) if not nr_quiet(id)]+[line for line in over if line]
def _alert_words(a):
 """One line, with the place it opens: that problem on Status (1.262.0). told: a deploy's own alert said it already (hubweb/maintenance.py, alert_hub)."""
 line=alert_line(a['text'],place_wrong(a['id'])); line.told=bool(a.get('told')); return line
def alerts_pending(device_id):
 """Device: the hub's current alerts, for this computer's receiver to show as a desktop notification. A restricted key gets none."""
 with connect() as c:
  if _restricted(c,device_id): return []
 return alerts()
