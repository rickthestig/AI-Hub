"""Which conversation each computer's agents carry on next (hub 1.70.0, hubstore/conversations.py; client aihub-1.31.0,
client/aihubclient/conversations.py): the client reports it without the transcript, the portal lists it and its Start fresh makes the next
pickup start a new conversation; people see and reset only their own computers' on a hub for more than one person."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
from hub_tests.fixtures import client
from hub_tests.teamwork_users_cases import single
import store
from hubstore import access as _access, admins as _admins, conversations as _conv
from hubstore.policy import Forbidden
from hubweb import operations, sso_ops
__all__=['ConversationStoreTests','ConversationPeopleTests','ConversationClientTests']

def _fp(): return sha(os.urandom(8))
def _bind(device_id,fingerprint):
 with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,enrolled=? WHERE id=?',(fingerprint,time.time(),device_id))
def _row(agent='claude',project='',**kw):
 now=time.time()
 return dict(dict(project=project,agent=agent,ref='a1b2c3d4e5f6',folder='',at=now-60,until=now+14*86400,title='Fix the login page'),**kw)

class ConversationStoreTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Conv '+self.t)['id']; self.q=store.create_project('Conv other '+self.t)['id']
  k=store.tokens_create('conv pc '+self.t); self.key,self.auth=k['id'],{'Authorization':'Bearer '+k['token']}
  self.fp=_fp(); _bind(self.key,self.fp); self.pc='pc-'+self.fp[:12]
  self.auth['X-AIHub-Fingerprint']=self.fp
 def mine(self): return [r for r in store.conversations_list() if r['device']==self.key]
 def test_the_operations_are_wired_for_the_right_callers(self):
  self.assertIn('conversations_report',operations.DEVICE); self.assertNotIn('conversations_report',operations.ADMIN)
  self.assertIn('conversations_list',operations.ADMIN); self.assertIn('conversation_fresh',operations.ADMIN)
  self.assertNotIn('conversations_list',operations.OPS); self.assertNotIn('conversation_fresh',operations.OPS)   # no agent reads another computer's
  self.assertIn('conversations_list',operations.UNAUDITED); self.assertNotIn('conversation_fresh',operations.UNAUDITED)
  self.assertIn('conversations_list',_admins.ROLE_OPS['auditor']); self.assertNotIn('conversation_fresh',_admins.ROLE_OPS['auditor'])
  self.assertIn('conversation_fresh',_admins.ROLE_OPS['security']); self.assertNotIn('conversation_fresh',_admins.ROLE_OPS['people'])
  self.assertIn('me_conversations',sso_ops.PERSON); self.assertIn('me_conversation_fresh',sso_ops.PERSON)
  self.assertIn('me_conversations',sso_ops.PERSON_READS); self.assertLessEqual(sso_ops.PERSON_READS,_access.READ_OPS)
  self.assertIn('conversations_report',_access.READ_OPS)   # a read-only computer still reports
 def test_a_computer_reports_and_the_portal_lists_it(self):
  rpc=lambda op,h=self.auth,**a: self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
  r=rpc('conversations_report',conversations=[_row(project=self.p,folder='web/app'),_row('codex',self.q,ref='',title='',until=0),_row(project='no-such-project')])
  self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json(),{'saved':2,'left_out':1})
  rows={x['agent']:x for x in self.mine()}
  claude,codex=rows['claude'],rows['codex']
  self.assertEqual((claude['computer'],claude['project'],claude['project_name'],claude['folder'],claude['title']),(self.pc,self.p,'Conv '+self.t,'web/app','Fix the login page'))
  self.assertEqual((claude['resumes'],claude['why'],claude['fresh']),(True,'',''))
  self.assertEqual((codex['resumes'],codex['why'],codex['ref']),(False,'off',''))   # this computer always starts a new one
  self.assertEqual(rpc('conversations_list').status_code,400)   # a computer key may not read other computers'
  r=rpc('conversations_list',h=self.web,computer=self.pc); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual({x['agent'] for x in r.json()},{'claude','codex'})
  self.assertFalse(any(a['operation']=='conversations_list' for a in store.audit_list()))   # a read: not audited
  store.conversations_report(self.key,[_row(project=self.p,at=time.time()-30*86400,until=time.time()-16*86400)])   # the whole list replaces the last one
  [old]=self.mine(); self.assertEqual((old['agent'],old['resumes'],old['why']),('claude',False,'old'))
  store.conversations_report(self.key,[]); self.assertEqual(self.mine(),[])
 def test_no_transcript_path_or_secret_is_kept(self):
  secret='sk-'+'Q'*40
  store.conversations_report(self.key,[_row(project=self.p,folder='/home/someone/secret',title=f'Use key {secret} now\nsecond line'),
                                       _row('codex',self.p,folder='../outside',title='x\x00y'),_row('opencode',self.p,folder='C:\\Users\\eg')])
  rows={x['agent']:x for x in self.mine()}
  self.assertEqual({x['folder'] for x in rows.values()},{''})   # absolute, climbing out or a drive: never kept
  self.assertNotIn(secret,json.dumps(rows)); self.assertIn('[redacted]',rows['claude']['title']); self.assertNotIn('\n',rows['claude']['title'])
  self.assertEqual(rows['codex']['title'],'x y')
  long=store.conversations_report(self.key,[_row(project=self.p,title='w '*150)]); self.assertEqual(long['saved'],1)
  self.assertLessEqual(len(self.mine()[0]['title']),_conv.CONV_TITLE_MAX)
  with store.connect() as c: cols={r[1] for r in c.execute('PRAGMA table_info(conversations)')}
  self.assertFalse(cols&{'transcript','session','prompt','cwd'})
  for bad in ([_row(project=self.p,agent='bad name')],[_row(project=self.p,ref='not-hex')],[_row(project=self.p,at='yesterday')],[_row(project=self.p,at=True)],
              ['x'],{'project':self.p},[_row(project=self.p)]*(_conv.CONV_MAX+1),[_row(project=self.p,title='t'*401)]):
   with self.assertRaises(ValueError,msg=str(bad)[:80]): store.conversations_report(self.key,bad)
  for who in ('web','','ps_someone'):
   with self.assertRaisesRegex(ValueError,'computer key'): store.conversations_report(who,[])
 def test_start_fresh_queues_a_task_the_computer_takes(self):
  store.conversations_report(self.key,[_row(project=self.p),_row('codex',self.p)])
  r=self.http.post('/api/rpc',json={'op':'conversation_fresh','args':{'computer':self.pc,'project_id':self.p,'agent':'claude'}},headers=self.web)
  self.assertEqual(r.status_code,200,r.text); self.assertEqual((r.json()['queued'],r.json()['agents']),(1,['claude']))
  self.assertTrue(any(a['operation']=='conversation_fresh' and a['target']==self.p for a in store.audit_list()))   # a change: audited
  rows={x['agent']:x for x in self.mine()}; self.assertEqual((rows['claude']['fresh'],rows['codex']['fresh']),('pending',''))
  store.conversation_fresh(self.pc,self.p,'claude')   # asked twice: still one task
  [task]=[t for t in store.tasks_claim(self.key) if t['kind']=='fresh']
  self.assertEqual((task['project'],task['name']),(self.p,'claude'))
  self.assertEqual({x['agent']:x['fresh'] for x in self.mine()}['claude'],'running')
  store.tasks_report(self.key,task['id'],'done','The next handoff here starts a new claude conversation')
  self.assertEqual({x['agent']:x['fresh'] for x in self.mine()}['claude'],'')
  store.conversation_fresh(self.key,self.p)   # a key id works too; no agent: every agent's
  [task]=[t for t in store.tasks_claim(self.key) if t['kind']=='fresh']; self.assertEqual(task['name'],'')
  for bad in (('',self.p,''),(self.pc,'',''),(self.pc,self.p,'bad name'),(self.pc,self.q,''),('pc-000000000000',self.p,'')):
   with self.assertRaises(ValueError,msg=bad): store.conversation_fresh(*bad)
 def test_a_restricted_key_reports_and_resets_only_its_granted_projects(self):
  store.device_restrict(self.key,True); store.access_grant(self.p,self.key,True)
  self.assertEqual(store.conversations_report(self.key,[_row(project=self.p),_row('codex',self.q)]),{'saved':1,'left_out':1})
  store.conversation_fresh(self.pc,self.p); self.assertEqual([t['project'] for t in store.tasks_claim(self.key) if t['kind']=='fresh'],[self.p])
  store.access_grant(self.p,self.key,False); self.assertEqual(self.mine(),[])   # its grant went: the row is no longer shown
 def test_a_narrower_admin_never_resets_an_admins_or_the_hub_accounts_computer(self):
  store.conversations_report(self.key,[_row(project=self.p)])
  with self.assertRaisesRegex(Forbidden,"hub account's own computers"): store.admin_preflight({'role':'security','user':'u'},'conversation_fresh',{'computer':self.pc})
  store.admin_preflight({'role':'owner','user':'u'},'conversation_fresh',{'computer':self.pc})   # a co-owner may
 def test_the_pages_show_it_and_offer_start_fresh(self):
  js=(ROOT/'static'/'js'/'connections.js').read_text(encoding='utf-8')
  self.assertIn("api('conversations_list')",js); self.assertIn("api('conversation_fresh'",js); self.assertIn('Comes back next',js)
  me=(ROOT/'static'/'me.html').read_text(encoding='utf-8'); mine=(ROOT/'static'/'js'/'me-conversations.js').read_text(encoding='utf-8')
  self.assertIn('<script src="static/js/me-conversations.js" defer></script>',me); self.assertIn('id="me-conv-panel"',me)
  self.assertIn("api('me_conversations')",mine); self.assertIn("api('me_conversation_fresh'",mine)
  import server; self.assertIn('js/me-conversations.js',server._EXTRA_HASH_FILES)

class ConversationPeopleTests(unittest.TestCase):
 """A multi-user hub: Sam and Mia each have a computer; each sees and starts fresh only their own."""
 def setUp(self):
  self.addCleanup(single); self.t=t=tag(); store.hub_mode_set('multi')
  self.p=store.create_project('People conv '+t)['id']; self.keys={}; self.pcs={}
  for who in ('sam','mia'):
   u=store.person_add(f'{who.title()} conv {t}','member'); store.project_member_set(self.p,u['id'],'member')
   self.keys[who]=store.tokens_create(f'{who} pc {t}',u['id'])['id']; fp=_fp(); _bind(self.keys[who],fp); self.pcs[who]='pc-'+fp[:12]
   store.conversations_report(self.keys[who],[_row(project=self.p,title=who+' work')])
  self.other=store.create_project('Not theirs '+t)['id']
 def test_people_see_and_reset_only_their_own_computers(self):
  mine=store.me_conversations_of(self.keys['sam'])
  self.assertEqual([(r['computer'],r['title']) for r in mine],[(self.pcs['sam'],'sam work')])
  with self.assertRaisesRegex(ValueError,'reported no conversation'): store.me_conversation_fresh_of(self.keys['sam'],self.pcs['mia'],self.p)
  self.assertEqual(store.me_conversation_fresh_of(self.keys['sam'],self.pcs['sam'],self.p)['queued'],1)
  self.assertEqual([r['fresh'] for r in store.me_conversations_of(self.keys['sam'])],['pending'])
  self.assertEqual([r['fresh'] for r in store.me_conversations_of(self.keys['mia'])],[''])
  self.assertEqual({r['title'] for r in store.conversations_list() if r['project']==self.p},{'sam work','mia work'})   # the portal sees both
  self.assertEqual(store.conversations_report(self.keys['sam'],[_row(project=self.other)]),{'saved':0,'left_out':1})   # not their project
  with self.assertRaisesRegex(Forbidden,'team sign-in'): store.me_conversations_of('web')
 def test_a_security_admin_may_not_reset_another_admins_computer(self):
  u=store.person_add('Ada conv '+self.t,'member'); store.admin_role_set(u['id'],'owner'); self.addCleanup(store.admin_role_set,u['id'],'',True)
  k=store.tokens_create('ada pc '+self.t,u['id'])['id']; fp=_fp(); _bind(k,fp); store.project_member_set(self.p,u['id'],'member')
  store.conversations_report(k,[_row(project=self.p)])
  with self.assertRaisesRegex(Forbidden,'belongs to a hub admin'): store.admin_preflight({'role':'security','user':'x'},'conversation_fresh',{'computer':'pc-'+fp[:12]})
  store.admin_preflight({'role':'security','user':'x'},'conversation_fresh',{'computer':self.pcs['sam']})   # a person's computer: allowed

class ConversationClientTests(unittest.TestCase):
 """The client (aihub-1.31.0): what it reports from .aihub/conversations.json, and how Start fresh makes the next pickup start a new one."""
 def setUp(self):
  base=Path(tempfile.mkdtemp()).resolve(); self.root=base/'demo'; (self.root/'.aihub').mkdir(parents=True); (self.root/'web').mkdir()
  self.pid='conv-demo-'+tag(); client.save(self.root/'.aihub'/'state.json',{'project':self.pid,'revision':1,'manifest':{}})
  self.config=base/'config.json'; client.save(self.config,{'url':'http://unused.invalid','token':'aih_unused'})
  client.save(base/'projects.json',{self.pid:str(self.root)})
  self.calls=[]
  def fake(op,**a): self.calls.append((op,a)); return {}
  for name,value in (('CONFIG',self.config),('AGENT_CONFIG',base/'agent.json')):
   p=unittest.mock.patch.object(client,name,value); p.start(); self.addCleanup(p.stop)
  p=unittest.mock.patch.object(client,'api',side_effect=fake); p.start(); self.addCleanup(p.stop)
  for name in ('remember_folder','push','push_merging','report_status','report_tokens'):
   p=unittest.mock.patch.object(client,name,lambda *a,**k: None); p.start(); self.addCleanup(p.stop)
  self.transcript=base/'t.jsonl'
 def recorded(self): return json.loads((self.root/'.aihub'/'conversations.json').read_text(encoding='utf-8'))
 def reports(self): return [a['conversations'] for op,a in self.calls if op=='conversations_report']
 def test_the_report_names_the_conversation_without_its_transcript(self):
  self.transcript.write_text(json.dumps({'type':'user','message':'secret plans'})+'\n'+json.dumps({'type':'custom-title','customTitle':'Login page rework'})+'\n')
  client.hook('claude-prompt',{'cwd':str(self.root/'web'),'session_id':'sess-1','prompt':'Fix the login page\nwith the details','transcript_path':str(self.transcript)})
  self.assertEqual(self.recorded()['claude']['title'],'Fix the login page')
  [sent]=self.reports()   # a new conversation: the hub hears of it at once
  [row]=sent
  self.assertEqual((row['project'],row['agent'],row['folder'],row['title']),(self.pid,'claude','web','Login page rework'))   # the agent's own title wins
  self.assertEqual(row['ref'],hashlib.sha256(b'sess-1').hexdigest()[:12]); self.assertGreater(row['until'],row['at'])
  text=json.dumps(sent); self.assertNotIn('sess-1',text); self.assertNotIn(str(self.root),text); self.assertNotIn('secret plans',text); self.assertNotIn('t.jsonl',text)
  client.hook('claude',{'cwd':str(self.root),'session_id':'sess-1','last_assistant_message':'done'})   # the same conversation: no quick report
  self.assertEqual(len(self.reports()),1); self.assertEqual(self.recorded()['claude']['title'],'Fix the login page')
  self.assertIsNone(client.report_conversations())   # nothing changed since: the receiver's check-in sends nothing
  client.save(self.config.with_name('switch.json'),{'handoff_resume_days':0})
  [row]=client.report_conversations(); self.assertEqual(row['until'],0)
  client.save(self.config.with_name('agent.json'),{'projects':{},'conversation_titles':False})
  [row]=client.report_conversations(); self.assertEqual(row['title'],'')
  client.save(self.config.with_name('agent.json'),{'projects':{},'report_conversations':False})
  self.assertEqual(client.report_conversations(),[])   # the hub forgets this computer's
  key=store.tokens_create('conv client '+tag())['id']; p=store.create_project('Conv client '+tag())['id']
  self.assertEqual(store.conversations_report(key,[dict(sent[0],project=p)])['saved'],1)   # what the client sends, the hub takes
 def test_start_fresh_forgets_the_conversation_and_keeps_it_from_coming_back(self):
  client.hook('claude-prompt',{'cwd':str(self.root),'session_id':'sess-1','prompt':'First task'})
  client.hook('codex',{'cwd':str(self.root),'thread-id':'thread-9','input-messages':['Codex task']})
  self.assertEqual(self.recorded()['codex']['title'],'Codex task')
  status,out=client.handle_task({'id':'t1','kind':'fresh','project':self.pid,'name':'claude','revision':None},{'projects':{}})
  self.assertEqual(status,'done'); self.assertIn('new claude conversation',out)
  self.assertEqual(set(self.recorded()),{'codex'}); self.assertEqual({r['agent'] for r in self.reports()[-1]},{'codex'})   # reported at once
  client.hook('claude',{'cwd':str(self.root),'session_id':'sess-1','last_assistant_message':'late Stop of the old conversation'})
  self.assertNotIn('claude',self.recorded())   # a late hook of the forgotten conversation does not bring it back
  client.hook('claude-prompt',{'cwd':str(self.root),'session_id':'sess-2','prompt':'New start'})
  self.assertEqual(self.recorded()['claude']['session'],'sess-2')   # a new conversation is recorded as usual
  self.assertEqual(client.handle_task({'kind':'fresh','project':self.pid,'name':''},{'projects':{}})[0],'done'); self.assertEqual(self.recorded(),{})
  self.assertEqual(client.handle_task({'kind':'fresh','project':'elsewhere','name':''},{'projects':{}})[0],'skipped')
  self.assertEqual(client.handle_task({'kind':'fresh','project':self.pid,'name':''},{'projects':{},'remote_fresh':False})[0],'skipped')
  self.assertGreaterEqual(tuple(int(x) for x in client.CLIENT.split('-')[1].split('.')),(1,31,0))   # this client or a newer one
 def test_an_older_hub_quiets_the_report_for_a_day(self):
  client.hook('claude-prompt',{'cwd':str(self.root),'session_id':'sess-1','prompt':'Task'})
  with unittest.mock.patch.object(client,'api',side_effect=RuntimeError('Unknown operation')):
   self.assertIsNone(client.report_conversations(force=True))
  self.assertGreater(client.load(self.config.with_name('conversations-report.json'))['quiet_until'],time.time()+86000)
  self.calls.clear(); self.assertIsNone(client.report_conversations()); self.assertEqual(self.calls,[])
