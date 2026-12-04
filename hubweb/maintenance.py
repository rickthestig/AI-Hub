"""Background work: scheduled backups and their off-disk copies, retention, alert bookkeeping, the optional alert webhook, and the audit trail's
forwarding and retention."""
import contextlib, os, time

import store

ALERT_WEBHOOK=os.environ.get('AI_ALERT_WEBHOOK','')  # optional https URL (ntfy.sh style): one plain-text line when an alert appears or clears
def _alert_send(text):
 if not ALERT_WEBHOOK.startswith('https://'): return
 import urllib.request
 with contextlib.suppress(Exception): urllib.request.urlopen(urllib.request.Request(ALERT_WEBHOOK,data=text.encode('utf-8'),headers={'Title':'AI Hub','User-Agent':'AIHub/1.1'}),timeout=15).close()
def _maintenance(stop):
 """Background thread: the scheduled backup, and alert bookkeeping. Nothing here may take the server down."""
 wait=60
 while not stop.wait(wait):
  wait=300
  try:
   if store.backup_due():
    with contextlib.suppress(ValueError): store.backup_now()  # a failure is recorded and becomes an alert
   if store.offsite_due(): store.offsite_run()  # off-disk copies, when the owner turned them on (hubstore/offsite.py); errors are recorded
   store.retention_tick()
   for line in store.alerts_tick():
    _alert_send(line); store.alert_hub(line)   # the env webhook, and the owner's own alert destinations (hubstore/notify.py)
  except Exception: pass  # for example a busy or missing database: try again at the next tick
  try: store.file_versions_backfill()   # per-file versions for revisions saved before 1.29.0 or by an older hub (hubstore/file_versions.py); a batch per tick
  except Exception: pass
  try: store.locks_tick()   # expired locks end, ended ones are forgotten after 7 days (hubstore/locks.py)
  except Exception: pass
  try: store.scratch_tick()   # expired intents close, scratchpad entries older than the kept days go (hubstore/scratch.py)
  except Exception: pass
  try: store.key_hygiene_tick()   # 1.51.0: replaced keys retire after their grace, and keys near their longest life are reminded (hubstore/key_hygiene.py)
  except Exception: pass
  try: store.usage_cost_tick()   # 1.54.0: old token reports go, and budget and storage quota alerts are sent (hubstore/usage_cost.py)
  except Exception: pass
  try: store.data_rules_tick()   # 1.55.0: hourly, the retention tidies run with the owner's times, skipping what a legal hold covers (hubstore/data_rules.py)
  except Exception: pass
  try: store.restore_tick()   # 1.56.0: off-disk copies opened for a restore go 30 minutes after their last use (hubstore/restores.py)
  except Exception: pass
ROUTINE_TICK=30  # seconds between looks for routines that are due (hubstore/routines.py)
def _routines(stop):
 """Background thread: send the owner's scheduled routines when they are due. A new hub has none, so this only looks."""
 while not stop.wait(ROUTINE_TICK):
  try: store.routines_tick()
  except Exception: pass  # a busy database: the routine is still due at the next look
AUDIT_TICK=5          # seconds between sends of new audit trail entries to the owner's syslog server or webhook (hubstore/audit_trail.py)
AUDIT_PRUNE=3600      # seconds between removals of entries older than the kept days
def _audit(stop):
 """Background thread: forward new audit trail entries, count refused calls left out over the per-address cap, and apply the kept days."""
 from hubweb import audit_web
 last_prune=0.0
 while not stop.wait(AUDIT_TICK):
  try: audit_web.flush_left_out()
  except Exception: pass
  try: store.audit_trail_forward_tick()
  except Exception: pass   # an unreachable destination is recorded on its state; a busy database is tried again at the next tick
  if time.time()-last_prune>=AUDIT_PRUNE:
   try: store.audit_trail_prune(); last_prune=time.time()
   except Exception: pass
