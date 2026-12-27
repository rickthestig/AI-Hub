"""Turns the hub's SQLite statements into PostgreSQL ones, so every hubstore module keeps its SQL as it is (hubstore/pgdb.py runs the result).

translate(sql, schema) returns a Plan: the PostgreSQL statements to run (several for some), which caller parameter feeds each $n, and what
kind of statement it was (a read, a write that needs a transaction, a schema change, a PRAGMA to answer locally, transaction control). It
works on tokens, never on raw text, so nothing inside a string literal is ever changed. What it covers is what the hub's own SQL uses:

- ? and :name parameters become $1, $2, ... (each occurrence its own number, so Postgres infers each one's type where it is used).
- The column name user (reserved in Postgres) is quoted; quoted names are folded to lower case, as SQLite matches them; rowid is ctid.
- INSERT OR IGNORE becomes ON CONFLICT DO NOTHING; INSERT OR REPLACE and REPLACE become an upsert on the table's primary key (or its unique
  key) that sets every other column, as a fresh row would have them; unqualified columns in DO UPDATE are qualified (Postgres requires it).
- LIKE is case-insensitive in SQLite, so it becomes ILIKE; COLLATE NOCASE uses the hub_nocase collation; a IS b and a IS NOT b become IS
  [NOT] DISTINCT FROM; ORDER BY puts NULLs first when ascending and last when descending, as SQLite does; LIMIT -1 means no limit.
- Functions: ifnull, instr, char, group_concat, json_object, json_set, julianday('now'), scalar max/min, CAST(x AS INTEGER) (truncating, as
  SQLite does), round(x, n) and zeroblob map to their Postgres forms or to the hub_* helpers pgdb.py installs.
- Schema: column types follow SQLite's affinity rules (INTEGER is BIGINT, REAL is DOUBLE PRECISION, BLOB is BYTEA stored uncompressed so
  parts can be read piece by piece), INTEGER PRIMARY KEY is an identity column, AUTOINCREMENT, WITHOUT ROWID and STRICT are dropped, an
  FTS5 table becomes a plain table with a text-search index, and a trigger becomes a PL/pgSQL function plus a trigger (its WHEN moves into
  the function, as Postgres allows no subquery there; RAISE(ABORT, ...) raises an integrity error, as SQLite's does).
- Subqueries in FROM get an alias (Postgres before 16 requires one).
"""
import re

_TOKEN = re.compile(r"""
 (?P<ws>\s+)
|(?P<cm>--[^\n]*|/\*.*?(?:\*/|$))
|(?P<blob>[xX]'[0-9a-fA-F]*')
|(?P<str>'(?:[^']|'')*')
|(?P<qid>"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\])
|(?P<num>(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)
|(?P<param>\?\d*|[:@$][A-Za-z_][A-Za-z0-9_]*)
|(?P<id>[A-Za-z_][A-Za-z0-9_$]*)
|(?P<op>@@|&&|\|\||<=|>=|<>|!=|==|<<|>>|->>|->|::[A-Za-z_ ]+|[-+*/%<>=~(),.;&|!])
""", re.S | re.X)

class SqlError(Exception):
 """A statement this translation cannot express in Postgres."""

class T:
 __slots__ = ('kind', 'text', 'up')
 def __init__(self, kind, text):
  self.kind = kind; self.text = text; self.up = text.upper() if kind == 'id' else text
 def __repr__(self): return f'T({self.kind},{self.text!r})'

def tokenize(sql):
 out, pos, n = [], 0, len(sql)
 while pos < n:
  m = _TOKEN.match(sql, pos)
  if not m: raise SqlError(f'Cannot read the statement near: {sql[pos:pos + 30]!r}')
  pos = m.end()
  k = m.lastgroup
  if k in ('ws', 'cm'): continue
  out.append(T(k, m.group()))
 return out

def _id(text): return T('id', text)
def _op(text): return T('op', text)
def _join(toks): return ' '.join(t.text for t in toks)

def _quote(name): return '"' + name.replace('"', '""') + '"'

def _unquote(t):
 if t.kind == 'qid':
  s = t.text
  if s[0] == '[': return s[1:-1].lower()
  q = s[0]
  return s[1:-1].replace(q * 2, q).lower()
 return t.text.lower()

def split_script(toks):
 """Statements of a script (lists of tokens), split at top-level semicolons; a trigger's BEGIN ... END body stays whole."""
 out, cur, depth, trig, block = [], [], 0, False, 0
 for t in toks:
  if t.kind == 'op' and t.text == ';' and depth == 0 and block == 0:
   if cur: out.append(cur)
   cur, trig = [], False
   continue
  cur.append(t)
  if t.kind == 'op':
   if t.text == '(': depth += 1
   elif t.text == ')': depth -= 1
  elif t.kind == 'id':
   if len(cur) <= 4 and t.up == 'TRIGGER' and cur[0].up == 'CREATE': trig = True
   elif trig and t.up == 'BEGIN': block += 1
   elif trig and block and t.up == 'CASE': block += 1
   elif trig and block and t.up == 'END': block -= 1
 if cur: out.append(cur)
 return out

def _match(toks, i):
 """Index of the parenthesis closing the one at i."""
 d = 0
 for j in range(i, len(toks)):
  t = toks[j]
  if t.kind == 'op':
   if t.text == '(': d += 1
   elif t.text == ')':
    d -= 1
    if d == 0: return j
 raise SqlError('Unbalanced parentheses')

def _split_top(toks, sep=','):
 """Split a token list at top-level separators."""
 parts, cur, d = [], [], 0
 for t in toks:
  if t.kind == 'op':
   if t.text == '(': d += 1
   elif t.text == ')': d -= 1
   elif t.text == sep and d == 0:
    parts.append(cur); cur = []; continue
  cur.append(t)
 parts.append(cur)
 return parts

def _find_top(toks, words, start=0):
 """Index of the first top-level id token whose upper text is in words (a tuple of consecutive words allowed as a list), else -1."""
 d = 0
 for i in range(start, len(toks)):
  t = toks[i]
  if t.kind == 'op':
   if t.text == '(': d += 1
   elif t.text == ')': d -= 1
  elif d == 0 and t.kind == 'id' and t.up == words[0]:
   if all(i + k < len(toks) and toks[i + k].kind == 'id' and toks[i + k].up == w for k, w in enumerate(words)): return i
 return -1

class Plan:
 """What to run for one SQLite statement. kind: sql, pragma, begin, commit, rollback, savepoint, noop, drop_trigger."""
 __slots__ = ('kind', 'stmts', 'write', 'ddl', 'record', 'rowid', 'strip', 'pragma', 'immediate', 'schema_bound', 'upsert', 'name')
 def __init__(self, kind='sql'):
  self.kind = kind; self.stmts = []; self.write = False; self.ddl = False; self.record = None; self.rowid = False; self.strip = False
  self.pragma = None; self.immediate = False; self.schema_bound = False; self.upsert = False; self.name = None

class _Params:
 """Numbers each parameter occurrence $1, $2, ... and remembers which caller value feeds it."""
 def __init__(self): self.map = []; self.auto = 0
 def take(self, t):
  s = t.text
  if s == '?':
   key = self.auto; self.auto += 1
  elif s[0] == '?':
   key = int(s[1:]) - 1; self.auto = max(self.auto, key + 1)
  else:
   key = s[1:]
  self.map.append(key)
  return T('param', f'${len(self.map)}')

_CLAUSE = frozenset('WHERE GROUP ORDER LIMIT OFFSET JOIN INNER LEFT RIGHT FULL CROSS NATURAL ON USING UNION EXCEPT INTERSECT HAVING WINDOW RETURNING SET'.split())
_ORDER_END = frozenset('LIMIT OFFSET ROWS RANGE GROUPS UNION EXCEPT INTERSECT FOR WINDOW RETURNING'.split())
_AFFINITY_TYPES = (('INT', 'BIGINT'), ('CHAR', 'TEXT'), ('CLOB', 'TEXT'), ('TEXT', 'TEXT'), ('BLOB', 'BYTEA'), ('REAL', 'DOUBLE PRECISION'),
 ('FLOA', 'DOUBLE PRECISION'), ('DOUB', 'DOUBLE PRECISION'), ('BOOL', 'BIGINT'))
_COL_CONSTRAINT = frozenset('CONSTRAINT PRIMARY NOT NULL UNIQUE CHECK DEFAULT COLLATE REFERENCES GENERATED AS'.split())

def pg_type(words):
 """The Postgres column type for a SQLite declared type, by SQLite's affinity rules."""
 s = ' '.join(words).upper()
 if not s: return 'TEXT'
 for k, v in _AFFINITY_TYPES:
  if k in s: return v
 return 'NUMERIC'

def sqlite_type(pgtype):
 """The SQLite declared type a Postgres column type came from (for PRAGMA table_info and exported backups)."""
 t = pgtype.lower()
 if t in ('bigint', 'integer', 'smallint'): return 'INTEGER'
 if t in ('double precision', 'real'): return 'REAL'
 if t == 'bytea': return 'BLOB'
 if t.startswith(('text', 'character', 'varchar')): return 'TEXT'
 return 'NUMERIC'

# ---- expressions ----------------------------------------------------------------------------------------------------------------------
def _expr(toks, P, schema=None):
 """Translate the tokens of any statement body (SELECT, UPDATE, DELETE, expressions inside DDL)."""
 out = []
 i, n = 0, len(toks)
 while i < n:
  t = toks[i]
  nxt = toks[i + 1] if i + 1 < n else None
  if t.kind == 'param':
   out.append(P.take(t)); i += 1; continue
  if t.kind == 'qid':
   name = _unquote(t)
   out.append(T('qid', _quote(name))); i += 1; continue
  if t.kind == 'op':
   if t.text == '==': out.append(_op('=')); i += 1; continue
   out.append(t); i += 1; continue
  if t.kind != 'id':
   out.append(t); i += 1; continue
  u = t.up
  prev = out[-1] if out else None
  after_dot = prev is not None and prev.kind == 'op' and prev.text == '.'
  is_call = nxt is not None and nxt.kind == 'op' and nxt.text == '('
  if u == 'USER' and not is_call:
   out.append(T('qid', '"user"')); i += 1; continue
  if u == 'FULL' and not (nxt is not None and nxt.kind == 'id' and nxt.up in ('JOIN', 'OUTER')):   # hub 1.329.0: a column's name to SQLite, the word of FULL JOIN to Postgres
   out.append(T('qid', '"full"')); i += 1; continue
  if u in ('ROWID', '_ROWID_', 'OID') and not is_call:
   out.append(_id('ctid')); i += 1; continue
  if after_dot:
   out.append(t); i += 1; continue
  if u == 'LIKE':
   # SQLite's LIKE folds ASCII case only, whatever the column's collation: ILIKE under "C" does the same (and works on hub_nocase columns)
   at = len(out) - 1 if (prev is not None and prev.kind == 'id' and prev.up == 'NOT') else len(out)
   out[at:at] = [_id('COLLATE'), _id('"C"')]
   out.append(_id('ILIKE')); i += 1; continue
  if u == 'GLOB':
   raise SqlError('GLOB has no Postgres form here')
  if u == 'IS':
   j = i + 1
   neg = j < n and toks[j].kind == 'id' and toks[j].up == 'NOT'
   k = j + 1 if neg else j
   w = toks[k].up if k < n and toks[k].kind == 'id' else ''
   if w in ('NULL', 'TRUE', 'FALSE', 'DISTINCT', 'UNKNOWN'):
    out.append(t); i += 1; continue
   out.extend([_id('IS'), _id('DISTINCT'), _id('FROM')] if neg else [_id('IS'), _id('NOT'), _id('DISTINCT'), _id('FROM')])
   i = k; continue
  if u == 'COLLATE' and nxt is not None:
   out.append(t)
   out.append(_id('hub_nocase') if nxt.text.upper() in ('NOCASE', '"NOCASE"') else (_id('"C"') if nxt.text.upper() in ('BINARY', 'RTRIM') else nxt))
   i += 2; continue
  if u == 'LIMIT' and nxt is not None:
   if nxt.kind == 'op' and nxt.text == '-' and i + 2 < n and toks[i + 2].kind == 'num':
    out.extend([t, _id('ALL')]); i += 3; continue
   if nxt.kind == 'param':
    p = P.take(nxt)
    out.extend([t, _id('CASE'), _id('WHEN'), p, _op('::bigint'), _op('<'), T('num', '0'), _id('THEN'), _id('NULL'), _id('ELSE'), T('param', p.text), _op('::bigint'), _id('END')])
    i += 2; continue
  if is_call:
   j = _match(toks, i + 1)
   inner = toks[i + 2:j]
   fn = _function(u, t, inner, P, schema)
   if fn is not None:
    out.extend(fn); i = j + 1; continue
   out.append(t); i += 1; continue
  out.append(t); i += 1
 out = _order_nulls(out)
 out = _subquery_alias(out)
 out = _cross_on(out)
 out = _boolify(out)
 return out

def _cross_on(toks):
 """SQLite takes CROSS JOIN t ON ...; Postgres only takes JOIN t ON ... (CROSS JOIN there means no ON)."""
 out, i, n = [], 0, len(toks)
 while i < n:
  t = toks[i]
  if t.kind == 'id' and t.up == 'CROSS' and i + 1 < n and toks[i + 1].kind == 'id' and toks[i + 1].up == 'JOIN':
   j = i + 2
   if j < n and toks[j].kind == 'op' and toks[j].text == '(':
    j = _match(toks, j) + 1
   else:
    j += 1
    while j + 1 < n and toks[j].kind == 'op' and toks[j].text == '.': j += 2
   if j < n and toks[j].kind == 'id' and toks[j].up == 'AS': j += 1
   if j < n and toks[j].kind in ('id', 'qid') and toks[j].up != 'ON': j += 1
   if j < n and toks[j].kind == 'id' and toks[j].up == 'ON':
    i += 1; continue
  out.append(t); i += 1
 return out

_BOOL_AFTER = {'AND', 'OR', 'WHERE', 'NOT', 'ON', 'HAVING'}
_BOOL_END_IDS = {'AND', 'OR', 'ORDER', 'GROUP', 'LIMIT', 'UNION', 'EXCEPT', 'INTERSECT', 'RETURNING', 'THEN', 'HAVING', 'WINDOW', 'OFFSET', 'DO', 'ELSE', 'END'}

def _boolify(toks):
 """SQLite treats any number as true or false; Postgres wants a boolean where a condition goes.
 A bare number there (WHERE x AND 1) becomes TRUE or FALSE, and instr() there (now strpos) is compared with 0.
 The AND of BETWEEN ... AND ... and the WHEN of a simple CASE are not conditions and are left alone."""
 n = len(toks)
 between = [0]          # per paren depth: BETWEENs still waiting for their AND
 case = [[]]            # per paren depth: open CASEs, True when searched (CASE WHEN ...)
 cond = [False] * n     # token i starts in a condition position
 for i, t in enumerate(toks):
  if t.kind == 'op' and t.text == '(':
   between.append(0); case.append([]); continue
  if t.kind == 'op' and t.text == ')':
   if len(between) > 1: between.pop(); case.pop()
   continue
  if t.kind != 'id': continue
  u = t.up
  if u == 'BETWEEN': between[-1] += 1; continue
  if u == 'CASE':
   case[-1].append(i + 1 < n and toks[i + 1].kind == 'id' and toks[i + 1].up == 'WHEN'); continue
  if u == 'END' and case[-1]: case[-1].pop(); continue
  if u == 'AND' and between[-1]:
   between[-1] -= 1; continue
  if (u in _BOOL_AFTER or (u == 'WHEN' and case[-1] and case[-1][-1])) and i + 1 < n:
   cond[i + 1] = True
 def ends(k):
  if k >= n: return True
  x = toks[k]
  if x.kind == 'op': return x.text in (')', ';')
  return x.kind == 'id' and x.up in _BOOL_END_IDS
 for i, t in enumerate(toks):   # hub 1.329.0: a condition in parentheses, AND (0) or AND (instr(a,?) OR b=?), starts one inside them too
  if cond[i] and t.kind == 'op' and t.text == '(' and i + 1 < n and ends(_match(toks, i) + 1): cond[i + 1] = True
 out, i = [], 0
 while i < n:
  t = toks[i]
  if cond[i] and t.kind == 'num' and ends(i + 1):
   try: truth = float(t.text) != 0
   except ValueError: truth = True
   out.append(_id('TRUE' if truth else 'FALSE')); i += 1; continue
  if cond[i] and t.kind == 'id' and t.up == 'STRPOS' and i + 1 < n and toks[i + 1].kind == 'op' and toks[i + 1].text == '(':
   j = _match(toks, i + 1)
   if ends(j + 1):
    out.extend(toks[i:j + 1]); out.extend([_op('>'), T('num', '0')]); i = j + 1; continue
  out.append(t); i += 1
 return out

def _args(inner, P, schema):
 return [_expr(a, P, schema) for a in _split_top(inner)] if inner else []

def _call(name, args, suffix=None):
 out = [_id(name), _op('(')]
 for k, a in enumerate(args):
  if k: out.append(_op(','))
  out.extend(a)
 out.append(_op(')'))
 if suffix: out.append(_op(suffix))
 return out

_COMPARES = {'=', '==', '<>', '!=', '<', '>', '<=', '>='}
_COMPARE_IDS = {'IS', 'LIKE', 'ILIKE', 'IN', 'NOT', 'BETWEEN', 'EXISTS', 'AND', 'OR'}

def _is_condition(toks):
 """Is this expression a condition at its own level (a=b, a IS NULL, x IN (...)), not only inside parentheses or a CASE?"""
 depth = 0
 for t in toks:
  if t.kind == 'op' and t.text == '(' or t.kind == 'id' and t.up == 'CASE': depth += 1
  elif t.kind == 'op' and t.text == ')' or t.kind == 'id' and t.up == 'END': depth -= 1
  elif depth == 0 and (t.kind == 'op' and t.text in _COMPARES or t.kind == 'id' and t.up in _COMPARE_IDS): return True
 return False

def _function(u, t, inner, P, schema):
 if u in ('SUM', 'TOTAL', 'AVG', 'MAX', 'MIN') and len(_split_top(inner)) == 1 and _is_condition(inner):   # hub 1.329.0: SQLite counts a condition as 1 or 0: sum(status='done')
  total = _call('avg' if u == 'AVG' else u.lower() if u != 'TOTAL' else 'sum', [[_op('(')] + _expr(inner, P, schema) + [_op(')'), _op('::int')]])
  return [_id('coalesce'), _op('(')] + total + [_op(','), T('num', '0'), _op(')'), _op('::float8')] if u == 'TOTAL' else total
 if u == 'IFNULL': return _call('coalesce', _args(inner, P, schema))
 if u == 'INSTR':
  a = _args(inner, P, schema)
  return _call('strpos', [[_op('(')] + a[0] + [_op(')'), _id('COLLATE'), _id('"C"')]] + a[1:])
 if u == 'CHAR': return _call('chr', _args(inner, P, schema))
 if u == 'ZEROBLOB': return _call('hub_zeroblob', _args(inner, P, schema))
 if u == 'JSON_OBJECT': return _call('json_build_object', _args(inner, P, schema), '::text')
 if u == 'JSON_SET': return _call('hub_json_set', _args(inner, P, schema))
 if u == 'JULIANDAY':
  if len(inner) == 1 and inner[0].kind == 'str' and inner[0].text.lower() == "'now'": return [_id('hub_julianday_now'), _op('('), _op(')')]
  return _call('hub_julianday', _args(inner, P, schema))
 if u in ('MAX', 'MIN'):
  args = _split_top(inner) if inner else []
  if len(args) >= 2: return _call('greatest' if u == 'MAX' else 'least', [_expr(a, P, schema) for a in args])
  return None
 if u == 'ROUND':
  args = _split_top(inner) if inner else []
  if len(args) == 2: return _call('hub_round', [_expr(a, P, schema) for a in args])
  return None
 if u == 'GROUP_CONCAT':
  distinct = bool(inner) and inner[0].kind == 'id' and inner[0].up == 'DISTINCT'
  args = _split_top(inner[1:] if distinct else inner)
  val = [_op('(')] + _expr(args[0], P, schema) + [_op(')'), _op('::text')]
  sep = _expr(args[1], P, schema) if len(args) > 1 else [T('str', "','")]
  return [_id('string_agg'), _op('(')] + ([_id('DISTINCT')] if distinct else []) + val + [_op(',')] + sep + [_op(')')]
 if u == 'CAST':
  k = _find_top(inner, ['AS'])
  if k < 0: return None
  value = _expr(inner[:k], P, schema)
  typ = ' '.join(x.text for x in inner[k + 1:]).upper()
  if 'INT' in typ: return _call('hub_int', [value])
  target = pg_type([typ])
  return [_id('CAST'), _op('(')] + value + [_id('AS'), _id(target), _op(')')]
 if u == 'TOTAL':
  return [_id('coalesce'), _op('(')] + _call('sum', _args(inner, P, schema)) + [_op(','), T('num', '0'), _op(')'), _op('::float8')]
 if u == 'HEX':
  return _call('upper', [_call('encode', _args(inner, P, schema) + [[T('str', "'hex'")]])])
 if u == 'TYPEOF':
  return _call('hub_typeof', _args(inner, P, schema))
 return [t, _op('(')] + (_expr(inner, P, schema) if inner else []) + [_op(')')]

def _order_nulls(toks):
 """Add NULLS FIRST to ascending ORDER BY terms and NULLS LAST to descending ones, which is where SQLite puts NULLs."""
 n = len(toks)
 inserts = {}
 i = 0
 while i < n - 1:
  t = toks[i]
  if t.kind == 'id' and t.up == 'ORDER' and toks[i + 1].kind == 'id' and toks[i + 1].up == 'BY':
   j = i + 2; d = 0; term = []
   def close_term(term):
    if not term: return
    tops = [x for x, dd in term if dd == 0]
    if any(toks[x].kind == 'id' and toks[x].up == 'NULLS' for x in tops): return
    last = term[-1][0]
    if toks[last].kind == 'id' and toks[last].up == 'DESC': inserts[last] = ['NULLS', 'LAST']
    else: inserts[last] = ['NULLS', 'FIRST']
   while j < n:
    x = toks[j]
    if x.kind == 'op' and x.text == '(':
     d += 1
    elif x.kind == 'op' and x.text == ')':
     if d == 0: break
     d -= 1
    elif d == 0 and x.kind == 'op' and x.text in (',', ';'):
     close_term(term); term = []
     if x.text == ';': break
     j += 1; continue
    elif d == 0 and x.kind == 'id' and x.up in _ORDER_END:
     break
    term.append((j, d)); j += 1
   close_term(term)
   i = j
   continue
  i += 1
 if not inserts: return toks
 out = []
 for k, t in enumerate(toks):
  out.append(t)
  if k in inserts: out.extend(_id(w) for w in inserts[k])
 return out

def _subquery_alias(toks):
 """Give every subquery in FROM or JOIN an alias; Postgres before 16 refuses one without."""
 out = list(toks)
 k = 0; i = 0
 while i < len(out):
  t = out[i]
  if t.kind == 'op' and t.text == '(' and i > 0 and out[i - 1].kind == 'id' and out[i - 1].up in ('FROM', 'JOIN') \
    and i + 1 < len(out) and out[i + 1].kind == 'id' and out[i + 1].up in ('SELECT', 'WITH', 'VALUES'):
   j = _match(out, i)
   nx = out[j + 1] if j + 1 < len(out) else None
   has = nx is not None and ((nx.kind == 'id' and nx.up not in _CLAUSE) or nx.kind == 'qid')
   if not has:
    k += 1
    out.insert(j + 1, _id(f'_hub_sq{k}'))
  i += 1
 return out

# ---- statements -----------------------------------------------------------------------------------------------------------------------
def translate(sql, schema=None):
 """Plan for one statement (a trailing semicolon is allowed)."""
 stmts = split_script(tokenize(sql))
 if not stmts:
  return Plan('noop')
 if len(stmts) > 1:
  raise SqlError('You can only execute one statement at a time.')
 return translate_tokens(stmts[0], schema, sql)

def translate_script(sql, schema=None):
 """Plans for every statement of a script, with each statement's own SQLite text (for the record of the schema)."""
 return [translate_tokens(s, schema, _join(s)) for s in split_script(tokenize(sql))]

def _number_params(toks):
 """Give every bare ? its SQLite number (one more than the largest so far), so a statement split into several keeps each value's place."""
 if not any(t.kind == 'param' and t.text == '?' for t in toks): return toks
 out, top = [], 0
 for t in toks:
  if t.kind == 'param' and t.text[0] == '?':
   if t.text == '?': top += 1; t = T('param', f'?{top}')
   else: top = max(top, int(t.text[1:]))
  out.append(t)
 return out

def translate_tokens(toks, schema, original, in_trigger=False):
 toks = _number_params(toks)
 first = toks[0].up if toks[0].kind == 'id' else ''
 if first == 'PRAGMA': return _pragma(toks)
 if first == 'BEGIN':
  p = Plan('begin'); p.immediate = len(toks) > 1 and toks[1].up in ('IMMEDIATE', 'EXCLUSIVE'); return p
 if first in ('COMMIT', 'END'): return Plan('commit')
 if first == 'ROLLBACK':
  if any(t.kind == 'id' and t.up == 'TO' for t in toks):
   p = Plan('savepoint'); name = toks[-1]
   p.stmts.append((f'ROLLBACK TO SAVEPOINT {_quote(_unquote(name))}', [])); return p
  return Plan('rollback')
 if first == 'SAVEPOINT':
  p = Plan('savepoint'); p.stmts.append((f'SAVEPOINT {_quote(_unquote(toks[-1]))}', [])); return p
 if first == 'RELEASE':
  p = Plan('savepoint'); p.stmts.append((f'RELEASE SAVEPOINT {_quote(_unquote(toks[-1]))}', [])); return p
 if first in ('VACUUM', 'REINDEX'): return Plan('noop')
 if first == 'ANALYZE':
  p = Plan('sql'); p.stmts.append(('ANALYZE', [])); return p
 if first == 'CREATE':
  words = [t.up for t in toks[:6] if t.kind == 'id']
  if 'TRIGGER' in words: return _create_trigger(toks, schema, original)
  if 'VIRTUAL' in words: return _create_virtual(toks, original)
  if 'TABLE' in words and _find_top(toks, ['AS']) < 0: return _create_table(toks, original)
  if 'INDEX' in words: return _ddl_plain(toks, schema, original, 'index')
  return _ddl_plain(toks, schema, original, 'other')
 if first == 'DROP':
  if len(toks) > 1 and toks[1].up == 'TRIGGER':
   p = Plan('drop_trigger'); p.ddl = True; p.name = _unquote(toks[-1]); p.record = ('drop', 'trigger', p.name); return p
  p = _ddl_plain(toks, schema, original, 'drop')
  kind = toks[1].up.lower() if len(toks) > 1 else ''
  p.record = ('drop', kind, _unquote(toks[-1]))
  return p
 if first == 'ALTER': return _alter(toks, schema, original)
 if first in ('INSERT', 'REPLACE'): return _insert(toks, schema, in_trigger)
 if first == 'WITH':
  # WITH ... INSERT/UPDATE/DELETE is a write; WITH ... SELECT a read
  p = Plan('sql'); P = _Params()
  body = _expr(toks, P, schema)
  p.write = _find_top(toks, ['INSERT']) >= 0 or _find_top(toks, ['UPDATE']) >= 0 or _find_top(toks, ['DELETE']) >= 0
  p.stmts.append((_join(body), P.map)); return p
 p = Plan('sql'); P = _Params()
 body = _expr(toks, P, schema)
 p.write = first in ('UPDATE', 'DELETE')
 if first == 'UPDATE' and len(toks) > 2 and toks[1].up == 'OR':
  body = body[:1] + body[3:]   # UPDATE OR IGNORE/REPLACE: the plain update (no hub statement uses these)
 p.stmts.append((_join(body), P.map))
 return p

def _pragma(toks):
 p = Plan('pragma')
 name = toks[1].text.lower() if len(toks) > 1 else ''
 arg = None
 if len(toks) > 2:
  if toks[2].text == '=': arg = ''.join(t.text for t in toks[3:])
  elif toks[2].text == '(': arg = ''.join(t.text for t in toks[3:-1])
 if arg is not None: arg = arg.strip('\'"').lower() if name != 'table_info' else _unquote(T('qid', '"' + arg.strip('\'"[]`"') + '"'))
 p.pragma = (name, arg)
 return p

def _ddl_plain(toks, schema, original, what):
 p = Plan('sql'); p.ddl = True; P = _Params()
 body = _expr(toks, P, schema)
 p.stmts.append((_join(body), P.map))
 if what == 'index':
  on = _find_top(toks, ['ON'])
  idx = toks[_find_top(toks, ['INDEX']) + 1:on]
  name = _unquote(idx[-1]) if idx else ''
  tbl = _unquote(toks[on + 1]) if on > 0 else ''
  p.record = ('index', name, tbl, original)
 return p

def _alter(toks, schema, original):
 p = Plan('sql'); p.ddl = True; P = _Params()
 table = _unquote(toks[2])
 add = _find_top(toks, ['ADD'])
 if add < 0:
  p.stmts.append((_join(_expr(toks, P, schema)), P.map)); p.record = ('other', table, original); return p
 k = add + 1
 if k < len(toks) and toks[k].up == 'COLUMN': k += 1
 col, extra = _column(toks[k:], table)
 p.stmts.append((f'ALTER TABLE {_quote(table)} ADD COLUMN IF NOT EXISTS {col}', []))
 for s in extra: p.stmts.append((s, []))
 coldef = ' '.join(t.text for t in toks[k:])
 p.record = ('add_column', table, coldef)
 return p

def _column(toks, table):
 """(Postgres column definition, extra statements) for one SQLite column definition."""
 name = _unquote(toks[0])
 j = 1
 while j < len(toks) and not (toks[j].kind == 'id' and toks[j].up in _COL_CONSTRAINT) and not (toks[j].kind == 'op' and toks[j].text != '('):
  if toks[j].kind == 'op' and toks[j].text == '(': j = _match(toks, j) + 1
  else: j += 1
 words = [t.text for t in toks[1:j] if t.kind == 'id']
 typ = pg_type(words)
 rest = toks[j:]
 is_pk = _find_top(rest, ['PRIMARY', 'KEY']) >= 0
 identity = is_pk and ' '.join(words).upper() == 'INTEGER'
 if identity: typ = 'BIGINT GENERATED BY DEFAULT AS IDENTITY'
 P = _Params()
 out = []
 i = 0
 while i < len(rest):
  t = rest[i]
  if t.kind == 'id' and t.up == 'AUTOINCREMENT': i += 1; continue
  if t.kind == 'id' and t.up in ('ASC', 'DESC') and i > 0 and rest[i - 1].up == 'KEY': i += 1; continue
  if t.kind == 'id' and t.up == 'ON' and i + 1 < len(rest) and rest[i + 1].up == 'CONFLICT':
   i += 3; continue
  if t.kind == 'id' and t.up == 'COLLATE' and i + 1 < len(rest):
   c = rest[i + 1].text.upper().strip('"')
   out.extend([t, _id('hub_nocase' if c == 'NOCASE' else '"C"')]); i += 2; continue
  if t.kind == 'id' and t.up == 'DEFAULT' and i + 1 < len(rest):
   v = rest[i + 1]
   if v.kind == 'op' and v.text == '(':
    j2 = _match(rest, i + 1)
    out.extend([t, _op('(')] + _expr(rest[i + 2:j2], P) + [_op(')')]); i = j2 + 1; continue
   if v.kind == 'op' and v.text in ('-', '+') and i + 2 < len(rest):
    out.extend([t, v, rest[i + 2]]); i += 3; continue
   if v.kind == 'id' and v.up in ('CURRENT_TIMESTAMP', 'CURRENT_DATE', 'CURRENT_TIME'):
    fmt = {'CURRENT_TIMESTAMP': 'YYYY-MM-DD HH24:MI:SS', 'CURRENT_DATE': 'YYYY-MM-DD', 'CURRENT_TIME': 'HH24:MI:SS'}[v.up]
    out.extend([t, _op('('), _id('to_char'), _op('('), _id("timezone('UTC',now())"), _op(','), T('str', f"'{fmt}'"), _op(')'), _op(')')]); i += 2; continue
   out.extend([t, v]); i += 2; continue
  if t.kind == 'id' and t.up in ('CHECK', 'REFERENCES', 'GENERATED', 'AS'):
   # an expression or reference follows: translate the rest as an expression
   out.extend(_expr(rest[i:], P)); i = len(rest); continue
  out.append(t); i += 1
 extra = []
 if typ == 'BYTEA':
  extra.append(f'ALTER TABLE {_quote(table)} ALTER COLUMN {_quote(name)} SET STORAGE EXTERNAL')
 return f'{_quote(name)} {typ} ' + _join(out), extra

def _create_table(toks, original):
 p = Plan('sql'); p.ddl = True
 lp = next(i for i, t in enumerate(toks) if t.kind == 'op' and t.text == '(')
 rp = _match(toks, lp)
 head = toks[:lp]
 table = _unquote(head[-1])
 temp = any(t.kind == 'id' and t.up in ('TEMP', 'TEMPORARY') for t in head)
 ine = _find_top(head, ['IF', 'NOT', 'EXISTS']) >= 0
 cols, extra = [], []
 P = _Params()
 for part in _split_top(toks[lp + 1:rp]):
  if not part: continue
  if part[0].kind == 'id' and part[0].up in ('PRIMARY', 'UNIQUE', 'CHECK', 'FOREIGN', 'CONSTRAINT'):
   body = []
   i = 0
   while i < len(part):
    t = part[i]
    if t.kind == 'id' and t.up == 'ON' and i + 1 < len(part) and part[i + 1].up == 'CONFLICT':
     i += 3; continue
    body.append(t); i += 1
   cols.append(_join(_expr(body, P)))
   continue
  c, e = _column(part, table)
  cols.append(c); extra.extend(e)
 sql = 'CREATE ' + ('TEMP ' if temp else '') + 'TABLE ' + ('IF NOT EXISTS ' if ine else '') + _quote(table) + '(' + ', '.join(cols) + ')'
 p.stmts.append((sql, []))
 for s in extra: p.stmts.append((s, []))
 if not temp: p.record = ('table', table, original)
 return p

def _create_virtual(toks, original):
 """An FTS5 table: a plain table with a text-search index over the columns FTS5 indexes."""
 p = Plan('sql'); p.ddl = True
 using = _find_top(toks, ['USING'])
 table = _unquote(toks[using - 1])
 module = toks[using + 1].text.lower()
 if module != 'fts5': raise SqlError(f'Virtual tables using {module} have no Postgres form here')
 lp = using + 2
 rp = _match(toks, lp)
 cols, indexed = [], []
 for part in _split_top(toks[lp + 1:rp]):
  if not part or '=' in [t.text for t in part]: continue   # options such as tokenize=...
  name = _unquote(part[0])
  cols.append(f'{_quote(name)} TEXT')
  if not any(t.kind == 'id' and t.up == 'UNINDEXED' for t in part[1:]): indexed.append(name)
 p.stmts.append((f'CREATE TABLE IF NOT EXISTS {_quote(table)}(' + ', '.join(cols) + ')', []))
 doc = fts_document(indexed)
 p.stmts.append((f"CREATE INDEX IF NOT EXISTS {_quote(table + '_hub_fts')} ON {_quote(table)} USING gin (to_tsvector('simple', {doc}))", []))
 p.record = ('table', table, original)
 return p

# FTS5's tokenizer splits on anything that is not a letter or digit (store.py is two words); Postgres's parser keeps store.py whole, so both the
# document and the query go through the same split first. search.py builds its queries with these.
def fts_split(expr): return f"regexp_replace({expr}, '[^[:alnum:]]+', ' ', 'g')"

def fts_document(schema_cols):
 """The text-search document expression for an FTS table's indexed columns (the index and search.py's queries use the same one)."""
 return fts_split(" || ' ' || ".join(f"coalesce({_quote(c)},'')" for c in schema_cols) or "''")

def _create_trigger(toks, schema, original):
 p = Plan('sql'); p.ddl = True
 i = 1
 while toks[i].up != 'TRIGGER': i += 1
 i += 1
 if toks[i].up == 'IF': i += 3
 name = _unquote(toks[i]); i += 1
 timing = 'BEFORE'
 if toks[i].up in ('BEFORE', 'AFTER'): timing = toks[i].up; i += 1
 elif toks[i].up == 'INSTEAD': raise SqlError('INSTEAD OF triggers have no Postgres form here')
 event = toks[i].up; i += 1
 of_cols = []
 if event == 'UPDATE' and toks[i].up == 'OF':
  i += 1
  while toks[i].up != 'ON':
   if toks[i].kind != 'op': of_cols.append(_quote(_unquote(toks[i])))
   i += 1
 assert toks[i].up == 'ON'
 table = _unquote(toks[i + 1]); i += 2
 if i < len(toks) and toks[i].up == 'FOR': i += 3
 when = None
 if toks[i].up == 'WHEN':
  b = i + 1
  d = 0; j = b
  while j < len(toks):
   t = toks[j]
   if t.kind == 'op' and t.text == '(': d += 1
   elif t.kind == 'op' and t.text == ')': d -= 1
   elif d == 0 and t.kind == 'id' and t.up == 'BEGIN': break
   j += 1
  when = toks[b:j]; i = j
 assert toks[i].up == 'BEGIN'
 body = toks[i + 1:]
 while body and body[-1].kind == 'id' and body[-1].up == 'END': body = body[:-1]; break
 ret = 'NEW' if (timing == 'BEFORE' and event in ('INSERT', 'UPDATE')) else ('OLD' if timing == 'BEFORE' else 'NULL')
 lines = []
 if event in ('UPDATE', 'DELETE'):
  # SQLite's REPLACE fires neither update nor delete triggers (recursive_triggers is off): skip them while an emulated REPLACE runs
  lines.append(f"IF current_setting('hub.upsert', true) = '1' THEN RETURN {ret}; END IF;")
 if timing == 'AFTER' and event == 'INSERT':
  lines.append(f"IF TG_OP = 'UPDATE' AND coalesce(current_setting('hub.upsert', true), '') <> '1' THEN RETURN NULL; END IF;")
 if when is not None:
  P = _Params()
  lines.append(f'IF NOT coalesce(({_join(_expr(when, P, schema))})::boolean, false) THEN RETURN {ret}; END IF;')
 for st in split_script(body):
  lines.append(_trigger_statement(st, schema, ret))
 fn = 'hub_trg_' + name
 p.stmts.append((f'CREATE OR REPLACE FUNCTION {_quote(fn)}() RETURNS trigger LANGUAGE plpgsql AS $hubtrg$ DECLARE hub_prev text; BEGIN '
  + ' '.join(lines) + f' RETURN {ret}; END $hubtrg$', []))
 ev = 'INSERT OR UPDATE' if (timing == 'AFTER' and event == 'INSERT') else (event + (' OF ' + ', '.join(of_cols) if of_cols else ''))
 p.stmts.append((f'CREATE OR REPLACE TRIGGER {_quote(name)} {timing} {ev} ON {_quote(table)} FOR EACH ROW EXECUTE FUNCTION {_quote(fn)}()', []))
 p.record = ('trigger', name, table, original)
 return p

def _trigger_statement(toks, schema, ret):
 first = toks[0].up
 if first == 'SELECT':
  # SELECT RAISE(kind, message) [FROM ...] [WHERE ...]: raise when the condition holds
  if len(toks) > 2 and toks[1].up == 'RAISE':
   j = _match(toks, 2)
   args = _split_top(toks[3:j])
   kind = args[0][0].up
   cond = toks[j + 1:]
   act = (f'RETURN NULL;' if kind == 'IGNORE' else
    f"RAISE EXCEPTION USING ERRCODE = '23000', MESSAGE = {args[1][0].text if len(args) > 1 else repr('raised')};")
   if not cond: return act
   P = _Params()
   return f'IF EXISTS (SELECT 1 {_join(_expr(cond, P, schema))}) THEN {act} END IF;'
  if len(toks) > 2 and toks[1].up == 'CASE':
   # SELECT CASE WHEN cond THEN RAISE(ABORT, msg) END
   P = _Params()
   w = _find_top(toks, ['WHEN']); th = _find_top(toks, ['THEN'])
   cond = _join(_expr(toks[w + 1:th], P, schema))
   r = th + 1
   j = _match(toks, r + 1)
   args = _split_top(toks[r + 2:j])
   return f"IF {cond} THEN RAISE EXCEPTION USING ERRCODE = '23000', MESSAGE = {args[1][0].text if len(args) > 1 else repr('raised')}; END IF;"
  P = _Params()
  return 'PERFORM ' + _join(_expr(toks[1:], P, schema)) + ';'
 plan = translate_tokens(toks, schema, '', in_trigger=True)
 parts = [s for s, _ in plan.stmts]
 if plan.upsert:
  return ("hub_prev := current_setting('hub.upsert', true); PERFORM set_config('hub.upsert', '1', true); "
   + '; '.join(parts) + "; PERFORM set_config('hub.upsert', coalesce(hub_prev, ''), true);")
 return '; '.join(parts) + ';'

def _insert(toks, schema, in_trigger=False):
 p = Plan('sql'); p.write = True; P = _Params()
 mode = ''
 i = 1
 if toks[0].up == 'REPLACE': mode = 'REPLACE'
 elif toks[1].up == 'OR': mode = toks[2].up; i = 3
 if toks[i].up != 'INTO': raise SqlError('INSERT without INTO')
 i += 1
 table = _unquote(toks[i]); i += 1
 alias = None
 if i < len(toks) and toks[i].up == 'AS': alias = _unquote(toks[i + 1]); i += 2
 cols = None
 if i < len(toks) and toks[i].kind == 'op' and toks[i].text == '(' and not (toks[i + 1].kind == 'id' and toks[i + 1].up in ('SELECT', 'WITH', 'VALUES')):
  j = _match(toks, i)
  cols = [_unquote(t) for t in toks[i + 1:j] if not (t.kind == 'op' and t.text == ',')]
  i = j + 1
 rest = toks[i:]
 conflict = _find_top(rest, ['ON', 'CONFLICT'])
 returning = _find_top(rest, ['RETURNING'])
 end = min([x for x in (conflict, returning) if x >= 0] or [len(rest)])
 source = _expr(rest[:end], P, schema)
 upsert = []
 if conflict >= 0:
  stop = returning if returning > conflict else len(rest)
  upsert = _upsert_clause(rest[conflict:stop], P, schema, alias or table)
 ret = _expr(rest[returning:], P, schema) if returning >= 0 else []
 target = _quote(table) + (f' AS {_quote(alias)}' if alias else '')
 col_sql = '(' + ', '.join(_quote(c) for c in cols) + ')' if cols is not None else ''
 pre = []
 if mode == 'IGNORE' and not upsert:
  upsert = [_id('ON'), _id('CONFLICT'), _id('DO'), _id('NOTHING')]
 elif mode == 'REPLACE' and not upsert:
  p.schema_bound = True
  info = schema.table(table) if schema is not None else None
  if info is None: raise SqlError(f'no such table: {table}')
  allcols = [c for c in info.columns]
  used = cols if cols is not None else [c for c in allcols if c not in info.generated]
  key = info.pk or (info.uniques[0] if info.uniques else [])
  if key:
   sets = [f'{_quote(c)} = EXCLUDED.{_quote(c)}' for c in used if c not in key]
   sets += [f'{_quote(c)} = DEFAULT' for c in allcols if c not in used and c not in key and c not in info.generated and c != info.identity]
   tail = f"ON CONFLICT ({', '.join(_quote(c) for c in key)}) DO " + ('UPDATE SET ' + ', '.join(sets) if sets else 'NOTHING')
   upsert = [T('raw', tail)]
   others = [u for u in ([info.pk] if info.pk and key is not info.pk else []) + info.uniques if u is not key and u != key]
   if others:
    pre = _replace_deletes(table, used, rest[:end], others, key, P, schema)
   p.upsert = True
 rowid_col = None
 if schema is not None and not in_trigger:   # a trigger body has nowhere to put RETURNING's row
  info = schema.table(table)
  if info is not None:
   rowid_col = info.identity or ('ctid' if table in schema.rowid_tables else None)
 if rowid_col:
  p.rowid = True
  if ret:
   ret = ret + [_op(','), _id(_quote(rowid_col) if rowid_col != 'ctid' else 'ctid')]; p.strip = True
  else:
   ret = [_id('RETURNING'), _id(_quote(rowid_col) if rowid_col != 'ctid' else 'ctid')]
 sql = f'INSERT INTO {target}{col_sql} ' + _join(source) + (' ' + _join(upsert) if upsert else '') + (' ' + _join(ret) if ret else '')
 for s in pre: p.stmts.append(s)
 p.stmts.append((sql, P.map))
 return p

def _replace_deletes(table, used, source, others, key, P, schema):
 """REPLACE removes every row that conflicts on any unique key, not only the primary one. For a single VALUES row, delete the rows that
 conflict on the other unique keys first (an upsert only handles one key)."""
 if not source or source[0].up != 'VALUES': return []
 rows = _split_top(source[1:])
 if len(rows) != 1: return []
 row = rows[0]
 if not (row and row[0].text == '(' and row[-1].text == ')'): return []
 vals = _split_top(row[1:-1])
 if len(vals) != len(used): return []
 out = []
 for u in others:
  if not all(c in used for c in u): continue
  Q = _Params(); conds = []
  for c in u:
   v = _expr(vals[used.index(c)], Q, schema)
   conds.append(f'{_quote(c)} = ' + _join(v))
  keep = []
  for c in key:
   if c in used:
    v = _expr(vals[used.index(c)], Q, schema)
    keep.append(f'{_quote(c)} IS DISTINCT FROM ' + _join(v))
  sql = f'DELETE FROM {_quote(table)} WHERE ' + ' AND '.join(conds) + (' AND (' + ' OR '.join(keep) + ')' if keep else '')
  # the parameters keep the caller's numbering: map this statement's $k to the same caller values the VALUES row uses
  out.append((sql, Q.map))
 return out

def _upsert_clause(toks, P, schema, table):
 """ON CONFLICT ... DO UPDATE SET ...: columns of the table left unqualified are qualified, which Postgres requires."""
 cols = None
 if schema is not None:
  info = schema.table(table)
  if info is not None: cols = set(info.columns)
 out = _expr(toks, P, schema)
 if not cols: return out
 k = next((i for i, t in enumerate(out) if t.kind == 'id' and t.up == 'SET'), -1)
 if k < 0: return out
 res = out[:k + 1]
 d = 0; lhs = True
 for i in range(k + 1, len(out)):
  t = out[i]
  if t.kind == 'op':
   if t.text == '(': d += 1
   elif t.text == ')': d -= 1
   elif t.text == ',' and d == 0: lhs = True; res.append(t); continue
   elif t.text == '=' and d == 0 and lhs: lhs = False; res.append(t); continue
   res.append(t); continue
  if t.kind == 'id' and t.up == 'WHERE' and d == 0: lhs = False; res.append(t); continue
  name = t.text.lower() if t.kind == 'id' else (_unquote(t) if t.kind == 'qid' else None)
  prev = res[-1] if res else None
  nxt = out[i + 1] if i + 1 < len(out) else None
  if name in cols and not lhs and not (prev is not None and prev.kind == 'op' and prev.text == '.') \
    and not (nxt is not None and nxt.kind == 'op' and nxt.text in ('.', '(')):
   res.append(T('raw', f'{_quote(table)}.{_quote(name)}')); continue
  res.append(t)
 return res
