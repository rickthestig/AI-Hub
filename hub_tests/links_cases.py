"""Links that go on after a restore, a replaced key or a save in the middle of a push (hub 1.237.0): sharing with another hub when that hub was
restored from a backup, everything that names a computer's key after the key is replaced, what an approved push to Git may send, and files
whose names differ only in capital letters in Git."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hub_tests.git_link_cases import GitBase, rev as git_rev
from hub_tests.peer_hubs_cases import PeerHubsTests as _Peer, files, last_meta, rev
from hub_tests.teamwork_users_cases import single
__all__=['PeerRestoredTests','KeyMovesTests','GitApprovedPushTests','GitCaseTests','SkillAgainTests','LinksPortalTests']

import contextlib, re, shutil, subprocess
import store
from hubstore import peer_hubs as ph

def columns(c):
 """{table: [columns]} of the hub's database."""
 return {t:[r[1] for r in c.execute(f'PRAGMA table_info("{t}")')] for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

def put_back(pid,to):
 """The hub that holds this project was restored from a backup made at revision `to`: what came later is gone, and its numbers come round again."""
 with store.connect() as c:
  for t in ('checkpoints','file_versions','provenance_records'): c.execute(f'DELETE FROM {t} WHERE project=? AND revision>?',(pid,to))
  c.execute('UPDATE projects SET revision=? WHERE id=?',(to,pid))

class PeerRestoredTests(unittest.TestCase):
 setUpClass=classmethod(_Peer.setUpClass.__func__)
 tidy=_Peer.tidy; transport=_Peer.transport; share=_Peer.share; link=_Peer.link; tick=_Peer.tick
 def setUp(self): single(); _Peer.setUp(self)   # a hub for more than one person would hold what comes in for a review
 def day_of_work(self,**kw):
  """In step at the host's revision 1 (its backup), then a day of work on this hub that crossed (the host's revision 2)."""
  self.link(**kw); v=self.tick(); self.assertEqual((v['state'],v['last_error']),('on',''))
  save(self.guest,{'app.py':'a day of work\n','feature.py':'new today\n'},summary='work here'); v=self.tick(); self.assertEqual((v['state'],v['last_error']),('on',''),(v['why'],v['rewound'],v['conflicts']))
  self.assertEqual((rev(self.host),files(self.host)['feature.py']),(2,'new today\n')); self.alerts.clear()
 def test_a_hub_restored_from_a_backup_pauses_the_link_instead_of_undoing_this_hubs_work(self):
  self.day_of_work(); mine=files(self.guest); r=rev(self.guest)
  put_back(self.host,1); v=self.tick()
  self.assertEqual((files(self.guest),rev(self.guest),rev(self.host)),(mine,r,1))   # nothing crossed, either way
  self.assertEqual((v['state'],v['why']),('paused','rewound')); w=v['rewound']
  self.assertEqual((w['kind'],w['seen'],w['rev'],w['mine'],w['theirs']),('older',2,1,True,True))
  self.assertEqual(w['files'],[['app.py','different there'],['feature.py','not there any more']])
  self.assertEqual(len(self.alerts),1); a=self.alerts[0]; self.assertEqual(a[0][0],'peers'); self.assertIn('older version',a[0][1]); self.assertIn('alerts',a[1]['also'])
  save(self.guest,{'more.py':'x\n'}); store.peer_links_tick(); self.assertEqual(rev(self.host),1)   # a save here does not start it again
  v=store.peer_link_pause(self.guest,False); self.assertEqual((v['state'],v['why'],len(self.alerts)),('paused','rewound',1))   # looked again: still so, and no second alert
  self.assertEqual(files(self.guest)['app.py'],'a day of work\n')
 def test_send_this_hubs_version(self):
  self.day_of_work(); put_back(self.host,1); self.tick()
  v=store.peer_link_resolve(self.guest,'mine')
  self.assertEqual((v['state'],v['why'],v['rewound']),('on','',None))
  self.assertEqual({k:x for k,x in files(self.host).items() if not k.startswith('data/')},files(self.guest))
  r=(rev(self.guest),rev(self.host)); self.tick(); self.tick(); self.assertEqual((rev(self.guest),rev(self.host)),r)
  save(self.host,{'README.md':'after\n'}); self.tick(); self.assertEqual(files(self.guest)['README.md'],'after\n')   # and it goes on as before
 def test_take_theirs_is_a_new_revision_and_this_hubs_stays_in_history(self):
  self.day_of_work(); r=rev(self.guest); put_back(self.host,1); self.tick()
  v=store.peer_link_resolve(self.guest,'theirs')
  self.assertEqual((v['state'],rev(self.guest)),('on',r+1)); self.assertEqual(files(self.guest),{'app.py':'a\nb\nc\nd\ne\n','README.md':'hello\n'})
  self.assertIn('went back to revision 1',last_meta(self.guest)['summary'])
  self.assertEqual(store.read_file(self.guest,'feature.py',revision=r)['text'],'new today\n')
  self.tick(); self.assertEqual((rev(self.guest),rev(self.host)),(r+1,1))
 def test_take_theirs_again_when_the_same_files_came_in_once_before(self):
  """The restored revision's number and files are ones this link took in before: the same save must not be answered from memory."""
  self.link(); self.tick(); save(self.guest,{'app.py':'mine\n','README.md':'mine\n'}); self.tick(); put_back(self.host,1); self.tick()
  store.peer_link_resolve(self.guest,'theirs'); self.assertEqual(files(self.guest),{'app.py':'a\nb\nc\nd\ne\n','README.md':'hello\n'})
 def test_the_same_number_with_another_save_behind_it_and_work_gone_on_past_it(self):
  for extra in (0,2):
   with self.subTest(extra=extra):
    if extra: self.tidy(); self.setUp()
    self.day_of_work(); self.tick()   # the second look notes which save revision 2 is
    put_back(self.host,1)
    for i in range(1+extra): save(self.host,{'other.txt':f'{i}\n'},summary='on the restored hub')
    v=self.tick(); self.assertEqual((v['state'],v['why'],v['rewound']['kind']),('paused','rewound','other'))
    self.assertEqual(files(self.guest)['app.py'],'a day of work\n'); self.assertIn(['other.txt','only there'],v['rewound']['files'])
 def test_a_change_there_after_it_was_shown_asks_again(self):
  self.day_of_work(); put_back(self.host,1); self.tick(); save(self.host,{'late.txt':'saved after the restore\n'})
  v=store.peer_link_resolve(self.guest,'mine')
  self.assertEqual((v['state'],v['why'],v['rewound']['rev']),('paused','rewound',2)); self.assertIn('late.txt',files(self.host)); self.assertIn(['late.txt','only there'],v['rewound']['files'])
  store.peer_link_resolve(self.guest,'mine'); self.assertEqual((files(self.host)['late.txt'],files(self.host)['feature.py']),('saved after the restore\n','new today\n'))   # their own file stays there
  self.tick(); self.assertEqual(files(self.guest)['late.txt'],'saved after the restore\n')   # and comes in like any new file
 def test_sending_ours_never_takes_away_the_other_hubs_own_files(self):
  """A link that only sends: what the other hub has of its own was never this link's, and is not listed either."""
  save(self.host,{'theirs-only.txt':'the other hub keeps this\n'}); self.link(settings={'direction':'send'}); save(self.guest,{'feature.py':'x\n','gone.txt':'old\n'}); self.tick(); back=rev(self.host)
  save(self.guest,{'feature.py':'y\n','gone.txt':'newer\n'}); self.tick(); store.checkpoint(self.guest,rev(self.guest),'not needed',deleted=['gone.txt']); self.tick(); self.assertNotIn('gone.txt',files(self.host))
  put_back(self.host,back); v=self.tick(); self.assertEqual(v['rewound']['files'],[['feature.py','different there'],['gone.txt','deleted here']])   # a file this hub deleted since the backup is this link's
  v=store.peer_link_resolve(self.guest,'mine'); self.assertEqual((v['state'],v['last_error']),('on',''))
  self.assertEqual(files(self.host),{'app.py':'a\nb\nc\nd\ne\n','README.md':'hello\n','data/app.sqlite':'stays here\n','theirs-only.txt':'the other hub keeps this\n','feature.py':'y\n'})
 def test_a_file_declined_in_a_review_link_stays_there(self):
  self.link(settings={'incoming':'review'}); self.tick()
  def answer(yes):
   i=next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='peer' and i['project']==self.guest); (store.approval_approve if yes else store.approval_decline)(i['id']); self.tick()
  answer(True); save(self.host,{'draft.txt':'only the other hub wants it\n'}); self.tick(); answer(False); back=rev(self.host)
  save(self.guest,{'f.py':'1\n'}); self.tick(); put_back(self.host,back); v=self.tick(); self.assertEqual(v['rewound']['files'],[['draft.txt','only there'],['f.py','not there any more']])
  store.peer_link_resolve(self.guest,'mine'); self.assertEqual((files(self.host)['draft.txt'],files(self.host)['f.py']),('only the other hub wants it\n','1\n')); self.tick(); self.assertNotIn('draft.txt',files(self.guest))   # nor does it come in without a yes
 def test_a_file_left_there_for_its_size_is_neither_deleted_nor_put_back_to_an_older_one(self):
  self.link(); self.tick(); save(self.host,{'grew.txt':'small\n'}); self.tick(); self.assertEqual(files(self.guest)['grew.txt'],'small\n')
  big=lambda n: n*300
  with unittest.mock.patch.object(ph,'MAX_FILE',100),unittest.mock.patch.object(ph,'_sizes',lambda c,hashes: {}):   # both hubs are this one here: a file the other holds is not at hand
   save(self.host,{'grew.txt':big('1'),'big.bin':big('a')}); v=self.tick(); self.assertEqual({x[0] for x in v['skipped']},{'big.bin','grew.txt'}); back=rev(self.host)
   save(self.host,{'grew.txt':big('2'),'big.bin':big('b')}); self.tick(); save(self.guest,{'f.py':'1\n'}); self.tick()
   put_back(self.host,back); v=self.tick(); self.assertEqual(v['rewound']['files'],[['f.py','not there any more']])
   v=store.peer_link_resolve(self.guest,'mine'); self.assertEqual((v['state'],v['last_error']),('on','')); got=files(self.host); self.assertEqual((got['grew.txt'],got['big.bin'],got['f.py']),(big('1'),big('a'),'1\n'))
   self.assertEqual({x[0] for x in v['skipped']},{'big.bin','grew.txt'})
 def test_an_answer_that_could_not_get_through_and_finds_newer_changes_is_said_again(self):
  self.day_of_work(); put_back(self.host,1); self.tick(); self.assertEqual(len(self.alerts),1)
  with unittest.mock.patch.object(ph,'_peer_http',side_effect=ph.PeerError('Could not reach hub.test','net')): v=store.peer_link_resolve(self.guest,'mine')
  self.assertEqual(v['state'],'on'); self.assertIn('Could not reach',v['last_error'])
  save(self.host,{'late.txt':'saved after the restore\n'}); store.peer_links_tick(time.time()+3600)
  self.assertEqual((store.peer_link_get(self.guest)['why'],len(self.alerts)),('rewound',2))
 def test_a_receive_only_link_may_only_take_theirs(self):
  self.link(can_send=False); self.tick(); save(self.host,{'app.py':'newer\n'}); self.tick(); save(self.guest,{'own.txt':'stays here\n'}); self.tick()
  put_back(self.host,1); w=self.tick()['rewound']; self.assertEqual((w['mine'],w['theirs']),(False,True)); self.assertEqual(w['files'],[['app.py','different there']])
  with self.assertRaisesRegex(ValueError,'only takes'): store.peer_link_resolve(self.guest,'mine')
  store.peer_link_resolve(self.guest,'theirs'); self.assertEqual(files(self.guest)['app.py'],'a\nb\nc\nd\ne\n'); self.assertEqual(files(self.guest)['own.txt'],'stays here\n')
 def test_a_share_made_read_only_meanwhile_does_not_let_the_old_files_in(self):
  self.day_of_work(); put_back(self.host,1); self.tick(); store.peer_share_set(store.peer_shares_list(self.host)[0]['id'],False)
  v=store.peer_link_resolve(self.guest,'mine'); self.assertEqual((v['state'],v['why'],v['rewound']['mine']),('paused','rewound',False))
  self.assertEqual(files(self.guest)['app.py'],'a day of work\n')
 def test_a_review_link_takes_theirs_without_a_second_yes_and_an_ordinary_host_never_pauses(self):
  self.link(settings={'incoming':'review'}); self.tick()
  store.approval_approve(next(i for i in store.approvals_inbox()['waiting'] if i['kind']=='peer' and i['project']==self.guest)['id']); self.tick()
  for i in range(3): save(self.guest,{'app.py':f'{i}\n'}); self.assertEqual(self.tick()['state'],'on'); self.tick()
  put_back(self.host,1); self.assertEqual(self.tick()['why'],'rewound')
  self.assertFalse(any(i['kind']=='peer' and i['project']==self.guest for i in store.approvals_inbox()['waiting']))
  store.peer_link_resolve(self.guest,'theirs'); self.assertEqual(files(self.guest)['app.py'],'a\nb\nc\nd\ne\n')
 def test_unlinking_leaves_no_rows(self):
  self.day_of_work(); put_back(self.host,1); self.tick(); store.peer_link_remove(self.guest)
  with store.connect() as c:
   for t in ('peer_marks','peer_rewinds','peer_gone'): self.assertIsNone(c.execute(f'SELECT 1 FROM {t} WHERE project=?',(self.guest,)).fetchone())

@unittest.skipUnless(shutil.which('node'),'node is not installed')   # the deploy gate's container has no node
class LinksPortalTests(unittest.TestCase):
 def test_the_panel_offers_both_sides_after_a_restore(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'peer_rewound_test.js')],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)

class KeyMovesTests(unittest.TestCase):
 """What names a computer's key goes on when the key is replaced (hubstore/key_moves.py)."""
 FP=sha(b'links-cases-computer')
 def setUp(self):
  self.t=tag(); self.made=store.tokens_create('Desk '+self.t); self.old=self.made['id']; self.keys=[self.old]
  self.p=store.create_project('Key moves '+self.t)['id']; save(self.p,{'a.txt':'1\n','package.json':'{}'}); self.skill='follow-'+self.t.lower()
  with store.connect() as c: self.meta={r[0]:r[1] for r in c.execute("SELECT key,value FROM meta WHERE key IN ('task_routing','key_moves_repaired')")}
  self.addCleanup(self.tidy)
 def tidy(self):
  with store.connect() as c:
   c.execute('DELETE FROM mt_schedules WHERE project=?',(self.p,))
   for t,col in (('board_agents','target'),('skill_subscriptions','subscriber'),('usage_alert_rules','target'),('inbox_rules','receiver')):
    for k in self.keys: c.execute(f'DELETE FROM {t} WHERE {col}=?',(k,))
   for k in ('task_routing','key_moves_repaired'):
    c.execute('DELETE FROM meta WHERE key=?',(k,))
    if k in self.meta: c.execute('INSERT INTO meta(key,value) VALUES(?,?)',(k,self.meta[k]))
  for k in self.keys:
   with contextlib.suppress(Exception): store.tokens_revoke(k)
  with contextlib.suppress(ValueError): store.skill_delete(self.skill)
  store.project_delete(self.p,self.p)
 def point_at_it(self):
  """The settings a person makes that name a computer."""
  k=self.old
  self.assertEqual(store.token_auth(self.made['token'],self.FP)[0],k); store.device_register(k,dict(hostname='desk-'+self.t,client='aihub-1.91.0')); store.home_set(self.p,k)
  with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants VALUES(?,?)',(self.p,k))
  store.board_agent_set(target=k,tier='worker',agent='codex')
  store.skill_publish(self.skill,{'SKILL.md':f'---\nname: {self.skill}\ndescription: d\n---\nx'},'','web'); store.skill_follow(k,'skill',self.skill)
  store.live_checks_set(self.p,dict(checks=[dict(kind='computer',name='tests',on=True,check='tests',computer=k)]))
  store.maint_tests_set(self.p,approve=True,schedule=dict(name='nightly',check_name='tests',hosts=[k],schedule='daily 02:00',tz='UTC',timeout=10))
  store.project_secrets_set(self.p,[dict(name='API_KEY',computers=[k])]); store.inbox_set(k,'listed',[k])
  store.usage_alert_set(kind='quiet',scope='key',target=k,settings=dict(hours=5))
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('task_routing',?)",(json.dumps(dict(json.loads(self.meta.get('task_routing') or '{}'),note=k)),))
 def named(self,key):
  """{table.column} that holds this id anywhere in the database, history left out."""
  from hubstore import key_moves as km
  with store.connect() as c: return {f'{t}.{col}' for t,cols in columns(c).items() for col in cols if f'{t}.{col}' not in {*km.KM_STAYS,'audit_trail.detail'} and not t.startswith('search_files')
   and c.execute(f'SELECT 1 FROM "{t}" WHERE instr(cast("{col}" as text),?)>0 LIMIT 1',(key,)).fetchone()}
 def replace(self):
  n=store.key_rotate(self.old); self.keys.append(n['id']); self.assertEqual(store.token_auth(n['token'],self.FP)[0],n['id']); return n['id']
 def older_hub(self,at=None):
  """Retire what is due as a hub before 1.237.0 did: only the work in progress moves."""
  with unittest.mock.patch('hubstore.key_hygiene._key_moves'),unittest.mock.patch('hubstore.key_hygiene.key_moves_repair',return_value=([],[])): return store.key_hygiene_tick(at or time.time()+8*86400)
 def rows(self,sql,*args):
  with store.connect() as c: return [tuple(r) for r in c.execute(sql,args)]
 def twins(self,new):
  """What both keys have when a computer worked on under both: running totals of the same transcripts, and the same settings made again for the new key."""
  day=time.time()-3600; ev=lambda e,n,at: dict(input=n,output=1,model='claude-sonnet-4',event=e+self.t,agent='claude',at=at)
  store.usage_tokens_report(self.old,[ev('a',10,day),ev('b',90,day+60),ev('c',5,day),ev('only-old',7,day)]); store.usage_tokens_report(new,[ev('a',30,day+60),ev('b',50,day),ev('c',8,day)])
  gone=store.usage_budget_set(scope='key',target=self.old,amount=5)['id']; kept=store.usage_budget_set(scope='key',target=new,amount=7)['id']
  with store.connect() as c: c.executemany('INSERT INTO usage_budget_alerts VALUES(?,?,?,?,?)',[(b,k,'2026-12','warn',1.0) for b,k in ((gone,self.old),(kept,new))])
  for k in (self.old,new): store.usage_alert_set(kind='quiet',scope='key',target=k,settings=dict(hours=9)); store.board_agent_set(target=k,tier='worker',agent='claude')
  return gone,kept
 def one_of_each(self,new,gone,kept):
  self.addCleanup(lambda: self.rows('DELETE FROM usage_tokens WHERE key=?',new)); self.addCleanup(lambda: self.rows('DELETE FROM usage_budgets WHERE id=?',kept)); self.addCleanup(lambda: self.rows('DELETE FROM usage_budget_alerts WHERE budget=?',kept))
  self.assertEqual(self.rows('SELECT event,input FROM usage_tokens WHERE key IN (?,?) ORDER BY event',self.old,new),[('a'+self.t,30),('b'+self.t,90),('c'+self.t,8),('only-old'+self.t,7)])   # the later total, never the sum
  self.assertEqual(self.rows('SELECT id,target,amount FROM usage_budgets WHERE id IN (?,?)',gone,kept),[(kept,new,7.0)]); self.assertEqual(self.rows('SELECT budget,who FROM usage_budget_alerts WHERE budget IN (?,?)',gone,kept),[(kept,new)])
  self.assertEqual(self.rows('SELECT target,settings FROM usage_alert_rules WHERE target IN (?,?) AND settings LIKE ?',self.old,new,'%9%'),[(new,'{"hours": 9}')])
  self.assertEqual(self.rows("SELECT target FROM board_agents WHERE target IN (?,?) AND agent='claude'",self.old,new),[(new,)])
 def test_what_both_keys_have_stays_once_and_the_old_key_retires(self):
  self.assertEqual(store.token_auth(self.made['token'],self.FP)[0],self.old); new=self.replace(); two=self.twins(new); store.key_use_seen(new,'')
  self.assertEqual(store.key_hygiene_tick(time.time()+700)['retired'],1); self.one_of_each(new,*two); self.assertEqual(store.token_auth(self.made['token'],self.FP)[1],401)
 def test_the_same_on_a_hub_that_was_updated_with_such_rows(self):
  self.assertEqual(store.token_auth(self.made['token'],self.FP)[0],self.old); new=self.replace(); two=self.twins(new); self.older_hub(); self.assertIn('usage_tokens.key',self.named(self.old))
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='key_moves_repaired'")
  store.key_hygiene_tick(); self.one_of_each(new,*two); self.assertEqual(self.named(self.old),set())
 def test_one_key_in_trouble_holds_up_no_other(self):
  from hubstore import key_hygiene as kh, key_moves as km
  bad=self.old; self.assertEqual(store.token_auth(self.made['token'],self.FP)[0],bad); new=self.replace(); other=store.tokens_create('Other '+self.t); on=store.key_rotate(other['id']); self.keys+=[other['id'],on['id']]
  real=km._key_moves
  def moves(c,old,n):
   real(c,old,n)
   if old==bad: raise sqlite3.IntegrityError('trouble')
  live=lambda: {k for k, in self.rows('SELECT id FROM tokens')}; said=lambda: [p['error'] for p in store.loop_problems() if p['name']=='Replaced keys']
  with unittest.mock.patch.object(kh,'_key_moves',moves): self.assertEqual(store.key_hygiene_tick(time.time()+8*86400)['retired'],1)
  self.assertIn(bad,live()); self.assertNotIn(other['id'],live()); self.assertEqual(said(),['IntegrityError: trouble']); self.assertTrue(self.replaced(other['id'])); self.assertFalse(self.replaced(bad))
  self.assertEqual(store.key_hygiene_tick(time.time()+8*86400)['retired'],1); self.assertNotIn(bad,live()); self.assertEqual(said(),[])
  # The same for the one-time repair: the pair in trouble alone is tried again, and it is not marked done before every pair is through.
  a,b=store.tokens_create('A '+self.t),store.tokens_create('B '+self.t); self.keys+=[a['id'],b['id']]; na,nb=(store.key_rotate(k['id'])['id'] for k in (a,b)); self.keys+=[na,nb]
  for k in (a,b): store.board_agent_set(target=k['id'],tier='worker',agent='codex')
  self.older_hub(); bad=a['id']; where=lambda: {t for t, in self.rows('SELECT target FROM board_agents WHERE target IN (?,?,?,?)',a['id'],b['id'],na,nb)}
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='key_moves_repaired'")
  with unittest.mock.patch.object(km,'_key_moves',moves): store.key_hygiene_tick(); store.key_hygiene_tick()
  self.assertEqual(where(),{a['id'],nb}); self.assertEqual(said(),['IntegrityError: trouble']); self.assertEqual(self.rows("SELECT 1 FROM meta WHERE key='key_moves_repaired'"),[])
  self.assertEqual(len([e for e in store.audit_trail_list(op='key_links_repaired',limit=20)['entries'] if e['detail']['old']==b['id']]),1)
  store.key_hygiene_tick(); self.assertEqual(where(),{na,nb}); self.assertEqual(said(),[]); self.assertEqual(len(self.rows("SELECT 1 FROM meta WHERE key='key_moves_repaired'")),1)
 def replaced(self,old): return [e for e in store.audit_trail_list(op='key_replaced',limit=20)['entries'] if e['detail']['old']==old]
 def test_a_key_replaced_while_the_hub_was_back_on_an_older_version_is_repaired_after_the_next_start(self):
  from hubstore import key_moves as km
  store.key_hygiene_tick(); self.point_at_it(); new=self.replace(); self.older_hub(); store.key_hygiene_tick(); self.assertIn('board_agents.target',self.named(self.old))
  with unittest.mock.patch.object(km,'_KM_LOOKED',[False]): store.key_hygiene_tick()   # the hub starts again
  self.assertEqual(self.named(self.old)-{'inbox_rules.receiver'},set()); self.assertIn('board_agents.target',self.named(new))
 def test_a_first_use_the_database_was_too_busy_for_goes_at_the_next_request(self): self.busy_first_use(True)
 def test_a_first_use_the_database_was_too_busy_for_goes_when_the_old_key_retires(self): self.busy_first_use(False)
 def busy_first_use(self,again):
  """What the new key's first use brings along is written down with the copy itself: it goes at the next request, or at the latest when the old key retires."""
  from hubstore import key_hygiene as kh
  follows=lambda k: [s['value'] for s in store.skill_subscriptions(k)['subscriptions']]
  self.point_at_it(); new=self.replace()
  with unittest.mock.patch.object(kh,'key_moves_used',side_effect=sqlite3.OperationalError('database is locked')): store.key_use_seen(new,'')
  self.assertEqual(follows(new),[])
  if again: self.assertTrue(store.key_use_due(new,'')); store.key_use_seen(new,''); self.assertEqual((follows(new),follows(self.old)),([self.skill],[self.skill]))
  self.assertEqual(store.key_hygiene_tick(time.time()+700)['retired'],1); self.assertEqual((follows(new),follows(self.old)),([self.skill],[]))
 def test_what_the_owner_took_off_the_new_key_does_not_come_back_when_the_old_one_retires(self):
  self.point_at_it(); new=self.replace(); store.key_use_seen(new,''); store.skill_unfollow(new,'skill',self.skill)
  store.key_hygiene_tick(time.time()+700); self.assertEqual(store.skill_subscriptions(new)['subscriptions'],[])
 def test_a_replacement_in_use_that_is_itself_replaced_loses_nothing(self):
  self.point_at_it(); mid=self.replace(); store.key_use_seen(mid,''); last=self.replace(); store.key_use_seen(last,''); self.assertEqual(self.named(mid)-{'inbox_rules.receiver'},set())
  store.key_hygiene_tick(time.time()+700); self.assertEqual([a['target'] for a in store.board_agents()['agents'] if a['target'] in self.keys],[last]); self.assertEqual([s['name'] for s in store.skill_sync(last)['skills']],[self.skill])
 @unittest.skipIf(store.PG,'reads the unique indexes as SQLite lists them')
 def chain(self):
  """A key replaced, and its replacement replaced too: [first, middle, newest]."""
  store.token_auth(self.made['token'],self.FP); store.board_agent_set(target=self.old,tier='worker',agent='codex'); ks=[self.old]
  for _ in (1,2): ks.append(store.key_rotate(ks[-1])['id']); self.keys.append(ks[-1])
  return ks
 def alive(self,ks): return [bool(self.rows('SELECT 1 FROM tokens WHERE id=?',k)) for k in ks]
 def test_a_key_replaced_twice_retires_though_the_one_between_was_never_used(self):
  ks=self.chain(); store.key_use_seen(ks[2],''); store.key_hygiene_tick(time.time()+700); store.key_hygiene_tick(time.time()+8*86400)
  self.assertEqual(self.alive(ks),[False,False,True]); self.assertEqual(self.rows("SELECT target FROM board_agents WHERE target IN (?,?,?)",*ks),[(ks[2],)])
 def test_the_first_of_two_in_trouble_once_retires_at_a_later_look(self):
  import hubstore.key_hygiene as kh
  ks=self.chain()
  for k in ks[1:]: store.key_use_seen(k,'')
  real=kh._key_moves
  def bad(c,o,n):
   if o==ks[0]: raise RuntimeError('database is locked')
   return real(c,o,n)
  with unittest.mock.patch.object(kh,'_key_moves',bad): store.key_hygiene_tick(time.time()+700)
  self.assertEqual(self.alive(ks),[True,False,True]); store.key_hygiene_tick(time.time()+86400); self.assertEqual(self.alive(ks),[False,False,True])
 def test_every_unique_index_over_a_column_that_moves_says_which_row_stays(self):
  from hubstore import key_moves as km, key_hygiene as kh
  moved=[*km.KM_EARLY,*km.KM_ROWS,*((t,x) for t,x,_ in kh.MOVED),('agent_keys','parent'),('provenance_signers','device')]; missing=[]
  with store.connect() as c:
   for t,col in moved:
    for ix in c.execute(f'PRAGMA index_list("{t}")').fetchall():
     cols={r[2] for r in c.execute(f'PRAGMA index_info("{ix[1]}")')}
     if ix[2] and ix[3]!='pk' and col in cols and cols!={col,*km.KM_ONE.get((t,col),())}: missing.append((t,col,sorted(cols)))
    if (t,col) not in km.KM_EARLY+km.KM_ROWS: self.assertFalse(km._km_cols(c,t)[col],f'{t}.{col} is part of a primary key')
  self.assertEqual(missing,[],'say in KM_ONE (hubstore/key_moves.py) which rows are the same when both keys have one')
 def test_everything_that_named_the_key_names_the_new_one(self):
  self.point_at_it(); before=self.named(self.old)
  for x in ('board_agents.target','skill_subscriptions.subscriber','live_checks.settings','mt_schedules.hosts','secret_names.computers','usage_alert_rules.target','meta.value'): self.assertIn(x,before)
  with store.connect() as c: consent=c.execute('SELECT consent FROM mt_schedules WHERE project=?',(self.p,)).fetchone()[0]
  new=self.replace(); store.key_use_seen(new,'198.51.100.7')
  got=store.skill_sync(new,have={self.skill:1}); self.assertEqual(([s['name'] for s in got['skills']],got['remove']),([self.skill],[]))   # at once: nothing is taken off the computer
  self.assertEqual(store.skill_sync(self.old,have={self.skill:1})['remove'],[])   # and a program that still uses the old key takes nothing off either
  self.assertEqual([a['target'] for a in store.board_agents()['agents'] if a['target'] in self.keys],[new])
  with store.connect() as c: self.assertEqual(json.loads(c.execute('SELECT computers FROM secret_names WHERE scope=?',(self.p,)).fetchone()[0]),[self.old,new])
  self.assertEqual(store.key_hygiene_tick(time.time()+700)['retired'],1)
  from hubstore.key_hygiene import COPIED
  self.assertEqual(self.named(self.old)-{f'{t}.{c}' for t,c in COPIED},set()); self.assertLessEqual(before-{'tokens.id','key_use.key','inbox_rules.receiver'},self.named(new))
  from hubstore.maint_tests import _consent, _row
  with store.connect() as c: r=c.execute('SELECT * FROM mt_schedules WHERE project=?',(self.p,)).fetchone(); self.assertNotEqual(r['consent'],consent); self.assertEqual(r['consent'],_consent(_row(r)))
  save(self.p,{'a.txt':'2\n'}); store.live_checks_tick()
  self.assertIn(('check',2),[(t['kind'],t['revision']) for t in store.tasks_claim(new)])   # the check goes to the computer again
 def test_a_check_that_passed_does_not_run_again_for_the_new_key(self):
  self.point_at_it(); save(self.p,{'a.txt':'2\n'}); store.live_checks_tick(); [t]=[t for t in store.tasks_claim(self.old) if t['kind']=='check']
  store.tasks_report(self.old,t['id'],'done','ok'); store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['latest_state'],'passed')
  new=self.replace(); store.key_use_seen(new,''); store.live_checks_tick(); self.assertEqual(store.live_checks_get(self.p)['latest_state'],'passed')
 def test_a_replacement_nobody_used_moves_everything_when_the_grace_ends(self):
  self.point_at_it(); new=self.replace(); store.skill_follow(self.old,'tag','testing')
  self.assertEqual(store.key_hygiene_tick(time.time()+8*86400)['retired'],1)
  self.assertEqual({(s['kind'],s['value']) for s in store.skill_subscriptions(new)['subscriptions']},{('skill',self.skill),('tag','testing')}); self.assertEqual(store.skill_subscriptions(self.old)['subscriptions'],[])
 def test_a_git_rule_follows_and_the_owners_newer_rule_for_the_new_key_wins(self):
  with store.connect() as c:
   for given,want in (([dict(subject='key:OLD',action='refuse')],[dict(subject='key:NEW',action='refuse')]),
     ([dict(subject='key:OLD',action='allow'),dict(subject='key:NEW',action='refuse')],[dict(subject='key:NEW',action='refuse')])):
    old,new=os.urandom(8).hex(),os.urandom(8).hex(); put=lambda rules: json.loads(json.dumps(rules).replace('OLD',old).replace('NEW',new))
    c.execute("INSERT OR REPLACE INTO git_links(project,provider,api,repo,branch,token,settings,created,by) VALUES(?,'github','','o/r','main','',?,?,'')",(self.p,json.dumps(dict(rules=put(given))),time.time()))
    from hubstore.key_moves import _key_moves
    _key_moves(c,old,new); self.assertEqual(json.loads(c.execute('SELECT settings FROM git_links WHERE project=?',(self.p,)).fetchone()[0])['rules'],put(want))
   c.execute('DELETE FROM git_links WHERE project=?',(self.p,))
 def test_rows_broken_by_an_earlier_replacement_are_repaired_once(self):
  self.point_at_it(); mid=self.replace()
  self.older_hub()
  last=store.key_rotate(mid); self.keys.append(last['id']); self.older_hub()
  self.assertIn('board_agents.target',self.named(self.old))
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='key_moves_repaired'")
  store.key_hygiene_tick()
  self.assertEqual([a['target'] for a in store.board_agents()['agents'] if a['target'] in self.keys],[last['id']]); self.assertIn(self.skill,[s['name'] for s in store.skill_sync(last['id'])['skills']])
  self.assertNotIn('mt_schedules.hosts',self.named(self.old)); self.assertTrue([e for e in store.audit_trail_list(op='key_links_repaired',limit=5)['entries'] if e['detail']['old']==self.old])
  store.live_checks_tick(); self.assertIn('check',[t['kind'] for t in store.tasks_claim(last['id'])])   # a save the check could not run for runs now
  store.board_agent_set(target=last['id'],tier='worker',agent='claude'); self.assertEqual(store.key_hygiene_tick()['retired'],0)
 def test_every_column_that_looks_like_a_key_says_what_happens_to_it(self):
  """A new table fails here until hubstore/key_moves.py (or COPIED and MOVED in key_hygiene) says whether its key follows a replaced computer."""
  from hubstore import key_moves as km, key_hygiene as kh
  looks=re.compile(r'(^|_)(key|device|device_id|computers?|hosts?|homes?|targets?|caller|subscriber|receiver|holder|subject|owner|sender|recipients|fetched_by|who|claimed_by|routed_to|rules|settings|'
   r'params|steps|allowed|avoid|value|variants|actors|parent)$')
  known={f'{t}.{c}' for part in (km.KM_SHARED,km.KM_EARLY,km.KM_ROWS,km.KM_LISTS,km.KM_TEXT_EARLY,km.KM_TEXT,kh.COPIED,kh.MOVED) for t,c,*_ in part}|set(km.KM_STAYS)|{'agent_keys.parent','provenance_signers.device'}
  with store.connect() as c: have={f'{t}.{col}' for t,cols in columns(c).items() for col in cols}; mine={x for x in have if looks.search(x.split('.')[1]) and not x.startswith('search_files')}
  self.assertEqual(sorted(mine-known),[],'say in hubstore/key_moves.py what happens to these when a key is replaced')
  self.assertEqual(sorted(known-have),[],'listed in hubstore/key_moves.py but not in the database')

class SkillAgainTests(unittest.TestCase):
 """A skill deleted and published again goes on from its last version, so a computer that holds the old one gets the new one."""
 def test_a_republished_skill_reaches_a_computer_that_still_holds_the_deleted_one(self):
  n='again-'+tag(); body=lambda v: {'SKILL.md':f'---\nname: {n}\ndescription: d\n---\n{v}\n'}
  k=store.tokens_create('Again '+n)['id']; self.addCleanup(store.tokens_revoke,k)
  def tidy():
   with store.connect() as c:
    for t in ('skills','skill_versions','skill_tags','skill_retired'): c.execute(f'DELETE FROM {t} WHERE name=?',(n,))
    c.execute('DELETE FROM skill_subscriptions WHERE subscriber=?',(k,))
  self.addCleanup(tidy)
  store.skill_publish(n,body('old one'),'','web'); store.skill_publish(n,body('old two'),'','web'); store.skill_follow(k,'skill',n)
  self.assertEqual(store.skill_sync(k,have={})['skills'][0]['version'],2)
  store.skill_delete(n); self.assertEqual(store.skill_publish(n,body('new life'),'','web')['version'],3)
  for held in (1,2):   # a computer that was off while the skill was away
   [s]=store.skill_sync(k,have={n:held})['skills']; self.assertEqual((s['version'],s.get('changed')),(3,True)); self.assertIn('new life',s['files']['SKILL.md'])
  self.assertEqual(store.skill_publish(n,body('newer'),'','web')['version'],4); store.skill_delete(n)
  self.assertEqual(store.skill_publish(n,body('third'),'','web')['version'],5)

class GitApprovedPushTests(GitBase):
 """With asking on, a yes sends the approved revision and nothing saved after it, however far the hub is ahead."""
 def approved_then_a_save_during_the_push(self,saves,prune=0):
  self.linked({'push':'offer','push_by':'revision'}); store.readme_refresh_set(self.p,dict(on=False))
  for i in range(saves): self.own_save({'v.txt':str(i)},f's{i}')
  upto=git_rev(self.p); self.tick(now=time.time()+600)
  offer=next(i for i in store.approvals_inbox()['waiting'] if i['project']==self.p); store.approval_approve(offer['id'])
  if prune:
   with store.connect() as c: c.execute('DELETE FROM checkpoints WHERE project=? AND revision=?',(self.p,prune))
  real=self.forge.http; once=[]
  def http(method,url,headers,body,allow_local):
   if '/git/ref/heads/' in url and not once: once.append(1); self.own_save({'unapproved.txt':'not for Git yet','v.txt':'not yet'},'work in progress')
   return real(method,url,headers,body,allow_local)
  from hubstore import git_remote
  with unittest.mock.patch.object(git_remote,'_git_http',http): self.tick()
  self.assertEqual(once,[1]); self.assertEqual(git_rev(self.p),upto+1)
  self.assertEqual((self.forge.files().get('v.txt'),self.forge.files().get('unapproved.txt')),(str(saves-1),None))
  self.assertNotIn('work in progress',self.head_commit()['message']); self.assertIn(f'Hub-Revision: {upto}',self.head_commit()['message'])
  for _ in range(3): self.tick()
  self.assertNotIn('unapproved.txt',self.forge.files()); self.assertEqual(store.git_link_get(self.p)['behind'],1)
  self.tick(now=time.time()+600); offer=next(i for i in store.approvals_inbox()['waiting'] if i['project']==self.p); self.assertEqual(offer['revision'],upto+1)   # and it is asked about next
  store.approval_approve(offer['id']); self.tick(); self.assertEqual(self.forge.files()['unapproved.txt'],'not for Git yet'); self.assertEqual(self.forge.files()['v.txt'],'not yet')
 def test_a_few_revisions_one_commit_each(self): self.approved_then_a_save_during_the_push(3)
 def test_far_ahead_one_commit_for_all(self): self.approved_then_a_save_during_the_push(22)
 def test_a_pruned_revision_on_the_way(self): self.approved_then_a_save_during_the_push(4,prune=3)
 def test_git_moved_too(self):
  """Git's change comes in, the approved revision goes out, and what was saved during the push stays."""
  self.linked({'push':'offer','push_by':'revision'}); store.readme_refresh_set(self.p,dict(on=False)); self.own_save({'v.txt':'approved'}); self.tick(now=time.time()+600)
  store.approval_approve(next(i for i in store.approvals_inbox()['waiting'] if i['project']==self.p)['id']); self.forge.push({'theirs.txt':'from Git'})
  real=self.forge.http; once=[]
  def http(method,url,headers,body,allow_local):
   if '/git/trees/' in url and not once: once.append(1); self.own_save({'unapproved.txt':'x','v.txt':'later'})
   return real(method,url,headers,body,allow_local)
  from hubstore import git_remote
  with unittest.mock.patch.object(git_remote,'_git_http',http): self.tick()
  self.tick(); got=self.forge.files(); self.assertEqual((got['v.txt'],got['theirs.txt'],got.get('unapproved.txt')),('approved','from Git',None))
  hub={k:store.read_file(self.p,k)['text'] for k in ('v.txt','theirs.txt','unapproved.txt')}; self.assertEqual(hub,{'v.txt':'later','theirs.txt':'from Git','unapproved.txt':'x'})

class GitCaseTests(GitBase):
 """Names that differ only in capital letters: Git holds both, the hub cannot (Windows and macOS keep one)."""
 def got(self): g=store.git_link_get(self.p); return g['state'],g['last_error'],g['skipped'],g['skipped_names']
 def hub(self): return set(store.get_project(self.p,history=False)['manifest'])
 def test_a_new_twin_of_a_synced_file_is_named_and_everything_else_goes_on(self):
  self.linked(); self.forge.push({'readme.md':'the twin\n','docs/new.md':'new\n'}); self.tick()
  self.assertEqual(self.got(),('on',None,['readme.md'],['readme.md'])); self.assertEqual(self.hub(),{'README.md','src/app.py','docs/new.md'})
  self.own_save({'hub.txt':'x\n'}); self.forge.push({'README.md':'# App 2\n'}); self.tick(); self.assertEqual(self.forge.files()['hub.txt'],'x\n'); self.assertEqual(store.read_file(self.p,'README.md')['text'],'# App 2\n')
  self.assertEqual(self.forge.files()['readme.md'],'the twin\n')   # never taken out of Git
  self.forge.push({'README.md':None}); self.tick()   # one of them goes in Git: the other comes in
  self.assertEqual(store.read_file(self.p,'readme.md')['text'],'the twin\n'); self.assertEqual(self.got(),('on',None,[],[]))
 def test_the_first_sync_leaves_a_pair_and_a_file_that_is_a_folder_in_git(self):
  self.forge.push({'Makefile':'a\n','makefile':'b\n','Src/x.py':'1\n','src/X.py':'2\n','Tool':'t\n','tool/run.py':'r\n'}); self.linked()
  self.assertEqual(self.hub(),{'README.md','src/app.py'}); left=['Makefile','Src/x.py','Tool','makefile','src/X.py','tool/run.py']; self.assertEqual(self.got(),('on',None,left,left))
  n=len(self.forge.log()); self.tick(); self.tick(); self.assertEqual(len(self.forge.log()),n)
  self.forge.push({'makefile':None,'Tool':None}); self.tick(); self.assertEqual(self.hub(),{'README.md','src/app.py','Makefile','tool/run.py'}); self.assertEqual(self.got()[2],['Src/x.py','src/X.py'])
 def test_the_hub_never_writes_over_a_file_it_left_in_git(self):
  self.forge.push({'Makefile':'a\n','makefile':'b\n'}); self.linked(); self.own_save({'Makefile':'the hub made its own\n'}); self.tick()
  self.assertEqual(self.forge.files()['Makefile'],'a\n'); g=store.git_link_get(self.p); self.assertEqual((g['state'],g['why'],[f['path'] for f in g['conflict_files']]),('paused','conflict',['Makefile']))
 def test_deleting_the_hubs_file_lets_its_twin_in(self):
  self.linked(); self.forge.push({'readme.md':'the twin\n'}); self.tick(); store.checkpoint(self.p,git_rev(self.p),'drop',deleted=['README.md'],auth=self.own); self.tick()
  self.assertNotIn('README.md',self.forge.files()); self.assertEqual(store.read_file(self.p,'readme.md')['text'],'the twin\n'); self.assertEqual(self.got()[2],[])
