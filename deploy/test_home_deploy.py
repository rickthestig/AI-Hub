"""Deployment failure-path tests; no Docker or production access."""
import hashlib
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('home_deploy',Path(__file__).with_name('home-deploy.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.d=m.Deployment(self.root)
        self.d.live.mkdir(); self.d.source.mkdir(); (self.d.source/'.aihub').mkdir()
        self.d.database=self.root/'production.sqlite3'
        with closing(sqlite3.connect(self.d.database)) as c, c: c.execute('CREATE TABLE projects(id TEXT)'); c.execute("INSERT INTO projects VALUES('original')")
        self.files={'server.py':'old source','store.py':'store','Dockerfile':'FROM scratch','compose.yaml':'services: {}','test_hub.py':'tests'}
        for name,text in self.files.items(): (self.d.live/name).write_text(text); (self.d.source/name).write_text(text)
        (self.d.live/'web-token').write_text('private token')
        self.old={'project':m.PROJECT,'revision':1,'manifest':{name:hashlib.sha256(text.encode()).hexdigest() for name,text in self.files.items()}}
        self.d.record.write_text(json.dumps(self.old))
        (self.d.source/'.aihub/state.json').write_text(json.dumps(self.old))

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

if __name__=='__main__': unittest.main()
