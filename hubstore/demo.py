"""The try-it demo hub (hub 1.125.0, docs/demo-hub.md): a hub anyone can open and try, with sample projects, that goes back to its
starting state every night.

Turned on with AI_DEMO=1 (deploy/demo/compose.yaml). Then:

- At start (server.py calls prepare_at_start before the database is opened) the data folder must be the demo's own: an empty folder, or
  one that holds the marker file .aihub-demo. A folder that holds a hub but no marker is refused, so a real hub is never wiped by
  mistake. When the night's reset time has passed since the last reset, everything in the folder but the marker is deleted.
- After the database is open (server.py's start-up), seed_if_needed fills a fresh demo with sample projects, memories, a skill, board
  tasks and a scratchpad note, and names the hub "AI Hub demo".
- reset_loop runs in the background and stops the hub at the reset time (AI_DEMO_RESET_AT, HH:MM in UTC, default 09:00, which is 3 AM in
  Chicago); Docker's restart policy starts it again, and the reset happens at that start.
- The hub makes no connections out: every socket connect to an address that is not this machine's own (loopback) is refused
  (block_outbound), so no alert, webhook, Git push, update check or tracker call leaves it. AI_DEMO_ALLOW_OUTBOUND=1 lifts this.
- Anyone who opens it without a key is a demo visitor (server.py's Guard): the portal's pages, and only the calls in VISITOR_OPS below,
  which read, or change sample work that the reset throws away. Keys, sign-in, alerts, webhooks, links to other services, secrets,
  people, the audit trail, deletes and the hub's settings are not on the list. Writes are capped per address and per day.
- The background jobs that reach outside or hand work out (routines, integrations, Git links, the board, trackers, dependency checks, live
  checks, peer hubs) do not run.

Importing this module opens no database; only hubstore.settings is read, so server.py can call prepare_at_start before `import store`."""
import argparse, base64, datetime, ipaddress, json, os, shutil, socket, sys, threading, time
from pathlib import Path
from hubstore.settings import DATA, DB_URL

MARKER='.aihub-demo'
KEEP=frozenset({MARKER,'lost+found'})   # never deleted by a reset (lost+found: the folder may be a whole disk)
EXIT_CODE=3   # the stop at the reset time: not 0, so a systemd unit with Restart=on-failure starts the hub again too
NAME='AI Hub demo'
NOTICE='This is a demo hub. Anyone can see and change what is here, and it goes back to its starting state every night. Do not put anything private in it.'
REFUSED='Not available in the demo hub'

def on():
 """Whether this hub runs as the demo (AI_DEMO=1). Read each time, so the tests can turn it on and off."""
 return os.environ.get('AI_DEMO','').strip()=='1'

# ---- when the reset happens ----------------------------------------------------------------------------------------------------------------
def reset_at():
 """(hour, minute) in UTC of the nightly reset: AI_DEMO_RESET_AT, HH:MM, default 09:00 (3 AM in Chicago in winter)."""
 raw=os.environ.get('AI_DEMO_RESET_AT','09:00').strip()
 try:
  h,m=(int(x) for x in raw.split(':',1))
  if 0<=h<24 and 0<=m<60: return h,m
 except ValueError: pass
 raise RuntimeError(f'AI_DEMO_RESET_AT must be HH:MM in UTC, such as 09:00, not {raw!r}')
def last_reset(now=None):
 """The latest scheduled reset time at or before now (a Unix time)."""
 now=time.time() if now is None else now
 h,m=reset_at()
 d=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).replace(hour=h,minute=m,second=0,microsecond=0)
 if d.timestamp()>now: d-=datetime.timedelta(days=1)
 return d.timestamp()
def next_reset(now=None):
 """The next scheduled reset time after now."""
 return last_reset(now)+86400

# ---- the data folder -----------------------------------------------------------------------------------------------------------------------
def _marker(data):
 try: m=json.loads((Path(data)/MARKER).read_text(encoding='utf-8'))
 except (OSError,ValueError): return None
 return m if isinstance(m,dict) and m.get('demo') is True else None
def _write_marker(data,m):
 p=Path(data)/MARKER; tmp=p.with_name(p.name+'.tmp')
 tmp.write_text(json.dumps(m,sort_keys=True),encoding='utf-8'); os.replace(tmp,p)
def _entries(data):
 return [p for p in Path(data).iterdir() if p.name not in KEEP and p.name!=MARKER+'.tmp']
def _wipe(data):
 for p in _entries(data):
  if p.is_dir() and not p.is_symlink(): shutil.rmtree(p)
  else: p.unlink()
def prepare_at_start(data=None,now=None,outbound=True):
 """At server start, before the database is opened: check the folder is the demo's own, reset it when the night's reset is due, and stop
 connections out. Returns 'new', 'reset' or 'kept', or None when demo mode is off."""
 if not on(): return None
 reset_at()   # a wrong AI_DEMO_RESET_AT stops the start here, with its reason
 if DB_URL: raise RuntimeError('The demo hub keeps its data in SQLite in its own folder: unset AI_DB_URL (docs/demo-hub.md)')
 data=Path(data or DATA); now=time.time() if now is None else now
 data.mkdir(parents=True,exist_ok=True)
 m=_marker(data)
 if m is None:
  if _entries(data): raise RuntimeError(f'AI_DEMO=1, but {data} already holds a hub that is not a demo. The demo wipes its folder every night, '
                                         'so it starts only in an empty folder of its own (docs/demo-hub.md). Nothing was changed.')
  m=dict(demo=True,created=now,reset_at=now,resets=0,seeded=False); _write_marker(data,m); state='new'
 elif float(m.get('reset_at') or 0)<last_reset(now):
  _wipe(data); m.update(reset_at=now,resets=int(m.get('resets') or 0)+1,seeded=False); _write_marker(data,m); state='reset'
 else: state='kept'
 if outbound and os.environ.get('AI_DEMO_ALLOW_OUTBOUND','').strip()!='1': block_outbound()
 print(f'Demo hub: {state} (next reset {datetime.datetime.fromtimestamp(next_reset(now),datetime.timezone.utc):%Y-%m-%d %H:%M} UTC)',flush=True)
 return state
def reset_now(data=None):
 """Mark the demo for a reset at its next start (python -m hubstore.demo reset, then restart the hub)."""
 data=Path(data or DATA); m=_marker(data)
 if m is None: raise SystemExit(f'{data} is not a demo hub folder (no {MARKER}): nothing changed')
 m['reset_at']=0; _write_marker(data,m)

def reset_loop(stop,exit=os._exit,clock=time.time):
 """Background thread: stop the hub at the next reset time so it starts again on a clean folder (prepare_at_start does the wipe)."""
 target=next_reset(clock())
 while not stop.is_set():
  left=target-clock()
  if left<=0:
   print('Demo hub: nightly reset, restarting',flush=True); exit(EXIT_CODE); return
  stop.wait(min(left,600))

# ---- no connections out --------------------------------------------------------------------------------------------------------------------
class OutboundBlocked(ConnectionRefusedError):
 """A connection out of the demo hub, refused."""
_saved=None
def _local(addr):
 if not isinstance(addr,tuple) or not addr: return True   # a Unix socket path
 host=str(addr[0]).split('%',1)[0]
 if host=='localhost': return True
 try: return ipaddress.ip_address(host).is_loopback
 except ValueError: return False   # a name: only loopback addresses are allowed, so a name never is
def block_outbound():
 """Refuse every IPv4/IPv6 connect to an address that is not loopback, for the whole process. Docker's DNS (127.0.0.11) is loopback."""
 global _saved
 if _saved: return
 _saved=(socket.socket.connect,socket.socket.connect_ex)
 connect,connect_ex=_saved
 def guarded(self,addr):
  if self.family in (socket.AF_INET,socket.AF_INET6) and not _local(addr): raise OutboundBlocked(f'{REFUSED}: the demo hub makes no connections out')
  return connect(self,addr)
 def guarded_ex(self,addr):
  if self.family in (socket.AF_INET,socket.AF_INET6) and not _local(addr): return 111   # ECONNREFUSED
  return connect_ex(self,addr)
 socket.socket.connect=guarded; socket.socket.connect_ex=guarded_ex
def allow_outbound():
 """Undo block_outbound (the tests)."""
 global _saved
 if _saved: socket.socket.connect,socket.socket.connect_ex=_saved; _saved=None
def outbound_blocked(): return _saved is not None

# ---- what a visitor may do -----------------------------------------------------------------------------------------------------------------
# Reads the portal needs to show the hub. None returns a key, a secret, a person, an address or an alert destination.
VISITOR_READS=frozenset('''
demo_info hub_status portal_whoami portal_status portal_look hub_identity release_notes setup_guide setup_guide_offered list_projects get_project
read_file file_versions file_history file_lines file_mentions zip_pick file_sizes changes_since diff_revisions review_diff review_guide review_file project_stats project_activity_summary project_history
project_state project_rule project_members related_projects search_files search_context search_everything search_similar brief_me memory_search
memory_find memory_stale memory_catalog memory_history memory_settings bring_in_files bring_in_check suggestions skill_catalog skill_get skill_read_file skill_search skill_tags_list skill_usage
locks_list scratchpad_read check_interference clashes_mine proposals_mine teamwork_settings start_page impact_map impact_check
impact_settings board_list board_stamp board_pickup_timings board_task_get board_completed board_agents board_settings board_insights board_lessons board_live_get
widgets_get deploy_status deploy_pipelines board_needs_preview board_acceptance_get board_preview_get board_previews board_eval_set_get board_eval_sets board_eval_compare release_rules_get release_status install_check_plan install_rehearsal_get install_rehearsals maint_tests_inventory maint_tests_preview maint_tests_get maint_tests_runs upcoming_runs week_runs setting_effective maint_fix_get maint_fix_view run_live_get run_live_list cost_ledger cost_ledger_attempt task_templates_list cloud_agents_get hub_health again_list again_get project_ready project_copy_of board_figures decision_inbox decision_page control_get control_dry_run bisect_estimate bisect_get bisect_list contracts_check ext_runs_list model_pool_view continuity_status drift_get incidents_list release_sets fixture_instances repro_list merge_queue_view support_bundles route_shadow_list setup_package_imports queue_view queue_explain queue_settings decisions_list decision_packet graph_view graph_trace graph_compare deploys_held devices_list computers_list homes_list client_latest client_files git_link_status
usage_list usage_days usage_settings secret_check_settings secret_check_project_get planted_list project_deps_get project_tools_get deps_get
removal_guard_get updates_status plugins_list compliance_reports_list tasks_list handoffs_list deploy_log agent_status_list agent_results_list
approvals_inbox environment_defaults clashes_list change_review_get live_checks_get readme_refresh_get usage_cost plan_worth cost_view thinking_get usage_alerts routing_get
task_inbox_list skill_subscriptions removal_guard_list work_log_task work_log_search work_log_export work_log_daily look_limit_get look_waiting days_counts days_look plan_room_get work_log_performance project_context_tidy board_lesson_groups board_preflight project_health board_capacity_view board_replay_plan board_replays recipe_flow_get recipe_flow_preview recipe_flow_runs impact_items impact_trace impact_portfolio hub_assistant_ask project_templates project_template_export project_template_preview project_template_history
'''.split())
# Changes to sample work. Every one of them is undone by the nightly reset; none reaches outside the hub.
VISITOR_WRITES=frozenset('''
create_project checkpoint patch_files restore_revision memory_save scratchpad_post lock_files unlock_files project_notes_merge
start_page_write impact_use_set impact_use_remove impact_flag_set propose_change proposal_withdraw clash_withdraw board_task_add
board_task_set memory_review
'''.split())   # not widgets: a links widget would put any visitor's web address on everyone's front page
VISITOR_OPS=VISITOR_READS|VISITOR_WRITES
VISITOR_BODY=1<<20   # the largest request a visitor may send: 1 MiB
def _int_env(name,default):
 try: return max(0,int(os.environ.get(name,default)))
 except ValueError: return default
def limits():
 """Writes per address per hour, write bytes per day for the whole hub, and how many projects the demo may hold."""
 return dict(writes_per_hour=_int_env('AI_DEMO_WRITES_PER_HOUR',120),bytes_per_day=_int_env('AI_DEMO_BYTES_PER_DAY',20<<20),
             projects=_int_env('AI_DEMO_MAX_PROJECTS',25))
_lock=threading.Lock()
_writes={}            # address -> times of its writes in the last hour
_day=['',0]           # the UTC day and the bytes written that day
def _forget():
 """Clear the write counts (the tests)."""
 with _lock: _writes.clear(); _day[:]=['',0]
def _project_count():
 import store
 with store.connect() as c: return c.execute("SELECT count(*) FROM projects WHERE id NOT LIKE 'builtin-%'").fetchone()[0] or 0
def visitor_refusal(op,size=0,address='',now=None):
 """Why a demo visitor may not make this call now ('' when they may). size: the request's body in bytes."""
 if op not in VISITOR_OPS: return REFUSED
 if op in VISITOR_READS: return ''
 now=time.time() if now is None else now; lim=limits()
 if op=='create_project' and _project_count()>=lim['projects']: return f'{REFUSED}: it already holds {lim["projects"]} projects. It goes back to its starting state every night.'
 day=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime('%Y-%m-%d')
 with _lock:
  if _day[0]!=day: _day[:]=[day,0]
  if _day[1]+size>lim['bytes_per_day']: return 'The demo hub has taken all the changes it takes today. Try again after the nightly reset.'
  seen=[t for t in _writes.get(address,()) if t>now-3600]
  if len(seen)>=lim['writes_per_hour']: return 'Too many changes from your address in the last hour. Try again later.'
  seen.append(now); _writes[address]=seen; _day[1]+=size
  if len(_writes)>5000: _writes.clear()   # many addresses: start counting again rather than grow without end
 return ''
def visitor_whoami():
 """portal_whoami for a demo visitor: a narrower role whose ops list lets the portal hide what the demo does not offer."""
 import store
 w=store.portal_whoami()
 w.update(hub_account=False,name='Demo visitor',role='demo',label='Demo visitor',break_glass=False,banner=None,ops=sorted(VISITOR_OPS),hub_account_only=[],demo=True,
          notice=NOTICE,next_reset=int(next_reset()))
 return w
def demo_info():
 """Whether this hub is the try-it demo, and if so when it next goes back to its starting state. Anyone may call it."""
 if not on(): return dict(demo=False)
 nxt=next_reset()
 return dict(demo=True,next_reset=int(nxt),next_reset_utc=datetime.datetime.fromtimestamp(nxt,datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),notice=NOTICE,
             limits=limits())

# ---- the sample data -----------------------------------------------------------------------------------------------------------------------
def _b64(text): return base64.b64encode(text.encode()).decode()
WEATHER_V1={
 'README.md':'# Weather dashboard\n\nA small page that shows today\'s weather for a few cities from a local sample file.\n\nOpen `index.html` in a browser.\n',
 'index.html':'<!doctype html>\n<meta charset="utf-8">\n<title>Weather</title>\n<link rel="stylesheet" href="style.css">\n<h1>Weather</h1>\n<ul id="cities"></ul>\n<script src="app.js"></script>\n',
 'app.js':"const SAMPLE=[{city:'Madison',temp:-3,sky:'snow'},{city:'Chicago',temp:1,sky:'cloudy'},{city:'Milwaukee',temp:-1,sky:'wind'}];\n"
          "const list=document.getElementById('cities');\nfor(const c of SAMPLE){const li=document.createElement('li');li.textContent=`${c.city}: ${c.temp} °C, ${c.sky}`;list.append(li)}\n",
 'style.css':'body{font-family:system-ui,sans-serif;margin:2rem;max-width:40rem}\nli{padding:.25rem 0}\n',
}
WEATHER_V2={'style.css':'body{font-family:system-ui,sans-serif;margin:2rem;max-width:40rem;background:#f6f8fb}\nli{padding:.4rem .6rem;border-radius:.4rem;background:#fff;margin:.3rem 0}\n'}
WEATHER_V3={'AI_CONTEXT.md':'# Weather dashboard\n\nStart here. A static page: index.html, app.js (sample data at the top), style.css.\n\n## Rules\n- No build step; plain files only.\n- Temperatures are Celsius.\n',
            'app.js':WEATHER_V1['app.js'].replace("{city:'Milwaukee',temp:-1,sky:'wind'}","{city:'Milwaukee',temp:-1,sky:'wind'},{city:'Green Bay',temp:-6,sky:'clear'}")}
INVOICE_V1={
 'README.md':'# Invoice CLI\n\nTurns a CSV of hours into an invoice total.\n\n    python invoice.py hours.csv --rate 85\n',
 'invoice.py':'"""Add up hours from a CSV (date,hours,note) and print an invoice total."""\nimport argparse, csv\n\n'
              'def total(rows, rate):\n    hours = sum(float(r["hours"]) for r in rows)\n    return hours, round(hours * rate, 2)\n\n'
              'def main():\n    p = argparse.ArgumentParser()\n    p.add_argument("file")\n    p.add_argument("--rate", type=float, default=75)\n    a = p.parse_args()\n'
              '    with open(a.file, newline="") as f:\n        hours, amount = total(list(csv.DictReader(f)), a.rate)\n    print(f"{hours:g} hours, total {amount:.2f}")\n\n'
              'if __name__ == "__main__":\n    main()\n',
 'hours.csv':'date,hours,note\n2026-12-01,3.5,setup\n2026-12-02,6,reports\n2026-12-03,2.25,review\n',
}
INVOICE_V2={'test_invoice.py':'import unittest\nfrom invoice import total\n\nclass TotalTests(unittest.TestCase):\n    def test_adds_hours(self):\n'
                              '        self.assertEqual(total([{"hours": "1.5"}, {"hours": "2"}], 10), (3.5, 35.0))\n\nif __name__ == "__main__":\n    unittest.main()\n'}
HANDBOOK_V1={
 'README.md':'# Team handbook\n\nHow the (made-up) team works. Each page is one topic.\n',
 'onboarding.md':'# Your first week\n\n1. Get a hub key for your computer from the portal.\n2. Read each project\'s AI_CONTEXT.md before you change it.\n3. Post what you are about to change on the scratchpad.\n',
 'reviews.md':'# Reviews\n\nEvery change gets one review. Small fixes can be reviewed after they go live.\n',
}
HANDBOOK_V2={'releases.md':'# Releases\n\nWe release on Tuesdays. Release notes say what changed for the people who use it, not how it was built.\n'}
SKILL_MD=('---\nname: write-release-notes\ndescription: Write release notes for people who use the product: what changed for them, in plain words, newest first.\n---\n\n'
          '# Write release notes\n\n1. List what changed since the last release (the hub\'s changes_since helps).\n2. Keep only what a user would notice.\n'
          '3. One line each, starting with what they can now do.\n4. Put fixes after new features.\n')
def _seed(store):
 out={}
 def project(name,description,revisions):
  p=store.create_project(name,description)['id']; rev=0
  for summary,files,next_steps in revisions:
   rev=store.checkpoint(p,rev,summary,next_steps=next_steps,device='Demo',files={k:_b64(v) for k,v in files.items()},auth='web')['revision']
  return p
 weather=out['weather']=project('Weather dashboard (sample)','A small static web page: try editing app.js or style.css.',[
  ('First version: a list of cities',WEATHER_V1,'Make the list easier to read'),
  ('Cards for each city',WEATHER_V2,'Add Green Bay'),
  ('Add Green Bay and a start page',WEATHER_V3,'Show the sky as an icon')])
 invoice=out['invoice']=project('Invoice CLI (sample)','A Python command line tool with a test.',[
  ('Invoice total from a CSV of hours',INVOICE_V1,'Add a test'),
  ('Add a test for the total',INVOICE_V2,'Round to the nearest quarter hour')])
 handbook=out['handbook']=project('Team handbook (sample)','Plain Markdown pages: how a made-up team works.',[
  ('Onboarding and reviews',HANDBOOK_V1,'Write the releases page'),
  ('Releases page',HANDBOOK_V2,'')])
 store.memory_save(weather,'Units','Temperatures are shown in Celsius. Keep the sample data at the top of app.js.',author='web')
 store.memory_save(invoice,'How to test','Run python -m unittest in the project folder.',author='web')
 store.memory_save('','Writing style','Write for the person using it: short sentences, plain words, the outcome first.',hub_wide=True,author='web')
 try: store.skill_publish('write-release-notes',{'SKILL.md':SKILL_MD},'First version',author='web')
 except Exception as e: out['skill_error']=str(e)
 for title,detail,pid in (('Show the sky as an icon','Replace the sky word with an icon in each card.',weather),
                          ('Round hours to the nearest quarter','invoice.py: round each row before adding.',invoice),
                          ('Write a page on time off','A new handbook page: how to ask for time off.',handbook)):
  try: store.board_task_add(title,detail,project_id=pid,kind='task')
  except Exception as e: out.setdefault('board_errors',[]).append(str(e))
 try: store.scratchpad_post(weather,'note','Anyone can try this: edit a file in the portal and see the new revision.',auth='web')
 except Exception as e: out['scratchpad_error']=str(e)
 try: store.impact_use_set(handbook,invoice,what='The invoice steps in the handbook',paths=['README.md'],auth='web')
 except Exception as e: out['impact_error']=str(e)
 store.hub_identity_set(name=NAME)
 return out
def seed_if_needed(data=None):
 """After the database is open: fill a fresh demo with sample data, once per reset. Returns what was made, or None when nothing was to do."""
 if not on(): return None
 data=Path(data or DATA); m=_marker(data)
 if m is None or m.get('seeded'): return None
 import store
 out=_seed(store)
 m['seeded']=True; m['seeded_at']=time.time(); _write_marker(data,m)
 print(f'Demo hub: sample data added ({len([k for k in out if k in ("weather","invoice","handbook")])} projects)',flush=True)
 return out

def main(argv=None):
 ap=argparse.ArgumentParser(prog='python -m hubstore.demo',description='The try-it demo hub (docs/demo-hub.md).')
 sub=ap.add_subparsers(dest='cmd',required=True)
 sub.add_parser('reset',help='reset the demo at its next start (then restart the hub)')
 sub.add_parser('status',help='show the demo marker and the next reset time')
 a=ap.parse_args(argv)
 if a.cmd=='reset': reset_now(); print('The demo resets at its next start: restart the hub now.'); return 0
 m=_marker(DATA)
 print(json.dumps(dict(folder=str(DATA),demo=bool(m),marker=m,next_reset_utc=datetime.datetime.fromtimestamp(next_reset(),datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')),indent=1))
 return 0
if __name__=='__main__': sys.exit(main())
