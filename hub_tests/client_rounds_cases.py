"""Hub 1.265.0: computers that update their client by themselves (hubstore/client_rounds.py, hubweb/update_ops.py, docs/updates-by-themselves.md): one first, then the others, one
at a time; a round that stops is said once and never goes on by itself; and nobody is asked who should be left alone. The computers here are made up: rows with a receiver's words."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, threading, time, unittest, unittest.mock
from types import SimpleNamespace
from pathlib import Path
import store
from hubstore import client_rounds as cr, computer_use as cu, hub_health as hh, notify_send as ns, worker_deploy as wd
from hubweb import clients, update_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ClientRoundTests','ClientRoundLeftAloneTests','ClientRoundPeopleTests','ClientRoundPageTests','ClientRoundSecondLookTests']
ROOT=Path(__file__).resolve().parents[1]
H=3600; OLD,NEW,NEXT='aihub-1.98.0','aihub-1.99.0','aihub-1.100.0'
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 with store.connect() as c:
  for t in ('client_follow','client_rounds','client_round_keys','computer_use'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM tasks WHERE kind='update'"); c.execute("DELETE FROM meta WHERE key='alert:client-update'")
  for t in ('hh_quiet','hh_asked','hh_seen'): c.execute(f"DELETE FROM {t} WHERE id='client-update'")
 cu._CU_CLOCK[:]=[None,0.0]; cr._CR_HELD.clear(); hh.hh_forget()

class _Rounds(unittest.TestCase):
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.p=store.create_project('Rounds '+self.t,'x')['id']; self.addCleanup(lambda: store.project_delete(self.p,confirm=self.p)); self.now=time.time(); self.k={}
  was=sql('SELECT id,last_seen FROM tokens'); run('UPDATE tokens SET last_seen=NULL'); self.addCleanup(lambda: [run('UPDATE tokens SET last_seen=? WHERE id=?',r['last_seen'],r['id']) for r in was])   # computers of other tests
  self.version=NEW; self.patch(clients,'client_version',lambda: self.version); self.patch(store,'STARTED',self.now-9*86400); self.patch(cr,'time',SimpleNamespace(time=lambda: self.now))
 def patch(self,where,name,value): p=unittest.mock.patch.object(where,name,value); p.start(); self.addCleanup(p.stop)
 def pc(self,name,client=OLD,off=0,uses='on',same='',**info):
  id=store.tokens_create(f'{name}-{self.t}')['id']; self.addCleanup(lambda: store.tokens_revoke(id)); fp=sql('SELECT fingerprint FROM tokens WHERE id=?',self.k[same])[0]['fingerprint'] if same else (id*8)[:64]
  self.k[name]=id; run('UPDATE tokens SET fingerprint=?,enrolled=1,info=?,last_seen=? WHERE id=?',fp,json.dumps(dict(dict(hostname=same or name,platform='Linux-6',client=client),**info)),self.now-off,id)
  if uses=='sleeps': store.computer_use_set_of(None,id,'sleeps','')
  return id
 def info(self,name,seen=True,**f):
  r=sql('SELECT info FROM tokens WHERE id=?',self.k[name])[0]; run('UPDATE tokens SET info=? WHERE id=?',json.dumps({k:v for k,v in {**json.loads(r['info']),**f}.items() if v is not None}),self.k[name])
  if seen: run('UPDATE tokens SET last_seen=? WHERE id=?',self.now,self.k[name])
 def alive(self,*names):
  for n in names or self.k: run('UPDATE tokens SET last_seen=? WHERE id=?',self.now,self.k[n])
 def on(self,first=None): return cr.client_updates_set_of('',True,first,'me')
 def look(self,later=0,alive=True):
  self.now+=later
  if alive: self.alive(*([n for n in self.k if n not in alive] if isinstance(alive,(list,tuple)) else self.k))
  cu._CU_CLOCK[:]=[None,0.0]; cr.cr_tick(self.now); return self.asked()   # the clock of this test runs ahead: no sleep of the hub's own
 def asked(self):
  back={v:k for k,v in self.k.items()}; return [back[r['target']] for r in sql("SELECT target FROM tasks WHERE kind='update' AND status IN ('pending','running') ORDER BY created") if r['target'] in back]
 def task(self,name): return sql("SELECT * FROM tasks WHERE kind='update' AND target=? ORDER BY created DESC",self.k[name])[0]
 def takes(self,name,status='done',said='Updated to '+NEW):
  """Its receiver takes the task and does it, a minute later."""
  self.now+=60; got=[t for t in store.tasks_claim(self.k[name]) if t['kind']=='update']; self.assertEqual(len(got),1); run('UPDATE tasks SET claimed=? WHERE id=?',self.now,got[0]['id'])
  store.tasks_report(self.k[name],got[0]['id'],status,said); run('UPDATE tasks SET finished=? WHERE id=?',self.now,got[0]['id']); return got[0]
 def says(self,name,state,version=NEW,was=OLD,why=''): self.info(name,client=was if state=='back' else version,update=f'{state}|{version}|{was}|{int(self.now)}|{why}')
 def works(self,name,version=NEW,off=()): self.takes(name); self.says(name,'trying',version); self.assertNotIn(name,self.look(300,[*off,''])); self.says(name,'good',version)
 def words(self): return {x['name']:x['words'] for x in cr.client_updates_of('')['computers']}
 def state(self): return cr.client_updates_of('')

class ClientRoundTests(_Rounds):
 def test_off_as_installed_and_nothing_is_asked(self):
  self.pc('alpha'); g=self.state(); self.assertEqual((g['on'],g['state'],g['latest'],self.look()),(False,'off',NEW,[])); self.assertEqual(sql('SELECT * FROM client_rounds'),[])
 def test_the_whole_round(self):
  for n in ('alpha','beta','gamma'): self.pc(n)
  self.pc('laptop',off=30*H,uses='sleeps'); self.pc('delta',client_pin=OLD); g=self.on(); self.assertEqual(self.asked(),['alpha'])   # the one that sleeps, and the others, wait
  t=self.task('alpha'); self.assertEqual((t['name'],t['created_by'],t['project']),('kit',cr.CR_BY,''))   # what Update all computers queues
  self.assertEqual(self.words(),dict(alpha='updating now',beta='waits for its turn',gamma='waits for its turn',laptop='waits (off for 30 hours)',delta=f'stays on {OLD} (pinned there)'))
  self.assertTrue(g['line'].startswith(NEW+': ')); self.assertIn('laptop waits (off for 30 hours)',g['line'])
  self.takes('alpha'); self.says('alpha','trying'); self.assertEqual(self.look(300,['laptop']),[]); self.assertIn('new version on trial',self.words()['alpha']); self.assertEqual(self.look(900,['laptop']),[])   # it says itself when all is well
  self.says('alpha','good'); self.assertEqual(self.look(1,['laptop']),['beta']); self.assertEqual(self.look(1,['laptop']),['beta'])   # one at a time
  self.works('beta',off=['laptop']); self.assertEqual(self.look(1,['laptop']),['gamma']); self.works('gamma',off=['laptop']); self.assertEqual(self.look(1,['laptop']),[]); self.assertEqual(self.state()['state'],'going')
  self.alive('laptop'); self.assertEqual(self.look(),['laptop']); self.works('laptop'); self.assertEqual(self.look(1),[])   # it came back
  g=self.state(); self.assertEqual((g['state'],set(self.words().values())),('done',{'done',f'stays on {OLD} (pinned there)'})); self.assertEqual(self.alert(),[]); self.assertEqual(sql("SELECT count(*) AS n FROM tasks WHERE kind='update'")[0]['n'],4)
 def alert(self): return [a for a in store.alerts() if a['id']=='client-update']
 def test_it_goes_back_the_round_stops_and_one_alert_says_so(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); self.takes('alpha'); self.says('alpha','back',why='it started 3 times and did not stay'); self.assertEqual(self.look(1),[]); g=self.state()
  self.assertEqual((g['state'],g['words'],g['note']),('stopped',f'Update stopped: alpha went back to {OLD}','it started 3 times and did not stay')); [a]=self.alert(); self.assertIn(g['words'],a['text'])
  [line]=[x for x in store.alerts_tick() if 'Update stopped' in x]; self.assertEqual(line.place,'#status/wrong/client-update'); self.assertFalse([x for x in store.alerts_tick() if 'Update' in x])
  for _ in range(5): self.assertEqual(self.look(3*H),[])   # never again by itself
  g=cr.client_updates_again_of('','me'); self.assertEqual((g['state'],self.asked(),self.alert()),('going',['alpha'],[])); self.assertFalse([x for x in store.alerts_tick() if 'client-update' in x])   # what it said before is dealt with
  self.takes('alpha'); self.now+=5; self.says('alpha','back',why='again'); self.look(1); self.assertEqual(self.state()['state'],'stopped'); g=cr.client_updates_leave_of(''); self.assertEqual((g['state'],self.alert(),self.look(H)),('left',[],[]))
  self.version=NEXT; self.assertEqual(self.look(1),['alpha'])   # the next client starts a new round
 def test_no_word_after_it_was_asked(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); self.takes('alpha'); self.look(cr.CR_SILENT-100,['alpha']); self.assertEqual(self.state()['state'],'going'); self.look(200,['alpha']); self.assertEqual(self.state()['words'],f'Update stopped: no word from alpha since it was asked to install {NEW}')
  self.now+=60; self.says('alpha','back',why='it did not reach the hub, which answers'); self.look(1); self.assertEqual((self.state()['words'],self.asked()),(f'Update stopped: alpha went back to {OLD}',[]))   # it put itself back later
 def test_silent_after_it_started_the_new_one(self):
  self.pc('alpha'); self.pc('beta'); self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); self.look(cr.CR_SILENT-60,['alpha']); self.assertEqual(self.state()['state'],'going')
  self.look(200,['alpha']); self.assertEqual(self.state()['words'],f'Update stopped: no word from alpha since it runs {NEW}')
 def test_the_hubs_own_pause_is_nobodys_silence(self):
  self.pc('alpha'); self.on(); self.takes('alpha'); self.now+=5*H; self.patch(store,'STARTED',self.now-60); self.look(0,['alpha']); self.assertEqual(self.state()['state'],'going'); self.assertEqual(self.task('alpha')['status'],'done')
 def test_a_failed_update_and_one_that_never_ends(self):
  self.pc('alpha'); self.on(); self.takes('alpha','failed','x\naihub.py arrived damaged; nothing was changed'); self.look(100); self.look(cr.CR_AFTER); g=self.state(); self.assertEqual((g['words'],g['note']),(f'Update stopped: alpha could not install {NEW}','aihub.py arrived damaged; nothing was changed'))
  _clear(); self.pc('beta'); self.info('alpha',client=NEW); self.on(); self.takes('beta'); self.says('beta','trying'); self.look(60); self.look(cr.CR_TRIAL-120); self.assertEqual(self.state()['state'],'going'); self.look(200); self.assertIn('without an end',self.state()['words'])
 def test_a_laptop_that_goes_off_in_the_middle_does_not_hold_up_the_others(self):
  self.pc('alpha',uses='sleeps'); self.pc('beta',off=H); self.on(); self.assertEqual(self.asked(),['alpha'])
  self.takes('alpha'); self.assertEqual(self.look(2*H,['alpha']),['beta']); self.assertEqual(self.words()['alpha'],'went off while it was updating'); self.works('beta',off=['alpha']); self.assertEqual(self.look(1,['alpha']),[])
  self.info('alpha',client=NEW,update=f'trying|{NEW}|{OLD}|1|'); self.assertEqual(self.look(1),[]); self.says('alpha','good'); self.look(1); self.assertEqual(self.state()['state'],'done')
 def test_two_looks_at_once_ask_one_computer(self):
  for n in ('alpha','beta','gamma'): self.pc(n)
  run("INSERT INTO client_follow(who,follows,at) VALUES('',1,1)"); go=threading.Barrier(4); errors=[]
  def one():
   go.wait()
   try: cr.cr_tick(self.now)
   except Exception as e: errors.append(e)
  all_=[threading.Thread(target=one) for _ in range(4)]; [t.start() for t in all_]; [t.join() for t in all_]; self.assertEqual((errors,self.asked()),([],['alpha']))
 def test_a_new_release_in_the_middle_and_a_hub_put_back(self):
  for n in ('alpha','beta','gamma'): self.pc(n)
  self.on(); self.takes('alpha'); self.says('alpha','good'); self.assertEqual(self.look(1),['beta']); self.version=NEXT; self.assertEqual(self.look(1),['alpha'])   # beta had not begun; the newer one is proven first
  self.assertEqual(sql('SELECT count(*) AS n FROM client_rounds')[0]['n'],2); self.version='aihub-1.97.0'; self.assertEqual(self.look(1),[]); self.assertEqual(set(self.words().values()),{'done'})   # never a step back
  self.version=NEXT; self.assertEqual(self.look(1),['alpha'])
 def test_a_computer_in_the_middle_of_a_trial_is_not_asked_for_the_next(self):
  self.pc('alpha'); self.on(); self.takes('alpha'); self.says('alpha','trying'); self.version=NEXT; self.assertEqual(self.look(1),[]); self.assertIn('waits (tries',self.words()['alpha']); self.says('alpha','good'); self.assertEqual(self.look(1),['alpha'])
 def test_who_goes_first(self):
  hub=self.pc('ahub'); win=self.pc('awin',platform='Windows-11'); lap=self.pc('alap',uses='sleeps'); z=self.pc('zeta'); run('INSERT INTO homes VALUES(?,?)',self.p,hub)
  run("INSERT INTO file_versions(project,path,revision,hash,size,op,key,session,created) VALUES(?,'hubstore/db.py',1,'x',1,'add','','',1)",self.p); self.addCleanup(run,"DELETE FROM file_versions WHERE project=?",self.p)
  self.on(); self.assertEqual(self.asked(),['zeta'])   # always on, no Windows, and not the one this hub runs from
  for n,then in (('zeta','awin'),('awin','alap'),('alap','ahub')):
   store.tokens_revoke(self.k.pop(n)); run('DELETE FROM client_round_keys'); run("DELETE FROM tasks WHERE kind='update'"); self.assertEqual(self.look(1),[then])
 def test_the_hubs_own_computer_waits_for_another_and_the_picked_one_for_nobody(self):
  hub=self.pc('ahub'); self.pc('beta',off=9*H); run('INSERT INTO homes VALUES(?,?)',self.p,hub); run("INSERT INTO file_versions(project,path,revision,hash,size,op,key,session,created) VALUES(?,'hubstore/db.py',1,'x',1,'add','','',1)",self.p); self.addCleanup(run,"DELETE FROM file_versions WHERE project=?",self.p)
  g=self.on(); self.assertEqual(self.asked(),[]); self.assertIn('other than the one this hub runs from',g['note']); pc=next(x['pc'] for x in g['computers'] if x['name']=='beta')
  g=cr.client_updates_set_of('',None,pc,'me'); self.assertIn('beta, which goes first',g['note']); self.assertEqual(self.asked(),[]); cr.client_updates_set_of('',None,next(x['pc'] for x in g['computers'] if x['name']=='ahub'),'me'); self.assertEqual(self.asked(),['ahub'])
  for bad in ('pc-nothing',3): self.assertRaises(ValueError,cr.client_updates_set_of,'',None,bad,'')
  self.assertRaises(ValueError,cr.client_updates_set_of,'','yes',None,'')
 def test_work_that_runs_there_is_not_disturbed(self):
  k=self.pc('alpha'); run("INSERT INTO tasks(id,project,target,kind,name,status,created,created_by) VALUES(?,?,?,'run','x','running',1,'web')",'r'+self.t,self.p,k); self.on(); self.assertEqual(self.asked(),[]); self.assertEqual(self.words()['alpha'],'waits (work runs there)')
  run('DELETE FROM tasks WHERE id=?','r'+self.t); self.assertEqual(self.look(1),['alpha'])
 def test_switched_off_and_stopped_agents(self):
  self.pc('alpha'); self.on(); cr.client_updates_set_of('',False,None,'me'); self.assertEqual((self.asked(),self.look(H)),([],[]))
  self.patch(store,'stopped_now',lambda: True); self.on(); self.assertEqual(self.asked(),[])
 def test_a_check_in_moves_it_and_never_fails(self):
  k=self.pc('alpha'); run("INSERT INTO client_follow(who,follows,at) VALUES('',1,1)"); self.assertEqual(store.worker_after_checkin(k,dict(client=OLD)),'in the round'); self.assertEqual(self.asked(),['alpha'])
  self.patch(cr,'cr_tick',unittest.mock.Mock(side_effect=ValueError)); store.worker_after_checkin(k,dict(client=OLD))

class ClientRoundLeftAloneTests(_Rounds):
 def test_one_that_was_asked_by_hand_is_not_asked_again(self):
  self.pc('alpha'); self.pc('beta'); store.update_request(device=self.k['alpha']); self.on(); self.assertEqual(sorted(self.asked()),['alpha','beta']); self.assertIn('by hand',self.words()['alpha']); self.assertEqual(len(sql("SELECT 1 FROM tasks WHERE kind='update'")),2)
 def test_who_is_left_alone_and_why(self):
  self.pc('pinned',client_pin=OLD); self.pc('refuses',updates='off'); self.pc('old',client='aihub-1.97.0'); self.pc('limited'); store.device_restrict(self.k['limited']); self.pc('changed'); g=self.on()
  self.assertEqual(self.asked(),['changed']); w=self.words(); self.assertIn('pinned there',w['pinned']); self.assertIn('switched off there',w['refuses']); self.assertEqual(w['old'],'one last update by hand: aihub.py update'); self.assertIn('limited to some projects',w['limited'])
  self.takes('changed','done',f'Update to {NEW} stopped before changing anything: aihub.py (1 place(s) changed here and on the hub).'); self.assertEqual(self.look(1),[]); self.assertIn('changes made there',self.words()['changed']); self.assertEqual(self.state()['state'],'done')
 def test_one_without_a_receiver_and_one_that_refuses_when_asked(self):
  self.pc('alpha'); self.pc('beta'); self.on(); self.look(cr.CR_SILENT-60); self.assertEqual(self.asked(),['alpha']); self.look(200); self.assertEqual(self.asked(),['beta']); self.assertIn('no AI Hub receiver',self.words()['alpha'])
  self.takes('beta','skipped','Remote updates are turned off on this computer'); self.look(1); self.assertIn('Remote updates are turned off',self.words()['beta']); self.assertEqual((self.state()['state'],self.asked()),('done',[]))
 def test_one_that_went_off_before_it_took_the_task_is_asked_later(self):
  self.pc('alpha'); self.pc('beta'); self.on(); self.assertEqual(self.look(H,['alpha']),['beta']); self.assertIn('off for',self.words()['alpha'])
 def test_docker_workers_take_part_and_are_not_asked_twice(self):
  k=self.pc('worker',client='aihub-1.97.0'); self.pc('alpha')
  run('INSERT INTO worker_status(device,observed,report) VALUES(?,?,?)',k,self.now,json.dumps(dict(opencode_stack=True,profiles=[]))); self.addCleanup(run,'DELETE FROM worker_status WHERE device=?',k)
  self.assertEqual(wd._worker_after_checkin(k,dict(client='aihub-1.97.0')),'queued'); run("DELETE FROM tasks WHERE kind='update'"); run('DELETE FROM worker_autodeploy')   # today's rule while the switch is off
  self.on(); self.assertEqual((self.asked(),wd._worker_after_checkin(k,dict(client='aihub-1.97.0'))),(['alpha'],'in the round')); self.works('alpha'); self.assertEqual(self.look(1),['worker'])
  self.takes('worker'); self.info('worker',client=NEW); self.look(1); self.look(cr.CR_GOOD-60); self.assertIn('on trial',self.words()['worker']); self.look(100); self.assertEqual(self.words()['worker'],'done')   # a client that cannot say so itself: ten minutes of contact
 def test_a_worker_that_went_back_is_not_asked_every_hour(self):
  k=self.pc('worker'); run('INSERT INTO worker_status(device,observed,report) VALUES(?,?,?)',k,self.now,json.dumps(dict(opencode_stack=True,profiles=[]))); self.addCleanup(run,'DELETE FROM worker_status WHERE device=?',k)
  self.assertEqual(wd._worker_after_checkin(k,dict(client=OLD,update=f'back|{NEW}|{OLD}|1|x')),'went back')
 def test_two_clients_on_one_computer(self):
  self.pc('alpha'); self.pc('second',same='alpha'); g=self.on(); self.assertEqual(self.asked(),['alpha']); self.assertEqual([c['name'] for c in g['choices']],['alpha']); self.assertEqual(len(g['computers']),2); self.assertIn(f'alpha (second-{self.t})',self.words())
 def test_what_goes_with_a_key_a_new_key_and_time(self):
  k=self.pc('alpha'); self.on(); pc=self.state()['choices'][0]['pc']; cr.client_updates_set_of('',None,pc,'me'); store.tokens_revoke(k); self.assertEqual(sql('SELECT * FROM client_round_keys'),[]); self.assertEqual(self.state()['first'],'')
  from hubstore import key_moves as km
  self.pc('beta'); self.look(1); new=self.pc('gamma')
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); km._key_moves(c,self.k['beta'],new)
  self.assertEqual([r['device'] for r in sql('SELECT device FROM client_round_keys')],[new]); run('UPDATE client_rounds SET moved=1'); self.addCleanup(run,'DELETE FROM key_moved WHERE old=?',self.k['beta'])
  with store.connect() as c: cr.cr_tidy(c,self.now)
  self.assertEqual(len(sql('SELECT * FROM client_rounds')),1); self.version=NEXT
  with store.connect() as c: cr.cr_tidy(c,self.now)
  self.assertEqual(sql('SELECT * FROM client_rounds')+sql('SELECT * FROM client_round_keys'),[])

class ClientRoundPeopleTests(AdminBase):
 """On a hub with several people: each with a switch of their own, through their own page."""
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear); p=unittest.mock.patch.object(clients,'client_version',lambda: NEW); p.start(); self.addCleanup(p.stop)
 def pc(self,label,user=''):
  k=store.tokens_create(f'{label} {self.t}',user)['id'] if user else store.tokens_create(f'{label} {self.t}')['id']; self.addCleanup(lambda: store.tokens_revoke(k))
  run('UPDATE tokens SET fingerprint=?,enrolled=1,info=?,last_seen=? WHERE id=?',(k*8)[:64],json.dumps(dict(hostname=label,platform='Linux',client=OLD)),time.time(),k); return k
 def asked(self): return {r['target'] for r in sql("SELECT target FROM tasks WHERE kind='update' AND status='pending'")}
 def test_a_persons_switch_is_their_own(self):
  was=sql('SELECT id,last_seen FROM tokens'); run('UPDATE tokens SET last_seen=NULL'); self.addCleanup(lambda: [run('UPDATE tokens SET last_seen=? WHERE id=?',r['last_seen'],r['id']) for r in was])
  ann=self.session('ann-'+self.t); ua=self.person('ann-'+self.t); k=self.pc('anns',ua); o=self.pc('owners'); g=self.admin('client_updates_set',on=True); self.assertEqual((self.asked(),g['elsewhere'],[x['name'] for x in g['computers']]),({o},1,['owners']))
  self.assertFalse(self.me(ann,'me_client_updates').json()['on']); r=self.me(ann,'me_client_updates_set',on=True); self.assertEqual([x['name'] for x in r.json()['computers']],['anns'],r.text); self.assertEqual(self.asked(),{o,k})   # a round of its own beside the owner's
  self.assertEqual(self.me(ann,'me_client_updates_set',first=g['choices'][0]['pc']).status_code,400); aud,_=self.make_admin('aud-'+self.t,'auditor'); self.assertNotEqual(self.me(aud,'client_updates_set',on=False).status_code,200)
  run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(hostname='anns',client=OLD,update=f'back|{NEW}|{OLD}|1|x')),k); sent=[]
  with unittest.mock.patch.object(ns,'notify_event',lambda *a,**kw: sent.append((a,kw))): cr.cr_tick(); cr.cr_tick()
  [(a,kw)]=sent; self.assertEqual((a[0],a[1],kw['people'],kw['only_people'],kw['open']),('updates',f'Update stopped: anns went back to {OLD}',(ua,),True,'#me-client-updates')); self.assertFalse([x for x in store.alerts() if x['id']=='client-update'])   # theirs, not the hub's
  self.assertEqual(self.admin('client_updates')['state'],'going'); self.assertEqual(self.me(ann,'me_client_updates_leave').json()['state'],'left'); self.assertIn('computers_update_by_themselves',self.admin('person_export',user=ua)['content'])
  with store.connect() as c: c.execute('BEGIN IMMEDIATE'); cr.cr_forget_person(c,ua)
  self.assertEqual(sql('SELECT * FROM client_follow WHERE who=?',ua),[])

class ClientRoundPageTests(_Rounds):
 def test_the_operations_and_who_may(self):
  from starlette.testclient import TestClient
  import server
  http=TestClient(server.app); web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}; rpc=lambda h,op,**a: http.post('/api/rpc',json=dict(op=op,args=a),headers=h); self.pc('alpha')
  self.assertFalse(rpc(web,'client_updates').json()['on']); self.assertEqual(rpc(web,'client_updates_set',on=True).json()['state'],'going'); self.assertEqual(self.asked(),['alpha']); self.assertEqual(rpc(web,'client_updates_set',on='x').status_code,400)
  t=store.tokens_create('dev-'+self.t); self.addCleanup(lambda: store.tokens_revoke(t['id']))
  for op in ('client_updates','client_updates_set','client_updates_again','me_client_updates_set'): self.assertNotEqual(rpc({'Authorization':'Bearer '+t['token']},op).status_code,200,op)
  self.takes('alpha'); self.says('alpha','back'); self.look(1); self.assertIn('client-update',[p['id'] for p in store.health_view(True)['problems']]); self.assertEqual(hh.health_fix_op('client-update'),'client_updates_again')
  rpc(web,'hub_health_fix',id='client-update'); self.assertEqual(self.asked(),['alpha']); self.assertNotIn('client-update',[p['id'] for p in store.health_view(True)['problems']]); self.assertEqual(rpc(web,'client_updates_leave').json()['state'],'left')
 def test_the_page_has_its_place_and_words(self):
  me,ix=((ROOT/'static'/f).read_text('utf-8') for f in ('me.html','index.html'))
  for s in (me,ix): self.assertEqual(s.count('id="client-updates"'),1); self.assertEqual(s.count('js/client-updates.js'),1)
  js=(ROOT/'static'/'js'/'client-updates.js').read_text('utf-8'); self.assertNotRegex(js+Path(cr.__file__).read_text('utf-8'),'(?i)canary|snapshot|'+chr(8212)); self.assertNotIn('innerHTML',js)
 @unittest.skipUnless(shutil.which('node'),'node is not here')
 def test_the_page_in_node(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'client_updates_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)

class ClientRoundSecondLookTests(_Rounds):
 """What a second look at 1.265.0 found: stops that outlive their reason, a pause taken for silence, a person's press taken back, one failure told twice."""
 def setUp(self): run("DELETE FROM tasks WHERE status='failed'"); super().setUp()   # al() hears of all failed work, also what other classes left
 def al(self): return [a['text'] for a in store.alerts() if a['id'] in ('client-update','tasks-failed')]
 def test_silent_over_night_and_good_in_the_morning(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); self.look(cr.CR_SILENT+100,['alpha']); self.assertIn('no word from alpha',self.state()['words']); self.look(H,['alpha']); self.assertEqual(self.state()['state'],'stopped')
  self.look(9*H); self.assertEqual((self.state()['state'],self.asked()),('stopped',[]))   # there again, and still on trial
  self.says('alpha','good'); self.assertEqual(self.look(60),['beta']); self.assertEqual((self.state()['state'],self.al(),self.words()['alpha']),('going',[],'done')); self.works('beta'); self.look(1); self.assertEqual(self.state()['state'],'done')
 def test_a_stop_for_a_fault_stays_while_an_older_client_is_left(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); self.takes('alpha'); self.says('alpha','back',why='x'); self.look(1); self.info('alpha',client=NEW,update=None); self.look(H); self.assertEqual((self.state()['state'],self.asked()),('stopped',[])); self.assertEqual(self.words()['alpha'],'done')   # not on trial: somebody put it there by hand
  self.info('beta',client=NEW,update=None); self.look(H); g=self.state(); self.assertEqual((g['state'],self.al(),set(self.words().values())),('done',[],{'done'})); self.look(9*H,False); self.assertEqual((self.state()['state'],self.al()),('done',[]))
 def test_one_that_is_silent_or_never_ends_its_trial_is_not_over(self):
  self.pc('alpha'); self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); self.look(cr.CR_SILENT+100,False); self.look(H,False); self.assertEqual(self.state()['state'],'stopped'); self.assertEqual(len(self.al()),1)
  _clear(); self.info('alpha',client=OLD,update=None); self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); self.look(cr.CR_TRIAL+100); self.look(H); self.assertIn('without an end',self.state()['words'])
 def test_letting_agents_go_on_is_nobodys_silence(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); stop=[dict(mode='pause')]; self.patch(store,'stopped_now',lambda: stop[0])
  from hubstore import guardrails
  self.patch(guardrails,'stopped_now',lambda: stop[0])
  for _ in range(8): self.look(600,False)
  stop[0]=None; self.look(20,False); self.assertEqual((self.state()['state'],self.words()['alpha'][:20]),('going','new version on trial')); self.look(cr.CR_SILENT-60,False); self.assertEqual(self.state()['state'],'going'); self.look(100,False); self.assertIn('no word from alpha',self.state()['words'])
 def test_one_key_that_is_paused_is_waited_for(self):
  self.pc('alpha'); self.on(); self.takes('alpha'); self.says('alpha','trying'); self.look(60); run('INSERT INTO guardrail_rules(subject,paused,updated) VALUES(?,1,1)',self.k['alpha'])
  self.addCleanup(run,'DELETE FROM guardrail_rules WHERE subject=?',self.k['alpha']); self.look(9*H,False); self.assertEqual(self.state()['state'],'going'); run('DELETE FROM guardrail_rules WHERE subject=?',self.k['alpha']); self.look(60,False); self.assertEqual(self.state()['state'],'going'); self.look(cr.CR_SILENT,False); self.assertEqual(self.state()['state'],'stopped')
 def test_a_press_is_not_taken_back_with_the_round(self):
  for n in ('alpha','beta'): self.pc(n)
  self.on(); store.update_request(include_kit=True); self.assertEqual({self.task(n)['created_by'] for n in ('alpha','beta')},{'web'}); self.assertEqual(sql("SELECT count(*) AS n FROM tasks WHERE kind='update'")[0]['n'],2)
  cr.client_updates_set_of('',False,None,'me'); self.assertEqual(sorted(self.asked()),['alpha','beta']); self.on(); self.version=NEXT; self.look(1); self.assertEqual(sorted(self.asked()),['alpha','beta'])
 def test_a_failure_of_the_round_is_said_once(self):
  self.pc('alpha'); self.on(); self.takes('alpha','failed','Agent Kit: boom'); self.assertEqual(self.al(),[]); self.look(cr.CR_AFTER+10); [one]=self.al(); self.assertIn('could not install',one)
  _clear(); self.on(); self.takes('alpha','failed',f'Update to {NEW} stopped before changing anything: aihub.py\nAgent Kit: x'); self.look(1); self.assertEqual(self.al(),[]); self.assertIn('changes made there',self.words()['alpha'])
 def test_what_asks_who_works_there_takes_whole_seconds(self):
  k=self.pc('alpha'); seen=[]
  class Look:
   def __init__(self,c): self.c=c
   def execute(self,q,a=()): seen.append((q,a)); return self.c.execute(q,a)
  with store.connect() as c: self.assertFalse(wd._stack_busy(Look(c),k,time.time()))
  self.assertIsInstance([a for q,a in seen if 'lease_until' in q][0][-1],int)
 def test_destinations_made_before_hear_of_it(self):
  from hubstore import notify as nt
  for id,events in (('pa',['asking','deploys']),('pb',['handoffs']),('pc',['updates','asking'])): run("INSERT INTO notify_person_targets(id,user,kind,name,endpoint,keys,events,enabled,created) VALUES(?,'u1','push','phone',?,'{}',?,1,1)",id,'https://fcm.googleapis.com/'+id,json.dumps(events)); self.addCleanup(run,'DELETE FROM notify_person_targets WHERE id=?',id)
  run("DELETE FROM meta WHERE key='notify_person_updates'"); got=lambda: {r['id']:json.loads(r['events']) for r in sql("SELECT id,events FROM notify_person_targets WHERE user='u1'")}
  with store.connect() as c: nt._nt_person_updates(c)
  self.assertEqual(got(),dict(pa=['asking','deploys','updates'],pb=['handoffs'],pc=['updates','asking'])); run('UPDATE notify_person_targets SET events=? WHERE id=?','["asking"]','pa')
  with store.connect() as c: nt._nt_person_updates(c)
  self.assertEqual(got()['pa'],['asking'])   # once: who takes it off keeps it off
