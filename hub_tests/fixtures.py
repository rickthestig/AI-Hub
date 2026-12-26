"""Shared test setup. Import this before anything imports store: it points AI_DATA, the client config and the web token at a temporary folder."""
from pathlib import Path as _Path
ROOT=_Path(__file__).resolve().parent.parent  # the repository root (test_hub.py's folder)
import os, socket, tempfile, unittest, unittest.mock, base64, concurrent.futures, sys, importlib.util, json, hashlib, sqlite3, threading, time
from pathlib import Path
_tmp=tempfile.mkdtemp()
os.environ['AI_DATA']=_tmp
os.environ['AIHUB_CONFIG']=str(Path(_tmp)/'client-config.json'); Path(os.environ['AIHUB_CONFIG']).write_text(json.dumps({'url':'http://unused.invalid','token':'aih_unused'}))
os.environ['WEB_TOKEN_FILE']=str(Path(_tmp)/'web-token'); Path(os.environ['WEB_TOKEN_FILE']).write_text('web-secret')
os.environ['PUBLIC_ORIGIN']='https://hub.test'
os.environ['AI_SETUP_CODE_FILE']=str(Path(_tmp)/'no-setup-code')  # like the SWAG install: no first-run setup unless a test writes this file
os.environ['AI_BACKGROUND']='0'  # no scheduled backups or alert bookkeeping behind the tests' back
from hub_tests.pg_server import fresh_database as new_hub_database   # noqa: E402 (a second hub's own database when the suite runs on PostgreSQL)
if os.environ.get('AIHUB_TEST_POSTGRES'):   # run the whole suite on PostgreSQL storage (hub_tests/pg_server.py says how)
 from hub_tests.pg_server import fresh_database as _fresh_database
 _url=_fresh_database(os.environ['AIHUB_TEST_POSTGRES'] if '://' in os.environ['AIHUB_TEST_POSTGRES'] else None)
 if not _url: raise SystemExit('AIHUB_TEST_POSTGRES is set but no PostgreSQL server could be started')
 os.environ['AI_DB_URL']=_url
# The hub's own connections do not wait for the disk in tests (hub 1.290.0): six workers saving at once on a slow disk held a save for nine seconds and
# ended in "database is locked" now and then. A test's database is thrown away, so nothing is lost with it.
_connect=sqlite3.connect
def _no_wait(*a,**k):
 c=_connect(*a,**k)
 if k.get('factory') is not None:
  try: c.execute('PRAGMA synchronous=OFF')
  except sqlite3.Error: pass   # no database yet, or none at all: what comes next says so
 return c
sqlite3.connect=_no_wait
import store
from hubstore import worker_providers as _wp_fixture; _wp_fixture.adopt_builtin()   # hub 1.216.0: the suite's hub is one that was in use before the provider list, so the four built-in providers are on (hub_tests/worker_providers_cases.py tries a new hub)
spec=importlib.util.spec_from_file_location('client',ROOT/'client'/'aihub.py'); client=importlib.util.module_from_spec(spec); spec.loader.exec_module(client)
# The suite runs the real agent loop. It must never open a real "Open handoff?" dialog, notification or helper process on the computer running the tests.
client.receiver_spawn=lambda argv: None; client.receiver_message=lambda text,question=False: None
client.RETRY_DELAYS=(0.01,0.01,0.01)
def encoded(s): return base64.b64encode(s.encode()).decode()
def sha(b): return hashlib.sha256(b).hexdigest()
def tag(): return os.urandom(4).hex()  # unique per call: every test shares one database
def enc(v): return base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode()
def save(p,files=None,summary='step',**kw):
 """Checkpoint on top of the project's current revision; files maps path -> str or bytes."""
 rev=store.get_project(p,history=False)['revision']
 return store.checkpoint(p,rev,summary,files={k:enc(v) for k,v in (files or {}).items()},**kw)
def age(p,revs,days):
 """Make checkpoints look older without sleeping."""
 with store.connect() as c: c.executemany('UPDATE checkpoints SET created=created-? WHERE project=? AND revision=?',[(days*86400,p,r) for r in revs])
def present(h): return store.blobs_missing([h])['missing']==[]
