"""What a project's package lists and lock files name (hub 1.272.0, for hubstore/new_packages.py, docs/new-packages.md): the packages with their version, and every place
a package comes from that is not the public list (a git address, a URL, another list, a lock file that fetches one package under another's name).

Read: package.json, package-lock.json, npm-shrinkwrap.json, yarn.lock, pnpm-lock.yaml, .npmrc, .yarnrc, .yarnrc.yml; requirements*.txt, pyproject.toml, Pipfile, Pipfile.lock,
poetry.lock, uv.lock, pdm.lock, pip.conf, uv.toml; and by hubstore/deps.py go.mod, Cargo.toml and composer.json; also what those point at, whatever its name: -r and -c of a
requirements file, the workspaces of a package.json (pl_refs). PL_OTHER are known and not read. The text is an agent's: it is only taken apart here, never run, and an address
loses its user, password and query. What npm, pip and the others would take in a spelling that is not read here makes the file one "the hub cannot read", which waits for a
yes: never one that names nothing."""
import fnmatch, json, posixpath, re, shlex
from urllib.parse import unquote, urlsplit
from hubstore.dep_remote import DEP_NAME_RE
from hubstore.deps import DEP_SKIP_DIRS, _dp_cargo, _dp_composer, _dp_gomod, _dp_toml

PL_FILE_MAX=8*1024*1024; PL_FILES=300; PL_BYTES=48*1024*1024   # one file, files of one look, all of them together
PL_HOSTS={'npm':('registry.npmjs.org','registry.yarnpkg.com'),'pypi':('pypi.org','files.pythonhosted.org','pypi.python.org')}
PL_OTHER=('Cargo.lock','go.sum','composer.lock','Gemfile','Gemfile.lock','bun.lock','bun.lockb','environment.yml','setup.py','setup.cfg','*.csproj','packages.config','packages.lock.json','pom.xml','build.gradle','build.gradle.kts',
 'package.json5','package.yaml','pnpm-workspace.yaml','bunfig.toml','pixi.toml')
_ANY='[^\\s"\',}\\]]+'

def _clean(v): return ''.join(ch if ch.isprintable() else '?' for ch in v)   # no control or half signs: neither a database nor a page takes them
def pl_name(eco,name):
 """A name as the public list compares it (PyPI: small letters, and one dash for any dash, dot or underscore). Kept to 215 signs: one more than a list takes."""
 name=_clean(str(name or '').strip())
 return re.sub(r'[-_.]+','-',name).lower() if eco=='pypi' else name
def pl_addr(v):
 """An address as shown and compared: its host and path, without user, password, query or the commit after a #."""
 v=str(v or '').strip()
 v=re.sub(r'^git@([^:/]+):',r'ssh://\1/',v)
 try: u=urlsplit(v if '://' in v else '//'+v); host=(u.hostname or '')+(f':{u.port}' if u.port else '')
 except ValueError: return 'an address the hub cannot read'
 path=unquote(u.path).rstrip('/')
 if host=='codeload.github.com': host,path='github.com','/'.join(path.split('/')[:3])   # github's own download address of the same place
 return _clean(host+path.removesuffix('.git'))[:300]
def pl_host(v): return pl_addr(v).split('/',1)[0].lower()
def _dep(eco,name,spec='',version='',direct=True,script=False,host=''): return ('dep',eco,pl_name(eco,name)[:215],_clean(str(spec or ''))[:120],_clean(str(version or ''))[:64],direct,script,host)
def _src(eco,name,addr,what): return ('src',eco,pl_name(eco,name)[:215],pl_addr(addr),what)
def _local(v): return str(v).lower().startswith(('./','../','.\\','..\\','/','~/','file:','link:','portal:','workspace:')) or str(v) in ('.','..')

# ---- npm --------------------------------------------------------------------------------------------------------------------------------
def _npm_spec(name,v):
 """One entry of a package.json's lists."""
 v=str(v or '').strip()
 if _local(v): return
 if v.lower().startswith('catalog:'): v=''   # pnpm: its version stands in pnpm-workspace.yaml
 if v.lower().startswith('npm:'):   # another package under this name
  m=re.match(r'(?i:npm):(@?[^@]+)(?:@(.*))?$',v)
  if m: yield _dep('npm',m.group(1),m.group(2) or '')
 elif '://' in v or v.startswith(('git@','github:','gitlab:','bitbucket:','gist:')) or re.search(r'[:/]',v.split(' ',1)[0]):   # no version rule has either sign in it
  short=re.fullmatch(r'(?i:(github|gitlab|bitbucket):)?([\w.-]+/[\w.-]+)(?:#.*)?',v)
  yield _src('npm',name,'https://'+{'gitlab':'gitlab.com','bitbucket':'bitbucket.org'}.get((short.group(1) or '').lower(),'github.com')+'/'+short.group(2) if short else v.split('#',1)[0].removeprefix('git+'),'address')
 else: yield _dep('npm',name,v)
def _npm_nested(d,depth=0,up=''):   # overrides and resolutions: "a/b" or {"a": {"b": "1", ".": "2"}}
 for k,v in d.items():
  if k=='.' and up: k=up
  if isinstance(v,str) and not v.startswith('$'): yield from _npm_spec(re.sub(r'(?<=.)@.*$','',re.search(r'(@[^/]+/)?[^/]+$',k).group(0) if re.search(r'(@[^/]+/)?[^/]+$',k) else k),v)
  elif isinstance(v,dict) and depth<8: yield from _npm_nested(v,depth+1,k)
def _package_json(text):
 j=json.loads(text)
 if not isinstance(j,dict): return
 if isinstance(j.get('name'),str): yield ('own','npm',j['name'][:215])
 for key in ('dependencies','devDependencies','optionalDependencies','peerDependencies'):   # npm installs peers too
  if isinstance(j.get(key),dict):
   for name,v in j[key].items(): yield from _npm_spec(name,v)
 for key in ('overrides','resolutions'):
  if isinstance(j.get(key),dict): yield from _npm_nested(j[key])
 if isinstance(j.get('pnpm'),dict) and isinstance(j['pnpm'].get('overrides'),dict): yield from _npm_nested(j['pnpm']['overrides'])
 spaces=j.get('workspaces'); spaces=spaces.get('packages') if isinstance(spaces,dict) else spaces
 for w in spaces if isinstance(spaces,list) else ():
  if isinstance(w,str) and not w.startswith('!'): yield ('ref','npm',w[:300])
def _npm_locked(name,version,url,script=False):
 """One package of a lock file: its name and version, and where it is fetched from when that is not the public list, or is another package there."""
 url=str(url or '')
 if url and '://' not in url and not url.startswith('git@'): url=''
 host=pl_host(url) if url else ''
 if url and (url.startswith(('git','ssh:')) or host in ('github.com','codeload.github.com','gitlab.com','bitbucket.org')): yield _src('npm',name,url.removeprefix('git+'),'address'); return
 if host and host not in PL_HOSTS['npm']: yield _src('npm','',host,'list'); yield _dep('npm',name,'',version,False,script,host); return
 if host:
  at=posixpath.normpath(pl_addr(url)); got=re.match(r'[^/]+/((?:@[^/]+/)?[^/]+)/-/(?:.*/)?([^/]+)$',at)   # with its ../ gone, as it is fetched
  if not got: yield _src('npm',name,at,'address'); return
  if got.group(1).lower()!=name.lower(): yield _src('npm',name,host+'/'+got.group(1),'other')   # the lock file fetches another package under this name
  base=name.rsplit('/',1)[-1].lower()+'-'; file=got.group(2)
  if file.lower().startswith(base) and file.endswith('.tgz') and file[len(base):-4].split('+')[0]!=str(version or '').split('+')[0]: yield _dep('npm',name,'',file[len(base):-4],False,script,host)   # what is fetched, whatever version stands beside it
 yield _dep('npm',name,'',version,False,script,host)
def _package_lock(text):
 j=json.loads(text)
 if not isinstance(j,dict): return
 if isinstance(j.get('packages'),dict):
  for key,v in j['packages'].items():
   if not isinstance(v,dict) or v.get('link'): continue
   if 'node_modules/' not in key:
    if isinstance(v.get('name'),str): yield ('own','npm',v['name'][:215])
    continue
   name=v['name'] if isinstance(v.get('name'),str) else key.rsplit('node_modules/',1)[1]
   yield from _npm_locked(name,v.get('version'),v.get('resolved'),bool(v.get('hasInstallScript')))
 todo=[j.get('dependencies')]
 while todo:
  d=todo.pop()
  for name,v in (d.items() if isinstance(d,dict) else ()):
   if not isinstance(v,dict): continue
   ver=str(v.get('version') or ''); alias=re.match(r'npm:(@?[^@]+)@(.+)$',ver)
   if alias: name,ver=alias.groups()
   if not _local(ver): yield from _npm_locked(name,ver if '://' not in ver else '',v.get('resolved') or (ver if '://' in ver else ''))
   todo.append(v.get('dependencies'))
def _yarn_lock(text):
 name=''; version=url=''; local=seen=False
 def done():
  if name and not local: yield from _npm_locked(name,version,url)
 for line in text.splitlines()+['x']:
  if line and not line[0].isspace() and not line.startswith('#') and line.rstrip()!=':':
   yield from done()
   name=version=url=''; local=seen=False; line=re.sub(r'\s+#.*$','',line); long=line.startswith('? ')   # yarn 2 writes a key of over 1024 signs in two lines: "? key" and ":"
   m=re.match(r'(?:\? )?"?(@?[^@"\s]+)@([^"]*)',line)
   if line!='x' and not re.match(r'"?__metadata"?:\s*$|---',line) and not (m and (long or line.endswith(':'))): raise ValueError('a line of another form')
   if m and line!='x':
    name=m.group(1); alias=re.match(r'npm:(@?[^@,]+)@',m.group(2))
    if alias: name=alias.group(1)
   continue
  if name and line.strip() and line.lstrip()[0]!='#' and line.rstrip()!=':':   # what is the package's own stands two spaces in; deeper, "version" is a package it needs
   if line[:2]!='  ' or line[2]==' ' and not seen: raise ValueError('a line of another form')
   seen=True
  m=re.match(r'  ["\']?(version|resolved|resolution)["\']?:?\s+["\']?([^"\'\s]+)',line)
  if not m or not name: continue
  if m.group(1)=='version': version=m.group(2)
  elif m.group(1)=='resolved': url=m.group(2)
  else:   # yarn 2 and later: "name@npm:1.2.3", "name@workspace:.", "name@https://github.com/..."
   kind=re.match(r'(@?[^@]+)@(.*)$',m.group(2))
   if kind:
    where=kind.group(2); local=where.startswith(('workspace:','patch:','portal:','link:','file:'))
    if where.startswith('npm:'): name=kind.group(1)
    elif not local: url=where
def _pnpm_lock(text):
 on=False; key=None; version=url=''; script=False   # key: the package's name, '' for one that lies in the project, None before the first
 odd=ValueError('a line of another form')
 for line in text.splitlines()+['end:']:
  if line and not line[0].isspace():
   if key: yield from _npm_locked(key,version,url,script)
   key=None; top=re.match(r'["\']?(\w+)["\']?\s*:\s*(.*)$',line)
   if not top and line[0]!='#' and line.strip() not in ('---','...'): raise odd
   on=bool(top) and top.group(1)=='packages'
   if on and top.group(2) not in ('','{}') and top.group(2)[0]!='#': raise odd
   continue
  if not on or not line.strip() or line.lstrip()[0]=='#': continue
  if line[:2]!='  ' or line[2]==' ' and key is None: raise odd   # each package starts two spaces in
  if line[2] not in ' :':
   if key: yield from _npm_locked(key,version,url,script)
   k=line[2:].rstrip(); long=k.startswith('? ')   # a key of over 1024 signs stands in two lines: "? key" and ": ..."
   if not long and not re.search(r':(?:\s*\{\})?$',k): raise odd
   k=(k[2:] if long else re.sub(r'\s*:(?:\s*\{\})?$','',k)).strip('\'"').lstrip('/'); version=url=''; script=False
   if re.match(r'(?:(?:@[^/]+/)?[^@/]+@)?(?:file|link|workspace):',k): key=''; continue
   m=re.match(r'((?:@[^/\s]+/)?[^@/\s(]+)[@/]([^\s(:_]+(?::[^\s(]+)?)',k)
   if not m: raise odd
   key,version=m.groups(); url=version if '://' in version else ''; version='' if url else version; continue
  t=re.search(r'\b(?:tarball|repo)["\']?\s*:\s*[\'"]?('+_ANY+')',line)
  if t and ('://' in t.group(1) or t.group(1).startswith('git@')) and (not url or pl_host(url) in PL_HOSTS['npm']): url=t.group(1)   # one from elsewhere stays
  if re.match(r'\s+["\']?requiresBuild["\']?\s*:\s*true',line): script=True
def _npmrc(text):
 for line in text.splitlines():
  m=re.match(r'\s*["\']?(?:(@[\w.~-]+):)?registry["\']?\s*[=:\s]\s*["\']?([^\s"\']+)',line)
  if m and pl_host(m.group(2)) not in PL_HOSTS['npm']: yield _src('npm',(m.group(1)+'/*') if m.group(1) else '',m.group(2),'scope' if m.group(1) else 'only')
def _yarnrc_yml(text):
 scope=''; inside=False
 for line in text.splitlines():
  if line and not line[0].isspace(): inside=line.lstrip('"\'').startswith('npmScopes'); scope=''
  if line.lstrip().startswith('#'): continue
  m=re.match(r'\s+["\']?@?([\w.-]+)["\']?\s*:\s*$',line)
  if inside and m: scope=m.group(1)
  for m in re.finditer(r'npmRegistryServer["\']?\s*:\s*["\']?([^\s"\'},]+)',line):
   if pl_host(m.group(1)) in PL_HOSTS['npm']: continue
   s='@'+scope+'/*' if inside and line[:1].isspace() and scope else ''; yield _src('npm',s,m.group(1),'scope' if s else 'only')

# ---- Python -----------------------------------------------------------------------------------------------------------------------------
_REQ=re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?:@\s*(\S+)|((?:===|==|~=|!=|>=|<=|>|<)[^;#]*)?)')
def _req_line(line):
 line=line.strip(); scheme=re.match(r'([A-Za-z][\w+.-]+):(?=\S)',line)
 if scheme:   # an address as it stands: git+https:, https:, any spelling
  if scheme.group(1).lower()=='file': return
  egg=re.search(r'[#&]egg=([A-Za-z0-9._-]+)',line); yield _src('pypi',egg.group(1) if egg else '',re.sub(r'(\.git)@[^#]*','\\1',re.sub(r'^\w+\+','',line.split('#',1)[0].split()[0])),'address'); return
 m=_REQ.match(line)
 if not m or _local(line) or re.match(r'[^\s@=<>~!;\[]*(?:[/\\]|\.(?:whl|zip|tar\.gz)\s*(?:;|$))',line): return   # a path in the project
 if m.group(2):
  if not _local(m.group(2)): yield _src('pypi',m.group(1),re.sub(r'(\.git)@[^#]*','\\1',re.sub(r'^\w+\+','',m.group(2).split('#',1)[0])),'address')
 else: yield _dep('pypi',m.group(1),re.sub(r'\s+','',m.group(3) or ''))
_REQ_OPTS={'--index-url':'only','--extra-index-url':'also','--find-links':'also','--editable':'-e','--requirement':'ref','--constraint':'ref'}
_REQ_SHORT={'-i':'only','-f':'also','-e':'-e','-r':'ref','-c':'ref'}
def _index(v,what):
 v=str(v or '').strip('"\'')
 if '://' in v and pl_host(v) not in PL_HOSTS['pypi']: yield _src('pypi','',v,what)
def _req_options(line):
 """The options of one line as pip takes them: several on a line, -ihttps://..., and a long name that is cut short."""
 try: words=shlex.split(line)
 except ValueError: words=line.split()
 i=0
 while i<len(words):
  w=words[i]; i+=1
  if w.startswith('--'): n,eq,v=w.partition('='); what=next((x for o,x in _REQ_OPTS.items() if len(n)>3 and o.startswith(n.lower())),'')
  else: eq=v=w[2:]; what=_REQ_SHORT.get(w[:2],'')
  if not what: continue
  if not eq: v=words[i] if i<len(words) else ''; i+=1
  if what=='-e': yield from _req_line(v)
  elif what=='ref': yield _src('pypi','',v,'address') if '://' in v else ('ref','pypi',v[:300])
  else: yield from _index(v,what)
def _requirements(text):
 for line in re.sub(r'\\\r?\n','',text).splitlines():   # put together as pip does it, with nothing in between
  line=re.sub(r'(^|\s)#.*$','',line).strip()
  if line.startswith('-'): yield from _req_options(line)
  elif line: yield from _req_line(re.sub(r'\s+--\w.*$','',line))
def _pip_conf(text):
 for m in re.finditer(r'(?im)^[ \t]*(?:--)?(index[-_]url|extra[-_]index[-_]url|find[-_]links)[ \t]*[=:]((?:.*)(?:\r?\n[ \t]+.*)*)',text):
  for v in m.group(2).split(): yield from _index(v,'only' if m.group(1).lower().startswith('index') else 'also')
def _table(v): return v if isinstance(v,dict) else {}
def _rows(v): return [x for x in v if isinstance(x,dict)] if isinstance(v,list) else []
def _vcs(v): return next((str(v[k]) for k in ('git','hg','svn','bzr','url','file') if v.get(k)),'')
def _py_specs(v):   # lists of "name>=1" anywhere below
 if isinstance(v,dict):
  for x in v.values(): yield from _py_specs(x)
 for spec in v if isinstance(v,list) else ():
  if isinstance(spec,str): yield from _req_line(spec)
def _py_tools(d,depth=0):
 """The lists of other tools (pdm, hatch, rye, pixi): whatever ends in "dependencies"."""
 for k,v in d.items():
  if isinstance(k,str) and k.endswith('dependencies'):
   if isinstance(v,dict) and not any(isinstance(x,list) for x in v.values()):
    if k!='dependencies': yield from _py_table(v)   # pixi's own "dependencies" are conda's
   else: yield from _py_specs(v)
  elif isinstance(v,dict) and depth<5: yield from _py_tools(v,depth+1)
def _uv_settings(uv):
 """[tool.uv] of a pyproject.toml, and uv.toml."""
 for t in (uv,_table(uv.get('pip'))):
  yield from _index(t.get('index-url'),'only')
  for k in ('extra-index-url','find-links'):
   for v in t[k] if isinstance(t.get(k),list) else [t.get(k)]: yield from _index(v,'also')
 for k in ('override-dependencies','constraint-dependencies','build-constraint-dependencies'): yield from _py_specs(uv.get(k))
 for row in _rows(uv.get('index')): yield from _index(row.get('url'),'only' if row.get('default') is True else 'also')
def _uv_toml(text):
 t=_dp_toml(text)
 if not isinstance(t,dict): raise ValueError('not TOML')
 yield from _uv_settings(t)
def _py_table(d):   # poetry's and Pipfile's lists
 for name,v in _table(d).items():
  if name.lower()=='python': continue
  for one in v if isinstance(v,list) else [v]:
   if isinstance(one,dict):
    if one.get('path'): continue
    at=_vcs(one)
    if at: yield _src('pypi',name,at,'address'); continue
    one=one.get('version') or ''
   yield _dep('pypi',name,'' if str(one)=='*' else str(one))
def _pyproject(text):
 t=_dp_toml(text)
 if not isinstance(t,dict): raise ValueError('not TOML')
 proj,tool=_table(t.get('project')),_table(t.get('tool')); poetry,uv=_table(tool.get('poetry')),_table(tool.get('uv')); srcs=_table(uv.get('sources')); skip=set()
 for x in (proj.get('name'),poetry.get('name')):
  if isinstance(x,str): yield ('own','pypi',pl_name('pypi',x)[:215])
 for name,v in srcs.items():
  for one in v if isinstance(v,list) else [v]:
   one=_table(one)
   if _vcs(one): yield _src('pypi',name,_vcs(one),'address')
   if _vcs(one) or one.get('path') or one.get('workspace'): skip.add(pl_name('pypi',name))
 for group in [proj.get('dependencies'),_table(t.get('build-system')).get('requires'),uv.get('dev-dependencies'),*_table(proj.get('optional-dependencies')).values(),*_table(t.get('dependency-groups')).values()]:
  for spec in group if isinstance(group,list) else ():
   if isinstance(spec,str):
    for x in _req_line(spec):
     if x[2] not in skip: yield x
 yield from _py_table(poetry.get('dependencies')); yield from _py_table(poetry.get('dev-dependencies'))
 for g in _table(poetry.get('group')).values(): yield from _py_table(_table(g).get('dependencies'))
 for row in _rows(poetry.get('source'))+_rows(_table(tool.get('pdm')).get('source')): yield from _index(row.get('url'),'only' if row.get('default') is True or row.get('priority') in ('default','primary') else 'also')
 yield from _uv_settings(uv); yield from _py_tools({k:v for k,v in tool.items() if k not in ('poetry','uv')})
def _pipfile(text):
 t=_dp_toml(text)
 if not isinstance(t,dict): raise ValueError('not TOML')
 yield from _py_table(t.get('packages')); yield from _py_table(t.get('dev-packages')); rows=_rows(t.get('source'))
 for n,row in enumerate(rows):
  yield from _index(row.get('url'),'only' if n==0 else 'also')
def _pipfile_lock(text):
 j=_table(json.loads(text))
 for n,row in enumerate(_rows(_table(j.get('_meta')).get('sources'))): yield from _index(row.get('url'),'only' if n==0 else 'also')
 for part in [k for k in j if k!='_meta']:   # default, develop, and groups by any name
  for name,v in _table(j.get(part)).items():
   v=_table(v)
   if v.get('path'): continue
   if _vcs(v): yield _src('pypi',name,_vcs(v),'address')
   else: yield _dep('pypi',name,'',str(v.get('version') or '').lstrip('='),False)
_LOCK_ODD=re.compile(r'''(?m)^[ \t]+\[\[?[ \t]*["'A-Za-z]|^\[\[?[ \t"']|^\[\[?package[ \t"']|^\[\[package\][ \t]|^\[\[package\]\][ \t]*[^ \t\r\n]|^package\b|^[ \t]*["'](?:name|version|source|package|git|url)["']|^[ \t]+(?:name|version|source|git|url|registry|type)[ \t]*[.=]|^source[^\n]*\\|^(?:name|version|source|git|url|registry|type)[ \t]*(?:\.|=[ \t]*(?:'|"""|"[^"\n]*\\))''')
def _toml_locked(text):
 """The same three, by a TOML reader: slow, for a file that is not written as those tools write it."""
 t=_dp_toml(text)
 if not isinstance(t,dict): raise ValueError('not TOML')
 for p in _rows(t.get('package')):
  name,version,src=str(p.get('name') or ''),str(p.get('version') or ''),_table(p.get('source')); kind=str(src.get('type') or '')
  if not name: raise ValueError('a package without a name')
  if any(k in src for k in ('editable','virtual','directory','path')) or kind in ('directory','file'): yield ('own','pypi',pl_name('pypi',name)[:215]); continue
  if p.get('path') or p.get('directory'): continue
  reg=str(src.get('registry') or (src.get('url') if kind=='legacy' else '') or ''); host=pl_host(reg) if '://' in reg else ''
  if host and host not in PL_HOSTS['pypi']: yield _src('pypi','',host,'list')
  at='' if reg else _vcs(src) or _vcs({k:p.get(k) for k in ('git','url')})
  if at: yield _src('pypi',name,at.split('?',1)[0].split('#',1)[0],'address'); continue
  files=[x.get('url') for x in [_table(p.get('sdist'))]+_rows(p.get('wheels'))+_rows(p.get('files')) if x.get('url')]
  yield from _fetched(name,host,files); yield _dep('pypi',name,'',version,False,False,host)
def _fetched(name,host,urls):
 """A file that a lock file fetches from somewhere else than the public list, or that is another package there."""
 if host and host not in PL_HOSTS['pypi']: return
 mine=pl_name('pypi',name)+'-'
 for u in urls:
  if '://' not in u: continue
  if pl_host(u) not in PL_HOSTS['pypi']: yield _src('pypi',name,u,'address'); return
  if not pl_name('pypi',u.split('#',1)[0].split('?',1)[0].rsplit('/',1)[-1]).startswith(mine): yield _src('pypi',name,pl_host(u)+'/'+u.rsplit('/',1)[-1],'other'); return
def _toml_lock(text):
 """poetry.lock, uv.lock and pdm.lock, read by line: a TOML reader takes seconds on a large one."""
 if _LOCK_ODD.search(text): yield from _toml_locked(text); return
 for block in re.split(r'(?m)^\[\[package\]\]\s*$',text)[1:]:
  head=re.split(r'(?m)^\[',block,maxsplit=1)[0]   # below it stand its tables, where "path" or "version" may be a package it needs
  name=re.search(r'(?m)^name\s*=\s*"([^"]+)"',head); version=re.search(r'(?m)^version\s*=\s*"([^"]+)"',head)
  if not name: raise ValueError('a package without a name')
  src=re.search(r'(?m)^source\s*=\s*\{([^\n]*)\}',head); src=src.group(1) if src else ''
  own=re.search(r'(?:^|,)\s*(?:editable|virtual|directory|path)\s*=\s*"',src); table=re.search(r'(?ms)^\[package\.source\]\s*$(.*?)(?=^\[|\Z)',block)
  if table: src=table.group(1); own=re.search(r'type\s*=\s*"(?:directory|file)"',src)
  if own or re.search(r'(?m)^(?:path|directory)\s*=',head):
   if own: yield ('own','pypi',pl_name('pypi',name.group(1))[:215])
   continue
  reg=re.search(r'registry\s*=\s*"([^"]+)"',src) or (re.search(r'url\s*=\s*"([^"]+)"',src) if re.search(r'type\s*=\s*"legacy"',src) else None); host=pl_host(reg.group(1)) if reg and '://' in reg.group(1) else ''
  if reg and host and host not in PL_HOSTS['pypi']: yield _src('pypi','',host,'list')
  git=None if reg else re.search(r'\b(?:git|url)\s*=\s*"([^"]+)"',src) or re.search(r'(?m)^(?:git|url)\s*=\s*"([^"]+)"',head)
  if git: yield _src('pypi',name.group(1),git.group(1).split('?',1)[0].split('#',1)[0],'address'); continue
  yield from _fetched(name.group(1),host,re.findall(r'\burl\s*=\s*"([^"]+)"',block)); yield _dep('pypi',name.group(1),'',version.group(1) if version else '',False,False,host)

def _plain(fn): return lambda text:(_dep(eco,name,v) for eco,name,v in fn(text))
PL_READERS=(('requirements*.txt',_requirements),('requirements*.in',_requirements),('*requirements.txt',_requirements),('*requirements.in',_requirements),('uv.toml',_uv_toml),('constraints*.txt',_requirements),('pyproject.toml',_pyproject),('Pipfile',_pipfile),('Pipfile.lock',_pipfile_lock),
 ('poetry.lock',_toml_lock),('uv.lock',_toml_lock),('pdm.lock',_toml_lock),('pip.conf',_pip_conf),('pip.ini',_pip_conf),('package.json',_package_json),('package-lock.json',_package_lock),
 ('npm-shrinkwrap.json',_package_lock),('yarn.lock',_yarn_lock),('pnpm-lock.yaml',_pnpm_lock),('.npmrc',_npmrc),('.yarnrc',_npmrc),('.yarnrc.yml',_yarnrc_yml),
 ('composer.json',_plain(_dp_composer)),('Cargo.toml',_plain(_dp_cargo)),('go.mod',_plain(_dp_gomod)))
def pl_reader(path):
 """(pattern, reader) for a file the hub reads, ('', None) for one that names packages and is not read, or None."""
 base=path.rsplit('/',1)[-1]
 if any(('/'+path).find('/'+d)>=0 for d in DEP_SKIP_DIRS): return None
 for pattern,fn in PL_READERS:
  if fnmatch.fnmatchcase(base,pattern): return pattern,fn
 if ('/'+path).rsplit('/',2)[-2]=='requirements' and base.endswith(('.txt','.in')): return PL_READERS[0]
 return ('',None) if any(fnmatch.fnmatchcase(base,p) for p in PL_OTHER) else None
def pl_reader_of(path):
 """The reader for a file that another one points at (pl_refs), whatever its name and folder."""
 return pl_reader(path) or (('package.json',_package_json) if path.rsplit('/',1)[-1]=='package.json' else PL_READERS[0])
def pl_refs(path,got,paths):
 """The files of the project that one file (path, read as got) points at: -r other.txt, and the package.json of its workspaces. paths: all files there are."""
 out=[]; here=posixpath.dirname(path)
 for x in got:
  if x[0]!='ref': continue
  at=posixpath.normpath(posixpath.join(here,x[2]))
  if x[1]=='pypi': out+=[at] if at in paths else []
  else: out+=[p for p in paths if p.endswith('/package.json') and '/node_modules/' not in '/'+p and fnmatch.fnmatchcase(p,at+'/package.json')]   # a * may cross folders here: rather one file too many
 return out
def pl_read(fn,text):
 """What one file names, or None when it cannot be read."""
 try: return list(fn(text))
 except Exception: return None
def pl_odd(eco,name): return eco in ('npm','pypi') and (not DEP_NAME_RE.fullmatch(name) or (eco=='npm' and name.startswith('@')!=('/' in name)))
