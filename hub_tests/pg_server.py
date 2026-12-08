"""Throwaway PostgreSQL for the tests: a fresh database on a server the tester names, or a private server started in a temporary folder.

AIHUB_TEST_POSTGRES=postgres://user:pass@host:5432/postgres runs the whole suite on Postgres in a new database on that server (dropped at the end);
AIHUB_TEST_POSTGRES=1 starts a private server instead, which needs PostgreSQL's server programs (initdb, pg_ctl) installed. The Postgres test
cases use the same helper and skip, saying why, when neither is available (the deploy gate's container has no Postgres).
"""
import atexit, glob, os, shutil, socket, subprocess, tempfile, time, uuid
from urllib.parse import quote

_SERVER = None
_ADMIN = None   # the server fresh_database last used: a test that starts a second hub asks for another database on it

def _binaries():
 found = shutil.which('initdb')
 if found: return os.path.dirname(found)
 for d in sorted(glob.glob('/usr/lib/postgresql/*/bin'), reverse=True) + sorted(glob.glob('/usr/local/pgsql*/bin'), reverse=True):
  if os.path.exists(os.path.join(d, 'initdb')): return d
 return None

def _free_port():
 s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

def private_server():
 """Start (once per run) a private server and return its admin URL, or None with no PostgreSQL programs. Stopped and deleted at exit."""
 global _SERVER
 if _SERVER: return _SERVER
 bindir = _binaries()
 if not bindir: return None
 root = tempfile.mkdtemp(prefix='aihub-pg-')
 run_as = []
 if hasattr(os, 'geteuid') and os.geteuid() == 0:   # initdb refuses root: run the server as the postgres user when there is one
  if not shutil.which('runuser'): return None
  try: import pwd; pwd.getpwnam('postgres')
  except KeyError: return None
  shutil.chown(root, 'postgres')
  os.chmod(root, 0o700)
  run_as = ['runuser', '-u', 'postgres', '--']
 data = os.path.join(root, 'data')
 pwfile = os.path.join(root, 'pw')
 password = uuid.uuid4().hex
 with open(pwfile, 'w') as f: f.write(password)
 if run_as: shutil.chown(pwfile, 'postgres')
 port = _free_port()
 env = dict(os.environ, LC_ALL='C.UTF-8', LANG='C.UTF-8')
 subprocess.run(run_as + [os.path.join(bindir, 'initdb'), '-D', data, '-U', 'hub', '--pwfile', pwfile, '-A', 'scram-sha-256', '-E', 'UTF8'],
  check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
 with open(os.path.join(data, 'postgresql.conf'), 'a') as f:
  f.write(f"\nlisten_addresses='127.0.0.1'\nport={port}\nunix_socket_directories='{root}'\nfsync=off\nsynchronous_commit=off\n"
   "full_page_writes=off\nmax_connections=200\n")
 subprocess.run(run_as + [os.path.join(bindir, 'pg_ctl'), '-D', data, '-l', os.path.join(root, 'log'), '-w', 'start'],
  check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
 def stop():
  subprocess.run(run_as + [os.path.join(bindir, 'pg_ctl'), '-D', data, '-m', 'immediate', 'stop'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
  shutil.rmtree(root, ignore_errors=True)
 atexit.register(stop)
 _SERVER = f'postgres://hub:{quote(password)}@127.0.0.1:{port}/postgres'
 return _SERVER

def _admin(url, sql):
 from hubstore import pgwire
 c = pgwire.Conn(url)
 try: c.simple(sql)
 finally: c.close()

def fresh_database(admin_url=None):
 """URL of a new, empty database (on admin_url's server, else on the one used last, else on a private one), dropped at exit; None when no
 server is available."""
 global _ADMIN
 admin_url = admin_url or _ADMIN or private_server()
 if not admin_url: return None
 _ADMIN = admin_url
 name = 'hubtest_' + uuid.uuid4().hex[:12]
 _admin(admin_url, f"CREATE DATABASE {name} ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C' TEMPLATE template0")
 base, _, query = admin_url.partition('?')
 head, _, _db = base.rpartition('/')
 url = f'{head}/{name}' + (f'?{query}' if query else '')
 def drop():
  for _ in range(3):
   try:
    _admin(admin_url, f'DROP DATABASE IF EXISTS {name} WITH (FORCE)'); return
   except Exception:
    time.sleep(0.5)
 atexit.register(drop)
 return url

def available():
 """(admin URL or None, why not): the server the Postgres cases use."""
 spec = os.environ.get('AIHUB_TEST_POSTGRES', '')
 if spec.startswith(('postgres://', 'postgresql://')): return spec, ''
 try:
  url = private_server()
 except Exception as e:
  return None, f'starting a private PostgreSQL failed: {e}'
 if url: return url, ''
 return None, 'no PostgreSQL here (set AIHUB_TEST_POSTGRES to a server URL, or install the PostgreSQL server programs)'
