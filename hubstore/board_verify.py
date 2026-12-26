"""Verified outcomes (hub 1.154.0; Work Log P0, "verify what happened"; docs/verified-outcomes.md).

When a board worker hands back finished work, the hub reads what its answer claims (files added, changed or removed, tests that passed, a
revision it saved, a deploy that went live) and checks each claim against the evidence the hub holds itself: the saves its run made (tagged
task-<handoff> or worker-<handoff>/<n>), or the change it staged for approval, the checks on that candidate or revision, and the deploy
heads. Each claim is verified, a mismatch (with the exact discrepancy) or unverified (no evidence either way).

- A mismatch sends the task to review with the discrepancy, even where it would have skipped review, and the reviewer reads it.
- Missing evidence leaves it unverified: shown, never treated as passed.
- A later save that changes a file the check looked at, or a new candidate from another round, makes the earlier check stale.
- Closing a task by hand records who closed it and the findings still unresolved.
- Requirements (BV_REQUIREMENTS: function(c, task, evidence) -> findings) let an area add its own checks: README refreshes check that only the
  README files and release notes changed, the commit subject length and the release notes (hubstore/readme_refresh.py).

New table only; plain SQL (SQLite and PostgreSQL)."""
import hashlib, json, re, time
from hubstore.db import connect
from hubstore.formats import _cut

BV_EMPTY=hashlib.sha256(b'').hexdigest()
BV_KEPT=20            # checks kept per task
BV_SAVES_MAX=200      # checkpoints looked at for one run
BV_CLAIMS_MAX=60
BV_STATES=('verified','mismatch','unverified')
BV_REQUIREMENTS=[]    # function(c, task row, evidence dict) -> [finding dict]; may also add to evidence['notes']

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_verify(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,handoff TEXT NOT NULL DEFAULT '',
  candidate TEXT NOT NULL DEFAULT '',verdict TEXT NOT NULL,findings TEXT NOT NULL DEFAULT '[]',evidence TEXT NOT NULL DEFAULT '{}',
  created REAL NOT NULL,stale REAL,stale_why TEXT NOT NULL DEFAULT '',closed_by TEXT NOT NULL DEFAULT '',closed REAL);
 CREATE INDEX IF NOT EXISTS board_verify_task ON board_verify(task,id);
 ''')

# ---- reading the claims ----------------------------------------------------------------------------------------------------------------
BV_EXT=r'(?:py|js|mjs|cjs|ts|tsx|jsx|json|md|txt|toml|yaml|yml|ini|cfg|sh|ps1|css|html|svg|sql|go|rs|java|kt|rb|php|c|h|cpp|lock|env|xml|csv|conf)'
BV_PATH_RE=re.compile(r'(?<![\w/.@:-])`?((?:[\w.-]+/)+[\w.-]+|[\w-]+(?:\.[\w-]+)*\.'+BV_EXT+r')`?(?![\w/])')
BV_VERBS=dict(removed=re.compile(r'\b(?:remov|delet|drop(?:ped)?\b|rm\b|got rid)',re.I),
 added=re.compile(r'\b(?:add(?:s|ed|ing)?\b|creat(?:e[sd]?|ing)\b|new file|wrote\b|introduc)',re.I),   # 1.323.0: not "address", "creator"
 changed=re.compile(r'\b(?:chang|updat|edit(?:s|ed|ing)?\b|modif|fix(?:e[sd]|ing)?\b|rewr|refactor|tweak|adjust|bump|replac|improv|extend|renam|trim|truncat)',re.I))
# 1.323.0: what counts as a claim about a file. A word with a slash in it and no file ending ("save/load", "sys/pathlib") is one only when the project
# has or had a file of that name, or when its name says what it is; a verb after the path only when it is said of the path ("app.js was changed").
BV_NAMED=frozenset(('dockerfile','containerfile','makefile','license','licence','notice','readme','changelog','authors','codeowners','procfile','gemfile','rakefile','jenkinsfile','vagrantfile','justfile','caddyfile'))
BV_NOT_FILES=frozenset(('node.js','next.js','vue.js','nuxt.js','react.js','express.js','three.js','d3.js','chart.js','angular.js','ember.js','backbone.js','alpine.js','discord.js','p5.js'))
BV_ENDS=re.compile(r'\.(?:'+BV_EXT[3:-1]+r'|png|jpe?g|gif|webp|ico|bmp|pdf|ipynb|scss|sass|less|vue|svelte|swift|cs|csproj|sln|bat|cmd|psm1|tf|proto|gradle|properties|graphql|tpl|j2|woff2?|ttf|db|sqlite|zip|gz|tar|wasm|lua|pl|r|jl|ex|exs|dart|scala|hs|clj|hpp|cc|hh|m|mm|rst|adoc|tex|canvas|mod|sum|log|tsv)$',re.I)
BV_AFTER=re.compile(r"""^[`'"*_)\]]*(?:\s*(?:,|and\b|&|or\b)+\s*[`'"*_(]*[\w./-]+[`'"*_)]*){0,8}\s*(?P<sep>:|\(|\u2013|\u2014|-(?=\s))?\s*"""
 r"""(?:(?:was|were|is|are|has|have|been|got|gets|being|now|also|both|all|each|newly|fully|then|just)\s+){0,4}"""
 r"""(?P<verb>removed|deleted|dropped|gone|added|created|new(?: file)?|introduced|changed|updated|edited|modified|fixed|rewritten|refactored|tweaked|adjusted|bumped|replaced|improved|extended|renamed|trimmed|truncated)\b(?P<rest>.*)$""",re.I|re.S)
BV_AFTER_OP=dict(removed='removed',deleted='removed',dropped='removed',gone='removed',added='added',created='added',new='added',introduced='added')
BV_WOULD=re.compile(r"\b(?:can|could|should|would|will|may|might|must|cannot|please|you)\s+(?:\w+\s+)?$",re.I)
BV_TESTS_RE=re.compile(r'(?:\b(\d{1,6})\s+(?:\w+\s+){0,2}(?:tests?|cases?|specs?)\b[^.\n]{0,40}?\b(pass(?:ed|es|ing)?|ok|green|fail(?:ed|s|ing)?)\b)'
 r'|(?:\b(?:all\s+)?(?:the\s+)?(?:tests?|test suite|checks?)\s+(pass(?:ed|es)?|are green|succeeded|fail(?:ed|s)?)\b)',re.I)
BV_REV_RE=re.compile(r'\b(?:revision|rev\.?|r)\s*#?(\d{1,7})\b',re.I)
# 1.323.0: a revision is claimed only where the words say that it was saved, not where they name the one the work began from or looked at
BV_SAVED=re.compile(r'(?:\b(?:saved|saves|committed|commits|check-?pointed|landed|pushed|published|uploaded|stored|recorded|merged|went in|is in|are in)\b(?P<mid>[^;\n]{0,60}?)|\b(?:is|are|now|live)\s+as\s+)$',re.I)
BV_NOT_SAVED=re.compile(r'\b(?:against|from|since|before|after|based|base|source|started|start|on top|onto|over|compared|than|until|latest)\b|\brev(?:ision)?\b',re.I)
BV_DEPLOY_RE=re.compile(r'\b(?:deployed|is live|went live|now live|live on)\b',re.I)
BV_CLAUSE=re.compile(r'(?<=[.;!?])\s+(?=[A-Z`])|;\s+')
BV_NEGATION=re.compile(r"\b(?:not|never|no|didn't|did not|without|nothing)\b",re.I)

def _verb(line,at,end=None):
 """The kind of change a line claims for the path at `at` to `end`: the nearest verb before it, else one after it that is said of the path."""
 best=None; words=BV_PATH_RE.sub(lambda m:' '*len(m[0]),line[:at])   # 1.323.0: a verb in the name of another file says nothing
 for kind,rx in BV_VERBS.items():
  for m in rx.finditer(words):
   if BV_WOULD.search(line[:m.start()]): continue   # 1.323.0: "you can delete it" says nothing was done
   if best is None or m.start()>best[0]: best=(m.start(),kind,m.end())
 if best:   # 1.323.0: "removed the toggle from app.js" changed app.js
  return 'changed' if best[1]!='changed' and re.search(r'\b(?:from|in|inside|within|to|into|of)\b[^:]*$',words[best[2]:],re.I) else best[1]
 m=BV_AFTER.match(line[at if end is None else end:])
 if not m: return ''
 op=BV_AFTER_OP.get(m['verb'].lower().split()[0],'changed')
 return 'changed' if m['sep'] and op!='changed' and re.match(r'\s*[\w`]',m['rest']) else op   # "app.js: removed the toggle"
def _is_path(path,known):
 name=path.rsplit('/',1)[-1].lower()
 if known and known(path): return True
 return name not in BV_NOT_FILES and (bool(BV_ENDS.search(name)) or name in BV_NAMED)

BV_HEADER=re.compile(r'^OpenCode (\S{1,100}) \| source revision \d{1,9}[ \t]*$',re.M)
BV_ADVICE='\nIndependent review (advisory)\n'
def bv_own_part(text):
 """1.323.0: a container worker's answer without what stands before it: the note that its change was staged, the checks, and the words of its advisory
 reviewer, which are no claims of the worker (client project_worker.py puts them together; each answer begins with the line BV_HEADER). An answer
 of any other shape is given back whole."""
 text=text or ''; heads=list(BV_HEADER.finditer(text)); at=text.find(BV_ADVICE)
 if not heads or not text.startswith(('Staged ','OpenCode ')): return text
 if at<0: return text[heads[0].start():]
 mine=[m for m in heads if m.start()>=at+len(BV_ADVICE)]   # the reviewer's own line comes first, then the worker's
 return text[mine[1].start():] if len(mine)>1 and mine[0].start()==at+len(BV_ADVICE) else text
def bv_worker_model(text):
 """The model a container worker says it ran with, or ''."""
 m=BV_HEADER.match(bv_own_part(text)); return m[1] if m else ''

def bv_claims(text,known=None):
 """What an answer claims, as a list of {kind, ...}: file (path, op added|changed|removed), tests (passed: bool, count), revision (n),
 deploy. Lines that deny ("did not change X") are left out. known(path): whether the project has or had that file."""
 out=[]; seen=set()
 parts=[]
 for line in (text or '').splitlines():
  parts+=[x.strip() for x in BV_CLAUSE.split(line.strip()) if x and x.strip()]
 for bare in parts:
  if len(bare)>600: continue
  if BV_NEGATION.search(re.sub(r'\bno longer\b','',bare,flags=re.I)): continue
  for m in BV_PATH_RE.finditer(bare):
   path=m.group(1).strip('`').rstrip('.,:;)')
   while path.startswith('./'): path=path[2:]   # 1.323.0
   if '//' in path or path.startswith(('http','www.')) or path.count('.')>6 or not _is_path(path,known): continue
   op=_verb(bare,m.start(),m.end())
   if not op or ('file',path) in seen: continue
   seen.add(('file',path)); out.append(dict(kind='file',path=path,op=op,said=_cut(bare,200)))
  for m in BV_TESTS_RE.finditer(bare):
   word=(m.group(2) or m.group(3) or '').lower()
   passed=not word.startswith('fail')
   if ('tests',passed) in seen: continue
   seen.add(('tests',passed)); out.append(dict(kind='tests',passed=passed,count=int(m.group(1)) if m.group(1) else None,said=_cut(bare,200)))
  for m in BV_REV_RE.finditer(bare):
   n=int(m.group(1)); said=BV_SAVED.search(bare[:m.start()])
   if ('revision',n) in seen or not said or BV_NOT_SAVED.search(said['mid'] or ''): continue
   seen.add(('revision',n)); out.append(dict(kind='revision',n=n,said=_cut(bare,200)))
  if BV_DEPLOY_RE.search(bare) and ('deploy',) not in seen:
   seen.add(('deploy',)); out.append(dict(kind='deploy',said=_cut(bare,200)))
  if len(out)>=BV_CLAIMS_MAX: break
 return out[:BV_CLAIMS_MAX]

# ---- the evidence --------------------------------------------------------------------------------------------------------------------------
def _meta(raw):
 try: m=json.loads(raw)
 except (TypeError,ValueError): return {}
 return m if isinstance(m,dict) else {}

def _manifest_at(c,project_id,rev):
 if rev<=0: return {}
 r=c.execute('SELECT manifest FROM checkpoints WHERE project=? AND revision=?',(project_id,rev)).fetchone()
 if not r: raise ValueError(f'revision {rev} is not kept')
 return json.loads(r[0])

def _handoffs(c,t):
 """The hand-offs of this task's work (its current one, and earlier ones named by its saves' tags are found by time)."""
 ids=[t['handoff']] if t['handoff'] and t['handoff']!='api' else []
 return ids

def _run_saves(c,t,handoffs):
 """The revisions this run saved: checkpoints whose event_id is task-<handoff> or worker-<handoff>/<n>."""
 if not handoffs or not t['project']: return []
 h=c.execute('SELECT created,lease_saved FROM prompt_handoffs WHERE id=?',(handoffs[0],)).fetchone()
 since=(h['created'] if h else 0)-5
 tags=tuple('task-'+x for x in handoffs); pre=tuple('worker-'+x+'/' for x in handoffs)
 out=[]
 for r in c.execute('SELECT revision,metadata FROM checkpoints WHERE project=? AND created>=? ORDER BY revision LIMIT ?',(t['project'],since,BV_SAVES_MAX)):
  ev=str(_meta(r['metadata']).get('event_id') or '')
  if ev in tags or ev.startswith(pre): out.append(r['revision'])
 if h and h['lease_saved'] and h['lease_saved'] not in out: out.append(h['lease_saved'])
 return sorted(set(out))

def _proposal(c,pid):
 if not pid: return None
 r=c.execute('SELECT * FROM change_proposals WHERE id=?',(pid,)).fetchone()
 return dict(r) if r else None

def bv_evidence(c,t):
 """What the hub itself knows about this run's outcome: {project, handoffs, saves, proposal, before, after, empty, changed, checks,
 deploys, candidate}. before/after are {path: hash} for the files the run touched (hash '' for a staged text not saved yet)."""
 handoffs=_handoffs(c,t)
 hrow=c.execute('SELECT worker_proposal FROM prompt_handoffs WHERE id=?',(handoffs[0],)).fetchone() if handoffs else None
 prop=_proposal(c,hrow['worker_proposal'] if hrow else '')
 saves=_run_saves(c,t,handoffs)
 ev=dict(project=t['project'],handoffs=handoffs,saves=saves,proposal=None,before={},after={},touched=[],checks=[],deploys=[],notes=[],candidate='')
 pid=t['project']
 if prop:
  ev['proposal']=dict(id=prop['id'],state=prop['state'],revision=prop['revision'],base=prop['base_rev'],files=prop['files'],removes=prop['removes'])
  if prop['revision']:   # landed: the revision is the truth
   saves=sorted(set(saves+[prop['revision']]))
  else:
   try:
    edits=json.loads(prop['edits'] or '[]')
    base=_manifest_at(c,pid,prop['base_rev'])
    paths=sorted({e.get('path') for e in edits if isinstance(e,dict) and e.get('path')})
    from hubstore.patches import _apply   # here: patches is loaded long before this runs
    man,texts,done,conflicts,_=_apply(c,base,edits)
    ev['before']={p:base[p] for p in paths if p in base}
    for p in paths:
     if p in texts: ev['after'][p]=hashlib.sha256(texts[p].encode()).hexdigest()
     elif p in man: ev['after'][p]=man[p]
    ev['staged'],ev['staged_files']=texts,man   # 1.306.4: a requirement can read a text that is not saved yet
    ev['touched']=paths; ev['where']=f"the change it staged ({prop['id']}, not landed yet)"
   except Exception as e:
    ev['notes'].append('The staged change could not be read back: '+_cut(str(e),200))
  w=c.execute('SELECT candidate,checked FROM worker_checks WHERE proposal=?',(prop['id'],)).fetchone()
  if w: ev['checks'].append(dict(name='integration check',state='passed',detail=f"passed on candidate {w['candidate'][:16]}",candidate=w['candidate']))
 ev['saves']=saves
 if saves:
  try:
   first,last=saves[0],saves[-1]
   before=_manifest_at(c,pid,first-1); after=_manifest_at(c,pid,last)
   touched=set()
   for r in saves:
    a=_manifest_at(c,pid,r-1); b=_manifest_at(c,pid,r)
    touched|={p for p in set(a)|set(b) if a.get(p)!=b.get(p)}
   ev['before']={p:before[p] for p in touched if p in before}; ev['after']={p:after[p] for p in touched if p in after}
   ev['touched']=sorted(touched); ev['where']=f'revision {last}' if first==last else f'revisions {first} to {last}'
   ev['full_after']={p:after.get(p) for p in set(after)}
   ev['full_before']={p:before.get(p) for p in set(before)}
  except ValueError as e: ev['notes'].append(str(e))
  for rev in saves[-1:]:
   try:
    for r in c.execute('SELECT name,state,detail FROM live_check_results WHERE project=? AND revision=?',(pid,rev)):
     ev['checks'].append(dict(name=r['name'],state=r['state'],detail=_cut(r['detail'] or '',200),revision=rev))
   except Exception: pass   # a hub without the checks before going live
  try:
   for r in c.execute('SELECT * FROM deploy_heads WHERE project=?',(pid,)):
    r=dict(r); state='live' if (r.get('live') or 0)>=saves[-1] else 'failed' if (r.get('failed') or 0)>=saves[-1] and (r.get('failed_at') or 0)>(r.get('live_at') or 0) else 'waiting'
    ev['deploys'].append(dict(target=r.get('target'),state=state,revision=saves[-1]))
  except Exception: pass
 ev['candidate']=_fingerprint(ev)
 return ev

def _fingerprint(ev):
 raw=json.dumps(dict(s=ev['saves'],p=(ev['proposal'] or {}).get('id'),a=sorted(ev['after'].items())),sort_keys=True)
 return hashlib.sha256(raw.encode()).hexdigest()[:20]

# ---- the check -------------------------------------------------------------------------------------------------------------------------------
def _known(ev,path):
 """(before hash or None, after hash or None, whether the run touched it) for a path, using the whole manifests where the run saved."""
 if path in ev['touched']: return ev['before'].get(path),ev['after'].get(path),True
 fb=ev.get('full_before'); fa=ev.get('full_after')
 if fa is not None: return fb.get(path),fa.get(path),False
 return None,None,False

def _match_path(ev,path):
 """The project path a claim means: itself, or the one touched path that ends with it (a claim may leave out the folders)."""
 if path in ev['touched'] or path in (ev.get('full_after') or {}) or path in (ev.get('full_before') or {}): return path
 hits=[p for p in ev['touched'] if p.endswith('/'+path)]
 return hits[0] if len(hits)==1 else path

def _file_finding(ev,cl):
 path=_match_path(ev,cl['path']); op=cl['op']; where=ev.get('where') or 'what it saved'
 before,after,touched=_known(ev,path)
 f=dict(claim=f"{op} {path}",kind='file',path=path,op=op,said=cl['said'])
 if not ev['touched'] and not ev.get('full_after'):
  return dict(f,state='unverified',evidence='No save or staged change from this run was found')
 if op=='removed':
  if after is None and before is not None: return dict(f,state='verified',evidence=f'Removed in {where}')
  if after is not None:
   return dict(f,state='mismatch',evidence=f'{path} is still there in {where}'+(' as an empty file' if after==BV_EMPTY else ''))
  return dict(f,state='unverified',evidence=f'{path} was not in the project before this run')
 if after is None:
  return dict(f,state='mismatch',evidence=f'{path} is not in {where}' if touched or before is None else f'{path} was removed in {where}')
 if op=='added':
  if before is None: return dict(f,state='verified',evidence=f'Added in {where}')
  if touched: return dict(f,state='verified',evidence=f'Changed in {where} (it was there before)')
  return dict(f,state='mismatch',evidence=f'{path} was already there and {where} did not change it')
 if touched and before!=after:
  return dict(f,state='verified',evidence=f'Changed in {where}'+(' (now empty)' if after==BV_EMPTY else ''))
 return dict(f,state='mismatch',evidence=f'{where} did not change {path}')

def _tests_finding(ev,cl):
 f=dict(claim=('tests passed' if cl['passed'] else 'tests failed')+(f" ({cl['count']})" if cl.get('count') else ''),kind='tests',said=cl['said'])
 if not cl['passed']: return dict(f,state='verified',evidence='It reports failing tests itself')
 bad=[x for x in ev['checks'] if x['state']=='failed']
 if bad: return dict(f,state='mismatch',evidence='Failed: '+'; '.join(f"{x['name']} ({x['detail']})" if x.get('detail') else x['name'] for x in bad[:3]))
 good=[x for x in ev['checks'] if x['state']=='passed']
 if good: return dict(f,state='verified',evidence='; '.join(f"{x['name']} {x['detail'] or 'passed'}" for x in good[:3]))
 return dict(f,state='unverified',evidence='No check result is recorded for this candidate')

def _revision_finding(c,ev,cl):
 n=cl['n']; f=dict(claim=f'saved revision {n}',kind='revision',revision=n,said=cl['said'])
 if n in ev['saves']: return dict(f,state='verified',evidence=f'Revision {n} is one of its saves')
 exists=c.execute('SELECT 1 FROM checkpoints WHERE project=? AND revision=?',(ev['project'],n)).fetchone() if ev['project'] else None
 if not exists: return dict(f,state='mismatch',evidence=f'The project has no revision {n}')
 if ev['saves']: return dict(f,state='unverified',evidence=f"Revision {n} exists, but this run's saves are {', '.join(map(str,ev['saves'][-5:]))}")
 return dict(f,state='unverified',evidence=f'Revision {n} exists; no save of this run is tagged as its own')

def _deploy_finding(ev,cl):
 f=dict(claim='deployed',kind='deploy',said=cl['said'])
 if not ev['deploys']: return dict(f,state='unverified',evidence='No deploy of its revision is recorded')
 bad=[d for d in ev['deploys'] if d['state']=='failed']
 if bad: return dict(f,state='mismatch',evidence=f"The deploy of revision {bad[0]['revision']} failed")
 if all(d['state']=='live' for d in ev['deploys']): return dict(f,state='verified',evidence=f"Revision {ev['deploys'][0]['revision']} is live")
 return dict(f,state='unverified',evidence='Its revision is not live yet')

def _known_files(c,t,ev):
 """1.323.0: known(path) for bv_claims: a file (or, without its folders, the end of one) the run touched or the project had before, after or has now."""
 have=set()
 def known(path):
  if not have:
   have.update(ev.get('touched') or (),ev.get('full_before') or (),ev.get('full_after') or (),('',))
   try: have.update(_manifest_at(c,t['project'],c.execute('SELECT revision FROM projects WHERE id=?',(t['project'],)).fetchone()[0]))
   except Exception: pass   # no project, or a revision that is not kept
   try: have.update(_manifest_at(c,t['project'],ev['proposal']['base'] if ev.get('proposal') else 0))
   except Exception: pass
  return path in have or any(p.endswith('/'+path) for p in have)
 return known
def bv_check(c,t,text=None,ev=None):
 """(verdict, findings, evidence) for task row t and its answer (t['result'] unless text is given). No writes."""
 ev=bv_evidence(c,t) if ev is None else ev
 found=[]
 for cl in bv_claims(bv_own_part(t['result'] if text is None else text),_known_files(c,t,ev)):
  if cl['kind']=='file': found.append(_file_finding(ev,cl))
  elif cl['kind']=='tests': found.append(_tests_finding(ev,cl))
  elif cl['kind']=='revision': found.append(_revision_finding(c,ev,cl))
  elif cl['kind']=='deploy': found.append(_deploy_finding(ev,cl))
 for fn in BV_REQUIREMENTS:
  try: found+=fn(c,t,ev) or []
  except Exception: pass   # a requirement that fails adds nothing
 return _verdict(found),found,ev

def _verdict(found):
 if any(f['state']=='mismatch' for f in found): return 'mismatch'
 if found and all(f['state']=='verified' for f in found): return 'verified'
 return 'unverified'

def bv_discrepancy(found,limit=6):
 """The exact discrepancies, one line each, for the review and the card."""
 bad=[f for f in found if f['state']=='mismatch']
 return '\n'.join(f"- Claimed {f['claim']}: {f['evidence']}" for f in bad[:limit])+(f'\n- and {len(bad)-limit} more' if len(bad)>limit else '')

def bv_record(c,t,now=None,text=None):
 """Check task t's finished work and keep the result (marking any earlier check of another candidate stale). Returns the stored view."""
 now=time.time() if now is None else now
 verdict,found,ev=bv_check(c,t,text)
 for r in c.execute('SELECT id,candidate FROM board_verify WHERE task=? AND stale IS NULL',(t['id'],)).fetchall():
  if r['candidate']!=ev['candidate']: c.execute("UPDATE board_verify SET stale=?,stale_why='A later round replaced this candidate' WHERE id=?",(now,r['id']))
 slim={k:ev[k] for k in ('saves','proposal','touched','checks','deploys','notes','candidate') if k in ev}
 slim['touched']=slim.get('touched',[])[:200]
 c.execute('INSERT INTO board_verify(task,handoff,candidate,verdict,findings,evidence,created) VALUES(?,?,?,?,?,?,?)',
  (t['id'],(ev['handoffs'] or [''])[0],ev['candidate'],verdict,json.dumps(found),json.dumps(slim),now))
 old=c.execute('SELECT id FROM board_verify WHERE task=? ORDER BY id DESC LIMIT 1 OFFSET ?',(t['id'],BV_KEPT)).fetchone()
 if old: c.execute('DELETE FROM board_verify WHERE task=? AND id<=?',(t['id'],old[0]))
 return bv_view(c,t['id'])

def _row_view(c,r):
 try: found=json.loads(r['findings'])
 except (TypeError,ValueError): found=[]
 try: ev=json.loads(r['evidence'])
 except (TypeError,ValueError): ev={}
 counts={s:sum(1 for f in found if f.get('state')==s) for s in BV_STATES}
 return dict(verdict='stale' if r['stale'] else r['verdict'],checked_verdict=r['verdict'],at=r['created'],candidate=r['candidate'],findings=found,
  counts=counts,evidence=ev,stale=bool(r['stale']),stale_why=r['stale_why'] or None,closed_by=bv_closer(c,r['closed_by']) or None,closed=r['closed'])

def bv_view(c,task_id):
 """The task's latest check (verdict verified, mismatch, unverified or stale), or None when its work was never checked."""
 r=c.execute('SELECT * FROM board_verify WHERE task=? ORDER BY id DESC LIMIT 1',(task_id,)).fetchone()
 return _row_view(c,r) if r else None

def bv_history(c,task_id,limit=BV_KEPT):
 return [_row_view(c,r) for r in c.execute('SELECT * FROM board_verify WHERE task=? ORDER BY id DESC LIMIT ?',(task_id,limit))]

def bv_unresolved(c,task_id):
 v=bv_view(c,task_id)
 if not v: return []
 return [f for f in v['findings'] if f.get('state')=='mismatch']

def bv_closed_by_hand(c,task_id,by,now=None):
 """A person closed the task (Done): record who, and the findings still unresolved. Returns the event text's tail ('' when none)."""
 now=time.time() if now is None else now
 r=c.execute('SELECT id FROM board_verify WHERE task=? ORDER BY id DESC LIMIT 1',(task_id,)).fetchone()
 bad=bv_unresolved(c,task_id)
 if r: c.execute('UPDATE board_verify SET closed_by=?,closed=? WHERE id=?',(_cut(by or 'you',80),now,r['id']))
 if not r:
  c.execute("INSERT INTO board_verify(task,verdict,findings,created,closed_by,closed) VALUES(?,?,?,?,?,?)",(task_id,'unverified','[]',now,_cut(by or 'you',80),now))
 if not bad: return ''
 return '; unresolved: '+'; '.join(f"{f['claim']} ({f['evidence']})" for f in bad[:3])+(f' and {len(bad)-3} more' if len(bad)>3 else '')

def bv_invalidate(c,project_id,revision,changed,handoffs=(),now=None):
 """A save changed files: an open task's check that looked at one of them is stale (unless the save is the task's own)."""
 now=time.time() if now is None else now
 if not changed: return 0
 n=0
 rows=c.execute("SELECT v.id,v.task,v.evidence,t.handoff FROM board_verify v JOIN board_tasks t ON t.id=v.task WHERE t.project=? AND v.stale IS NULL "
  "AND t.status IN ('review','needs_you','underway')",(project_id,)).fetchall()
 for r in rows:
  if r['handoff'] and r['handoff'] in handoffs: continue
  try: ev=json.loads(r['evidence'])
  except (TypeError,ValueError): continue
  if revision in (ev.get('saves') or []): continue
  hit=sorted(set(ev.get('touched') or [])&set(changed))
  if hit:
   c.execute('UPDATE board_verify SET stale=?,stale_why=? WHERE id=?',(now,_cut(f"{hit[0]} changed in revision {revision} after the check",200),r['id'])); n+=1
 return n

from hubstore.save_hooks import register_after
@register_after
def _bv_after(c,project_id,revision,old,new,holder):
 """A later save makes an open task's check of the files it changed stale (the save of the task's own run does not)."""
 if not c.execute("SELECT 1 FROM board_verify v JOIN board_tasks t ON t.id=v.task WHERE t.project=? AND v.stale IS NULL LIMIT 1",(project_id,)).fetchone(): return
 changed=[p for p in set(old)|set(new) if old.get(p)!=new.get(p)]
 r=c.execute('SELECT metadata FROM checkpoints WHERE project=? AND revision=?',(project_id,revision)).fetchone()
 ev=str(_meta(r['metadata']).get('event_id') or '') if r else ''
 own=ev[5:] if ev.startswith('task-') else ev[7:].split('/',1)[0] if ev.startswith('worker-') else ''
 bv_invalidate(c,project_id,revision,changed,(own,) if own else ())

def bv_caller_key():
 """The key this call comes with: 'web' for the hub's own account, and where nobody is known, as in the hub's own work."""
 try:
  from hubstore.provenance import PV_CALLER
  call=PV_CALLER.get()
  return (getattr(call[0],'key','') if call else '') or 'web'
 except Exception: return 'web'
def bv_name(c,key):
 """1.239.0: the name of the person a key belongs to, else the key's label, or '' when it is gone. History showed the id of a co-owner's sign-in."""
 from hubstore.holders import _person_of
 r=c.execute('SELECT label FROM tokens WHERE id=?',(key,)).fetchone()
 return _person_of(c,key)[1] or (r[0] if r else '')
def bv_caller_label(c):
 """Who is making this call, for a by-hand close or a place in line: a name, or 'you' for the hub's own account."""
 try:
  from hubstore.provenance import PV_CALLER
  call=PV_CALLER.get(); label=getattr(call[0],'key_label','') if call else ''
 except Exception: label=''
 key=bv_caller_key()
 return label or ('you' if key=='web' else bv_name(c,key) or key)
BV_OWNER=re.compile(r'^(Marked done|Placed|Changed) by (?:you|web)\b'); BV_KEY=re.compile(r'\bby (ps_[0-9a-f]+)\b')
def bv_said(c,text):
 """A line of history for whoever reads it now (1.239.0): "by you" was written for the hub's own account, so a co-owner reads "by the hub account".
 A sign-in's id that an older hub wrote down is named."""
 if bv_caller_key().startswith('ps_'): text=BV_OWNER.sub(lambda m: m.group(1)+' by the hub account',text)
 return BV_KEY.sub(lambda m: 'by '+(bv_name(c,m.group(1)) or 'someone else'),text) if 'by ps_' in text else text
def bv_closer(c,by):
 """closed_by, for whoever reads it now."""
 if by in ('you','web'): return 'the hub account' if bv_caller_key().startswith('ps_') else 'you'
 return bv_said(c,'by '+by)[3:] if by else by
