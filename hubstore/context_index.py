"""What a project's file list alone says about it: its languages, the files worth reading first, and a Docker profile.

Pure, for the development-environment choice (hubstore/environments.py names the profiles): summarize(manifest) takes a
dict of relative path -> hash, reads no file contents, touches no database and always answers the same for the same
manifest (ties break alphabetically). Folders that hold a bundled copy of someone else's code or generated output
(node_modules, vendor, site-packages, dist, build, target, virtualenvs, caches) are skipped, so vendored files cannot
tilt the answer; the project's own files are all that count."""

MAX_LANGUAGES=6
MAX_ENTRYPOINTS=8
PROFILES=('python','node','java','go')   # the profiles hubstore/environments.py offers

EXT_LANGUAGE={}
for _exts,_lang in (
 (('py','pyw','pyi','ipynb'),'python'),
 (('js','mjs','cjs','jsx'),'javascript'),
 (('ts','tsx','mts','cts'),'typescript'),
 (('go',),'go'),
 (('java',),'java'),
 (('kt','kts'),'kotlin'),
 (('rs',),'rust'),
 (('rb','rbw'),'ruby'),
 (('php',),'php'),
 (('c','h'),'c'),
 (('cpp','cc','cxx','hpp','hxx','hh'),'c++'),
 (('cs',),'c#'),
 (('swift',),'swift'),
 (('scala',),'scala'),
 (('sh','bash','zsh','fish','bats'),'shell'),
 (('ps1','psm1','psd1'),'powershell'),
 (('pl','pm'),'perl'),
 (('lua',),'lua'),
 (('dart',),'dart'),
 (('r',),'r'),
 (('html','htm','xhtml','vue','svelte'),'html'),
 (('css','scss','sass','less'),'css'),
 (('json','jsonc','webmanifest'),'json'),
 (('yaml','yml'),'yaml'),
 (('toml',),'toml'),
 (('ini','cfg','conf'),'ini'),
 (('xml','svg','plist'),'xml'),
 (('md','markdown'),'markdown'),
 (('sql',),'sql'),
):
 for _e in _exts: EXT_LANGUAGE[_e]=_lang

EXT_PROFILE={}
for _exts,_profile in (
 (('py','pyw','pyi','ipynb'),'python'),
 (('js','mjs','cjs','jsx','ts','tsx','mts','cts'),'node'),
 (('java','kt','kts'),'java'),
 (('go',),'go'),
):
 for _e in _exts: EXT_PROFILE[_e]=_profile

ROOT_MARKERS={}
for _names,_profile in (
 (('requirements.txt','requirements-dev.txt','pyproject.toml','setup.py','setup.cfg','pipfile','tox.ini','pytest.ini',
   'noxfile.py','environment.yml','environment.yaml'),'python'),
 (('package.json','tsconfig.json','jsconfig.json','deno.json','deno.jsonc'),'node'),
 (('pom.xml','build.gradle','build.gradle.kts','settings.gradle','settings.gradle.kts','gradle.properties','gradlew','mvnw'),'java'),
 (('go.mod',),'go'),
):
 for _n in _names: ROOT_MARKERS[_n]=_profile

ENTRY_BASE={}
for _names,_rank in (
 (('readme','readme.md','readme.rst','readme.txt','readme.markdown'),0),
 (('ai_context.md',),1),
 (('contributing.md','contributing.rst','contributing'),2),
 (('changelog.md','changelog.rst','changelog','news.md'),8),
 (('license','license.md','license.txt','notice','notice.md','notice.txt','authors','authors.md','copying','code_of_conduct.md'),7),
 (('requirements.txt','requirements-dev.txt','pyproject.toml','setup.py','pipfile','package.json','tsconfig.json','go.mod',
   'cargo.toml','pom.xml','build.gradle','build.gradle.kts','settings.gradle','gemfile','composer.json','environment.yml',
   'deno.json'),4),
 (('makefile','dockerfile','compose.yaml','compose.yml','docker-compose.yml','docker-compose.yaml','tox.ini','pytest.ini',
   'setup.cfg','noxfile.py','jest.config.js','jest.config.ts','webpack.config.js','vite.config.js','vite.config.ts',
   'rollup.config.js','babel.config.js','gulpfile.js','gradlew','mvnw','jenkinsfile','.gitlab-ci.yml','azure-pipelines.yml','.travis.yml',
   'appveyor.yml'),5),
):
 for _n in _names: ENTRY_BASE[_n]=_rank

VENDORED={'node_modules','bower_components','vendor','vendored','third_party','thirdparty','site-packages','dist','build',
 'out','target','coverage','htmlcov','__pycache__','.tox','.nox','.eggs','.venv','venv','virtualenv','.cache','.mypy_cache',
 '.pytest_cache','.idea','.vscode','.next','.nuxt','.svelte-kit','.turbo'}

def _ext(path):
 """The extension of the path's own name, lower case: 'README.md' -> 'md', '.gitignore' -> '' (a dotfile, not an extension)."""
 name=path.rsplit('/',1)[-1]
 stem,_,ext=name.rpartition('.')
 return ext.lower() if stem else ''
def _vendored(path):
 """True when any folder of the path carries bundled or generated files rather than the project's own."""
 return any(part in VENDORED for part in path.split('/')[:-1])
def _entry_rank(path):
 """Reading order of a doc, manifest or build/test config: README first, then contributing docs, licenses, dependency
 manifests, build and test config, CI workflows; the deeper a file sits, the later it comes. None for anything else."""
 parts=path.split('/')
 rank=ENTRY_BASE.get(parts[-1].lower())
 if rank is None:
  low=path.lower()
  if low.startswith('.github/workflows/') and low.endswith(('.yml','.yaml')): rank=4
 return None if rank is None else rank+len(parts)-1

def summarize(manifest):
 """Summarize a project's manifest (relative path -> hash) from the file list alone. Returns:
 languages (up to 6, most files first, ties alphabetical), entrypoints (up to 8 docs, manifests and build/test config,
 README first), suggested_profile ('python', 'node', 'java' or 'go', or 'base' when nothing points at one), and
 confidence (whether the evidence is clear). A root manifest such as requirements.txt, package.json, go.mod or pom.xml
 settles the profile; without one, the code files do; a tie or no evidence at all answers confidence False.
 The hash values are never read."""
 if not isinstance(manifest,dict) or not all(isinstance(p,str) and p for p in manifest):
  raise ValueError('manifest must be a dict of relative path to hash')
 files=[p for p in manifest if not _vendored(p)]
 langs={}
 for p in files:
  lang=EXT_LANGUAGE.get(_ext(p))
  if lang: langs[lang]=langs.get(lang,0)+1
 languages=[lang for lang,_ in sorted(langs.items(),key=lambda kv:(-kv[1],kv[0]))[:MAX_LANGUAGES]]
 ranked=[]
 for p in files:
  rank=_entry_rank(p)
  if rank is not None: ranked.append((rank,p))
 ranked.sort()
 entrypoints=[p for _,p in ranked[:MAX_ENTRYPOINTS]]
 code=dict.fromkeys(PROFILES,0); markers=dict.fromkeys(PROFILES,0)
 for p in files:
  profile=EXT_PROFILE.get(_ext(p))
  if profile: code[profile]+=1
  if '/' not in p:
   profile=ROOT_MARKERS.get(p.lower())
   if profile: markers[profile]+=1
 marked=[profile for profile in PROFILES if markers[profile]]
 if len(marked)==1:
  suggested,clear=marked[0],True
 elif marked:
  marked.sort(key=lambda profile:(-code[profile],-markers[profile]))   # several root manifests: the code files settle it
  suggested=marked[0]; clear=code[marked[0]]>code[marked[1]]
 else:
  top=max(code.values())
  winners=[profile for profile in PROFILES if top and code[profile]==top]
  suggested=winners[0] if winners else 'base'; clear=len(winners)==1
 return {'languages':languages,'entrypoints':entrypoints,'suggested_profile':suggested,'confidence':clear}


def environment_plan(manifest,summary=None):
 """Deterministic suggestions only. No repository commands, file contents or image names."""
 if summary is None: summary=summarize(manifest)
 paths={p.lower() for p in manifest if not _vendored(p)}
 profile=summary['suggested_profile'] if summary['confidence'] else ''
 frameworks={'Django':('manage.py',),'Next.js':('next.config.js','next.config.ts','next.config.mjs'),
             'Vite':('vite.config.js','vite.config.ts','vite.config.mjs'),'Nuxt':('nuxt.config.ts','nuxt.config.js'),
             'Maven':('pom.xml',),'Gradle':('build.gradle','build.gradle.kts')}
 markers=('requirements.txt','pyproject.toml','uv.lock','poetry.lock','pipfile.lock','package.json',
          'package-lock.json','yarn.lock','pnpm-lock.yaml','pom.xml','build.gradle','build.gradle.kts','go.mod','go.sum')
 tests=set()
 for p in paths:
  name=p.rsplit('/',1)[-1]
  if name.startswith('test') and name.endswith('.py'): tests.add('python')
  if name.endswith('_test.go'): tests.add('go')
  if name.endswith(('.test.js','.test.mjs','.test.cjs')): tests.add('node')
 # Never promise that repository dependencies are available in the network-disabled check.
 return dict(profile=profile,check=profile if profile in tests else '',
             tools=[name for name,keys in frameworks.items() if paths.intersection(keys)],
             manifests=[name for name in markers if name in paths],
             compose=bool(paths.intersection({'compose.yaml','compose.yml','docker-compose.yaml','docker-compose.yml'})))
