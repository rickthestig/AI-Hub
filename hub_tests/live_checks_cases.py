"""Checks before a save goes live (hub 1.95.0, hubstore/live_checks.py, docs/live-checks.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
__all__=["LiveChecksTests","LiveChecksTeamTests"]

import contextlib, io
import store
from hubstore import admins, approvals, live_checks, tasks as hub_tasks
from hubstore.save_hooks import Refused
from hubweb import operations
from hub_tests.teamwork_users_cases import single

def rev(p): return store.get_project(p,history=False)['revision']
def held(p,d):
 with store.connect() as c: return c.execute("SELECT id,status,revision FROM tasks WHERE project=? AND target=? AND kind='sync' ORDER BY created DESC",(p,d)).fetchone()
def deploy_once(d):
 """The home computer takes its waiting work and reports it done (Pulled revision ...)."""
 for t in store.tasks_claim(d):
  if t['kind']=='sync': store.tasks_report(d,t['id'],'done',f"Pulled revision 0 -> {t['revision']}")
class LiveChecksTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Checks '+self.t)['id']
  self.d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,self.d)
  save(self.p,{'app.py':'print(1)\n','conf.json':'{"a": 1}\n','README.md':'hello\n'})
  deploy_once(self.d)
  self.sent=[]
  p=unittest.mock.patch.object(live_checks,'notify_event',side_effect=lambda *a,**k:self.sent.append((a,k))); p.start(); self.addCleanup(p.stop)
  self.addCleanup(self.clear)
 def clear(self):
  with store.connect() as c: c.execute("DELETE FROM live_checks WHERE project IN (?,'')",(self.p,))
  store.live_checks_tick()
 def checks(self,*checks,**extra): return store.live_checks_set(self.p,dict(checks=list(checks),**extra))
 def test_off_by_default_nothing_changes(self):
  g=store.live_checks_get(self.p)
  self.assertEqual((g['on'],g['settings']['checks'],g['latest_state']),(False,[],'none'))
  save(self.p,{'app.py':'print(2\n'})
  self.assertEqual(held(self.p,self.d)['status'],'pending')   # no hold: the deploy goes as before
  s=store.deploy_status(self.p); self.assertNotIn('live_checks',s); self.assertEqual(s['state'],'waiting')
 def test_passing_checks_let_the_deploy_go_on_its_own(self):
  self.checks({'name':'Parses','kind':'syntax'},{'name':'Readme','kind':'files_present','patterns':['README.md']},{'name':'No TODO','kind':'text_absent','text':'todo','patterns':['*.py']})
  save(self.p,{'app.py':'print(3)\n'})
  self.assertEqual(held(self.p,self.d)['status'],'held')
  s=store.deploy_status(self.p)
  self.assertEqual(s['state'],'approval'); self.assertIn('checks before going live',s['message'])
  self.assertTrue(s['homes'][0]['live_checks']['ci_only'])
  store.live_checks_tick()
  self.assertEqual(held(self.p,self.d)['status'],'pending')
  s=store.deploy_status(self.p)
  self.assertEqual((s['state'],s['live_checks']['state']),('waiting','passed'))
  self.assertEqual([(i['name'],i['state']) for i in s['live_checks']['checks']],[('Parses','passed'),('Readme','passed'),('No TODO','passed')])
  deploy_once(self.d); self.assertEqual(store.deploy_status(self.p)['state'],'live')
  self.assertEqual(self.sent,[])
 def test_a_failing_check_holds_alerts_once_and_can_be_sent_anyway(self):
  self.checks({'name':'Parses','kind':'syntax'})
  save(self.p,{'app.py':'print(4\n'}); store.live_checks_tick(); store.live_checks_tick()
  h=held(self.p,self.d); self.assertEqual(h['status'],'held')
  s=store.deploy_status(self.p)
  self.assertEqual(s['live_checks']['state'],'failed'); self.assertIn('app.py line 1',s['live_checks']['checks'][0]['detail'])
  self.assertEqual(len(self.sent),1)   # once per revision
  (event,title,body),kw=self.sent[0]
  self.assertEqual((event,kw['also']),('deploys',('alerts',))); self.assertIn(f'revision {rev(self.p)}',title); self.assertIn('send it anyway',body)
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']=='deploy:'+h['id'])
  self.assertEqual(item['live_checks']['state'],'failed'); self.assertIn('failed: Parses',item['live_checks']['note'])
  probs=store.audit_trail_problems(1,self.p); self.assertIn('live_checks_failed',json.dumps(probs))
  store.approval_approve('deploy:'+h['id'],h['revision'])   # send anyway
  self.assertEqual(held(self.p,self.d)['status'],'pending')
  store.live_checks_tick()
  with store.connect() as c: self.assertFalse(c.execute('SELECT 1 FROM live_check_holds WHERE task=?',(h['id'],)).fetchone())
  deploy_once(self.d)
  save(self.p,{'app.py':'print(4)\n'}); store.live_checks_tick()   # fixed: the next save passes and goes on its own
  self.assertEqual(held(self.p,self.d)['status'],'pending'); self.assertEqual(len(self.sent),1)
 def test_refuse_turns_away_a_key_but_never_the_portal(self):
  k=store.tokens_create('agent-'+self.t)['id']
  self.checks({'name':'No secrets','kind':'no_secrets','on_fail':'refuse'},{'name':'Parses','kind':'syntax','formats':['json']})
  r=rev(self.p); secret='aws_key = "AKIA'+'Q3EGRIX7WPLDT4NV"\n'
  with self.assertRaisesRegex(Refused,'Checks before going live: nothing saved. No secrets failed: 1 file holds what looks like a key') as e:
   store.patch_files(self.p,r,'x',[{'path':'cfg.ini','content':secret}],auth=k)
  self.assertEqual(e.exception.details['live_checks'][0]['name'],'No secrets'); self.assertNotIn('Q3EGRIX7',str(e.exception)+json.dumps(e.exception.details))
  self.assertEqual(rev(self.p),r)
  store.patch_files(self.p,r,'x',[{'path':'b.json','content':'{bad'}],auth=k)   # a check set to hold lets the save in
  store.checkpoint(self.p,r+1,'portal',files={'cfg.ini':enc(secret)},auth='web')   # the portal is never refused: its deploy waits
  store.live_checks_tick()
  self.assertEqual(held(self.p,self.d)['status'],'held'); self.assertEqual(store.deploy_status(self.p)['live_checks']['state'],'failed')
  with self.assertRaisesRegex(ValueError,'cannot refuse a save'): self.checks({'name':'Tests','kind':'computer','check':'tests','on_fail':'refuse'})
 def test_each_hub_side_kind(self):
  save(self.p,{'big.bin':b'\x00'*3000,'notes.md':'License: AGPL\n','debug.log':'x=1\n'})
  m=store.get_project(self.p,history=False)['manifest']
  def run(**ch):
   with store.connect() as c: return live_checks._run_hub(c,self.p,dict(ch,id='x'),m)
  self.assertEqual(run(kind='files_absent',patterns=['*.log','*.tmp'])[0],'failed')
  self.assertIn('debug.log',run(kind='files_absent',patterns=['debug.log'])[1])
  self.assertEqual(run(kind='files_present',patterns=['notes.md','docs/*.md'])[1],'No file matches docs/*.md')
  self.assertEqual(run(kind='size_limit',max_file_kb=2)[0],'failed'); self.assertEqual(run(kind='size_limit',max_file_kb=4,max_files=10)[0],'passed')
  self.assertEqual(run(kind='size_limit',max_files=2)[1].split(' (')[0],f'{len(m)} files')
  self.assertEqual(run(kind='text_present',text='agpl',case=False,patterns=['*.md']),('passed','Found in notes.md'))
  self.assertEqual(run(kind='text_present',text='agpl',case=True,patterns=['*.md'])[0],'failed')
  self.assertEqual(run(kind='syntax',formats=['json','python','toml']),('passed','2 files read'))
  self.assertEqual(run(kind='no_secrets')[0],'passed')
  self.assertEqual(run(kind='deps_clean',severity='high')[0],'passed')
  with store.connect() as c:
   c.execute("INSERT INTO dep_entries(id,project,ecosystem,name,version,source,vulns,added,updated) VALUES(?,?,?,?,?,?,?,?,?)",
             ('e-'+self.t,self.p,'PyPI','oldlib','1.0','hand',json.dumps([{'id':'GHSA-1','severity':'critical'},{'id':'GHSA-2','severity':'low'}]),time.time(),time.time()))
  self.assertEqual(run(kind='deps_clean',severity='high')[0],'failed'); self.assertIn('oldlib 1.0: GHSA-1',run(kind='deps_clean',severity='low')[1])
  with store.connect() as c: c.execute("UPDATE dep_entries SET muted=? WHERE id=?",(json.dumps(['GHSA-1']),'e-'+self.t))
  self.assertEqual(run(kind='deps_clean',severity='high')[0],'passed')   # a muted issue does not count
 def test_settings_are_checked(self):
  for bad,why in (({'checks':[{'kind':'nope'}]},'kind must be'),({'checks':[{'kind':'files_present'}]},'at least one file pattern'),
                  ({'checks':[{'kind':'size_limit'}]},'max_file_kb'),({'checks':[{'kind':'syntax','formats':['xml']}]},'formats'),
                  ({'checks':[{'kind':'computer','check':'bad name!'}]},'check is the name'),({'checks':[{'kind':'computer','check':'t','computer':'nobody'}]},'no such computer'),
                  ({'checks':[{'kind':'syntax','extra':1}]},'unknown field'),({'send_anyway':'owner'},'more than one person'),({'nope':1},'unknown setting')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.live_checks_set(self.p,bad)
  g=self.checks({'name':'Parses','kind':'syntax'})
  cid=g['settings']['checks'][0]['id']
  g=self.checks({'id':cid,'name':'Parses again','kind':'syntax','on':False})   # its id is kept
  self.assertEqual((g['settings']['checks'][0]['id'],g['on']),(cid,False))   # turned off: nothing holds
  save(self.p,{'app.py':'x(\n'}); self.assertEqual(held(self.p,self.d)['status'],'pending')
 def test_a_computer_runs_its_own_check_on_the_revision(self):
  pc=store.tokens_create('tester-'+self.t)['id']
  self.checks({'name':'Unit tests','kind':'computer','computer':pc,'check':'tests','timeout':5})
  save(self.p,{'app.py':'print(5)\n'}); store.live_checks_tick()
  task=next(t for t in store.tasks_claim(pc) if t['kind']=='check')
  self.assertEqual((task['name'],task['revision']),('tests',rev(self.p)))
  self.assertEqual(store.deploy_status(self.p)['live_checks']['checks'][0]['state'],'running')
  root=client.Path(tempfile.mkdtemp()); seen={}
  conf={'projects':{self.p:{'dir':str(root),'checks':{'tests':[[sys.executable,'-c','import pathlib,sys;print(sorted(p.name for p in pathlib.Path(".").iterdir()));sys.exit(0)']]}}}}
  real=client.api,client.fetch_file
  client.api=lambda op,**kw:getattr(store,op)(**{k:v for k,v in kw.items() if not k.startswith('_')})
  def fetch(project,name,h,revision,dest,caps,part=None,basis=None): seen[name]=dest.parent; dest.write_bytes(base64.b64decode(store.read_file(project,name,revision)['content_base64']))
  client.fetch_file=fetch
  try: status,out=client.handle_task(task,conf)
  finally: client.api,client.fetch_file=real
  self.assertEqual(status,'done'); self.assertIn("['README.md', 'app.py', 'conf.json']",out); self.assertIn(f'Checked revision {rev(self.p)}',out)
  self.assertFalse(any(d.exists() for d in seen.values()))   # the temporary copy is gone
  self.assertEqual(list(root.iterdir()),[])   # and the project's own folder was never touched
  store.tasks_report(pc,task['id'],status,out); store.live_checks_tick()
  s=store.deploy_status(self.p); self.assertEqual(s['live_checks']['state'],'passed'); self.assertEqual(held(self.p,self.d)['status'],'pending')
  self.assertEqual(client.handle_task(dict(task,name='lint'),conf)[0],'skipped')   # a name this computer never defined
  # a computer that fails or does not answer
  save(self.p,{'app.py':'print(6)\n'}); store.live_checks_tick()
  task=next(t for t in store.tasks_claim(pc) if t['kind']=='check')
  store.tasks_report(pc,task['id'],'failed','$ pytest\n2 failed\nexit status 1'); store.live_checks_tick()
  c=store.deploy_status(self.p)['live_checks']['checks'][0]
  self.assertEqual(c['state'],'failed'); self.assertIn('2 failed | exit status 1',c['detail']); self.assertEqual(len(self.sent),1)
  self.assertNotIn('task_failed',json.dumps(store.audit_trail_problems(1,self.p)))   # the checks' own alert, not a failed deploy
  save(self.p,{'app.py':'print(7)\n'}); store.live_checks_tick()
  store.live_checks_tick(time.time()+6*60)
  c=store.deploy_status(self.p)['live_checks']['checks'][0]
  self.assertEqual(c['state'],'failed'); self.assertIn('no answer from tester-'+self.t+' in 5 minutes',c['detail'])
  with store.connect() as db: self.assertEqual(db.execute("SELECT status FROM tasks WHERE target=? AND kind='check' ORDER BY created DESC",(pc,)).fetchone()[0],'skipped')
  r=store.live_checks_run_now(self.p); self.assertEqual(r['state'],'running')   # run again: the computer gets the check once more
  self.assertTrue([t for t in store.tasks_claim(pc) if t['kind']=='check'])
 def test_home_is_the_default_computer_and_a_newer_save_replaces_a_waiting_check(self):
  self.checks({'name':'Tests','kind':'computer','check':'tests'})
  save(self.p,{'app.py':'a=1\n'}); store.live_checks_tick(); first=rev(self.p)
  save(self.p,{'app.py':'a=2\n'}); store.live_checks_tick()
  with store.connect() as c: rows=c.execute("SELECT id,revision FROM tasks WHERE target=? AND kind='check' AND status='pending'",(self.d,)).fetchall()
  self.assertEqual([r['revision'] for r in rows],[first+1])   # one waiting check, for the newest revision
  self.assertEqual(store.deploy_status(self.p,first)['live_checks']['state'],'replaced')
 def test_two_gates_on_one_deploy_each_release_only_their_own(self):
  self.checks({'name':'Parses','kind':'syntax'})
  save(self.p,{'app.py':'print(8)\n'}); h=held(self.p,self.d)
  with store.connect() as c: c.execute('INSERT INTO git_ci_holds(task,project,owner,since) VALUES(?,?,0,?)',(h['id'],self.p,time.time()))   # the Git link's CI gate holds it too
  store.live_checks_tick()
  self.assertEqual(held(self.p,self.d)['status'],'held')   # the checks passed, the Git checks have not
  with store.connect() as c: store._gl_release(c,h['id'])
  self.assertEqual(held(self.p,self.d)['status'],'pending')
 def test_hub_wide_checks_apply_everywhere_and_projects_cannot_remove_them(self):
  g=store.live_checks_hub_set({'checks':[{'name':'No logs','kind':'files_absent','patterns':['*.log']}]})
  self.assertEqual(g['settings']['checks'][0]['id'][:2],'h-')
  got=store.live_checks_get(self.p); self.assertTrue(got['on']); self.assertEqual(got['hub_checks'][0]['name'],'No logs')
  save(self.p,{'server.log':'-----'}); store.live_checks_tick()
  self.assertEqual(store.deploy_status(self.p)['live_checks']['checks'][0]['scope'],'hub')
  self.assertEqual(held(self.p,self.d)['status'],'held')
  store.live_checks_hub_set({'checks':[]})
  store.live_checks_tick(); self.assertEqual(held(self.p,self.d)['status'],'pending')   # no checks left: what waited only for them goes
 def test_a_push_offer_waits_for_the_checks(self):
  q=store.create_project('No home '+self.t)['id']; save(q,{'a.json':'{}'})
  with store.connect() as c: self.assertIsNotNone(store._gl_passed(c,q,1))
  store.live_checks_set(q,{'checks':[{'name':'Parses','kind':'syntax'}]})
  save(q,{'a.json':'{'}); store.live_checks_tick()
  with store.connect() as c: self.assertIsNone(store._gl_passed(c,q,2))
  save(q,{'a.json':'{}'}); store.live_checks_tick()
  with store.connect() as c: self.assertIsNotNone(store._gl_passed(c,q,3))
  with store.connect() as c: c.execute("DELETE FROM live_checks WHERE project=?",(q,))
 def test_roles_and_operations(self):
  for op in ('live_checks_get','live_checks_set','live_checks_hub_get','live_checks_hub_set','live_checks_run_now'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS)
  self.assertIn('live_checks_get',admins.ROLE_OPS['auditor']); self.assertNotIn('live_checks_set',admins.ROLE_OPS['auditor'])
  self.assertIn('live_checks_set',admins.ROLE_OPS['security']); self.assertIn('live_checks_hub_set',admins.ROLE_OPS['security'])
  self.assertIn('check',client.Path(ROOT/'client'/'aihubclient'/'receiver.py').read_text())
  self.assertNotIn('check',store.TASK_KINDS)   # task_create never queues one: only the hub does, with the name the owner picked
 def test_a_computer_sets_up_its_checks_locally(self):
  root=client.Path(tempfile.mkdtemp()); (root/'.aihub').mkdir(); (root/'.aihub'/'state.json').write_text(json.dumps({'project':self.p,'revision':0}))
  conf=client.Path(tempfile.mkdtemp())/'agent.json'; old=client.AGENT_CONFIG; client.AGENT_CONFIG=conf; self.addCleanup(setattr,client,'AGENT_CONFIG',old)
  with unittest.mock.patch.object(client,'api',lambda *a,**k:{}), contextlib.redirect_stdout(io.StringIO()):
   client.checks_set(root,'add','tests',['python3 -m pytest -q','python3 lint.py'])
   got=json.loads(conf.read_text())['projects'][self.p]
   self.assertEqual(got['checks'],{'tests':[['python3','-m','pytest','-q'],['python3','lint.py']]}); self.assertEqual(got['dir'],str(root))
   self.assertNotIn('home',json.dumps(got))   # it does not make this computer the project's home
   with self.assertRaisesRegex(RuntimeError,'Name the check'): client.checks_set(root,'add','bad name',['x'])
   client.checks_set(root,'remove','tests'); self.assertNotIn('checks',json.loads(conf.read_text())['projects'][self.p])
 def test_the_portal_panels(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertIn('id="live-checks-panel" hidden',html); self.assertLess(html.index('id="deps-panel"'),html.index('id="live-checks-panel"'))
  self.assertLess(html.index('static/js/deps.js'),html.index('static/js/live-checks.js')); self.assertLess(html.index('static/js/live-checks.js'),html.index('static/js/handoffs.js'))
  js=(ROOT/'static'/'js'/'live-checks.js').read_text(encoding='utf-8')
  self.assertNotIn('innerHTML',js)
  for op in ('live_checks_get','live_checks_set','live_checks_hub_get','live_checks_hub_set','live_checks_run_now'): self.assertIn(f"'{op}'",js)
  self.assertIn('renderLiveChecks()',(ROOT/'static'/'js'/'handoffs.js').read_text(encoding='utf-8'))
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  self.assertIn("['live-checks-hub-panel','projects']",page); self.assertIn('liveChecksHubLoad()',page)
  self.assertIn('item.live_checks',(ROOT/'static'/'js'/'approvals.js').read_text(encoding='utf-8'))
class LiveChecksTeamTests(unittest.TestCase):
 def setUp(self):
  t=tag(); store.hub_mode_set('multi'); self.addCleanup(single)
  self.p=store.create_project('Team checks '+t)['id']; save(self.p,{'a.json':'{}'})
  d=store.tokens_create('home-'+t)['id']; store.home_set(self.p,d); deploy_once(d)
  self.mia=store.person_add('Mia '+t,'maintainer'); self.m=store.tokens_create('mia '+t,self.mia['id'])['id']
  store.project_member_set(self.p,self.mia['id'],'maintainer'); store.teamwork_settings_set({'approvals_by':'maintainers'})
  self.addCleanup(lambda:store.live_checks_set(self.p,{'checks':[],'send_anyway':'approvers'}))
  store.live_checks_set(self.p,{'checks':[{'name':'Parses','kind':'syntax'}]})
  with unittest.mock.patch.object(live_checks,'notify_event'):
   save(self.p,{'a.json':'{'}); store.live_checks_tick()
 def mine(self): return [i for i in store.approvals_mine(self.m)['waiting'] if i['project']==self.p]
 def test_send_anyway_owner_keeps_it_off_a_maintainers_list(self):
  self.assertEqual(len(self.mine()),1)   # approvers: a maintainer who decides may send it anyway
  store.live_checks_set(self.p,{'send_anyway':'owner'})
  self.assertEqual(self.mine(),[])
  self.assertTrue([i for i in store.approvals_inbox()['waiting'] if i['project']==self.p])   # the owner still sees it
