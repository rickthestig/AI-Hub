"""Background work: scheduled backups and their off-disk copies, retention, alert bookkeeping, and the optional alert webhook."""
import contextlib, os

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
ROUTINE_TICK=30  # seconds between looks for routines that are due (hubstore/routines.py)
def _routines(stop):
 """Background thread: send the owner's scheduled routines when they are due. A new hub has none, so this only looks."""
 while not stop.wait(ROUTINE_TICK):
  try: store.routines_tick()
  except Exception: pass  # a busy database: the routine is still due at the next look
