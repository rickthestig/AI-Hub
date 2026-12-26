"""Hub 1.279.0 and client aihub-1.99.0: Tools and permissions (hubstore/tool_list.py, hubweb/tool_ops.py, client/aihubclient/tool_list.py,
docs/tools-and-permissions.md): owners keep one list, no key and no agent writes it, no value of a key is taken, another person's computer gets nothing of it, and a
computer has it only after a yes in a terminal there, with the real client over HTTP."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import select, shutil, subprocess, time, unittest
from pathlib import Path
import store
from hubstore import access, data_rules, tool_list as tl
from hubweb import operations
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['ToolListTests','ToolListPeopleTests','ToolListEndToEndTests','ToolListPageTests']
ROOT=Path(__file__).resolve().parents[1]
GH=dict(name='github',command='npx',args=['-y','@modelcontextprotocol/server-github'],keys=['GITHUB_TOKEN'],agents=['claude','codex'],computers=[]); DOCS=dict(name='docs',url='https://docs.example.com/mcp',token='',agents=['claude'],computers=[])
NEVER=dict(kind='command',text='git push',do='never'); TOOL=dict(kind='tool',server='github',tool='delete_repo',do='ask')
def sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()]
def run(q,*a):
 with store.connect() as c: c.execute(q,a)
def _clear():
 for t in ('tool_lists','tool_reports'): run(f'DELETE FROM {t}')
def told(**o): return dict(dict(report=True,tighten=False,weekly=False,applied=False,digest='',version=0,left=[],changed=[],agents=dict(claude=dict(servers=[dict(name='own',command='node',args=['a.js'],on=True,keys=1,ours=False)],rules=[['allow','Bash(ls:*)']],more=0,why=''))),**o)

class _Tools(unittest.TestCase):
 def setUp(self): single(); _clear(); self.addCleanup(_clear); self.t=tag()
 def key(self,name='laptop',client='aihub-1.99.0',**o):
  k=store.tokens_create(f'{name} {self.t}',*([o['user']] if 'user' in o else []))['id']; self.addCleanup(store.tokens_revoke,k)
  run('UPDATE tokens SET last_seen=?,info=?,fingerprint=? WHERE id=?',time.time(),json.dumps(dict(client=client,hostname=name)),hashlib.sha256((name+self.t).encode()).hexdigest(),k); return k
 def save(self,servers=(),rules=(),expect=None): return tl.tool_list_set_of('Me',list(servers),list(rules),tl.tool_list_view()['version'] if expect is None else expect)
 def of(self,k): return next(p for p in tl.tool_list_view()['computers'] if p['device']==k)

class ToolListTests(_Tools):
 def test_versions_and_whom_each_part_is_for(self):
  a,b=self.key(),self.key('desk'); pc=self.of(b)['computer']; self.assertEqual((self.of(a)['state'],tl.tool_list_view()['version']),('empty',0))
  self.assertEqual(self.save([GH,dict(DOCS,computers=[pc])],[TOOL,NEVER]),dict(version=1)); got=store.tool_list_get(a); self.assertEqual([s['name'] for s in got['servers']],['github']); self.assertNotIn('computers',json.dumps(got)); self.assertEqual(got['rules'],[TOOL,NEVER])
  self.assertEqual([s['name'] for s in store.tool_list_get(b)['servers']],['docs','github']); self.assertEqual(self.of(a)['state'],'never')
  store.tool_list_report(a,told(applied=True,digest=got['digest'],version=1)); self.assertEqual(self.of(a)['state'],'in_force')
  self.assertEqual(self.save([GH,dict(DOCS,computers=[pc])],[TOOL,NEVER]),dict(version=1),'nothing changed, no new version'); self.save([GH],[TOOL,NEVER]); self.assertEqual(self.of(a)['state'],'in_force','what went was not for it'); self.save([GH],[NEVER]); self.assertEqual(self.of(a)['state'],'waits')
  with self.assertRaisesRegex(ValueError,'meanwhile'): self.save([],[],expect=1)
  self.assertEqual(tl.tool_list_back_of('Me',1),dict(version=4)); v=tl.tool_list_view(); self.assertEqual((v['versions'][0]['note'],[s['name'] for s in v['servers']],[x['version'] for x in v['versions']]),('as version 1',['docs','github'],[4,3,2,1])); self.assertRaises(ValueError,tl.tool_list_back_of,'Me',99)
  for i in range(60): self.save([],[dict(NEVER,text=f'x{i}')])
  self.assertEqual(len(tl.tool_list_view()['versions']),tl.TL_KEEP); self.assertEqual(self.of(self.key('old',client='aihub-1.98.0'))['state'],'old')
 def test_what_no_list_may_hold(self):
  key='ghp_'+'a1B2'*9
  for s,why in ((dict(GH,name='ai-workspace'),"hub's own server"),(dict(GH,name='a b'),'letters, digits'),(dict(GH,command=''),'cannot be read'),(dict(GH,args=['a\nb']),'cannot be read'),(dict(GH,args=['--token',key]),'looks like it holds a secret'),(dict(GH,args=['--api-key=abcd1234']),'secret'),(dict(GH,args=['x','(left out)']),'left out'),
   (dict(GH,keys=['github_token']),'capital letters'),(dict(GH,agents=[]),'at least one agent'),(dict(GH,computers=['laptop']),'computers'),(dict(DOCS,url='http://x.example/'),'https://'),(dict(DOCS,url='https://u:p@x.example/'),'name, a password'),(dict(DOCS,url='https://x.example/?k=1'),'key in it'),(dict(DOCS,url='https://x.example/'+key),'secret'),(dict(DOCS,command='x'),'not both'),(5,'A server is')):
   with self.assertRaisesRegex(ValueError,why,msg=str(s)): self.save([s])
  for args in (['--api-key','hunter2'],['--db-password','Tiny1'],['x','--token','abc123']):   # in two words, and with no form that is known
   with self.assertRaisesRegex(ValueError,'looks like a secret',msg=args): self.save([dict(GH,args=args)])
  for args in (['--token-file','/x/y'],['--token','~/t'],['--api-key-env','MY_KEY'],['--api-key','MY_KEY'],['--secret','-v'],['--token']): tl._tl_checked([dict(GH,args=args)],[])
  with self.assertRaisesRegex(ValueError,'twice'): self.save([GH,dict(DOCS,name='GitHub')])
  for r in (dict(NEVER,text='rm *'),dict(NEVER,text='say "x"'),dict(NEVER,text=''),dict(NEVER,do='deny'),dict(TOOL,server='ai-workspace'),dict(TOOL,tool='a b'),dict(kind='x',do='never'),None):
   with self.assertRaises(ValueError,msg=str(r)): self.save([],[r])
  with self.assertRaisesRegex(ValueError,'two rules for git push'): self.save([],[NEVER,dict(NEVER,do='ask')])
  self.assertEqual(sql('SELECT * FROM tool_lists'),[]); self.save([dict(DOCS,url='http://127.0.0.1:3845/mcp')],[dict(NEVER,text='/usr/bin/python3',do='allow'),dict(NEVER,text='python3 -m unittest',do='allow')]); self.assertEqual(tl.tool_list_view()['warn'],['Allowing "/usr/bin/python3" lets an agent run any program without asking'])
 def test_client_and_hub_take_the_same_forms(self):
  sys.path.insert(0,str(ROOT/'client')); self.addCleanup(sys.path.remove,str(ROOT/'client'))
  from aihubclient import tool_list as there, tool_files
  self.assertEqual([getattr(tl,'TL_'+n).pattern for n in ('SERVER','COMMAND','TOOL','KEY')],[getattr(there,n).pattern for n in ('SERVER','COMMAND','TOOL','KEY')]); self.assertEqual((tl.TL_AGENTS,tl.TL_DO,tl.TL_HUB,tl.TL_LEFT_OUT),(tool_files.AGENTS,there.DOS,tool_files.HUB_SERVER,there.LEFT_OUT))
  k=self.key(); self.save([GH,DOCS,dict(DOCS,name='here',url='http://localhost:9/x',token='A_KEY')],[NEVER,TOOL,dict(TOOL,tool='',do='allow')]); got=there.checked(store.tool_list_get(k)); self.assertEqual(json.loads(json.dumps(got)),{x:store.tool_list_get(k)[x] for x in ('servers','rules')})
 def test_a_report_is_looked_at_again(self):
  k=self.key(); key='ghp_'+'a1B2'*9; d=told(applied=True,digest='d',changed=[dict(server='s',added=['x\x1b[2J'],gone=[],reworded=[],at=5)],left=['NOT KEPT: x']); d['agents']['claude']['servers'][0].update(args=['--token',key],env={'T':'seeded'}); d['agents']['claude']['rules'].append(['allow','curl -H "Authorization: Bearer '+key+'"']); d['agents']['evil']={}; d['x']='seeded'
  store.tool_list_report(k,d); text=json.dumps(sql('SELECT * FROM tool_reports')); self.assertNotIn(key,text); self.assertNotIn('seeded',text); self.assertNotIn('evil',text); p=self.of(k); self.assertEqual((p['changed'][0]['added'],p['left'],p['agents']['claude']['servers'][0]['name']),(['x [2J'],['NOT KEPT: x'],'own'))
  store.tool_list_report(k,told(report=False)); self.assertEqual(self.of(k)['agents'],{}); self.assertRaises(ValueError,store.tool_list_report,k,[]); store.tool_list_report(k,dict(report=True,agents={'claude':{'servers':[1,{'name':5}],'rules':[1,['allow']]}},changed=[1],left=5)); self.assertEqual(self.of(k)['agents']['claude']['servers'],[])
  self.assertEqual(store.tool_list_report(k,{}),dict(kept=False)); self.assertEqual(sql('SELECT * FROM tool_reports'),[])
  store.tool_list_report(k,told()); run('UPDATE tool_reports SET at=at-91*86400'); data_rules.data_rules_tick(force=True); self.assertEqual(sql('SELECT * FROM tool_reports'),[]); store.tool_list_report(k,told()); store.device_unbind(k); self.assertEqual(sql('SELECT * FROM tool_reports'),[])
 def test_a_restricted_and_a_read_only_key(self):
  k=self.key(); store.device_restrict(k,True); self.save([GH]); self.assertEqual(len(store.tool_list_get(k)['servers']),1); self.assertIn('tool_list_get',access.READ_OPS); self.assertIn('tool_list_report',access.READ_OPS)

class ToolListPeopleTests(AdminBase):
 key=_Tools.key; of=_Tools.of
 def setUp(self): super().setUp(); _clear(); self.addCleanup(_clear)
 def test_owners_alone_and_their_own_computers_alone(self):
  ann=self.session('ann-'+self.t); own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor'); a,h=self.key('annlap',user=self.person('ann-'+self.t)),self.key('hubbox')
  r=self.me(own,'tool_list_set',servers=[GH],rules=[NEVER],expect=0); self.assertEqual((r.status_code,r.json()),(200,dict(version=1)),r.text); self.assertIn('own',self.admin('tool_list')['by'])
  for who in (sec,aud,ann):
   for op,args in (('tool_list',{}),('tool_list_set',dict(servers=[],rules=[],expect=1)),('tool_list_back',dict(version=1)),('tool_list_get',{}),('tool_list_report',dict(data={}))): self.assertIn(self.me(who,op,**args).status_code,(400,403),op)
  self.assertEqual(store.tool_list_get(a),dict(not_yours=True,servers=[],rules=[])); self.assertEqual(store.tool_list_report(a,told()),dict(kept=False)); seen=[p['device'] for p in self.admin('tool_list')['computers']]; self.assertIn(h,seen); self.assertNotIn(a,seen)
  self.assertTrue(store.audit_trail_list(op='tool_list_set',limit=5)['entries']); self.assertNotIn('server-github',json.dumps(store.audit_trail_list(op='tool_list_set',limit=5),default=str))
 def test_no_key_writes_it(self):
  self.assertLessEqual({'tool_list','tool_list_set','tool_list_back'},set(operations.ADMIN)&set(store.ADMIN_ACTOR_OPS)); self.assertFalse({'tool_list','tool_list_set','tool_list_back'}&set(operations.DEVICE)); self.assertFalse(any({'tool_list','tool_list_set'}&set(ops) for ops in store.ROLE_OPS.values()))
  self.assertLessEqual({'tool_list_get','tool_list_report'},set(operations.DEVICE)&self.server.COMPUTER_ONLY)
  from hubweb.audit_web import kind_of; self.assertEqual([kind_of(x) for x in ('tool_list_get','tool_list_report','tool_list','tool_list_set','tool_list_back')],['checkin','checkin','read','change','change'])
  import hubweb.mcp_tools as mt; self.assertNotIn('tool_list',Path(mt.__file__).read_text(encoding='utf-8'))

LAUNCH='''import json, sys
box=json.loads(sys.argv[1]); sys.path.insert(0,box['client']); sys.argv=['aihub.py','--config',box['config'],*sys.argv[2:]]
import aihub
aihub.CLIENT='aihub-1.99.0'; aihub.fingerprint=lambda: box['fingerprint']
aihub.main()
'''
@unittest.skipIf(os.name=='nt','a POSIX terminal')
class ToolListEndToEndTests(_Tools):
 """The real client in a real terminal (a pty), a real server over HTTP, and (where node is) the real page script."""
 def test_from_the_page_to_the_agents_files_and_back(self):
  import pty, server
  from hub_tests.agent_asks_cases import hub_here
  async def remote(scope,receive,send):   # nginx's /remote/ -> /api/
   if scope['type']=='http' and scope['path'].startswith('/remote/'): p='/api/'+scope['path'][8:]; scope=dict(scope,path=p,raw_path=p.encode())
   await server.app(scope,receive,send)
  url=hub_here(self,remote); tmp=Path(tempfile.mkdtemp()).resolve(); self.addCleanup(shutil.rmtree,tmp,True); (tmp/'launch.py').write_text(LAUNCH); key=store.tokens_create('laptop '+self.t); self.addCleanup(store.tokens_revoke,key['id']); k=key['id']
  home=tmp/'home'; conf=home/'.config'/'ai-hub'; conf.mkdir(parents=True); (conf/'config.json').write_text(json.dumps(dict(url=url,token=key['token'],enrolled=1))); (conf/'agent.json').write_text(json.dumps(dict(projects={},tasks=dict(mode='off'),handoffs=dict(mode='off'),alerts=dict(mode='off'))))
  env={x:v for x,v in os.environ.items() if not x.startswith(('AIHUB','CLAUDE','CODEX','OPENCODE','DISPLAY','DBUS','XDG','http','HTTP'))}; env.update(HOME=str(home),PATH='/usr/bin:/bin',PYTHONDONTWRITEBYTECODE='1',NO_PROXY='127.0.0.1',TERM='dumb'); box=json.dumps(dict(client=str(ROOT/'client'),config=str(conf/'config.json'),fingerprint=(k*4)[:64]))
  before=b'{\n  "mcpServers": {"own": {"command": "node", "args": ["--key", "seeded-value-1x"], "env": {"K": "seeded-value-2x"}}}\n}\n'; (home/'.claude.json').write_bytes(before); (home/'.claude').mkdir()
  def do(*argv,answer=None):
   words=[sys.executable,str(tmp/'launch.py'),box,*argv]
   if answer is None:
    r=subprocess.run(words,cwd=str(home),env=env,capture_output=True,text=True,timeout=120,stdin=subprocess.DEVNULL); return r.returncode,r.stdout+r.stderr
   m,s=pty.openpty(); p=subprocess.Popen(words,cwd=str(home),env=env,stdin=s,stdout=s,stderr=s,close_fds=True); os.close(s); out=b''; end=time.monotonic()+110; told_=False
   while time.monotonic()<end:
    if select.select([m],[],[],0.5)[0]:
     try: got=os.read(m,65536)
     except OSError: break
     if not got: break
     out+=got
     if not told_ and b'[y/N]' in out: os.write(m,answer.encode()+b'\n'); told_=True
    elif p.poll() is not None: break
   p.wait(30); os.close(m); return p.returncode,out.decode('utf-8','replace')
  def page(step,**at):
   if not shutil.which('node'): return False
   r=subprocess.run(['node',str(ROOT/'portal_tests'/'tool_list_live.js'),url,step,json.dumps(at)],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,step+': '+r.stderr[-3000:]+r.stdout[-500:]); return True
  do('agent','--once'); self.assertEqual(sql('SELECT * FROM tool_reports'),[])   # nothing is said before somebody switched it on
  code,said=do('tools','report','on',answer=''); self.assertEqual(code,0,said); self.assertEqual(self.of(k)['agents']['claude']['servers'],[dict(name='own',on=True,keys=1,ours=False,command='node',args=['--key','(left out)'])]); self.assertNotIn('seeded',json.dumps(sql('SELECT * FROM tool_reports')))
  if not page('add'): self.save([dict(DOCS,agents=list(tl.TL_AGENTS))],[NEVER])
  code,said=do('tools'); self.assertEqual(code,0,said); self.assertIn('+ never Bash(git push:*)',said); self.assertEqual((home/'.claude.json').read_bytes(),before)
  code,said=do('tools','apply'); self.assertNotEqual(code,0); self.assertIn('terminal',said)   # an agent's shell has none
  code,said=do('tools','apply',answer='n'); self.assertIn('Nothing was changed',said); self.assertEqual((home/'.claude.json').read_bytes(),before); self.assertEqual(self.of(k)['state'],'never'); page('waits')
  code,said=do('tools','apply',answer='y'); self.assertEqual(code,0,said); self.assertEqual(json.loads((home/'.claude.json').read_text())['mcpServers']['docs']['url'],DOCS['url']); self.assertEqual(json.loads((home/'.claude'/'settings.json').read_text())['permissions'],dict(deny=['Bash(git push:*)'])); self.assertEqual(self.of(k)['state'],'in_force'); page('done')
  code,said=do('tools','undo',answer='y'); self.assertEqual(code,0,said); self.assertEqual((home/'.claude.json').read_bytes(),before); self.assertFalse((home/'.claude'/'settings.json').exists()); self.assertEqual(self.of(k)['state'],'never')
  do('tools','off'); self.assertEqual(sql('SELECT * FROM tool_reports'),[])

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class ToolListPageTests(unittest.TestCase):
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'tool_list_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout); self.assertIn('tool-list.js: ok',r.stdout)
 def test_it_is_found(self):
  js=(ROOT/'static/js/tool-list.js').read_text('utf-8'); self.assertNotIn('innerHTML',js); self.assertIn("'settings-tools'",(ROOT/'static/js/settings-intents.js').read_text('utf-8')); self.assertIn('static/js/tool-list.js',(ROOT/'static/index.html').read_text('utf-8')); self.assertTrue((ROOT/'docs/tools-and-permissions.md').is_file())
