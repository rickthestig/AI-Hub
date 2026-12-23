"""Text runs (hub 1.252.0; hubstore/text_runs.py): a text goes to exactly the writer that was chosen, one whose client can shut its tools off, and only
while the routing rules of every project the text is from allow it, asked again when the computer takes it; it can be stopped, ends by itself, and goes with
its quick task. Over the real HTTP application."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time, unittest
from unittest.mock import patch
import store
from hubstore import text_runs as tr
from hub_tests.admins_cases import AdminBase
from hub_tests.talk_cases import _Base, _computer, _sql
__all__=['TextRunTests','TextRunPeopleTests']

def _x(q,*a):
 with store.connect() as c: c.execute(q,a)
def writer_pc(label,user='',client='aihub-1.96.0',agents=('claude',),services=(),listens=True):
 """A computer whose client can write texts: with these agents (their tools can be shut off) and these model services [(kind, [models])]."""
 pc=_computer(label,client,user,agents or ('codex',)); now=time.time()
 store.agent_models_report(pc['id'],{a:dict(name={'claude':'Claude Code','codex':'Codex','opencode':'OpenCode'}.get(a,a),models=['ollama/small','glm-5'] if a=='opencode' else [],unattended=True,text=True) for a in agents})
 if listens: _x('INSERT OR REPLACE INTO routing_seen(device,seen) VALUES(?,?)',pc['id'],now)
 if services: _x("INSERT OR REPLACE INTO setup_found(device,observed,report,hidden) VALUES(?,?,?,'')",pc['id'],now,json.dumps(dict(services=[dict(kind=k,port=1,models=m) for k,m in services])))
 return pc
def text_clear():
 from hubstore import route_rules
 with store.connect() as c:
  for t in ('text_runs','text_agents','setup_found','route_rules','setup_limits','board_live','board_steers'): c.execute('DELETE FROM '+t)
  c.execute("DELETE FROM meta WHERE key='setup_look_for_ai'")
 route_rules._cache.clear(); route_rules._ucache.clear(); tr.TEXT_DONE.pop('pick',None)
def look(on=True): store.setup_look_set(on)
def rule(project='',**kw): store.setup_route_rules_set(project,**kw)
def project_named(name):
 p=store.create_project(name); return p['id']

class TextRunTests(_Base):
 def setUp(self):
  super().setUp(); text_clear(); self.addCleanup(text_clear); look(); self.pc=writer_pc('desk-'+self.t,services=[('ollama',['llama3.1:8b','nomic-embed-text','gpt-oss:120b-cloud'])]); self.addCleanup(store.tokens_revoke,self.pc['id'])
  self.a,self.b=project_named('Shop '+self.t),project_named('Site '+self.t); self.addCleanup(lambda: [store.project_delete(p,p) for p in (self.a,self.b)])
  self.here=dict(computer=self.pc['pc'],agent='ollama',model='llama3.1:8b'); self.plan=dict(computer=self.pc['pc'],agent='claude',model='')
 def writers(self,*projects,owner='',sender='web'): return tr.text_run_writers(owner,projects,sender=sender)
 def start(self,writer=None,projects=('',),prompt='What is it?',kind='pick',**kw): return tr.text_run_start('','web',kind,prompt,writer or self.here,list(projects),**kw)['id']
 def state(self,id): return tr.text_run_result(id)
 def test_models_on_the_computer_first_and_only_what_stays_there_is_called_so(self):
  got=self.writers(); self.assertEqual([(w['agent'],w['model'],w['local']) for w in got],[('ollama','llama3.1:8b',True),('claude','',False)])   # no embedding model, no model that is passed on to a cloud
  self.assertEqual([w['label'] for w in got],[f'llama3.1:8b on desk-{self.t} (stays on that computer)',f'Claude Code on desk-{self.t} (uses your plan)']); self.assertNotIn('device',got[0])
  more=writer_pc('oc-'+self.t,agents=('opencode',)); self.addCleanup(store.tokens_revoke,more['id'])
  self.assertEqual([(w['agent'],w['model'],w['local']) for w in self.writers() if w['computer']==more['pc']],[('opencode','ollama/small',True),('opencode','glm-5',False)])
  look(False); self.assertFalse([w for w in self.writers() if w['agent']=='ollama'])
 def test_only_a_client_that_can_and_listens_is_offered_one(self):
  for kw in (dict(client='aihub-1.95.0'),dict(listens=False)):
   pc=writer_pc('no-'+self.t,**kw); self.addCleanup(store.tokens_revoke,pc['id']); self.assertFalse([w for w in self.writers() if w['computer']==pc['pc']],kw)
  store.agent_models_report(self.pc['id'],{'claude':dict(name='Claude Code',models=[],unattended=True)})   # its tools cannot be shut off any more
  self.assertFalse([w for w in self.writers() if w['agent']=='claude'])
  with self.assertRaisesRegex(ValueError,'not there now'): self.start(self.plan)
  for w in (dict(self.here,model='llama3.1'),dict(self.here,model='gpt-oss:120b-cloud'),dict(self.here,computer='pc-0'),dict(self.here,agent='agy')):
   with self.assertRaisesRegex(ValueError,'not there now'): self.start(w)
  self.assertEqual(_sql('SELECT 1 FROM prompt_handoffs'),[])
 def test_the_named_writer_gets_it_and_its_answer_comes_back(self):
  told=[]; tr.TEXT_DONE['pick']=lambda c,run,text: told.append((run['id'],run['owner'],run['projects'],text,run['why'],c.in_transaction))
  id=self.start(self.here,['',self.a],extra={'session':'s1'},shape='json'); self.assertEqual(self.state(id),dict(state='waiting',text='',why=''))
  h=self.take(); self.assertEqual((h['id'],h['background'],h['project'],h['prompt']),(id,True,'','What is it?')); limits=h['text_run'].pop('limits')
  self.assertEqual(h['text_run'],dict(agent='ollama',model='llama3.1:8b',kind='pick',shape='json',extra={'session':'s1'})); self.assertIn('quiet_start',limits); self.assertEqual(self.state(id)['state'],'working')
  self.answer(h,'x'*9000+chr(0x1f600)); got=self.state(id); self.assertEqual((got['state'],len(got['text'])),('answered',8000)); self.assertEqual(told,[(id,'',['',self.a],'x'*8000,'',True)])
 def test_an_older_client_or_another_key_never_sees_one(self):
  id=self.start(self.plan); _x('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client='aihub-1.95.0',hostname='desk')),self.pc['id'])
  got=self.call('prompt_handoffs_poll',self.pc['auth']); self.assertEqual((got['waiting'],got['nearby']),([],[]))
  self.assertIn('aihub-1.96.0 or newer',self.call('prompt_handoff_claim',self.pc['auth'],400,handoff_id=id)['error'])
  _x('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client='aihub-1.96.0',hostname='desk')),self.pc['id'])
  twin=_computer('twin-'+self.t,'aihub-1.96.0'); self.addCleanup(store.tokens_revoke,twin['id']); fp=_sql('SELECT fingerprint FROM tokens WHERE id=?',self.pc['id'])[0]['fingerprint']
  _x('UPDATE tokens SET fingerprint=? WHERE id=?',fp,twin['id']); twin['auth']['X-AIHub-Fingerprint']=fp; got=self.call('prompt_handoffs_poll',twin['auth']); self.assertEqual((got['waiting'],got['nearby']),([],[]))
  self.assertIn('Take it first',self.call('prompt_handoff_reply',self.pc['auth'],400,handoff_id=id,reply='without taking it')['error'])
  self.assertEqual(self.take()['text_run']['agent'],'claude')
 def test_an_agent_with_the_key_of_that_computer_neither_sees_takes_nor_reads_one(self):
  import asyncio
  from hubweb import mcp_tools as m
  id=self.start(self.here,prompt='Only for the model here'); other=store.prompt_handoff_create('web','An ordinary task',self.pc['pc'])['id']; self.addCleanup(store.prompt_handoff_cancel,other); auth=self.pc['auth']
  with patch.object(m,'_caller',lambda c: self.pc['id']):
   seen=[h['id'] for h in m.handoffs_waiting()]; self.assertIn(other,seen); self.assertNotIn(id,seen)   # other classes' tasks for any computer may wait too
   for call in (lambda: m.handoff_take(id),lambda: m.handoff_reply(id,'I did it with my tools'),lambda: m.handoff_reply(id,'no',True),lambda: asyncio.run(m.handoff_result(id))):
    with self.assertRaisesRegex(ValueError,'no tools'): call()
   self.assertEqual(self.state(id)['state'],'waiting')
   [w]=[w for w in self.call('prompt_handoffs_poll',auth)['waiting'] if w['id']==id]; self.assertEqual((w['text_run'],w['prompt']),(True,'Only for the model here'))   # its client does see it
   h=self.call('prompt_handoff_claim',auth,handoff_id=id); self.assertEqual((h['prompt'],h['text_run']['agent']),('Only for the model here','ollama'))
   with self.assertRaisesRegex(ValueError,'no tools'): asyncio.run(m.handoff_result(id))
   with self.assertRaisesRegex(ValueError,'no tools'): m.handoff_reply(id,'I did it with my tools')
   self.answer(h,'Words'); self.assertEqual(self.state(id)['text'],'Words')
  sent=store.prompt_handoffs_sent('web',50); self.assertNotIn(id,[r['id'] for r in sent]); self.assertIn(other,[r['id'] for r in sent])
 def test_a_hub_put_back_to_an_older_version_hands_out_a_warning_and_the_client_refuses_it(self):
  sys_path=str(ROOT/'client'); id=self.start(prompt='Quoted words'); kept=_sql('SELECT prompt FROM prompt_handoffs WHERE id=?',id)[0]['prompt']; self.assertEqual(kept,tr.TEXT_LINE+'\n\nQuoted words'); self.assertIn('leave this task',tr.TEXT_LINE)
  code='''import sys; sys.path.insert(0,sys.argv[1])
import aihub, modelswitch
from aihubclient import tasks, text_runs
modelswitch.load_config=lambda *a: (_ for _ in ()).throw(SystemExit('it went on to run an agent'))
assert text_runs.LINE==sys.argv[2].split(chr(10))[0]
try: tasks.execute(aihub,dict(id='x1',from_device='web',background=True,prompt=sys.argv[2]),{},modelswitch)
except RuntimeError as e: print(e)'''
  import subprocess,sys,tempfile
  with tempfile.TemporaryDirectory() as home: r=subprocess.run([sys.executable,'-c',code,sys_path,kept],capture_output=True,text=True,timeout=120,env={'HOME':home,'PATH':'/usr/bin:/bin','PYTHONDONTWRITEBYTECODE':'1'})
  self.assertEqual(r.returncode,0,r.stderr[-1500:]); self.assertIn('no tools',r.stdout)
  self.assertNotIn('caution',self.take())   # the line itself is no sign of planted instructions
 def test_however_one_ends_whoever_asked_hears_of_it_once(self):
  told=[]; tr.TEXT_DONE['pick']=lambda c,run,text: told.append((run['id'],run['state'],run['why'],text)); want=[]
  def ended(id,state,why):
   for _ in range(2):
    with store.connect() as c: tr.text_look(c,time.time())
   want.append((id,state,why,'')); self.assertEqual(told,want)
  id=self.start(); self.call('prompt_handoff_report',self.pc['auth'],handoff_id=id,state='declined',detail='Not here'); ended(id,'failed','Not here')
  id=self.start(); store.prompt_handoff_cancel(id); ended(id,'stopped','Stopped')
  id=self.start(); self.take(); self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id); tr.text_run_stop(id); [s]=self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id)['steers']; self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id,done=[dict(id=s['id'],result='taken_over')]); ended(id,'stopped','Stopped')
  id=self.start(); _x("UPDATE prompt_handoffs SET status='expired' WHERE id=?",id); ended(id,'failed','No computer took it in time')
  id=self.start(); _x('DELETE FROM prompt_handoffs WHERE id=?',id); ended(id,'failed','It did not come back')
  id=self.start(); _x('UPDATE prompt_handoffs SET created=created-1000 WHERE id=?',id); ended(id,'failed','The computer did not take it in time. Is it on, and its AI Hub client running?')
  id=self.start(); self.answer(self.take(),'Words'); self.assertEqual(told[-1],(id,'answered','','Words')); n=len(told)
  with store.connect() as c: self.assertFalse(tr.text_look(c,time.time()))
  self.assertEqual(len(told),n)
 def test_no_cloud_keeps_a_project_from_a_plan_and_a_rule_that_changed_ends_it_at_the_claim(self):
  rule(self.a,data='no_cloud'); got={w['agent']:w['not_for'] for w in self.writers(self.a,self.b,'')}; self.assertEqual(list(got['claude']),[self.a]); self.assertIn('off cloud',got['claude'][self.a]); self.assertEqual(got['ollama'],{})
  self.assertEqual([w['agent'] for w in self.writers(self.a)],['ollama'])
  with self.assertRaisesRegex(ValueError,'Shop .*off cloud services'): self.start(self.plan,[self.a,self.b])
  self.assertEqual(_sql('SELECT 1 FROM prompt_handoffs'),[])
  told=[]; tr.TEXT_DONE['pick']=lambda c,run,text: told.append((text,run['why'])); id=self.start(self.plan,[self.b])
  rule(self.b,data='no_cloud'); self.assertIn('off cloud services',self.call('prompt_handoff_claim',self.pc['auth'],400,handoff_id=id)['error'])
  got=self.state(id); self.assertEqual(got['state'],'failed'); self.assertIn('Site',got['why']); self.assertEqual(told,[('',got['why'])]); self.assertEqual(self.call('prompt_handoffs_poll',self.pc['auth'])['waiting'],[])
  id=self.start(self.here,[self.b]); rule(data='no_cloud'); self.assertEqual(self.take()['id'],id)   # a model of one's own may still
  self.assertEqual([w['agent'] for w in self.writers()],['ollama'])
 def test_words_nobody_can_place_any_more_stay_on_the_computer(self):
  self.assertEqual([w['agent'] for w in self.writers(tr.TEXT_UNKNOWN)],['ollama']); self.assertIn('nobody can say',[w for w in self.writers('',tr.TEXT_UNKNOWN) if w['agent']=='claude'][0]['not_for'][tr.TEXT_UNKNOWN])
  with self.assertRaisesRegex(ValueError,'stays on your own computer'): self.start(self.plan,[tr.TEXT_UNKNOWN])
  id=self.start(self.here,[tr.TEXT_UNKNOWN]); self.assertEqual(self.take()['id'],id)
 def test_computers_caps_and_pauses_of_the_rules_hold(self):
  rule(self.a,computers=['pc-other']); self.assertEqual(self.writers(self.a),[]); rule(self.a,computers=[]); rule(self.a,caps=dict(spend_day=1))
  store.usage_tokens_report(self.pc['id'],[dict(input=1000000,output=1000000,model='claude-opus-4-1',project_id=self.a,agent='claude',event='e'+self.t,cost=5)]); self.addCleanup(_x,'DELETE FROM usage_tokens')
  from hubstore import route_rules; route_rules._ucache.clear()
  self.assertEqual([w['agent'] for w in self.writers(self.a)],['ollama']); self.assertEqual(len(self.writers(self.b)),2)
  store.setup_limits_set(self.pc['pc'],paused=True); self.assertEqual([w['agent'] for w in self.writers()],['claude'])
 def test_one_at_a_time_and_sixty_a_day(self):
  id=self.start()
  with self.assertRaisesRegex(ValueError,'being written already'): self.start(prompt='Another')
  self.assertEqual(len(_sql('SELECT 1 FROM prompt_handoffs')),1); self.start(kind='session'); self.assertEqual(tr.text_run_stop(id),{'stopped':True}); self.assertEqual(self.state(id)['state'],'stopped')
  with patch.object(tr,'TEXT_DAY',2):
   with self.assertRaisesRegex(ValueError,'2 in a day'): self.start()
   _x("UPDATE text_runs SET created=created-90000 WHERE handoff=?",id); self.start()
 def test_a_stop_ends_it_and_a_late_answer_is_not_taken(self):
  id=self.start(); h=self.take(); self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id); self.assertEqual(tr.text_run_stop(id),{'stopping':True})
  [s]=self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id)['steers']; self.assertEqual(s['kind'],'takeover'); self.call('prompt_handoff_live',self.pc['auth'],handoff_id=id,done=[dict(id=s['id'],result='taken_over')])
  self.assertEqual(self.state(id)['state'],'stopped'); self.call('prompt_handoff_reply',self.pc['auth'],400,handoff_id=id,reply='late'); self.assertEqual(self.state(id),dict(state='stopped',text='',why='')); self.assertEqual(h['id'],id)
 def test_one_that_never_comes_back_ends(self):
  told=[]; tr.TEXT_DONE['pick']=lambda c,run,text: told.append(run['why']); id=self.start(); _x('UPDATE prompt_handoffs SET created=created-1000'); self.assertIn('did not take it',self.state(id)['why'])
  id=self.start(); self.take(); _x('UPDATE prompt_handoffs SET claimed=claimed-700 WHERE id=?',id); self.start(prompt='The next one'); self.assertEqual(self.state(id),dict(state='failed',text='',why='The computer did not answer in time')); self.assertEqual(len(told),2)
  id=_sql("SELECT id FROM prompt_handoffs WHERE status='pending'")[0]['id']; self.call('prompt_handoff_report',self.pc['auth'],handoff_id=id,state='declined',detail='Declined on desk'); self.assertEqual(self.state(id)['why'],'Declined on desk')
  id=self.start(); self.answer(self.take(),'ollama does not answer',failed=True); self.assertEqual(self.state(id),dict(state='failed',text='',why='ollama does not answer'))
 def test_what_is_refused_before_anything_is_sent(self):
  for kw,want in ((dict(prompt=' '),'no text'),(dict(prompt='x'*18001),'18000'),(dict(kind='chat'),'kind is'),(dict(projects=()),'projects'),(dict(projects=('gone',)),'no longer there'),(dict(shape='xml'),'shape')):
   with self.assertRaisesRegex(ValueError,want): self.start(**kw)
  store.agents_stop('pause','test'); self.addCleanup(store.agents_resume)
  with self.assertRaisesRegex(ValueError,'stopped'): self.start()
  self.assertEqual(_sql('SELECT 1 FROM text_runs'),[])
 def test_it_stays_out_of_the_lists_and_sends_no_alert(self):
  from hubstore import prompt_handoffs as ph
  id=self.start(prompt='Whereabouts of the zebrafish '+self.t); h=self.take()
  with patch.object(ph,'alert_prompt_handoff') as alert: self.answer(h,'zebrafish'); self.assertFalse(alert.called)
  self.assertNotIn(id,[r['id'] for r in self.call('prompt_handoffs_list',limit=200)]); self.assertEqual(self.call('search_everything',query='zebrafish')['groups']['handoffs'],[])
  self.assertEqual(self.call('prompt_handoff_read',_code=400,id=id)['error'],'No such prompt handoff'); self.assertIn('No such quick task',self.call('talk_from',_code=400,handoff_id=id)['error'])
 def test_it_goes_with_its_quick_task(self):
  self.start(); self.answer(self.take()); _x('UPDATE prompt_handoffs SET created=created-40*86400,finished=finished-40*86400'); store.data_rules_tick(force=True); self.assertEqual(_sql('SELECT 1 FROM text_runs'),[])

class TextRunPeopleTests(AdminBase):
 """More than one person: a person's text goes only to their own computers, and holds only what they may read when it is taken."""
 def setUp(self): super().setUp(); text_clear(); self.addCleanup(text_clear); self.t=tag()
 def test_a_person_reaches_their_own_computers_and_projects_only(self):
  self.session('ts-'+self.t); sam=self.person('ts-'+self.t); sp,hub=writer_pc('sam-'+self.t,user=sam),writer_pc('hub-'+self.t); p,q=project_named('Mine '+self.t),project_named('Theirs '+self.t)
  store.project_member_set(p,sam,'viewer'); key=store.tokens_create('page-'+self.t,sam)['id']
  try:
   self.assertEqual([w['computer'] for w in tr.text_run_writers(sam,[p],sender=key)],[sp['pc']]); self.assertEqual([w['computer'] for w in tr.text_run_writers(sam,[p],sender='web') if w['name'].endswith(self.t)],[hub['pc']])   # a co-owner in the portal: the hub's computers
   w=dict(computer=sp['pc'],agent='claude',model='')
   for bad in (dict(writer=dict(w,computer=hub['pc'])),dict(projects=[q]),dict(projects=[p,q])):
    with self.assertRaises(ValueError): tr.text_run_start(sam,key,'pick','x',**{**dict(writer=w,projects=[p]),**bad})
   id=tr.text_run_start(sam,key,'pick','x',w,[p])['id']; self.assertFalse(_sql('SELECT background FROM prompt_handoffs WHERE id=?',id)[0]['background'])   # their computer asks, as for any task of theirs
   store.project_member_set(p,sam,'')
   with self.assertRaisesRegex(ValueError,'no longer there for you'): store.prompt_handoff_claim(sp['id'],id)
   self.assertEqual(tr.text_run_result(id)['state'],'failed')
  finally:
   for k in (sp['id'],hub['id'],key): store.tokens_revoke(k)
   for x in (p,q): store.project_delete(x,x)
