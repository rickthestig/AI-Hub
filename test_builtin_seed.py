"""Subprocess tests keep the real database untouched."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class BuiltinSeedTests(unittest.TestCase):
    def test_seed_restart_and_install(self):
        with tempfile.TemporaryDirectory() as data:
            env={**os.environ,'AI_DATA':data}
            script='''
from deploy.seed import seed
import base64, json, store
seed()
projects=store.list_projects()
assert len(projects)==2
hub=store.get_project('builtin-ai-workspace-hub')
kit=store.get_project('builtin-ai-hub-agent-kit')
assert 'server.py' in hub['manifest'] and 'builtin/projects.json' in hub['manifest']
assert 'install_kit.py' in kit['manifest'] and 'rules/ai-hub-rules.md' in kit['manifest']
store.checkpoint(hub['id'],1,'user edit',files={'README.md':base64.b64encode(b'preserve my edit').decode()})
seed()
assert len(store.list_projects())==2
assert store.get_project(hub['id'])['revision']==2
assert store.read_file(hub['id'],'README.md')['text']=='preserve my edit'
assert store.get_project(kit['id'])['revision']==1
# A deleted bundled project is not resurrected on restart.
store.project_delete(kit['id'],confirm=kit['id'])
seed()
assert len(store.list_projects())==1
'''
            subprocess.run([sys.executable,'-c',script],env=env,check=True)
            kit=Path('builtin/agent-kit')
            subprocess.run([sys.executable,str(kit/'install_kit.py'),'--client','codex'],env={**env,'HOME':data,'USERPROFILE':data},check=True)
            self.assertIn('AI-HUB-KIT:BEGIN',(Path(data)/'.codex/AGENTS.md').read_text())

if __name__=='__main__': unittest.main()
