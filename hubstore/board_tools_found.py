"""Tools the hub works out itself for board work nobody named any for (hub 1.323.0; docs/agent-board.md, "Tools the work needs").

A leader names the tools an item needs (hubstore/board_tools.py). A ready task, a small item kept as one task without a word on tools, or a plan whose
leader named none had none, so Claude Code on a computer was refused `python3 -m unittest`, the worker could not check its work and the reviewer could
not either. When such work goes to an agent, or its review does, the hub adds the ordinary programs it needs to the project's list, as a leader's are:

- programs the task's own words name as a command: in backticks (`pytest -q`), or followed by arguments (npm test, go test ./...). A word in a
  sentence ("make it go") is none, and neither is one the task says not to use;
- the program that runs the project's own files: python3, node, npm and so on (TF_FILES).

Only from the short lists below: never a shell, docker, git, ssh, sudo, a program that fetches and runs others (npx, uvx, pip), a network host or a
credential. Never while the task waits for a yes (it does not go out then), with Use tools off, for a project whose work runs in containers (nothing is
narrowed there), or a tool a person took off this project's list (project_tools_off, kept by project_tools_remove until a person adds it again). The
words of somebody outside (an address, a Git issue, a tracker, a plugin) name nothing: only the project's files count for such work.
New table: project_tools_off."""
import json, re, time
from hubstore.db import connect

TF_BY='The hub (its files and the task name it)'
# Each program, and the words that make it a command when it stands outside backticks.
TF_PROGRAMS={'python3':'','python':'','pytest':'','tox':'','nox':'','ruff':'check|format','mypy':'','uv':'run|sync','node':'','npm':'test|run|ci|install|start','pnpm':'test|run|install|start',
 'yarn':'test|run|install|start','deno':'test|run|check|lint','bun':'test|run|install','tsc':'','jest':'','vitest':'run','go':'','gofmt':'','cargo':'test|build|run|check|clippy|fmt','make':'','cmake':'','ctest':'',
 'ruby':'','rake':'','rspec':'','bundle':'','php':'','phpunit':'','composer':'install|test','java':'','javac':'','mvn':'test|verify|package|clean','gradle':'test|build|check',
 'dotnet':'test|build|run|restore','swift':'','mix':'','flutter':'test|analyze'}
TF_PLAIN=frozenset(('go','make','mix','swift','bundle','java'))   # words of a sentence too: outside backticks only with arguments that no sentence has
TF_RUN=re.compile(r'(?<![\w./@-])(?P<name>'+'|'.join(sorted(TF_PROGRAMS,key=len,reverse=True))+r')(?:\.exe)?[ \t]+(?P<rest>[^\s`,;]+(?:[ \t]+[^\s`,;]+)?)')
TF_CODE=re.compile(r'```[^\n]*\n(.*?)```|`([^`\n]{1,300})`',re.S)
TF_FIRST=re.compile(r'(?:^|&&|\|\|?|;|\n)[ \t]*(?:\$[ \t]+)?(?:[A-Z_][A-Z0-9_]*=\S*[ \t]+)*([a-z][a-z0-9]*)(?:\.exe)?(?=\s|$)')
TF_NOT=re.compile(r"\b(?:no|not|never|without|avoid|don't|instead of|rather than)\b[^.;\n]{0,30}$",re.I)
TF_ARG=re.compile(r'-{1,2}[A-Za-z]|\.{1,2}/|[\w./-]+/[\w./*-]*$|[\w./-]+\.(?:py|js|mjs|cjs|ts|rb|php|java|go|toml|cfg|ini|json)$')
TF_SKIP=re.compile(r'(?:^|/)(?:node_modules|vendor|third_party|dist|build|\.venv|venv)/')

def _ends(files,*ends): return any(f.endswith(ends) for f in files)
def tf_files(files):
 """The programs that run a project's own files: {name: why}."""
 files=[f for f in files if not TF_SKIP.search(f)]; names={f.rsplit('/',1)[-1] for f in files}; out={}
 tests=any(re.search(r'(?:^|/)(?:tests?|spec)(?:/|$)|(?:^|/)test_[^/]*\.py$|_test\.py$',f) for f in files)
 if _ends(files,'.py') and (tests or names&{'pyproject.toml','setup.cfg','setup.py','tox.ini','pytest.ini','requirements.txt','Pipfile'}): out['python3']='the project has Python files with tests or settings'
 if 'package.json' in names:
  out.update(node='the project has a package.json',npm='the project has a package.json')
  if 'pnpm-lock.yaml' in names: out['pnpm']='the project has a pnpm-lock.yaml'
  if 'yarn.lock' in names: out['yarn']='the project has a yarn.lock'
 elif _ends(files,'.js','.mjs','.cjs'): out['node']='the project has JavaScript files'
 for have,tool in (('go.mod','go'),('Cargo.toml','cargo'),('pom.xml','mvn'),('composer.json','php'),('Package.swift','swift'),('mix.exs','mix')):
  if have in names: out[tool]=f'the project has a {have}'
 if names&{'build.gradle','build.gradle.kts'}: out['gradle']='the project has a Gradle build'
 if names&{'Gemfile','Rakefile'}: out.update(ruby='the project has Ruby files',bundle='the project has Ruby files')
 if _ends(files,'.csproj','.sln','.fsproj'): out['dotnet']='the project has .NET files'
 return out
def tf_words(text):
 """The programs a task's words name as a command: {name: why}."""
 out={}; text=(text or '')[:40000]
 for m in TF_CODE.finditer(text):
  if m[2] and TF_NOT.search(text[max(0,m.start()-60):m.start()]): continue
  for name in TF_FIRST.findall(m[1] or m[2] or ''):
   if name in TF_PROGRAMS: out[name]='the task names it as a command'
 for m in TF_RUN.finditer(TF_CODE.sub(lambda m:' '*len(m[0]),text)):
  name=m['name']; first=m['rest'].split()[0].rstrip('.:)'); second=(m['rest'].split()+['',''])[1]
  if TF_NOT.search(text[max(0,m.start()-60):m.start()]): continue
  if name in TF_PLAIN: yes=re.match(r'-{1,2}[A-Za-z]',first) or name=='go' and first in ('test','build','run','vet') and re.match(r'\.{1,3}(?:/|$)|-|\S+\.go$',second)
  else: yes=TF_ARG.match(first) or TF_PROGRAMS[name] and re.fullmatch(TF_PROGRAMS[name],first)
  if yes: out[name]='the task names it as a command'
 return out

def _theirs(c,t):
 """Whether the words of this work are (or hold) somebody else's: an address from outside, a Git issue, a plugin, a tracker."""
 by=str(t['created_by'] or '')
 return ':' in by or bool(c.execute('SELECT 1 FROM tracker_items WHERE ref=?',(t['id'],)).fetchone())
def _off(c,project): return {r[0] for r in c.execute("SELECT name FROM project_tools_off WHERE project=? AND kind='command'",(project,))}
def tools_found(c,t,now=None,group=()):
 """Inside the board's transaction, just before work (or its review) on task or item t goes to an agent: add what it needs and the project does not
 have. Nothing when tools were named for it, or may not be used. Returns the names added."""
 from hubstore import board, environments
 from hubstore.board_tools import _approved, tools_record, tools_use
 now=now or time.time(); project=t['project']
 if not project or not tools_use(c,t) or str(t['created_by'] or '') in board.REPEATING_JOBS: return []
 item=c.execute('SELECT * FROM board_tasks WHERE id=?',(t['product'],)).fetchone() if t['product'] else None
 for x in (t,item):
  if not x: continue
  r=c.execute('SELECT asked_by,tools FROM board_tools WHERE task=?',(x['id'],)).fetchone()
  if r and r['asked_by']!=TF_BY and json.loads(r['tools'] or '[]'): return []   # somebody said what it needs
 if environments.describe(c,project)['active']: return []
 r=c.execute('SELECT m.manifest FROM projects p JOIN checkpoints m ON m.project=p.id AND m.revision=p.revision WHERE p.id=?',(project,)).fetchone()
 found=tf_files(json.loads(r[0])) if r else {}
 if not _theirs(c,item or t):
  from hubstore.acceptance import ac_criteria
  said=[x for k in (t,*group) for x in (k['title'],k['detail'],*(a.get('text') or '' for a in ac_criteria(c,k['id']) or ()))]
  found={**tf_words('\n'.join(said)),**found}
 off=_off(c,project); have=_approved(c,project); new=[n for n in found if n not in off and ('command',n) not in have]
 if not new: return []
 tools_record(c,t,[dict(kind='command',name=n,reason=w) for n,w in sorted(found.items()) if n not in off],TF_BY,now,granted=TF_BY)
 return new
