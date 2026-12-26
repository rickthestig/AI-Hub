"""Reading in sets (hub 1.275.0; docs/work-log.md): a page of the board or the Work Log asks some twenty small questions about each task it shows. `ReadSets` stands in for the
connection while such a page is read, so the code that asks stays as it is and gets the same answers, in far fewer trips to the database (each is a trip over the network with
PostgreSQL):

- A question about one id (`SELECT ... FROM one_table WHERE one_column=?`, with other plain conditions, ORDER BY and LIMIT or not) is asked once for all ids of the page that were
  made known with `know`, and answered for each from what came back.
- Any other SELECT is asked once: the same words with the same values get the same answer again.
- A question that comes with ever other values about a table with nothing in it is answered without asking.
- A savepoint is made only when something is written under it. (A SELECT that fails undoes nothing, with PostgreSQL either: hubstore/pgdb.py.)
- A write goes straight to the database and drops what was read of that table; anything that is not plainly a SELECT or a write to one table drops all.

Only for one transaction, by one thread, and never for a read that must see what another connection wrote meanwhile."""
import re
from hubstore.pgdb import _row_type

RS_PIECE=500; RS_LONGEST=4000; RS_OTHERS=8
_LIT=r"(?:'[^'?]*'|-?\d+)"
_COND=rf"\w+(?:(?:=|<>|!=|>=|<=|>|<)(?:\?|{_LIT})| (?:NOT )?IN \({_LIT}(?:,{_LIT})*\)| IS (?:NOT )?NULL)"
_ONE=re.compile(rf"^SELECT (DISTINCT )?((?:(?!\bSELECT\b)[^?])+?) FROM (\w+) WHERE ({_COND}(?: AND {_COND})*)(?: GROUP BY (\w+))?(?: ORDER BY ((?:(?!\bLIMIT\b)[^?])+?))?(?: LIMIT (\d+|\?))?$")
_KEY=re.compile(r'^(\w+)=\?$')
_TABLES=re.compile(r'\b(?:FROM|JOIN)\s+(\w+)',re.I); _COMMA=re.compile(r'\bFROM\s+\w+(?:\s+(?:AS\s+)?\w+)?\s*,',re.I); _WRITE=re.compile(r'^\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO)\s+(\w+)',re.I)
_SAVE=re.compile(r'^\s*(SAVEPOINT|RELEASE(?:\s+SAVEPOINT)?|ROLLBACK\s+TO(?:\s+SAVEPOINT)?)\s+(\w+)\s*$',re.I); _AGG=re.compile(r'\b(?:count|sum|max|min|avg|total)\s*\(',re.I); _CASCADES={'board_tasks','projects','tokens'}   # deleting there deletes elsewhere
_SHAPES={}

class _Got(list):
 """What a cursor gives of a SELECT that has been read."""
 rowcount=-1; lastrowid=None; description=None
 def __init__(self,rows): super().__init__(rows); self._at=0
 def fetchone(self):
  if self._at>=len(self): return None
  self._at+=1; return self[self._at-1]
 def fetchall(self): out=list.__getitem__(self,slice(self._at,None)); self._at=len(self); return out
 def fetchmany(self,size=1): out=list.__getitem__(self,slice(self._at,self._at+size)); self._at+=len(out); return out
 def __iter__(self):
  while self._at<len(self): self._at+=1; yield self[self._at-1]
 def __next__(self):
  if self._at>=len(self): raise StopIteration
  self._at+=1; return self[self._at-1]
 def close(self): pass

def _shape(sql):
 """For a question to one table with `column=?` in it: ([(which value it is, the column)], a function that writes the SQL that asks it for many ids of that column, the table, the
 limit per id, how many values its conditions take), else None."""
 got=_SHAPES.get(sql,0)
 if got!=0: return got
 m=_ONE.match(sql); out=None
 if m:
  once,cols,table,where,group,order,limit=m.groups(); conds=where.split(' AND '); at=0; keys=[]
  for i,x in enumerate(conds):
   if '?' in x:
    k=_KEY.match(x)
    if k: keys.append((at,k.group(1),i))
    at+=1
  if keys and (_AGG.search(cols) is None or group):
   def many(i,column,marks):
    w=' AND '.join([*conds[:i],f'{column} IN ({marks})',*conds[i+1:]])
    if order=='id DESC' and limit=='1' and not group and not once: w=f'id IN (SELECT max(id) FROM {table} WHERE {w} GROUP BY {column})'
    return f"SELECT {once or ''}{column} AS rs_key,{cols} FROM {table} WHERE {w}"+(f' GROUP BY {column},{group}' if group else '')+(f' ORDER BY {order}' if order else '')
   out=(keys,many,table.lower(),limit,at)
 if len(_SHAPES)<RS_LONGEST: _SHAPES[sql]=out
 return out

class ReadSets:
 def __init__(self,c): self._c=c; self._ids={}; self._sets={}; self._same={}; self._other={}; self._empty={}; self._points=[]
 def __getattr__(self,name): return getattr(self._c,name)
 def know(self,*groups):
  """Ids that will be asked about, each group of one kind (tasks, hand-offs, projects). What was read for an older group stays."""
  for g in groups:
   ids=dict.fromkeys(x for x in g if isinstance(x,str) and x and x not in self._ids)
   if ids:
    whole=tuple(ids)
    for x in ids: self._ids[x]=whole
  return self
 def forget(self,table=None):
  if table is None: self._sets.clear(); self._same.clear(); self._empty.clear(); return
  self._empty.pop(table,None)
  for kept in (self._sets,self._same):
   for k in [k for k,(tables,_) in kept.items() if table in tables]: del kept[k]
 def _set(self,shape,key,ids,args):
  at,column,i=key; got={}
  for k in range(0,len(ids),RS_PIECE):
   part=ids[k:k+RS_PIECE]; kind=None
   for r in self._c.execute(shape[1](i,column,','.join('?'*len(part))),(*args[:at],*part,*args[at+1:])):
    if kind is None: kind=_row_type(tuple(r.keys()[1:]))
    got.setdefault(r[0],[]).append(kind(tuple(r)[1:]))
  return got
 def _writes(self,table=None):
  """Something is written now, to this table or (None) it is not plain where."""
  for x in self._points: self._c.execute('SAVEPOINT '+x)
  self._points.clear(); self.forget(table)
 def execute(self,sql,parameters=()):
  if sql[:7]!='SELECT ':
   if sql.lstrip()[:4].upper() in ('SELE','WITH'): return self._c.execute(sql,parameters)
   p=_SAVE.match(sql)
   if p:
    what,name=p.group(1).upper(),p.group(2)
    if what=='SAVEPOINT': self._points.append(name); return _Got(())
    if name in self._points:   # nothing was written since: there is nothing to undo or to keep
     at=len(self._points)-1-self._points[::-1].index(name); del self._points[at+what.startswith('ROLLBACK'):]; return _Got(())
    self._points.clear()
    if what.startswith('ROLLBACK'): self.forget()
    return self._c.execute(sql,parameters)
   w=_WRITE.match(sql); self._writes(w.group(1).lower() if w and not (w.group(1).lower() in _CASCADES and sql.lstrip()[:6].upper()=='DELETE') else None)
   return self._c.execute(sql,parameters)
  args=tuple(parameters); shape=_shape(sql)
  if shape is not None and len(args)==shape[4]+(shape[3]=='?'):
   for key in shape[0]:
    x=args[key[0]]; ids=self._ids.get(x) if isinstance(x,str) else None
    if ids is None: continue
    rest=(*args[:key[0]],*args[key[0]+1:shape[4]]); k=(sql,key[0],ids,rest); kept=self._sets.get(k)
    if kept is None:
     if rest:   # the same question with ever other values beside the id is no question about many ids
      n=self._other[(sql,key[0])]=self._other.get((sql,key[0]),0)+1
      if n>RS_OTHERS: continue
     kept=self._sets[k]=((shape[2],),self._set(shape,key,ids,args[:shape[4]]))
    rows=kept[1].get(x,()); limit=args[-1] if shape[3]=='?' else shape[3]
    return _Got(rows if limit is None else rows[:int(limit)])
  k=(sql,args)
  try: kept=self._same.get(k)
  except TypeError: return self._c.execute(sql,parameters)
  if kept is None:
   tables=None if _COMMA.search(sql) else {t.lower() for t in _TABLES.findall(sql)}
   if not tables: return self._c.execute(sql,parameters)
   if args and self._nothing(sql,tables): return _Got(())
   kept=self._same[k]=(tables,self._c.execute(sql,parameters).fetchall())
  return _Got(kept[1])
 def _nothing(self,sql,tables):
  """Whether this is asked again and again of one table that has no rows."""
  if len(tables)!=1 or len(_TABLES.findall(sql))!=1 or _AGG.search(sql) or sql.upper().count('SELECT')!=1: return False
  n=self._other[sql]=self._other.get(sql,0)+1; t=next(iter(tables))
  if n>2 and t not in self._empty: self._empty[t]=self._c.execute(f'SELECT 1 FROM {t} LIMIT 1').fetchone() is None
  return n>2 and self._empty[t]
 def executemany(self,sql,seq): self._writes(); return self._c.executemany(sql,seq)
 def executescript(self,sql): self._writes(); return self._c.executescript(sql)
