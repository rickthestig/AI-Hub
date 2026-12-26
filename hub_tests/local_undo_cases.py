"""Hub 1.266.0 and client aihub-1.98.0: Undo on a computer (hubstore/local_undo.py, hubweb/local_undo_ops.py, client/aihubclient/undo.py and undo_back.py,
docs/undo-on-a-computer.md): the hub hears times and counts and no name; only a signed-in owner, or the person whose computer it is, asks; in place only after
a count and a yes to it; what a computer that is off never took ends by itself; and from an agent's prompt to the files back, with the real client and page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import access, data_rules, local_undo as lu
from hubstore.policy import Forbidden
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['LocalUndoReportTests','LocalUndoAskTests','LocalUndoPeopleTests','LocalUndoEndToEndTests','LocalUndoPageTests']
ROOT=Path(__file__).resolve().parents[1]
F='0123456789ab'
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 for t in ('local_undo','local_undo_folders','local_undo_asks'): run(f'DELETE FROM {t}')
 run("DELETE FROM tasks WHERE kind='undo'")
def told(p,**o): return dict(dict(on=True,days=7,gb=2,remote=True,stopped='',bytes=1000,folders=[dict(id=F,project=p,moments=[dict(n=2,at=2000.5,seen=2100,files=3,bytes=30,whole=True),dict(n=1,at=1000.25,seen=1000,files=2,bytes=20,whole=False)])]),**o)

class _Undo(unittest.TestCase):
 who=None
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.p=store.create_project('Undo '+self.t,'x')['id']; self.addCleanup(self.gone)
 def gone(self):
  if sql('SELECT 1 FROM projects WHERE id=?',self.p): store.project_delete(self.p,confirm=self.p)
 def key(self,name='laptop',report=True,**o):
  k=store.tokens_create(f'{name} {self.t}',*([o.pop('user')] if 'user' in o else []))['id']; self.addCleanup(store.tokens_revoke,k); run('UPDATE tokens SET last_seen=? WHERE id=?',time.time(),k)
  if report: store.undo_report(k,told(self.p,**o))
  return k
 def ask(self,k,how,**a): return lu.local_undo_ask_of(self.who,'Me',k,how,**a)
 def take(self,k): return [t for t in store.tasks_claim(k) if t['kind']=='undo']
 def answer(self,k,text,status='done'):
  [t]=self.take(k); got=store.undo_request(k,t['name']); store.tasks_report(k,t['id'],status,text); return got
 def last(self,k): return next(x for x in lu.local_undo_of(self.who)['computers'] if x['device']==k)['asks'][0]
 def later(self,s): run('UPDATE local_undo_asks SET made=made-?,done=done-?',s,s)

class LocalUndoReportTests(_Undo):
 def test_times_and_counts_and_nothing_else(self):
  k=self.key(report=False); self.assertEqual(lu.local_undo_of(None)['computers'],[]); d=told(self.p,extra='secret.txt'); d['folders'][0].update(path='/home/x/secret'); d['folders'][0]['moments'][0]['name']='secret'
  store.undo_report(k,d); self.assertNotIn('secret',json.dumps(sql('SELECT * FROM local_undo')+sql('SELECT * FROM local_undo_folders')))
  [x]=lu.local_undo_of(None,self.p)['computers']; self.assertEqual([m['n'] for m in x['folders'][0]['moments']],[2,1]); self.assertEqual((x['on'],x['awake'],x['folders'][0]['name']),(True,True,'Undo '+self.t)); self.assertNotIn('person',x)
  [x]=lu.local_undo_of(None)['computers']; self.assertEqual({k:x['folders'][0][k] for k in ('count','first','seen')},dict(count=2,first=1000.25,seen=2100)); self.assertNotIn('moments',x['folders'][0]); self.assertEqual(lu.local_undo_of(None,'other')['computers'],[])
  store.undo_report(k,told(self.p,folders=[])); self.assertEqual(sql('SELECT * FROM local_undo_folders'),[])
 def test_what_is_no_report(self):
  k=self.key(report=False); ok=told(self.p); m=ok['folders'][0]['moments'][0]
  for bad in (None,[],{},dict(ok,days='7'),dict(ok,gb=-1),dict(ok,bytes=True),dict(ok,bytes=float('nan')),dict(ok,folders={}),dict(ok,folders=[1]),dict(ok,folders=[dict(id='/etc',project=self.p,moments=[m])]),dict(ok,folders=[dict(id=F,project=5,moments=[m])]),dict(ok,folders=[dict(id=F,project=self.p,moments=[dict(m,n=0)])]),dict(ok,folders=[dict(id=F,project=self.p,moments=['x'])])):
   with self.assertRaises(ValueError,msg=str(bad)): store.undo_report(k,bad)
  with self.assertRaises(Forbidden): store.undo_report('web',ok)
  self.assertEqual(sql('SELECT * FROM local_undo'),[]); many=[dict(id=f'{i:012x}',project=self.p,moments=[dict(m,n=n) for n in range(1,200)]) for i in range(99)]; store.undo_report(k,told(self.p,folders=many,stopped='odd')); [x]=lu.local_undo_of(None,self.p)['computers']; self.assertEqual((len(x['folders']),len(x['folders'][0]['moments']),x['stopped']),(lu.LU_FOLDERS,lu.LU_MOMENTS,''))
 def test_it_goes_with_the_key_the_project_and_its_days(self):
  k=self.key(); self.ask(k,'off'); store.device_unbind(k); self.assertEqual(sql('SELECT * FROM local_undo')+sql('SELECT * FROM local_undo_asks')+sql("SELECT * FROM tasks WHERE kind='undo'"),[])
  store.undo_report(k,told(self.p)); self.ask(k,'beside',folder=F,moment=2); ex=json.loads(store.project_export(self.p)['content']); self.assertEqual((len(ex['undo_on_computers']),len(ex['undo_requests'])),(1,1)); store.project_delete(self.p,confirm=self.p); self.assertEqual(sql('SELECT * FROM local_undo_folders')+sql('SELECT * FROM local_undo_asks'),[])
  store.undo_report(k,told(self.p)); self.assertEqual(sql('SELECT * FROM local_undo_folders'),[])   # nor does the computer bring a deleted project back into the list
  b=self.key('other',folders=[]); self.ask(b,'off'); self.answer(b,'Undo is off there now.'); self.later(31*86400); self.ask(b,'on'); data_rules.data_rules_tick(force=True); self.assertEqual([r['how'] for r in sql('SELECT how FROM local_undo_asks')],['on'])
  self.assertIn('Requests to bring files back on a computer',[a['what'] for a in store.data_settings()['also']])

class LocalUndoAskTests(_Undo):
 def test_beside(self):
  k=self.key(); a=self.ask(k,'beside',folder=F,moment=2); self.assertEqual((a['state'],a['moment_at'],a['project']),('asked',2000.5,self.p)); [t]=self.take(k); self.assertEqual((t['kind'],t['project'],t['name']),('undo','',a['id']))
  other=self.key('desk'); self.assertRaisesRegex(ValueError,'no such undo request',store.undo_request,other,a['id'])
  self.assertEqual(store.undo_request(k,a['id']),dict(how='beside',folder=F,moment=2,at=2000.5,expect='')); store.tasks_report(k,t['id'],'done','3 files brought back into a new folder.\n'+json.dumps(dict(back=3,cannot=0,left='/home/secret',mark='nope'))); r=self.last(k)
  self.assertEqual((r['state'],r['note'],r['result']),('done','3 files brought back into a new folder.',dict(back=3,cannot=0))); self.assertRaises(ValueError,store.undo_request,k,a['id'])
 def test_in_place_takes_a_count_and_a_yes_to_it(self):
  k=self.key(); f=dict(folder=F,moment=2); place=lambda c,**x: self.ask(k,'place',**dict(f,count=c,**x))
  for c in ('','ur_x'): self.assertRaisesRegex(ValueError,'First let the computer count',place,c)
  a=self.ask(k,'count',**f); self.assertRaisesRegex(ValueError,'First let',place,a['id']); self.answer(k,'2 files go back.\n'+json.dumps(dict(change=2,back=0,mark='ab'*8)))
  self.assertRaisesRegex(ValueError,'First let',self.ask,k,'place',folder=F,moment=1,count=a['id'])   # another moment than the one counted
  other=self.key('desk'); self.assertRaisesRegex(ValueError,'First let',self.ask,other,'place',count=a['id'],**f)
  b=place(a['id']); self.assertEqual(self.answer(k,'2 files back to how they were.\n{"change":2,"before":3}'),dict(how='place',folder=F,moment=2,at=2000.5,expect='ab'*8)); self.assertEqual(self.last(k)['result'],dict(change=2,before=3)); self.assertEqual(b['how'],'place')
  self.later(3601); self.assertRaisesRegex(ValueError,'First let',place,a['id'])   # the count is old by now
  c=self.ask(k,'count',**f); self.answer(k,'x\n{"change":1}'); self.assertRaisesRegex(ValueError,'did not say what would change',place,c['id'])
 def test_a_yes_is_not_carried_out_days_later(self):
  k=self.key(); f=dict(folder=F,moment=2); a=self.ask(k,'count',**f); self.answer(k,'x\n'+json.dumps(dict(change=2,mark='ab'*8))); self.ask(k,'place',count=a['id'],**f); [t]=self.take(k); self.later(3601)
  self.assertRaisesRegex(ValueError,'more than an hour old',store.undo_request,k,t['name']); store.tasks_report(k,t['id'],'failed','That yes is more than an hour old'); self.assertEqual(self.last(k)['state'],'failed')
  for how,waits in (('count',3601),('beside',7*86400+1)):
   self.ask(k,how,**f); self.later(waits-60); self.assertEqual(self.last(k)['state'],'asked'); self.later(120); r=self.last(k); self.assertEqual(r['state'],'failed'); self.assertIn('did not take it within',r['note']); self.assertEqual(self.take(k),[])
 def test_one_at_a_time_and_a_second_press(self):
  k=self.key(); a=self.ask(k,'beside',folder=F,moment=2); self.assertEqual(self.ask(k,'beside',folder=F,moment=2)['id'],a['id']); self.assertEqual(len(sql("SELECT * FROM tasks WHERE kind='undo'")),1)
  self.assertRaisesRegex(ValueError,'another undo request',self.ask,k,'clear'); self.assertEqual(lu.local_undo_cancel_of(None,a['id']),dict(cancelled=True)); self.assertEqual(self.last(k)['note'],'Taken back'); self.assertEqual(self.take(k),[]); self.assertRaisesRegex(ValueError,'is over',lu.local_undo_cancel_of,None,a['id'])
  b=self.ask(k,'clear'); self.take(k); self.assertRaisesRegex(ValueError,'at work on it already',lu.local_undo_cancel_of,None,b['id'])
 def test_what_is_refused(self):
  k=self.key(); bare=self.key('bare',report=False)
  for a in (dict(k=k,how='wipe'),dict(k=k,how='beside',folder=F,moment=9),dict(k=k,how='beside',folder='x',moment=2),dict(k=k,how='count',folder=None,moment=None),dict(k=bare,how='on'),dict(k='nobody',how='on'),dict(k=None,how='on')): self.assertRaises(ValueError,self.ask,a.pop('k'),a.pop('how'),**a)
  store.undo_report(k,told(self.p,remote=False)); self.assertRaisesRegex(ValueError,'undo_remote',self.ask,k,'on'); self.assertEqual(sql("SELECT * FROM tasks WHERE kind='undo'"),[])
 def test_a_restricted_key_the_stop_switch_and_an_older_client(self):
  k=self.key(); store.device_restrict(k,True); self.ask(k,'off'); store.agents_stop('pause'); self.addCleanup(store.agents_resume)
  self.assertEqual(self.take(k),[]); store.agents_resume(); self.answer(k,'Undo is off there now.'); self.assertEqual(self.last(k)['state'],'done')
  self.ask(k,'on'); [t]=self.take(k); store.tasks_report(k,t['id'],'skipped','This device has no local folder for the project (agent.json)'); self.assertIn('older AI Hub client',self.last(k)['note'])

class LocalUndoPeopleTests(AdminBase):
 key=_Undo.key
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_a_project_the_key_may_not_read_is_neither_kept_nor_named(self):
  ann=self.session('ann-'+self.t); ua=self.person('ann-'+self.t); k=self.key('annlap',report=False,user=ua); p=store.create_project('Quiet '+self.t,'x')['id']; seen=lambda: (json.dumps(self.me(ann,'me_local_undo').json()),[x['device'] for x in self.admin('local_undo',project_id=p)['computers']])
  store.undo_report(k,told(p)); page,there=seen(); self.assertNotIn('Quiet',page); self.assertNotIn(p,page); self.assertEqual((there,sql('SELECT * FROM local_undo_folders')),([],[]))
  store.project_member_set(p,ua,'viewer'); store.undo_report(k,told(p)); page,there=seen(); self.assertIn('Quiet',page); self.assertEqual(there,[k])
  store.project_member_set(p,ua,''); store.project_rename(p,'Quiet plans '+self.t); page,there=seen(); self.assertNotIn('Quiet',page); self.assertEqual(there,[])   # taken out since, before the computer says anything again
  self.assertEqual(self.me(ann,'me_local_undo_ask',device=k,how='beside',folder=F,moment=2).status_code,400)
  r=self.key('box',report=False); store.device_restrict(r,True); store.undo_report(r,told(p)); self.assertEqual(sql('SELECT * FROM local_undo_folders WHERE device=?',r),[]); store.access_grant(p,r); store.undo_report(r,told(p)); self.assertEqual(len(sql('SELECT * FROM local_undo_folders WHERE device=?',r)),1)
 def test_each_their_own_and_owners_all(self):
  ann,bob=(self.session(x+'-'+self.t) for x in ('ann','bob')); ua,ub=(self.person(x+'-'+self.t) for x in ('ann','bob')); own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor')
  for u in (ua,ub): store.project_member_set(self.p,u,'member')
  a,b,h=self.key('annlap',user=ua),self.key('boblap',user=ub),self.key('hubbox'); names=lambda r: {x['device'] for x in r['computers']}
  self.assertEqual(names(self.me(ann,'me_local_undo').json()),{a}); self.assertEqual(names(self.admin('local_undo')),{a,b,h}); self.assertEqual(names(self.me(own,'local_undo',project_id=self.p).json()),{a,b,h}); self.assertTrue(next(x for x in self.admin('local_undo')['computers'] if x['device']==a)['person'])
  for who in (sec,aud,ann):
   for op,args in (('local_undo',{}),('local_undo_ask',dict(device=a,how='off')),('local_undo_cancel',dict(id='x'))): self.assertIn(self.me(who,op,**args).status_code,(400,403),op)
  self.assertEqual(self.me(bob,'me_local_undo_ask',device=a,how='clear').status_code,400); r=self.me(ann,'me_local_undo_ask',device=a,how='beside',folder=F,moment=2); self.assertEqual(r.status_code,200,r.text); self.assertEqual(self.me(bob,'me_local_undo_cancel',id=r.json()['id']).status_code,400); self.assertEqual(self.me(ann,'me_local_undo_cancel',id=r.json()['id']).status_code,200)
  self.assertEqual(self.me(own,'local_undo_ask',device=b,how='off').status_code,200); self.assertTrue(store.audit_trail_list(op='local_undo_ask',limit=5)['entries'])
  ex=json.loads(self.admin('person_export',user=ua)['content']); self.assertEqual((len(ex['undo_on_computers']),len(ex['undo_requests'])),(1,1)); self.admin('person_offboard',id=ua,confirm=True); self.assertNotIn(a,[r['device'] for r in sql('SELECT device FROM local_undo')])
 def test_no_key_may_ask(self):
  self.assertLessEqual({'local_undo','local_undo_ask','local_undo_cancel'},set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse({'local_undo','local_undo_ask','local_undo_cancel','me_local_undo_ask'}&set(operations.DEVICE)); self.assertFalse(any({'local_undo','local_undo_ask'}&set(ops) for ops in store.ROLE_OPS.values()))
  self.assertLessEqual({'undo_report','undo_request'},set(operations.DEVICE)&self.server.COMPUTER_ONLY&access.READ_OPS); self.assertIn('me_local_undo',access.READ_OPS&sso_ops.PERSON_READS); self.assertNotIn('me_local_undo_ask',access.READ_OPS)
  from hubweb.audit_web import kind_of; self.assertEqual([kind_of(x) for x in ('undo_report','undo_request','local_undo','me_local_undo','local_undo_ask','me_local_undo_ask','local_undo_cancel')],['checkin','checkin','read','read','change','change','change'])
  import hubweb.mcp_tools as mt; self.assertNotIn('local_undo',Path(mt.__file__).read_text(encoding='utf-8')); self.assertNotIn('undo_report',Path(mt.__file__).read_text(encoding='utf-8'))

LAUNCH='''import json, sys
box=json.loads(sys.argv[1]); sys.path.insert(0,box['client']); sys.argv=['aihub.py','--config',box['config'],*sys.argv[2:]]
import aihub
from aihubclient import undo
aihub.CLIENT='aihub-1.98.0'; aihub.fingerprint=lambda: box['fingerprint']; undo.low=lambda place: False
aihub.main()
'''
@unittest.skipIf(os.name=='nt','a POSIX home')
class LocalUndoEndToEndTests(_Undo):
 """The real client with its real hook and receiver, a real server over HTTP, and (where node is) the real page scripts."""
 def test_from_an_agents_prompt_to_the_files_back(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  url=hub_here(self,remote); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); (tmp/'launch.py').write_text(LAUNCH); key=store.tokens_create('laptop '+self.t); self.addCleanup(store.tokens_revoke,key['id']); k=key['id']
  home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token'],enrolled=1))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='off'),handoffs=dict(mode='off'),alerts=dict(mode='off'))))
  env={x:v for x,v in os.environ.items() if not x.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG','http','HTTP'))}; env.update(HOME=str(home),PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',NO_PROXY='127.0.0.1'); box=json.dumps(dict(client=str(ROOT/'client'),config=str(conf/'config.json'),fingerprint=(k*4)[:64]))
  work=home/'secret-shop'; (work/'.aihub').mkdir(parents=True); (work/'.aihub'/'state.json').write_text(json.dumps(dict(project=self.p,revision=0,manifest={}))); (work/'keep.py').write_text('one'); (work/'.env').write_text('KEY=words-nobody-hears')
  def do(*argv,stdin=''):
   r=subprocess.run([sys.executable,str(tmp/'launch.py'),box,*argv],cwd=str(work),env=env,capture_output=True,text=True,timeout=120,input=stdin); self.assertEqual(r.returncode,0,r.stdout+r.stderr); return r.stdout
  self.assertEqual(do('hook','claude-prompt',stdin=json.dumps(dict(cwd=str(work),session_id='s1',prompt='tidy up'))),''); (work/'keep.py').write_text('broken'); (work/'.env').unlink(); (work/'new.txt').write_text('n')   # an agent at work, nothing of it saved on the hub
  do('agent','--once'); [x]=lu.local_undo_of(None,self.p)['computers']; self.assertEqual((x['folders'][0]['moments'][0]['files'],x['on']),(2,True)); f=dict(folder=x['folders'][0]['id'],moment=x['folders'][0]['moments'][0]['n'])
  def page(step):
   if not shutil.which('node'): return False
   r=subprocess.run(['node',str(ROOT/'portal_tests'/'local_undo_live.js'),url,step,json.dumps(dict(project=self.p,device=k))],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,step+': '+r.stderr[-3000:]+r.stdout[-500:]); return True
  if not page('beside'): self.ask(k,'beside',**f)
  do('agent','--once'); [there]=home.glob('secret-shop-undo-*'); self.assertEqual((there/'.env').read_text(),'KEY=words-nobody-hears'); self.assertEqual((work/'keep.py').read_text(),'broken')
  if not page('count'): self.ask(k,'count',**f)
  do('agent','--once'); a=self.last(k); self.assertEqual({n:a['result'][n] for n in ('change','back','new')},dict(change=1,back=1,new=1)); self.assertEqual((work/'keep.py').read_text(),'broken')
  if not page('place'): self.ask(k,'place',count=a['id'],**f)
  do('agent','--once'); self.assertEqual(((work/'keep.py').read_text(),(work/'.env').read_text(),(work/'new.txt').read_text()),('one','KEY=words-nobody-hears','n')); self.assertEqual(self.last(k)['state'],'done',self.last(k)); page('after')
  self.assertIn('before an undo',do('undo')); self.ask(k,'clear'); do('agent','--once'); self.assertIn('2 moments deleted',self.last(k)['note']); self.ask(k,'off'); do('agent','--once'); self.assertFalse(lu.local_undo_of(None)['computers'][0]['on'])
  everything=json.dumps([sql(f'SELECT * FROM {t}') for t in ('local_undo','local_undo_folders','local_undo_asks','tasks','task_logs','audit','audit_trail')],default=str)
  for word in ('secret-shop','keep.py','words-nobody','.env',str(home)): self.assertNotIn(word,everything)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class LocalUndoPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'local_undo_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('local-undo.js: ok',r.stdout)
