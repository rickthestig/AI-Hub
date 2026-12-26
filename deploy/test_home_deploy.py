"""Deployment failure-path tests; no Docker or production access."""
import errno
import hashlib
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('home_deploy',Path(__file__).with_name('home-deploy.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
sealer_real=m.seal_backup
m_step=m.step

class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.d=m.Deployment(self.root)
        self.d.live.mkdir(); self.d.source.mkdir(); (self.d.source/'.aihub').mkdir()
        self.d.database=self.root/'production.sqlite3'
        self.d.space_margin=0
        with closing(sqlite3.connect(self.d.database)) as c, c: c.execute('CREATE TABLE projects(id TEXT)'); c.execute("INSERT INTO projects VALUES('original')")
        self.files={'server.py':'old source','store.py':'store','Dockerfile':'FROM scratch','compose.yaml':'services: {}','test_hub.py':'tests'}
        for name,text in self.files.items(): (self.d.live/name).write_text(text); (self.d.source/name).write_text(text)
        (self.d.live/'web-token').write_text('private token')
        self.old={'project':m.PROJECT,'revision':1,'manifest':{name:hashlib.sha256(text.encode()).hexdigest() for name,text in self.files.items()}}
        self.d.record.write_text(json.dumps(self.old))
        (self.d.source/'.aihub/state.json').write_text(json.dumps(self.old))
        sealer=patch.object(m,'seal_backup',side_effect=lambda plain,**k: plain); sealer.start(); self.addCleanup(sealer.stop)   # never a real docker exec
        quiet=patch.object(m,'step',lambda *a,**k: None); quiet.start(); self.addCleanup(quiet.stop)   # 1.160.0: no step lines in the gate's own log

    def test_a_deploy_backup_is_encrypted_by_the_hub_and_checked_or_kept_plain(self):
        real=sealer_real
        plain=self.root/'b'/'hub.sqlite3'; plain.parent.mkdir(); plain.write_bytes(b'SQLite format 3\x00'+b'x'*1000)
        want=hashlib.sha256(plain.read_bytes()).hexdigest()
        class Done:
            def __init__(self,rc,err): self.returncode=rc; self.stderr=err.encode()
        calls=[]
        def fake(args,stdin=None,stdout=None,stderr=None,timeout=None):
            calls.append(args[-1]); data=stdin.read()
            if args[-1]=='seal-stream': stdout.write(b'AIHB'+data[::-1]); return Done(0,want+'\n')
            return Done(0 if data.startswith(b'AIHB') else 1,want if data.startswith(b'AIHB') else 'damaged')
        with patch.object(m.subprocess,'run',side_effect=fake):
            kept=real(plain)
        self.assertEqual((kept.name,calls),('hub.sqlite3.aihb',['seal-stream','check-stream'])); self.assertFalse(plain.exists())
        for rc,err,why in ((3,'off','encryption at rest is off'),(1,'No module named hubstore.atrest','could not encrypt')):
            plain.write_bytes(b'SQLite format 3\x00plain'); kept.unlink(missing_ok=True)
            with patch.object(m.subprocess,'run',return_value=Done(rc,err)), patch('builtins.print') as said:
                self.assertEqual(real(plain),plain)
            self.assertTrue(plain.exists()); self.assertFalse(plain.with_name('hub.sqlite3.aihb').exists())
            self.assertIn(why,said.call_args[0][0])
        with patch.object(m.subprocess,'run',side_effect=FileNotFoundError('docker')), patch('builtins.print'):
            self.assertEqual(real(plain),plain)

    def candidate(self):
        snap=self.root/'snapshot'; state=self.d.snapshot(snap)
        (snap/'server.py').write_text('new source'); (snap/'new.py').write_text('new file')
        state['revision']=2; state['manifest']['new.py']=hashlib.sha256(b'new file').hexdigest()
        state['manifest']['server.py']=hashlib.sha256(b'new source').hexdigest()
        return snap,state

    def test_snapshot_ignores_untracked_and_is_immutable(self):
        (self.d.source/'web-token').write_text('must not enter build')
        snap=self.root/'snapshot'; self.d.snapshot(snap)
        (self.d.source/'server.py').write_text('later edit')
        self.assertEqual((snap/'server.py').read_text(),'old source')
        self.assertFalse((snap/'web-token').exists())
        self.assertEqual(snap.stat().st_mode & 0o777,0o755)

    def test_nested_snapshot_permissions_with_private_umask(self):
        (self.d.source/'static').mkdir()
        (self.d.source/'static/index.html').write_text('page')
        state=dict(self.old,manifest={**self.old['manifest'],'static/index.html':hashlib.sha256(b'page').hexdigest()})
        (self.d.source/'.aihub/state.json').write_text(json.dumps(state))
        mask=os.umask(0o077)
        try: self.d.snapshot(self.root/'private-snapshot')
        finally: os.umask(mask)
        self.assertEqual((self.root/'private-snapshot/static').stat().st_mode & 0o777,0o755)
        self.assertEqual((self.root/'private-snapshot/static/index.html').stat().st_mode & 0o777,0o644)

    def test_bad_hash_and_symlink_rejected(self):
        (self.d.source/'server.py').write_text('tampered')
        with self.assertRaisesRegex(RuntimeError,'hash mismatch'): self.d.snapshot(self.root/'bad')
        (self.d.source/'server.py').unlink(); (self.d.source/'server.py').symlink_to(self.d.live/'server.py')
        with self.assertRaisesRegex(RuntimeError,'Symlink'): self.d.snapshot(self.root/'bad2')

    def test_staging_failure_never_promotes(self):
        with patch.object(self.d,'build',return_value='sha256:candidate'), patch.object(self.d,'stage',side_effect=RuntimeError('smoke failed')), patch.object(self.d,'promote') as promote:
            with self.assertRaisesRegex(RuntimeError,'smoke failed'): self.d.deploy()
            promote.assert_not_called()
        self.assertEqual((self.d.live/'server.py').read_text(),'old source')
        self.assertEqual(json.loads(self.d.record.read_text())['revision'],1)

    def test_stage_only_never_promotes(self):
        with patch.object(self.d,'build',return_value='candidate'), patch.object(self.d,'stage'), patch.object(self.d,'promote') as promote:
            self.d.deploy(stage_only=True); promote.assert_not_called()

    def test_failed_production_restores_source_image_not_database(self):
        snap,state=self.candidate(); images=[]
        def recreate(image):
            images.append(image)
            if len(images)==1:
                with closing(sqlite3.connect(self.d.database)) as c, c: c.execute("INSERT INTO projects VALUES('new-write')")
                raise RuntimeError('candidate unhealthy')
        with patch.object(m,'command',return_value='sha256:previous'),patch.object(self.d,'recreate',side_effect=recreate):
            with self.assertRaisesRegex(RuntimeError,'previous source/image restored and healthy'): self.d.promote(snap,state,'sha256:candidate')
        self.assertEqual(images,['sha256:candidate','sha256:previous'])
        self.assertEqual((self.d.live/'server.py').read_text(),'old source')
        self.assertFalse((self.d.live/'new.py').exists())
        self.assertEqual((self.d.live/'web-token').read_text(),'private token')
        with closing(sqlite3.connect(self.d.database)) as c, c: self.assertEqual(c.execute('SELECT COUNT(*) FROM projects').fetchone()[0],2)
        self.assertEqual(json.loads(self.d.record.read_text())['revision'],1)

    def test_success_records_exact_candidate(self):
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='sha256:previous'), patch.object(self.d,'recreate') as recreate:
            self.d.promote(snap,state,'sha256:candidate')
            recreate.assert_called_once_with('sha256:candidate')
        saved=json.loads(self.d.record.read_text())
        self.assertEqual(saved['image_id'],'sha256:candidate'); self.assertEqual(saved['revision'],2)

    def test_rollback_failure_is_explicit(self):
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='previous'), patch.object(self.d,'recreate',side_effect=RuntimeError('unhealthy')):
            with self.assertRaisesRegex(RuntimeError,'ROLLBACK FAILED'): self.d.promote(snap,state,'candidate')

    def test_rollback_works_when_backups_are_on_another_drive(self):
        # The backups folder may be a link to another drive, where a rename fails with EXDEV: the rollback must copy instead.
        snap,state=self.candidate()
        def rename(*args,**kwargs): raise OSError(errno.EXDEV,'Invalid cross-device link')
        with patch.object(m,'command',return_value='sha256:previous'),patch.object(self.d,'recreate',side_effect=[RuntimeError('candidate unhealthy'),None]), \
             patch.object(os,'rename',side_effect=rename),patch.object(Path,'rename',side_effect=rename):
            with self.assertRaisesRegex(RuntimeError,'previous source/image restored and healthy'): self.d.promote(snap,state,'sha256:candidate')
        self.assertEqual((self.d.live/'server.py').read_text(),'old source')
        self.assertFalse((self.d.live/'new.py').exists())
        failed=next((self.root/'ai-hub-deploy-backups').iterdir())/'failed-source'
        self.assertEqual((failed/'server.py').read_text(),'new source')

    def test_backups_follow_a_link_to_another_folder(self):
        elsewhere=self.root/'big-drive'; elsewhere.mkdir(); (self.root/'ai-hub-deploy-backups').symlink_to(elsewhere)
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='sha256:previous'), patch.object(self.d,'recreate'): self.d.promote(snap,state,'sha256:candidate')
        self.assertEqual(len(list(elsewhere.iterdir())),1)
        self.assertTrue((self.root/'ai-hub-deploy-backups').is_symlink())

    def test_success_keeps_only_the_newest_backups(self):
        folder=self.root/'ai-hub-deploy-backups'; folder.mkdir()
        old=[f'202601{day:02d}-000000-r{day}-abcdef' for day in range(1,m.KEEP_BACKUPS+6)]
        for name in old: (folder/name).mkdir()
        (folder/'notes-by-hand').mkdir(); (folder/'20260101-000000-r1').mkdir(); (folder/'readme.txt').write_text('keep')
        (self.root/'target').mkdir(); (folder/'20260101-000001-r1-abcdef').symlink_to(self.root/'target')
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='sha256:previous'), patch.object(self.d,'recreate'): self.d.promote(snap,state,'sha256:candidate')
        current=Path(json.loads(self.d.record.read_text())['backup'])
        kept=sorted(e.name for e in folder.iterdir() if m.BACKUP_NAME.fullmatch(e.name) and not e.is_symlink())
        self.assertEqual(kept,old[-(m.KEEP_BACKUPS-1):]+[current.name])
        self.assertTrue((current/'hub.sqlite3').exists())
        for name in ('notes-by-hand','20260101-000000-r1','readme.txt','20260101-000001-r1-abcdef'): self.assertTrue((folder/name).exists(),name)
        self.assertTrue((self.root/'target').is_dir())

    def test_failed_deploy_prunes_nothing(self):
        folder=self.root/'ai-hub-deploy-backups'; folder.mkdir()
        for day in range(1,m.KEEP_BACKUPS+6): (folder/f'202601{day:02d}-000000-r{day}-abcdef').mkdir()
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='sha256:previous'),patch.object(self.d,'recreate',side_effect=[RuntimeError('candidate unhealthy'),None]):
            with self.assertRaises(RuntimeError): self.d.promote(snap,state,'sha256:candidate')
        self.assertEqual(len(list(folder.iterdir())),m.KEEP_BACKUPS+6)

    def test_a_pruning_fault_does_not_fail_a_live_deploy(self):
        snap,state=self.candidate()
        with patch.object(m,'command',return_value='sha256:previous'), patch.object(self.d,'recreate'), patch.object(m.shutil,'rmtree',side_effect=OSError('busy')):
            folder=self.root/'ai-hub-deploy-backups'; folder.mkdir()
            for day in range(1,m.KEEP_BACKUPS+3): (folder/f'202601{day:02d}-000000-r{day}-abcdef').mkdir()
            self.d.promote(snap,state,'sha256:candidate')
        self.assertEqual(json.loads(self.d.record.read_text())['revision'],2)

    def test_not_enough_space_refuses_before_any_work(self):
        free=lambda path: type('usage',(),{'free':10})()
        with patch.object(m.shutil,'disk_usage',side_effect=free), patch.object(self.d,'snapshot') as snapshot:
            with self.assertRaisesRegex(RuntimeError,'Not enough free disk space'): self.d.deploy()
            snapshot.assert_not_called()

    def test_space_is_counted_per_drive(self):
        # The root needs two database copies and the backups folder one; on the same drive they add up.
        size=self.d.database.stat().st_size
        (self.root/'ai-hub-deploy-backups').mkdir()
        with patch.object(m.shutil,'disk_usage',return_value=type('usage',(),{'free':3*size})()): self.d.check_space()
        with patch.object(m.shutil,'disk_usage',return_value=type('usage',(),{'free':3*size-1})()):
            with self.assertRaisesRegex(RuntimeError,'Not enough free disk space'): self.d.check_space()

    def test_staging_smoke_failure_cleans_isolated_resources(self):
        with closing(sqlite3.connect(self.d.database)) as db, db:
            for table in ('tokens','homes','tasks'): db.execute('CREATE TABLE '+table+'(id TEXT)')
        calls=[]
        temp=self.root/'stage'; temp.mkdir()
        def command(*args,**kwargs):
            calls.append(args)
            if args[:2]==('docker','inspect'):
                return json.dumps([{'HostConfig':{'PortBindings':{}},'Mounts':[
                    {'Type':'bind','Source':str(temp/'data')},
                    {'Type':'bind','Source':str(temp/'staging-web-token')}],
                    'NetworkSettings':{'Networks':{m.NETWORK:{}}}}])
            if args[:2]==('docker','exec'): raise RuntimeError('smoke failed')
        with patch.object(m,'command',side_effect=command),patch.object(m,'wait_healthy'):
            with self.assertRaisesRegex(RuntimeError,'smoke failed'): self.d.stage('candidate',temp)
        self.assertIn(('docker','rm','--force',m.STAGING),calls)
        self.assertIn(('docker','network','rm',m.NETWORK),calls)
        create=next(c for c in calls if c[:2]==('docker','create'))
        self.assertNotIn('-p',create)
        self.assertFalse(any('/mnt/files' in arg for arg in create))
        self.assertNotIn(str(self.d.live/'web-token'),create)

    def test_existing_network_is_not_removed(self):
        with closing(sqlite3.connect(self.d.database)) as db, db:
            for table in ('tokens','homes','tasks'): db.execute('CREATE TABLE '+table+'(id TEXT)')
        temp=self.root/'stage'; temp.mkdir(); calls=[]
        def command(*args,**kwargs):
            calls.append(args); raise RuntimeError('network exists')
        with patch.object(m,'command',side_effect=command):
            with self.assertRaisesRegex(RuntimeError,'network exists'): self.d.stage('candidate',temp)
        self.assertEqual(calls,[('docker','network','create','--internal',m.NETWORK)])

    def test_the_image_can_come_from_another_file_of_the_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve(); (root/'deploy').mkdir(); (root/'deploy'/'Other').write_text('FROM x')
            self.assertEqual(m.image_file(root,{}),[])
            self.assertEqual(m.image_file(root,{'AI_HUB_IMAGE_FILE':'deploy/Other','AI_HUB_IMAGE_TARGET':'hub'}),['--file',str(root/'deploy'/'Other'),'--target','hub'])
            for bad in ({'AI_HUB_IMAGE_TARGET':'hub'},{'AI_HUB_IMAGE_FILE':'deploy/None'},{'AI_HUB_IMAGE_FILE':'../Other'}):
                with self.assertRaises((RuntimeError,ValueError)): m.image_file(root,bad)

    def test_recreate_never_rebuilds_or_pulls(self):
        calls=[]
        def command(*args,**kwargs): calls.append(args); return 'sha256:candidate'
        with patch.object(m,'command',side_effect=command),patch.object(m,'wait_healthy'):
            self.d.recreate('sha256:candidate')
        compose=next(c for c in calls if c[:2]==('docker','compose'))
        self.assertIn('--no-build',compose); self.assertIn('--pull',compose); self.assertIn('never',compose)

class PortalCheckTests(unittest.TestCase):
    """The deploy step that opens the candidate portal in a browser. The browser run itself is faked with a tiny script."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.d=m.Deployment(self.root)
        self.snap=self.root/'snap'; (self.snap/'portal_tests').mkdir(parents=True)

    def script(self,code,text='checked'):
        (self.snap/'portal_tests/layout_check.py').write_text(f'import sys; print({text!r}, sys.argv[1:]); sys.exit({code})\n')

    def run_check(self,**env): return self.d.portal_check(self.snap,7,env=env)

    def test_skips_without_a_configured_python_unless_required(self):
        self.script(0)
        self.run_check()  # no AIHUB_PORTAL_CHECK_PYTHON: skipped, deploy continues
        with self.assertRaisesRegex(RuntimeError,'required but AIHUB_PORTAL_CHECK_PYTHON'): self.run_check(AIHUB_PORTAL_CHECK='required')

    def test_older_revision_without_the_check_is_not_refused(self):
        self.run_check(AIHUB_PORTAL_CHECK_PYTHON=sys.executable,AIHUB_PORTAL_CHECK='required')

    def test_pass_writes_screenshots_under_the_revision_and_fail_refuses(self):
        self.script(0); self.run_check(AIHUB_PORTAL_CHECK_PYTHON=sys.executable)
        self.assertTrue((self.root/'ai-hub-layout/r7').is_dir())
        self.script(1,'FAILED')
        with self.assertRaisesRegex(RuntimeError,'Portal layout check failed'): self.run_check(AIHUB_PORTAL_CHECK_PYTHON=sys.executable)

    def test_cannot_run_here_is_a_skip_unless_required(self):
        self.script(2,'no Chromium')
        self.run_check(AIHUB_PORTAL_CHECK_PYTHON=sys.executable)
        with self.assertRaisesRegex(RuntimeError,'cannot run on this computer'): self.run_check(AIHUB_PORTAL_CHECK_PYTHON=sys.executable,AIHUB_PORTAL_CHECK='required')

    def in_image(self,code,**env):
        """The check with an image named: the docker command is recorded, not run."""
        self.script(0); calls=[]
        def run(args,**kw): calls.append(args); return m.subprocess.CompletedProcess(args,code,stdout='checked in a container')
        with patch.object(m.subprocess,'run',run): self.run_check(AIHUB_PORTAL_CHECK_IMAGE='ai-hub-portal-check',**env)
        return calls

    def test_an_image_wins_over_the_computers_own_python(self):
        calls=self.in_image(0,AIHUB_PORTAL_CHECK_PYTHON=sys.executable)
        self.assertEqual(len(calls),1); args=calls[0]; line=' '.join(args)
        self.assertEqual(args[:2],['docker','run']); self.assertNotIn(sys.executable,args)
        for part in ('--network none','--read-only','--cap-drop ALL',f'{self.snap}:/app:ro',f'{self.root}/ai-hub-layout/r7:/out',f'{m.GATE_LABEL}=1',
                     'ai-hub-portal-check python portal_tests/layout_check.py --out /out'): self.assertIn(part,line)

    def test_a_missing_image_is_a_skip_unless_required_and_problems_refuse(self):
        self.in_image(125)
        with self.assertRaisesRegex(RuntimeError,'cannot run on this computer'): self.in_image(125,AIHUB_PORTAL_CHECK='required')
        with self.assertRaisesRegex(RuntimeError,'Portal layout check failed'): self.in_image(1)

    def test_a_container_out_of_time_is_removed_by_its_name(self):
        self.script(0); calls=[]
        def run(args,**kw):
            calls.append(args)
            if args[1]=='run': raise m.subprocess.TimeoutExpired(args,900)
        with patch.object(m.subprocess,'run',run), self.assertRaises(m.subprocess.TimeoutExpired): self.run_check(AIHUB_PORTAL_CHECK_IMAGE='x')
        self.assertEqual(calls[1][:3],['docker','rm','--force']); self.assertEqual(calls[1][3],calls[0][calls[0].index('--name')+1])

if __name__=='__main__': unittest.main()

class GateTests(unittest.TestCase):
    """Hub 1.159.0 (docs/test-gate.md): named test containers with a budget of their own, step lines, and documentation-only saves."""
    def setUp(self):
        DeploymentTests.setUp(self)
        loud=patch.object(m,'step',m_step); loud.start(); self.addCleanup(loud.stop)   # these tests read the step lines (through print)
    def live_with_image(self):
        rec=dict(self.old,image_id='sha256:running',backup='b',rollback_image='r'); self.d.record.write_text(json.dumps(rec)); return rec

    def docs_candidate(self, pages):
        snap=self.root/'snapshot'; state=self.d.snapshot(snap)
        for name,text in pages.items():
            (snap/name).parent.mkdir(parents=True,exist_ok=True); (snap/name).write_text(text)
            state['manifest'][name]=hashlib.sha256(text.encode()).hexdigest()
        state['revision']=2
        return snap,state

    def test_documentation_only_goes_live_without_a_rebuild(self):
        self.live_with_image()
        snap,state=self.docs_candidate({'docs/a.md':'See [b](b.md#top), [site](https://x.test) and [start](../AI_CONTEXT.md).','docs/b.md':'b','AI_CONTEXT.md':'start'})
        changed=self.d.docs_only(snap,state)
        self.assertEqual(changed,['AI_CONTEXT.md','docs/a.md','docs/b.md'])
        with patch('builtins.print') as said: self.d.docs_live(snap,state,changed)
        rec=json.loads(self.d.record.read_text())
        self.assertEqual((rec['revision'],rec['image_id'],rec['docs_only']),(2,'sha256:running',changed))
        self.assertEqual((self.d.live/'docs/a.md').read_text()[:7],'See [b]')
        lines=[c[0][0] for c in said.call_args_list]
        self.assertIn('AIHUB-STEP live done revision 2, documentation only',lines)

    def test_any_other_file_or_a_broken_link_runs_the_full_gate(self):
        self.live_with_image()
        for pages in ({'docs/a.md':'x','server.py':'changed'},{'docs/plugin-example/README.md':'x'},{'docs/a.txt':'x'},{'notes.md':'x'},
                      {'docs/a.md':'[gone](missing.md)'},{'docs/a.md':'[out](../../etc/passwd)'}):
            snap,state=self.docs_candidate(pages)
            with patch('builtins.print'): self.assertIsNone(self.d.docs_only(snap,state),pages)
            shutil.rmtree(snap)
        snap,state=self.docs_candidate({'docs/a.md':'x'})
        with patch.dict(os.environ,{'AIHUB_DOCS_FAST':'0'}): self.assertIsNone(self.d.docs_only(snap,state))
        self.d.record.write_text(json.dumps(self.old))   # a live record from before image ids: full gate
        self.assertIsNone(self.d.docs_only(snap,state))

    def test_deploy_takes_the_documentation_path_and_never_builds(self):
        self.live_with_image()
        (self.d.source/'docs').mkdir(); (self.d.source/'docs/a.md').write_text('new page')
        state=dict(self.old,revision=2,manifest={**self.old['manifest'],'docs/a.md':hashlib.sha256(b'new page').hexdigest()})
        (self.d.source/'.aihub/state.json').write_text(json.dumps(state))
        with patch.object(self.d,'build') as build, patch.object(self.d,'promote') as promote, patch('builtins.print'):
            self.d.deploy()
        build.assert_not_called(); promote.assert_not_called()
        self.assertEqual(json.loads(self.d.record.read_text())['revision'],2)

    def test_a_test_run_out_of_time_is_removed_by_its_name_and_says_where_it_was(self):
        removed=[]
        class Proc:
            def __init__(self,args,**k):
                self.args=args; self.stdout=iter(['[tests] 10/2109 done after 30 s; worker 0: hub_tests.x.T.test_slow\n','noise\n'])
            def wait(self,timeout=None):
                if timeout is not None: raise m.subprocess.TimeoutExpired(self.args,timeout)
                return -9
            def kill(self): pass
        def run(args,**k):
            removed.append(args); return None
        with patch.object(m.subprocess,'Popen',Proc) as _, patch.object(m.subprocess,'run',side_effect=run), patch('builtins.print') as said, \
             patch.dict(os.environ,{'AIHUB_GATE_TEST_SECONDS':'300'}):
            with self.assertRaisesRegex(RuntimeError,r'300 s budget and container aihub-gate-r7-[0-9a-f]{8} was removed.*test_slow'):
                self.d.run_tests(self.root,7,'discover','-s','.','-p','test_hub.py')
        self.assertEqual(removed[0][:3],['docker','rm','--force']); self.assertTrue(removed[0][3].startswith('aihub-gate-r7-'))
        self.assertIn('AIHUB-STEP tests failed out of time after 300 s',[c[0][0] for c in said.call_args_list])

    def test_the_container_carries_the_label_and_the_suite_budget(self):
        seen=[]
        class Proc:
            def __init__(self,args,**k): seen.append(args); self.stdout=iter(['OK\n'])
            def wait(self,timeout=None): return 0
            def kill(self): pass
        with patch.object(m.subprocess,'Popen',Proc), patch('builtins.print'), patch.dict(os.environ,{'AIHUB_GATE_TEST_SECONDS':'900'}):
            self.d.run_tests(self.root,7,'discover')
        args=seen[0]
        self.assertIn('io.aihub.gate=1',args); self.assertIn('AIHUB_TEST_BUDGET=840',args); self.assertEqual(args[args.index('--name')+1][:14],'aihub-gate-r7-')

    def test_leftover_gate_containers_are_cleared_and_only_those(self):
        calls=[]
        def command(*args,**k):
            calls.append(args); return 'c1 c2' if args[:2]==('docker','ps') else None
        with patch.object(m,'command',side_effect=command), patch('builtins.print'): self.d.clear_gate_containers()
        self.assertEqual(calls[0],('docker','ps','-aq','--filter','label=io.aihub.gate=1'))
        self.assertEqual(calls[1:],[('docker','rm','--force','c1'),('docker','rm','--force','c2')])


class EncryptDeployBackupsTests(unittest.TestCase):
    """deploy/encrypt_deploy_backups.py (hub 1.102.0): seals the plain deploy backups once, through home-deploy.py's seal_backup."""
    def test_only_named_plain_backups_are_sealed_and_a_dry_run_changes_nothing(self):
        spec=importlib.util.spec_from_file_location('encrypt_deploy_backups',Path(__file__).with_name('encrypt_deploy_backups.py'))
        e=importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
        root=Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree,root)
        for name in ('20261201-010101-r400-abcdef','20261202-010101-r401-abcdee'): (root/name).mkdir(); (root/name/'hub.sqlite3').write_bytes(b'SQLite format 3\x00')
        (root/'20261203-010101-r402-abcded').mkdir(); (root/'20261203-010101-r402-abcded'/'hub.sqlite3.aihb').write_bytes(b'AIHB')
        (root/'notes').mkdir(); (root/'notes'/'hub.sqlite3').write_bytes(b'x')
        self.assertEqual([p.parent.name for p in e.plain_backups(root)],['20261201-010101-r400-abcdef','20261202-010101-r401-abcdee'])
        with patch('builtins.print'): self.assertEqual(e.main(['--backups',str(root),'--dry-run']),0)
        self.assertEqual(len(e.plain_backups(root)),2)
        def fake(plain,container):
            self.assertEqual(container,'hub-x')
            if plain.parent.name.endswith('abcdee'): return plain
            out=plain.with_name('hub.sqlite3.aihb'); out.write_bytes(b'AIHB'); plain.unlink(); return out
        with patch.object(e,'load_deploy',return_value=type('M',(),{'seal_backup':staticmethod(fake)})), patch('builtins.print'):
            self.assertEqual(e.main(['--backups',str(root),'--container','hub-x']),1)   # one kept plain
        self.assertEqual([p.parent.name for p in e.plain_backups(root)],['20261202-010101-r401-abcdee'])
        self.assertIn('/home/'+'eg/','/home/'+'eg/'); self.assertNotIn('/home/'+'eg/',Path(e.__file__).read_text())
