"""Exercise the stack lifecycle without using a provider, credentials or Docker."""
import contextlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, tasks


class ProjectWorkerTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(os,'O_NOFOLLOW'),'requires no-follow reads')
    def test_publish_bounded_recovery_draft(self):
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'recovery.txt'
            publish=pw._checkpoint_writer(hub,dict(id='work'),root,2,'session-secret')
            publish()
            for text in ['x'*32769,'session-secret','']:
                path.write_text(text)
                publish()
            path.unlink()
            path.symlink_to(root/'other')
            (root/'other').write_text('other')
            publish()
            path.unlink()
            hub.api.assert_not_called()
            path.write_text('test draft')
            publish()
            publish()
            hub.api.assert_called_once()
            self.assertEqual(hub.api.call_args.kwargs['checkpoint'],dict(revision=2,draft='test draft'))

    def test_resume_only_on_matching_revision(self):
        task=dict(resume=dict(draft='draft-marker',revision=5))
        self.assertIn('draft-marker',pw._recovery_prompt(task,5))
        self.assertNotIn('draft-marker',pw._recovery_prompt(task,6))

    def test_review_stages_pinned_diff(self):
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        hub.api.return_value={'id':'change:abc'}
        task=dict(id='abc123',project='p',model=pw.LOW)
        diff='--- a/test.txt\n+++ b/test.txt\n@@ -1 +1 @@\n-old\n+new\n'
        with patch.object(pw,'_run',side_effect=[('done',diff,4),('checked','',4)]) as run:
            result=pw.execute(hub,task,None,dict(opencode_review='medium'))
        self.assertIn('checked',result)
        self.assertEqual(pw.model_for(run.call_args.args[1],{}),pw.MEDIUM[0])
        self.assertEqual(run.call_args.args[-1],(4,diff))
        hub.api.assert_called_once()
        self.assertEqual(hub.api.call_args.args,('propose_change',))
        self.assertEqual(hub.api.call_args.kwargs['base_revision'],4)

    def test_a_failed_review_still_stages_the_finished_work(self):
        # aihub-1.54.3: the medium review is advisory; its failure must not lose the worker's patch
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        hub.api.return_value={'id':'change:abc'}
        task=dict(id='abc123',project='p',model=pw.LOW)
        diff='--- a/test.txt\n+++ b/test.txt\n@@ -1 +1 @@\n-old\n+new\n'
        failed=pw.WorkerExit('OpenCode task failed for x (1, worker exit). Inspect the retained checkout.')
        with patch.object(pw,'_run',side_effect=[('done',diff,4),failed]):
            result=pw.execute(hub,task,None,dict(opencode_review='medium'))
        self.assertIn('could not run',result)
        hub.api.assert_called_once()
        self.assertIn('could not run',hub.api.call_args.kwargs['body'])
        with patch.object(pw,'_run',side_effect=[('done',diff,4),RuntimeError('Project changed before review. Original patch retained.')]):
            with self.assertRaisesRegex(RuntimeError,'Project changed'):
                pw.execute(hub,task,None,dict(opencode_review='medium'))

    def test_a_notes_file_another_task_changed_is_left_out_not_the_whole_run(self):
        # aihub-1.54.4: several OpenCode tasks run at once (hub 1.105.0); two of them wrote the same lines of AI_CONTEXT.md
        hub=MagicMock()
        clash=RuntimeError('Conflict: nothing saved. 2 file(s) could not be merged onto revision 4 (your base was 3): '
                           'AI_CONTEXT.md (edit 1): changed by others since your base (now abc); docs/NOTES.md (edit 3): changed (now def). Read those files again.')
        hub.api.side_effect=[clash,{'id':'change:ok'}]
        edits=[{'path':'AI_CONTEXT.md','diff':'--- a/AI_CONTEXT.md\n+++ b/AI_CONTEXT.md\n@@ -1 +1 @@\n-a\n+mine\n'},
               {'path':'src/geo.py','content':'x=1\n'},{'path':'docs/NOTES.md','content':'n\n'}]
        proposal,report=pw._stage(hub,dict(id='t1',project='p'),3,'worker_t1',edits,'report',{})
        self.assertEqual(proposal['id'],'change:ok')
        self.assertEqual([x['path'] for x in hub.api.call_args.kwargs['edits']],['src/geo.py'])
        self.assertEqual(hub.api.call_args.kwargs['base_revision'],3)
        self.assertIn('AI_CONTEXT.md, docs/NOTES.md',report); self.assertIn('+mine',report)
        self.assertIn('+mine',hub.api.call_args.kwargs['body'])
        # a clash in code still fails the run, and so does one where only notes would be left
        for listed,edits2 in (('src/geo.py (edit 2): changed by others',edits),
                              ('AI_CONTEXT.md (edit 1): changed by others',[edits[0],edits[2]])):
            hub=MagicMock(); hub.api.side_effect=RuntimeError('Conflict: nothing saved. 1 file(s) could not be merged onto revision 4 (your base was 3): '+listed+' (now x). Read those files again.')
            with self.assertRaisesRegex(RuntimeError,'Conflict'):
                pw._stage(hub,dict(id='t1',project='p'),3,'worker_t1',edits2,'report',{})
            hub.api.assert_called_once()
        # any other refusal is not retried
        hub=MagicMock(); hub.api.side_effect=RuntimeError('Worker handoff expired')
        with self.assertRaisesRegex(RuntimeError,'expired'):
            pw._stage(hub,dict(id='t1',project='p'),3,'worker_t1',edits,'report',{})

    def test_a_review_reads_the_revision_the_patch_was_made_on(self):
        # aihub-1.54.4: another task's work landing meanwhile no longer stops the review ("Project changed before review")
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root=Path(tmp).resolve(); key=root/'provider'; key.write_text('synthetic-api-secret')
            for file in ('compose.yaml','gateway.py'):
                (root/file).write_text('REQUEST_LIMIT SOURCE_MODE')
            hub=MagicMock(CONFIG=root/'config.json'); hub.secrets_in.return_value=set()
            st.enter_context(patch.dict(os.environ,DEEPRELAY_KEY_FILE=str(key)))
            st.enter_context(patch.object(pw.dev,'check',return_value=('docker','linux')))
            st.enter_context(patch.object(pw.dev,'docker'))
            work=st.enter_context(patch.object(pw.dev,'workspace',side_effect=RuntimeError('stop here')))
            task=dict(id='a123',prompt='task',agent='opencode',project='p',from_device='web',environment={'active':True})
            with self.assertRaisesRegex(RuntimeError,'stop here'):
                pw._run(hub,task,root,dict(opencode_stack=str(root)),(5,'diff'))
            self.assertEqual(work.call_args.kwargs['revision'],5)
            with self.assertRaisesRegex(RuntimeError,'stop here'):
                pw._run(hub,task,root,dict(opencode_stack=str(root)))
            self.assertIsNone(work.call_args.kwargs['revision'])

    def test_embedded_bridge_selection(self):
        with patch.dict(os.environ,VIBE_BASE_URL='embedded'):
            self.assertTrue(pw.vibe_configured())
            self.assertEqual(pw.gateway_image('VIBE'),'aihub-vibe-gateway:1')
            self.assertEqual(pw.gateway_image('DEEPRELAY'),'python:3.12-slim-bookworm')

    def test_gateway_diagnostics_exclude_sensitive_output(self):
        logs='raw credentials\nHUB_GATEWAY upstream 200\nHUB_GATEWAY upstream 401\nHUB_GATEWAY local 401\nHUB_GATEWAY upstream 403 secret'
        self.assertEqual(pw._gateway_summary(logs),'2 provider responses, last diagnostic: upstream 401')
        self.assertEqual(pw._gateway_summary(logs+'\nHUB_GATEWAY budget'),'gateway request limit reached')
        self.assertEqual(pw._gateway_summary('other messages'),'no gateway events captured')

    def test_provider_routes_and_safe_failure(self):
        with patch.dict(os.environ,VIBE_BASE_URL='embedded'):
            self.assertEqual(pw.gateway_image(pw.LOW.split('/')[0].upper()),'python:3.12-slim-bookworm')
            self.assertEqual(pw.gateway_image(pw.MEDIUM[0].split('/')[0].upper()),'aihub-vibe-gateway:1')
        failure=pw._failure(pw.LOW,1,'401 token=secret-value')
        self.assertIn('authentication',failure)
        self.assertNotIn('secret-value',failure)
        # aihub-1.54.1: a run stopped at its time limit says so, even when the output holds 401 or a number with 401 in it
        failure=pw._failure(pw.LOW,'stopped after 30 minutes','used 14012 tokens, 401 seen earlier')
        self.assertIn('interrupted, time limit: stopped after 30 minutes',failure)
        self.assertNotIn('authentication',failure)
        self.assertIn('worker exit',pw._failure(pw.LOW,1,'wrote 34017 bytes'))
        # aihub-1.54.2: the model's own code saying Forbidden, early in a long output, is no access error
        output='raise HTTPException(403, "Forbidden")\n'+'x\n'*2000+'done'
        self.assertIn('(1, worker exit)',pw._failure(pw.LOW,1,'',output))
        self.assertIn('access denied',pw._failure(pw.LOW,1,'Error: 403 Forbidden',output))
        self.assertIn('worker exit',pw._failure(pw.LOW,1,'tests not_found_handler passed'))
        # aihub-1.54.4: the error stream holds the tools' output too (a diff with 401 in it); only its end counts, and a
        # permission OpenCode asked for in an unattended run is named as that
        error='return Response(status=401)  # unauthorized\n'+'+ line\n'*400+'Error: Cancelled a request for input this run cannot answer: Web Search'
        failure=pw._failure(pw.LOW,1,error,'done')
        self.assertIn('asked for a permission',failure); self.assertNotIn('authentication',failure)

    def test_a_failure_carries_the_end_of_the_error_stream_without_credentials(self):
        hub=MagicMock(); hub.secrets_in=lambda text: {'key'} if 'sk-live' in text else set()
        error='early line\n'*50+'Authorization: Bearer abc\nkey sk-live-123\npass s3ss10n-pw here\n'+'x'*500+'\nError: Cancelled a request for input this run cannot answer: Web Search\n'
        tail=pw._error_tail(hub,error,'s3ss10n-pw')
        self.assertIn('Last lines OpenCode printed',tail); self.assertIn('Error: Cancelled a request for input',tail)
        self.assertNotIn('Bearer abc',tail); self.assertNotIn('sk-live',tail); self.assertNotIn('s3ss10n-pw',tail)
        self.assertIn('pass [session] here',tail); self.assertIn('x'*240+'\n',tail); self.assertNotIn('x'*241,tail)
        self.assertLessEqual(tail.count('early line'),30)
        self.assertEqual(pw._error_tail(hub,'  \n','pw'),'')

    def test_a_run_that_asked_for_a_permission_after_its_patch_keeps_the_patch(self):
        asked='> build\nError: Cancelled a request for input this run cannot answer: Web Search\n'
        with tempfile.TemporaryDirectory() as out:
            self.assertFalse(pw._asked_after_finishing(1,asked,out,None))   # nothing written yet: still a failure
            (Path(out)/'hub-changes.patch').write_text('diff --git a/x b/x\n',encoding='utf-8')
            self.assertTrue(pw._asked_after_finishing(1,asked,out,None))
            self.assertFalse(pw._asked_after_finishing(0,asked,out,None))
            self.assertFalse(pw._asked_after_finishing(1,asked,out,(3,'diff')))   # a review never stages a patch
            self.assertFalse(pw._asked_after_finishing(1,asked+'Error: 401 Unauthorized\n',out,None))   # the last error decides
            self.assertFalse(pw._asked_after_finishing('stopped after 90 minutes',asked,out,None))

    def test_a_failed_run_keeps_its_output_on_this_computer_without_the_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp); out=folder/'out'; out.mkdir()
            (out/'report.txt').write_text('ran 3 of 5 checks\nsession S3SSION here',encoding='utf-8')
            (out/'hub-changes.patch').write_text('\n'.join('+line %d'%n for n in range(900)),encoding='utf-8')
            hub=MagicMock(); hub.secrets_in.side_effect=lambda text: {'key'} if 'MARKER' in text else set()
            keep=pw._keep_failed_run(hub,folder,out,'boom S3SSION','step\napi MARKER-123\nend','S3SSION')
            log=(keep/'opencode-output.log').read_text(encoding='utf-8')
            self.assertIn('boom [session]',log); self.assertIn('[line withheld]',log); self.assertNotIn('MARKER',log)
            self.assertNotIn('S3SSION',(keep/'report.txt').read_text(encoding='utf-8'))
            self.assertEqual(len((keep/'hub-changes.patch').read_text(encoding='utf-8').splitlines()),900)
            self.assertEqual(oct((keep/'opencode-output.log').stat().st_mode & 0o777),'0o600')

    def test_isolated_check_uses_receiver_command_and_current_revision(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(pw.dev,'workspace') as work,patch.object(pw.subprocess,'run') as launch:
            folder=Path(tmp)
            hub=MagicMock()
            hub.local_path.side_effect=lambda src,path:src/path
            task=dict(id='check',environment=dict(network=True))
            work.return_value.__enter__.return_value=dict(folder='src',revision=6,deadline=time.monotonic()+60,cli='docker',name='build')
            candidate=dict(revision=5,texts={'sub/a':'test'},remove=[])
            spec=dict(command=['python','-m','unittest'])
            with self.assertRaisesRegex(RuntimeError,'moved'):
                pw._integration(hub,task,folder,{},spec,candidate)
            launch.assert_not_called()
            candidate['revision']=6
            launch.return_value.returncode=0
            self.assertEqual(pw._integration(hub,task,folder,{},spec,candidate),0)
            self.assertFalse(work.call_args.args[1]['environment']['network'])
            self.assertTrue(task['environment']['network'])
            self.assertEqual((folder/'src/sub/a').read_text(),'test')
            self.assertEqual(launch.call_args.args[0],['docker','exec','build','python','-m','unittest'])

    def test_policy_prevents_repair_and_direct_save(self):
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        task=dict(id='abc123',project='p',environment=dict(review_floor='proposal',allow_repair=False))
        opts=dict(integration_projects={'p':dict(command=['pytest'],repair=True)})
        diff='--- /dev/null\n+++ b/f\n@@ -0,0 +1 @@\n+bad\n'
        with patch.object(pw,'_run',return_value=('first',diff,4)) as run,patch.object(pw,'_integration',return_value=1):
            with self.assertRaisesRegex(RuntimeError,'exit 1'):
                pw.execute(hub,task,None,opts)
        run.assert_called_once()
        hub.api.assert_called_once()
        self.assertTrue(hub.api.call_args.kwargs['integration_preview'])

    def test_gateway_counts_only_admissions(self):
        logs='HUB_GATEWAY accepted\nignored HUB_GATEWAY accepted\nHUB_GATEWAY accepted'
        self.assertEqual(pw._usage(logs,32),2)
        self.assertEqual(pw._usage(logs+'\nHUB_GATEWAY budget',32),32)

    def test_project_preset(self):
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        hub.api.side_effect=[dict(check='test',proposals=[]),dict(id='change:abc')]
        task=dict(id='abc123',project='p',environment=dict(profile='python',check_preset='python'))
        with tempfile.TemporaryDirectory() as tmp,patch.object(pw,'_run',return_value=('first','--- /dev/null\n+++ b/f\n@@ -0,0 +1 @@\n+ok\n',4)),patch.object(pw,'_integration',return_value=0) as check:
            pw.execute(hub,task,Path(tmp),{})
            self.assertEqual(check.call_args.args[4],dict(command=['python','-m','unittest','discover'],repair=False))
            self.assertEqual(hub.api.call_args.kwargs['checked_candidate'],'test')
            task['environment']['check_preset']='node'
            with self.assertRaises(RuntimeError): pw.execute(hub,task,Path(tmp),{})

    def test_combined_repair_once(self):
        hub=MagicMock()
        hub.secrets_in.return_value=set()
        hub.api.side_effect=[dict(check='one',proposals=[]),dict(check='two',proposals=['p']),dict(id='change:abc')]
        patch1='--- /dev/null\n+++ b/f\n@@ -0,0 +1 @@\n+wrong\n'
        patch2=patch1.replace('wrong','right')
        opts=dict(opencode_review='proposal',integration_projects={'p':dict(command=['pytest'],repair=True)})
        with tempfile.TemporaryDirectory() as tmp,patch.object(pw,'_run',side_effect=[('first',patch1,4),('second',patch2,4)]) as run,patch.object(pw,'_integration',side_effect=[1,0]):
            result=pw.execute(hub,dict(id='abc123',project='p'),Path(tmp),opts)
        self.assertEqual(run.call_count,2)
        self.assertIn('Integration passed',result)
        self.assertEqual(hub.api.call_args.kwargs['checked_candidate'],'two')
        self.assertEqual(hub.api.call_args.kwargs['edits'][0]['content'],'right\n')

    def test_tiers(self):
        self.assertEqual(pw.model_for({},{}),pw.LOW)
        self.assertEqual(pw.model_for({'worker_tier':'medium'},{}),pw.MEDIUM[0])
        self.assertEqual(pw.model_for({'model':'glm-5.3'},{}),pw.MEDIUM[1])
        with self.assertRaises(RuntimeError):
            pw.model_for({'model':'some/other'},{})

    def test_medium_preference(self):
        task = dict(worker_tier='medium',environment=dict(medium=pw.MEDIUM[1]))
        self.assertEqual(pw.model_for(task,{}),pw.MEDIUM[1])
        self.assertEqual(pw.model_for(dict(task,model=pw.LOW),{}),pw.LOW)

    def test_missing_stack_not_offered(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = pw.readiness(dict(ready=True,profiles=['base']),tmp)
            self.assertFalse(result['ready'])
            self.assertEqual(result['profiles'],[])

    def test_lifecycle(self):
        for fail in ('network','agent',False):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
                root=Path(tmp).resolve()
                key=root/'provider'
                key.write_text('synthetic-api-secret')
                for file in ('compose.yaml','gateway.py'):
                    (root/file).write_text('REQUEST_LIMIT')
                hub=MagicMock(CONFIG=root/'config.json')
                hub.secrets_in.return_value=set()
                st.enter_context(patch.dict(os.environ,DEEPRELAY_KEY_FILE=str(key)))
                st.enter_context(patch.object(pw.dev,'check',return_value=('docker','linux')))
                docker=st.enter_context(patch.object(pw.dev,'docker'))
                docker.return_value='build gateway' if fail=='network' else 'build gateway opencode'
                work=st.enter_context(patch.object(pw.dev,'workspace'))
                work.return_value.__enter__.return_value=dict(deadline=time.monotonic()+120,revision=8,folder='src',name='build')
                calls=[]
                def invoke(args,cwd,minutes,env):
                    calls.append(args)
                    self.assertEqual(env['REQUEST_LIMIT'],'7')
                    self.assertEqual(env['SOURCE_MODE'],'rw')
                    self.assertNotIn('VIBE_BASE_URL',env)
                    self.assertEqual(env['GATEWAY_IMAGE'],'python:3.12-slim-bookworm')
                    self.assertNotIn('synthetic-api-secret',str(args))
                    self.assertNotIn('sensitive task',str(args))
                    if 'exec' in args:
                        self.assertIn('sensitive task',Path(env['TASK_FILE']).read_text())
                        (Path(env['OUTPUT_DIR'])/'report.txt').write_text('tests passed')
                        (Path(env['OUTPUT_DIR'])/'hub-changes.patch').write_text('change')
                        return int(fail=='agent'),'answer',''
                    return 0,'',''
                st.enter_context(patch.object(tasks,'run_agent',side_effect=invoke))
                save=st.enter_context(patch.object(tasks,'_hub_save',return_value=' saved'))
                task=dict(id='a123',prompt='sensitive task',agent='opencode',project='p',
                          from_device='web',environment={'active':True,'request_limit':7})
                opts=dict(opencode_stack=str(root))
                if fail:
                    with self.assertRaisesRegex(RuntimeError,'network' if fail=='network' else 'failed'):
                        tasks.execute(hub,task,opts,MagicMock())
                    save.assert_not_called()
                    if fail=='network':
                        self.assertFalse(any('exec' in args for args in calls))
                else:
                    result=tasks.execute(hub,task,opts,MagicMock())
                    self.assertIn('tests passed',result)
                    self.assertIn('source revision 8',result)
                    self.assertTrue(result.endswith(' saved'))
                    save.assert_called_once()
                self.assertIn('down',calls[-1])
                self.assertEqual(docker.call_args.args[1:3],('network','rm'))
                self.assertFalse(list(root.rglob('password')))

    def test_does_not_silently_run_host_agents(self):
        t=dict(agent='claude',from_device='web',environment={'active':True},project='p')
        with self.assertRaisesRegex(RuntimeError,'only OpenCode'):
            tasks.execute(MagicMock(),t,dict(opencode_stack='/test'),MagicMock())
