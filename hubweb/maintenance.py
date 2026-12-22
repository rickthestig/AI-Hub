"""Background work: scheduled backups and their off-disk copies, retention, alert bookkeeping, the optional alert webhook, the audit trail's
forwarding and retention, (1.59.0) the event webhooks and the daily digest, (1.60.0) the two-way Git links and (1.66.0) the issue tracker links."""
import contextlib, os, time

import store

ALERT_WEBHOOK=os.environ.get('AI_ALERT_WEBHOOK','')  # optional https URL (ntfy.sh style): one plain-text line when an alert appears or clears
def _alert_send(text):
 if not ALERT_WEBHOOK.startswith('https://'): return
 import urllib.request
 with contextlib.suppress(Exception): urllib.request.urlopen(urllib.request.Request(ALERT_WEBHOOK,data=text.encode('utf-8'),headers={'Title':'AI Hub','User-Agent':'AIHub/1.1'}),timeout=15).close()
def _problem(op,why):
 """1.83.0: a scheduled backup or off-disk copy that failed, in the audit trail (the hub's own work: no key)."""
 store.audit_trail_problem(op,'failed','backup',str(why),key_label='Scheduled backup',via='hub')
def _maintenance(stop):
 """Background thread: the scheduled backup, and alert bookkeeping. Nothing here may take the server down."""
 wait=60
 while not stop.wait(wait):
  wait=300
  try:
   if store.backup_due():
    try: store.backup_now()
    except ValueError as e: _problem('backup_failed',e)   # a failure is recorded and becomes an alert; 1.83.0: and an audit trail entry
   if store.offsite_due():   # off-disk copies, when the owner turned them on (hubstore/offsite.py); errors are recorded
    out=store.offsite_run()
    if isinstance(out,dict) and out.get('error'): _problem('offsite_copy_failed',out['error'])
   store.backup_test_tick()   # 1.104.0: the scheduled full restore test of the newest backup, in the background (hubstore/backup_full.py)
   store.retention_tick()
   for line in store.alerts_tick():
    _alert_send(line); store.alert_hub(line)   # the env webhook, and the owner's own alert destinations (hubstore/notify.py)
  except Exception: pass  # for example a busy or missing database: try again at the next tick
  try: store.file_versions_backfill()   # per-file versions for revisions saved before 1.29.0 or by an older hub (hubstore/file_versions.py); a batch per tick
  except Exception: pass
  try: store.plain_secrets_seal()   # 1.99.0: seal the secrets an older hub kept plain, once this run has been up 15 minutes (hubstore/project_secrets.py)
  except Exception: pass
  try: store.locks_tick()   # expired locks end, ended ones are forgotten after 7 days (hubstore/locks.py)
  except Exception: pass
  try: store.scratch_tick()   # expired intents close, scratchpad entries older than the kept days go (hubstore/scratch.py)
  except Exception: pass
  try: store.key_hygiene_tick()   # 1.51.0: replaced keys retire after their grace, and keys near their longest life are reminded (hubstore/key_hygiene.py)
  except Exception: pass
  try: store.usage_cost_tick()   # 1.54.0: old token reports go, and budget and storage quota alerts are sent (hubstore/usage_cost.py)
  except Exception: pass
  try: store.usage_alerts_tick()   # 1.71.0: usage alert rules are checked and what crossed its line alerts once (hubstore/usage_alerts.py)
  except Exception: pass
  try: store.data_rules_tick()   # 1.55.0: hourly, the retention tidies run with the owner's times, skipping what a legal hold covers (hubstore/data_rules.py)
  except Exception: pass
  try: store.restore_tick()   # 1.56.0: off-disk copies opened for a restore go 30 minutes after their last use (hubstore/restores.py)
  except Exception: pass
  try: store.plugins_update_tick()   # 1.100.0: newer releases of plugins with a GitHub source, as often as the owner set (hubstore/plugins.py)
  except Exception: pass
  try: store.market_tick()   # 1.138.0: newer versions of what was installed from other hubs' marketplaces, as often as the owner set (hubstore/marketplace.py)
  except Exception: pass
ROUTINE_TICK=30  # seconds between looks for routines that are due (hubstore/routines.py)
def _routines(stop):
 """Background thread: send the owner's scheduled routines when they are due. A new hub has none, so this only looks."""
 while not stop.wait(ROUTINE_TICK):
  try: store.routines_tick()
  except Exception: pass  # a busy database: the routine is still due at the next look
  try: store.plugins_tick()   # 1.100.0: plugins' board jobs that are due (hubstore/plugins.py)
  except Exception: pass
  try: store.start_page_tick()   # 1.123.0: start pages of projects quiet since their newest work (hubstore/start_page.py)
  except Exception: pass
  try: store.impact_tick()   # 1.124.0: flag the projects a quiet project's new saves affect (hubstore/impact.py)
  except Exception: pass
AUDIT_TICK=5          # seconds between sends of new audit trail entries to the owner's syslog server or webhook (hubstore/audit_trail.py)
AUDIT_PRUNE=3600      # seconds between removals of entries older than the kept days
def _audit(stop):
 """Background thread: forward new audit trail entries, count refused calls left out over the per-address cap, and apply the kept days."""
 from hubweb import audit_web
 last_prune=0.0
 while not stop.wait(AUDIT_TICK):
  try: audit_web.flush_left_out()
  except Exception: pass
  try: store.audit_trail_flush()   # 1.83.0: problems found inside other transactions (the board, prompt handoffs, approvals)
  except Exception: pass
  try: store.detections_tick()   # 1.126.0: detection rules read the new entries and open cases (hubstore/detections.py)
  except Exception: pass
  try: store.flight_recorder_tick()   # 1.127.0: the agent flight recorder reads the new entries, board events and agent states (hubstore/flight_recorder.py)
  except Exception: pass
  try: store.audit_trail_forward_tick()
  except Exception: pass   # an unreachable destination is recorded on its state; a busy database is tried again at the next tick
  if time.time()-last_prune>=AUDIT_PRUNE:
   try: store.audit_trail_prune(); last_prune=time.time()
   except Exception: pass
WEBHOOK_TICK=5        # seconds between looks for new events for the owner's event webhooks (hubstore/webhooks.py)
DIGEST_TICK=30        # seconds between looks for the daily digest's time (hubstore/chat_actions.py)
def _integrations(stop):
 """Background thread (1.59.0): send new events to the event webhooks, the daily digest and (1.80.0) the weekly memory check at their times. Its own thread, so a slow
 receiver never holds up the audit trail's forwarding."""
 last_digest=0.0
 while not stop.wait(WEBHOOK_TICK):
  try: store.webhooks_tick()
  except Exception: pass   # a receiver's fault is recorded on its webhook; a busy database is tried again at the next tick
  if time.time()-last_digest>=DIGEST_TICK:
   last_digest=time.time()
   try: store.chat_digest_tick()
   except Exception: pass
   try: store.memory_check_tick()   # 1.80.0: the weekly memory check at its day and time (hubstore/memory_check.py)
   except Exception: pass
   try: store.weekly_digest_tick()   # 1.114.0: the weekly digest of agent work (hubstore/weekly_digest.py)
   except Exception: pass
GIT_TICK=5            # seconds between looks for Git links that are due (each link polls its branch at its own interval; a save wakes it at once)
def _git(stop):
 """Background thread (1.60.0): the two-way Git links (hubstore/git_link.py). Its own thread, because a forge can be slow to answer."""
 while not stop.is_set():
  store.GL_WAKE.wait(GIT_TICK); store.GL_WAKE.clear()
  if stop.is_set(): break
  try: store.git_links_tick()
  except Exception: pass   # a link's fault is recorded on the link; a busy database is tried again at the next tick
TRACKER_TICK=15        # seconds between looks at the issue tracker links (a webhook, a decision or a change wakes it at once)
def _trackers(stop):
 """Background thread (1.66.0): the issue tracker links (hubstore/trackers.py) poll, read new issues, start work, see what ended and post it
 back. Its own thread, because Jira or Linear can be slow to answer."""
 while not stop.is_set():
  store.TK_WAKE.wait(TRACKER_TICK); store.TK_WAKE.clear()
  if stop.is_set(): break
  try: store.trackers_tick()
  except Exception: pass   # a link's fault is recorded on the link or its issue; a busy database is tried again at the next tick
BOARD_TICK=15          # seconds between looks at the agent board (a change on the board wakes it at once)
def _board(stop):
 """Background thread (1.61.0): the agent board (hubstore/board.py) collects answers, checks in on work out and hands ready tasks to agents.
 Its own thread, because asking an API task controller to break a product into tasks can take a minute."""
 while not stop.is_set():
  store.BOARD_WAKE.wait(BOARD_TICK); store.BOARD_WAKE.clear()
  if stop.is_set(): break
  try: store.board_tick()
  except Exception: pass   # a task's fault is recorded on the task; a busy database is tried again at the next tick
  try: store.readme_refresh_tick()   # 1.84.0: README refreshes after a version rise go on the board, and their ends let the Git link push
  except Exception: pass
  for sweep in ('pv_sweep','eval_sweep','rg_sweep','mt_sweep','mf_sweep','rl_sweep','cl_sweep','ac_sweep','bs_sweep','mq_sweep','rp_sweep','fx_sweep','rs_sweep','mp_sweep'):   # 1.165.0: previews, evaluations and release stages move on while the board is idle too; 1.167.0: scheduled tests; 1.168.0: their repairs; 1.172.0: the live demonstration; 1.173.0: the cost ledger; 1.175.0: automation control's stop conditions and held deploys; 1.176.0: searches for a breaking revision
   try: getattr(store,sweep)()
   except Exception: pass
MEANING_TICK=30        # seconds between rounds of search by meaning's vectors while it is on (a round that left work waiting comes back sooner)
def _meaning(stop):
 """Background thread (1.132.0): keeps the vectors of search by meaning (hubstore/meaning.py) up to date with memories, skills and current
 project files. Its own thread, because the first round on a big hub works out many vectors in plain Python. Does nothing while it is off."""
 wait=MEANING_TICK
 while not stop.wait(wait):
  wait=MEANING_TICK
  try:
   done=store.meaning_index_step()
   if done and done.get('more'): wait=2
  except Exception: pass   # a busy database or a model that stopped loading: the status says so; the next round tries again
LIVE_TICK=10           # seconds between looks at the checks before going live (a save, a computer's answer or Run again wakes it at once)
def _live_checks(stop):
 """Background thread (1.95.0): the checks before a save goes live (hubstore/live_checks.py) run on new revisions, wait for the computers that run
 theirs, and let deploys go once they passed. Its own thread, so a large project's checks never hold up the other background work."""
 while not stop.is_set():
  store.LC_WAKE.wait(LIVE_TICK); store.LC_WAKE.clear()
  if stop.is_set(): break
  try: store.live_checks_tick()
  except Exception: pass   # a busy database: the next look tries again
DEPS_TICK=60           # seconds between looks at the dependency trackers (a save's quiet minutes, Check now or a finished scan wake it sooner)
def _deps(stop):
 """Background thread (1.90.0): the dependency trackers (hubstore/deps.py) follow board scans and run the checks that are due. Its own thread,
 because package registries and OSV can be slow to answer."""
 while not stop.is_set():
  store.DEPS_WAKE.wait(DEPS_TICK); store.DEPS_WAKE.clear()
  if stop.is_set(): break
  try: store.deps_tick()
  except Exception: pass   # a check's fault is recorded on the check; a busy database is tried again at the next tick
PEER_TICK=5           # seconds between looks for links to another hub that are due (each link polls at its own interval; a save wakes it at once)
def _peers(stop):
 """Background thread (1.101.0): projects shared between two hubs (hubstore/peer_hubs.py). Its own thread, because the other hub can be slow to
 answer."""
 while not stop.is_set():
  store.PEER_WAKE.wait(PEER_TICK); store.PEER_WAKE.clear()
  if stop.is_set(): break
  try: store.peer_links_tick()
  except Exception: pass   # a link's fault is recorded on the link; a busy database is tried again at the next tick
