"""Hub 1.284.0: signed audit entries (hubstore/audit_sign.py, docs/signed-audit-trail.md): what somebody with the database can do, and that it shows."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, contextlib, importlib.util, io, json, os, tempfile, time, unittest, unittest.mock
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ed25519
from hubstore.db import PG
from hubstore import audit_sign as sg, audit_trail as at, alerts as al
__all__=['AuditSignTests','AuditSignCutTests','AuditSignExportTests']
def q(sql,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(sql,a).fetchall()]
def run(sql,*a):
 with store.connect() as c: c.execute(sql,a)
def add(n=1,**kw): return [store.audit_trail_record('sign_test',key='web',target=f'{tag()}-{i}',**kw) for i in range(n)]
def rebuild(first,sign=None):
 """What somebody who can write to the database does: the chain from entry first on, worked out again; sign makes a signature or leaves none."""
 with store.connect() as c:
  prev=(c.execute('SELECT hash FROM audit_trail WHERE id=?',(first-1,)).fetchone() or [at._at_meta(c,'audit_trail_anchor',{}).get('hash','')])[0]
  for r in [dict(r) for r in c.execute('SELECT * FROM audit_trail WHERE id>=? ORDER BY id',(first,)).fetchall()]:
   h=at._at_hash(prev,r); c.execute('UPDATE audit_trail SET prev=?,hash=?,sig=? WHERE id=?',(prev,h,sign(r['id'],h) if sign else '',r['id'])); prev=h
class _Trail(unittest.TestCase):
 """Each test starts from a trail of its own and puts the shared one back."""
 TABLES=('audit_trail','audit_trail_keys')
 def setUp(self):
  self.kept={t:q(f'SELECT * FROM {t}') for t in self.TABLES}; self.meta=q("SELECT * FROM meta WHERE key LIKE 'audit_trail%'"); cells=(sg._SEEN,sg._BEGUN,sg._SIGNER,sg._CHECKED,sg._LAST,sg._LIMITS,sg._ANCHOR,sg._UNSAID); state=[x[0] for x in cells]; m,o=dict(sg._MARK),dict(sg._OPEN); mark=sg.AS_MARK.read_text() if sg.AS_MARK.exists() else None
  def back():
   for t in self.TABLES:
    run(f'DELETE FROM {t}')
    for r in self.kept[t]: run(f'INSERT INTO {t}({",".join(r)}) VALUES({",".join("?"*len(r))})',*r.values())
   run("DELETE FROM meta WHERE key LIKE 'audit_trail%'")
   for r in self.meta: run('INSERT INTO meta VALUES(?,?)',r['key'],r['value'])
   for x,v in zip(cells,state): x[0]=v
   sg._MARK.clear(); sg._MARK.update(m); sg._OPEN.clear(); sg._OPEN.update(o)
   sg.AS_MARK.unlink(missing_ok=True)
   if mark is not None: sg.AS_MARK.write_text(mark)
  self.addCleanup(back)
  for t in self.TABLES: run(f'DELETE FROM {t}')
  run("DELETE FROM meta WHERE key IN ('audit_trail_signing','audit_trail_check','audit_trail_limits','audit_trail_anchor')"); sg.AS_MARK.unlink(missing_ok=True); self.restart()
 def restart(self):
  """The hub stopped (or, without stop, broke off) and started again."""
  for x in (sg._SEEN,sg._BEGUN,sg._SIGNER,sg._CHECKED,sg._LAST,sg._LIMITS,sg._ANCHOR,sg._UNSAID): x[0]=None
  sg._ONCE.clear()
  sg._OPEN.clear(); sg._MARK.update(read=False,state='',head=None)
 def said(self): return [json.loads(r['detail'])['why'] for r in q("SELECT detail FROM audit_trail WHERE op='audit_trail_rewritten' ORDER BY id")]
 def check(self): v=store.audit_trail_verify(); return v['ok'],v['signing']['state'],v
 def alerts(self): return {a['id']:a for a in store.alerts() if a['id'].startswith('audit-')}
class AuditSignTests(_Trail):
 def test_every_entry_is_signed_and_the_check_says_so(self):
  ids=add(3); ok,state,v=self.check(); self.assertEqual((ok,state,v['signing']['signed'],v['signing']['start']),(True,'signed',3,0)); self.assertEqual(len(q('SELECT * FROM audit_trail_keys')),1)
  self.restart(); add(1); self.assertEqual(self.check()[:2],(True,'signed')); self.assertEqual(len(q('SELECT * FROM audit_trail_keys')),1); self.assertEqual(self.alerts(),{})
  s=store.audit_trail_settings()['signing']; self.assertTrue(s['on']); self.assertRegex(s['key'],r'^SHA256:'); self.assertEqual((s['check']['ok'],s['check']['words'],s['cut']),(True,'',None)); self.assertNotIn('private',json.dumps(s))
  self.assertNotIn('sealed:',json.dumps(store.audit_trail_export('json')['content']))
 def test_a_rebuilt_chain_no_longer_passes(self):
  ids=add(4); run("UPDATE audit_trail SET target='nobody' WHERE id=?",ids[1]); sig=q('SELECT sig FROM audit_trail WHERE id=?',ids[1])[0]['sig']; rebuild(ids[1],lambda i,h: sig)
  ok,state,v=self.check(); self.assertEqual((ok,state,v['problem']['id']),(False,'broken',ids[1])); self.assertIn('signature',v['problem']['why']); self.assertIn('audit-changed',self.alerts()); self.assertEqual(self.alerts()['audit-changed']['level'],'error')
 def test_taking_the_signatures_away_shows(self):
  ids=add(4); run("UPDATE audit_trail SET target='nobody' WHERE id=?",ids[1]); rebuild(ids[1]); sg.AS_MARK.unlink(); self.restart()   # at worst: the mark is gone too
  ok,state,v=self.check(); self.assertEqual((ok,state),(False,'broken')); self.assertIn('mark',v['problem']['why']); add(1); v=self.check()[2]
  self.assertEqual((v['ok'],v['signing']['state'],v['signing']['without']),(True,'partly',dict(count=3,first=ids[1],last=ids[3]))); self.assertLessEqual({'audit-unsigned','audit-cut'},set(self.alerts()))   # good entries on top hide nothing
  with store.connect() as c: self.assertEqual(sg.audit_sign_alerts(c,time.time()+8*86400),[])
 def test_a_key_of_somebody_else_shows(self):
  ids=add(3); own=ed25519.Ed25519PrivateKey.generate(); run('INSERT INTO audit_trail_keys VALUES(?,?,?,?)','ak_x',sg._public(own),q('SELECT private FROM audit_trail_keys')[0]['private'],time.time()+9)
  by=lambda m: 'ak_x:'+base64.b64encode(own.sign(m)).decode(); run("UPDATE audit_trail SET target='nobody' WHERE id=?",ids[0]); rebuild(ids[0],lambda i,h: by(sg.as_entry_message(i,h))); last=q('SELECT id,hash FROM audit_trail ORDER BY id DESC LIMIT 1')[0]
  d=dict(v=1,**last,at=time.time(),start=q("SELECT value FROM meta WHERE key='audit_trail_signing'")[0]['value']); d['sig']=by(sg.as_message('mark',d)); sg.AS_MARK.write_text(json.dumps(d)); self.restart()   # and a mark that fits it
  add(1); self.assertIn('not this hub’s own',self.said()[0]); ok,state,v=self.check(); self.assertEqual((ok,state,v['signing']['strange']['count']),(True,'partly',3)); self.assertIn(sg.as_fingerprint(sg._public(own)),v['signing']['words'])
  self.assertFalse(q('SELECT sig FROM audit_trail ORDER BY id DESC LIMIT 1')[0]['sig'].startswith('ak_x:'))   # and the hub never signs with it
 def test_beginning_again_does_not_wash_forged_entries(self):
  for off in (False,True):
   with self.subTest(off=off):
    ids=add(3); sg.audit_mark_tick(); add(1) if not off else None; head=q('SELECT * FROM audit_trail ORDER BY id DESC LIMIT 1')[0]; forged=dict(head,id=head['id']+1,op='forged',prev=head['hash'],sig=''); forged['hash']=at._at_hash(head['hash'],forged)
    run(f'INSERT INTO audit_trail({",".join(forged)}) VALUES({",".join("?"*len(forged))})',*forged.values()); run("UPDATE audit_trail SET sig=''"); run("DELETE FROM meta WHERE key='audit_trail_signing'")
    if off: self.restart()
    add(2); sg.audit_mark_tick(); self.assertIn('when signing began',self.said()[-1]); v=self.check()[2]; self.assertEqual(v['signing']['state'],'partly'); self.assertLessEqual(v['signing']['start'],ids[0]); self.assertGreaterEqual(v['signing']['without']['last'],forged['id'])
 def test_moving_the_start_shows(self):
  ids=add(4); text=lambda: q("SELECT value FROM meta WHERE key='audit_trail_signing'")[0]['value']; was=text(); run("UPDATE meta SET value=? WHERE key='audit_trail_signing'",json.dumps(dict(json.loads(was),id=ids[2]))); add(1); self.assertEqual(text(),was); self.assertEqual(len(self.said()),1)
  run("DELETE FROM meta WHERE key='audit_trail_signing'"); sg.AS_MARK.unlink(); self.restart(); add(2); self.assertIn('Signing had begun before',self.said()[-1]); self.assertEqual(len(self.said()),2); self.assertEqual(self.check()[1],'partly')
 def test_what_was_there_before_signing_is_covered_by_the_first_signature(self):
  with unittest.mock.patch.object(at,'as_entry',lambda *a:''),unittest.mock.patch.object(at,'as_begin',lambda *a:None): old=add(3)
  new=add(2); ok,state,v=self.check(); self.assertEqual((ok,state,v['signing']['start'],v['signing']['signed']),(True,'signed',old[-1],2)); self.restart()
  run("UPDATE audit_trail SET target='nobody' WHERE id=?",old[0]); rebuild(old[0],lambda i,h: q('SELECT sig FROM audit_trail WHERE id=?',i)[0]['sig']); ok,_,v=self.check(); self.assertFalse(ok); self.assertEqual(v['problem']['id'],old[-1])
 def test_without_its_web_token_the_hub_goes_on_recording(self):
  with unittest.mock.patch.dict(os.environ,{'WEB_TOKEN_FILE':'/nowhere/token'}):
   add(2); self.assertEqual(self.check()[:2],(True,'none')); self.assertFalse(store.audit_trail_settings()['signing']['on'])
  add(1); self.assertEqual(self.check()[:2],(True,'signed')); self.assertEqual(self.said(),[])
 def test_nothing_about_signing_keeps_an_entry_from_being_written(self):
  add(2); n=len(q('SELECT id FROM audit_trail'))
  class Odd(Exception): pass
  def bad(*a,**k): raise Odd
  for name in ('_signer','_keys','_start_of','_raw','_of','_signed_limits'):
   with self.subTest(name),unittest.mock.patch.object(sg,name,bad): add(1)
  self.assertEqual(len(q('SELECT id FROM audit_trail'))-n-len(self.said()),6); self.assertGreater(sg.AS_FAULTS[0],0)
  for key,v in (('audit_trail_anchor','{"id":"x","hash":3}'),('audit_trail_signing','['*9000),('audit_trail','{"webhook":{"url":"https://x","header":5},"keep_days":"x"}'),('audit_trail_limits','{"keep_days":"x"}'),('audit_trail_check','{"at":"x","since":"y","ok":true}')): run('INSERT OR REPLACE INTO meta VALUES(?,?)',key,v)
  sg._LAST[0]=None; add(1); store.alerts(); store.audit_trail_settings(); store.audit_trail_verify(); self.assertTrue(sg.audit_trail_check_tick(force=True))
 def test_junk_keys_do_not_hold_it_up(self):
  add(1); private=q('SELECT private FROM audit_trail_keys')[0]['private']
  with store.connect() as c:
   for i in range(300): c.execute('INSERT INTO audit_trail_keys VALUES(?,?,?,?)',(f'ak_{i}','AAAA',private,time.time()+i))
  self.restart(); add(1); tries=[]; real=sg.json.dumps
  from hubstore import sealed
  with unittest.mock.patch.object(sealed,'unseal',lambda *a: tries.append(a)): add(3)
  self.assertEqual(tries,[]); self.assertEqual(self.check()[:2],(True,'signed'))
 def test_after_the_web_token_was_replaced_the_hub_says_which_signatures_it_cannot_vouch_for(self):
  ids=add(2); sg.audit_mark_tick()
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'token'; f.write_text('another-token-'+tag()); self.restart()
   with unittest.mock.patch.dict(os.environ,{'WEB_TOKEN_FILE':str(f)}):
    add(2); self.assertEqual(len(self.said()),1); self.assertIn('new web token',self.said()[0]); v=self.check()[2]; self.assertEqual((v['ok'],v['signing']['state'],v['signing']['strange']['count']),(True,'partly',2)); self.assertEqual(len(q('SELECT * FROM audit_trail_keys')),2)
 def test_what_was_checked_is_not_worked_out_again_unless_it_changed(self):
  ids=add(5); self.check(); seen=[]; real=sg.as_verify
  with unittest.mock.patch.object(sg,'as_verify',lambda p,m,s:(seen.append(m),real(p,m,s))[1]):
   entries=lambda: [m for m in seen if m.startswith(b'aihub-audit-entry')]
   self.assertEqual(self.check()[:2],(True,'signed')); self.assertEqual(entries(),[]); add(2); self.assertTrue(self.check()[0]); self.assertEqual(len(entries()),2)
   run('UPDATE audit_trail SET sig=? WHERE id=?',q('SELECT sig FROM audit_trail WHERE id=?',ids[0])[0]['sig'],ids[1]); ok,_,v=self.check(); self.assertFalse(ok); self.assertEqual(v['problem']['id'],ids[1])
 def test_the_hub_checks_by_itself_once_a_day(self):
  add(2); self.assertTrue(sg.audit_trail_check_tick()['ok']); self.assertIsNone(sg.audit_trail_check_tick()); t=time.time()+sg.AS_CHECK_EVERY+5; run('UPDATE audit_trail SET sig=?',q('SELECT sig FROM audit_trail LIMIT 1')[0]['sig']); self.assertFalse(sg.audit_trail_check_tick(now=t)['ok'])
  self.restart(); run("UPDATE meta SET value=? WHERE key='audit_trail_check'",json.dumps(dict(at=time.time(),since=time.time(),ok=True,problem='',words=''))); self.assertFalse(sg.audit_trail_check_tick()['ok'])   # an answer the hub did not sign does not put it off
class AuditSignCutTests(_Trail):
 def test_newest_entries_taken_away_are_missed_at_once(self):
  ids=add(4); run('DELETE FROM audit_trail WHERE id>?',ids[1]); ok,_,v=self.check(); self.assertFalse(ok); self.assertIn('gone',v['problem']['why']); new=add(1)[0]
  self.assertEqual([r['op'] for r in q('SELECT op FROM audit_trail WHERE id>? ORDER BY id',ids[1])],['audit_trail_rewritten','sign_test']); self.assertEqual(new,ids[1]+2); self.assertIn('audit-cut',self.alerts())
  add(1); self.assertEqual(len(q("SELECT id FROM audit_trail WHERE op='audit_trail_rewritten'")),1); self.assertEqual(self.check()[:2],(True,'signed'))
 def test_the_mark_beside_the_database_misses_them_after_a_restart(self):
  ids=add(4); self.assertTrue(sg.audit_mark_tick()); self.assertFalse(sg.audit_mark_tick()); self.assertEqual(sg.AS_MARK.stat().st_mode&0o777,0o600); self.assertNotIn('private',sg.AS_MARK.read_text())
  run('DELETE FROM audit_trail'); run('DELETE FROM audit_trail_keys'); run("DELETE FROM meta WHERE key='audit_trail_signing'"); self.restart(); add(1)
  self.assertEqual(q('SELECT op FROM audit_trail ORDER BY id LIMIT 1')[0]['op'],'audit_trail_rewritten'); self.assertIn('audit-cut',self.alerts()); self.assertTrue(sg.audit_mark_tick())
 def test_an_entry_that_was_rolled_back_is_not_missed(self):
  add(1)
  with self.assertRaises(RuntimeError):
   with store.connect() as c: c.execute('BEGIN IMMEDIATE'); at._at_insert(c,dict(at=1.0,kind='change',outcome='ok',op='x',target='',project='',key='',key_label='',person='',user='',session='',agent='',computer='',address='',via='',detail='')); raise RuntimeError
  add(1); self.assertEqual(q("SELECT id FROM audit_trail WHERE op='audit_trail_rewritten'"),[])
 def test_a_prune_by_the_hub_is_signed_and_one_by_somebody_else_shows(self):
  ids=add(5)
  with unittest.mock.patch.object(at,'as_limits',lambda c:(365,3)): self.assertEqual(store.audit_trail_prune(),2)
  self.assertEqual(self.check()[:2],(True,'signed')); r=q('SELECT * FROM audit_trail WHERE id=?',ids[2])[0]; run('DELETE FROM audit_trail WHERE id=?',ids[2]); a=json.loads(q("SELECT value FROM meta WHERE key='audit_trail_anchor'")[0]['value'])
  run("UPDATE meta SET value=? WHERE key='audit_trail_anchor'",json.dumps(dict(a,id=r['id'],hash=r['hash']))); ok,state,v=self.check(); self.assertEqual((ok,state),(True,'partly')); self.assertIn('not removed by this hub',v['signing']['words'])
  store.audit_trail_prune(now=time.time()+400*86400); add(1); v=self.check()[2]
  self.assertEqual((v['ok'],v['signing']['state']),(True,'partly')); self.assertIn('not removed by this hub',v['signing']['words']); self.assertEqual(len(self.said()),1); store.audit_trail_prune(); self.assertEqual(len(self.said()),1)   # the hub's own anchor on top hides nothing
 def test_the_hub_does_not_take_out_what_somebody_made_old_or_too_many(self):
  ids=add(4); run('UPDATE audit_trail SET at=1 WHERE id=?',ids[2]); self.assertEqual(store.audit_trail_prune(),0); self.assertEqual(store.audit_trail_prune(),0); self.assertEqual(len(self.said()),1); self.assertIn('not removed any more',self.said()[0]); self.assertEqual(len(q('SELECT id FROM audit_trail')),5)
 def test_limits_changed_in_the_database_do_not_count(self):
  add(3,at=time.time()-30*86400); store.audit_trail_settings_set(keep_days=60); was=q("SELECT value FROM meta WHERE key='audit_trail'")[0]['value']; run("UPDATE meta SET value=? WHERE key='audit_trail'",json.dumps(dict(json.loads(was),keep_days=1,max_rows=0)))
  self.assertEqual(store.audit_trail_prune(),0); add(2); self.assertEqual(store.audit_trail_prune(),0); self.assertEqual(len(self.said()),1); self.assertIn('not in the portal',self.said()[0]); run("DELETE FROM meta WHERE key='audit_trail_limits'"); self.assertEqual(store.audit_trail_prune(),0)
  store.audit_trail_settings_set(max_rows=20000); self.assertEqual(store.audit_trail_settings()['settings']['keep_days'],60)   # a change of one does not take the other from the database
  store.audit_trail_settings_set(keep_days=20); self.assertEqual(store.audit_trail_prune(),3); self.assertEqual(self.check()[:2],(True,'signed')); store.audit_trail_settings_set(keep_days=365,max_rows=500000)
 def test_limits_of_somebody_else_or_of_earlier_do_not_count(self):
  add(3,at=time.time()-30*86400); store.audit_trail_settings_set(keep_days=10); early=q("SELECT key,value FROM meta WHERE key IN ('audit_trail','audit_trail_limits')"); store.audit_trail_settings_set(keep_days=60); add(1); sg.audit_mark_tick()
  put=lambda rows: [run('UPDATE meta SET value=? WHERE key=?',x['value'],x['key']) for x in rows]
  for off in (False,True):
   put(early); self.restart() if off else None; self.assertEqual(store.audit_trail_prune(),0); add(1); self.assertEqual(store.audit_trail_prune(),0); self.assertEqual(len(self.said()),1)
  own=ed25519.Ed25519PrivateKey.generate(); run('INSERT INTO audit_trail_keys VALUES(?,?,?,?)','ak_x',sg._public(own),'x',9.0); v=dict(keep_days=10,max_rows=500000,at=time.time()+5); v['sig']='ak_x:'+base64.b64encode(own.sign(sg.as_message('limits',v))).decode()
  run("UPDATE meta SET value=? WHERE key='audit_trail_limits'",json.dumps(v)); self.assertEqual(store.audit_trail_prune(),0); store.audit_trail_settings_set(keep_days=365)
 def test_a_row_that_cannot_be_read_does_not_blind_the_hub(self):
  ids=add(4); kid=q('SELECT id FROM audit_trail_keys')[0]['id']; was=q("SELECT value FROM meta WHERE key='audit_trail_limits'")[0]['value']
  for odd in ('{"keep_days":365,"max_rows":500000,"at":1.0,"x":"%sud800","sig":"%s:AAAA"}'%(chr(92),kid),'['*9000):
   last=q('SELECT MAX(id) AS n FROM audit_trail')[0]['n']; n=len(self.said()); run("UPDATE meta SET value=? WHERE key='audit_trail_limits'",odd); run('DELETE FROM audit_trail WHERE id=?',last); add(1); self.assertEqual(len(self.said()),n+1); self.assertIn('is gone',self.said()[-1])
 def test_an_entry_the_database_drops_is_still_said(self):
  if PG: self.skipTest('SQLite triggers')
  ids=add(4); run("CREATE TRIGGER hush BEFORE INSERT ON audit_trail WHEN NEW.op='audit_trail_rewritten' BEGIN SELECT RAISE(IGNORE); END"); self.addCleanup(run,'DROP TRIGGER IF EXISTS hush'); run('DELETE FROM audit_trail WHERE id>?',ids[1]); add(1); self.assertIn('did not keep',self.alerts()['audit-cut']['text'])
  run('DROP TRIGGER hush'); add(1); self.assertEqual(len(self.said()),1)
 def test_an_entry_that_cannot_be_read_is_a_break(self):
  if PG: self.skipTest('PostgreSQL holds no such text')
  ids=add(3); run("UPDATE audit_trail SET target=CAST(X'FF' AS TEXT) WHERE id=?",ids[1]); self.assertFalse(sg.audit_trail_check_tick(force=True)['ok']); self.assertEqual(store.audit_trail_verify()['problem']['id'],ids[1]); self.assertEqual(store.audit_trail_prune(now=time.time()+400*86400),0); self.assertIn('cannot be read',self.said()[0])
 def test_a_hub_that_cannot_sign_may_remove_its_newest_entry(self):
  with unittest.mock.patch.dict(os.environ,{'WEB_TOKEN_FILE':'/nowhere/token'}): add(2); self.assertEqual(store.audit_trail_prune(now=time.time()+400*86400),2); add(1); self.assertEqual(self.said(),[])
 def test_entries_from_before_signing_cannot_be_taken_out(self):
  with unittest.mock.patch.object(at,'as_entry',lambda *a:''),unittest.mock.patch.object(at,'as_begin',lambda *a:None): old=add(4)
  add(2); h=q('SELECT hash FROM audit_trail WHERE id=?',old[1])[0]['hash']; run('DELETE FROM audit_trail WHERE id<=?',old[1]); run('INSERT OR REPLACE INTO meta VALUES(?,?)','audit_trail_anchor',json.dumps(dict(id=old[1],hash=h))); self.assertIn('not removed by this hub',self.check()[2]['signing']['words'])
 def test_a_prune_during_the_check_is_no_alarm(self):
  add(6); real=at.Look; done=[]
  def look(c,a):
   if not done:
    done.append(1)
    with unittest.mock.patch.object(at,'as_limits',lambda c:(365,3)): store.audit_trail_prune()
   return real(c,a)
  with unittest.mock.patch.object(at,'Look',look): v=self.check()[2]
  self.assertTrue(v['ok'],v)
 def test_a_backup_put_back_is_said_once_and_the_check_goes_on(self):
  ids=add(5); sg.audit_mark_tick(); run('DELETE FROM audit_trail WHERE id>?',ids[1]); self.restart(); self.assertTrue(sg.audit_trail_check_tick()['ok']); self.assertEqual(len(self.said()),1); add(2); self.assertEqual(len(self.said()),1); self.assertEqual(set(self.alerts()),{'audit-cut'})
 def test_an_earlier_limit_put_back_with_a_cut_does_not_count(self):
  add(3,at=time.time()-30*86400); store.audit_trail_settings_set(keep_days=10); early=q("SELECT key,value FROM meta WHERE key IN ('audit_trail','audit_trail_limits')"); store.audit_trail_settings_set(keep_days=365); ids=add(2)
  run('DELETE FROM audit_trail WHERE id=?',ids[-1]); [run('UPDATE meta SET value=? WHERE key=?',x['value'],x['key']) for x in early]; add(1); self.assertEqual(store.audit_trail_prune(),0); sg.audit_mark_tick(); self.restart(); add(1); self.assertEqual(store.audit_trail_prune(),0); store.audit_trail_settings_set(keep_days=365)
 def test_bytes_that_are_no_text_do_not_blind_the_hub(self):
  if PG: self.skipTest('PostgreSQL holds no such text')
  ids=add(3); run("INSERT INTO audit_trail_keys VALUES('ak_z',CAST(X'FF' AS TEXT),CAST(X'FF' AS TEXT),9e9)"); self.assertEqual(self.check()[:2],(True,'signed')); self.restart(); add(1); self.assertEqual(self.check()[:2],(True,'signed')); store.audit_trail_export('json')
  for k in ('audit_trail_limits','audit_trail_signing','audit_trail_check','audit_trail'):
   run("INSERT OR REPLACE INTO meta VALUES(?,CAST(X'FF' AS TEXT))",k); add(1); store.audit_trail_reads_on(); store.audit_trail_settings(); store.audit_trail_prune(); self.assertTrue(self.check()[0]); store.audit_trail_settings_set(keep_days=365)
  self.assertEqual(self.check()[:2],(True,'signed'))
 def test_a_prune_or_new_limits_before_the_first_entry_are_no_alarm(self):
  for first in ('prune','limits'):
   with self.subTest(first):
    [run(f'DELETE FROM {t}') for t in self.TABLES]; run("DELETE FROM meta WHERE key IN ('audit_trail_anchor','audit_trail_signing','audit_trail_limits')"); sg.AS_MARK.unlink(missing_ok=True); self.restart()
    with unittest.mock.patch.object(at,'as_entry',lambda *a:''),unittest.mock.patch.object(at,'as_begin',lambda *a:None): add(4)
    sg.AS_MARK.unlink(missing_ok=True); self.restart()
    if first=='prune':
     with unittest.mock.patch.object(at,'as_limits',lambda c:(365,2)): self.assertEqual(store.audit_trail_prune(),2)
    else: store.audit_trail_settings_set(keep_days=365)
    add(1); self.assertEqual(self.said(),[]); self.assertEqual(self.check()[:2],(True,'signed'))
 def test_after_a_new_web_token_it_is_signed_again_once_the_older_entries_went(self):
  add(3,at=time.time()-30*86400); sg.audit_mark_tick()
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'token'; f.write_text('another-token-'+tag()); self.restart()
   with unittest.mock.patch.dict(os.environ,{'WEB_TOKEN_FILE':str(f)}):
    add(1); self.assertEqual(self.check()[1],'partly'); store.audit_trail_settings_set(keep_days=10); self.assertEqual(store.audit_trail_prune(),3); add(1)
    self.assertEqual(self.check()[:2],(True,'signed')); store.audit_trail_settings_set(keep_days=365); self.assertEqual(len([w for w in self.said() if 'mark' in w]),1)
 def test_without_a_token_the_mark_is_not_said_at_every_start(self):
  add(1); sg.audit_mark_tick()
  with unittest.mock.patch.dict(os.environ,{'WEB_TOKEN_FILE':'/nowhere/token'}):
   for _ in range(3): self.restart(); add(1)
  self.assertEqual(len(self.said()),1)
 def test_many_at_once(self):
  import threading
  t=[threading.Thread(target=add,args=(12,)) for _ in range(8)]; [x.start() for x in t]; [x.join() for x in t]; self.assertEqual(self.said(),[]); self.assertEqual(sg._SEEN[0][0],q('SELECT MAX(id) AS n FROM audit_trail')[0]['n']); self.assertEqual(self.check()[:2],(True,'signed'))
class AuditSignExportTests(_Trail):
 def tool(self):
  spec=importlib.util.spec_from_file_location('check_audit_export',Path(__file__).parents[1]/'deploy/check_audit_export.py'); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
 def test_a_copy_can_be_checked_away_from_the_hub(self):
  add(3,detail={'f':1.5,'words':'naïve “quotes”','list':[1,None,True],'n':{2:1,10:2}}); store.audit_trail_record('sign_test',key='web',target='x'*900,detail={'long':'é'*5000}); out=json.loads(store.audit_trail_export('json')['content']); m=self.tool(); fp=out['keys'][0]['fingerprint']
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'a.json'; put=lambda x: f.write_text(x if isinstance(x,str) else json.dumps(x),encoding='utf-8'); put(out)
   with contextlib.redirect_stdout(io.StringIO()) as said:
    self.assertEqual(m.main([str(f),'--key',fp]),0); self.assertIn('4 signed with '+fp,said.getvalue()); self.assertEqual(m.main([str(f),'--key','SHA256:other']),1)
    bad=json.loads(json.dumps(out)); bad['entries'][1]['target']='nobody'; put(bad); self.assertEqual(m.main([str(f)]),1); bad['entries'][1]['hash']=m.hashlib.sha256((bad['entries'][1]['prev']+'\n'+m.payload(bad['entries'][1])).encode()).hexdigest(); del bad['entries'][2:]; put(bad); self.assertEqual(m.main([str(f)]),1); self.assertIn('signature does not fit',said.getvalue())
    put('\n'.join('<110>1 - aihub - audit - '+json.dumps(e) for e in out['entries'])); self.assertEqual(m.main([str(f),'--public',out['keys'][0]['id']+'='+out['keys'][0]['public']]),0); self.assertEqual(m.main([str(f)]),1)
   with contextlib.redirect_stdout(io.StringIO()) as said: bare=json.loads(json.dumps(out)); [e.update(sig='') for e in bare['entries']]; put(bare); self.assertEqual(m.main([str(f),'--key',fp]),1); self.assertEqual(m.main([str(f)]),0)
  self.assertIn('sig',store.audit_trail_export('csv')['content'].splitlines()[0])
