"""Background work: scheduled backups, retention, alert bookkeeping, and the optional alert webhook."""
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
   store.retention_tick()
   for line in store.alerts_tick(): _alert_send(line)
  except Exception: pass  # for example a busy or missing database: try again at the next tick
