"""Folders outside a board task's own (hub 1.98.0, hubstore/board_folders.py): a worker's NEED FOLDER line or the leader's plan asks for one,
the task waits for a person's OK in the approvals inbox (kind folder), allowed folders go into its prompt and to the computer that took it
(board_task_access: read only for reviews and breakdowns), declined ones are not asked again, the portal allows one on a task or a whole item,
and paths that are never allowed."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hubstore import board as _board
from hubstore import board_folders as _bf
from hubweb import operations
from hub_tests.board_cases import _Base, _clear as _board_clear, _t, _task
__all__=['BoardFolderTests']

def _clear():
 _board_clear()
 with store.connect() as c:
  for t in ('board_folders','board_tools','board_tools_use'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM approval_decisions WHERE kind='folder'")

class BoardFolderTests(_Base):
 def setUp(self):
  super().setUp(); _clear(); self.addCleanup(_clear)
  self.p=store.create_project('Folders '+self.t)['id']
 def waiting(self): return [w for w in store.approvals_inbox()['waiting'] if w['kind']=='folder']
 def leader(self,plan):
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'t'*30))
  def post(url,body,headers,allow_local): return 200,json.dumps({'choices':[{'message':{'content':json.dumps(plan)}}]})
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
 def test_a_worker_asks_for_a_folder_waits_for_your_ok_and_gets_it(self):
  self.roster(review='off')
  t=store.board_task_add('Publish the site','',project_id=self.p,kind='task'); store.board_tick()
  hid,prompt,_,_=_task(self.w1); self.assertIn('NEED FOLDER: /absolute/path | read or write | why',prompt)
  store.prompt_handoff_reply(self.w1,hid,'Built it in my folder.\nNEED FOLDER: /srv/www/site | write | copy the build into the web root\nNEED FOLDER: /etc/nginx | read')
  store.board_tick()
  got=_t(t['id']); self.assertEqual((got['status'],got['stage'],got['note']),('todo','fix',_bf.FOLDER_WAIT))
  self.assertEqual([(f['path'],f['access'],f['state']) for f in got['folders']],[('/srv/www/site','write','needs_ok')])
  events=' '.join(e['text'] for e in got['events']); self.assertIn('Needs your OK on a folder outside its own',events); self.assertIn('system folder',events)
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'todo')   # nothing goes out before the OK
  [w]=self.waiting(); self.assertEqual(w['id'],'folder:'+got['folders'][0]['id']); self.assertEqual((w['path'],w['access'],w['board_id']),('/srv/www/site','write',t['id']))
  self.assertIn('read and change /srv/www/site',w['what'])
  done=store.approval_approve(w['id']); self.assertEqual(done['decision'],'approved'); self.assertEqual(self.waiting(),[])
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
  hid,prompt,_,_=_task(self.w1)
  self.assertIn('Folders outside your task folder you may use: /srv/www/site (read and write)',prompt); self.assertIn(_bf.FOLDER_CARRY_ON,prompt)
  with self.assertRaisesRegex(ValueError,'not a board task this computer has taken'): store.board_task_access(self.w1,hid)   # not claimed yet
  store.prompt_handoff_claim(self.w1,hid)
  got=store.board_task_access(self.w1,hid)
  self.assertEqual(got,dict(task=t['id'],board=True,use_tools=True,folders=[dict(path='/srv/www/site',access='write')]))
  with self.assertRaisesRegex(ValueError,'not a board task this computer has taken'): store.board_task_access(self.w2,hid)
  store.prompt_handoff_reply(self.w1,hid,'Copied it. Done.'); store.board_tick()
  self.assertEqual(_t(t['id'])['status'],'done')
 def test_a_declined_folder_lets_it_go_ahead_and_is_not_asked_again(self):
  self.roster(review='off')
  t=store.board_task_add('Publish','',project_id=self.p,kind='task'); store.board_tick()
  hid,_,_,_=_task(self.w1); store.prompt_handoff_reply(self.w1,hid,'NEED FOLDER: /srv/www | write | web root'); store.board_tick()
  [w]=self.waiting(); store.approval_decline(w['id'])
  store.board_tick(); self.assertEqual(_t(t['id'])['status'],'underway')
  hid,prompt,_,_=_task(self.w1); self.assertIn('Not allowed: /srv/www (write)',prompt)
  store.prompt_handoff_reply(self.w1,hid,'Could not copy it.\nNEED FOLDER: /srv/www/site | write | again'); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'done'); self.assertEqual(self.waiting(),[])   # inside a declined folder: dropped, it finishes
  self.assertIn('declined before',' '.join(e['text'] for e in got['events']))
 def test_the_leader_names_a_folder_on_a_task(self):
  self.roster(review='off')
  self.leader({'tasks':[{'title':'Deploy it','folders':[{'path':'/srv/app','access':'write','reason':'the live copy'},{'path':'/root/x','access':'read'}]}]})
  item=store.board_task_add('Ship the app',project_id=self.p); store.board_tick()
  got=_t(item['id']); self.assertEqual([(f['path'],f['state']) for f in got['folders']],[('/srv/app','needs_ok')])
  self.assertIn('cannot have',' '.join(e['text'] for e in got['events']))
  store.board_tick(); self.assertEqual(_t(item['id'])['status'],'todo')
  store.approval_approve(self.waiting()[0]['id']); store.board_tick(); self.assertEqual(_t(item['id'])['status'],'underway')
 def test_the_portal_allows_a_folder_on_an_item_for_all_its_tasks_and_removes_it(self):
  self.roster(review='off')
  self.leader({'tasks':[{'title':'One'},{'title':'Two'}]})
  item=store.board_task_add('Two parts',project_id=self.p); store.board_tick()
  got=store.board_folder_allow(item['id'],'/data/shared/','read','reference data')
  self.assertEqual([(f['path'],f['access'],f['state']) for f in got['folders']],[('/data/shared','read','allowed')])
  self.assertIn('for all its tasks',' '.join(e['text'] for e in _t(item['id'])['events']))
  kid=[x for x in store.board_list()['columns']['todo'] if x['product']==item['id']][0]
  self.assertEqual([(f['path'],f['from_item']) for f in _t(kid['id'])['folders']],[('/data/shared',True)])
  store.board_tick(); hid,prompt,_,_=_task(self.w1); self.assertIn('/data/shared (read only',prompt)
  store.prompt_handoff_claim(self.w1,hid); self.assertEqual(store.board_task_access(self.w1,hid)['folders'],[dict(path='/data/shared',access='read')])
  store.board_folder_remove(got['folders'][0]['id']); self.assertEqual(_t(kid['id'])['folders'],[])
  self.assertEqual(store.board_task_access(self.w1,hid)['folders'],[])
  with self.assertRaisesRegex(ValueError,'bf_'): store.board_folder_remove('nope')
 def test_review_gets_read_only_and_use_tools_off_is_passed_on(self):
  self.roster(review='worker')
  t=store.board_task_add('Change the page','',project_id=self.p,kind='task',use_tools=False)
  store.board_folder_allow(t['id'],'/srv/www','write','web root'); store.board_tick()
  hid,_,_,_=_task(self.w1); store.prompt_handoff_claim(self.w1,hid)
  self.assertEqual(store.board_task_access(self.w1,hid),dict(task=t['id'],board=True,use_tools=False,folders=[dict(path='/srv/www',access='write')]))
  store.prompt_handoff_reply(self.w1,hid,'Changed it.'); store.board_tick(); store.board_tick()
  got=_t(t['id']); self.assertEqual(got['status'],'review')
  key=next(k for k in (self.w1,self.w2,self.s) if [w for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')])
  hid,_,_,_=_task(key); store.prompt_handoff_claim(key,hid)
  self.assertEqual(store.board_task_access(key,hid)['folders'],[dict(path='/srv/www',access='read')])
 def test_paths_that_are_never_allowed(self):
  t=store.board_task_add('Any','',project_id=self.p,kind='task')
  for p in ('/srv/www','/home/pat/server/app/www','D:/Sites/x','C:/Users/pat/proj',chr(92).join(('C:','Users','pat','proj'))):
   store.board_folder_allow(t['id'],p,'read')
  for bad in ('/','/etc/x','/home/pat','/home','/var','/home/pat/.ssh/keys','~/x','srv/www','/srv/../etc','C:/Windows/x','C:/Users/pat',
   '/home/pat/.config/ai-hub/x','/srv/*','//server/share','C:',''):
   with self.assertRaises(ValueError,msg=bad): store.board_folder_allow(t['id'],bad,'read')
  with self.assertRaisesRegex(ValueError,'read or write'): store.board_folder_allow(t['id'],'/srv/x','all')
  store.board_task_set(t['id'],status='cancelled')
  with self.assertRaisesRegex(ValueError,'finished'): store.board_folder_allow(t['id'],'/srv/y','read')
  store.board_task_remove(t['id'])
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM board_folders WHERE task=?',(t['id'],)).fetchone())
 def test_reading_need_folder_lines(self):
  got,bad=_bf.folders_from_reply('Text\n- NEED FOLDER: `/srv/a` | read | look\n**NEED FOLDER:** /srv/b\nneed_folder: /srv/c | Write it | x | y\nNEED FOLDER: /etc')
  self.assertEqual([(f['path'],f['access'],f['reason']) for f in got],[('/srv/a','read','look'),('/srv/b','write',''),('/srv/c','write','x y')])
  self.assertEqual(len(bad),1)
 def test_the_operations(self):
  self.assertIn('board_folder_allow',operations.ADMIN); self.assertIn('board_folder_remove',operations.ADMIN)
  self.assertIn('board_task_access',operations.DEVICE); self.assertIn('board_task_access',store.READ_OPS)
  from hubstore import approvals; self.assertIn('folder',approvals.KINDS)
  import inspect; self.assertIn('"folders"',inspect.getsource(_board._breakdown_prompt))
