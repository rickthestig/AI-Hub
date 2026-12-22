"""Disposable Docker workspace checks. Live engine testing is opt-in."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import development as dev


class DevelopmentTests(unittest.TestCase):
    def test_docker_host_setup_and_disable(self):
        config=self.root/'agent.json'
        aihub.save(config,{'projects':{'keep':{}},'tasks':{'mode':'ask','board':'ask','from':['web']}})
        with patch.object(aihub,'AGENT_CONFIG',config), patch.object(dev,'check',return_value=('docker','linux 27')), patch.object(dev,'docker') as docker:
            with patch.object(sys,'argv',['aihub.py','docker-host','--setup']):
                aihub.main()
            self.assertEqual([call.args[2] for call in docker.call_args_list],list(dev.IMAGES.values()))
            self.assertTrue(aihub.load(config)['tasks']['report_capabilities'])
            with patch.object(sys,'argv',['aihub.py','docker-host','--disable']):
                aihub.main()
            saved=aihub.load(config)
            self.assertEqual(saved['projects'],{'keep':{}})
            self.assertEqual(saved['tasks'],{'mode':'ask','board':'ask','from':['web'],'report_capabilities':False})

    def test_docker_calls_open_no_console_window_on_windows(self):
        done=type('R',(),{'returncode':0,'stdout':'ok\n','stderr':''})()
        with patch.object(dev,'NO_WINDOW',{'creationflags':0x08000000}), patch.object(dev.subprocess,'run',return_value=done) as run:
            self.assertEqual(dev.docker('docker','version'),'ok')
        self.assertEqual(run.call_args.kwargs['creationflags'],0x08000000)
        self.assertEqual(dev.NO_WINDOW=={'creationflags':0x08000000},os.name=='nt')

    def test_host_pull_failure_does_not_opt_in(self):
        config=self.root/'agent.json'
        with patch.object(aihub,'AGENT_CONFIG',config), patch.object(dev,'check',return_value=('docker','linux 27')), patch.object(dev,'docker',side_effect=RuntimeError('pull failed')), patch.object(sys,'argv',['aihub.py','docker-host','--setup']):
            with self.assertRaisesRegex(RuntimeError,'pull failed'): aihub.main()
        self.assertFalse(config.exists())

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(active=True, profile='python', network=False, minutes=1,
                        source_mb=1, cpus=1, memory_mb=512)
        self.task = dict(project='example', from_device='web', environment=self.env)
        digest = hashlib.sha256(b'x').hexdigest()
        self.data = dict(revision=7, manifest={'src/a':digest})
        self.sizes = {'src/a':1}
        def api(op, project_id, **kw):
            if op == 'get_project':
                return self.data
            self.assertEqual((op,kw), ('file_sizes',{'revision':7}))
            return dict(sizes=self.sizes)
        self.mock(aihub, 'api', side_effect=api)
        self.mock(aihub, 'fetch_file', side_effect=lambda *a:a[4].write_bytes(b'x'))
        self.mock(aihub, 'log')
        self.mock(dev.os, 'getuid', create=True, return_value=1000)
        self.mock(dev, '_CACHE', new=None)

    def test_cache_isolated_verified_and_repaired(self):
        # The cache folder belongs to whoever runs the tests (uid 1001 on GitHub's runners), not the 1000 the other cases pretend to be.
        self.mock(dev.os, 'getuid', create=True, return_value=self.root.stat().st_uid if os.name == 'posix' else 1000)
        with patch.dict(os.environ, AIHUB_SOURCE_CACHE=str(self.root/'cache')):
            for i, project in enumerate(('p','p','q','p')):
                if i == 3:
                    with dev.source_cache('p') as (db, key), db:
                        db.execute('UPDATE blobs SET body=? WHERE project=?',(b'y',key))
                folder = self.root/str(i)
                dev.checkout(aihub,project,folder,1)
                self.assertEqual((folder/'src/a').read_bytes(),b'x')
                (folder/'src/a').write_bytes(b'worker edit')
            self.assertEqual(aihub.fetch_file.call_count,3)

    def test_an_older_revision_is_checked_against_its_own_sizes(self):
        # aihub-1.66.1: get_project's `revision` is the latest; an older one comes back as selected_revision. A review's checkout of the
        # revision a patch was made on took the latest revision's sizes and failed "Project snapshot verification failed" on every file
        # another task had changed since (Jobsite, Dec 15).
        old = hashlib.sha256(b'x').hexdigest()
        calls = []
        def api(op, project_id, **kw):
            calls.append((op, kw))
            if op == 'get_project':
                return dict(revision=9, selected_revision=5, manifest={'src/a': old})
            return dict(sizes={'src/a': 1 if kw.get('revision') == 5 else 7})
        aihub.api.side_effect = api
        revision, files = dev.checkout(aihub, 'example', self.root/'review', 1, 5)
        self.assertEqual((revision, files), (5, {'src/a': old}))
        self.assertEqual(calls, [('get_project', dict(history=False, revision=5)), ('file_sizes', dict(revision=5))])
        self.assertEqual(aihub.fetch_file.call_args.args[3], 5)
        # an older hub that sends no selected_revision still works for the latest revision
        self.data = dict(revision=7, manifest={'src/a': old})
        aihub.api.side_effect = lambda op, project_id, **kw: self.data if op == 'get_project' else dict(sizes={'src/a': 1})
        self.assertEqual(dev.checkout(aihub, 'example', self.root/'latest', 1)[0], 7)

    def test_remote_engine_is_rejected_before_contact(self):
        self.mock(dev, 'docker_cli', return_value='docker')
        docker = self.mock(dev, 'docker')
        with patch.dict(os.environ, {'DOCKER_HOST': 'ssh://example.invalid','DOCKER_CONTEXT': ''}):
            self.assertEqual(dev.capabilities()['reason'], 'unsupported')
        docker.assert_not_called()

    def mock(self, obj, key, **kw):
        p = patch.object(obj,key,**kw)
        self.addCleanup(p.stop)
        return p.start()

    def workspace(self):
        return dev.workspace(aihub,self.task,self.root,10)

    def test_lifecycle(self):
        self.mock(dev, 'check', return_value=('docker','linux'))
        self.mock(dev.os,'getuid',create=True,return_value=1000)
        docker = self.mock(dev,'docker',return_value='a'*64)
        with self.assertRaisesRegex(RuntimeError,'agent failed'):
            with self.workspace() as runtime:
                self.assertEqual(runtime['revision'],7)
                self.assertIn('docker exec',dev.instructions(runtime))
                args = docker.call_args_list[0].args
                self.assertEqual(args[args.index('--network')+1],'none')
                self.assertIn('--read-only',args)
                self.assertEqual(args[-1],'90')
                raise RuntimeError('agent failed')
        docker.assert_called_with('docker','rm','--force','a'*64)
        self.assertFalse(list(self.root.iterdir()))
        with self.workspace() as runtime:
            edited = self.root/runtime['folder']/'src/a'
            edited.write_bytes(b'y')
        self.assertEqual(edited.read_bytes(),b'y')

    def test_capabilities_unknown_error(self):
        self.mock(dev,'check',side_effect=RuntimeError('Docker version failed: boom'))
        caps = dev.capabilities()
        self.assertEqual(caps['reason'],'unavailable')
        self.assertFalse(caps['ready'])
        self.assertEqual(caps['profiles'],[])
        self.assertIsInstance(caps['cpus'],int)
        self.assertIsInstance(caps['memory_mb'],int)
        self.assertTrue(0 <= caps['cpus'] <= 4096)
        self.assertTrue(0 <= caps['memory_mb'] <= 16777216)
        self.assertTrue(caps['load'] is None or 0 <= caps['load'] <= 100)

    def test_capabilities_root(self):
        self.mock(dev.os,'getuid',create=True,return_value=0)
        self.assertEqual(dev.capabilities()['reason'],'root')

    def test_reasons(self):
        self.assertEqual(dev._reason('Docker CLI missing. Install Docker Engine or Docker Desktop on this worker.'),'missing')
        self.assertEqual(dev._reason('Docker engine access denied for this worker account.'),'denied')
        self.assertEqual(dev._reason('Development environments require a Linux Docker engine.'),'unsupported')
        self.assertEqual(dev._reason('Use a local Docker engine for task workspace mounts.'),'unsupported')
        self.assertEqual(dev._reason('something else'),'unavailable')

    def _capable(self):
        self.mock(dev,'check',return_value=('docker','linux 27.0'))
        self.mock(dev,'_cpus',return_value=8)
        self.mock(dev,'_memory_mb',return_value=16384)
        self.mock(dev,'_load',return_value=12.5)
        return dev.capabilities()

    def test_capabilities_ready(self):
        caps = self._capable()
        self.assertEqual(caps,{'ready':True,'profiles':list(dev.IMAGES),'cpus':8,
                               'memory_mb':16384,'load':12.5,'reason':'ready'})

    def test_capabilities_clamped(self):
        self.mock(dev,'check',return_value=('docker','linux 27.0'))
        self.mock(dev,'_cpus',return_value=99999)
        self.mock(dev,'_memory_mb',return_value=99999999)
        self.mock(dev,'_load',return_value=250.0)
        caps = dev.capabilities()
        self.assertEqual((caps['cpus'],caps['memory_mb'],caps['load']),(4096,16777216,100.0))

    def test_capabilities_cache(self):
        self.mock(dev,'check',return_value=('docker','linux 27.0'))
        probe = self.mock(dev,'_cpus',return_value=8)
        first = dev.capabilities()
        probe.side_effect = AssertionError('host probed again')
        again = dev.capabilities()
        self.assertEqual(first,again)
        self.assertIsNot(first['profiles'],again['profiles'])

    def test_capabilities_cache_expiry(self):
        self.mock(dev,'check',return_value=('docker','linux 27.0'))
        self.mock(dev,'_cpus',return_value=4)
        first = dev.capabilities()
        self.assertEqual(first['cpus'],4)
        past = (dev.time.monotonic() - 1.0, first)
        dev._CACHE = past
        self.mock(dev,'_cpus',return_value=8)
        self.assertEqual(dev.capabilities()['cpus'],8)

    def test_capabilities_load_none(self):
        self.mock(dev,'check',return_value=('docker','linux 27.0'))
        self.mock(dev,'_cpus',return_value=4)
        self.mock(dev,'_load',return_value=None)
        self.assertIsNone(dev.capabilities()['load'])

    def test_rejections(self):
        self.mock(dev,'check',return_value=('docker','linux'))
        docker = self.mock(dev,'docker')
        for profile,size in [('evil/image',1),('base',2**21),('base',2)]:
            self.env['profile'] = profile
            self.sizes['src/a'] = size
            with self.assertRaises(RuntimeError), self.workspace():
                self.fail()
        self.task['from_device'] = 'other'
        with self.workspace() as runtime:
            self.assertIsNone(runtime)
        docker.assert_not_called()

    @unittest.skipUnless(os.getenv('AIHUB_DOCKER_SMOKE')=='1','requires local Linux engine')
    def test_engine(self):
        with self.workspace() as runtime:
            dev.docker(runtime['cli'],'exec',runtime['name'],'cp','src/a','out')
            self.assertEqual((self.root/runtime['folder']/'out').read_bytes(),b'x')
