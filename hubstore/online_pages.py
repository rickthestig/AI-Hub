"""Put it online (hub 1.333.0; docs/put-it-online.md): a page or a simple site that lies in a project gets an address of its own that opens without an account.
Tables: hubstore/online_store.py; what is looked for in the files: hubstore/online_checks.py; the answers: hubweb/online_site.py; the operations: hubweb/online_ops.py.

What must hold here:
- Off until an owner names a host for pages alone, on another site than the hub's (and than the one for previews), and then turns it on. Nothing of the hub answers there.
- Nothing goes online by itself. An owner looks (online_look_of), and puts up exactly that: the answer to the look has a fingerprint of the files, the sites and the
  questions, and online_put_of refuses when any of it changed since. Agents have no operation for it, and neither has the admin API.
- Only the files the owner left ticked, each one of a known kind, looked through, none private and none with a secret in it. The page keeps a copy, so a save changes
  nothing outside until somebody presses Update.
- Whoever has the address can open it. What the hub keeps of a visit: a count and when the last one was."""
import hashlib, json, posixpath, re, threading, time, zlib
from hubstore.admins import _owner_actor
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest
from hubstore.policy import Forbidden
from hubstore.share_links import _sl_blob, _sl_by, _sl_owner_or_security, _sl_private, _sl_role, _sl_state, _sl_text
from hubstore import online_checks as _oc
from hubstore import secret_checks as _on_secrets
from hubstore.online_store import _HOLD, _KEPT, _TURN, on_forget, on_forget_kept

ON_META='online_pages'
ON_FILES=300; ON_FILE=10<<20; ON_SIZE=25<<20     # files of one page, the largest of them, and all of them together
ON_TEXT=8<<20                                   # text looked through for one page
ON_MAX=30; ON_ALL=300<<20                       # pages of a hub, and what they may hold together
ON_LIST=600                                     # files offered beside the ones the page names
ON_HOSTS=20
ON_DAY=2<<30                                    # bytes one page sends in a day (UTC)
ON_DAYS=(1,7,30,90,365)                         # end choices; 0 is until somebody takes it down
ON_NAME=re.compile(r'[a-z0-9](?:[a-z0-9-]{1,46}[a-z0-9])')
ON_CHECK='check'                                # the name whose page says that the address reaches this hub
# Names that say who runs the place, or that programs look for by themselves.
ON_RESERVED=frozenset({ON_CHECK,'www','mail','smtp','imap','pop','ftp','ssh','vpn','api','app','admin','administrator','root','login','signin','sign-in','logon','auth','oauth','sso','account','accounts','secure','security','support','help','billing','pay','payment','payments',
 'bank','verify','update','updates','status','static','assets','cdn','ns1','ns2','dns','autodiscover','autoconfig','wpad','isatap','localhost','hub','portal','dashboard','webmail','postmaster','hostmaster','webmaster','abuse','mta-sts','acme'})

# ---- the switch and the host -------------------------------------------------------------------------------------------------------------------------------------
_HOST=[None]; _PAST=[()]; _SEEN=[0.0]
def _on_conf(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(ON_META,)).fetchone()
 try: d=json.loads(r[0]) if r else {}
 except ValueError: d={}
 return dict(on=d.get('on') is True and bool(d.get('host')),host=d['host'] if isinstance(d.get('host'),str) else '',past=[h for h in d.get('past') or [] if isinstance(h,str)] if isinstance(d.get('past'),list) else [])
def online_host():
 """The host whose names are pages (pages.example.net), or ''. Kept in memory: every request asks. It stands as soon as it is saved, switched on or not, so that nothing of the hub ever answers there."""
 if _HOST[0] is None:
  with connect() as c: conf=_on_conf(c)
  _PAST[0]=tuple(h for h in conf['past'] if h!=conf['host']); _HOST[0]=conf['host']
 return _HOST[0]
def online_hosts():
 """The host for pages and those that were it before: tabs of a page may still be open there, so the hub does not answer under one either (unless it is the hub's own by now)."""
 host=online_host(); return ((host,) if host else ())+_PAST[0]
def online_reached(): _SEEN[0]=time.time()   # hubweb/online_site.py: somebody opened the check page
def _on_host(value):
 from hubstore.preview_open import _host, _same_site, po_host
 try: v=_host(value,True)
 except ValueError as e: raise ValueError(str(e).replace('previews.example.net','pages.example.net').replace('A preview needs','A page needs').replace(', or leave this empty','').replace('a page there could','a page somebody else wrote could')) from None
 if v and po_host() and _same_site(v,po_host()): raise ValueError(f'{v} is part of the same site as the address for previews ({po_host()}). A public page there could reach an open preview: use another domain')
 if v and (v.split('.')[0]=='www' or len(v.split(':')[0])>150): raise ValueError('Give the name that every page stands under, like pages.example.net or example.net')
 return v
def _on_write(c,conf): c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(ON_META,json.dumps(conf)))
def online_hub_set_of(on,host,actor):
 if on is None and host is None: raise ValueError('Say on, host or both')
 if on is not None and type(on) is not bool: raise ValueError('on must be true or false')
 if host is not None and not isinstance(host,str): raise ValueError('host must be text')
 if on is False and host is None: _sl_owner_or_security(actor,'turn pages online off')
 else: _owner_actor(actor)
 name=None if host is None else _on_host(host)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); conf=_on_conf(c)
  if name is not None and name!=conf['host']: conf.update(host=name,on=False,past=[h for h in dict.fromkeys([conf['host'],*conf['past']]) if h and h!=name][:9]); _SEEN[0]=0.0   # another address: seen to work first, then turned on
  if on is not None: conf['on']=on
  if conf['on'] and not conf['host']: raise ValueError('Name the address for pages first')
  _on_write(c,conf)
 _HOST[0]=None; on_forget_kept(); return online_pages_of('',actor)
def online_all_off(c):
 """Every page stops at once (Close every link and page, hubstore/share_links.py): each keeps what it is, and turning pages online on again brings them back."""
 conf=_on_conf(c)
 if conf['on']: conf['on']=False; _on_write(c,conf)
 on_forget_kept()

# ---- looking before anything goes out ----------------------------------------------------------------------------------------------------------------------------
def _on_path(v,what):
 if not isinstance(v,str) or not v or len(v)>500 or '\\' in v or '\x00' in v or any(x in ('','.','..') for x in v.split('/')): raise ValueError(f'Not {what} in the project: {str(v)[:80]}')
 return v
def _on_hidden(path): return any(x.startswith('.') for x in path.split('/'))
PART=48<<10; OVER=8<<10   # characters of a text looked through for secrets at once, and how far each piece reaches into the next
class _Look:
 """The files of one revision as the look reads them: each text once."""
 def __init__(self,c,project,revision):
  self.c=c; self.man=_manifest(c,project,revision); self.names=_on_secrets._declared(c,project); self.sizes={}; self.texts={}; self.hits={}; self.read=0
 def size(self,path):
  h=self.man[path]
  if h not in self.sizes:
   from hubstore.blobs import _sizes
   self.sizes.update(_sizes(self.c,[h])); self.sizes.setdefault(h,0)
  return self.sizes[h]
 def text(self,path):
  """The text of a file, or None: no text, too long, or past what one look reads."""
  h=self.man[path]
  if h not in self.texts:
   n=self.size(path)
   if n>_oc.OC_READ or self.read+n>ON_TEXT: self.texts[h]=None
   else: self.read+=n; self.texts[h]=_sl_text(_sl_blob(self.c,h))
  return self.texts[h]
 def why_not(self,path):
  """Why this file never goes online, or ''."""
  if _sl_private(path) or _on_hidden(path): return 'private'
  kind=_oc.oc_ending(path)
  if kind not in _oc.OC_TYPES: return 'kind'
  if self.size(path)>ON_FILE: return 'large'
  if kind not in _oc.OC_TEXT: return ''
  text=self.text(path)
  if text is None: return 'unread'
  prose=kind in ('html','htm','txt','md','json','geojson','csv','webmanifest')
  return 'secret' if any(not guess for _l,guess in self.secrets(path,text,prose)) else ''
 def secrets(self,path,text,prose):
  """(line, whether it is a guess) of what looks like a secret, in pieces that overlap, so that a file full of them is not slow to read."""
  h=self.man[path]
  if h not in self.hits:
   out=set(); at=0; line=1
   while at<len(text) and len(out)<200:
    part=text[at:at+PART+OVER]
    for _k,l,guess,_v in _on_secrets.find(part,prose=prose,guesses=True,markers=False,names=self.names): out.add((line+l-1,guess))
    if any(not g for _l,g in out): break   # one is enough: the file stays off
    line+=text.count('\n',at,at+PART); at+=PART
   self.hits[h]=sorted(out)
  return self.hits[h]
 def named(self,start,root):
  """The files the page names, from its start on, file by file."""
  seen={start}; todo=[start]
  while todo and len(seen)<=ON_FILES:
   path=todo.pop()
   if _oc.oc_ending(path) not in _oc.OC_TEXT-{'txt','md','csv'} or _sl_private(path): continue
   text=self.text(path)
   for p in sorted(_oc.oc_named(path,text,root)) if text else ():
    for q in (p,p+'/index.html',p+'.html'):
     if q in self.man and q not in seen and _on_under(q,root): seen.add(q); todo.append(q); break
  return seen
def _on_under(path,root): return not root or path.startswith(root+'/')
def _on_starts(man):
 """Pages of the project that could be a start, the likeliest first."""
 out=[p for p in man if _oc.oc_ending(p) in _oc.OC_PAGE and not _sl_private(p) and not _on_hidden(p) and not re.search(r'(^|/)(node_modules|vendor|tests?|fixtures|coverage)/',p)]
 return sorted(out,key=lambda p:(p.rsplit('/',1)[-1].lower() not in ('index.html','index.htm'),p.count('/'),p))[:200]
def _on_asks(c,project,look,chosen,start,name):
 """(stops, asks) of the chosen files: [(key, sentence)]."""
 from hubstore.progress_pages import _pp_names, _pp_outward
 stops,asks=[],[]; hub=[(n,exact,what) for n,exact,what in _pp_names(c,project) if len(n)>3]; said=set(); home=set()
 for path in chosen:
  kind=_oc.oc_ending(path)
  if kind in ('jpg','jpeg','png','webp','avif','mp4','m4a'):
   if _oc.oc_place(_sl_blob(c,look.man[path]) or b''): asks.append(('place:'+path,f'{path} says where it was taken.'))
   continue
  if kind not in _oc.OC_TEXT: continue
  text=look.text(path) or ''; s,a=_oc.oc_look(path,text,name if path==start else ''); stops+=s; asks+=a
  prose=kind in ('html','htm','txt','md','json','geojson','csv','webmanifest')
  hits=[line for line,guess in look.secrets(path,text,prose) if guess]
  if hits: asks.append(('guess:'+path,f"{path}, line {hits[0]}{f' and {len(hits)-1} more' if len(hits)>1 else ''}: this could be a password or a key. Look before you say yes."))
  for n in _on_named(text,hub,exact=kind in ('html','htm','txt','md','csv')):
   if n[0] not in said: said.add(n[0]); asks.append(('name:'+n[0],f"{path} says '{n[0]}', {n[1]}."))
  home|=set(_oc.oc_home(text)) if kind in ('html','htm','js','mjs','json','css') else set()
 if home: asks.append(('home:'+','.join(sorted(home)[:20]),f"It names an address inside your own network ({', '.join(sorted(home)[:3])}). Visitors cannot reach it, and can read it."))
 return stops,asks
def _on_named(text,hub,exact):
 low=text.lower(); out=[]
 for n,as_written,what in sorted(hub,key=lambda x:-len(x[0])):
  if n.lower() not in low or as_written and not exact: continue
  if re.search(r'(?<!\w)'+re.escape(n)+r'(?!\w)',text,0 if as_written else re.I): out.append((n,what))
 return out[:20]
def _on_plan(c,project,start,revision,files,hosts,name,page=None):
 """What would go online. files None: what the page names. hosts None: none of the other sites it asks for (or, for a page that is online, those it had)."""
 p=c.execute('SELECT name,revision FROM projects WHERE id=?',(project,)).fetchone()
 if not p: raise ValueError('Project not found')
 rev=revision or p['revision']
 if isinstance(rev,bool) or not isinstance(rev,int): raise ValueError('revision is a number')
 if not rev: raise ValueError('This project has no files yet')
 look=_Look(c,project,rev); starts=_on_starts(look.man)
 if not start and not page: return dict(project=project,revision=rev,latest=p['revision'],starts=starts,start='')
 start=_on_path(start or page['start'],'a page')
 if start not in look.man: raise ValueError(f'{start} is not in revision {rev}')
 if _oc.oc_ending(start) not in _oc.OC_PAGE: raise ValueError('The page to start with is an .html file')
 root=posixpath.dirname(start); named=look.named(start,root)
 if files is None: picked=set(named)|({f for f in ((root+'/' if root else '')+k for k in json.loads(page['files'])) if f in look.man} if page and page['root']==root else set())   # an update starts from what is online: a file somebody ticked by hand stays ticked
 else:
  if not isinstance(files,list) or len(files)>ON_LIST: raise ValueError('files is a list of paths')
  picked={_on_path(f,'a file') for f in files}|{start}; gone=sorted(picked-set(look.man))
  if gone: raise ValueError(f'{gone[0]} is not in revision {rev}')
  if any(not _on_under(f,root) for f in picked): raise ValueError(f"Only files {'under '+root if root else 'of the project'} can go with this page")
 rest=sorted(f for f in look.man if _on_under(f,root) and f not in named and f not in picked and _oc.oc_ending(f) in _oc.OC_TYPES and not _sl_private(f) and not _on_hidden(f))
 rows=[]; chosen=[]; total=0; bad=[]
 for f in sorted(picked|named)+rest[:ON_LIST]:
  on=f in picked; why=look.why_not(f) if on or f in named else ('large' if look.size(f)>ON_FILE else '')   # the others are looked through once somebody ticks them
  if on and why:
   if files is not None or f==start: bad.append((f,why))
   on=False
  if on: chosen.append(f); total+=look.size(f)
  rows.append(dict(path=f,size=look.size(f),on=on,named=f in named,why=why))
 stops,asks=_on_asks(c,project,look,chosen,start,name)
 says=dict(private='is a private file',kind='is no kind of file that a page can show',large=f'is larger than {ON_FILE>>20} MB',unread='is not text the hub can read, or too long to look through',secret='has a password or a key in it')
 stops=[('file:'+f,f'{f} {says[w]}, so it cannot go online.') for f,w in bad]+stops
 if len(chosen)>ON_FILES: stops.append(('many',f'At most {ON_FILES} files for one page, and these are {len(chosen)}.'))
 if total>ON_SIZE: stops.append(('size',f'At most {ON_SIZE>>20} MB for one page.'))
 wants=sorted(set().union(*[_oc.oc_sites(look.text(f) or '',_oc.oc_ending(f)) for f in chosen if _oc.oc_ending(f) in _oc.OC_TEXT] or [set()]))
 if hosts is None: hosts=[h for h in (json.loads(page['hosts']) if page else []) if h in wants]
 if not isinstance(hosts,list) or len(hosts)>ON_HOSTS or any(not _oc.oc_host(h) for h in hosts): raise ValueError(f'hosts is a list of at most {ON_HOSTS} site names, like fonts.googleapis.com')
 hosts=sorted(set(hosts)); have=set(chosen); missing=[]
 for f in chosen:
  if _oc.oc_ending(f) in ('html','htm','css') and len(missing)<20: missing+=[m for m in _oc.oc_missing(f,look.text(f) or '',have,root) if m not in missing]
 seen=hashlib.sha256(json.dumps([project,rev,start,[(f,look.man[f]) for f in chosen],hosts,[s for _k,s in stops],[s for _k,s in asks],name]).encode()).hexdigest()[:32]
 changed=None
 if page:
  was={(root+'/' if root else '')+k:v['hash'] for k,v in json.loads(page['files']).items()} if page['root']==root else {}
  now={f:look.man[f] for f in chosen}; changed=dict(new=sorted(set(now)-set(was)),gone=sorted(set(was)-set(now)),other=sorted(f for f in now if f in was and was[f]!=now[f]))
 return dict(project=project,revision=rev,latest=p['revision'],starts=starts,start=start,root=root,rows=rows,more=max(0,len(rest)-ON_LIST),count=len(chosen),size=total,wants=wants[:60],hosts=hosts,missing=missing[:20],
  stops=[s for _k,s in stops],asks=[s for _k,s in asks],seen=seen,changed=changed,suggest=_on_suggest(c,p['name'],start),_chosen=chosen,_look=look)
def _on_suggest(c,project_name,start):
 """A name nobody would guess: the project's, and a few letters."""
 import secrets
 base=re.sub(r'[^a-z0-9]+','-',project_name.lower()).strip('-')[:24].strip('-') or 'page'
 return base+'-'+''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(6))
def online_look_of(project,start,revision,files,hosts,name,id,actor):
 _owner_actor(actor)
 with connect() as c:
  page=_on_row(c,id) if id else None
  out=_on_plan(c,page['project'] if page else project,start,revision,files,hosts,page['name'] if page else (name or '').strip().lower() if isinstance(name,str) else '',page)
  return {k:v for k,v in out.items() if k[0]!='_'}

# ---- putting it there ------------------------------------------------------------------------------------------------------------------------------------------------
def _on_row(c,id):
 r=c.execute('SELECT * FROM online_pages WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
 if not r: raise ValueError('That page is not here any more')
 return dict(r)
def _on_free(c,name,id=''):
 name=name.strip().lower() if isinstance(name,str) else ''
 if not ON_NAME.fullmatch(name) or '--' in name[2:4]: raise ValueError('A name has 3 to 48 small letters, digits and dashes, like garden-plan')
 if name in ON_RESERVED: raise ValueError(f'{name} is kept free, since it sounds like a part of the site itself. Take another')
 from hubstore.online_checks import _BRANDS
 brand=_BRANDS.search(name.replace('-',' '))
 if brand: raise ValueError(f'The address may not have the name {brand[0]} in it: it would look like their site')
 r=c.execute('SELECT id FROM online_pages WHERE name=?',(name,)).fetchone()
 if r and r[0]!=id: raise ValueError(f'Another page has the name {name} already')
 return name
def _on_end(days,now):
 if isinstance(days,bool) or not isinstance(days,int) or days and days not in ON_DAYS: raise ValueError('A page ends after 1, 7, 30, 90 or 365 days, or stays until it is taken down (0)')
 return now+days*86400 if days else None
def _on_must_be_on(c):
 if not _on_conf(c)['on']: raise Forbidden('Pages online are off on this hub: an owner sets the address for them and turns them on in Settings, Security, Pages people outside can open')
def _on_agreed(plan,seen,sure):
 if type(sure) is not bool: raise ValueError('sure is true or false')
 if plan['stops']: raise ValueError(plan['stops'][0])
 if seen!=plan['seen']: raise ValueError('Conflict: something of this changed since you looked at it, so nothing went online. Look again')
 if plan['asks'] and not sure: raise ValueError('Look at what the hub asks about first: '+plan['asks'][0])
def _on_store(c,id,plan):
 """The page's own copy of its files. Returns (files by their path in the address, bytes)."""
 look,root=plan['_look'],plan['root']; files={}; keep=set()
 for f in plan['_chosen']:
  h=look.man[f]; kind=_oc.oc_ending(f); files[f[len(root)+1:] if root else f]=dict(hash=h,size=look.size(f),type=_oc.OC_TYPES[kind])
  if h in keep: continue
  keep.add(h)
  if c.execute('SELECT 1 FROM online_files WHERE page=? AND hash=?',(id,h)).fetchone(): continue
  data=_sl_blob(c,h)
  if data is None: raise ValueError(f'{f} is stored in a way that a page cannot use')
  gz=None
  if kind in _oc.OC_TEXT and len(data)>600: z=zlib.compressobj(6,zlib.DEFLATED,31); gz=z.compress(data)+z.flush(); gz=gz if len(gz)<len(data)*0.9 else None
  c.execute('INSERT INTO online_files(page,hash,data,gz) VALUES(?,?,?,?)',(id,h,data,gz))
 for (h,) in c.execute('SELECT hash FROM online_files WHERE page=?',(id,)).fetchall():
  if h not in keep: c.execute('DELETE FROM online_files WHERE page=? AND hash=?',(id,h))
 return files,plan['size']
def online_put_of(project,start,name,seen,sure,revision,files,hosts,days,actor):
 _owner_actor(actor); now=time.time(); end=_on_end(days,now)
 import secrets
 with connect() as c:   # looked through before the write begins, so that a long look holds nobody up; a revision never changes
  _on_must_be_on(c); name=_on_free(c,name); plan=_on_plan(c,project,_on_path(start,'a page'),revision,files,hosts,name); _on_agreed(plan,seen,sure)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _on_must_be_on(c); _on_free(c,name)
  if not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone(): raise ValueError('Project not found')
  n,held=c.execute('SELECT count(*),COALESCE(sum(size),0) FROM online_pages').fetchone()
  if n>=ON_MAX: raise ValueError(f'This hub has {ON_MAX} pages online already: remove one first')
  if held+plan['size']>ON_ALL: raise ValueError(f'The pages of this hub may hold {ON_ALL>>20} MB together: remove one first')
  id='on_'+secrets.token_hex(8); kept,size=_on_store(c,id,plan)
  c.execute('INSERT INTO online_pages(id,project,name,start,root,revision,files,hosts,size,first,put,by,expires) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
   (id,project,name,plan['start'],plan['root'],plan['revision'],json.dumps(kept),json.dumps(plan['hosts']),size,now,now,_sl_by(actor)[:120],end))
  out=dict(id=id,project=project,page=_on_view(c,_on_row(c,id),_on_conf(c),now))
 on_forget_kept(); return out
def _on_same(r,version):
 if version!=r['version']: raise ValueError('Conflict: this page changed since you looked at it, so nothing was put online. Look again')
def online_update_of(id,seen,sure,version,start,revision,files,hosts,actor):
 _owner_actor(actor); now=time.time()
 with connect() as c:
  r=_on_row(c,id); _on_must_be_on(c); _on_same(r,version); plan=_on_plan(c,r['project'],start,revision,files,hosts,r['name'],r); _on_agreed(plan,seen,sure)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_on_row(c,id); _on_must_be_on(c); _on_same(r,version)
  if c.execute('SELECT COALESCE(sum(size),0) FROM online_pages WHERE id<>?',(id,)).fetchone()[0]+plan['size']>ON_ALL: raise ValueError(f'The pages of this hub may hold {ON_ALL>>20} MB together: remove one first')
  kept,size=_on_store(c,id,plan)
  c.execute('UPDATE online_pages SET start=?,root=?,revision=?,files=?,hosts=?,size=?,put=?,by=?,version=version+1 WHERE id=?',(plan['start'],plan['root'],plan['revision'],json.dumps(kept),json.dumps(plan['hosts']),size,now,_sl_by(actor)[:120],id))
  out=dict(id=id,project=r['project'],page=_on_view(c,_on_row(c,id),_on_conf(c),now))
 on_forget_kept(); return out
def online_set_of(id,name,days,on,actor):
 _owner_actor(actor); now=time.time()
 if name is None and days is None and on is None: raise ValueError('Say what to change')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_on_row(c,id); sets={}
  if name is not None:
   sets['name']=_on_free(c,name,id)
  if days is not None: sets['expires']=_on_end(days,now)
  if on is not None:
   if on is not True: raise ValueError('on is true, or left out: online_down takes a page down')
   _on_must_be_on(c); sets.update(off=None,off_by='')
  c.execute(f"UPDATE online_pages SET {','.join(k+'=?' for k in sets)},version=version+1 WHERE id=?",(*sets.values(),id))
  out=dict(id=id,project=r['project'],page=_on_view(c,_on_row(c,id),_on_conf(c),now))
 on_forget_kept(); return out
def online_down_of(id,actor):
 _sl_owner_or_security(actor,'take a page down')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_on_row(c,id)
  if not r['off']: c.execute('UPDATE online_pages SET off=?,off_by=?,version=version+1 WHERE id=?',(time.time(),_sl_by(actor)[:120],id))
 on_forget_kept(); return dict(id=id,project=r['project'],state='off')
def online_remove_of(id,actor):
 _sl_owner_or_security(actor,'remove a page')
 with connect() as c: c.execute('BEGIN IMMEDIATE'); r=_on_row(c,id); on_forget(c,'id=?',(id,))
 return dict(removed=id,project=r['project'])

# ---- the lists -------------------------------------------------------------------------------------------------------------------------------------------------------
def online_address(host,name): return f"http{'' if host.split(':')[0].endswith('.localhost') else 's'}://{name}.{host}/" if host else ''   # .localhost: a hub on this computer alone, opened over plain http
def _on_view(c,r,conf,now,latest=None):
 p=c.execute('SELECT name,revision FROM projects WHERE id=?',(r['project'],)).fetchone(); files=json.loads(r['files'])
 return dict(id=r['id'],project=r['project'],project_name=p['name'] if p else '',name=r['name'],address=online_address(conf['host'],r['name']),start=r['start'],revision=r['revision'],latest=p['revision'] if p else None,files=len(files),size=r['size'],
  hosts=json.loads(r['hosts']),first=r['first'],put=r['put'],by=r['by'],expires=r['expires'],state=_sl_state(r,now),open=conf['on'] and _sl_state(r,now)=='on',off=r['off'],off_by=r['off_by'],views=r['views'],last_view=r['last_view'],
  day_bytes=r['day_bytes'] if r['day']==_on_day(now) else 0,version=r['version'])
def _on_behind(c,r,view):
 """How many of a page's files are other in the project now."""
 if view['latest']==r['revision'] or not view['latest']: return 0
 try: man=_manifest(c,r['project'],view['latest'])
 except ValueError: return 0
 return sum(man.get((r['root']+'/' if r['root'] else '')+k)!=v['hash'] for k,v in json.loads(r['files']).items())
def online_pages_of(project,actor):
 if not isinstance(project,str): raise ValueError('project_id is text')
 role=_sl_role(actor); now=time.time(); online_flush()
 with connect() as c:
  if project and not c.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone(): raise ValueError('Project not found')
  conf=_on_conf(c); rows=[dict(r) for r in c.execute(f"SELECT * FROM online_pages{' WHERE project=?' if project else ''} ORDER BY put DESC,id",(project,) if project else ()).fetchall()]; pages=[]
  for r in rows: v=_on_view(c,r,conf,now); pages.append(dict(v,behind=_on_behind(c,r,v)))
  return dict(on=conf['on'],host=conf['host'],reached=_SEEN[0] or None,check=online_address(conf['host'],ON_CHECK),pages=pages,may_make=role=='owner',may_stop=role in ('owner','security'),days=list(ON_DAYS),max=ON_MAX,
   limits=dict(files=ON_FILES,file=ON_FILE,size=ON_SIZE,day=ON_DAY),reopens=0 if conf['on'] else c.execute('SELECT count(*) FROM online_pages WHERE off IS NULL AND (expires IS NULL OR expires>?)',(now,)).fetchone()[0])

# ---- the answering side (hubweb/online_site.py) -----------------------------------------------------------------------------------------------------------------------------
_COUNTS={}; _COUNT_LOCK=threading.Lock(); _FLUSHED=[0.0]     # page: [views, bytes, last view], not written down yet
ON_LOOK_EVERY=3                                              # seconds a found page is remembered; every change of one empties it at once (online_store.on_forget_kept)
def _on_day(now): return time.strftime('%Y-%m-%d',time.gmtime(now))
def online_find(name):
 """The page of this name, or None. Whether it answers now is online_open's to say, on every request."""
 now=time.monotonic(); turn=_TURN[0]; hit=_KEPT.get(name)
 if hit and now-hit[0]<ON_LOOK_EVERY: return hit[1]
 if online_unknown(name) or name not in online_names(): return None
 with connect() as c:
  r=c.execute('SELECT * FROM online_pages WHERE name=?',(name,)).fetchone() if _on_conf(c)['on'] else None
  if r and not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): r=None
 page=None
 if r: r=dict(r); page=dict(id=r['id'],name=name,files=json.loads(r['files']),first=r['start'][len(r['root'])+1:] if r['root'] else r['start'],hosts=json.loads(r['hosts']),off=r['off'],expires=r['expires'],day=r['day'],sent=r['day_bytes'],version=r['version'])
 if len(_KEPT)>500: _KEPT.clear()
 if turn==_TURN[0] and now>_HOLD[0]: _KEPT[name]=(now,page)
 return page
_NAMES=[-9.0,-1,frozenset()]   # when the names of all pages were read, after which change, and the names
def _names_new():
 every=1 if time.monotonic()<_HOLD[0] else ON_LOOK_EVERY; return _NAMES[1]==_TURN[0] and time.monotonic()-_NAMES[0]<every
def online_names():
 if not _names_new():
  turn=_TURN[0]; at=time.monotonic()
  with connect() as c: names=frozenset(r[0] for r in c.execute('SELECT name FROM online_pages').fetchall())
  _NAMES[:]=[at,turn,names]
 return _NAMES[2]
def online_unknown(name):
 """Whether no page has this name, told without the database: somebody who tries names costs the hub nothing."""
 return _names_new() and name not in _NAMES[2]
def online_turn(): return _TURN[0]
def online_kept(name):
 """The page of this name when it was found a moment ago, without asking the database."""
 hit=_KEPT.get(name); return hit[1] if hit and time.monotonic()-hit[0]<ON_LOOK_EVERY else None
def online_open(page): return page is not None and not page['off'] and not (page['expires'] and page['expires']<=time.time())
def online_file(page,hash):
 with connect() as c: r=c.execute('SELECT data,gz FROM online_files WHERE page=? AND hash=?',(page,hash)).fetchone()
 return (bytes(r[0]),bytes(r[1]) if r[1] is not None else None) if r else None
def online_spent(page):
 """The bytes a page has sent today."""
 got=_COUNTS.get(page['id']); return (page['sent'] if page['day']==_on_day(time.time()) else 0)+(got[1] if got else 0)
def online_count(id,bytes_,view):
 with _COUNT_LOCK:
  got=_COUNTS.setdefault(id,[0,0,None]); got[0]+=view; got[1]+=bytes_
  if view: got[2]=time.time()
def online_due(): return bool(_COUNTS) and time.monotonic()-_FLUSHED[0]>15
def online_flush():
 """Write the counts down. A database that is busy keeps them here for the next time."""
 with _COUNT_LOCK: got=dict(_COUNTS); _COUNTS.clear(); _FLUSHED[0]=time.monotonic()
 if not got: return
 day=_on_day(time.time())
 try:
  with connect() as c:   # what is remembered goes too: it holds yesterday's figure
   for id,(views,sent,last) in got.items():
    c.execute('UPDATE online_pages SET views=views+?,last_view=COALESCE(?,last_view),day_bytes=CASE WHEN day=? THEN day_bytes ELSE 0 END+?,day=? WHERE id=?',(views,last,day,sent,day,id))
  _KEPT.clear()
 except Exception:
  with _COUNT_LOCK:
   for id,(views,sent,last) in got.items(): had=_COUNTS.setdefault(id,[0,0,None]); had[0]+=views; had[1]+=sent; had[2]=had[2] or last
