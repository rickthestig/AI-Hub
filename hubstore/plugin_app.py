"""Plugins with screens of their own (hub 1.310.0; docs/plugin-api.md, docs/plugin-threat-model.md): the part `app` of plugin.json, the permissions
it asks for, the plugin's files, and its third-party parts. hubstore/plugins.py keeps the plugins; what a screen may do is hubstore/plugin_calls.py's;
the files are served by hubweb/plugin_web.py.

- A plugin's code never runs on the hub. Its files are kept here and shown in a frame of the browser that has no rights: another origin than the
  hub's, no cookies, no storage, no address to reach but the plugin's own files (and the sites an owner approved by name).
- Every right is a permission of its own, and one with a reach carries it in its name: files_read[*.pdf,notes/]. So a version that reaches further asks
  for another permission, and waits for an owner like any new one (_pl_perms, _pl_safe). A version with other files never goes in by itself.
- Parts: a large library someone else wrote is not copied into the plugin. plugin.json names its address, its SHA-256 and the files wanted; the hub
  fetches it when an owner presses the button, from two hosts alone (PA_PART_HOSTS), and keeps nothing whose SHA-256 differs.
- The address of a plugin's files holds a token worked out from a secret of this hub, the plugin, its files and the day: it is given to signed-in
  people who may open a screen, opens files of the plugin and nothing else, and ends within two days, with a new version, or when the plugin is off.

New tables only; plain SQL (SQLite and PostgreSQL). A plugin that comes with the hub (builtin/plugins/<id>) is read from its folder."""
import base64, gzip, hashlib, hmac, io, json, lzma, re, secrets, tarfile, threading, time, zipfile, zlib
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.identity import ORIGIN

PA_API=1
PA_SINCE='1.310.0'
PA_SCREENS=4; PA_OPENS=8; PA_PATTERNS=20; PA_COLLECTIONS=12; PA_SITES=5; PA_PARTS=4
PA_FILES_MAX=400; PA_ZIP_MAX=8*1024*1024; PA_UNPACKED_MAX=24*1024*1024; PA_FILE_MAX=8*1024*1024
PA_PART_MAX=24*1024*1024; PA_PART_UNPACKED=24*1024*1024; PA_PART_FILES=600; PA_PART_READ=128*1024*1024; PA_PART_MEMBERS=20000   # what is read of a part's archive at most, and how many entries
PA_BROKEN=(zipfile.BadZipFile,tarfile.TarError,zlib.error,lzma.LZMAError,EOFError,OSError,RuntimeError,NotImplementedError)   # what a damaged, encrypted or odd archive raises
PA_PART_HOSTS=('registry.npmjs.org','github.com')   # and where github.com's releases redirect to (plugins.PL_GITHUB_HOSTS)
PA_TYPES={'html':'text/html; charset=utf-8','js':'text/javascript; charset=utf-8','mjs':'text/javascript; charset=utf-8','css':'text/css; charset=utf-8','json':'application/json',
 'map':'application/json','svg':'image/svg+xml','png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','gif':'image/gif','webp':'image/webp','avif':'image/avif','ico':'image/x-icon',
 'woff':'font/woff','woff2':'font/woff2','ttf':'font/ttf','otf':'font/otf','wasm':'application/wasm','txt':'text/plain; charset=utf-8','md':'text/plain; charset=utf-8',
 'csv':'text/plain; charset=utf-8','bcmap':'application/octet-stream','pfb':'application/octet-stream','icc':'application/octet-stream','mp3':'audio/mpeg'}
PA_NAME_RE=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}')
PA_PATTERN_RE=re.compile(r'\*|\*\.[A-Za-z0-9]{1,12}|(?:[^,\\*?\[\]\x00-\x1f/]{1,100}/){1,8}(?:\*\.[A-Za-z0-9]{1,12})?|(?:[^,\\*?\[\]\x00-\x1f/]{1,100}/){0,8}[^,\\*?\[\]\x00-\x1f/]{1,100}')
PA_KEY_RE=re.compile(r'[a-z0-9][a-z0-9-]{0,23}')
PA_HOST_RE=re.compile(r'(?=.{4,120}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+')
PA_WORDS=dict(screens='Show screens of its own. Its code runs in the browser of whoever opens one, locked away from the hub: it cannot use their sign-in, see other pages or call other sites. Traces such as the name of a site can still get out in some browsers',
 data='Keep what it works with in each project it may be used in, such as notes and marks, for everyone who may read the project',
 agent_read='Let agents read what it keeps in a project',
 agent_data='Let agents add to what it keeps, and change or remove what agents added',
 agent_change='Let agents change what people saved in it, where the plugin allows that',
 ask_board='Prepare work for your agents. The hub shows the whole request, and nothing goes out before you press Send',
 previews='Ask the hub to run and show a preview of a project\'s app beside it, and learn what you click there while you pick something')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS plugin_code(plugin TEXT NOT NULL,digest TEXT NOT NULL,path TEXT NOT NULL,size INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(plugin,digest,path));
 ''')

# ---- the part `app` of plugin.json ----
def _pa_text(v,what,most,need=True):
 from hubstore.plugins import _pl_text
 return _pl_text(v,what,most,need)
def _pa_list(v,what,most,least=0):
 if v is None: v=[]
 if not isinstance(v,list) or not least<=len(v)<=most: raise ValueError(f'{what} is a list of {least} to {most}')
 return v
def _pa_only(d,what,keys):
 if not isinstance(d,dict): raise ValueError(f'{what} is an object')
 bad=sorted(set(d)-set(keys))
 if bad: raise ValueError(f'{what} has an unknown setting: {str(bad[0])[:40]}')
 return d
def pa_path(p):
 """A plugin file's path, or ValueError: plain names below its folder. The hub's own files are under _hub/."""
 if not isinstance(p,str) or len(p)>200 or not p or any(not PA_NAME_RE.fullmatch(x) for x in p.split('/')): raise ValueError(f'{str(p)[:80]!r} is not a file name a plugin may use: letters, digits, dots, dashes and underscores, in folders')
 return p
def pa_type(p): return PA_TYPES.get(p.rsplit('.',1)[-1].lower() if '.' in p.rsplit('/',1)[-1] else '','')
def _pa_patterns(v,what):
 v=_pa_list(v,what,PA_PATTERNS); out=[]
 for x in v:
  if not isinstance(x,str) or not PA_PATTERN_RE.fullmatch(x) or not x.isprintable() or any(s in ('.','..') for s in x.split('/')): raise ValueError(f'{what}: {str(x)[:60]!r} is none of *, *.ext, folder/, folder/*.ext or one file\'s path')
  out.append(x)
 return sorted(set(out))
def pa_match(patterns,path):
 """Whether a project file's path is one the patterns name."""
 low=path.lower()
 for p in patterns:
  if p=='*' or p==path: return True
  if p.startswith('*.'):
   if low.endswith(p[1:].lower()): return True
  elif p.endswith('/'):
   if path.startswith(p): return True
  elif '/*.' in p:
   d,_,e=p.rpartition('/*')
   if path.startswith(d+'/') and low.endswith(e.lower()): return True
 return False
def pa_manifest(a,code=''):
 """The part `app` as the hub keeps it. code: the SHA-256 over its files, which the hub works out and never takes from a plugin.json."""
 _pa_only(a,'app',('api','screens','opens','files','data','board','previews','sites','parts','code','guide'))
 if a.get('api',1)!=PA_API: raise ValueError(f'This hub speaks plugin api {PA_API}')
 out=dict(api=PA_API,screens=[],opens=[],files=dict(read=[],write=[]),data=[],board=False,previews=False,sites=[],parts=[],code=code)
 for s in _pa_list(a.get('screens'),'app.screens',PA_SCREENS,1):
  _pa_only(s,'A screen',('key','title','where','entry'))
  if not isinstance(s.get('key'),str) or not PA_KEY_RE.fullmatch(s['key']) or any(x['key']==s['key'] for x in out['screens']): raise ValueError('Each screen has a key of its own: lowercase letters, digits and dashes, up to 24')
  if s.get('where','project') not in ('project','hub'): raise ValueError('A screen is for a project or for the hub (where)')
  entry=pa_path(s.get('entry') or 'index.html')
  if not entry.endswith('.html'): raise ValueError('A screen starts with an .html file (entry)')
  out['screens'].append(dict(key=s['key'],title=_pa_text(s.get('title'),'a screen title',40),where=s.get('where','project'),entry=entry))
 for o in _pa_list(a.get('opens'),'app.opens',PA_OPENS):
  _pa_only(o,'An entry of opens',('types','screen','label'))
  types=[str(t).lower() for t in _pa_list(o.get('types'),'types',12,1)]
  if any(not re.fullmatch(r'[a-z0-9]{1,12}',t) for t in types): raise ValueError('types are file endings without the dot, such as pdf')
  if not any(s['key']==o.get('screen') and s['where']=='project' for s in out['screens']): raise ValueError('opens names one of the plugin\'s project screens')
  out['opens'].append(dict(types=types,screen=o['screen'],label=_pa_text(o.get('label'),'a label',40)))
 f=_pa_only(a.get('files') or {},'app.files',('read','write'))
 out['files']=dict(read=_pa_patterns(f.get('read'),'app.files.read'),write=_pa_patterns(f.get('write'),'app.files.write'))
 from hubstore.plugin_shapes import ps_check
 names=[d.get('name') for d in _pa_list(a.get('data'),'app.data',PA_COLLECTIONS) if isinstance(d,dict) and isinstance(d.get('name'),str)]
 for d in _pa_list(a.get('data'),'app.data',PA_COLLECTIONS):
  _pa_only(d,'A collection',('name','agents','items'))
  if not isinstance(d.get('name'),str) or not PA_KEY_RE.fullmatch(d['name']) or any(x['name']==d['name'] for x in out['data']): raise ValueError('Each collection has a name of its own: lowercase letters, digits and dashes, up to 24')
  if d.get('agents','none') not in ('none','read','write'): raise ValueError('agents is none, read or write')
  out['data'].append(dict(name=d['name'],agents=d.get('agents','none'),**(dict(items=ps_check(d['name'],d['items'],names)) if d.get('items') is not None else {})))   # as before without items, so that an installed plugin's manifest stays the same
 if a.get('guide') is not None: out['guide']=_pa_text(a['guide'],'guide',4000)
 for k in ('board','previews'):
  if not isinstance(a.get(k,False),bool): raise ValueError(f'app.{k} is true or false')
  out[k]=bool(a.get(k,False))
 for s in _pa_list(a.get('sites'),'app.sites',PA_SITES):
  _pa_only(s,'A site',('host','why','optional'))
  h=s.get('host')
  if not isinstance(h,str) or not PA_HOST_RE.fullmatch(h) or re.fullmatch(r'[\d.]+',h) or h.rsplit('.',1)[-1] in ('localhost','local','internal','lan','home') or h==urlsplit(ORIGIN).hostname or any(x['host']==h for x in out['sites']): raise ValueError('A site is one public https host name, such as api.example.com')
  if not isinstance(s.get('optional',False),bool): raise ValueError('optional is true or false')
  out['sites'].append(dict(host=h,why=_pa_text(s.get('why'),'why it calls the site',300),optional=s.get('optional',False)))
 for p in _pa_list(a.get('parts'),'app.parts',PA_PARTS): out['parts'].append(_pa_part(p,out['parts']))
 return out
def _pa_part(p,before):
 _pa_only(p,'A part',('key','name','license','url','sha256','files'))
 if not isinstance(p.get('key'),str) or not PA_KEY_RE.fullmatch(p['key']) or any(x['key']==p['key'] for x in before): raise ValueError('Each part has a key of its own')
 u=urlsplit(p['url']) if isinstance(p.get('url'),str) and len(p['url'])<=400 and p['url'].isascii() and p['url'].isprintable() and ' ' not in p['url'] else None
 if not u or u.scheme!='https' or u.netloc not in PA_PART_HOSTS or u.query or u.fragment or not u.path.endswith(('.tgz','.tar.gz','.zip')): raise ValueError('A part is a .tgz or .zip at '+' or '.join(PA_PART_HOSTS))
 if u.netloc=='github.com' and '/releases/download/' not in u.path: raise ValueError('A part from GitHub is a file of a release')
 if not isinstance(p.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',p['sha256']): raise ValueError('A part has the SHA-256 of its file, in small letters')
 files=p.get('files')
 if not isinstance(files,dict) or not 1<=len(files)<=60: raise ValueError('A part names the files it gives: {"where they go": "where they are in it"}')
 out={}
 for to,frm in files.items():
  folder=to.endswith('/')
  pa_path(to.rstrip('/') if folder else to)
  if to.split('/')[0]=='_hub': raise ValueError('_hub/ holds the hub\'s own files')
  if not isinstance(frm,str) or len(frm)>300 or frm.endswith('/')!=folder or any(x in ('','.','..') for x in frm.rstrip('/').split('/')): raise ValueError(f'The part {p["key"]}: {str(frm)[:60]!r} is no place in its file')
  out[to]=frm
 return dict(key=p['key'],name=_pa_text(p.get('name'),'a part\'s name',80),license=_pa_text(p.get('license'),'a part\'s license',60),url=p['url'],sha256=p['sha256'],files=out)

# ---- permissions ----
def pa_perms(m,optional=False):
 """The permissions the screens need, each with its reach in its name. optional: those that may be left out instead."""
 a=m.get('app')
 if not a: return []
 if optional: return [f"site[{s['host']}]" for s in a['sites'] if s['optional']]
 out=['screens']
 for k in ('read','write'):
  if a['files'][k]: out.append(f"files_{k}[{','.join(a['files'][k])}]")
 if a['data']: out.append('data')
 if any(d['agents']!='none' for d in a['data']): out.append('agent_read')
 if any(d['agents']=='write' for d in a['data']): out.append('agent_data')
 if any(d['agents']=='write' and (d.get('items') or {}).get('people','change')=='change' for d in a['data']): out.append('agent_change')
 if a['board']: out.append('ask_board')
 if a['previews']: out.append('previews')
 out+=[f"site[{s['host']}]" for s in a['sites'] if not s['optional']]
 hosts=sorted({urlsplit(p['url']).netloc for p in a['parts']})
 if hosts: out.append(f"parts[{','.join(hosts)}]")
 return out
def _pa_reach(patterns):
 said=[]
 if '*' in patterns: return 'every file'
 for p in patterns:
  said.append('every file' if p=='*' else f'every .{p[2:]} file' if p.startswith('*.') else f'everything in {p}' if p.endswith('/') else f"every .{p.rsplit('.',1)[-1]} file in {p.rpartition('/')[0]}/" if '/*.' in p else p)
 return ', '.join(said)
def pa_perm_text(k,m=None):
 """One permission in plain words."""
 if k in PA_WORDS: return PA_WORDS[k]
 name,_,rest=k.partition('['); reach=rest[:-1]
 if name=='files_read': return f'Read files of the projects it may be used in: {_pa_reach(reach.split(","))}'
 if name=='files_write': return f'Save, change and remove files in those projects, as the person who uses it: {_pa_reach(reach.split(","))}'
 if name=='site':
  why=next((s['why'] for s in ((m or {}).get('app') or {}).get('sites',[]) if s['host']==reach),'')
  return f'Talk to {reach} from the browser. It can send there whatever it can read here.'+(f' Its reason: {why}' if why else '')
 if name=='parts':
  names=[f"{p['name']} ({p['license']})" for p in ((m or {}).get('app') or {}).get('parts',[])]
  return f'Have the hub download {" and ".join(names) or "files"} from {reach.replace(","," and ")} when you press the button, and take it only if it is exactly the file its author named'
 return k

# ---- its files ----
def pa_unzip(raw,top):
 """{path: bytes} of a plugin's ZIP: everything beside its plugin.json (top: '' or its one folder with a / at the end), or ValueError."""
 try: return _pa_unzip(zipfile.ZipFile(io.BytesIO(raw)),top)
 except PA_BROKEN as e: raise ValueError(f'The ZIP could not be read: {e.__class__.__name__}') from None
def _pa_unzip(z,top):
 out={}; total=0
 if len(z.infolist())>4*PA_FILES_MAX: raise ValueError(f'A plugin holds up to {PA_FILES_MAX} files')
 for i in z.infolist():
  if i.is_dir() or not i.filename.startswith(top): continue
  name=i.filename[len(top):]
  if name=='plugin.json' or name.split('/')[-1].startswith('.') or name.startswith('__MACOSX/'): continue
  pa_path(name)
  if name.split('/')[0]=='_hub': raise ValueError('_hub/ holds the hub\'s own files: use another folder name')
  if not pa_type(name):
   if name.split('/')[-1].upper().startswith(('LICENSE','NOTICE','COPYING')): continue
   raise ValueError(f'{name}: a plugin\'s files are web pages, scripts, styles, pictures, fonts and data ('+', '.join(sorted(PA_TYPES))+')')
  if (i.external_attr>>16)&0o170000==0o120000: raise ValueError(f'{name} is a link, not a file')
  if i.file_size>PA_FILE_MAX: raise ValueError(f'{name} is larger than {PA_FILE_MAX>>20} MiB')
  with z.open(i) as f: data=f.read(PA_FILE_MAX+1)
  total+=len(data)
  if len(data)>PA_FILE_MAX or total>PA_UNPACKED_MAX: raise ValueError(f'The plugin is larger than {PA_UNPACKED_MAX>>20} MiB unpacked')
  if name in out or len(out)>=PA_FILES_MAX: raise ValueError(f'A plugin holds up to {PA_FILES_MAX} files, each once')
  out[name]=data
 return out
def pa_digest(files): return hashlib.sha256(json.dumps(sorted((p,hashlib.sha256(d).hexdigest()) for p,d in files.items())).encode()).hexdigest()
def pa_finish(m,files):
 """A checked manifest with its files: every screen's page is there, and the files' digest is part of the manifest from now on."""
 if not m.get('app'): return m
 if files is None: raise ValueError('A plugin with screens comes as a ZIP that holds plugin.json and its files')
 have=set(files); given={to for p in m['app']['parts'] for to in p['files']}
 for s in m['app']['screens']:
  if s['entry'] not in have: raise ValueError(f"The ZIP holds no {s['entry']}, which the screen {s['title']} starts with")
 for to in given:
  if to in have or (to.endswith('/') and any(p.startswith(to) for p in have)): raise ValueError(f'{to} is both in the ZIP and in a part')
 m['app']['code']=pa_digest(files); return m
def pa_store(c,pid,m,files):
 if not m.get('app') or files is None: return
 for path,data in files.items(): c.execute('INSERT INTO plugin_code(plugin,digest,path,size,data) VALUES(?,?,?,?,?) ON CONFLICT(plugin,digest,path) DO NOTHING',(pid,m['app']['code'],path,len(data),data))
def pa_tidy(c,pid,*manifests):
 """Forget the files that none of these versions (the one in use, the one that waits) names."""
 keep={m['app']['code'] for m in manifests if m and m.get('app')}|{p['sha256'] for m in manifests if m and m.get('app') for p in m['app']['parts']}
 for (d,) in c.execute('SELECT DISTINCT digest FROM plugin_code WHERE plugin=?',(pid,)).fetchall():
  if d not in keep: c.execute('DELETE FROM plugin_code WHERE plugin=? AND digest=?',(pid,d))
 pa_forget_address()
def pa_folder(d):
 """The files of a plugin that comes with the hub, from its folder."""
 out={}
 for f in sorted(d.rglob('*')):
  name=f.relative_to(d).as_posix()
  if f.is_symlink() or not f.is_file() or name=='plugin.json' or not pa_type(name): continue
  out[pa_path(name)]=f.read_bytes()
 return out
def pa_package(c,p):
 """{path: bytes} of an installed plugin's own files (no parts)."""
 if p['origin']=='bundled':
  from hubstore.plugins import PL_BUNDLED_DIR
  return pa_folder(PL_BUNDLED_DIR/p['id'])
 return {r['path']:bytes(r['data']) for r in c.execute('SELECT path,data FROM plugin_code WHERE plugin=? AND digest=?',(p['id'],p['m']['app']['code']))}

# ---- parts ----
def pa_parts(c,p):
 """Each part of a plugin: what it is, where it comes from, and whether its files are here."""
 have={r[0]:r[1] for r in c.execute('SELECT digest,SUM(size) FROM plugin_code WHERE plugin=? GROUP BY digest',(p['id'],))}
 return [dict(key=x['key'],name=x['name'],license=x['license'],host=urlsplit(x['url']).netloc,url=x['url'],ready=x['sha256'] in have,bytes=int(have.get(x['sha256']) or 0)) for x in p['m']['app']['parts']]
class _PaCapped:
 """An unpacked stream that ends in a refusal: tarfile reads an entry's long name whole before anybody can look at its size."""
 def __init__(self,f,name): self.f=f; self.name=name; self.left=PA_PART_READ
 def read(self,n=-1):
  if n<0 or n>PA_FILE_MAX*2: n=PA_FILE_MAX*2
  data=self.f.read(n); self.left-=len(data)
  if self.left<0: raise ValueError(f'{self.name} unpacks to more than the hub reads')
  return data
def pa_unpack(part,raw):
 """{path: bytes} of what a part gives, from its .tgz or .zip, whose SHA-256 must be the one plugin.json names."""
 if hashlib.sha256(raw).hexdigest()!=part['sha256']: raise ValueError(f"This is not the file the plugin names for {part['name']}: its SHA-256 differs, so nothing was kept")
 want=part['files']; out={}; total=0
 def place(name):
  hits=[to for to,frm in want.items() if frm==name]
  for to,frm in want.items():
   if frm.endswith('/') and name.startswith(frm):
    rest=name[len(frm):]
    if all(PA_NAME_RE.fullmatch(x) for x in rest.split('/')) and pa_type(rest): hits.append(to+rest)
  return hits
 def add(name,size,read):
  nonlocal total
  for to in place(name):
   if size>PA_FILE_MAX: raise ValueError(f'{name} in {part["name"]} is larger than {PA_FILE_MAX>>20} MiB')
   data=read(); total+=len(data)
   if total>PA_PART_UNPACKED or len(out)>=PA_PART_FILES: raise ValueError(f"{part['name']} gives more than a part may")
   if not pa_type(to): raise ValueError(f'{to} is not a kind of file a plugin may have')
   out[to]=data
 try:
  if part['url'].endswith('.zip'):
   z=zipfile.ZipFile(io.BytesIO(raw))
   if len(z.infolist())>PA_PART_MEMBERS: raise ValueError(f"{part['name']} holds more entries than the hub reads")
   for i in z.infolist():
    if not i.is_dir(): add(i.filename,i.file_size,lambda i=i: z.open(i).read(PA_FILE_MAX+1))
  else:
   with tarfile.open(fileobj=_PaCapped(gzip.GzipFile(fileobj=io.BytesIO(raw)),part['name']),mode='r|') as t:   # as a stream: nothing is ever written to a disk
    for n,i in enumerate(t):
     t.members=[]   # tarfile would keep every entry it has seen
     if n>PA_PART_MEMBERS: raise ValueError(f"{part['name']} holds more entries than the hub reads")
     if i.isreg(): add(i.name,i.size,lambda i=i: t.extractfile(i).read(PA_FILE_MAX+1))
 except PA_BROKEN as e: raise ValueError(f"{part['name']} could not be unpacked: {e.__class__.__name__}") from None
 for to,frm in want.items():
  if not (any(x.startswith(to) for x in out) if to.endswith('/') else to in out): raise ValueError(f"{part['name']} holds no {frm}")
 return out
def _pa_fetch(url):
 """One GET to a part's host (and where its releases redirect to), as plugins._pl_http_get does. The tests replace PA_FETCH."""
 from hubstore.plugins import PL_GITHUB_HOSTS
 from hubstore.webhooks import _PinnedHTTPS, _wh_address
 for _ in range(4):
  u=urlsplit(url)
  if u.scheme!='https' or u.netloc not in PA_PART_HOSTS+PL_GITHUB_HOSTS: raise ValueError('The hub fetches parts from '+' and '.join(PA_PART_HOSTS)+' only')
  conn=_PinnedHTTPS(u.hostname,_wh_address(u.hostname,443,False),443,60)
  try:
   conn.request('GET',(u.path or '/')+('?'+u.query if u.query else ''),headers={'User-Agent':'AI-Hub-Plugins/1','Accept':'application/octet-stream, */*'})
   r=conn.getresponse()
   if r.status in (301,302,303,307,308) and r.getheader('Location'): url=r.getheader('Location'); r.read(1024); continue
   if r.status!=200: raise ValueError(f'{u.hostname} answered {r.status}')
   data=r.read(PA_PART_MAX+1)
   if len(data)>PA_PART_MAX: raise ValueError(f'The part is larger than {PA_PART_MAX>>20} MiB')
   return data
  except OSError as e: raise ValueError(f'Could not reach {u.hostname}: {e.__class__.__name__}. You can also add the file by hand') from None
  finally: conn.close()
 raise ValueError('The address of the part led in circles')
PA_FETCH=_pa_fetch
def pa_part_keep(c,pid,part,files):
 for path,data in files.items(): c.execute('INSERT INTO plugin_code(plugin,digest,path,size,data) VALUES(?,?,?,?,?) ON CONFLICT(plugin,digest,path) DO UPDATE SET size=excluded.size,data=excluded.data',(pid,part['sha256'],path,len(data),data))
 pa_forget_address()

# ---- the address of its files (hubweb/plugin_web.py) ----
_PA_KNOWN={}; _PA_TURN=[0]; _PA_LOCK=threading.Lock(); PA_LOOK=5.0   # {token: what it opens}, worked out again after PA_LOOK seconds or a change here
def _pa_secret(c):
 r=c.execute("SELECT value FROM meta WHERE key='plugin_address'").fetchone()
 if not r:
  c.execute("INSERT INTO meta(key,value) VALUES('plugin_address',?) ON CONFLICT(key) DO NOTHING",(secrets.token_hex(32),))
  r=c.execute("SELECT value FROM meta WHERE key='plugin_address'").fetchone()
 return r[0]
def pa_token(secret,pid,m,day): return base64.urlsafe_b64encode(hmac.new(secret.encode(),f"{pid}|{hashlib.sha256(json.dumps(m['app'],sort_keys=True).encode()).hexdigest()}|{day}".encode(),hashlib.sha256).digest()).decode().rstrip('=')
def _pa_day(now=None): return int((now or time.time())//86400)
def pa_address(c,p): return 'oauth/plugin/'+pa_token(_pa_secret(c),p['id'],p['m'],_pa_day())+'/'
def pa_opened(token):
 """What a token opens now: {id, origin, code, parts, sites} of a plugin that is on, or None."""
 now=time.monotonic()
 with _PA_LOCK:
  if _PA_KNOWN and now-_PA_KNOWN['']<PA_LOOK: return _PA_KNOWN.get(token)
  turn=_PA_TURN[0]
 from hubstore.plugins import _pl_active, _pl_hub, _pl_load, _pl_settings
 known={'':now}
 with connect() as c:
  h=_pl_hub(c); s=None
  for p in (_pl_load(r) for r in c.execute("SELECT * FROM plugins WHERE state='on'").fetchall()):
   if not p['m'].get('app') or not _pl_active(c,p,'screens',h): continue
   s=s or _pa_secret(c); one=dict(id=p['id'],origin=p['origin'],code=p['m']['app']['code'],parts=[x['sha256'] for x in p['m']['app']['parts']],sites=pa_sites(p,_pl_settings(p)))
   for d in (0,1): known[pa_token(s,p['id'],p['m'],_pa_day()-d)]=one
 with _PA_LOCK:
  if turn==_PA_TURN[0]: _PA_KNOWN.clear(); _PA_KNOWN.update(known)   # else something was turned off while this looked: the next one looks again
 return known.get(token)
def pa_sites(p,s):
 """The sites its screens may call: the needed ones that are approved, and the optional ones an owner ticked."""
 return [x['host'] for x in p['m']['app']['sites'] if (x['host'] in (s.get('sites') or []) if x['optional'] else f"site[{x['host']}]" in p['approved'])]
def pa_forget_address():
 with _PA_LOCK: _PA_TURN[0]+=1; _PA_KNOWN.clear()
def pa_file(opened,path):
 """The bytes of one of the plugin's files, its own or a part's, or None."""
 try: pa_path(path)
 except ValueError: return None
 if opened['origin']=='bundled':
  from hubstore.plugins import PL_BUNDLED_DIR
  f=PL_BUNDLED_DIR/opened['id']/path
  if path!='plugin.json' and pa_type(path) and f.is_file() and not f.is_symlink(): return f.read_bytes()
 with connect() as c:
  for d in ([] if opened['origin']=='bundled' else [opened['code']])+opened['parts']:
   r=c.execute('SELECT data FROM plugin_code WHERE plugin=? AND digest=? AND path=?',(opened['id'],d,path)).fetchone()
   if r: return bytes(r[0])
 return None
