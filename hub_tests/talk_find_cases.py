"""Hub 1.280.0 and client aihub-1.99.0: Find a conversation (hubstore/talk_find.py, hubweb/find_line.py, hubweb/find_web.py, hubweb/find_ops.py,
client/aihubclient/talk_find.py, docs/find-a-conversation.md): owners search their own computers and nobody else's, a late or a double answer changes nothing, nothing
of it is written down, and a conversation of Talk opens there; with the real client and the page script over HTTP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import logging, shutil, subprocess, threading, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import talk_find as tf
from hubweb import find_line as fl, find_web, operations
from hub_tests.admins_cases import AdminBase
from hub_tests.talk_cases import _computer, _clear, _sql
from hub_tests.agent_asks_cases import _Http, hub_here
__all__=['TalkFindTests','TalkFindPeopleTests','TalkFindEndToEndTests','TalkFindPageTests']
ROOT=Path(__file__).resolve().parents[1]; MARK='0123456789ab'
def _sql_run(q,*a):
 with store.connect() as c: c.execute(q,a)
def forget():
 for x in (fl.ASKS,fl.HEARD,fl.CALLS): x.clear()
def hit(**o): return dict(dict(agent='claude',folder='shop',title='Fix the login',at=time.time()-86400,messages=4,line='the zebra redirect',hid=False,mark=MARK,part=False),**o)
def found(*hits,**o): return dict(dict(hits=list(hits),looked=9,all=True,back=None),**o)
class _Find:
 """A computer that a test plays."""
 def wait(self,pc,code=200):
  with unittest.mock.patch.object(find_web,'WAIT',0.05): r=self.http.post('/api/find-line/wait',headers=pc['auth'],json={})
  self.assertEqual(r.status_code,code,r.text); return r.json().get('asks')
 def answer(self,pc,id,got,code=200):
  r=self.http.post('/api/find-line/answer/'+id,headers=pc['auth'],json=got); self.assertEqual(r.status_code,code,r.text); return r.json().get('wanted')

class TalkFindTests(_Find,_Http):
 def setUp(self): super().setUp(); _sql_run('UPDATE tokens SET info=? WHERE id=?',json.dumps(dict(client='aihub-1.99.0',hostname='desk')),self.pc['id']); forget(); self.addCleanup(forget)
 def now_(self): return next(p['state'] for p in tf.find_places('',fl.listening) if p['device']==self.pc['id'])
 def state(self): return {p['name']:p['state'] for p in self.call('find_computers')['computers'] if p['device']==self.pc['id']}
 def test_from_words_to_an_answer(self):
  self.assertEqual(set(self.state().values()),{'not_on'}); s=self.call('find_start',words='zebra redirect'); self.assertEqual((s['id'],s['status']),('','asked 0 computers')); self.assertEqual(self.wait(self.pc),[]); self.assertEqual(set(self.state().values()),{'ready'})
  s=self.call('find_start',words='  zebra   redirect '); self.assertEqual(s['status'],'asked 1 computer'); g=self.call('find_look',id=s['id']); self.assertEqual((g['over'],[p['state'] for p in g['parts']]),(False,['waiting']))
  self.assertEqual(self.wait(self.pc),[dict(id=s['id'],words='zebra redirect')]); self.assertEqual(self.wait(self.pc),[],'given out once'); self.assertTrue(self.answer(self.pc,s['id'],found(hit())))
  g=self.call('find_look',id=s['id']); [p]=g['parts']; [h]=p['answer']['hits']; self.assertEqual((g['over'],p['state'],h['title'],h['line'],h['mark'],h['talk'],p['answer']['left']),(True,'done','Fix the login','the zebra redirect',MARK,'',0))
  self.assertFalse(self.answer(self.pc,s['id'],found()),'a second answer changes nothing'); self.assertEqual(self.call('find_look',id=s['id'],have=[self.pc['pc']]),dict(parts=[],over=True)); self.assertEqual(fl.ASKS,{}); self.assertIn('is over',self.call('find_look',_code=400,id=s['id'])['error'])
  for bad in ('','x',' x ','y'*201,5,None): self.call('find_start',_code=400,words=bad)
  _sql_run('UPDATE tokens SET last_seen=? WHERE id=?',time.time()-900,self.pc['id']); fl.HEARD.clear(); self.assertEqual(self.now_(),'off')
  _sql_run('UPDATE tokens SET last_seen=?,info=? WHERE id=?',time.time(),json.dumps(dict(client='aihub-1.98.0',hostname='desk')),self.pc['id']); self.assertEqual(self.now_(),'old')
 def test_a_script_with_the_web_token_does_not_ask(self):
  self.wait(self.pc)
  with unittest.mock.patch('hubweb.portal_login.required',return_value=True): r=self.http.post('/api/rpc',json=dict(op='find_start',args=dict(words='zebra redirect',_by_hand=True)),headers=self.web)
  self.assertEqual(r.status_code,403,r.text); self.assertIn('signed in to the portal',r.json()['error']); self.assertEqual(fl.ASKS,{}); self.assertNotIn('zebra',json.dumps(store.audit_trail_list(op='find_start',limit=1),default=str))
 def test_two_questions_at_once_and_a_late_answer(self):
  self.wait(self.pc); a=self.call('find_start',words='first words')['id']; b=self.call('find_start',words='second words')['id']; self.assertEqual({x['id']:x['words'] for x in self.wait(self.pc)},{a:'first words',b:'second words'})
  self.call('find_stop',id=a); self.assertFalse(self.answer(self.pc,a,found(hit(line='of the older one')))); self.assertTrue(self.answer(self.pc,b,found(hit(line='of the newer one')))); self.assertEqual([h['line'] for p in self.call('find_look',id=b)['parts'] for h in p['answer']['hits']],['of the newer one']); self.assertNotIn('older one',repr(fl.ASKS))
  many=[self.call('find_start',words=f'words {i}')['id'] for i in range(fl.FL_EACH+3)]; self.assertEqual(set(fl.ASKS),set(many[-fl.FL_EACH:]))
 def test_it_was_switched_off_or_went_away_in_between(self):
  self.wait(self.pc); s=self.call('find_start',words='zebra redirect')['id']; self.assertEqual(len(self.wait(self.pc)),1); fl.ASKS[s]['made']-=fl.FL_ANSWER+1; g=self.call('find_look',id=s); self.assertEqual((g['over'],g['parts'][0]['state']),(True,'late')); self.assertEqual(self.wait(self.pc),[],'nobody waits for it any more')
  self.assertTrue(self.answer(self.pc,s,found(hit()))); self.assertEqual(self.call('find_look',id=s)['parts'][0]['state'],'done','late, and still of use')
  s=self.call('find_start',words='zebra redirect')['id']; self.answer(self.pc,s,dict(error='It was switched off there meanwhile')); self.assertEqual(self.call('find_look',id=s)['parts'][0]['answer'],dict(error='It was switched off there meanwhile',hits=[],all=True,back=None,looked=0))
  s=self.call('find_start',words='zebra redirect')['id']; self.assertEqual(len(self.wait(self.pc)),1); fl.ASKS[s]['parts'][self.pc['id']]['sent']-=fl.FL_AGAIN+1; self.assertEqual(len(self.wait(self.pc)),1,'a dropped connection is not a lost question')
  fl.ASKS[s]['made']-=fl.FL_KEEP; fl._tidy(); self.assertNotIn(s,fl.ASKS); fl.HEARD[self.pc['id']]-=fl.FL_HEARD+1; self.assertEqual(set(self.state().values()),{'not_on'})
 def test_a_waiting_call_gets_the_question_at_once(self):
  got=[]; t=threading.Thread(target=lambda: got.append(self.http.post('/api/find-line/wait',headers=self.pc['auth'],json={}).json()),daemon=True); t.start(); end=time.monotonic()+20
  while not fl.CALLS and time.monotonic()<end: time.sleep(0.01)
  s=self.call('find_start',words='zebra redirect'); t.join(20); self.assertEqual(got,[dict(asks=[dict(id=s['id'],words='zebra redirect')],again=0)]); self.assertEqual(fl.CALLS,{}); self.assertEqual(set(self.state().values()),{'ready'})
 def test_an_answer_is_looked_at_again(self):
  key='ghp_'+'a1B2'*9; self.wait(self.pc); s=self.call('find_start',words='zebra redirect')['id']
  self.answer(self.pc,s,found(hit(line='zebra '+key,title='T '+key,folder='a\x1b[2Jb',extra='seeded',at='x',messages=-1),hit(agent='evil'),hit(mark='../../x'),hit(mark=5),7,*[hit(line='l'*900)]*40,looked='x',back=-5))
  hits=self.call('find_look',id=s)['parts'][0]['answer']['hits']; text=json.dumps(hits); self.assertNotIn(key,text); self.assertNotIn('seeded',text); self.assertNotIn('evil',text); self.assertEqual((hits[0]['hid'],hits[0]['folder'],hits[0]['at'],hits[0]['messages']),(True,'a [2Jb',0,0)); self.assertLessEqual(len(hits),fl.FL_HITS); self.assertTrue(all(len(h['line'])<=171 for h in hits))
  s=self.call('find_start',words='zebra redirect')['id']
  for bad in ('[]','5','x{','"a"'): self.assertEqual(self.http.post('/api/find-line/answer/'+s,headers=self.pc['auth'],content=bad).status_code,400)
  self.assertEqual(self.http.post('/api/find-line/answer/'+s,headers=self.pc['auth'],content=b' '*(find_web.BODY+1)).status_code,400)
  self.assertTrue(self.answer(self.pc,s,dict(hits='x',looked=None))); self.assertEqual(self.call('find_look',id=s)['parts'][0]['answer']['hits'],[])
 def test_a_conversation_of_talk_opens_there_and_board_work_is_left_out(self):
  mine=self.call('talk_send',message='Where is the zebra redirect?',to=self.pc['pc'],agent='claude'); [h]=self.call('prompt_handoffs_poll',self.pc['auth'])['waiting']; board=store.prompt_handoff_create('','From elsewhere',to=self.pc['pc'])
  self.wait(self.pc); s=self.call('find_start',words='zebra redirect')['id']; self.answer(self.pc,s,found(hit(task=h['id']),hit(task=board['id'],title='Handed on'),hit(task='gone'),hit()))
  a=self.call('find_look',id=s)['parts'][0]['answer']; self.assertEqual(([x['talk'] for x in a['hits']],a['left']),([mine['id'],'',''],1)); self.assertNotIn('Handed on',json.dumps(a))
 def test_nothing_is_written_down(self):
  word='zebrafinch'+self.t; other='quaggaline'+self.t; logs=[]; keep=logging.Handler(); keep.emit=lambda r: logs.append(r.getMessage()); logging.getLogger().addHandler(keep); self.addCleanup(logging.getLogger().removeHandler,keep)
  before=_sql('SELECT MAX(id) AS n FROM audit_trail')[0]['n'] or 0
  self.wait(self.pc); s=self.call('find_start',words=word)['id']; self.wait(self.pc); self.answer(self.pc,s,found(hit(line=other,title=other))); self.call('find_look',id=s); self.call('find_stop',id=s)
  try: tables=[r['name'] for r in _sql("SELECT name FROM sqlite_master WHERE type='table'")]
  except Exception: tables=[r['name'] for r in _sql('SELECT tablename AS name FROM pg_tables WHERE schemaname=current_schema()')]
  self.assertIn('audit_trail',tables); rows={}
  for t in tables:
   if '_fts' not in t: rows[t]=repr(_sql(f'SELECT * FROM "{t}"'))
  self.assertEqual([t for t,r in rows.items() if word in r or other in r],[])
  self.assertNotIn(word,' '.join(logs)); self.assertEqual(fl.ASKS,{})
  [e]=store.audit_trail_list(op='find_start',limit=1)['entries']; self.assertIn('asked 1 computer',json.dumps(e,default=str)); self.assertNotIn(word,json.dumps(e,default=str)); self.assertEqual([x['op'] for x in _sql("SELECT op FROM audit_trail WHERE id>? AND op LIKE 'find%'",before)],['find_start'])

class TalkFindPeopleTests(_Find,AdminBase):
 def setUp(self): super().setUp(); forget(); self.addCleanup(forget)
 def test_each_role_over_http(self):
  own,oid=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor'); ann=self.session('ann-'+self.t); aid=self.person('ann-'+self.t)
  hub=_computer('hubbox',client='aihub-1.99.0'); his=_computer('ownbox',client='aihub-1.99.0',user=oid); hers=_computer('annbox',client='aihub-1.99.0',user=aid)
  for pc in (hub,his,hers): self.addCleanup(store.tokens_revoke,pc['id']); self.wait(pc)
  pcs=lambda d:[p['device'] for p in d['computers']]; self.assertIn(hub['id'],pcs(self.admin('find_computers'))); self.assertFalse({his['id'],hers['id']}&set(pcs(self.admin('find_computers'))))
  r=self.me(own,'find_start',words='zebra redirect'); self.assertEqual(r.status_code,200,r.text); s=r.json(); self.assertEqual(pcs(s),[his['id']]); self.assertEqual((self.wait(hub),self.wait(hers)),([],[])); self.assertEqual([a['id'] for a in self.wait(his)],[s['id']])
  self.assertFalse(self.answer(hers,s['id'],found(hit())),'not a question for that computer'); self.assertFalse(self.answer(hub,s['id'],found(hit()))); self.assertTrue(self.answer(his,s['id'],found(hit())))
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='find_look',args=dict(id=s['id'])),headers=self.web).status_code,400,'the hub account does not see it either'); self.admin('find_stop',id=s['id']); self.assertEqual(self.me(own,'find_look',id=s['id']).json()['parts'][0]['state'],'done')
  for who in (sec,aud,ann):
   for op,args in (('find_computers',{}),('find_start',dict(words='zebra redirect')),('find_look',dict(id=s['id'])),('find_stop',dict(id=s['id']))): self.assertIn(self.me(who,op,**args).status_code,(400,403),op)
  for op,args in (('find_computers',{}),('find_start',dict(words='zebra redirect')),('find_look',dict(id=s['id'])),('find_stop',dict(id=s['id']))): self.assertIn(self.http.post('/api/rpc',json=dict(op=op,args=args),headers=hub['auth']).status_code,(400,403),op+' by a key')
 def test_an_agents_key_neither_waits_nor_answers(self):
  hub=_computer('hubbox',client='aihub-1.99.0'); self.addCleanup(store.tokens_revoke,hub['id']); self.wait(hub)
  with unittest.mock.patch('hubweb.portal_login.required',return_value=False): s=self.admin('find_start',words='zebra redirect')['id']
  r=self.http.post('/api/rpc',json=dict(op='agent_key_issue',args=dict(agent='claude')),headers=hub['auth']); self.assertEqual(r.status_code,200,r.text); agent=dict(auth=dict(hub['auth'],Authorization='Bearer '+r.json()['token']))
 
  self.wait(agent,403); self.answer(agent,s,found(hit()),403); r=self.http.post('/api/find-line/wait',headers=self.web,json={}); self.assertEqual(r.status_code,403); self.assertIn(self.http.post('/api/find-line/wait',json={}).status_code,(401,403)); self.assertIn(self.http.post('/api/find-line/answer/'+s,json={}).status_code,(401,403))
 def test_where_the_operations_are(self):
  mine={'find_computers','find_start','find_look','find_stop'}; self.assertLessEqual(mine,set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse(mine&set(operations.DEVICE)); self.assertFalse(any(mine&set(ops) for ops in store.ROLE_OPS.values()))
  import hubweb.mcp_tools as mt; self.assertNotIn('find_start',Path(mt.__file__).read_text(encoding='utf-8'))

class TalkFindEndToEndTests(_Find,_Http):
 """The real client (the receiver's waiting call) and the real page script, over HTTP."""
 def test_the_page_asks_and_the_computer_answers(self):
  import server
  forget(); self.addCleanup(forget); url=hub_here(self,server.app); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True)
  k=store.tokens_create('laptop '+self.t); self.addCleanup(store.tokens_revoke,k['id']); (conf/'config.json').write_text(json.dumps(dict(url=url,token=k['token'],enrolled=1)))
  key='ghp_'+'a1B2c3D4'*5; d=home/'.claude'/'projects'/'-x-shop'; d.mkdir(parents=True)
  rows=[dict(type='user',cwd='/x/shop',message=dict(role='user',content='Why does the zebra redirect loop?')),dict(type='assistant',message=dict(role='assistant',content=[dict(type='text',text=f'The zebra redirect had {key} in it.')]))]
  (d/'11111111-1111-4111-8111-111111111111.jsonl').write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
  (tmp/'line.py').write_text('''import json, os, sys, time
sys.path.insert(0,sys.argv[1]); os.environ['HOME']=sys.argv[2]
import aihub
from pathlib import Path
aihub.CLIENT='aihub-1.99.0'; aihub.fingerprint=lambda: sys.argv[3]
aihub.CONFIG=Path(sys.argv[2])/'.config/ai-hub/config.json'; aihub.AGENT_CONFIG=Path(sys.argv[2])/'.config/ai-hub/agent.json'
from aihubclient import talk_find
talk_find.switch(aihub,True)
talk_find.tick(aihub); print('on',flush=True); sys.stdin.read(1); talk_find.switch(aihub,False); print('off',flush=True); time.sleep(1)
''')
  env={x:v for x,v in os.environ.items() if not x.startswith(('AIHUB','CLAUDE','CODEX','OPENCODE','XDG','http','HTTP'))}; env.update(HOME=str(home),NO_PROXY='127.0.0.1',PYTHONDONTWRITEBYTECODE='1')
  fp=(k['id']*4)[:64]; _sql_run('UPDATE tokens SET last_seen=?,info=?,fingerprint=? WHERE id=?',time.time(),json.dumps(dict(client='aihub-1.99.0',hostname='laptop')),fp,k['id'])
  p=subprocess.Popen([sys.executable,str(tmp/'line.py'),str(ROOT/'client'),str(home),fp],env=env,cwd=str(tmp),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  def end():
   if p.poll() is None: p.kill()
   p.wait(20); p.stdin.close(); p.stdout.close()
  self.addCleanup(end); self.assertEqual(p.stdout.readline(),'on\n'); until=time.monotonic()+30
  while not fl.CALLS.get(k['id']) and time.monotonic()<until: time.sleep(0.02)
  self.assertTrue(fl.CALLS.get(k['id']),'its call waits here')
  s=self.call('find_start',words='ZEBRA redirect'); until=time.monotonic()+30
  while not self.call('find_look',id=s['id'])['over'] and time.monotonic()<until: time.sleep(0.05)
  [a]=[x['answer'] for x in self.call('find_look',id=s['id'])['parts'] if x['computer']=='pc-'+fp[:12]]; [h]=a['hits']; self.assertEqual((h['agent'],h['folder'],h['messages'],a['all']),('claude','shop',1,True)); self.assertNotIn(key,json.dumps(a)); self.assertNotIn(key[:12],json.dumps(a))
  if shutil.which('node'):
   r=subprocess.run(['node',str(ROOT/'portal_tests'/'talk_find_live.js'),url,h['mark']],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stderr[-3000:]+r.stdout[-500:])
  self.assertTrue(p.stdin.write('x') and not p.stdin.flush()); self.assertEqual(p.stdout.readline(),'off\n')

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class TalkFindPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'talk_find_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('talk-find.js: ok',r.stdout)
 def test_it_is_found(self):
  js=(ROOT/'static/js/talk-find.js').read_text('utf-8'); self.assertNotIn('innerHTML',js); page=(ROOT/'static/index.html').read_text('utf-8'); self.assertIn('static/js/talk-find.js',page); self.assertIn('id="talk-find-here"',page); self.assertIn('talkFind',(ROOT/'static/js/search-all.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/find-a-conversation.md').is_file())
