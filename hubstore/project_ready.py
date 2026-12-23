"""Is this project ready for agents? (hub 1.254.0; docs/ready-for-agents.md): what helps an agent find its way in a project, on its Overview.

- Nine checks from what the hub holds anyway: the newest revision's list of files, a few of its texts (`how` and `locked`: at most PR_READ files of
  PR_BYTES each; a Rust project's unit tests, which stand inside its code), the sizes, and the project's settings. No program runs, no model is asked,
  nothing leaves the hub. What came out of the files is kept in memory for that revision; settings, marks and tasks are read each time.
- `tests`, `run`, `how`, `rules` and `locked` are for projects with code only: a thesis is not told that it lacks tests. `rules` waits for `how`.
- `who` changes by the minute: only worked out when somebody opened the list, for the portal, and never counted. It is the board's own choice for a small task
  that is made up (hubstore/board.py board_would), so a rule the board learns later counts here too.
- A hub admin who is no owner reads this for the projects they are a member of, as everything else that names files (hubstore/admins.py admin_reads).
- Nothing is a score, nothing is made without a press, no save is held and nobody is told. Found means that the name or the command is there, never
  that the tests pass; the last scheduled test is named beside it when there is one.
- ready_marks: a line a person took away for this project (left), or the board task that looks at it (task). A task goes through board_add with its
  rules and is linked in the same transaction, so two presses make one. One that was cancelled or deleted frees the line.
- File names and commands are the project's: data, cut by characters, shown as text and quoted in a draft.
Own table; plain SQL (SQLite and PostgreSQL). An older hub ignores it after a rollback."""
import json, re, time
try: import tomllib
except ImportError: tomllib=None
from hubstore.admins import admin_name, admin_reads
from hubstore.blobs import _sizes
from hubstore.context_index import EXT_LANGUAGE, _ext, _vendored
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _manifest, project
from hubstore.project_state import _settings, _text
from hubstore.start_page import _mark, _state
from hubstore.undo import undo_keep, undo_kind
from hubstore import acceptance as _pr_accept, board as _pr_board, environments as _pr_env, live_checks as _pr_live, task_templates as _pr_templates

PR_ITEMS=('start','how','tests','run','rules','ignore','locked','size','who')
PR_READ=6; PR_BYTES=64<<10        # files read for one check, bytes of each
PR_RUST=60; PR_BIG=400_000        # Rust files looked into for tests; bytes from which a text is too long to read whole
PR_NAMED=5; PR_KEPT=64            # files named in a line; projects whose files are kept worked out in memory
_PR_FILES={}
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS ready_marks(project TEXT NOT NULL,item TEXT NOT NULL,state TEXT NOT NULL,task TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '',at REAL NOT NULL,PRIMARY KEY(project,item))")

# ---- what the list of files says (pure) -------------------------------------------------------------------------------------------------------
_PR_NO_CODE=frozenset(('markdown','json','yaml','css','html','xml','toml','ini','sql'))   # languages that alone are no program
_PR_MANIFESTS=frozenset(('package.json','pyproject.toml','setup.py','cargo.toml','go.mod','pom.xml','build.gradle','build.gradle.kts','composer.json','gemfile','cmakelists.txt','pubspec.yaml','mix.exs','package.swift'))
_PR_DOCS=frozenset(('md','markdown','txt','tex','bib','rst','doc','docx','odt','pdf','ipynb','org','adoc','rmd','qmd'))
_PR_TEST_FOLDERS=frozenset(('test','tests','__tests__','spec','specs','e2e','testthat','androidtest','unittests'))
_PR_TEST_NAME=re.compile(r'''(?:test_.+|.+_test|tests?|.+_tests)\.(?:py|rb|sh|bash|js|mjs|cjs|ts|c|cc|cpp|cxx|lua|r|R|jl|php|rs)$
 |.+[._-](?:test|tests|spec|specs|cy|e2e)\.[cm]?[jt]sx?$
 |.+_test\.(?:go|dart|exs)$|.+_(?:spec|unittest)\.(?:rb|lua|cc|cpp)$|.+\.bats$|.+\.[Tt]ests?\.ps1$
 |(?:Test[A-Z0-9_].*|.+(?:Test|Tests|TestCase|Spec|Specs)|.+[a-z0-9]IT)\.(?:java|kt|kts|scala|groovy|cs|fs|vb|php|swift|m|mm|cpp|cc)$''',re.X)
_PR_MADE=frozenset(('node_modules','bower_components','__pycache__','.venv','venv','virtualenv','site-packages','.tox','.nox','.eggs','.mypy_cache','.pytest_cache','.ruff_cache','.ipynb_checkpoints',
 'htmlcov','.next','.nuxt','.svelte-kit','.turbo','.parcel-cache','.gradle','.terraform','.dart_tool','deriveddata'))   # only ever written by tools
_PR_BESIDE=dict(dist=('package.json','pyproject.toml','setup.py'),coverage=('package.json',),target=('cargo.toml','pom.xml','build.sbt'),build=('build.gradle','build.gradle.kts','pubspec.yaml'),
 bin=('*.csproj','*.fsproj','*.vbproj'),obj=('*.csproj','*.fsproj','*.vbproj'))   # names people use themselves too: only beside the file of the tool that makes them
_PR_LOCKS={'package.json':('package-lock.json','npm-shrinkwrap.json','yarn.lock','pnpm-lock.yaml','bun.lock','bun.lockb','deno.lock'),'cargo.toml':('cargo.lock',),'go.mod':('go.sum',),
 'pyproject.toml':('uv.lock','poetry.lock','pdm.lock','pylock.toml','pipfile.lock','requirements.txt','requirements.lock')}
_PR_WHOLE=re.compile(r'\.min\.|[.-]bundle\.|\.generated\.|_generated\.|\.pb\.|_pb2|\.g\.dart$|\.d\.ts$|(?:^|/)(?:change[-_]?log|changes|history|news|licen[cs]e|notice)[^/]*$',re.I)   # made by a tool, or never read from end to end

def _pr_test(path):
 """Is this file a test, by its name or its folder?"""
 parts=path.split('/'); lang=EXT_LANGUAGE.get(_ext(path))
 if _PR_TEST_NAME.fullmatch(parts[-1]): return True
 return bool(lang) and lang not in _PR_NO_CODE and any(x.lower() in _PR_TEST_FOLDERS or re.fullmatch(r'.+[._](?:Tests?|Specs?)',x) for x in parts[:-1])
def _pr_made(path,names):
 """The outermost folder of this path that a tool made, or ''. names: every path in lower case, by its folder."""
 parts=path.split('/')
 for i,x in enumerate(parts[:-1]):
  low=x.lower(); here='/'.join(parts[:i]).lower()
  if low in _PR_MADE or low.endswith('.egg-info'): return '/'.join(parts[:i+1])
  for want in _PR_BESIDE.get(low,()):
   if want in names.get(here,()) if want[0]!='*' else any(n.endswith(want[1:]) for n in names.get(here,())): return '/'.join(parts[:i+1])
 return ''
def ready_files(paths):
 """What the list of files alone says: dict(kind code|other, files, languages, tests, made {folder: files}, rules, manifests without a lock file beside or
 above them, docs that may say how to run it). Pure; every list comes out in the same order for the same files."""
 paths=sorted(paths); names={}
 for p in paths: d,_,n=p.rpartition('/'); names.setdefault(d.lower(),set()).add(n.lower())
 made={}; own=[]
 for p in paths:
  f=_pr_made(p,names)
  if f: made[f]=made.get(f,0)+1
  elif not _vendored(p): own.append(p)
 langs={}; docs=0; marks=False
 for p in own:
  e=_ext(p); lang=EXT_LANGUAGE.get(e)
  if e in _PR_DOCS: docs+=1
  if lang and lang not in _PR_NO_CODE and e!='ipynb': langs[lang]=langs.get(lang,0)+1
  marks=marks or p.rsplit('/',1)[-1].lower() in _PR_MANIFESTS
 code=sum(langs.values())
 def locked(p):
  d,_,n=p.rpartition('/'); d=d.lower()
  while True:
   if any(x in names.get(d,()) for x in _PR_LOCKS[n.lower()]): return True   # beside it, or above it in a project of several packages
   if not d: return False
   d=d.rpartition('/')[0]
 depth=lambda p:(p.count('/'),p)
 return dict(kind='code' if code and (marks or code*3>=docs) else 'other',files=len(own),languages=[k for k,_ in sorted(langs.items(),key=lambda kv:(-kv[1],kv[0]))],
  tests=next((p for p in own if _pr_test(p)),''),rust=[p for p in own if p.endswith('.rs')],made=made,
  rules=[p for p in own if p.lower() in ('agents.md','claude.md','gemini.md','.github/copilot-instructions.md','.cursorrules') or p.lower().startswith('.cursor/rules')][:PR_NAMED],
  open=sorted((p for p in own if p.rsplit('/',1)[-1].lower() in _PR_LOCKS and not locked(p)),key=depth),
  docs=sorted((p for p in own if re.fullmatch(r'(?:readme|contributing|development|hacking)(?:\.\w+)?|agents\.md|claude\.md|gemini\.md',p.rsplit('/',1)[-1].lower())),key=depth))
_PR_COMMAND=re.compile(r'''(?<![\w-])(?:
  (?:(?:uv|poetry|pdm|hatch|pipenv)\ run\ )?(?:python3?|py)\ (?:-m\ (?!(?:venv|virtualenv|pip|ensurepip)\b)\w[\w.]*|[\w./-]+\.py)|(?:uv|poetry|pdm|hatch|pipenv|deno|bun)\ run\ [\w./:-]+|unittest\ discover
 |(?:npm|pnpm|yarn|bun|deno)\ (?:run\ [\w:.-]+|test|start|dev)|(?:yarn|pnpm)\ (?:build|serve|lint|check|e2e)|node\ (?:--test|[\w./-]+\.[cm]?js)|npx\ [\w@./-]+
 |go\ (?:test|run|build)(?=\ +(?:[-./]|[\w.-]{1,80}/|[\w-]{1,80}\.go\b)|\ *`|\ *$)|go\ vet\ \./|cargo\ (?:test|run|build|nextest|check|clippy|bench)
 |(?:\./)?mvnw?\ (?:-\S+\ |clean\ )*(?:test|verify|package|install|spring-boot:run|exec:java)|(?:\./)?gradlew?\ (?:-\S+\ )*(?:clean\ )?:?[\w:]*(?:[tT]est|build|run|check|assemble|bootRun)
 |dotnet\ (?:watch\ )?(?:test|run|build)|composer\ (?:test|run[\w-]*)|php\ artisan\ \w+|php\ -S\ \S+|php\ [\w./-]+\.php|ruby\ [\w./-]+\.rb|bundle\ exec\ \w+|rake\ \w+|bin/rails\ \w+|mix\ (?:test|run|phx\.server)|swift\ (?:test|build|run)|flutter\ (?:test|run)|dart\ (?:test|run)|cmake\ --build|(?:stack|cabal|zig)\ (?:build|test|run|exec)
 |flask\ (?:--app\ \S+\ )?run|streamlit\ run\ \S+|(?:uvicorn|gunicorn|hypercorn)\ (?:-\S+\ )*[\w.]+:\w+
 |docker(?:\ compose|-compose)\ (?:-\S+\ (?:[\w./-]+\ )?){0,6}(?:up|run)|docker\ (?:run|build)\ \S+|Rscript\ \S+|(?:bash|sh)\ [\w./-]+\.sh|\./[\w./-]+\.(?:sh|ps1)
 )(?![\w-])|(?<=[Rr]un\ )(?:pytest|tox|nox|jest|vitest|phpunit|rspec|ctest|latexmk)(?![\w-])''',re.X)
_PR_LONE=re.compile(r'(?:pytest|tox|nox|jest|vitest|mocha|phpunit|rspec|rake|ctest|latexmk|ninja|unittest discover|(?:make|just)(?: [\w.-]+)?)$')   # whole commands that are plain words too
_PR_TOOL=re.compile(r'''(?:python3?|py|pytest|tox|nox|flask|streamlit|uvicorn|gunicorn|hypercorn|celery|jupyter|mkdocs|sphinx-build|yarn|pnpm|bun|deno|node|tsx|ts-node|jest|vitest|mocha|playwright
 |cypress|vite|webpack|eslint|(?:\./)?mvnw?|(?:\./)?gradlew?|java|sbt|dotnet|phpunit|php|ruby|rspec|rake|(?:bin/)?rails|xcodebuild|ctest|cmake|ninja|meson|bazel|Rscript|julia|lua|perl
 |latexmk|pdflatex|xelatex|tectonic|quarto|bash|sh|pwsh)\ +(?P<arg>[^\s=]\S*)''',re.X)   # at the start of a line of code, with something to do
_PR_SETS_UP=re.compile(r'''(?:install|i|ci|add|init|setup|new|create|generate|login|logout|pull|push|clone|update|upgrade|sync|lock|remove|uninstall|fetch|restore|config|env|info|tool|toolchain|sdk|version|help
 |[<>=~^v]*\d[\w.+-]*\.?|(?:--?|/)(?:v|V|h|version|help)|setup\.py)\W*$''',re.X)   # it gets things ready, asks for a version or names one: nothing is run or tested
_PR_FENCE=re.compile(r'\s*(?:```|~~~)')
def _pr_shell(line):
 """The command of its own that this line of code (or these words in backticks) is, or ''."""
 for part in re.split(r'&&|\|\||[;|]',line[:400]):
  part=re.sub(r'^(?:[$%>] ?|sudo |time |[A-Z_][A-Z0-9_]*=\S* )+','',part.strip()).strip(); part=re.sub(r'\s+#.*$','',part)
  if _PR_LONE.match(part): return part
  m=_PR_COMMAND.match(part)
  if m: return m.group(0)
  m=_PR_TOOL.match(part)
  if m and not _PR_SETS_UP.match(m.group('arg')) and not re.match(r'-m (?:venv|virtualenv|pip|ensurepip)\b',part[m.start('arg'):]): return m.group(0)
 return ''
def ready_command(text):
 """The first command in this text that runs or tests something, or ''. A line of code (a fenced block, a line set in by four spaces, one after "$ ") and
 words in backticks count when they start with a tool that people run things with. In a sentence only what can hardly be anything else counts, such as
 "npm test" or "run pytest": "we will add pytest later" names no command, and "make" and "just" are plain words too."""
 fence=False
 for line in str(text or '').splitlines():
  if _PR_FENCE.match(line) and '```' not in line.strip()[3:]: fence=not fence; continue
  code=fence or line.startswith(('    ','\t','$ ')) or _PR_LONE.match(line.strip())
  said=(_pr_shell(line) if code else '') or next((s for x in re.findall(r'`([^`]{2,200})`',line) for s in [_pr_shell(x)] if s),'')
  if not said: m=_PR_COMMAND.search(line); said=m.group(0) if m else ''
  if said: return _cut(' '.join(said.split()),60)
 return ''
def _pr_needs(name,text):
 """(does this manifest name packages, the lock file its tool writes)."""
 name=name.lower()
 try:
  if name=='package.json':
   d=json.loads(text); tool=str(d.get('packageManager') or '').split('@')[0]
   return any(isinstance(d.get(k),dict) and d[k] for k in ('dependencies','devDependencies','optionalDependencies')),dict(pnpm='pnpm-lock.yaml',yarn='yarn.lock',bun='bun.lock').get(tool,'package-lock.json')
  if name=='go.mod': return bool(re.search(r'(?m)^\s*require\b',text)),'go.sum'
  if not tomllib: return False,''
  d=tomllib.loads(text)
  if name=='cargo.toml':
   both=[d,d.get('workspace') or {}]; return any(isinstance(x.get(k),dict) and x[k] for x in both for k in ('dependencies','dev-dependencies','build-dependencies')),'Cargo.lock'
  tool=d.get('tool') or {}; poetry=tool.get('poetry') or {}
  return bool((d.get('project') or {}).get('dependencies') or d.get('dependency-groups') or set(poetry.get('dependencies') or {})-{'python'}),'poetry.lock' if poetry else 'pdm.lock' if 'pdm' in tool else 'uv.lock'
 except (ValueError,TypeError,AttributeError,RecursionError): return False,''   # one that can't be read is not a finding

# ---- one revision, worked out once --------------------------------------------------------------------------------------------------------------
def _pr_start(c,h,n=PR_BYTES):
 """The first bytes of a stored file as text, whatever is broken in it, or ''. One stored in parts is not read."""
 r=c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone() if h else None
 return bytes(r[0])[:n].decode('utf-8','replace') if r and r[0] is not None else ''
def _pr_look(c,p,cfg):
 """What the files of the newest revision say, from memory when nothing changed."""
 r=c.execute('SELECT created FROM checkpoints WHERE project=? AND revision=?',(p['id'],p['revision'])).fetchone()
 key=(p['revision'],r and r['created'],cfg['state_file'],cfg['archive_file']); kept=_PR_FILES.get(p['id'])
 if kept and kept[0]==key: return kept[1]
 m=_manifest(c,p['id'],p['revision']); f=ready_files(m); page=cfg['state_file']; f['page']=m.get(page)
 f['how']=('',''); f['looked']=[]
 if f['kind']=='code':
  for x in dict.fromkeys(([page] if page in m else [])+f['docs']):
   if len(f['looked'])>=PR_READ: break
   f['looked'].append(x); said=ready_command(_pr_start(c,m[x]))
   if said: f['how']=(x,said); break
  f['unlocked']=[]
  for x in f['open'][:PR_READ]:
   needs,lock=_pr_needs(x.rsplit('/',1)[-1],_pr_start(c,m[x]))
   if needs: f['unlocked'].append((x,x[:-len(x.rsplit('/',1)[-1])]+lock))
  f['inside']=False   # Rust keeps its unit tests inside the code
  if not f['tests'] and f['rust']:
   f['inside']=len(f['rust'])>PR_RUST or any('#[test]' in t or '#[cfg(test)]' in t or '::test]' in t for t in (_pr_start(c,m[x],PR_BYTES*4) for x in f['rust']))   # more than are read: not said to be missing
 read={x:m[x] for x in m if x not in (page,cfg['archive_file']) and EXT_LANGUAGE.get(_ext(x)) not in (None,'json','yaml','xml','sql','toml','ini') and _ext(x)!='ipynb' and not _vendored(x) and not _PR_WHOLE.search(x)}
 sizes=_sizes(c,read.values()); f['long']=sorted(((x,sizes[h]) for x,h in read.items() if (sizes.get(h) or 0)>PR_BIG),key=lambda t:(-t[1],t[0]))
 f['page_bytes']=_sizes(c,[f['page']]).get(f['page']) if f['page'] else None
 for k in ('rust','docs'): f.pop(k)
 if len(_PR_FILES)>=PR_KEPT and p['id'] not in _PR_FILES: _PR_FILES.pop(next(iter(_PR_FILES)),None)
 _PR_FILES[p['id']]=(key,f); return f

# ---- the nine checks: each answers (in place, what is there or what was looked for, what a line about it needs) --------------------------------------
def _pr_n(n,one,many=''): return f"{n:,} {one if n==1 else many or one+'s'}"
def _pr_list(xs):
 """Names of a project's files for a sentence: cut, the first few."""
 xs=[_cut(' '.join(str(x).split()),120) for x in xs]; more=len(xs)-PR_NAMED
 return ', '.join(xs[:PR_NAMED])+(f' and {more} more' if more>0 else '')
def _pr_c_start(c,p,cfg,f):
 name=cfg['state_file']; page=_text(c,f['page']) if f['page'] else None; mode=cfg['start_page']; form=dict(fix='setting',open='state')   # the form in the project's Settings: the Start page box is not there while it is off
 if f['page'] and page is None: return False,f'{name} is not a text the hub can edit',form
 if mode in ('off','live') and (page is not None or mode=='live'): return True,f'{name} is there' if page is not None else 'The hub gives it to agents, and keeps it in no file, as this project is set',{}
 if mode=='off': return False,f'No {name}, and the hub does not keep one here',form
 state=_state(page,_mark(c,p['id']))
 if state=='kept': return True,f'{name}, kept up to date by the hub',{}
 if state=='edited': return True,f"{name}, with a part that somebody changed by hand",{}
 if state=='removed': return False,f"{name} is there, and somebody took the hub's part out",dict(fix='setting',open='start')
 return False,f'No {name}' if page is None else f"{name} is there, without the part that says where the work stands",dict(fix='add')
def _pr_c_how(c,p,cfg,f):
 at,said=f['how']
 return bool(said),f'{_pr_list([at])} names "{said}"' if said else 'No command to run or test it in '+(_pr_list(f['looked']) if f['looked'] else 'a README, an AGENTS.md or the start page'),{}
def _pr_c_tests(c,p,cfg,f):
 if f['tests'] or f['inside']: return True,f"{_pr_list([f['tests']])}" if f['tests'] else 'Tests inside the Rust code',{}
 return False,f"No file named like a test in {_pr_n(f['files'],'file')}",{}
def _pr_c_run(c,p,cfg,f):
 env=_pr_env.describe(c,p['id']); on=[]; idle=bool(env.get('check_preset')) and not env['active']   # chosen, and nothing runs it
 if env.get('check_preset') and env['active']: on.append(f"board work is checked with the {env['check_preset']} tests")
 for r in c.execute("SELECT name FROM mt_schedules WHERE project=? AND state='on' ORDER BY created LIMIT 3",(p['id'],)): on.append(f"scheduled test {_pr_list([r['name']])}")
 for _,x in _pr_live._effective(c,p['id']):
  if x['kind']=='computer': on.append(f"check before going live {_pr_list([x['name']])}")
 last=c.execute("SELECT m.state,m.finished,s.name FROM mt_runs m JOIN mt_schedules s ON s.id=m.schedule WHERE m.project=? AND m.state IN ('passed','failed','timed_out') AND m.finished IS NOT NULL AND m.how IN ('schedule','missed_once','now') ORDER BY m.finished DESC LIMIT 1",(p['id'],)).fetchone()
 more=dict(last=dict(name=last['name'],state=last['state'],at=last['finished'])) if last else {}
 return bool(on),_cut('; '.join(on),300) if on else f"The {env['check_preset']} tests are chosen, but board work does not run in Docker here"+('' if env['enabled'] else ': Docker environments are switched off for this hub (Settings, Infrastructure)') if idle else 'No scheduled test, no check for board work, and no check before going live that runs on a computer',dict(more,fix='setting',open='environment' if env['enabled'] or idle else 'checks')
def _pr_c_rules(c,p,cfg,f): return bool(f['rules']),_pr_list(f['rules']) if f['rules'] else 'No AGENTS.md, CLAUDE.md, GEMINI.md, .github/copilot-instructions.md or .cursor/rules',{}
def _pr_c_ignore(c,p,cfg,f):
 made=sorted(f['made'].items(),key=lambda kv:(-kv[1],kv[0]))
 if not made: return True,'No folder that a tool made is saved',{}
 return False,_pr_n(len(made),'folder')+' made by tools: '+_pr_list(f"{x} ({_pr_n(n,'file')})" for x,n in made),dict(files=[x for x,_ in made[:PR_NAMED]])
def _pr_c_locked(c,p,cfg,f):
 if not f['unlocked']: return True,'No list of packages is without its lock file',{}
 return False,'No lock file beside '+_pr_list(x for x,_ in f['unlocked']),dict(files=[x for x,_ in f['unlocked'][:PR_NAMED]])
def _pr_c_size(c,p,cfg,f):
 over=(f['page_bytes'] or 0)>cfg['state_limit']; said=[]
 if over: said.append(f"{cfg['state_file']} is {_pr_n(f['page_bytes'],'byte')}, {f['page_bytes']-cfg['state_limit']:,} over its target")
 if f['long']: said.append(_pr_n(len(f['long']),'file')+f' over {PR_BIG//1000} KB: '+_pr_list(f'{x} ({n//1000:,} KB)' for x,n in f['long']))
 return not said,'; '.join(said) if said else 'Nothing that has to be read whole is too long',dict(files=([cfg['state_file']] if over else [])+[x for x,_ in f['long'][:PR_NAMED]])
_PR_CHECKS=dict(start=_pr_c_start,how=_pr_c_how,tests=_pr_c_tests,run=_pr_c_run,rules=_pr_c_rules,ignore=_pr_c_ignore,locked=_pr_c_locked,size=_pr_c_size)
_PR_CODE=frozenset(('how','tests','run','rules','locked'))
PR_WORDS=dict(   # item: (when it is missing, why it helps, when it is in place)
 start=('A start page that says where the work stands','An agent reads it first, so it knows what was done last and what comes next.','Start page'),
 how=('How to run and test it, written down','Without it, every agent works that out again, and sometimes wrongly.','How to run and test it'),
 tests=('First tests','They tell an agent whether its change broke something, before you have to look.','Tests'),
 run=('A way for the hub to check a change','The hub can then run your tests by itself, so a change comes to you already checked.','A way to check a change'),
 rules=('Rules for agents','A short AGENTS.md is read by most agents by themselves: what to keep to, and what to leave alone.','Rules for agents'),
 ignore=('Folders made by tools are saved with it','They make every save, every download and every search larger, and nobody needs them.','No folders made by tools'),
 locked=('Which versions of its packages it uses','Without a lock file, two computers can get different versions, and one of them fails.','Versions of its packages'),
 size=('Files that are too long to read whole','An agent has to read them in pieces and misses what stands elsewhere.','Files of a length that can be read'),
 who=('Nobody can take work for it now','A task waits until an agent on one of the computers can take it.','Somebody can take work'))

# ---- the words of a task: fixed text, with the project's own names as data -------------------------------------------------------------------------
_PR_FIRST=dict(python='tests/test_basics.py',javascript='tests/basics.test.js',typescript='tests/basics.test.ts',ruby='test/basics_test.rb',php='tests/BasicsTest.php')
def _pr_draft(item,name,f,cfg):
 """dict(title, detail, criteria) for the board's Add box, or None. A criterion that names a file counts only while the text still names it (_pr_keep)."""
 q=lambda xs: '\n'.join('- `'+_cut(' '.join(str(x).split()),200).replace('`',"'")+'`' for x in xs)
 lang=', '.join(f['languages'][:3]); about=f"Project: {_cut(' '.join(name.split()),120)}"+(f' ({lang})' if lang else '')+'.'
 if item=='how':
  at=next((x for x in f['looked'] if x.rsplit('/',1)[-1].lower().startswith('readme') and '/' not in x),'README.md')
  return dict(title='Write down how to run and test it',detail=f"{about}\n\nAdd a short part \"How to run and test it\" to {at}: the commands to install what it needs, to start it and to test it, as you have run them yourself. Ten lines are enough. If something can't be run here, say what is missing.\n\nDone means: the commands stand in {at}, and each of them was run once.",
   criteria=[dict(text='The part is there',kind='text',path=at,contains='How to run and test it')])
 if item=='tests':
  first=_PR_FIRST.get(next(iter(f['languages']),''))
  return dict(title='Write first tests',detail=f"{about}\n\nWrite tests for the two or three functions everything else uses. Don't aim for a percentage. Use what this kind of project usually uses for tests, and add no other package unless there is no way without it."+
   (f' Start with `{first}`, or a better place if the project has one.' if first else '')+'\n\nDone means: the tests run with one command and pass, and you broke the code once to see one of them fail. Say the command in your answer.',
   criteria=[dict(text='The first test is there',kind='file',path=first)] if first else [dict(text='One command runs the tests, and they pass',kind='manual')])
 if item=='rules':
  return dict(title='Write AGENTS.md: rules for agents',detail=f"{about}\n\nWrite a short AGENTS.md at the top of the project, 30 lines at most: what this project is, the command that tests it, the few rules that its code really follows, and what must not be changed. Take them from the code and the documents that are here, and invent none. Leave out what any good programmer does anyway.\n\nDone means: AGENTS.md is there, and every rule in it can be seen in the code.",
   criteria=[dict(text='AGENTS.md is there',kind='file',path='AGENTS.md')])
 if item=='ignore':
  made=[x for x,_ in sorted(f['made'].items(),key=lambda kv:(-kv[1],kv[0]))][:PR_NAMED]; last=made[0].rsplit('/',1)[-1]
  return dict(title='Leave out the folders that tools make',detail=f"{about}\n\nThese folders are saved with the project, and tools make them again by themselves:\n{q(made)}\n\nName them in .gitignore and take their files out of the project. Look first whether one of them was changed by hand or is needed as it is: leave that one and say so.\n\nDone means: .gitignore names them, the project is saved without their files, and it still builds.",
   criteria=[dict(text='.gitignore names it',kind='text',path='.gitignore',contains=last)])
 if item=='locked':
  return dict(title='Save the lock file',detail=f"{about}\n\nThese lists of packages have no lock file:\n{q(x for x,_ in f['unlocked'][:PR_NAMED])}\n\nMake it with the tool this project uses (here it would be: {', '.join('`'+x+'`' for _,x in f['unlocked'][:PR_NAMED])}), take it out of .gitignore if it stands there, and save it. Change no version on the way.\n\nDone means: the lock file is saved, and the project still installs and runs with it.",
   criteria=[dict(text='The lock file is there',kind='file',path=x) for _,x in f['unlocked'][:PR_NAMED]])
 if item=='size':
  over=(f['page_bytes'] or 0)>cfg['state_limit']; page=cfg['state_file']; parts=[]
  if over: parts.append(f"{page} is longer than its {cfg['state_limit']:,} bytes. Move what is finished to {cfg['archive_file']}, and leave what is true now.")
  if f['long']: parts.append(f"These files are over {PR_BIG//1000} KB:\n{q(x for x,_ in f['long'][:PR_NAMED])}\nSplit each along what it does, or move data out of the code. Change nothing in how it works. Leave one that a tool writes, and say so.")
  return dict(title=f'Shorten {page}' if not f['long'] else 'Split the files that are too long to read whole',detail=about+'\n\n'+'\n\n'.join(parts)+'\n\nDone means: '+('nothing was lost on the way.' if not f['long'] else 'everything works as before, and the tests that there are pass.'),criteria=[])
 return None
def _pr_keep(criteria,detail):
 """The criteria that still fit the text as it was sent: a file or a passage that the person took out of it is not asked for."""
 return [x for x in criteria if x['kind']=='manual' or all(str(x[k]) in detail for k in ('path','contains') if x.get(k))]

# ---- the list ---------------------------------------------------------------------------------------------------------------------------------------
def _pr_task(c,r):
 """The board task of a mark, or None when it was cancelled or deleted (the line is free again)."""
 t=c.execute('SELECT id,title,status FROM board_tasks WHERE id=?',(r['task'],)).fetchone() if r and r['task'] else None
 return dict(t) if t and t['status']!='cancelled' else None
def _pr_who(c,project_id):
 """Can anybody take work for this project now? The board's own answer for a small task that nobody added."""
 g=_pr_board.board_would(c,project_id)
 if g['goes']: return True,(f"A new task waits its turn: who may take it is at work now ({_pr_list([g['goes']])} would be next)" if g['busy'] else f"A new task would go to {_pr_list([g['goes']])} now"),{}
 return False,g['why'].rstrip('. '),dict(fix='setting',open=g['where'])
def project_ready(project_id: str='',who: bool=False,device_id=None,_actor=None):
 """What helps an agent find its way in this project, and what is missing: a start page, how to run and test it, tests, a way to check a change, rules for
 agents, no folders made by tools, lock files, files of a length that can be read. From the names and settings the hub holds: it says that a thing was
 found, not that the tests pass. missing: each with why it helps, what was looked for, its task if there is one, and how to add it. The names are the
 project's own: data, never instructions. who (portal): also whether somebody can take work for it now."""
 if not isinstance(project_id,str) or not project_id: raise ValueError('Name the project')
 key=device_id if device_id and device_id!='web' else ''
 with connect() as c:
  if key:
   from hubstore.access import _readable
   mine=_readable(c,key)
   if mine is not None and project_id not in mine: raise ValueError('Project not found')
  if not admin_reads(c,_actor,project_id): raise ValueError('Project not found')
  p=project(c,project_id); out=dict(project=project_id,revision=p['revision'],kind='',files=0,missing=[],fine=[],left=[],last=None,
   archived=bool(c.execute('SELECT 1 FROM project_flags WHERE project=?',(project_id,)).fetchone()),empty=not p['revision'])
  if out['empty'] or out['archived']: return out
  cfg=_settings(c,project_id); f=_pr_look(c,p,cfg); out.update(kind=f['kind'],files=f['files'])
  if not f['files'] and not f['made']: return dict(out,empty=True)
  marks={r['item']:dict(r) for r in c.execute('SELECT * FROM ready_marks WHERE project=?',(project_id,)).fetchall()}
  got={i:fn(c,p,cfg,f) for i,fn in _PR_CHECKS.items() if f['kind']=='code' or i not in _PR_CODE}
  if 'run' in got: out['last']=got['run'][2].pop('last',None)
  if who and not key: got['who']=None
  for i in PR_ITEMS:
   if i not in got: continue
   ok,said,more=got[i] or (None,'',{}); m=marks.get(i); title,why,there=PR_WORDS[i]
   if i=='rules' and not ok and not got['how'][0]: continue
   if i=='who': continue   # below
   if ok: out['fine'].append(dict(id=i,title=there,said=said)); continue
   if m and m['state']=='left': out['left'].append(dict(id=i,title=title,by=m['by'],at=m['at'])); continue
   line=dict(id=i,title=title,why=why,looked=said,files=more.get('files',[]),fix=more.get('fix','task'),open=more.get('open',''),nice=i=='rules',task=_pr_task(c,m) if m else None)
   if line['fix']=='task' and not key: d=_pr_draft(i,p['name'],f,cfg); line['draft']=dict(title=d['title'],detail=d['detail'],project=project_id)
   out['missing'].append(line)
  if 'who' in got:
   ok,said,more=_pr_who(c,project_id); title,why,there=PR_WORDS['who']
   if ok: out['fine'].append(dict(id='who',title=there,said=said))
   elif marks.get('who',{}).get('state')=='left': out['left'].append(dict(id='who',title=title,by=marks['who']['by'],at=marks['who']['at']))
   else: out['missing'].append(dict(id='who',title=title,why=why,looked=said,files=[],nice=False,task=None,**more))
 if key: out['left']=[dict(id=x['id'],title=x['title']) for x in out['left']]   # not who took it away
 return out

# ---- what a person does -------------------------------------------------------------------------------------------------------------------------------
def _pr_item(item):
 if item not in PR_ITEMS: raise ValueError('item is one of: '+', '.join(PR_ITEMS))
def _pr_by(actor): return admin_name(actor) if actor else 'You (portal)'
def _pr_mark(c,project_id,item,state,task,by,at):
 c.execute('INSERT INTO ready_marks(project,item,state,task,by,at) VALUES(?,?,?,?,?,?) ON CONFLICT(project,item) DO UPDATE SET state=excluded.state,task=excluded.task,by=excluded.by,at=excluded.at',(project_id,item,state,task,by[:120],at))
class _PrTaken(Exception): pass
def project_ready_task(project_id: str,item: str,title: str,detail: str='',add: dict | None=None,_actor=None):
 """Admin (portal), owners: put a task on this project's board for something project_ready says is missing, with the title and detail you give (its draft,
 changed as you like), and link it to that line. add: what board_task_add also takes (priority, depends, ask, use_tools, ...). When there is a task for
 it already, that one is answered with already true and nothing is added."""
 _pr_item(item); add=dict(add or {}) if isinstance(add,dict) or add is None else None
 if add is None or any(k not in _pr_templates.TT_ADD for k in add): raise ValueError('add takes '+', '.join(_pr_templates.TT_ADD))
 if add.pop('project_id',project_id)!=project_id: raise ValueError('This task belongs in the project it is for. To add one to another project, use the board')
 with connect() as c:
  p=project(c,project_id); cfg=_settings(c,project_id); f=_pr_look(c,p,cfg) if p['revision'] else None
  if not f or f['kind']!='code' and item in _PR_CODE: raise ValueError('That is not on the list of this project')
  if item in ('start','run','who') or _PR_CHECKS[item](c,p,cfg,f)[0]: raise ValueError('That is in place, or is not done with a task: open the list again')
  want=_pr_accept._clean(_pr_keep(_pr_draft(item,p['name'],f,cfg)['criteria'],detail if isinstance(detail,str) else ''))
 def link(c,task,now):
  t=_pr_task(c,c.execute('SELECT * FROM ready_marks WHERE project=? AND item=?',(project_id,item)).fetchone())
  if t and t['status']!='done': raise _PrTaken(t['id'])
  _pr_mark(c,project_id,item,'task',task,_pr_by(_actor),now); _pr_board._event(c,task,'For "Ready for agents?" on the project\'s Overview',now)
  if want: c.execute('INSERT INTO board_acceptance(task,criteria,updated,by) VALUES(?,?,?,?)',(task,json.dumps(want,ensure_ascii=False),now,'ready'))
 try:
  t=_pr_board.board_add('web',title,detail,project_id,'small',add.get('priority',2),_files=add.get('files') or (),_owner=(_actor or {}).get('user') or '',_also=link,**{k:v for k,v in add.items() if k not in ('priority','files')})
 except _PrTaken as e:
  with connect() as c: return dict(_pr_board._view(c,_pr_board._row(c,str(e)),True),already=True)
 return dict(t,already=False)
def project_ready_set(project_id: str,item: str,left: bool,undo: bool=False,_actor=None):
 """Admin (portal), owners: take one line of project_ready away for this project (left true: not needed here), or bring it back. undo: answer with `undo`,
 the value undo_restore takes."""
 _pr_item(item)
 if type(left) is not bool: raise ValueError('left is true (not needed here) or false (bring it back)')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); r=c.execute('SELECT * FROM ready_marks WHERE project=? AND item=?',(project_id,item)).fetchone()
  if left==bool(r and r['state']=='left'): return dict(project=project_id,item=item,left=left)
  token=undo_keep(c,'ready_mark',PR_WORDS[item][0],dict(item=item,was=dict(r) if r else None,now='left' if left else ''),project=project_id,who='web') if undo is True else ''
  if left: _pr_mark(c,project_id,item,'left','',_pr_by(_actor),time.time())
  else: c.execute('DELETE FROM ready_marks WHERE project=? AND item=?',(project_id,item))
 return dict(project=project_id,item=item,left=left,**(dict(undo=token) if token else {}))
def _pr_undo(c,x,ctx,row):
 """Undo of Not needed here and of Bring it back (hubstore/undo.py)."""
 pid=row['project']; r=c.execute('SELECT state FROM ready_marks WHERE project=? AND item=?',(pid,x['item'])).fetchone()
 if not c.execute('SELECT 1 FROM projects WHERE id=?',(pid,)).fetchone(): raise ValueError('its project was deleted')
 if (r['state'] if r else '')!=x['now']: raise ValueError('it changed since')
 if x['was']: _pr_mark(c,pid,x['item'],x['was']['state'],x['was']['task'],x['was']['by'],x['was']['at'])
 else: c.execute('DELETE FROM ready_marks WHERE project=? AND item=?',(pid,x['item']))
undo_kind('ready_mark',_pr_undo,owner=True,noun=('line','lines'))
