#!/usr/bin/env python3
"""Export only public source plus portable templates; no live config or project data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
FILES=['Dockerfile','requirements.txt','server.py','store.py','device_bundle.py','skill_import.py','test_hub.py',
       'static/app.js','static/index.html','static/style.css','client/aihub.py','client/modelswitch.py','client/opencode-plugin.js','client/SETUP.md','client/test_modelswitch.py','client/aihub-update.sh','docs/design.md']
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'client/tests').glob('test_*.py'))]
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'client/aihubclient').rglob('*.py'))]  # the client package (prompt handoffs), installed beside aihub.py
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'deploy/host').glob('*')) if p.name!='config.json' and p.suffix in ('.py','.json','.md')]  # the no-Docker runner
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'hubstore').glob('*.py'))]  # store.py re-exports this package
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'hubweb').glob('*.py'))]  # server.py is built from this package
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'static/ui').rglob('*')) if p.is_file()]  # the animation and graph layers static/js/look.js adds (built from ui-src/)
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'static/js').glob('*.js'))]  # the portal scripts index.html loads before app.js
FILES += ['static/palettes.css']  # the colour themes app.js loads (Colours button)
FILES += ['static/favicon.svg','static/favicon-32.png','static/apple-touch-icon.png']  # the tab icon (portal, classic view and sign-in pages)
FILES += ['static/me.html','static/me.css']  # a person's own page, served at /me (team sign-in, hub 1.44.0; its script is static/js/me.js)
FILES += ['docs/team-sign-in.md','docs/provisioning.md']  # the owner's guides for team sign-in and for groups, offboarding and SCIM (hub 1.46.0), which docs/design.md names
FILES += ['update_bridge.py']  # how update.py on the hub's computer talks to the running hub about updates (hub 1.48.0; hubstore/updates.py)
FILES += ['deploy/opencode/'+name for name in ('Dockerfile','compose.yaml','gateway.py','start.mjs','.dockerignore','README.md')]
FILES += ['deploy/verify_backup.py','release/preflight.py','docs/git-release-checklist.md','docs/restore-drill.md','docs/board-workflows.md']
FILES += ['deploy/restore_backup.py']  # opens an off-disk backup copy with its recovery key (hubstore/offsite_crypt.py), on any computer
FILES += ['static/sw.js','static/alerts.html','static/alerts.css','static/alerts.js']  # the installable app (server.py serves its manifest, service worker and icons, hubweb/app_icons.py draws them) and the Alerts page both portal pages link
FILES += ['static/settings-menu.css','static/login-setup.html','static/login-setup.css','static/login-setup.js','static/qr-code.js']  # the settings menu both portal pages load, and the Sign-in and passkeys page they link (its styles, script and QR code)
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'hub_tests').glob('*.py'))]  # test_hub.py imports its tests from here
FILES += ['portal_tests/syntax_test.js','portal_tests/layout_check.py']  # the portal checks hub_tests/portal_cases.py runs
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'hosted').glob('*.py'))]+['deploy/hosted/compose.yaml','deploy/hosted/init.sh','docs/hosted-hub.md']  # the hosted hub for teams (hub 1.135.0): hub_tests/hosted_cases.py imports it
FILES += ['portal_tests/route_test.js','portal_tests/diff_view_test.js']  # node checks hub_tests/settings_page_cases.py and diff_view_cases.py run
FILES += ['docs/security-overview.md']  # the page a security review starts from (hub 1.57.0); README's Security section links it
FILES += ['docs/chat-and-webhooks.md']  # setting up event webhooks and Slack or Teams chat actions (hub 1.59.0); README links it
FILES += ['docs/git-link.md']  # linking a project to a GitHub or GitLab branch (hub 1.60.0); README links it
FILES += ['docs/agent-board.md']  # the agent board, task controller and worker agents (hub 1.61.0); README links it
FILES += ['docs/admin-api.md']  # the admin API and metrics endpoint for scripts, Prometheus and OpenTelemetry (hub 1.65.0); README links it
FILES += ['docs/trackers.md']  # the Jira and Linear issue tracker link (hub 1.66.0); README links it
FILES += ['docs/postgres-and-standby.md']  # PostgreSQL storage, the standby hub and moving a hub between SQLite and PostgreSQL (hub 1.67.0); README links it
FILES += ['static/setup-guide.html','static/setup-guide.css','static/setup-guide.js','docs/setup-guide.md']  # the setup guide a new hub offers (hub 1.94.0; its script on the front page is static/js/setup-guide-nudge.js)
FILES += ['docs/plugins.md','docs/plugin-example/plugin.json','docs/plugin-example/collector/plugin.json','docs/plugin-example/collector/collect.py']  # writing, installing and running plugins, and the sample plugin (hub 1.100.0); README links it
FILES += [str(p.relative_to(ROOT)) for folder in ('docs/plugin-starter','docs/plugin-dev','builtin/plugins/research-library','builtin/plugins/point-and-fix') for p in sorted((ROOT/folder).rglob('*')) if p.is_file() and '__pycache__' not in p.parts]+['portal_tests/canvas_page.js','portal_tests/plugin_page.js','portal_tests/plugin_starter_test.js']  # plugins with screens (hub 1.310.0): the starter, the developer's tool, the two that come with the hub
FILES += [n for n in (str(p.relative_to(ROOT)) for p in sorted((ROOT/'static').glob('*')) if p.suffix in ('.html','.js','.css')) if n not in FILES]   # the pages of their own (a preview, a plugin's screen, what a screen loads): the portal opens them by address, so no other page names them
FILES += ['docs/live-checks.md']  # checks before a save goes live (hub 1.95.0); the portal panels name it
FILES += ['docs/peer-hubs.md']  # sharing a project with another hub (hub 1.101.0); the portal panel names it
FILES += ['deploy/fips/'+name for name in ('Dockerfile','compose.yaml','entrypoint.sh','openssl-fips.cnf')]+['docs/fips.md']  # the hub and its gateway on a FIPS 140-validated module (hub 1.281.0; hubstore/fips.py)
FILES += ['deploy/check_audit_export.py']  # checks a copy of the audit trail away from the hub (hub 1.284.0); docs/signed-audit-trail.md names it
FILES += ['docs/encryption.md']  # what the hub encrypts, the keys, recovery and disk encryption (hub 1.102.0); the Encryption panel and docs/security-overview.md name it
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'desktop').rglob('*')) if p.is_file() and not {'node_modules','target','gen','icons','shared-modules','repo','build','.flatpak-builder','__pycache__'}&set(p.relative_to(ROOT/'desktop').parts) and p.name not in ('app-icon.png','aihub-desktop.deb','Cargo.lock')]  # the desktop app's source (hub 1.111.0, docs/desktop-apps.md), without what a build makes
FILES += ['docs/desktop-apps.md']  # the desktop apps' guide (hub 1.111.0); README and the Alerts page name it
FILES += ['static/clashes.html','static/clashes.css','static/clashes.js','docs/clashes.md','portal_tests/clashes_page_test.js']  # the clash screen (hub 1.96.0, hubstore/clashes.py) and its page check
FILES += ['docs/help-and-glossary.md']  # Help: the glossary, help on the hub's words and the guides read in the portal (hub 1.225.0; hubweb/help_docs.py lists whichever guides a package holds)
DOCS_INTERNAL=('open-items','known-limits','in-progress','work-items','plan-archive','orchestration-roadmap','generalization-plan','history','ui-redesign','design-teamwork','design-skills-and-state')   # pages for the people and agents building the hub: hubweb/help_docs.py HELP_INTERNAL without docs/design.md, which ships
FILES += [n for n in (str(p.relative_to(ROOT)) for p in sorted((ROOT/'docs').glob('*.md')) if p.stem not in DOCS_INTERNAL) if n not in FILES]   # every guide: the README, the portal's Help and the guides themselves link each other, and _build stops at a link to a page that is missing
FILES += [str(p.relative_to(ROOT)) for p in sorted((ROOT/'docs/releases').glob('*.md'))]   # the release notes the README and the portal's What's new link
FILES += ['setup.py','compose.standalone.yaml']+[str(p.relative_to(ROOT)) for folder in ('deploy/setup','deploy/standalone') for p in sorted((ROOT/folder).iterdir()) if p.is_file()]   # the other ways to run the hub, which the guides name
LOCAL='http://localhost:8080/ai'   # the neutral default hub the source's client files name (hubstore/identity.py DEFAULT_ORIGIN + /ai)
MACHINE_NAMES={'cringeus':'LAPTOP2','funnypc':'a desktop','eg-server':'the home server','schewl':'WORKPC'}   # the original installation's computers, as some tests and comments name them
MACHINES=re.compile(r'(?<![\w-])(?:'+'|'.join(map(re.escape,MACHINE_NAMES))+r')(?![\w-])',re.I)
BINARY=('.mp4','.webm','.png','.gif','.jpg','.jpeg','.webp')   # read as bytes; still scanned
IMAGES=('.svg','.png','.gif','.jpg','.jpeg','.webp')
LEGAL=('LICENSE','NOTICE.md','SECURITY.md')   # every build ships them from release/template: the GNU AGPL v3 text, the licensing notice (copyright, the paid commercial license) and the security policy

# What no shipped file may name: the original installation's address, folders, project ids and network, and anything shaped like a device key.
# check_source() runs it on the source tree too (hub 1.85.0), so a leak is caught where it is written. The source carries the neutral defaults
# itself (hubstore/identity.py, client/aihub.py, client/SETUP.md), so the build no longer rewrites them.
PRIVATE=re.compile(r'phpwizard|/home/eg/|/mnt/files|ai-hub-agent-kit-24db41|ai-workspace-hub-6e1994|server_default|Users\\{1,2}erek\b|aih_[A-Za-z0-9_-]{30,}',re.I)
PRIVATE_WORDS_ENV='AIHUB_PRIVATE_WORDS'   # a file outside the repository, one regular expression a line: words only the owner knows (a street address, a
                                          # second domain). They stay out of this public script. The license contact in NOTICE.md and README.md is public.

def private_words():
    """The extra patterns from AIHUB_PRIVATE_WORDS, or None."""
    name=os.environ.get(PRIVATE_WORDS_ENV,'').strip()
    if not name: return None
    lines=[l.strip() for l in Path(name).read_text(encoding='utf-8').splitlines() if l.strip() and not l.lstrip().startswith('#')]
    return re.compile('|'.join('(?:'+l+')' for l in lines),re.I) if lines else None

def leaks(text,extra=None):
    """The first private reference in text, or ''."""
    for pattern in (PRIVATE,extra):
        found=pattern.search(text) if pattern else None
        if found: return found.group(0)
    return ''

def shipped_sources(root=ROOT):
    """The source files a package is built from: FILES and the release/template overlay."""
    names=[root/name for name in FILES]+[p for p in sorted((root/'release/template').rglob('*')) if p.is_file() and '__pycache__' not in p.parts]
    return [p for p in names if p.is_file()]

def check_source(root=ROOT):
    """[(file, what it names)] for every shipped source file that names the original installation. Empty when the source is neutral."""
    extra=private_words();found=[]
    for p in shipped_sources(root):
        data=p.read_bytes()
        try: text=data.decode('utf-8')
        except UnicodeDecodeError: text=data.decode('latin-1')   # images and other binary files are still scanned
        hit=leaks(text,extra)
        if hit: found.append((str(p.relative_to(root)),hit))
    return found

FLEET=re.compile(r'<a\b[^>]*\bhref="/fleet/"[^>]*>.*?</a>\n?',re.S)   # the Server monitor sidebar link: /fleet/ exists only on the original installation

def portal_page(text):
    """A portal page as the package ships it: no address of the original installation and no Server monitor link. A page without that link
    (owner-set sidebar links replace it) is fine; one the pattern misses stops the build."""
    text=FLEET.sub('',text.replace('https://phpwizard.cc/ai','/ai').replace(' · phpwizard',''))
    if 'href="/fleet/"' in text: raise RuntimeError('Source changed: review the Server monitor link removal')
    return text

def replace_once(text,old,new):
    if text.count(old)!=1: raise RuntimeError('Source changed: review release transformation: '+old[:70])
    return text.replace(old,new)

def add_readme_images(package,images):
    """Copy README images kept outside the hub (the screenshots in the repository's docs/images) into the package; images in release/template win."""
    if images is None: return
    if not images.is_dir(): raise RuntimeError('--images is not a folder: '+str(images))
    dest_dir=package/'docs/images';dest_dir.mkdir(parents=True,exist_ok=True)
    for f in sorted(images.iterdir()):
        if f.is_symlink() or not f.is_file() or f.suffix.lower() not in IMAGES: continue
        dest=dest_dir/f.name
        if not dest.exists(): shutil.copyfile(f,dest)

def check_readme_images(package,required=True):
    """Stop the build when README.md shows an image the package does not carry. A build for this computer (setup.py local, required=False)
    only says so: the screenshots are for readers of the repository, and the hub runs without them."""
    readme=(package/'README.md').read_text()
    refs=set(re.findall(r'(?:src="|\]\()(docs/images/[^")\s]+)',readme))
    missing=sorted(r for r in refs if not (package/r).is_file())
    if missing and not required: print(f'Note: README.md shows {len(missing)} images this package does not carry; the hub does not need them.'); return
    if missing: raise RuntimeError('README.md shows images the package lacks: '+', '.join(missing)+'. Pass --images with a folder that holds them, such as docs/images of the current repository.')

LINK=re.compile(r'(?<!\!)\[(?:[^\[\]]|\[[^\[\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)|\bhref="([^"]+)"')
def dead_links(package):
    """[(page, link)] for each link in the package's Markdown pages to a file the package does not carry. Web addresses, links inside a page and
    code are not looked at; pictures are check_readme_images'."""
    found=[]
    for page in sorted(package.rglob('*.md')):
        text=re.sub(r'(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[ \t]*$','',page.read_text(encoding='utf-8'))
        text=re.sub(r'(`+)(?!`).+?(?<!`)\1(?!`)',lambda m:'' if '](' in m.group(0) else m.group(0),text)
        for a,b in LINK.findall(text):
            link=(a or b).split('#',1)[0].split('?',1)[0]
            if not link or re.match(r'[a-z][a-z0-9+.-]*:|//',link,re.I): continue
            target=(package if link.startswith('/') else page.parent)/link.lstrip('/')
            if not target.exists() or package.resolve() not in (target.resolve(),*target.resolve().parents): found.append((str(page.relative_to(package)),a or b))
    return found

def without_internal_links(text):
    """A guide as the package ships it: a link to a page kept for the people building the hub (DOCS_INTERNAL) becomes its words alone."""
    return re.sub(r'(?<!\!)\[([^\[\]]+)\]\((?:docs/|\.\./docs/)?(?:'+'|'.join(map(re.escape,DOCS_INTERNAL))+r')\.md(?:#[^)\s]*)?\)',r'\1',text)

def build(output,images=None,images_required=True):
    """Build the package into output/ai-workspace-hub-test (and its ZIP). A build that stops leaves no half-made package behind."""
    package=output/'ai-workspace-hub-test'
    if package.exists(): raise RuntimeError('Output folder already exists; choose a clean output location')
    try: _build(output,package,images,images_required)
    except BaseException:
        shutil.rmtree(package,ignore_errors=True)
        for leftover in (output/'ai-workspace-hub-test.zip',output/'ai-workspace-hub-test.zip.sha256'): leftover.unlink(missing_ok=True)
        raise

def _build(output,package,images,images_required):
    found=check_source()
    if found: raise RuntimeError('The source names the original installation; fix it there first: '+'; '.join(f'{n} ({w})' for n,w in found))
    extra=private_words()
    output.mkdir(parents=True,exist_ok=True)
    package.mkdir()
    for name in FILES:
        source=ROOT/name
        if source.is_symlink(): raise RuntimeError('Refusing source symlink')
        dest=package/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest)
    shutil.copytree(ROOT/'release/template',package,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))   # not what Python leaves after running a test
    missing=[name for name in LEGAL if not (package/name).is_file()]
    if missing: raise RuntimeError('Every build ships LICENSE, NOTICE.md and SECURITY.md from release/template; missing: '+', '.join(missing))
    add_readme_images(package,images)
    check_readme_images(package,images_required)
    (package/'env.example').rename(package/'.env.example')
    p=package/'server.py';p.write_text(replace_once(p.read_text(),"'127.0.0.1:*','ai-hub:8790']","'127.0.0.1:*','hub:8790','ai-hub:8790']"))   # the package's compose service is called hub; compose.standalone.yaml's is ai-hub
    p=package/'hubstore/identity.py'   # the default address is already the neutral one in the source; a downloaded copy starts with no sidebar links, even with projects
    p.write_text(replace_once(p.read_text(),"LEGACY_LINKS=[{'label':'Server monitor','url':'/fleet/'}]","LEGACY_LINKS=[]"))
    p=package/'test_hub.py'
    p.write_text(replace_once(p.read_text(),'from deploy.test_git_mirror import *  # noqa: F401,F403  (deploy/git_mirror.py; skipped without git)\n',''))   # the package does not ship deploy/git_mirror.py or its tests
    unshipped=[m for m in re.findall(r'^from (\S+) import \*',p.read_text(),re.M) if not (package/(m.replace('.','/')+'.py')).is_file()]
    if unshipped: raise RuntimeError('test_hub.py imports test modules the package does not ship: '+', '.join(unshipped))   # GitHub's Tests run would fail on the import
    for name in ('static/index.html',):   # the portal page (/classic is made from it on each request)
        p=package/name;p.write_text(portal_page(p.read_text()))
    state=ROOT/'.aihub/state.json'
    revision=json.loads(state.read_text())['revision'] if state.exists() else None
    if revision is None and os.environ.get('AI_SOURCE_REVISION','').isdigit(): revision=int(os.environ['AI_SOURCE_REVISION'])   # GitHub's Build and release workflow: the Hub-Revision its commit names
    (package/'SOURCE.json').write_text(json.dumps({'source_revision':revision,'edition':'standalone-test','license':'AGPL-3.0-only'},indent=2)+'\n')
    for p in package.rglob('*'):
        if p.is_dir(): p.chmod(0o755)
        else:
            p.chmod(0o755 if p.name in ('start.sh','aihub-update.sh','update.sh','update.py') else 0o644)
            content=p.read_bytes().decode('latin-1') if p.suffix.lower() in BINARY else p.read_text()   # videos and README screenshots are binary; still scanned
            if p.suffix.lower() not in BINARY and MACHINES.search(content):   # a downloaded copy names no computer of the original installation
                content=MACHINES.sub(lambda m:MACHINE_NAMES[m.group(0).lower()],content);p.write_text(content)
            if p.name.lower()=='readme.md' and re.search(r'(?im)^##.*upload.*github|git (?:push|remote add)|YOUR_NEW_REPOSITORY_URL',content):
                raise RuntimeError('README must not include GitHub upload instructions: '+str(p))
            if leaks(content,extra):
                raise RuntimeError('Private installation reference or credential-like string: '+str(p)+' ('+leaks(content,extra)+')')
    for p in [*(package/'docs').rglob('*.md'),package/'README.md']:
        text=p.read_text(encoding='utf-8');plain=without_internal_links(text)
        if p.parent.name=='releases': plain=re.sub(r'\]\((?:\./)?docs/',']('+'../',plain)   # a release page that names a guide as from the project's top folder (1.283.0)
        if plain!=text: p.write_text(plain,encoding='utf-8')
    dead=dead_links(package)
    if dead: raise RuntimeError('Pages of the package link to files it does not carry (add them to FILES or fix the link): '+'; '.join(f'{page}: {link}' for page,link in dead))
    # Descriptor lists the exact portable snapshot; no private project history is copied.
    shutil.copyfile(package/'.env.example',package/'env.example')
    kit_files={str(p.relative_to(package/'builtin/agent-kit')):str(p.relative_to(package)) for p in sorted((package/'builtin/agent-kit').rglob('*')) if p.is_file()}
    hub_files={str(p.relative_to(package)):str(p.relative_to(package)) for p in sorted(package.rglob('*')) if p.is_file()}
    # The sync protocol excludes .env names; keep the harmless template under a portable name.
    hub_files.pop('.env.example')
    hub_files['builtin/projects.json']='builtin/projects.json'
    specs=[dict(key='hub',id='builtin-ai-workspace-hub',name='AI Workspace Hub',description='Portable server, clients, features and build sources.',files=hub_files),dict(key='agent-kit',id='builtin-ai-hub-agent-kit',name='AI Hub Agent Kit',description='Agent rules, skills, memory templates and installer.',files=kit_files)]
    (package/'builtin/projects.json').write_text(json.dumps(specs,indent=2)+'\n')
    hashes={str(p.relative_to(package)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(package.rglob('*')) if p.is_file()}
    (package/'MANIFEST.sha256').write_text(''.join(h+'  '+name+'\n' for name,h in hashes.items()))
    archive=output/'ai-workspace-hub-test.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(package.rglob('*')):
            if p.is_file(): z.write(p,str(p.relative_to(output)))
    archive.with_suffix('.zip.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n')
    print('Built:',archive)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path,nargs='?')
    parser.add_argument('--images',type=Path,help='folder with README images not saved in release/template/docs/images')
    parser.add_argument('--images-optional',action='store_true',help='build even when README images are missing (setup.py local: a hub for this computer)')
    parser.add_argument('--check-source',action='store_true',help='only check that the shipped source files name no private installation (set AIHUB_PRIVATE_WORDS for your own words)')
    args=parser.parse_args()
    if args.check_source:
        found=check_source()
        for name,what in found: print(f'{name}: {what}')
        raise SystemExit(1 if found else print('The shipped source names no private installation.') or 0)
    if not args.output: parser.error('give an output folder, or --check-source')
    build(args.output.resolve(),args.images.resolve() if args.images else None,not args.images_optional)
