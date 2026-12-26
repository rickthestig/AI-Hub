"""Hub 1.277.0 and client aihub-1.99.0: Not saved yet (hubstore/unsaved.py, hubweb/unsaved_ops.py, client/aihubclient/unsaved.py, docs/not-saved-yet.md): the hub
hears counts and ages and no file's name; only a signed-in owner, or the person whose computer it is, has a folder saved; what a computer that is off never took
ends by itself; an agent hears of unsaved work on another computer; and from a changed file to a saved revision with the real client, server and page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import access, briefing, data_rules, unsaved as uns
from hubstore.policy import Forbidden
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['UnsavedReportTests','UnsavedSaveTests','UnsavedAgentTests','UnsavedPeopleTests','UnsavedEndToEndTests','UnsavedPageTests']
ROOT=Path(__file__).resolve().parents[1]
F='0123456789ab'
TABLES=('unsaved_computers','unsaved_folders','unsaved_asks')
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 for t in TABLES: run(f'DELETE FROM {t}')
 run("DELETE FROM tasks WHERE kind='save_here'"); run("DELETE FROM meta WHERE key='unsaved_hours'")
def said(p,**o): return dict(dict(id=F,name='shop',project=p,**dict(revision=0,changed=6,added=0,deleted=0,clash=0,age=3600,busy=False,part=False)),**o)
def told(*folders,**o): return dict(dict(on=True,save=True,folders=list(folders)),**o)

class _Unsaved(unittest.TestCase):
 who=None
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.p=store.create_project('Shop '+self.t,'x')['id']; self.addCleanup(self.gone)
 def gone(self):
  if sql('SELECT 1 FROM projects WHERE id=?',self.p): store.project_delete(self.p,confirm=self.p)
 def key(self,name='laptop',report=True,**o):
  k=store.tokens_create(f'{name} {self.t}',*([o.pop('user')] if 'user' in o else []))['id']; self.addCleanup(store.tokens_revoke,k); run('UPDATE tokens SET last_seen=?,fingerprint=? WHERE id=?',time.time(),(k*4)[:64],k)
  if report: store.unsaved_report(k,told(said(self.p,**o)))
  return k
 def rows(self,p=''): return uns.unsaved_of(self.who,p)['folders']
 def row(self,k): return next(x for x in self.rows() if x['device']==k)
 def ask(self,k,**a): return uns.unsaved_save_of(self.who,'Me',k,F,**a)
 def take(self,k): return [t for t in store.tasks_claim(k) if t['kind']=='save_here']
 def answer(self,k,text,status='done'):
  [t]=self.take(k); got=store.unsaved_request(k,t['name']); store.tasks_report(k,t['id'],status,text); return got

class UnsavedReportTests(_Unsaved):
 def test_counts_and_ages_and_nothing_else(self):
  k=self.key(report=False); f=said(self.p,files=['secret.txt'],path='/home/x/secret'); self.assertEqual(store.unsaved_report(k,told(f,extra='secret')),dict(want=True)); self.assertNotIn('secret',json.dumps([sql(f'SELECT * FROM {t}') for t in TABLES]))
  [x]=self.rows(self.p); self.assertEqual({n:x[n] for n in ('changed','added','deleted','clash','revision','behind','folder_name','awake','busy','late')},dict(changed=6,added=0,deleted=0,clash=0,revision=0,behind=0,folder_name='shop',awake=True,busy=False,late=False)); self.assertLess(abs(x['since']-(time.time()-3600)),30); self.assertNotIn('person',x)
  store.checkpoint(self.p,0,'a',files={'a.txt':'YQ=='}); self.assertEqual(self.rows(self.p)[0]['behind'],1); store.unsaved_report(k,told(said(self.p,changed=0,age=500))); self.assertIsNone(self.rows(self.p)[0]['since']); store.unsaved_report(k,told()); self.assertEqual(self.rows(),[])
 def test_a_wrong_clock_a_hostile_name_and_two_folders(self):
  k=self.key(age=10**9); self.assertLess(self.row(k)['since'],time.time()-9e8); bad='a'+chr(0x202e)+chr(27)+'[31mb\n<b>password=hunter2hunter2 '+'x'*300; store.unsaved_report(k,told(said(self.p,name=bad),dict(said(self.p,changed=1),id='f'*12,name='copy')))
  xs=self.rows(self.p); self.assertEqual(len(xs),2); n=next(x['folder_name'] for x in xs if x['changed']==6); self.assertLessEqual(len(n),120); self.assertNotIn(chr(0x202e),n); self.assertNotIn('\n',n); self.assertNotIn('hunter2hunter2',n)
 def test_what_is_no_report(self):
  k=self.key(report=False); f=said(self.p)
  for bad in (None,[],dict(),told(1),told(dict(f,id='/etc')),told(dict(f,project=5)),told(dict(f,changed=-1)),told(dict(f,changed=True)),told(dict(f,age=float('nan'))),told(dict(f,revision='4')),told(f,only=True)): self.assertRaises(ValueError,store.unsaved_report,k,bad)
  self.assertRaises(Forbidden,store.unsaved_report,'web',told(f)); self.assertEqual(sql('SELECT * FROM unsaved_computers'),[]); store.unsaved_report(k,told(*[dict(f,id=f'{i:012x}') for i in range(99)])); self.assertEqual(len(self.rows()),uns.UNS_FOLDERS)
 def test_one_folder_alone_and_two_computers_at_once(self):
  k=self.key(); b=self.key('desk'); store.unsaved_report(k,told(said(self.p),dict(said(self.p),id='f'*12))); store.unsaved_report(k,told(said(self.p,changed=0,revision=3),only=True)); self.assertEqual(sorted((x['changed'],x['revision']) for x in self.rows() if x['device']==k),[(0,3),(6,0)]); self.assertEqual(self.row(b)['changed'],6)
 def test_off_here_and_there(self):
  k=self.key(); uns.unsaved_switch_of(None,k,False); self.assertEqual(self.rows(),[]); self.assertEqual(store.unsaved_report(k,told(said(self.p))),dict(want=False)); self.assertEqual((self.rows(),uns.unsaved_of(None)['computers'][0]['on']),([],False))
  uns.unsaved_switch_of(None,k,True); self.assertEqual(store.unsaved_report(k,told(said(self.p))),dict(want=True)); self.assertEqual(len(self.rows()),1); self.assertEqual(store.unsaved_report(k,told(said(self.p),on=False)),dict(want=True)); self.assertEqual((self.rows(),uns.unsaved_of(None)['computers'][0]['refuses']),([],True)); self.assertRaises(ValueError,uns.unsaved_switch_of,None,'nobody',True)
 def test_which_computers_say_nothing(self):
  k=self.key('old',report=False); quiet=lambda: [(x['device'],x['why']) for x in uns.unsaved_of(None,self.p)['quiet']]; self.assertEqual(quiet(),[]); run('INSERT INTO homes VALUES(?,?)',self.p,k); self.assertEqual(quiet(),[(k,'old')])
  run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client='aihub-1.99.0')),k); self.assertEqual(quiet(),[(k,'waits')]); store.unsaved_report(k,told(on=False)); self.assertEqual(quiet(),[(k,'refuses')]); uns.unsaved_switch_of(None,k,False); self.assertEqual(quiet(),[(k,'off')]); uns.unsaved_switch_of(None,k,True); store.unsaved_report(k,told()); self.assertEqual(quiet(),[]); store.unsaved_report(k,told(said(self.p))); self.assertEqual(quiet(),[])
 def test_home_says_it_after_its_hours(self):
  k=self.key(age=25*3600); self.assertTrue(self.row(k)['late']); uns.unsaved_hours_put(72); self.assertFalse(self.row(k)['late']); uns.unsaved_hours_put(0); self.assertFalse(self.row(k)['late']); self.assertEqual(uns.unsaved_of(None)['hours'],0)
  for bad in (5,True,'24',None): self.assertRaises(ValueError,uns.unsaved_hours_put,bad)
 def test_it_goes_with_the_key_the_project_and_its_days(self):
  k=self.key(); self.ask(k); store.device_unbind(k); self.assertEqual([sql(f'SELECT * FROM {t}') for t in TABLES]+[sql("SELECT * FROM tasks WHERE kind='save_here'")],[[]]*4)
  store.unsaved_report(k,told(said(self.p))); self.ask(k); ex=json.loads(store.project_export(self.p)['content']); self.assertEqual((len(ex['not_saved_yet']),len(ex['save_requests'])),(1,1)); store.project_delete(self.p,confirm=self.p); self.assertEqual(sql('SELECT * FROM unsaved_folders')+sql('SELECT * FROM unsaved_asks'),[])
  store.unsaved_report(k,told(said(self.p))); self.assertEqual(sql('SELECT * FROM unsaved_folders'),[]); run("INSERT INTO unsaved_asks(id,device,folder,project,anyway,task,state,note,by_name,made,done) VALUES('o',?,'f','',0,'','done','','',1,1)",k); data_rules.data_rules_tick(force=True); self.assertEqual(sql('SELECT * FROM unsaved_asks'),[]); self.assertIn('Requests to save a project folder on a computer',[a['what'] for a in store.data_settings()['also']])

class UnsavedSaveTests(_Unsaved):
 def test_asked_taken_and_said(self):
  k=self.key(); a=self.ask(k); self.assertEqual(a['state'],'asked'); self.assertEqual(self.ask(k)['id'],a['id']); self.assertEqual(len(sql("SELECT * FROM tasks WHERE kind='save_here'")),1); other=self.key('desk'); self.assertRaises(ValueError,store.unsaved_request,other,a['id']); self.assertRaises(ValueError,store.unsaved_request,k,a['id'])
  self.assertEqual(self.answer(k,'Saved as revision 41.\n{"revision":41,"waiting":0,"left":"/home/x"}'),dict(folder=F,project=self.p,anyway=False)); r=self.row(k)['ask']; self.assertEqual((r['state'],r['note'],r['revision'],r['by']),('done','Saved as revision 41.',41,'Me')); self.assertRaises(ValueError,store.unsaved_request,k,a['id'])
 def test_an_agent_at_work_and_anyway(self):
  k=self.key(); self.ask(k); self.answer(k,'An agent is still working there, so nothing was saved.\n{"busy":1}','failed'); self.assertEqual(self.row(k)['ask']['state'],'working'); self.ask(k,anyway=True); self.assertTrue(self.answer(k,'Saved as revision 2.')['anyway'])
 def test_a_computer_that_is_off(self):
  k=self.key(); a=self.ask(k); run('UPDATE tokens SET last_seen=? WHERE id=?',time.time()-9000,k); x=self.row(k); self.assertEqual((x['awake'],x['ask']['state']),(False,'asked')); self.assertEqual(uns.unsaved_cancel_of(None,a['id']),dict(cancelled=True)); self.assertEqual(self.take(k),[]); self.assertEqual(self.row(k)['ask']['note'],'Taken back'); self.assertRaises(ValueError,uns.unsaved_cancel_of,None,a['id'])
  b=self.ask(k); run('UPDATE unsaved_asks SET made=made-?',7*86400+1); self.assertIn('did not take it within 7 days',self.row(k)['ask']['note']); self.assertEqual(self.take(k),[]); c=self.ask(k); self.assertNotEqual(b['id'],c['id']); self.take(k); self.assertRaisesRegex(ValueError,'at work on it already',uns.unsaved_cancel_of,None,c['id'])
 def test_what_is_refused(self):
  k=self.key(); self.assertRaises(ValueError,uns.unsaved_save_of,None,'Me',k,'x'); self.assertRaises(ValueError,uns.unsaved_save_of,None,'Me',None,F); store.unsaved_report(k,told(said(self.p),save=False)); self.assertRaisesRegex(ValueError,'remote_save',self.ask,k); self.assertEqual(sql("SELECT * FROM tasks WHERE kind='save_here'"),[])
 def test_a_restricted_key_an_older_client_and_a_failure_that_is_no_alarm(self):
  k=self.key(); store.device_restrict(k,True); self.assertRaisesRegex(ValueError,'does not have this folder',self.ask,k); store.access_grant(self.p,k); store.unsaved_report(k,told(said(self.p))); self.ask(k); self.answer(k,'Unknown task kind save_here','skipped'); self.assertIn('older AI Hub client',self.row(k)['ask']['note'])
  self.ask(k); self.answer(k,'A secret is in a.txt'+chr(27)+'[31m','failed'); self.assertEqual(self.row(k)['ask']['note'],'A secret is in a.txt [31m'); self.assertFalse([x for x in store.audit_trail_list(limit=20)['entries'] if 'save_here' in json.dumps(x)])

class UnsavedAgentTests(_Unsaved):
 def test_a_handoff_and_a_brief(self):
  k=self.key(age=7200,revision=0); store.checkpoint(self.p,0,'a',files={'a.txt':'YQ=='}); d=self.key('desk',changed=0)
  h=store.handoff_create('web',self.p,d,'go on please')['id']; got=store.handoff_claim(d,h)['note']; self.assertRegex(got,r'^\(From the AI Hub: Not saved to the hub yet in this project: 6 files on laptop .* since \d{4}-\d\d-\d\d \d\d:\d\d UTC \(it stands at revision 0, 1 behind\)\. .*\)\n\ngo on please$'); self.assertEqual(sql('SELECT note FROM handoffs WHERE id=?',h)[0]['note'],'go on please')
  h=store.handoff_create('web',self.p,k,'x')['id']; self.assertEqual(store.handoff_claim(k,h)['note'],'x','its own folder is no news to it'); b=store.brief_me(self.p,'fix the shop')['brief']; self.assertIn('Work that is not saved yet',b); self.assertIn('6 files on laptop',b); store.unsaved_report(k,told(said(self.p,changed=0))); self.assertNotIn('not saved yet',store.brief_me(self.p,'x')['brief'])
 def test_two_clients_of_one_computer(self):
  k=self.key(); d=self.key('desk',changed=0); run('UPDATE tokens SET fingerprint=(SELECT fingerprint FROM tokens WHERE id=?) WHERE id=?',k,d)
  with store.connect() as c: self.assertEqual(uns._uns_said(c,self.p,d),'')
 def test_a_prompt_of_a_board_task(self):
  k=self.key(); d=self.key('desk',changed=0); h='ph_'+self.t; now=time.time(); row=dict(id=h,prompt='Do the work'); real=store.connect
  run("INSERT INTO board_tasks(id,project,title,kind,status,stage,handoff,created,updated) VALUES(?,?,'x','task','underway','work',?,?,?)",'bt_'+self.t,self.p,h,now,now); self.addCleanup(run,'DELETE FROM board_tasks WHERE id=?','bt_'+self.t)
  with real() as c: uns.uns_claim(c,row,d)
  self.assertRegex(row['prompt'],r'^Do the work\n\n--- from the AI Hub, beside the message above ---\nNot saved to the hub yet in this project: 6 files on laptop'); same=dict(id=h,prompt='Do the work')
  with real() as c: uns.uns_claim(c,same,k)
  self.assertEqual(same['prompt'],'Do the work'); run("UPDATE board_tasks SET stage='review' WHERE handoff=?",h); other=dict(id=h,prompt='Review it')
  with real() as c: uns.uns_claim(c,other,d); uns.uns_claim(c,dict(id=None),d)
  self.assertEqual(other['prompt'],'Review it')

class UnsavedPeopleTests(AdminBase):
 key=_Unsaved.key
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_each_their_own_and_owners_all(self):
  ann,bob=(self.session(x+'-'+self.t) for x in ('ann','bob')); ua,ub=(self.person(x+'-'+self.t) for x in ('ann','bob')); own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor')
  for u in (ua,ub): store.project_member_set(self.p,u,'member')
  a,b,h=self.key('annlap',user=ua),self.key('boblap',user=ub),self.key('hubbox'); names=lambda r: {x['device'] for x in r['folders']}
  self.assertEqual(names(self.me(ann,'me_unsaved').json()),{a}); self.assertEqual(names(self.admin('unsaved_list')),{a,b,h}); self.assertEqual(names(self.me(own,'unsaved_list',project_id=self.p).json()),{a,b,h}); self.assertTrue(next(x for x in self.admin('unsaved_list')['folders'] if x['device']==a)['person']); self.assertEqual([c['device'] for c in self.me(ann,'me_unsaved').json()['computers']],[a])
  for who in (sec,aud,ann):
   for op,args in (('unsaved_list',{}),('unsaved_save',dict(device=a,folder=F)),('unsaved_cancel',dict(id='x')),('unsaved_switch',dict(device=a,on=False)),('unsaved_hours_set',dict(hours=0))): self.assertIn(self.me(who,op,**args).status_code,(400,403),op)
  self.assertEqual(self.me(bob,'me_unsaved_save',device=a,folder=F).status_code,400); self.assertEqual(self.me(bob,'me_unsaved_switch',device=a,on=False).status_code,400); r=self.me(ann,'me_unsaved_save',device=a,folder=F); self.assertEqual(r.status_code,200,r.text); self.assertEqual(self.me(bob,'me_unsaved_cancel',id=r.json()['id']).status_code,400); self.assertEqual(self.me(ann,'me_unsaved_cancel',id=r.json()['id']).status_code,200); self.assertEqual(self.me(ann,'me_unsaved_switch',device=a,on=False).json(),dict(device=a,on=False))
  self.assertEqual(self.me(own,'unsaved_save',device=b,folder=F).status_code,200); self.assertTrue(store.audit_trail_list(op='unsaved_save',limit=5)['entries'])
  with store.connect() as c: self.assertEqual((uns._uns_said(c,self.p,a),uns._uns_said(c,self.p)),('',''))   # neither Bob's nor the hub's own computers are Ann's to hear of
  a2=self.key('annpad',user=ua,changed=0); store.unsaved_report(b,told(said(self.p)))
  with store.connect() as c: self.assertEqual(uns._uns_said(c,self.p,a2),'')
  self.me(ann,'me_unsaved_switch',device=a,on=True); store.unsaved_report(a,told(said(self.p)))
  with store.connect() as c: line=uns._uns_said(c,self.p,a2)
  self.assertIn('annlap',line); self.assertNotIn('boblap',line); self.assertNotIn('hubbox',line)
 def test_a_project_the_key_may_not_read(self):
  ann=self.session('ann-'+self.t); ua=self.person('ann-'+self.t); k=self.key('annlap',report=False,user=ua); p=store.create_project('Quiet '+self.t,'x')['id']; store.unsaved_report(k,told(said(p))); self.assertEqual(sql('SELECT * FROM unsaved_folders'),[]); store.project_member_set(p,ua,'viewer'); store.unsaved_report(k,told(said(p))); self.assertIn('Quiet',self.me(ann,'me_unsaved').text)
  store.project_member_set(p,ua,''); self.assertNotIn('Quiet',self.me(ann,'me_unsaved').text); self.assertEqual(self.me(ann,'me_unsaved_save',device=k,folder=F).status_code,400)
 def test_no_key_may_ask(self):
  ops={'unsaved_list','unsaved_save','unsaved_cancel','unsaved_switch','unsaved_hours_set'}; self.assertLessEqual(ops,set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse((ops|{'me_unsaved_save'})&set(operations.DEVICE)); self.assertFalse(any(ops&set(x) for x in store.ROLE_OPS.values()))
  self.assertLessEqual({'unsaved_report','unsaved_request'},set(operations.DEVICE)&self.server.COMPUTER_ONLY&access.READ_OPS); self.assertIn('me_unsaved',access.READ_OPS&sso_ops.PERSON_READS); self.assertNotIn('me_unsaved_save',access.READ_OPS)
  from hubweb.audit_web import kind_of; self.assertEqual([kind_of(x) for x in ('unsaved_report','unsaved_request','unsaved_list','me_unsaved','unsaved_save','me_unsaved_save')],['checkin','checkin','read','read','change','change'])

LAUNCH='''import json, sys
box=json.loads(sys.argv[1]); sys.path.insert(0,box['client']); sys.argv=['aihub.py','--config',box['config'],*sys.argv[2:]]
import aihub
from aihubclient import undo
aihub.CLIENT='aihub-1.99.0'; aihub.fingerprint=lambda: box['fingerprint']; undo.low=lambda place: False
aihub.main()
'''
@unittest.skipIf(os.name=='nt','a POSIX home')
class UnsavedEndToEndTests(_Unsaved):
 """The real client with its receiver, a real server over HTTP, and (where node is) the real page scripts."""
 def test_from_a_changed_file_to_a_saved_revision(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  url=hub_here(self,remote); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); (tmp/'launch.py').write_text(LAUNCH); key=store.tokens_create('laptop '+self.t); self.addCleanup(store.tokens_revoke,key['id']); k=key['id']
  home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); work=home/'work'/'shop'; (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token'],enrolled=1))); (conf/'agent.json').write_text(json.dumps(dict(projects={self.p:dict(dir=str(work))},tasks=dict(mode='off'),handoffs=dict(mode='off'),alerts=dict(mode='off'))))
  env={x:v for x,v in os.environ.items() if not x.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG','http','HTTP'))}; env.update(HOME=str(home),PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',NO_PROXY='127.0.0.1'); box=json.dumps(dict(client=str(ROOT/'client'),config=str(conf/'config.json'),fingerprint=(k*4)[:64]))
  (work/'.aihub').mkdir(parents=True); (work/'.aihub'/'state.json').write_text(json.dumps(dict(project=self.p,revision=0,manifest={}))); (work/'hidden-name.py').write_text('one'); (work/'.env').write_text('KEY=words-nobody-hears')
  def do(*argv):
   r=subprocess.run([sys.executable,str(tmp/'launch.py'),box,*argv],cwd=str(work),env=env,capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr); return r.stdout+r.stderr
  def page(step):
   if not shutil.which('node'): return False
   r=subprocess.run(['node',str(ROOT/'portal_tests'/'unsaved_live.js'),url,step,json.dumps(dict(project=self.p))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,step+': '+r.stderr[-3000:]+r.stdout[-500:]); return True
  ask=lambda **a: uns.unsaved_save_of(None,'Me',k,self.rows(self.p)[0]['folder'],**a)
  do('agent','--once'); [x]=self.rows(self.p); self.assertEqual((x['added'],x['changed'],x['revision'],x['folder_name']),(1,0,0,'shop'))
  everything=json.dumps([sql(f'SELECT * FROM {t}') for t in (*TABLES,'tasks','task_logs','audit','audit_trail')],default=str)
  for word in ('hidden-name','words-nobody',str(home)): self.assertNotIn(word,everything)
  if not page('save'): ask()
  (work/'.aihub'/'agent-status.json').write_text('{"claude:s1":"working"}'); do('agent','--once'); self.assertEqual(self.row(k)['ask']['state'],'working'); self.assertEqual(sql('SELECT revision FROM projects WHERE id=?',self.p)[0]['revision'],0)
  if not page('anyway'): ask(anyway=True)
  do('agent','--once'); x=self.row(k); self.assertEqual((x['ask']['state'],x['ask']['note'],x['revision'],x['added'],x['behind']),('done','Saved as revision 1.',1,0,0),x); self.assertEqual(store.get_project(self.p)['checkpoint']['summary'],'Saved from the portal'); page('after')
  store.checkpoint(self.p,1,'elsewhere',files={'b.txt':'Yg=='}); (work/'c.txt').write_text('c'); do('unsaved'); ask(anyway=True) if self.rows(self.p) else None; do('agent','--once'); self.assertEqual((sorted(store.get_project(self.p)['manifest']),(work/'b.txt').read_text()),(['b.txt','c.txt','hidden-name.py'],'b'))
  uns.unsaved_switch_of(None,k,False); do('agent','--once'); self.assertEqual(self.rows(),[]); self.assertIn('Told to the hub',do('unsaved'))

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class UnsavedPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'unsaved_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('unsaved.js: ok',r.stdout)
