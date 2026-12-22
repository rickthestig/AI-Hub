"""Teamwork subtask 3 (docs/design-teamwork.md): the agent scratchpad and check_interference. Intents opening and closing on a save, on done,
on stop and on expiry; notes, questions and answers; lines that follow their text; the save warning; check_interference with paths and with
edits; limits and retention; the settings; access rules, RPC, the portal pieces and MCP; and that the scratchpad stays out of ZIP downloads."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import scratch as sc
from hubweb import operations
__all__=['ScratchTests','ScratchLifeTests','InterferenceTests','ScratchSettingsTests','ScratchServerTests','ScratchMcpTests']

MD='# Title\n\nintro\n\n## Plan\n\nstep 1\nstep 2\n\n## Notes\n\nnote\n'   # Plan is lines 5 to 9
SCRATCH_KEYS=('scratchpad','scratch_days','intent_minutes','intent_saves')
def rev(p): return store.get_project(p,history=False)['revision']
def row(entry_id):
 with store.connect() as c: return dict(c.execute('SELECT * FROM scratch WHERE id=?',(entry_id,)).fetchone())
def entries(p,**kw): return {e['id']:e for e in store.scratchpad_read(p,**kw)['entries']}
def reset(): store.teamwork_settings_set({k:None for k in SCRATCH_KEYS+('locks','merge_saves')})

class ScratchBase(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Scratch '+t)['id']
  save(self.p,{'a.txt':'one\ntwo\nthree\n','plan.md':MD,'docs/x.md':'x\n','img.bin':b'\x00\x01\x02'})
  self.la,self.lb='Scratch key A '+t,'Scratch key B '+t
  self.a=store.tokens_create(self.la)['id']; self.b=store.tokens_create(self.lb)['id']
 def tearDown(self): reset()
 def post(self,who,kind,text,**kw): return store.scratchpad_post(self.p,kind,text,auth=who,**kw)
 def intent(self,who,*paths,**kw): return self.post(who,'intent',kw.pop('text','about to change these'),paths=list(paths),**kw)['entry']

class ScratchTests(ScratchBase):
 def test_an_intent_names_its_author_paths_and_overlaps(self):
  e=self.intent(self.a,{'path':'plan.md','heading':'Plan'},'docs/',text='rewriting the plan',session='s1',agent='claude')
  self.assertTrue(e['id'].startswith('sp_')); self.assertEqual((e['kind'],e['state'],e['minutes'],e['base_revision'],e['close_on_save']),('intent','open',60,1,True))
  self.assertEqual(e['author'],{'label':self.la,'session':'s1','agent':'claude','user':None})
  self.assertEqual(e['paths'],[{'path':'plan.md','start_line':5,'end_line':9,'heading':'Plan'},{'path':'docs/'}])
  self.assertAlmostEqual(e['expires']-e['created'],3600,delta=2)
  store.lock_files(self.p,[{'path':'a.txt'}],session='s1',auth=self.a)
  got=self.post(self.b,'intent','fixing step 2',paths=[{'path':'plan.md','start_line':8},'docs/x.md','a.txt'],session='s9')
  self.assertEqual([i['id'] for i in got['overlaps']['intents']],[e['id']])
  self.assertEqual(got['overlaps']['intents'][0]['overlaps'],['docs/ (folder)','plan.md lines 5-9 (Plan)'])
  self.assertEqual([l['path'] for l in got['overlaps']['locks']],['a.txt'])
  mine=self.post(self.a,'intent','more',paths=['a.txt'],session='s1')   # its own lock and intent are not overlaps
  self.assertEqual([i['author']['label'] for i in mine['overlaps']['intents']],[self.lb]); self.assertEqual(mine['overlaps']['locks'],[])
  apart=self.post(self.b,'intent','intro',paths=[{'path':'plan.md','start_line':1,'end_line':3}],session='s9')
  self.assertNotIn('overlaps',apart)   # lines 1 to 3 are outside the Plan section, and nobody else claimed the file whole
 def test_posting_the_same_paths_again_renews_the_intent(self):
  e=self.intent(self.a,'a.txt',session='s1',minutes=15)
  with store.connect() as c: c.execute('UPDATE scratch SET expires=expires-600 WHERE id=?',(e['id'],))
  again=self.post(self.a,'intent','still on it',paths=['a.txt'],session='s1',minutes=30)
  self.assertTrue(again['renewed']); self.assertEqual(again['entry']['id'],e['id']); self.assertEqual(again['entry']['text'],'still on it')
  self.assertAlmostEqual(again['entry']['expires']-time.time(),1800,delta=5)
  self.assertNotEqual(self.intent(self.a,'a.txt',session='s2')['id'],e['id'])   # another session's intent is its own
  long=self.post(self.a,'intent','long',paths=['plan.md'],session='s1',minutes=10000)
  self.assertEqual(long['entry']['minutes'],480); self.assertIn('at most 480 minutes',long['warnings'][0])
 def test_posts_are_checked(self):
  for kw,why in ((dict(kind='maybe',text='x'),'kind is one of'),(dict(kind='note',text='  '),'text is required'),
                 (dict(kind='note',text='x'*5000),'at most 4096 bytes'),(dict(kind='intent',text='x'),'needs paths'),
                 (dict(kind='answer',text='x'),'needs reply_to'),(dict(kind='note',text='x',minutes=5),'for intents only'),
                 (dict(kind='answer',text='x',reply_to='sp_none'),'no such entry'),(dict(kind='intent',text='x',paths='a.txt'),'list of at most'),
                 (dict(kind='intent',text='x',paths=[{'path':'docs/','start_line':1}]),'folder is named whole'),
                 (dict(kind='intent',text='x',paths=[{'path':'plan.md','heading':'Plan','start_line':1}]),'not both'),
                 (dict(kind='intent',text='x',paths=[{'path':'plan.md','start_line':40}]),'past its end'),
                 (dict(kind='intent',text='x',paths=[{'path':'plan.md','start_line':3,'end_line':2}]),'before start_line'),
                 (dict(kind='intent',text='x',paths=[{'path':'img.bin','start_line':1}]),'binary'),
                 (dict(kind='intent',text='x',paths=[{'path':'new.txt','start_line':1}]),'existing text file'),
                 (dict(kind='intent',text='x',paths=[{'path':'plan.md','heading':'Nope'}]),'No heading'),
                 (dict(kind='intent',text='x',paths=[{'path':'a.txt','lines':'1-2'}]),'unknown key'),
                 (dict(kind='intent',text='x',paths=['../a.txt']),''),
                 (dict(kind='intent',text='x',paths=['a.txt'],base_revision=9),'not a revision'),
                 (dict(kind='intent',text='x',paths=['a.txt'],close_on_save='no'),'true or false')):
   with self.subTest(why=why or kw), self.assertRaisesRegex(ValueError,why): store.scratchpad_post(self.p,auth=self.a,**kw)
  self.assertEqual(store.scratchpad_read(self.p)['entries'],[])   # nothing refused was kept
  ok=self.intent(self.a,'new.txt')   # a file that does not exist yet can be named whole
  self.assertEqual(ok['paths'],[{'path':'new.txt'}])
  store.teamwork_settings_set({'scratchpad':'off'})
  with self.assertRaisesRegex(ValueError,'scratchpad is off'): self.post(self.a,'note','hello')
  self.assertFalse(store.scratchpad_read(self.p)['enabled'])
 def test_lines_named_on_an_older_revision_move_to_the_latest(self):
  base=rev(self.p)
  save(self.p,{'plan.md':'new first line\n'+MD})
  e=self.intent(self.a,{'path':'plan.md','heading':'Plan'},base_revision=base,session='s1')
  self.assertEqual((e['paths'][0]['start_line'],e['paths'][0]['end_line'],e['base_revision']),(6,10,base))
  got=self.post(self.a,'intent','again',paths=['plan.md'],base_revision=base,session='s2')
  self.assertIn('changed since revision',got['warnings'][0]); self.assertIn('check_interference',got['warnings'][0])
 def test_notes_questions_answers_and_done(self):
  q=self.post(self.b,'question','Who is changing the intro?',paths=['plan.md'],session='q1')['entry']
  self.assertEqual(q['state'],'open')
  n=self.post(self.a,'note','I renamed the helpers in a.txt',session='s1')['entry']; self.assertEqual(n['state'],'posted'); self.assertNotIn('paths',n)
  ans=self.post(self.a,'answer','Nobody: go ahead',reply_to=q['id'],session='s1')['entry']
  self.assertEqual(ans['reply_to'],q['id'])
  got=entries(self.p)[q['id']]; self.assertEqual((got['state'],got['closed_by'],got['close_note']),('answered','answered',f"answered in {ans['id']}"))
  told=store.scratchpad_read(self.p,session='q1',auth=self.b)
  self.assertIn('was answered',told['notices'][0]); self.assertNotIn('notices',store.scratchpad_read(self.p,session='q1',auth=self.b))   # told once
  i1=self.intent(self.a,'a.txt',session='s1'); i2=self.intent(self.a,'plan.md',session='s1'); i3=self.intent(self.a,'docs/x.md',session='s1')
  other=self.intent(self.b,'img.bin',session='b1')
  with self.assertRaisesRegex(ValueError,'not yours'): self.post(self.a,'done','x',reply_to=other['id'],session='s1')
  with self.assertRaisesRegex(ValueError,'names one of your intents'): self.post(self.a,'done','x',reply_to=q['id'],session='s1')
  one=self.post(self.a,'done','a.txt saved in r5',reply_to=i1['id'],session='s1'); self.assertEqual(one['closed'],[i1['id']])
  self.assertEqual((row(i1['id'])['closed_by'],row(i1['id'])['close_note']),('done','a.txt saved in r5'))
  by_path=self.post(self.a,'done','plan done',paths=['plan.md'],session='s1'); self.assertEqual(by_path['closed'],[i2['id']])
  rest=self.post(self.a,'done','all done',session='s1'); self.assertEqual(rest['closed'],[i3['id']])
  self.assertEqual(entries(self.p)[other['id']]['state'],'open')   # someone else's intent stays open
 def test_read_since_open_only_and_limit(self):
  first=self.post(self.a,'note','first')['entry']; mid=self.post(self.a,'question','second?')['entry']
  self.intent(self.a,'a.txt'); last=self.post(self.a,'note','last')['entry']
  got=store.scratchpad_read(self.p)
  self.assertEqual([e['text'] for e in got['entries']],['last','about to change these','second?','first'])
  self.assertGreaterEqual(got['now'],last['created'])
  self.assertEqual([e['text'] for e in store.scratchpad_read(self.p,since=mid['id'])['entries']],['last','about to change these'])
  self.assertEqual([e['text'] for e in store.scratchpad_read(self.p,since=first['created'])['entries']][-1],'second?')
  self.assertEqual(store.scratchpad_read(self.p,since=str(got['now']))['entries'],[])
  self.assertEqual(sorted(e['kind'] for e in store.scratchpad_read(self.p,open_only=True)['entries']),['intent','question'])
  two=store.scratchpad_read(self.p,limit=2); self.assertEqual((len(two['entries']),two['more']),(2,True))
  for bad,why in ((dict(since='sp_nope'),'no such entry'),(dict(since='yesterday'),'is a time'),(dict(open_only='yes'),'true or false')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.scratchpad_read(self.p,**bad)
  self.assertEqual({e['mine'] for e in store.scratchpad_read(self.p,auth=self.a)['entries']},{True})
  self.assertEqual({e['mine'] for e in store.scratchpad_read(self.p,auth=self.b)['entries']},{False})
  self.assertNotIn('mine',store.scratchpad_read(self.p,auth='web')['entries'][0])   # the portal is nobody's agent

class ScratchLifeTests(ScratchBase):
 def test_the_authors_save_closes_its_intent_and_others_saves_are_warned(self):
  e=self.intent(self.a,{'path':'plan.md','heading':'Plan'},text='rewriting the plan',session='s1')
  outside=store.patch_files(self.p,rev(self.p),'intro',[{'path':'plan.md','old':'intro','new':'the intro'}],session='s9',auth=self.b)
  self.assertNotIn('warnings',outside)   # outside the intent's lines
  inside=store.patch_files(self.p,rev(self.p),'steps',[{'path':'plan.md','old':'step 2','new':'step two'}],session='s9',auth=self.b)
  self.assertIn(f"said they are changing (plan.md lines 5-9 (Plan), intent {e['id']}): rewriting the plan",inside['warnings'][0])
  web=store.patch_files(self.p,rev(self.p),'owner',[{'path':'plan.md','old':'step 1','new':'step one'}],auth='web')
  self.assertIn('said they are changing',web['warnings'][0])
  store.teamwork_settings_set({'intent_saves':'off'})
  self.assertNotIn('warnings',store.patch_files(self.p,rev(self.p),'quiet',[{'path':'plan.md','old':'step one','new':'step 1'}],auth=self.b))
  store.teamwork_settings_set({'intent_saves':None})
  self.assertEqual(entries(self.p)[e['id']]['state'],'open')   # others' saves don't close it
  r=rev(self.p); store.patch_files(self.p,r,'mine',[{'path':'plan.md','old':'step two','new':'step 2'}],session='s1',auth=self.a)
  got=entries(self.p)[e['id']]; self.assertEqual((got['state'],got['closed_by'],got['close_note']),('closed','save',f'saved in revision {r+1}'))
 def test_close_on_save_false_keeps_the_intent_and_moves_its_base(self):
  e=self.intent(self.a,'a.txt','docs/x.md',session='s1',close_on_save=False,minutes=15)
  with store.connect() as c: c.execute('UPDATE scratch SET expires=? WHERE id=?',(time.time()+60,e['id']))
  r=rev(self.p); store.patch_files(self.p,r,'part 1',[{'path':'a.txt','old':'one','new':'1'}],session='s1',auth=self.a)
  got=row(e['id']); self.assertIsNone(got['closed']); self.assertEqual(got['base_revision'],r+1); self.assertGreater(got['expires'],time.time()+800)
  self.assertEqual(self.post(self.a,'done','both parts saved',session='s1')['closed'],[e['id']])
 def test_lines_follow_their_text_and_become_the_whole_file(self):
  e=self.intent(self.a,{'path':'plan.md','start_line':7,'end_line':8},'a.txt',{'path':'docs/x.md','start_line':1},session='s1')
  save(self.p,{'plan.md':'added 1\nadded 2\n'+MD},auth=self.b)
  self.assertEqual(entries(self.p)[e['id']]['paths'][0],{'path':'plan.md','start_line':9,'end_line':10})
  save(self.p,{'plan.md':'added 1\nadded 2\n'+MD.replace('step 1\nstep 2\n','')},auth=self.b)   # every line of them removed: the whole file now
  store.checkpoint(self.p,rev(self.p),'gone',deleted=['docs/x.md'],auth=self.b)
  self.assertEqual(entries(self.p)[e['id']]['paths'],[{'path':'plan.md'},{'path':'a.txt'},{'path':'docs/x.md'}])
  self.assertEqual(row(e['id'])['anchor_revision'],rev(self.p))
 def test_stopping_expiry_and_the_owner_close_intents(self):
  s1=self.intent(self.a,'a.txt',session='s1'); s2=self.intent(self.a,'plan.md',session='s2'); q=self.post(self.a,'question','ok?',session='s2')['entry']
  store.agent_status_report(self.a,'claude','working',session='s2',project_id=self.p,task='edit')
  rows={(r['client'],r['session']):r for r in store.agent_status_list()}
  self.assertEqual(rows[(self.a,'s2')]['intents'],1)
  store.agent_status_report(self.a,'claude','stopped',session='s1',project_id=self.p)
  self.assertEqual((row(s1['id'])['closed_by'],entries(self.p)[s2['id']]['state']),('agent stopped','open'))
  store.agent_status_report(self.a,'claude','stopped',project_id=self.p)   # no session: nothing closes
  self.assertEqual(entries(self.p)[s2['id']]['state'],'open')
  with store.connect() as c: c.execute('UPDATE scratch SET expires=? WHERE id=?',(time.time()-1,s2['id']))
  got=entries(self.p)[s2['id']]; self.assertEqual((got['state'],got['closed_by']),('expired','expired'))
  out=store.scratchpad_close(self.p,q['id'],'  nobody   will answer ')
  self.assertEqual((out['state'],out['closed_by'],out['close_note']),('closed','owner','nobody will answer'))
  for eid,why in ((q['id'],'not open'),(s1['id'],'not open'),('sp_none','No such entry')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.scratchpad_close(self.p,eid)
  i=self.intent(self.a,'img.bin',session='s3'); store.scratchpad_close(self.p,i['id'],'stuck')
  told=store.scratchpad_read(self.p,session='s3',auth=self.a)['notices']
  self.assertEqual(len(told),1); self.assertIn('closed by the owner: stuck',told[0])
  self.assertNotIn('notices',store.scratchpad_read(self.p,auth=self.a))   # no session: no notices
 def test_limits_and_retention(self):
  for n in range(sc.MAX_OPEN): store.scratchpad_post(self.p,'intent','x',paths=[f'f{n}.txt'],session='busy',auth=self.a)
  with self.assertRaisesRegex(ValueError,'50 open intents'): self.intent(self.a,'one-more.txt',session='busy')
  self.intent(self.a,'one-more.txt',session='other')   # per holder
  old=self.post(self.b,'note','old news')['entry']; q=self.post(self.b,'question','old question?')['entry']
  with store.connect() as c: c.execute('UPDATE scratch SET created=created-8*86400 WHERE id IN (?,?)',(old['id'],q['id']))
  store.scratch_tick()
  self.assertNotIn(old['id'],entries(self.p,limit=200)); self.assertNotIn(q['id'],entries(self.p,limit=200))
  store.teamwork_settings_set({'scratch_days':14}); keep=self.post(self.b,'note','kept')['entry']
  with store.connect() as c: c.execute('UPDATE scratch SET created=created-8*86400 WHERE id=?',(keep['id'],))
  store.scratch_tick(); self.assertIn(keep['id'],entries(self.p,limit=200))
  now=time.time()
  with store.connect() as c:
   c.executemany("INSERT INTO scratch(id,project,kind,text,created) VALUES(?,?,'note','filler',?)",[(f'sp_fill{n:04d}',self.p,now-3600+n) for n in range(sc.MAX_ENTRIES)])
  self.post(self.b,'note','newest')
  with store.connect() as c:
   self.assertEqual(c.execute('SELECT count(*) FROM scratch WHERE project=?',(self.p,)).fetchone()[0],sc.MAX_ENTRIES)
   self.assertEqual(c.execute("SELECT count(*) FROM scratch WHERE project=? AND kind='intent' AND closed IS NULL",(self.p,)).fetchone()[0],sc.MAX_OPEN+1)   # open ones are kept
   self.assertIsNone(c.execute("SELECT 1 FROM scratch WHERE id='sp_fill0000'").fetchone())   # the oldest went first
  gone=store.create_project('Scratch gone '+tag())['id']; store.scratchpad_post(gone,'note','bye',auth=self.a)
  store.project_delete(gone,confirm=gone)
  store.scratch_tick()
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM scratch WHERE project=?',(gone,)).fetchone())
 def test_brief_me_lists_open_intents_and_questions(self):
  self.intent(self.a,{'path':'plan.md','heading':'Plan'},text='rewriting the plan',session='s1',agent='claude')
  self.post(self.b,'question','Can I rename a.txt?')
  brief=store.brief_me(self.p,'plan',sources=['teamwork'])['brief']
  self.assertIn('Open intents (1)',brief); self.assertIn('plan.md lines 5-9 (Plan): '+self.la+', claude, session s1',brief)
  self.assertIn('Open questions (1)',brief); self.assertIn('Can I rename a.txt?',brief)
  store.teamwork_settings_set({'scratchpad':'off'})
  self.assertNotIn('Open intents',store.brief_me(self.p,'plan',sources=['teamwork'])['brief'])

class InterferenceTests(ScratchBase):
 def check(self,who,base,**kw): return store.check_interference(self.p,base,auth=who,**kw)
 def test_clear_and_changed(self):
  base=rev(self.p)
  got=self.check(self.a,base,paths=['a.txt'],session='s1')
  self.assertEqual((got['verdict'],got['changed_since_base'],got['locks'],got['intents']),('clear',[],[],[]))
  self.assertIn(f'base_revision {base}',got['advice'])
  store.patch_files(self.p,base,'b',[{'path':'a.txt','old':'three','new':'3'}],session='b1',auth=self.b)
  stale=self.check(self.a,base,paths=['plan.md'],session='s1')
  self.assertEqual(stale['verdict'],'clear'); self.assertIn('merge=true',stale['advice'])
  got=self.check(self.a,base,edits=[{'path':'a.txt','old':'one','new':'1'}],session='s1')
  self.assertEqual(got['verdict'],'changed'); self.assertTrue(got['merge']['would_merge']); self.assertEqual(got['merge']['merged'],['a.txt'])
  ch=got['changed_since_base'][0]
  self.assertEqual((ch['path'],ch['op'],ch['others'],ch['revisions'][0]['by'],ch['revisions'][0]['session'],ch['revisions'][0]['mine']),('a.txt','change',True,self.lb,'b1',False))
  self.assertEqual(got['paths'],[{'path':'a.txt','start_line':1,'end_line':1,'base_lines':[1,1]}])
  self.assertIn('merge=true',got['advice'])
  own=self.check(self.b,base,paths=['a.txt'],session='b1')
  self.assertEqual((own['verdict'],own['changed_since_base'][0]['revisions'][0]['mine'],own['changed_since_base'][0]['others']),('changed',True,False))
 def test_lines_others_changed_since_the_base_conflict(self):
  base=rev(self.p)
  store.patch_files(self.p,base,'b',[{'path':'plan.md','old':'step 2','new':'step two'}],auth=self.b)
  got=self.check(self.a,base,paths=[{'path':'plan.md','heading':'Plan'}])
  self.assertEqual(got['verdict'],'conflict'); self.assertTrue(got['changed_since_base'][0]['touched_your_lines'])
  self.assertIn('the lines you named were changed since revision',got['reasons'][0])
  apart=self.check(self.a,base,paths=[{'path':'plan.md','start_line':1,'end_line':3}])
  self.assertEqual((apart['verdict'],apart['changed_since_base'][0]['touched_your_lines']),('changed',False))
  clash=self.check(self.a,base,edits=[{'path':'plan.md','old':'step 2','new':'step 2!'}])
  self.assertEqual(clash['verdict'],'conflict'); self.assertFalse(clash['merge']['would_merge']); self.assertEqual(clash['merge']['conflicts'][0]['path'],'plan.md')
  store.teamwork_settings_set({'merge_saves':'never'})
  never=self.check(self.a,base,edits=[{'path':'a.txt','old':'one','new':'1'}])
  self.assertEqual(never['verdict'],'conflict'); self.assertIn('does not merge saves',never['merge']['reason'])
 def test_others_locks_and_intents_conflict(self):
  store.teamwork_settings_set({'locks':'warn'}); self.addCleanup(store.teamwork_settings_set,{'locks':None})   # 1.159.0: the mode this test reads, and back to the default
  base=rev(self.p)
  store.lock_files(self.p,[{'path':'plan.md','heading':'Plan','note':'big rewrite'}],session='b1',auth=self.b)
  i=self.intent(self.b,'a.txt',text='renaming helpers',session='b2')
  got=self.check(self.a,base,edits=[{'path':'plan.md','old':'step 1','new':'one'},{'path':'a.txt','old':'two','new':'2'}],session='s1')
  self.assertEqual(got['verdict'],'conflict'); self.assertEqual([l['path'] for l in got['locks']],['plan.md']); self.assertEqual([x['id'] for x in got['intents']],[i['id']])
  self.assertTrue(any('is locked by '+self.lb in r and 'gets a warning' in r and 'big rewrite' in r for r in got['reasons']),got['reasons'])
  self.assertTrue(any('intends to change a.txt' in r and 'renaming helpers' in r for r in got['reasons']),got['reasons'])
  store.teamwork_settings_set({'locks':'enforce'})
  self.assertIn('is refused',' '.join(self.check(self.a,base,paths=['plan.md'])['reasons']))
  free=self.check(self.a,base,edits=[{'path':'plan.md','old':'intro','new':'the intro'}],session='s1')
  self.assertEqual(free['verdict'],'clear')   # a line outside the locked section, and no intent on plan.md
  store.teamwork_settings_set({'locks':'off'})
  self.assertEqual(self.check(self.a,base,paths=['plan.md'])['locks'],[])
  self.assertEqual(self.check(self.b,base,paths=['a.txt'],session='b2')['intents'],[])   # its own intent is not in the way
  self.assertEqual(len(self.check(self.b,base,paths=['a.txt'],session='b1')['intents']),1)   # another session on the same key is someone else
 def test_edits_and_paths_are_checked(self):
  base=rev(self.p)
  with self.assertRaisesRegex(ValueError,'not found|occur'): self.check(self.a,base,edits=[{'path':'a.txt','old':'missing','new':'x'}])
  for kw,why in ((dict(),'Name what you will change'),(dict(paths=['a.txt'],base_revision=99),'not a revision'),(dict(paths=['a.txt'],base_revision='1'),'Integer base_revision')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.check_interference(self.p,auth=self.a,**({'base_revision':base}|kw))
  new=self.check(self.a,base,edits=[{'path':'new.md','content':'hello\n'},{'path':'img.bin','delete':True}])
  self.assertEqual(sorted(x['path'] for x in new['paths']),['img.bin','new.md']); self.assertTrue(all('start_line' not in x for x in new['paths']))
 def test_a_pruned_base_is_named(self):
  for n in range(3): save(self.p,{'a.txt':f'v{n}\n'})
  store.checkpoints_prune(self.p,keep_last=1,dry_run=False)
  with self.assertRaisesRegex(ValueError,'pruned'): self.check(self.a,1,paths=[{'path':'a.txt','start_line':1}])
  with self.assertRaisesRegex(ValueError,'pruned'): self.check(self.a,1,edits=[{'path':'a.txt','content':'x\n'}])
  whole=self.check(self.a,1,paths=['a.txt']); self.assertEqual(whole['verdict'],'changed')

class ScratchSettingsTests(unittest.TestCase):
 def tearDown(self): reset()
 def test_scratch_settings_follow_the_mode_and_check_their_values(self):
  t=store.teamwork_settings()
  self.assertEqual({k:t['settings'][k] for k in SCRATCH_KEYS},{'scratchpad':'on','scratch_days':7,'intent_minutes':60,'intent_saves':'warn'})
  self.assertEqual((t['choices']['scratch_days'],t['choices']['intent_saves']),([1,3,7,14,30],['warn','off']))
  from hubstore import teamwork
  self.assertEqual({k:teamwork.TEAMWORK_DEFAULTS['multi'][k] for k in SCRATCH_KEYS},{k:t['settings'][k] for k in SCRATCH_KEYS})
  got=store.teamwork_settings_set({'scratchpad':'off','scratch_days':30})
  self.assertEqual((got['settings']['scratchpad'],got['settings']['scratch_days']),('off',30))
  for settings in ({'scratch_days':5},{'intent_minutes':True},{'intent_saves':'refuse'},{'scratchpad':'yes'}):
   with self.subTest(settings=settings), self.assertRaisesRegex(ValueError,'must be one of'): store.teamwork_settings_set(settings)
  store.teamwork_settings_set({'intent_minutes':15}); p=store.create_project('Scratch minutes '+tag())['id']; save(p,{'a.txt':'a\n'})
  store.teamwork_settings_set({'scratchpad':'on'})
  self.assertEqual(store.scratchpad_post(p,'intent','x',paths=['a.txt'])['entry']['minutes'],15)

class ScratchServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def tearDown(self): reset()
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def key(self,name):
  k=store.tokens_create(name+' '+tag()); return k['id'],{'Authorization':'Bearer '+k['token']}
 def test_rpc_access_and_closing(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,31,0))
  a,ha=self.key('rpc scratch a'); ro,hro=self.key('rpc scratch read-only'); lim,hlim=self.key('rpc scratch restricted')
  p=store.create_project('RPC scratch '+tag())['id']; other=store.create_project('RPC scratch other '+tag())['id']; save(p,{'plan.md':MD})
  got=self.rpc(ha,'scratchpad_post',project_id=p,kind='intent',text='plan',paths=[{'path':'plan.md','heading':'Plan'}],session='s1',agent='claude',auth='spoofed')
  self.assertEqual(got.status_code,200,got.text); e=got.json()['entry']
  self.assertEqual(e['author']['session'],'s1'); self.assertTrue(e['author']['label'].startswith('rpc scratch a '))   # the author is the calling key, whatever the caller sent
  self.assertEqual(self.rpc(ha,'scratchpad_read',project_id=p,session='s1').json()['entries'][0]['mine'],True)
  ci=self.rpc(ha,'check_interference',project_id=p,base_revision=1,paths=['plan.md'],session='s2')
  self.assertEqual((ci.status_code,ci.json()['verdict']),(200,'conflict'))
  store.key_policy(ro,True,False)
  self.assertEqual(self.rpc(hro,'scratchpad_read',project_id=p).status_code,200)
  self.assertEqual(self.rpc(hro,'check_interference',project_id=p,base_revision=1,paths=['plan.md']).status_code,200)
  self.assertEqual(self.rpc(hro,'scratchpad_post',project_id=p,kind='note',text='hi').status_code,403)
  store.device_restrict(lim); store.access_grant(other,lim)
  self.assertEqual(self.rpc(hlim,'scratchpad_read',project_id=p).status_code,403)
  self.assertEqual(self.rpc(hlim,'scratchpad_post',project_id=p,kind='note',text='hi').status_code,403)
  self.assertEqual(self.rpc(hlim,'scratchpad_post',project_id=other,kind='note',text='hi').status_code,200)
  self.assertNotEqual(self.rpc(ha,'scratchpad_close',project_id=p,entry_id=e['id']).status_code,200)   # only the portal closes others' entries
  self.assertIn('scratchpad_close',operations.ADMIN); self.assertNotIn('scratchpad_close',operations.UNAUDITED)
  cl=self.rpc(self.web,'scratchpad_close',project_id=p,entry_id=e['id'],reason='stuck')
  self.assertEqual((cl.status_code,cl.json()['closed_by']),(200,'owner')); self.assertEqual(store.audit_list()[0]['operation'],'scratchpad_close')
  self.assertIn('closed by the owner: stuck',self.rpc(ha,'scratchpad_read',project_id=p,session='s1').json()['notices'][0])
  web=self.rpc(self.web,'scratchpad_post',project_id=p,kind='note',text='from the portal')
  self.assertEqual((web.status_code,web.json()['entry']['author']['label']),(200,'web'))
 def test_the_scratchpad_stays_out_of_zip_downloads(self):
  p=store.create_project('Scratch zip '+tag())['id']; save(p,{'a.txt':'a\n'})
  store.scratchpad_post(p,'intent','SECRET-INTENT-TEXT',paths=['a.txt'])
  z=self.http.get(f'/api/project/{p}/1/zip',headers=self.web); self.assertEqual(z.status_code,200)
  import io, zipfile
  with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
   self.assertEqual(zf.namelist(),['a.txt']); self.assertNotIn(b'SECRET-INTENT-TEXT',b''.join(zf.read(n) for n in zf.namelist()))
 def test_portal_pieces(self):
  root=Path(__file__).resolve().parents[1]
  files=(root/'static/js/files.js').read_text(); pad=(root/'static/js/scratchpad.js').read_text(); page=(root/'static/js/settings-page.js').read_text()
  self.assertIn("new URL('scratchpad.js',document.currentScript.src)",files); self.assertIn("typeof scratchRender==='function'",files)
  self.assertIn("api('scratchpad_read'",pad); self.assertIn("api('scratchpad_close'",pad); self.assertIn("$('project-danger')",pad)
  self.assertIn("'settings-teamwork-scratch'",page); self.assertIn('TEAMWORK_SCRATCH_KEYS',page)
  self.assertIn('r.intents',(root/'static/js/agents-now.js').read_text())
  import re
  names=re.findall(r'^(?:async\s+)?(?:const|let|var|class|function\*?)\s+([A-Za-z_$][\w$]*)',pad,re.M)
  self.assertTrue(names and all(n.startswith('scratch') for n in names),names)   # loaded beside every other script: its names are its own
  kit=next(d for d in (root/'release/template/builtin/agent-kit',root/'builtin/agent-kit') if d.is_dir())   # the source tree, or the package's layout
  rules=(kit/'rules/ai-hub-rules.md').read_text()
  self.assertIn('check_interference',rules); self.assertIn('scratchpad_post',rules)

class ScratchMcpTests:
 """MCP: the scratchpad tools are listed and work for a connector key, with sessions telling its agents apart. Copied onto EndToEnd by test_hub.py."""
 def test_scratchpad_tools_over_mcp(self):
  k=store.tokens_create('Connector: Scratch '+tag()); h=self.mcp_headers(k['token'])
  tools={t['name']:t for t in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertLessEqual({'scratchpad_post','scratchpad_read','check_interference'},set(tools)); self.assertNotIn('scratchpad_close',tools)
  for tool,args in (('scratchpad_post',('kind','text','paths','base_revision','reply_to','minutes','close_on_save','session','agent')),
                    ('scratchpad_read',('since','open_only','limit','session')),('check_interference',('base_revision','paths','edits','session','agent'))):
   for arg in args: self.assertIn(arg,tools[tool]['inputSchema']['properties'],(tool,arg))
   self.assertNotIn('auth',tools[tool]['inputSchema']['properties'])
  p=store.create_project('MCP scratch '+tag())['id']; save(p,{'plan.md':MD})
  got=json.loads(self.call(h,'scratchpad_post',project_id=p,kind='intent',text='plan rewrite',paths=[{'path':'plan.md','heading':'Plan'}],session='duet-1',agent='claude-duet')['content'][0]['text'])
  self.assertEqual((got['entry']['paths'][0]['start_line'],got['entry']['author']['label']),(5,k['label']))
  chk=json.loads(self.call(h,'check_interference',project_id=p,base_revision=1,edits=[{'path':'plan.md','old':'step 1','new':'one'}],session='duet-2')['content'][0]['text'])
  self.assertEqual(chk['verdict'],'conflict'); self.assertEqual(chk['intents'][0]['author']['session'],'duet-1')
  warned=self.call(h,'patch_files',project_id=p,base_revision=1,summary='touch',edits=[{'path':'plan.md','old':'step 1','new':'one'}],session='duet-2')
  self.assertFalse(warned.get('isError'),warned); self.assertIn('said they are changing',warned['content'][0]['text'])
  read=json.loads(self.call(h,'scratchpad_read',project_id=p,session='duet-2')['content'][0]['text'])
  self.assertEqual([(e['kind'],e['mine']) for e in read['entries']],[('intent',False)])
  done=json.loads(self.call(h,'scratchpad_post',project_id=p,kind='done',text='plan saved',session='duet-1')['content'][0]['text'])
  self.assertEqual(len(done['closed']),1)
  bad=self.call(h,'scratchpad_post',project_id=p,kind='intent',text='x',session='duet-1')
  self.assertTrue(bad.get('isError')); self.assertIn('needs paths',bad['content'][0]['text'])
