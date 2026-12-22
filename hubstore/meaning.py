"""Search by meaning (hub 1.132.0, docs/meaning-search.md, static/js/meaning.js): memories, skills and project files found by what they are
about, even when the words differ ("the server restarts" finds a memory about "the hub reboots"). Word search stays as it was; meaning hits are
added after it, each marked match "meaning" with its similarity.

The model. A small static embedding model in the model2vec format (default minishlab/potion-base-8M, MIT licence, about 30 MB, 256 numbers
per text): a vocabulary (tokenizer.json, WordPiece), one row of numbers per word piece (model.safetensors) and config.json. A text's vector is
the mean of its word pieces' rows, scaled to length 1; two texts are as close as their vectors' dot product (cosine similarity). The hub reads
these files itself in plain Python: no new package, no outside AI service, nothing leaves the hub when it searches. safetensors and JSON hold
data only (no code runs when they load). Nothing happens until the owner turns it on in Settings, Skills and memories, Search by meaning:
"Get the model" downloads the three files from huggingface.co (the only call out, and only then), or "Use the files in the folder" takes
files put in DATA/meaning-model (AI_MEANING_MODEL_DIR) by hand on a hub that must not reach the internet. The SHA-256 of each file is kept
when it is taken, and checked every time the hub loads it, so files changed later are refused. AI_MEANING=0 turns it off whatever the setting.
Without the model, or with a model it cannot read, every search works as before by words.

What is kept. One vector per memory (project and hub-wide), per skill (its latest version: name, description, tags and the start of SKILL.md)
and per part of each current project file the full-text index holds (UTF-8, up to 512 KiB; the first MEANING_FILE_PARTS parts of about
MEANING_PART_CHARS characters, by lines), in the new table meaning_vectors, 256 bytes each (numbers rounded to whole steps of 1/127). A
vector is worked out from the text and cannot give the text back word for word, but it says what the text is about: it is kept like the
text itself (it goes with the database and its backups) and is removed when the text is. A background thread (hubweb/maintenance.py) keeps
them up to date; a search also catches up on memories and skills changed a moment ago. Plain SQL that runs on SQLite and PostgreSQL."""
import array, hashlib, json, math, operator, os, re, struct, threading, time, unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from hubstore.db import connect
from hubstore.settings import DATA

MEANING_DEFAULT_MODEL='minishlab/potion-base-8M'
MEANING_DEFAULT_REVISION='main'
MEANING_FILES=('config.json','tokenizer.json','model.safetensors')
MEANING_FILE_MAX={'config.json':1024*1024,'tokenizer.json':64*1024*1024,'model.safetensors':512*1024*1024}
MEANING_MIN=0.45            # default similarity a meaning hit needs (0 to 1); the owner changes it in the panel
MEANING_TOKENS=512          # word pieces read from one text, as the model's own tokenizer does
MEANING_PART_CHARS=1200     # a file is read in parts of about this many characters, cut at line ends
MEANING_FILE_PARTS=8        # and at most this many parts per file
MEANING_FILE_ROWS=40000     # file parts kept in all; past it, files wait (the status says how many)
MEANING_STEP_SECONDS=20     # one background step works this long at most, then lets the database rest
MEANING_INLINE=40           # memories or skills a search embeds itself when the background has not yet
MEANING_KINDS=('memory','skill','file')
MEANING_SKIP=re.compile(r'(^|/)(node_modules|vendor|dist|build|\.git|__pycache__|\.venv|venv)/|(\.min\.(js|css)|\.map|\.lock|-lock\.json|\.svg|\.csv|\.tsv)$',re.I)
MEANING_REPO=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$')
MEANING_REV=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
MEANING_HOSTS=('huggingface.co','hf.co')   # the download and the redirects it follows stay on these (and their subdomains)

with connect() as c:
 c.executescript('''CREATE TABLE IF NOT EXISTS meaning_vectors(kind TEXT NOT NULL,scope TEXT NOT NULL,key TEXT NOT NULL,part INTEGER NOT NULL,
 digest TEXT NOT NULL,model TEXT NOT NULL,at REAL NOT NULL,vec BLOB NOT NULL,PRIMARY KEY(kind,scope,key,part));''')

def _mn_meta(c,key,default=''):
 r=c.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
 return r[0] if r else default
def _mn_meta_set(c,key,value): c.execute('INSERT INTO meta VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
def meaning_folder():
 """Where the model's files live: AI_MEANING_MODEL_DIR, or DATA/meaning-model."""
 return Path(os.environ.get('AI_MEANING_MODEL_DIR','').strip() or (DATA/'meaning-model'))
def _mn_allowed(): return os.environ.get('AI_MEANING','').strip()!='0'

# ---- the tokenizer: WordPiece, as tokenizer.json describes it (the BERT family that model2vec models use) ------------------------------------
def _mn_punct(ch):
 o=ord(ch)
 return 33<=o<=47 or 58<=o<=64 or 91<=o<=96 or 123<=o<=126 or unicodedata.category(ch).startswith('P')
def _mn_cjk(o):
 return (0x4E00<=o<=0x9FFF or 0x3400<=o<=0x4DBF or 0x20000<=o<=0x2A6DF or 0x2A700<=o<=0x2B73F or 0x2B740<=o<=0x2B81F or 0x2B820<=o<=0x2CEAF
  or 0xF900<=o<=0xFAFF or 0x2F800<=o<=0x2FA1F)
def _mn_strip_accents(text): return ''.join(ch for ch in unicodedata.normalize('NFD',text) if unicodedata.category(ch)!='Mn')
class MeaningError(Exception):
 """The model's files are missing, changed or in a form this hub cannot read: the message says which (word search goes on)."""

class _Tokenizer:
 def __init__(self,spec):
  model=spec.get('model') or {}
  if model.get('type')!='WordPiece': raise MeaningError(f"tokenizer.json uses {model.get('type') or 'an unknown'} word pieces; this hub reads WordPiece (BERT-style) models")
  self.vocab={str(k):int(v) for k,v in (model.get('vocab') or {}).items()}
  if not self.vocab: raise MeaningError('tokenizer.json has no vocabulary')
  self.unk=self.vocab.get(model.get('unk_token') or '[UNK]')
  self.prefix=model.get('continuing_subword_prefix') or '##'
  self.max_chars=int(model.get('max_input_chars_per_word') or 100)
  self.steps=self._normalizers(spec.get('normalizer'))
  self.split=self._pre(spec.get('pre_tokenizer'))
 def _normalizers(self,n):
  if not n: return []
  kind=n.get('type')
  if kind=='Sequence': return [s for part in n.get('normalizers') or [] for s in self._normalizers(part)]
  if kind=='BertNormalizer':
   lower=n.get('lowercase',True); strip=n.get('strip_accents'); strip=lower if strip is None else strip; out=[]
   if n.get('clean_text',True): out.append(self._clean)
   if n.get('handle_chinese_chars',True): out.append(lambda t: ''.join(f' {ch} ' if _mn_cjk(ord(ch)) else ch for ch in t))
   if strip: out.append(_mn_strip_accents)
   if lower: out.append(str.lower)
   return out
  if kind=='Lowercase': return [str.lower]
  if kind=='StripAccents': return [_mn_strip_accents]
  if kind in ('NFD','NFC','NFKD','NFKC'): return [lambda t,f=kind: unicodedata.normalize(f,t)]
  if kind=='Strip': return [str.strip]
  raise MeaningError(f'tokenizer.json uses a {kind} normalizer, which this hub does not read')
 @staticmethod
 def _clean(text):
  out=[]
  for ch in text:
   o=ord(ch)
   if o==0 or o==0xFFFD: continue
   if ch in '\t\n\r' or unicodedata.category(ch)=='Zs': out.append(' '); continue
   if unicodedata.category(ch) in ('Cc','Cf'): continue
   out.append(ch)
  return ''.join(out)
 def _pre(self,p):
  kind=(p or {}).get('type')
  if kind in (None,'BertPreTokenizer'): return self._bert_split
  if kind=='WhitespaceSplit': return lambda t: t.split()
  if kind=='Whitespace': return lambda t: re.findall(r'\w+|[^\w\s]+',t)
  if kind=='Sequence':
   parts=[self._pre(x) for x in p.get('pretokenizers') or []]
   def run(t):
    pieces=[t]
    for f in parts: pieces=[w for piece in pieces for w in f(piece)]
    return pieces
   return run
  raise MeaningError(f'tokenizer.json uses a {kind} pre-tokenizer, which this hub does not read')
 @staticmethod
 def _bert_split(text):
  out=[]
  for word in text.split():
   cur=''
   for ch in word:
    if _mn_punct(ch):
     if cur: out.append(cur); cur=''
     out.append(ch)
    else: cur+=ch
   if cur: out.append(cur)
  return out
 def ids(self,text,limit=MEANING_TOKENS):
  """Word-piece ids of a text, without unknown pieces (as model2vec drops them), at most `limit`."""
  for step in self.steps: text=step(text)
  out=[]; vocab=self.vocab; prefix=self.prefix
  for word in self.split(text):
   if len(word)>self.max_chars: continue
   start=0; pieces=[]
   while start<len(word):
    end=len(word); found=None
    while start<end:
     piece=word[start:end] if start==0 else prefix+word[start:end]
     if piece in vocab: found=vocab[piece]; break
     end-=1
    if found is None: pieces=None; break
    pieces.append(found); start=end
   if pieces: out.extend(p for p in pieces if p!=self.unk)
   if len(out)>=limit: return out[:limit]
  return out

# ---- the vectors: safetensors, read without the safetensors package ---------------------------------------------------------------------
def _mn_tensors(path):
 """The tensors of a .safetensors file as {name: (shape, array of floats)}; F32, F16, BF16, I8 and I32/I64 (for a mapping) are read."""
 raw=Path(path).read_bytes()
 if len(raw)<8: raise MeaningError('model.safetensors is too short')
 size=struct.unpack('<Q',raw[:8])[0]
 if size>len(raw)-8 or size>100*1024*1024: raise MeaningError('model.safetensors has a broken header')
 try: head=json.loads(raw[8:8+size])
 except ValueError: raise MeaningError('model.safetensors has a broken header') from None
 base=8+size; out={}
 for name,t in head.items():
  if name=='__metadata__': continue
  a,b=t['data_offsets']; data=memoryview(raw)[base+a:base+b]; dtype=t['dtype']; shape=t['shape']
  if a<0 or b>len(raw)-base or a>b: raise MeaningError(f'model.safetensors: {name} lies outside the file')
  if dtype=='F32': vals=array.array('f'); vals.frombytes(data);
  elif dtype=='F16': vals=array.array('f',data.cast('e'))
  elif dtype=='BF16': vals=array.array('f'); vals.frombytes(b''.join(b'\x00\x00'+bytes(data[i:i+2]) for i in range(0,len(data),2)))
  elif dtype=='I8': vals=array.array('f',array.array('b',bytes(data)))
  elif dtype in ('I32','I64'): vals=array.array('q' if dtype=='I64' else 'i'); vals.frombytes(data)
  else: raise MeaningError(f'model.safetensors: {name} is {dtype}, which this hub does not read')
  if math.prod(shape)!=len(vals): raise MeaningError(f'model.safetensors: {name} does not hold the numbers its shape says')
  out[name]=(shape,vals)
 return out

class MeaningModel:
 """A loaded model: embed(text) gives a unit-length list of floats, or None when the text has no known word piece."""
 def __init__(self,folder):
  folder=Path(folder)
  try:
   config=json.loads((folder/'config.json').read_text(encoding='utf-8')) if (folder/'config.json').exists() else {}
   spec=json.loads((folder/'tokenizer.json').read_text(encoding='utf-8'))
  except (OSError,ValueError) as e: raise MeaningError(f'Could not read the model files: {e.__class__.__name__}') from None
  self.tokenizer=_Tokenizer(spec)
  tensors=_mn_tensors(folder/'model.safetensors')
  name='embeddings' if 'embeddings' in tensors else next((n for n,(s,_) in tensors.items() if len(s)==2),None)
  if not name: raise MeaningError('model.safetensors holds no table of vectors')
  shape,self.table=tensors[name]
  if len(shape)!=2 or not 8<=shape[1]<=4096: raise MeaningError('model.safetensors: the table of vectors has an unexpected shape')
  self.rows,self.dims=shape
  self.weights=tensors['weights'][1] if 'weights' in tensors else None
  self.mapping=tensors['mapping'][1] if 'mapping' in tensors else None
  self.normalize=config.get('normalize',True) is not False
  top=max(self.tokenizer.vocab.values())
  if self.mapping is None and top>=self.rows and len(self.tokenizer.vocab)>self.rows: raise MeaningError('The vocabulary is larger than the table of vectors')
 def _row(self,i):
  if self.mapping is not None:
   if i>=len(self.mapping): return None
   i=int(self.mapping[i])
  if i<0 or i>=self.rows: return None
  d=self.dims; return self.table[i*d:(i+1)*d]
 def embed(self,text):
  ids=self.tokenizer.ids(str(text or ''))
  if not ids: return None
  acc=[0.0]*self.dims; n=0
  for i in ids:
   row=self._row(i)
   if row is None: continue
   w=float(self.weights[i]) if self.weights is not None and i<len(self.weights) else 1.0
   acc=[a+b*w for a,b in zip(acc,row)] if w!=1.0 else list(map(operator.add,acc,row)); n+=1
  if not n: return None
  acc=[a/n for a in acc]
  norm=math.sqrt(sum(a*a for a in acc))
  if norm<=1e-12: return None
  return [a/norm for a in acc]   # model2vec scales to length 1 when config says normalize; similarity needs it either way

_MN_LOCK=threading.RLock()
_MN_MODEL={}    # {'key': (folder, digests), 'model': MeaningModel} or {'key':..., 'error': text}
_MN_CACHE={}    # kind -> (stamp, [(scope, key, part, array of floats)])
_MN_DOWNLOAD={'state':'idle'}

def _mn_digest(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for chunk in iter(lambda: f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()
def _mn_info(c):
 try: return json.loads(_mn_meta(c,'meaning_model') or '{}')
 except ValueError: return {}
def _mn_load(info):
 """The model the settings name, loaded once per process and checked against the SHA-256 of each file taken. Raises MeaningError."""
 files=info.get('files') or {}
 if not files: raise MeaningError('No model yet: get it, or put its files in the folder and use them')
 folder=meaning_folder(); key=(str(folder),tuple(sorted(files.items())))
 with _MN_LOCK:
  if _MN_MODEL.get('key')==key:
   if 'model' in _MN_MODEL: return _MN_MODEL['model']
   raise MeaningError(_MN_MODEL['error'])
  try:
   for name,want in files.items():
    p=folder/name
    if not p.is_file(): raise MeaningError(f'{name} is missing from the model folder')
    if _mn_digest(p)!=want: raise MeaningError(f'{name} changed since it was taken (its SHA-256 differs); get the model again or use the folder again')
   model=MeaningModel(folder)
   if model.embed('the hub keeps shared projects') is None: raise MeaningError('The model gave no vector for a plain English sentence')
  except MeaningError as e:
   _MN_MODEL.clear(); _MN_MODEL.update(key=key,error=str(e)); raise
  except Exception as e:
   _MN_MODEL.clear(); _MN_MODEL.update(key=key,error=f'Could not load the model: {e.__class__.__name__}'); raise MeaningError(_MN_MODEL['error']) from None
  _MN_MODEL.clear(); _MN_MODEL.update(key=key,model=model); _MN_CACHE.clear()
  return model
def meaning_model():
 """The loaded model when search by meaning is on and its model loads; None otherwise (word search alone)."""
 if not _mn_allowed(): return None
 try:
  with connect() as c:
   if _mn_meta(c,'meaning_on')!='1': return None
   info=_mn_info(c)
  return _mn_load(info)
 except MeaningError: return None
def _mn_min(c):
 try: return min(0.95,max(0.05,float(_mn_meta(c,'meaning_min') or MEANING_MIN)))
 except ValueError: return MEANING_MIN
def _mn_model_id(info): return f"{info.get('id','')}@{info.get('revision','')}:{(info.get('files') or {}).get('model.safetensors','')[:12]}"

# ---- vectors in the table ----------------------------------------------------------------------------------------------------------------
def _mn_pack(vec): return bytes(array.array('b',[max(-127,min(127,round(v*127))) for v in vec]))
def _mn_unpack(blob):
 v=array.array('b',bytes(blob)); norm=math.sqrt(sum(x*x for x in v)) or 1.0
 return array.array('f',[x/norm for x in v])
def _mn_text_digest(text): return hashlib.sha256(text.encode('utf-8','replace')).hexdigest()[:24]
def _mn_parts(body):
 """A file's text in parts of about MEANING_PART_CHARS characters, cut at line ends, at most MEANING_FILE_PARTS."""
 parts=[]; cur=''
 for line in body.splitlines(keepends=True):
  while len(line)>MEANING_PART_CHARS*2:
   if cur: parts.append(cur); cur=''
   parts.append(line[:MEANING_PART_CHARS]); line=line[MEANING_PART_CHARS:]
   if len(parts)>=MEANING_FILE_PARTS: return parts
  if len(cur)+len(line)>MEANING_PART_CHARS and cur.strip():
   parts.append(cur); cur=''
   if len(parts)>=MEANING_FILE_PARTS: return parts
  cur+=line
 if cur.strip() and len(parts)<MEANING_FILE_PARTS: parts.append(cur)
 return [p for p in parts if p.strip()]
def _mn_memory_texts(c,scopes=None):
 """{(scope, name): text} for memories: scope '*' is hub-wide, otherwise the project id."""
 out={}
 if scopes is None or '*' in scopes:
  for r in c.execute('SELECT name,body FROM hub_memories'): out[('*',r['name'])]=r['name']+'\n'+r['body']
 projects=None if scopes is None else [s for s in scopes if s!='*']
 if projects is None:
  for r in c.execute('SELECT project,name,body FROM memories'): out[(r['project'],r['name'])]=r['name']+'\n'+r['body']
 else:
  for p in projects:
   for r in c.execute('SELECT name,body FROM memories WHERE project=?',(p,)): out[(p,r['name'])]=r['name']+'\n'+r['body']
 return out
def _mn_skill_texts(c):
 out={}
 for r in c.execute('SELECT s.name,s.description,v.files,t.tags FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest LEFT JOIN skill_tags t ON t.name=s.name'):
  tags=' '.join(json.loads(r['tags'])) if r['tags'] else ''
  body=json.loads(r['files']).get('SKILL.md','')
  out[('',r['name'])]=f"{r['name']}\n{r['description']}\n{tags}\n{body[:2000]}"
 return out
def _mn_sync_small(model,mid,kind,texts,limit=None,remove_scopes=None):
 """Embed the memories or skills whose text changed (at most `limit`), and drop vectors whose memory or skill is gone. Returns how many it embedded
 and whether more wait."""
 with connect() as c:
  if remove_scopes is None: have={(r['scope'],r['key']):(r['digest'],r['model']) for r in c.execute('SELECT scope,key,digest,model FROM meaning_vectors WHERE kind=?',(kind,))}
  else:
   have={}
   for s in remove_scopes:
    for r in c.execute('SELECT scope,key,digest,model FROM meaning_vectors WHERE kind=? AND scope=?',(kind,s)): have[(r['scope'],r['key'])]=(r['digest'],r['model'])
 want=[(k,t,_mn_text_digest(t)) for k,t in texts.items()]
 todo=[(k,t,d) for k,t,d in want if have.get(k)!=(d,mid)]
 gone=[k for k in have if k not in texts]
 more=limit is not None and len(todo)>limit
 if limit is not None: todo=todo[:limit]
 rows=[]
 for (scope,key),text,d in todo:
  vec=model.embed(text)
  rows.append((kind,scope,key,0,d,mid,time.time(),_mn_pack(vec) if vec else b''))
 if rows or gone:
  with connect() as c:
   for scope,key in gone: c.execute('DELETE FROM meaning_vectors WHERE kind=? AND scope=? AND key=?',(kind,scope,key))
   for r in rows:
    c.execute('INSERT INTO meaning_vectors VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(kind,scope,key,part) DO UPDATE SET digest=excluded.digest,model=excluded.model,at=excluded.at,vec=excluded.vec',r)
 return len(rows),more
def _mn_sync_files(model,mid,deadline):
 """Embed the parts of current project files that changed, until `deadline`; drop the parts of files that are gone. Returns (embedded, more, waiting)."""
 with connect() as c:
  current={(r['project'],r['path']):r['hash'] for r in c.execute('SELECT project,path,hash FROM search_files')}
  have={(r['scope'],r['key']):(r['digest'],r['model']) for r in c.execute('SELECT scope,key,digest,model FROM meaning_vectors WHERE kind=? AND part=0',('file',))}
  rows_now=c.execute("SELECT count(*) FROM meaning_vectors WHERE kind='file'").fetchone()[0]
 gone={k for k in have if current.get(k)!=have[k][0] or have[k][1]!=mid}
 if gone:
  with connect() as c:
   for scope,key in gone: c.execute("DELETE FROM meaning_vectors WHERE kind='file' AND scope=? AND key=?",(scope,key))
  rows_now=None
 todo=sorted(k for k,h in current.items() if (k not in have or k in gone) and not MEANING_SKIP.search(k[1]))
 if rows_now is None:
  with connect() as c: rows_now=c.execute("SELECT count(*) FROM meaning_vectors WHERE kind='file'").fetchone()[0]
 done=0; batch=[]
 def flush():
  if not batch: return
  with connect() as c:
   for r in batch:
    c.execute('INSERT INTO meaning_vectors VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(kind,scope,key,part) DO UPDATE SET digest=excluded.digest,model=excluded.model,at=excluded.at,vec=excluded.vec',r)
  batch.clear()
 waiting=0
 for i,(project_id,path) in enumerate(todo):
  if time.time()>deadline or rows_now>=MEANING_FILE_ROWS: waiting=len(todo)-i; break
  with connect() as c:
   r=c.execute('SELECT hash,body FROM search_files WHERE project=? AND path=?',(project_id,path)).fetchone()
  if not r: continue
  parts=_mn_parts(r['body']) or ['']
  for n,part in enumerate(parts):
   vec=model.embed(path+'\n'+part) if part else model.embed(path)
   batch.append(('file',project_id,path,n,r['hash'],mid,time.time(),_mn_pack(vec) if vec else b''))
  rows_now+=len(parts); done+=1
  if len(batch)>=64: flush()
 flush()
 return done,waiting>0,waiting
def meaning_index_step(seconds=MEANING_STEP_SECONDS):
 """One round of keeping the vectors up to date (the background thread calls it; so do the tests). Returns what it did, or None when off."""
 model=meaning_model()
 if model is None: return None
 with connect() as c: info=_mn_info(c); mid=_mn_model_id(info)
 with connect() as c:   # a new model: vectors of another model do not compare with its own
  c.execute('DELETE FROM meaning_vectors WHERE model<>?',(mid,))
 started=time.time(); deadline=started+max(1,seconds)
 with connect() as c: mem=_mn_memory_texts(c); sk=_mn_skill_texts(c)
 a,more_a=_mn_sync_small(model,mid,'memory',mem); b,more_b=_mn_sync_small(model,mid,'skill',sk)
 f,more_f,waiting=_mn_sync_files(model,mid,deadline)
 out=dict(at=time.time(),seconds=round(time.time()-started,2),memories=a,skills=b,files=f,more=bool(more_a or more_b or more_f),waiting_files=waiting)
 with connect() as c: _mn_meta_set(c,'meaning_last',json.dumps(out))
 return out

def _mn_rows(c,kind):
 stamp=tuple(c.execute('SELECT count(*),max(at) FROM meaning_vectors WHERE kind=?',(kind,)).fetchone())
 hit=_MN_CACHE.get(kind)
 if hit and hit[0]==stamp: return hit[1]
 rows=[(r['scope'],r['key'],r['part'],_mn_unpack(r['vec'])) for r in c.execute('SELECT scope,key,part,vec FROM meaning_vectors WHERE kind=?',(kind,)) if r['vec']]
 _MN_CACHE[kind]=(stamp,rows)
 return rows
def meaning_catch_up(kind,scopes=None):
 """Embed memories or skills changed a moment ago (at most MEANING_INLINE), so a search right after a save finds them. Call it outside an open
 database transaction: it writes. Does nothing when search by meaning is off."""
 if kind not in ('memory','skill'): return
 model=meaning_model()
 if model is None: return
 try:
  with connect() as c:
   mid=_mn_model_id(_mn_info(c)); texts=_mn_memory_texts(c,scopes) if kind=='memory' else _mn_skill_texts(c)
  _mn_sync_small(model,mid,kind,texts,MEANING_INLINE,remove_scopes=None if scopes is None or kind!='memory' else list(scopes))
 except Exception: pass   # a busy database: the background thread catches up
def meaning_part(project_id,path,part):
 """The text of one part of a current file, as it was cut for its vector ('' when the file or part is gone)."""
 with connect() as c: r=c.execute('SELECT body FROM search_files WHERE project=? AND path=?',(project_id,path)).fetchone()
 parts=_mn_parts(r['body']) if r else []
 return parts[part] if 0<=part<len(parts) else ''
def meaning_hits(kind,query,scopes=None,limit=20,min_similarity=None):
 """Meaning hits of one kind for a query, best first: [(scope, key, part, similarity)], one per key (its best part), at or above the hub's
 threshold. scopes limits memories ('*' hub-wide, or project ids) and files (project ids); None means every scope. [] when search by meaning is
 off, has no model, or the query has no known word."""
 if kind not in MEANING_KINDS or not str(query or '').strip(): return []
 model=meaning_model()
 if model is None: return []
 q=model.embed(query)
 if q is None: return []
 with connect() as c: floor=_mn_min(c) if min_similarity is None else float(min_similarity)
 qv=array.array('f',q); allowed=None if scopes is None else set(scopes)
 with connect() as c: rows=_mn_rows(c,kind)
 best={}
 for scope,key,part,vec in rows:
  if allowed is not None and scope not in allowed: continue
  if len(vec)!=len(qv): continue
  s=sum(map(operator.mul,qv,vec))
  if s>=floor and s>best.get((scope,key),(None,-2))[1]: best[(scope,key)]=(part,s)
 out=sorted(((scope,key,part,round(s,4)) for (scope,key),(part,s) in best.items()),key=lambda x:-x[3])
 return out[:max(1,int(limit))]

# ---- the panel's operations (owner; status for every admin role that reads) -----------------------------------------------------------------
def meaning_status():
 """Admin (portal): search by meaning: on or off, the model (name, where it came from, SHA-256 of its files, size of its vectors), whether it
 loads, how many memories, skills and file parts have vectors and how many wait, the similarity threshold, a download under way, the folder."""
 with connect() as c:
  on=_mn_meta(c,'meaning_on')=='1'; info=_mn_info(c); floor=_mn_min(c)
  try: last=json.loads(_mn_meta(c,'meaning_last') or 'null')
  except ValueError: last=None
  counts={k:c.execute('SELECT count(*) FROM (SELECT DISTINCT scope,key FROM meaning_vectors WHERE kind=?) x',(k,)).fetchone()[0] for k in MEANING_KINDS}
  parts=c.execute("SELECT count(*) FROM meaning_vectors WHERE kind='file'").fetchone()[0]
  totals=dict(memory=c.execute('SELECT count(*) FROM hub_memories').fetchone()[0]+c.execute('SELECT count(*) FROM memories').fetchone()[0],
   skill=c.execute('SELECT count(*) FROM skills').fetchone()[0],file=c.execute('SELECT count(*) FROM search_files').fetchone()[0])
 error=''; ready=False; dims=None; vocab=None
 if not _mn_allowed(): error='Turned off on this hub (AI_MEANING=0)'
 elif info.get('files'):
  try: m=_mn_load(info); ready=on; dims=m.dims; vocab=len(m.tokenizer.vocab)
  except MeaningError as e: error=str(e)
 folder=meaning_folder()
 present={n:(folder/n).is_file() for n in MEANING_FILES}
 return dict(on=on,ready=ready,error=error,allowed=_mn_allowed(),min_similarity=floor,default_model=MEANING_DEFAULT_MODEL,
  model=dict(info,dims=dims,vocab=vocab) if info else None,folder=str(folder),folder_files=present,counts=counts,file_parts=parts,totals=totals,
  last=last,download=dict(_MN_DOWNLOAD))
def meaning_settings_set(on: bool | None=None,min_similarity: float | None=None):
 """Owner: turn search by meaning on or off, and set the similarity a meaning hit needs (0.05 to 0.95; higher finds fewer, closer hits).
 Turning it on needs a model (meaning_model_get). Turning it off keeps the vectors; meaning_reindex clears them."""
 if on is not None and not isinstance(on,bool): raise ValueError('on must be true or false')
 with connect() as c:
  if on:
   info=_mn_info(c)
   if not info.get('files'): raise ValueError('Get the model first (or put its files in the folder and use them)')
  if min_similarity is not None:
   if isinstance(min_similarity,bool) or not isinstance(min_similarity,(int,float)) or not 0.05<=float(min_similarity)<=0.95: raise ValueError('min_similarity must be between 0.05 and 0.95')
   _mn_meta_set(c,'meaning_min',round(float(min_similarity),3))
  if on is not None: _mn_meta_set(c,'meaning_on','1' if on else '')
 if on:
  with connect() as c: info=_mn_info(c)
  try: _mn_load(info)
  except MeaningError as e:
   with connect() as c: _mn_meta_set(c,'meaning_on','')
   raise ValueError(f'The model does not load, so search by meaning stays off: {e}') from None
 return meaning_status()
def meaning_reindex():
 """Owner: drop every vector so the background works them all out again (after changing the model's files, or to start clean)."""
 with connect() as c: n=c.execute('DELETE FROM meaning_vectors').rowcount
 _MN_CACHE.clear()
 return dict(removed=n)
def meaning_try(query: str,limit: int=8):
 """Admin (portal): what search by meaning finds for a query in memories, skills and files, with similarity, to judge the threshold. Lists
 the hits at or above 0.05 so the threshold can be compared; `over` says which reach the hub's threshold."""
 if not isinstance(query,str) or not query.strip(): raise ValueError('Type something to search for')
 limit=max(1,min(int(limit),25))
 if meaning_model() is None: raise ValueError('Search by meaning is off or has no model that loads')
 with connect() as c: floor=_mn_min(c)
 out={}
 for kind in MEANING_KINDS:
  meaning_catch_up(kind)
  out[kind]=[dict(scope=s,key=k,part=p,similarity=v,over=v>=floor) for s,k,p,v in meaning_hits(kind,query[:2000],None,limit,0.05)]
 return dict(query=query[:2000],min_similarity=floor,hits=out)

def _mn_host_ok(host):
 host=(host or '').lower().rstrip('.')
 return any(host==h or host.endswith('.'+h) for h in MEANING_HOSTS)
def _mn_http_get(url,dest,cap):
 """Fetch one https file into dest (at most cap bytes), following up to 5 redirects that stay on huggingface.co or hf.co. Each address is
 looked up and checked as an event webhook's is (never this computer or a private address). The tests replace this."""
 from hubstore.webhooks import _PinnedHTTPS, _wh_address
 for _ in range(6):
  u=urlsplit(url)
  if u.scheme!='https' or not _mn_host_ok(u.hostname): raise MeaningError(f'Refused to fetch from {u.hostname or "?"}: only huggingface.co is used')
  ip=_wh_address(u.hostname,u.port or 443,False)
  conn=_PinnedHTTPS(u.hostname,ip,u.port or 443,60)
  try:
   conn.request('GET',(u.path or '/')+('?'+u.query if u.query else ''),headers={'User-Agent':'AI-Hub-Meaning-Search/1'})
   r=conn.getresponse()
   if r.status in (301,302,303,307,308):
    url=urljoin(url,r.getheader('Location') or ''); r.read(65536); continue
   if r.status!=200: raise MeaningError(f'{u.hostname} answered {r.status}')
   got=0
   with open(dest,'wb') as f:
    while True:
     chunk=r.read(1024*1024)
     if not chunk: break
     got+=len(chunk)
     if got>cap: raise MeaningError(f'{Path(dest).name.removesuffix(".part")} is larger than the hub accepts')
     f.write(chunk); _MN_DOWNLOAD['bytes']=_MN_DOWNLOAD.get('bytes',0)+len(chunk)
   return got
  except OSError as e: raise MeaningError(f'Could not reach {u.hostname}: {e.__class__.__name__}') from None
  finally: conn.close()
 raise MeaningError('Too many redirects')
def _mn_take(folder,source,repo,revision):
 """Check the files in the folder load as a model, then keep their SHA-256 as the model the hub uses."""
 files={}
 for n in MEANING_FILES:
  p=folder/n
  if not p.is_file():
   if n=='config.json': continue
   raise MeaningError(f'{n} is missing from {folder}')
  if p.stat().st_size>MEANING_FILE_MAX[n]: raise MeaningError(f'{n} is larger than the hub accepts')
  files[n]=_mn_digest(p)
 model=MeaningModel(folder)
 if model.embed('the hub keeps shared projects') is None: raise MeaningError('The model gave no vector for a plain English sentence')
 info=dict(id=repo,revision=revision,source=source,files=files,at=time.time(),dims=model.dims)
 with connect() as c: _mn_meta_set(c,'meaning_model',json.dumps(info))
 with _MN_LOCK: _MN_MODEL.clear(); _MN_CACHE.clear()
 return info
def _mn_download(repo,revision):
 folder=meaning_folder()
 try:
  folder.mkdir(parents=True,exist_ok=True)
  for n in MEANING_FILES:
   _MN_DOWNLOAD['file']=n
   tmp=folder/(n+'.part')
   _mn_http_get(f'https://huggingface.co/{repo}/resolve/{revision}/{n}',tmp,MEANING_FILE_MAX[n])
  for n in MEANING_FILES: os.replace(folder/(n+'.part'),folder/n)
  info=_mn_take(folder,'download',repo,revision)
  _MN_DOWNLOAD.update(state='done',at=time.time(),files=info['files'],file='')
 except Exception as e:
  msg=str(e) if isinstance(e,(MeaningError,ValueError)) else f'The download failed: {e.__class__.__name__}'
  _MN_DOWNLOAD.update(state='failed',error=msg,at=time.time(),file='')
  for n in MEANING_FILES:
   try: (folder/(n+'.part')).unlink()
   except OSError: pass
def meaning_model_get(source: str='download',model: str='',revision: str=''):
 """Owner: take the model. source "download" fetches config.json, tokenizer.json and model.safetensors of `model` (a Hugging Face model in
 the model2vec format, default minishlab/potion-base-8M, about 30 MB) at `revision` (default main) from huggingface.co in the background
 (meaning_status shows how it goes); source "folder" uses the files already in the model folder (for a hub that must not reach the internet).
 Either way the files are checked to load as a model and their SHA-256 are kept; the hub refuses them later if they change."""
 from hubstore import demo
 if source not in ('download','folder'): raise ValueError('source must be download or folder')
 repo=(model or MEANING_DEFAULT_MODEL).strip(); rev=(revision or MEANING_DEFAULT_REVISION).strip()
 if not MEANING_REPO.match(repo) or '..' in repo: raise ValueError('model must be a Hugging Face name like owner/name')
 if not MEANING_REV.match(rev) or '..' in rev: raise ValueError('revision must be a branch, tag or commit name')
 if source=='folder':
  try: info=_mn_take(meaning_folder(),'folder',repo if model else 'own files','')
  except MeaningError as e: raise ValueError(str(e)) from None
  except OSError as e: raise ValueError(f'Could not read the folder: {e.__class__.__name__}') from None
  return dict(taken=True,model=info)
 if demo.on(): raise ValueError(demo.REFUSED)
 with _MN_LOCK:
  if _MN_DOWNLOAD.get('state')=='running': raise ValueError('A download is already under way')
  _MN_DOWNLOAD.clear(); _MN_DOWNLOAD.update(state='running',model=repo,revision=rev,started=time.time(),bytes=0)
 threading.Thread(target=_mn_download,args=(repo,rev),daemon=True,name='aihub-meaning-download').start()
 return dict(started=True,model=repo,revision=rev)

# ---- brief_me: project files that may matter to the task (only with search by meaning on) --------------------------------------------------
def _mn_brief_files(c,project_id,q,item_max):
 from hubstore.briefing import brief_task
 task=brief_task()
 if not project_id or not task.strip(): return []
 items=[]
 for scope,path,part,sim in meaning_hits('file',task,[project_id],8):
  text=' '.join(meaning_part(scope,path,part).split())
  items.append(dict(title=path+(f' (part {part+1})' if part else ''),text=text[:min(400,item_max)],ref=f'read_file {path}',score=sim))
 return items
from hubstore.briefing import register_source
register_source('files','Project files that may matter (read_file to open one)',0.15,_mn_brief_files)
