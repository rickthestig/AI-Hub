"""aihub-1.55.0: the read-only copy of the hub's skill store for board workers, and the project's internet allow list on the receiver."""
import contextlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, tasks, worker_skills as ws


def fake_hub(root, store):
    hub=MagicMock(CONFIG=root/'config.json')
    def api(op,_timeout=60,_retries=True,**args):
        if op=='skill_catalog':
            return [dict(name=n,version=v) for n,(v,_) in store.items()]
        if op=='skill_get':
            v,files=store[args['name']]
            if files is None: raise RuntimeError('broken skill')
            return dict(name=args['name'],version=v,contents=files)
        raise AssertionError(op)
    hub.api.side_effect=api
    return hub


class WorkerSkillsTests(unittest.TestCase):
    def test_copies_the_store_and_follows_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            store={'ui-rules':(2,{'SKILL.md':'# UI','references/command.md':'rules'}),'other':(1,{'SKILL.md':'# Other'})}
            hub=fake_hub(root,store)
            got=ws.refresh(hub,now=1000)
            self.assertEqual(got,root/'worker-skills')
            self.assertEqual((got/'ui-rules'/'references'/'command.md').read_text(),'rules')
            self.assertTrue((got/ws.MARKER).is_file())
            calls=hub.api.call_count
            self.assertEqual(ws.refresh(hub,now=1100),got)   # within ten minutes: nothing fetched
            self.assertEqual(hub.api.call_count,calls)
            store['ui-rules']=(3,{'SKILL.md':'# UI v3'}); del store['other']
            ws.refresh(hub,now=2000)
            self.assertEqual((got/'ui-rules'/'SKILL.md').read_text(),'# UI v3')
            self.assertFalse((got/'ui-rules'/'references'/'command.md').exists())
            self.assertFalse((got/'other').exists())
            self.assertEqual([p.name for p in got.iterdir() if p.name.startswith('.') and p.name!=ws.MARKER],[])

    def test_unsafe_names_and_paths_never_land(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            store={'../escape':(1,{'SKILL.md':'x'}),'bad-path':(1,{'SKILL.md':'x','../../outside.txt':'x'}),'good':(1,{'SKILL.md':'ok'}),
                   'broken':(1,None)}
            hub=fake_hub(root,store)
            got=ws.refresh(hub,now=1000)
            self.assertTrue((got/'good'/'SKILL.md').is_file())
            self.assertFalse((got/'bad-path').exists())
            self.assertFalse((root/'outside.txt').exists())
            self.assertFalse((root/'escape').exists())

    def test_a_cap_leaves_the_rest_for_the_next_task_and_a_failure_keeps_the_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            store={f's{i}':(1,{'SKILL.md':str(i)}) for i in range(5)}
            hub=fake_hub(root,store)
            got=ws.refresh(hub,now=1000,fetch_max=2)
            self.assertEqual(len([p for p in got.iterdir() if not p.name.startswith('.')]),2)
            ws.refresh(hub,now=1070,fetch_max=10)   # a minute on: the rest
            self.assertEqual(len([p for p in got.iterdir() if not p.name.startswith('.')]),5)
            hub.api.side_effect=RuntimeError('hub down')
            self.assertEqual(ws.refresh(hub,now=9999),got)
            empty=MagicMock(CONFIG=root/'other'/'config.json'); empty.api.side_effect=RuntimeError('hub down')
            self.assertIsNone(ws.refresh(empty,now=1))


class EgressOnReceiverTests(unittest.TestCase):
    def test_allow_list_from_the_task(self):
        on=dict(environment=dict(egress=dict(enabled=True,allow=['pypi.org','files.pythonhosted.org'])))
        self.assertEqual(pw.egress_allow(on),['files.pythonhosted.org','pypi.org'])
        self.assertEqual(pw.egress_allow(on,review=(3,'diff')),[])
        self.assertEqual(pw.egress_allow(dict(environment=dict(egress=dict(enabled=False,allow=['pypi.org'])))),[])
        self.assertEqual(pw.egress_allow(dict(environment={})),[])
        with self.assertRaises(RuntimeError):
            pw.egress_allow(dict(environment=dict(egress=dict(enabled=True,allow=['pypi.org:443']))))
        logs='HUB_EGRESS ready 2\nHUB_EGRESS refused evil.example\nHUB_EGRESS allowed pypi.org\nHUB_EGRESS private intranet.example\nHUB_EGRESS refused evil.example'
        self.assertEqual(pw.egress_refused(logs),['evil.example','intranet.example'])

    def run_stack(self, root, task, compose_text, store=None):
        calls=[]; envs=[]
        with contextlib.ExitStack() as st:
            key=root/'provider'; key.write_text('synthetic-api-secret')
            for file in ('compose.yaml','gateway.py'):
                (root/file).write_text(compose_text)
            hub=fake_hub(root,store or {}); hub.secrets_in.return_value=set()
            st.enter_context(patch.dict(os.environ,DEEPRELAY_KEY_FILE=str(key)))
            st.enter_context(patch.object(pw.dev,'check',return_value=('docker','linux')))
            docker=st.enter_context(patch.object(pw.dev,'docker')); docker.return_value='build gateway opencode'
            work=st.enter_context(patch.object(pw.dev,'workspace'))
            work.return_value.__enter__.return_value=dict(deadline=time.monotonic()+120,revision=8,folder='src',name='build')
            def invoke(args,cwd,minutes,env):
                calls.append(args); envs.append(env)
                if 'exec' in args:
                    task_text=Path(env['TASK_FILE']).read_text()
                    self.task_text=task_text
                    (Path(env['OUTPUT_DIR'])/'report.txt').write_text('done')
                    return 0,'answer',''
                if 'logs' in args:
                    return 0,'HUB_EGRESS allowed pypi.org\nHUB_EGRESS refused evil.example',''
                return 0,'',''
            st.enter_context(patch.object(tasks,'run_agent',side_effect=invoke))
            result=pw._run(hub,task,root,dict(opencode_stack=str(root)))
        return result,calls,envs

    def test_the_stack_gets_the_list_skills_and_names_refused_sites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            task=dict(id='a1',prompt='task',agent='opencode',project='p',from_device='web',
                      environment=dict(active=True,egress=dict(enabled=True,allow=['pypi.org'])))
            result,calls,envs=self.run_stack(root,task,'REQUEST_LIMIT EGRESS_HOSTS',{'ui':(1,{'SKILL.md':'# UI'})})
            env=next(e for c,e in zip(calls,envs) if 'exec' in c)
            self.assertEqual(env['EGRESS_HOSTS'],'pypi.org')
            self.assertEqual(env['WORKER_PROXY'],'http://gateway:3128')
            self.assertEqual(env['SKILLS_DIR'],str(root/'worker-skills'))
            self.assertIn('/task/skills',self.task_text)
            self.assertIn('evil.example',result[0])

    def test_offline_by_default_and_an_old_stack_refuses_a_listed_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            task=dict(id='a2',prompt='task',agent='opencode',project='p',from_device='web',environment=dict(active=True))
            result,calls,envs=self.run_stack(root,task,'REQUEST_LIMIT')
            env=next(e for c,e in zip(calls,envs) if 'exec' in c)
            self.assertEqual((env['EGRESS_HOSTS'],env['WORKER_PROXY']),('',''))
            self.assertNotIn('/task/skills',self.task_text)   # an empty store: no copy, no note
            self.assertFalse(any('logs' in c for c in calls))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            task=dict(id='a3',prompt='task',agent='opencode',project='p',from_device='web',
                      environment=dict(active=True,egress=dict(enabled=True,allow=['pypi.org'])))
            with self.assertRaisesRegex(RuntimeError,'internet allow list'):
                self.run_stack(root,task,'REQUEST_LIMIT')


if __name__=='__main__':
    unittest.main()
