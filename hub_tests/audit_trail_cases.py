"""The audit trail (hub 1.40.0; hubstore/audit_trail.py and hubweb/audit_web.py): every change and every refused call with the person, key,
agent session and address; the chain that shows tampering; filters, search, paging, export; retention; forwarding to syslog and a webhook; and
what each way into the hub (RPC, MCP, sign-in pages, the Guard) records and leaves out."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import csv, inspect, io, json, types
import anyio
from hubstore import audit_trail as at
from hubweb import audit_web
__all__=['AuditTrailStore','AuditTrailForwarding','AuditTrailWeb','AuditTrailPortal','AuditTrailMcpTests']

def entries(**filters): return store.audit_trail_list(limit=500,**filters)['entries']
def row(id):
 with store.connect() as c: return dict(c.execute('SELECT * FROM audit_trail WHERE id=?',(id,)).fetchone())

class AuditTrailStore(unittest.TestCase):
 def test_each_entry_chains_onto_the_one_before(self):
  t=tag(); ids=[store.audit_trail_record('chain_test',target=f'{t}-{i}',key='web',address='192.0.2.1') for i in range(3)]
  self.assertEqual(ids,[ids[0],ids[0]+1,ids[0]+2])
  self.assertEqual(row(ids[1])['prev'],row(ids[0])['hash']); self.assertEqual(row(ids[2])['prev'],row(ids[1])['hash'])
  v=store.audit_trail_verify(); self.assertTrue(v['ok'],v); self.assertEqual(v['head']['id'],ids[2]); self.assertEqual(v['head']['hash'],row(ids[2])['hash'])
 def test_a_changed_or_removed_entry_breaks_the_chain(self):
  t=tag(); ids=[store.audit_trail_record('tamper_test',target=f'{t}-{i}',key='web') for i in range(3)]
  kept=row(ids[1])
  with store.connect() as c: c.execute("UPDATE audit_trail SET target='someone else' WHERE id=?",(ids[1],))
  v=store.audit_trail_verify(); self.assertFalse(v['ok']); self.assertEqual(v['problem']['id'],ids[1]); self.assertIn('changed',v['problem']['why'])
  with store.connect() as c: c.execute('UPDATE audit_trail SET target=? WHERE id=?',(kept['target'],ids[1]))
  self.assertTrue(store.audit_trail_verify()['ok'])
  with store.connect() as c: c.execute('DELETE FROM audit_trail WHERE id=?',(ids[1],))
  v=store.audit_trail_verify(); self.assertFalse(v['ok']); self.assertEqual(v['problem']['id'],ids[2]); self.assertIn(f'entry {ids[1]} is missing',v['problem']['why'])
  with store.connect() as c:   # a rebuilt entry with a new hash still does not fit the next one
   c.execute(f'INSERT INTO audit_trail({",".join(kept)}) VALUES({",".join("?"*len(kept))})',[*{**kept,'hash':'0'*64}.values()])
  v=store.audit_trail_verify(); self.assertFalse(v['ok']); self.assertEqual(v['problem']['id'],ids[1])
  with store.connect() as c: c.execute('UPDATE audit_trail SET hash=? WHERE id=?',(kept['hash'],ids[1]))
  self.assertTrue(store.audit_trail_verify()['ok'])
 def test_each_entry_names_the_key_person_and_computer_as_they_were(self):
  label='audit-key-'+tag(); k=store.tokens_create(label)
  with store.connect() as c: c.execute("UPDATE tokens SET info=? WHERE id=?",(json.dumps({'hostname':'lab-pc','agent':'Claude Code'}),k['id']))
  store.audit_trail_record('who_test',key=k['id'],session='s-1',address='198.51.100.4')
  e=entries(who=k['id'])[0]
  self.assertEqual((e['key_label'],e['person'],e['computer'],e['agent'],e['session'],e['address']),(label,'Owner','lab-pc','Claude Code','s-1','198.51.100.4'))
  store.audit_trail_record('who_test',key='web'); e=entries(op='who_test',who='web')[0]
  self.assertEqual((e['key_label'],e['person']),('Portal','Owner'))
  gone='gone'+tag(); store.audit_trail_record('who_test',key=gone); self.assertEqual(entries(who=gone)[0]['key_label'],'Removed key')
  store.tokens_revoke(k['id'])
  self.assertEqual(entries(who=k['id'])[-1]['key_label'],label)   # the entry keeps the name the key had
 def test_filters_search_and_paging(self):
  t='find'+tag()
  ids=[store.audit_trail_record('page_test',target=f'{t} item {i}',key='web',outcome='refused' if i%2 else 'ok',kind='read' if i==4 else 'change',address=f'203.0.113.{i}') for i in range(5)]
  got=entries(q=t); self.assertEqual([e['id'] for e in got],ids[::-1])
  first=store.audit_trail_list(q=t,limit=2); self.assertEqual([e['id'] for e in first['entries']],[ids[4],ids[3]]); self.assertTrue(first['more'])
  older=store.audit_trail_list(q=t,limit=2,before_id=ids[3]); self.assertEqual([e['id'] for e in older['entries']],[ids[2],ids[1]])
  self.assertEqual([e['id'] for e in store.audit_trail_list(q=t,after_id=ids[1])['entries']],ids[2:])   # the live feed: oldest first
  self.assertEqual([e['id'] for e in entries(q=t,outcome='refused')],[ids[3],ids[1]])
  self.assertEqual([e['id'] for e in entries(q=t,kind='read')],[ids[4]])
  self.assertEqual([e['id'] for e in entries(q=t,who='203.0.113.2')],[ids[2]])
  self.assertEqual(entries(q=t,since=time.time()+60),[])
  self.assertEqual(entries(q=t.upper()[:3]+'%'+t[3:]),[])   # % and _ are matched as themselves
  for bad in (dict(outcome='maybe'),dict(kind='odd'),dict(limit=0),dict(limit=501),dict(since='yesterday'),dict(q='x'*201)):
   with self.assertRaises(ValueError,msg=bad): store.audit_trail_list(**bad)
 def test_export_as_csv_or_json(self):
  t='export'+tag()
  for i,target in enumerate(('=HYPERLINK("http://example.invalid")',f'{t} plain','+1 and -2','@sum')):
   store.audit_trail_record('export_test',target=target,key='web',detail={'tag':t,'n':i})
  out=store.audit_trail_export('csv',op='export_test',q=t); self.assertEqual(out['mime'],'text/csv'); self.assertTrue(out['filename'].endswith('.csv'))
  rows=list(csv.DictReader(io.StringIO(out['content']))); self.assertEqual(len(rows),out['count'])
  mine=[r for r in rows if t in r['detail']]
  self.assertEqual([r['target'] for r in mine],["'=HYPERLINK(\"http://example.invalid\")",f'{t} plain',"'+1 and -2","'@sum"])   # never a formula in a spreadsheet
  self.assertEqual(len(mine[0]['hash']),64); self.assertTrue(mine[0]['time'].endswith('Z'))
  j=json.loads(store.audit_trail_export('json',q=t)['content'])
  self.assertEqual([e['detail']['n'] for e in j['entries']],[0,1,2,3]); self.assertEqual(j['filters'],{'q':t})
  self.assertEqual(j['entries'][1]['prev'],j['entries'][0]['hash'])
  cut=store.audit_trail_export('json',q=t,limit=2); self.assertTrue(cut['truncated']); self.assertEqual([e['detail']['n'] for e in json.loads(cut['content'])['entries']],[2,3])
  with self.assertRaises(ValueError): store.audit_trail_export('xml')
 def test_details_and_fields_are_kept_short(self):
  i=store.audit_trail_record('long_test',target='t'*5000,detail={'list':['x'*100]*100})
  e=row(i); self.assertLessEqual(len(e['target']),200); self.assertLessEqual(len(e['detail']),2000); self.assertIn('cut',json.loads(e['detail']))
  for bad in (dict(outcome='done'),dict(kind='other')):
   with self.assertRaises(ValueError): store.audit_trail_record('bad',**bad)
 def test_old_entries_go_and_the_chain_starts_from_the_last_one_removed(self):
  store.audit_trail_record('prune_test',target='old')
  last=store.audit_trail_list(limit=1)['entries'][0]['id']
  gone=store.audit_trail_prune(now=time.time()+400*86400)   # every entry is older than the kept days
  self.assertGreaterEqual(gone,1); self.assertEqual(entries(),[])
  v=store.audit_trail_verify(); self.assertTrue(v['ok']); self.assertEqual((v['checked'],v['anchor']['id']),(0,last))
  new=store.audit_trail_record('prune_test',target='after'); self.assertEqual(new,last+1)
  self.assertEqual(row(new)['prev'],v['anchor']['hash'])
  v=store.audit_trail_verify(); self.assertTrue(v['ok']); self.assertEqual(v['checked'],1)
  for i in range(4): store.audit_trail_record('prune_test',target=f'count {i}')
  with unittest.mock.patch.object(at,'_at_settings',lambda c:dict(at.AT_DEFAULTS,max_rows=2)):
   self.assertEqual(store.audit_trail_prune(),3)
  self.assertEqual([e['target'] for e in entries()],['count 3','count 2']); self.assertTrue(store.audit_trail_verify()['ok'])
 def test_the_older_portal_log_is_copied_in_once(self):
  t='legacy'+tag(); store.audit_record('tokens_create',t)
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='audit_trail_imported'")
  self.assertGreaterEqual(at._at_import_legacy(),1); self.assertEqual(at._at_import_legacy(),0)
  e=entries(q=t)[0]; self.assertEqual((e['op'],e['key_label'],e['via']),('tokens_create','Portal','earlier log'))
  self.assertTrue(store.audit_trail_verify()['ok'])
 def test_settings_are_checked_and_the_webhook_header_is_not_shown(self):
  try:
   s=store.audit_trail_settings_set(reads='on',keep_days=30,max_rows=20000,webhook={'url':'https://siem.example/in?x=1','header':'Authorization: Splunk abcd1234'},
    syslog={'host':'logs.example','port':6514,'protocol':'tcp'})
   self.assertEqual({k:s['settings'][k] for k in ('reads','keep_days','max_rows')},dict(reads='on',keep_days=30,max_rows=20000))
   self.assertEqual(s['settings']['webhook'],{'url':'https://siem.example/in…','header':'Authorization: …1234'}); self.assertNotIn('abcd1234',json.dumps(s))
   self.assertEqual(s['settings']['syslog'],{'host':'logs.example','port':6514,'protocol':'tcp'}); self.assertTrue(s['reads_now'])
   store.audit_trail_settings_set(webhook={'url':'https://siem.example/in?x=1'})   # the same address again keeps the saved header
   with store.connect() as c: self.assertEqual(at._at_settings(c)['webhook']['header'],'Authorization: Splunk abcd1234')
   for bad in (dict(reads='sometimes'),dict(keep_days=0),dict(keep_days=True),dict(max_rows=10),dict(webhook={'url':'http://siem.example/in'}),
               dict(webhook={'url':'https://user:pw@siem.example/in'}),dict(webhook={'url':'https://siem.example/in','header':'no colon'}),
               dict(webhook={'url':'https://siem.example/in','header':'X-A: b\nX-B: c'}),dict(syslog={'host':'logs example','port':514}),
               dict(syslog={'host':'logs.example','port':70000}),dict(syslog={'host':'logs.example','protocol':'sctp'})):
    with self.assertRaises(ValueError,msg=bad): store.audit_trail_settings_set(**bad)
   s=store.audit_trail_settings_set(webhook=False,syslog=False); self.assertEqual((s['settings']['webhook'],s['settings']['syslog'],s['forward']),(None,None,{}))
  finally: store.audit_trail_settings_set(reads='auto',keep_days=365,max_rows=500000,webhook=False,syslog=False)
 def test_reads_follow_the_hub_mode_when_left_on_auto(self):
  store.audit_trail_settings_set(reads='auto')
  with unittest.mock.patch.object(at,'_multi_user',lambda c:False): self.assertFalse(store.audit_trail_reads_on())
  with unittest.mock.patch.object(at,'_multi_user',lambda c:True): self.assertTrue(store.audit_trail_reads_on())
  try:
   store.audit_trail_settings_set(reads='off')
   with unittest.mock.patch.object(at,'_multi_user',lambda c:True): self.assertFalse(store.audit_trail_reads_on())
  finally: store.audit_trail_settings_set(reads='auto')
 def test_a_presented_key_is_found_even_when_it_no_longer_works(self):
  k=store.tokens_create('audit-expired-'+tag()); store.key_policy(k['id'],False,True,time.time()-1)
  self.assertEqual(store.token_auth(k['token'])[1],401); self.assertEqual(store.audit_trail_key_of(k['token']),k['id'])
  self.assertEqual(store.audit_trail_key_of('aih_unknown'+tag()),''); self.assertEqual(store.audit_trail_key_of(None),'')

class AuditTrailForwarding(unittest.TestCase):
 def setUp(self):
  self.lines=[]; self.posts=[]; self.status=200
  def post(url,data,headers): self.posts.append((url,json.loads(data),headers)); return self.status
  self.patches=[unittest.mock.patch.object(at,'_at_send_syslog',lambda target,lines:self.lines.extend(lines)),unittest.mock.patch.object(at,'_at_post',post)]
  for p in self.patches: p.start()
 def tearDown(self):
  for p in self.patches: p.stop()
  store.audit_trail_settings_set(syslog=False,webhook=False)
 def test_new_entries_go_to_syslog_and_the_webhook_and_a_failure_waits(self):
  store.audit_trail_record('before_forwarding')
  store.audit_trail_settings_set(syslog={'host':'127.0.0.1','port':5514,'protocol':'udp'},webhook={'url':'https://siem.example/in','header':'X-Token: abc12345'})
  t=tag(); [store.audit_trail_record('forward_test',target=f'{t} {i}',outcome='refused' if i==2 else 'ok') for i in range(3)]
  now=time.time(); self.assertEqual(at.audit_trail_forward_tick(now),{'syslog':3,'webhook':3})   # only what came after the setup
  self.assertTrue(self.lines[0].startswith(b'<110>1 ')); self.assertTrue(self.lines[2].startswith(b'<108>1 '))   # facility 13: info, then warning for a refusal
  msg=json.loads(self.lines[0].split(b' - audit - ',1)[1]); self.assertEqual((msg['op'],msg['target']),('forward_test',f'{t} 0')); self.assertEqual(len(msg['hash']),64)
  url,body,headers=self.posts[0]; self.assertEqual((url,headers,body['source']),('https://siem.example/in',{'X-Token':'abc12345'},'aihub'))
  self.assertEqual([e['target'] for e in body['entries']],[f'{t} {i}' for i in range(3)])
  self.assertEqual(at.audit_trail_forward_tick(now),{})   # nothing new
  self.status=503; store.audit_trail_record('forward_test',target=f'{t} later')
  out=at.audit_trail_forward_tick(now); self.assertEqual(out['syslog'],1); self.assertIn('503',out['webhook'])
  fw=store.audit_trail_settings()['forward']['webhook']; self.assertEqual(fw['failures'],1); self.assertIn('503',fw['last_error'])
  self.assertEqual(at.audit_trail_forward_tick(now+1),{})   # waits before the next try
  self.status=200; self.assertEqual(at.audit_trail_forward_tick(now+700),{'webhook':1})
  self.assertEqual(self.posts[-1][1]['entries'][0]['target'],f'{t} later'); self.assertEqual(store.audit_trail_settings()['forward']['webhook']['failures'],0)
 def test_a_test_send_and_no_destination(self):
  with self.assertRaisesRegex(ValueError,'No syslog server or webhook'): store.audit_trail_forward_test()
  store.audit_trail_settings_set(webhook={'url':'https://siem.example/in'})
  self.assertEqual(store.audit_trail_forward_test(),{'webhook':'sent'}); self.assertEqual(self.posts[0][1]['entries'][0]['op'],'audit_trail_test')
  self.status=401; self.assertIn('401',store.audit_trail_forward_test()['webhook'])

class AuditTrailWeb(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def setUp(self):
  audit_web.forget(); self.label='audit-web-'+tag(); k=store.tokens_create(self.label); self.key=k['id']; self.token=k['token']
 def tearDown(self): store.audit_trail_settings_set(reads='auto'); audit_web.forget()
 def rpc(self,op,token=None,ip='203.0.113.9',**args):
  return self.http.post('/api/rpc',json={'op':op,'args':args},headers={'Authorization':'Bearer '+(token or self.token),'X-Real-IP':ip})
 def admin(self,op,**args):
  r=self.http.post('/api/rpc',json={'op':op,'args':args},headers=self.web); self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_a_change_by_a_key_names_the_key_and_the_address(self):
  name='audit project '+tag(); r=self.rpc('create_project',name=name); self.assertEqual(r.status_code,200,r.text)
  e=entries(who=self.key,op='create_project')[0]
  self.assertEqual((e['outcome'],e['kind'],e['key_label'],e['person'],e['address'],e['via'],e['target']),('ok','change',self.label,'Owner','203.0.113.9','rpc',name))
  self.assertEqual(e['detail']['id'],r.json()['id'])
 def test_a_save_keeps_file_names_and_session_but_never_contents(self):
  p=store.create_project('audit save '+tag())['id']; secret='never-stored-'+tag()
  r=self.rpc('checkpoint',project_id=p,base_revision=0,summary='first',files={'notes/plan.md':enc(secret)},session='sess-'+tag(),prompt=secret)
  self.assertEqual(r.status_code,200,r.text)
  e=entries(who=self.key,op='checkpoint',project=p)[0]
  self.assertEqual(e['detail']['files'],{'count':1,'first':['notes/plan.md']}); self.assertEqual(e['detail']['revision'],1); self.assertTrue(e['session'].startswith('sess-'))
  self.rpc('memory_save',project_id=p,name='m',body=secret)
  self.assertNotIn(secret,json.dumps(entries(who=self.key))); self.assertNotIn(self.token,json.dumps(entries(who=self.key)))
  self.assertNotIn(secret,store.audit_trail_export('json',who=self.key)['content'])
 def test_a_refused_call_is_recorded_with_why(self):
  store.key_policy(self.key,True,False)
  self.assertEqual(self.rpc('create_project',name='blocked '+tag()).status_code,403)
  e=entries(who=self.key)[0]; self.assertEqual(e['outcome'],'refused'); self.assertTrue(e['detail'].get('why'))
 def test_reads_by_keys_only_when_turned_on_and_once_in_a_while(self):
  store.audit_trail_settings_set(reads='off'); audit_web.forget()
  self.assertEqual(self.rpc('list_projects').status_code,200); self.assertEqual(entries(who=self.key,op='list_projects'),[])
  store.audit_trail_settings_set(reads='on'); audit_web.forget()
  self.rpc('list_projects'); self.rpc('list_projects')
  got=entries(who=self.key,op='list_projects'); self.assertEqual(len(got),1); self.assertEqual(got[0]['kind'],'read')
 def test_check_ins_and_portal_reads_are_left_out(self):
  store.audit_trail_settings_set(reads='on'); audit_web.forget()
  self.assertEqual(self.rpc('hub_status').status_code,200); self.assertEqual(entries(who=self.key,op='hub_status'),[])
  before=store.audit_trail_list(limit=1)['head']; self.admin('list_projects')
  self.assertEqual([e for e in entries(after_id=before) if e['op']=='list_projects'],[])
  name='portal project '+tag(); self.admin('create_project',name=name)
  e=entries(q=name,op='create_project')[0]; self.assertEqual((e['key'],e['key_label'],e['person']),('web','Portal','Owner'))
 def test_an_unknown_key_is_recorded_without_the_key(self):
  bogus='aih_bogus'+tag()
  self.assertEqual(self.rpc('list_projects',token=bogus,ip='198.51.100.77').status_code,401)
  e=entries(who='198.51.100.77')[0]
  self.assertEqual((e['op'],e['outcome'],e['kind'],e['key_label'],e['target']),('key_check','refused','sign-in','Unknown or expired key','/api/rpc'))
  self.assertNotIn(bogus,json.dumps(e))
  store.key_policy(self.key,False,True,time.time()-1)   # an expired key is named
  self.assertEqual(self.rpc('list_projects',ip='198.51.100.78').status_code,401); self.assertEqual(entries(who='198.51.100.78')[0]['key'],self.key)
 def test_refused_calls_from_one_address_are_capped_and_counted(self):
  ip='198.51.100.'+str(100+int(tag(),16)%100)
  with unittest.mock.patch.object(audit_web,'REFUSED_PER_MINUTE',3):
   for _ in range(7): self.rpc('list_projects',token='aih_nope',ip=ip)
  self.assertEqual(len(entries(who=ip)),3)
  audit_web.flush_left_out(time.time()+61)
  e=entries(who=ip,op='refused_calls_left_out')[0]; self.assertEqual(e['detail']['count'],4); self.assertEqual(e['outcome'],'refused')
 def test_a_path_a_key_may_not_use_is_recorded(self):
  r=self.http.get('/api/project/x/1/zip',headers={'Authorization':'Bearer '+self.token,'X-Real-IP':'192.0.2.50'}); self.assertEqual(r.status_code,403)
  e=entries(who='192.0.2.50')[0]; self.assertEqual((e['op'],e['outcome'],e['key']),('request_refused','refused',self.key))
 def test_the_trail_is_the_owners_alone(self):
  self.assertEqual(self.rpc('audit_trail_list').status_code,400)
  s=self.admin('audit_trail_settings'); self.assertIsInstance(s['not_written'],int); self.assertIn('head',s)
  out=self.admin('audit_trail_export',format='json',who=self.key); self.assertEqual(json.loads(out['content'])['filters'],{'who':self.key})
  self.assertEqual(entries(op='audit_trail_export')[0]['key'],'web')   # an export is itself recorded
  self.assertTrue(self.admin('audit_trail_verify')['ok'])
 def test_a_connector_registration_is_recorded(self):
  name='Audit app '+tag()
  r=self.http.post('/oauth/register',json=dict(client_name=name,redirect_uris=['https://claude.ai/api/mcp/auth_callback']),headers={'X-Real-IP':'192.0.2.60'})
  self.assertIn(r.status_code,(201,403))
  e=entries(who='192.0.2.60')[0]; self.assertEqual((e['op'],e['kind'],e['target']),('app_register','sign-in',name))
  self.assertEqual(e['outcome'],'ok' if r.status_code==201 else 'refused')

 # MCP tools are wrapped at registration; the wrapper is tested directly (the live MCP server is covered by EndToEnd).
 def ctx(self,address='192.0.2.70'):
  call=audit_web.Call({'client':(address,1234),'headers':[]}); call.key=self.key
  return types.SimpleNamespace(request_context=types.SimpleNamespace(request=types.SimpleNamespace(scope={'aihub_call':call})))
 def test_mcp_tools_record_their_calls(self):
  import typing
  from mcp.server.fastmcp import Context
  def probe_save(project_id: str,summary: str='',session: str=''):
   if summary=='no': raise store.Forbidden('This key may not change that project')
   return {'revision':7}
  tool=audit_web.audited(probe_save,'probe_save'); p='proj-'+tag()
  self.assertEqual(typing.get_type_hints(tool)['ctx'],Context)   # FastMCP finds the request context by this annotation
  self.assertEqual(list(inspect.signature(tool).parameters),['project_id','summary','session','ctx'])
  self.assertEqual(tool(p,summary='yes',session='agent-s1',ctx=self.ctx()),{'revision':7})
  e=entries(project=p)[0]
  self.assertEqual((e['op'],e['via'],e['session'],e['address'],e['key'],e['detail']['revision']),('probe_save','mcp','agent-s1','192.0.2.70',self.key,7))
  with self.assertRaises(store.Forbidden): tool(p,summary='no',ctx=self.ctx())
  self.assertEqual(entries(project=p)[0]['outcome'],'refused')
  self.assertEqual(tool(p),{'revision':7})   # no request (a direct call): nothing to record, and nothing breaks
  async def probe_async(project_id: str,ctx: Context=None): return {'id':project_id}
  atool=audit_web.audited(probe_async,'probe_async'); q='proj-'+tag()
  self.assertEqual(anyio.run(lambda:atool(q,ctx=self.ctx())),{'id':q}); self.assertEqual(entries(project=q)[0]['op'],'probe_async')
  self.assertTrue(getattr(self.server.mcp,'_aihub_audited',False))
 def test_what_an_operation_becomes(self):
  self.assertEqual(audit_web.kind_of('checkpoint'),'change'); self.assertEqual(audit_web.kind_of('checkpoint',{'dry_run':True}),'read')
  self.assertEqual(audit_web.kind_of('tasks_claim'),'checkin'); self.assertEqual(audit_web.kind_of('get_project'),'read'); self.assertEqual(audit_web.kind_of('key_check'),'sign-in')
  target,project,session,agent,detail=audit_web.summary('handoff_prompt',{'project_id':'p1','to':'pc-2','prompt':'do it','password':'x','agent':'Codex','tags':list('abcdefg')},{'id':'h1','state':'waiting'})
  self.assertEqual((target,project,agent),('p1','p1','Codex')); self.assertNotIn('prompt',detail); self.assertNotIn('password',detail)
  self.assertEqual(detail['tags'],['a','b','c','d','e','and 2 more']); self.assertEqual((detail['id'],detail['state']),('h1','waiting'))

class AuditTrailPortal(unittest.TestCase):
 """Settings, Security shows the trail (static/js/audit.js): loaded before settings-page.js, which calls it when the tab opens."""
 def test_the_security_tab_shows_the_trail(self):
  import re
  root=Path(__file__).resolve().parents[1]; read=lambda n:(root/n).read_text(encoding='utf-8')
  html=read('static/index.html'); self.assertLess(html.index('static/js/audit.js'),html.index('static/js/settings-page.js'))
  self.assertIn("typeof auditTrailLoad==='function'?auditTrailLoad()",read('static/js/settings-page.js'))
  js=read('static/js/audit.js')
  for part in ("api('audit_trail_list',","api('audit_trail_settings')","api('audit_trail_settings_set',","api('audit_trail_export',","api('audit_trail_verify')",
               "api('audit_trail_forward_test')","after_id:auditTrailNow.newest","before_id:auditTrailNow.oldest","$('settings-audit')","$('audit-list')"):
   self.assertIn(part,js)
  names=re.findall(r'^(?:async\s+)?(?:const|let|var|class|function\*?)\s+([A-Za-z_$][\w$]*)',js,re.M)
  self.assertTrue(names); self.assertEqual([n for n in names if not n.startswith(('auditTrail','AUDIT_TRAIL'))],[])   # one global scope with every portal script
  self.assertNotIn('innerHTML',js)   # entries hold text other people wrote
  css=read('static/style.css'); self.assertIn('.audit-entry{',css); self.assertIn('.audit-filters,.audit-grid{',css)
  self.assertIn("'audit_trail_record'",read('portal_tests/layout_check.py'))

class AuditTrailMcpTests:
 """Copied onto EndToEnd (live server, test_hub.py): MCP tool calls are recorded with the tool's name, the key, the session and the address."""
 def test_mcp_calls_are_recorded(self):
  label='audit-mcp-'+tag(); k=store.tokens_create(label); h=self.mcp_headers(k['token']); name='mcp audit '+tag()
  made=self.call(h,'create_project',name=name); self.assertFalse(made.get('isError'),made)
  e=entries(who=k['id'],op='create_project')[0]
  self.assertEqual((e['via'],e['outcome'],e['key_label'],e['target'],e['address']),('mcp','ok',label,name,'127.0.0.1'))
  p=json.loads(made['content'][0]['text'])['id']; s='mcp-session-'+tag()
  self.call(h,'checkpoint',project_id=p,base_revision=0,summary='first',files={'a.txt':enc('hello')},session=s)
  e=entries(project=p,op='checkpoint')[0]; self.assertEqual((e['session'],e['detail']['files']['first']),(s,['a.txt']))
  other=store.create_project('mcp audit closed '+tag())['id']; store.device_restrict(k['id'])
  self.assertTrue(self.call(h,'get_project',project_id=other).get('isError'))
  e=entries(who=k['id'],project=other)[0]; self.assertEqual((e['op'],e['outcome'],e['via']),('get_project','refused','mcp'))
