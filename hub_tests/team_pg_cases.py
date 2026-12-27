"""The hub on PostgreSQL as a team uses it (hub 1.329.0): faults met by running the same calls on both databases. The translator cases always run; the
others run on whichever database the suite has (AIHUB_TEST_POSTGRES, hub_tests/pg_server.py) and must hold on both; the move needs a server."""
from hub_tests.fixtures import *  # noqa: F401,F403
import subprocess, sys, tempfile, time, unittest, urllib.request
from starlette.testclient import TestClient
import server
from pathlib import Path
from hubstore import pgdb, pgsql, pgwire
from hub_tests import pg_server, postgres_cases as pgc

__all__ = ['TeamPgTranslatorTests', 'TeamPgHubTests', 'TeamPgMoveTests', 'TeamPgRestartTests', 'TeamPgStandbyTests']

class TeamPgTranslatorTests(unittest.TestCase):
 def test_a_sum_over_a_condition_counts_as_sqlite_does(self):
  self.assertEqual(pgc.tr("SELECT sum(status='done') AS n FROM t"), ["SELECT sum ( ( status = 'done' ) ::int ) AS n FROM t"])
  self.assertIn('::int', pgc.tr('SELECT total(a IS NOT NULL AND b IN (1,2)) FROM t')[0])
  self.assertEqual(pgc.tr('SELECT sum(CASE WHEN a=1 THEN 2 ELSE 0 END),max(a) FROM t'), ['SELECT sum ( CASE WHEN a = 1 THEN 2 ELSE 0 END ) , max ( a ) FROM t'])
  self.assertNotIn('::int', pgc.tr('SELECT sum((SELECT n FROM u WHERE u.id=t.id)) FROM t')[0])
 def test_a_column_named_full(self):
  self.assertEqual(pgc.tr('UPDATE r SET full=MAX(full,?) WHERE id=?'), ['UPDATE r SET "full" = greatest ( "full" , $1 ) WHERE id = $2'])
  self.assertIn('FULL OUTER JOIN', pgc.tr('SELECT a FROM t FULL OUTER JOIN u ON t.a=u.a')[0])
 def test_a_number_in_parentheses_as_a_condition(self):
  self.assertIn('AND ( FALSE )', pgc.tr('SELECT a FROM t WHERE b=1 AND (0)')[0])
  self.assertIn('> 0 OR b = 2 )', pgc.tr('SELECT a FROM t WHERE (instr(a,?) OR b=2)')[0])
  self.assertIn('( 3 ) = b', pgc.tr('SELECT a FROM t WHERE (3)=b')[0])   # an ordinary number stays one

class TeamPgHubTests(unittest.TestCase):
 def test_a_nul_in_a_text_is_kept_or_replaced_and_the_audit_trail_still_checks(self):
  p=store.create_project('Nul words')['id']
  store.memory_save(p,'terminal output','before\0after'); m=[x for x in store.memory_search(p,'before') if x['name']=='terminal output']
  self.assertIn(m[0]['body'],('before\0after','before'+chr(0xfffd)+'after')); self.assertEqual(store.search_files('no\0such',p),[])
  store.audit_trail_record('memory_save',target='odd\0name',project=p); self.assertTrue(store.audit_trail_verify()['ok'])
 def test_a_value_no_database_takes_is_refused_in_words(self):
  c=TestClient(server.app); p=store.create_project('Odd values')['id']
  for args in (dict(project_id=p,revision=2**70),dict(project_id={'a':1})):
   r=c.post('/api/rpc',json=dict(op='get_project',args=args),headers={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}); self.assertEqual(r.status_code,400,r.text); self.assertIn('A value in this call',r.json()['error'])

class TeamPgMoveTests(unittest.TestCase):
 def test_a_hub_with_a_nul_in_a_text_moves(self):
  url=pgc._server(self)
  with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as data:
   r=pgc._py("import store; p=store.create_project('Moves')['id']; store.memory_save(p,'log','a'+chr(0)+'b')",pgc._env(src)); self.assertEqual(r.returncode,0,r.stderr[-2000:])
   r=subprocess.run([sys.executable,'-m','hubstore.pg_move','--from',str(Path(src)/'hub.sqlite3')],cwd=ROOT,env=pgc._env(data,url),capture_output=True,text=True,timeout=300)
   self.assertEqual(r.returncode,0,r.stdout[-1000:]+r.stderr[-1000:]); self.assertIn('every count matches',r.stdout)

class TeamPgRestartTests(unittest.TestCase):
 def test_connections_the_server_cut_while_idle_cost_no_call(self):
  """The database restarted between two calls: every connection the pool kept is over, and nobody is told so by an error."""
  url=pgc._server(self)
  code=('''import threading, store
from hubstore import pgdb, pgwire, settings
p=pgdb.pool(); held=[p.take() for _ in range(4)]; [p.give(w) for w in held]
a=pgwire.Conn(settings.DB_URL); a.simple("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()"); a.close()
import time; time.sleep(0.5)
print(store.create_project('After the restart')['id'], len(store.list_projects()))
with store.connect() as c: c.execute('CREATE TABLE IF NOT EXISTS after_it(id INTEGER)')''')
  with tempfile.TemporaryDirectory() as d:
   r=pgc._py(code,pgc._env(d,url)); self.assertEqual(r.returncode,0,r.stderr[-2000:]); self.assertEqual(r.stdout.split()[-1],'1')

class TeamPgStandbyTests(unittest.TestCase):
 def test_a_hub_told_to_stop_gives_the_lease_up(self):
  """The real server: uvicorn ends the process with the signal it was sent, so nothing kept for atexit runs."""
  url=pgc._server(self); port=pg_server._free_port()
  with tempfile.TemporaryDirectory() as d:
   env=pgc._env(d,url,AI_FAILOVER='1',AI_NODE_NAME='hub-a',AI_FAILOVER_LEASE='60',PUBLIC_ORIGIN=f'http://localhost:{port}',PYTHONPATH=os.pathsep.join([str(ROOT),os.environ.get('PYTHONPATH','')])); (Path(d)/'web-token').write_text('t'*40)
   p=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--port',str(port),'--log-level','warning'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); self.addCleanup(lambda: (p.kill(),p.wait(10)))
   for _ in range(240):
    try: urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz',timeout=2).close(); break
    except OSError: time.sleep(0.25)
   else: self.fail('the hub did not start')
   ask=lambda q: self.wire(url,q)
   self.assertEqual(ask('SELECT lease_until > clock_timestamp(), epoch FROM pghub_leader'),[(1,1)])
   p.terminate(); p.wait(60); self.assertEqual(ask('SELECT lease_until > clock_timestamp(), epoch FROM pghub_leader'),[(0,1)])
 def wire(self,url,q):
  w=pgwire.Conn(url)
  try: return [tuple(int(v) for v in r) for r in w.simple(q)[0].rows]
  finally: w.close()
 def test_ending_a_stuck_write_leaves_another_hubs_database_alone(self):
  mine,other=pgc._server(self),pgc._server(self); hold=[]
  for url in (mine,other):
   w=pgwire.Conn(url); self.addCleanup(w.close); w.simple('BEGIN'); w.simple(f'SELECT pg_advisory_xact_lock({pgdb.WRITE_LOCK})'); hold.append(w)
  with tempfile.TemporaryDirectory() as d:
   r=pgc._py("from hubstore import ha; print(ha._end_stuck_writers(ha._wire()))",pgc._env(d,mine,AI_FAILOVER='1')); self.assertEqual(r.stdout.split(),['True'],r.stderr[-1500:])
  with self.assertRaises(Exception): hold[0].simple('SELECT 1')
  self.assertEqual(hold[1].simple('SELECT 1')[0].rows[0][0],1)
