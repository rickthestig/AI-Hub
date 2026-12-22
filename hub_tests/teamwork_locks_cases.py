"""Teamwork subtask 2 (docs/design-teamwork.md): file, folder and section locks with who holds each. Taking and releasing them, sections by
lines or Markdown heading, saves that touch someone else's lock (off, warn, enforce), sections that follow their text, expiry and renewal,
release when an agent reports stopped, the owner breaking a lock, the lock settings, access rules, RPC and MCP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import locks as lk, save_hooks
from hubweb import operations
__all__=['LockTests','SectionLockTests','LockLifeTests','LockSettingsTests','LockServerTests','LockMcpTests']

MD='# Title\n\nintro\n\n## Plan\n\nstep 1\nstep 2\n\n```\n## not a heading\n```\n\n## Notes\n\nnote\n'   # Plan is lines 5 to 13
LOCK_KEYS=('locks','lock_minutes','lock_max','release_on_stop')
def rev(p): return store.get_project(p,history=False)['revision']
def text(p,path): return store.read_file(p,path,include_base64=False)['text']
def lock_row(lock_id):
 with store.connect() as c: return dict(c.execute('SELECT * FROM locks WHERE id=?',(lock_id,)).fetchone())
def setting(**kw): store.teamwork_settings_set(kw)
def reset(): store.teamwork_settings_set({k:None for k in LOCK_KEYS})

class LockBase(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Locks '+t)['id']
  save(self.p,{'a.txt':'one\ntwo\n','plan.md':MD,'docs/x.md':'x\n','docs/y.md':'y\n','img.bin':b'\x00\x01\x02'})
  self.la,self.lb='Lock key A '+t,'Lock key B '+t
  self.a=store.tokens_create(self.la)['id']; self.b=store.tokens_create(self.lb)['id']
 def tearDown(self): reset()
 def lock(self,who,*items,**kw): return store.lock_files(self.p,list(items),auth=who,**kw)

class LockTests(LockBase):
 def test_a_whole_file_lock_names_its_holder_and_keeps_others_out(self):
  got=self.lock(self.a,{'path':'a.txt','note':'  rewriting   the intro '},session='s1',agent='claude')
  self.assertTrue(got['ok'],got); l=got['locks'][0]
  self.assertEqual((l['path'],l['kind'],l['note'],l['minutes'],l['state'],l['renewed_lock']),('a.txt','file','rewriting the intro',15,'active',False))
  self.assertEqual(l['holder'],{'label':self.la,'session':'s1','agent':'claude','user':None}); self.assertTrue(l['id'].startswith('lk_'))
  self.assertAlmostEqual(l['expires']-l['acquired'],15*60,delta=2)
  for who,session in ((self.b,'s9'),(self.a,'s2')):   # another key, or another session on the same key
   with self.subTest(who=who,session=session):
    no=self.lock(who,{'path':'a.txt'},session=session)
    self.assertFalse(no['ok']); bl=no['blocked'][0]
    self.assertEqual((bl['path'],bl['lock_id'],bl['note'],bl['held_by']['label'],bl['held_by']['session']),('a.txt',l['id'],'rewriting the intro',self.la,'s1'))
  same=self.lock(self.a,{'path':'a.txt'})   # same key, no session: counted as the same holder, with a warning
  self.assertTrue(same['ok']); self.assertTrue(same['locks'][0]['renewed_lock']); self.assertEqual(same['locks'][0]['id'],l['id'])
  self.assertIn('no session',' '.join(same['warnings']))
  self.assertEqual(lock_row(l['id'])['session'],'s1')
  self.assertTrue(self.lock(self.b,{'path':'new.txt'},session='s9')['ok'])   # a file that does not exist yet can be claimed
  mine={x['path']:x['mine'] for x in store.locks_list(self.p,session='s1',auth=self.a)['locks']}
  self.assertEqual(mine,{'a.txt':True,'new.txt':False})
  self.assertEqual(store.locks_list(self.p,auth=self.b)['mode'],'warn')
 def test_all_or_nothing_and_requests_that_overlap_each_other(self):
  self.lock(self.a,{'path':'a.txt'},session='s1')
  no=self.lock(self.b,{'path':'plan.md'},{'path':'a.txt'},session='s9')
  self.assertFalse(no['ok']); self.assertEqual(store.locks_list(self.p)['locks'][0]['path'],'a.txt'); self.assertEqual(len(store.locks_list(self.p)['locks']),1)
  with self.assertRaisesRegex(ValueError,'overlap'): self.lock(self.b,{'path':'docs/'},{'path':'docs/x.md'})
  for bad,why in (([],'at least one'),([{}],'needs a path'),([{'path':'a.txt','note':3}],'note must be text'),([{'path':'docs/','start_line':1}],'as a whole'),
                  ([{'path':'a.txt'}]*51,'At most 50')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.lock_files(self.p,bad,auth=self.b)
  with self.assertRaisesRegex(ValueError,'wait_seconds'): self.lock(self.b,{'path':'plan.md'},wait_seconds='5')
  with self.assertRaises(ValueError): store.lock_files('no-such-project',[{'path':'a.txt'}],auth=self.b)
 def test_folder_locks_cover_every_file_under_them(self):
  got=self.lock(self.a,{'path':'docs'+'/'},session='s1'); self.assertTrue(got['ok']); self.assertTrue(got['locks'][0]['folder'])
  self.assertFalse(self.lock(self.b,{'path':'docs/x.md'})['ok'])
  self.assertTrue(self.lock(self.b,{'path':'docs2.txt'},{'path':'a.txt'})['ok'])   # a name that only starts the same is another file
  r=save(self.p,{'docs/y.md':'why\n'},auth=self.b)
  self.assertIn('Touches a lock held by someone else: docs/ (folder) is locked by '+self.la,' '.join(r['warnings']))
 def test_waiting_for_a_lock(self):
  self.lock(self.a,{'path':'a.txt'},session='s1')
  t0=time.monotonic(); no=self.lock(self.b,{'path':'a.txt'},wait_seconds=2)
  self.assertFalse(no['ok']); self.assertGreaterEqual(time.monotonic()-t0,1.4)
  t0=time.monotonic(); self.lock(self.b,{'path':'plan.md'},wait_seconds=30); self.assertLess(time.monotonic()-t0,1)   # free: no wait

class SectionLockTests(LockBase):
 def test_sections_by_lines_or_heading(self):
  got=self.lock(self.a,{'path':'plan.md','heading':'Plan','note':'steps'},session='s1')
  l=got['locks'][0]; self.assertEqual((l['kind'],l['start_line'],l['end_line'],l['heading'],l['anchor_revision']),('section',5,13,'Plan',1))
  self.assertEqual(lock_row(l['id'])['anchor_hash'],hashlib.sha256(''.join(MD.splitlines(keepends=True)[4:13]).encode()).hexdigest())
  self.assertTrue(self.lock(self.b,{'path':'plan.md','start_line':14,'end_line':16})['ok'])   # the Notes section: no overlap
  no=self.lock(self.b,{'path':'plan.md','start_line':13})   # end_line defaults to start_line
  self.assertFalse(no['ok']); self.assertEqual((no['blocked'][0]['start_line'],no['blocked'][0]['end_line']),(13,13))
  self.assertIn('lines 5-13 (Plan)',no['blocked'][0]['where'])
  self.assertFalse(self.lock(self.b,{'path':'plan.md'})['ok'])   # a whole-file lock overlaps every section
  self.assertEqual(self.lock(self.b,{'path':'plan.md','heading':'## title'.replace('#','',1)},session='x')['ok'],False)   # '# title' is lines 1 to 16
  self.assertTrue(self.lock(self.a,{'path':'plan.md','heading':'notes'},session='s1')['ok'] is False)   # B holds the Notes lines
 def test_bad_sections(self):
  for item,why in (({'path':'plan.md','heading':'not a heading'},'No heading'),({'path':'plan.md','heading':'Missing'},'No heading'),
                   ({'path':'plan.md','start_line':4,'end_line':2},'comes before'),({'path':'plan.md','start_line':1,'end_line':99},'has 16 lines'),
                   ({'path':'plan.md','start_line':0},'at least 1'),({'path':'plan.md','start_line':True},'whole number'),({'path':'plan.md','end_line':3},'needs start_line'),
                   ({'path':'plan.md','heading':'Plan','start_line':5},'not both'),({'path':'img.bin','start_line':1},'binary'),({'path':'gone.md','start_line':1},'existing text file')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): self.lock(self.a,item)
  save(self.p,{'dup.md':'## A\nx\n## A\ny\n'})
  with self.assertRaisesRegex(ValueError,'appears 2 times'): self.lock(self.a,{'path':'dup.md','heading':'A'})
 def test_saves_inside_a_section_warn_or_refuse_and_saves_outside_go_through(self):
  l=self.lock(self.a,{'path':'plan.md','heading':'Plan'},session='s1')['locks'][0]
  outside=save(self.p,{'plan.md':MD.replace('note\n','a note\n')},auth=self.b)
  self.assertNotIn('warnings',outside)
  inside=save(self.p,{'plan.md':text(self.p,'plan.md').replace('step 1','step one')},auth=self.b,session='s9')
  self.assertIn('Touches a lock held by someone else: plan.md lines 5-13 (Plan) is locked by '+self.la,inside['warnings'][0])
  setting(locks='enforce'); before=rev(self.p)
  with self.assertRaisesRegex(save_hooks.Refused,'Locked: nothing saved') as e:
   save(self.p,{'plan.md':text(self.p,'plan.md').replace('step 2','step two')},auth=self.b)
  self.assertEqual((e.exception.details['locks'][0]['id'],e.exception.details['locks'][0]['touched_path']),(l['id'],'plan.md'))
  self.assertEqual(rev(self.p),before)
  with self.assertRaisesRegex(save_hooks.Refused,'Locked'):   # patch_files and a delete are checked the same way
   store.patch_files(self.p,before,'patch',edits=[{'path':'plan.md','old':'step 2','new':'two'}],auth=self.b)
  self.assertTrue(save(self.p,{'a.txt':'other file\n'},auth=self.b))   # other files still save
  mine=save(self.p,{'plan.md':text(self.p,'plan.md').replace('step 2','step two')},auth=self.a,session='s1')   # the holder's own save
  self.assertNotIn('warnings',mine)
  for who in ('web',None):   # the portal owner and the hub itself are only warned
   with self.subTest(who=who):
    r=save(self.p,{'plan.md':text(self.p,'plan.md').replace('step one' if who else 'step 1','step 1' if who else 'first step')},auth=who)
    self.assertIn('Touches a lock',r['warnings'][0])
  setting(locks='off')
  self.assertNotIn('warnings',save(self.p,{'plan.md':text(self.p,'plan.md').replace('first step','1')},auth=self.b))
 def test_sections_follow_their_text(self):
  l=self.lock(self.a,{'path':'plan.md','heading':'Plan'},session='s1')['locks'][0]
  def where(): r=lock_row(l['id']); return (r['state'],r['start_line'],r['end_line'])
  save(self.p,{'plan.md':'new 1\nnew 2\n'+MD},auth=self.b); self.assertEqual(where(),('active',7,15))
  self.assertEqual(lock_row(l['id'])['anchor_revision'],2)
  save(self.p,{'plan.md':text(self.p,'plan.md').replace('step 2\n','step 2\nstep 3\nstep 4\n')},auth=self.a,session='s1'); self.assertEqual(where(),('active',7,17))
  save(self.p,{'plan.md':text(self.p,'plan.md')+'tail\n'},auth=self.b); self.assertEqual(where(),('active',7,17))   # a change below leaves it
  save(self.p,{'plan.md':text(self.p,'plan.md').replace('new 1\n','')},auth=self.b); self.assertEqual(where(),('active',6,16))
  lines=text(self.p,'plan.md').splitlines(keepends=True)
  save(self.p,{'plan.md':''.join(lines[:5]+lines[16:])},auth=self.b)   # every line of the section removed
  self.assertEqual(where()[0],'lost'); self.assertEqual(lock_row(l['id'])['end_reason'],'a save removed every line of the section')
  told=store.locks_list(self.p,session='s1',auth=self.a)['notices']; self.assertIn('was lost',told[0])
  self.assertNotIn('notices',store.locks_list(self.p,session='s1',auth=self.a))   # told once
  self.assertNotIn('notices',store.locks_list(self.p,session='s9',auth=self.b))
  m=self.lock(self.a,{'path':'a.txt','start_line':1},session='s1')['locks'][0]
  store.checkpoint(self.p,rev(self.p),'delete a.txt',deleted=['a.txt'],auth=self.b)
  self.assertEqual((lock_row(m['id'])['state'],lock_row(m['id'])['end_reason']),('lost','the file was deleted'))

class LockLifeTests(LockBase):
 def test_expiry_renewal_and_length(self):
  got=self.lock(self.a,{'path':'a.txt'},minutes=500,session='s1')
  self.assertEqual(got['minutes'],120); self.assertIn('at most 120 minutes',got['warnings'][0])
  with self.assertRaisesRegex(ValueError,'above 0'): self.lock(self.a,{'path':'plan.md'},minutes=0)
  with self.assertRaisesRegex(ValueError,'above 0'): self.lock(self.a,{'path':'plan.md'},minutes=True)
  self.assertEqual(self.lock(self.a,{'path':'plan.md'},minutes=4.6,session='s1')['minutes'],5)
  lid=got['locks'][0]['id']
  with store.connect() as c: c.execute('UPDATE locks SET expires=? WHERE id=?',(time.time()-1,lid))
  self.assertEqual([x['path'] for x in store.locks_list(self.p)['locks']],['plan.md'])
  ended={x['id']:x for x in store.locks_list(self.p,include_ended=True)['locks']}
  self.assertEqual((ended[lid]['state'],ended[lid]['ended_by']),('expired','expired'))
  self.assertTrue(self.lock(self.b,{'path':'a.txt'})['ok'])   # free again
  self.assertNotIn('warnings',save(self.p,{'a.txt':'b was here\n'},auth=self.b))
  p=self.lock(self.a,{'path':'plan.md'},minutes=5,session='s1')['locks'][0]   # renew: same id, new length
  self.assertTrue(p['renewed_lock']); self.assertEqual(p['minutes'],5)
  with store.connect() as c: c.execute('UPDATE locks SET expires=? WHERE id=?',(time.time()+30,p['id']))
  save(self.p,{'plan.md':MD+'more\n'},auth=self.a,session='s1')   # a save of the holder's renews the lock it used
  self.assertGreater(lock_row(p['id'])['expires'],time.time()+4*60); self.assertIsNotNone(lock_row(p['id'])['renewed'])
  with self.assertRaisesRegex(ValueError,'include_ended'): store.locks_list(self.p,include_ended='yes')
 def test_unlock_by_id_path_or_all(self):
  a1,a2=(self.lock(self.a,{'path':p},session='s1')['locks'][0]['id'] for p in ('a.txt','docs/'))
  b1=self.lock(self.b,{'path':'plan.md'},session='s9')['locks'][0]['id']
  r=store.unlock_files(self.p,lock_ids=[a1,b1,'lk_none'],session='s1',auth=self.a)
  self.assertEqual(r['released'],[a1]); self.assertEqual(r['not_yours'][0]['id'],b1); self.assertEqual(r['not_found'],['lk_none'])
  self.assertEqual(lock_row(a1)['ended_by'],'holder')
  self.assertEqual(store.unlock_files(self.p,paths=['docs'+'/'],session='s1',auth=self.a)['released'],[a2])
  self.lock(self.a,{'path':'a.txt'},session='s1'); self.lock(self.a,{'path':'img.bin'},session='s2')
  self.assertEqual(len(store.unlock_files(self.p,session='s1',auth=self.a)['released']),1)   # every lock of this session; s2 keeps its own
  self.assertEqual(sorted(x['path'] for x in store.locks_list(self.p)['locks']),['img.bin','plan.md'])
  with self.assertRaisesRegex(ValueError,'list of text'): store.unlock_files(self.p,lock_ids='lk_x',auth=self.a)
 def test_a_session_that_stops_releases_its_locks(self):
  self.lock(self.a,{'path':'a.txt'},session='s1'); self.lock(self.a,{'path':'plan.md'},session='s2')
  store.agent_status_report(self.a,'claude','working',session='s1',project_id=self.p,task='edit')
  rows={(r['client'],r['session']):r for r in store.agent_status_list()}
  self.assertEqual(rows[(self.a,'s1')]['locks'],1)
  store.agent_status_report(self.a,'claude','stopped',session='s1',project_id=self.p)
  self.assertEqual([x['path'] for x in store.locks_list(self.p)['locks']],['plan.md'])
  self.assertEqual(store.locks_list(self.p,include_ended=True)['locks'][1]['ended_by'],'agent stopped')
  setting(release_on_stop='off')
  store.agent_status_report(self.a,'claude','stopped',session='s2',project_id=self.p)
  self.assertEqual([x['path'] for x in store.locks_list(self.p)['locks']],['plan.md'])
  setting(release_on_stop=None)
  store.agent_status_report(self.a,'claude','stopped',project_id=self.p)   # no session: nothing is released
  self.assertEqual(len(store.locks_list(self.p)['locks']),1)
 def test_the_owner_breaks_a_lock_and_its_holder_is_told_once(self):
  l=self.lock(self.a,{'path':'plan.md','heading':'Plan'},session='s1')['locks'][0]
  out=store.lock_break(self.p,l['id'],'  agent closed   without releasing ')
  self.assertEqual((out['state'],out['ended_by'],out['end_reason']),('broken','owner','agent closed without releasing'))
  with self.assertRaisesRegex(ValueError,'already ended'): store.lock_break(self.p,l['id'])
  with self.assertRaisesRegex(ValueError,'No such lock'): store.lock_break(self.p,'lk_none')
  got=self.lock(self.a,{'path':'a.txt'},session='s1')
  self.assertIn('broken by the owner: agent closed without releasing',got['notices'][0])
  self.assertNotIn('notices',self.lock(self.a,{'path':'img.bin'},session='s1'))
  self.assertIn('lock_break',operations.ADMIN); self.assertNotIn('lock_break',operations.UNAUDITED)
  self.assertIn('lock_break',operations.OPS)   # 1.32.0: project maintainers' keys on a multi-user hub; every other key is refused (teamwork_users_cases)
  with self.assertRaisesRegex(store.Forbidden,'in the portal'): store.lock_break(self.p,'lk_none',auth=self.a)
 def test_the_tick_forgets_old_locks_and_brief_me_lists_held_ones(self):
  l=self.lock(self.a,{'path':'a.txt','note':'tidying'},session='s1',agent='codex')['locks'][0]
  b=store.brief_me(self.p,'anything')['brief']
  self.assertIn('## Teamwork',b); self.assertIn('Locks held now (1)',b); self.assertIn(f'a.txt: {self.la}, codex, session s1, until',b); self.assertIn('(tidying)',b)
  self.assertLess(b.index('## Teamwork'),b.index('## Skills') if '## Skills' in b else len(b))
  store.unlock_files(self.p,auth=self.a,session='s1')
  self.assertNotIn('Locks held now',store.brief_me(self.p,'anything')['brief'])
  with store.connect() as c: c.execute('UPDATE locks SET ended=? WHERE id=?',(time.time()-8*86400,l['id']))
  store.locks_tick(); self.assertEqual(store.locks_list(self.p,include_ended=True)['locks'],[])

class LockSettingsTests(unittest.TestCase):
 def tearDown(self): reset()
 def test_lock_settings_follow_the_mode_and_check_their_values(self):
  store.teamwork_settings_set({'locks':None,'lock_minutes':None,'lock_max':None,'release_on_stop':None}); self.addCleanup(store.teamwork_settings_set,{'locks':None,'lock_minutes':None,'lock_max':None,'release_on_stop':None})   # 1.159.0: from the defaults, and back to them
  t=store.teamwork_settings()
  self.assertEqual({k:t['settings'][k] for k in LOCK_KEYS},{'locks':'warn','lock_minutes':15,'lock_max':120,'release_on_stop':'on'})
  self.assertEqual(t['choices']['locks'],['off','warn','enforce']); self.assertEqual(t['choices']['lock_minutes'],[5,10,15,30,60,120])
  from hubstore import teamwork
  self.assertEqual(teamwork.TEAMWORK_DEFAULTS['multi']['locks'],'enforce')
  got=store.teamwork_settings_set({'locks':'enforce','lock_minutes':30})
  self.assertEqual((got['settings']['locks'],got['settings']['lock_minutes'],sorted(got['own'])),('enforce',30,['lock_minutes','locks']))
  for settings,why in (({'lock_minutes':240},'must be one of'),({'lock_minutes':True},'must be one of'),({'locks':'maybe'},'must be one of'),
                       ({'release_on_stop':'yes'},'must be one of'),({'lock_minutes':120,'lock_max':60},'cannot be longer')):
   with self.subTest(why=why), self.assertRaisesRegex(ValueError,why): store.teamwork_settings_set(settings)
  self.assertEqual(store.teamwork_settings()['settings']['lock_minutes'],30)   # a refused change keeps the old values
 def test_new_alerts_are_opt_in(self):
  from hubstore import notify
  self.assertLessEqual({'lock_refused','lock_broken'},set(notify.NT_EVENTS))
  self.assertNotIn('lock_refused',notify._nt_events(None)); self.assertIn('handoffs',notify._nt_events(None))

class LockServerTests(unittest.TestCase):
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
 def test_rpc_access_refusals_and_breaking(self):
  self.assertGreaterEqual(tuple(map(int,self.server.VERSION.split('.'))),(1,30,0))
  a,ha=self.key('rpc lock a'); b,hb=self.key('rpc lock b'); ro,hro=self.key('rpc lock read-only'); lim,hlim=self.key('rpc lock restricted')
  p=store.create_project('RPC locks '+tag())['id']; other=store.create_project('RPC other '+tag())['id']; save(p,{'plan.md':MD})
  got=self.rpc(ha,'lock_files',project_id=p,locks=[{'path':'plan.md','heading':'Plan'}],session='s1',agent='claude')
  self.assertEqual(got.status_code,200,got.text); l=got.json()['locks'][0]; self.assertEqual(l['holder']['session'],'s1')
  self.assertFalse(self.rpc(hb,'lock_files',project_id=p,locks=[{'path':'plan.md'}]).json()['ok'])
  setting(locks='enforce')
  no=self.rpc(hb,'patch_files',project_id=p,base_revision=1,summary='x',edits=[{'path':'plan.md','old':'step 1','new':'one'}])
  self.assertEqual(no.status_code,409,no.text); self.assertEqual(no.json()['details']['locks'][0]['id'],l['id'])
  ok=self.rpc(self.web,'patch_files',project_id=p,base_revision=1,summary='owner',edits=[{'path':'plan.md','old':'step 1','new':'one'}])
  self.assertEqual(ok.status_code,200,ok.text); self.assertIn('Touches a lock',ok.json()['warnings'][0])
  store.key_policy(ro,True,False)
  self.assertEqual(self.rpc(hro,'locks_list',project_id=p).status_code,200)
  self.assertEqual(self.rpc(hro,'lock_files',project_id=p,locks=[{'path':'x.txt'}]).status_code,403)
  self.assertEqual(self.rpc(hro,'unlock_files',project_id=p).status_code,403)
  store.device_restrict(lim); store.access_grant(other,lim)
  self.assertEqual(self.rpc(hlim,'locks_list',project_id=p).status_code,403)
  self.assertEqual(self.rpc(hlim,'lock_files',project_id=p,locks=[{'path':'x.txt'}]).status_code,403)
  self.assertEqual(self.rpc(hlim,'locks_list',project_id=other).status_code,200)
  self.assertNotEqual(self.rpc(hb,'lock_break',project_id=p,lock_id=l['id']).status_code,200)   # only the portal breaks locks
  def logged():   # the table, not audit_list's newest 100
   c=store.connect()
   try: return c.execute('SELECT COUNT(*) FROM audit').fetchone()[0]
   finally: c.close()
  before=logged()
  br=self.rpc(self.web,'lock_break',project_id=p,lock_id=l['id'],reason='stuck')
  self.assertEqual(br.status_code,200,br.text); self.assertEqual(br.json()['state'],'broken')
  self.assertEqual(store.audit_list()[0]['operation'],'lock_break'); self.assertEqual(logged(),before+1)
  told=self.rpc(ha,'locks_list',project_id=p,session='s1').json()
  self.assertIn('broken by the owner: stuck',told['notices'][0])
  self.assertEqual(self.rpc(self.web,'locks_list',project_id=p,include_ended=True).json()['locks'][0]['state'],'broken')
 def test_portal_pieces(self):
  root=Path(__file__).resolve().parents[1]
  files=(root/'static/js/files.js').read_text(); locks=(root/'static/js/locks.js').read_text(); page=(root/'static/js/settings-page.js').read_text()
  self.assertIn("new URL('locks.js',document.currentScript.src)",files); self.assertIn("typeof locksRender==='function'",files)
  self.assertIn("api('locks_list'",locks); self.assertIn("api('lock_break'",locks); self.assertIn("$('project-danger')",locks)
  self.assertIn("'settings-teamwork-locks'",page); self.assertIn('TEAMWORK_LOCK_KEYS',page)
  self.assertIn('r.locks',(root/'static/js/agents-now.js').read_text())
  import re
  names=re.findall(r'^(?:async\s+)?(?:const|let|var|class|function\*?)\s+([A-Za-z_$][\w$]*)',locks,re.M)
  self.assertTrue(names and all(n.startswith('locks') for n in names),names)   # loaded beside every other script: its names are its own

class LockMcpTests:
 """MCP: the lock tools are listed and work for a connector key, with sessions telling its agents apart. Copied onto EndToEnd by test_hub.py."""
 def test_lock_tools_over_mcp(self):
  k=store.tokens_create('Connector: Locks '+tag()); h=self.mcp_headers(k['token'])
  tools={t['name']:t for t in self.mcp(h,'tools/list').json()['result']['tools']}
  self.assertLessEqual({'lock_files','unlock_files','locks_list','lock_break'},set(tools))   # lock_break: a tool from 1.32.0, for project maintainers on a multi-user hub
  for arg in ('locks','minutes','session','agent','wait_seconds'): self.assertIn(arg,tools['lock_files']['inputSchema']['properties'])
  self.assertNotIn('auth',tools['lock_files']['inputSchema']['properties'])
  p=store.create_project('MCP locks '+tag())['id']; save(p,{'plan.md':MD})
  got=json.loads(self.call(h,'lock_files',project_id=p,locks=[{'path':'plan.md','heading':'Plan','note':'mcp'}],session='duet-1',agent='claude-duet')['content'][0]['text'])
  self.assertTrue(got['ok']); self.assertEqual((got['locks'][0]['start_line'],got['locks'][0]['holder']['label']),(5,k['label']))
  other=json.loads(self.call(h,'lock_files',project_id=p,locks=[{'path':'plan.md','start_line':6}],session='duet-2')['content'][0]['text'])
  self.assertFalse(other['ok']); self.assertEqual(other['blocked'][0]['held_by']['session'],'duet-1')
  refused=self.call(h,'lock_break',project_id=p,lock_id=got['locks'][0]['id'])   # the owner's own keys and agents still break locks only in the portal
  self.assertTrue(refused.get('isError'),refused); self.assertIn('in the portal',refused['content'][0]['text'])
  t0=time.monotonic(); waited=json.loads(self.call(h,'lock_files',project_id=p,locks=[{'path':'plan.md'}],session='duet-2',wait_seconds=2)['content'][0]['text'])
  self.assertFalse(waited['ok']); self.assertGreaterEqual(time.monotonic()-t0,1.4)
  listed=json.loads(self.call(h,'locks_list',project_id=p,session='duet-2')['content'][0]['text'])
  self.assertEqual([x['mine'] for x in listed['locks']],[False])
  warned=self.call(h,'patch_files',project_id=p,base_revision=1,summary='touch',edits=[{'path':'plan.md','old':'step 1','new':'one'}],session='duet-2')
  self.assertFalse(warned.get('isError'),warned); self.assertIn('Touches a lock',warned['content'][0]['text'])
  done=json.loads(self.call(h,'unlock_files',project_id=p,session='duet-1')['content'][0]['text'])
  self.assertEqual(len(done['released']),1)
  self.assertEqual(json.loads(self.call(h,'locks_list',project_id=p)['content'][0]['text'])['locks'],[])
