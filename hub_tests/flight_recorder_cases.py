"""Agent flight recorder (hub 1.127.0, hubstore/flight_recorder.py, static/js/flight-recorder.js, static/js/me-flight.js, docs/flight-recorder.md):
an encrypted, tamper-evident record of what each agent did, read in the background from the audit trail, the board and Agents now; a timeline
by agent, project, task or session; a chain check; legal holds stop pruning; evidence exports; a detection case's window. Portal only: owners,
security admins and auditors read and export, owners change its settings, a person sees their own agents' entries on their own page."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, csv, hashlib, io, json, re, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import flight_recorder as fr
from hubstore import detections as dt
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['FlightRecordTests','FlightChainTests','FlightServerTests','FlightRoleTests']
ROOT=Path(__file__).resolve().parents[1]

def clean():
 with store.connect() as c:
  for t in ('flight_records','flight_seen','flight_sessions'): c.execute(f'DELETE FROM {t}')
  c.execute('DELETE FROM meta WHERE key IN (?,?,?)',(fr.FR_META,fr.FR_CURSOR,fr.FR_ANCHOR))
 fr._FR_LAST[0]=time.time()   # no prune inside a test unless it asks
def tick(): return store.flight_recorder_tick(now=time.time()+fr.FR_SETTLE+1)
def start():
 """The first look notes Agents now and reads the trail back as far as the kept days; tests start from an empty record after it."""
 clean(); store.flight_recorder_tick(now=time.time())
 with store.connect() as c:
  cur=fr._fr_meta(c,fr.FR_CURSOR,{})
  cur['audit']=c.execute('SELECT COALESCE(MAX(id),0) FROM audit_trail').fetchone()[0]
  cur['board']=c.execute('SELECT COALESCE(MAX(id),0) FROM board_events').fetchone()[0]
  fr._fr_meta_set(c,fr.FR_CURSOR,cur)
  c.execute('DELETE FROM flight_records'); c.execute('DELETE FROM meta WHERE key=?',(fr.FR_ANCHOR,))
def rec(op,outcome='ok',key='dk_fr',**k): return store.audit_trail_record(op,outcome=outcome,key=key,key_label=k.pop('key_label','Agent key'),**k)
def entries(**f): return store.flight_list(**f)['entries']

class Base(unittest.TestCase):
 def setUp(self):
  single(); start(); self.addCleanup(clean)
  self.t=str(int(time.time()*1000))[-7:]

class FlightRecordTests(Base):
 def test_agent_calls_are_recorded_encrypted_and_the_portal_and_checkins_are_not(self):
  rec('memory_save',target='note-'+self.t,agent='codex',computer='box',session='s-'+self.t,detail={'name':'note-'+self.t})
  rec('memory_save',key='web',key_label='Portal',target='owner-note')
  rec('key_check','refused',key='',key_label='Unknown key')
  self.assertEqual(tick(),1)
  [e]=entries(); self.assertEqual((e['op'],e['agent'],e['computer'],e['session'],e['kind']),('memory_save','codex','box','s-'+self.t,'change'))
  self.assertTrue(e['opens']); self.assertEqual(e['detail']['name'],'note-'+self.t); self.assertIn(e['encrypted'],('seal key','data key'))
  with store.connect() as c: body=c.execute('SELECT body FROM flight_records').fetchone()[0]
  self.assertTrue(body.startswith(('sealed:v1:','enc:v1:'))); self.assertNotIn('note-'+self.t,body)
 def test_portal_changes_that_steer_agents_are_recorded(self):
  rec('board_steer',key='web',key_label='Portal',target='bt_x'+self.t)
  rec('agents_stop',key='web',key_label='Portal')
  rec('project_rename',key='web',key_label='Portal')
  self.assertEqual(tick(),2)
  ops=sorted(e['op'] for e in entries()); self.assertEqual(ops,['agents_stop','board_steer'])
  self.assertEqual([e['task'] for e in entries() if e['op']=='board_steer'],['bt_x'+self.t])
 def test_refused_and_reads(self):
  rec('patch_files','refused',detail={'why':'Locked: x','reason':'locked'})
  rec('read_file',kind='read'); tick()
  self.assertEqual([e['kind'] for e in entries()],['refused'])
  store.flight_settings_set(reads=True); rec('read_file',kind='read'); tick()
  self.assertEqual(entries()[0]['kind'],'read')
  self.assertEqual([e['op'] for e in entries(kind='refused')],['patch_files'])
 def test_saves_carry_model_computer_and_summary(self):
  p=store.create_project('FR save '+self.t)['id']
  out=store.checkpoint(p,0,'Wrote the fr thing '+self.t,'','','fable-9','fr-box',{'a.txt':base64.b64encode(b'hi').decode()})
  rec('checkpoint',project=p,agent='claude',detail={'revision':out['revision']})
  tick()
  [e]=entries(project=p); self.assertEqual((e['model'],e['computer']),('fable-9','fr-box'))
  self.assertIn('Wrote the fr thing',e['detail']['summary']); self.assertEqual(e['detail']['device'],'fr-box')
 def test_board_events_status_changes_results_and_tasks_by_session(self):
  b=store.board_add('',  'FR task '+self.t,kind='task')
  tid=b['id'] if isinstance(b,dict) and 'id' in b else b['tasks'][0]['id']
  tick()
  board=[e for e in entries(task=tid) if e['source']=='board']; self.assertTrue(board); self.assertEqual(board[0]['kind'],'board')
  key=store.tokens_create('FR box '+self.t)['id']
  rec('handoff_reply',key=key,target=tid,session='sess-'+self.t)
  rec('memory_save',key=key,session='sess-'+self.t,target='later')
  store.agent_status_report(key,'claude','working',session='sess-'+self.t,task='Doing '+self.t)
  tick()
  mine=entries(session='sess-'+self.t)
  self.assertEqual({e['task'] for e in mine},{tid})
  [st]=[e for e in mine if e['kind']=='status']; self.assertEqual(st['detail']['state'],'working'); self.assertIn('Doing',st['detail']['task'])
  store.agent_status_report(key,'claude','working',session='sess-'+self.t,task='Doing '+self.t); tick()
  self.assertEqual(len([e for e in entries(session='sess-'+self.t) if e['kind']=='status']),1)   # no change, no new entry
  store.agent_status_report(key,'claude','stopped',session='sess-'+self.t,result='Finished '+self.t); tick()
  kinds=[e['kind'] for e in entries(session='sess-'+self.t)]
  self.assertEqual(kinds.count('status'),2); self.assertIn('result',kinds)
  self.assertIn('Finished',[e for e in entries(session='sess-'+self.t) if e['kind']=='result'][0]['detail']['result'])
 def test_off_records_nothing_and_turning_it_on_raises_nothing_old(self):
  store.flight_settings_set(on=False); rec('memory_save'); tick(); self.assertEqual(entries(),[])
  store.flight_settings_set(on=True); tick(); self.assertEqual(entries(),[])
  rec('memory_save'); tick(); self.assertEqual(len(entries()),1)
 def test_the_first_look_reads_back_the_kept_days(self):
  rec('memory_save',target='back-'+self.t)
  clean()
  for _ in range(20): tick()   # one look reads fr.FR_BUDGET entries, oldest first, and the tests before this one may have left more (1.278.0)
  self.assertIn('back-'+self.t,[e['detail'].get('target') for e in entries(limit=500)])
 def test_settings_validate(self):
  for bad in (dict(keep_days=1),dict(keep_days=99999),dict(on='yes'),dict(reads=1)):
   with self.assertRaises(ValueError): store.flight_settings_set(**bad)
  s=store.flight_settings_set(keep_days=90); self.assertEqual(s['keep_days'],90)
  with self.assertRaises(ValueError): store.flight_list(kind='nope')
  with self.assertRaises(ValueError): store.flight_list(limit=0)

class FlightChainTests(Base):
 def test_chain_holds_and_a_changed_or_removed_entry_shows(self):
  for i in range(5): rec('memory_save',target=f'n{i}')
  tick(); v=store.flight_verify(); self.assertTrue(v['ok']); self.assertEqual(v['checked'],5); self.assertEqual(v['unopened'],0)
  with store.connect() as c:
   ids=[r[0] for r in c.execute('SELECT id FROM flight_records ORDER BY id')]
   c.execute("UPDATE flight_records SET agent='someone-else' WHERE id=?",(ids[2],))
  v=store.flight_verify(); self.assertFalse(v['ok']); self.assertEqual(v['problem']['id'],ids[2])
  with store.connect() as c: c.execute("UPDATE flight_records SET agent='' WHERE id=?",(ids[2],))
  self.assertTrue(store.flight_verify()['ok'])
  with store.connect() as c: c.execute('DELETE FROM flight_records WHERE id=?',(ids[3],))
  v=store.flight_verify(); self.assertFalse(v['ok']); self.assertIn('missing',v['problem']['why'])
 def test_a_swapped_body_does_not_open(self):
  rec('memory_save',target='one'); rec('memory_save',target='two'); tick()
  with store.connect() as c:
   a,b=c.execute('SELECT id,body FROM flight_records ORDER BY id').fetchall()
   c.execute('UPDATE flight_records SET body=? WHERE id=?',(b['body'],a['id']))
  v=store.flight_verify(); self.assertTrue(v['ok']); self.assertEqual(v['unopened'],1)
  self.assertFalse([e for e in entries() if e['id']==a['id']][0]['opens'])
 def test_encryption_at_rest_on_uses_the_data_key_and_both_stay_readable(self):
  with unittest.mock.patch('hubstore.atrest.atrest_on',lambda c=None: False):
   rec('memory_save',target='before'); tick()
  with unittest.mock.patch('hubstore.atrest.atrest_on',lambda c=None: True):
   rec('memory_save',target='after'); tick()
  with store.connect() as c: bodies=[r[0] for r in c.execute('SELECT body FROM flight_records ORDER BY id')]
  self.assertTrue(bodies[0].startswith('sealed:v1:')); self.assertTrue(bodies[1].startswith('enc:v1:'))
  self.assertEqual(sorted(e['detail']['target'] for e in entries()),['after','before'])
  self.assertTrue(store.flight_verify()['ok'])
 def test_no_key_still_records_plain_and_says_so(self):
  with unittest.mock.patch('hubstore.sealed.seal',side_effect=OSError('no token')),unittest.mock.patch('hubstore.atrest.atrest_on',lambda c=None: False):
   rec('memory_save',target='plain'); tick()
  [e]=entries(); self.assertEqual(e['encrypted'],'plain'); self.assertTrue(e['opens'])
 def test_prune_keeps_the_kept_days_and_stops_at_a_legal_hold(self):
  p=store.create_project('FR hold '+self.t)['id']
  rec('memory_save',target='old'); rec('memory_save',project=p,target='held'); rec('memory_save',target='old2'); rec('memory_save',target='new')
  tick(); later=time.time()+400*86400
  with store.connect() as c: ids=[r[0] for r in c.execute('SELECT id FROM flight_records ORDER BY id')]
  self.assertEqual(store.flight_prune(now=time.time()),0)   # nothing is older than the kept days yet
  hold=store.legal_hold_place('project',p,'Matter '+self.t); ended=[]
  self.addCleanup(lambda: ended or store.legal_hold_end(hold['id'],'Test over'))
  self.assertEqual(store.flight_prune(now=later),1)   # only the entry before the held one
  left=[e['detail']['target'] for e in entries()]; self.assertEqual(sorted(left),['held','new','old2'])
  self.assertTrue([e for e in entries() if e['detail']['target']=='held'][0]['held'])
  v=store.flight_verify(); self.assertTrue(v['ok'],v); self.assertEqual(v['anchor']['id'],ids[0])
  store.legal_hold_end(hold['id'],'Done'); ended.append(1); self.assertEqual(store.flight_prune(now=later),3)
  v=store.flight_verify(); self.assertTrue(v['ok'],v); self.assertEqual(v['checked'],0); self.assertEqual(v['anchor']['id'],ids[3])
  rec('memory_save',target='after'); tick(); v=store.flight_verify(); self.assertTrue(v['ok'],v); self.assertEqual(v['checked'],1)
 def test_export_json_and_csv_with_hashes_and_the_file_hash(self):
  rec('memory_save',agent='codex',target='x1'); rec('memory_save',agent='claude',target='x2'); tick()
  out=store.flight_export(fmt='json',agent='codex')
  data=json.loads(out['text']); self.assertEqual(data['count'],1); self.assertEqual(data['entries'][0]['detail']['target'],'x1')
  self.assertTrue(data['chain']['ok']); self.assertEqual(out['sha256'],hashlib.sha256(out['text'].encode()).hexdigest())
  rows=list(csv.reader(io.StringIO(store.flight_export(fmt='csv')['text'])))
  self.assertEqual(rows[0][0],'id'); self.assertEqual(len(rows),3); self.assertIn('hash',rows[0])
  with self.assertRaises(ValueError): store.flight_export(fmt='xml')
  e=data['entries'][0]
  with store.connect() as c: r=c.execute('SELECT * FROM flight_records WHERE id=?',(e['id'],)).fetchone()
  self.assertEqual(fr._fr_hash(e['prev'],r),e['hash'])
 def test_a_detection_case_opens_its_window_of_the_record(self):
  rec('memory_save',key='dk_case'+self.t,target='around'); rec('memory_save',key='dk_other',target='elsewhere'); tick()
  now=time.time(); cid='dc_fr'+self.t
  with store.connect() as c:
   c.execute("""INSERT INTO detection_cases(id,rule,name,severity,state,subject,key,first_at,last_at,created,updated)
    VALUES(?,'mass_delete','Mass deletes','high','open',?,?,?,?,?,?)""",(cid,'dk_case'+self.t,'dk_case'+self.t,now-60,now,now,now))
  def gone():
   with store.connect() as c: c.execute('DELETE FROM detection_cases WHERE id=?',(cid,))
  self.addCleanup(gone)
  g=store.flight_case(cid); self.assertEqual([e['detail']['target'] for e in g['entries']],['around'])
  out=json.loads(store.flight_export(case=cid)['text']); self.assertEqual(out['filters']['case'],cid); self.assertEqual(out['count'],1)
  with self.assertRaises(KeyError): store.flight_case('dc_none')
 def test_project_export_and_compliance_include_the_recorder(self):
  p=store.create_project('FR export '+self.t)['id']
  rec('memory_save',project=p,target='in-export'); tick()
  data=json.loads(store.project_export(p)['content'])
  self.assertEqual([e['detail']['target'] for e in data['flight_recorder']],['in-export'])
  by={e['id']:e for e in store.compliance_report(verify_audit=False)['controls']}
  self.assertEqual(by['flight-recorder']['status'],'on'); self.assertIn('AU-10',by['flight-recorder']['nist'])
  store.flight_settings_set(on=False); by={e['id']:e for e in store.compliance_report(verify_audit=False)['controls']}
  self.assertEqual(by['flight-recorder']['status'],'off')
  with store.connect() as c: c.execute('DELETE FROM compliance_reports')

class FlightServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self): single(); start(); self.addCleanup(clean)
 def rpc(self,op,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=self.web)
 def test_portal_only_ops_and_exports_are_audited(self):
  from hubweb import operations
  for op in ('flight_settings','flight_settings_set','flight_list','flight_verify','flight_export','flight_case'):
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE)
  rec('memory_save',target='srv'); tick()
  r=self.rpc('flight_list'); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['entries'][0]['detail']['target'],'srv')
  self.assertEqual(self.rpc('flight_settings_set',keep_days=5).status_code,400)
  self.assertEqual(self.rpc('flight_export',fmt='json').status_code,200)
  self.assertTrue(store.audit_trail_list(op='flight_export',limit=5)['entries'])
  tick(); self.assertFalse([e for e in entries() if e['op'].startswith('flight_')])   # the recorder never records reading itself
 def test_the_portal_has_the_panel_and_its_scripts(self):
  html=(ROOT/'static'/'index.html').read_text(encoding='utf-8')
  self.assertLess(html.index('static/js/flight-recorder.js'),html.index('static/js/settings-page.js'))
  self.assertLess(html.index('static/js/detections.js'),html.index('static/js/flight-recorder.js'))
  js=(ROOT/'static'/'js'/'flight-recorder.js').read_text(encoding='utf-8')
  for kind,name in re.findall(r'^(?:async\s+)?(const|let|var|class|function)\s+([A-Za-z_$][\w$]*)',js,re.M): self.assertTrue(name.startswith(('flightRecorder','FLIGHT_RECORDER')),name)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  for name in ('flightRecorderBuild','flightRecorderLoad',"'settings-flight'"): self.assertIn(name,page)
  self.assertIn('flightRecorderForCase',(ROOT/'static'/'js'/'detections.js').read_text(encoding='utf-8'))
  me=(ROOT/'static'/'me.html').read_text(encoding='utf-8'); self.assertIn('static/js/me-flight.js',me); self.assertIn('me-fr-panel',me)

class FlightRoleTests(AdminBase):
 def setUp(self):
  super().setUp(); start(); self.addCleanup(clean)
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_admins_read_owners_set_people_see_only_their_own(self):
  sec,_=self.make_admin('frs-'+self.t,'security'); aud,_=self.make_admin('fra-'+self.t,'auditor')
  own,_=self.make_admin('fro-'+self.t,'owner'); ppl,_=self.make_admin('frp-'+self.t,'people')
  plain=self.session('frn-'+self.t); user=self.person('frn-'+self.t)
  mine=store.tokens_create('FR mine '+self.t,user)['id']
  rec('memory_save',key=mine,target='mine-'+self.t); rec('memory_save',key='dk_someone',target='theirs-'+self.t); tick()
  got=self.ok(self.me(own,'flight_list'))['entries']; self.assertEqual(sorted(e['detail'].get('target') for e in got),['mine-'+self.t,'theirs-'+self.t],got)
  for t in (sec,aud,own):
   self.assertEqual(len(self.ok(self.me(t,'flight_list'))['entries']),2)
   self.ok(self.me(t,'flight_verify')); self.ok(self.me(t,'flight_export',fmt='csv'))
  for t in (sec,aud): self.assertEqual(self.me(t,'flight_settings_set',keep_days=60).status_code,403)
  self.ok(self.me(own,'flight_settings_set',keep_days=60))
  for t in (ppl,plain): self.assertNotEqual(self.me(t,'flight_list').status_code,200)
  got=self.ok(self.me(plain,'me_flight'))['entries']
  self.assertEqual([e['detail']['target'] for e in got],['mine-'+self.t]); self.assertNotIn('key',got[0])
