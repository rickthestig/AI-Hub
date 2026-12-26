#!/usr/bin/env python3
"""Build once, smoke-test an isolated DB clone, promote, and roll back code/image.
Install a reviewed copy outside the synchronized checkout. Never restore the live DB.

Hub 1.159.0 (December 20 review, reliability item 1; docs/test-gate.md):
- Each test run in a container has a name of its own (aihub-gate-<revision>-<run id>) and the label io.aihub.gate, its own time budget
  (AIHUB_GATE_TEST_SECONDS, default 900) apart from other commands' 600, and is removed by that name when it runs out of time. Containers
  left by an earlier run that was itself stopped are removed at the start. A run out of time says which test the suite was in last.
- The suite's own budget (AIHUB_TEST_BUDGET, set to the gate's budget less 60 s) stops it first, with a list of what did not run.
- Each step prints one line "AIHUB-STEP <step> <state> ..." (snapshot, tests, portal, image, staging, live), which the hub reads to show
  saved, pulled, tested and live on Home with the step that failed.
- A save that changes only Markdown documentation (AI_CONTEXT.md, docs/**/*.md; never docs/plugin-example/) beside a revision that is live
  goes live without a rebuild: the gate proves no other file differs from the live record (code, packaging, tests, policy and compose
  files all count as other files), checks that the changed pages' relative links lead to files in the revision, copies those pages into
  the live folder and records the revision with the same image. AIHUB_DOCS_FAST=0 turns this off.
"""
import argparse
from contextlib import closing
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import time

ROOT = Path('/home/eg/server')
PROJECT = 'ai-workspace-hub-6e1994'
STAGING = 'ai-hub-staging'
NETWORK = 'ai-hub-staging-private'
KEEP_BACKUPS = 30
BACKUP_NAME = re.compile(r'[0-9]{8}-[0-9]{6}-r[0-9]+-[0-9a-f]{6}')
GB = 1024**3

SMOKE = r'''
import base64, json, secrets, sqlite3, urllib.request, urllib.error
from pathlib import Path
import store

def check(ok, message):
    if not ok: raise RuntimeError(message)
def request(path, token=None, payload=None):
    headers = {'User-Agent':'AIHub-staging-smoke'}
    if token: headers['Authorization']='Bearer '+token
    if payload is not None: headers['Content-Type']='application/json'
    req=urllib.request.Request('http://127.0.0.1:8790'+path, headers=headers,
        data=json.dumps(payload).encode() if payload is not None else None)
    with urllib.request.urlopen(req, timeout=15) as res: return res.read()
key=store.tokens_create('staging-only smoke test')['token']
def rpc(op, **args): return json.loads(request('/api/rpc',key,{'op':op,'args':args}))
check(json.loads(request('/healthz'))=={'ok':True}, 'Health response mismatch')
expected=json.loads(Path('/data/expected-projects.json').read_text())
projects=rpc('list_projects')
check(sorted(p['id'] for p in projects)==expected, 'Copied project inventory mismatch')
p=rpc('create_project',name='Staging smoke '+secrets.token_hex(6))
body=b'checkpoint smoke test\n'
rpc('checkpoint',project_id=p['id'],base_revision=0,summary='staging only',files={'smoke.txt':base64.b64encode(body).decode()})
check(base64.b64decode(rpc('read_file',project_id=p['id'],path='smoke.txt')['content_base64'])==body,'Checkpoint readback mismatch')
name='staging-smoke-'+secrets.token_hex(6)
skill='---\nname: '+name+'\ndescription: Verify the isolated staging skill store.\n---\nStaging only.\n'
published=rpc('skill_publish',name=name,files={'SKILL.md':skill},changelog='staging only')
fetched=rpc('skill_get',name=name,include_files=True)
check(fetched['version']==published['version'] and fetched['contents']['SKILL.md']==skill,'Skill readback mismatch')
check(rpc('skill_read_file',name=name,path='SKILL.md')['text']==skill,'Skill file mismatch')
web=Path('/run/secrets/web_token').read_text().strip()
check(request('/',web)==Path('static/index.html').read_bytes(),'Web UI mismatch')
check(request('/static/app.js',web)==Path('static/app.js').read_bytes(),'JavaScript mismatch')
try: request('/api/rpc',payload={'op':'list_projects','args':{}})
except urllib.error.HTTPError as exc: check(exc.code==401,'Unauthenticated request did not return 401')
else: raise RuntimeError('Unauthenticated request was accepted')
print('Staging passed: health, project inventory, checkpoint/read, skill publish/fetch, UI/JS, unauthorized 401',flush=True)
'''

GATE_LABEL = 'io.aihub.gate'
DOCS_FAST = re.compile(r'(AI_CONTEXT\.md|docs/(?!plugin-example/)[A-Za-z0-9._/-]+\.md)')
MD_LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')

def step(name, state, detail=''):
    """One line the hub reads to show where a deploy stands (hubstore/deploy_steps.py)."""
    print(f'AIHUB-STEP {name} {state}' + (f' {detail}' if detail else ''), flush=True)

def gate_seconds(env=os.environ):
    try: return max(120, min(7200, int(env.get('AIHUB_GATE_TEST_SECONDS') or 900)))
    except ValueError: return 900

def image_file(snapshot, env=os.environ):
    """Which Dockerfile and stage the hub's image comes from (hub 1.281.0, docs/fips.md): AI_HUB_IMAGE_FILE, a file in the revision such as
    deploy/fips/Dockerfile, and AI_HUB_IMAGE_TARGET. Without them the revision's own Dockerfile, as always."""
    name=env.get('AI_HUB_IMAGE_FILE','').strip(); target=env.get('AI_HUB_IMAGE_TARGET','').strip()
    if not name:
        require(not target, 'AI_HUB_IMAGE_TARGET is set without AI_HUB_IMAGE_FILE')
        return []
    path=safe_path(snapshot,name); require(path.is_file(), f'AI_HUB_IMAGE_FILE is not in this revision: {name}')
    return ['--file',str(path),*(['--target',target] if target else [])]

def broken_links(name, text, files):
    """The relative links in a Markdown page that lead to no file (or folder) in `files`, or out of the project."""
    base=PurePosixPath(name).parent; bad=[]
    for target in MD_LINK.findall(text):
        if re.match(r'[a-z][a-z0-9+.-]*:',target,re.I) or target.startswith('#'): continue
        path=target.split('#',1)[0].split('?',1)[0]
        if not path: continue
        parts=[]; out=False
        for part in (base/path).parts:
            if part=='..':
                if not parts: out=True; break
                parts.pop()
            elif part not in ('.',''): parts.append(part)
        linked='/'.join(parts)
        if out or not (linked in files or any(k.startswith(linked.rstrip('/')+'/') for k in files)): bad.append(target)
    return bad

def require(condition, message):
    if not condition: raise RuntimeError(message)

def command(*args, capture=False, input=None, timeout=600):
    result = subprocess.run(args, check=True, text=True, input=input,
                            stdout=subprocess.PIPE if capture else None, timeout=timeout)
    return result.stdout.strip() if capture else None

def safe_path(root, name):
    p = PurePosixPath(name)
    require(bool(name) and not p.is_absolute() and '\\' not in name and
            all(part not in ('', '.', '..') for part in name.split('/')), 'Unsafe snapshot path')
    require(not any(part.lower() in ('web-token', 'key.txt', 'config.json', '.aihub', '.git') for part in p.parts), 'Private snapshot path')
    target = root / name
    require(not any(part.is_symlink() for part in (target, *target.parents)), 'Symlink in snapshot path')
    return target

def clone_db(source, target):
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True, timeout=30)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        require(dst.execute('PRAGMA integrity_check').fetchone()[0]=='ok', 'Database backup failed integrity check')

SEAL_CONTAINER = 'ai-hub-hub-1'

def _sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda: f.read(1<<20), b''): h.update(block)
    return h.hexdigest()

def seal_backup(plain, container=SEAL_CONTAINER, timeout=1800):
    """Hub 1.102.0 (docs/encryption.md): encrypt a deploy backup's database with the hub's recovery key, inside the running hub's container
    (python -m hubstore.atrest seal-stream: the key never leaves the hub), check the result opens to the same bytes, then remove the plain
    copy. deploy/restore_backup.py opens hub.sqlite3.aihb with the recovery key. Any problem (encryption at rest off, a hub older than 1.102.0,
    no docker) keeps the plain copy and says why: a deploy never fails here. Returns the file that is kept."""
    sealed=plain.with_name(plain.name+'.aihb')
    try:
        want=_sha256(plain)
        with open(plain,'rb') as src, open(sealed,'wb') as out:
            r=subprocess.run(['docker','exec','-i',container,'python','-m','hubstore.atrest','seal-stream'],stdin=src,stdout=out,stderr=subprocess.PIPE,timeout=timeout)
            out.flush(); os.fsync(out.fileno())
        said=r.stderr.decode('utf-8','replace').strip().splitlines()
        if r.returncode==3: raise RuntimeError('encryption at rest is off on the hub')
        require(r.returncode==0 and said and said[-1]==want, 'the hub could not encrypt it'+(': '+said[-1][:200] if said else ''))
        with open(sealed,'rb') as src:
            c=subprocess.run(['docker','exec','-i',container,'python','-m','hubstore.atrest','check-stream'],stdin=src,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=timeout)
        said=c.stderr.decode('utf-8','replace').strip().splitlines()
        require(c.returncode==0 and said and said[-1]==want, 'the encrypted copy did not check out')
        sealed.chmod(0o600); plain.unlink()
        print(f'Deploy backup encrypted: {sealed.name}',flush=True)
        return sealed
    except Exception as e:
        sealed.unlink(missing_ok=True)
        print(f'Deploy backup kept plain ({e})',flush=True)
        return plain

def wait_healthy(container, timeout=120):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            status=json.loads(command('docker','inspect','--format','{{json .State}}',container,capture=True,timeout=10))
            if status.get('Health',{}).get('Status')=='healthy': return
            if not status.get('Running'): break
        except subprocess.CalledProcessError:
            pass
        time.sleep(2)
    raise RuntimeError(f'{container} did not become healthy within {timeout}s')

class Deployment:
    def __init__(self, root=ROOT):
        self.root=Path(root)
        self.source=self.root/'ai-hub-home'
        self.live=self.root/'ai-hub'
        self.database=Path('/mnt/files/.ai-hub/hub.sqlite3')
        self.record=self.root/'ai-hub-deployed.json'
        self.space_margin=GB

    def snapshot(self, target):
        state=json.loads((self.source/'.aihub/state.json').read_text())
        require(state['project']==PROJECT and type(state['revision']) is int, 'Wrong deployment project/revision')
        manifest=state['manifest']
        require({'server.py','store.py','Dockerfile','compose.yaml','test_hub.py'} <= manifest.keys(), 'Incomplete snapshot')
        target.mkdir()
        for name,digest in manifest.items():
            source=safe_path(self.source,name)
            safe_path(self.live,name)
            data=source.read_bytes()
            require(hashlib.sha256(data).hexdigest()==digest, f'Snapshot hash mismatch: {name}')
            dest=safe_path(target,name)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data); dest.chmod(0o644)
        # Docker COPY preserves modes but assigns root ownership; runtime UID needs traversal.
        target.chmod(0o755)
        for directory in target.rglob('*'):
            if directory.is_dir(): directory.chmod(0o755)
        require((target/'compose.yaml').read_bytes()==(self.live/'compose.yaml').read_bytes(), 'Review Compose changes manually')
        return state

    def clear_gate_containers(self):
        """Remove test containers an earlier gate left when it was itself stopped (they carry GATE_LABEL). Never anything else."""
        try:
            left=command('docker','ps','-aq','--filter',f'label={GATE_LABEL}=1',capture=True,timeout=30).split()
            for cid in left: command('docker','rm','--force',cid,timeout=60)
            if left: print(f'Removed {len(left)} test container(s) left by an earlier run',flush=True)
        except Exception as fault:
            print(f'Old test containers were not cleared: {fault}',flush=True)

    def run_tests(self, snapshot, revision, *suite):
        """One test run in a container named for this run. Streams its output, remembers the suite's last progress line, and on running out
        of time removes the container by its name and says where the suite was."""
        budget=gate_seconds(); name=f'aihub-gate-r{revision}-{secrets.token_hex(4)}'
        args=['docker','run','--rm','--name',name,'--label',f'{GATE_LABEL}=1','--network','none','-v',str(snapshot)+':/app:ro',
              '--env',f'AIHUB_TEST_BUDGET={max(60,budget-60)}','ai-hub-test-runtime','python','-m','unittest',*suite]
        started=time.monotonic(); last=['']
        proc=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace')
        import threading
        def pump():
            for line in proc.stdout:
                print(line,end='',flush=True)
                if line.startswith('[tests]'): last[0]=line.strip()
        reader=threading.Thread(target=pump,daemon=True); reader.start()
        try:
            code=proc.wait(timeout=budget)
        except subprocess.TimeoutExpired:
            try: subprocess.run(['docker','rm','--force',name],timeout=60,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            finally:
                proc.kill(); proc.wait()
            reader.join(timeout=5)
            step('tests','failed',f'out of time after {budget} s')
            raise RuntimeError(f'The tests ran out of their {budget} s budget and container {name} was removed. '
                               f'Last progress: {last[0] or "none reported (an older suite)"}')
        reader.join(timeout=5)
        if code:
            step('tests','failed',f'exit {code} after {round(time.monotonic()-started)} s')
            raise RuntimeError(f'Tests failed (exit {code}) after {round(time.monotonic()-started)} s')
        return round(time.monotonic()-started)

    def build(self, snapshot, revision):
        command('node','--check',str(snapshot/'static/app.js'))
        self.clear_gate_containers()
        step('tests','running')
        took=self.run_tests(snapshot,revision,'discover','-s','.','-p','test_hub.py')
        if (snapshot/'deploy/test_home_deploy.py').exists():
            took+=self.run_tests(snapshot,revision,'discover','-s','deploy','-p','test_home_deploy.py')
        step('tests','passed',f'{took} s')
        try: self.portal_check(snapshot, revision)
        except Exception: step('portal','failed'); raise
        tag=f'ai-hub:candidate-r{revision}'
        try:
            command('docker','build','--no-cache','--tag',tag,*image_file(snapshot),str(snapshot))
            image=command('docker','image','inspect','--format','{{.Id}}',tag,capture=True)
        except Exception: step('image','failed'); raise
        step('image','built')
        return image

    def docs_only(self, snapshot, state):
        """The Markdown pages that differ from the live record when nothing else does, else None (a full deploy)."""
        if os.environ.get('AIHUB_DOCS_FAST','1')=='0' or not self.record.exists(): return None
        try: live=json.loads(self.record.read_text())
        except ValueError: return None
        old=live.get('manifest') or {}; new=state['manifest']
        if not old or not live.get('image_id'): return None
        changed=sorted(n for n in set(old)|set(new) if old.get(n)!=new.get(n))
        if not changed or any(not DOCS_FAST.fullmatch(n) or n not in new for n in changed): return None
        for name in changed:   # every changed page's relative links lead to a file in this revision, else the full gate runs
            bad=broken_links(name,(snapshot/name).read_text(errors='replace'),new)
            if bad:
                print(f'Documentation-only save, but {name} links to {bad[0]} which is not in the revision: running the full gate',flush=True)
                return None
        return changed

    def docs_live(self, snapshot, state, changed):
        """Copy the changed pages into the live folder and record the revision with the image already running. No rebuild, no restart."""
        live=json.loads(self.record.read_text())
        for name in changed:
            target=safe_path(self.live,name); target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(snapshot/name,target); target.chmod(0o644)
        record={**state,'backup':live.get('backup'),'rollback_image':live.get('rollback_image'),'image_id':live['image_id'],
                'staging':'not needed (documentation only)','docs_only':changed}
        tmp=self.record.with_suffix('.tmp'); tmp.write_text(json.dumps(record,indent=2)); os.replace(tmp,self.record)
        step('tests','skipped','documentation only'); step('live','done',f'revision {state["revision"]}, documentation only')
        print(f'Deployed revision {state["revision"]}: documentation only ({len(changed)} page(s)); no rebuild; image {live["image_id"]}',flush=True)

    def portal_check(self, snapshot, revision, env=os.environ):
        """Open every portal view of the candidate in headless Chromium (portal_tests/layout_check.py) and refuse a broken layout.
        Runs in a container of the image named by AIHUB_PORTAL_CHECK_IMAGE (deploy/portal-check/Dockerfile, hub 1.282.0): no network, the
        candidate read only, so its code never runs as a program of this computer. Without an image it runs with the Python named by
        AIHUB_PORTAL_CHECK_PYTHON (a venv with requirements.txt + playwright, and a Chromium). With neither the check is skipped with a
        note; AIHUB_PORTAL_CHECK=required turns a skip into a refusal. Screenshots: <root>/ai-hub-layout/r<revision>."""
        check=snapshot/'portal_tests/layout_check.py'
        image=env.get('AIHUB_PORTAL_CHECK_IMAGE','').strip(); python=env.get('AIHUB_PORTAL_CHECK_PYTHON','').strip()
        required=env.get('AIHUB_PORTAL_CHECK','').strip().lower()=='required'
        if not check.exists(): return print('Portal layout check: not in this revision',flush=True)
        if not image and not python:
            require(not required, 'Portal layout check required but AIHUB_PORTAL_CHECK_PYTHON is not set (nor AIHUB_PORTAL_CHECK_IMAGE)')
            return print('Portal layout check skipped: set AIHUB_PORTAL_CHECK_IMAGE to an image built from deploy/portal-check/Dockerfile, '
                         'or AIHUB_PORTAL_CHECK_PYTHON to a Python with playwright and Chromium',flush=True)
        out=self.root/'ai-hub-layout'/f'r{revision}'
        shutil.rmtree(out,ignore_errors=True); out.mkdir(parents=True)
        name=f'aihub-gate-portal-r{revision}-{secrets.token_hex(4)}'
        args=['docker','run','--rm','--name',name,'--label',f'{GATE_LABEL}=1','--network','none','--read-only','--cap-drop','ALL',
              '--security-opt','no-new-privileges:true','--memory','3g','--pids-limit','512','--shm-size','1g',
              '--tmpfs','/tmp:size=1g,mode=1777','--env','HOME=/tmp','--user',f'{os.getuid()}:{os.getgid()}',
              '-v',f'{snapshot}:/app:ro','-v',f'{out}:/out','--workdir','/app',image,
              'python','portal_tests/layout_check.py','--out','/out'] if image else [python,str(check),'--out',str(out)]
        try:
            result=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=900)
        except subprocess.TimeoutExpired:
            if image: subprocess.run(['docker','rm','--force',name],timeout=60,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            raise
        print(result.stdout.strip(),flush=True)
        if result.returncode==2 or image and result.returncode in (125,126,127):   # Docker's own: no such image, no Docker, no Python in it
            require(not required, 'Portal layout check required but it cannot run on this computer')
            return
        require(result.returncode==0, 'Portal layout check failed (screenshots in '+str(out)+')')

    def stage(self, image, temp):
        data=temp/'data'; data.mkdir()
        # First consistent backup is immutable; the container receives a second copy.
        backup=temp/'staging-backup.sqlite3'
        clone_db(self.database,backup)
        clone_db(backup,data/'hub.sqlite3')
        with closing(sqlite3.connect(data/'hub.sqlite3')) as db, db:
            projects=sorted(row[0] for row in db.execute('SELECT id FROM projects'))
            # Production credentials and queued automation are unnecessary in staging.
            for table in ('tokens','homes','tasks'): db.execute('DELETE FROM '+table)
        (data/'expected-projects.json').write_text(json.dumps(projects))
        token=temp/'staging-web-token'; token.write_text(secrets.token_urlsafe(48)); token.chmod(0o600)
        network_created=False; container_created=False
        try:
            command('docker','network','create','--internal',NETWORK)
            network_created=True
            command('docker','create','--name',STAGING,'--network',NETWORK,
                '--user','1000:1000','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true',
                '--memory','2g','--cpus','4','--pids-limit','256','--tmpfs','/tmp:size=512m,mode=1777',
                '--env','AI_DATA=/data','--env','PUBLIC_ORIGIN=https://phpwizard.cc',
                '--mount',f'type=bind,src={data},dst=/data',
                '--mount',f'type=bind,src={token},dst=/run/secrets/web_token,readonly',
                '--health-cmd',"python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/healthz')\"",
                '--health-interval','2s','--health-timeout','5s','--health-retries','30', image)
            container_created=True
            info=json.loads(command('docker','inspect',STAGING,capture=True))[0]
            require(not info['HostConfig']['PortBindings'], 'Staging published ports')
            require({m['Source'] for m in info['Mounts'] if m['Type']=='bind'}=={str(data),str(token)}, 'Unexpected staging mount')
            require(set(info['NetworkSettings']['Networks'])=={NETWORK}, 'Unexpected staging network')
            command('docker','start',STAGING)
            wait_healthy(STAGING)
            command('docker','exec','-i',STAGING,'python','-',input=SMOKE,timeout=90)
        except Exception:
            if container_created:
                try: command('docker','logs','--tail','60',STAGING,timeout=15)
                except Exception: pass
            raise
        finally:
            # Cleanup failures also abort promotion. Never delete a pre-existing resource.
            try:
                if container_created: command('docker','rm','--force',STAGING)
            finally:
                if network_created: command('docker','network','rm',NETWORK)

    def recreate(self, image):
        command('docker','tag',image,'ai-hub-hub')
        command('docker','compose','-f',str(self.live/'compose.yaml'),'up','-d',
                '--no-build','--pull','never','--force-recreate','hub')
        require(command('docker','inspect','--format','{{.Image}}','ai-hub-hub-1',capture=True)==image, 'Running image differs from verified image')
        wait_healthy('ai-hub-hub-1')

    def promote(self, snapshot, state, image):
        stamp=time.strftime('%Y%m%d-%H%M%S')+f'-r{state["revision"]}-'+secrets.token_hex(3)
        backup=self.root/'ai-hub-deploy-backups'/stamp
        backup.mkdir(parents=True,mode=0o700)
        shutil.copytree(self.live,backup/'source',symlinks=True)
        clone_db(self.database,backup/'hub.sqlite3')
        seal_backup(backup/'hub.sqlite3')   # 1.102.0: encrypted with the recovery key when encryption at rest is on (needs the running hub)
        previous=command('docker','inspect','--format','{{.Image}}','ai-hub-hub-1',capture=True)
        rollback='ai-hub:before-'+stamp.lower()
        command('docker','tag',previous,rollback)
        if self.record.exists(): shutil.copy2(self.record,backup/'deployed.json')
        old=json.loads(self.record.read_text()).get('manifest',{}) if self.record.exists() else {}
        try:
            for name in state['manifest']:
                target=safe_path(self.live,name)
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(snapshot/name,target); target.chmod(0o644)
            for name in set(old)-set(state['manifest']): safe_path(self.live,name).unlink(missing_ok=True)
            self.recreate(image)
            record={**state,'backup':str(backup),'rollback_image':rollback,'image_id':image,'staging':'passed'}
            tmp=self.record.with_suffix('.tmp'); tmp.write_text(json.dumps(record,indent=2)); os.replace(tmp,self.record)
        except Exception as failure:
            print('Promotion failed; restoring previous source and image. Live database is untouched.',flush=True)
            try:
                # Preserve the failed tree for diagnosis; source rollback removes newly added files too.
                # shutil.move, not rename: the backups folder may be a link to another drive, and a rename cannot cross drives.
                shutil.move(str(self.live),str(backup/'failed-source'))
                shutil.copytree(backup/'source',self.live,symlinks=True)
                self.recreate(previous)
                if (backup/'deployed.json').exists(): shutil.copy2(backup/'deployed.json',self.record)
            except Exception as rollback_failure:
                raise RuntimeError(f'Promotion failed ({failure}); ROLLBACK FAILED ({rollback_failure}); backup {backup}. Live DB was not restored.') from failure
            raise RuntimeError(f'Promotion failed ({failure}); previous source/image restored and healthy. Backup {backup}. Live DB was not restored.') from failure
        print(f'Deployed revision {state["revision"]}; staging passed; image {image}; healthy; backup {backup}',flush=True)
        self.prune_backups(backup)

    def prune_backups(self, current, keep=KEEP_BACKUPS):
        """After a deploy that went live: keep the newest `keep` backups (their names sort by time) and remove the older ones. Only folders
        this script named are touched, never a link and never `current`. A fault here is printed and never fails a deploy that is live."""
        try:
            names=sorted(e.name for e in current.parent.iterdir() if BACKUP_NAME.fullmatch(e.name) and e.is_dir() and not e.is_symlink())
            old=[n for n in names[:-keep] if n!=current.name]
            for name in old: shutil.rmtree(current.parent/name)
            if old: print(f'Removed {len(old)} deploy backup(s) older than the newest {keep}',flush=True)
        except Exception as fault:
            print(f'Old deploy backups were not pruned: {fault}',flush=True)

    def check_space(self):
        """Refuse before any work, with a plain message, when the disk would fill part way: staging writes two copies of the database
        beside the root, and going live one more, with the source, to the backups folder (which may be a link to another drive)."""
        size=self.database.stat().st_size if self.database.exists() else 0
        backups=self.root/'ai-hub-deploy-backups'
        needs={}
        for path,amount in ((self.root,2*size+self.space_margin),(backups if backups.exists() else self.root,size+self.space_margin)):
            first,total=needs.get(os.stat(path).st_dev,(path,0))
            needs[os.stat(path).st_dev]=(first,total+amount)
        for path,amount in needs.values():
            free=shutil.disk_usage(path).free
            require(free>=amount, f'Not enough free disk space on {path}: the deploy needs about {amount/GB:.1f} GB and {free/GB:.1f} GB '
                    'is free. Free some space there (old deploy backups are in ai-hub-deploy-backups), then deploy again.')

    def deploy(self, stage_only=False):
        self.check_space()
        with tempfile.TemporaryDirectory(prefix='ai-hub-candidate-',dir=self.root) as tmp:
            temp=Path(tmp); snapshot=temp/'snapshot'
            state=self.snapshot(snapshot)
            step('snapshot','done',f'revision {state["revision"]}')
            changed=None if stage_only else self.docs_only(snapshot,state)
            if changed: return self.docs_live(snapshot,state,changed)
            image=self.build(snapshot,state['revision'])
            step('staging','running')
            try: self.stage(image,temp)
            except Exception: step('staging','failed'); raise
            step('staging','passed')
            if stage_only:
                print('Staging passed; production was not changed.',flush=True)
                return
            try: self.promote(snapshot,state,image)
            except Exception: step('live','failed'); raise
            step('live','done',f'revision {state["revision"]}')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage-only',action='store_true',help='Build and smoke-test without promoting')
    args=parser.parse_args()
    os.umask(0o077)
    with (ROOT/'.ai-hub-deploy.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        Deployment().deploy(args.stage_only)

if __name__=='__main__': main()
