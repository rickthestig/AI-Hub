"""Exercise a running standalone test stack. Creates test-only project/skill records."""
import base64, io, json, os, secrets, subprocess, tempfile, urllib.request, urllib.error, zipfile
from pathlib import Path

base=os.environ.get('AI_HUB_TEST_URL','http://localhost:8080').rstrip('/')
# The server's own web token, sent through the gateway. The hub accepts it there only until your sign-in exists, so run this on a fresh instance.
web='Bearer '+subprocess.check_output(['docker','compose','exec','-T','gateway','cat','/secrets/web-token'],text=True).strip()

def request(path,auth=None,payload=None):
    headers={'User-Agent':'AIHub-package-test','Origin':base,'X-AI-Request':'1','Accept':'application/json, text/event-stream'}
    if auth: headers['Authorization']=auth
    if payload is not None: headers['Content-Type']='application/json'
    req=urllib.request.Request(base+path,headers=headers,data=json.dumps(payload).encode() if payload is not None else None)
    with urllib.request.urlopen(req,timeout=30) as r: return r.read()

def rpc(op,**args): return json.loads(request('/ai/api/rpc',web,{'op':op,'args':args}))
assert json.loads(request('/healthz'))=={'ok':True}
try: request('/ai/')
except urllib.error.HTTPError as e:
    assert e.code==401
    if b'/ai/oauth/setup' not in e.read(): raise SystemExit('This instance already has a sign-in: run the smoke test on a fresh instance (before first-run setup).')
else: raise AssertionError('Anonymous browser accepted')
assert b'setup/app.js' in request('/ai/oauth/setup')   # first-run setup is the first page, and it needs the setup code
assert b'<html' in request('/ai/',web).lower()
assert len(request('/ai/static/app.js',web))>100
projects={p['id']:p for p in rpc('list_projects')}
for identifier in ('builtin-ai-workspace-hub','builtin-ai-hub-agent-kit'):
    assert identifier in projects and projects[identifier]['revision']>=1
    assert rpc('read_file',project_id=identifier,path='README.md')['text']
p=rpc('create_project',name='Package smoke '+secrets.token_hex(4))
bundle=rpc('create_device_bundle',label='package smoke')
try:
    z=zipfile.ZipFile(io.BytesIO(base64.b64decode(bundle['zip_base64'])))
    assert {'aihub.py','KEY.txt','SETUP.md'} <= set(z.namelist())
    assert base.encode()+b'/ai' in z.read('aihub.py')
    assert base.encode()+b'/ai' in z.read('SETUP.md')   # it points at this hub, like aihub.py (the build scan keeps the original installation's address out)
    token=z.read('KEY.txt').decode().strip()
    def device(op,**args): return json.loads(request('/ai/remote/rpc','Bearer '+token,{'op':op,'args':args}))
    initialized=json.loads(request('/ai/mcp','Bearer '+token,{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'package-smoke','version':'1'}}}))
    assert 'result' in initialized, initialized
    listed=json.loads(request('/ai/mcp','Bearer '+token,{'jsonrpc':'2.0','id':2,'method':'tools/list','params':{}}))
    assert {'list_projects','checkpoint','skill_search'} <= {t['name'] for t in listed['result']['tools']}
    device('checkpoint',project_id=p['id'],base_revision=0,summary='package test',files={'hello.txt':base64.b64encode(b'hello').decode()})
    assert device('read_file',project_id=p['id'],path='hello.txt')['text']=='hello'
    name='package-smoke-'+secrets.token_hex(4)
    text='---\nname: '+name+'\ndescription: Exercise standalone skills.\n---\nTest.'
    device('skill_publish',name=name,files={'SKILL.md':text})
    assert device('skill_get',name=name)['skill_md']==text
    rpc('skill_delete',name=name)
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder);z.extractall(root)
        env={**os.environ,'AIHUB_CONFIG':str(root/'config.json')}
        subprocess.run(['python3',str(root/'aihub.py'),'setup','--key-file',str(root/'KEY.txt')],env=env,check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['python3',str(root/'aihub.py'),'list'],env=env,check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['python3',str(root/'aihub.py'),'computers'],env=env,check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['python3',str(root/'aihub.py'),'update','--check'],env=env,check=True,stdout=subprocess.DEVNULL)
        kit=root/'kit';kit.mkdir()
        subprocess.run(['python3',str(root/'aihub.py'),'init','builtin-ai-hub-agent-kit'],cwd=kit,env=env,check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['python3',str(root/'aihub.py'),'pull'],cwd=kit,env=env,check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['python3','install_kit.py','--client','codex'],cwd=kit,env={**env,'HOME':str(root/'home')},check=True,stdout=subprocess.DEVNULL)
        assert 'AI-HUB-KIT:BEGIN' in (root/'home/.codex/AGENTS.md').read_text()
finally: rpc('tokens_revoke',id=bundle['id'])
backup=rpc('backup_now')
assert backup['kept']>=1
assert any(b['name']==backup['name'] and b['bytes']>0 for b in rpc('backups_list'))
assert rpc('hub_status')['backup']['last_ok']>0
print('PASS: login/auth, UI/JS, generated bundle, actual client setup/enrollment/update check, built-in projects/Kit install, device checkpoint/read, MCP initialize/tools, skill publish/fetch and verified database backup.')
