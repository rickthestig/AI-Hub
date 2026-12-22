"""Screenshots in the board's UI review (hub 1.121.0, hubstore/board_shots.py): a worker on UI work is asked for before and after pictures, its
client sends them while its claim is its own, the reviewer gets them (attached for an API leader, listed for a computer), the task pop-up reads
them, and UI work with none is reviewed from the code. The verdict stays PASS or FIX, so the lessons loop keeps working."""
import base64
from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.board_cases import _Base, _t
from hubstore import board as _board
from hubstore import board_shots
from hubweb import operations
__all__=['BoardShotsTests']

PNG=b'\x89PNG\r\n\x1a\n'+b'\x00'*40
JPG=b'\xff\xd8\xff\xe0'+b'\x00'*40
SVG=b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
def b64(raw): return base64.b64encode(raw).decode('ascii')

class BoardShotsTests(_Base):
 def setUp(self):
  super().setUp()
  def gone():
   with store.connect() as c: c.execute('DELETE FROM board_shots'); c.execute('DELETE FROM board_lessons')
  gone(); self.addCleanup(gone)
 def stub(self,*answers):
  calls=[]; queue=list(answers)
  def post(url,body,headers,allow_local):
   calls.append(json.loads(body)); status,text=queue.pop(0) if len(queue)>1 else queue[0]
   return status,json.dumps({'choices':[{'message':{'content':text}}]})
  p=unittest.mock.patch.object(_board,'_board_post',side_effect=post); p.start(); self.addCleanup(p.stop)
  return calls
 def waiting(self):
  """(key, handoff id, prompt) of the one board prompt waiting for any of the test's keys."""
  out=[(k,w['id'],w['prompt']) for k in (self.w1,self.w2,self.s) for w in store.prompt_handoffs_poll(k)['waiting'] if w['from_device']=='web' and w['prompt'].startswith('# ')]
  self.assertEqual(len(out),1,out); return out[0]
 def claimed_ui_task(self):
  self.roster(review='worker')
  tid=store.board_task_add('Restyle the settings page '+self.t,'Fix the layout of settings.html and its CSS at phone widths.',kind='task')['id']
  store.board_tick(); key,hid,prompt=self.waiting(); store.prompt_handoff_claim(key,hid)
  return tid,key,hid,prompt

 def test_the_work_prompt_asks_ui_work_for_pictures(self):
  ui=store.board_task_add('Restyle the dashboard','Update the dashboard CSS.',kind='task')['id']
  plain=store.board_task_add('Speed up the parser '+self.t,'Make parse() faster.',kind='task')['id']
  with store.connect() as c:
   row=lambda i: c.execute('SELECT * FROM board_tasks WHERE id=?',(i,)).fetchone()
   ui_prompt=_board._work_prompt(c,row(ui),None); plain_prompt=_board._work_prompt(c,row(plain),None)
  self.assertIn('Screenshots for the review',ui_prompt); self.assertIn('./shots/',ui_prompt); self.assertIn('do not install one',ui_prompt)
  self.assertNotIn('Screenshots for the review',plain_prompt)
  self.assertTrue(store.board_settings()['ui_shots'])
  store.board_settings_set(ui_shots=False); self.assertFalse(store.board_settings()['ui_shots'])
  with store.connect() as c: self.assertNotIn('Screenshots for the review',_board._work_prompt(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(ui,)).fetchone(),None))
  with self.assertRaises(ValueError): store.board_settings_set(ui_shots='yes')

 def test_pictures_are_kept_with_the_task_and_checked(self):
  tid,key,hid,_=self.claimed_ui_task()
  other=self.w2 if key!=self.w2 else self.w1
  with self.assertRaisesRegex(ValueError,'not yours'): store.board_shot_put(other,hid,'before-settings.png',b64(PNG))
  with self.assertRaisesRegex(ValueError,'Only PNG, JPEG and WebP'): store.board_shot_put(key,hid,'before-settings.png',b64(SVG))
  with self.assertRaisesRegex(ValueError,'name is'): store.board_shot_put(key,hid,'../x.png',b64(PNG))
  with self.assertRaisesRegex(ValueError,'name is'): store.board_shot_put(key,hid,'before-settings.svg',b64(PNG))
  with self.assertRaisesRegex(ValueError,'at most 600 KB'): store.board_shot_put(key,hid,'after-settings.png',b64(PNG+b'\x00'*board_shots.SHOT_MAX))
  with self.assertRaisesRegex(ValueError,'not base64'): store.board_shot_put(key,hid,'after-settings.png','***')
  self.assertEqual(store.board_shot_put(key,hid,'before-settings.png',b64(PNG))['task'],tid)
  store.board_shot_put(key,hid,'after-settings.jpg',b64(JPG))
  store.board_shot_put(key,hid,'after-settings.jpg',b64(JPG+b'\x01'))   # the same side and page: replaced
  [page]=_t(tid)['shots']
  self.assertEqual((page['page'],page['before']['name'],page['after']['name'],page['after']['size']),('settings','before-settings.png','after-settings.jpg',len(JPG)+1))
  got=store.board_shot_read('web',tid,'after-settings.jpg'); self.assertEqual((got['mime'],base64.b64decode(got['data'])),('image/jpeg',JPG+b'\x01'))
  with self.assertRaisesRegex(ValueError,'No such picture'): store.board_shot_read('web',tid,'after-settings.png')
  for i in range(3): store.board_shot_put(key,hid,f'before-p{i}.png',b64(PNG)); store.board_shot_put(key,hid,f'after-p{i}.png',b64(PNG))
  with self.assertRaisesRegex(ValueError,'At most 8 pictures'): store.board_shot_put(key,hid,'before-p9.png',b64(PNG))
  store.prompt_handoff_reply(key,hid,'Done: the layout fits phones now.')
  with self.assertRaisesRegex(ValueError,'not yours'): store.board_shot_put(key,hid,'before-late.png',b64(PNG))   # answered: the claim is over

 def test_the_reviewer_gets_the_pictures_and_a_fix_still_feeds_the_lessons_loop(self):
  tid,key,hid,_=self.claimed_ui_task()
  store.board_shot_put(key,hid,'before-settings.png',b64(PNG)); store.board_shot_put(key,hid,'after-settings.png',b64(PNG))
  store.prompt_handoff_reply(key,hid,'Done: settings.html fits phones.'); store.board_tick(); store.board_tick()
  rkey,rhid,prompt=self.waiting()
  self.assertIn(board_shots.SHOTS_MARK,prompt); self.assertIn('before-settings.png, after-settings.png',prompt); self.assertIn('./shots/',prompt)
  self.assertIn('Answer with your verdict on the first line',prompt)   # the verdict's format is unchanged
  with self.assertRaisesRegex(ValueError,'not yours'): store.board_shots_for_review(rkey,rhid)   # not claimed yet
  store.prompt_handoff_claim(rkey,rhid)
  shots=store.board_shots_for_review(rkey,rhid)['shots']
  self.assertEqual([s['name'] for s in shots],['before-settings.png','after-settings.png']); self.assertEqual(base64.b64decode(shots[0]['data']),PNG)
  store.prompt_handoff_reply(rkey,rhid,'FIX: the save button overlaps the footer in the after picture'); store.board_tick()
  t=_t(tid); self.assertEqual(t['stage'],'fix'); self.assertIn(t['status'],('todo','underway')); self.assertEqual(len(t['shots']),1)   # kept until the next try sends its own
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM board_lessons WHERE task=? AND source='review'",(tid,)).fetchone()[0],1)
  if t['status']=='todo': store.board_tick()
  key2,hid2,prompt2=self.waiting(); store.prompt_handoff_claim(key2,hid2)
  self.assertIn('Screenshots for the review',prompt2)
  store.board_shot_put(key2,hid2,'after-settings.png',b64(JPG))   # a new try: the last try's pictures go
  [page]=_t(tid)['shots']; self.assertIsNone(page['before']); self.assertEqual(page['after']['name'],'after-settings.jpg')

 def test_ui_work_with_no_pictures_is_reviewed_from_the_code(self):
  tid,key,hid,_=self.claimed_ui_task()
  store.prompt_handoff_reply(key,hid,'Done, but no headless browser here.'); store.board_tick(); store.board_tick()
  _,_,prompt=self.waiting()
  self.assertIn('No screenshots came with this work',prompt); self.assertNotIn(board_shots.SHOTS_MARK,prompt)

 def test_an_api_leader_gets_the_pictures_attached_and_a_model_without_pictures_is_asked_again(self):
  self.roster(review='leader')
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.example.com/v1',model='deepseek-chat',key='sk-test-'+'g'*30))
  tid=store.board_task_add('Restyle the settings page '+self.t,'Fix settings.html and its CSS.',kind='task')['id']
  calls=self.stub((200,'PASS'))
  store.board_tick(); key,hid,_=self.waiting(); store.prompt_handoff_claim(key,hid)
  store.board_shot_put(key,hid,'before-settings.png',b64(PNG)); store.board_shot_put(key,hid,'after-settings.webp',b64(b'RIFF\x00\x00\x00\x00WEBPVP8 '+b'\x00'*20))
  store.prompt_handoff_reply(key,hid,'Done.'); calls.clear(); store.board_tick(); store.board_tick()
  self.assertEqual(_t(tid)['status'],'done')
  content=calls[0]['messages'][1]['content']
  self.assertEqual(content[0]['type'],'text'); self.assertIn('attached to this message',content[0]['text'])
  self.assertEqual([x['image_url']['url'][:22] for x in content[1:]],['data:image/png;base64,','data:image/webp;base64'])
  # a model that takes no pictures (HTTP 400) is asked once more without them, and told so
  with store.connect() as c: images=board_shots.shots_api_images(c,[(0,c.execute('SELECT * FROM board_tasks WHERE id=?',(tid,)).fetchone())])
  calls=self.stub((400,'no images'),(200,'PASS'))
  s=store.board_settings()
  with store.connect() as c: ctl=_board._settings(c)['controller']
  self.assertEqual(_board._controller_ask(ctl,'Review it',images=images),'PASS')
  self.assertEqual(len(calls),2); self.assertIsInstance(calls[0]['messages'][1]['content'],list)
  self.assertTrue(calls[1]['messages'][1]['content'].startswith(_board.NO_PICTURES)); self.assertTrue(s['ui_shots'])

 def test_anthropic_leaders_get_image_blocks(self):
  calls=[]
  def post(url,body,headers,allow_local):
   calls.append(json.loads(body)); return 200,json.dumps({'content':[{'type':'text','text':'PASS'}]})
  store.board_settings_set(controller=dict(backend='api',base_url='https://api.anthropic.com/v1',model='claude-test',key='sk-ant-'+'g'*30))
  with store.connect() as c: ctl=_board._settings(c)['controller']
  with unittest.mock.patch.object(_board,'_board_post',side_effect=post):
   self.assertEqual(_board._controller_ask(ctl,'Review it',images=[('image/png',b64(PNG))]),'PASS')
  content=calls[0]['messages'][0]['content']
  self.assertEqual(content[1],{'type':'image','source':{'type':'base64','media_type':'image/png','data':b64(PNG)}})

 def test_an_items_one_review_lists_each_tasks_pictures(self):
  item=store.board_task_add('Redo the portal pages '+self.t,'Two pages.')['id']
  a=store.board_task_add('Restyle the login page','login.html',kind='task')['id']; b=store.board_task_add('Restyle the help page','help.html',kind='task')['id']
  with store.connect() as c:
   for i,k in enumerate((a,b)):
    c.execute("UPDATE board_tasks SET product=?,status='review',stage='batch',created=? WHERE id=?",(item,1000+i,k))
    c.execute("INSERT INTO board_shots(task,handoff,side,page,mime,data,size,created) VALUES(?,?,?,?,?,?,?,?)",(k,'h','after','home','image/png',PNG,len(PNG),1))
   tasks=board_shots._shots_review_tasks(c,c.execute('SELECT * FROM board_tasks WHERE id=?',(item,)).fetchone())
   lines='\n'.join(board_shots.shots_review_lines(c,tasks,True))
  self.assertEqual([n for n,_ in tasks],[1,2])
  self.assertIn(f'Task 1 {a}, page home: task-1-after-home.png (only one side)',lines); self.assertIn(f'Task 2 {b}, page home: task-2-after-home.png',lines)
  self.assertEqual(store.board_shot_read('web',b,'task-2-after-home.png')['name'],'after-home.png')   # the listed name reads too

 def test_removal_and_wiring(self):
  tid,key,hid,_=self.claimed_ui_task()
  store.board_shot_put(key,hid,'before-settings.png',b64(PNG))
  store.board_task_set(tid,status='cancelled'); store.board_task_remove(tid)
  with store.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM board_shots WHERE task=?',(tid,)).fetchone()[0],0)
  self.assertIn('board_shot_put',operations.DEVICE); self.assertIn('board_shots_for_review',operations.DEVICE); self.assertIn('board_shot_read',operations.ADMIN)
  self.assertIn('hubstore.board_shots',[m.__name__ for m in store.MODULES])
  from hubweb import mcp_board; self.assertTrue(callable(mcp_board.board_shot_get))
  from hubstore import access; self.assertIn('board_shot_put',access.READ_OPS)
