"""What follows a computer when its key is replaced (hub 1.237.0; hubstore/key_hygiene.py replaces keys, docs/design.md, Key hygiene).

A key's id is written in many places: the board's roster, the skills a computer follows, the computer a check runs on, a scheduled test's hosts.
Replacing the key by hand, by the computer itself or at the longest key life makes a new id, and whatever still names the old one points at a
computer that no longer exists. This module lists every such place, in three kinds:

- KM_SHARED: rows both keys need while the old one still works. They are copied when the new key is first used, and the old key's go when it retires.
- KM_ROWS: rows that move when the old key retires (KM_EARLY: already at the new key's first use, since the new key's work depends on them).
- KM_TEXT: settings kept as JSON that name keys inside; every mention is changed (KM_LISTS: lists that name both keys in between).

Where the new key already has the same thing of its own, one of the two stays (KM_ONE, _km_twins). The table key_moved says what is through for a
pair of keys: 'used' (what the new key's first use brings along) and 'moved' (all of it), each written in the transaction that did it, so a hub
that was stopped or updated in between does the rest later.

KM_STAYS lists the columns that keep the old id on purpose, with the reason: records of what happened, and what ends with the key.
hub_tests/links_cases.py goes through the database's columns and fails when one that looks like it holds a key is in none of the lists (these,
and COPIED and MOVED in key_hygiene): a new table says here what happens to it. An id is 16 random hex characters, so a mention is never by chance."""
import json, time
from hubstore.db import connect

KM_SHARED=(('skill_subscriptions','subscriber'),('conversations','device'),('conv_carry_keys','device'),('agent_models','device'),('text_agents','device'),('thinking_ready','device'),('cloud_ready','device'),('usage_levels','target'),
 ('setup_limits','computer'),('mp_hosts','computer'),('detection_mutes','subject'))
KM_EARLY=(('board_agents','target'),('deploy_targets','device'))
KM_ROWS=(('agent_results','device'),('agent_save_problems','device'),('agent_status','device'),('board_disk_holds','target'),('board_live','device'),
 ('board_previews','device'),('preview_openings','device'),('board_uptime','target'),('change_proposals','key'),('clashes','key'),('cloud_runs','device'),('conv_carry','sender'),('conv_carry','fetched_by'),
 ('create_receipts','caller'),('deploy_found','device'),('dr_findings','device'),('fx_instances','host'),('git_proposals','key'),('git_proposal_saves','key'),
 ('handoff_reports','device'),('handoffs','claimed_by'),('talks','device'),('talk_on','device'),('save_sessions','device'),('talks','target'),('install_rehearsals','computer'),('mp_loaded','computer'),('mp_requests','host'),('mt_runs','device'),
 ('opencode_key_uses','device'),('opencode_setup_runs','computer'),('peer_shares','key'),('pj_jobs','key'),('plan_signin_holds','device'),
 ('plan_signin_logins','device'),('plan_signin_ended','device'),('release_good','home'),('release_runs','home'),('release_runs','stage_device'),('removal_asks','key'),('rl_runs','host'),('rl_runs','drill_key'),
 ('routing_seen','device'),('rp_runs','host'),('secret_presence','device'),('setup_found','device'),('setup_jobs','device'),('setup_managed','device'),
 ('setup_tests','device'),('skill_installs','caller'),('skill_subscriptions','by'),('skill_usage','caller'),('skill_use_log','caller'),('staged_by','device'),('usage_alert_rules','target'),
 ('usage_alert_state','who'),('usage_budget_alerts','who'),('usage_budgets','target'),('usage_reports','device'),('usage_tokens','key'),
 ('worker_autodeploy','device'),('worker_status','device'),('wake_cards','device'),('wake_tries','via'),('session_looks','device'),('lesson_more','device'),
 ('agent_asks','device'),
 ('computer_use','pc'),('alert_faults','place'),
 ('client_round_keys','device'),('local_undo','device'),('local_undo_folders','device'),('local_undo_asks','device'),   # local_undo: 1.266.0 (hubstore/local_undo.py); 1.265.0 (hubstore/client_rounds.py). alert_faults: 1.262.0, what fails on it (hubstore/alert_faults.py). computer_use: 1.262.0, a key on no computer; the rest has the computer's own id. agent_asks: agent_asks: 1.251.0, so a computer whose key is replaced while it waits still hears the answer
 ('unsaved_computers','device'),('unsaved_folders','device'),('unsaved_asks','device'),   # 1.277.0 (hubstore/unsaved.py)
 ('client_signatures','device'),   # 1.283.0 (hubstore/client_signatures.py)
 ('app_error_looks','device'),('app_errors','device'),   # 1.278.0 (hubstore/app_errors.py)
 ('bi_runs','device'),   # 1.325.0 (hubstore/break_in.py)
 ('at_runs','device'),   # 1.322.0 (hubstore/app_tester.py)
 ('tool_reports','device'))   # 1.279.0 (hubstore/tool_list.py)
KM_LISTS=(('secret_names','computers'),('inbox_rules','allowed'),('plans','keys'))   # plans: 1.256.0 (hubstore/plans.py)
KM_TEXT_EARLY=(('live_checks','settings'),('mt_schedules','hosts'),('release_rules','rules'))
KM_TEXT=(('board_tasks','avoid'),('conv_carry','recipients'),('conv_carry','wrapped'),('eval_runs','variants'),('event_rules','params'),('git_links','settings'),
 ('meta','value'),('recipe_flows','steps'),('route_rules','rules'),('tasks','actors'),('tracker_links','settings'),
 ('experiments','plan'),('experiments','frozen'),('exp_trials','who'))   # 1.324.0: the computer or model an experiment goes on with; its fingerprint stays the one of the start
# Rows of KM_ROWS and KM_EARLY of which a key may have only one with the same values here: a unique index says so, or (the board's roster, usage
# alert rules) two would do the same thing twice. links_cases.py fails for a unique index over a moved column that is not listed.
KM_ONE={('usage_tokens','key'):('event',),('usage_budgets','target'):('scope',),('board_agents','target'):('agent','model'),
 ('usage_alert_rules','target'):('owner','kind','scope','settings'),('app_errors','device'):('project','key')}
KM_WITH={'board_agents':(('board_ranks','entry'),),'usage_budgets':(('usage_budget_alerts','budget'),),'usage_alert_rules':(('usage_alert_state','rule'),)}   # what goes with a row that goes
_RECORD='a record of what happened, with the key as it was then'
_ENDS='it ends with the key'
_OTHER='not a computer\'s key'
KM_STAYS={**{x:_RECORD for x in ('audit.target','audit_trail.key','audit_trail.target','audit_trail.computer','detection_cases.key','detection_cases.subject',
  'detection_cases.computer','detection_evidence.target','detection_hits.subject','file_versions.key','flight_records.key','flight_records.computer','flight_seen.device',
  'hold_keys.key','key_rotations.old','key_rotations.new','provenance_records.device','pruned.device','task_logs.target','transport_seen.who','account_prefs.device',
  'od_drafts.target','board_failure_causes.who','board_failures.who','board_lessons.who','memory_versions.who','release_parts.who','undo_bin.who','change_proposals.who',
  'clashes.who','git_proposals.who','removal_asks.who','tracker_items.who','board_early.by_who','cloud_projects.by_who','board_skip.by_who','board_steers.by_who','board_takeovers.gone','board_takeovers.took','recipe_flow_runs.steps',
  'board_plans.who')},
 **{x:_ENDS for x in ('key_life.key','key_use.key','key_moved.old','key_moved.new','big_uploads.device_id','big_uploads.device','big_blobs.device','big_finishing.device_id','big_upload_parts.device_id')},
 **{x:_OTHER for x in ('account_prefs.value','board_lessons.target','board_live.in_key','change_review.settings','cl_reports.key','cl_state.value','cn_rehearsals.steps','content_reviews.key',
  'conv_carry_rules.allowed','cloud_projects.allowed','dep_cache.key','dep_projects.settings','dev_egress.hosts','dev_fallback_steps.steps','di_events.key','di_items.key','di_pages.key',
  'dr_exceptions.subject','dr_findings.subject','dr_plans.steps','ext_runs.steps','fq_settings.value','fx_instances.owner','git_ci_holds.owner','git_link_signing.key','git_stages.key',
  'git_stages.parent','hub_update_reports.target_key','hub_update_requests.target','hub_update_requests.target_key','impact_flags.target','legal_holds.target',
  'live_check_holds.owner','login_passkeys.public_key','person_passkeys.public_key','market_sources.new_key','meaning_vectors.key','meta.key','notify_desktop_inbox.target','notify_desktop_seen.target','notify_failing.target','notify_waiting.target','od_conflicts.device','od_drafts.device',
  'od_plans.device','offsite_copies.target','opencode_config_active.owner','opencode_config_tests.owner','opencode_configs.owner','opencode_keys.value',
  'peer_links.settings','git_work.settings','plugins.settings','planted_texts.rules','project_state_settings.settings','readme_refresh.settings','recipe_runs.proposal_key','recipe_runs.run_key','release_part_holds.owner','relset_plans.steps',
  'relset_runs.steps','rl_runs.steps','skill_tags.rules','sso_sessions.key','approval_rules.subject','storage_alerts.target','storage_measure.target','storage_quotas.target',
  'tk_sessions.holder','tracker_items.issue_key','tracker_items.key','usage_alert_log.owner','usage_alert_rules.owner','usage_alert_rules.settings','webhooks.host',
  'widget_defs.owner','widget_pages.owner','work_log_filters.owner','talks.owner','ask_files.owner','text_runs.owner','hub_answers.owner','write_ups.owner','first_plans.owner','brought.owner','brought_rows.owner','dm_decisions.owner','skill_subscriptions.value','agent_asks.by_who','lesson_more.target','session_look_people.settings','calendar_feeds.owner',
  'people_tasks.who','client_follow.who','client_rounds.who','client_round_keys.who','outside_doors.owner')}}
KM_STAYS['client_signatures.key']=KM_STAYS['client_signatures.who']=_OTHER   # 1.283.0: an SSH key's public half, and a person
KM_STAYS['plugin_asks.who']=KM_STAYS['plugin_items.by_who']=KM_STAYS['plugin_items.value']=_OTHER   # 1.310.0: names, and what a plugin keeps (hubstore/plugin_store.py)
KM_STAYS['online_pages.hosts']=_OTHER   # 1.333.0: the sites a page may load from (hubstore/online_store.py)
KM_STAYS['talk_closed.owner']=_OTHER   # 1.337.0: a person (hubstore/talk_sessions.py)
KM_STAYS['quick_notes.owner']=_OTHER   # 1.292.0: a person (hubstore/quick_notes.py)
KM_STAYS['pl_says.who']=KM_STAYS['pl_leads.owner']=KM_STAYS['pl_leads.settings']=_OTHER   # 1.320.0: a person, and limits with a computer's own id (hubstore/lead_store.py)
KM_STAYS['my_words.owner']=_OTHER   # 1.305.0: a person (hubstore/my_words.py)
KM_STAYS['experiments.owner']=_OTHER   # 1.324.0: a person (hubstore/experiments_store.py)
KM_STAYS['circle_runs.steps']=_OTHER   # 1.267.0: how many steps repeat (hubstore/circles.py)
KM_STAYS['wl_sums.hosts']=_OTHER   # 1.275.0: made from the hand-offs, and made again when their key moves (hubstore/work_sum.py ws_forget)
KM_STAYS['bi_projects.computer']=_OTHER   # 1.325.0: a computer's own id, not a key's (hubstore/break_in.py)
KM_STAYS['at_runs.steps']=_OTHER   # 1.322.0: how many steps a run made (hubstore/app_tester.py)
KM_STAYS['app_errors.key']=_OTHER   # 1.278.0: what tells one error from another (hubstore/app_errors.py)

with connect() as c: c.execute('CREATE TABLE IF NOT EXISTS key_moved(old TEXT NOT NULL,new TEXT NOT NULL,what TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(old,new,what))')
def _km_is(c,old,new,what): return c.execute('SELECT 1 FROM key_moved WHERE old=? AND new=? AND what=?',(old,new,what)).fetchone() is not None
def _km_did(c,old,new,what): c.execute('INSERT OR REPLACE INTO key_moved(old,new,what,at) VALUES(?,?,?,?)',(old,new,what,time.time()))

def _km_cols(c,table):
 try: return {r[1]:r[5] for r in c.execute(f'PRAGMA table_info("{table}")')}
 except Exception: return {}   # a table this hub has not made
def _km_twin(cols,table,col):
 """SQL: true when the new key has a row of its own in this place already (the same primary key otherwise)."""
 rest=[x for x,pk in cols.items() if pk and x!=col]
 return f'EXISTS(SELECT 1 FROM "{table}" x WHERE x."{col}"=?'+''.join(f' AND x."{y}"="{table}"."{y}"' for y in rest)+')'
def _km_copy(c,table,col,old,new):
 cols=_km_cols(c,table)
 if col not in cols: return
 rest=[x for x in cols if x!=col]; names=''.join(f',"{x}"' for x in rest)
 c.execute(f'INSERT OR IGNORE INTO "{table}"("{col}"{names}) SELECT ?{names} FROM "{table}" WHERE "{col}"=?',(new,old))
def _km_twins(c,table,col,old,new):
 """The new key has the same thing of its own already: its own stays, and the old key's goes (KM_ONE)."""
 same=KM_ONE.get((table,col))
 if not same: return
 twin=f'EXISTS(SELECT 1 FROM "{table}" x WHERE x."{col}"=?'+''.join(f' AND x."{y}"="{table}"."{y}"' for y in same)
 if table=='usage_tokens':   # running totals, reported under both keys while the old one still worked: the later report holds the earlier one, so they are never added up
  total=lambda t: '+'.join(f'{t}.{x}' for x in ('input','output','cache_read','cache_write'))
  c.execute(f'DELETE FROM usage_tokens WHERE key=? AND {twin} AND (x.at>usage_tokens.at OR (x.at=usage_tokens.at AND {total("x")}>{total("usage_tokens")})))',(new,old))
 for t,ref in KM_WITH.get(table,()): c.execute(f'DELETE FROM "{t}" WHERE "{ref}" IN (SELECT id FROM "{table}" WHERE "{col}"=? AND {twin}))',(old,new))
 c.execute(f'DELETE FROM "{table}" WHERE "{col}"=? AND {twin})',(old,new))
def _km_row(c,table,col,old,new):
 cols=_km_cols(c,table)
 if col not in cols: return
 if cols[col]:   # part of the primary key: what the new key already has of its own stays, and the old key's goes
  if table=='skill_usage': c.execute('UPDATE skill_usage SET uses=uses+coalesce((SELECT x.uses FROM skill_usage x WHERE x.caller=? AND x.name=skill_usage.name AND x.kind=skill_usage.kind),0) WHERE caller=?',(old,new))   # counted together
  c.execute(f'UPDATE "{table}" SET "{col}"=? WHERE "{col}"=? AND NOT {_km_twin(cols,table,col)}',(new,old,new))
  c.execute(f'DELETE FROM "{table}" WHERE "{col}"=?',(old,))
 else:
  _km_twins(c,table,col,old,new)
  c.execute(f'UPDATE "{table}" SET "{col}"=? WHERE "{col}"=?',(new,old))
def _km_list(c,table,col,old,new,keep):
 """A JSON list of keys: the new key beside the old one (keep), or in its place."""
 if col not in _km_cols(c,table): return
 for (text,) in c.execute(f'SELECT DISTINCT "{col}" FROM "{table}" WHERE instr("{col}",?)>0',(old,)).fetchall():
  try: was=json.loads(text)
  except (TypeError,ValueError): continue
  if not isinstance(was,list): continue
  out=[]
  for v in was:
   for x in ((v,new) if keep else (new,)) if v==old else (v,):
    if x not in out: out.append(x)
  c.execute(f'UPDATE "{table}" SET "{col}"=? WHERE "{col}"=?',(json.dumps(out),text))
def _km_text(c,table,col,old,new):
 if col not in _km_cols(c,table): return
 if table=='live_checks': return _km_checks(c,old,new)
 if table=='mt_schedules': return _km_tests(c,old,new)
 if table=='git_links': _km_git(c,old,new)
 c.execute(f'UPDATE "{table}" SET "{col}"=replace("{col}",?,?) WHERE instr("{col}",?)>0',(old,new,old))
def _km_checks(c,old,new):
 """The checks before going live: a check that ran on the old key keeps its results, which are kept by what the check says."""
 from hubstore.live_checks import _fp
 for project,text in c.execute('SELECT project,settings FROM live_checks WHERE instr(settings,?)>0',(old,)).fetchall():
  try: s=json.loads(text)
  except ValueError: continue
  for check in (s.get('checks') or []) if isinstance(s,dict) else []:
   if not isinstance(check,dict) or check.get('computer')!=old: continue
   fp=_fp(check); check['computer']=new
   c.execute("UPDATE live_check_results SET fp=? WHERE check_id=? AND fp=? AND detail NOT LIKE 'Nowhere to run it%'",(_fp(check),check.get('id'),fp))   # one that had nowhere to run runs now
  c.execute('UPDATE live_checks SET settings=? WHERE project=?',(json.dumps(s,sort_keys=True),project))
def _km_tests(c,old,new):
 """Scheduled tests: the owner's consent names the computers, so it is written again for the same computer under its new key."""
 from hubstore.maint_tests import _consent, _row
 for r in c.execute('SELECT * FROM mt_schedules WHERE instr(hosts,?)>0',(old,)).fetchall():
  try: s=_row(r); ok=r['consent']==_consent(s)
  except (TypeError,ValueError): continue
  s['hosts']=list(dict.fromkeys(new if h==old else h for h in s['hosts']))
  c.execute('UPDATE mt_schedules SET hosts=?,consent=? WHERE id=?',(json.dumps(s['hosts']),_consent(s) if ok else r['consent'],r['id']))
def _km_git(c,old,new):
 """A Git link's rules about the key: a rule the owner already made for the new key wins over the old key's."""
 for project,text in c.execute('SELECT project,settings FROM git_links WHERE instr(settings,?)>0',(old,)).fetchall():
  try: s=json.loads(text)
  except ValueError: continue
  rules=s.get('rules') if isinstance(s,dict) else None
  if not isinstance(rules,list) or not any(isinstance(r,dict) and r.get('subject')=='key:'+new for r in rules): continue
  s['rules']=[r for r in rules if not (isinstance(r,dict) and r.get('subject')=='key:'+old)]
  c.execute('UPDATE git_links SET settings=? WHERE project=?',(json.dumps(s,sort_keys=True),project))

def key_moves_used(old,new):
 """The new key is in use (key_hygiene.key_use_seen, at its first use, or the next one when that failed): what its work depends on follows now. The
 old key works a little longer."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM key_rotations WHERE old=? AND new=?',(old,new)).fetchone() or _km_is(c,old,new,'used'): return
  for t,col in KM_SHARED: _km_copy(c,t,col,old,new)
  for t,col in KM_EARLY: _km_row(c,t,col,old,new)
  for t,col in KM_LISTS: _km_list(c,t,col,old,new,True)
  for t,col in KM_TEXT_EARLY: _km_text(c,t,col,old,new)
  _km_did(c,old,new,'used')
def _key_moves(c,old,new):
 """The old key retires (key_hygiene._retire_in), inside the caller's transaction: everything that still names it now names the new one."""
 copied=_km_is(c,old,new,'used')
 for t,col in KM_SHARED:
  if not copied: _km_copy(c,t,col,old,new)   # never used, or its first use was on an older hub or in a moment the database was busy
  if col in _km_cols(c,t): c.execute(f'DELETE FROM "{t}" WHERE "{col}"=?',(old,))
 for t,col in KM_EARLY+KM_ROWS: _km_row(c,t,col,old,new)
 for t,col in KM_LISTS: _km_list(c,t,col,old,new,False)
 for t,col in KM_TEXT_EARLY+KM_TEXT: _km_text(c,t,col,old,new)
 _km_did(c,old,new,'moved')

KM_REPAIRED='key_moves_repaired'; _KM_LOOKED=[False]
def key_moves_repair():
 """Once per hub, and for newer replacements once after each start (the hub may have been back on an older version for a while): keys replaced
 before 1.237.0 left rows behind that name them. The audit trail says which key took each one's place; where that key (or its own replacement)
 still works, the rows follow it. Each pair is a transaction of its own: one that fails does not hold up the others, and only it is tried again at
 the next look. Returns the pairs repaired and the errors."""
 with connect() as c:
  r=c.execute('SELECT value FROM meta WHERE key=?',(KM_REPAIRED,)).fetchone()
  if r and _KM_LOOKED[0]: return [],[]
  try: seen=int(json.loads(r[0]).get('seen') or 0) if r else 0
  except (TypeError,ValueError,AttributeError): seen=0
  rows=c.execute("SELECT id,key,detail FROM audit_trail WHERE op='key_replaced' AND id>? ORDER BY id",(seen,)).fetchall()
  if r and not rows: _KM_LOOKED[0]=True; return [],[]
  live={x[0] for x in c.execute('SELECT id FROM tokens')}; done={x[0] for x in c.execute("SELECT old FROM key_moved WHERE what='moved'")}; after={}
  for x in rows:
   try: after[json.loads(x['detail'] or '{}')['old']]=x['key']
   except (TypeError,ValueError,KeyError): pass
 pairs=[]; failed=[]
 for old in after:
  if old in live: continue
  new=after[old]; been={old}
  while new not in live and new in after and new not in been: been.add(new); new=after[new]
  if new not in live or old in done: continue
  try:
   with connect() as c: c.execute('BEGIN IMMEDIATE'); _key_moves(c,old,new)
   pairs.append((old,new))
  except Exception as e: failed.append(e)
 if not failed:
  with connect() as c: c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',(KM_REPAIRED,json.dumps(dict(at=time.time(),keys=len(pairs),seen=max([seen]+[x['id'] for x in rows])))))
  _KM_LOOKED[0]=True
 return pairs,failed
