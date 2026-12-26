"""Background work: scheduled backups and their off-disk copies, retention, alert bookkeeping, the optional alert webhook, the audit trail's
forwarding and retention, (1.59.0) the event webhooks and the daily digest, (1.60.0) the two-way Git links and (1.66.0) the issue tracker links."""
import contextlib, os, threading, time

import store

ALERT_WEBHOOK=os.environ.get('AI_ALERT_WEBHOOK','')  # optional https URL (ntfy.sh style): one plain-text line when an alert appears or clears
def _alert_send(text):
 if not ALERT_WEBHOOK.startswith('https://'): return
 import urllib.request
 with contextlib.suppress(Exception): urllib.request.urlopen(urllib.request.Request(ALERT_WEBHOOK,data=text.encode('utf-8'),headers={'Title':'AI Hub','User-Agent':'AIHub/1.1'}),timeout=15).close()
def _problem(op,why):
 """1.83.0: a scheduled backup or off-disk copy that failed, in the audit trail (the hub's own work: no key)."""
 store.audit_trail_problem(op,'failed','backup',str(why),key_label='Scheduled backup',via='hub')
def _backup():
 if not store.backup_due(): return
 try: store.backup_now()
 except ValueError as e: _problem('backup_failed',e)   # a failure is recorded and becomes an alert; 1.83.0: and an audit trail entry
def _offsite():
 if not store.offsite_due(): return   # off-disk copies, when the owner turned them on (hubstore/offsite.py); errors are recorded
 out=store.offsite_run()
 if isinstance(out,dict) and out.get('error'): _problem('offsite_copy_failed',out['error'])
def _tell(line):
 with contextlib.suppress(Exception): _alert_send(line)
 with contextlib.suppress(Exception): store.alert_hub(line)   # the env webhook, and the owner's own alert destinations (hubstore/notify.py)
_ALERTS_TOLD=[False]
def _alerts():
 try: lines=store.alerts_tick()
 except Exception:   # 1.228.0: the look at the alerts is itself what keeps failing (a broken or full database): say so once, straight out
  if not _ALERTS_TOLD[0]:
   p=next((p for p in store.loop_problems() if p['name']=='Alerts' and p['alert']),None)
   if p: _ALERTS_TOLD[0]=True; _tell(store.loop_words(p))
  raise
 if _ALERTS_TOLD[0]: _ALERTS_TOLD[0]=False; _tell(store.alert_cleared_words(store.loop_alert_id('Alerts')))
 for line in lines: _tell(line)
def _maintenance(stop):
 """Background thread: the scheduled backup, and alert bookkeeping. Nothing here may take the server down: what fails is tried again at the
 next tick, and is recorded (hub 1.228.0, hubstore/faults.py: hub_status shows it, and it alerts once it keeps failing)."""
 wait=60
 with store.loop_step('Leftover backup files'): store.partials_tidy()   # 1.228.0: what a hub that was killed mid-backup left behind (hubstore/partials.py)
 while not stop.wait(wait):
  wait=300
  with ROUND: _maintenance_round()
ROUND=threading.Lock()   # 1.248.0: one round, or one job of it that Status runs again (hub_health.HH_JOBS), at a time
def _maintenance_round():
  # 1.228.0: each on its own, so a backup that fails never keeps the off-disk copies, the pruning or the alerts from running
  with store.loop_step('Backups'): _backup()
  with store.loop_step('Off-disk copies'): _offsite()
  with store.loop_step('Backup restore test'): store.backup_test_tick()   # 1.104.0: the scheduled full restore test of the newest backup, in the background (hubstore/backup_full.py)
  with store.loop_step('Pruning old revisions'): store.retention_tick()
  with store.loop_step('Alerts'): _alerts()
  with store.loop_step('File history backfill'): store.file_versions_backfill()   # per-file versions for revisions saved before 1.29.0 or by an older hub (hubstore/file_versions.py); a batch per tick
  with store.loop_step('Sealing old secrets'): store.plain_secrets_seal()   # 1.99.0: seal the secrets an older hub kept plain, once this run has been up 15 minutes (hubstore/project_secrets.py)
  with store.loop_step('File locks'): store.locks_tick()   # expired locks end, ended ones are forgotten after 7 days (hubstore/locks.py)
  with store.loop_step('Scratchpad'): store.scratch_tick()   # expired intents close, scratchpad entries older than the kept days go (hubstore/scratch.py)
  with store.loop_step('Client updates'): store.cr_tick(); store.cr_tidy_now()   # 1.265.0: computers that update by themselves, one after the other (hubstore/client_rounds.py); one read while no switch is on
  with store.loop_step('Key hygiene'): store.key_hygiene_tick()   # 1.51.0: replaced keys retire after their grace, and keys near their longest life are reminded (hubstore/key_hygiene.py)
  with store.loop_step('Unused people'): store.signin_rules_tick()   # 1.282.0: hourly, people unused for as long as the owner's sign-in rules say are turned off (hubstore/signin_rules.py)
  with store.loop_step('Usage and cost'): store.usage_cost_tick()   # 1.54.0: old token reports go, and budget and storage quota alerts are sent (hubstore/usage_cost.py)
  with store.loop_step('Usage alerts'): store.usage_alerts_tick()   # 1.71.0: usage alert rules are checked and what crossed its line alerts once (hubstore/usage_alerts.py)
  with store.loop_step('Retention'): store.data_rules_tick()   # 1.55.0: hourly, the retention tidies run with the owner's times, skipping what a legal hold covers (hubstore/data_rules.py)
  with store.loop_step('Opened restore copies'): store.restore_tick()   # 1.56.0: off-disk copies opened for a restore go 30 minutes after their last use (hubstore/restores.py)
  with store.loop_step('Plugin updates'): store.plugins_update_tick()   # 1.100.0: newer releases of plugins with a GitHub source, as often as the owner set (hubstore/plugins.py)
  with store.loop_step('Marketplace updates'): store.market_tick()   # 1.138.0: newer versions of what was installed from other hubs' marketplaces, as often as the owner set (hubstore/marketplace.py)
  with store.loop_step('Audit trail check'): store.audit_trail_check_tick()   # 1.284.0: once a day, every entry and its signature (hubstore/audit_sign.py)
  with store.loop_step('What is wrong'): store.health_tick()   # 1.248.0: since when, today's sizes and what is over, for Status (hubstore/hub_health.py)
def _again(name,job):
 """What runs one job of the round again now, from Status, never beside the round itself."""
 def run():
  with ROUND:
   with store.loop_step(name): job()
 return run
store.HH_JOBS.update({name:_again(name,job) for name,job in {'Backups':lambda:_backup(),'Off-disk copies':lambda:_offsite(),'Backup restore test':lambda:store.backup_test_tick(),
 'Pruning old revisions':lambda:store.retention_tick(),'Alerts':lambda:_alerts(),'File history backfill':lambda:store.file_versions_backfill(),'Sealing old secrets':lambda:store.plain_secrets_seal(),
 'File locks':lambda:store.locks_tick(),'Scratchpad':lambda:store.scratch_tick(),'Key hygiene':lambda:store.key_hygiene_tick(),'Unused people':lambda:store.signin_rules_tick(),'Client updates':lambda:store.cr_tick(),'Usage and cost':lambda:store.usage_cost_tick(),
 'Usage alerts':lambda:store.usage_alerts_tick(),'Retention':lambda:store.data_rules_tick(),'Opened restore copies':lambda:store.restore_tick(),'Plugin updates':lambda:store.plugins_update_tick(),
 'Marketplace updates':lambda:store.market_tick(),'Audit trail check':lambda:store.audit_trail_check_tick(),'What is wrong':lambda:store.health_tick()}.items()})   # hub_health_cases.py: every job of the round is here
ROUTINE_TICK=30  # seconds between looks for routines that are due (hubstore/routines.py)
def _routines(stop):
 """Background thread: send the owner's scheduled routines when they are due. A new hub has none, so this only looks."""
 while not stop.wait(ROUTINE_TICK):
  with store.loop_step('Routines'): store.routines_tick()   # a busy database: the routine is still due at the next look
  with store.loop_step('Sent later'): store.later_tick()   # 1.242.0: quick tasks and saved prompts kept for a time or a usage reset (hubstore/send_later.py)
  with store.loop_step('Plans that wait'): store.plan_tick()   # 1.264.0: one reminder for a plan nobody looked at (hubstore/board_plans.py)
  with store.loop_step('Tasks for people'): store.people_tick()   # 1.259.0: reminders, and what became of a task (hubstore/people_tasks.py); one read on a hub without any
  with store.loop_step('Flows that start by themselves'): store.flow_starts_tick()   # 1.242.0: on a schedule or after a save, where a person turned it on (hubstore/flow_starts.py)
  with store.loop_step('Event rules'): store.event_rules_tick()   # 1.233.0: a project's "when this happens, do that" rules (hubstore/event_rules.py); none on a new hub
  with store.loop_step('Plugin jobs'): store.plugins_tick()   # 1.100.0: plugins' board jobs that are due (hubstore/plugins.py)
  with store.loop_step('Start pages'): store.start_page_tick()   # 1.123.0: start pages of projects quiet since their newest work (hubstore/start_page.py)
  with store.loop_step('Docs that tidy themselves'): store.docs_tidy_tick()   # 1.326.0: projects whose merge setting is tidy, once quiet (hubstore/docs_tidy.py)
  with store.loop_step('Impact map'): store.impact_tick()   # 1.124.0: flag the projects a quiet project's new saves affect (hubstore/impact.py)
AUDIT_TICK=5          # seconds between sends of new audit trail entries to the owner's syslog server or webhook (hubstore/audit_trail.py)
AUDIT_PRUNE=3600      # seconds between removals of entries older than the kept days
def _audit(stop):
 """Background thread: forward new audit trail entries, count refused calls left out over the per-address cap, and apply the kept days."""
 from hubweb import audit_web
 last_prune=0.0
 while not stop.wait(AUDIT_TICK):
  with store.loop_step('Refused calls left out of the audit trail'): audit_web.flush_left_out()
  with store.loop_step('Audit trail'): store.audit_trail_flush()   # 1.83.0: problems found inside other transactions (the board, prompt handoffs, approvals)
  with store.loop_step('Audit trail mark'): store.audit_mark_tick()   # 1.284.0: how far the trail has come, beside the database (hubstore/audit_sign.py)
  with store.loop_step('Detections'): store.detections_tick()   # 1.126.0: detection rules read the new entries and open cases (hubstore/detections.py)
  with store.loop_step('Flight recorder'): store.flight_recorder_tick()   # 1.127.0: the agent flight recorder reads the new entries, board events and agent states (hubstore/flight_recorder.py)
  with store.loop_step('Audit trail forwarding'): store.audit_trail_forward_tick()   # an unreachable destination is recorded on its state; a busy database is tried again at the next tick
  if time.time()-last_prune>=AUDIT_PRUNE:
   with store.loop_step('Audit trail pruning'): store.audit_trail_prune(); last_prune=time.time()
WEBHOOK_TICK=5        # seconds between looks for new events for the owner's event webhooks (hubstore/webhooks.py)
DIGEST_TICK=30        # seconds between looks for the daily digest's time (hubstore/chat_actions.py)
def _integrations(stop):
 """Background thread (1.59.0): send new events to the event webhooks, the daily digest and (1.80.0) the weekly memory check at their times. Its own thread, so a slow
 receiver never holds up the audit trail's forwarding."""
 last_digest=0.0
 while not stop.wait(WEBHOOK_TICK):
  with store.loop_step('Event webhooks'): store.webhooks_tick()   # a receiver's fault is recorded on its webhook; a busy database is tried again at the next tick
  with store.loop_step('Alerts that wait'): store.notify_retry_tick()   # 1.238.0: alerts an outage kept back go again (hubstore/notify_retry.py)
  if time.time()-last_digest>=DIGEST_TICK:
   last_digest=time.time()
   with store.loop_step('Daily digest'): store.chat_digest_tick()
   with store.loop_step('Texts to look at'): store.planted_step()   # 1.234.0: a few new or changed texts are looked at for planted instructions (hubstore/planted_marks.py)
   with store.loop_step('Memory check'): store.memory_check_tick()   # 1.80.0: the weekly memory check at its day and time (hubstore/memory_check.py)
   with store.loop_step('Weekly digest'): store.weekly_digest_tick()   # 1.114.0: the weekly digest of agent work (hubstore/weekly_digest.py)
GIT_TICK=5            # seconds between looks for Git links that are due (each link polls its branch at its own interval; a save wakes it at once)
def _git(stop):
 """Background thread (1.60.0): the two-way Git links (hubstore/git_link.py). Its own thread, because a forge can be slow to answer."""
 while not stop.is_set():
  store.GL_WAKE.wait(GIT_TICK); store.GL_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Git links'): store.git_links_tick()   # a link's fault is recorded on the link; a busy database is tried again at the next tick
  with store.loop_step('Work from Git'): store.git_work_tick()   # 1.245.0: issues, failed checks and pull requests as board work (hubstore/git_work.py); nothing until a project switches it on
TRACKER_TICK=15        # seconds between looks at the issue tracker links (a webhook, a decision or a change wakes it at once)
def _trackers(stop):
 """Background thread (1.66.0): the issue tracker links (hubstore/trackers.py) poll, read new issues, start work, see what ended and post it
 back. Its own thread, because Jira or Linear can be slow to answer."""
 while not stop.is_set():
  store.TK_WAKE.wait(TRACKER_TICK); store.TK_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Issue trackers'): store.trackers_tick()   # a link's fault is recorded on the link or its issue; a busy database is tried again at the next tick
BOARD_TICK=15          # seconds between looks at the agent board (a change on the board wakes it at once)
SWEEPS=(('pv_sweep','Docker previews'),('eval_sweep','Evaluations'),('rg_sweep','Release stages'),('mt_sweep','Scheduled tests'),('mf_sweep','Repair proposals'),('rl_sweep','Live demonstrations'),
 ('cl_sweep','Cost ledger'),('ac_sweep','Automation control'),('bs_sweep','Breaking revision searches'),('mq_sweep','Merge queue'),('rp_sweep','Replay previews'),('fx_sweep','Test fixtures'),
 ('rs_sweep','Release sets'),('mp_sweep','Model pool'),
 ('wake_up_sweep','Waking computers'),('sug_sweep','Finished sessions'),('again_sweep','Failures that keep coming back'),
 ('outside_sweep','Start from outside'),('bi_sweep','Break-in tests'),('lead_sweep','Project leads'),('wl_sweep','Work Log'),('at_sweep','App tester'),('xp_sweep','Experiments'))   # 1.322.0: at_sweep (hubstore/app_tester.py); 1.249.0: again_sweep (hubstore/again.py); 1.261.0: outside_sweep, at once after a call (hubstore/outside.py); 1.275.0: wl_sweep (hubstore/work_sum.py); 1.324.0: xp_sweep (hubstore/experiment_runs.py)
def _board(stop):
 """Background thread (1.61.0): the agent board (hubstore/board.py) collects answers, checks in on work out and hands ready tasks to agents.
 Its own thread, because asking an API task controller to break a product into tasks can take a minute."""
 while not stop.is_set():
  store.BOARD_WAKE.wait(BOARD_TICK); store.BOARD_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Agent board'): store.board_tick()   # a task's fault is recorded on the task; a busy database is tried again at the next tick
  with store.loop_step('README refresh'): store.readme_refresh_tick()   # 1.84.0: README refreshes after a version rise go on the board, and their ends let the Git link push
  for sweep,name in SWEEPS:   # 1.165.0: previews, evaluations and release stages move on while the board is idle too; 1.167.0: scheduled tests; 1.168.0: their repairs; 1.172.0: the live demonstration; 1.173.0: the cost ledger; 1.175.0: automation control's stop conditions and held deploys; 1.176.0: searches for a breaking revision
   with store.loop_step(name): getattr(store,sweep)()
MEANING_TICK=30        # seconds between rounds of search by meaning's vectors while it is on (a round that left work waiting comes back sooner)
def _meaning(stop):
 """Background thread (1.132.0): keeps the vectors of search by meaning (hubstore/meaning.py) up to date with memories, skills and current
 project files. Its own thread, because the first round on a big hub works out many vectors in plain Python. Does nothing while it is off."""
 wait=MEANING_TICK
 while not stop.wait(wait):
  wait=MEANING_TICK
  with store.loop_step('Search by meaning'):
   done=store.meaning_index_step()
   if done and done.get('more'): wait=2   # a busy database or a model that stopped loading: the status says so; the next round tries again
LIVE_TICK=10           # seconds between looks at the checks before going live (a save, a computer's answer or Run again wakes it at once)
def _live_checks(stop):
 """Background thread (1.95.0): the checks before a save goes live (hubstore/live_checks.py) run on new revisions, wait for the computers that run
 theirs, and let deploys go once they passed. Its own thread, so a large project's checks never hold up the other background work."""
 while not stop.is_set():
  store.LC_WAKE.wait(LIVE_TICK); store.LC_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Checks before going live'): store.live_checks_tick()   # a busy database: the next look tries again
DEPS_TICK=60           # seconds between looks at the dependency trackers (a save's quiet minutes, Check now or a finished scan wake it sooner)
def _deps(stop):
 """Background thread (1.90.0): the dependency trackers (hubstore/deps.py) follow board scans and run the checks that are due. Its own thread,
 because package registries and OSV can be slow to answer."""
 while not stop.is_set():
  store.DEPS_WAKE.wait(DEPS_TICK); store.DEPS_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Dependency checks'): store.deps_tick()   # a check's fault is recorded on the check; a busy database is tried again at the next tick
NEW_PACKAGES_TICK=60   # seconds between looks at what waits; a change, a save and a yes wake it at once
def _new_packages(stop):
 """Background thread (1.272.0): asks the public lists about the packages a change or a save adds (hubstore/new_packages.py). Its own thread, so a slow list holds nothing up."""
 while not stop.is_set():
  store.NP_WAKE.wait(NEW_PACKAGES_TICK); store.NP_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('New packages'): store.new_packages_tick()   # a busy database or a fault: the look is still there at the next tick
PEER_TICK=5           # seconds between looks for links to another hub that are due (each link polls at its own interval; a save wakes it at once)
def _peers(stop):
 """Background thread (1.101.0): projects shared between two hubs (hubstore/peer_hubs.py). Its own thread, because the other hub can be slow to
 answer."""
 while not stop.is_set():
  store.PEER_WAKE.wait(PEER_TICK); store.PEER_WAKE.clear()
  if stop.is_set(): break
  with store.loop_step('Links to other hubs'): store.peer_links_tick()   # a link's fault is recorded on the link; a busy database is tried again at the next tick
