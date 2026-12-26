"""Hub 1.262.0: alerts that are true and open the thing they are about (hubstore/places.py, computer_use.py, alert_faults.py, docs/phone-alerts.md): one alert for one
fault, a computer that sleeps is no fault, a failure put right is over, and the days of tasks for people where a day shows."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import datetime, inspect, json, re, shutil, subprocess, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import again, alert_faults as af, alerts as al, calendar_feed as cf, chat_actions as ca, computer_use as cu, hub_health as hh, key_hygiene, live_checks as lc, notify as nt, notify_events as ne, notify_send as ns, people_tasks as pt, places, week, weekly_digest as wd
from hubweb import operations, sso_ops, true_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['PlaceTests','ComputerUseTests','OneFaultTests','StillFailsTests','PeopleDayTests','TruePeopleTests','TruePageTests','SecondLookTests','SharedComputerTests']
ROOT=Path(__file__).resolve().parents[1]
H=3600; D=86400
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 with store.connect() as c:
  for t in ('computer_use','alert_faults','people_tasks','people_told','people_waits'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key LIKE 'alert:home-%' OR key='alert:tasks-failed'"); c.execute("DELETE FROM tasks WHERE status IN ('failed','pending')")
 cu._CU_CLOCK[:]=[None,0.0]; hh.hh_forget()

class _True(unittest.TestCase):
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.p=store.create_project('Jobsite '+self.t,'x')['id']; self.addCleanup(lambda: store.project_delete(self.p,confirm=self.p)); self.keys=[]
  others=sql('SELECT * FROM homes'); run('DELETE FROM homes')   # the homes of other tests are silent too
  self.addCleanup(lambda: [run('INSERT OR IGNORE INTO homes VALUES(?,?)',r['project'],r['device']) for r in others])
  for name,v in (('SILENT_MINUTES',15),('STARTED',time.time()-9*D)):
   was=getattr(store,name); setattr(store,name,v); self.addCleanup(setattr,store,name,was)
 def pc(self,name,off=0,home=True):
  k=store.tokens_create(f'{name}-{self.t}')['id']; self.addCleanup(lambda: store.tokens_revoke(k)); fp=(k*8)[:64]
  run('UPDATE tokens SET fingerprint=?,enrolled=1,info=?,last_seen=? WHERE id=?',fp,json.dumps(dict(hostname=name,client='aihub-1.97.0')),time.time()-off,k)
  if home: run('INSERT OR IGNORE INTO homes VALUES(?,?)',self.p,k)
  return k,cu._pc(fp)
 def off(self): return {a['id']:a for a in store.alerts() if a['id'].startswith('home-')}
 def tick(self): return [x for x in store.alerts_tick() if 'laptop' in x or 'server' in x or 'device task' in x or 'work sent' in x]

class PlaceTests(unittest.TestCase):
 def test_an_address_is_safe_or_nothing(self):
  self.assertEqual(places.place_task('bt_1'),'#board/task/bt_1'); self.assertEqual(places.place_decision('deploy:ab12'),'#decision/deploy%3Aab12')
  self.assertEqual(places.place_project('a b~c','settings','deps-panel'),'#project/a%20b%7Ec/settings/at/deps-panel'); self.assertEqual(places.place_wrong('home-silent:x'),'#status/wrong/home-silent%3Ax')
  for bad in ('','..','x'*300,None): self.assertEqual(places.place('project',bad),'')
  self.assertEqual(places.place_wrong('x'*300),'#status/wrong')
 def test_every_event_has_a_page_and_every_sender_names_one(self):
  self.assertEqual(set(nt.NT_EVENTS)-set(ns.NT_ROUTES)-{'digest'},set()); self.assertLessEqual(set(ns.NT_PERSON_ROUTES),set(nt.NT_PERSON_EVENTS)|{'removal_asked'})
  me=(ROOT/'static'/'me.html').read_text('utf-8')
  for p in ns.NT_PERSON_ROUTES.values(): self.assertRegex(p,ns.NT_OPEN_RE); self.assertIn(f'id="{p[1:]}"',me)
  # each call that sends an alert says where it opens, but for those whose event's page is all there is to open
  left={'notify_events.py':{'people','admins','mode'},'admin_api.py':set()}; bare=[]
  for f in sorted((ROOT/'hubstore').glob('*.py')):
   s=f.read_text('utf-8')
   for m in re.finditer(r'(?<![\w.])notify_event\(',s):
    if s[max(0,m.start()-4):m.start()].endswith('def '): continue
    depth=0
    for i in range(m.end()-1,len(s)):
     depth+={'(':1,')':-1}.get(s[i],0)
     if not depth: break
    call=s[m.start():i+1]; event=re.match(r"notify_event\('?(\w+)",call)[1]
    if 'open=' not in call and event not in left.get(f.name,()): bare.append((f.name,call[:80]))
  self.assertEqual(bare,[])
 def test_a_chat_alert_links_to_the_thing_and_only_at_the_hubs_own_address(self):
  m=ns._nt_message('board','A board task needs you','x',open='#board/task/bt_1'); was=ns._NT_ORIGIN[0]; self.addCleanup(ns._NT_ORIGIN.__setitem__,0,was)
  ns.notify_origin('https://hub.test/ai'); link='https://hub.test/ai/#board/task/bt_1'
  self.assertIn(f'<{link}|Open it>',ns._nt_hook_body('slack',m)['text']); self.assertIn(f'[Open it](<{link}>)',ns._nt_hook_body('discord',m)['content'])
  self.assertEqual(ns._nt_hook_body('teams',m)['attachments'][0]['content']['actions'],[dict(type='Action.OpenUrl',title='Open it',url=link)])
  self.assertNotIn('Open it',ns._nt_hook_body('slack',ns._nt_message('board','x','y'))['text'])   # no place of its own: no link
  ns.notify_origin(''); self.assertNotIn('Open it',json.dumps([ns._nt_hook_body(k,m) for k in ('slack','discord','teams')]))
  self.assertEqual(ns._nt_open_path(m,'notify_person_targets'),''); self.assertEqual(ns._nt_open_path(dict(m,event='approvals'),'notify_person_targets'),'#me-approvals-panel')
 def test_an_approval_opens_by_the_id_its_alert_names(self):
  single(); t=tag(); p=store.create_project('Decide '+t,'x')['id']; self.addCleanup(lambda: store.project_delete(p,confirm=p)); k=store.tokens_create('Home-'+t)['id']; self.addCleanup(lambda: store.tokens_revoke(k)); sent=[]
  w=store.tokens_create('Writer-'+t)['id']; self.addCleanup(lambda: store.tokens_revoke(w)); store.approval_rule_set('deploys','approve',p); store.home_set(p,k)
  with unittest.mock.patch.object(ne,'notify_wanted',lambda e: True),unittest.mock.patch.object(ne,'notify_event',lambda *a,**kw: sent.append((a,kw))): store.checkpoint(p,0,'one',files={'a.txt':'eA=='},auth=w)
  [(a,kw)]=[x for x in sent if x[0][0]=='approvals']; item=re.fullmatch(r'#decision/deploy%3A([0-9a-f]+)',kw['open'])[1]
  page=store.decision_page('deploy:'+item); self.assertEqual((page['project'],page['state']),(p,'open')); store.approval_decline('deploy:'+item); self.assertEqual(store.decision_page('deploy:'+item)['state'],'declined')
  with self.assertRaisesRegex(ValueError,'No such decision'): store.decision_page('deploy:never')

class ComputerUseTests(_True):
 def test_always_on_is_as_before_and_one_that_comes_and_goes_is_quiet(self):
  k,pc=self.pc('laptop',off=3*H); s,_=self.pc('server')
  self.assertEqual(list(self.off()),['home-silent:'+k]); self.assertIn('for 3 hours',self.off()['home-silent:'+k]['text'])
  r=store.computer_use_set_of(None,pc,'sleeps','me'); self.assertEqual(r['state'],'off for 3 hours, comes and goes'); self.assertEqual(self.off(),{})
  self.assertEqual({c['id']:c['uses'] for c in store.computers_list() if c['id'] in (pc,)},{pc:'sleeps'})
  store.computer_use_set_of(None,k,'on',''); self.assertEqual(list(self.off()),['home-silent:'+k]); self.assertEqual(sql('SELECT * FROM computer_use'),[])   # by a key's id too
  for bad in ('off','',None,1):
   with self.assertRaises(ValueError): store.computer_use_set_of(None,pc,bad,'')
  with self.assertRaisesRegex(ValueError,'not on this hub'): store.computer_use_set_of(None,'pc-nothing','sleeps','')
 def test_it_speaks_when_work_has_waited_an_hour_and_says_what(self):
  k,pc=self.pc('laptop',off=5*H); store.computer_use_set_of(None,pc,'sleeps','')
  with store.connect() as c: store._queue(c,self.p,k,'sync','',3,'web'); store._queue(c,'',k,'update','',None,'web')
  store.prompt_handoff_create('web','secret words '+self.t,k,'codex'); self.assertEqual(self.off(),{})   # it waits since just now
  run('UPDATE tasks SET created=created-? WHERE target=?',2*H,k); run("UPDATE prompt_handoffs SET created=created-? WHERE to_device=?",2*H,k); [(id,a)]=self.off().items()
  self.assertEqual((id,a['level']),('home-waits:'+pc,'warn')); self.assertIn(f'laptop has been off for 5 hours, and work waits for it: a deploy of Jobsite {self.t}, a quick task',a['text']); self.assertNotIn('secret',a['text'])
  [line]=self.tick(); self.assertEqual(line.place,'#status/wrong/home-waits%3A'+pc); self.assertEqual(self.tick(),[])
  run('UPDATE tokens SET last_seen=? WHERE id=?',time.time(),k); self.assertEqual(self.tick(),['Resolved: laptop is back'])   # it woke up: the work is on its way
 def test_only_the_update_waits_and_nobody_is_told(self):
  k,pc=self.pc('laptop',off=9*H); store.computer_use_set_of(None,pc,'sleeps','')
  with store.connect() as c: store._queue(c,'',k,'update','',None,'web')
  run('UPDATE tasks SET created=created-? WHERE target=?',3*H,k); self.assertEqual(self.off(),{})
 def test_after_a_restart_or_the_hubs_own_sleep_nothing_new_and_nothing_is_said_twice(self):
  k,_=self.pc('server',off=2*H); [first]=self.tick(); self.assertIn('server',first); self.assertEqual(self.tick(),[])
  store.STARTED=time.time()-30; o,_=self.pc('laptop',off=H)
  self.assertEqual(list(self.off()),['home-silent:'+k]); self.assertEqual(self.tick(),[])   # what stood still stands, what is new waits for its first word
  store.STARTED=time.time()-9*D; self.assertEqual(len(self.off()),2); run('UPDATE tokens SET last_seen=? WHERE id=?',time.time(),o)
  # the hub's own computer slept two hours: everybody seems silent
  cu.cu_since(time.time()); cu._CU_CLOCK[0]-=2*H; run('UPDATE tokens SET last_seen=? WHERE id=?',time.time()-2*H,o); self.assertEqual(list(self.off()),['home-silent:'+k])
  self.assertAlmostEqual(cu.cu_since(time.time()),time.time(),delta=30); cu._CU_CLOCK[1]-=H; self.assertEqual(len(self.off()),2)   # and an hour later that one is silent for real
 def test_the_button_on_status(self):
  k,pc=self.pc('laptop',off=4*H); id='home-silent:'+k; [p]=[p for p in store.health_view(True)['problems'] if p['id']==id]
  self.assertEqual(p['fix']['label'],'This computer comes and goes'); self.assertIn('Turn on',p['steps']); got=store.health_fix(id)
  self.assertEqual(got['state'],'gone'); self.assertIn('comes and goes',got['text']); self.assertNotIn(id,[p['id'] for p in got['health']['problems']]); self.assertEqual(got['health']['fixed'],[]); self.assertEqual(sql('SELECT pc FROM computer_use'),[dict(pc=pc)]); self.tick()
  self.assertEqual(store.health_fix_op(id),'computer_use_set')
 def test_saying_so_is_not_told_as_being_back(self):
  k,pc=self.pc('laptop',off=4*H); self.assertEqual(len(self.tick()),1); store.computer_use_set_of(None,pc,'sleeps',''); self.assertEqual(self.tick(),[])
 def test_it_outlives_a_new_key_and_goes_with_the_last(self):
  k,pc=self.pc('laptop',off=4*H); store.computer_use_set_of(None,pc,'sleeps',''); n,_=self.pc('laptop two',off=4*H); run('UPDATE tokens SET fingerprint=(SELECT fingerprint FROM tokens WHERE id=?) WHERE id=?',k,n); store.tokens_revoke(k)
  self.assertEqual(self.off(),{}); store.tokens_revoke(n); self.assertEqual(sql('SELECT * FROM computer_use'),[])
  from hubstore import key_moves as km   # one on no computer moves with its key
  self.assertIn(('computer_use','pc'),km.KM_ROWS); self.assertIn(('alert_faults','place'),km.KM_ROWS)

LOG='npm run build\nError: Cannot find module "sharp"\nexit code 1'; OTHER='npm run build\nTypeError: x is not a function\nexit code 1'
class OneFaultTests(_True):
 """Each case: what is reported, in order, and what one person hears of it."""
 def setUp(self):
  super().setUp(); self.sent=[]; self.k,_=self.pc('server'); self.wanted=True; self.rev=0
  hear=lambda *a,**k: (self.sent.append((a,k)),self.wanted)[1]
  for m in (ne,lc,again):
   p=unittest.mock.patch.object(m,'notify_event',hear); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(ne,'notify_wanted',lambda e: self.wanted); p.start(); self.addCleanup(p.stop)
 def report(self,ok,log=LOG,rev=None,key=None,project=None,moved=True):
  self.rev=self.rev+1 if rev is None else rev; key=key or self.k; id=tag()+tag()
  run("INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,claimed) VALUES(?,?,?,'sync','',?,'running',?,'web',?)",id,project or self.p,key,self.rev,time.time(),time.time())
  store.tasks_report(key,id,'done' if ok else 'failed',(f'Pulled revision {self.rev-1} -> {self.rev}\n' if moved else '')+('Live' if ok else log))
 def heard(self): got=[a[1].replace(' '+self.t,'') for a,_ in self.sent]; self.sent.clear(); return got
 def test_the_same_failure_twelve_times(self):
  for _ in range(4): self.report(False)
  self.assertEqual(self.heard(),['Deploy failed: Jobsite'])
  for _ in range(8): self.report(False,LOG.replace('Error','2026-12-23T12:00:0'+str(_)+'Z Error'))
  self.assertEqual(self.heard(),['Still failing, 5 times: Jobsite']); self.report(True); [(a,k)]=self.sent; self.assertIn('after 12 failed tries',a[2]); self.assertEqual(k['open'],'#project/'+self.p); self.assertEqual(self.heard(),['Works again: Jobsite'])
  self.report(True); self.assertEqual(self.heard(),[]); self.report(False); self.assertEqual(self.heard(),['Deploy failed: Jobsite'])   # a new fault after it worked
 def test_twenty_five(self):
  for _ in range(26): self.report(False)
  self.assertEqual(self.heard(),['Deploy failed: Jobsite','Still failing, 5 times: Jobsite','Still failing, 25 times: Jobsite'])
 def test_a_different_failure_is_told_at_once_also_of_the_same_revision(self):
  self.report(False); self.report(False,OTHER,rev=self.rev); self.report(False); self.report(False,OTHER); self.assertEqual(self.heard(),['Deploy failed: Jobsite']*2); self.report(True); self.assertEqual(self.heard(),['Works again: Jobsite'])
 def test_what_says_nothing_to_go_by_is_always_told(self):
  self.report(False,''); self.report(False,''); self.assertEqual(self.heard(),['Deploy failed: Jobsite']*2)
 def test_two_computers_are_two_faults(self):
  o,_=self.pc('laptop'); self.heard(); self.report(False); self.report(False,key=o,rev=self.rev); self.assertEqual(len(self.heard()),2); self.report(True); [(a,_k)]=self.sent; self.assertIn('server',a[2]); self.assertEqual(self.heard(),['Works again: Jobsite']); self.report(False,key=o); self.assertEqual(self.heard(),[])
 def test_the_order_of_arrival(self):
  self.report(False,rev=5); self.heard(); self.report(True,rev=4); self.assertEqual(self.heard(),[])   # an older one that worked puts nothing right
  self.report(True,rev=6); self.assertEqual(self.heard(),['Works again: Jobsite']); self.report(False,rev=5); self.assertEqual(self.heard(),[])   # and a late word about an older one is no news
 def test_a_restart_in_between_changes_nothing(self):
  self.report(False); self.heard(); ne._NT_ASKED.clear(); again._AG_LAST[:]=[0.0,False]; self.assertEqual(len(sql('SELECT * FROM alert_faults')),1); self.report(False); self.assertEqual(self.heard(),[]); self.report(True); self.assertEqual(self.heard(),['Works again: Jobsite'])
 def test_nobody_was_told_so_the_next_one_is_and_nothing_works_again(self):
  self.wanted=False; self.report(False); self.report(True); self.assertEqual(self.heard(),[]); self.report(False); self.wanted=True; self.report(False); self.assertEqual(self.heard(),['Deploy failed: Jobsite'])
 def test_nothing_to_do_there_counts_as_right_from_a_client_that_knows(self):
  self.report(False); self.heard(); self.report(True,rev=self.rev,moved=False); self.assertEqual(self.heard(),['Works again: Jobsite']); self.assertEqual(af_open(),[])
  self.report(False); self.heard(); run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client='aihub-1.80.0')),self.k); self.report(True,rev=self.rev,moved=False); self.assertEqual(self.heard(),[]); self.assertEqual(len(af_open()),1)
 def test_keeps_coming_back_is_not_said_on_top(self):
  again.again_sweep(force=True); self.sent.clear()   # what other tests left
  for i in range(3): self.report(False)
  self.heard(); again.again_sweep(force=True); got=[(a[1],k['unless']) for a,k in self.sent if a[0]=='again']; self.assertEqual(got,[('The same failure keeps coming back',('deploys',))])
  with store.connect() as c: self.assertEqual(af.fault_heard(c,'none'),[])
  msg=ns._nt_message('again','x',unless=('deploys','nothing')); self.assertEqual(msg['unless'],['deploys'])
 def test_checks_before_going_live(self):
  v=lambda *bad: dict(checks=[dict(id=i,name=i,kind='builtin',scope='hub',state='failed',detail=d) for i,d in bad]); a=('lint','Failed: Cannot parse a.py'); b=('tests','Failed: 3 failed: test_x not found')
  lc._alert(self.p,1,v(a)); lc._alert(self.p,2,v(a)); self.assertEqual(self.heard(),['Checks failed on Jobsite revision 1']); lc._alert(self.p,3,v(a,b)); self.assertEqual(self.heard(),['Checks failed on Jobsite revision 3'])
  ok=lambda check,rev: run("INSERT INTO live_check_results(project,revision,check_id,fp,scope,name,kind,state,detail,started,finished) VALUES(?,?,?,'f','hub','x','builtin','passed','',1,2)",self.p,rev,check); self.addCleanup(run,'DELETE FROM live_check_results WHERE project=?',self.p)
  ok('lint',2); lc._alert_over(); self.assertEqual(self.heard(),[]); ok('lint',4); lc._alert_over(); lc._alert_over(); self.assertEqual(self.heard(),['Works again: the checks of Jobsite'])
 def test_what_it_keeps_and_how_long(self):
  self.report(False); [r]=sql('SELECT * FROM alert_faults'); self.assertNotIn('sharp',json.dumps(r)); self.assertRegex(r['fp'],r'^[0-9a-f]{32}$')
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); af.faults_tidy(c,time.time()+29*D); self.assertEqual(len(c.execute('SELECT * FROM alert_faults').fetchall()),1); af.faults_tidy(c,time.time()+31*D); self.assertEqual(c.execute('SELECT * FROM alert_faults').fetchall(),[])
  self.report(False); store.project_delete(self.p,confirm=self.p); self.assertEqual(sql('SELECT * FROM alert_faults'),[]); self.p=store.create_project('Again '+self.t,'x')['id']
def hh_many():
 with store.connect() as c: return hh._hh_many(c,'tasks-failed')
def af_open():
 with store.connect() as c: return af.fault_open(c,'deploy')

class StillFailsTests(_True):
 def failed(self,k,ago=H,kind='sync',name='',rev=3,status='failed'):
  id=tag()+tag(); run('INSERT INTO tasks(id,project,target,kind,name,revision,status,created,created_by,finished) VALUES(?,?,?,?,?,?,?,?,?,?)',id,self.p,k,kind,name,rev,status,time.time()-ago,'web',time.time()-ago); self.addCleanup(run,'DELETE FROM tasks WHERE id=?',id); return id
 def now(self):
  with store.connect() as c: return [r['words'].replace(' '+self.t,'').replace('-'+self.t,'') for r in af.failed_open(c)]
 def test_only_what_has_not_worked_since(self):
  a,_=self.pc('server'); b,_=self.pc('laptop')
  for i in range(48): self.failed(a,ago=H+i)
  self.failed(b); self.failed(a,kind='run',name='lint'); self.assertEqual(sorted(self.now()),['Deploy of Jobsite on laptop','Deploy of Jobsite on server','lint of Jobsite on server'])
  text=[x['text'] for x in store.alerts() if x['id']=='tasks-failed'][0]; self.assertTrue(text.startswith('3 device tasks still fail: '),text); self.assertEqual(store.hub_status()['tasks_failed_7d'],3); self.assertEqual(hh_many(),3)
  self.failed(a,ago=60,kind='run',name='lint',status='done'); run('INSERT OR REPLACE INTO deploy_heads(project,target,live,live_at) VALUES(?,?,7,?)',self.p,a,time.time()); self.assertEqual(self.now(),['Deploy of Jobsite on laptop']); self.assertEqual(store.hub_status()['tasks_failed_7d'],1)
  run('INSERT OR REPLACE INTO deploy_heads(project,target,live,live_at) VALUES(?,?,2,?)',self.p,b,time.time()); self.assertEqual(self.now(),['Deploy of Jobsite on laptop'])   # an older revision that is live puts nothing right
  run('UPDATE deploy_heads SET live=3 WHERE project=? AND target=?',self.p,b); self.assertEqual(self.now(),[]); self.assertFalse([x for x in store.alerts() if x['id']=='tasks-failed'])
 def test_a_week_and_the_wake_signals_are_left_out(self):
  a,_=self.pc('server'); self.failed(a,ago=8*D); self.failed(a,kind='wake'); self.assertEqual(self.now(),[])
 def test_a_deploy_that_was_told_is_not_told_again_by_the_hub(self):
  a,_=self.pc('server'); self.failed(a); run("INSERT INTO alert_faults(kind,project,place,fp,revision,first,last,times,said) VALUES('deploy',?,?,'x',3,1,?,1,1)",self.p,a,time.time()); [line]=self.tick(); self.assertTrue(line.told)
  sent=[]
  with unittest.mock.patch.object(ne,'notify_wanted',lambda e: True),unittest.mock.patch.object(ne,'notify_event',lambda *x,**k: sent.append(k)): store.alert_hub(line)
  self.assertEqual(sent,[dict(open='#status/wrong/tasks-failed',unless=('deploys',))]); run("UPDATE tasks SET status='done' WHERE target=?",a); self.assertEqual(self.tick(),['Resolved: no work sent to a computer fails any more'])
 def test_a_place_that_heard_it_does_not_get_it_again(self):
  posts=[]; both,one=[dict(id=i,kind='slack',name=i,endpoint='https://hooks.slack.com/services/'+i,keys='{}',events=json.dumps(e),enabled=1,quiet='',added_by='') for i,e in (('a',['deploys','alerts']),('b',['alerts']))]
  with store.connect() as c:
   for r in (both,one): c.execute('INSERT INTO notify_targets(id,kind,name,endpoint,keys,events,enabled,created,added_by) VALUES(?,?,?,?,?,?,1,1,\'\')',(r['id'],r['kind'],r['name'],r['endpoint'],r['keys'],r['events']))
  self.addCleanup(run,"DELETE FROM notify_targets WHERE id IN ('a','b')"); self.addCleanup(store.notify_configure,enabled=False); store.notify_configure(enabled=True)
  with unittest.mock.patch.object(ns,'_nt_post',lambda url,d,h: (posts.append(url),200)[1]): ns.notify_deliver(ns._nt_message('alerts','Hub alert','x',unless=('deploys',)))
  self.assertEqual([p[-1] for p in posts],['b'])

class PeopleDayTests(_True):
 def add(self,words,days,**k):
  day=(datetime.datetime.now(datetime.timezone.utc).date()+datetime.timedelta(days=days))
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); id=pt.people_add_in(c,'',words,due=(day if days>=0 else datetime.date(2099,1,1)).isoformat() if days>=0 else None,**k)
  if days<0: run('UPDATE people_tasks SET due=?,due_set=? WHERE id=?',time.time()+days*D-D,time.time()-30*D,id)
  return id
 def test_the_seven_days_the_feed_and_the_digests(self):
  self.add('Measure the roof '+self.t,2,project=self.p,who='name',who_name='Maya'); late=self.add('Call back '+self.t,-3); self.add('Far away '+self.t,30); w=week.week_runs(_actor=dict(role='owner'))
  got=[(n,i['name'].split(' '+self.t)[0],i['hosts'],i['late']) for n,d in enumerate(w['days']) for i in d['items'] if i['kind']=='person']; self.assertEqual(got,[(0,'Call back',['You'],True),(2,'Measure the roof',['Maya'],False)])
  self.assertEqual([i for d in week.week_runs(_actor=dict(role='auditor'))['days'] for i in d['items'] if i['kind']=='person'],[]); self.assertIn('person',w['kinds'])
  r=dict(tz='',utc_offset=None,salt='s',names=1); ev=[e for e in cf._cf_events(r,time.time()) if e[3]=='A task is due']; self.assertEqual(len(ev),1); text=cf.calendar_ics(cf._cf_events(r,time.time()),time.time())
  for word in (self.t,'Maya','Measure','Jobsite'): self.assertNotIn(word,text)
  self.assertEqual(datetime.datetime.fromtimestamp(ev[0][1],datetime.timezone.utc).hour,9)
  title,body,counts=ca.chat_digest(); self.assertIn('1 task for a person is due, 1 late.',body); self.assertEqual((counts['people_due'],counts['people_late']),(1,1)); self.assertNotIn(self.t,title+body)
  d=wd.weekly_digest_preview(); self.assertEqual(d['people'],dict(week=2,late=1)); self.assertNotIn(self.t,json.dumps(d['people'])); pt.people_task_done_of('',late); self.assertEqual(wd.weekly_digest_preview()['people'],dict(week=1,late=0))
 def test_the_chat_command_says_a_number(self):
  who=dict(owner=True,key='web',name='the hub account',role='owner',user='',admin=True); conf=ca._chat_conf_default() if hasattr(ca,'_chat_conf_default') else None
  with store.connect() as c: conf=dict(ca._chat_conf(c),actions=list(ca.CHAT_ACTIONS))
  say=lambda: ca._waiting(dict(app='slack',command='/aihub'),who,conf)['text']; self.assertNotIn('due',say()); self.add('Private '+self.t,0); self.add('Theirs '+self.t,0,who='name',who_name='Maya'); text=say()
  self.assertIn('1 task for you is due: open the hub to read it.',text); self.assertNotIn(self.t,text); self.assertNotIn('due',ca._waiting(dict(app='slack',command='/aihub'),who,dict(conf,actions=[]))['text'])

class TruePeopleTests(AdminBase):
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_who_says_it_and_who_hears(self):
  self.assertLessEqual({'computer_uses','computer_use_set'},set(operations.ADMIN)); self.assertFalse({'computer_uses','computer_use_set'}&set(operations.DEVICE)); self.assertLessEqual({'me_computer_uses','me_computer_use_set'},set(sso_ops.PERSON))
  ann=self.session('ann-'+self.t); bob=self.session('bob-'+self.t); ua=self.person('ann-'+self.t); k=store.tokens_create('Ann laptop '+self.t,ua)['id']; self.addCleanup(lambda: store.tokens_revoke(k)); o=store.tokens_create('Hub box '+self.t)['id']; self.addCleanup(lambda: store.tokens_revoke(o))
  r=self.me(ann,'me_computer_uses'); self.assertEqual(r.status_code,200,r.text); self.assertEqual([c['pc'] for c in r.json()['computers']],[k]); self.assertEqual(self.me(ann,'me_computer_use_set',id=k,uses='sleeps').json()['uses'],'sleeps')
  for who,id in ((bob,k),(ann,o)): self.assertEqual(self.me(who,'me_computer_use_set',id=id,uses='sleeps').status_code,400)
  aud,_=self.make_admin('aud-'+self.t,'auditor'); self.assertNotEqual(self.me(aud,'computer_use_set',id=o,uses='sleeps').status_code,200); self.assertEqual(self.admin('computer_use_set',id=o,uses='sleeps')['uses'],'sleeps')   # over HTTP, as the portal does
  self.assertIn(k,self.admin('person_export',user=ua)['content'])
 def test_a_fault_reaches_only_who_may_see_the_project(self):
  p=store.create_project('Shut '+self.t,'x')['id']; self.addCleanup(lambda: store.project_delete(p,confirm=p)); self.session('ann-'+self.t); self.session('bob-'+self.t); ua,ub=self.person('ann-'+self.t),self.person('bob-'+self.t); store.project_member_set(p,ua,'member'); k=store.tokens_create('Box '+self.t)['id']; self.addCleanup(lambda: store.tokens_revoke(k)); sent=[]
  with unittest.mock.patch.object(ne,'notify_wanted',lambda e: True),unittest.mock.patch.object(ne,'notify_wanted_people',lambda e: True),unittest.mock.patch.object(ne,'notify_event',lambda *a,**kw: (sent.append((a[1],kw['people'])),True)[1]):
   with store.connect() as c: c.execute('BEGIN IMMEDIATE'); store.alert_deploy_failed(c,p,k,4,LOG); store.alert_deploy_failed(c,p,k,5,LOG); store.alert_deploy_works(c,p,k,6)
  self.assertEqual([t for t,_ in sent],['Deploy failed: Shut '+self.t,'Works again: Shut '+self.t])
  for _,people in sent: self.assertIn(ua,people); self.assertNotIn(ub,people)

class TruePageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_pages_scripts(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'alert_place_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('alert place: ok',r.stdout)
 def test_the_scripts_are_served_on_both_pages(self):
  for page in ('index.html','me.html'):
   s=(ROOT/'static'/page).read_text('utf-8')
   for f in ('alert-place.js','computer-use.js'): self.assertEqual(s.count(f'static/js/{f}"'),1,page+f)
  s=inspect.getsource(__import__('server')); self.assertIn("'js/alert-place.js','js/computer-use.js'",s)

class SecondLookTests(OneFaultTests):
 """What a second look at 1.262.0 found: faults taken for the same, work that worked since, a home whose key ran out."""
 failed=StillFailsTests.failed; now=StillFailsTests.now
 def test_two_failures_that_only_say_an_exit_code_are_two(self):
  for log in ('$ npm test\n2 failed, 20 passed in 3.1s','$ npm test\n7 failed, 15 passed in 3.1s','$ ./up.sh\nport 80 is in use by nginx','$ ./migrate.sh\ncolumn email already there'):
   self.report(False,log+'\nexit status 1'); self.assertEqual(self.heard(),['Deploy failed: Jobsite'],log)
  self.report(True); self.assertEqual(self.heard(),['Works again: Jobsite']); self.report(False,LOG); self.heard(); self.report(False,LOG); self.assertEqual(self.heard(),[])   # one that says it is told once, as before
 def test_a_scheduled_test_that_passed_since_is_over(self):
  job=lambda run,check='tests': json.dumps(dict(run=run,check=check)); b,_=self.pc('laptop')
  for i in range(3): self.failed(self.k,ago=H*(5-i),kind='maint_test',name=job(f'mr_{i}'))
  self.failed(self.k,kind='maint_test',name=job('mr_x','lint')); self.assertEqual(self.now(),['Scheduled test of Jobsite on server']*2)   # two checks, however many runs
  self.failed(b,ago=90,kind='maint_test',name=job('mr_8'),status='done'); self.assertEqual(len(self.now()),2); self.failed(self.k,ago=60,kind='maint_test',name=job('mr_9'),status='done'); self.assertEqual(len(self.now()),1)
  for n,s in (('a','one'),('b','two'),('c','two')): run("INSERT INTO mt_runs(id,schedule,project,occurrence,state,created) VALUES(?,?,?,?,'failed',1)",f'mr_{n}{self.t}',s+self.t,self.p,ord(n))
  self.addCleanup(run,'DELETE FROM mt_runs WHERE project=?',self.p); run("DELETE FROM tasks WHERE kind='maint_test'")
  for n in 'ab': self.failed(self.k,kind='maint_test',name=job('mr_'+n+self.t))
  self.assertEqual(len(self.now()),2); self.failed(b,ago=60,kind='maint_test',name=job('mr_c'+self.t),status='done'); self.assertEqual(len(self.now()),1)   # the same schedule, taken by another computer
 def test_an_update_and_a_sign_in(self):
  from hubweb import clients
  with unittest.mock.patch.object(clients,'client_version',lambda: 'aihub-1.98.0'):
   self.failed(self.k,kind='plan_login',name='psl_1'); self.assertEqual(self.now(),[]); self.failed(self.k,kind='update',name='kit'); self.failed(self.k,ago=2*H,kind='update'); self.assertEqual(self.now(),['Client update of Jobsite on server'])
   info=lambda v: run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(hostname='server',client=v)),self.k); info('aihub-1.98.0'); self.assertEqual(self.now(),[])   # by hand
   run("UPDATE tasks SET result='Updated to aihub-1.98.0: aihub.py\nAgent Kit: no space' WHERE kind='update'"); self.assertEqual(len(self.now()),1); info('aihub-1.97.0'); self.failed(self.k,ago=60,kind='update',status='done'); self.assertEqual(self.now(),[])
 def test_a_home_whose_key_ran_out_is_silent_and_said(self):
  self.sent.clear(); k,_=self.pc('server',off=2*H); self.assertEqual(len(self.tick()),1); run('UPDATE tokens SET expires=? WHERE id=?',time.time()-60,k); self.assertIn('its key has run out',self.off()['home-silent:'+k]['text']); self.assertEqual(self.tick(),[])   # it stands
  o,pc=self.pc('laptop',off=2*H,home=False); run('UPDATE tokens SET expires=? WHERE id=?',time.time()-60,o); self.assertEqual(len(self.off()),1); self.assertEqual([x for x in store.computer_uses_of()['computers'] if x['pc'] in (o,pc)],[])
for _n in [n for n in dir(OneFaultTests) if n.startswith('test_')]: setattr(SecondLookTests,_n,None)

class SharedComputerTests(AdminBase):
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_a_person_speaks_only_for_a_computer_that_is_all_theirs(self):
  ann=self.session('ann-'+self.t); ua=self.person('ann-'+self.t); k=store.tokens_create('Anns '+self.t,ua)['id']; o=store.tokens_create('Owners '+self.t)['id']; self.addCleanup(lambda: [store.tokens_revoke(x) for x in (k,o)])
  run('UPDATE tokens SET fingerprint=? WHERE id IN (?,?)',(k*8)[:64],k,o); r=self.me(ann,'me_computer_use_set',id=k,uses='sleeps'); self.assertEqual(r.status_code,400,r.text); self.assertIn('else',r.json()['error']); self.assertEqual(sql('SELECT * FROM computer_use'),[])
  [c]=self.me(ann,'me_computer_uses').json()['computers']; self.assertTrue(c['shared']); self.assertEqual(self.admin('computer_use_set',id=o,uses='sleeps')['uses'],'sleeps'); run('UPDATE tokens SET fingerprint=? WHERE id=?',(o*8)[:64],o); self.assertEqual(self.me(ann,'me_computer_use_set',id=k,uses='on').status_code,200)
