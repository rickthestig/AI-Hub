"""A small PostgreSQL client built into the hub (wire protocol 3.0), so a Postgres hub needs no extra package in the image.

It does what hubstore/pgdb.py needs and no more: connect over TCP or a unix socket, optionally with TLS; sign in with SCRAM-SHA-256 (the
Postgres default), MD5 or a plain password over TLS; run a script with the simple protocol; prepare a statement, learn its parameter and
column types, and run it with the extended protocol, several statements in one round trip. Values come back as Python values: whole numbers
as int, other numbers as float, bytea as bytes, true and false as 1 and 0 (as SQLite gives them), everything else as text.

The connection address is a URL (AI_DB_URL): postgres://user:password@host:5432/dbname?sslmode=require. Other query settings: sslrootcert
(a CA file, with sslmode=verify-ca or verify-full), host=/path (a unix socket folder), connect_timeout (seconds), application_name and
password_file (the password is read from that file instead of the URL, for Docker secrets). Nothing here logs the URL or the password.
"""
import base64, hashlib, hmac, os, secrets, select, socket, ssl, struct, urllib.parse
from hubstore.fips import enforced

PROTOCOL = 196608
SSL_REQUEST = 80877103
OID_BOOL, OID_BYTEA, OID_INT8, OID_INT2, OID_INT4, OID_TEXT, OID_OID = 16, 17, 20, 21, 23, 25, 26
OID_FLOAT4, OID_FLOAT8, OID_UNKNOWN, OID_VARCHAR, OID_NUMERIC = 700, 701, 705, 1043, 1700
INT_OIDS = frozenset((OID_INT8, OID_INT2, OID_INT4, OID_OID))
FLOAT_OIDS = frozenset((OID_FLOAT4, OID_FLOAT8))
_SSLMODES = ('disable', 'allow', 'prefer', 'require', 'verify-ca', 'verify-full')

class PgError(Exception):
 """An error the server reported. sqlstate is the five-character code (23505 for a unique violation); fields has every field it sent."""
 def __init__(self, fields):
  self.fields = fields
  self.sqlstate = fields.get('C', '')
  self.severity = fields.get('V') or fields.get('S', '')
  msg = fields.get('M', 'error')
  if fields.get('D'): msg += ' (' + fields['D'] + ')'
  super().__init__(msg)
 @property
 def table(self): return self.fields.get('t', '')
 @property
 def column(self): return self.fields.get('c', '')
 @property
 def constraint(self): return self.fields.get('n', '')
 @property
 def detail(self): return self.fields.get('D', '')

class PgConnectionError(Exception):
 """The connection failed or broke: nothing is known about what the server did with the last request."""

def parse_url(url):
 """Split a postgres:// URL into connection settings. Raises ValueError for anything that is not one."""
 u = urllib.parse.urlsplit(url)
 if u.scheme not in ('postgres', 'postgresql'): raise ValueError('The database address must start with postgres://')
 q = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
 user = urllib.parse.unquote(u.username or '') or q.get('user', '')
 password = urllib.parse.unquote(u.password) if u.password is not None else q.get('password')
 if q.get('password_file'):
  with open(q['password_file'], encoding='utf-8') as f: password = f.read().strip()
 host = urllib.parse.unquote(u.hostname or '') if u.hostname else ''
 if q.get('host'): host = q['host']
 try: port = u.port or int(q.get('port') or 5432)
 except ValueError: raise ValueError('The database address has a port that is not a number')
 db = urllib.parse.unquote((u.path or '/').lstrip('/')) or q.get('dbname') or user
 sslmode = q.get('sslmode', 'prefer')
 if sslmode not in _SSLMODES: raise ValueError('sslmode must be one of ' + ', '.join(_SSLMODES))
 if not user: raise ValueError('The database address names no user')
 return dict(user=user, password=password, host=host or 'localhost', port=port, database=db, sslmode=sslmode,
  sslrootcert=q.get('sslrootcert'), connect_timeout=float(q.get('connect_timeout') or 10), application_name=q.get('application_name', 'ai-hub'))

def redact(url):
 """The URL with any password taken out, for messages."""
 try:
  u = urllib.parse.urlsplit(url)
  netloc = u.hostname or ''
  if u.port: netloc += ':' + str(u.port)
  if u.username: netloc = urllib.parse.unquote(u.username) + '@' + netloc
  q = '&'.join(p for p in u.query.split('&') if p and not p.lower().startswith('password'))
  return urllib.parse.urlunsplit((u.scheme, netloc, u.path, q, ''))
 except Exception:
  return 'postgres://(address)'

def _cstr(b, i):
 j = b.index(b'\0', i)
 return b[i:j].decode('utf-8', 'replace'), j + 1

def decode_text(oid, raw):
 """A value the server sent in text format, as the Python value SQLite would have given."""
 if oid in INT_OIDS: return int(raw)
 if oid in FLOAT_OIDS: return float(raw)
 if oid == OID_BOOL: return 1 if raw == b't' else 0
 if oid == OID_NUMERIC:
  s = raw.decode()
  if s == 'NaN': return float('nan')
  return int(s) if ('.' not in s and 'e' not in s.lower()) else float(s)
 if oid == OID_BYTEA:
  if raw[:2] == b'\\x': return bytes.fromhex(raw[2:].decode())
  return raw   # escape format is never asked for
 return raw.decode('utf-8')

def encode_param(oid, v):
 """(format, bytes) for one parameter of the given type: bytes go in binary, everything else as text the server parses."""
 if v is None: return 0, None
 if isinstance(v, (bytes, bytearray, memoryview)): return 1, bytes(v)
 if oid == OID_BYTEA and isinstance(v, str): return 1, v.encode('utf-8')   # SQLite stores text given for a BLOB column as its UTF-8 bytes
 if isinstance(v, bool):
  if oid == OID_BOOL: return 0, b't' if v else b'f'
  return 0, b'1' if v else b'0'
 if isinstance(v, int):
  if oid == OID_BOOL: return 0, b't' if v else b'f'
  return 0, str(v).encode()
 if isinstance(v, float):
  if v != v: return 0, b'NaN'
  if v in (float('inf'), float('-inf')): return 0, b'Infinity' if v > 0 else b'-Infinity'
  if oid in INT_OIDS and v.is_integer(): return 0, str(int(v)).encode()
  return 0, repr(v).encode()
 if isinstance(v, str): return 0, v.encode('utf-8')
 return 0, str(v).encode('utf-8')

class Column:
 __slots__ = ('name', 'oid')
 def __init__(self, name, oid): self.name, self.oid = name, oid

class Result:
 """What one statement returned: the column list (None for a statement without rows), the rows as tuples and the command tag."""
 __slots__ = ('columns', 'rows', 'tag')
 def __init__(self, columns, rows, tag): self.columns, self.rows, self.tag = columns, rows, tag
 @property
 def rowcount(self):
  """Rows an INSERT, UPDATE or DELETE touched (-1 for anything else), as sqlite3 reports it."""
  parts = (self.tag or '').split()
  if parts and parts[0] in ('INSERT', 'UPDATE', 'DELETE', 'MERGE') and parts[-1].isdigit(): return int(parts[-1])
  return -1

class Conn:
 """One server connection. Not thread-safe: hubstore/pgdb.py gives each thread its own."""
 def __init__(self, url, params=None):
  self.settings = parse_url(url)
  self.server = {}
  self.pid = None
  self.status = b'I'
  self.notices = []
  self._sock = None
  self._buf = None
  self._open(params or {})

 # ---- connecting ---------------------------------------------------------------------------------------------------------------
 def _open(self, extra):
  s = self.settings
  t = s['connect_timeout']
  try:
   if s['host'].startswith('/'):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(t)
    sock.connect(os.path.join(s['host'], f".s.PGSQL.{s['port']}"))
   else:
    sock = socket.create_connection((s['host'], s['port']), timeout=t)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
  except OSError as e:
   raise PgConnectionError(f'Cannot reach the database server: {e.strerror or e}') from None
  mode = s['sslmode']
  if mode != 'disable' and not s['host'].startswith('/'):
   try:
    sock.sendall(struct.pack('!ii', 8, SSL_REQUEST))
    answer = sock.recv(1)
   except OSError as e:
    sock.close(); raise PgConnectionError(f'The database server closed the connection: {e}') from None
   if answer == b'S':
    ctx = ssl.create_default_context(cafile=s['sslrootcert']) if mode in ('verify-ca', 'verify-full') else ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if mode in ('verify-ca', 'verify-full'):
     ctx.check_hostname = mode == 'verify-full'
    else:
     ctx.check_hostname = False
     ctx.verify_mode = ssl.CERT_NONE
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try: sock = ctx.wrap_socket(sock, server_hostname=s['host'])
    except (ssl.SSLError, OSError) as e:
     sock.close(); raise PgConnectionError(f'TLS to the database server failed: {e}') from None
   elif mode in ('require', 'verify-ca', 'verify-full'):
    sock.close(); raise PgConnectionError('The database server does not offer TLS, and the address asks for it (sslmode)')
  self._sock = sock
  self._buf = sock.makefile('rb', buffering=1 << 16)
  sock.settimeout(None)
  p = dict(user=s['user'], database=s['database'], application_name=s['application_name'], client_encoding='UTF8',
   DateStyle='ISO', TimeZone='UTC', extra_float_digits='3')
  p.update(extra)
  body = struct.pack('!i', PROTOCOL) + b''.join(k.encode() + b'\0' + str(v).encode() + b'\0' for k, v in p.items()) + b'\0'
  self._send(struct.pack('!i', len(body) + 4) + body)
  self._authenticate()
  while True:
   kind, data = self._read()
   if kind == b'S':
    k, i = _cstr(data, 0); v, _ = _cstr(data, i); self.server[k] = v
   elif kind == b'K': self.pid = struct.unpack('!i', data[:4])[0]
   elif kind == b'Z':
    self.status = data[:1]; break
   elif kind == b'E': self._close_quietly(); raise PgError(_fields(data))
   elif kind == b'N': pass

 def _authenticate(self):
  s = self.settings
  scram = None
  while True:
   kind, data = self._read()
   if kind == b'E': self._close_quietly(); raise PgError(_fields(data))
   if kind != b'R': raise PgConnectionError('Unexpected answer while signing in to the database')
   code = struct.unpack('!i', data[:4])[0]
   if code == 0: return
   if code == 3:   # plain password: only over TLS or a local socket
    if not isinstance(self._sock, ssl.SSLSocket) and not s['host'].startswith('/'):
     self._close_quietly(); raise PgConnectionError('The database server asks for a plain password without TLS; use sslmode=require or SCRAM')
    self._msg(b'p', self._password() + b'\0')
   elif code == 5:
    if enforced(): self._close_quietly(); raise PgConnectionError('The database server asks for md5 sign-in, which has no place in FIPS mode; set password_encryption = scram-sha-256 there and set the password again')
    salt = data[4:8]
    inner = hashlib.md5(self._password() + s['user'].encode()).hexdigest().encode()
    self._msg(b'p', b'md5' + hashlib.md5(inner + salt).hexdigest().encode() + b'\0')
   elif code == 10:
    mechs = [m for m in data[4:].split(b'\0') if m]
    if b'SCRAM-SHA-256' not in mechs:
     self._close_quietly(); raise PgConnectionError('The database server offers no sign-in method this hub knows (SCRAM-SHA-256)')
    scram = _Scram(self._password())
    first = scram.client_first()
    self._msg(b'p', b'SCRAM-SHA-256\0' + struct.pack('!i', len(first)) + first)
   elif code == 11:
    self._msg(b'p', scram.client_final(data[4:]))
   elif code == 12:
    if not scram.verify(data[4:]):
     self._close_quietly(); raise PgConnectionError('The database server failed the SCRAM check: this may not be your server')
   else:
    self._close_quietly(); raise PgConnectionError(f'The database server asks for a sign-in method this hub does not support ({code})')

 def _password(self):
  p = self.settings['password']
  if p is None: raise PgConnectionError('The database server asks for a password and the address gives none')
  return p.encode('utf-8')

 # ---- low level ----------------------------------------------------------------------------------------------------------------
 def _send(self, data):
  try: self._sock.sendall(data)
  except OSError as e:
   self._close_quietly(); raise PgConnectionError(f'The database connection broke: {e}') from None

 def _msg(self, kind, body):
  self._send(kind + struct.pack('!i', len(body) + 4) + body)

 def _read(self):
  try:
   head = self._buf.read(5)
   if len(head) < 5: raise OSError('connection closed')
   kind, n = head[:1], struct.unpack('!i', head[1:])[0] - 4
   data = self._buf.read(n) if n else b''
   if len(data) < n: raise OSError('connection closed')
  except OSError as e:
   self._close_quietly(); raise PgConnectionError(f'The database connection broke: {e}') from None
  return kind, data

 def _close_quietly(self):
  s, self._sock = self._sock, None
  if s is not None:
   try: s.close()
   except OSError: pass

 @property
 def closed(self): return self._sock is None
 def dropped(self):
  """Is this idle connection over at the server's end (hub 1.329.0)? Nothing is due on it, so anything to read is the end of it, or a notice of that."""
  if self._sock is None: return True
  try:
   if not hasattr(select, 'poll'): return bool(select.select([self._sock], [], [], 0)[0])   # Windows
   p = select.poll(); p.register(self._sock, select.POLLIN); return bool(p.poll(0))   # select() takes no file number over 1023
  except (OSError, ValueError): return True

 def close(self):
  if self._sock is not None:
   try: self._send(b'X' + struct.pack('!i', 4))
   except Exception: pass
   self._close_quietly()

 def _drain_to_ready(self, error=None):
  """Read until ReadyForQuery, keeping the first error; then raise it."""
  while True:
   kind, data = self._read()
   if kind == b'Z':
    self.status = data[:1]
    break
   if kind == b'E' and error is None: error = PgError(_fields(data))
  if error is not None: raise error

 # ---- statements ---------------------------------------------------------------------------------------------------------------
 def simple(self, sql):
  """Run one or more statements with the simple protocol (no parameters). Returns a Result per statement."""
  self._msg(b'Q', sql.encode('utf-8') + b'\0')
  out, cols, rows, error = [], None, [], None
  while True:
   kind, data = self._read()
   if kind == b'T': cols = _row_description(data); rows = []
   elif kind == b'D': rows.append(_data_row(data, cols, None))
   elif kind == b'C':
    out.append(Result(cols, rows if cols is not None else [], _cstr(data, 0)[0])); cols, rows = None, []
   elif kind == b'I': out.append(Result(None, [], ''))
   elif kind == b'E':
    if error is None: error = PgError(_fields(data))
   elif kind == b'N': self.notices.append(_fields(data))
   elif kind == b'Z':
    self.status = data[:1]
    break
  if error is not None: raise error
  return out

 def prepare(self, name, sql, param_oids=()):
  """Parse a named statement and describe it: returns (parameter type oids, columns or None)."""
  body = name.encode() + b'\0' + sql.encode('utf-8') + b'\0' + struct.pack('!h', len(param_oids)) + b''.join(struct.pack('!I', o) for o in param_oids)
  self._msg(b'P', body)
  self._msg(b'D', b'S' + name.encode() + b'\0')
  self._send(b'S\0\0\0\4')
  params, cols, error = (), None, None
  while True:
   kind, data = self._read()
   if kind == b't':
    n = struct.unpack('!h', data[:2])[0]
    params = struct.unpack(f'!{n}I', data[2:2 + 4 * n])
   elif kind == b'T': cols = _row_description(data)
   elif kind == b'E':
    if error is None: error = PgError(_fields(data))
   elif kind == b'Z':
    self.status = data[:1]
    break
  if error is not None: raise error
  return params, cols

 def close_statement(self, name):
  self._msg(b'C', b'S' + name.encode() + b'\0')
  self._send(b'S\0\0\0\4')
  self._drain_to_ready()

 def run(self, steps):
  """Run prepared statements in one round trip. Each step is (statement name, parameter types, values, columns); the columns are what
  prepare() returned (bytea columns come back in binary). Returns a Result per step. If one fails, the server skips the rest and this raises
  the error with .step set to its index."""
  out = []
  for name, oids, values, cols in steps:
   fmts, vals = [], []
   for i, v in enumerate(values):
    f, b = encode_param(oids[i] if i < len(oids) else 0, v)
    fmts.append(f); vals.append(b)
   body = [b'\0', name.encode(), b'\0', struct.pack('!h', len(fmts)), struct.pack(f'!{len(fmts)}h', *fmts), struct.pack('!h', len(vals))]
   for b in vals:
    if b is None: body.append(b'\xff\xff\xff\xff')
    else:
     body.append(struct.pack('!i', len(b))); body.append(b)
   rf = [1 if c.oid == OID_BYTEA else 0 for c in cols] if cols else []
   body.append(struct.pack('!h', len(rf)) + struct.pack(f'!{len(rf)}h', *rf))
   b = b''.join(body)
   self._send(b'B' + struct.pack('!i', len(b) + 4) + b + b'E\0\0\0\x09\0\0\0\0\0')
  self._send(b'S\0\0\0\4')
  idx, rows, error = 0, [], None
  while True:
   kind, data = self._read()
   if kind == b'D': rows.append(_data_row(data, steps[idx][3], True))
   elif kind == b'2': rows = []
   elif kind in (b'C', b'I'):
    out.append(Result(steps[idx][3], rows if steps[idx][3] else [], _cstr(data, 0)[0] if kind == b'C' else ''))
    idx += 1; rows = []
   elif kind == b'E':
    if error is None:
     error = PgError(_fields(data)); error.step = idx
   elif kind == b'N': self.notices.append(_fields(data))
   elif kind == b'Z':
    self.status = data[:1]
    break
  if error is not None: raise error
  return out

def _fields(data):
 out, i = {}, 0
 while i < len(data) and data[i] != 0:
  code = chr(data[i]); v, i = _cstr(data, i + 1); out[code] = v
 return out

def _row_description(data):
 n = struct.unpack('!h', data[:2])[0]
 cols, i = [], 2
 for _ in range(n):
  name, i = _cstr(data, i)
  oid = struct.unpack('!I', data[i + 6:i + 10])[0]
  cols.append(Column(name, oid))
  i += 18
 return cols

def _data_row(data, cols, binary_bytea):
 n = struct.unpack('!h', data[:2])[0]
 out, i = [], 2
 for k in range(n):
  ln = struct.unpack('!i', data[i:i + 4])[0]; i += 4
  if ln < 0: out.append(None); continue
  raw = data[i:i + ln]; i += ln
  oid = cols[k].oid if cols else OID_TEXT
  if oid == OID_BYTEA and binary_bytea: out.append(bytes(raw))
  else: out.append(decode_text(oid, raw))
 return tuple(out)

class _Scram:
 """SCRAM-SHA-256 (RFC 5802/7677) without channel binding, as libpq does by default."""
 def __init__(self, password):
  self.password = password
  self.nonce = base64.b64encode(secrets.token_bytes(18)).decode()
  self.first_bare = f'n=,r={self.nonce}'
 def client_first(self): return ('n,,' + self.first_bare).encode()
 def client_final(self, server_first):
  sf = server_first.decode()
  attrs = dict(p.split('=', 1) for p in sf.split(','))
  if not attrs['r'].startswith(self.nonce): raise PgConnectionError('The database server answered the SCRAM sign-in wrongly')
  salt, iters = base64.b64decode(attrs['s']), int(attrs['i'])
  salted = hashlib.pbkdf2_hmac('sha256', self.password, salt, iters)
  ckey = hmac.new(salted, b'Client Key', 'sha256').digest()
  stored = hashlib.sha256(ckey).digest()
  final_bare = f"c=biws,r={attrs['r']}"
  self.auth = f'{self.first_bare},{sf},{final_bare}'.encode()
  sig = hmac.new(stored, self.auth, 'sha256').digest()
  proof = bytes(a ^ b for a, b in zip(ckey, sig))
  self.server_key = hmac.new(salted, b'Server Key', 'sha256').digest()
  return f'{final_bare},p={base64.b64encode(proof).decode()}'.encode()
 def verify(self, server_final):
  attrs = dict(p.split('=', 1) for p in server_final.decode().split(','))
  want = hmac.new(self.server_key, self.auth, 'sha256').digest()
  return 'v' in attrs and hmac.compare_digest(base64.b64decode(attrs['v']), want)
