"""Conversations with an agent and files with a request (hub 1.241.0; hubstore/talks.py, hubstore/ask_files.py, docs/talk-with-an-agent.md): each
message is a quick task to the computer that has the conversation; one that cannot go on says why and sends nothing; a new start quotes what came
before; nobody sees another person's; files reach the computer that took the task and only a client that knows of them; both go with the
retention times. Over the real HTTP application, where the portal's calls come with no device."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, os, random, re, shutil, signal, string, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
import store
from hubstore import ask_files, talks
from hubweb import operations, sso_ops
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['TalkTests','TalkFileTests','TalkPeopleTests','TalkPageTests']
PNG=b'\x89PNG\r\n\x1a\n'+bytes(range(256))*4

def _computer(label,client='aihub-1.93.0',user='',agents=('claude','codex')):
 import os
 k=store.tokens_create(label,user) if user else store.tokens_create(label); fp=os.urandom(32).hex()
 with store.connect() as c:
  c.execute('UPDATE tokens SET fingerprint=?,info=?,last_seen=? WHERE id=?',(fp,json.dumps(dict(client=client,hostname=label,agents=','.join(agents))),time.time(),k['id']))
 return dict(id=k['id'],pc='pc-'+fp[:12],auth={'Authorization':'Bearer '+k['token'],'X-AIHub-Fingerprint':fp})
def _sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def _clear():
 with store.connect() as c:
  for t in ('talk_turns','talks','ask_files','prompt_handoffs','routing_seen'): c.execute('DELETE FROM '+t)

class _Base(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  single(); _clear(); self.addCleanup(_clear); self.t=tag(); self.pc=_computer('desk-'+self.t); self.addCleanup(store.tokens_revoke,self.pc['id'])
 def call(self,op,_auth=None,_code=200,**args):
  r=self.http.post('/api/rpc',json={'op':op,'args':args},headers=_auth or self.web); self.assertEqual(r.status_code,_code,(op,r.text)); return r.json()
 def take(self,pc=None):
  pc=pc or self.pc; [w]=self.call('prompt_handoffs_poll',pc['auth'])['waiting']; return self.call('prompt_handoff_claim',pc['auth'],handoff_id=w['id'],lease=True)
 def answer(self,h,text='Done.',failed=False,pc=None): return self.call('prompt_handoff_reply',(pc or self.pc)['auth'],handoff_id=h['id'],reply=text,failed=failed)

class TalkTests(_Base):
 def test_a_second_message_goes_on_in_the_same_conversation(self):
  s=self.call('talk_send',message='What is in this folder?',to=self.pc['pc'],agent='claude'); self.assertEqual((s['how'],s['quoted']),('new',0))
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['busy'],g['turns'][0]['status'],g['turns'][0]['said']),(True,'pending','What is in this folder?'))
  self.assertIn('still has your last message',self.call('talk_send',_code=400,id=s['id'],message='And?')['error'])
  h=self.take(); self.assertEqual(h['talk'],dict(id=s['id'],folder=h['id'],resume=False,agent='')); self.assertNotIn('files',h); self.assertEqual(h['prompt'],'What is in this folder?')
  self.call('talk_report',self.pc['auth'],handoff_id=h['id'],agent='claude'); self.call('prompt_handoff_report',self.pc['auth'],handoff_id=h['id'],state='running',detail='Claude Code on desk')
  g=self.call('talk_get',id=s['id'],stamp=g['stamp']); self.assertEqual((g['turns'][0]['status'],g['turns'][0]['doing'],g['agent']),('claimed','Claude Code on desk','claude'))
  self.assertEqual(self.call('talk_get',id=s['id'],stamp=g['stamp']),dict(same=True,stamp=g['stamp']))
  self.answer(h,'Three files.'); [r]=self.call('talks_list')['rows']; self.assertEqual((r['state'],r['new'],r['text'],r['title']),('answered',True,'Three files.','What is in this folder?'))
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['busy'],g['cannot'],g['turns'][0]['reply']),(False,'','Three files.')); self.assertFalse(self.call('talks_list')['rows'][0]['new'])
  n=self.call('talk_send',id=s['id'],message='Name them'); self.assertEqual(n['how'],'resume')
  h2=self.take(); self.assertEqual((h2['talk'],h2['prompt'],h2['agent'],h2['to_device']),(dict(id=s['id'],folder=h['id'],resume=True,agent='claude'),'Name them','claude',self.pc['id']))
  self.answer(h2,'a, b and c'); self.assertEqual([t['reply'] for t in self.call('talk_get',id=s['id'])['turns']],['Three files.','a, b and c'])
 def test_what_cannot_go_on_says_why_and_sends_nothing(self):
  s=self.call('talk_send',message='Remember the number 7',to=self.pc['pc'],agent='claude'); h=self.take(); self.answer(h,'I will: 7.')
  other=self.call('talk_send',id=s['id'],message='Which?',agent='codex'); self.assertEqual(other.get('cannot'),None)   # until the computer says which agent ran it, the hub cannot know
  h=self.take(); self.call('talk_report',self.pc['auth'],handoff_id=h['id'],agent='claude'); self.answer(h,'7')
  got=self.call('talk_send',id=s['id'],message='Which one?',agent='codex'); self.assertIn('codex does not know it',got['cannot']); self.assertNotIn('handoff',got); self.assertFalse(self.call('talk_get',id=s['id'])['busy'])
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps(dict(client='aihub-1.92.0',hostname='desk')),self.pc['id']))
  got=self.call('talk_send',id=s['id'],message='Which one?'); self.assertIn('takes aihub-1.93.0 or newer',got['cannot']); self.assertIn('Update it',self.call('talk_get',id=s['id'])['cannot'])
  n=self.call('talk_send',id=s['id'],message='Which one?',fresh=True); self.assertEqual((n['how'],n['quoted']),('fresh',2))
  h=self.take(); self.assertIn('I will: 7.',h['prompt']); self.assertTrue(h['prompt'].endswith('# The new message\n\nWhich one?')); self.assertEqual((h['talk']['resume'],h['talk']['folder']),(False,h['id']))
  self.assertEqual(self.call('talk_get',id=s['id'])['turns'][-1]['said'],'Which one?'); self.answer(h,'7 again')
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps(dict(client='aihub-1.93.0',hostname='desk')),self.pc['id']))
  self.call('talk_send',id=s['id'],message='Go on'); h=self.take(); self.call('talk_report',self.pc['auth'],handoff_id=h['id'],gone='The folder is gone'); self.answer(h,'The folder is gone',failed=True)
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['cannot'],g['turns'][-1]['gone'],g['turns'][-1]['status']),('The folder is gone','The folder is gone','failed'))
  self.assertEqual(self.call('talk_send',id=s['id'],message='Go on')['cannot'],'The folder is gone')
  n=self.call('talk_send',id=s['id'],message='Go on',fresh=True); self.assertEqual(n['quoted'],3); self.assertEqual(self.take()['prompt'].count('Go on'),1)   # the message that did not get through is not quoted as well
 def test_a_new_start_fits_and_keeps_the_newest(self):
  s=self.call('talk_send',message='first '+'x'*3000,to=self.pc['pc'])
  for i in range(6): h=self.take(); self.answer(h,f'answer {i} '+chr(0x1f600)*9000); self.call('talk_send',id=s['id'],message=f'message {i} '+'y'*3000)
  h=self.take(); self.answer(h,'last answer')
  n=self.call('talk_send',id=s['id'],message='z'*12000,fresh=True); h=self.take(); self.assertLessEqual(len(h['prompt']),20000); self.assertIn('last answer',h['prompt']); self.assertNotIn('answer 0 ',h['prompt']); self.assertGreaterEqual(n['quoted'],1)
  self.answer(h,'ok'); n=self.call('talk_send',id=s['id'],message='w'*20000,fresh=True); self.assertEqual(n['quoted'],0); self.assertEqual(self.take()['prompt'],'w'*20000)
  self.assertIn('at most 20000',self.call('talk_send',_code=400,message='w'*20001)['error']); self.assertEqual(self.call('talk_send',message='half '+chr(92)+'ud83d',to=self.pc['pc'])['how'],'new')
  r=self.http.post('/api/rpc',content='{"op":"talk_send","args":{"message":"half '+chr(92)+'ud83d end","to":"'+self.pc['pc']+'"}}',headers=dict(self.web,**{'Content-Type':'application/json'})); self.assertEqual(r.status_code,200,r.text)
 def test_stop(self):
  s=self.call('talk_send',message='Long work',to=self.pc['pc']); self.assertEqual(self.call('talk_stop',id=s['id']),dict(stopped=True,note='')); self.assertEqual(self.call('talk_get',id=s['id'])['turns'][0]['status'],'cancelled')
  self.call('talk_send',id=s['id'],message='Long work'); h=self.take()
  self.assertIn('may still be running',self.call('talk_stop',id=s['id'])['note'])   # no live view: only the answer is given up
  self.assertIn('not yours',self.call('prompt_handoff_reply',self.pc['auth'],_code=400,handoff_id=h['id'],reply='late')['error'])
  self.call('talk_send',id=s['id'],message='Again',fresh=True); h=self.take(); self.call('prompt_handoff_live',self.pc['auth'],handoff_id=h['id'],chunk='reading the files\n',state='running')
  self.assertEqual(self.call('talk_get',id=s['id'])['turns'][-1]['doing'],'reading the files'); self.assertEqual(self.call('talk_stop',id=s['id']),dict(stopping=True)); self.assertTrue(self.call('talk_get',id=s['id'])['turns'][-1]['stopping'])
  live=self.call('prompt_handoff_live',self.pc['auth'],handoff_id=h['id']); self.assertEqual([x['kind'] for x in live['steers']],['takeover']); self.assertEqual(live['every'],2)
  self.call('prompt_handoff_live',self.pc['auth'],handoff_id=h['id'],done=[dict(id=live['steers'][0]['id'],result='taken_over',detail='folder')])
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['turns'][-1]['status'],g['turns'][-1]['why'],g['busy'],g['cannot']),('cancelled','Stopped',False,'')); self.assertEqual(_sql("SELECT * FROM board_events WHERE task=''"),[])
  self.assertIn('not working',self.call('talk_stop',_code=400,id=s['id'])['error'])
 def test_auto_and_a_task_that_is_passed_on(self):
  b=_computer('lap-'+self.t); self.addCleanup(store.tokens_revoke,b['id'])
  for x in (self.pc,b): self.call('prompt_handoffs_poll',x['auth'])
  s=self.call('talk_send',message='Hello',to='auto'); first=_sql('SELECT routed_to FROM prompt_handoffs WHERE id=?',s['handoff'])[0]['routed_to']; a,z=(self.pc,b) if first==self.pc['id'] else (b,self.pc)
  h=self.take(a); self.answer(h,'usage limit reached',failed=True,pc=a); h=self.take(z); self.assertEqual(h['talk']['folder'],h['id']); self.answer(h,'Hi',pc=z)
  self.call('talk_send',id=s['id'],message='Still there?'); self.assertEqual(self.call('prompt_handoffs_poll',a['auth'])['waiting'],[]); self.assertTrue(self.take(z)['talk']['resume'])   # to the one that has it, not to "auto" again
 def test_go_on_from_a_quick_task(self):
  h=self.call('prompt_handoff_send',prompt='Sum 1 and 2',to=self.pc['pc'],agent='codex'); self.assertIn('no answer yet',self.call('talk_from',_code=400,handoff_id=h['id'])['error'])
  self.answer(self.take(),'3'); [r]=self.call('prompt_handoffs_list'); self.assertTrue(r['goes_on']); s=self.call('talk_from',handoff_id=h['id']); self.assertEqual(self.call('talk_from',handoff_id=h['id']),s)
  self.assertEqual(self.call('prompt_handoffs_list')[0]['talk'],s['id']); self.assertEqual(self.call('talk_links',handoffs=[h['id'],'nope']),{h['id']:s['id']}); self.assertNotIn('goes_on',self.call('prompt_handoffs_list')[0])
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['turns'][0]['said'],g['turns'][0]['reply'],g['cannot']),('Sum 1 and 2','3',''))
  self.call('talk_send',id=s['id'],message='And 4?'); t=self.take(); self.assertEqual((t['talk']['folder'],t['talk']['resume']),(h['id'],True)); self.answer(t)
  p=store.create_project('Talk '+self.t)['id']; b=store.prompt_handoff_create('web','board work',self.pc['pc'],project=p); self.answer(self.take()); self.assertIn('work of the board',self.call('talk_from',_code=400,handoff_id=b['id'])['error'])
 def test_reply_to_what_an_agent_last_did(self):
  self.call('agent_status_report',self.pc['auth'],agent='claude',state='stopped',session='s1',folder='site',task='Fix the footer',result='Changed footer.css'); about=dict(client=self.pc['id'],agent='claude',session='s1')
  s=self.call('talk_send',message='Make it blue',about=about); h=self.take(); self.assertIn('Changed footer.css',h['prompt']); self.assertTrue(h['prompt'].endswith('Make it blue')); self.assertEqual((h['agent'],h['to_device']),('claude',self.pc['id']))
  g=self.call('talk_get',id=s['id']); self.assertEqual((g['title'],g['turns'][0]['said']),('Make it blue','Make it blue')); self.assertIn('No result from that agent',self.call('talk_send',_code=400,message='x',about=dict(about,session='s2'))['error'])
 def test_rename_archive_and_search(self):
  s=self.call('talk_send',message='Write a haiku about rain',to=self.pc['pc']); self.answer(self.take(),'Soft drops on the Roof')
  b=self.call('talk_send',message='Count the logs',to=self.pc['pc']); self.answer(self.take(),'12')
  self.assertEqual([r['id'] for r in self.call('talks_list')['rows']],[b['id'],s['id']]); [r]=self.call('talks_list',q='ROOF')['rows']; self.assertEqual((r['id'],r['text']),(s['id'],'Soft drops on the Roof'))
  self.assertEqual(self.call('talks_list',q='roof logs')['rows'],[]); self.assertEqual(self.call('talk_set',id=s['id'],title=' Poems ')['title'],'Poems'); self.assertIn('Give it a name',self.call('talk_set',_code=400,id=s['id'],title=' ')['error'])
  self.call('talk_set',id=s['id'],archived=True); self.assertEqual([r['id'] for r in self.call('talks_list')['rows']],[b['id']]); self.assertEqual([r['title'] for r in self.call('talks_list',archived=True)['rows']],['Poems'])
  self.call('talk_send',id=s['id'],message='One more'); self.assertEqual([r['id'] for r in self.call('talks_list')['rows']],[s['id'],b['id']])   # writing brings it back
  got=self.call('talks_list',limit=1); self.assertTrue(got['more']); self.assertEqual(len(got['rows']),1)
 def test_messages_go_with_the_retention_time_and_a_hold_keeps_them(self):
  s=self.call('talk_send',message='Old secret plan',to=self.pc['pc']); self.answer(self.take(),'ok'); f=self.call('talk_file_put',name='a.txt',data=enc('hi'))
  self.call('talk_send',id=s['id'],message='Newer',files=[f['id']]); self.answer(self.take(),'fine')
  _sql('UPDATE prompt_handoffs SET created=created-40*86400 WHERE id=?',s['handoff']); store.data_rules_tick(force=True)
  g=self.call('talk_get',id=s['id']); self.assertEqual(([t['said'] for t in g['turns']],g['older_gone'],g['title']),(['Newer'],True,'')); self.assertEqual(len(_sql('SELECT 1 FROM ask_files')),1)
  _sql('UPDATE prompt_handoffs SET created=created-40*86400'); _sql('UPDATE talks SET updated=updated-40*86400'); store.data_rules_tick(force=True); self.assertEqual([_sql('SELECT 1 FROM '+t) for t in ('talks','talk_turns','ask_files')],[[],[],[]])
 def test_writing_after_the_retention_time_keeps_the_conversation(self):
  s=self.call('talk_send',message='Old secret plan',to=self.pc['pc'],agent='claude'); self.answer(self.take(),'Sure'); self.call('talk_send',id=s['id'],message='More'); self.answer(self.take(),'ok')
  def month(): _sql('UPDATE prompt_handoffs SET created=created-31*86400,finished=finished-31*86400'); _sql('UPDATE talks SET updated=updated-31*86400')
  month(); n=self.call('talk_send',id=s['id'],message='Still there?'); self.assertEqual(n['how'],'resume'); g=self.call('talk_get',id=s['id'])
  self.assertEqual(([t['said'] for t in g['turns']],g['older_gone'],g['title'],g['busy']),(['Still there?'],True,'',True)); self.assertEqual([r['id'] for r in self.call('talks_list')['rows']],[s['id']])
  h=self.take(); self.assertEqual((h['talk']['id'],h['talk']['resume']),(s['id'],True)); self.answer(h,'yes'); self.assertEqual(self.call('talk_get',id=s['id'])['turns'][0]['reply'],'yes')
  month(); store.tokens_revoke(self.pc['id']); b=_computer('new-'+self.t); self.addCleanup(store.tokens_revoke,b['id'])   # it cannot go on, and the messages are due to go
  self.assertIn('no longer connected',self.call('talk_send',id=s['id'],message='And now?')['cannot']); g=self.call('talk_get',id=s['id']); self.assertEqual((g['turns'],g['older_gone']),([],True)); self.assertIn('no longer connected',g['cannot'])
  n=self.call('talk_send',id=s['id'],message='And now?',fresh=True,to=b['pc']); self.assertEqual((n['how'],n['quoted']),('new',0)); self.assertEqual(self.take(b)['prompt'],'And now?')   # what was due to go is not quoted
  self.assertEqual([t['n'] for t in self.call('talk_get',id=s['id'])['turns']],[2])
  _sql('DELETE FROM prompt_handoffs'); _sql('UPDATE talks SET updated=updated-7200'); store.data_rules_tick(force=True); self.assertEqual(_sql('SELECT 1 FROM talks'),[])
 def test_places_and_a_removed_computer(self):
  old=_computer('old-'+self.t,'aihub-1.40.0',agents=('codex',)); self.call('prompt_handoffs_poll',self.pc['auth']); got={p['name']:p for p in self.call('talk_places')}
  me,o=got['desk-'+self.t],got['old-'+self.t]; self.assertEqual(([a['id'] for a in me['agents']],me['listens'],me['goes_on'],o['goes_on'],o['takes'],o['listens']),(['claude','codex'],True,True,False,True,False))
  s=self.call('talk_send',message='Hi',to=old['pc']); self.answer(self.take(old),'yo',pc=old); store.tokens_revoke(old['id']); self.assertIn('no longer connected',self.call('talk_get',id=s['id'])['cannot'])
 def test_who_may_call_what(self):
  for op in ('talk_send','talks_list','talk_get','talk_file_put','talk_file_read'): self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE); self.assertIn(op,store.ADMIN_ACTOR_OPS)
  self.assertIn('prompt_handoff_file',operations.DEVICE); self.assertLessEqual({'me_talk_send','me_talk_get','me_talks_list'},set(sso_ops.PERSON)); self.assertLessEqual(sso_ops.PERSON_READS,store.READ_OPS); self.assertNotIn('me_talk_send',store.READ_OPS)
  for op in ('talk_send','talk_get','me_talk_get','talk_file_read'): self.assertEqual(self.call(op,self.pc['auth'],_code=400,id='x')['error'],'Unknown operation')
  s=self.call('talk_send',message='Audited but not quoted '+self.t,to=self.pc['pc']); [e]=[e for e in store.audit_trail_list(op='talk_send',limit=5)['entries'] if e['target']==s['id'] or s['id'] in str(e['detail'])]; self.assertNotIn(self.t,str(e['detail']).replace('desk-'+self.t,''))

class TalkFileTests(_Base):
 def put(self,name='shot.png',data=PNG,_code=200,**kw): return self.call('talk_file_put',_code=_code,name=name,data=base64.b64encode(data).decode(),**kw)
 def test_files_reach_the_computer_that_took_the_task(self):
  a,b=self.put(),self.put('../../etc/notes.txt',b'plain'); self.assertEqual((a['mime'],b['name'],b['mime']),('image/png','notes.txt',''))
  s=self.call('talk_send',message='Look at these',to=self.pc['pc'],files=[a['id'],b['id']]); [t]=self.call('talk_get',id=s['id'])['turns']; self.assertEqual([f['name'] for f in t['files']],['shot.png','notes.txt'])
  self.assertIn('not yours',self.call('prompt_handoff_file',self.pc['auth'],_code=400,handoff_id=s['handoff'],file_id=a['id'])['error'])   # not before it is taken
  h=self.take(); self.assertEqual([(f['name'],f['size']) for f in h['files']],[('shot.png',len(PNG)),('notes.txt',5)]); f=self.call('prompt_handoff_file',self.pc['auth'],handoff_id=h['id'],file_id=a['id']); self.assertEqual(base64.b64decode(f['data']),PNG); self.assertEqual(f['sha256'],sha(PNG))
  other=_computer('spy-'+self.t); self.addCleanup(store.tokens_revoke,other['id']); self.assertIn('not yours',self.call('prompt_handoff_file',other['auth'],_code=400,handoff_id=h['id'],file_id=a['id'])['error'])
  self.assertEqual(base64.b64decode(self.call('talk_file_read',id=a['id'])['data']),PNG); self.answer(h,'seen'); self.assertIn('not yours',self.call('prompt_handoff_file',self.pc['auth'],_code=400,handoff_id=h['id'],file_id=a['id'])['error'])
  n=self.call('talk_send',id=s['id'],message='Start over',fresh=True); h=self.take(); self.assertEqual([f['name'] for f in h['files']],['notes.txt','shot.png']); self.assertEqual(n['how'],'fresh')   # a new start has the earlier files too
 def test_a_message_sent_again_takes_its_files_along(self):
  s=self.call('talk_send',message='Hello',to=self.pc['pc']); self.answer(self.take(),'ok'); a,b=self.put(),self.put('notes.txt',b'plain')
  m=self.call('talk_send',id=s['id'],message='Read these',files=[a['id'],b['id']]); self.call('talk_stop',id=s['id'])
  n=self.call('talk_send',id=s['id'],message='Read these',again=m['handoff']); self.assertEqual([f['name'] for f in self.call('talk_get',id=s['id'])['turns'][-1]['files']],['shot.png','notes.txt'])
  h=self.take(); self.assertEqual((h['id'],[f['name'] for f in h['files']]),(n['handoff'],['shot.png','notes.txt'])); self.assertEqual(base64.b64decode(self.call('prompt_handoff_file',self.pc['auth'],handoff_id=h['id'],file_id=h['files'][0]['id'])['data']),PNG)
  self.answer(h,'no',failed=True); more=self.put('more.txt',b'more'); m=self.call('talk_send',id=s['id'],message='Read these',again=n['handoff'],files=[more['id']],fresh=True)
  h=self.take(); self.assertEqual([f['name'] for f in h['files']],['shot.png','notes.txt','more.txt']); self.answer(h,'no',failed=True)   # a new start has the earlier files too: each once
  ids=[self.put(f'{i}.txt',b'x')['id'] for i in range(8)]; self.assertIn('At most 10 files',self.call('talk_send',_code=400,id=s['id'],message='x',again=m['handoff'],files=ids)['error'])
  with unittest.mock.patch.object(ask_files,'FILES_TOTAL',len(PNG)+8): self.assertIn('too large together',self.call('talk_send',_code=400,id=s['id'],message='x',again=m['handoff'])['error'])
  o=self.call('talk_send',message='Other',to=self.pc['pc']); self.answer(self.take())
  for bad in (dict(id=o['id'],again=m['handoff']),dict(id=s['id'],again='nope'),dict(to=self.pc['pc'],again=m['handoff']),dict(id=s['id'],again=[1])): self.assertIn('no longer here',self.call('talk_send',_code=400,message='x',**bad)['error'],bad)   # only from the same conversation
 def test_names_sizes_counts_and_secrets(self):
  for bad in ('..','.env','key.pem','con','  ','a/'): self.assertIn('name' if bad not in ('.env','key.pem') else 'secrets',self.put(bad,b'x',_code=400)['error'],bad)
  self.assertEqual(self.put('C:\\Users\\me\\r'+chr(233)+'sum'+chr(233)+'?.txt',b'x')['name'],'r'+chr(233)+'sum'+chr(233)+'_.txt'); self.assertEqual(len(self.put('n'*300+'.txt',b'x')['name']),120); self.assertIn('empty',self.put('a.txt',b'',_code=400)['error']); self.assertIn('base64',self.call('talk_file_put',_code=400,name='a.txt',data='***')['error'])
  with unittest.mock.patch.object(ask_files,'FILE_MAX',100): self.assertIn('too large',self.put('a.bin',b'x'*101,_code=400)['error'])
  ids=[self.put(f'{i}.txt',b'x'*60)['id'] for i in range(11)]; self.assertIn('At most 10 files',self.call('talk_send',_code=400,message='x',to=self.pc['pc'],files=ids)['error'])
  with unittest.mock.patch.object(ask_files,'FILES_TOTAL',100): self.assertIn('too large together',self.call('talk_send',_code=400,message='x',to=self.pc['pc'],files=ids[:2])['error'])
  self.assertEqual(_sql('SELECT * FROM talks'),[]); self.assertEqual(_sql('SELECT * FROM prompt_handoffs'),[])   # refused: nothing half made
  self.call('talk_file_drop',id=ids[0]); self.assertIn('no longer here',self.call('talk_send',_code=400,message='x',to=self.pc['pc'],files=ids[:1])['error'])
  got=self.put('conf.txt',b'token ghp_'+''.join(random.sample(string.ascii_letters+string.digits,36)).encode()); self.assertTrue(got.get('warnings'),got)
  _sql('UPDATE ask_files SET created=created-90000'); self.put('new.txt',b'x'); self.assertEqual([r['name'] for r in _sql('SELECT name FROM ask_files')],['new.txt'])
 def test_an_old_client_is_told_about_and_never_takes_them(self):
  old=_computer('old-'+self.t,'aihub-1.92.0'); self.addCleanup(store.tokens_revoke,old['id']); f=self.put()
  why=self.call('talk_send',_code=400,message='x',to=old['pc'],files=[f['id']])['error']; self.assertIn('cannot take files yet',why); self.assertIn('aihub.py update',why); self.assertEqual(_sql('SELECT * FROM prompt_handoffs'),[])
  self.assertIn('cannot take files yet',self.call('prompt_handoff_send',_code=400,prompt='x',to=old['pc'],files=[f['id']])['error']); self.assertIn('connected app',self.call('prompt_handoff_send',_code=400,prompt='x',to=self.app(),files=[f['id']])['error'])
  h=self.call('prompt_handoff_send',prompt='for anyone',files=[f['id']]); self.assertEqual(self.call('prompt_handoffs_poll',old['auth'])['waiting'],[]); self.assertIn('aihub-1.93.0',self.call('prompt_handoff_claim',old['auth'],_code=400,handoff_id=h['id'])['error'])
  self.assertEqual(self.take()['files'][0]['name'],'shot.png'); self.answer(h)
  store.tokens_revoke(self.pc['id']); self.call('prompt_handoffs_poll',old['auth']); f=self.put(); said=self.http.post('/api/rpc',json={'op':'talk_send','args':dict(message='x',to='auto',files=[f['id']])},headers=self.web).text; self.assertRegex(said,'No computer can take files yet|needs an update to take files')   # which one depends on the computers other tests left
  self.pc=_computer('desk2-'+self.t); self.addCleanup(store.tokens_revoke,self.pc['id']); r=self.call('talk_send',message='x',to='auto',files=[self.put()['id']]); self.assertIn('needs an update to take files',r['note'])
 def app(self):
  import secrets
  id='oc_'+secrets.token_hex(6)
  with store.connect() as c: c.execute("INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)",(id,'Connector: '+id,id,time.time()))
  self.addCleanup(store.tokens_revoke,id); return id
 def test_a_board_items_files_go_to_whoever_works_on_it_and_not_into_the_project(self):
  p=store.create_project('Files '+self.t)['id']; f=self.put('mock.png'); t=self.call('board_task_add',title='Paint it',project_id=p,kind='task',files=[f['id']]); self.addCleanup(_sql,'DELETE FROM board_tasks WHERE id=?',t['id'])
  self.assertEqual([x['name'] for x in t['files']],['mock.png'])
  with store.connect() as c: row=c.execute('SELECT * FROM board_tasks WHERE id=?',(t['id'],)).fetchone(); prompt=store._work_prompt(c,row,None); old=_computer('old-'+self.t,'aihub-1.90.0'); blocked=ask_files.files_block(c,row,old['pc']); fine=ask_files.files_block(c,row,self.pc['pc'])
  self.addCleanup(store.tokens_revoke,old['id']); self.assertIn('- mock.png (',prompt); self.assertIn('do not save them into the project',prompt); self.assertEqual((blocked,fine),(ask_files.OLD_CLIENT,''))
  h=store.prompt_handoff_create('web',prompt,self.pc['pc'],project=p,long=True,background=True); _sql("UPDATE board_tasks SET handoff=?,status='underway' WHERE id=?",h['id'],t['id'])
  got=self.take(); self.assertEqual([x['name'] for x in got['files']],['mock.png']); self.assertEqual(store.get_project(p)['revision'],0); self.assertEqual(base64.b64decode(self.call('talk_file_read',id=f['id'])['data']),PNG)
  _sql("UPDATE board_tasks SET status='done',updated=? WHERE id=?",time.time()-40*86400,t['id'])
  with store.connect() as c: ask_files.files_tidy(c)
  self.assertEqual(_sql('SELECT 1 FROM ask_files'),[])
 def test_a_projects_deletion_takes_its_board_files(self):
  p=store.create_project('Gone '+self.t)['id']; f=self.put(); t=self.call('board_task_add',title='x',project_id=p,kind='task',files=[f['id']]); self.addCleanup(_sql,'DELETE FROM board_tasks WHERE id=?',t['id']); store.project_delete(p,p); self.assertEqual(_sql('SELECT 1 FROM ask_files'),[])

class TalkPeopleTests(AdminBase):
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear); self.t=tag()
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_everybody_has_their_own(self):
  sam=self.session('ts-'+self.t); s=self.person('ts-'+self.t); mia=self.session('tm-'+self.t); m=self.person('tm-'+self.t); own,_=self.make_admin('to-'+self.t,'owner')
  sp,mp,hub=_computer('sam-'+self.t,user=s),_computer('mia-'+self.t,user=m),_computer('hub-'+self.t)
  for k in (sp,mp,hub): self.addCleanup(store.tokens_revoke,k['id'])
  self.assertEqual([p['name'] for p in self.ok(self.me(sam,'me_talk_places'))],['sam-'+self.t]); self.assertNotIn('sam-'+self.t,[p['name'] for p in self.ok(self.me(own,'talk_places'))])
  self.assertEqual(self.me(sam,'me_talk_send',message='hi',to=mp['pc']).status_code,403); self.assertEqual(self.me(sam,'me_talk_send',message='hi',to=hub['pc']).status_code,403); self.assertEqual(self.me(sam,'talk_send',message='hi').status_code,400)
  a=self.ok(self.me(sam,'me_talk_send',message='Mine '+self.t,to=sp['pc'])); self.assertEqual([p['prompt'] for p in store.prompt_handoffs_poll(sp['id'])['waiting']],['Mine '+self.t]); self.assertEqual(store.prompt_handoffs_poll(hub['id'])['waiting'],[])
  h=store.prompt_handoff_claim(sp['id'],a['handoff']); store.prompt_handoff_reply(sp['id'],a['handoff'],'hello Sam')
  self.assertEqual(self.ok(self.me(sam,'me_talk_get',id=a['id']))['turns'][0]['reply'],'hello Sam'); self.assertEqual(h['talk']['folder'],h['id'])
  for tok,op in ((mia,'me_talk_get'),(own,'talk_get')): r=self.me(tok,op,id=a['id']); self.assertEqual(r.status_code,400); self.assertIn('No such conversation of yours',r.json()['error'])
  for op,kw in (('me_talk_send',dict(message='x',id=a['id'])),('me_talk_set',dict(id=a['id'],title='x')),('me_talk_stop',dict(id=a['id'])),('me_talk_message',dict(handoff_id=a['handoff']))): self.assertEqual(self.me(mia,op,**kw).status_code,400,op)
  self.assertEqual(self.ok(self.me(mia,'me_talks_list'))['rows'],[]); self.assertEqual(self.ok(self.me(own,'talks_list'))['rows'],[]); self.assertEqual(self.me(own,'talk_from',handoff_id=a['handoff']).status_code,400)
  f=self.ok(self.me(sam,'me_talk_file_put',name='a.txt',data=enc('x'))); self.assertEqual(self.me(mia,'me_talk_file_read',id=f['id']).status_code,400); self.assertEqual(self.me(mia,'me_talk_send',message='x',to=mp['pc'],files=[f['id']]).status_code,400)
  b=self.ok(self.me(sam,'me_talk_send',id=a['id'],message='more',files=[f['id']])); self.assertEqual(b['how'],'resume'); self.assertEqual(store.prompt_handoff_claim(sp['id'],b['handoff'])['files'][0]['name'],'a.txt')
  c=self.ok(self.me(own,'talk_send',message='Co-owner '+self.t,to=hub['pc'])); self.assertEqual(len(self.ok(self.me(own,'talks_list'))['rows']),1); self.assertNotIn(c['id'],[r['id'] for r in talks.talks_list('')['rows']])   # the hub's own account does not see a co-owner's either
  store.key_policy(self.ps(s),True,False); self.assertEqual(self.me(sam,'me_talk_send',id=a['id'],message='no').status_code,403); self.assertEqual(self.me(sam,'me_talk_get',id=a['id']).status_code,200)
  out=json.dumps(store.person_export(s)); self.assertIn('Mine '+self.t,out)
 def test_a_co_owner_replies_to_what_an_agent_last_did(self):
  own,own_u=self.make_admin('own-'+self.t,'owner'); aud,_=self.make_admin('aud-'+self.t,'auditor'); pc=_computer('desk-'+self.t); self.addCleanup(store.tokens_revoke,pc['id'])
  with store.connect() as c: c.execute('INSERT INTO agent_results(device,agent,session,project,text,at) VALUES(?,?,?,?,?,?)',(pc['id'],'claude','s-'+self.t,'','I fixed it',time.time()))
  about=dict(client=pc['id'],agent='claude',session='s-'+self.t); r=self.me(own,'talk_send',message='Thanks, and?',about=about); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual([x['id'] for x in self.me(own,'talks_list').json()['rows']],[r.json()['id']]); self.assertEqual(talks.talks_list('')['rows'],[]); self.assertIn('I fixed it',_sql('SELECT prompt FROM prompt_handoffs WHERE id=?',r.json()['handoff'])[0]['prompt'])
  self.assertEqual(self.me(aud,'talk_send',message='Me too',about=about).status_code,403)

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class TalkPageTests(_Base):
 """The page itself: on its own, and against this hub over HTTP with the real client running a stand-in agent."""
 def node(self,**env):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'talk_test.js')],capture_output=True,text=True,timeout=240,env=dict(os.environ,**env)); self.assertEqual(r.returncode,0,r.stderr+r.stdout); return r.stdout
 def test_the_page(self): self.assertIn('talk.js: ok',self.node())
 @unittest.skipIf(sys.platform=='win32','the stand-in agent is a script')
 def test_from_the_page_to_the_agent_and_back(self):
  import uvicorn, server
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/, as in EndToEnd
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  uv=uvicorn.Server(uvicorn.Config(remote,host='127.0.0.1',port=0,log_level='error',lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start()
  self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  url=f"http://127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}"
  tmp=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,tmp,True); home=tmp/'home'; bin_=tmp/'bin'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); bin_.mkdir()
  shutil.copytree(ROOT/'client',tmp/'client',ignore=shutil.ignore_patterns('__pycache__','tests')); main=tmp/'client'/'aihub.py'
  code=main.read_text(); v=re.search(r"(?m)^CLIENT='aihub-(\d+)\.(\d+)\.\d+'",code)
  if (int(v[1]),int(v[2]))<ask_files.FILES_CLIENT: main.write_text(code.replace(v[0],"CLIENT='aihub-%d.%d.0'"%ask_files.FILES_CLIENT))   # the number is set when a release is put together
  agent=re.search(r"AGENT = r'''(.*?)'''",(ROOT/'client'/'tests'/'test_task_talk.py').read_text(),re.S)[1]; (bin_/'claude').write_text(agent%dict(python=sys.executable)); (bin_/'claude').chmod(0o755)
  key=store.tokens_create('page-'+self.t); self.addCleanup(store.tokens_revoke,key['id']); store.tokens_revoke(self.pc['id'])
  (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token']))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='auto',agent='claude',**{'from':['web']}),alerts=dict(mode='off'))))
  env={k:v for k,v in os.environ.items() if not k.startswith(('AIHUB','CLAUDE','CODEX','DISPLAY','DBUS','XDG'))}
  env.update(HOME=str(home),FAKE_HOME=str(home),CLAUDE_CONFIG_DIR=str(home/'.claude'),PATH=str(bin_)+':/usr/bin:/bin',AIHUB_CONFIG=str(conf/'config.json'),PYTHONDONTWRITEBYTECODE='1')
  log=open(tmp/'log','w+'); run=subprocess.Popen([sys.executable,str(main),'--config',str(conf/'config.json'),'agent','--interval','5'],cwd=str(home),env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
  def stop():
   try: os.killpg(run.pid,signal.SIGTERM)
   except ProcessLookupError: pass
   run.wait(20); log.close()
  self.addCleanup(stop)
  end=time.time()+90
  while time.time()<end and not (pc:=re.search(r'computer (pc-[0-9a-f]+)',(tmp/'log').read_text())): time.sleep(0.2)
  self.assertTrue(pc,(tmp/'log').read_text()[-3000:])
  try: out=json.loads(self.node(AIHUB_TALK_HUB=url,AIHUB_TALK_COMPUTER=pc[1]))
  except (AssertionError,subprocess.TimeoutExpired) as e: log.flush(); self.fail(str(e)+'\n'+(tmp/'log').read_text()[-3000:])
  self.assertRegex(out['hash'],'^#talk/tk_[0-9a-f]{16}$'); self.assertIn('Remember the number 7',out['one']); self.assertRegex(out['all'],r'Remember the number 7.*Which number\?'); self.assertIn('note.txt',out['files']); self.assertEqual(out['box'],'')
  [first,second]=self.call('talk_get',id=out['hash'].split('/')[1])['turns']; self.assertEqual((first['how'],second['how'],second['status']),('new','resume','answered'))
  [note]=list((conf/'tasks'/first['handoff']).rglob('note.txt')); self.assertEqual(note.read_text(),'note for the agent')
  self.assertFalse((conf/'tasks'/second['handoff']).exists())
