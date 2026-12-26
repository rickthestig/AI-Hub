"""What is wrong, with a fix button (hub 1.248.0; hubstore/hub_health.py, hubweb/health_ops.py, docs/hub-health.md): every alert has words, one check that
breaks never empties the page, a button does what the button elsewhere does under the same rules, and "Fixed" comes only after a new look."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, re, shutil, sqlite3, subprocess, threading, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import alerts as al, demo, faults, hub_health as hh, sealed
from hub_tests.admins_cases import AdminBase
from hub_tests.cloud_agents_cases import _serve
from hubweb import health_ops, maintenance, operations, portal_login, sso_ops
__all__=['HealthWordsTests','HealthCheckTests','HealthFixTests','HealthLeaveTests','HealthLeftTests','HealthRightsTests','HealthPageTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400
OLD='aihub-0.0.1'

def clean():
 hh.hh_forget()
 with store.connect() as c:
  for t in ('hh_quiet','hh_asked','hh_seen','hh_sizes'): c.execute(f'DELETE FROM {t}')
  c.execute("DELETE FROM meta WHERE key='hh_client'")
def sql(q,*a):
 with store.connect() as c: return [tuple(r) for r in c.execute(q,a).fetchall()]
def look(again=True): return store.health_view(again)
def one(id,v=None): return next((p for p in (v or look())['problems'] if p['id']==id),None)

class _Base(unittest.TestCase):
 def setUp(self):
  clean(); self.addCleanup(clean); self.t=tag(); self.now=time.time()
  self.p=store.create_project('Health '+self.t,'x')['id']; self.addCleanup(lambda: store.project_delete(self.p,confirm=self.p))
 def key(self,name='laptop',client=OLD,seen=0,user=None,fp=None,**info):
  k=store.tokens_create(f'{name} {self.t}',*([user] if user else []))['id']; self.addCleanup(store.tokens_revoke,k); fp=fp or (k+self.t)*4
  with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=?,enrolled=?,last_seen=?,info=? WHERE id=?',(fp[:64],self.now,self.now-seen,json.dumps(dict(hostname=f'{name}-{self.t}',client=client,**info)),k))
  return k
 def pc(self,k): return 'pc-'+sql('SELECT fingerprint FROM tokens WHERE id=?',k)[0][0][:12]
 def handed_out(self,days=8):
  from hubweb.clients import client_version
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('hh_client',?)",(json.dumps(dict(client=client_version(),at=self.now-days*DAY)),))
 def row(self,table,**v):
  with store.connect() as c: c.execute(f"INSERT INTO {table}({','.join(v)}) VALUES({','.join('?'*len(v))})",tuple(v.values()))
  col,val=next(iter(v.items()))
  def gone():
   with store.connect() as c: c.execute(f'DELETE FROM {table} WHERE {col}=?',(val,))
  self.addCleanup(gone)
 def webhook(self,**v):
  id='wh_'+self.t+secrets_hex(); self.row('webhooks',**{**dict(id=id,name='Hook '+self.t,host='example.com',tail='',url=store.seal('https://example.com/x','webhook-url:'+id),secret=store.seal('whsec_x','webhook-secret:'+id),
   events='["saves"]',projects='[]',people=0,allow_local=0,created=self.now-9*DAY,cursor=0,enabled=1,last_error='HTTP 500',fails=4),**v}); return id
 def git(self,p=None,**v): self.row('git_links',**{**dict(project=p or self.p,provider='github',api='',repo='o/a',branch='main',token=store.seal('t','git-token:'+(p or self.p)),created=self.now-9*DAY,last_ok=self.now-7200,fails=3,last_error='The repository was not found'),**v})
def secrets_hex():
 import secrets
 return secrets.token_hex(3)

class HealthWordsTests(unittest.TestCase):
 def test_every_alert_in_the_code_has_words(self):
  """A new alert without words fails here: add it to HEALTH_WORDS in hubstore/hub_health.py."""
  ids=set()
  for name in ('alerts','atrest','offsite','backup_full','routines','notify_retry','computer_use','client_rounds','audit_sign','plan_signins'):
   text=(ROOT/'hubstore'/(name+'.py')).read_text('utf-8')
   if name=='alerts': ids|=set(re.findall(r"add\('([a-z:-]+)'",text))
   elif name=='computer_use': ids|=set(re.findall(r"id='(home-[a-z]+:)'",text))   # 1.262.0
   else: ids|=set(re.findall(r"(?:out\.append\(|return \[)\(\(?'([a-z]+(?:-[a-z]+)*:?)'",text))
  from hubstore.notify_retry import NR_FAILING, NR_PAUSED
  from hubstore.routines import ROUTINE_STUCK
  ids|={NR_FAILING,NR_PAUSED,ROUTINE_STUCK,faults.loop_alert_id('')}
  self.assertGreater(len(ids),20); self.assertLessEqual({'disk-low','atrest-locked','offsite-drill:','backup-test','home-silent:'},ids)
  self.assertEqual(ids-set(hh.HEALTH_WORDS),set(),'say in hubstore/hub_health.py HEALTH_WORDS what these mean'); self.assertEqual(set(hh.HEALTH_WORDS)-ids,set())
  calls=len(re.findall(r'\*?add\(',(ROOT/'hubstore'/'alerts.py').read_text('utf-8')))-len(re.findall(r'add\(\*a\)',(ROOT/'hubstore'/'alerts.py').read_text('utf-8')))
  self.assertEqual(calls,11,'alerts() adds another kind: give it words too, then change this number')
 def test_the_words_are_plain_and_lead_somewhere(self):
  for k,w in hh.HEALTH_WORDS.items():
   self.assertTrue(w['title'] and w['means'] and w['check'],k); self.assertTrue(w.get('fix') or w.get('steps') or w.get('open'),k)
   for x in ('title','means','steps'): self.assertNotRegex(w.get(x,''),'[\N{EM DASH}\N{EN DASH}]',k)
   if w.get('fix'): self.assertIn(w['fix'],hh.HH_FIXES)
   if w.get('open'): self.assertIn(w['open'],hh.HH_OPEN)
 def test_an_alert_it_does_not_know_shows_its_own_text(self):
  clean(); self.addCleanup(clean)
  with mock.patch.object(hh,'alerts',lambda: [dict(id='new-thing:7',level='error',text='Something new broke',since=5.0)]): p=one('new-thing:7')
  self.assertEqual((p['title'],p['level'],p['since'],p['fix'],p['open']),('Something new broke','error',5.0,None,None))
 def test_every_button_is_an_operation_there_is(self):
  for k,(op,label,does) in hh.HH_FIXES.items(): self.assertIn(op,operations.ADMIN,k); self.assertTrue(label and does)
  self.assertEqual(hh.health_fix_op('webhook:x'),'webhook_set'); self.assertEqual(hh.health_fix_op('git-link:abc'),'git_link_sync_now'); self.assertEqual(hh.health_fix_op('deploys-held'),''); self.assertEqual(hh.health_fix_op(None),'')
 def test_every_job_of_the_round_can_run_again(self):
  text=(ROOT/'hubweb'/'maintenance.py').read_text('utf-8'); part=text[text.index('def _maintenance_round'):text.index('def _again')]
  self.assertEqual(set(re.findall(r"loop_step\('([^']+)'\)",part)),set(hh.HH_JOBS))

class HealthCheckTests(_Base):
 def test_a_check_that_breaks_is_a_line_of_its_own(self):
  def bad(c,now): raise RuntimeError('odd password=hunter2secret')
  was=len(look()['fine'])
  with mock.patch.object(hh,'HH_CHECKS',[*hh.HH_CHECKS,('odd','Odd things',bad)]): v=look()
  p=one('not-checked:odd',v); self.assertEqual(p['title'],'The hub could not check: Odd things'); self.assertNotIn('hunter2secret',json.dumps(v)); self.assertEqual(len(v['fine']),was); self.assertNotIn('Odd things',[f['name'] for f in v['fine']])
  with mock.patch.object(hh,'alerts',bad): v=look(); self.assertTrue(one('not-checked:alerts',v)); self.assertNotIn('Database backups',[f['name'] for f in v['fine']]); self.assertIn('Webhooks',[f['name'] for f in v['fine']])
 def test_what_the_page_gets_names_no_operation(self):
  self.webhook(paused='It failed'); v=look(); p=one('webhook:'+sql('SELECT id FROM webhooks WHERE name=?','Hook '+self.t)[0][0],v)
  self.assertEqual(set(p['fix']),{'key','label','does'}); self.assertNotIn('ref',p); self.assertNotIn('webhook_set',json.dumps(v))
 def test_an_older_client_counts_a_week_after_this_hub_handed_it_out(self):
  k=self.key(); a=self.key('agent',fp=sql('SELECT fingerprint FROM tokens WHERE id=?',k)[0][0]); self.key('pinned',client_pin='1.0'); self.key('away',seen=40*DAY); id='client-old:'+self.pc(k); mine=lambda: [p for p in look()['problems'] if p['id'].startswith('client-old:') and self.t in p['title']]
  self.assertEqual(mine(),[]); self.handed_out(3); self.assertEqual(mine(),[]); self.handed_out(8); [p]=mine()   # two keys, one computer
  self.assertEqual((p['id'],p['level'],p['fix']['key'],p['computer']['id']),(id,'warn','update',self.pc(k))); self.assertIn(OLD,p['detail'])
  with store.connect() as c: c.execute('UPDATE tokens SET restricted=1 WHERE id IN (?,?)',(k,a))
  [p]=mine(); self.assertIsNone(p['fix']); self.assertIn('aihub.py update',p['steps'])
 def test_checks_and_what_is_wrong_say_the_same(self):
  """1.307.0: hub_status names the computers whose older client What is wrong lists, and none before, or while the line is left; copies off the disk are not fine while they are off."""
  k=self.key(); me=self.pc(k); late=lambda: [x for x in store.hub_status()['clients_late'] if x['id']==me]
  self.handed_out(3); self.assertEqual(late(),[]); self.handed_out(8); self.assertEqual(len(late()),1); self.assertTrue(one('client-old:'+me))
  store.health_leave('client-old:'+me,7); self.assertEqual(late(),[])
  names=lambda: [f['name'] for f in look()['fine']]
  with mock.patch.object(hh,'_offsite_settings',lambda c: dict(enabled=False,targets=[])): self.assertNotIn('Copies off the disk',names())
  with mock.patch.object(hh,'_offsite_settings',lambda c: dict(enabled=True,targets=[])): self.assertIn('Copies off the disk',names())
  for on in (True,False):   # 1.312.6: what is off is fine nowhere
   say=self.assertIn if on else self.assertNotIn
   with mock.patch.object(hh,'_atrest_settings',lambda c: dict(on=on,plain_http='warn' if on else 'allow')), mock.patch.object(hh,'_backup_state',lambda c: dict(enabled=on)), mock.patch.object(hh,'_hh_alerts',lambda c,now: []):
    v=names(); say('Encryption of stored secrets',v); say('Encrypted connections',v); say('Database backups',v)
 def test_the_tick_keeps_when_the_client_was_first_handed_out_and_the_sizes(self):
  from hubweb.clients import client_version
  store.health_tick(self.now-9*DAY); self.assertEqual(json.loads(sql("SELECT value FROM meta WHERE key='hh_client'")[0][0]),dict(client=client_version(),at=self.now-9*DAY)); store.health_tick(self.now)
  self.assertEqual(json.loads(sql("SELECT value FROM meta WHERE key='hh_client'")[0][0])['at'],self.now-9*DAY); self.assertEqual(len(sql('SELECT day FROM hh_sizes')),2); store.health_tick(self.now+61*DAY); self.assertEqual(len(sql('SELECT day FROM hh_sizes')),1)
 def test_a_webhook_that_fails_for_an_hour_or_is_paused(self):
  id=self.webhook(); self.assertIsNone(one('webhook:'+id)); store.health_tick(self.now-3700); p=one('webhook:'+id); self.assertIn('fails',p['title']); self.assertAlmostEqual(p['since'],self.now-3700,delta=1); self.assertIn('HTTP 500',p['detail'])
  with store.connect() as c: c.execute("UPDATE webhooks SET fails=0 WHERE id=?",(id,))
  self.assertIsNone(one('webhook:'+id)); store.health_tick(self.now); self.assertEqual(sql('SELECT id FROM hh_seen WHERE id=?','webhook:'+id),[])   # over: the next failure counts from its own start
  mine=self.webhook(paused='Paused by you',enabled=0); off=self.webhook(paused='It failed 9 times',enabled=0); self.assertIsNone(one('webhook:'+mine)); self.assertIn('paused',one('webhook:'+off)['title'])
 def test_git_links_trackers_and_other_hubs(self):
  self.git(); p=one('git-link:'+self.p); self.assertEqual((p['fix']['key'],p['open']['to'],p['project']['id']),('git',f'#project/{self.p}/settings',self.p)); self.assertAlmostEqual(p['since'],self.now-7200,delta=1)
  with store.connect() as c: c.execute('UPDATE git_links SET last_ok=? WHERE project=?',(self.now-60,self.p))
  self.assertIsNone(one('git-link:'+self.p))
  with store.connect() as c: c.execute("UPDATE git_links SET state='paused',why='conflict' WHERE project=?",(self.p,))
  p=one('git-link:'+self.p); self.assertIn('waits for you',p['title']); self.assertIsNone(p['fix'])
  with store.connect() as c: c.execute("UPDATE git_links SET why='owner' WHERE project=?",(self.p,))
  self.assertIsNone(one('git-link:'+self.p))
  self.row('peer_links',project=self.p,name='Other',url='https://hub.example',remote='r',token=store.seal('t','peer-token:'+self.p),fingerprint='f',created=self.now-9*DAY,last_ok=self.now-7200,fails=9,last_error='No answer'); self.assertEqual(one('peer-link:'+self.p)['fix']['key'],'peer')
  id='tk_'+self.t; self.row('tracker_links',id=id,kind='jira',name='Jira '+self.t,error='The token was refused',state='error',created=1.0,updated=1.0); self.assertIsNone(one('tracker:'+id)); store.health_tick(self.now-3700); self.assertEqual(one('tracker:'+id)['fix']['key'],'tracker')
 def test_a_secret_sealed_by_another_hub_is_said_and_never_shown(self):
  other=self.webhook(secret=sealed.SEAL_PREFIX+'QUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFB',fails=0); p=one('secret-locked:webhook-secret:'+other); self.assertEqual((p['level'],p['fix']),('error',None)); self.assertIn('Enter it again',p['steps']); self.assertNotIn('QUFB',json.dumps(look()))
  self.assertIsNone(one('secret-locked:webhook:'+other))
 def test_a_save_that_failed_and_no_later_one_worked(self):
  k=self.key(); second=self.key('second',fp=sql('SELECT fingerprint FROM tokens WHERE id=?',k)[0][0]); id=f'save-failed:{self.pc(k)}:{self.p}'
  store.agent_status_report(k,'claude','stopped','s1',self.p,'app','x',save_problem='Conflict in a.txt token=abcdef123456'); self.assertIsNone(one(id))
  with store.connect() as c: c.execute('UPDATE agent_save_problems SET at=? WHERE device=?',(self.now-7200,k))
  v=look(); p=one(id,v); self.assertEqual((p['level'],p['project']['id']),('error',self.p)); self.assertGreaterEqual(v['red'],1); self.assertIn('aihub.py push',p['steps']); self.assertNotIn('abcdef123456',json.dumps(v))
  store.checkpoint(self.p,0,'by hand',files={'a.txt':base64.b64encode(b'1').decode()},auth=self.key('third')); self.assertTrue(one(id))   # another computer's save says nothing about this work
  store.checkpoint(self.p,1,'later',files={'b.txt':base64.b64encode(b'1').decode()},auth=second); self.assertIsNone(one(id))   # the same computer, by another of its agents
 def test_keys_that_run_out_this_week(self):
  k=self.key(); 
  with store.connect() as c: c.execute('UPDATE tokens SET expires=? WHERE id=?',(self.now+3*DAY+60,k))
  self.assertIn('in 3 days',one('key-ends:'+k)['title'])
  with store.connect() as c: c.execute('UPDATE tokens SET expires=? WHERE id=?',(self.now+9*DAY,k))
  self.assertIsNone(one('key-ends:'+k)); s=store.key_hygiene_settings()
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('key_hygiene',?)",(json.dumps(dict(max_days=30,since=self.now-25*DAY)),)); c.execute('UPDATE tokens SET expires=NULL,created=? WHERE id=?',(self.now-90*DAY,k))
  def back():
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key='key_hygiene'")
  self.addCleanup(back); self.assertTrue(s); self.assertIn('stops working in',one('key-ends:'+k)['title'])
  with store.connect() as c: c.execute('INSERT INTO key_rotations(old,new,at,grace_until) VALUES(?,?,?,?)',(k,'x'*16,self.now,self.now+DAY))
  self.addCleanup(lambda: sql('SELECT 1') and self.drop('key_rotations','old',k)); self.assertIsNone(one('key-ends:'+k))
 def drop(self,t,col,v):
  with store.connect() as c: c.execute(f'DELETE FROM {t} WHERE {col}=?',(v,))
 def test_work_that_waits_for_a_computer_that_is_off(self):
  k=self.key(seen=3*DAY); self.row('tasks',id='t'+self.t,project=self.p,target=k,kind='sync',name='',status='pending',created=self.now-2*DAY,created_by='web'); p=one('work-waits:'+self.pc(k)); self.assertIn('1 thing to do waits',p['title']); self.assertIn('3 days ago',p['detail'])
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(self.now-60,k))
  self.assertIsNone(one('work-waits:'+self.pc(k)))
 def test_backups_that_are_off_small_or_on_one_disk(self):
  with mock.patch.object(hh,'BACKUP_HOURS',0): v=look(); self.assertTrue(one('backups-off',v)); self.assertFalse(one('backups-one-disk',v))
  kept=[dict(name='b',bytes=40<<20,created=2.0),dict(name='a',bytes=100<<20,created=1.0)]
  with mock.patch.object(hh,'backups_list',lambda: kept): p=one('backup-small'); self.assertEqual(p['fix']['key'],'backup_test'); self.assertIn('40.0 MiB now, 100.0 MiB before',p['detail'])
  if store.PG: return
  self.assertTrue(one('backups-one-disk')); far=lambda c: dict(enabled=True,targets=[dict(id='x',kind='bucket')])
  with mock.patch.object(hh,'_offsite_settings',lambda c: dict(enabled=True,targets=[])), mock.patch.object(hh,'_hh_disk',lambda p: 1 if p==hh.DATA else 2): self.assertFalse(one('backups-one-disk'))
  with mock.patch.object(hh,'_offsite_settings',far), mock.patch.object(hh,'_hh_sealed',lambda c,now: []), mock.patch.object(hh,'alerts',list): self.assertFalse(one('backups-one-disk'))
 def test_a_disk_that_fills_up(self):
  free=shutil.disk_usage(hh.DATA).free; day=lambda n: time.strftime('%Y-%m-%d',time.gmtime(self.now-n*DAY))
  with store.connect() as c: c.executemany('INSERT INTO hh_sizes VALUES(?,?,?,?)',[(day(n),1,1,free*(1+n/10)) for n in range(1,8)])
  p=one('disk-filling'); self.assertEqual(p['level'],'warn'); self.assertRegex(p['title'],'full in (8|9|1[0-2]) days'); self.assertIn('GiB a day',p['detail'])   # 10 days at midnight, 11 or 12 in the evening (UTC): the rows are of whole days
  with store.connect() as c: c.execute('DELETE FROM hh_sizes WHERE day<?',(day(2),))
  self.assertIsNone(one('disk-filling'))   # two days say nothing about a pace
 def test_a_hub_update_that_failed(self):
  was=sql("SELECT value FROM meta WHERE key='updates_state'"); target=dict(key='v9',name='9.9.9')
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('updates_state',?)",(json.dumps(dict(available=target)),))
  def back():
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key='updates_state'"); [c.execute("INSERT INTO meta VALUES('updates_state',?)",r) for r in was]
  self.addCleanup(back); self.row('hub_update_requests',id='u'+self.t,created=self.now+5,target_key='v9',target=json.dumps(target),state='failed',asked_by='Update check',result='The new version did not become healthy',updated=self.now)
  p=one('update-failed'); self.assertEqual((p['level'],p['open']['to']),('warn','#settings/updates')); self.assertIn('healthy',p['detail'])
 def test_a_job_that_failed_twice_is_said_before_it_is_an_alert(self):
  n='Job '+self.t; self.addCleanup(faults._LOOPS.pop,n,None); e=RuntimeError('no'); faults.loop_failed(n,e); self.assertIsNone(one('job-failing:'+n)); faults.loop_failed(n,e); p=one('job-failing:'+n); self.assertEqual((p['level'],p['fix']),('warn',None)); self.assertIn('by itself',p['steps'])
 def test_the_alerts_and_what_is_sent_are_as_before(self):
  """Nothing here changes an alert: the lines sent are the same with the page looked at and its tick run in between."""
  self.key(seen=3*DAY); self.webhook(paused='It failed'); self.git()
  def sent():
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key LIKE 'alert:%'")
   return store.alerts_tick()
  before=(sent(),[{k:v for k,v in a.items() if k!='since'} for a in store.alerts()]); store.health_tick(); look(); after=(sent(),[{k:v for k,v in a.items() if k!='since'} for a in store.alerts()]); self.assertEqual(before,after)
  s=store.hub_status(); self.assertEqual([a['text'] for a in s['alerts']],s['warnings'][:len(s['alerts'])]); self.assertNotIn('Hook '+self.t,json.dumps(s))
 def test_a_project_takes_its_rows_along(self):
  q=store.create_project('Gone '+self.t,'x')['id']; self.git(q); store.health_leave('git-link:'+q,7) if one('git-link:'+q) else self.fail('no line')
  with store.connect() as c: c.execute("INSERT INTO hh_seen VALUES(?,?,?)",('git-link:'+q,1.0,q))
  store.project_delete(q,confirm=q); self.assertEqual((sql('SELECT 1 FROM hh_quiet WHERE project=?',q),sql('SELECT 1 FROM hh_seen WHERE project=?',q)),([],[]))
 def test_quick_on_a_hub_with_300_projects(self):
  t=self.t
  with store.connect() as c:
   c.executemany('INSERT INTO projects(id,name,description,revision,updated) VALUES(?,?,?,0,?)',[(f'h{n}-{t}',f'H{n}','',1.0) for n in range(300)]); c.executemany('INSERT INTO git_links(project,provider,api,repo,branch,token,created,fails,last_error,last_ok) VALUES(?,?,?,?,?,?,?,?,?,?)',
    [(f'h{n}-{t}','github','','o/a','main',store.seal('t',f'git-token:h{n}-{t}'),1.0,2,'x',2.0) for n in range(300)])
  def gone():
   with store.connect() as c: c.execute('DELETE FROM git_links WHERE project LIKE ?',('h%-'+t,)); c.execute('DELETE FROM projects WHERE id LIKE ?',('h%-'+t,))
  self.addCleanup(gone); at=time.time(); v=look(); took=time.time()-at; self.assertEqual(sum(p['id'].startswith('git-link:h') for p in v['problems']),300); self.assertLess(took,10); at=time.time(); look(False); self.assertLess(time.time()-at,5)

class HealthFixTests(_Base):
 def test_back_up_now_and_the_line_goes(self):
  with store.connect() as c: was=[tuple(r) for r in c.execute("SELECT key,value FROM meta WHERE key LIKE 'backup_%'").fetchall()]; c.execute("INSERT OR REPLACE INTO meta VALUES('backup_error','No room')"); c.execute("INSERT OR REPLACE INTO meta VALUES('backup_attempt',?)",(str(self.now),))
  def back():
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key IN ('backup_error','backup_attempt','backup_ok')"); c.executemany('INSERT OR REPLACE INTO meta VALUES(?,?)',was)
   for b in store.backups_list(): (hh.BACKUP_DIR/b['name']).unlink()
  self.addCleanup(back); self.assertEqual(one('backup-failed')['fix']['label'],'Back up now')
  with mock.patch.object(hh,'backup_now',side_effect=ValueError('Backup failed: still no room')): got=store.health_fix('backup-failed')
  self.assertEqual((got['state'],got['text']),('wrong','Still wrong: Backup failed: still no room')); p=one('backup-failed',got['health']); self.assertEqual((p['asked']['wrong'],p['asked']['text']),(True,got['text']))
  got=store.health_fix('backup-failed'); self.assertEqual((got['state'],got['text']),('fixed','Fixed.')); self.assertIsNone(one('backup-failed',got['health'])); self.assertEqual([f['title'] for f in got['health']['fixed']],['The last database backup failed'])
  self.assertEqual(store.health_fix('backup-failed')['state'],'gone')
 def test_one_computer_is_asked_and_only_its_own_word_ends_the_wait(self):
  self.tasks_gone(); self.handed_out(); a=self.key('one'); b=self.key('two'); id='client-old:'+self.pc(a); self.addCleanup(self.tasks_gone)
  got=store.health_fix(id); self.assertEqual(got['state'],'asked'); self.assertIn(f'Asked one-{self.t} to update',got['text']); self.assertEqual([r[0] for r in sql("SELECT target FROM tasks WHERE kind='update' AND status='pending'")],[a]); self.assertEqual(sql("SELECT created_by FROM tasks WHERE kind='update' AND target=?",a),[('web',)])
  again=store.health_fix(id); self.assertEqual((again['state'],again['text']),('asked',got['text'])); self.assertEqual(len(sql("SELECT 1 FROM tasks WHERE kind='update'")),1)
  [t]=store.tasks_claim(a); store.tasks_report(a,t['id'],'skipped','Updates from the hub are switched off here'); p=one(id); self.assertEqual(p['asked']['text'],'Still wrong: Updates from the hub are switched off here'); self.assertTrue(p['asked']['wrong'])
  self.assertEqual(store.health_fix(id)['state'],'asked')   # and may be asked again
  from hubweb.clients import client_version
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps(dict(hostname='one',client=client_version())),a))
  v=look(); self.assertIsNone(one(id,v)); self.assertEqual([f['id'] for f in v['fixed']],[id]); self.assertTrue(one('client-old:'+self.pc(b),v))
 def tasks_gone(self):
  with store.connect() as c: c.execute("DELETE FROM tasks WHERE kind='update'")
 def test_update_request_for_one_computer_keeps_the_same_refusals(self):
  self.addCleanup(self.tasks_gone); a=self.key('one'); pin=self.key('pinned',client_pin='1.0'); off=self.key('gone',seen=40*DAY)
  self.assertEqual(store.update_request(device=self.pc(a)),dict(queued=1,pinned=0)); self.assertEqual(store.update_request(device=pin),dict(queued=0,pinned=1))
  for bad in (off,'pc-000000000000','nothing'):
   with self.assertRaisesRegex(ValueError,'cannot be asked'): store.update_request(device=bad)
 def test_a_webhook_is_fixed_when_something_arrived(self):
  id=self.webhook(paused='It failed',enabled=0); got=store.health_fix('webhook:'+id); self.assertEqual(got['state'],'asked'); self.assertIn('Switched on again',got['text']); v=look(); self.assertIsNone(one('webhook:'+id,v)); self.assertEqual(([a['id'] for a in v['asked']],v['fixed']),(['webhook:'+id],[]))   # not on the list, and not called fixed
  with store.connect() as c: c.execute("UPDATE webhooks SET fails=1,last_error='HTTP 404' WHERE id=?",(id,))
  [a]=look()['asked']; self.assertEqual((a['wrong'],a['text']),(True,'Still wrong: HTTP 404'))
  with store.connect() as c: c.execute("UPDATE webhooks SET fails=1,paused='x' WHERE id=?",(id,))
  store.health_fix('webhook:'+id)
  with store.connect() as c: c.execute('UPDATE webhooks SET last_ok=? WHERE id=?',(time.time()+1,id))
  self.assertEqual([f['id'] for f in look()['fixed']],['webhook:'+id])
 def test_a_git_link_looks_now(self):
  from hubstore import git_link
  self.git(); id='git-link:'+self.p
  with mock.patch.object(git_link,'git_link_sync_now',lambda p: None): got=store.health_fix(id)
  self.assertEqual(got['state'],'wrong'); self.assertIn('not found',got['text'])
  def works(p):
   with store.connect() as c: c.execute("UPDATE git_links SET fails=0,last_error='' WHERE project=?",(p,))
  with mock.patch.object(git_link,'git_link_sync_now',works): self.assertEqual(store.health_fix(id)['state'],'fixed')
 def test_a_test_in_the_background_says_how_it_ended(self):
  kept=[dict(name='b',bytes=40,created=2.0),dict(name='a',bytes=100,created=1.0)]; was=sql("SELECT value FROM meta WHERE key='backup_test'")
  def put(v):
   with store.connect() as c: c.execute("DELETE FROM meta WHERE key='backup_test'"); [c.execute("INSERT INTO meta VALUES('backup_test',?)",(x,)) for x in v]
  self.addCleanup(put,[r[0] for r in was])
  with mock.patch.object(hh,'backups_list',lambda: kept), mock.patch.object(hh,'backup_test',lambda: dict(started=True)):
   self.assertEqual(store.health_fix('backup-small')['state'],'asked'); self.assertFalse(one('backup-small')['asked']['wrong'])
   put([json.dumps(dict(at=time.time()+1,ok=True))]); p=one('backup-small'); self.assertIn('The test passed',p['asked']['text']); self.assertFalse(p['asked']['wrong'])
 def test_a_stopped_job_runs_again_and_a_restart_is_no_repair(self):
  n='Job '+self.t; id='job-failing:'+n; self.addCleanup(faults._LOOPS.pop,n,None); done=threading.Event(); state=dict(bad=True)
  def job():
   if state['bad']: raise RuntimeError('still no')
  run=maintenance._again(n,job); self.addCleanup(hh.HH_JOBS.pop,n,None); hh.HH_JOBS[n]=lambda: (run(),done.set())
  for _ in range(2): faults.loop_failed(n,RuntimeError('no'))
  self.assertEqual(one(id)['fix']['label'],'Run it now'); self.assertEqual(store.health_fix(id)['state'],'asked'); self.assertTrue(done.wait(10)); self.assertEqual(one(id)['asked']['text'],'Still wrong: RuntimeError: still no')
  done.clear(); state['bad']=False; store.health_fix(id); self.assertTrue(done.wait(10)); self.assertEqual([f['id'] for f in look()['fixed']],[id])
  for _ in range(2): faults.loop_failed(n,RuntimeError('no'))
  hh.HH_JOBS[n]=lambda: None; store.health_fix(id); faults._LOOPS.pop(n); v=look(); self.assertEqual(([a['id'] for a in v['asked']],v['fixed']),([id],[]))
 def test_only_a_person_can_do_some_things(self):
  self.git(state='paused',why='conflict')
  with self.assertRaisesRegex(ValueError,'no button'): store.health_fix('git-link:'+self.p)
  for bad in (None,'',5):
   with self.assertRaises(ValueError): store.health_fix(bad)
 def test_two_presses_at_once_run_it_once(self):
  self.git(); from_=[]; go=threading.Event()
  from hubstore import git_link
  def slow(p): from_.append(p); go.wait(10)
  with mock.patch.object(git_link,'git_link_sync_now',slow):
   got=[]; th=threading.Thread(target=lambda: got.append(store.health_fix('git-link:'+self.p))); th.start()
   while not from_: time.sleep(0.01)
   second=store.health_fix('git-link:'+self.p); go.set(); th.join(20)
  self.assertEqual((second['state'],second['text'],len(from_),got[0]['state']),('asked','Being fixed now.',1,'wrong'))

class HealthLeaveTests(_Base):
 def test_left_for_a_while_and_back_when_it_gets_worse(self):
  self.git(); id='git-link:'+self.p; v=store.health_leave(id,7); self.assertIsNone(one(id,v)); [l]=[x for x in v['left'] if x['id']==id]; self.assertAlmostEqual(l['until'],time.time()+7*DAY,delta=60); self.assertNotIn('Git links',[f['name'] for f in v['fine']])   # left is not fine
  real=hh._hh_link
  with mock.patch.object(hh,'_hh_link',lambda *a: (lambda p: p and dict(p,level='error'))(real(*a))): v=look(); self.assertTrue(one(id,v)); self.assertEqual(v['left'],[]); self.assertGreaterEqual(v['red'],1)
  self.assertIsNone(one(id)); self.assertTrue(one(id,store.health_leave(id,0)))
  store.health_leave(id,1)
  with store.connect() as c: c.execute('UPDATE hh_quiet SET until=?',(self.now-1,))
  self.assertTrue(one(id)); store.health_tick(); self.assertEqual(sql('SELECT id FROM hh_quiet'),[])
  for bad in (2,90,True,'7'):
   with self.assertRaises(ValueError): store.health_leave(id,bad)
  with self.assertRaisesRegex(ValueError,'not on the list'): store.health_leave('git-link:none',7)

class HealthLeftTests(_Base):
 """A line that stands for several things, and a fix that a restart cut off."""
 def task(self,status,at=None,on='d'): id=f't{secrets_hex()}{self.t}'; self.row('tasks',id=id,project=self.p,target=on,kind='sync',name='',status=status,created=self.now,created_by='web',finished=at or self.now); return id
 def many(self,id): return sql('SELECT many FROM hh_quiet WHERE id=?',id)
 def test_more_of_it_brings_a_left_line_back(self):
  for id,st in (('tasks-failed','failed'),('deploys-held','held')):
   first=self.task(st); look(); self.assertIsNone(one(id,store.health_leave(id,30))); self.assertIsNone(one(id)); self.task(st,on='e'); v=look(); self.assertTrue(one(id,v),id); self.assertNotIn(id,[l['id'] for l in v['left']]); self.assertEqual(self.many(id),[])
   store.health_leave(id,7); n=self.many(id)[0][0]; self.assertIsNone(one(id))   # left again, with both
   with store.connect() as c: c.execute("UPDATE tasks SET status='done' WHERE id=?",(first,))
   store.health_tick(); self.assertEqual(self.many(id),[(n-1,)]); self.assertIsNone(one(id)); self.task(st); self.assertTrue(one(id),'one settled and one new is not the same as before')
 def test_all_settled_and_then_a_new_one(self):
  id=self.task('failed'); look(); store.health_leave('tasks-failed',30); [(before,)]=self.many('tasks-failed')
  with store.connect() as c: c.execute('DELETE FROM tasks WHERE id=?',(id,))
  store.health_tick(); self.assertEqual(self.many('tasks-failed'),[(before-1,)]); self.task('failed'); store.health_tick(); self.assertEqual(self.many('tasks-failed'),[]); self.assertTrue(one('tasks-failed'))
 def test_work_that_waits_and_every_alert_for_several_things(self):
  k=self.key(seen=3*DAY); id='work-waits:'+self.pc(k); wait=lambda i: self.row('tasks',id=f'w{i}{self.t}',project=self.p,target=k,kind='sync',name='',status='pending',created=self.now-2*DAY,created_by='web')
  wait(1); look(); self.assertIsNone(one(id,store.health_leave(id,7))); store.health_tick(); self.assertIsNone(one(id)); wait(2); self.assertTrue(one(id))
  self.assertEqual(set(hh.HH_COUNTS),{'tasks-failed','deploys-held','deps-issues','impact','detections','transport-plain'})
  with store.connect() as c:
   for id in hh.HH_COUNTS: self.assertIsInstance(hh.HH_COUNTS[id](c),int,id)
  with mock.patch.dict(hh.HH_COUNTS,{'tasks-failed':lambda c: 1/0}): self.task('failed'); look(); store.health_leave('tasks-failed',7); self.assertIsNone(one('tasks-failed'))   # a count that fails is no reason to bring it back
 def asked(self,id,fix,ref,state,at):
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO hh_asked(id,at,by_name,fix,ref,title,what,state) VALUES(?,?,'x',?,?,'t','Being fixed now.',?)",(id,at,fix,ref,state))
 def test_a_fix_the_restart_cut_off_gives_its_button_back(self):
  id='webhook:'+self.webhook(paused='It failed',enabled=0)
  with mock.patch.object(hh,'STARTED',self.now-7200):
   self.asked(id,'webhook',id[8:],'running',self.now-60); self.assertFalse(one(id)['asked']['wrong']); self.asked(id,'webhook',id[8:],'running',self.now-3600); a=one(id)['asked']; self.assertEqual((a['wrong'],a['text']),(True,'Still wrong: The hub stopped before it was done'))
  self.asked(id,'webhook',id[8:],'running',self.now-60)
  with mock.patch.object(hh,'STARTED',self.now-5): self.assertTrue(one(id)['asked']['wrong'],'the hub started since'); self.assertEqual(sql('SELECT state FROM hh_asked WHERE id=?',id),[('wrong',)])
  self.asked('webhook:gone','webhook','gone','running',self.now-3600); self.assertNotIn('webhook:gone',[a['id'] for a in look()['asked']])
 def test_a_test_or_a_copy_the_restart_cut_off(self):
  kept=[dict(name='b',bytes=40,created=2.0),dict(name='a',bytes=100,created=1.0)]; began=[]
  with mock.patch.object(hh,'backups_list',lambda: kept), mock.patch.object(hh,'backup_test',lambda: began.append(1)), mock.patch.object(hh,'_bf_json',lambda *a: {}), mock.patch.object(hh,'STARTED',self.now-7200):
   self.asked('backup-small','backup_test','','asked',self.now-60); self.assertFalse(one('backup-small')['asked']['wrong']); self.assertEqual((store.health_fix('backup-small')['state'],began),('asked',[]))
   with mock.patch.object(hh,'STARTED',self.now-5): self.assertTrue(one('backup-small')['asked']['wrong']); self.asked('backup-small','backup_test','','asked',self.now-60); self.assertEqual((store.health_fix('backup-small')['state'],began),('asked',[1]))
  id='client-old:x'; self.asked(id,'update','x','asked',self.now-60)
  with store.connect() as c, mock.patch.object(hh,'STARTED',self.now-5): self.assertFalse(hh._hh_cut(c.execute('SELECT * FROM hh_asked WHERE id=?',(id,)).fetchone(),self.now))   # a computer that was asked still answers
 def test_rows_of_a_project_an_older_hub_deleted(self):
  with store.connect() as c:
   for p in ('gone-'+self.t,self.p,''):
    id='git-link:'+p; c.execute("INSERT INTO hh_quiet(id,until,level,project) VALUES(?,?,'warn',?)",(id,self.now+DAY,p)); c.execute("INSERT INTO hh_asked(id,at,fix,title,what,state,project) VALUES(?,?,'git','t','w','wrong',?)",(id,self.now,p))
  store.health_tick(); self.assertEqual([sorted(r[0] for r in sql(f'SELECT project FROM {t}')) for t in ('hh_quiet','hh_asked')],[sorted(['',self.p])]*2)

class HealthRightsTests(AdminBase):
 def setUp(self): super().setUp(); clean(); self.addCleanup(clean)
 def failing(self):
  with store.connect() as c: c.execute('INSERT INTO git_links(project,provider,api,repo,branch,token,created,fails,last_error) VALUES(?,?,?,?,?,?,?,?,?)',(self.p,'github','','o/a','main',store.seal('t','git-token:'+self.p),1.0,3,'No'))
  def gone():
   with store.connect() as c: c.execute('DELETE FROM git_links WHERE project=?',(self.p,))
  self.addCleanup(gone); return 'git-link:'+self.p
 def test_who_reads_and_who_presses(self):
  id=self.failing(); toks={r:self.make_admin(r[:3]+'-'+self.t,r)[0] for r in ('auditor','security','people','owner')}; plain=self.session('pla-'+self.t); code=lambda tok,op,**a: self.me(tok,op,**a).status_code
  self.assertEqual([code(toks[r],'hub_health') for r in ('auditor','security','owner','people')]+[code(plain,'hub_health')],[200,200,200,403,400])
  for r in ('auditor','security','people'): self.assertEqual((code(toks[r],'hub_health_fix',id=id),code(toks[r],'hub_health_leave',id=id,days=1)),(403,403),r)
  self.assertEqual((code(plain,'hub_health_fix',id=id),code(plain,'hub_health_leave',id=id)),(400,400)); self.assertEqual(code(plain,'me_health'),200)
  from hubstore import git_link
  with mock.patch.object(git_link,'git_link_sync_now',lambda p: None): r=self.me(toks['owner'],'hub_health_fix',id=id); self.assertEqual((r.status_code,r.json()['state']),(200,'wrong'))
  [e]=[e for e in store.audit_trail_list(op='git_link_sync_now',limit=20)['entries'] if e['project']==self.p]; self.assertEqual((e['outcome'],e['detail']['from']),('ok','What is wrong')); self.assertIn(('git_link_sync_now',self.p),[(a['operation'],a['target']) for a in store.audit_list()])
  self.assertFalse(store.audit_trail_list(op='hub_health_fix',outcome='ok',limit=5)['entries'])
  k=store.tokens_create('Box '+self.t)['id']; self.addCleanup(store.tokens_revoke,k); self.assertNotIn('hub_health',operations.OPS); self.assertNotIn('hub_health',operations.DEVICE); self.assertNotIn('hub_health_fix',store.ROLE_OPS['auditor'])
 def test_a_fresh_sign_in_where_the_other_button_asks_one(self):
  with store.connect() as c: c.execute("INSERT INTO webhooks(id,name,host,tail,url,secret,events,projects,people,allow_local,created,cursor,enabled,paused) VALUES(?,?,?,?,?,?,?,?,0,0,1,0,0,'It failed')",('wh_'+self.t,'H','h','',store.seal('https://h/x','webhook-url:wh_'+self.t),store.seal('whsec_x','webhook-secret:wh_'+self.t),'[]','[]'))
  def gone():
   with store.connect() as c: c.execute('DELETE FROM webhooks WHERE id=?',('wh_'+self.t,))
  self.addCleanup(gone); own,_=self.make_admin('own-'+self.t,'owner'); p=next(p for p in self.me(own,'hub_health').json()['problems'] if p['id']=='webhook:wh_'+self.t); self.assertTrue(p['fix']['fresh']); self.assertIn('webhook_set',portal_login.STEPUP)
  with store.connect() as c: c.execute('UPDATE sso_sessions SET fresh_until=0') if 'fresh_until' in [r[1] for r in c.execute('PRAGMA table_info(sso_sessions)')] else self.fail('sessions changed')
  store_clear=getattr(portal_login,'invalidate_cache',None); store_clear and store_clear(); r=self.me(own,'hub_health_fix',id=p['id']); self.assertEqual((r.status_code,r.json().get('stepup')),(403,True)); self.assertEqual(sql('SELECT paused FROM webhooks WHERE id=?','wh_'+self.t),[('It failed',)])
  git=self.failing()
  from hubstore import git_link
  with mock.patch.object(git_link,'git_link_sync_now',lambda p: None): self.assertEqual(self.me(own,'hub_health_fix',id=git).status_code,200)   # as Sync now, it needs none
 def test_a_person_sees_their_own_computers_only(self):
  tok=self.session('per-'+self.t); u=self.person('per-'+self.t); now=time.time(); ids=[]
  for name,user in (('mine',u),('theirs',None)):
   k=store.tokens_create(f'{name} {self.t}',*([user] if user else []))['id']; ids.append(k); self.addCleanup(store.tokens_revoke,k)
   with store.connect() as c: c.execute('UPDATE tokens SET last_seen=?,expires=?,info=? WHERE id=?',(now,now+2*DAY,json.dumps(dict(hostname=name)),k))
  got=self.me(tok,'me_health').json(); self.assertEqual([p['id'] for p in got['problems']],['key-ends:'+ids[0]]); self.assertNotIn('theirs',json.dumps(got)); self.assertNotIn('fix',got['problems'][0]); self.assertIn('me_health',sso_ops.PERSON_READS)
 def test_a_demo_visitor_reads_and_presses_nothing(self):
  self.assertIn('hub_health',demo.VISITOR_READS); self.assertNotIn('hub_health_fix',demo.VISITOR_OPS); self.assertNotIn('hub_health_leave',demo.VISITOR_OPS)
  with mock.patch.object(demo,'on',lambda: True): self.assertEqual([p['id'] for p in look()['problems'] if p['id'].startswith(('backups-','signin-','setup-'))],[])

class HealthPageTests(_Base):
 def test_the_scripts_are_on_the_pages(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertLess(page.index('static/js/status.js'),page.index('static/js/hub-health.js')); self.assertIn('static/js/me-health.js',(ROOT/'static/me.html').read_text('utf-8'))
  for f in ('hub-health.js','me-health.js'): self.assertNotIn('innerHTML',(ROOT/'static/js'/f).read_text('utf-8'))
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_page_as_a_person_uses_it(self):
  url=_serve(self); self.git(); self.handed_out(); k=self.key(); self.addCleanup(HealthFixTests.tasks_gone,self)
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'hub_health_test.js'),url,json.dumps(dict(project=self.p,computer=self.pc(k),name='laptop-'+self.t))],capture_output=True,text=True,timeout=180); self.assertEqual(p.returncode,0,p.stderr[-3500:]+p.stdout[-500:]); self.assertIn('hub health: ok',p.stdout)
