"""One after another (hub 1.301.0, docs/one-after-another.md, static/js/go-through.js): a yes names the version that was read, and the page's own scripts going
through what waits, against a hub of their own."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json as _json, re as _re, shutil as _shutil, subprocess as _subprocess
import store
from hub_tests.board_cases import _t
from hub_tests.worklog_p1_cases import _Work
from hub_tests.admins_cases import AdminBase
__all__=['GoThroughVersionTests','GoThroughRolesTests','GoThroughPageTests','GoThroughLiveTests']
_read=lambda p:(ROOT/p).read_text(encoding='utf-8')
MOVED='changed since you read it'
def _needs(tid):
 with store.connect() as c: c.execute("UPDATE board_tasks SET status='needs_you',note='',updated=? WHERE id=?",(time.time(),tid))

class GoThroughVersionTests(_Work):
 def done(self,old='x=1',new='x=2'):
  self.roster(review='off'); tid=self.add('Change the app'); self.go(tid,'Changed src/app.py.',[dict(path='src/app.py',old=old,new=new)]); _needs(tid); return tid
 def test_a_task_is_accepted_as_it_was_read_or_not_at_all(self):
  tid=self.done(); g=store.review_guide(task=tid); self.assertRegex(g['seen'],'^[0-9a-f]{32}$'); self.assertEqual(g['waits'],'')
  save(self.p,{'README.md':'# Mine\n'},'somebody else saves another file'); self.assertEqual(store.review_guide(task=tid)['seen'],g['seen'])   # not this task's work: the same change
  with store.connect() as c: c.execute("UPDATE board_tasks SET status='todo' WHERE id=?",(tid,))
  store.board_task_reply(tid,'Make it 5',seen=g['seen']); store.board_tick(); time.sleep(.02); self.go(tid,'Changed it again.',[dict(path='src/app.py',old='x=2',new='x=5')]); _needs(tid)
  now=store.review_guide(task=tid)['seen']; self.assertNotEqual(now,g['seen'])
  with self.assertRaisesRegex(ValueError,MOVED): store.board_task_set(tid,status='done',was=dict(status='needs_you',change=g['seen']))
  with self.assertRaisesRegex(ValueError,MOVED): store.board_task_reply(tid,'About the old one',seen=g['seen'])
  self.assertEqual(_t(tid)['status'],'needs_you'); self.assertNotIn('About the old one',str(_t(tid)))
  with self.assertRaisesRegex(ValueError,'changed since you opened it'): store.board_task_set(tid,status='done',was=dict(status='review',change=now))
  for bad in ('',7,'z'*32,None):
   with self.assertRaises(ValueError,msg=repr(bad)): store.board_task_set(tid,status='done',was=dict(change=bad))
  store.board_task_set(tid,status='done',was=dict(status='needs_you',change=now)); self.assertEqual(_t(tid)['status'],'done')
 def test_a_task_without_a_change_to_read_refuses_a_version(self):
  self.roster(review='off'); tid=self.add('Nothing saved')
  with self.assertRaisesRegex(ValueError,MOVED): store.board_task_set(tid,status='done',was=dict(change='0'*32))
  store.board_task_set(tid,status='done')   # and the button in the task itself is as before
 def test_a_waiting_change_is_approved_as_it_was_read(self):
  k=store.tokens_create('Ag '+self.t)['id']; ch=store.propose_change(self.p,1,'Fix',[dict(path='src/app.py',content='x=2\n')],auth=k)['id']; g=store.review_guide(item=ch); self.assertEqual(g['waits'],ch)
  save(self.p,{'src/app.py':'x=9\n'},'the same file moves on')
  with self.assertRaisesRegex(ValueError,MOVED): store.approval_approve_as(ch,seen=g['seen'])
  store.approval_decline(ch); rev_=store.get_project(self.p,history=False)['revision']
  ch=store.propose_change(self.p,rev_,'Fix',[dict(path='src/app.py',old='x=9',new='x=2')],auth=k)['id']; g=store.review_guide(item=ch); save(self.p,{'README.md':'# Mine\n'},'another file')
  store.approval_approve_as(ch,seen=g['seen']); self.assertEqual(store.read_file(self.p,'src/app.py',include_base64=False)['text'],'x=2\n')
  with self.assertRaises(ValueError): store.approval_approve_as(ch,seen=g['seen'])
 def test_a_task_and_its_waiting_change_are_one_version(self):
  self.roster(review='off'); store.board_settings_set(merge_reviewed=False); self.addCleanup(lambda: store.board_settings_set(merge_reviewed=True))
  tid=self.add('Fix the page'); hid=_t(tid)['handoff']; key=self.key_for(hid); store.prompt_handoff_claim(key,hid)
  ch=store.propose_change(self.p,1,'Fix',[dict(path='src/app.py',old='x=1',new='x=2')],auth=key,worker_handoff=hid)['id']; store.prompt_handoff_reply(key,hid,'Staged.'); store.board_tick()
  g=store.review_guide(task=tid); self.assertEqual((g['waits'],g['seen']),(ch,store.review_guide(item=ch)['seen']))
 def test_a_deploy_on_its_page_names_its_revision(self):
  d=store.tokens_create('home-'+self.t)['id']; store.home_set(self.p,d); store.approval_rule_set('deploys','approve',project_id=self.p); store.patch_files(self.p,1,'two',[dict(path='README.md',content='# Two\n')],auth=self.w1)
  it=next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='deploy' and i['project']==self.p); [x]=[x for x in store.decision_page(it['id'])['items'] if x['id']==it['id']]
  self.assertEqual(x['revision'],it['revision']); store.approval_approve_as(it['id'],x['revision'])

class GoThroughRolesTests(AdminBase):
 def test_seen_opens_nothing_that_was_closed(self):
  web=lambda op,ok=200,**a: (lambda r: (self.assertEqual(r.status_code,ok,(op,r.text)),r.json())[1])(self.http.post('/api/rpc',json=dict(op=op,args=a),headers=self.web))
  save(self.p,{'a.txt':'b\n'}); k=store.tokens_create('Ag '+self.t)['id']; ch=store.propose_change(self.p,store.get_project(self.p,history=False)['revision'],'Fix',[dict(path='a.txt',content='c\n')],auth=k)['id']
  seen=web('review_guide',item=ch)['seen']; aud,_=self.make_admin('gta-'+self.t,'auditor',('hub-members','proj-a'))
  self.assertEqual(self.me(aud,'approval_approve',id=ch,seen=seen).status_code,403)
  self.assertIn(MOVED,web('approval_approve',400,id=ch,seen='0'*32)['error']); self.assertEqual(web('decision_page',key=ch)['state'],'open')
  web('approval_approve',id=ch,seen=seen); self.assertEqual(web('decision_page',key=ch)['state'],'approved')

class GoThroughPageTests(unittest.TestCase):
 def test_the_page_loads_it_last_of_what_it_wraps(self):
  import server
  index=_read('static/index.html'); at=[index.index('static/js/'+n) for n in ('board.js','board-views.js','task-panel.js','approvals.js','board-plan.js','guided-review.js','review-surface.js','home-calm.js','route.js','go-through.js')]
  self.assertEqual(at[-1],max(at)); self.assertLess(at[-1],index.index('static/app.js')); self.assertIn('js/go-through.js',server._core_js_files(index))
  src=_read('static/js/go-through.js')
  for bad in ('innerHTML','insertAdjacentHTML','eval(','\\u',"setAttribute('style"): self.assertNotIn(bad,src)
  for name in _re.findall(r'^(?:async )?(?:function|const|let|var) ([\w$]+)',src,_re.M): self.assertRegex(name,'^(nx|NX)')
 def test_no_page_goes_to_the_board_to_open_a_task(self):
  for f in (ROOT/'static'/'js').glob('*.js'):
   if f.name!='route.js': self.assertNotRegex(f.read_text(encoding='utf-8'),r"view\('board'\);(await |return )?boardOpen\(",f.name)

@unittest.skipUnless(_shutil.which('node'),'needs node')
class GoThroughLiveTests(_Work):
 def test_as_a_person_uses_it(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  self.roster(review='off'); one=self.add('One'); self.go(one,'Changed src/app.py.',[dict(path='src/app.py',old='x=1',new='x=2')]); others=[store.board_task_add(f'{n} {self.t}','',project_id=self.p,kind='task')['id'] for n in ('Two','Three','Four','Five')]
  with store.connect() as c:
   for i,tid in enumerate([one,*others]): c.execute("UPDATE board_tasks SET status='needs_you',result=?,note='',handoff=CASE WHEN id=? THEN handoff ELSE '' END,priority=2,updated=? WHERE id=?",('It is done',one,time.time()-i,tid))
  k=store.tokens_create('Ag '+self.t)['id']; at=store.get_project(self.p,history=False)['revision']
  chs=[store.propose_change(self.p,at,f'Change {n} {self.t}',[dict(path=f'new{n}.txt',content='a\n')],auth=k)['id'] for n in (1,2)]
  def more(name,*titles):
   q=store.create_project(name+' '+self.t)['id']; self.addCleanup(store.project_delete,q,q); ids=[store.board_task_add(f'{n} {self.t}','',project_id=q,kind='task')['id'] for n in titles]
   with store.connect() as c:
    for i,tid in enumerate(ids): c.execute("UPDATE board_tasks SET status='needs_you',result='It is done',note='',handoff='',updated=? WHERE id=?",(time.time()-i,tid))
   return dict(project=q,tasks=ids)
  second=more('Second','Alone'); third=more('Third','Six','Seven'); fourth=more('By hand','Nine','Ten','Eleven')
  from hub_tests.board_cases import _answer
  from hub_tests.board_plan_cases import J
  plan=more('Plans','Eight'); store.board_task_add('Shop page '+self.t,'A page that sells.',project_id=plan['project'],plan_first=True); store.board_tick(); _answer(self.s,J()); store.board_tick()
  url=hub_here(self,server.app); third['change']=store.propose_change(more('Fourth')['project'],0,'Late '+self.t,[dict(path='late.txt',content='a\n')],auth=k)['id']
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'go_through_live.js'),url,_json.dumps(dict(project=self.p,one=one,tasks=others,changes=chs,tag=self.t,second=second,third=third,fourth=fourth,plan=plan))],capture_output=True,text=True,timeout=300)
  self.assertEqual(r.returncode,0,r.stdout[-3000:]+r.stderr[-5000:]); self.assertIn('go through, live: ok',r.stdout)
  self.assertEqual([_t(x)['status'] for x in (one,others[0])],['done','done']); self.assertIn('Make it blue',str(_t(others[1])))
