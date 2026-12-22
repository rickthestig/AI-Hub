"""The project knowledge graph (hub 1.170.0; GRAPH, the third of the four requested priorities in the next delivery
sequence, docs/orchestration-roadmap.md; docs/project-graph.md).

One graph per project and revision, worked out from what the hub already keeps, so it needs no setup and nothing is stored but a small cache:

- package: the packages the project publishes (pyproject.toml, package.json, Cargo.toml, go.mod, composer.json, read the impact map's way,
  hubstore/impact.py) and the folder each covers; the projects on this hub that use them, and the ones it uses (their manifests and the
  Settings, Dependencies entries); uses someone declared (impact_use_set).
- test: test files (test_*.py, *_test.py, *.test.js and the like, files under tests/) and the modules they import from this project.
- service: the services of its compose file and the folder each builds from.
- check: its checks before going live and its scheduled tests (hubstore/live_checks.py, hubstore/maint_tests.py), with the last revision
  each passed on.
- release: where it deploys (its home computers, deploy targets and release safeguards' known good revisions) and the revision each runs.
- item: requirements, decisions, defects and releases of the impact links (hubstore/impact_links.py) and the files they name.

Every edge says where it comes from: a file at a revision ({project, path, revision}) or a record of the hub ({record, id}), so a person can
open the evidence. graph_trace follows the edges from changed files to the packages, tests, services, checks, projects and releases they
reach. graph_compare tells the edges two revisions do not share.

Who sees what: a project the caller may not read is left out entirely, with its edges, so no name, count or link of it shows through a trace
(the same rule as the impact map, impact._seen). Reads only; nothing is flagged or sent."""
import fnmatch, json, posixpath, re, time
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _label, _manifest, project
from hubstore import impact as _im

GR_TEST=re.compile(r'(^|/)(test_[^/]+\.py|[^/]+_test\.py|[^/]+\.(test|spec)\.[cm]?[jt]sx?|[^/]+_test\.go|[^/]+Test\.java)$|(^|/)(tests?|__tests__|spec)/[^/]+\.(py|[cm]?[jt]sx?|go)$')
GR_SOURCE=re.compile(r'\.(py|[cm]?[jt]sx?|go)$')
GR_TESTS_MAX=400          # test files read per revision
GR_READ=8<<20             # bytes of test files read per revision
GR_NODES_MAX=1500
GR_TRACE_PATHS=200
_CACHE={}; _CACHE_MAX=64  # (project, revision, caller's projects) -> graph

def _node(nodes,id,kind,label,**extra):
 if id not in nodes and len(nodes)<GR_NODES_MAX: nodes[id]=dict(id=id,kind=kind,label=_cut(label,120),**extra)
 return id
def _edge(edges,a,b,kind,source):
 edges.append(dict(source_node=a,target=b,kind=kind,evidence=source))
def _file_src(pid,path,rev): return dict(project=pid,path=path,revision=rev)
def _rec(record,id,**extra): return dict(record=record,id=id,**extra)

# ---- tests and what they import ------------------------------------------------------------------------------------------------------------
_PY_IMPORT=re.compile(r'^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*))',re.M)
_JS_IMPORT=re.compile(r'''(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]''')
def _py_targets(mod,man):
 parts=mod.split('.')
 for n in range(len(parts),0,-1):
  base='/'.join(parts[:n])
  for cand in (base+'.py',base+'/__init__.py'):
   for p in man:
    if p==cand or p.endswith('/'+cand): return p
 return None
def _js_target(test,rel,man):
 base=posixpath.normpath(posixpath.join(posixpath.dirname(test),rel))
 for cand in (base,base+'.js',base+'.ts',base+'.mjs',base+'.cjs',base+'.jsx',base+'.tsx',base+'/index.js',base+'/index.ts'):
  if cand in man: return cand
 return None
def _tests(man,read):
 """{test path: [module paths it imports]} for this revision's test files (read within a budget)."""
 out={}; budget=[GR_READ]
 for path in sorted(p for p in man if GR_TEST.search(p) and not _im._skipped(p))[:GR_TESTS_MAX]:
  text=read(man[path],budget) or ''
  hits=set()
  if path.endswith('.py'):
   for a,b in _PY_IMPORT.findall(text):
    for mod in ([a] if a else [m.strip() for m in b.split(',')]):
     t=_py_targets(mod,man)
     if t and t!=path: hits.add(t)
  elif re.search(r'\.[cm]?[jt]sx?$',path):
   for rel in _JS_IMPORT.findall(text):
    t=_js_target(path,rel,man)
    if t and t!=path: hits.add(t)
  out[path]=sorted(hits)
 return out

# ---- services of a compose file ------------------------------------------------------------------------------------------------------------
def _compose(text):
 """{service: build folder ('' when it only runs an image)} from a compose file, with PyYAML when the hub has it, else line by line."""
 from hubstore.live_checks import _yaml
 y=_yaml()
 if y:
  try:
   d=y.safe_load(text) or {}
   out={}
   for name,svc in ((d.get('services') or {}) if isinstance(d,dict) else {}).items():
    b=(svc or {}).get('build') if isinstance(svc,dict) else None
    ctx=b if isinstance(b,str) else (b or {}).get('context','') if isinstance(b,dict) else ''
    out[str(name)]=str(ctx or '')
   return out
  except Exception: pass
 out={}; inside=False; svc=None; ind=None; inbuild=False
 for line in text.splitlines():
  if not line.strip() or line.lstrip().startswith('#'): continue
  lead=len(line)-len(line.lstrip())
  if lead==0: inside=line.strip().startswith('services:'); svc=None; continue
  if not inside: continue
  if ind is None: ind=lead
  m=re.match(r'\s*([A-Za-z0-9_.-]+):\s*(.*)$',line)
  if not m: continue
  if lead==ind: svc=m.group(1); out[svc]=''; inbuild=False; continue
  if svc is None: continue
  key,val=m.group(1),m.group(2).strip().strip('"\'')
  if key=='build': inbuild=not val; out[svc]=val if val else out[svc]
  elif key=='context' and inbuild: out[svc]=val
 return out
def _folder(base,ctx):
 if not ctx: return ''
 p=posixpath.normpath(posixpath.join(posixpath.dirname(base),ctx))
 return '' if p in ('.','') else p.rstrip('/')+'/'

# ---- the graph -----------------------------------------------------------------------------------------------------------------------------
def _read_text(c):
 from hubstore.live_checks import _text_of
 return lambda h,budget: _text_of(c,h,budget)
def _build(c,pid,rev,seen):
 key=(pid,rev,None if seen is None else tuple(sorted(seen)))
 if key in _CACHE: return _CACHE[key]
 names=_im._names(c); nodes={}; edges=[]
 man=_manifest(c,pid,rev) if rev else {}
 me=_node(nodes,'project:'+pid,'project',names.get(pid,pid),project=pid)
 reads=_im._reads(man,(pid,rev))
 mine={(x['eco'],x['name']) for x in reads['provides']}
 for x in reads['provides']:
  pk=_node(nodes,f"package:{x['eco']}:{x['name']}",'package',f"{x['name']} ({x['eco']})",project=pid,version=x['version'])
  _edge(edges,me,pk,'publishes',_file_src(pid,x['path'],rev))
  fo=_node(nodes,'folder:'+(x['root'] or '/'),'folder',x['root'] or '(the whole project)',project=pid)
  _edge(edges,pk,fo,'built from',_file_src(pid,x['path'],rev))
 # other projects: who uses this project's packages, and whose packages it uses (only projects the caller may read)
 for t in _im._projects(c):
  if t==pid or not _im._ok(seen,t): continue
  trev,_,r=_im._current(c,t,{})
  for o in r['provides']:
   k=(o['eco'],o['name'])
   if k in reads['uses'] and k not in mine:
    pk=_node(nodes,f'package:{k[0]}:{k[1]}','package',f'{k[1]} ({k[0]})',project=t,version=o['version'])
    tp=_node(nodes,'project:'+t,'project',names.get(t,t),project=t)
    _edge(edges,tp,pk,'publishes',_file_src(t,o['path'],trev))
    _edge(edges,me,pk,'uses',_file_src(pid,reads['uses'][k][0]['path'],rev))
  for k in mine:
   if k in r['uses'] and k not in {(o['eco'],o['name']) for o in r['provides']}:
    tp=_node(nodes,'project:'+t,'project',names.get(t,t),project=t)
    _edge(edges,tp,f'package:{k[0]}:{k[1]}','uses',_file_src(t,r['uses'][k][0]['path'],trev))
 for u in c.execute('SELECT * FROM impact_uses WHERE project=? OR source=? ORDER BY added',(pid,pid)).fetchall():
  other=u['source'] if u['project']==pid else u['project']
  if not _im._ok(seen,other) or other==pid: continue
  op=_node(nodes,'project:'+other,'project',names.get(other,other),project=other)
  try: pats=json.loads(u['paths']) or []
  except ValueError: pats=[]
  ev=_rec('impact_use',u['id'],by=u['by'],at=u['added'],paths=pats)
  if u['project']==pid: _edge(edges,me,op,'declared use of',ev)
  else: _edge(edges,op,me,'declared use of',ev)
 # tests
 tests=_tests(man,_read_text(c))
 for tpath,mods in tests.items():
  tn=_node(nodes,'test:'+tpath,'test',tpath,project=pid,path=tpath)
  for m in mods:
   fn=_node(nodes,'file:'+m,'file',m,project=pid,path=m)
   _edge(edges,tn,fn,'tests',_file_src(pid,tpath,rev))
 # services
 from hubstore.release_guard import COMPOSE_NAMES
 compose=next((p for p in COMPOSE_NAMES if p in man),None)
 if compose:
  text=_read_text(c)(man[compose],[1<<20]) or ''
  for svc,ctx in _compose(text).items():
   sn=_node(nodes,'service:'+svc,'service',svc,project=pid)
   _edge(edges,me,sn,'runs',_file_src(pid,compose,rev))
   fo=_folder(compose,ctx)
   if fo: _edge(edges,sn,_node(nodes,'folder:'+fo,'folder',fo,project=pid),'built from',_file_src(pid,compose,rev))
 # checks before going live and scheduled tests
 try:
  from hubstore.live_checks import _effective
  for scope,ch in _effective(c,pid):
   cn=_node(nodes,'check:'+ch['id'],'check',ch.get('name') or ch['kind'],project=pid)
   last=c.execute("SELECT revision FROM live_check_results WHERE project=? AND check_id=? AND state='passed' ORDER BY revision DESC LIMIT 1",(pid,ch['id'])).fetchone()
   _edge(edges,cn,me,'guards',_rec('live_check',ch['id'],scope=scope,passed_on=last[0] if last else None))
 except Exception: pass
 for s in c.execute("SELECT id,name,check_name,state FROM mt_schedules WHERE project=?",(pid,)).fetchall():
  sn=_node(nodes,'schedule:'+s['id'],'check',f"{s['name']} (scheduled)",project=pid)
  last=c.execute("SELECT revision FROM mt_runs WHERE schedule=? AND state='passed' AND how NOT IN ('reproduce','verify_test','verify_suite') ORDER BY occurrence DESC LIMIT 1",(s['id'],)).fetchone()
  _edge(edges,sn,me,'tests on a schedule',_rec('scheduled_test',s['id'],state=s['state'],passed_on=last[0] if last else None))
 # releases: home computers and what each runs, deploy targets and known good revisions
 for h in c.execute('SELECT device FROM homes WHERE project=?',(pid,)).fetchall():
  live=c.execute("SELECT revision FROM tasks WHERE project=? AND target=? AND kind='sync' AND status='done' ORDER BY finished DESC LIMIT 1",(pid,h['device'])).fetchone()
  hn=_node(nodes,'release:'+h['device'],'release',_label(c,h['device']),project=pid,live=live[0] if live else None)
  _edge(edges,me,hn,'deploys to',_rec('home',h['device'],live_revision=live[0] if live else None))
 if True:
  good=[r[0] for r in c.execute('SELECT DISTINCT revision FROM release_good WHERE project=? ORDER BY revision DESC LIMIT 5',(pid,))]
  if good: nodes.get('project:'+pid,{})['known_good']=good
 # impact links: requirements, decisions, defects, releases and the files they name
 if True:
  for it in c.execute("SELECT id,kind,title,paths FROM impact_items WHERE project=? AND state='open'",(pid,)).fetchall():
   inode=_node(nodes,'item:'+it['id'],'item',f"{it['kind']}: {it['title']}",project=pid,item_kind=it['kind'])
   try: pats=json.loads(it['paths']) or []
   except ValueError: pats=[]
   _edge(edges,inode,me,'about',_rec('impact_item',it['id'],paths=pats))
 out=dict(project=pid,revision=rev,nodes=list(nodes.values()),edges=edges,cut=len(nodes)>=GR_NODES_MAX,manifest=man,
          tests=tests,compose=compose)
 if len(_CACHE)>=_CACHE_MAX: _CACHE.clear()
 _CACHE[key]=out
 return out
def _public(g,kinds=None,project_filter=''):
 nodes=[n for n in g['nodes'] if (not kinds or n['kind'] in kinds) and (not project_filter or n.get('project') in (project_filter,g['project']))]
 ids={n['id'] for n in nodes}
 edges=[dict(source=e['source_node'],target=e['target'],kind=e['kind'],evidence=e['evidence']) for e in g['edges'] if e['source_node'] in ids and e['target'] in ids]
 return nodes,edges
def _rev(c,pid,revision):
 latest=project(c,pid)['revision']
 if revision in (None,0): return latest
 if not isinstance(revision,int) or isinstance(revision,bool) or not 0<revision<=latest: raise ValueError(f'revision is 1 to {latest}')
 return revision

def graph_view(project_id: str,revision: int=0,kinds: list | None=None,project_filter: str='',auth: str=''):
 """The project's knowledge graph at a revision (default the latest): nodes (project, package, folder, file, test, service, check, release,
 item) and edges, each edge with its evidence: the file and revision it was read from, or the hub record behind it. kinds limits the node
 kinds; project_filter keeps this project and one other. Projects the caller may not read are left out entirely."""
 with connect() as c:
  rev=_rev(c,project_id,revision); seen=_im._seen(c,auth)
  if not _im._ok(seen,project_id): raise ValueError('Project not found')
  g=_build(c,project_id,rev,seen)
  nodes,edges=_public(g,kinds,project_filter)
  revs=[r[0] for r in c.execute('SELECT revision FROM checkpoints WHERE project=? ORDER BY revision DESC LIMIT 30',(project_id,))]
  return dict(project=project_id,revision=rev,latest=project(c,project_id)['revision'],nodes=nodes,edges=edges,cut=g['cut'],revisions=revs,
              counts={k:sum(1 for n in nodes if n['kind']==k) for k in sorted({n['kind'] for n in nodes})})

def graph_trace(project_id: str,paths: list,revision: int=0,auth: str=''):
 """From changed files (or folders ending in /) of a project at a revision: what they reach, step by step. affected: the packages, tests,
 services, checks, projects (only ones the caller may read) and releases, and steps: each edge followed with its evidence."""
 if not isinstance(paths,list) or not paths or len(paths)>GR_TRACE_PATHS or not all(isinstance(p,str) and p.strip() for p in paths): raise ValueError(f'paths is a list of 1 to {GR_TRACE_PATHS} files or folders ending in /')
 with connect() as c:
  rev=_rev(c,project_id,revision); seen=_im._seen(c,auth)
  if not _im._ok(seen,project_id): raise ValueError('Project not found')
  g=_build(c,project_id,rev,seen); man=g['manifest']; names=_im._names(c)
  want=[p.strip().lstrip('/') for p in paths]
  files=sorted({p for w in want for p in man if p==w or (w.endswith('/') and p.startswith(w))} or set(want))
  steps=[]; hit=dict(packages=[],tests=[],services=[],checks=[],projects=[],releases=[],items=[])
  def add(group,x):
   if x not in hit[group]: hit[group].append(x)
  by_id={n['id']:n for n in g['nodes']}
  # packages whose folder holds a changed file, and the projects that use them
  for e in g['edges']:
   if e['kind']=='built from' and e['source_node'].startswith('package:'):
    root=e['target'][len('folder:'):]; root='' if root=='/' else root
    under=[f for f in files if f.startswith(root)]
    if not under: continue
    pk=by_id[e['source_node']]; add('packages',pk['label'])
    steps.append(dict(step=f"{under[0]}{' and others' if len(under)>1 else ''} is in package {pk['label']}",evidence=e['evidence']))
    for u in g['edges']:
     if u['kind']=='uses' and u['target']==e['source_node'] and u['source_node']!='project:'+project_id:
      who=by_id.get(u['source_node']);
      if not who: continue
      add('projects',who['label']); steps.append(dict(step=f"{who['label']} uses {pk['label']}",evidence=u['evidence']))
  # tests: a test that imports a changed file, and a changed test itself
  for t,mods in g['tests'].items():
   if t in files: add('tests',t); steps.append(dict(step=f'{t} is a test that changed',evidence=_file_src(project_id,t,rev)))
   elif set(mods)&set(files): add('tests',t); steps.append(dict(step=f"{t} imports {sorted(set(mods)&set(files))[0]}",evidence=_file_src(project_id,t,rev)))
  # services built from a folder that holds a changed file, and where the project deploys
  for e in g['edges']:
   if e['kind']=='built from' and e['source_node'].startswith('service:'):
    root=e['target'][len('folder:'):]
    if any(f.startswith(root) for f in files):
     add('services',by_id[e['source_node']]['label']); steps.append(dict(step=f"Service {by_id[e['source_node']]['label']} is built from {root}",evidence=e['evidence']))
  if g['compose'] and g['compose'] in files:
   for e in g['edges']:
    if e['kind']=='runs': add('services',by_id[e['target']]['label'])
   steps.append(dict(step=f"The compose file {g['compose']} changed: every service may change",evidence=_file_src(project_id,g['compose'],rev)))
  if hit['services'] or hit['packages'] or files:
   for e in g['edges']:
    if e['kind']=='deploys to':
     r=by_id[e['target']]; add('releases',f"{r['label']} (runs revision {r.get('live') or 'unknown'})")
     steps.append(dict(step=f"{names.get(project_id,project_id)} deploys to {r['label']}",evidence=e['evidence']))
  # checks and scheduled tests that guard the project
  for e in g['edges']:
   if e['kind'] in ('guards','tests on a schedule'):
    ch=by_id[e['source_node']]; add('checks',ch['label']); steps.append(dict(step=f"{ch['label']} {e['kind']} {names.get(project_id,project_id)}",evidence=e['evidence']))
  # declared uses on these paths, and impact items naming them
  for u in c.execute('SELECT * FROM impact_uses WHERE source=?',(project_id,)).fetchall():
   if not _im._ok(seen,u['project']): continue
   try: pats=json.loads(u['paths']) or []
   except ValueError: pats=[]
   if any(_im._match(f,pats) for f in files):
    add('projects',names.get(u['project'],u['project'])); steps.append(dict(step=f"{names.get(u['project'],u['project'])} declared it uses {u['what'] or 'this project'}",evidence=_rec('impact_use',u['id'],by=u['by'])))
  for e in g['edges']:
   if e['kind']=='about':
    pats=e['evidence'].get('paths') or []
    if pats and any(_im._match(f,pats) for f in files):
     add('items',by_id[e['source_node']]['label']); steps.append(dict(step=f"{by_id[e['source_node']]['label']} names these files",evidence=e['evidence']))
  return dict(project=project_id,revision=rev,files=files[:50],more_files=max(0,len(files)-50),affected=hit,steps=steps[:300])

def graph_compare(project_id: str,a: int,b: int=0,auth: str=''):
 """The edges two revisions of a project do not share: added (in b only) and removed (in a only), each with its evidence, plus how many
 stayed. b defaults to the latest."""
 with connect() as c:
  seen=_im._seen(c,auth)
  if not _im._ok(seen,project_id): raise ValueError('Project not found')
  ra,rb=_rev(c,project_id,a),_rev(c,project_id,b)
  ga,gb=_build(c,project_id,ra,seen),_build(c,project_id,rb,seen)
 key=lambda e:(e['source_node'],e['target'],e['kind'])
  # (the evidence's revision differs between the two; an edge counts as the same when its ends and kind are)
 ka={key(e):e for e in ga['edges']}; kb={key(e):e for e in gb['edges']}
 pub=lambda e:dict(source=e['source_node'],target=e['target'],kind=e['kind'],evidence=e['evidence'])
 return dict(project=project_id,a=ra,b=rb,added=[pub(kb[k]) for k in kb if k not in ka],removed=[pub(ka[k]) for k in ka if k not in kb],
             same=sum(1 for k in ka if k in kb))
