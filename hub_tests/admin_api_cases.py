"""The admin API and the metrics endpoint (hub 1.65.0; hubstore/admin_api.py, hubweb/admin_api_web.py, hubweb/http_metrics.py, docs/admin-api.md):
scoped admin API keys (aia_...) that scripts use at /admin-api/v1, and /admin-api/v1/metrics for Prometheus or an OpenTelemetry Collector. A
one-person hub and a multi-user hub get different controls: on a multi-user hub only owners make keys, every key has an end date, the people
scope appears and a key acts like a narrower admin. Every call is in the audit trail as "Admin API: <key name>" via admin-api."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, time, unittest, unittest.mock
import store
from hubstore import admin_api as aa
from hubweb import admin_api_web, audit_web, http_metrics, operations, portal_login as portal, login_creds as lc
from hub_tests.admins_cases import AdminBase
from hub_tests.teamwork_users_cases import single
__all__=['AdminApiSingleTests','AdminApiMultiTests','AdminApiMetricsTests','AdminApiPartsTests']
BASE='/admin-api/v1'

def _forget():
 aa._AK_CACHE.clear(); aa._AK_CALLS.clear(); aa.API_CALL_COUNTS.clear(); aa._AK_METRICS['families']=None
 with store.connect() as c: c.execute('DELETE FROM admin_api_keys')

class _ApiMixin:
 def call(self,token,op,args=None,ip=None,**kw):
  h={'Authorization':'Bearer '+token,**({'X-Real-IP':ip} if ip else {})}
  return self.http.post(f'{BASE}/ops/{op}',content=json.dumps(args or {}),headers=h,**kw)
 def get(self,token,path,ip=None,**headers):
  return self.http.get(BASE+path,headers={'Authorization':'Bearer '+token,**({'X-Real-IP':ip} if ip else {}),**headers})
 def made(self,**args):
  args.setdefault('label','Script '+tag()); args.setdefault('scopes',['read'])
  return store.admin_api_create(**args)

class AdminApiSingleTests(_ApiMixin,unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
 def setUp(self):
  single(); _forget(); audit_web.forget(); self.t=tag(); self.addCleanup(_forget)
 def rpc(self,op,**args): return self.http.post('/api/rpc',json=dict(op=op,args=args),headers=self.web)

 def test_a_key_is_shown_once_and_only_its_hash_is_kept(self):
  r=self.rpc('admin_api_create',label='Nightly '+self.t,scopes=['read','metrics']); self.assertEqual(r.status_code,200,r.text); k=r.json()
  self.assertTrue(k['token'].startswith('aia_')); self.assertTrue(k['id'].startswith('ak_')); self.assertIsNone(k['expires'])   # a one-person hub: no end date unless asked
  listed=self.rpc('admin_api_list').json()
  self.assertNotIn(k['token'],json.dumps(listed)); self.assertEqual(listed['mode'],'single'); self.assertFalse(listed['end_date_required'])
  self.assertEqual([s['id'] for s in listed['scopes']],['read','projects','keys','audit','metrics'])   # no people scope on a one-person hub
  with store.connect() as c: row=c.execute('SELECT * FROM admin_api_keys WHERE id=?',(k['id'],)).fetchone()
  self.assertNotIn(k['token'],json.dumps(dict(row))); self.assertEqual(row['hash'],aa._ak_hash(k['token']))
  me=self.get(k['token'],'/whoami'); self.assertEqual(me.status_code,200,me.text)
  self.assertEqual((me.json()['label'],me.json()['mode'],me.json()['version']),('Nightly '+self.t,'single',self.server_version()))
  self.assertEqual(me.headers['cache-control'],'no-store')
  # the same name twice, a bad scope, the people scope, too long a life
  for args,msg in ((dict(label='Nightly '+self.t,scopes=['read']),'with that name exists'),(dict(label='X'+self.t,scopes=['root']),'Unknown scope root'),
                   (dict(label='Y'+self.t,scopes=['people']),'more than one person'),(dict(label='Z'+self.t,scopes=['read'],days=731),'days: whole days from 1 to 730'),
                   (dict(label='W'+self.t,scopes=['read'],per_minute=601),'per_minute'),(dict(label='V'+self.t,scopes=[]),'scopes')):
   r=self.rpc('admin_api_create',**args); self.assertEqual(r.status_code,400,args); self.assertIn(msg,r.json()['error'])
  self.assertGreater(self.rpc('admin_api_create',label='Yearly '+self.t,scopes=['read'],days=730).json()['expires'],time.time()+729*86400)
 def server_version(self):
  import server; return server.VERSION

 def test_scopes_decide_what_a_key_may_call(self):
  read=self.made(scopes=['read'])['token']; proj=self.made(scopes=['projects'])['token']
  r=self.call(read,'list_projects'); self.assertEqual(r.status_code,200,r.text); self.assertIsInstance(r.json(),list)
  r=self.call(read,'create_project',dict(name='No '+self.t)); self.assertEqual(r.status_code,403); self.assertIn('does not have the projects scope',r.json()['error'])
  r=self.get(read,'/metrics'); self.assertEqual(r.status_code,403); self.assertIn('metrics scope',r.json()['error'])
  ops={o['op']:o['scope'] for o in self.get(read,'/ops').json()['ops']}
  self.assertEqual(set(ops),aa.API_SCOPE_OPS['read']&(set(operations.ADMIN)|set(operations.OPS))); self.assertNotIn('create_project',ops)
  r=self.call(proj,'create_project',dict(name='Scripted '+self.t)); self.assertEqual(r.status_code,200,r.text); pid=r.json()['id']
  self.assertIn(pid,{p['id'] for p in self.call(proj,'list_projects').json()})
  self.assertEqual(self.call(proj,'project_archive',dict(project_id=pid,archived=True)).status_code,200)
  # what no key ever reaches: files, the hub account's sign-in, the hub mode, roles, deletes, admin API keys themselves
  for op,args in (('read_file',dict(project_id=pid,path='a.txt')),('patch_files',dict(project_id=pid)),('get_project',dict(project_id=pid)),
                  ('admin_api_create',dict(label='x',scopes=['read'])),('hub_mode_set',dict(mode='multi')),('login_password_set',dict(password='x'*12)),
                  ('project_delete',dict(project_id=pid)),('admin_role_set',dict(user='u',role='owner')),('scim_token_create',dict(label='x'))):
   r=self.call(proj,op,args); self.assertEqual(r.status_code,403,op); self.assertIn('Not through an admin API key',r.json()['error'])
  r=self.call(proj,'no_such_op'); self.assertEqual(r.status_code,404)
  self.assertEqual(self.get(proj,'/nowhere').status_code,404)
  # arguments only the hub sets are refused
  for args in (dict(project_id=pid,auth='someone'),dict(project_id=pid,_actor={'role':'owner'})):
   r=self.call(proj,'project_members',args); self.assertEqual(r.status_code,400,args); self.assertIn('set by the hub',r.json()['error'])
  self.assertEqual(self.call(proj,'project_members',dict(project_id=pid)).status_code,200)
  # bodies: not JSON, not an object, too big
  self.assertEqual(self.http.post(f'{BASE}/ops/list_projects',content=b'{',headers={'Authorization':'Bearer '+proj}).status_code,400)
  self.assertEqual(self.http.post(f'{BASE}/ops/list_projects',content=b'[1]',headers={'Authorization':'Bearer '+proj}).status_code,400)
  self.assertEqual(self.http.post(f'{BASE}/ops/list_projects',content=b'{"a":"'+b'x'*(admin_api_web.BODY_MAX+10)+b'"}',headers={'Authorization':'Bearer '+proj}).status_code,413)

 def test_only_an_admin_api_key_opens_the_admin_api(self):
  k=self.made()
  for headers in ({},{'Authorization':'Bearer web-secret'},{'Authorization':'Bearer aia_nope'},{'Authorization':'Basic '+enc('a:b')},{'Authorization':'Bearer '+k['token']+'x'}):
   r=self.http.get(BASE+'/whoami',headers={'X-Real-IP':'10.9.8.7',**headers}); self.assertEqual(r.status_code,401,headers)
   self.assertIn('Bearer',r.headers.get('www-authenticate','')); self.assertIn('admin API key is required',r.json()['error'])
  device=store.tokens_create('Laptop '+self.t)['token']
  self.assertEqual(self.http.get(BASE+'/whoami',headers={'Authorization':'Bearer '+device}).status_code,401)   # a computer's key is no admin API key
  self.assertEqual(self.http.post('/api/rpc',json=dict(op='list_projects',args={}),headers={'Authorization':'Bearer '+k['token'],'X-AI-Request':'1'}).status_code,401)   # and an admin API key opens nothing else
  refused=[e for e in store.audit_trail_list(op='admin_api_key',limit=20)['entries'] if e['address']=='10.9.8.7']
  self.assertTrue(refused and all(e['outcome']=='refused' and e['kind']=='sign-in' for e in refused),refused)

 def test_end_dates_networks_and_calls_a_minute(self):
  k=self.made(networks=['203.0.113.0/24'],per_minute=3)
  r=self.get(k['token'],'/whoami',ip='198.51.100.9'); self.assertEqual(r.status_code,403); self.assertIn('may not be used from 198.51.100.9',r.json()['error'])
  self.assertEqual(self.get(k['token'],'/whoami',ip='203.0.113.5').status_code,200)
  self.assertEqual(self.get(k['token'],'/whoami',ip='203.0.113.5').status_code,200)
  self.assertEqual(self.get(k['token'],'/whoami',ip='203.0.113.6').status_code,200)   # the refused one above did not count
  r=self.get(k['token'],'/whoami',ip='203.0.113.5'); self.assertEqual(r.status_code,429); self.assertIn('3 calls a minute',r.json()['error']); self.assertTrue(1<=int(r.headers['retry-after'])<=60)
  self.assertEqual(aa.API_CALL_COUNTS.get((k['label'],'limited')),1)
  view=[x for x in store.admin_api_list()['keys'] if x['id']==k['id']][0]
  self.assertEqual(view['last_address'],'203.0.113.5'); self.assertTrue(view['last_used'])   # the newest address, even for a call over the limit
  # an end date that has passed
  e=self.made(days=5)
  with store.connect() as c: c.execute('UPDATE admin_api_keys SET expires=? WHERE id=?',(time.time()-60,e['id']))
  aa._AK_CACHE.clear()
  r=self.get(e['token'],'/whoami'); self.assertEqual(r.status_code,403); self.assertIn('ended on',r.json()['error'])
  self.assertEqual([x['state'] for x in store.admin_api_list()['keys'] if x['id']==e['id']],['expired'])
  ch=self.rpc('admin_api_set',id=e['id'],days=0).json(); self.assertTrue(ch['changed_now']); self.assertIsNone(ch['expires'])   # a one-person hub may lift it
  self.assertEqual(self.get(e['token'],'/whoami').status_code,200)

 def test_change_and_revoke_work_at_once(self):
  k=self.made(scopes=['read'])
  self.assertEqual(self.call(k['token'],'create_project',dict(name='Later '+self.t)).status_code,403)
  got=self.rpc('admin_api_set',id=k['id'],scopes=['read','projects'],label='Renamed '+self.t).json()
  self.assertEqual((got['scopes'],got['label'],got['changed_now']),(['read','projects'],'Renamed '+self.t,True))
  self.assertEqual(self.call(k['token'],'create_project',dict(name='Later '+self.t)).status_code,200)
  self.assertFalse(self.rpc('admin_api_set',id=k['id'],label='Renamed '+self.t).json()['changed_now'])
  self.assertEqual(self.rpc('admin_api_revoke',id=k['id']).json()['revoked'],True)
  self.assertEqual(self.get(k['token'],'/whoami').status_code,401)
  self.assertEqual(self.rpc('admin_api_revoke',id=k['id']).status_code,400)

 def test_every_call_is_in_the_audit_trail_as_the_key(self):
  k=self.made(label='IT '+self.t,scopes=['projects'])
  r=self.call(k['token'],'create_project',dict(name='Trail '+self.t),ip='192.0.2.44'); self.assertEqual(r.status_code,200,r.text)
  [e]=[e for e in store.audit_trail_list(op='create_project',limit=50)['entries'] if e['key']==k['id']]
  self.assertEqual((e['key_label'],e['via'],e['outcome'],e['address']),('Admin API: IT '+self.t,'admin-api','ok','192.0.2.44'))
  self.call(k['token'],'tokens_create',dict(label='Nope'),ip='192.0.2.44')
  [e]=[e for e in store.audit_trail_list(op='tokens_create',limit=50)['entries'] if e['key']==k['id']]
  self.assertEqual(e['outcome'],'refused'); self.assertIn('keys scope',e['detail']['why'])
  pid=r.json()['id']; self.assertEqual(self.call(k['token'],'project_archive',dict(project_id=pid,archived=True)).status_code,200)
  olds=[a for a in store.audit_list() if a['operation']=='project_archive' and a['actor']=='admin API key IT '+self.t]
  self.assertEqual([a['target'] for a in olds],[pid])   # and the older portal log names the key
  # a read through whoami or a scrape is not an entry; making the key was (the portal's own call)
  self.get(k['token'],'/whoami'); self.get(k['token'],'/ops')
  self.assertEqual({e['op'] for e in store.audit_trail_list(who=k['id'],limit=50)['entries']},{'create_project','tokens_create','project_archive'})
  self.assertTrue(store.audit_trail_list(op='admin_api_create',limit=20)['entries'])

 def test_the_keys_alert_tells_a_one_person_hub(self):
  sent=[]
  with unittest.mock.patch.object(aa,'notify_wanted',lambda kind: kind=='keys'),unittest.mock.patch.object(aa,'notify_event',lambda kind,title,body,**k: sent.append((kind,title))),\
       unittest.mock.patch.object(aa,'alert_admins',lambda *a: self.fail('a one-person hub has no admins alert')):
   k=self.made(label='Alerted '+self.t); store.admin_api_set(k['id'],per_minute=10); store.admin_api_revoke(k['id'])
  self.assertEqual(sent,[('keys','New admin API key: Alerted '+self.t),('keys','Admin API key changed: Alerted '+self.t),('keys','Admin API key revoked: Alerted '+self.t)])

class AdminApiMultiTests(_ApiMixin,AdminBase):
 def setUp(self):
  super().setUp(); _forget(); self.addCleanup(_forget)
  self.api_alerts=[]
  p=unittest.mock.patch.object(aa,'alert_admins',lambda title,body: self.api_alerts.append(title)); p.start(); self.addCleanup(p.stop)

 def test_owners_make_keys_security_admins_revoke_auditors_read(self):
  own,_=self.make_admin('own-'+self.t,'owner'); sec,_=self.make_admin('sec-'+self.t,'security')
  aud,_=self.make_admin('aud-'+self.t,'auditor'); ppl,_=self.make_admin('ppl-'+self.t,'people')
  r=self.me(own,'admin_api_create',label='Owner made '+self.t,scopes=['read','people']); self.assertEqual(r.status_code,200,r.text); k=r.json()
  self.assertGreater(k['expires'],time.time()+89*86400); self.assertLess(k['expires'],time.time()+91*86400)   # 90 days unless chosen
  [row]=[x for x in self.admin('admin_api_list')['keys'] if x['id']==k['id']]; self.assertNotIn(row['created_by'],('','the hub account'))
  for tok in (sec,aud): self.assertEqual(self.me(tok,'admin_api_list').status_code,200)
  self.assertEqual(self.me(ppl,'admin_api_list').status_code,403)
  for tok in (sec,aud,ppl):
   self.assertEqual(self.me(tok,'admin_api_create',label='No '+self.t,scopes=['read']).status_code,403)
   self.assertEqual(self.me(tok,'admin_api_set',id=k['id'],per_minute=5).status_code,403)
  for tok in (aud,ppl): self.assertEqual(self.me(tok,'admin_api_revoke',id=k['id']).status_code,403)
  self.assertEqual(self.me(sec,'admin_api_revoke',id=k['id']).status_code,200)
  self.assertEqual(self.api_alerts,['New admin API key: Owner made '+self.t,'Admin API key revoked: Owner made '+self.t])
  self.assertTrue({'admin_api_create','admin_api_set'}<=portal.STEPUP)   # an owner's session needs a fresh sign-in to make or widen one

 def test_every_key_has_an_end_date(self):
  info=self.admin('admin_api_list'); self.assertEqual((info['mode'],info['end_date_required'],info['max_days'],info['default_days']),('multi',True,365,90))
  self.assertIn('people',[s['id'] for s in info['scopes']])
  for days in (0,366):
   r=self.http.post('/api/rpc',json=dict(op='admin_api_create',args=dict(label='D'+str(days)+self.t,scopes=['read'],days=days)),headers=self.web)
   self.assertEqual(r.status_code,400,days)
  # a key made on a one-person hub with no end date stops when the hub becomes multi-user, until an owner gives it one
  single(); k=self.made(); self.assertIsNone(k['expires']); store.hub_mode_set('multi'); aa._AK_CACHE.clear()
  r=self.get(k['token'],'/whoami'); self.assertEqual(r.status_code,403); self.assertIn('needs an end date',r.json()['error'])
  self.assertEqual([x['state'] for x in store.admin_api_list()['keys'] if x['id']==k['id']],['needs an end date'])
  store.admin_api_set(k['id'],days=30)
  self.assertEqual(self.get(k['token'],'/whoami').status_code,200)

 def test_a_key_acts_like_a_narrower_admin(self):
  _,sec_u=self.make_admin('sec-'+self.t,'security')
  hub_key=store.tokens_create('Hub laptop '+self.t)['id']
  k=self.made(label='HR sync '+self.t,scopes=['people','keys','projects'],days=30)['token']
  r=self.call(k,'person_add',dict(name='Robin '+self.t)); self.assertEqual(r.status_code,200,r.text); robin=r.json()['id']
  self.assertEqual(self.call(k,'person_set',dict(id=robin,role='viewer')).status_code,200)
  r=self.call(k,'person_set',dict(id=sec_u,role='viewer')); self.assertEqual(r.status_code,403); self.assertIn('an admin API key never changes',r.json()['error'])
  r=self.call(k,'person_offboard',dict(id=sec_u)); self.assertEqual(r.status_code,403)
  r=self.call(k,'tokens_revoke',dict(id=hub_key)); self.assertEqual(r.status_code,403); self.assertIn("hub account's own keys",r.json()['error'])
  r=self.call(k,'tokens_create',dict(label='Mine '+self.t)); self.assertEqual(r.status_code,403); self.assertIn('makes keys for people only',r.json()['error'])
  r=self.call(k,'tokens_create',dict(label='Robin laptop '+self.t,user=robin)); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['token'].startswith('aih_'))
  self.assertEqual(self.call(k,'project_member_set',dict(project_id=self.p,user=robin,role='member')).status_code,200)
  r=self.call(k,'project_members',dict(project_id=self.p)); self.assertEqual(r.status_code,200,r.text); self.assertIn(robin,r.text)
  self.assertEqual(self.call(k,'admin_role_set',dict(user=robin,role='owner')).status_code,403)
  [e]=[e for e in store.audit_trail_list(op='person_add',limit=50)['entries'] if e['key_label']=='Admin API: HR sync '+self.t]
  self.assertEqual(e['via'],'admin-api')

class AdminApiMetricsTests(_ApiMixin,unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server; cls.http=TestClient(server.app,follow_redirects=False,raise_server_exceptions=False)
 def setUp(self):
  single(); _forget(); http_metrics.forget(); self.t=tag(); self.addCleanup(_forget)
  self.k=self.made(label='Prometheus '+self.t,scopes=['metrics'])

 def test_prometheus_text_has_counts_and_never_names(self):
  p=store.create_project('Secret plan '+self.t)['id']; save(p,{'plan.txt':'x\n'})
  self.http.get('/healthz')
  r=self.get(self.k['token'],'/metrics'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(r.headers['content-type'],admin_api_web.PROM); self.assertEqual(r.headers['cache-control'],'no-store')
  text=r.text
  for line in ('# TYPE aihub_projects gauge','# TYPE aihub_http_requests_total counter','# TYPE aihub_http_request_duration_seconds summary',
               f'aihub_build_info{{mode="single",version="{self.server.VERSION}"}} 1','aihub_multi_user 0','aihub_http_requests_total{code="2xx",route="health"} 1',
               '# TYPE aihub_admin_api_calls_total counter','aihub_backup_enabled','aihub_agents_stopped 0','aihub_admin_api_keys 1'):
   self.assertIn(line,text)
  self.assertNotIn('Secret plan',text); self.assertNotIn('plan.txt',text); self.assertNotIn('# EOF',text); self.assertNotIn('aihub_people',text)
  for line in text.splitlines():   # every sample line is a name, optional labels and a number
   if line and not line.startswith('#'): float(line.rsplit(' ',1)[1])
  # a scrape is not an audit trail entry, and the next scrape counts the last one
  self.assertEqual(store.audit_trail_list(who=self.k['id'],limit=50)['entries'],[])
  again=self.get(self.k['token'],'/metrics').text
  self.assertIn('aihub_http_requests_total{code="2xx",route="admin_api"} 1',again)
 def test_openmetrics_when_asked(self):
  r=self.get(self.k['token'],'/metrics',Accept='application/openmetrics-text; version=1.0.0,text/plain;q=0.5')
  self.assertEqual(r.headers['content-type'],admin_api_web.OPENMETRICS); self.assertTrue(r.text.endswith('# EOF\n'))
  for line in ('# TYPE aihub_http_requests counter','# TYPE aihub_build info','# TYPE aihub_admin_api_calls counter'): self.assertIn(line,r.text)
  self.assertNotIn('# TYPE aihub_http_requests_total',r.text)
 def test_metrics_on_a_multi_user_hub_count_people_and_admins(self):
  store.hub_mode_set('multi'); self.addCleanup(single); aa._AK_CACHE.clear(); aa._AK_METRICS['families']=None
  k=self.made(label='Prom multi '+self.t,scopes=['metrics'],days=10)
  text=self.get(k['token'],'/metrics').text
  self.assertIn('aihub_people{state="active"}',text); self.assertIn('aihub_admins',text); self.assertIn('aihub_multi_user 1',text)
  self.assertIn('mode="multi"',text)
 def test_the_text_format_escapes_labels(self):
  fams=[dict(name='x_total',type='counter',help='a\\b\nc',samples=[('',{'k':'q"u\\o\nte'},3)]),dict(name='y',type='gauge',help='h',samples=[('',{},1.5),('',{'a':'1'},float('inf'))]),
        dict(name='z_info',type='info',help='i',samples=[('',{'v':'1'},1)]),dict(name='s',type='summary',help='t',samples=[('_sum',{},2.25),('_count',{},4)])]
  prom=store.metrics_text(fams).splitlines()
  self.assertIn('# HELP x_total a\\\\b c',prom); self.assertIn('x_total{k="q\\"u\\\\o\\nte"} 3',prom); self.assertIn('y 1.5',prom); self.assertIn('y{a="1"} +Inf',prom)
  self.assertIn('# TYPE z_info gauge',prom); self.assertIn('s_sum 2.25',prom); self.assertIn('s_count 4',prom)
  om=store.metrics_text(fams,True).splitlines()
  self.assertIn('# TYPE x counter',om); self.assertIn('x_total{k="q\\"u\\\\o\\nte"} 3',om); self.assertIn('# TYPE z info',om); self.assertIn('z_info{v="1"} 1',om); self.assertEqual(om[-1],'# EOF')
 def test_request_counts_keep_no_path(self):
  self.assertEqual([http_metrics.route_of(p) for p in ('/mcp','/api/rpc','/api/blob/ab','/scim/v2/Users','/chat','/admin-api/v1/metrics','/oauth/token','/whatever/secret-name')],
   ['mcp','rpc','files','scim','chat','admin_api','sign_in','portal'])
  http_metrics.forget(); http_metrics.record('rpc',404,0.25); http_metrics.record('rpc',0,0.5)
  [reqs,dur]=http_metrics.families()
  self.assertEqual(sorted((s[1]['code'],s[2]) for s in reqs['samples']),[('4xx',1),('5xx',1)])
  self.assertEqual(dur['samples'],[('_sum',{'route':'rpc'},0.75),('_count',{'route':'rpc'},2)])

class AdminApiPartsTests(unittest.TestCase):
 def test_wired_into_the_portal_the_proxies_and_the_package(self):
  import server  # noqa: F401  (adds hub_status to the operations)
  self.assertTrue(set(aa.API_OPS)<=set(operations.ADMIN)); self.assertIn('admin_api_list',operations.UNAUDITED)
  from hubstore import admins as adm
  self.assertIn('admin_api_list',adm.ROLE_OPS['auditor']); self.assertIn('admin_api_revoke',adm.ROLE_OPS['security']); self.assertNotIn('admin_api_list',adm.ROLE_OPS['people'])
  self.assertTrue({'admin_api_create','admin_api_set'}<=adm.OWNERS_ONLY); self.assertIn('admin_api_key',audit_web.SIGN_IN)
  for ops in aa.API_SCOPE_OPS.values():   # every op a scope names exists, and none is one a key may never call
   self.assertTrue(ops<=set(operations.ADMIN)|set(operations.OPS),ops-set(operations.ADMIN)-set(operations.OPS)); self.assertFalse(ops&aa.API_NEVER)
  swag=(ROOT/'deploy'/'ai-hub.subfolder.conf.template').read_text(); self.assertIn('location ^~ /ai/admin-api/ {',swag); self.assertIn('rewrite ^/ai/admin-api/(.*)$ /admin-api/$1 break;',swag)
  caddy=(ROOT/'deploy'/'standalone'/'Caddyfile').read_text(); self.assertIn('handle {$AI_HUB_PATH:/ai}/admin-api/* {',caddy); self.assertLess(caddy.index('handle {$AI_HUB_PATH:/ai}/admin-api/*'),caddy.index('handle {$AI_HUB_PATH:/ai}/* {'))
  index=(ROOT/'static'/'index.html').read_text(); self.assertLess(index.index('js/admin-api.js'),index.index('js/settings-page.js'))
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(); self.assertIn('adminApiBuild()',page); self.assertIn('adminApiLoad()',page)
  js=(ROOT/'static'/'js'/'admin-api.js').read_text(); self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  import release.build_package as bp
  self.assertIn('docs/admin-api.md',bp.FILES); self.assertTrue((ROOT/'docs'/'admin-api.md').exists())
  doc=(ROOT/'docs'/'admin-api.md').read_text()
  for word in ('/ai/admin-api/v1','metrics_path','prometheus','scrape_configs','aia_','Multi-user'): self.assertIn(word,doc)
