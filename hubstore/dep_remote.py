"""Package registries and the OSV advisory database for the dependency tracker (hub 1.90.0, docs/dependencies.md). hubstore/deps.py decides
what to check; this is the only part that talks out, and _dep_http is the one place a request leaves the hub (the tests replace it with fakes
in hub_tests/deps_cases.py).

Latest versions come from each ecosystem's public registry: PyPI, npm, crates.io, the Go module proxy, RubyGems, Packagist, NuGet and Maven
Central. Known security issues come from OSV (https://osv.dev), which gathers the GitHub, PyPI, Go, RustSec and other advisory databases:
one batch query for the project's packages and versions, then each advisory once (cached). Only package names and versions are sent, never
code, paths or project names. Nothing is sent for a project until its owner turns the tracker on, and AI_DEP_LOOKUPS=0 turns every lookup off
on a hub that must not reach the internet (lists and board scans still work).

Every address is a fixed public https registry: the name is looked up and checked like an event webhook's (hubstore/webhooks.py; never this
computer or a private address), the connection goes to the address that was checked, redirects are never followed and answers are capped."""
import http.client, json, os, re, time
from datetime import datetime
from urllib.parse import quote, urlsplit
from hubstore.webhooks import _PinnedHTTPS, _wh_address

DEP_TIMEOUT=15
DEP_ANSWER_MAX=8*1024*1024
OSV_BATCH_MAX=500
ECOSYSTEMS=('pypi','npm','cargo','go','rubygems','composer','nuget','maven','other')
ECO_WORDS=dict(pypi='Python (PyPI)',npm='JavaScript (npm)',cargo='Rust (crates.io)',go='Go',rubygems='Ruby (RubyGems)',composer='PHP (Packagist)',
 nuget='.NET (NuGet)',maven='Java (Maven)',other='Other (listed only)')
OSV_NAMES=dict(pypi='PyPI',npm='npm',cargo='crates.io',go='Go',rubygems='RubyGems',composer='Packagist',nuget='NuGet',maven='Maven')
DEP_ALIASES={'python':'pypi','pip':'pypi','py':'pypi','node':'npm','javascript':'npm','js':'npm','yarn':'npm','pnpm':'npm','rust':'cargo',
 'crates':'cargo','crates.io':'cargo','golang':'go','ruby':'rubygems','gem':'rubygems','gems':'rubygems','php':'composer','packagist':'composer',
 'dotnet':'nuget','.net':'nuget','csharp':'nuget','java':'maven','gradle':'maven','kotlin':'maven'}

class DepError(Exception):
 """A registry or OSV did not answer usefully: message (for the owner) and kind (off, missing, net, big, other)."""
 def __init__(self,message,kind='other'): super().__init__(message); self.kind=kind

def dep_lookups_on(): return os.environ.get('AI_DEP_LOOKUPS','1').strip().lower() not in ('0','false','no','off')

def dep_ecosystem(v):
 """The ecosystem's short name from what a person or an agent wrote (Python, PyPI, npm, Rust...); 'other' when it is not one the hub knows."""
 s=str(v or '').strip().lower()
 s=DEP_ALIASES.get(s,s)
 return s if s in ECOSYSTEMS else 'other'

def _dep_http(method,url,body=None,headers=None,limit=DEP_ANSWER_MAX,seconds=0):
 """One request to a public registry or OSV, to the address that was checked. Returns (status, body bytes). The tests replace this.
 1.272.0: limit bytes at most, whatever the answer says of its size, and with seconds the whole answer in that time, so one sent drop by drop ends too."""
 if not dep_lookups_on(): raise DepError('Lookups are turned off on this hub (AI_DEP_LOOKUPS=0)','off')
 u=urlsplit(url)
 if u.scheme!='https': raise DepError('Only https registries are used','other')
 port=u.port or 443
 try: ip=_wh_address(u.hostname,port,False)
 except ValueError as e: raise DepError(str(e),'net') from None
 conn=_PinnedHTTPS(u.hostname,ip,port,min(DEP_TIMEOUT,seconds) if seconds else DEP_TIMEOUT); end=time.monotonic()+seconds
 try:
  h={'User-Agent':'AI-Hub-Dependency-Tracker/1','Accept':'application/json',**(headers or {})}
  if body is not None: h['Content-Type']='application/json'
  conn.request(method,(u.path or '/')+('?'+u.query if u.query else ''),body=body,headers=h)
  r=conn.getresponse(); data=b'' if seconds else r.read(limit+1)
  while seconds and len(data)<=limit:
   part=r.read1(65536)
   if not part: break
   data+=part
   if time.monotonic()>end: raise DepError(f'{u.hostname} took too long to answer','net')
  if len(data)>limit: raise DepError(f'{u.hostname} answered with too much','big')
  return r.status,data
 except (OSError,http.client.HTTPException) as e: raise DepError(f'Could not reach {u.hostname}: {e.__class__.__name__}','net') from None
 finally: conn.close()

def _dep_json(method,url,body=None):
 status,data=_dep_http(method,url,None if body is None else json.dumps(body).encode())
 if status==404: raise DepError('Not found in the registry','missing')
 if status==429: raise DepError('The registry asked the hub to slow down; tried again at the next check','net')
 if status>=400: raise DepError(f'The registry answered {status}','other')
 try: return json.loads(data or b'null')
 except ValueError: raise DepError('The registry answered with something that is not JSON','other') from None

# ---- versions --------------------------------------------------------------------------------------------------------------------------
DEP_NUM_RE=re.compile(r'(\d+(?:\.\d+){0,3})([-+.]?[0-9A-Za-z.\-+]*)')
DEP_PRE_RE=re.compile(r'(?:^|[.\-+_\d])(?:a|b|rc|alpha|beta|pre|preview|dev|snapshot|canary|next|nightly|insiders)(?:[.\-_]?\d*)',re.I)
def dep_pinned(spec):
 """The version a requirement points at: '1.2.3' for '1.2.3', '==1.2.3', '^1.2.3', '~=1.2', '>=1.2.3,<2' or 'v1.2.3'; '' when it names none
 (such as '*', 'latest', a Git address or a path)."""
 s=str(spec or '').strip()
 if not s or s in ('*','latest','x') or '://' in s or s.startswith(('git+','file:','link:','workspace:','./','../','/')): return ''
 m=re.search(r'(?<![\w.])v?(\d+(?:\.\d+){0,3}(?:[-+.]?(?:a|b|rc|alpha|beta|pre|dev|post)[.\-]?\d*)?)',s)
 return m.group(1) if m else ''

def dep_parts(v):
 """A version as a sortable key: its numbers (three at least), then whether it is a final release."""
 m=DEP_NUM_RE.search(str(v or ''))
 if not m: return None
 nums=[int(x) for x in m.group(1).split('.')]+[0,0,0]
 return tuple(nums[:4]),not DEP_PRE_RE.search(m.group(2) or '')

def dep_prerelease(v):
 p=dep_parts(v)
 return bool(p) and not p[1]

def dep_newer(a,b):
 """Whether version b is newer than version a."""
 pa,pb=dep_parts(a),dep_parts(b)
 if not pa or not pb: return False
 return pb>pa

def dep_update_kind(current,latest):
 """'' (current or unknown), 'major', 'minor', 'patch' or 'newer' (only a fourth number or a pre-release moved)."""
 pa,pb=dep_parts(current),dep_parts(latest)
 if not pa or not pb or not pb>pa: return ''
 for i,word in enumerate(('major','minor','patch')):
  if pb[0][i]!=pa[0][i]: return word
 return 'newer'

# ---- latest versions -------------------------------------------------------------------------------------------------------------------
GO_ESC=re.compile('[A-Z]')
def _dep_go_path(name): return GO_ESC.sub(lambda m:'!'+m.group(0).lower(),name)
DEP_NAME_RE=re.compile(r'[A-Za-z0-9@][A-Za-z0-9._~@/:+\-]{0,213}')

def dep_latest(eco,name):
 """The newest final version of a package in its registry (a pre-release only when it has nothing else). DepError when it can't tell."""
 if eco not in OSV_NAMES: raise DepError('Not checked: the hub knows no registry for this kind','other')
 if not DEP_NAME_RE.fullmatch(name or ''): raise DepError('Not a package name the registry takes','other')
 if eco=='pypi':
  j=_dep_json('GET','https://pypi.org/pypi/'+quote(name,safe='')+'/json')
  v=((j or {}).get('info') or {}).get('version')
 elif eco=='npm':
  j=_dep_json('GET','https://registry.npmjs.org/'+quote(name,safe='@')+'/latest')
  v=(j or {}).get('version')
 elif eco=='cargo':
  j=_dep_json('GET','https://crates.io/api/v1/crates/'+quote(name,safe=''))
  c=(j or {}).get('crate') or {}; v=c.get('max_stable_version') or c.get('newest_version') or c.get('max_version')
 elif eco=='go':
  j=_dep_json('GET','https://proxy.golang.org/'+quote(_dep_go_path(name),safe='/!')+'/@latest')
  v=(j or {}).get('Version')
 elif eco=='rubygems':
  j=_dep_json('GET','https://rubygems.org/api/v1/versions/'+quote(name,safe='')+'/latest.json')
  v=(j or {}).get('version')
  if v=='unknown': raise DepError('Not found in the registry','missing')
 elif eco=='composer':
  if '/' not in name: raise DepError('A Packagist name is vendor/package','other')
  j=_dep_json('GET','https://repo.packagist.org/p2/'+quote(name.lower(),safe='/')+'.json')
  vs=[x.get('version') for x in ((j or {}).get('packages') or {}).get(name.lower()) or [] if isinstance(x,dict)]
  v=_dep_best([str(x).lstrip('v') for x in vs if x])
 elif eco=='nuget':
  j=_dep_json('GET','https://api.nuget.org/v3-flatcontainer/'+quote(name.lower(),safe='')+'/index.json')
  v=_dep_best([str(x) for x in (j or {}).get('versions') or []])
 else:   # maven: group:artifact
  if ':' not in name: raise DepError('A Maven name is group:artifact','other')
  g,a=name.split(':',1)
  j=_dep_json('GET','https://search.maven.org/solrsearch/select?q='+quote(f'g:"{g}" AND a:"{a}"',safe='')+'&rows=1&wt=json')
  docs=((j or {}).get('response') or {}).get('docs') or []
  v=docs[0].get('latestVersion') if docs and isinstance(docs[0],dict) else None
 if not isinstance(v,str) or not v.strip(): raise DepError('The registry named no version','missing')
 return v.strip()[:64]

def _dep_best(versions):
 """The newest final version in a list, else the newest of all."""
 keyed=[(dep_parts(v),v) for v in versions if dep_parts(v)]
 if not keyed: return None
 final=[k for k in keyed if k[0][1]]
 return max(final or keyed)[1]

# ---- advisories (OSV) ------------------------------------------------------------------------------------------------------------------
def dep_osv_ids(items):
 """For [(ecosystem, name, version)], the OSV advisory ids that affect each one (a list per item, in order). Items with no OSV ecosystem or
 no version get []."""
 out=[[] for _ in items]; ask=[(i,e,n,v) for i,(e,n,v) in enumerate(items) if e in OSV_NAMES and v]
 for start in range(0,len(ask),OSV_BATCH_MAX):
  chunk=ask[start:start+OSV_BATCH_MAX]
  queries=[{'package':{'ecosystem':OSV_NAMES[e],'name':n},'version':v} for _,e,n,v in chunk]
  j=_dep_json('POST','https://api.osv.dev/v1/querybatch',{'queries':queries})
  results=(j or {}).get('results') or []
  for k,(i,_,_,_) in enumerate(chunk):
   r=results[k] if k<len(results) and isinstance(results[k],dict) else {}
   out[i]=sorted({str(x.get('id'))[:80] for x in r.get('vulns') or [] if isinstance(x,dict) and x.get('id')})
 return out

DEP_SEVERITIES=('critical','high','moderate','low','unknown')
def _dep_severity(j):
 s=str(((j.get('database_specific') or {}).get('severity')) or '').lower()
 if s=='medium': s='moderate'
 if s in DEP_SEVERITIES: return s
 for e in j.get('severity') or []:   # a CVSS score where the advisory gives one
  score=str(e.get('score') or '') if isinstance(e,dict) else ''
  try: n=float(score)
  except ValueError: continue
  return 'critical' if n>=9 else 'high' if n>=7 else 'moderate' if n>=4 else 'low'
 return 'unknown'

def dep_osv_vuln(vid):
 """One advisory, cut down to what the tracker shows: id, aliases (CVE ids), summary, severity, the versions that fix it per package, link."""
 if not re.fullmatch(r'[A-Za-z0-9._:\-]{1,80}',vid or ''): raise DepError('Not an advisory id','other')
 j=_dep_json('GET','https://api.osv.dev/v1/vulns/'+quote(vid,safe=''))
 if not isinstance(j,dict): raise DepError('OSV named no advisory','missing')
 fixed={}
 for a in j.get('affected') or []:
  if not isinstance(a,dict): continue
  pkg=a.get('package') or {}; key=(str(pkg.get('ecosystem') or '')+'|'+str(pkg.get('name') or '')).lower()
  for rng in a.get('ranges') or []:
   for ev in (rng or {}).get('events') or []:
    if isinstance(ev,dict) and ev.get('fixed'): fixed.setdefault(key,[]).append(str(ev['fixed'])[:64])
 summary=str(j.get('summary') or '').strip() or str(j.get('details') or '').strip().split('\n',1)[0]
 return dict(id=vid,aliases=[str(x)[:40] for x in (j.get('aliases') or [])[:6]],summary=summary[:240],severity=_dep_severity(j),fixed=fixed,
  link='https://osv.dev/vulnerability/'+quote(vid,safe=''))

def dep_fixed_for(adv,eco,name,version):
 """The first version that fixes an advisory for this package and is newer than version (or any fixed version), or ''."""
 key=(OSV_NAMES.get(eco,'')+'|'+name).lower()
 vs=adv.get('fixed',{}).get(key) or []
 later=sorted((dep_parts(v),v) for v in vs if dep_parts(v) and (not version or dep_newer(version,v)))
 if later: return later[0][1]
 return ''

# ---- what the public list says of a package (1.272.0, hubstore/new_packages.py) ----------------------------------------------------------
FACTS_MAX=3*1024*1024; FACTS_SECONDS=8; FACTS_KEPT=400   # bytes and seconds of one answer; versions kept of one package, the newest ones and those asked for
FACT_SCRIPTS=('preinstall','install','postinstall')
def _facts_json(url):
 status,data=_dep_http('GET',url,None,None,FACTS_MAX,FACTS_SECONDS)
 if status in (404,410): raise DepError('Not in the public list','missing')
 if status==429: raise DepError('the public list asked the hub to slow down','net')
 if status>=300: raise DepError(f'the public list answered {status}','other')   # 3xx too: a list that sends elsewhere is not followed
 try: j=json.loads(data or b'null')
 except (ValueError,RecursionError): raise DepError('the public list answered with something the hub cannot read','other') from None
 if not isinstance(j,dict): raise DepError('the public list answered with something the hub cannot read','other')
 return j
def _facts_at(v):
 try: return datetime.fromisoformat(str(v).replace('Z','+00:00')).timestamp()
 except (ValueError,OverflowError,OSError): return None
def _facts_dict(v): return v if isinstance(v,dict) else {}
def _facts_npm(v):
 """The marks of one npm version: s runs a script on install, w withdrawn, d deprecated."""
 v=_facts_dict(v); sc=_facts_dict(v.get('scripts')); repo=v.get('repository')
 held=str(v.get('version') or '').endswith('-security') and 'security-holder' in json.dumps(repo)
 return ('s' if v.get('hasInstallScript') or any(sc.get(k) for k in FACT_SCRIPTS) or v.get('gypfile') is True else '')+('w' if held else '')+('d' if v.get('deprecated') else '')
def _facts_pypi(files):
 """(first upload, marks) of one PyPI version's files: o has no ready-made file, so installing it runs its own code; w withdrawn."""
 files=[f for f in files if isinstance(f,dict)] if isinstance(files,list) else []
 at=min((a for f in files for a in [_facts_at(f.get('upload_time_iso_8601') or f.get('upload_time'))] if a),default=None)
 return at,('o' if files and not any(f.get('packagetype')=='bdist_wheel' for f in files) else '')+('w' if files and all(f.get('yanked') for f in files) else '')
def dep_facts(eco,name,want=()):
 """What the public list says of an npm or PyPI package: {missing: true}, or first (published when), latest, versions {version: [published when or None,
 marks]}, n (how many it has), gone (taken off the list) and big (an answer too large to take, so only the asked version was looked at). DepError when it
 could not be asked: that is no answer, neither good nor bad."""
 if eco not in ('npm','pypi') or not DEP_NAME_RE.fullmatch(name or ''): raise DepError('Not a package name the public list takes','other')
 want=[w for w in want if w]
 try:
  if eco=='npm':
   j=_facts_json('https://registry.npmjs.org/'+quote(name,safe='@')); times=_facts_dict(j.get('time')); vs=_facts_dict(j.get('versions'))
   got={str(v)[:64]:[_facts_at(times.get(v)),_facts_npm(x)] for v,x in vs.items()}
   first=_facts_at(times.get('created')); latest=_facts_dict(j.get('dist-tags')).get('latest'); gone=not vs
   got.update({v[:64]:[_facts_at(at),'w'] for v,at in times.items() if v not in vs and v not in ('created','modified','unpublished') and v in want})
  else:
   j=_facts_json('https://pypi.org/pypi/'+quote(name,safe='')+'/json'); got={str(v)[:64]:list(_facts_pypi(x)) for v,x in _facts_dict(j.get('releases')).items()}
   first=None; latest=_facts_dict(j.get('info')).get('version'); gone=not got
 except DepError as e:
  if e.kind=='missing': return dict(missing=True)
  if e.kind!='big': raise
  return _facts_big(eco,name,want)
 ats=[a for a,_ in got.values() if a]; first=first or (min(ats) if ats else None)
 keep=set(sorted(got,key=lambda v:got[v][0] or 0,reverse=True)[:FACTS_KEPT])|{w for w in want if w in got}|({latest} if latest in got else set())
 return dict(first=first,latest=str(latest or '')[:64],versions={v:got[v] for v in got if v in keep},n=len(got),gone=gone,big=False)
def _facts_or_none(url):
 try: return _facts_json(url)
 except DepError as e:
  if e.kind!='missing': raise
  return None
def _facts_big(eco,name,want):
 """A package whose whole record is too large, which only one with a long history has: the versions asked for are looked at one by one, three at most. npm says no
 time there, so deps.dev is asked."""
 out=dict(first=None,latest='',versions={},n=0,gone=False,big=True)
 for version in (want or [''])[:3]:
  v=quote(version,safe='')
  j=_facts_or_none('https://registry.npmjs.org/'+quote(name,safe='@')+'/'+(v or 'latest') if eco=='npm' else 'https://pypi.org/pypi/'+quote(name,safe='')+('/'+v if v else '')+'/json')
  got=str((_facts_dict((j or {}).get('info')) if eco=='pypi' else j or {}).get('version') or '')[:64]
  if not got: continue
  if eco=='pypi': at,marks=_facts_pypi(j.get('urls'))
  else: at=_facts_at((_facts_or_none('https://api.deps.dev/v3/systems/npm/packages/'+quote(name,safe='')+'/versions/'+quote(got,safe='')) or {}).get('publishedAt')); marks=_facts_npm(j)
  out['versions'][got]=[at,marks]; out['n']+=1; out['latest']=out['latest'] or ('' if version else got)
 return out
